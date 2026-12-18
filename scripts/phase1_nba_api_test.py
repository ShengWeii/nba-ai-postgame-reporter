"""
Phase 1：nba_api 可行性驗證腳本

只做資料來源驗證：
  1. 依日期查詢比賽清單 (ScoreboardV3)
  2. 取得 Game ID
  3. 取得最終比分 / 比賽資訊 (BoxScoreSummaryV3)
  4. 取得兩隊 Box Score 與球員個人數據 (BoxScoreTraditionalV3)
  5. 資料完整性驗證，並儲存原始 JSON 與整理後 JSON

請求策略：每次請求 timeout=30s，最多嘗試 2 次（不無限重試），請求間隔 1.5s。
所有請求結果（成功/失敗、耗時、錯誤類型）記錄於 data/request_log.json。
"""

from __future__ import annotations

import json
import sys
import time
from importlib.metadata import version
from pathlib import Path

import pandas as pd
from nba_api.stats.endpoints import scoreboardv3

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src.nba_data import (  # noqa: E402
    PROC_DIR, build_game, call_endpoint, frames, request_log, save_raw,
)

LOG_PATH = ROOT / "data" / "request_log.json"

# 2025-26 例行賽已結束的日期（含 ScoreboardV2 已知有問題的 10/22–12/25 區間）
TEST_DATES = ["2025-11-20", "2026-01-15", "2026-03-10"]


# --------------------------------------------------------------------------- #
# Step 2-1/2-2：依日期取得比賽清單與 Game ID
# --------------------------------------------------------------------------- #
def pick_games() -> tuple[list[dict], dict]:
    picked, schedule = [], {}
    ot_candidate = None
    for d in TEST_DATES:
        print(f"[Scoreboard] {d}")
        sb = call_endpoint(scoreboardv3.ScoreboardV3, f"scoreboard {d}", game_date=d)
        save_raw(sb, f"scoreboard_{d}.json")
        f = frames(sb)
        gh, ls = f["GameHeader"], f["LineScore"]
        games = []
        for _, g in gh.iterrows():
            teams = ls[ls["gameId"] == g["gameId"]]
            games.append({
                "game_id": g["gameId"],
                "status": g["gameStatusText"],
                "period": int(g["period"]),
                "matchup": " vs ".join(f"{t.teamTricode} {t.score}" for t in teams.itertuples()),
            })
        schedule[d] = games
        print(f"  {len(games)} games: " + ", ".join(x["game_id"] for x in games))
        finals = [x for x in games if x["status"].startswith("Final")]
        if finals:
            picked.append({"date": d, **finals[0]})
        if ot_candidate is None:
            ot = [x for x in finals if x["period"] > 4 and x is not finals[0]]
            if ot:
                ot_candidate = {"date": d, **ot[0]}
    if ot_candidate:
        picked.append(ot_candidate)
    return picked, schedule


def main():
    t_start = time.time()
    PROC_DIR.mkdir(parents=True, exist_ok=True)
    picked, schedule = pick_games()
    summary = {"python": sys.version.split()[0], "nba_api": version("nba_api"),
               "pandas": pd.__version__, "schedule": schedule, "games": []}
    for gm in picked:
        try:
            game = build_game(gm["game_id"])
            (PROC_DIR / f"{gm['game_id']}.json").write_text(
                json.dumps(game, ensure_ascii=False, indent=2))
            v = game["validation"]
            print(f"  {game['result']['final_score_text']}  periods={game['game']['periods']}  "
                  f"winner={game['result']['winner']}  validation={'PASS' if v['all_passed'] else 'FAIL ' + str(v['failed'])}")
            summary["games"].append({"game_id": gm["game_id"], "date": gm["date"], "ok": True,
                                     "result": game["result"], "validation": v})
        except Exception as e:
            print(f"  [ERROR] {gm['game_id']}: {e}")
            summary["games"].append({"game_id": gm["game_id"], "date": gm["date"], "ok": False, "error": str(e)})

    ok = [r for r in request_log if r["ok"]]
    summary["requests"] = {
        "total_attempts": len(request_log), "succeeded": len(ok),
        "failed": len(request_log) - len(ok),
        "avg_seconds": round(sum(r["seconds"] for r in ok) / max(len(ok), 1), 2),
        "max_seconds": max((r["seconds"] for r in ok), default=None),
        "errors": [r for r in request_log if not r["ok"]],
    }
    summary["elapsed_seconds"] = round(time.time() - t_start, 1)
    LOG_PATH.write_text(json.dumps(request_log, ensure_ascii=False, indent=2))
    (ROOT / "data" / "phase1_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print(json.dumps(summary["requests"], indent=2))


if __name__ == "__main__":
    main()
