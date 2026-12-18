"""
批次抓取指定日期的已結束比賽，存成原始 JSON 與整理後 JSON。
沿用 src/nba_data.py 的 call_endpoint（有限重試）與 build_game（統一格式＋驗證）。

用法：python scripts/fetch_games.py 2026-11-11 2026-11-05 2026-10-21:4
      日期後加 :N 表示該日只抓前 N 場
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src import nba_data as m  # noqa: E402
from nba_api.stats.endpoints import scoreboardv3  # noqa: E402


def main(args):
    m.PROC_DIR.mkdir(parents=True, exist_ok=True)
    results = []
    for arg in args:
        date, _, n = arg.partition(":")
        sb = m.call_endpoint(scoreboardv3.ScoreboardV3, f"scoreboard {date}", game_date=date)
        m.save_raw(sb, f"scoreboard_{date}.json")
        gh = m.frames(sb)["GameHeader"]
        ids = [g for g, s in zip(gh["gameId"], gh["gameStatusText"]) if s.startswith("Final")]
        if n:
            ids = ids[: int(n)]
        print(f"[{date}] {len(ids)} final games")
        for gid in ids:
            try:
                game = m.build_game(gid)
                (m.PROC_DIR / f"{gid}.json").write_text(json.dumps(game, ensure_ascii=False, indent=2))
                v = game["validation"]
                status = "PASS" if v["all_passed"] else f"FAIL {v['failed']}"
                print(f"  {game['result']['final_score_text']:<22} {game['game']['status']:<9} {status}")
                results.append((gid, v["all_passed"]))
            except Exception as e:
                print(f"  [ERROR] {gid}: {e}")
                results.append((gid, False))
    fails = [r for r in m.request_log if not r["ok"]]
    print(f"games={len(results)} passed={sum(ok for _, ok in results)} "
          f"requests={len(m.request_log)} failed_requests={len(fails)}")
    for f in fails:
        print("  ", f)


if __name__ == "__main__":
    main(sys.argv[1:])
