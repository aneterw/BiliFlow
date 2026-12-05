"""
results.py — 搜尋結果持久化（下次啟動還原上次列表）
"""

import json
import os
import threading
import time

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS_PATH = os.path.join(BASE_DIR, "last_results.json")

_lock = threading.Lock()


def save(rid: int, limit: int, videos: list) -> None:
    payload = {
        "rid": int(rid),
        "limit": int(limit),
        "videos": videos or [],
        "saved_at": time.time(),
    }
    with _lock:
        try:
            with open(RESULTS_PATH, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False)
        except OSError:
            pass


def save_search(keyword: str, pages: int, videos: list) -> None:
    """關鍵字搜尋結果持久化（欄位與 save 相容，另存 keyword/pages）。"""
    payload = {
        "rid": -1,
        "limit": len(videos or []),
        "keyword": str(keyword or ""),
        "pages": int(pages or 3),
        "videos": videos or [],
        "saved_at": time.time(),
    }
    with _lock:
        try:
            with open(RESULTS_PATH, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False)
        except OSError:
            pass


def load() -> dict:
    with _lock:
        if not os.path.exists(RESULTS_PATH):
            return {"rid": 0, "limit": 0, "videos": [], "saved_at": 0}
        try:
            with open(RESULTS_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                return {"rid": 0, "limit": 0, "videos": [], "saved_at": 0}
            data.setdefault("rid", 0)
            data.setdefault("limit", 0)
            data.setdefault("keyword", "")
            data.setdefault("pages", 0)
            data.setdefault("videos", [])
            data.setdefault("saved_at", 0)
            return data
        except (json.JSONDecodeError, OSError):
            return {"rid": 0, "limit": 0, "videos": [], "saved_at": 0}


def clear() -> None:
    with _lock:
        try:
            if os.path.exists(RESULTS_PATH):
                os.remove(RESULTS_PATH)
        except OSError:
            pass
