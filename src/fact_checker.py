"""
數字查核：檢查報告裡的每個阿拉伯數字是否符合比賽數據。

只看「數字有沒有出現在資料裡」太寬鬆（Box Score 幾乎涵蓋所有小數字），
所以會先判斷這個數字在講誰、講哪一項，再與該球員／球隊的數據比對：
  confirmed 符合該球員或球隊的數據
  found     數據裡有這個數字，但程式無法判斷它指的是誰
  review    與數據不符，或在數據裡找不到 → 待確認

限制：不檢查中文數字（例如「三記三分」），也不檢查文字推論是否合理。
"""

from __future__ import annotations

import json
import re

from src.prompt_builder import box_payload, cumulative, key_facts
from src.team_names import TEAMS, zh_full, zh_nick

NUM = re.compile(r"(?<![\d.A-Za-z])\d+(?:\.\d+)?")
# 不是數據的數字：隊名、日期、節次、清單編號、「3 分球」這類名詞
IGNORE = re.compile(
    r"76\s*(?:人|ers)|\d{4}\s*[-/年]\s*\d{1,2}(?:\s*[-/月]\s*\d{1,2}\s*日?)?|\d{1,2}\s*月\s*\d{1,2}\s*日"
    r"|第\s*\d+\s*[節點名]|[前後]\s*\d+\s*節|\bQ[1-4]\b|\bOT\d?\b|延長賽\s*\d(?!\d)"
    r"|(?:命中|投進)[^，。]{0,4}得\s*[123]\s*分|^\s*(?:#+\s*)?\d+[.、)）]\s|[23]\s*分(?:球|線)|\d+\s*[個大]?(?:關鍵|重點)", re.M)
UNITS = [  # 數字後面的單位 → 數據欄位
    ("minutes", r"分鐘"), ("points", r"分(?!差|鐘|球|線)"),
    ("rebounds", r"(?:個|次|顆)?籃板"), ("assists", r"(?:次|個)?助攻"), ("steals", r"(?:次|個)?抄截"),
    ("blocks", r"(?:次|個|記)?(?:阻攻|火鍋)"), ("turnovers", r"(?:次|個)?失誤(?!轉換)"),
    ("fg3m", r"(?:記|顆|個)?三分"),
]
LABELS = [  # 數字前面的標籤 → 數據欄位
    ("points", "得分"), ("rebounds", "(?<!進攻)(?<!防守)籃板"), ("assists", "助攻"), ("steals", "抄截"),
    ("blocks", "阻攻"), ("turnovers", "失誤"), ("plus_minus", "正負值"),
]
STAT_ZH = {"minutes": "上場分鐘", "points": "得分", "rebounds": "籃板", "assists": "助攻", "steals": "抄截",
           "blocks": "阻攻", "turnovers": "失誤", "fg3m": "三分命中", "fga": "出手", "plus_minus": "正負值"}
# 出現這些詞時，數字通常是在講比分、差距或合計，而不是前面那位球員的個人數據
TEAM_CONTEXT = re.compile(r"領先|落後|分差|差距|比數|比分|單節|節|上半場|下半場|半場|終場|最大|全隊|球隊|"
                          r"多|少|贏|輸|擊敗|帶領|率領|幫助|合計|合砍|聯手|合力|超過")
SHOOT = re.compile(r"(\d+)\s*[投罰]\s*(\d+)\s*中|(\d+)\s*[/／]\s*(\d+)|[投罰]\s*(\d+)\s*中\s*(\d+)")
VERSUS = re.compile(r"(\d+(?:\.\d+)?)\s*[%％]?\s*(?:比|[:：])\s*(\d+(?:\.\d+)?)")
UNKNOWN = "數據中找不到這個數字（捏造，或 AI 自行換算）"
TOGETHER = re.compile(r"合計|合砍|聯手|合力|加起來|兩人|三人|共")


def _numbers(obj) -> set[str]:
    return {_norm(x) for x in NUM.findall(json.dumps(obj, ensure_ascii=False))}


def _norm(x) -> str:
    return f"{float(x):g}"


def _pcts(pairs) -> set[str]:
    out = set()
    for made, att in pairs:
        if att:
            v = made / att * 100
            out |= {_norm(round(v, 1)), _norm(int(v + 0.5))}
    return out


class _Truth:
    def __init__(self, g: dict):
        box, facts = box_payload(g), key_facts(g)
        self.players = [p for p in g["players"] if p["played"]]
        self.everything = _numbers(box) | _numbers(facts)
        self.teams, self.team_nums, team_pct = {}, {}, set()
        for side, label in (("away", "客隊"), ("home", "主隊")):
            t = g["teams"][side]
            s = t["stats"]
            self.teams[t["tricode"]] = t
            own = {k: v for k, v in box[label].items() if k != "球員"}
            idx = 1 if side == "away" else 2
            own_pct = _pcts([(s["fgm"], s["fga"]), (s["fg3m"], s["fg3a"]), (s["ftm"], s["fta"])])
            self.team_nums[t["tricode"]] = (_numbers(own) | own_pct | {_norm(c[idx]) for c in cumulative(g)}
                                            | {_norm(s["defensive_rebounds"])})
            team_pct |= own_pct
        # 兩隊之間的差距與累積比分
        self.shared = _numbers({k: facts[k] for k in ("結果", "各節比分", "兩隊差距", "各節結束時的比分")})
        # 各段時間的合計（例如下半場得分）由程式補算，避免把正確的合計誤判
        per = [[p["score"] for p in g["teams"][s]["score_by_period"]] for s in ("away", "home")]
        a2, h2 = sum(per[0][2:4]), sum(per[1][2:4])
        self.shared |= {_norm(a2), _norm(h2), _norm(abs(a2 - h2))}
        both = [g["teams"][x] for x in ("away", "home")]
        pairs = [(c[1], c[2]) for c in cumulative(g)] + list(zip(*per)) + [(a2, h2)]
        for grp in ("stats", "other_stats"):
            pairs += [(both[0][grp][k], both[1][grp][k]) for k in both[0][grp]
                      if both[0][grp].get(k) is not None and both[1][grp].get(k) is not None]
        pairs += [(round(x * 100, 1), round(y * 100, 1)) for x, y in pairs if 0 < x <= 1 and 0 < y <= 1]
        self.pairs = {(_norm(x), _norm(y)) for x, y in pairs}
        self.pct = team_pct | {_norm(x) for x in re.findall(r"高 (\d+(?:\.\d+)?) 個百分點",
                                                             json.dumps(facts, ensure_ascii=False))}
        self.player_pct = {}
        for p in self.players:
            self.player_pct[p["name"]] = _pcts([(p["fgm"], p["fga"]), (p["fg3m"], p["fg3a"]), (p["ftm"], p["fta"])])
            self.pct |= self.player_pct[p["name"]]

        # 名稱 → 實體。姓氏在本場不重複才單獨當作關鍵字
        names: list[tuple[str, str, object]] = []
        family = [re.sub(r"\s+(Jr\.?|Sr\.?|I{2,3}|IV)$", "", p["name"]).split()[-1] for p in self.players]
        for p, fam in zip(self.players, family):
            names.append((p["name"], "player", p))
            if family.count(fam) == 1 and len(fam) >= 3:
                names.append((fam, "player", p))
        for tri in self.teams:
            city = TEAMS.get(tri, ("", ""))[0]
            for n in {zh_full(tri), zh_nick(tri), city, tri}:
                if n:
                    names.append((n, "team", tri))
        names.sort(key=lambda x: -len(x[0]))
        self.names = names

    def mentions(self, text: str) -> list[tuple[int, int, str, object]]:
        taken, out = [], []
        for name, kind, obj in self.names:
            pat = rf"(?<![A-Za-z]){re.escape(name)}(?![A-Za-z])" if name.isascii() else re.escape(name)
            for m in re.finditer(pat, text):
                if not any(s < m.end() and m.start() < e for s, e in taken):
                    taken.append(m.span())
                    out.append((m.start(), m.end(), kind, obj))
        out.sort(key=lambda x: x[0])
        # 「Maxey（76人）」：括號裡的隊名只是補充說明，主詞仍是球員
        # 「Maxey 是76人的得分核心」：隊名在修飾球員，主詞也仍是球員
        return [e for i, e in enumerate(out) if not (
            e[2] == "team" and i and out[i - 1][2] == "player"
            and (re.fullmatch(r"\s*[（(]\s*", text[out[i - 1][1]:e[0]])
                 or re.search(r"[替幫]\s*$", text[:e[0]])
                 or (re.search(r"是\s*$", text[:e[0]]) and re.match(r"[^，。、]{0,8}的", text[e[1]:]))
                 or (re.search(r"為\s*$", text[:e[0]]) and re.match(r"\s*(?:拿下|攻下|貢獻|得到|繳出|送出|搶下|投進|帶來)", text[e[1]:]))
                 or (re.search(r"為\s*$", text[:e[0]]) and re.match(r"\s*的|\s*(?:全隊)?(?:得分|攻|帶來|貢獻)", text[e[1]:]))
                 or re.match(r"\s*(?:全隊|隊內|單場|全場)?最[高多佳]", text[e[1]:])))]


def _stat(p: dict, key: str) -> str:
    return _norm(round(p["minutes"]) if key == "minutes" else abs(p[key]))


def _player_numbers(p: dict) -> set[str]:
    keys = ("points", "rebounds", "assists", "steals", "blocks", "turnovers", "plus_minus",
            "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "minutes")
    return {_stat(p, k) for k in keys}


SHOT_KEYS = {"三分": ("三分球", "fg3a", "fg3m"), "罰": ("罰球", "fta", "ftm"), "投籃": ("投籃", "fga", "fgm")}


def _shots(srcs: list[dict], kind: str) -> tuple[str, str, str]:
    """回傳 (項目名稱, 出手, 命中)；多人時為合計"""
    tot = lambda k: sum(s[k] for s in srcs)  # noqa: E731
    if kind == "兩分":
        return "兩分球", _norm(tot("fga") - tot("fg3a")), _norm(tot("fgm") - tot("fg3m"))
    name, att, made = SHOT_KEYS[kind]
    return name, _norm(tot(att)), _norm(tot(made))


def _judge_shots(t: "_Truth", sent: str, m: re.Match, ents: list) -> tuple[str, str] | None:
    """「三分球 15 投 6 中」「14/40」：出手與命中要成對符合"""
    g = m.groups()
    att, made = (g[0], g[1]) if g[0] else (g[3], g[2]) if g[2] else (g[4], g[5])
    pair = (_norm(att), _norm(made))
    before = sent[:m.start()]
    tail = before.rstrip()
    clause = before if tail.endswith(("（", "(")) else re.split(r"[，、；。（(]", before)[-1]
    words = [w for w in ("三分", "罰", "投籃", "兩分") if w in clause + ("罰" if "罰" in m.group() else "")]
    # 有寫明項目就只比對該項；省略時（「公鹿則是 36 投 14 中」）任一項符合即可
    kinds = [max(words, key=clause.rfind)] if words else ["投籃", "三分", "罰", "兩分"]
    src = lambda e: e[3] if e[2] == "player" else t.teams[e[3]]["stats"]  # noqa: E731
    hit = lambda group: any(_shots(group, k)[1:] == pair for k in kinds)  # noqa: E731

    prev = [e for e in ents if e[1] <= m.start()]
    if not prev:  # 條列式段落沒寫主詞，無法判定對象，只確認數據裡真的有這一組
        everyone = [[x] for x in t.players] + [[x["stats"]] for x in t.teams.values()]
        return ("found", "") if any(hit(x) for x in everyone) else ("review", UNKNOWN)
    if hit([src(prev[-1])]):
        return "confirmed", ""
    if ("分別" in sent or "各" in sent) and any(hit([src(e)]) for e in ents):
        return "confirmed", ""
    people = list({id(e[3]): e[3] for e in prev if e[2] == "player"}.values())
    if TOGETHER.search(before) and len(people) >= 2 and any(hit(people[-n:]) for n in range(2, len(people) + 1)):
        return "confirmed", ""
    if prev[-1][2] == "team" and any(hit([src(e)]) for e in prev[:-1]):
        return "found", ""  # 隊名可能只是順帶提到，真正的主詞在更前面
    who = prev[-1][3]["name"] if prev[-1][2] == "player" else zh_nick(prev[-1][3])
    name, ta, tm = _shots([src(prev[-1])], kinds[0])
    return "review", f"{who} 的{name}是 {ta} 投 {tm} 中"


def _which_stat(before: str, after: str) -> str | None:
    for key, pat in UNITS:
        if re.match(rf"\s*(?:{pat})", after):
            return key
    for key, pat in LABELS:
        if re.search(rf"{pat}(?:數)?\s*(?:為|是|：|:|達|有|\|)?\s*[+\-−]?\s*$", before):
            return key
    return None


def _judge(t: _Truth, sent: str, m: re.Match, ents: list, last_player) -> tuple[str, str]:
    v = _norm(m.group())
    before, after = sent[:m.start()], sent[m.end():]
    is_pct = bool(re.match(r"\s*[%％]", after))
    stat = None if is_pct else _which_stat(before, after)

    for sh in SHOOT.finditer(sent):
        if sh.start() <= m.start() < sh.end():
            verdict = _judge_shots(t, sent, sh, ents)
            if verdict:
                return verdict
    for vs in VERSUS.finditer(sent):
        if vs.start() <= m.start() < vs.end():
            x, y = _norm(vs.group(1)), _norm(vs.group(2))
            if (x, y) in t.pairs or (y, x) in t.pairs:
                return "confirmed", ""

    prev = [e for e in ents if e[1] <= m.start()]
    subject = prev[-1] if prev else None
    # 「拿下 54 分的 Maxey」：主詞在數字後面
    tail = re.match(r"[^，,、。（(]{0,8}?的\s*", after)
    if tail:
        nxt = next((e for e in ents if e[0] == m.end() + tail.end()), None)
        if nxt and nxt[2] == "player":
            subject = nxt
    if subject is None and last_player is not None and re.search(r"他", before):
        subject = (0, 0, "player", last_player)

    if is_pct:
        if subject and subject[2] == "player" and v in t.player_pct[subject[3]["name"]]:
            return "confirmed", ""
        if subject and subject[2] == "team" and v in t.team_nums[subject[3]]:
            return "confirmed", ""
        return ("found", "") if v in t.pct else ("review", "數據中沒有這個百分比（捏造，或 AI 自行換算）")

    if subject and subject[2] == "player":
        p = subject[3]
        between = sent[subject[1]:m.start()] if subject[1] <= m.start() else ""
        near = between + after[:6]
        mentioned = {id(e[3]): e[3] for e in ents if e[2] == "player"}
        if stat and _stat(p, stat) == v:
            return "confirmed", ""
        if stat and len(mentioned) >= 2:
            vals = [float(_stat(q, stat)) for q in mentioned.values()]
            if "分別" in sent or "各" in sent:
                if v in {_norm(x) for x in vals}:
                    return "confirmed", ""
            if TOGETHER.search(sent) and _norm(sum(vals)) == v:
                return "confirmed", ""
            if v in {_norm(abs(x - y)) for x in vals for y in vals if x != y} and re.search(r"多|少|差|高", near):
                return "confirmed", ""
        if TEAM_CONTEXT.search(near):
            if v in t.shared or any(v in s for s in t.team_nums.values()):
                return "found", ""
            return "review", UNKNOWN
        if stat:
            return "review", f"{p['name']} 的{STAT_ZH[stat]}是 {_stat(p, stat)}"
        if v in _player_numbers(p):
            return "confirmed", ""
        if "分別" in sent and any(v in _player_numbers(q) for q in mentioned.values()):
            return "confirmed", ""
        return ("found", "") if v in t.everything else ("review", UNKNOWN)

    if subject and subject[2] == "team":
        tri = subject[3]
        others = {e[3] for e in ents if e[2] == "team"} - {tri}
        between = sent[subject[1]:m.start()]
        plain = stat in ("rebounds", "assists", "steals", "blocks", "turnovers")
        if plain and not others and not re.search(r"多|少|差|領先|落後|比|對手|進攻|防守|替補|先發|禁區", between + after[:6]):
            truth = _norm(t.teams[tri]["stats"][stat])
            if truth == v:
                return "confirmed", ""
            return "review", f"{zh_nick(tri)}的{STAT_ZH[stat]}是 {truth}"
        if v in t.team_nums[tri]:
            return "confirmed", ""
        if v in t.shared or any(v in s for s in t.team_nums.values()):
            return "found", ""
        return ("found", "") if v in t.everything and stat != "points" else ("review", UNKNOWN)

    return ("found", "") if v in t.everything | t.shared else ("review", UNKNOWN)


def check_report(text: str, g: dict) -> dict:
    t = _Truth(g)
    # 去掉粗體符號再分析，同時記住每個字在原文的位置
    origin = [i for i, ch in enumerate(text) if text[i:i + 2] != "**" and text[max(0, i - 1):i + 1] != "**"]
    clean = "".join(text[i] for i in origin)
    items, last_player, offset = [], None, 0
    for sent in re.split(r"(?<=[。！？；;\n])", clean):
        ents = t.mentions(sent)
        skip = [m.span() for m in IGNORE.finditer(sent)] + [(e[0], e[1]) for e in ents]
        for m in NUM.finditer(sent):
            if any(s <= m.start() < e for s, e in skip):
                continue
            status, reason = _judge(t, sent, m, ents, last_player)
            lo, hi = max(0, m.start() - 18), min(len(sent), m.end() + 14)
            items.append({"number": m.group(), "status": status, "reason": reason,
                          "context": sent[lo:hi].strip(),
                          "start": origin[offset + m.start()], "end": origin[offset + m.end() - 1] + 1})
        players = [e[3] for e in ents if e[2] == "player"]
        last_player = players[-1] if players else last_player
        offset += len(sent)
    count = {s: sum(i["status"] == s for i in items) for s in ("confirmed", "found", "review")}
    return {"total": len(items), **count, "items": items}
