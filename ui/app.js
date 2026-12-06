/* ============================================
   BiliFlow — app.js（Phase 1：設定 + i18n + 導覽）
   ============================================ */

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

let config = {};
let strings = {};
let themeList = [];
let selectedTheme = "aurora";

/* ---------- pywebview 就緒 ---------- */
function api() {
  return window.pywebview?.api;
}

async function waitForApi(timeoutMs = 15000) {
  const start = Date.now();
  // 必須等到橋接真正完成（方法已掛上），只檢查 api 物件存在會撞上
  // 「api 存在但方法未就緒」的競態 → get_config is not a function
  const ready = () =>
    window.pywebview?.api &&
    typeof window.pywebview.api.get_config === "function";
  while (!ready()) {
    if (Date.now() - start > timeoutMs) {
      throw new Error("pywebview API not ready");
    }
    await new Promise((r) => setTimeout(r, 50));
  }
  return window.pywebview.api;
}

/* ---------- i18n ---------- */
function t(key, fallback = "") {
  const node = key.split(".").reduce((o, k) => (o == null ? o : o[k]), strings);
  return typeof node === "string" ? node : fallback || key;
}

function applyI18n(root = document) {
  root.querySelectorAll("[data-i18n]").forEach((el) => {
    const key = el.getAttribute("data-i18n");
    const val = t(key, el.textContent);
    if (val && val !== key) el.textContent = val;
  });

  const tag = t("app.tagline");
  if (tag && tag !== "app.tagline") $("#brand-tagline").textContent = tag;

  const status = t("player.idle");
  if (status && status !== "player.idle") $("#player-status").textContent = status;

  document.title = t("app.name", "BiliFlow");
  document.documentElement.lang = config.language || "zh-TW";
}

/* ---------- 導覽 ---------- */
let currentPage = "home"; // 目前頁面（switchPage 為唯一真相來源，不讀 DOM）

function switchPage(page) {
  currentPage = page;
  $$(".nav-btn").forEach((b) => b.classList.toggle("active", b.dataset.page === page));
  $$(".page").forEach((p) => p.classList.toggle("active", p.id === `page-${page}`));
  if (page === "subs") renderSubsPage();
  if (page === "history") renderHistoryPage();
}

function activePageId() {
  return currentPage;
}

function bindNav() {
  $$(".nav-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchPage(btn.dataset.page));
  });
}

/* ---------- 關鍵字搜尋欄 + 歷史 ---------- */
let kwHistory = [];

async function loadKwHistory() {
  try {
    const a = api();
    if (a?.get_keyword_history) kwHistory = (await a.get_keyword_history()) || [];
  } catch (e) {
    kwHistory = [];
  }
}

function renderKwHistory() {
  const dd = $("#kw-history");
  if (!dd) return;
  dd.innerHTML = "";
  if (!kwHistory.length) {
    dd.hidden = true;
    return;
  }
  kwHistory.forEach((kw) => {
    const row = document.createElement("div");
    row.className = "kw-history-item";
    row.innerHTML = `
      <span class="kw-text" data-kw="${escapeHtml(kw)}">${escapeHtml(kw)}</span>
      <button type="button" class="kw-del" data-kw="${escapeHtml(kw)}" title="刪除">✕</button>
    `;
    dd.appendChild(row);
  });
  dd.hidden = false;
}

function hideKwHistory() {
  const dd = $("#kw-history");
  if (dd) dd.hidden = true;
}

function bindKeywordHistory() {
  const kw = $("#keyword-input");
  const dd = $("#kw-history");
  if (!kw || !dd) return;

  kw.addEventListener("focus", () => {
    loadKwHistory().then(renderKwHistory);
  });
  kw.addEventListener("click", () => {
    loadKwHistory().then(renderKwHistory);
  });
  kw.addEventListener("blur", () => {
    // 延遲hide，讓清單的 mousedown 先處理
    setTimeout(hideKwHistory, 180);
  });

  dd.addEventListener("mousedown", async (e) => {
    e.preventDefault(); // 防止 blur 搶先關閉
    const del = e.target.closest(".kw-del");
    const txt = e.target.closest(".kw-text");
    if (del) {
      const a = api();
      if (a?.remove_keyword_history) {
        kwHistory = (await a.remove_keyword_history(del.dataset.kw)) || [];
      }
      renderKwHistory();
      return;
    }
    if (txt) {
      kw.value = txt.dataset.kw || "";
      hideKwHistory();
      doSearch();
    }
  });

  // 點其他地方收起
  document.addEventListener("click", (e) => {
    if (!e.target.closest(".keyword-wrap")) hideKwHistory();
  });
}

function fillSearchBar() {
  const kw = $("#keyword-input");
  const pages = $("#pages-input");
  if (kw) {
    if (!kw.value && config.keyword && !config.keyword.startsWith("UP:")) {
      kw.value = config.keyword;
    }
    kw.placeholder = t("home.keyword_placeholder", "輸入關鍵字…");
  }
  if (pages) pages.value = config.pages ?? 3;
}

/* ---------- 主題 ---------- */
function applyThemeCss(theme) {
  if (!theme || !theme.css) return;
  const root = document.documentElement;
  Object.entries(theme.css).forEach(([k, v]) => {
    if (k.startsWith("--")) root.style.setProperty(k, v);
  });
  root.setAttribute("data-theme", theme.id || "aurora");
}

function renderThemeGrid() {
  const grid = $("#theme-grid");
  if (!grid) return;
  grid.innerHTML = "";
  themeList.forEach((th) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className =
      "theme-swatch" + (th.id === selectedTheme ? " active" : "");
    btn.dataset.themeId = th.id;
    btn.setAttribute("role", "option");
    btn.setAttribute("aria-selected", th.id === selectedTheme ? "true" : "false");
    btn.style.setProperty("--sw-bg", th.css["--bg"] || "#111");
    btn.style.setProperty("--sw-a", th.css["--orb-a"] || th.css["--accent"] || "#5b8cff");
    btn.style.setProperty("--sw-b", th.css["--orb-b"] || th.css["--accent-2"] || "#7c5cff");

    const label = t(`settings.theme_${th.id}`, th.name);
    btn.innerHTML = `
      <span class="sw-orbs"><i></i><i></i></span>
      <span class="sw-check">✓</span>
      <span class="sw-label">${escapeHtml(label)}</span>
    `;
    btn.addEventListener("click", async () => {
      selectedTheme = th.id;
      renderThemeGrid();
      const a = api();
      const cssTheme = await a.apply_theme(th.id);
      applyThemeCss(cssTheme);
      config.theme = th.id;
    });
    grid.appendChild(btn);
  });
}

/* ---------- 設定頁 ---------- */
function fillSettingsForm() {
  $("#set-language").value = config.language || "zh-TW";
  $("#set-player").value = config.player || "mpv";
  $("#set-mpv").value = config.mpv_path || "";
  $("#set-vlc").value = config.vlc_path || "";
  if ($("#set-libmpv")) $("#set-libmpv").value = config.libmpv_dll || "";
  $("#set-cookies").value = config.cookies_path || "";
}

function showToast(msg) {
  const el = $("#save-toast");
  el.textContent = msg;
  el.hidden = false;
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => {
    el.hidden = true;
  }, 2000);
}

async function saveSettings() {
  const partial = {
    language: $("#set-language").value,
    theme: selectedTheme,
    player: $("#set-player").value,
    mpv_path: $("#set-mpv").value.trim(),
    vlc_path: $("#set-vlc").value.trim(),
    libmpv_dll: $("#set-libmpv") ? $("#set-libmpv").value.trim() : "",
    cookies_path: $("#set-cookies").value.trim(),
  };

  const a = api();
  config = await a.save_config(partial);

  // 語言若變更，重拉字典
  if (partial.language) {
    strings = await a.get_strings();
  }

  applyI18n();
  fillSettingsForm();
  renderThemeGrid();
  showToast(t("settings.saved", "已儲存"));
}

async function resetSettings() {
  const a = api();
  config = await a.reset_config();
  strings = await a.get_strings();
  selectedTheme = config.theme || "aurora";
  const cssTheme = await a.get_theme_css(selectedTheme);
  applyThemeCss(cssTheme);
  applyI18n();
  fillSettingsForm();
  renderThemeGrid();
  showToast(t("settings.saved", "已儲存"));
}

async function onLanguageChange() {
  const a = api();
  const lang = $("#set-language").value;
  const res = await a.set_language(lang);
  config.language = res.language;
  strings = res.strings;
  applyI18n();
  fillSearchBar();
  renderThemeGrid();
  updateUpBackBtn();
  updateUpSubBtn();
  // 若首頁已有結果，重渲染以更新按鈕文案
  if (lastVideos.length) renderVideos(lastVideos);
  // 訂閱/歷史頁若正在顯示，重新套用動態文案
  if ($("#page-subs")?.classList.contains("active")) renderLocalSubs();
  if ($("#page-history")?.classList.contains("active")) renderHistoryPage();
}

/* ---------- 狀態列 ---------- */
function setStatus(text, tone = "idle") {
  const bar = $("#status-bar");
  const label = $("#status-text");
  if (label) label.textContent = text || "";
  if (bar) bar.dataset.tone = tone;
}

/* ---------- 影片格子牆 ---------- */
function formatViews(n) {
  n = Number(n) || 0;
  if (n >= 100000000) return (n / 100000000).toFixed(1).replace(/\.0$/, "") + "億";
  if (n >= 10000) return (n / 10000).toFixed(1).replace(/\.0$/, "") + "萬";
  return String(n);
}

function escapeHtml(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function createVideoCard(v, idx, { deletable = false } = {}) {
  const card = document.createElement("article");
  card.className = "video-card glass";
  card.tabIndex = 0;
  card.dataset.bvid = v.bvid || "";
  card.dataset.url = v.url || "";
  card.style.animationDelay = `${Math.min(idx * 30, 400)}ms`;

  const pic = escapeHtml(v.pic || "");
  const title = escapeHtml(v.title || "");
  const dur = escapeHtml(v.duration || "00:00");
  const pub = escapeHtml(v.pubdate || "");
  const author = escapeHtml(v.author || "");
  const views = formatViews(v.view);
  const url = escapeHtml(v.url || "");

  card.innerHTML = `
    <div class="thumb">
      ${pic ? `<img src="${pic}" alt="" loading="lazy" referrerpolicy="no-referrer" />` : `<div class="thumb-fallback"></div>`}
      <span class="dur-badge">${dur}</span>
      <span class="play-hint">${t("home.click_play", "點擊播放")}</span>
      <div class="thumb-shine"></div>
    </div>
    <div class="meta">
      <h3 class="v-title" title="${title}">${title}</h3>
      <div class="v-sub">
        <span class="v-author" data-mid="${escapeHtml(String(v.mid ?? ""))}" data-author="${author}" title="${t("home.up_search_hint", "搜尋這位 UP 主的影片")}">${author}</span>
        <span class="v-views">▶ ${views}</span>
      </div>
      <div class="v-foot">
        <time class="v-pub">${pub}</time>
        ${deletable ? `<button type="button" class="hist-del" title="${t("history.remove", "從歷史移除")}">✕</button>` : ""}
        <button class="copy-url" data-url="${url}" title="${url}">🔗</button>
      </div>
      <div class="v-url" title="${url}">${url}</div>
    </div>
  `;

  // 點擊卡片 → 播放（Phase 3/5 接真播放）
  card.addEventListener("click", (e) => {
    if (e.target.closest(".copy-url")) return;
    if (e.target.closest(".hist-del")) return;
    playVideo(v);
  });
  card.addEventListener("keydown", (e) => {
    if (e.key === "Enter") playVideo(v);
  });

  // 點 UP 主 → 列出他的投稿影片
  const authorEl = card.querySelector(".v-author");
  if (authorEl) {
    authorEl.addEventListener("click", (e) => {
      e.stopPropagation();
      const mid = authorEl.dataset.mid;
      const name = authorEl.dataset.author || "";
      if (mid) {
        // 從歷史/訂閱等頁面點作者名也要先回首頁（doUpSearch 只更新清單、不切頁）
        const from = activePageId();
        switchPage("home");
        doUpSearch(mid, name, 2, from);
      }
    });
  }

  // 複製網址
  const copyBtn = card.querySelector(".copy-url");
  if (copyBtn) {
    copyBtn.addEventListener("click", async (e) => {
      e.stopPropagation();
      const u = copyBtn.dataset.url || "";
      try {
        await navigator.clipboard.writeText(u);
        copyBtn.textContent = "✅";
        setTimeout(() => (copyBtn.textContent = "🔗"), 1200);
      } catch {
        /* ignore */
      }
    });
  }

  // 歷史：單條刪除
  if (deletable) {
    const delBtn = card.querySelector(".hist-del");
    if (delBtn) {
      delBtn.addEventListener("click", async (e) => {
        e.stopPropagation();
        try {
          const a = api();
          if (a?.remove_watch_history) await a.remove_watch_history(v.bvid);
        } catch (err) {
          /* ignore */
        }
        renderHistoryPage();
      });
    }
  }

  return card;
}

function renderVideos(videos) {
  const grid = $("#video-grid");
  grid.innerHTML = "";

  if (!videos || videos.length === 0) {
    setStatus(t("home.no_result", "沒有取得任何影片"), "err");
    return;
  }

  const kw = config.keyword || "";
  const label = kw ? `「${kw}」` : "";
  setStatus(
    `${label} · ${videos.length} 條 · ${t("home.done_hint", "完成")}`,
    "ok"
  );

  videos.forEach((v, idx) => {
    grid.appendChild(createVideoCard(v, idx));
  });
}

let playToastTimer = null;

function showPlayToast(msg, tone = "ok") {
  let el = $("#play-toast");
  if (!el) {
    el = document.createElement("div");
    el.id = "play-toast";
    el.className = "play-toast";
    document.body.appendChild(el);
  }
  el.textContent = msg;
  el.dataset.tone = tone;
  el.hidden = false;
  clearTimeout(playToastTimer);
  playToastTimer = setTimeout(() => {
    el.hidden = true;
  }, 4000);
}

async function playVideo(v) {
  const a = api();
  const isInternal = (config.player || "mpv") === "internal";

  setPlayerStatus(t("player.testing", "試播中…"), "warn");
  showPlayToast(t("player.testing", "試播中…") + " " + (v.title || ""), "warn");
  document.body.style.cursor = "progress";

  // 量測 slot：若內部模式先顯示 slot 再量測，避免 hidden 時 getBoundingClientRect 為 0
  // 導致 mpv force_window 開出極小視窗。
  let rect = getPlayerSlotRect();
  if (isInternal) {
    showPlayerSlot(v.title || "");
    // slot 現在可見，重新量測取得正確幾何
    rect = getPlayerSlotRect();
  }

  try {
    const res = await a.play_video(v.bvid, rect);
    if (res && res.ok) {
      // 記入觀看歷史（fire-and-forget，上限 60、FIFO）
      try {
        a.add_watch_history(v);
      } catch (e) {
        /* ignore */
      }
      const h = res.video_info?.height;
      const info = h ? `${h}p` : "";
      const ac = res.audio_info?.acodec ? ` + ${res.audio_info.acodec}` : "";
      const mode = res.player || "mpv";

      // 後端實際模式為準：內部則顯示 slot，外部則不顯示
      if (mode === "internal") {
        showPlayerSlot(res.title || v.title || "");
        const loading = $("#player-loading");
        if (loading) loading.hidden = true;
        startPlayerProgress();
        setPlayerStatus(t("player.playing", "播放中"), "ok");
        showPlayToast(
          `${t("player.playing", "播放中")} · ${info}${ac} · libmpv`,
          "ok"
        );
        // 依影片解析度調整槽位比例並重新對位 mpv 視窗
        await adaptSlotToVideo(res.video_info);
      } else {
        hidePlayerSlot();
        setPlayerStatus(t("player.playing", "播放中"), "ok");
        showPlayToast(
          `${t("player.playing", "播放中")} · ${info}${ac} · ${mode}`,
          "ok"
        );
      }
    } else {
      hidePlayerSlot();
      setPlayerStatus(t("player.failed", "播放失敗"), "err");
      const rawMsg = (res?.message || "unknown");
      const isMemberOrNoStream =
        /會員|member|premium|找不到可播放|缺少.*串流|解析失敗/i.test(rawMsg);
      const msg = isMemberOrNoStream
        ? t("player.cannot_play", "這部影片我們無法播放（可能為會員限定或沒有可用串流）")
        : t("player.failed_return", "播放失敗，已返回列表");
      showPlayToast(`${msg}：${rawMsg}`, "err");
      showHomeList();
    }
  } catch (e) {
    hidePlayerSlot();
    setPlayerStatus(t("player.failed", "播放失敗"), "err");
    const rawMsg = String(e);
    const isMemberOrNoStream =
      /會員|member|premium|找不到可播放|缺少.*串流|解析失敗/i.test(rawMsg);
    const msg = isMemberOrNoStream
      ? t("player.cannot_play", "這部影片我們無法播放（可能為會員限定或沒有可用串流）")
      : t("player.failed_return", "播放失敗，已返回列表");
    showPlayToast(`${msg}：${rawMsg}`, "err");
    showHomeList();
    console.error(e);
  } finally {
    document.body.style.cursor = "";
  }
}

/* ---------- 內部播放器 UI ---------- */
function showPlayerSlot(title) {
  const slot = $("#player-slot");
  if (!slot) return;
  $("#player-slot-title").textContent = title || "";
  const loading = $("#player-loading");
  if (loading) loading.hidden = false;
  // 重置比例（上一次播放可能改過）
  slot.style.aspectRatio = "";
  setPlayPauseIcon(false);
  slot.hidden = false;
  // 播放中隱藏首頁網格（60 張卡片在 WebView2 後台合成是大 GPU 負擔）
  document.body.classList.add("playing");
}

function hidePlayerSlot() {
  const slot = $("#player-slot");
  if (slot) slot.hidden = true;
  const progress = $("#player-slot-progress");
  if (progress) progress.value = 0;
  document.body.classList.remove("playing");
  clearTimeout(playerProgressTimer);
}

function getPlayerSlotRect() {
  // 只量測 video 區域（控制列在外面，mpv 視窗只蓋這裡）
  const slot = $("#player-slot");
  const area = $("#player-slot-video");
  if (!area) return { x: 0, y: 0, w: 960, h: 540, dpr: 1 };
  const wasHidden = slot && slot.hidden;
  if (wasHidden) slot.hidden = false;
  // 強制佈局完成再量，避免剛顯示時取到 0
  const _ = area.offsetHeight;
  const r = area.getBoundingClientRect();
  if (wasHidden) slot.hidden = true;
  // 最小尺寸，避免 mpv force_window 開出極小視窗
  let w = Math.round(r.width) || 960;
  let h = Math.round(r.height) || 540;
  if (w < 320) w = 320;
  if (h < 180) h = 180;
  return {
    x: Math.round(r.left),
    y: Math.round(r.top),
    w,
    h,
    // 比例定位：rect 佔 client 的比例（DPI 不變量，後端用同一執行緒的
    // GetClientRect 換算，徹底避免跨 DPI 認知座標被縮放的問題）
    fx: r.left / window.innerWidth,
    fy: r.top / window.innerHeight,
    fw: w / window.innerWidth,
    fh: h / window.innerHeight,
    innerW: window.innerWidth,
    innerH: window.innerHeight,
    dpr: window.devicePixelRatio || 1,
  };
}

/* 依影片實際解析度調整槽位比例（垂直影片不再被塞在 16:9 裡），
   然後請後端重新對位 mpv 視窗。 */
async function adaptSlotToVideo(vi) {
  const slot = $("#player-slot");
  try {
    if (slot && vi && vi.width && vi.height) {
      slot.style.aspectRatio = `${vi.width} / ${vi.height}`;
      // 等一幀讓佈局生效再重新量測
      await new Promise((r) => requestAnimationFrame(r));
    }
    const a = api();
    if (a?.reposition_internal) await a.reposition_internal(getPlayerSlotRect());
  } catch (e) {
    console.warn("reposition failed", e);
  }
}

function showHomeList() {
  $$(".nav-btn").forEach((b) => b.classList.toggle("active", b.dataset.page === "home"));
  $$(".page").forEach((p) => p.classList.toggle("active", p.id === "page-home"));
}

/* ---------- 內部播放器控制 ---------- */
let playerProgressTimer = null;

/* 秒 → HH:MM:SS */
function fmtTime(sec) {
  sec = Math.max(0, Math.floor(Number(sec) || 0));
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  const pad = (n) => String(n).padStart(2, "0");
  return `${pad(h)}:${pad(m)}:${pad(s)}`;
}

function updateTimeLabels(st) {
  const cur = $("#player-time-cur");
  const rem = $("#player-time-rem");
  if (!cur || !rem) return;
  const tpos = Number(st?.time_pos) || 0;
  const dur = Number(st?.duration) || 0;
  cur.textContent = fmtTime(tpos);
  rem.textContent = fmtTime(Math.max(0, dur - tpos));
}

function startPlayerProgress() {
  clearTimeout(playerProgressTimer);
  updateTimeLabels({ time_pos: 0, duration: 0 });
  function tick() {
    const a = api();
    if (!a?.libmpv_status) {
      playerProgressTimer = setTimeout(tick, 500);
      return;
    }
    a.libmpv_status().then((st) => {
      const progress = $("#player-slot-progress");
      if (progress && st.duration > 0) {
        const pct = (st.time_pos / st.duration) * 100;
        progress.value = Math.min(100, Math.max(0, pct));
      }
      setPlayPauseIcon(!!st.paused);
      updateTimeLabels(st);
      // 影像確定開始渲染：收掉載入動畫
      if (st.running && st.time_pos > 0.2) {
        const loading = $("#player-loading");
        if (loading) loading.hidden = true;
      }
      if (!st.running) {
        hidePlayerSlot();
        return;
      }
      playerProgressTimer = setTimeout(tick, 500);
    }).catch(() => {
      playerProgressTimer = setTimeout(tick, 500);
    });
  }
  tick();
}

function bindPlayerSlotControls() {
  const btn = $("#player-slot-playpause");
  const back = $("#player-slot-back");
  const progress = $("#player-slot-progress");
  // 左右方向鍵：±10 秒（僅播放中生效）
  document.addEventListener("keydown", (e) => {
    const slot = $("#player-slot");
    if (!slot || slot.hidden) return;
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    const a = api();
    if (!a?.libmpv_status || !a?.seek_internal) return;
    a.libmpv_status()
      .then((st) => {
        if (!st || !st.running || !(st.duration > 0)) return;
        const delta = e.key === "ArrowLeft" ? -10 : 10;
        const target = Math.min(
          st.duration - 0.5,
          Math.max(0, (st.time_pos || 0) + delta)
        );
        return a.seek_internal(target, true);
      })
      .catch(() => {});
  });
  if (btn) {
    btn.addEventListener("click", async () => {
      const a = api();
      if (!a?.pause_internal) return;
      const res = await a.pause_internal();
      if (res && res.ok) {
        setPlayPauseIcon(!!res.paused);
      }
    });
  }
  if (back) {
    back.addEventListener("click", async () => {
      const a = api();
      if (a?.stop_playback) await a.stop_playback();
      hidePlayerSlot();
      showHomeList();
    });
  }
  if (progress) {
    progress.addEventListener("mouseup", async () => {
      const a = api();
      if (!a?.seek_internal) return;
      const st = await a.libmpv_status();
      if (!st || st.duration <= 0) return;
      const seconds = (progress.value / 100) * st.duration;
      await a.seek_internal(seconds, true); // 絕對位置
    });
  }
}

/**
 * 內部播放結束（成功或失敗）：toast + 回影片列表。
 * 由 main.py evaluate_js 呼叫。
 */
window.onPlaybackDone = function (payload) {
  // 先解凍游標/狀態，再收 UI
  document.body.style.cursor = "";
  hidePlayerSlot();
  showHomeList();
  const ok = payload && payload.ok;
  const finished = payload && payload.finished;
  if (ok) {
    setPlayerStatus(t("player.idle", "待命中"), "ok");
    const msg = finished
      ? t("player.finished", "播放結束，已返回列表")
      : t("player.done", "播放完畢");
    showPlayToast(
      msg + (payload.title ? " · " + payload.title : ""),
      "ok"
    );
  } else {
    const stopped = payload && payload.message === "已停止";
    setPlayerStatus(
      stopped ? t("player.idle", "待命中") : t("player.failed", "播放失敗"),
      stopped ? "ok" : "err"
    );
    if (!stopped) {
      showPlayToast(
        t("player.failed_return", "播放失敗，已返回列表") +
          (payload?.message ? ": " + payload.message : ""),
        "err"
      );
    }
  }
};

/* 視窗縮放時重新對位內部播放器（wid 子視窗 / force_window 視窗） */
let repositionTimer = null;
window.addEventListener("resize", () => {
  const slot = $("#player-slot");
  if (!slot || slot.hidden) return;
  clearTimeout(repositionTimer);
  repositionTimer = setTimeout(async () => {
    try {
      const a = api();
      if (a?.reposition_internal) await a.reposition_internal(getPlayerSlotRect());
    } catch (e) {
      console.warn("resize reposition failed", e);
    }
  }, 250);
});

let lastVideos = [];

/* ---------- UP 主列表返回鍵（回到關鍵字搜尋結果／來源頁） ---------- */
let prevSearchVideos = null;
let prevSearchKeyword = "";
let listEpoch = 0;
let upOriginPage = "home"; // 返回鍵的來源頁（subs / history / home）

function resetHomeList() {
  lastVideos = [];
  config.keyword = "";
  const grid = $("#video-grid");
  if (grid) grid.innerHTML = "";
  const kw = $("#keyword-input");
  if (kw) kw.value = "";
  setStatus(t("home.empty", "輸入關鍵字後按「搜尋」"), "idle");
}

function updateUpBackBtn() {
  const btn = $("#up-back-btn");
  if (!btn) return;
  // 只要在 UP 主列表（有目標 UP 或有可還原的搜尋結果）就顯示
  btn.hidden = !(currentUp || prevSearchVideos);
  // 標籤優先序：來源頁（訂閱/歷史）＞ 可還原的搜尋結果 ＞ 空白首頁
  const label =
    upOriginPage && upOriginPage !== "home"
      ? upOriginPage === "subs"
        ? t("home.back_to_subs", "返回訂閱")
        : upOriginPage === "history"
          ? t("home.back_to_history", "返回歷史")
          : t("home.back_to_empty", "返回首頁（無可還原結果）")
      : prevSearchVideos?.length
        ? t("home.back_to_search", "返回關鍵字搜尋結果")
        : t("home.back_to_empty", "返回首頁（無可還原結果）");
  btn.title = label;
  btn.setAttribute("aria-label", label);
}

function backToSearchResults() {
  listEpoch++;
  currentUp = null;
  updateUpSubBtn();
  const origin = upOriginPage;
  upOriginPage = "home";

  if (origin && origin !== "home") {
    // 來源是訂閱/歷史頁 → 回到該頁；首頁先還原進入前的畫面（無則清空）
    if (prevSearchVideos && prevSearchVideos.length) {
      lastVideos = prevSearchVideos;
      if (prevSearchKeyword) config.keyword = prevSearchKeyword;
      renderVideos(lastVideos);
      const kw = $("#keyword-input");
      if (kw) kw.value = config.keyword || "";
    } else {
      resetHomeList();
    }
    prevSearchVideos = null;
    prevSearchKeyword = "";
    switchPage(origin);
    updateUpBackBtn();
    return;
  }

  if (!prevSearchVideos || !prevSearchVideos.length) {
    // 沒有可還原的搜尋結果（如還原的 UP 清單、直接進 UP 列表）→ 清空回初始狀態
    prevSearchVideos = null;
    prevSearchKeyword = "";
    resetHomeList();
    updateUpBackBtn();
    return;
  }
  lastVideos = prevSearchVideos;
  if (prevSearchKeyword) config.keyword = prevSearchKeyword;
  renderVideos(lastVideos);
  const kw = $("#keyword-input");
  if (kw) kw.value = config.keyword || "";
  prevSearchVideos = null;
  prevSearchKeyword = "";
  updateUpBackBtn();
}

function bindUpBackBtn() {
  const btn = $("#up-back-btn");
  if (!btn) return;
  btn.addEventListener("click", backToSearchResults);
  updateUpBackBtn();
}

/* ---------- 訂閱鈕（UP 主列表：＋訂閱 / ✓已訂閱，再按取消） ---------- */
let currentUp = null;   // 目前 UP 主列表 {mid, name}
let localSubs = [];     // 本機訂閱快取

async function loadLocalSubs() {
  try {
    const a = api();
    if (a?.get_subscriptions) localSubs = (await a.get_subscriptions()) || [];
  } catch (e) {
    localSubs = [];
  }
}

function isSubscribed(mid) {
  const m = String(mid ?? "");
  return localSubs.some((s) => String(s.mid) === m);
}

function updateUpSubBtn() {
  const btn = $("#up-sub-btn");
  if (!btn) return;
  btn.hidden = !currentUp;
  if (!currentUp) return;
  const on = isSubscribed(currentUp.mid);
  btn.classList.toggle("subscribed", on);
  const label = on
    ? t("subs.remove_hint", "取消訂閱此 UP 主")
    : t("subs.add_hint", "訂閱此 UP 主");
  btn.title = label;
  btn.setAttribute("aria-label", label);
  const plus = btn.querySelector(".sub-plus");
  const check = btn.querySelector(".sub-check");
  if (plus) plus.style.display = on ? "none" : "";
  if (check) check.style.display = on ? "" : "none";
}

async function toggleUpSubscription() {
  const a = api();
  if (!a || !currentUp) return;
  const mid = currentUp.mid;
  const name = currentUp.name || "";
  try {
    if (isSubscribed(mid)) {
      const res = await a.remove_subscription(mid);
      localSubs = (res && res.subs) || localSubs;
      showPlayToast(t("subs.removed", "已取消訂閱"), "ok");
    } else {
      const res = await a.add_subscription(mid, name);
      localSubs = (res && res.subs) || (await a.get_subscriptions()) || [];
      showPlayToast(t("subs.added", "已訂閱該 UP 主"), "ok");
    }
  } catch (e) {
    showPlayToast(String(e), "err");
  }
  updateUpSubBtn();
}

function bindUpSubBtn() {
  const btn = $("#up-sub-btn");
  if (!btn) return;
  btn.addEventListener("click", toggleUpSubscription);
  updateUpSubBtn();
}

/* ---------- 播放/暫停圖示 ---------- */
function setPlayPauseIcon(paused) {
  const btn = $("#player-slot-playpause");
  if (!btn) return;
  const icPlay = btn.querySelector(".ic-play");
  const icPause = btn.querySelector(".ic-pause");
  if (icPlay && icPause) {
    icPlay.style.display = paused ? "block" : "none";
    icPause.style.display = paused ? "none" : "block";
  }
}

function setPlayerStatus(text, tone) {
  const pill = $("#player-pill");
  $("#player-status").textContent = text;
  const dot = pill.querySelector(".dot");
  const color =
    tone === "err" ? "var(--danger)" : tone === "warn" ? "var(--warn)" : "var(--ok)";
  dot.style.background = color;
  dot.style.boxShadow = `0 0 8px ${color}`;
}

/* ---------- 搜尋 ---------- */
function bindSearch() {
  $("#btn-search").addEventListener("click", doSearch);
  // Enter 也能搜尋
  $("#keyword-input").addEventListener("keydown", (e) => {
    if (e.key === "Enter") doSearch();
  });
}

async function doUpSearch(mid, author, pages = 2, origin = null) {
  const a = api();
  if (!a?.search_up || !mid) return;
  const btn = $("#btn-search");
  const epoch = ++listEpoch;

  // 返回目標頁：來源頁（訂閱/歷史）；在 UP 列表內再點作者則沿用原目標
  if (origin && origin !== "home") upOriginPage = origin;
  else if (!currentUp) upOriginPage = "home";

  // 進入 UP 主列表前，記住目前的關鍵字搜尋結果，供返回鍵還原
  if (!prevSearchVideos && lastVideos.length && !(config.keyword || "").startsWith("UP:")) {
    prevSearchVideos = lastVideos;
    prevSearchKeyword = config.keyword || "";
  }
  // 一開始就設定目標 UP：＋鍵與返回鍵在載入期間即顯示，失敗也保留
  currentUp = { mid: String(mid), name: author || String(mid) };
  updateUpSubBtn();
  updateUpBackBtn();

  btn.disabled = true;
  btn.textContent = t("home.loading", "搜尋中…");
  setStatus(`UP：${author || mid} · ${t("home.loading", "搜尋中…")}`, "busy");
  $("#video-grid").innerHTML = "";

  try {
    const res = await a.search_up(mid, pages, upOriginPage || "home");
    if (epoch !== listEpoch) return; // 期間已按返回或重新搜尋，丟棄過期結果
    if (res && res.ok && res.videos && res.videos.length > 0) {
      lastVideos = res.videos;
      renderVideos(res.videos);
      config.keyword = author ? `UP:${author}` : `UP:${mid}`;
      currentUp = { mid: String(mid), name: res.up_name || author || String(mid) };
      updateUpSubBtn();
      setStatus(
        `UP：${res.up_name || author || mid} · ${res.videos.length} 條 · ${t("home.done_hint", "完成")}`,
        "ok"
      );
    } else {
      lastVideos = [];
      setStatus(
        (res && res.message) || t("home.no_result", "沒有取得任何影片"),
        "err"
      );
    }
  } catch (e) {
    const msg = t("home.error", "發生錯誤：{msg}").replace("{msg}", String(e));
    setStatus(msg, "err");
  } finally {
    btn.disabled = false;
    btn.textContent = t("home.search_btn", "搜尋");
  }
}

async function doSearch() {
  const a = api();
  const keyword = ($("#keyword-input")?.value || "").trim();
  const pages = Math.min(7, Math.max(1, Math.round(Number($("#pages-input")?.value) || 3)));
  const btn = $("#btn-search");

  if (!keyword) {
    setStatus(t("home.empty", "請輸入關鍵字"), "idle");
    return;
  }

  const epoch = ++listEpoch;
  prevSearchVideos = null;
  prevSearchKeyword = "";
  currentUp = null;
  upOriginPage = "home";
  updateUpSubBtn();
  updateUpBackBtn();

  btn.disabled = true;
  btn.textContent = t("home.loading", "搜尋中…");
  setStatus(`「${keyword}」 · ${pages} 頁（${t("home.pages_short", "每頁約 17 部影片")}） · ${t("home.loading", "搜尋中…")}`, "busy");
  $("#video-grid").innerHTML = "";

  try {
    const res = await a.search_videos(keyword, pages);
    if (epoch !== listEpoch) return; // 期間已切換列表，丟棄過期結果
    if (res && res.ok && res.videos && res.videos.length > 0) {
      lastVideos = res.videos;
      renderVideos(res.videos);
      if (res.keyword) config.keyword = res.keyword;
      if (res.pages) config.pages = res.pages;
      loadKwHistory(); // 歷史已在後端記錄，刷新下拉資料
    } else {
      lastVideos = [];
      setStatus(
        (res && res.message) || t("home.no_result", "沒有取得任何影片"),
        "err"
      );
    }
  } catch (e) {
    lastVideos = [];
    const msg = t("home.error", "發生錯誤：{msg}").replace("{msg}", String(e));
    setStatus(msg, "err");
  } finally {
    btn.disabled = false;
    btn.textContent = t("home.search_btn", "搜尋");
  }
}

/* ---------- 路徑瀏覽 + 匯入後驗證 ---------- */
const BROWSE_KINDS = {
  mpv: {
    input: "#set-mpv",
    result: "#result-mpv",
    configKey: "mpv_path",
    types: ["Executable (*.exe)", "All files (*.*)"],
  },
  vlc: {
    input: "#set-vlc",
    result: "#result-vlc",
    configKey: "vlc_path",
    types: ["Executable (*.exe)", "All files (*.*)"],
  },
  libmpv: {
    input: "#set-libmpv",
    result: "#result-libmpv",
    configKey: "libmpv_dll",
    types: ["DLL (*.dll)", "All files (*.*)"],
  },
  cookies: {
    input: "#set-cookies",
    result: "#result-cookies",
    configKey: "cookies_path",
    // cookies 匯入後會打網路探測登入
    probe: true,
    types: [
      "Text files (*.txt)",
      "Netscape cookies (*.txt)",
      "All files (*.*)",
    ],
  },
};

function showFieldResult(kind, res) {
  const meta = BROWSE_KINDS[kind];
  if (!meta?.result) return;
  const el = $(meta.result);
  if (!el) return;
  if (!res) {
    el.hidden = true;
    el.textContent = "";
    el.removeAttribute("data-ok");
    return;
  }
  el.hidden = false;
  el.dataset.ok = res.ok ? "1" : "0";
  el.textContent = res.message || (res.ok ? "OK" : "FAIL");
}

async function runPathValidation(kind, { probe } = {}) {
  const meta = BROWSE_KINDS[kind];
  if (!meta) return null;
  const a = api();
  if (!a?.validate_path) return null;
  const path = ($(meta.input)?.value || "").trim();
  if (!path) {
    showFieldResult(kind, {
      ok: false,
      message: t("validate.empty_path", "請先選擇路徑"),
    });
    return null;
  }
  showFieldResult(kind, {
    ok: true,
    message: t("validate.checking", "驗證中…"),
  });
  try {
    const useProbe = probe != null ? probe : !!meta.probe;
    const res = await a.validate_path(kind, path, useProbe);
    showFieldResult(kind, res);
    // 成功才寫回 config（不强制按儲存也能生效）
    if (res && res.ok && meta.configKey) {
      const patch = {};
      patch[meta.configKey] = res.path || path;
      config = await a.save_config(patch);
    }
    return res;
  } catch (e) {
    const msg = String(e);
    showFieldResult(kind, { ok: false, message: msg });
    return { ok: false, message: msg };
  }
}

function bindBrowseButtons() {
  $$(".browse-btn[data-browse]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const kind = btn.dataset.browse;
      const meta = BROWSE_KINDS[kind];
      if (!meta) return;
      const a = api();
      if (!a?.browse_file) return;
      try {
        const path = await a.browse_file(kind);
        if (path) {
          const input = $(meta.input);
          if (input) input.value = path;
          // 匯入後立刻驗證（cookies 會探測是否有效登入）
          await runPathValidation(kind);
        }
      } catch (e) {
        console.warn("browse_file failed", e);
      }
    });
  });

  $$(".browse-btn[data-test]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      await runPathValidation(btn.dataset.test);
    });
  });
}

/* ---------- 訂閱頁 ---------- */
let biliSubs = [];
let biliSynced = false;
let biliSyncing = false;

function upCell(item) {
  const cell = document.createElement("button");
  cell.type = "button";
  cell.className = "up-cell";
  const mid = String(item.mid ?? "");
  const name = item.name || "";
  const face = item.face || "";
  const initial = (name || "?").trim().slice(0, 1);
  cell.innerHTML = `
    <span class="up-avatar">${
      face
        ? `<img src="${escapeHtml(face)}" alt="" loading="lazy" referrerpolicy="no-referrer" />`
        : escapeHtml(initial)
    }</span>
    <span class="up-name" title="${escapeHtml(name)}">${escapeHtml(name)}</span>`;
  cell.addEventListener("click", () => {
    if (!mid) return;
    // UP 格子只存在於訂閱頁（renderLocalSubs/renderBiliSubs）→ 來源必定 subs
    switchPage("home");
    doUpSearch(mid, name, 2, "subs");
  });
  return cell;
}

function renderUpGrid(grid, items) {
  grid.innerHTML = "";
  items.forEach((it) => grid.appendChild(upCell(it)));
}

function renderLocalSubs() {
  const grid = $("#local-subs-grid");
  if (!grid) return;
  renderUpGrid(grid, localSubs);
  const empty = $("#local-subs-empty");
  if (empty) empty.hidden = localSubs.length > 0;
  const st = $("#local-subs-status");
  if (st) st.textContent = localSubs.length ? `${localSubs.length}` : "";
}

function renderBiliSubs() {
  const grid = $("#bili-subs-grid");
  if (!grid) return;
  renderUpGrid(grid, biliSubs);
  const empty = $("#bili-subs-empty");
  if (empty) empty.hidden = biliSubs.length > 0;
}

async function syncBiliSubs(force = false) {
  const a = api();
  const status = $("#bili-subs-status");
  const btn = $("#btn-sync-subs");
  if (!a?.get_bili_subscriptions) return;
  if (biliSyncing) return;
  if (biliSynced && !force) return; // 本次會話已同步過，不再自動重抓
  biliSyncing = true;
  if (btn) btn.disabled = true;
  if (status) status.textContent = t("subs.syncing", "同步中…");
  try {
    const res = await a.get_bili_subscriptions();
    if (res && res.ok) {
      biliSubs = res.subs || [];
      biliSynced = true;
      renderBiliSubs();
      if (status) {
        status.textContent = t("subs.synced", "已同步 {n} 位")
          .replace("{n}", biliSubs.length);
      }
    } else {
      biliSubs = [];
      renderBiliSubs();
      const code = res && res.message;
      const msg =
        code === "no_cookie" || code === "not_logged_in"
          ? t("subs.no_cookie", "尚未設定 Cookie 或未登入")
          : t("subs.sync_fail", "同步失敗：{msg}").replace(
              "{msg}",
              (res && res.message) || ""
            );
      if (status) status.textContent = msg;
      const empty = $("#bili-subs-empty");
      if (empty) empty.hidden = false;
    }
  } catch (e) {
    if (status) {
      status.textContent = t("subs.sync_fail", "同步失敗：{msg}").replace(
        "{msg}",
        String(e)
      );
    }
  } finally {
    biliSyncing = false;
    if (btn) btn.disabled = false;
  }
}

async function renderSubsPage() {
  await loadLocalSubs();
  renderLocalSubs();
  syncBiliSubs(); // 首次進入自動同步，之後按鈕手動刷新
}

function bindSubsPage() {
  $("#btn-sync-subs")?.addEventListener("click", () => syncBiliSubs(true));
}

/* ---------- 歷史頁 ---------- */
async function renderHistoryPage() {
  let items = [];
  try {
    const a = api();
    if (a?.get_watch_history) items = (await a.get_watch_history()) || [];
  } catch (e) {
    items = [];
  }

  const grid = $("#history-grid");
  if (!grid) return;
  grid.innerHTML = "";

  const n = items.length;
  const countEl = $("#history-count");
  if (countEl) {
    countEl.textContent = n
      ? t("history.count", "{n} / 60").replace("{n}", String(n))
      : "";
  }
  const clearBtn = $("#btn-clear-history");
  if (clearBtn) {
    clearBtn.disabled = n === 0;
    clearBtn.textContent = t("history.clear", "清空歷史");
    clearBtn.dataset.armed = ""; // 重設兩段式確認
  }
  const bar = $("#history-status");
  const statusText = $("#history-status-text");
  if (statusText) {
    statusText.textContent = n
      ? t("history.total", "共 {n} 筆 · 最多 60 筆，最舊自動淘汰").replace(
          "{n}",
          String(n)
        )
      : t("history.empty", "尚無觀看紀錄");
  }
  if (bar) bar.dataset.tone = n ? "ok" : "idle";

  items.forEach((v, idx) => {
    grid.appendChild(createVideoCard(v, idx, { deletable: true }));
  });
}

function bindHistoryPage() {
  const btn = $("#btn-clear-history");
  if (!btn) return;
  let armTimer = null;
  btn.addEventListener("click", async () => {
    if (btn.dataset.armed !== "1") {
      // pywebview 的 confirm() 不可靠 → 兩段式確認
      btn.dataset.armed = "1";
      btn.textContent = t("history.clear_confirm", "再按一次確認清空");
      clearTimeout(armTimer);
      armTimer = setTimeout(() => {
        btn.dataset.armed = "";
        btn.textContent = t("history.clear", "清空歷史");
      }, 3000);
      return;
    }
    clearTimeout(armTimer);
    btn.dataset.armed = "";
    try {
      const a = api();
      if (a?.clear_watch_history) await a.clear_watch_history();
    } catch (e) {
      /* ignore */
    }
    renderHistoryPage();
    showPlayToast(t("history.cleared", "已清空觀看歷史"), "ok");
  });
}

/* ---------- 啟動 ---------- */
async function boot() {
  await waitForApi();
  const a = api();

  [config, strings, themeList] = await Promise.all([
    a.get_config(),
    a.get_strings(),
    a.get_themes(),
  ]);

  selectedTheme = config.theme || "aurora";
  const cssTheme = await a.get_theme_css(selectedTheme);
  applyThemeCss(cssTheme);

  applyI18n();
  fillSettingsForm();
  renderThemeGrid();
  bindNav();
  bindSearch();
  bindKeywordHistory();
  bindUpBackBtn();
  bindUpSubBtn();
  bindSubsPage();
  bindHistoryPage();
  loadLocalSubs().then(() => updateUpSubBtn());
  loadKwHistory();
  bindBrowseButtons();
  bindPlayerSlotControls();

  // 播放器變更即時寫回（避免沒按儲存就播，仍走舊模式）
  $("#set-player")?.addEventListener("change", async () => {
    try {
      const a2 = api();
      config = await a2.save_config({ player: $("#set-player").value });
      showToast(
        t("settings.player_saved", "播放器：") +
          ($("#set-player").selectedOptions[0]?.text || $("#set-player").value)
      );
    } catch (e) {
      console.warn(e);
    }
  });

  setStatus(t("home.empty", "尚未搜尋，選好分類與條數後按「搜尋」"), "idle");

  // 首頁搜尋欄帶入上次的關鍵字/頁數
  fillSearchBar();

  // 還原上次搜尋結果
  try {
    const last = await a.get_last_results();
    if (last && last.videos && last.videos.length > 0) {
      lastVideos = last.videos;
      if (last.keyword) {
        config.keyword = last.keyword;
        const kw = $("#keyword-input");
        if (kw) kw.value = last.keyword;
      }
      if (last.pages) {
        config.pages = last.pages;
        const pg = $("#pages-input");
        if (pg) pg.value = last.pages;
      }
      renderVideos(last.videos);
      // 還原的是 UP 主清單（keyword: UP:xxx）→ 立即設定目標，＋鍵/返回鍵一開就可用
      const kwLast = last.keyword || "";
      if (kwLast.startsWith("UP:")) {
        const v0 = (last.videos[0] || {});
        currentUp = {
          mid: String(v0.mid ?? ""),
          name: v0.author || kwLast.slice(3),
        };
        if (!currentUp.mid) currentUp = null;
        // 還原進入來源（訂閱/歷史）→ 返回鍵回到該頁
        const org = last.origin;
        upOriginPage = org && org !== "home" ? org : "home";
        // 還原先前行首頁畫面（關鍵字搜尋結果）→ 返回時首頁要顯示得出來
        const homeState = last.home || {};
        if (homeState.videos && homeState.videos.length > 0) {
          prevSearchVideos = homeState.videos;
          prevSearchKeyword = homeState.keyword || "";
        }
        updateUpSubBtn();
        updateUpBackBtn();
      }
      showPlayToast(t("player.restored", "已還原上次搜尋結果"), "ok");
    }
  } catch (e) {
    console.warn("restore last results failed", e);
  }

  // 內部播放器背景檢查：與實際播放同一條路徑（import mpv），不可用時啟動即警示
  if ((config.player || "mpv") === "internal") {
    try {
      const st = await a.get_libmpv_status();
      if (st && !st.ready) {
        const reason = st.error || t("player.libmpv_unknown", "未知原因");
        showPlayToast(
          t("player.libmpv_warn", "內部播放器不可用：{msg}，請在設定檢查 libmpv").replace(
            "{msg}",
            reason
          ),
          "err"
        );
      }
    } catch (e) {
      console.warn("libmpv boot check failed", e);
    }
  }

  // 設定事件
  $("#btn-save").addEventListener("click", saveSettings);
  $("#btn-reset").addEventListener("click", resetSettings);
  $("#set-language").addEventListener("change", onLanguageChange);

  // 啟動時對已填路徑做一次「格式」驗證（cookies 不打網路，避免開機卡住）
  setTimeout(async () => {
    try {
      const a = api();
      if (!a?.validate_settings_paths) return;
      const summary = await a.validate_settings_paths();
      (summary?.items || []).forEach((item) => {
        if (item && item.kind && BROWSE_KINDS[item.kind]) {
          // 僅顯示；不自動改 config
          const pathVal = ($(BROWSE_KINDS[item.kind].input)?.value || "").trim();
          if (pathVal || item.kind === "cookies") {
            showFieldResult(item.kind, item);
          }
        }
      });
    } catch (e) {
      console.warn("startup validate failed", e);
    }
  }, 400);
}

async function startApp(retries = 1) {
  try {
    await boot();
  } catch (err) {
    console.error(err);
    if (retries > 0) {
      // 瞬時錯誤（橋接競態等）：等一下重試一次
      await new Promise((r) => setTimeout(r, 800));
      return startApp(retries - 1);
    }
    document.body.insertAdjacentHTML(
      "beforeend",
      `<div style="position:fixed;bottom:12px;left:12px;color:#ff5c7a;font-size:12px;z-index:99">
        Boot error: ${String(err).replace(/</g, "&lt;")}
       </div>`
    );
  }
}

startApp();
