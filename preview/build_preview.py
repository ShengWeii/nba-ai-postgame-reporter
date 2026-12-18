"""
產生靜態 UI 預覽頁 preview/ui_preview.html

所有數字皆讀自 data/processed/*.json（nba_api 實際回傳資料），不手動輸入。
AI 報告區只顯示段落結構，尚未串接 OpenAI。

用法：python preview/build_preview.py
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROC_DIR = ROOT / "data" / "processed"
OUT = Path(__file__).resolve().parent / "ui_preview.html"

TEAM_ZH = {
    "ATL": "亞特蘭大老鷹", "BOS": "波士頓塞爾提克", "BKN": "布魯克林籃網", "CHA": "夏洛特黃蜂",
    "CHI": "芝加哥公牛", "CLE": "克里夫蘭騎士", "DAL": "達拉斯獨行俠", "DEN": "丹佛金塊",
    "DET": "底特律活塞", "GSW": "金州勇士", "HOU": "休士頓火箭", "IND": "印第安納溜馬",
    "LAC": "洛杉磯快艇", "LAL": "洛杉磯湖人", "MEM": "曼菲斯灰熊", "MIA": "邁阿密熱火",
    "MIL": "密爾瓦基公鹿", "MIN": "明尼蘇達灰狼", "NOP": "紐奧良鵜鶘", "NYK": "紐約尼克",
    "OKC": "奧克拉荷馬雷霆", "ORL": "奧蘭多魔術", "PHI": "費城76人", "PHX": "鳳凰城太陽",
    "POR": "波特蘭拓荒者", "SAC": "沙加緬度國王", "SAS": "聖安東尼奧馬刺", "TOR": "多倫多暴龍",
    "UTA": "猶他爵士", "WAS": "華盛頓巫師",
}


def slim(g: dict) -> dict:
    """只保留畫面需要的欄位"""
    teams = {}
    for side, t in g["teams"].items():
        teams[side] = {
            "tricode": t["tricode"], "zh": TEAM_ZH.get(t["tricode"], t["name"]),
            "en": f"{t['city']} {t['name']}", "record": t["record_after_game"],
            "periods": t["score_by_period"], "stats": t["stats"], "other": t["other_stats"],
            "team_id": t["team_id"],
            # 官方摘要（BoxScoreSummary）逐節比分加總，Box Score 不完整時以此為準
            "summary_score": sum(p["score"] or 0 for p in t["score_by_period"]),
        }
    return {
        "game": g["game"], "result": g["result"], "teams": teams,
        "players": g["players"],
        "valid": g["validation"]["all_passed"], "failed": g["validation"]["failed"],
    }


def main():
    games = [slim(json.loads(p.read_text())) for p in sorted(PROC_DIR.glob("*.json"))]
    games.sort(key=lambda x: (x["game"]["game_date"], x["game"]["game_id"]), reverse=True)
    payload = json.dumps(games, ensure_ascii=False).replace("</", "<\\/")
    html = TEMPLATE.replace("__DATA__", payload)
    OUT.write_text(html)
    print(f"wrote {OUT} ({len(games)} games, {OUT.stat().st_size // 1024} KB)")
    for g in games:
        r = g["result"]
        print(f"  {g['game']['game_date']}  {g['game']['game_id']}  {r['final_score_text']:<22} "
              f"{'OK' if g['valid'] else 'INVALID ' + ','.join(g['failed'])}")


TEMPLATE = r"""<!doctype html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>NBA AI 賽後報告</title>
<style>
:root {
  --bg: #f6f7f9; --panel: #ffffff; --text: #1b1f24; --muted: #5f6b7a; --line: #e3e7ec;
  --accent: #c8102e; --accent-soft: #fdecef; --win: #1a7f4b; --win-soft: #e6f4ec;
  --warn: #9a6700; --warn-soft: #fff4d6; --chip: #eef1f4; --shadow: 0 1px 2px rgba(16,24,40,.06);
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    --bg: #0f1216; --panel: #171b21; --text: #e7eaee; --muted: #98a2b0; --line: #2a3038;
    --accent: #ff5a6e; --accent-soft: #3a1a20; --win: #4cc38a; --win-soft: #15291f;
    --warn: #e3b341; --warn-soft: #2e2510; --chip: #222831; --shadow: none;
  }
}
:root[data-theme="dark"] {
  --bg: #0f1216; --panel: #171b21; --text: #e7eaee; --muted: #98a2b0; --line: #2a3038;
  --accent: #ff5a6e; --accent-soft: #3a1a20; --win: #4cc38a; --win-soft: #15291f;
  --warn: #e3b341; --warn-soft: #2e2510; --chip: #222831; --shadow: none;
}
* { box-sizing: border-box; }
body {
  margin: 0; background: var(--bg); color: var(--text);
  font: 15px/1.6 -apple-system, BlinkMacSystemFont, "PingFang TC", "Noto Sans TC", "Microsoft JhengHei", sans-serif;
}
.layout { display: grid; grid-template-columns: 290px minmax(0, 1fr); min-height: 100vh; }
aside { background: var(--panel); border-right: 1px solid var(--line); padding: 24px 20px; }
main { padding: 28px 36px 64px; max-width: 1000px; width: 100%; }
.brand { font-weight: 700; font-size: 18px; margin-bottom: 4px; }
.brand span { color: var(--accent); }
.sub { color: var(--muted); font-size: 13px; margin-bottom: 24px; }
label { display: block; font-size: 13px; font-weight: 600; color: var(--muted); margin: 18px 0 6px; }
select, input {
  width: 100%; padding: 9px 10px; border: 1px solid var(--line); border-radius: 8px;
  background: var(--bg); color: var(--text); font: inherit;
}
.game-list { display: flex; flex-direction: column; gap: 6px; }
.game-btn {
  text-align: left; padding: 9px 11px; border: 1px solid var(--line); border-radius: 8px;
  background: var(--bg); color: var(--text); font: inherit; font-size: 14px; cursor: pointer;
  display: flex; justify-content: space-between; gap: 8px; align-items: center;
}
.game-btn:hover { border-color: var(--muted); }
.game-btn.active { border-color: var(--accent); background: var(--accent-soft); }
.game-btn .tag { font-size: 11px; color: var(--muted); }
.game-btn .bad { color: var(--warn); }
.hint { font-size: 12px; color: var(--muted); margin-top: 6px; }
.quota { font-size: 12px; color: var(--muted); margin-top: 6px; display: flex; justify-content: space-between; }

.banner {
  background: var(--chip); border-radius: 8px; padding: 10px 14px; font-size: 13px; color: var(--muted);
  margin-bottom: 20px;
}
.banner.warn { background: var(--warn-soft); color: var(--warn); }
.meta { color: var(--muted); font-size: 13px; margin-bottom: 10px; }
.card { background: var(--panel); border: 1px solid var(--line); border-radius: 12px; padding: 20px 22px; box-shadow: var(--shadow); margin-bottom: 22px; }
h2 { font-size: 16px; margin: 0 0 14px; }
.score-row { display: grid; grid-template-columns: minmax(0,1fr) auto; align-items: center; padding: 10px 0; gap: 12px; }
.score-row + .score-row { border-top: 1px solid var(--line); }
.team-name { font-size: 18px; font-weight: 600; }
.team-sub { font-size: 13px; color: var(--muted); }
.score { font-size: 34px; font-weight: 700; font-variant-numeric: tabular-nums; }
.score-row.lose .score, .score-row.lose .team-name { color: var(--muted); font-weight: 500; }
.badge { display: inline-block; font-size: 11px; font-weight: 700; padding: 2px 8px; border-radius: 999px; margin-left: 8px; vertical-align: middle; }
.badge.win { background: var(--win-soft); color: var(--win); }
.badge.status { background: var(--chip); color: var(--muted); }

.tbl-wrap { overflow-x: auto; }
table { border-collapse: collapse; width: 100%; font-variant-numeric: tabular-nums; }
th, td { padding: 8px 10px; text-align: right; border-bottom: 1px solid var(--line); white-space: nowrap; }
th { font-size: 12px; color: var(--muted); font-weight: 600; }
th:first-child, td:first-child { text-align: left; }
td.lead { font-weight: 700; }
tr:last-child td { border-bottom: none; }
.cmp td:nth-child(2), .cmp th:nth-child(2) { text-align: center; color: var(--muted); font-size: 13px; }
.cmp td:first-child, .cmp td:last-child { width: 30%; }
.cmp td:last-child, .cmp th:last-child { text-align: right; }
.cmp td:first-child, .cmp th:first-child { text-align: left; }

.tabs { display: flex; gap: 6px; margin-bottom: 12px; flex-wrap: wrap; }
.tab { border: 1px solid var(--line); background: var(--bg); color: var(--text); padding: 6px 14px; border-radius: 999px; font: inherit; font-size: 14px; cursor: pointer; }
.tab.active { background: var(--text); color: var(--panel); border-color: var(--text); }
.starter { font-size: 11px; color: var(--accent); margin-left: 6px; }
.dnp { font-size: 13px; color: var(--muted); margin-top: 10px; }

.report h3 { font-size: 15px; margin: 18px 0 6px; }
.ph { height: 10px; background: var(--chip); border-radius: 4px; margin: 8px 0; }
.btns { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 8px; }
button.primary { background: var(--accent); color: #fff; border: none; padding: 9px 18px; border-radius: 8px; font: inherit; font-weight: 600; }
button.ghost { background: transparent; color: var(--muted); border: 1px solid var(--line); padding: 9px 14px; border-radius: 8px; font: inherit; }
button:disabled { opacity: .5; cursor: not-allowed; }
details { margin-top: 16px; font-size: 13px; color: var(--muted); }
.theme-toggle { margin-top: 28px; background: none; border: 1px solid var(--line); color: var(--muted); border-radius: 8px; padding: 6px 10px; font: inherit; font-size: 12px; cursor: pointer; }

@media (max-width: 820px) {
  .layout { grid-template-columns: minmax(0, 1fr); }
  aside { border-right: none; border-bottom: 1px solid var(--line); padding: 18px 16px; }
  main { padding: 20px 16px 48px; }
  .game-list { max-height: 240px; overflow-y: auto; }
  .score { font-size: 28px; }
  .team-name { font-size: 16px; }
}
</style>
</head>
<body>
<div class="layout">
  <aside>
    <div class="brand">🏀 NBA <span>AI</span> 賽後報告</div>
    <div class="sub">選擇日期與比賽，生成繁體中文賽後分析</div>

    <label for="date">📅 比賽日期</label>
    <select id="date"></select>
    <div class="hint">只列出已結束（Final）的比賽，最晚到昨天</div>

    <label>🏟 當日比賽</label>
    <div class="game-list" id="games"></div>

    <label for="code">🔑 存取碼（生成新報告用）</label>
    <input id="code" type="password" placeholder="輸入存取碼" disabled>
    <div class="quota"><span>今日剩餘生成次數</span><span>20 / 20</span></div>
    <div class="hint">預覽版僅示意，尚未啟用</div>

    <button class="theme-toggle" id="theme">切換深色／淺色</button>
  </aside>

  <main id="main"></main>
</div>

<script>
const GAMES = __DATA__;

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const pct = (v) => (v == null ? "—" : (v * 100).toFixed(1) + "%");
const mins = (m) => { const mm = Math.floor(m); const ss = Math.round((m - mm) * 60); return mm + ":" + String(ss).padStart(2, "0"); };
const seasonOf = (g) => g.game.season;
// 驗證未通過時，比分改用官方摘要的逐節加總
const pts = (g, side) => (g.valid ? g.teams[side].stats.points : g.teams[side].summary_score);
const winnerOf = (g) => (pts(g, "away") > pts(g, "home") ? g.teams.away.tricode : g.teams.home.tricode);

let state = { date: null, gameId: null, tab: "away" };

function dates() {
  return [...new Set(GAMES.map((g) => g.game.game_date))].sort().reverse();
}

function renderDates() {
  const sel = $("#date");
  const bySeason = {};
  dates().forEach((d) => {
    const s = seasonOf(GAMES.find((g) => g.game.game_date === d));
    (bySeason[s] = bySeason[s] || []).push(d);
  });
  sel.innerHTML = Object.keys(bySeason).sort().reverse().map((s) =>
    `<optgroup label="${s} 賽季">` + bySeason[s].map((d) => `<option value="${d}">${d}</option>`).join("") + "</optgroup>"
  ).join("");
  sel.value = state.date;
  sel.onchange = () => { state.date = sel.value; state.gameId = null; render(); };
}

function renderGames() {
  const list = GAMES.filter((g) => g.game.game_date === state.date);
  if (!state.gameId) state.gameId = list[0].game.game_id;
  $("#games").innerHTML = list.map((g) => {
    const r = g.result;
    const ot = g.game.overtime ? " (OT)" : "";
    const tag = g.valid ? `<span class="tag">${ot.trim()}</span>` : `<span class="tag bad">⚠ 資料異常</span>`;
    return `<button class="game-btn ${g.game.game_id === state.gameId ? "active" : ""}" data-id="${g.game.game_id}">
      <span>${r.away_team} ${pts(g, "away")} @ ${r.home_team} ${pts(g, "home")}</span>${tag}</button>`;
  }).join("");
  document.querySelectorAll(".game-btn").forEach((b) => b.onclick = () => { state.gameId = b.dataset.id; state.tab = "away"; render(); });
}

function scoreRow(g, side, isWin) {
  const t = g.teams[side];
  return `<div class="score-row ${isWin ? "win" : "lose"}">
    <div><div class="team-name">${esc(t.zh)} <span class="team-sub">${t.tricode}</span>${isWin ? '<span class="badge win">勝</span>' : ""}</div>
    <div class="team-sub">${esc(t.en)} · 戰績 ${t.record}</div></div>
    <div class="score">${pts(g, side)}</div></div>`;
}

function lineScore(g) {
  const a = g.teams.away, h = g.teams.home;
  const heads = a.periods.map((p, i) => (i < 4 ? "Q" + (i + 1) : "OT" + (a.periods.length > 5 ? i - 3 : "")));
  const row = (t) => `<tr><td><b>${t.tricode}</b></td>${t.periods.map((p) => `<td>${p.score ?? "—"}</td>`).join("")}<td class="lead">${t.periods.reduce((s, p) => s + (p.score || 0), 0)}</td></tr>`;
  return `<div class="tbl-wrap"><table><thead><tr><th></th>${heads.map((x) => `<th>${x}</th>`).join("")}<th>總分</th></tr></thead>
    <tbody>${row(a)}${row(h)}</tbody></table></div>`;
}

function compare(g) {
  const a = g.teams.away, h = g.teams.home;
  const rows = [
    ["籃板", (t) => t.stats.rebounds, true],
    ["助攻", (t) => t.stats.assists, true],
    ["失誤", (t) => t.stats.turnovers, false],
    ["投籃命中率 FG%", (t) => t.stats.fg_pct, true, pct],
    ["三分命中率 3P%", (t) => t.stats.fg3_pct, true, pct],
    ["三分命中 / 出手", (t) => t.stats.fg3m, true, (v, t) => `${t.stats.fg3m} / ${t.stats.fg3a}`],
    ["罰球命中率 FT%", (t) => t.stats.ft_pct, true, pct],
    ["抄截", (t) => t.stats.steals, true],
    ["阻攻", (t) => t.stats.blocks, true],
    ["禁區得分", (t) => t.other.points_in_paint, true],
    ["快攻得分", (t) => t.other.fast_break_points, true],
    ["失誤轉換得分", (t) => t.other.points_off_turnovers, true],
    ["替補得分", (t) => t.other.bench_points, true],
    ["最大領先", (t) => t.other.biggest_lead, true],
  ];
  const body = rows.map(([label, f, higher, fmt]) => {
    const va = f(a), vh = f(h);
    const show = (v, t) => (fmt ? fmt(v, t) : v ?? "—");
    const la = va != null && vh != null && (higher ? va > vh : va < vh);
    const lh = va != null && vh != null && (higher ? vh > va : vh < va);
    return `<tr><td class="${la ? "lead" : ""}">${show(va, a)}</td><td>${label}</td><td class="${lh ? "lead" : ""}">${show(vh, h)}</td></tr>`;
  }).join("");
  return `<div class="tbl-wrap"><table class="cmp"><thead><tr><th>${a.tricode}（客）</th><th></th><th>${h.tricode}（主）</th></tr></thead>
    <tbody>${body}</tbody></table></div>
    <div class="hint">粗體為該項表現較佳的一方（失誤以較少者為佳）</div>`;
}

function players(g) {
  const t = g.teams[state.tab];
  const ps = g.players.filter((p) => p.team_id === t.team_id);
  const played = ps.filter((p) => p.played).sort((x, y) => y.points - x.points || y.minutes - x.minutes);
  const dnp = ps.filter((p) => !p.played);
  const tabs = ["away", "home"].map((s) => `<button class="tab ${s === state.tab ? "active" : ""}" data-tab="${s}">${g.teams[s].tricode} ${esc(g.teams[s].zh)}</button>`).join("");
  const rows = played.map((p) => `<tr><td>${esc(p.name)}${p.starter ? '<span class="starter">先發</span>' : ""}</td>
    <td>${mins(p.minutes)}</td><td class="lead">${p.points}</td><td>${p.rebounds}</td><td>${p.assists}</td>
    <td>${p.fg3m}-${p.fg3a}</td><td>${p.fgm}-${p.fga}</td><td>${p.ftm}-${p.fta}</td>
    <td>${p.steals}</td><td>${p.blocks}</td><td>${p.turnovers}</td><td>${p.plus_minus > 0 ? "+" : ""}${p.plus_minus}</td></tr>`).join("");
  return `<div class="tabs">${tabs}</div>
    <div class="tbl-wrap"><table><thead><tr><th>球員</th><th>時間</th><th>得分</th><th>籃板</th><th>助攻</th><th>三分</th><th>投籃</th><th>罰球</th><th>抄截</th><th>阻攻</th><th>失誤</th><th>+/-</th></tr></thead>
    <tbody>${rows}</tbody></table></div>
    ${dnp.length ? `<div class="dnp">未上場：${dnp.map((p) => `${esc(p.name)}（${esc(p.dnp_reason || "DNP")}）`).join("、")}</div>` : ""}`;
}

function report(g) {
  const sections = ["賽事總結", "勝負關鍵（3 點）", "關鍵球員", "數據亮點", "結語"];
  const ph = (n) => Array.from({ length: n }, (_, i) => `<div class="ph" style="width:${92 - i * 11}%"></div>`).join("");
  const disabled = !g.valid;
  return `<div class="btns">
      <button class="primary" disabled>✨ 生成 AI 報告</button>
      <button class="ghost" disabled>⬇ 下載 .md</button>
      <button class="ghost" disabled>🔄 重新生成</button>
    </div>
    <div class="hint">${disabled
      ? "⚠ 這場比賽的資料未通過驗證，正式版將不允許生成報告，避免 AI 根據錯誤數據撰寫。"
      : "預覽版：尚未串接 OpenAI，以下只顯示報告的段落結構，不顯示虛構內容。已生成過的報告會直接顯示，不再花費額度。"}</div>
    <div class="report">
      <h3 style="color:var(--muted)">（標題由 AI 生成）</h3>${ph(1)}
      ${sections.map((s) => `<h3>${s}</h3>${ph(3)}`).join("")}
    </div>
    <details><summary>🔍 數字查核（正式版功能）</summary>
      報告生成後，系統會擷取報告中出現的所有數字，逐一比對上方的比賽數據；找不到來源的數字會標示為「待確認」，用來檢查 AI 是否捏造數據。
    </details>`;
}

function render() {
  renderDates();
  renderGames();
  const g = GAMES.find((x) => x.game.game_id === state.gameId);
  const r = g.result, a = g.teams.away, h = g.teams.home;
  const status = g.game.overtime ? "FINAL / OT" : "FINAL";
  $("#main").innerHTML = `
    <div class="banner">👀 UI 預覽版 · 比賽數據為 nba_api 實際回傳資料（${g.game.season} 賽季）· AI 報告尚未串接</div>
    ${g.valid ? "" : `<div class="banner warn">⚠ 資料驗證未通過：Box Score 與官方最終比分不一致。NBA 官方數據可能仍在更新中，正式版會稍後重新抓取。比分以官方比賽摘要為準。</div>`}
    <div class="meta">${g.game.game_date} · ${g.game.season_type === "Regular Season" ? "例行賽" : esc(g.game.season_type)} · ${esc(g.game.arena)} · 觀眾 ${g.game.attendance?.toLocaleString() ?? "—"} · Game ID ${g.game.game_id}</div>
    <div class="card">
      <div style="margin-bottom:4px"><span class="badge status" style="margin-left:0">${status}</span></div>
      ${scoreRow(g, "away", winnerOf(g) === a.tricode)}
      ${scoreRow(g, "home", winnerOf(g) === h.tricode)}
      <div class="team-sub" style="margin-top:6px">${esc(a.zh)}（客）@ ${esc(h.zh)}（主）· 分差 ${Math.abs(pts(g, "away") - pts(g, "home"))} 分</div>
    </div>
    <div class="card"><h2>逐節比分</h2>${lineScore(g)}</div>
    ${g.valid ? `<div class="card"><h2>兩隊數據對照</h2>${compare(g)}</div>
    <div class="card"><h2>球員數據</h2>${players(g)}</div>`
    : `<div class="card"><h2>兩隊數據 / 球員數據</h2><div class="hint">Box Score 尚未完整（目前僅 ${g.teams.away.tricode} ${g.teams.away.stats.points} : ${g.teams.home.tricode} ${g.teams.home.stats.points}），暫不顯示，避免呈現錯誤數據。</div></div>`}
    <div class="card"><h2>📝 AI 賽後分析報告</h2>${report(g)}</div>`;
  document.querySelectorAll(".tab").forEach((b) => b.onclick = () => { state.tab = b.dataset.tab; render(); });
}

$("#theme").onclick = () => {
  const root = document.documentElement;
  const dark = root.dataset.theme ? root.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
  root.dataset.theme = dark ? "light" : "dark";
};

state.date = dates()[0];
render();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
