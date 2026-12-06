"""
validate.py — 路徑匯入後驗證

- cookies：Netscape 格式解析 + bilibili 登入狀態探測
- mpv / vlc：執行 --version 確認可用
- libmpv：檔案存在且為 PE DLL
"""

from __future__ import annotations

import os
import re
import subprocess
import time
import urllib.error
import urllib.request

from .paths import app_path
from .winutil import run_hidden

# Netscape cookie 欄位：domain, includeSubdomains, path, secure, expiration, name, value
_NETSCAPE_MIN_FIELDS = 7
_BILI_NAV = "https://api.bilibili.com/x/web-interface/nav"
_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)


def _resolve(path: str) -> str | None:
    if not path:
        return None
    if os.path.isfile(path):
        return path
    if not os.path.isabs(path):
        for cand in (app_path(path), path):
            if os.path.isfile(cand):
                return cand
    return None


# ---------------------------------------------------------------------------
# cookies.txt
# ---------------------------------------------------------------------------

def parse_netscape_cookies(path: str) -> dict:
    """解析 Netscape cookies.txt。

    回傳:
      {
        ok, message, format_ok, total, bilibili, expired,
        names sample, has_header
      }
    """
    real = _resolve(path)
    if not real:
        return {
            "ok": False,
            "format_ok": False,
            "message": "找不到 cookies.txt，請用「瀏覽…」選取檔案",
            "total": 0,
            "bilibili": 0,
            "expired": 0,
            "sample_names": [],
            "has_header": False,
            "path": path or "",
        }

    try:
        with open(real, "r", encoding="utf-8", errors="replace") as f:
            raw = f.read()
    except OSError as e:
        return {
            "ok": False,
            "format_ok": False,
            "message": f"無法讀取檔案：{e}",
            "total": 0,
            "bilibili": 0,
            "expired": 0,
            "sample_names": [],
            "has_header": False,
            "path": real,
        }

    lines = raw.splitlines()
    has_header = any(
        "netscape" in ln.lower() and "cookie" in ln.lower() for ln in lines[:5]
    ) or any(ln.startswith("# HTTP Cookie File") for ln in lines[:5])

    total = 0
    bilibili = 0
    expired = 0
    bad_rows = 0
    sample_names: list[str] = []
    now = time.time()
    seen_domains: set[str] = set()

    for ln in lines:
        s = ln.strip()
        if not s:
            continue
        # #HttpOnly_ 前綴仍是有效列（其餘 # 為註解）
        if s.startswith("#") and not s.startswith("#HttpOnly_"):
            continue
        body = s[len("#HttpOnly_") :] if s.startswith("#HttpOnly_") else s
        # 真正的 tab 分隔；有些工具用多空白，退回 split
        parts = body.split("\t") if "\t" in body else body.split()
        if len(parts) < _NETSCAPE_MIN_FIELDS:
            bad_rows += 1
            continue
        domain = parts[0].lstrip(".")
        try:
            expires = int(float(parts[4]))
        except ValueError:
            expires = 0
        name = parts[5]
        total += 1
        if name:
            if len(sample_names) < 8:
                sample_names.append(name)
        if "bilibili.com" in domain:
            bilibili += 1
            seen_domains.add(domain)
        if expires and expires < now:
            expired += 1

    if total == 0:
        # 可能是 JSON 或瀏覽器原生 dump，不是 Netscape
        looks_json = raw.lstrip().startswith("{") or raw.lstrip().startswith("[")
        looks_header_only = has_header and bad_rows == 0
        if looks_json:
            msg = "格式不是 Netscape（看起來像 JSON）。請用擴充功能匯出 Netscape 格式"
        elif looks_header_only or bad_rows:
            msg = "找不到有效 cookie 列（需 tab 分隔 7 欄）。請重新匯出 Netscape 格式"
        else:
            msg = "空檔案或無法辨識格式"
        return {
            "ok": False,
            "format_ok": False,
            "message": msg,
            "total": 0,
            "bilibili": 0,
            "expired": 0,
            "sample_names": [],
            "has_header": has_header,
            "path": real,
        }

    if bilibili == 0:
        return {
            "ok": False,
            "format_ok": True,
            "message": (
                f"格式正確（{total} 筆），但沒有 .bilibili.com cookie。"
                "請先登入 bilibili.com 再匯出"
            ),
            "total": total,
            "bilibili": 0,
            "expired": expired,
            "sample_names": sample_names,
            "has_header": has_header,
            "path": real,
        }

    msg = f"格式正確：{total} 筆（bilibili {bilibili}）"
    if expired:
        msg += f"，其中 {expired} 筆已過期"
    if not has_header:
        msg += "（無標頭列，仍可用）"
    return {
        "ok": True,
        "format_ok": True,
        "message": msg,
        "total": total,
        "bilibili": bilibili,
        "expired": expired,
        "sample_names": sample_names,
        "has_header": has_header,
        "path": real,
    }


def _cookie_header_from_netscape(path: str) -> str:
    """把 Netscape cookies 收成 Cookie: header（僅未過期、bilbili）。"""
    pairs: list[str] = []
    now = time.time()
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
    except OSError:
        return ""
    for ln in lines:
        s = ln.strip()
        if not s:
            continue
        if s.startswith("#") and not s.startswith("#HttpOnly_"):
            continue
        body = s[len("#HttpOnly_") :] if s.startswith("#HttpOnly_") else s
        parts = body.split("\t") if "\t" in body else body.split()
        if len(parts) < _NETSCAPE_MIN_FIELDS:
            continue
        domain = parts[0].lstrip(".").lower()
        if "bilibili.com" not in domain:
            continue
        try:
            expires = int(float(parts[4]))
        except ValueError:
            expires = 0
        if expires and expires < now:
            continue
        name, value = parts[5], parts[6]
        if name:
            pairs.append(f"{name}={value}")
    # 去重（同名後者優先 → 反轉再 reverse）
    seen: dict[str, str] = {}
    for p in pairs:
        k, _, v = p.partition("=")
        seen[k] = v
    return "; ".join(f"{k}={v}" for k, v in seen.items())


def probe_bilibili_login(path: str) -> dict:
    """用 cookie 打 nav API，確認是否有效登入。"""
    real = _resolve(path)
    if not real:
        return {"ok": False, "message": "找不到 cookies 檔案", "logged_in": False}

    cookie = _cookie_header_from_netscape(real)
    if not cookie:
        return {
            "ok": False,
            "message": "沒有可用的 bilibili cookie（可能全過期）",
            "logged_in": False,
        }

    req = urllib.request.Request(
        _BILI_NAV,
        headers={
            "User-Agent": _UA,
            "Referer": "https://www.bilibili.com/",
            "Cookie": cookie,
            "Accept": "application/json,text/plain,*/*",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            body = resp.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return {
            "ok": False,
            "message": f"網路探測失敗：{e}",
            "logged_in": False,
        }

    import json as _json

    try:
        data = _json.loads(body)
    except ValueError:
        return {"ok": False, "message": "nav API 回應不是 JSON", "logged_in": False}

    code = data.get("code", -1)
    d = data.get("data") or {}
    logged_in = code == 0 and bool(d.get("isLogin") or d.get("is_login"))
    uname = d.get("uname") or ""

    if code == 0 and logged_in:
        return {
            "ok": True,
            "logged_in": True,
            "message": f"cookie 有效，已登入：{uname}" if uname else "cookie 有效，已登入",
            "uname": uname,
            "code": code,
        }
    if code == 0:
        return {
            "ok": False,
            "logged_in": False,
            "message": "cookie 可讀取但未登入（請先在瀏覽器登入 bilibili 再匯出）",
            "uname": "",
            "code": code,
        }
    return {
        "ok": False,
        "logged_in": False,
        "message": f"bilibili 回傳 code={code}（cookie 可能過期或無效）",
        "uname": "",
        "code": code,
    }


def validate_cookies(path: str, probe: bool = True) -> dict:
    """格式 + （可選）有效性。probe=True 會打一次 nav API。"""
    fmt = parse_netscape_cookies(path)
    out = dict(fmt)
    out["kind"] = "cookies"
    out["probe"] = None
    if not fmt.get("format_ok"):
        out["ok"] = False
        out["live_ok"] = False
        return out

    if probe:
        live = probe_bilibili_login(fmt.get("path") or path)
        out["probe"] = live
        out["live_ok"] = bool(live.get("logged_in"))
        # 格式對但登入失效 → ok=False，訊息用 live
        if live.get("logged_in"):
            out["ok"] = True
            out["message"] = fmt["message"] + "；" + live.get("message", "")
        else:
            out["ok"] = False
            out["message"] = fmt["message"] + "；" + live.get("message", "")
    else:
        out["live_ok"] = None
    return out


# ---------------------------------------------------------------------------
# 播放器 / DLL
# ---------------------------------------------------------------------------

def _run_version(exe: str, args: list[str], timeout: float = 8.0) -> tuple[int, str]:
    try:
        proc = run_hidden(
            [exe, *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return -1, "逾時"
    except FileNotFoundError:
        return -2, "找不到執行檔"
    except OSError as e:
        return -3, str(e)
    out = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
    return proc.returncode, out


def validate_mpv(path: str) -> dict:
    real = _resolve(path)
    if not real or not os.path.isfile(real):
        return {
            "ok": False,
            "kind": "mpv",
            "message": "找不到 MPV 執行檔，請重新瀏覽選擇 mpv.exe",
            "path": path or "",
            "version": "",
        }
    if not real.lower().endswith(".exe"):
        return {
            "ok": False,
            "kind": "mpv",
            "message": "選到的不是 .exe（請選 mpv.exe）",
            "path": real,
            "version": "",
        }
    code, out = _run_version(real, ["--version"])
    # mpv --version 通常 exit 0，stdout 含 "mpv 0.x"
    m = re.search(r"mpv\s+([0-9][0-9A-Za-z.\-+]*)", out, re.I)
    version = m.group(1) if m else ""
    if code == 0 or version or "mpv" in out.lower():
        return {
            "ok": True,
            "kind": "mpv",
            "message": f"MPV 可用{('：' + version) if version else ''}",
            "path": real,
            "version": version,
        }
    return {
        "ok": False,
        "kind": "mpv",
        "message": f"MPV 無法執行（exit={code}）：{(out or '無輸出')[:120]}",
        "path": real,
        "version": "",
    }


def validate_vlc(path: str) -> dict:
    real = _resolve(path)
    if not real or not os.path.isfile(real):
        return {
            "ok": False,
            "kind": "vlc",
            "message": "找不到 VLC 執行檔，請重新瀏覽選擇 vlc.exe",
            "path": path or "",
            "version": "",
        }
    if not real.lower().endswith(".exe"):
        return {
            "ok": False,
            "kind": "vlc",
            "message": "選到的不是 .exe（請選 vlc.exe）",
            "path": real,
            "version": "",
        }
    try:
        with open(real, "rb") as f:
            if f.read(2) != b"MZ":
                return {
                    "ok": False,
                    "kind": "vlc",
                    "message": "不是有效的 Windows 可執行檔（缺少 MZ 標頭）",
                    "path": real,
                    "version": "",
                }
    except OSError as e:
        return {
            "ok": False,
            "kind": "vlc",
            "message": f"無法讀取執行檔：{e}",
            "path": real,
            "version": "",
        }

    # VLC 在 Windows 下 --version 可能不輸出主控台；檔案存在且為有效 PE 即視為可用。
    version = ""
    try:
        code, out = _run_version(real, ["--version"], timeout=8)
        m = re.search(
            r"VLC\s+media\s+player\s+([0-9][0-9A-Za-z.\-+]*)"
            r"|VLC\s+([0-9]+\.[0-9][0-9A-Za-z.\-+]*)",
            out,
            re.I,
        )
        version = (m.group(1) or m.group(2) or "") if m else ""
        if code == 0 or version or "vlc" in out.lower():
            return {
                "ok": True,
                "kind": "vlc",
                "message": f"VLC 可用{('：' + version) if version else ''}",
                "path": real,
                "version": version,
            }
    except Exception:
        pass

    return {
        "ok": True,
        "kind": "vlc",
        "message": f"VLC 檔案有效（未偵測到版本字串）",
        "path": real,
        "version": version,
    }


def validate_libmpv(path: str) -> dict:
    real = _resolve(path)
    if not real or not os.path.isfile(real):
        # 也嘗試專案預設搜尋
        try:
            from . import libmpv_player

            found = libmpv_player.find_libmpv_dll(path or None)
        except Exception:
            found = None
        if not found:
            return {
                "ok": False,
                "kind": "libmpv",
                "message": "找不到 libmpv DLL",
                "path": path or "",
                "version": "",
            }
        real = found
    if not real.lower().endswith(".dll"):
        return {
            "ok": False,
            "kind": "libmpv",
            "message": "選到的不是 .dll",
            "path": real,
            "version": "",
        }
    try:
        with open(real, "rb") as f:
            mz = f.read(2)
        if mz != b"MZ":
            return {
                "ok": False,
                "kind": "libmpv",
                "message": "不是有效的 Windows DLL（缺少 MZ 標頭）",
                "path": real,
                "version": "",
            }
    except OSError as e:
        return {
            "ok": False,
            "kind": "libmpv",
            "message": f"無法讀取 DLL：{e}",
            "path": real,
            "version": "",
        }

    # 嘗試實際載入（python-mpv 需先找到 DLL）
    try:
        import ctypes

        ctypes.WinDLL(real)
    except OSError as e:
        # PE 存在但載入失敗（可能缺依賴）→ 回報失敗
        return {
            "ok": False,
            "kind": "libmpv",
            "message": f"DLL 檔案存在但載入失敗：{str(e)[:120]}",
            "path": real,
            "version": "",
        }

    # 第二關：與「實際播放」同一條路徑 —— import mpv（python-mpv 綁定）也要成功，
    # 否則設定測試說可用、按下播放卻報錯（兩關都過才算真的可用）。
    try:
        from . import libmpv_player

        ready = libmpv_player.available()
        err = "" if ready else (libmpv_player.load_error() or "未知原因")
    except Exception as e:  # noqa: BLE001
        ready = False
        err = str(e)
    if not ready:
        return {
            "ok": False,
            "kind": "libmpv",
            "message": f"DLL 已載入，但播放綁定失敗：{err[:160]}",
            "path": real,
            "version": "",
        }
    return {
        "ok": True,
        "kind": "libmpv",
        "message": "libmpv 可用（DLL 與播放綁定皆通過）",
        "path": real,
        "version": "",
    }


def validate_path(kind: str, path: str, probe: bool = True) -> dict:
    """統一入口：kind = cookies | mpv | vlc | libmpv"""
    k = (kind or "").lower()
    if k == "cookies":
        return validate_cookies(path, probe=probe)
    if k == "mpv":
        return validate_mpv(path)
    if k == "vlc":
        return validate_vlc(path)
    if k == "libmpv":
        return validate_libmpv(path)
    return {"ok": False, "kind": k, "message": f"未知類型：{kind}", "path": path}
