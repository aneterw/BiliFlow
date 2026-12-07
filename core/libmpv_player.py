"""
libmpv_player.py — 內部 libmpv 播放（Phase 8：回到 force_window 疊加設計）

實測結論（2026-12 診斷）：
- libmpv 可正常播放 bilibili DASH 雙串流；ytdl_hook 的無 Referer 預探會被
  CDN 403 並中止 loadfile → 必須 ytdl=no
- os=akam（海外鏡像）URL 對 mpv 內建 curl 必 403（urllib 同 URL 卻 206）
  → play.py 選流優先非 akam
- AV1 串流軟解會把機器拖死 → 選流優先非 av01 + hwdec=auto-safe
- wid 真嵌入在 App 環境（WebView2 合成 + 跨執行緒 DPI 感知不一致）實測
  卡頓嚴重、座標混沌 → 已移除，回到 force_window 疊在 video 區的最初設計
- 幾何用「比例定位」：前端傳 video 區佔 client 的百分比，後端以同一執行緒
  的 GetClientRect/ClientToScreen 換算（比例是 DPI 不變量，不會錯位）
- 失敗時把 mpv log 尾端寫入 mpv_debug.log，方便事後診斷

關鍵約束（Windows）：
- mpv 存取需加鎖；stop() 只設旗標，由播放緒自行 teardown（避免 join 死結）
- 幾何唯一事實來源是 self._screen_rect；reposition() 與 _locate 共用它
"""

from __future__ import annotations

import collections
import ctypes
import os
import threading
import time
from typing import Callable

from .paths import app_path, resource_path

REFERRER = "https://www.bilibili.com/"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

URL_GUARD_SECONDS = 1.0
# 輪詢式載入確認：loadfile 後先等離開 idle，再等 time_pos 真正前進
IDLE_EXIT_TIMEOUT = 8.0        # 等待離開 idle 的上限
PLAY_START_TIMEOUT = 20.0      # 等待 time_pos > PLAY_START_POS 的上限
PLAY_START_POS = 0.3           # 視為「真的在播」的時間位置
LOAD_RETRY_WAIT = 3.0
LOAD_RETRIES = 3
AUDIO_ADD_WAIT = 2.0           # 影像穩定後再掛音軌
AUDIO_ADD_RETRIES = 4
AUDIO_ADD_DELAY = 0.8
AUDIO_VERIFY_WAIT = 1.0
STALL_TIMEOUT = 12.0           # 播放中回到 idle 且無進度的判定時間
WATCHDOG_SECONDS = 60 * 60 * 4
WID_VO_TIMEOUT = 6.0           # wid 模式等待 vo-configured 的上限

_DLL_CANDIDATES = [
    resource_path("lib", "libmpv-2.dll"),
]

_mpv_mod = None
_mpv_path: str | None = None
_load_error: str | None = None
_load_lock = threading.Lock()

# 隱藏子視窗（保留相容；force_window 模式不依賴它）
_child_hwnd: int | None = None
_parent_hwnd: int | None = None
_child_lock = threading.Lock()


class _LogRing:
    """mpv log 環形緩衝；失敗時取尾端寫 debug log。"""

    def __init__(self, maxlen: int = 600):
        self._buf: collections.deque[str] = collections.deque(maxlen=maxlen)
        self._lock = threading.Lock()

    def add(self, level: str, prefix: str, text: str) -> None:
        with self._lock:
            self._buf.append(f"[{level}] {prefix}: {text.strip()}")

    def tail(self, n: int = 15) -> list[str]:
        with self._lock:
            return list(self._buf)[-n:]


_LOG_RING = _LogRing()


def log_ui(msg: str) -> None:
    """UI/播放器建立過程中的起動記錄（即時寫入 mpv_debug.log）。"""
    try:
        path = app_path("mpv_debug.log")
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"[ui {time.strftime('%H:%M:%S')}] {msg}\n")
    except Exception:
        pass


def _log_wid_fallback(reason: str) -> None:
    """wid 嵌入不可用時記錄原因：進 ring + 立即落盤（備援是靜默的，不落盤就看不到）。"""
    line = f"[warn] internal: wid 嵌入改用 force_window —— {reason}"
    _LOG_RING.add("warn", "internal", f"wid 嵌入改用 force_window —— {reason}")
    try:
        path = app_path("mpv_debug.log")
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"\n----- {time.strftime('%Y-%m-%d %H:%M:%S')} wid fallback -----\n")
            f.write(line + "\n")
    except Exception:
        pass


def find_libmpv_dll(configured: str | None = None) -> str | None:
    if configured and os.path.isfile(configured):
        return configured
    try:
        from . import settings

        cfg_path = settings.get("libmpv_dll", "") or ""
        if cfg_path:
            candidates = [cfg_path]
            # 相對路徑以專案根目錄為基準（內建 lib/libmpv-2.dll）
            if not os.path.isabs(cfg_path):
                candidates.insert(0, resource_path(*cfg_path.split("/")))
                candidates.insert(1, app_path(*cfg_path.split("/")))
            for p in candidates:
                if os.path.isfile(p):
                    return p
    except Exception:
        pass
    for p in _DLL_CANDIDATES:
        if os.path.isfile(p):
            return p
    return None


def load_error() -> str:
    """最近一次 mpv 載入失敗的真實原因（成功後清空）。"""
    return _load_error or ""


def _log_load_error(msg: str) -> None:
    """mpv 載入失敗原因落盤（與 log_ui 同檔）。"""
    try:
        path = app_path("mpv_debug.log")
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] mpv 載入失敗：{msg}\n")
    except Exception:
        pass


def _ensure_mpv() -> tuple[object | None, str | None]:
    global _mpv_mod, _mpv_path, _load_error
    with _load_lock:
        if _mpv_mod is not None:
            return _mpv_mod, _mpv_path
        dll = find_libmpv_dll()
        if not dll:
            _load_error = "找不到 libmpv-2.dll，請在設定中指定路徑"
            return None, None
        dll_dir = os.path.dirname(os.path.abspath(dll))
        path_env = os.environ.get("PATH", "")
        if dll_dir.lower() not in path_env.lower():
            os.environ["PATH"] = dll_dir + os.pathsep + path_env
        win_err = ""
        try:
            import ctypes

            ctypes.WinDLL(dll)
        except OSError as e:
            # 記錄但不放棄：mpv.py 自己會再載一次
            win_err = str(e)
        try:
            import mpv  # noqa: PLC0415

            _mpv_mod = mpv
            _mpv_path = dll
            _load_error = None
            return _mpv_mod, _mpv_path
        except Exception as e:
            # 不再靜默吞掉：保留真實原因供播放/測試回報
            if isinstance(e, ModuleNotFoundError):
                _load_error = (
                    "缺少 Python 套件 mpv（請執行 python -m pip install mpv）"
                    f" — {e}"
                )
            else:
                _load_error = f"libmpv 載入失敗：{e}"
            if win_err:
                _load_error += f"（WinDLL: {win_err}）"
            _log_load_error(_load_error)
            return None, None


def available() -> bool:
    mod, _ = _ensure_mpv()
    return mod is not None


def _win32():
    import win32con  # noqa: PLC0415
    import win32gui  # noqa: PLC0415

    return win32gui, win32con


def get_main_hwnd(window=None) -> int | None:
    if window is not None:
        try:
            native = getattr(window, "native", None)
            if native is not None:
                h = getattr(native, "Handle", None)
                if h is not None:
                    if hasattr(h, "ToInt32"):
                        return int(h.ToInt32())
                    return int(h)
        except Exception:
            pass
        try:
            title = getattr(window, "title", None) or "BiliFlow"
            win32gui, _ = _win32()
            hwnd = win32gui.FindWindow(None, title)
            if hwnd:
                return hwnd
        except Exception:
            pass
    try:
        win32gui, _ = _win32()
        hwnd = win32gui.FindWindow(None, "BiliFlow")
        if hwnd:
            return hwnd
    except Exception:
        pass
    return None


def init_ui_window(parent_hwnd: int, rect: dict | None = None) -> bool:
    """在 UI 執行緒預先建立嵌入用子視窗（wid 模式的渲染目標）。"""
    global _child_hwnd, _parent_hwnd
    if not parent_hwnd:
        return False
    win32gui, win32con = _win32()
    r = rect or {"x": 8, "y": 8, "w": 480, "h": 270}
    x = max(0, int(r.get("x", 8)))
    y = max(0, int(r.get("y", 8)))
    w = max(80, int(r.get("w", 480)))
    h = max(60, int(r.get("h", 270)))

    with _child_lock:
        _parent_hwnd = parent_hwnd
        if _child_hwnd and win32gui.IsWindow(_child_hwnd):
            try:
                win32gui.MoveWindow(_child_hwnd, x, y, w, h, True)
                win32gui.ShowWindow(_child_hwnd, win32con.SW_HIDE)
            except Exception:
                pass
            return True
        try:
            _child_hwnd = win32gui.CreateWindowEx(
                0,
                "Static",
                "",
                win32con.WS_CHILD | win32con.SS_BLACKRECT,  # 先不 WS_VISIBLE
                x,
                y,
                w,
                h,
                parent_hwnd,
                None,
                None,
                None,
            )
        except Exception as e:
            _child_hwnd = None
            log_ui(f"CreateWindowEx 失敗: {e}")
            return False
        log_ui(f"嵌入子視窗已建立 hwnd={_child_hwnd} parent={parent_hwnd}")
        return bool(_child_hwnd)


def _get_child_hwnd() -> int | None:
    try:
        with _child_lock:
            hwnd = _child_hwnd
        win32gui, _ = _win32()
        if hwnd and win32gui.IsWindow(hwnd):
            return int(hwnd)
    except Exception:
        pass
    return None


def _show_child_at(screen: dict) -> bool:
    """顯示嵌入子視窗並對位到 video 區、拉到 sibling 最上層。

    注意：WS_CHILD 的 SetWindowPos 座標是「父視窗 client 相對座標」，
    不是螢幕座標——必須把螢幕座標減去 client 原點。
    """
    hwnd = _get_child_hwnd()
    if not hwnd:
        return False
    try:
        win32gui, win32con = _win32()
        x = int(screen.get("x", 0))
        y = int(screen.get("y", 0))
        with _child_lock:
            parent = _parent_hwnd
        if parent:
            class _PT(ctypes.Structure):
                _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

            pt = _PT(0, 0)
            ctypes.windll.user32.ClientToScreen(int(parent), ctypes.byref(pt))
            x -= int(pt.x)
            y -= int(pt.y)
        win32gui.SetWindowPos(
            hwnd,
            win32con.HWND_TOP,  # 子視窗：排在 sibling（WebView2）最上
            x,
            y,
            int(screen.get("w", 480)),
            int(screen.get("h", 270)),
            win32con.SWP_SHOWWINDOW,
        )
        win32gui.ShowWindow(hwnd, win32con.SW_SHOW)
        return True
    except Exception:
        return False


def hide_child() -> None:
    if not _child_hwnd:
        return
    try:
        win32gui, win32con = _win32()
        if win32gui.IsWindow(_child_hwnd):
            win32gui.ShowWindow(_child_hwnd, win32con.SW_HIDE)
    except Exception:
        pass


def destroy_child_window() -> None:
    """只應在 UI 執行緒呼叫（視窗關閉時）。"""
    global _child_hwnd, _parent_hwnd
    with _child_lock:
        hwnd = _child_hwnd
        _child_hwnd = None
        _parent_hwnd = None
    if not hwnd:
        return
    try:
        win32gui, _ = _win32()
        if win32gui.IsWindow(hwnd):
            win32gui.DestroyWindow(hwnd)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# 幾何
# ---------------------------------------------------------------------------

def _viewport_to_screen(parent_hwnd: int, rect: dict) -> dict:
    """前端 viewport → 螢幕座標（DPI 不變量版）。

    前端傳「比例」fx/fy/fw/fh（video 區佔 client 的百分比），
    後端用「同一執行緒」的 GetClientRect 換算再 ClientToScreen——
    GetClientRect / ClientToScreen / SetWindowPos 全在同一執行緒、
    同一 DPI 認知空間內，比例在任何 DPI 縮放下都不會錯位。
    """
    try:
        fx = float(rect.get("fx"))
        fy = float(rect.get("fy"))
        fw = float(rect.get("fw"))
        fh = float(rect.get("fh"))
    except Exception:
        # 舊前端相容：用 x/innerW 推比例
        try:
            iw = float(rect.get("innerW") or 0)
            ih = float(rect.get("innerH") or 0)
            fx = int(rect.get("x", 40)) / iw if iw > 0 else 0.2
            fy = int(rect.get("y", 40)) / ih if ih > 0 else 0.2
            fw = int(rect.get("w", 480)) / iw if iw > 0 else 0.6
            fh = int(rect.get("h", 270)) / ih if ih > 0 else 0.4
        except Exception:
            fx, fy, fw, fh = 0.2, 0.2, 0.6, 0.4
    fx = min(max(fx, 0.0), 1.0)
    fy = min(max(fy, 0.0), 1.0)
    fw = min(max(fw, 0.05), 1.0)
    fh = min(max(fh, 0.05), 1.0)

    cw, ch = 1585, 962
    try:
        win32gui, _ = _win32()
        rc = win32gui.GetClientRect(int(parent_hwnd or 0))
        if int(rc[2]) > 0:
            cw, ch = int(rc[2]), int(rc[3])
    except Exception:
        pass
    w = max(320, int(round(fw * cw)))
    h = max(180, int(round(fh * ch)))
    x = int(round(fx * cw))
    y = int(round(fy * ch))
    if parent_hwnd:
        try:
            class _PT(ctypes.Structure):
                _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

            pt = _PT(x, y)
            ctypes.windll.user32.ClientToScreen(int(parent_hwnd), ctypes.byref(pt))
            return {"x": int(pt.x), "y": int(pt.y), "w": w, "h": h}
        except Exception:
            pass
    return {"x": x, "y": y, "w": w, "h": h}


# mpv force_window 標題固定前綴（含間隔點，避免誤抓主視窗 "BiliFlow"）
MPV_TITLE_PREFIX = "BiliFlow · "


def _find_mpv_window(title_prefix: str, timeout: float = 5.0, exclude: int = 0) -> int | None:
    """找 force_window 建出的 mpv 視窗。

    - 必須以 title_prefix 開頭（預設 "BiliFlow · "），主視窗標題僅 "BiliFlow" 不會命中
    - exclude：排除的 hwnd（主視窗），雙重保險
    """
    try:
        win32gui, _ = _win32()
    except Exception:
        return None
    deadline = time.time() + timeout
    needle = title_prefix or MPV_TITLE_PREFIX
    exclude = int(exclude or 0)
    while time.time() < deadline:
        found: int | None = None

        def _cb(h, _):
            nonlocal found
            try:
                if exclude and h == exclude:
                    return True
                t = win32gui.GetWindowText(h)
                # 必須「開頭」匹配，且可見
                if (
                    t
                    and t.startswith(needle)
                    and win32gui.IsWindowVisible(h)
                ):
                    found = h
                    return False
            except Exception:
                pass
            return True

        try:
            win32gui.EnumWindows(_cb, None)
        except Exception:
            pass
        if found:
            return found
        time.sleep(0.1)
    return None


def _clamp_to_client(screen: dict, parent_hwnd: int) -> dict:
    """把視窗矩形钳制進主視窗 client 區（螢幕座標）——force_window 絕不超出 App。"""
    try:
        win32gui, _ = _win32()
        ph = int(parent_hwnd or 0)
        if not ph:
            return screen
        rc = win32gui.GetClientRect(ph)

        class _PT(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

        pt = _PT(0, 0)
        ctypes.windll.user32.ClientToScreen(ph, ctypes.byref(pt))
        cx0, cy0 = int(pt.x), int(pt.y)
        cx1, cy1 = cx0 + int(rc[2]), cy0 + int(rc[3])
        w = max(160, min(int(screen.get("w", 480)), cx1 - cx0))
        h = max(90, min(int(screen.get("h", 270)), cy1 - cy0))
        x = min(max(int(screen.get("x", cx0)), cx0), cx1 - w)
        y = min(max(int(screen.get("y", cy0)), cy0), cy1 - h)
        return {"x": x, "y": y, "w": w, "h": h}
    except Exception:
        return screen


def _place_mpv_window(hwnd: int, screen: dict, parent_hwnd: int) -> bool:
    """把 mpv 視窗對位到 video 區域螢幕座標。

    安全：絕不對 parent_hwnd（主視窗）做 SetWindowPos/SetWindowLong。
    """
    if not hwnd:
        return False
    parent_hwnd = int(parent_hwnd or 0)
    if parent_hwnd and hwnd == parent_hwnd:
        return False
    try:
        win32gui, win32con = _win32()
        # 再確認標題，避免抓錯
        try:
            t = win32gui.GetWindowText(hwnd) or ""
            if not t.startswith(MPV_TITLE_PREFIX):
                return False
        except Exception:
            return False
        # 無邊框置頂層，蓋在 video 區域上（模擬嵌入）
        try:
            style = win32gui.GetWindowLong(hwnd, win32con.GWL_STYLE)
            style = (style & ~win32con.WS_CAPTION) & ~win32con.WS_THICKFRAME
            style |= win32con.WS_POPUP | win32con.WS_VISIBLE
            win32gui.SetWindowLong(hwnd, win32con.GWL_STYLE, style)
        except Exception:
            pass
        # 設 owner 為主視窗：跟隨主視窗 z-order / 最小化
        if parent_hwnd:
            try:
                win32gui.SetWindowLong(
                    hwnd, win32con.GWL_HWNDPARENT, parent_hwnd
                )
            except Exception:
                pass
        screen = _clamp_to_client(screen, parent_hwnd)
        win32gui.SetWindowPos(
            hwnd,
            win32con.HWND_TOP,
            int(screen["x"]),
            int(screen["y"]),
            int(screen["w"]),
            int(screen["h"]),
            win32con.SWP_SHOWWINDOW,
        )
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
# 播放
# ---------------------------------------------------------------------------

class _InternalPlayer:
    def __init__(self):
        self._player = None
        self._player_lock = threading.RLock()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._on_done: Callable[[dict], None] | None = None
        self._title = ""
        self._generation = 0
        self._mpv_hwnd: int | None = None
        self._mpv_hwnds: set[int] = set()
        self._parent_hwnd = 0
        self._wid_mode = False
        # 幾何唯一事實來源：_locate 與 reposition 共用
        self._screen_rect: dict = {"x": 40, "y": 40, "w": 960, "h": 540}

    @property
    def running(self) -> bool:
        with self._player_lock:
            return self._player is not None

    def stop(self) -> None:
        """請求停止；只設旗標 + 嘗試 quit，不 join（避免 UI 緒被拖死）。"""
        self._stop.set()
        self._wid_mode = False
        with self._player_lock:
            p = self._player
        if p is not None:
            try:
                p.command("quit")
            except Exception:
                pass
        self._close_mpv_windows()
        hide_child()

    def _close_mpv_windows(self) -> None:
        try:
            win32gui, win32con = _win32()
            with self._player_lock:
                hwnds = list(self._mpv_hwnds)
                self._mpv_hwnds.clear()
            self._mpv_hwnd = None
            for h in hwnds:
                try:
                    if win32gui.IsWindow(h):
                        win32gui.ShowWindow(h, win32con.SW_HIDE)
                        win32gui.PostMessage(h, win32con.WM_CLOSE, 0, 0)
                except Exception:
                    pass
        except Exception:
            pass

    def pause(self) -> dict:
        """切換暫停/播放，回傳當前 paused 狀態。"""
        with self._player_lock:
            p = self._player
        if p is None:
            return {"ok": False, "message": "沒有正在播放的影片", "paused": None}
        try:
            with self._player_lock:
                current = bool(getattr(p, "pause", False))
                p.pause = not current
            return {"ok": True, "paused": not current, "message": ""}
        except Exception as e:
            return {"ok": False, "message": str(e), "paused": None}

    def seek(self, seconds: float, absolute: bool = False) -> dict:
        """跳轉。absolute=True 表示絕對位置（進度條），否則相對偏移。"""
        with self._player_lock:
            p = self._player
        if p is None:
            return {"ok": False, "message": "沒有正在播放的影片"}
        try:
            mode = "absolute" if absolute else "relative"
            with self._player_lock:
                p.command("seek", str(float(seconds)), mode)
            return {"ok": True, "message": ""}
        except Exception as e:
            return {"ok": False, "message": str(e)}

    def status(self) -> dict:
        with self._player_lock:
            p = self._player
        if p is None:
            return {
                "running": False,
                "dll": _mpv_path,
                "paused": None,
                "time_pos": 0,
                "duration": 0,
            }
        try:
            with self._player_lock:
                paused = bool(getattr(p, "pause", False))
                tpos = float(getattr(p, "time_pos", 0) or 0)
                dur = float(getattr(p, "duration", 0) or 0)
        except Exception:
            paused, tpos, dur = None, 0, 0
        return {
            "running": True,
            "dll": _mpv_path,
            "paused": paused,
            "time_pos": tpos,
            "duration": dur,
        }

    def reposition(self, rect: dict) -> dict:
        """前端 video 區域改變（換影片解析度 / 視窗縮放）後重新對位。"""
        with self._player_lock:
            self._screen_rect = _viewport_to_screen(self._parent_hwnd, rect or {})
            screen = dict(self._screen_rect)
            hwnd = self._mpv_hwnd
            parent = self._parent_hwnd
        if hwnd and hwnd != int(parent or 0):
            try:
                win32gui, _ = _win32()
                if win32gui.IsWindow(hwnd):
                    ok = _place_mpv_window(hwnd, screen, parent)
                    return {"ok": bool(ok), "pending": False}
            except Exception:
                pass
        return {"ok": True, "pending": True}

    def play(
        self,
        video_url: str,
        audio_url: str | None,
        parent_hwnd: int,
        rect: dict,
        title: str,
        on_done: Callable[[dict], None],
    ) -> dict:
        mod, dll = _ensure_mpv()
        if mod is None:
            return {
                "ok": False,
                "message": _load_error or "找不到 libmpv-2.dll，請在設定中指定路徑",
            }

        # 換片：先停舊的（非自等、不 join）
        if self._thread and self._thread.is_alive():
            self._stop.set()
            with self._player_lock:
                old_p = self._player
            if old_p is not None:
                try:
                    old_p.command("quit")
                except Exception:
                    pass
            self._close_mpv_windows()
            # 給舊緒一點時間收尾，但不長等
            self._thread.join(timeout=0.8)

        # 幾何：前端量測的 video 區域（不含控制列）→ 後端實測縮放 → 螢幕座標
        with self._player_lock:
            self._parent_hwnd = int(parent_hwnd or 0)
            self._screen_rect = _viewport_to_screen(self._parent_hwnd, rect or {})
            screen = dict(self._screen_rect)
        geometry = f"{screen['w']}x{screen['h']}+{screen['x']}+{screen['y']}"
        win_title = f"{MPV_TITLE_PREFIX}{title or 'player'}"[:80]

        self._stop.clear()
        self._on_done = on_done
        self._title = title or ""
        self._generation += 1
        gen = self._generation
        self._mpv_hwnd = None

        # 共用選項：分開設 user-agent/referrer（勿用 http_header_fields）
        # hwdec=no：與外部 mpv 相同的預設（軟解不吃 GPU；AV1 已在選流時避開）
        # 音軌於影片緩衝階段就併入（見 _load_video）→ 音畫從第 0 秒同步
        base_opts = dict(
            vo="gpu",  # 此 DLL 無 gdi，必須 gpu
            hwdec="no",
            keep_open="yes",
            idle="yes",
            input_default_bindings="yes",
            input_vo_keyboard="yes",
            osc=True,
            user_agent=USER_AGENT,
            referrer=REFERRER,
            stream_lavf_o="reconnect=1,reconnect_streamed=1,reconnect_delay_max=5",
            demuxer_max_bytes="50MiB",
            ao="wasapi",
            pause=False,
            ytdl="no",
            title=win_title,
            log_handler=_LOG_RING.add,
            loglevel="info",
        )

        # 回到最初設計：force_window 獨立視窗疊在 video 區上。
        # （wid 真嵌入在 App 環境會與 WebView2 搶合成、且 DPI 跨執行緒座標混沌，
        #   實測卡頓嚴重，已移除。）
        # autofit：視窗尺寸鎖在 video 區內（mpv 不會自己放大到影片尺寸）
        # 位置不交給 mpv（geometry 會在影片載入時被重新套用），
        # 全權由 _place_mpv_window 的 SetWindowPos + client 鉗制負責
        # 建立 mpv 實例：不同 build 支援的選項集合不同（精簡 build 缺
        # osc / ytdl / input_* 等），逐輪剔除「此 build 不存在」的選項再
        # 重試，全功能與精簡 DLL 都相容。
        create_opts = dict(
            force_window="yes",
            autofit=f"{screen['w']}x{screen['h']}",
            ontop="yes",
            **base_opts,
        )
        player = None
        last_err = ""
        for _ in range(len(create_opts) + 1):
            try:
                player = mod.MPV(**create_opts)
                break
            except AttributeError as e:
                last_err = str(e)
                missing = None
                try:
                    # python-mpv 錯誤訊息形如
                    # ('mpv option does not exist', -5, (handle, b'osc', b'yes'))
                    missing = e.args[2][1].decode()
                except Exception:
                    pass
                key = (missing or "").replace("-", "_")
                if not key or key not in create_opts:
                    break
                del create_opts[key]
        if player is None:
            with self._player_lock:
                _log_load_error(f"初始化失敗: {last_err[:160]}")
            return {"ok": False, "message": f"libmpv 初始化失敗: {last_err[:120]}"}

        # ytdl=no：全功能 DLL 內建 ytdl_hook，會用無 Referer 的請求預探 URL，
        # bilibili 簽名 URL 一律 403 → loadfile 被中止。上面逐輪剔除已涵蓋：
        # 全功能 build 保留 ytdl=no；精簡 build 沒有 ytdl_hook，自然略過。

        with self._player_lock:
            old = self._player
            self._player = player
        if old is not None:
            self._teardown_player(old)

        # 點影片畫面 = 暫停/繼續（mpv 視窗有焦點時生效；App 按鈕照常）
        try:
            player.command("keybind", "MBTN_LEFT", "cycle pause")
        except Exception:
            try:
                player.keybinding("MBTN_LEFT", "cycle pause")
            except Exception:
                pass

        # 背景找視窗並對位（不佔 UI 緒）；排除主視窗，避免誤改主視窗大小/樣式
        threading.Thread(target=self._locate_window, daemon=True).start()

        self._thread = threading.Thread(
            target=self._run,
            args=(player, video_url, audio_url, gen),
            daemon=True,
        )
        self._thread.start()
        return {"ok": True, "message": "", "player": "internal", "dll": dll}

    def _teardown_player(self, player) -> None:
        try:
            player.command("quit")
        except Exception:
            pass
        try:
            player.terminate()
        except Exception:
            pass

    def _locate_window(self) -> None:
        hwnd = _find_mpv_window(
            MPV_TITLE_PREFIX, timeout=5.0, exclude=int(self._parent_hwnd or 0)
        )
        if hwnd and not self._stop.is_set():
            with self._player_lock:
                screen_now = dict(self._screen_rect)
                parent_now = self._parent_hwnd
            if _place_mpv_window(hwnd, screen_now, parent_now):
                with self._player_lock:
                    self._mpv_hwnd = hwnd
                    self._mpv_hwnds.add(hwnd)

    # -- 載入 ---------------------------------------------------------------

    def _load_video(
        self, player, video_url: str, audio_url: str | None = None
    ) -> tuple[bool, str]:
        """loadfile + 輪詢，直到 mpv 真正開始播放（time_pos 前進）。

        audio_url 有值時：影片一離開 idle（開始緩衝）就立即併入音軌，
        mpv 會等所有軌道就緒才起播 → 音畫從第 0 秒同步。
        回傳 (ok, err)。輪詢取代舊版 0.2s/1.2s 快照判定——
        網路串流開檔可能要數秒，快照會誤判而反覆重試。
        """
        last_err = ""
        for attempt in range(1, LOAD_RETRIES + 1):
            if self._stop.is_set():
                return False, "已停止"
            try:
                with self._player_lock:
                    player.command("loadfile", video_url, "replace")
            except Exception as e:
                last_err = f"loadfile 指令失敗: {e}"
                if attempt < LOAD_RETRIES:
                    time.sleep(LOAD_RETRY_WAIT)
                continue

            # 階段 1：離開 idle（≤ IDLE_EXIT_TIMEOUT）
            t0 = time.time()
            left_idle = False
            while time.time() - t0 < IDLE_EXIT_TIMEOUT:
                if self._stop.is_set():
                    return False, "已停止"
                try:
                    with self._player_lock:
                        if not bool(player.idle_active):
                            left_idle = True
                            break
                except Exception:
                    pass
                time.sleep(0.2)
            if not left_idle:
                last_err = "loadfile 後 mpv 仍在 idle（URL 失效或 403）"
                if attempt < LOAD_RETRIES:
                    time.sleep(LOAD_RETRY_WAIT)
                continue

            # 影片開始緩衝時立即併入音軌（mpv 等軌道就緒才起播 → 0 秒空白）
            if audio_url and not self._stop.is_set():
                try:
                    with self._player_lock:
                        player.command("audio-add", audio_url, "select")
                except Exception:
                    pass  # 失敗不阻擋；之後的 _attach_audio 會重試

            # 階段 2：真正開始播放（≤ PLAY_START_TIMEOUT）
            t1 = time.time()
            gave_up = False
            while time.time() - t1 < PLAY_START_TIMEOUT:
                if self._stop.is_set():
                    return False, "已停止"
                try:
                    with self._player_lock:
                        idle = bool(player.idle_active)
                        eof = bool(getattr(player, "eof_reached", False))
                        tpos = float(getattr(player, "time_pos", 0) or 0)
                except Exception as e:
                    last_err = f"讀取播放狀態失敗: {e}"
                    gave_up = True
                    break
                if tpos > PLAY_START_POS:
                    return True, ""
                if eof or idle:
                    last_err = "mpv 開檔失敗回到 idle（CDN 403 或 URL 過期）"
                    gave_up = True
                    break
                time.sleep(0.3)
            if not gave_up and time.time() - t1 >= PLAY_START_TIMEOUT:
                last_err = f"{PLAY_START_TIMEOUT:.0f} 秒內未開始播放（網路或 CDN 問題）"
            if attempt < LOAD_RETRIES:
                time.sleep(LOAD_RETRY_WAIT)
        return False, last_err or "影像載入失敗"

    def _audio_active(self, player) -> bool:
        """目前是否有被選中的音訊軌。"""
        try:
            with self._player_lock:
                tl = player.track_list
            for tr in tl or []:
                if tr.get("type") == "audio" and tr.get("selected"):
                    return True
        except Exception:
            pass
        try:
            with self._player_lock:
                aid = player.aid
            return aid not in (None, False, "no", "auto", 0, "0")
        except Exception:
            return False

    def _attach_audio(self, player, audio_url: str) -> str | None:
        """掛音軌；成功回 None，失敗回原因（影片仍會繼續播）。"""
        if self._audio_active(player):
            return None
        last_err = ""
        for attempt in range(1, AUDIO_ADD_RETRIES + 1):
            if self._stop.is_set():
                return "已停止"
            try:
                with self._player_lock:
                    player.command("audio-add", audio_url, "select")
                time.sleep(AUDIO_VERIFY_WAIT)
                if self._audio_active(player):
                    return None
                last_err = "audio-add 後無選中音軌"
            except Exception as e:
                last_err = str(e)
            if attempt < AUDIO_ADD_RETRIES:
                time.sleep(AUDIO_ADD_DELAY)
        # 最後手段：直接指 aid=1
        try:
            with self._player_lock:
                player.aid = 1
            time.sleep(0.5)
            if self._audio_active(player):
                return None
        except Exception:
            pass
        return last_err or "音訊載入失敗"

    # -- 主流程 ---------------------------------------------------------------

    def _run(
        self,
        player,
        video_url: str,
        audio_url: str | None,
        gen: int,
    ) -> None:
        result = {"ok": False, "message": "未知錯誤", "title": self._title}
        try:
            # 取流後等保護期再 loadfile（bilibili URL 生成後需短暫緩衝）
            if self._stop.wait(URL_GUARD_SECONDS):
                result = {"ok": False, "message": "已停止", "title": self._title}
                return

            loaded, err = self._load_video(player, video_url, audio_url)
            if not loaded:
                result = {
                    "ok": False,
                    "message": f"影像載入失敗: {err}",
                    "title": self._title,
                }
                return

            # 音軌已在緩衝階段併入；這裡只驗證，沒掛上才走 audio-add 兜底
            warning = ""
            if audio_url and not self._stop.is_set():
                time.sleep(AUDIO_ADD_WAIT)
                audio_err = None if self._audio_active(player) else (
                    self._attach_audio(player, audio_url)
                )
                if audio_err:
                    warning = f"音訊載入失敗（影片繼續播放）: {audio_err}"
                    try:
                        with self._player_lock:
                            player.mute = False
                            player.volume = 100
                    except Exception:
                        pass

            result = {"ok": True, "message": "", "title": self._title}
            if warning:
                result["warning"] = warning
            wait_result = self._wait_end(player)
            if wait_result:
                result = wait_result
                if warning and result.get("ok"):
                    result["warning"] = warning

        except Exception as e:
            result = {"ok": False, "message": str(e), "title": self._title}
        finally:
            if not result.get("ok"):
                self._dump_debug_log(result)
            # 先回呼 UI（避免 teardown 卡住導致整個畫面凍結）
            if gen == self._generation:
                cb = self._on_done
                self._on_done = None
                if cb:
                    try:
                        cb(result)
                    except Exception:
                        pass

            # 只清理這一代 player
            with self._player_lock:
                if self._player is player:
                    self._player = None
                    do_teardown = True
                else:
                    do_teardown = False
            if do_teardown:
                try:
                    player.command("quit")
                except Exception:
                    pass
                # terminate 可能短暫阻塞；放在回呼之後
                try:
                    player.terminate()
                except Exception:
                    pass
                # 清理所有 mpv force_window 視窗：跨緒 DestroyWindow 會 deadlock，
                # 只隱藏 + WM_CLOSE 交給各視窗訊息泵自行銷毀
                self._close_mpv_windows()
                hide_child()

    def _wait_end(self, player) -> dict | None:
        deadline = time.time() + WATCHDOG_SECONDS
        saw_progress = False
        idle_since: float | None = None
        tick = 0
        while not self._stop.is_set():
            if time.time() > deadline:
                return {"ok": True, "message": "", "title": self._title, "finished": True}
            try:
                with self._player_lock:
                    eof = bool(getattr(player, "eof_reached", False))
                    idle = bool(getattr(player, "idle_active", False))
                    tpos = float(getattr(player, "time_pos", 0) or 0)
            except Exception:
                # mpv 被外部關閉（OSC 的 X 等）→ 視為播放結束
                return {"ok": True, "message": "", "title": self._title, "finished": True}
            # 每 ~2 秒檢查 mpv 視窗位置：mpv 載入影片/換解析度時會自行調整，
            # 可能蓋住控制列——只在「真的位移了」才 SetWindowPos（減少無謂操作）
            tick += 1
            if tick % 6 == 0:
                with self._player_lock:
                    hwnd = self._mpv_hwnd
                    screen = dict(self._screen_rect)
                    parent = self._parent_hwnd
                if hwnd:
                    try:
                        win32gui, _ = _win32()
                        if win32gui.IsWindow(hwnd):
                            rc = win32gui.GetWindowRect(hwnd)
                            cur = (int(rc[0]), int(rc[1]), int(rc[2]), int(rc[3]))
                            want = (
                                int(screen["x"]), int(screen["y"]),
                                int(screen["x"]) + int(screen["w"]),
                                int(screen["y"]) + int(screen["h"]),
                            )
                            if cur != want:
                                _place_mpv_window(hwnd, screen, parent)
                    except Exception:
                        pass
            if tpos > 0.5:
                saw_progress = True
                idle_since = None
            if eof:
                return {"ok": True, "message": "", "title": self._title, "finished": True}
            if idle:
                if saw_progress:
                    return {"ok": True, "message": "", "title": self._title, "finished": True}
                if idle_since is None:
                    idle_since = time.time()
                elif time.time() - idle_since > STALL_TIMEOUT:
                    return {
                        "ok": False,
                        "message": "播放中斷：mpv 回到 idle 且無進度",
                        "title": self._title,
                    }
            time.sleep(0.35)
        return {"ok": False, "message": "已停止", "title": self._title}

    def _dump_debug_log(self, result: dict) -> None:
        try:
            path = app_path("mpv_debug.log")
            with open(path, "a", encoding="utf-8") as f:
                f.write(f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n")
                f.write(f"result: {result}\n")
                for line in _LOG_RING.tail(100):
                    f.write(line + "\n")
        except Exception:
            pass


_instance: _InternalPlayer | None = None
_inst_lock = threading.Lock()


def get_instance() -> _InternalPlayer:
    global _instance
    with _inst_lock:
        if _instance is None:
            _instance = _InternalPlayer()
        return _instance


def start(
    video_url: str,
    audio_url: str | None,
    parent_hwnd: int,
    rect: dict,
    title: str = "",
    on_done: Callable[[dict], None] | None = None,
) -> dict:
    return get_instance().play(
        video_url, audio_url, parent_hwnd, rect, title, on_done or (lambda _r: None)
    )


def reposition(rect: dict) -> dict:
    return get_instance().reposition(rect)


def stop() -> None:
    get_instance().stop()


def pause_internal() -> dict:
    return get_instance().pause()


def seek_internal(seconds: float, absolute: bool = False) -> dict:
    return get_instance().seek(float(seconds), bool(absolute))


def status() -> dict:
    return get_instance().status()
