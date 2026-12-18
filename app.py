"""NBA AI 賽後報告：選日期 → 選比賽 → 看數據 → 生成並查核 AI 報告。執行：streamlit run app.py"""

from __future__ import annotations

import json
import time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from src import nba_data, ui, usage_guard
from src import report_generator as rg
from src.prompt_builder import STYLES, VERSIONS, period_label
from src.team_names import zh_full, zh_nick

# 網頁上不要讓使用者等太久；抓不到就改用本地資料
nba_data.TIMEOUT, nba_data.MAX_ATTEMPTS, nba_data.REQUEST_INTERVAL = 12, 1, 0.6

st.set_page_config(page_title="NBA AI 賽後報告", page_icon="🏀", layout="wide")
st.markdown(ui.CSS, unsafe_allow_html=True)


@st.cache_data(ttl=900, show_spinner=False)
def games_on(day: str) -> dict:
    return nba_data.get_games_for_date(day)


@st.cache_data(ttl=900, show_spinner=False)
def get_game(game_id: str) -> dict:
    return nba_data.load_game(game_id)


def game_label(g: dict) -> str:
    ot = " 延長" if g["overtime"] else ""
    return f"{zh_nick(g['away'])} {g['away_score']} : {g['home_score']} {zh_nick(g['home'])}{ot}"


# --------------------------------------------------------------------------- #
# 側欄
# --------------------------------------------------------------------------- #
def sidebar() -> str | None:
    with st.sidebar:
        st.title("NBA AI 賽後報告")
        st.caption("AI 寫分析，程式查核每一個數字。")
        mode = st.radio("選擇方式", ["依日期", "精選比賽"], horizontal=True,
                        help="精選比賽的資料已存在本機，不需要連線到 NBA")
        game_id = None
        if mode == "依日期":
            yesterday = datetime.now(ZoneInfo("America/New_York")).date() - timedelta(days=1)
            day = st.date_input("比賽日期（美國時間）", value=yesterday,
                                min_value=date(2025, 10, 21), max_value=yesterday)
            with st.spinner("讀取比賽清單…"):
                res = games_on(day.isoformat())
            if res["source"] == "fallback":
                games_on.clear()  # 不要把失敗結果留在快取裡
                st.warning("目前連不上 NBA 資料來源，只列出已存檔的比賽。也可以改選「精選比賽」。")
            if res["games"]:
                by_id = {g["game_id"]: g for g in res["games"]}
                with st.container(key="games"):
                    game_id = st.radio(f"當日 {len(by_id)} 場比賽", list(by_id),
                                       format_func=lambda i: game_label(by_id[i]))
            else:
                st.info("這一天沒有可顯示的已結束比賽，請換一天。")
        else:
            cached = [g for g in nba_data.list_cached_games() if g["valid"]]
            done = {p.stem.rsplit("_", 1)[0] for p in rg.REPORT_DIR.glob("*.json")}
            cached.sort(key=lambda g: (g["game_id"] in done, g["date"]), reverse=True)
            by_id = {g["game_id"]: g for g in cached}
            if by_id:
                game_id = st.selectbox(
                    "已存檔的比賽", list(by_id),
                    format_func=lambda i: f"{by_id[i]['date'][5:]}　{game_label(by_id[i])}{'　有報告' if i in done else ''}",
                    help="標示「有報告」的比賽可以直接閱讀 AI 報告")
        st.divider()
        st.text_input("存取碼", type="password", key="code", help="生成新報告才需要；閱讀已生成的報告不用")
        st.caption(f"今日還可生成 {usage_guard.remaining()} / {usage_guard.daily_limit()} 份")
    return game_id


# --------------------------------------------------------------------------- #
# 比賽數據
# --------------------------------------------------------------------------- #
def html(x: str):
    st.markdown(x, unsafe_allow_html=True)


def show_stats(g: dict):
    a, h = g["teams"]["away"], g["teams"]["home"]
    c1, c2 = st.columns(2, gap="large")
    with c1:
        html(ui.lead_chart(g))
        st.dataframe(pd.DataFrame(
            [[zh_nick(t["tricode"]), *(p["score"] for p in t["score_by_period"]),
              sum(p["score"] for p in t["score_by_period"])] for t in (a, h)],
            columns=["球隊", *(period_label(i) for i in range(len(a["score_by_period"]))), "總分"]),
            hide_index=True, width="stretch")
    with c2:
        html(ui.tug_chart(g))
    st.subheader("球員數據")
    for tab, t in zip(st.tabs([zh_full(a["tricode"]), zh_full(h["tricode"])]), (a, h)):
        ps = [p for p in g["players"] if p["team_id"] == t["team_id"]]
        played = sorted((p for p in ps if p["played"]), key=lambda p: (-p["points"], -p["minutes"]))
        tab.dataframe(pd.DataFrame([{
            "球員": p["name"], "先發": "●" if p["starter"] else "", "時間": round(p["minutes"]),
            "得分": p["points"], "籃板": p["rebounds"], "助攻": p["assists"],
            "三分": f"{p['fg3m']}-{p['fg3a']}", "投籃": f"{p['fgm']}-{p['fga']}", "罰球": f"{p['ftm']}-{p['fta']}",
            "抄截": p["steals"], "阻攻": p["blocks"], "失誤": p["turnovers"], "+/-": p["plus_minus"],
        } for p in played]), hide_index=True, width="stretch", height=36 * len(played) + 40)
        dnp = [p["name"] for p in ps if not p["played"]]
        if dnp:
            tab.caption("未上場：" + "、".join(dnp))


# --------------------------------------------------------------------------- #
# AI 報告
# --------------------------------------------------------------------------- #
def show_check(check: dict):
    with st.expander("查看查核明細"):
        zh = {"review": "待確認", "found": "對象未判定", "confirmed": "符合"}
        items = sorted(check["items"], key=lambda i: list(zh).index(i["status"]))
        st.dataframe(pd.DataFrame([{"結果": zh[i["status"]], "數字": i["number"], "出現在": i["context"],
                                    "說明": i["reason"]} for i in items]), hide_index=True, width="stretch")
        st.caption("查核範圍是報告中的阿拉伯數字，不包含中文數字，也不判斷文字推論是否合理。")


def generate_clicked(g: dict, style: str):
    if not usage_guard.check_code(st.session_state.get("code", "")):
        time.sleep(1)  # 拖慢連續猜測存取碼
        st.error("請先在左側輸入正確的存取碼，才能生成新報告。")
        return
    if not rg.has_key():
        st.error("尚未設定 OpenAI 金鑰。")
        return
    if not usage_guard.consume():
        st.error("今天的生成次數已用完，請明天再試，或閱讀已生成的報告。")
        return
    try:
        with st.spinner("AI 撰寫並查核數字中，約需 10 到 40 秒…"):
            rg.save_report(rg.generate(g, style))
    except rg.ReportError as e:
        st.error(str(e))
        return
    st.rerun()


def show_report(g: dict):
    if not g["validation"]["all_passed"]:
        st.warning("這場比賽的 Box Score 與官方比分不一致，數據可能還在更正，因此暫時不生成報告。")
        return
    gid = g["game"]["game_id"]
    style = st.segmented_control("報告風格", list(STYLES), default="newbie", key=f"style_{gid}",
                                 format_func=lambda s: STYLES[s]["label"]) or "newbie"
    st.caption(STYLES[style]["desc"])
    report = rg.load_report(gid, style, g)
    main_col, side_col = st.columns([1.75, 1], gap="large")
    with side_col:
        html(ui.lead_chart(g))
        html(ui.tug_chart(g))
    with main_col:
        if report is None:
            html(ui.empty_report(STYLES[style]["label"]))
            st.write("")
            if st.button("生成 AI 報告", type="primary"):
                generate_clicked(g, style)
            return
        html(ui.verdict(report["check"]))
        html(ui.legend(report["check"]))
        with st.container(key="article"):
            html(ui.annotate(report["text"], report["check"]["items"]))
        st.write("")
        show_check(report["check"])
        if report.get("draft"):
            bad = [i for i in report["draft"]["check"]["items"] if i["status"] == "review"]
            with st.expander(f"AI 初稿有 {len(bad)} 個數字待確認，已自動修正一次"):
                for i in bad:
                    html(ui.annotate(f"- …{i['context']}…（{i['reason']}）", None))
        c1, c2, _ = st.columns([1, 1, 2])
        c1.download_button("下載報告", report["text"], file_name=f"{gid}_{style}.md", mime="text/markdown")
        if c2.button("重新生成"):
            generate_clicked(g, style)
        st.caption(f"{report['model']} 於 {report['created_at'][:10]} 撰寫，"
                   f"使用 {report['usage']['input'] + report['usage']['output']:,} tokens")


# --------------------------------------------------------------------------- #
# Prompt 實驗
# --------------------------------------------------------------------------- #
def show_experiments():
    st.subheader("同一場比賽，三種引導方式")
    st.write("Box Score 輸入完全相同，只改變 prompt，看 AI 會寫出多少對不上數據的數字。這裡都是未經自動修正的初稿。")
    files = sorted(rg.EXP_DIR.glob("*.json"))
    if not files:
        st.info("還沒有實驗結果。")
        return
    exps = [json.loads(p.read_text()) for p in files]
    models = sorted({e["model"] for e in exps}, reverse=True)
    model = st.segmented_control("模型", models, default=models[0], key="exp_model") or models[0]
    exps = [e for e in exps if e["model"] == model]
    html(ui.experiment_cards(exps, VERSIONS))
    by_id = {e["game_id"]: e for e in exps}
    # key 帶上模型名稱，切換模型時選單才會跟著換成該模型的文章
    e = by_id[st.selectbox("閱讀原文", list(by_id), key=f"exp_{model}", format_func=lambda i: by_id[i]["title"])]
    for tab, v in zip(st.tabs([f"{v} 原文" for v in VERSIONS]), VERSIONS):
        with tab:
            html(ui.legend(e["runs"][v]["check"]))
            with st.container(key=f"article_{v}"):
                html(ui.annotate(e["runs"][v]["text"], e["runs"][v]["check"]["items"]))


def main():
    game_id = sidebar()
    g = None
    if game_id:
        try:
            with st.spinner("讀取比賽數據…"):
                g = get_game(game_id)
        except Exception:
            with st.container(key="body"):
                st.error("抓不到這場比賽的數據。請稍後再試，或改選左側的「精選比賽」。")
            return
        html(ui.hero(g) + (ui.best(g) if g["validation"]["all_passed"] else ""))
    with st.container(key="body"):
        page = st.segmented_control("頁面", ["AI 報告", "比賽數據", "Prompt 實驗"], default="AI 報告",
                                    key="page", label_visibility="collapsed") or "AI 報告"
        if page == "Prompt 實驗":
            show_experiments()
        elif g is None:
            st.info("請先在左側選擇一場比賽。")
        elif page == "AI 報告":
            show_report(g)
        elif g["validation"]["all_passed"]:
            show_stats(g)
        else:
            st.warning("Box Score 尚未完整，暫不顯示數據，避免呈現錯誤資訊。")


main()
