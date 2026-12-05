"""
winutil.py — Windows 子程序工具：避免彈出終端視窗
"""

import subprocess
import sys

IS_WINDOWS = sys.platform == "win32"


def _popen_kwargs(hide_window: bool = False) -> dict:
    if not IS_WINDOWS:
        return {}
    startupinfo = subprocess.STARTUPINFO()
    if hide_window:
        # SW_HIDE 會讓「遵從這個旗標的 GUI 程式」（如 VLC/Qt）主視窗一出生
        # 就隱形 → 只用於 console 工具（ffmpeg/ffprobe）防黑窗閃爍
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = 0  # SW_HIDE
    # CREATE_NO_WINDOW 只影響 console 視窗，不影響 GUI 程式的主視窗
    return {
        "startupinfo": startupinfo,
        "creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
    }


def run_hidden(cmd: list[str], timeout: float | None = None, **kwargs) -> subprocess.CompletedProcess:
    """執行 console 工具（ffmpeg/ffprobe）：隱藏主控台防閃爍。"""
    kwargs.update(_popen_kwargs(hide_window=True))
    return subprocess.run(cmd, timeout=timeout, **kwargs)


def popen_hidden(cmd: list[str], **kwargs) -> subprocess.Popen:
    """背景啟動 GUI 程式（外部播放器 mpv/vlc）：不隱藏其主視窗。

    實證（2026-12 診斷）：SW_HIDE 會讓 VLC（Qt）整個界面隱形——聲音在播
    卻找不到視窗。GUI 程式不需要 SW_HIDE；CREATE_NO_WINDOW 已足夠防主控台。
    """
    kwargs.update(_popen_kwargs(hide_window=False))
    return subprocess.Popen(cmd, **kwargs)
