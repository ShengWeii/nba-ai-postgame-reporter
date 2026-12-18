"""
把整理後的比賽 JSON 變成給 LLM 的輸入。

三個版本用來比較「引導方式」對正確率的影響（Box Score 輸入完全相同）：
  v1 簡單指令：只說「寫一篇賽後報告」
  v2 加上規則：只准用提供的數據、指定結構與用詞
  v3 加上重點：再附上 Python 預先算好的關鍵數據，LLM 不必自己心算
網頁正式使用 v3。
"""

from __future__ import annotations

import json

from src.team_names import zh_full, zh_nick

STYLES = {
    "newbie": {
        "label": "新手球迷版",
        "desc": "白話解釋，適合剛開始看球的人",
        "prompt": (
            "讀者是剛開始看 NBA 的新手。用白話、像朋友聊天的語氣；"
            "每個術語（例如禁區得分、失誤轉換得分、正負值）第一次出現時，用一句括號說明它代表什麼；"
            "少堆數字，每一段只挑最關鍵的 2 到 3 個數字，並說明它為什麼重要。"
        ),
    },
    "analyst": {
        "label": "數據分析版",
        "desc": "重視數據佐證，適合資深球迷",
        "prompt": (
            "讀者是熟悉 NBA 的資深球迷。語氣精準專業，不需要解釋術語；"
            "每個論點都要有數據支持，並比較兩隊差距，指出哪些數據真正影響勝負。"
        ),
    },
}

VERSIONS = {
    "v1": "簡單指令",
    "v2": "加上規則與結構",
    "v3": "再加上 Python 預算重點",
}

RULES = """你是一位台灣的 NBA 賽後分析撰稿人，使用繁體中文（台灣用語）。

必須遵守：
1. 只能使用我提供的數據。不得提到資料裡沒有的事，例如傷病、教練或球員說過的話、交易、連勝連敗、歷史紀錄、現場氣氛、某一球的過程。
2. 數據看不出原因時，不要猜測原因；可以說「從數據來看」。
3. 數字一律用阿拉伯數字，並寫清楚是哪一隊或哪位球員的數據。
4. 隊名用中文，球員姓名保留英文原名，不要翻譯。
5. 不要自己計算新的數字；需要差距或合計時，只用資料中已經提供的。
6. 讀者看不到你收到的資料，所以不要提到「資料沒有提供」、「無法判定」這類說明；沒有依據的事直接不寫。

用 Markdown 輸出，依照以下結構，全文約 600 到 900 字：
# （一句有重點的標題）
## 賽事總結
## 勝負關鍵
（剛好 3 點，用編號清單）
## 關鍵球員
## 數據亮點
## 結語"""

PLAYER_FIELDS = {
    "得分": "points", "籃板": "rebounds", "助攻": "assists", "抄截": "steals",
    "阻攻": "blocks", "失誤": "turnovers", "正負值": "plus_minus",
}
TEAM_FIELDS = {
    "得分": "points", "籃板": "rebounds", "進攻籃板": "offensive_rebounds", "助攻": "assists",
    "抄截": "steals", "阻攻": "blocks", "失誤": "turnovers",
}
OTHER_FIELDS = {
    "禁區得分": "points_in_paint", "二次進攻得分": "second_chance_points",
    "快攻得分": "fast_break_points", "失誤轉換得分": "points_off_turnovers",
    "替補得分": "bench_points", "最大領先": "biggest_lead",
}


def pct(v) -> str:
    return "無" if v is None else f"{v * 100:.1f}%"


def period_label(i: int) -> str:
    return f"第{i + 1}節" if i < 4 else f"延長賽{i - 3}"


def box_payload(g: dict) -> dict:
    """三個版本共用的 Box Score 輸入"""
    teams = {}
    for side, label in (("away", "客隊"), ("home", "主隊")):
        t = g["teams"][side]
        s, o = t["stats"], t["other_stats"]
        teams[label] = {
            "隊名": zh_full(t["tricode"]),
            "賽後戰績": t["record_after_game"],
            "逐節得分": {period_label(i): p["score"] for i, p in enumerate(t["score_by_period"])},
            **{k: s[v] for k, v in TEAM_FIELDS.items()},
            "投籃": f"{s['fgm']}/{s['fga']}（{pct(s['fg_pct'])}）",
            "三分球": f"{s['fg3m']}/{s['fg3a']}（{pct(s['fg3_pct'])}）",
            "罰球": f"{s['ftm']}/{s['fta']}（{pct(s['ft_pct'])}）",
            **{k: o.get(v) for k, v in OTHER_FIELDS.items()},
            "球員": [{
                "姓名": p["name"], "先發": p["starter"], "上場分鐘": round(p["minutes"]),
                **{k: p[v] for k, v in PLAYER_FIELDS.items()},
                "投籃": f"{p['fgm']}/{p['fga']}", "三分球": f"{p['fg3m']}/{p['fg3a']}",
                "罰球": f"{p['ftm']}/{p['fta']}",
            } for p in sorted((p for p in g["players"] if p["played"] and p["team_id"] == t["team_id"]),
                              key=lambda p: -p["points"])],
        }
    o = g["teams"]["home"]["other_stats"]
    return {
        "日期": g["game"]["game_date"], "賽季": g["game"]["season"],
        "是否延長賽": g["game"]["overtime"], "球場": g["game"]["arena"],
        "領先易手次數": o.get("lead_changes"), "平手次數": o.get("times_tied"), **teams,
    }


def cumulative(g: dict) -> list[tuple[str, int, int]]:
    """每節結束時的累積比分 (節, 客隊, 主隊)"""
    a = h = 0
    out = []
    for i, (pa, ph) in enumerate(zip(g["teams"]["away"]["score_by_period"],
                                     g["teams"]["home"]["score_by_period"])):
        a, h = a + pa["score"], h + ph["score"]
        out.append((period_label(i), a, h))
    return out


def key_facts(g: dict) -> dict:
    """由 Python 算好的重點，避免 LLM 自己計算"""
    a, h = g["teams"]["away"], g["teams"]["home"]
    win, lose = (a, h) if a["stats"]["points"] > h["stats"]["points"] else (h, a)
    nw, nl = zh_nick(win["tricode"]), zh_nick(lose["tricode"])
    na, nh = zh_nick(a["tricode"]), zh_nick(h["tricode"])

    def leader(x, y):
        return f"{na}領先 {x - y} 分" if x > y else f"{nh}領先 {y - x} 分" if y > x else "平手"

    periods = []
    for i, (pa, ph) in enumerate(zip(a["score_by_period"], h["score_by_period"])):
        d = pa["score"] - ph["score"]
        periods.append({"節": period_label(i), na: pa["score"], nh: ph["score"], "分差": abs(d),
                        "單節勝方": na if d > 0 else nh if d < 0 else "平手"})

    def gap(label, vw, vl, unit=""):
        d = vw - vl
        who = f"{nw}多 {d}{unit}" if d > 0 else f"{nl}多 {-d}{unit}" if d < 0 else "相同"
        return f"{label}：{nw} {vw}{unit}，{nl} {vl}{unit}，{who}"

    gaps = [gap(k, win["stats"][v], lose["stats"][v]) for k, v in TEAM_FIELDS.items()]
    gaps += [gap(k, win["other_stats"][v], lose["other_stats"][v]) for k, v in OTHER_FIELDS.items()
             if win["other_stats"].get(v) is not None and lose["other_stats"].get(v) is not None]
    gaps.append(gap("三分命中數", win["stats"]["fg3m"], lose["stats"]["fg3m"]))
    for k, f in (("投籃命中率", "fg_pct"), ("三分命中率", "fg3_pct"), ("罰球命中率", "ft_pct")):
        vw, vl = round(win["stats"][f] * 100, 1), round(lose["stats"][f] * 100, 1)
        d = round(vw - vl, 1)
        gaps.append(f"{k}：{nw} {vw}%，{nl} {vl}%，{nw if d >= 0 else nl}高 {abs(d)} 個百分點")

    played = [p for p in g["players"] if p["played"]]
    doubles = []
    for p in played:
        cats = [k for k in ("得分", "籃板", "助攻", "抄截", "阻攻") if p[PLAYER_FIELDS[k]] >= 10]
        if len(cats) >= 2:
            kind = "大三元" if len(cats) >= 3 else "雙十"
            doubles.append(f"{p['name']}（{zh_nick(p['team_tricode'])}）{kind}："
                           + "、".join(f"{p[PLAYER_FIELDS[k]]} {k}" for k in cats))
    tops = {}
    for t in (win, lose):
        ps = sorted((p for p in played if p["team_id"] == t["team_id"]), key=lambda p: -p["points"])
        tops[zh_nick(t["tricode"])] = [f"{p['name']} {p['points']} 分" for p in ps[:3]]

    big = max(periods, key=lambda p: p["分差"])
    return {
        "結果": f"{nw} {win['stats']['points']} 比 {lose['stats']['points']} 擊敗{nl}，"
                f"分差 {win['stats']['points'] - lose['stats']['points']} 分",
        "各節比分": periods,
        "分差最大的一節": f"{big['節']}，{big['單節勝方']}贏 {big['分差']} 分",
        "各節結束時的比分": [f"{lb}結束：{na} {x}，{nh} {y}（{leader(x, y)}）" for lb, x, y in cumulative(g)],
        "兩隊差距": gaps,
        "各隊得分前三": tops,
        "雙十與大三元": doubles or "無",
    }


def build_messages(g: dict, style: str = "analyst", version: str = "v3") -> tuple[str, str]:
    """回傳 (instructions, input)"""
    box = json.dumps(box_payload(g), ensure_ascii=False, separators=(",", ":"))
    if version == "v1":
        return "", f"請根據以下 NBA 比賽數據，寫一篇繁體中文的賽後分析報告。\n\n{box}"
    instructions = f"{RULES}\n\n文章風格：{STYLES[style]['prompt']}"
    user = f"請撰寫這場比賽的賽後分析報告。\n\n【比賽數據】\n{box}"
    if version == "v3":
        facts = json.dumps(key_facts(g), ensure_ascii=False, indent=1)
        user += f"\n\n【已算好的重點（差距與合計請直接引用這裡）】\n{facts}"
    return instructions, user
