"""
results.py — 搜尋結果持久化（下次啟動還原上次列表）
"""

import json
import os
import threading
import time

from .paths import app_path

RESULTS_PATH = app_path("last_results.json")

_lock = threading.Lock()


def save(rid: int, limit: int, videos: list) -> None:
    payload = {
        "rid": int(rid),
        "limit": int(limit),
        "keyword": "",
        "pages": 0,
        "page": 1,
        "total_pages": 0,
        "videos": videos or [],
        "origin": "home",
        "home": {"keyword": "", "pages": 0, "page": 1, "total_pages": 0,
                 "videos": videos or []},
        "saved_at": time.time(),
    }
    with _lock:
        try:
            with open(RESULTS_PATH, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False)
        except OSError:
            pass


def save_search(
    keyword: str, pages: int, videos: list, origin: str = "home",
    page: int = 1, total_pages: int = 0,
) -> None:
    """關鍵字／UP 主搜尋結果持久化。

    - 普通搜尋：本次結果即首頁狀態（home=self），origin 固定 home。
    - UP 主搜尋（keyword 以 UP: 開頭）：origin 記錄進入來源（subs/history/home），
      並把**先前的首頁畫面**存進 home 欄位，避免被 UP 清單覆蓋掉。
    - page：目前顯示的頁碼；total_pages：API 回傳的總頁數（分頁列還原用）。
    """
    keyword = str(keyword or "")
    is_up = keyword.startswith("UP:")
    try:
        prev = load()  # 需在鎖外讀，load 內部自帶鎖（非可重入）
    except Exception:
        prev = {}
    prev_kw = str(prev.get("keyword") or "")
    prev_videos = prev.get("videos") or []

    if is_up:
        if prev_kw.startswith("UP:"):
            # 已在 UP 清單間切換 → 沿用既有 home（首頁畫面）
            home = prev.get("home") or {}
        elif prev_videos:
            # 進入 UP 前首頁有畫面（關鍵字或分類結果）→ 保留為 home
            home = {
                "keyword": prev_kw,
                "pages": int(prev.get("pages") or 0),
                "page": int(prev.get("page") or 1),
                "total_pages": int(prev.get("total_pages") or 0),
                "videos": prev_videos,
            }
        else:
            home = {}
        view_origin = str(origin or "home")
    else:
        home = {
            "keyword": keyword,
            "pages": int(pages or 0),
            "page": int(page or 1),
            "total_pages": int(total_pages or 0),
            "videos": videos or [],
        }
        view_origin = "home"

    payload = {
        "rid": -1,
        "limit": len(videos or []),
        "keyword": keyword,
        "pages": int(pages or 3),
        "page": int(page or 1),
        "total_pages": int(total_pages or 0),
        "videos": videos or [],
        "origin": view_origin,
        "home": home,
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
            data.setdefault("page", 1)
            data.setdefault("total_pages", 0)
            data.setdefault("videos", [])
            data.setdefault("origin", "home")
            data.setdefault("home", {})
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
