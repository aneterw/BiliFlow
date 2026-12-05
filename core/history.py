"""
history.py — 關鍵字搜尋歷史（keyword_history.json）
"""

import json
import os
import threading

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HISTORY_PATH = os.path.join(BASE_DIR, "keyword_history.json")
MAX_ITEMS = 20

_lock = threading.Lock()


def _load() -> list:
    if not os.path.exists(HISTORY_PATH):
        return []
    try:
        with open(HISTORY_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            return [str(x) for x in data if isinstance(x, str) and x.strip()]
    except (json.JSONDecodeError, OSError):
        pass
    return []


def _save(items: list) -> None:
    try:
        with open(HISTORY_PATH, "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False, indent=2)
    except OSError:
        pass


def get() -> list:
    with _lock:
        return _load()


def add(keyword: str) -> list:
    """加入歷史（去重、置頂、上限 MAX_ITEMS）。"""
    kw = (keyword or "").strip()
    if not kw:
        return get()
    with _lock:
        items = _load()
        items = [kw] + [x for x in items if x != kw]
        items = items[:MAX_ITEMS]
        _save(items)
        return items


def remove(keyword: str) -> list:
    with _lock:
        items = [x for x in _load() if x != (keyword or "").strip()]
        _save(items)
        return items


def clear() -> list:
    with _lock:
        _save([])
        return []
