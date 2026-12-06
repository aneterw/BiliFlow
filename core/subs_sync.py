"""
subs_sync.py — 用 Cookie 從 B 站同步「我的訂閱」（追蹤清單）

- x/web-interface/nav            → 取得自己的 mid / uname（確認登入）
- x/relation/followings?vmid=... → 追蹤清單（分頁，每頁 50，上限 MAX_PAGES）
"""

import time

from .search import _build_search_session, _cookies_file

PAGE_SIZE = 50
MAX_PAGES = 10  # 最多 500 人


def fetch_followings() -> dict:
    """回傳 {ok, subs:[{mid, uname, face, sign}], total, message, uid}。

    subs 欄位 mid/name/face 與本機訂閱一致，前端統一對接。
    """
    cookie_file = _cookies_file()
    if not cookie_file:
        return {"ok": False, "subs": [], "total": 0, "uid": 0,
                "message": "no_cookie"}

    try:
        session = _build_search_session(cookie_file)
    except Exception as e:
        return {"ok": False, "subs": [], "total": 0, "uid": 0,
                "message": f"cookie 讀取失敗：{e}"}

    # 1) 確認登入、拿自己的 mid
    try:
        nav = session.get(
            "https://api.bilibili.com/x/web-interface/nav", timeout=15
        ).json()
    except Exception as e:
        return {"ok": False, "subs": [], "total": 0, "uid": 0,
                "message": f"nav API 失敗：{e}"}

    nav_data = nav.get("data") or {}
    uid = nav_data.get("mid") or 0
    if nav.get("code") != 0 or not uid or not nav_data.get("isLogin"):
        return {"ok": False, "subs": [], "total": 0, "uid": 0,
                "message": "not_logged_in"}

    # 2) 分頁抓追蹤清單
    subs: list[dict] = []
    total = 0
    try:
        for page in range(1, MAX_PAGES + 1):
            data = session.get(
                "https://api.bilibili.com/x/relation/followings",
                params={
                    "vmid": uid,
                    "ps": PAGE_SIZE,
                    "pn": page,
                    "order": "attention",
                },
                timeout=15,
            ).json()
            if data.get("code") != 0:
                if page == 1:
                    return {
                        "ok": False, "subs": [], "total": 0, "uid": uid,
                        "message": (
                            f"followings API code={data.get('code')} "
                            f"{data.get('message') or ''}"
                        ).strip(),
                    }
                break
            payload = data.get("data") or {}
            total = int(payload.get("total") or total)
            items = payload.get("list") or []
            if not items:
                break
            for it in items:
                mid = it.get("mid")
                if not mid:
                    continue
                subs.append({
                    "mid": int(mid),
                    "name": it.get("uname") or "",
                    "face": it.get("face") or "",
                    "sign": it.get("sign") or "",
                })
            if len(subs) >= total or len(items) < PAGE_SIZE:
                break
            if page < MAX_PAGES:
                time.sleep(0.3)
    except Exception as e:
        if not subs:
            return {"ok": False, "subs": [], "total": 0, "uid": uid,
                    "message": str(e)}

    return {"ok": True, "subs": subs, "total": total, "uid": uid,
            "message": ""}
