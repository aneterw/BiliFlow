<a id="top"></a>

<div align="center">

# BiliFlow

**搜尋 B 站影片，一鍵流暢播放** ｜ **Search Bilibili videos, play instantly**

[![Version](https://img.shields.io/badge/version-0.5.3-blue)](https://github.com/aneterw/BiliFlow/releases/latest)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-lightgrey)](#安裝)
[![Python](https://img.shields.io/badge/Python-3.11%2B-green)](#從原始碼執行)
[![GUI](https://img.shields.io/badge/GUI-pywebview%20%2B%20WebView2-orange)](https://pywebview.flow.dev)

**📥 [下載安裝包 / Download Installer](https://github.com/aneterw/BiliFlow/releases/latest)**

---

### 📖 導引 / Guide

**[繁體中文](#繁體中文)** ｜ **[English](#english)**

</div>

---

<a id="繁體中文"></a>

## 繁體中文

### 簡介

BiliFlow 是一款 Windows 桌面版 Bilibili 影片搜尋與播放工具。以 Python + pywebview（WebView2）打造，內建 libmpv 播放核心，搜尋結果即點即播，支援雙串流（DASH）影音合流播放。

### 功能特色

- 🔍 **關鍵字搜尋**：支援 WBI 簽名與 cookies 登入，逐頁抓取（每頁約 17 部影片，上限 7 頁；3 頁約可搜得 50 條）
- ▶️ **內建 libmpv 播放**：自動合流影片＋音訊串流、硬體解碼、智慧挑選可用 CDN 來源
- 🎛️ **外部播放器**：也可指定外部 MPV 或 VLC 播放
- 🕘 **搜尋歷史與還原**：關鍵字歷史快速重搜，啟動自動還原上次搜尋結果
- 🎨 **六種玻璃主題**：極光、深海、櫻花、日落、薄荷、午夜
- 🌐 **三語介面**：繁體中文、简体中文、English
- 🍪 **cookies.txt 支援**：觀看會員限定內容

### 安裝

1. 前往 [Releases](https://github.com/aneterw/BiliFlow/releases/latest) 下載 `BiliFlowSetup-x.x.x.exe`
2. 若出現 SmartScreen 藍色警告（程式未簽名），按「更多資訊」→「仍要執行」
3. 依安裝精靈「下一步」完成——**免管理員權限**，安裝於使用者目錄
4. 桌面與開始選單會自動建立捷徑，點開即用

> 安裝包已內含 libmpv-2.dll、ffmpeg / ffprobe，**無需另外安裝 Python 或任何依賴**。
> WebView2 Runtime（Win11 內建）若缺少會於安裝時自動補裝。

### 解除安裝

「設定 → 應用程式 → BiliFlow → 解除安裝」。將完整移除程式、設定、快取與所有捷徑。

### 使用說明

1. 首頁輸入**關鍵字**、選擇**頁數**（1–7，每頁約 17 部影片，頁數勿調太高以免搜尋過久），按「搜尋」
2. 點擊影片卡片直接播放（預設內部 libmpv 播放器）
3. 觀看會員影片：設定頁指定 `cookies.txt` 路徑（Netscape 格式，可用瀏覽器擴充「Get cookies.txt LOCALLY」匯出）

### 從原始碼執行

需求：Windows 10/11、Python 3.11+、ffmpeg（加入 PATH 或放專案根目錄）

```bash
pip install pywebview yt-dlp requests pythonnet
python main.py        # 或直接執行 BiliFlow.bat（無主控台視窗啟動）
```

### 專案打包

```bash
# 1. PyInstaller 打包（onedir）
pip install pyinstaller
pyinstaller --noconfirm BiliFlow.spec

# 2. 先將 ffmpeg.exe / ffprobe.exe 放入 staging\ 資料夾
# 3. Inno Setup 編譯安裝包（winget install JRSoftware.InnoSetup）
ISCC.exe installer.iss
# 產出：dist\BiliFlowSetup-{版本}.exe
```

### 專案結構

```
BiliFlow/
├── main.py            # 入口：pywebview 視窗 + js_api
├── core/
│   ├── search.py      # 關鍵字搜尋（WBI 簽名、分頁）
│   ├── play.py        # 串流解析、試播、音視訊配對
│   ├── libmpv_player.py  # 內建 libmpv 播放核心（ctypes）
│   ├── player.py      # 外部 mpv/VLC 控制
│   ├── settings.py    # config.json 讀寫
│   ├── paths.py       # frozen-aware 路徑（腳本/打包兩用）
│   └── ...
├── ui/                # 前端（HTML/CSS/JS）
├── i18n/              # 繁中 / 簡中 / 英文
├── lib/libmpv-2.dll   # 內建播放核心
└── BiliFlow.spec      # PyInstaller 打包設定
```

<div align="center">

**[⬆ 回到頂端](#top)** ｜ **[English](#english)**

</div>

---

<a id="english"></a>

## English

> 🌏 **[繁體中文版說明文件（點此跳轉 / Jump to Chinese)](#繁體中文)**

### Introduction

BiliFlow is a Windows desktop app for searching and playing Bilibili videos. Built with Python + pywebview (WebView2), it ships with a built-in libmpv playback core — click any search result to start watching, with automatic audio/video stream merging (DASH).

### Features

- 🔍 **Keyword search**: WBI signature + cookie login support, page-by-page fetching (~17 videos per page, up to 7 pages; 3 pages ≈ 50 results)
- ▶️ **Built-in libmpv player**: automatic video+audio stream merging, hardware decoding, smart CDN source selection
- 🎛️ **External players**: optionally use external MPV or VLC
- 🕘 **Search history & restore**: quick keyword re-search; last results are restored on launch
- 🎨 **Six glass themes**: Aurora, Ocean, Sakura, Sunset, Mint, Midnight
- 🌐 **Trilingual UI**: 繁體中文 / 简体中文 / English
- 🍪 **cookies.txt support**: watch members-only videos

### Installation

1. Download `BiliFlowSetup-x.x.x.exe` from [Releases](https://github.com/aneterw/BiliFlow/releases/latest)
2. If SmartScreen shows a warning (unsigned app), click "More info" → "Run anyway"
3. Follow the wizard — **no administrator rights required** (installs to your user folder)
4. Desktop and Start Menu shortcuts are created automatically

> The installer bundles libmpv-2.dll, ffmpeg / ffprobe — **no Python or other dependencies needed**.
> WebView2 Runtime (built into Win11) is auto-installed if missing.

### Uninstall

"Settings → Apps → BiliFlow → Uninstall". Removes the program, settings, cache and all shortcuts completely.

### Usage

1. On the home page, enter a **keyword**, pick the number of **pages** (1–7; ~17 videos each — don't set it too high), and hit **Search**
2. Click a video card to play it (built-in libmpv player by default)
3. For members-only videos: point the settings page to a `cookies.txt` file (Netscape format, export via the "Get cookies.txt LOCALLY" browser extension)

### Running from Source

Requirements: Windows 10/11, Python 3.11+, ffmpeg (on PATH or in the project root)

```bash
pip install pywebview yt-dlp requests pythonnet
python main.py        # or run BiliFlow.bat (silent launch, no console)
```

### Packaging

```bash
# 1. Build with PyInstaller (onedir)
pip install pyinstaller
pyinstaller --noconfirm BiliFlow.spec

# 2. Put ffmpeg.exe / ffprobe.exe into the staging\ folder
# 3. Compile the installer with Inno Setup (winget install JRSoftware.InnoSetup)
ISCC.exe installer.iss
# Output: dist\BiliFlowSetup-{version}.exe
```

### Project Structure

```
BiliFlow/
├── main.py            # Entry point: pywebview window + js_api
├── core/
│   ├── search.py      # Keyword search (WBI signing, pagination)
│   ├── play.py        # Stream resolution, probing, A/V matching
│   ├── libmpv_player.py  # Built-in libmpv playback core (ctypes)
│   ├── player.py      # External mpv/VLC control
│   ├── settings.py    # config.json read/write
│   ├── paths.py       # frozen-aware paths (script & packaged)
│   └── ...
├── ui/                # Frontend (HTML/CSS/JS)
├── i18n/              # zh-TW / zh-CN / English
├── lib/libmpv-2.dll   # Bundled playback core
└── BiliFlow.spec      # PyInstaller spec
```

<div align="center">

**[⬆ Back to top](#top)** ｜ **[繁體中文](#繁體中文)**

</div>

---

<div align="center">

### 📖 導引 / Guide

**[繁體中文](#繁體中文)** ｜ **[English](#english)** ｜ **[⬆ Top](#top)**

</div>
