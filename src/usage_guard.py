"""成本護欄：存取碼＋每日生成上限。設定值來自 .env（本機）或 Streamlit Secrets（雲端）。"""

from __future__ import annotations

import hmac
import json
import os
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
USAGE_PATH = ROOT / "data" / "usage.json"
TAIPEI = timezone(timedelta(hours=8))
_lock = threading.Lock()

load_dotenv(ROOT / ".env")


def get_setting(name: str, default: str = "") -> str:
    value = os.getenv(name)
    if value:
        return value.strip()
    try:
        import streamlit as st
        return str(st.secrets.get(name, default)).strip()
    except Exception:  # 沒有 secrets.toml，或不在 Streamlit 裡執行
        return default


def check_code(entered: str) -> bool:
    """沒有設定存取碼時一律拒絕，避免部署後忘記設定而任人使用"""
    expected = get_setting("DEMO_ACCESS_CODE")
    return bool(expected) and hmac.compare_digest(entered.strip().encode(), expected.encode())


def daily_limit() -> int:
    try:
        return int(get_setting("DAILY_REPORT_LIMIT", "20"))
    except ValueError:
        return 20


def _used_today() -> tuple[str, int]:
    today = datetime.now(TAIPEI).date().isoformat()
    try:
        return today, int(json.loads(USAGE_PATH.read_text()).get(today, 0))
    except (OSError, ValueError):
        return today, 0


def remaining() -> int:
    return max(0, daily_limit() - _used_today()[1])


def consume() -> bool:
    """生成前先扣一次額度；額度用完回傳 False"""
    with _lock:
        today, used = _used_today()
        if used >= daily_limit():
            return False
        USAGE_PATH.parent.mkdir(parents=True, exist_ok=True)
        USAGE_PATH.write_text(json.dumps({today: used + 1}))
        return True
