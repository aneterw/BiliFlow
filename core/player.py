"""
player.py — 外部/內部播放器啟動
Phase 3：外部 MPV / VLC
Phase 5：內部 libmpv（嵌入主視窗）
"""

import os
import shutil
import subprocess

from . import settings
from .winutil import popen_hidden

REFERRER = "https://www.bilibili.com/"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)


def _find_exe(configured: str, fallback_names: list[str]) -> str | None:
    if configured and os.path.isfile(configured):
        return configured
    for name in fallback_names:
        found = shutil.which(name)
        if found:
            return found
    return None


def play_mpv(video_url: str, audio_url: str | None = None) -> dict:
    mpv = _find_exe(settings.get("mpv_path", ""), ["mpv", "mpv.exe"])
    if not mpv:
        return {"ok": False, "message": "找不到 MPV，請在設定中指定路徑"}

    # mpv 自己的設定播放：視窗依影片解析度開，上限 90% 螢幕、置中
    cmd = [
        mpv,
        video_url,
        f"--referrer={REFERRER}",
        f"--user-agent={USER_AGENT}",
        "--force-window=immediate",
        "--autofit-larger=90%x90%",
        "--geometry=50%:50%",
        "--keep-open=no",
    ]
    if audio_url:
        cmd.insert(2, f"--audio-file={audio_url}")

    try:
        popen_hidden(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return {"ok": True, "message": "", "player": "mpv"}
    except Exception as e:
        return {"ok": False, "message": str(e)}


def play_vlc(video_url: str, audio_url: str | None = None) -> dict:
    vlc = _find_exe(settings.get("vlc_path", ""), ["vlc", "vlc.exe"])
    if not vlc:
        return {"ok": False, "message": "找不到 VLC，請在設定中指定路徑"}

    # 實證（2026-12 診斷）：
    # - VLC 的 --http-user-agent 全域選項「不會」套用到 http 模組（仍送 VLC/3.0.24
    #   → bilibili CDN 403）。必須用 MRL 選項（URL 後的獨立參數 ":http-user-agent=..."）
    # - input-slave 音訊串流同樣要內嵌 MRL 選項，否則 slave 也會 403
    # - --http-referrer（全域）正常生效
    cmd = [
        vlc,
        "--intf", "qt",
        "--http-referrer", REFERRER,
        video_url, f":http-user-agent={USER_AGENT}",
    ]
    if audio_url:
        cmd += [f"--input-slave={audio_url} :http-user-agent={USER_AGENT}"]

    try:
        popen_hidden(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return {"ok": True, "message": "", "player": "vlc"}
    except Exception as e:
        return {"ok": False, "message": str(e)}


def play_internal(
    video_url: str,
    audio_url: str | None = None,
    parent_hwnd: int = 0,
    rect: dict | None = None,
    title: str = "",
    on_done=None,
) -> dict:
    """啟動內部 libmpv；播畢/失敗經 on_done 回呼。"""
    from . import libmpv_player  # 延遲載入，避免未裝 DLL 時拖垮啟動

    if not libmpv_player.available():
        return {
            "ok": False,
            "message": (
                libmpv_player.load_error()
                or "找不到 libmpv-2.dll，請在設定中指定路徑"
            ),
        }
    return libmpv_player.start(
        video_url,
        audio_url,
        parent_hwnd,
        rect or {},
        title=title,
        on_done=on_done,
    )


def stop_internal() -> None:
    try:
        from . import libmpv_player

        libmpv_player.stop()
    except Exception:
        pass


def play(video_url: str, audio_url: str | None = None, **kwargs) -> dict:
    player = settings.get("player", "mpv")

    if player == "internal":
        return play_internal(
            video_url,
            audio_url,
            parent_hwnd=int(kwargs.get("parent_hwnd") or 0),
            rect=kwargs.get("rect") or {},
            title=kwargs.get("title") or "",
            on_done=kwargs.get("on_done"),
        )

    if player == "vlc":
        return play_vlc(video_url, audio_url)

    return play_mpv(video_url, audio_url)
