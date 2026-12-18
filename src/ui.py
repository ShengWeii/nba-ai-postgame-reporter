"""網頁的視覺元件：都是回傳 HTML 字串的純函式，數字全部來自比賽資料。"""

from __future__ import annotations

from html import escape

from src.prompt_builder import key_facts, pct, period_label
from src.team_colors import pair
from src.team_names import TEAMS, zh_nick

CSS = """<style>
@import url('https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@600;700;800&display=swap');
:root {--ink:#16181B; --mute:#5C6168; --line:#DEDAD4; --paper:#F4F2EF; --ball:#C2410C; --num:'Barlow Condensed','Noto Sans TC',sans-serif;}
.stMainBlockContainer {padding:0 0 5rem; max-width:none;}
.stMainBlockContainer > .stVerticalBlock {gap:0;}
header.stAppHeader {background:transparent;}
.st-key-body {padding:48px clamp(16px,4vw,56px) 0; max-width:1280px; margin:0 auto;}
[class*="num"] {font-family:var(--num); font-variant-numeric:tabular-nums;}

/* 側欄：比賽清單做成比分票卡 */
.stSidebar h1 {font-weight:900; font-size:1.65rem; line-height:1.15; padding-bottom:.2rem;}
[data-testid=stSidebarHeader] {height:2.6rem; margin-bottom:0;}
.st-key-games .stElementContainer, .st-key-games .stRadio, .st-key-games [role=radiogroup] > div {width:100%;}
.st-key-games [role=radiogroup] {gap:8px; width:100%;}
.st-key-games [data-testid=stRadioOption] {width:100%; margin:0; padding:11px 14px; background:#25282D; border-radius:6px; cursor:pointer;}
.st-key-games [data-testid=stRadioOption] > div > div:first-child {display:none;}
.st-key-games [data-testid=stRadioOption] p {font-weight:700; font-size:1rem; color:#F4F2EF;}
.st-key-games [data-testid=stRadioOption]:hover {background:#353A41;}
.st-key-games [data-testid=stRadioOption][data-selected] {background:#F97316;}
.st-key-games [data-testid=stRadioOption][data-selected] p {color:#16181B; font-weight:900;}
.st-key-games [data-testid=stRadioOption]:has(input:focus-visible) {outline:2px solid #fff; outline-offset:2px;}
[data-testid=stExpandSidebarButton] {background:#16181B; border-radius:6px;} [data-testid=stExpandSidebarButton] * {color:#fff !important;}

/* 主視覺比分看板 */
.hero {container-type:inline-size; position:relative; overflow:hidden; color:#fff; background:var(--h);}
.hero .away {position:absolute; inset:0; background:var(--a); clip-path:polygon(0 0,54% 0,46% 100%,0 100%);}
.hero svg {position:absolute; inset:0; width:100%; height:100%; opacity:.2;}
.hero .in {position:relative; padding:clamp(52px,6cqw,72px) clamp(16px,5cqw,64px) clamp(22px,3cqw,36px);}
.hero .teams {display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr); gap:10cqw;}
.hero .t:last-child {text-align:right;}
.hero .city {font-size:clamp(.85rem,1.7cqw,1.1rem); font-weight:500;}
.hero .nick {font-size:clamp(1.6rem,5cqw,3.4rem); font-weight:900; line-height:1.15;}
.hero .num {font-size:clamp(5.4rem,21cqw,14.5rem); font-weight:800; line-height:.86; letter-spacing:-.02em; margin-top:.06em;}
.hero .lose .num {opacity:.62;}
.hero .rec {font-size:.9rem; margin-top:.9em;}
.hero .tag {display:inline-block; background:#fff; color:var(--ink); font-weight:900; font-size:.85rem; padding:1px 10px; border-radius:3px; margin-right:8px;}
.hero .meta {margin-top:clamp(18px,2.6cqw,30px); font-size:.9rem; display:flex; flex-wrap:wrap; gap:4px 18px; justify-content:space-between;}

/* 全場最佳 */
.best {container-type:inline-size; background:var(--ink); color:#fff;}
.best .g {display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); padding:0 clamp(16px,5cqw,64px);}
.best .c {padding:18px 16px 18px 0; display:flex; align-items:center; gap:14px;}
.best .num {font-size:clamp(2.4rem,6cqw,4rem); font-weight:800; line-height:.9;}
.best .who {font-weight:700; line-height:1.25;} .best .what {font-size:.85rem; color:#C9C5BF;}
@container (max-width:620px) {.best .c {flex-direction:column; align-items:flex-start; gap:4px;} .best .who {font-size:.88rem;}}

/* 分頁切換 */
.st-key-page button {font-weight:700;}

/* 圖表 */
.fig {margin:0 0 30px; --g:8px;}
.fig h3 {font-size:1.15rem; font-weight:900; line-height:1.35; margin:0 0 2px; padding:0;}
.fig .sub {font-size:.85rem; color:var(--mute); margin:0 0 12px;}
.key {display:flex; gap:16px; font-size:.85rem; font-weight:700; margin-bottom:8px;}
.key i, .dot {display:inline-block; width:12px; height:12px; border-radius:3px; margin-right:6px; vertical-align:-1px;}
.lead {display:grid; grid-auto-flow:column; grid-auto-columns:minmax(0,1fr); gap:var(--g);}
.lead .half {height:78px; display:flex; flex-direction:column; align-items:center;}
.lead .up {justify-content:flex-end; border-bottom:2px solid var(--ink);}
.lead .bar {width:min(44px,70%);}
.lead .up .bar {border-radius:4px 4px 0 0;} .lead .down .bar {border-radius:0 0 4px 4px;}
.lead .num {font-size:1.25rem; font-weight:700; line-height:1.2;}
.lead .q {text-align:center; font-size:.82rem; color:var(--mute);}
.lead .qs {text-align:center; font-size:.82rem; font-variant-numeric:tabular-nums;}
.tug {display:grid; grid-template-columns:3.4em minmax(0,1fr) minmax(0,1fr) 3.4em; gap:2px 2px; align-items:center; margin-bottom:9px;}
.tug .n {grid-column:1/-1; text-align:center; font-size:.85rem; color:var(--mute); line-height:1.3;}
.tug .v {font-family:var(--num); font-size:1.2rem; font-weight:600; line-height:1;}
.tug .v.w {font-weight:800;} .tug .v:last-child {text-align:right;}
.tug .tr {height:12px; display:flex;} .tug .tr:nth-of-type(3) {justify-content:flex-end;}
.tug .tr b {display:block; height:100%;}
.tug .l b {border-radius:4px 0 0 4px;} .tug .l {justify-content:flex-end;} .tug .r b {border-radius:0 4px 4px 0;}
.tug .dim {opacity:.38;}

/* 報告文章 */
[class*="st-key-article"] h1 {font-size:clamp(1.8rem,3.6vw,2.7rem); font-weight:900; line-height:1.22; padding:0 0 .5rem; text-wrap:balance;}
[class*="st-key-article"] h2 {font-size:1.3rem; font-weight:900; padding:1.3rem 0 .3rem;}
[class*="st-key-article"] p, [class*="st-key-article"] li {font-size:1.06rem; line-height:1.9;}
[class*="st-key-article"] {max-width:44em;}
.ck.review {background:#FFD84D; padding:0 4px; border-radius:3px;}
.verdict {display:grid; grid-template-columns:auto minmax(0,1fr); gap:16px; align-items:center; background:var(--paper); border-radius:6px; padding:16px 20px; margin-bottom:10px;}
.verdict .num {font-size:3.4rem; font-weight:800; line-height:.85; color:#1A7F4B;} .verdict.bad .num {color:#9A3412;}
.verdict b {font-size:1.05rem; font-weight:900;} .verdict div div {font-size:.88rem; color:var(--mute);}
.legend {font-size:.85rem; color:var(--mute); margin:0 0 18px; display:flex; flex-wrap:wrap; gap:4px 16px;}
.legend .ck {color:var(--ink);}
.empty {background:var(--paper); border-radius:6px; padding:clamp(24px,4vw,44px);}
.empty h2 {font-size:clamp(1.5rem,3vw,2.2rem); font-weight:900; line-height:1.25; padding:0 0 .5rem;}
.empty p {margin:0; max-width:34em; line-height:1.8;}

/* Prompt 實驗 */
.vs {display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:14px; margin:6px 0 22px;}
.vs .c {background:var(--paper); border-radius:6px; padding:18px 20px;}
.vs .num {font-size:4rem; font-weight:800; line-height:.95;} .vs .s {font-size:.88rem; color:var(--mute);}
.vs b {font-weight:900;} .vs .last {background:var(--ink); color:#fff;} .vs .last .s {color:#C9C5BF;}
@media (max-width:640px) {.vs {grid-template-columns:1fr;} .lead {--g:4px;}}
</style>"""

COURT = """<svg viewBox="0 0 1000 420" preserveAspectRatio="xMidYMid slice" fill="none" stroke="#fff" stroke-width="3" aria-hidden="true">
<path d="M500-10V430"/><circle cx="500" cy="210" r="92"/><circle cx="500" cy="210" r="30"/>
<path d="M-10 140H150V280H-10M-10 20H70A205 205 0 0 1 70 400H-10M1010 140H850V280H1010M1010 20H930A205 205 0 0 0 930 400H1010"/>
<circle cx="150" cy="210" r="60"/><circle cx="850" cy="210" r="60"/></svg>"""


def _sides(g: dict) -> tuple[dict, dict, str, str]:
    a, h = g["teams"]["away"], g["teams"]["home"]
    return a, h, *pair(a["tricode"], h["tricode"])


def _total(t: dict) -> int:
    return sum(p["score"] or 0 for p in t["score_by_period"])


def hero(g: dict) -> str:
    a, h, ca, ch = _sides(g)
    info = g["game"]
    cells = ""
    for t, other, side in ((a, h, "客場"), (h, a, "主場")):
        won = _total(t) > _total(other)
        city, nick = TEAMS.get(t["tricode"], (t["city"], t["name"]))
        tag = '<span class="tag">勝</span>' if won else ""
        cells += (f'<div class="t {"win" if won else "lose"}"><div class="city">{escape(city)}</div>'
                  f'<div class="nick">{escape(nick)}</div><div class="num">{_total(t)}</div>'
                  f'<div class="rec">{tag}{side}，戰績 {t["record_after_game"]}</div></div>')
    crowd = f"，{info['attendance']:,} 人進場" if info["attendance"] else ""
    ot = "，延長賽" if info["overtime"] else ""
    return (f'<div class="hero" style="--a:{ca};--h:{ch}"><div class="away"></div>{COURT}<div class="in">'
            f'<div class="teams">{cells}</div><div class="meta"><span>{info["game_date"]}，{info["season"]} 賽季{ot}</span>'
            f'<span>{escape(info["arena"])}{crowd}</span></div></div></div>')


def best(g: dict) -> str:
    _, _, ca, ch = _sides(g)
    played = [p for p in g["players"] if p["played"]]
    out = ""
    for key, name in (("points", "得分"), ("rebounds", "籃板"), ("assists", "助攻")):
        top = max(p[key] for p in played)
        who = [p for p in played if p[key] == top]
        names = "、".join(escape(p["name"]) for p in who[:2]) + (f" 等 {len(who)} 人" if len(who) > 2 else "")
        teams = "、".join(dict.fromkeys(zh_nick(p["team_tricode"]) for p in who))
        out += (f'<div class="c"><div class="num">{top}</div><div><div class="who">{names}</div>'
                f'<div class="what">{teams}，全場最高{name}</div></div></div>')
    return f'<div class="best"><div class="g">{out}</div></div>'


def _key(a, h, ca, ch) -> str:
    return (f'<div class="key"><span><i style="background:{ca}"></i>{zh_nick(a["tricode"])}</span>'
            f'<span><i style="background:{ch}"></i>{zh_nick(h["tricode"])}</span></div>')


def lead_chart(g: dict) -> str:
    """每節結束時的領先分數：往上是客隊領先，往下是主隊領先"""
    a, h, ca, ch = _sides(g)
    x = y = 0
    rows = []
    for i, (pa, ph) in enumerate(zip(a["score_by_period"], h["score_by_period"])):
        x, y = x + pa["score"], y + ph["score"]
        rows.append((i, x - y, pa["score"], ph["score"]))
    top = max(abs(r[1]) for r in rows) or 1
    cols = ""
    for i, d, sa, sh in rows:
        size = f"height:{max(4, abs(d) / top * 50):.0f}px"
        up = f'<span class="num">+{d}</span><div class="bar" style="{size};background:{ca}"></div>' if d > 0 else ""
        down = f'<div class="bar" style="{size};background:{ch}"></div><span class="num">+{-d}</span>' if d < 0 else ""
        if d == 0:
            up = '<span class="num">平手</span>'
        label = period_label(i).replace("延長賽", "延長")
        cols += (f'<div title="{label}單節 {sa} 比 {sh}"><div class="half up">{up}</div><div class="half down">{down}</div>'
                 f'<div class="q">{label}</div><div class="qs">{sa}:{sh}</div></div>')
    big = key_facts(g)["分差最大的一節"]
    return (f'<div class="fig"><h3>{big.replace("，", "差距最大：")}</h3>'
            f'<p class="sub">每節結束時的領先分數，下方是單節比分（客:主）</p>'
            f'{_key(a, h, ca, ch)}<div class="lead">{cols}</div></div>')


def tug_chart(g: dict) -> str:
    """兩隊數據拉鋸：長條長度為該項數據的相對大小，較佳的一方顏色較深"""
    a, h, ca, ch = _sides(g)
    s, o = (a["stats"], h["stats"]), (a["other_stats"], h["other_stats"])
    rows = [("投籃命中率", "fg_pct", s, pct, 1), ("三分命中率", "fg3_pct", s, pct, 1), ("籃板", "rebounds", s, str, 1),
            ("助攻", "assists", s, str, 1), ("失誤（越少越好）", "turnovers", s, str, -1),
            ("禁區得分", "points_in_paint", o, str, 1), ("快攻得分", "fast_break_points", o, str, 1),
            ("失誤轉換得分", "points_off_turnovers", o, str, 1), ("替補得分", "bench_points", o, str, 1)]
    html, wins, n = "", [0, 0], 0
    for name, key, src, fmt, sign in rows:
        va, vh = src[0].get(key), src[1].get(key)
        if va is None or vh is None:
            continue
        n += 1
        top = max(va, vh) or 1
        wa, wh = va * sign > vh * sign, vh * sign > va * sign
        wins[0] += wa
        wins[1] += wh
        f = (lambda v: fmt(v).rstrip("%")) if fmt is pct else fmt
        html += (f'<div class="tug"><div class="n">{name}</div><div class="v {"w" if wa else ""}">{f(va)}</div>'
                 f'<div class="tr l"><b class="{"dim" if wh else ""}" style="width:{va / top * 100:.0f}%;background:{ca}"></b></div>'
                 f'<div class="tr r"><b class="{"dim" if wa else ""}" style="width:{vh / top * 100:.0f}%;background:{ch}"></b></div>'
                 f'<div class="v {"w" if wh else ""}">{f(vh)}</div></div>')
    na, nh = zh_nick(a["tricode"]), zh_nick(h["tricode"])
    if wins[0] == wins[1]:
        title = f"{n} 項數據中，兩隊各贏 {wins[0]} 項"
    else:
        who, k = (na, wins[0]) if wins[0] > wins[1] else (nh, wins[1])
        tied = n - sum(wins)
        title = f"{n} 項數據中，{who}贏了 {k} 項" + (f"，{tied} 項平手" if tied else "")
    return (f'<div class="fig"><h3>{title}</h3><p class="sub">命中率單位為 %，顏色較深的一方表現較好</p>'
            f'{_key(a, h, ca, ch)}{html}</div>')


def verdict(check: dict) -> str:
    if check["review"]:
        return (f'<div class="verdict bad"><div class="num">{check["review"]}</div><div><b>個數字待確認</b>'
                f'<div>這篇報告共有 {check["total"]} 個數字，黃底標示的與比賽數據對不上，閱讀時請留意。</div></div></div>')
    return (f'<div class="verdict"><div class="num">{check["total"]}</div><div><b>個數字都查核過了</b>'
            f'<div>沒有發現與比賽數據不符的地方，其中 {check["confirmed"]} 個確認屬於該球員或球隊。</div></div></div>')


def legend(check: dict) -> str:
    """只有出現待確認的數字時才需要說明黃底的意思"""
    if not check["review"]:
        return ""
    return '<div class="legend"><span><span class="ck review">12</span> 黃底：與比賽數據對不上，滑鼠移上去看原因</span></div>' 


def annotate(text: str, items: list[dict] | None) -> str:
    """把查核結果標在報告文字上。AI 的文字一律先跳脫，不會被當成 HTML 執行"""
    safe = lambda s: s.replace("&", "&amp;").replace("<", "&lt;").replace("$", "&#36;").replace("~", "&#126;")  # noqa: E731
    out, pos = [], 0
    for i in sorted((i for i in items or [] if i["status"] == "review"), key=lambda i: i["start"]):
        tip = escape(i["reason"] or {"confirmed": "符合比賽數據", "found": "數據中有這個數字"}.get(i["status"], ""), quote=True)
        out += [safe(text[pos:i["start"]]),
                f'<span class="ck {i["status"]}" title="{tip}">{safe(text[i["start"]:i["end"]])}</span>']
        pos = i["end"]
    return "".join(out) + safe(text[pos:])


def empty_report(style_label: str) -> str:
    return (f'<div class="empty"><h2>這場比賽的{style_label}還沒寫</h2>'
            '<p>AI 會根據這場的 Box Score 撰寫報告，寫完後逐一核對每個數字。核對不過的會請 AI 修正，仍有疑問就標成黃底。</p></div>')


def experiment_cards(exps: list[dict], versions: dict) -> str:
    cards = ""
    for v, name in versions.items():
        checks = [e["runs"][v]["check"] for e in exps]
        cards += (f'<div class="c {"last" if v == "v3" else ""}"><b>{v}　{name}</b>'
                  f'<div class="num">{sum(c["review"] for c in checks)}</div>'
                  f'<div class="s">個數字對不上，{len(exps)} 場比賽共寫了 {sum(c["total"] for c in checks)} 個數字</div></div>')
    return f'<div class="vs">{cards}</div>'
