"""
search.py — BiliFlow 影片搜尋

- 熱門搜尋（移植自 bilibili-hot.py）：fetch_hot_list / search_hot
- 關鍵字搜尋（移植自 agy/bilibili_search_scraper.py）：search_videos
  使用 cookies + WBI 簽名，單頁抓取（page_size=30，扣除非影片卡後每頁約 28 部），
  回傳 numPages 總頁數供前端分頁列使用
- UP 主投稿：search_up 單頁抓取（每頁 40 條，B站預設），回傳總頁數
"""

import datetime
import hashlib
import html as _html
import json
import os
import re
import time
import urllib.parse
import urllib.request
from http.cookiejar import MozillaCookieJar

import requests

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)


def _sign_params(params: dict) -> dict:
    """為 B 站 API 參數加上 wts 與 w_rid（簡易簽名）。"""
    params = dict(params)
    params["wts"] = int(time.time())
    sorted_query = "&".join(
        f"{k}={urllib.parse.quote(str(v))}"
        for k, v in sorted(params.items())
        if k != "w_rid"
    )
    sign = hashlib.md5((sorted_query + "bilibili").encode("utf-8")).hexdigest()
    params["w_rid"] = sign
    return params


def fetch_hot_list(rid: int, limit: int) -> list[dict]:
    """呼叫 B 站熱門排名 API，回傳前 limit 條影片 dict 列表。"""
    if limit <= 0:
        return []

    params = _sign_params({"rid": int(rid), "type": "all"})
    api = (
        "https://api.bilibili.com/x/web-interface/ranking/v2?"
        + urllib.parse.urlencode(params)
    )
    headers = {
        "User-Agent": UA,
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Origin": "https://www.bilibili.com",
        "Referer": "https://www.bilibili.com/",
        "Connection": "keep-alive",
        "Cache-Control": "no-cache",
    }
    req = urllib.request.Request(api, headers=headers)

    results: list[dict] = []
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            import json
            data = json.loads(resp.read().decode("utf-8"))

        if data.get("code") != 0:
            raise RuntimeError(data.get("message") or f"API code={data.get('code')}")

        items = data.get("data", {}).get("list", []) or []
        for item in items:
            bvid = item.get("bvid")
            if not bvid:
                continue

            ts = item.get("pubdate") or 0
            pubdate_str = (
                datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")
                if ts
                else ""
            )

            dur = int(item.get("duration") or 0)
            dur_min, dur_sec = divmod(dur, 60)
            dur_hour, dur_min = divmod(dur_min, 60)
            dur_str = (
                f"{dur_hour}:{dur_min:02d}:{dur_sec:02d}"
                if dur_hour
                else f"{dur_min:02d}:{dur_sec:02d}"
            )

            pic = item.get("pic") or ""
            if pic.startswith("//"):
                pic = "https:" + pic

            results.append({
                "rank": item.get("rank"),
                "bvid": bvid,
                "aid": item.get("aid"),
                "title": item.get("title") or "",
                "url": f"https://www.bilibili.com/video/{bvid}",
                "view": item.get("view") or 0,
                "author": item.get("author") or "",
                "mid": item.get("mid"),
                "duration": dur_str,
                "duration_sec": dur,
                "pubdate": pubdate_str,
                "pubdate_ts": ts,
                "favorites": item.get("favorites") or 0,
                "coins": item.get("coins") or 0,
                "likes": item.get("likes") or 0,
                "pic": pic,
            })

            if len(results) >= limit:
                break

    except Exception as e:
        raise RuntimeError(str(e)) from e

    return results


def search_hot(rid: int, limit: int) -> dict:
    """給 js_api 用：回傳 {ok, videos, message}；成功時持久化清單。"""
    try:
        limit = max(1, min(100, int(limit)))
        rid = int(rid)
        videos = fetch_hot_list(rid, limit)
        try:
            from . import results

            results.save(rid, limit, videos)
        except Exception:
            pass
        return {"ok": True, "videos": videos, "message": ""}
    except Exception as e:
        return {"ok": False, "videos": [], "message": str(e)}

# ---------------------------------------------------------------------------
# 關鍵字搜尋（移植自 agy/bilibili_search_scraper.py）
# ---------------------------------------------------------------------------

SEARCH_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

MIXIN_KEY_ENC_TAB = [
    46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35, 27, 43, 5, 49,
    33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13, 37, 48, 7, 16, 24, 55, 40,
    61, 26, 17, 0, 1, 60, 51, 30, 4, 22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11,
    36, 20, 34, 44, 52,
]

_TZ_TAIPEI = datetime.timezone(datetime.timedelta(hours=8))


def _cookies_file() -> str | None:
    try:
        from .play import _resolve_cookies

        return _resolve_cookies()
    except Exception:
        return None


def _build_search_session(cookie_file: str | None):
    session = requests.Session()
    if cookie_file:
        jar = MozillaCookieJar(cookie_file)
        jar.load(ignore_discard=True, ignore_expires=True)
        session.cookies.update(jar)
    session.headers.update({
        "User-Agent": SEARCH_UA,
        "Referer": "https://search.bilibili.com/",
        "Origin": "https://search.bilibili.com",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8",
    })
    return session


def _get_wbi_keys(session) -> tuple[str, str]:
    resp = session.get(
        "https://api.bilibili.com/x/web-interface/nav", timeout=15
    )
    wbi_img = resp.json()["data"]["wbi_img"]
    img_key = wbi_img["img_url"].rsplit("/", 1)[1].split(".")[0]
    sub_key = wbi_img["sub_url"].rsplit("/", 1)[1].split(".")[0]
    return img_key, sub_key


def _sign_search_params(params: dict, img_key: str, sub_key: str) -> dict:
    mixin_key = "".join(
        (img_key + sub_key)[i] for i in MIXIN_KEY_ENC_TAB
    )[:32]
    params = dict(params)
    params["wts"] = round(time.time())
    params = {
        k: "".join(c for c in str(v) if c not in "!'()*")
        for k, v in sorted(params.items())
    }
    query = urllib.parse.urlencode(params)
    params["w_rid"] = hashlib.md5((query + mixin_key).encode()).hexdigest()
    return params


def _clean_text(text: str) -> str:
    return _html.unescape(re.sub(r"<[^>]+>", "", text or "")).strip()


def _force_https(url: str | None) -> str:
    if not url:
        return ""
    if url.startswith("//"):
        return "https:" + url
    return url.replace("http://", "https://")


def _fmt_duration(raw) -> tuple[int, str]:
    """搜尋 API 的 duration 多為字串 '11:36' / '1:02:03'。"""
    if isinstance(raw, str) and raw.strip():
        parts = [int(p) for p in raw.split(":") if p.strip().isdigit()]
        if len(parts) == 3:
            sec = parts[0] * 3600 + parts[1] * 60 + parts[2]
            return sec, f"{parts[0]}:{parts[1]:02d}:{parts[2]:02d}"
        if len(parts) == 2:
            sec = parts[0] * 60 + parts[1]
            h, m = divmod(parts[0], 60)
            return sec, (f"{h}:{m:02d}:{parts[1]:02d}" if h else f"{m:02d}:{parts[1]:02d}")
        return 0, raw
    try:
        sec = int(raw or 0)
    except Exception:
        return 0, "00:00"
    m, s = divmod(sec, 60)
    h, m = divmod(m, 60)
    return sec, (f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}")


def _parse_search_item(item: dict, rank: int) -> dict:
    # 關鍵字搜尋用 duration/pubdate；space（UP 主投稿）用 length/created
    dur_raw = item.get("duration") or item.get("length")
    dur, dur_str = _fmt_duration(dur_raw)
    ts = item.get("pubdate") or item.get("created") or 0
    pubdate = (
        datetime.datetime.fromtimestamp(ts, tz=_TZ_TAIPEI).strftime("%Y-%m-%d %H:%M")
        if ts
        else ""
    )
    bvid = item.get("bvid") or ""
    return {
        "rank": rank,
        "bvid": bvid,
        "aid": item.get("aid"),
        "title": _clean_text(item.get("title")),
        "url": _force_https(item.get("arcurl"))
        or (f"https://www.bilibili.com/video/{bvid}" if bvid else ""),
        "view": item.get("play") or 0,
        "author": item.get("author") or "",
        "mid": item.get("mid"),
        "duration": dur_str,
        "duration_sec": dur,
        "pubdate": pubdate,
        "pubdate_ts": ts,
        "favorites": item.get("favorites") or 0,
        "pic": _force_https(item.get("pic")),
    }


def _fetch_search_page(session, keyword: str, page: int, wbi_keys) -> tuple[list, dict]:
    """抓單頁搜尋結果，回傳 (result 列表, meta)。

    meta: {page, num_pages, num_results, page_size}（來自 API 的
    page / numPages / numResults / pagesize 欄位）。
    """
    params = _sign_search_params(
        {
            "search_type": "video",
            "keyword": keyword,
            "page": page,
            "page_size": 30,
            "order": "",
            "duration": 0,
            "tids": 0,
        },
        wbi_keys[0],
        wbi_keys[1],
    )
    empty_meta = {
        "page": int(page),
        "num_pages": 0,
        "num_results": 0,
        "page_size": 0,
    }
    last_err = ""
    for attempt in range(1, 4):
        try:
            resp = session.get(
                "https://api.bilibili.com/x/web-interface/wbi/search/type",
                params=params,
                timeout=15,
            )
            data = resp.json()
            if data.get("code") == 0:
                d = data.get("data") or {}
                meta = {
                    "page": int(d.get("page") or page),
                    "num_pages": int(d.get("numPages") or 0),
                    "num_results": int(d.get("numResults") or 0),
                    "page_size": int(d.get("pagesize") or 0),
                }
                return d.get("result") or [], meta
            code = data.get("code")
            if code in (-412, -352):
                raise RuntimeError(
                    f"被 Bilibili 風控攔截 (code {code})，請稍後再試或重新匯出 cookies"
                )
            last_err = f"API code={code} {data.get('message') or ''}"
            return [], empty_meta
        except RuntimeError:
            raise
        except Exception as exc:
            last_err = str(exc)
            time.sleep(2 * attempt)
    raise RuntimeError(last_err or "搜尋請求失敗")


def search_videos(keyword: str, page: int = 1) -> dict:
    """關鍵字搜尋「單頁」（供 js_api 使用）。

    回傳 {ok, videos, message, keyword, page, total_pages}。
    總頁數來自 API numPages，前端據此渲染分頁列。
    """
    keyword = (keyword or "").strip()
    try:
        page = max(1, int(round(page)))
    except Exception:
        page = 1
    if not keyword:
        return {"ok": False, "videos": [], "message": "請輸入關鍵字",
                "keyword": keyword, "page": page, "total_pages": 0}

    try:
        session = _build_search_session(_cookies_file())
        wbi_keys = _get_wbi_keys(session)

        result, meta = _fetch_search_page(session, keyword, page, wbi_keys)

        # 單頁內依 bvid 去重（跨頁去重已不適用：每次只取一頁）
        videos: list[dict] = []
        seen: set[str] = set()
        for i in result:
            if (
                i.get("type") == "video" and i.get("bvid")
                and i["bvid"] not in seen
            ):
                seen.add(i["bvid"])
                videos.append(_parse_search_item(i, len(videos) + 1))

        total_pages = meta.get("num_pages") or 0

        try:
            from . import results

            results.save_search(
                keyword, total_pages, videos,
                page=page, total_pages=total_pages,
            )
        except Exception:
            pass
        try:
            from . import history

            history.add(keyword)
        except Exception:
            pass
        return {
            "ok": True,
            "videos": videos,
            "message": "",
            "keyword": keyword,
            "page": page,
            "total_pages": total_pages,
        }
    except Exception as e:
        return {
            "ok": False,
            "videos": [],
            "message": str(e),
            "keyword": keyword,
            "page": page,
            "total_pages": 0,
        }

# ---------------------------------------------------------------------------
# UP 主投稿搜尋（space arc API，同樣 WBI 簽名）
# ---------------------------------------------------------------------------

def _fetch_up_page(session, mid: int, page: int, wbi_keys, page_size: int = 40):
    """抓 UP 主投稿的指定一頁（B站預設每頁 40 條）。

    回傳 (vlist, meta)；meta: page / total_pages / page_size / count。
    """
    params = _sign_search_params(
        {"mid": int(mid), "pn": page, "ps": page_size, "order": "pubdate"},
        wbi_keys[0],
        wbi_keys[1],
    )
    resp = session.get(
        "https://api.bilibili.com/x/space/wbi/arc/search",
        params=params,
        timeout=15,
        headers={"Referer": f"https://space.bilibili.com/{mid}/video"},
    )
    data = resp.json()
    if data.get("code") == 0:
        d = data.get("data") or {}
        vlist = (d.get("list") or {}).get("vlist") or []
        pg = d.get("page") or {}
        count = int(pg.get("count") or 0)
        ps = int(pg.get("ps") or page_size)
        total_pages = (count + ps - 1) // ps if ps > 0 else 0
        return vlist, {
            "page": int(pg.get("pn") or page),
            "total_pages": total_pages,
            "page_size": ps,
            "count": count,
        }
    code = data.get("code")
    if code in (-412, -352):
        raise RuntimeError(f"被 Bilibili 風控攔截 (code {code})，請稍後再試")
    raise RuntimeError(f"UP 主影片 API code={code} {data.get('message') or ''}")


def search_up(mid: int, page: int = 1, origin: str = "home") -> dict:
    """列出 UP 主投稿的指定一頁（每頁 40 條，供 js_api 使用）。

    回傳 {ok, videos, message, up_mid, up_name, page, total_pages}；
    origin: 進入來源頁（subs/history/home），持久化供重開後返回鍵還原。
    """
    try:
        mid = int(mid)
    except Exception:
        return {
            "ok": False, "videos": [], "message": "mid 無效",
            "up_mid": mid, "page": page, "total_pages": 0,
        }
    try:
        page = max(1, int(page))
    except Exception:
        page = 1

    try:
        session = _build_search_session(_cookies_file())
        wbi_keys = _get_wbi_keys(session)
        vlist, meta = _fetch_up_page(session, mid, page, wbi_keys)
    except Exception as e:
        return {
            "ok": False, "videos": [], "message": str(e),
            "up_mid": mid, "page": page, "total_pages": 0,
        }

    videos: list[dict] = []
    seen: set[str] = set()
    for i in vlist:
        bvid = i.get("bvid")
        if not bvid or bvid in seen:
            continue
        seen.add(bvid)
        videos.append(_parse_search_item(i, len(videos) + 1))

    author = videos[0]["author"] if videos else ""
    total_pages = meta.get("total_pages") or 0
    try:
        from . import results

        results.save_search(
            f"UP:{author or mid}", total_pages, videos, origin,
            page=page, total_pages=total_pages,
        )
    except Exception:
        pass
    return {
        "ok": True,
        "videos": videos,
        "message": "",
        "up_mid": mid,
        "up_name": author,
        "page": meta.get("page") or page,
        "total_pages": total_pages,
    }
