"""
subscriptions.py — 本機訂閱的 UP 主（subscriptions.json）

- 每筆：{mid, name, face, added_at}
- 去重（依 mid）、置頂最近訂閱
"""

import json
import os
import threading
import time

from .paths import app_path

SUBS_PATH = app_path("subscriptions.json")
MAX_ITEMS = 500

_lock = threading.Lock()


def _load() -> list:
    if not os.path.exists(SUBS_PATH):
        return []
    try:
        with open(SUBS_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            out = []
            for x in data:
                if isinstance(x, dict) and x.get("mid"):
                    out.append({
                        "mid": int(x["mid"]),
                        "name": str(x.get("name") or ""),
                        "face": str(x.get("face") or ""),
                        "added_at": x.get("added_at") or 0,
                    })
            return out
    except (json.JSONDecodeError, OSError, TypeError, ValueError):
        pass
    return []


def _save(items: list) -> None:
    try:
        with open(SUBS_PATH, "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False, indent=2)
    except OSError:
        pass


def _fetch_face(mid: int) -> str:
    """打 B 站 card API 取 UP 主頭像；失敗回空字串。"""
    try:
        from .search import _build_search_session, _cookies_file

        session = _build_search_session(_cookies_file())
        resp = session.get(
            "https://api.bilibili.com/x/web-interface/card",
            params={"mid": int(mid)},
            timeout=10,
        )
        data = resp.json()
        if data.get("code") == 0:
            return (data.get("data", {}).get("card", {}) or {}).get("face") or ""
    except Exception:
        pass
    return ""


def get() -> list:
    with _lock:
        return _load()


def is_subscribed(mid) -> bool:
    try:
        mid = int(mid)
    except Exception:
        return False
    with _lock:
        return any(x["mid"] == mid for x in _load())


def add(mid, name: str = "", face: str = "") -> dict:
    """新增訂閱（去重置頂）。回傳 {ok, item, subs, message}。"""
    try:
        mid = int(mid)
    except Exception:
        return {"ok": False, "item": None, "subs": get(), "message": "mid 無效"}
    if not mid:
        return {"ok": False, "item": None, "subs": get(), "message": "mid 無效"}

    with _lock:
        items = [x for x in _load() if x["mid"] != mid]
        face = (face or "").strip() or _fetch_face(mid)
        item = {
            "mid": mid,
            "name": (name or "").strip(),
            "face": face,
            "added_at": int(time.time()),
        }
        items = [item] + items
        items = items[:MAX_ITEMS]
        _save(items)
        return {"ok": True, "item": item, "subs": items, "message": ""}


def remove(mid) -> dict:
    """取消訂閱。回傳 {ok, subs}。"""
    try:
        mid = int(mid)
    except Exception:
        mid = 0
    with _lock:
        items = [x for x in _load() if x["mid"] != mid]
        _save(items)
        return {"ok": True, "subs": items}


def clear() -> list:
    with _lock:
        _save([])
        return []
