"""
i18n.py — BiliFlow 多語言（zh-TW / zh-CN / en）
"""

import json
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
I18N_DIR = os.path.join(BASE_DIR, "i18n")

SUPPORTED = ["zh-TW", "zh-CN", "en"]
_current = "zh-TW"
_cache: dict[str, dict] = {}


def _load(lang: str) -> dict:
    if lang in _cache:
        return _cache[lang]
    path = os.path.join(I18N_DIR, f"{lang}.json")
    data: dict = {}
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, OSError):
            data = {}
    _cache[lang] = data
    return data


def set_language(lang: str) -> str:
    global _current
    _current = lang if lang in SUPPORTED else "zh-TW"
    return _current


def get_language() -> str:
    return _current


def t(key: str, **kwargs) -> str:
    """翻譯查表；找不到 key 時回傳 key 本身。"""
    table = _load(_current)
    # 支援巢狀 key，如 "settings.title"
    node = table
    for part in key.split("."):
        if isinstance(node, dict) and part in node:
            node = node[part]
        else:
            node = None
            break
    if not isinstance(node, str):
        node = table.get(key)
    if not isinstance(node, str):
        return key
    if kwargs:
        try:
            return node.format(**kwargs)
        except (KeyError, IndexError, ValueError):
            return node
    return node


def all_strings() -> dict:
    """回傳目前語言的完整字典（給前端一次載入）。"""
    return dict(_load(_current))
