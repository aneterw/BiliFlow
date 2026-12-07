"""
BiliFlow — main.py

Python + pywebview (WebView2) 入口。
Phase 1：開窗、設定面板、三語 i18n。
Phase 5：內部 libmpv + 結果持久化。
"""

import json
import os
import sys

import webview

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core import (  # noqa: E402
    history,
    i18n,
    libmpv_player,
    player,
    play,
    results,
    search,
    settings,
    subs_sync,
    subscriptions,
    themes,
    validate,
    watch_history,
)
from core.paths import resource_path  # noqa: E402

UI_DIR = resource_path("ui")

# RID 熱門分類（與 bilibili-hot.py 對照表一致）
RID_CATEGORIES = [
    {"id": 0, "key": "rid_0"},
    {"id": 1, "key": "rid_1"},
    {"id": 3, "key": "rid_3"},
    {"id": 4, "key": "rid_4"},
    {"id": 5, "key": "rid_5"},
    {"id": 11, "key": "rid_11"},
    {"id": 23, "key": "rid_23"},
    {"id": 36, "key": "rid_36"},
    {"id": 119, "key": "rid_119"},
    {"id": 168, "key": "rid_168"},
    {"id": 181, "key": "rid_181"},
    {"id": 188, "key": "rid_188"},
]

# 由 main() 注入，供 Api 呼叫 evaluate_js
_window = None


def _js_on_done(result: dict) -> None:
    """內部播放結束：通知前端 toast + 回列表。

    在背景緒呼叫 evaluate_js；失敗不重試、不阻塞。
    """
    if _window is None:
        return
    payload = {
        "ok": bool(result.get("ok")),
        "message": result.get("message") or "",
        "title": result.get("title") or "",
        "finished": bool(result.get("finished")),
        "warning": result.get("warning") or "",
    }
    js = (
        "window.onPlaybackDone && window.onPlaybackDone("
        + json.dumps(payload, ensure_ascii=False)
        + ")"
    )
    try:
        _window.evaluate_js(js)
    except Exception:
        pass


class Api:
    """暴露給前端 JS 的 pywebview js_api。"""

    # ---- 設定 ----
    def get_config(self) -> dict:
        return settings.load()

    def save_config(self, partial: dict) -> dict:
        if isinstance(partial, dict) and "language" in partial:
            i18n.set_language(partial["language"])
        return settings.update(partial or {})

    def apply_theme(self, theme_id: str) -> dict:
        return self.get_theme_css(settings.update({"theme": theme_id}).get("theme"))

    def reset_config(self) -> dict:
        cfg = settings.save(settings.DEFAULTS)
        i18n.set_language(cfg.get("language", "zh-TW"))
        return cfg

    # ---- i18n ----
    def get_strings(self) -> dict:
        return i18n.all_strings()

    def set_language(self, lang: str) -> dict:
        i18n.set_language(lang)
        settings.update({"language": i18n.get_language()})
        return {"language": i18n.get_language(), "strings": i18n.all_strings()}

    def get_rid_categories(self) -> list:
        return RID_CATEGORIES

    # ---- 主題 ----
    def get_themes(self) -> list:
        return themes.list_themes()

    def get_theme_css(self, theme_id: str | None = None) -> dict:
        cfg = settings.load()
        tid = theme_id or cfg.get("theme") or themes.DEFAULT_THEME
        return themes.get_theme(tid)

    # ---- Phase 2：熱門搜尋 ----
    def search_hot(self, rid: int, limit: int) -> dict:
        return search.search_hot(rid, limit)

    # ---- 關鍵字搜尋（bilibili_search_scraper，單頁 + 總頁數） ----
    def search_videos(self, keyword: str, page: int = 1) -> dict:
        return search.search_videos(keyword, page)

    # ---- UP 主投稿搜尋 ----
    def search_up(self, mid: int, page: int = 1, origin: str = "home") -> dict:
        return search.search_up(mid, page, origin)

    # ---- 訂閱（本機） ----
    def get_subscriptions(self) -> list:
        return subscriptions.get()

    def add_subscription(self, mid, name: str = "", face: str = "") -> dict:
        return subscriptions.add(mid, name or "", face or "")

    def remove_subscription(self, mid) -> dict:
        return subscriptions.remove(mid)

    # ---- 訂閱（B 站 Cookie 同步） ----
    def get_bili_subscriptions(self) -> dict:
        return subs_sync.fetch_followings()

    # ---- 觀看歷史（上限 60，FIFO） ----
    def get_watch_history(self) -> list:
        return watch_history.get()

    def add_watch_history(self, video: dict) -> list:
        return watch_history.add(video or {})

    def remove_watch_history(self, bvid: str) -> list:
        return watch_history.remove(bvid or "")

    def clear_watch_history(self) -> list:
        return watch_history.clear()

    # ---- 關鍵字歷史 ----
    def get_keyword_history(self) -> list:
        return history.get()

    def remove_keyword_history(self, keyword: str) -> list:
        return history.remove(keyword)

    def clear_keyword_history(self) -> list:
        return history.clear()

    # ---- Phase 5：上次結果 ----
    def get_last_results(self) -> dict:
        return results.load()

    def clear_last_results(self) -> dict:
        results.clear()
        return {"ok": True}

    def get_libmpv_status(self) -> dict:
        dll = libmpv_player.find_libmpv_dll(
            settings.get("libmpv_dll", "") or None
        )
        # ready：與實際播放同一條路徑（import mpv）是否可用
        ready = False
        if dll:
            try:
                ready = libmpv_player.available()
            except Exception:
                ready = False
        return {
            "available": dll is not None,
            "ready": ready,
            "error": "" if ready else (libmpv_player.load_error() or ""),
            "dll": dll or "",
            "running": libmpv_player.status().get("running", False),
        }

    def browse_file(self, kind: str = "") -> str:
        """開啟檔案選擇對話框，回傳選取路徑（取消回空字串）。"""
        import webview  # noqa: PLC0415

        kinds = {
            "mpv": ("Executable (*.exe)", "All files (*.*)"),
            "vlc": ("Executable (*.exe)", "All files (*.*)"),
            "libmpv": ("DLL (*.dll)", "All files (*.*)"),
            "cookies": ("Text files (*.txt)", "Netscape cookies (*.txt)", "All files (*.*)"),
        }
        file_types = kinds.get(kind) or ("All files (*.*)",)
        try:
            if _window is None:
                return ""
            paths = _window.create_file_dialog(
                webview.OPEN_DIALOG,
                allow_multiple=False,
                file_types=file_types,
            )
        except Exception as e:
            import logging
            logging.getLogger("BiliFlow").exception(f"browse_file({kind}) failed: {e}")
            return ""
        if not paths:
            return ""
        if isinstance(paths, (list, tuple)):
            return str(paths[0]) if paths else ""
        return str(paths)

    def validate_path(self, kind: str, path: str, probe: bool = True) -> dict:
        """驗證匯入的 cookies / 播放器路徑是否可用。

        kind: cookies | mpv | vlc | libmpv
        probe: cookies 是否打網路確認登入
        """
        try:
            return validate.validate_path(kind or "", path or "", probe=bool(probe))
        except Exception as e:
            return {
                "ok": False,
                "kind": kind,
                "message": f"驗證時發生錯誤：{e}",
                "path": path or "",
            }

    def validate_settings_paths(self) -> dict:
        """一次驗證目前設定中的 cookies + 外部播放器（不打 cookies 網路）。"""
        cfg = settings.load()
        player_mode = cfg.get("player") or "mpv"
        out = {"player": player_mode, "items": []}
        out["items"].append(
            validate.validate_cookies(cfg.get("cookies_path") or "", probe=False)
        )
        if player_mode == "vlc" or (cfg.get("vlc_path") or "").strip():
            out["items"].append(validate.validate_vlc(cfg.get("vlc_path") or ""))
        if player_mode == "mpv" or (cfg.get("mpv_path") or "").strip():
            out["items"].append(validate.validate_mpv(cfg.get("mpv_path") or ""))
        if (cfg.get("libmpv_dll") or "").strip() or player_mode == "internal":
            out["items"].append(
                validate.validate_libmpv(cfg.get("libmpv_dll") or "")
            )
        out["ok"] = all(bool(i.get("ok")) for i in out["items"] if i.get("kind") != "libmpv") or (
            player_mode == "internal"
            and any(i.get("ok") for i in out["items"] if i.get("kind") == "libmpv")
        )
        return out

    # ---- Phase 3/5：播放 ----
    def play_video(self, bvid: str, rect: dict | None = None) -> dict:
        """解析 + 試播 + 配音訊 + 啟動播放器。

        rect: 內部播放時 #player-slot 的 viewport 座標 {x,y,w,h}。
        """
        prepared = play.prepare_playback(bvid)
        if not prepared.get("ok"):
            return prepared

        video = prepared.get("video") or {}
        audio = prepared.get("audio") or {}
        video_url = video.get("url")
        if not video_url:
            return {
                "ok": False,
                "message": "缺少影像網址",
                "title": prepared.get("title"),
            }

        audio_url = audio.get("url") if audio else None
        title = prepared.get("title") or ""
        mode = settings.get("player", "mpv")

        if mode == "internal":
            vids = prepared.get("video_candidates") or [video]
            auds = prepared.get("audio_candidates") or ([audio] if audio else [])
            base_audio_url = (
                None
                if video.get("_mixed") or not auds
                else (auds[0].get("url") or None)
            )
            parent_hwnd = libmpv_player.get_main_hwnd(_window)

            def _on_play_result(res: dict, idx: int) -> None:
                """播放結束：串流失敗且仍有候選 → 自動換下一串流（兜底保險）。"""
                if res.get("ok") or res.get("finished"):
                    _js_on_done(res)
                    return
                if res.get("message") == "已停止":
                    _js_on_done(res)  # 使用者手動停止：不重試
                    return
                if idx + 1 < len(vids):
                    _start_candidate(idx + 1)
                    return
                if idx > 0:
                    res["message"] = (
                        f"{res.get('message') or '播放失敗'}（已自動更換 {idx} 個候選串流）"
                    )
                _js_on_done(res)

            def _start_candidate(idx: int) -> None:
                v = vids[idx]
                launched = player.play_internal(
                    v.get("url"),
                    base_audio_url,
                    parent_hwnd=parent_hwnd or 0,
                    rect=rect or {},
                    title=title,
                    on_done=lambda res, i=idx: _on_play_result(res, i),
                )
                if not launched.get("ok"):
                    # 非串流問題（libmpv 未載入等）→ 直接回報，不重試
                    _js_on_done(
                        {
                            "ok": False,
                            "message": launched.get("message") or "啟動播放器失敗",
                            "title": title,
                        }
                    )

            _start_candidate(0)
        else:
            launched = player.play(video_url, audio_url)

            if not launched.get("ok"):
                return {
                    "ok": False,
                    "message": launched.get("message") or "啟動播放器失敗",
                    "title": title,
                }

        vh = video.get("height") or 0
        return {
            "ok": True,
            "message": "",
            "title": title,
            "player": "internal" if mode == "internal" else launched.get("player"),
            "async_done": mode == "internal",
            "video_info": {
                "height": vh,
                "width": video.get("width") or 0,
                "vcodec": video.get("vcodec"),
                "tbr": video.get("tbr"),
            },
            "audio_info": (
                {
                    "acodec": audio.get("acodec"),
                    "tbr": audio.get("tbr"),
                    "max_volume": audio.get("max_volume"),
                }
                if audio
                else None
            ),
        }

    def stop_playback(self) -> dict:
        player.stop_internal()
        return {"ok": True}

    def libmpv_status(self) -> dict:
        return libmpv_player.status()

    def pause_internal(self) -> dict:
        return libmpv_player.pause_internal()

    def seek_internal(self, seconds: float, absolute: bool = False) -> dict:
        return libmpv_player.seek_internal(seconds, absolute=bool(absolute))

    def reposition_internal(self, rect: dict | None = None) -> dict:
        """前端 video 區域改變後，重新對位內部播放器視窗。"""
        return libmpv_player.reposition(rect or {})


def main():
    global _window

    cfg = settings.load()
    i18n.set_language(cfg.get("language", "zh-TW"))

    api = Api()
    width = int(cfg.get("window", {}).get("width", 1500))
    height = int(cfg.get("window", {}).get("height", 950))

    window = webview.create_window(
        title="BiliFlow",
        url=os.path.join(UI_DIR, "index.html"),
        js_api=api,
        width=width,
        height=height,
        min_size=(960, 600),
        background_color="#0b1020",
        easy_drag=False,
    )
    _window = window

    def _on_shown():
        """預先建立嵌入子視窗。

        關鍵：pywebview 的 Event handler 跑在「一次性背景執行緒」——
        執行緒結束時 Windows 會自動銷毀它建立的所有視窗（之前 wid
        嵌入總是失敗的真兇）。所以必須用 WinForms Invoke 把建立動作
        排到常駐的 UI 執行緒上。
        """
        def _create():
            try:
                hwnd = libmpv_player.get_main_hwnd(window)
                if hwnd:
                    ok = libmpv_player.init_ui_window(
                        hwnd, {"x": 0, "y": 0, "w": 480, "h": 270}
                    )
                    libmpv_player.log_ui(f"init_ui_window(hwnd={hwnd}) -> {ok}")
                else:
                    libmpv_player.log_ui("shown: 找不到主視窗 hwnd")
            except Exception as e:
                libmpv_player.log_ui(f"init_ui_window error: {e}")

        try:
            native = getattr(window, "native", None)
            if native is not None:
                from System import Action  # noqa: PLC0415

                native.Invoke(Action(_create))
            else:
                _create()
        except Exception as e:
            libmpv_player.log_ui(f"shown Invoke error: {e}")
            _create()

    def _on_closing():
        try:
            native = getattr(window, "native", None)
            if native is not None:
                from System import Action  # noqa: PLC0415

                native.Invoke(Action(libmpv_player.destroy_child_window))
            else:
                libmpv_player.destroy_child_window()
        except Exception:
            try:
                libmpv_player.destroy_child_window()
            except Exception:
                pass
        # pywebview 6.2.1 Event.set：回傳 False 會被判斷為「取消關閉」；
        # 回 True（或不回傳）才允許關閉。
        return True

    window.events.shown += _on_shown
    window.events.closing += _on_closing

    devtools = os.environ.get("BILIFLOW_DEV") == "1"
    icon_path = resource_path("assets", "icon.ico")
    if not os.path.isfile(icon_path):
        icon_path = resource_path("assets", "icon.png")
    try:
        webview.start(
            debug=devtools,
            icon=icon_path if os.path.isfile(icon_path) else None,
        )
    finally:
        try:
            player.stop_internal()
        except Exception:
            pass
        try:
            libmpv_player.destroy_child_window()
        except Exception:
            pass
        _window = None


if __name__ == "__main__":
    main()
