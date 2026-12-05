"""
settings.py — BiliFlow 設定讀寫（config.json）
"""

import copy
import json
import os
import threading

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")

DEFAULTS = {
    "rid": 0,
    "max_results": 30,
    "language": "zh-TW",
    "theme": "aurora",
    "player": "mpv",
    "mpv_path": r"C:\Program Files\mpv\mpv.exe",
    "vlc_path": "",
    "libmpv_dll": "lib/libmpv-2.dll",
    "cookies_path": "cookies.txt",
    "window": {"width": 1700, "height": 1050},
}

_lock = threading.Lock()


def _merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load() -> dict:
    with _lock:
        if not os.path.exists(CONFIG_PATH):
            return copy.deepcopy(DEFAULTS)
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            return _merge(DEFAULTS, data)
        except (json.JSONDecodeError, OSError):
            return copy.deepcopy(DEFAULTS)


def save(cfg: dict) -> dict:
    merged = _merge(DEFAULTS, cfg or {})
    with _lock:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(merged, f, ensure_ascii=False, indent=2)
    return merged


def get(key: str, default=None):
    cfg = load()
    return cfg.get(key, default if default is not None else DEFAULTS.get(key))


def update(partial: dict) -> dict:
    cfg = load()
    cfg = _merge(cfg, partial or {})
    return save(cfg)
