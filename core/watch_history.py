"""
watch_history.py — 影片觀看歷史（watch_history.json）

- 每筆：{bvid, title, pic, author, mid, url, duration, view, pubdate, watched_at}
- 上限 MAX_ITEMS=60；重看去重置頂，超過上限丟棄最舊（FIFO）。
"""

import json
import os
import threading
import time

from .paths import app_path

HISTORY_PATH = app_path("watch_history.json")
MAX_ITEMS = 60

_lock = threading.Lock()

_FIELDS = ("bvid", "title", "pic", "author", "mid", "url",
           "duration", "view", "pubdate")


def _load() -> list:
    if not os.path.exists(HISTORY_PATH):
        return []
    try:
        with open(HISTORY_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            out = []
            for x in data:
                if isinstance(x, dict) and x.get("bvid"):
                    item = {k: x.get(k) for k in _FIELDS}
                    item["watched_at"] = x.get("watched_at") or 0
                    out.append(item)
            return out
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


def add(video: dict) -> list:
    """記錄觀看（去重置頂、上限 60、FIFO 淘汰最舊）。"""
    if not isinstance(video, dict):
        return get()
    bvid = str(video.get("bvid") or "").strip()
    if not bvid:
        return get()
    with _lock:
        items = [x for x in _load() if str(x.get("bvid")) != bvid]
        item = {k: video.get(k) for k in _FIELDS}
        item["bvid"] = bvid
        item["watched_at"] = int(time.time())
        items = [item] + items
        items = items[:MAX_ITEMS]  # 超過 60 → 丟棄最舊
        _save(items)
        return items


def remove(bvid: str) -> list:
    bvid = (bvid or "").strip()
    with _lock:
        items = [x for x in _load() if str(x.get("bvid")) != bvid]
        _save(items)
        return items


def clear() -> list:
    with _lock:
        _save([])
        return []
