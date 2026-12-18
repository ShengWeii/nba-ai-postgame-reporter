"""
Prompt 實驗：同一場比賽用 v1 / v2 / v3 三版 prompt 各生成一次（不自動修正），比較數字查核結果。
結果存到 data/experiments/<game_id>_<model>.json，網頁的「Prompt 實驗」分頁會讀取。

用法：python scripts/prompt_experiment.py [--model gpt-4o-mini] 0022500266 [更多 game_id]
"""

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src import report_generator as rg  # noqa: E402
from src.fact_checker import check_report  # noqa: E402
from src.nba_data import load_game  # noqa: E402
from src.prompt_builder import VERSIONS  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("game_ids", nargs="*")
ap.add_argument("--recheck", action="store_true", help="查核器更新後，重新查核已存的文章（不呼叫 OpenAI）")
ap.add_argument("--model")
args = ap.parse_args()
if args.model:
    os.environ["OPENAI_MODEL"] = args.model
model = rg.model_name()
if args.recheck:
    for path in sorted(rg.EXP_DIR.glob("*.json")):
        e = json.loads(path.read_text())
        game = load_game(e["game_id"])
        for v, r in e["runs"].items():
            c = r["check"] = check_report(r["text"], game)
            print(f"{e['model']} {e['title']} {v}: 數字 {c['total']}，符合 {c['confirmed']}，僅找到 {c['found']}，待確認 {c['review']}")
            for i in c["items"]:
                if i["status"] == "review":
                    print(f"     {i['number']}：…{i['context']}… → {i['reason']}")
        path.write_text(json.dumps(e, ensure_ascii=False, indent=2))

rg.EXP_DIR.mkdir(parents=True, exist_ok=True)
for gid in args.game_ids:
    game = load_game(gid)
    runs = {}
    for v, name in VERSIONS.items():
        r = runs[v] = rg.generate(game, "analyst", version=v, auto_fix=False)
        c = r["check"]
        print(f"{model} {gid} {v} {name}: {len(r['text'])} 字，數字 {c['total']}，符合 {c['confirmed']}，"
              f"僅找到 {c['found']}，待確認 {c['review']}，約 US${r['cost_usd'] or 0:.4f}")
        for i in c["items"]:
            if i["status"] == "review":
                print(f"     {i['number']}：…{i['context']}… → {i['reason']}")
    (rg.EXP_DIR / f"{gid}_{model}.json").write_text(json.dumps(
        {"game_id": gid, "model": model, "title": game["result"]["final_score_text"], "runs": runs}, ensure_ascii=False, indent=2))
