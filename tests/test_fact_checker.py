"""
數字查核器測試。句子是人工寫的測試案例（不是 AI 輸出），數據來自真實比賽
PHI 123 @ MIL 114（2025-11-20，延長賽）。執行：python -m pytest tests  或  python tests/test_fact_checker.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src.fact_checker import check_report  # noqa: E402

GAME = json.loads((ROOT / "data/processed/0022500266.json").read_text())

CORRECT = [
    "Tyrese Maxey 攻下全場最高的 54 分，另有 9 次助攻與 5 個籃板。",
    "**Ryan Rollins** 拿下 32 分、14 助攻的雙十。",
    "76人以 123 比 114 擊敗公鹿，分差 9 分。",
    "公鹿在第 2 節打出 37 比 22，上半場結束以 57 比 55 領先 2 分。",
    "費城76人三分球 53 投 18 中，命中率 34.0%，公鹿則是 38.9%。",
    "76人抓下 52 個籃板，比公鹿多 10 個。",
    "Maxey 與 George 合計拿下 75 分。",
    "拿下 54 分的 Maxey 是最大功臣。",
    "Maxey 帶領球隊以 123 分獲勝。",
    "| Tyrese Maxey | 54 | 5 | 9 |",
    "1. **延長賽**：76人單節攻下 17 分，公鹿只有 8 分。",
    "Maxey 與 Rollins 分別攻下 54 分與 32 分。",
    "Ryan Rollins（公鹿）雙十：32 分、14 次助攻。",
    "Tyrese Maxey 是76人的得分核心，拿下 54 分，另有 9 次助攻。",  # 真實 AI 輸出曾被誤判
    "Tyrese Maxey 上場47分鐘，30投18中、三分球15投6中、罰球14投12中，攻下54分。",  # 真實 AI 輸出曾被誤判
    "Paul George以12投7中、三分球 7 投 4 中貢獻21分。",
    "Maxey 攻下76人最高的 54 分，另有 5 籃板、9 助攻。",
    "Tyrese Maxey 是76人最重要的支柱，拿下54分、5籃板，另有9助攻。",
    "Tyrese Maxey 替76人拿到 54 分，罰球（每次命中得 1 分）14 罰 12 中。",
    "Myles Turner 為公鹿拿下 14 分、10 籃板。",  # 真實 AI 輸出曾被誤判
    "公鹿禁區得分 48 比 42 占優。",
    "2025 年 11 月 20 日，這場比賽打進延長賽。",
]
WRONG = [  # (句子, 應被抓出的數字)
    ("Tyrese Maxey 攻下 45 分。", "45"),                       # 捏造
    ("Tyrese Maxey 送出 14 次助攻。", "14"),                   # 張冠李戴（14 是 Rollins 的）
    ("Ryan Rollins 拿下 54 分。", "54"),                       # 張冠李戴
    ("公鹿抓下 52 個籃板。", "52"),                            # 隊伍對調
    ("76人投籃命中率 51.2%。", "51.2"),                        # 捏造命中率
    ("Tyrese Maxey 三分球 15 投 8 中。", "8"),                 # 投籃對不上
    ("76人三分球命中率 35.0%（18/53）。", "35.0"),             # 命中率算錯
    ("76人以 133 分贏球。", "133"),                            # 捏造比分
]


def test_correct_sentences_pass():
    for s in CORRECT:
        bad = [i for i in check_report(s, GAME)["items"] if i["status"] == "review"]
        assert not bad, (s, bad)


def test_wrong_numbers_are_caught():
    for s, n in WRONG:
        bad = [i["number"] for i in check_report(s, GAME)["items"] if i["status"] == "review"]
        assert n in bad, (s, check_report(s, GAME)["items"])


if __name__ == "__main__":
    fails = 0
    for s in CORRECT:
        bad = [i for i in check_report(s, GAME)["items"] if i["status"] == "review"]
        fails += bool(bad)
        print("PASS" if not bad else f"FAIL {bad}", "|", s)
    for s, n in WRONG:
        r = check_report(s, GAME)["items"]
        ok = any(i["number"] == n and i["status"] == "review" for i in r)
        fails += not ok
        print("PASS" if ok else f"FAIL {r}", "| 應抓出", n, "|", s, "|", [i["reason"] for i in r if i["reason"]])
    sys.exit(bool(fails))
