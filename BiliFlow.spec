# -*- mode: python ; coding: utf-8 -*-

from PyInstaller.utils.hooks import collect_all

datas = [
    ("ui", "ui"),
    ("i18n", "i18n"),
    ("assets", "assets"),
    ("lib/libmpv-2.dll", "lib"),
]
binaries = []
hiddenimports = []

for pkg in ("webview", "clr_loader", "pythonnet", "yt_dlp", "yt_dlp_ejs"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=["hooks/excepthook_log.py"],
    excludes=[
        # 第①刀（v0.5.5 減肥）：審計確認無靜態引用，或 yt_dlp/bottle 可選後端
        #（bilibili 路徑不使用，有 try/except 保護）
        "numpy", "PIL", "matplotlib", "dateutil", "pandas", "scipy",
        "jinja2", "markupsafe", "werkzeug",
        "curl_cffi", "Crypto", "Cryptodome", "mutagen", "websockets",
        "secretstorage",
        # 不可排除：cffi/pycparser（clr_loader.ffi 無條件 import，pythonnet/.NET 必需）
        # 不可排除：jh2（urllib3 3.x 預設啟用 HTTP/2，jh2 為 h2 實作，排除會打爆 requests）
        "qh3", "OpenSSL", "cryptography", "brotlicffi",
        "setuptools", "pkg_resources", "_distutils_hack",
        "PyInstaller", "altgraph", "pefile",
        # 防禦性：Qt/Tk 不屬於本應用（亦避免多 Qt 綁定建置衝突）
        "PySide6", "PySide2", "PyQt6", "PyQt5", "tkinter",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="BiliFlow",
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon="assets/icon.ico",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="BiliFlow",
)
