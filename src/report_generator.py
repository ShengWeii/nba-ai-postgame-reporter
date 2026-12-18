"""
報告生成：呼叫 OpenAI → 數字查核 → 有問題時請 AI 修正一次 → 存檔。

同一場比賽、同一種風格只生成一次，之後直接讀 data/reports/ 的檔案，不再花費額度。
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import openai

from src.fact_checker import check_report
from src.prompt_builder import build_messages
from src.usage_guard import get_setting

ROOT = Path(__file__).resolve().parent.parent
REPORT_DIR = ROOT / "data" / "reports"
EXP_DIR = ROOT / "data" / "experiments"

DEFAULT_MODEL = "gpt-6.1-sol"
MAX_OUTPUT_TOKENS = 5000  # 含模型內部推理用的 tokens
# 美元／百萬 tokens（輸入, 輸出），取自 OpenAI 官方模型頁；僅供估算
PRICES = {"gpt-6.1-sol": (2.00, 10.00), "gpt-5.4-mini": (0.75, 4.50), "gpt-4o-mini": (0.15, 0.60)}


class ReportError(RuntimeError):
    """可以直接顯示給使用者看的錯誤"""


def model_name() -> str:
    return get_setting("OPENAI_MODEL", DEFAULT_MODEL) or DEFAULT_MODEL


def has_key() -> bool:
    return bool(get_setting("OPENAI_API_KEY"))


def _call(instructions: str, user: str) -> tuple[str, dict]:
    key = get_setting("OPENAI_API_KEY")
    if not key:
        raise ReportError("尚未設定 OPENAI_API_KEY")
    model = model_name()
    kwargs = {"model": model, "input": user, "max_output_tokens": MAX_OUTPUT_TOKENS, "store": False}
    if instructions:
        kwargs["instructions"] = instructions
    if model.startswith(("gpt-5", "gpt-6")):  # 推理模型才有這個參數
        kwargs["reasoning"] = {"effort": "low"}
    try:
        resp = openai.OpenAI(api_key=key, timeout=120, max_retries=1).responses.create(**kwargs)
    except openai.AuthenticationError:
        raise ReportError("OpenAI 金鑰無效，請檢查 OPENAI_API_KEY") from None
    except openai.RateLimitError as e:
        raise ReportError("OpenAI 額度不足，請到 Billing 儲值" if "quota" in str(e) else
                          "OpenAI 請求太頻繁，請稍後再試") from None
    except (openai.NotFoundError, openai.PermissionDeniedError):
        raise ReportError(f"這把金鑰無法使用模型 {model}，請調整 OPENAI_MODEL") from None
    except openai.APIConnectionError:  # 包含逾時
        raise ReportError("連不上 OpenAI 或等待逾時，請稍後再試") from None
    except openai.APIStatusError as e:
        raise ReportError(f"OpenAI 回傳錯誤（HTTP {e.status_code}）") from None
    text = (resp.output_text or "").strip()
    if resp.status != "completed" or not text:
        raise ReportError("AI 沒有完整寫完報告，請再試一次")
    return text, {"input": resp.usage.input_tokens, "output": resp.usage.output_tokens}


def estimate_usd(model: str, usage: dict) -> float | None:
    price = next((v for k, v in PRICES.items() if model.startswith(k)), None)
    return None if price is None else (usage["input"] * price[0] + usage["output"] * price[1]) / 1e6


def _fix_request(user: str, draft: str, review: list[dict]) -> str:
    issues = "\n".join(f"- 「…{i['context']}…」中的 {i['number']}：{i['reason']}" for i in review)
    return (f"{user}\n\n【你的初稿】\n{draft}\n\n【數字查核發現的問題】\n{issues}\n\n"
            "請只修正上面列出的問題：改成數據中的正確數字，或刪掉沒有依據的說法。"
            "查核程式有時會誤判主詞：如果對照比賽數據後，原本的數字是對的，就保留數字，改寫句子讓主詞更清楚。"
            "其餘文字保持不變，直接輸出修正後的完整報告，不要附上說明。")


def generate(g: dict, style: str, version: str = "v3", auto_fix: bool = True) -> dict:
    if not g["validation"]["all_passed"]:
        raise ReportError("這場比賽的資料未通過驗證，不生成報告")
    instructions, user = build_messages(g, style, version)
    text, usage = _call(instructions, user)
    check = check_report(text, g)
    result = {
        "game_id": g["game"]["game_id"], "style": style, "prompt_version": version, "model": model_name(),
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "text": text, "check": check, "usage": usage, "draft": None,
    }
    if auto_fix and check["review"]:
        try:
            fixed, u2 = _call(instructions, _fix_request(user, text, [i for i in check["items"]
                                                                     if i["status"] == "review"]))
        except ReportError:
            fixed = None  # 修正失敗就保留初稿，待確認的數字仍會標示出來
        if fixed:
            result["usage"] = {k: usage[k] + u2[k] for k in usage}
            recheck = check_report(fixed, g)
            # 只有真的變好才採用，避免修正後反而刪掉大半內容
            if recheck["review"] < check["review"] and len(fixed) > len(text) * 0.6:
                result.update(text=fixed, check=recheck, draft={"text": text, "check": check})
    result["cost_usd"] = estimate_usd(result["model"], result["usage"])
    return result


def report_path(game_id: str, style: str) -> Path:
    return REPORT_DIR / f"{game_id}_{style}.json"


def load_report(game_id: str, style: str, g: dict | None = None) -> dict | None:
    path = report_path(game_id, style)
    if not path.exists():
        return None
    report = json.loads(path.read_text())
    if g:  # 用目前的數據重新查核，官方事後更正數據時也能發現
        report["check"] = check_report(report["text"], g)
        if report.get("draft"):
            report["draft"]["check"] = check_report(report["draft"]["text"], g)
            if not report["draft"]["check"]["review"]:
                report["draft"] = None
    return report


def save_report(report: dict) -> None:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    report_path(report["game_id"], report["style"]).write_text(
        json.dumps(report, ensure_ascii=False, indent=2))
