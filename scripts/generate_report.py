"""
在本機生成報告並存到 data/reports/（已生成過的會跳過，加 --force 重新生成）。

用法：python scripts/generate_report.py 0022500266 0022600223 [--style newbie|analyst|both] [--force]
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src import report_generator as rg  # noqa: E402
from src.nba_data import load_game  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("game_ids", nargs="+")
ap.add_argument("--style", choices=["newbie", "analyst", "both"], default="both")
ap.add_argument("--force", action="store_true")
args = ap.parse_args()

total = 0.0
for gid in args.game_ids:
    game = load_game(gid)
    for style in (["newbie", "analyst"] if args.style == "both" else [args.style]):
        if rg.load_report(gid, style) and not args.force:
            print(f"{gid} {style}: 已有報告，略過")
            continue
        try:
            r = rg.generate(game, style)
        except rg.ReportError as e:
            print(f"{gid} {style}: 失敗 - {e}")
            continue
        rg.save_report(r)
        c, total = r["check"], total + (r["cost_usd"] or 0)
        fixed = f"（初稿待確認 {r['draft']['check']['review']}，已修正）" if r["draft"] else ""
        print(f"{gid} {style}: {len(r['text'])} 字，數字 {c['total']}，待確認 {c['review']}{fixed}，"
              f"tokens {r['usage']['input']}+{r['usage']['output']}，約 US${r['cost_usd'] or 0:.4f}")
print(f"合計約 US${total:.4f}")
