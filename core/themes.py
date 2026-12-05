"""
themes.py — BiliFlow 液態玻璃主題定義
每個主題一組 CSS 自訂屬性，前端套用 data-theme。
"""

THEMES: dict[str, dict] = {
    "aurora": {
        "id": "aurora",
        "name": "極光 Aurora",
        "css": {
            "--bg": "#0b1020",
            "--bg-soft": "#121a33",
            "--glass": "rgba(255,255,255,0.08)",
            "--glass-strong": "rgba(255,255,255,0.14)",
            "--glass-border": "rgba(255,255,255,0.18)",
            "--text": "#eef2ff",
            "--text-dim": "rgba(238,242,255,0.62)",
            "--accent": "#5b8cff",
            "--accent-2": "#7c5cff",
            "--accent-glow": "rgba(91,140,255,0.45)",
            "--orb-a": "#5b8cff",
            "--orb-b": "#7c5cff",
            "--orb-c": "#2dd4bf",
            "--ok": "#3dd68c",
            "--warn": "#ffb020",
            "--danger": "#ff5c7a",
        },
    },
    "ocean": {
        "id": "ocean",
        "name": "深海 Ocean",
        "css": {
            "--bg": "#061420",
            "--bg-soft": "#0c2233",
            "--glass": "rgba(140,220,255,0.08)",
            "--glass-strong": "rgba(140,220,255,0.14)",
            "--glass-border": "rgba(140,220,255,0.20)",
            "--text": "#e8f7ff",
            "--text-dim": "rgba(232,247,255,0.60)",
            "--accent": "#22b8ff",
            "--accent-2": "#2dd4bf",
            "--accent-glow": "rgba(34,184,255,0.45)",
            "--orb-a": "#22b8ff",
            "--orb-b": "#2dd4bf",
            "--orb-c": "#818cf8",
            "--ok": "#34d399",
            "--warn": "#fbbf24",
            "--danger": "#fb7185",
        },
    },
    "sakura": {
        "id": "sakura",
        "name": "櫻花 Sakura",
        "css": {
            "--bg": "#160d18",
            "--bg-soft": "#241528",
            "--glass": "rgba(255,200,230,0.09)",
            "--glass-strong": "rgba(255,200,230,0.15)",
            "--glass-border": "rgba(255,200,230,0.22)",
            "--text": "#fff0f7",
            "--text-dim": "rgba(255,240,247,0.62)",
            "--accent": "#ff6eb4",
            "--accent-2": "#c084fc",
            "--accent-glow": "rgba(255,110,180,0.45)",
            "--orb-a": "#ff6eb4",
            "--orb-b": "#c084fc",
            "--orb-c": "#fda4af",
            "--ok": "#4ade80",
            "--warn": "#fbbf24",
            "--danger": "#fb7185",
        },
    },
    "sunset": {
        "id": "sunset",
        "name": "日落 Sunset",
        "css": {
            "--bg": "#140c0a",
            "--bg-soft": "#241612",
            "--glass": "rgba(255,190,150,0.09)",
            "--glass-strong": "rgba(255,190,150,0.15)",
            "--glass-border": "rgba(255,190,150,0.22)",
            "--text": "#fff5ee",
            "--text-dim": "rgba(255,245,238,0.62)",
            "--accent": "#ff8a3d",
            "--accent-2": "#ff4d6d",
            "--accent-glow": "rgba(255,138,61,0.45)",
            "--orb-a": "#ff8a3d",
            "--orb-b": "#ff4d6d",
            "--orb-c": "#fbbf24",
            "--ok": "#4ade80",
            "--warn": "#fbbf24",
            "--danger": "#ff5c7a",
        },
    },
    "mint": {
        "id": "mint",
        "name": "薄荷 Mint",
        "css": {
            "--bg": "#071411",
            "--bg-soft": "#0f2420",
            "--glass": "rgba(180,255,230,0.08)",
            "--glass-strong": "rgba(180,255,230,0.14)",
            "--glass-border": "rgba(180,255,230,0.20)",
            "--text": "#ecfff9",
            "--text-dim": "rgba(236,255,249,0.60)",
            "--accent": "#2dd4a8",
            "--accent-2": "#38bdf8",
            "--accent-glow": "rgba(45,212,168,0.45)",
            "--orb-a": "#2dd4a8",
            "--orb-b": "#38bdf8",
            "--orb-c": "#a3e635",
            "--ok": "#4ade80",
            "--warn": "#fbbf24",
            "--danger": "#fb7185",
        },
    },
    "midnight": {
        "id": "midnight",
        "name": "午夜 Midnight",
        "css": {
            "--bg": "#05060a",
            "--bg-soft": "#0d0f16",
            "--glass": "rgba(255,255,255,0.06)",
            "--glass-strong": "rgba(255,255,255,0.10)",
            "--glass-border": "rgba(255,255,255,0.14)",
            "--text": "#f3f4f6",
            "--text-dim": "rgba(243,244,246,0.55)",
            "--accent": "#94a3b8",
            "--accent-2": "#cbd5e1",
            "--accent-glow": "rgba(148,163,184,0.35)",
            "--orb-a": "#475569",
            "--orb-b": "#64748b",
            "--orb-c": "#334155",
            "--ok": "#22c55e",
            "--warn": "#eab308",
            "--danger": "#ef4444",
        },
    },
}

DEFAULT_THEME = "aurora"


def list_themes() -> list[dict]:
    return [
        {"id": t["id"], "name": t["name"], "css": t["css"]}
        for t in THEMES.values()
    ]


def get_theme(theme_id: str) -> dict:
    return THEMES.get(theme_id) or THEMES[DEFAULT_THEME]
