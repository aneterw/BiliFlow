"""
play.py — BiliFlow 播放準備（解析 → 試播 → 配對音訊）
移植自 bilibili-play-select.py，改為回傳 dict 供 js_api 使用。
"""

import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request

import yt_dlp

from . import settings
from .paths import app_path
from .winutil import run_hidden

# 檢查間隔（秒）
CHECK_INTERVAL = 0.5
# 試播取樣時長（秒）
PROBE_DURATION = 0.5
# 最低解析度（高度）
MIN_HEIGHT = 720
# 最大每秒幀率（含 60；超過的排到後備，僅在無 60fps 以下候選時才嘗試）
MAX_FPS = 60
# 音訊最大音量低於此 dB 視為靜音
SILENCE_MAX_DB = -60.0


def _fps_ok(s: dict) -> bool:
    """fps <= 60（含 60）；fps 未知（0）視為可接受。"""
    return (s.get("fps") or 0) <= MAX_FPS


def _prefer_fps60(streams: list[dict]) -> list[dict]:
    """穩定分割：fps<=60 在前、>60 在後（保留原本的排序）。"""
    return [s for s in streams if _fps_ok(s)] + [s for s in streams if not _fps_ok(s)]

def _tool(name: str) -> str:
    local = app_path(f"{name}.exe")
    return local if os.path.isfile(local) else name


FFMPEG = _tool("ffmpeg")
FFPROBE = _tool("ffprobe")

MPV_REFERRER = "https://www.bilibili.com/"
MPV_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

STREAM_HEADERS = (
    f"User-Agent: {MPV_USER_AGENT}\r\n"
    f"Referer: {MPV_REFERRER}\r\n"
    f"Origin: https://www.bilibili.com\r\n"
)


def _resolve_cookies() -> str | None:
    path = settings.get("cookies_path", "cookies.txt")
    if not path:
        return None
    if not os.path.isabs(path):
        base = app_path()
        for cand in (
            os.path.join(base, path),
            os.path.join(os.path.dirname(base), path),
            path,
        ):
            if os.path.exists(cand):
                return cand
        return None
    return path if os.path.exists(path) else None


def _url_provider(url: str) -> str:
    """從串流 URL 抓 CDN 供應商（os= 參數）。

    實測（2026-12 診斷）：os=akam（Akamai 海外鏡像）的 URL 對 mpv 內建
    curl 請求一律 403（即使帶正確 Referer），國內 CDN（cosovbv 等）正常。
    urllib/ffmpeg 打同一條 akam URL 反而 206——問題只在 mpv 的 curl 層。
    因此選流時必須優先非 akam 來源。
    """
    m = re.search(r"[?&]os=(\w+)", url or "")
    return m.group(1) if m else ""


def fast_probe(url: str, timeout: float = 6.0) -> int | None:
    """快速探測串流可達性（Range 0-2047，帶 Referer/UA）。

    回傳 HTTP 狀態碼；None 表示網路層錯誤。206/200 = 可用。
    """
    req = urllib.request.Request(
        url,
        headers={
            "Range": "bytes=0-2047",
            "User-Agent": MPV_USER_AGENT,
            "Referer": MPV_REFERRER,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:
        return None


def get_stream_urls(video_url: str) -> tuple[list[dict], str]:
    cookie_file = _resolve_cookies()
    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "cookiefile": cookie_file,
    }

    stream_list: list[dict] = []
    title = ""

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(video_url, download=False)

        # 多 P / 合集
        if info.get("_type") in ("playlist", "multi_video") or (
            not info.get("formats") and info.get("entries")
        ):
            entries = [e for e in (info.get("entries") or []) if e]
            if not entries:
                return stream_list, title
            entry = entries[0]
            title = entry.get("title") or info.get("title") or ""
            formats = entry.get("formats", []) or []
        else:
            title = info.get("title") or ""
            formats = info.get("formats", []) or []

        for f in formats:
            if not f.get("url"):
                continue
            vcodec = f.get("vcodec") or "none"
            acodec = f.get("acodec") or "none"
            has_video = vcodec not in ("none", None, "")
            has_audio = acodec not in ("none", None, "")
            stream_list.append({
                "format_id": f.get("format_id") or "unknown",
                "ext": f.get("ext") or "unknown",
                "resolution": f.get("resolution") or "",
                "height": f.get("height") or 0,
                "width": f.get("width") or 0,
                "fps": f.get("fps") or 0,
                "tbr": f.get("tbr") or 0,
                "acodec": acodec,
                "vcodec": vcodec,
                "url": f["url"],
                "has_video": has_video,
                "has_audio": has_audio,
                "os_provider": _url_provider(f["url"]),
            })
    except Exception as e:
        raise RuntimeError(str(e)) from e

    return stream_list, title


def probe_streams(stream_url: str) -> tuple[bool, set[str], str | None]:
    cmd = [
        FFPROBE,
        "-v", "error",
        "-headers", STREAM_HEADERS,
        "-show_entries", "stream=codec_type,codec_name",
        "-of", "json",
        stream_url,
    ]
    try:
        proc = run_hidden(
            cmd,
            capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=20,
        )
    except subprocess.TimeoutExpired:
        return False, set(), "ffprobe 逾時"
    except FileNotFoundError:
        return False, set(), "找不到 ffprobe"

    if proc.returncode != 0:
        err = (proc.stderr or "").strip().splitlines()
        reason = err[-1] if err else f"ffprobe exit {proc.returncode}"
        return False, set(), re.sub(r"https?://\S+", "<url>", reason)

    try:
        data = json.loads(proc.stdout or "{}")
        types = {
            s.get("codec_type")
            for s in data.get("streams", [])
            if s.get("codec_type")
        }
        if not types:
            return False, set(), "無串流資訊"
        return True, types, None
    except json.JSONDecodeError as e:
        return False, set(), f"ffprobe JSON 解析失敗: {e}"


def try_play_sample(stream_url: str, expect: str) -> tuple[bool, str | None, float | None]:
    ok, types, err = probe_streams(stream_url)
    if not ok:
        return False, err, None
    if expect not in types:
        return False, f"缺少 {expect} 軌", None

    cmd = [
        FFMPEG, "-hide_banner", "-loglevel", "info",
        "-headers", STREAM_HEADERS,
        "-i", stream_url,
        "-t", str(PROBE_DURATION),
    ]
    if expect == "audio":
        cmd += ["-af", "volumedetect"]
    cmd += ["-f", "null", "-"]

    try:
        proc = run_hidden(
            cmd, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=30,
        )
    except subprocess.TimeoutExpired:
        return False, "ffmpeg 試播逾時", None
    except FileNotFoundError:
        return False, "找不到 ffmpeg", None

    stderr = proc.stderr or ""
    if proc.returncode != 0:
        err_lines = [ln for ln in stderr.splitlines() if ln.strip()]
        reason = err_lines[-1] if err_lines else f"ffmpeg exit {proc.returncode}"
        return False, re.sub(r"https?://\S+", "<url>", reason), None

    if expect == "audio":
        m = re.search(r"max_volume:\s*(-?[\d.]+)\s*dB", stderr)
        if m:
            max_db = float(m.group(1))
            if max_db <= SILENCE_MAX_DB:
                return False, f"幾乎靜音 ({max_db} dB)", max_db
            return True, None, max_db
        return True, None, None

    return True, None, None


def _resolve_with_provider_preference(video_url: str, attempts: int = 3) -> tuple[list[dict], str]:
    """解析串流；非 akam 來源必須涵蓋最高解析度，否則重新解析換 CDN。

    akam 對 mpv curl 必 403，但 urllib/ffmpeg 探測會過（206），只能靠
    排序先排除；若最高解析度只挂在 akam 上，重解析讓 CDN 輪換，
    盡量讓非 akam 也拿到同高度，避免「同影片兩次播不同解析度」。最多 attempts 次。
    """
    streams, title = get_stream_urls(video_url)
    for _ in range(attempts - 1):
        if not streams:
            break
        vids = [s for s in streams if s["has_video"] and not s["has_audio"]]
        auds = [s for s in streams if s["has_audio"] and not s["has_video"]]
        mixed = [s for s in streams if s["has_video"] and s["has_audio"]]
        v_all = vids + mixed
        best_all = max((s.get("height") or 0 for s in v_all), default=0)
        best_ok = max(
            (s.get("height") or 0 for s in v_all if s.get("os_provider") != "akam"),
            default=0,
        )
        ok_v = best_all > 0 and best_ok >= best_all
        ok_a = any(s.get("os_provider") != "akam" for s in auds) or bool(mixed)
        if ok_v and ok_a:
            break
        time.sleep(CHECK_INTERVAL)
        try:
            streams, title = get_stream_urls(video_url)
        except Exception:
            break
    return streams, title


def prepare_playback(bvid: str) -> dict:
    """
    完整流程：解析 → 快速探測 → 試播 720p+ 影像 → 試播音訊 → 回傳可播組合。
    選流優先國內 CDN（非 akam），避免 mpv curl 403。
    回傳 {ok, message, video, audio, title}
    """
    if not bvid:
        return {"ok": False, "message": "missing bvid"}

    url = bvid if str(bvid).startswith("http") else f"https://www.bilibili.com/video/{bvid}"

    try:
        streams, title = _resolve_with_provider_preference(url)
    except Exception as e:
        return {"ok": False, "message": f"解析失敗: {e}"}

    if not streams:
        return {"ok": False, "message": "未取得任何串流網址", "title": title}

    video_streams = [s for s in streams if s["has_video"] and not s["has_audio"]]
    audio_streams = [s for s in streams if s["has_audio"] and not s["has_video"]]
    mixed = [s for s in streams if s["has_video"] and s["has_audio"]]

    # 排序：非 akam 優先（akam 對 mpv curl 必 403，且 ffprobe/ffmpeg 探測
    # 擋不住必須先排除）、再依解析度高→低（主導），同解析度才比 AV1 與位元率
    video_streams.sort(
        key=lambda s: (
            s.get("os_provider") == "akam",
            -s["height"],
            str(s.get("vcodec") or "").startswith("av01"),
            -s["tbr"],
        )
    )
    audio_streams.sort(
        key=lambda s: (s.get("os_provider") == "akam", -s["tbr"])
    )
    # fps<=60（含）優先，>60 只作後備
    video_streams = _prefer_fps60(video_streams)
    mixed = _prefer_fps60(mixed)

    selected_video = None
    video_errors = []

    # 720p+ 依品質試播
    for s in video_streams:
        if s.get("height", 0) < MIN_HEIGHT:
            continue
        playable, reason, _ = try_play_sample(s["url"], "video")
        if playable:
            selected_video = s
            break
        video_errors.append(reason or "unplayable")
        time.sleep(CHECK_INTERVAL)

    # 沒有 720p+ 可播時，退回嘗試其他影像串流
    if not selected_video:
        for s in video_streams:
            if s.get("height", 0) >= MIN_HEIGHT:
                continue  # 上面已試過
            playable, reason, _ = try_play_sample(s["url"], "video")
            if playable:
                selected_video = s
                break
            video_errors.append(reason or "unplayable")
            time.sleep(CHECK_INTERVAL)

    # 完全沒有影像-only：試混合串流
    if not selected_video and mixed:
        for s in mixed:
            playable, reason, _ = try_play_sample(s["url"], "video")
            if playable:
                selected_video = dict(s)
                selected_video["_mixed"] = True
                break
            video_errors.append(reason or "unplayable")
            time.sleep(CHECK_INTERVAL)

    if not selected_video:
        msg = video_errors[0] if video_errors else "找不到可播放的影像串流"
        return {"ok": False, "message": msg, "title": title}

    # 最終快速探測（先測試影片進不進得來，進得來就直接播）
    code = fast_probe(selected_video["url"])
    if code not in (200, 206):
        # 快速探測失敗 → 重新解析整個流程（最多再 2 次）
        for _ in range(2):
            try:
                streams2, title2 = _resolve_with_provider_preference(url)
            except Exception:
                break
            vids2 = sorted(
                [
                    s for s in streams2
                    if s["has_video"] and not s["has_audio"]
                    and s.get("os_provider") != "akam"
                ],
                key=lambda s: (
                    -s["height"],
                    str(s.get("vcodec") or "").startswith("av01"),
                    -s["tbr"],
                ),
            )
            vids2 = _prefer_fps60(vids2)
            for s in vids2:
                playable, reason, _ = try_play_sample(s["url"], "video")
                if playable and fast_probe(s["url"]) in (200, 206):
                    selected_video = s
                    title = title2 or title
                    break
                video_errors.append(reason or "unplayable")
                time.sleep(CHECK_INTERVAL)
            if selected_video:
                break
        if not selected_video:
            return {
                "ok": False,
                "message": f"串流探測失敗（HTTP {code}）",
                "title": title,
            }

    # 混合串流已含音訊，不需再配
    if selected_video.get("_mixed") or (selected_video.get("has_audio") and selected_video.get("has_video")):
        return {
            "ok": True,
            "message": "",
            "title": title,
            "video": _pub(selected_video),
            "audio": None,
        }

    # 音訊試播
    selected_audio = None
    audio_errors = []
    for s in audio_streams:
        playable, reason, max_db = try_play_sample(s["url"], "audio")
        if playable:
            selected_audio = dict(s)
            selected_audio["max_volume"] = max_db
            break
        audio_errors.append(reason or "unplayable")
        time.sleep(CHECK_INTERVAL)

    if not selected_audio:
        msg = audio_errors[0] if audio_errors else "找不到可播放的音訊串流"
        return {"ok": False, "message": msg, "title": title}

    # 音訊快速探測（akam 過濾後通常直接過）
    if fast_probe(selected_audio["url"]) not in (200, 206):
        for s in audio_streams:
            if s is selected_audio or s.get("os_provider") == "akam":
                continue
            playable, reason, max_db = try_play_sample(s["url"], "audio")
            if playable and fast_probe(s["url"]) in (200, 206):
                selected_audio = dict(s)
                selected_audio["max_volume"] = max_db
                break
            audio_errors.append(reason or "unplayable")
            time.sleep(CHECK_INTERVAL)

    return {
        "ok": True,
        "message": "",
        "title": title,
        "video": _pub(selected_video),
        "audio": _pub(selected_audio),
    }


def _pub(s: dict) -> dict:
    keep = (
        "url", "height", "width", "ext", "vcodec", "acodec",
        "tbr", "fps", "resolution", "max_volume",
    )
    return {k: s.get(k) for k in keep if k in s}
