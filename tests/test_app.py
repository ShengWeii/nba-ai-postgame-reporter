"""
網頁流程測試。OpenAI 呼叫以假回應取代（不花額度），報告寫到暫存資料夾，不會混入正式結果。
執行：python tests/test_app.py
"""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.update(NBA_OFFLINE="1", DEMO_ACCESS_CODE="test-code", DAILY_REPORT_LIMIT="1", OPENAI_API_KEY="test-not-real")
from streamlit.testing.v1 import AppTest  # noqa: E402

from src import report_generator as rg  # noqa: E402
from src import ui, usage_guard  # noqa: E402

tmp = Path(tempfile.mkdtemp())
rg.REPORT_DIR, usage_guard.USAGE_PATH = tmp / "reports", tmp / "usage.json"
calls = []


def fake_call(instructions, user):
    calls.append(user)
    # 第一次故意寫錯數字，第二次（修正請求）改對，用來測試自動修正
    n = "99" if "【你的初稿】" not in user else "54"
    return f"# 測試用假回應\n\nTyrese Maxey 拿下 {n} 分。", {"input": 10, "output": 10}


rg._call = fake_call


def button(at, label):
    return next(b for b in at.button if b.label == label)


at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
assert not at.exception, at.exception
print("PASS 首頁（預設日期、離線）可開啟：", [w.value[:20] for w in at.warning])

at.sidebar.radio[0].set_value("精選比賽").run()
at.sidebar.selectbox[0].set_value("0022500266").run()
assert not at.exception, at.exception
button(at, "生成 AI 報告").click().run()
assert at.error and not calls
print("PASS 沒有存取碼不能生成：", at.error[0].value)

at.text_input(key="code").set_value("test-code").run()
button(at, "生成 AI 報告").click().run()
assert not at.exception and len(calls) == 2, (at.exception, len(calls))
saved = rg.load_report("0022500266", "newbie")
assert saved["check"]["review"] == 0 and saved["draft"]["check"]["review"] == 1
print("PASS 生成 → 查核抓到錯誤 → 自動修正 → 存檔")

at.run()
assert len(calls) == 2
print("PASS 再次開啟讀取存檔，不重複呼叫 API")

button(at, "重新生成").click().run()
assert len(calls) == 2 and "用完" in at.error[0].value
print("PASS 超過每日上限被擋下：", at.error[0].value)

for page in ("比賽數據", "Prompt 實驗"):
    at.session_state["page"] = page
    at.run()
    assert not at.exception, at.exception
    print("PASS 分頁可開啟：", page)

at.session_state["page"] = "Prompt 實驗"
for model in ("gpt-6.1-sol", "gpt-4o-mini"):
    at.session_state["exp_model"] = model
    at.run()
    exp = json.loads((ROOT / f"data/experiments/{at.selectbox(key=f'exp_{model}').value}_{model}.json").read_text())
    for v, run in exp["runs"].items():
        expected = ui.annotate(run["text"], run["check"]["items"])
        assert any(m.value == expected for m in at.markdown), (model, v)
print("PASS 切換模型時，顯示的文章屬於該模型")

game = json.loads((ROOT / "data/processed/0022500266.json").read_text())
game["validation"] = {"all_passed": False, "failed": ["test"], "checks": {}}
try:
    rg.generate(game, "newbie")
    raise AssertionError("應拒絕")
except rg.ReportError as e:
    print("PASS 驗證未通過的比賽拒絕生成：", e)
