/* ==========================================================================
   US FLOOD & AD RADAR — Light-Mode Mapbox Spatial Workbench Script
   Static Data Contracts (Relative Paths):
     - ./data/latest.json
     - ./data/history.json
     - ./data/layers.geojson
   ========================================================================== */

(() => {
  "use strict";

  const DATA_PATHS = {
    latest: "./data/latest.json",
    history: "./data/history.json",
    layers: "./data/layers.geojson",
  };

  const US_DEFAULT_CENTER = [38.2, -96.5];
  const US_DEFAULT_ZOOM = 4;

  const DEFAULT_LINKS = [
    { name: "NOAA WPC 1–5 天强降雨风险 (ERO)", url: "https://www.wpc.ncep.noaa.gov/qpf/excessive_rainfall_outlook_ero.php" },
    { name: "NOAA WPC 7 天累计降水量预报 (QPF)", url: "https://www.wpc.ncep.noaa.gov/qpf/day1-7.shtml" },
    { name: "NOAA NHC 国家飓风中心官网", url: "https://www.nhc.noaa.gov/" },
    { name: "NOAA CPC 3–14 天气象灾害展望", url: "https://www.cpc.ncep.noaa.gov/products/predictions/threats/threats.php" },
    { name: "NOAA NWS 全美实时气象预警地图", url: "https://www.weather.gov/" },
  ];

  /* Soft luminous Mapbox-style NOAA layer fills */
  const LAYER_STYLES = {
    wpc_ero: { color: "#d97706", fillColor: "#f59e0b", fillOpacity: 0.3, weight: 1.2, label: "WPC 1–5天强降雨" },
    cpc_3_7: { color: "#c2410c", fillColor: "#ea580c", fillOpacity: 0.28, weight: 1.2, label: "CPC 3–7天洪涝" },
    wpc_qpf_7d: { color: "#60a5fa", fillColor: "#3b82f6", fillOpacity: 0.24, weight: 0.85, label: "7天雨量 ≥ 2\"" },
    nhc_tropical: { color: "#db2777", fillColor: "#ec4899", fillOpacity: 0.26, weight: 1.5, label: "NHC 飓风 / 生成区" },
    nws_alerts: { color: "#0284c7", fillColor: "#0ea5e9", fillOpacity: 0.24, weight: 1.1, label: "NWS 实时预警" },
    cpc_8_14: { color: "#ca8a04", fillColor: "#eab308", fillOpacity: 0.22, weight: 1.1, label: "CPC 8–14天远期" },
    river_flood: { color: "#7c3aed", fillColor: "#8b5cf6", fillOpacity: 0.28, weight: 1.2, label: "WPC 河流洪水" },
  };

  /* Free zero-API-key Esri World Light/Dark Gray Canvas (Base + Reference Labels) */
  const BASEMAPS = {
    light: {
      base: "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
      ref: "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}",
    },
    dark: {
      base: "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}",
      ref: "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}",
    },
  };

  const REGION_SHORT_LABELS = {
    gulf_southeast: "墨西哥湾与东南",
    northeast: "东北部",
    west_coast: "西海岸",
    midwest_river: "中西部与流域",
    other: "其他内陆",
  };

  const TIMELINE_SHORT_TITLES = {
    day_1: { range: "Day 1", tag: "临灾防尾声" },
    day_2_5: { range: "Day 2–5", tag: "黄金加投窗" },
    day_3_7: { range: "Day 3–7", tag: "河洪/热带" },
    day_8_14: { range: "Day 8–14", tag: "远期雷达" },
  };

  const LEVEL_META = {
    RED: {
      cls: "level-red",
      navShort: "红灯强警",
      actionShort: "黄金加投 · 预算 +50–150%",
      label: "红灯 · 黄金加投",
      color: "#ef4444",
    },
    YELLOW: {
      cls: "level-yellow",
      navShort: "黄灯关注",
      actionShort: "备战加词 · 预算 +15–30%",
      label: "黄灯 · 备战加词",
      color: "#f59e0b",
    },
    GREEN: {
      cls: "level-green",
      navShort: "绿灯常规",
      actionShort: "日常观望 · 维持基础预算",
      label: "绿灯 · 日常观望",
      color: "#16a34a",
    },
  };

  const state = {
    latest: null,
    history: null,
    geojson: null,
    map: null,
    baseTileLayer: null,
    refTileLayer: null,
    layerGroups: {},
    metroLayerGroup: null,
    metroMarkersById: new Map(),
    metrosById: new Map(),
    activeTimelineId: null,
    regionFilter: "all",
    riskFilter: "all",
    tableQuery: "",
    sortKey: "score",
    sortDirection: "descending",
    searchActiveIdx: -1,
    searchResults: [],
  };

  const colorSchemeMedia = window.matchMedia("(prefers-color-scheme: dark)");
  const collator = new Intl.Collator("zh-CN", { numeric: true, sensitivity: "base" });

  /* ------------------------------------------------------------------------
     Helpers
     ------------------------------------------------------------------------ */

  function escapeHtml(value) {
    return String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  function levelInfo(level) {
    const key = String(level || "GREEN").toUpperCase();
    return LEVEL_META[key] || LEVEL_META.GREEN;
  }

  function safeNumber(val, fallback = 0) {
    const n = Number(val);
    return Number.isFinite(n) ? n : fallback;
  }

  function shortCityName(metro) {
    const zh = metro.name_zh || metro.name_en || metro.id || "";
    return zh.replace(/都市圈$|大都会区$/, "");
  }

  /* ------------------------------------------------------------------------
     Theme Management (Default: Light Mode, 3-state Light / Dark / System)
     ------------------------------------------------------------------------ */

  function getStoredTheme() {
    try {
      const saved = localStorage.getItem("color-scheme");
      if (saved === "light" || saved === "dark" || saved === "system") {
        return saved;
      }
      return "light";
    } catch (_) {
      return "light";
    }
  }

  function getEffectiveTheme() {
    const mode = getStoredTheme();
    if (mode === "light" || mode === "dark") return mode;
    return colorSchemeMedia.matches ? "dark" : "light";
  }

  function applyThemeMode(mode, persist = false) {
    const normalized = mode === "dark" || mode === "system" ? mode : "light";
    const meta = document.querySelector('meta[name="color-scheme"]');
    if (meta) {
      meta.content = normalized === "system" ? "light dark" : normalized;
    }
    document.documentElement.dataset.theme = normalized;

    if (persist) {
      try {
        localStorage.setItem("color-scheme", normalized);
      } catch (_) {
        /* Ignore storage write failures */
      }
    }
    syncThemeControls();
    updateMapTiles();
  }

  function syncThemeControls() {
    const stored = getStoredTheme();
    const sysText = colorSchemeMedia.matches ? "当前深色" : "当前浅色";
    const sysLabel = document.getElementById("theme-system-label");
    if (sysLabel) {
      sysLabel.textContent = "自动";
      sysLabel.title = `跟随系统 (${sysText})`;
    }
    document.querySelectorAll('input[name="theme-mode"]').forEach((radio) => {
      radio.checked = radio.value === stored;
    });
  }

  /* ------------------------------------------------------------------------
     Dual Clocks (BJT & ET)
     ------------------------------------------------------------------------ */

  function updateClocks() {
    const now = new Date();
    const bjtEl = document.getElementById("clock-bjt");
    const etEl = document.getElementById("clock-et");
    try {
      if (bjtEl) {
        bjtEl.textContent = new Intl.DateTimeFormat("zh-CN", {
          timeZone: "Asia/Shanghai",
          hour: "2-digit",
          minute: "2-digit",
          second: "2-digit",
          hour12: false,
        }).format(now);
      }
      if (etEl) {
        etEl.textContent = new Intl.DateTimeFormat("en-US", {
          timeZone: "America/New_York",
          hour: "2-digit",
          minute: "2-digit",
          second: "2-digit",
          hour12: false,
        }).format(now);
      }
    } catch (_) {
      if (bjtEl) bjtEl.textContent = now.toLocaleTimeString();
      if (etEl) etEl.textContent = now.toUTCString().slice(17, 25);
    }
  }

  /* ------------------------------------------------------------------------
     Native Modal Dialog (Source Health) + Light-Dismiss Fallback
     ------------------------------------------------------------------------ */

  function setupHealthDialog() {
    const dialog = document.getElementById("health-dialog");
    const openBtn = document.getElementById("health-btn");
    if (!dialog || !openBtn) return;

    openBtn.addEventListener("click", () => {
      if (typeof dialog.showModal === "function") {
        dialog.showModal();
      } else {
        dialog.setAttribute("open", "");
      }
    });

    dialog.addEventListener("close", () => {
      dialog.returnValue = "";
    });

    if (!("closedBy" in HTMLDialogElement.prototype)) {
      dialog.addEventListener("click", (event) => {
        if (event.target !== dialog) return;
        const rect = dialog.getBoundingClientRect();
        const isInside =
          rect.top <= event.clientY &&
          event.clientY <= rect.top + rect.height &&
          rect.left <= event.clientX &&
          event.clientX <= rect.left + rect.width;
        if (!isInside) dialog.close();
      });
    }
  }

  /* ------------------------------------------------------------------------
     Data Loading
     ------------------------------------------------------------------------ */

  async function fetchJsonSafe(url) {
    const resp = await fetch(url, { cache: "no-store" });
    if (!resp.ok) {
      throw new Error(`HTTP ${resp.status} (${url})`);
    }
    return resp.json();
  }

  function showWaitingNotice(reason) {
    const area = document.getElementById("status-banner-area");
    if (!area) return;
    area.hidden = false;
    area.innerHTML = `
      <div class="notice-card">
        <strong>尚未检测到监控数据文件</strong>：未能读取 <code>./data/latest.json</code>（${escapeHtml(reason)}）。
        如刚部署本仓库，请前往 GitHub <strong>Actions</strong> 页面手动运行一次监控工作流，或本地执行 <code>python -m src.main</code> 生成静态数据后刷新页面。
      </div>
    `;
  }

  function hideWaitingNotice() {
    const area = document.getElementById("status-banner-area");
    if (area) {
      area.hidden = true;
      area.innerHTML = "";
    }
  }

  /* ------------------------------------------------------------------------
     Renderers: Header, Summary Card, Brief, Timeline, Top Metros
     ------------------------------------------------------------------------ */

  function renderProfileAndMeta(data) {
    const profile = data.profile || {};
    const titleEl = document.getElementById("project-title");
    const subEl = document.getElementById("project-subtitle");
    if (titleEl && profile.project_title) {
      titleEl.textContent = profile.project_title;
      document.title = `${profile.project_title} · US FLOOD & AD RADAR`;
    }
    if (subEl && profile.project_subtitle) {
      subEl.textContent = profile.project_subtitle;
    }

    const navUpdated = document.getElementById("nav-updated-text");
    const updatedChip = document.getElementById("updated-chip");
    const bjtRaw = data.generated_at_bjt || "--";
    const etRaw = data.generated_at_et || "--";
    if (navUpdated) {
      const compact = bjtRaw.replace(/\s*\(UTC\+8\)\s*/i, "").replace(/^\d{4}-/, "");
      navUpdated.textContent = `更新 ${compact} BJT`;
    }
    if (updatedChip) {
      updatedChip.title = `北京时间: ${bjtRaw} | 美东时间: ${etRaw}`;
    }

    const genBjt = document.getElementById("generated-bjt");
    const genEt = document.getElementById("generated-et");
    if (genBjt) genBjt.textContent = `北京时间更新: ${bjtRaw}`;
    if (genEt) genEt.textContent = `美东时间更新: ${etRaw}`;

    const lead = profile.delivery_lead_days ?? 2;
    const gw = Array.isArray(profile.golden_window_days) ? profile.golden_window_days : [2, 5];
    const metaPill = document.getElementById("delivery-meta-pill");
    if (metaPill) {
      metaPill.textContent = `配送提前期 ${lead} 天 · 黄金窗 Day ${gw[0]}–${gw[1]}`;
    }

    const badgesEl = document.getElementById("platform-badges");
    if (badgesEl && Array.isArray(profile.platforms) && profile.platforms.length > 0) {
      badgesEl.innerHTML = "";
      profile.platforms.forEach((p) => {
        const span = document.createElement("span");
        span.className = "soft-tag";
        span.textContent = p;
        badgesEl.appendChild(span);
      });
    }

    const prodList = document.getElementById("product-examples-list");
    if (prodList && Array.isArray(profile.product_examples)) {
      prodList.innerHTML = "";
      profile.product_examples.forEach((item) => {
        const li = document.createElement("li");
        li.textContent = item;
        prodList.appendChild(li);
      });
    }
  }

  function renderSourceHealth(sources) {
    const btn = document.getElementById("health-btn");
    const btnText = document.getElementById("health-btn-text");
    const listEl = document.getElementById("health-dialog-list");
    const items = Array.isArray(sources) ? sources : [];

    if (btn && btnText) {
      btn.classList.remove("is-ok", "is-warn", "is-err");
      if (items.length === 0) {
        btnText.textContent = "数据源";
      } else {
        const okCount = items.filter((s) => s.ok).length;
        btnText.textContent = `数据源 ${okCount}/${items.length}`;
        if (okCount === items.length) btn.classList.add("is-ok");
        else if (okCount > 0) btn.classList.add("is-warn");
        else btn.classList.add("is-err");
      }
    }

    if (!listEl) return;
    listEl.innerHTML = "";
    if (items.length === 0) {
      listEl.innerHTML = '<p class="empty-placeholder">暂无数据源健康记录。</p>';
      return;
    }

    items.forEach((src) => {
      const row = document.createElement("div");
      row.className = "health-item";

      const body = document.createElement("div");
      body.className = "health-item-body";

      const title = document.createElement("div");
      title.className = "health-item-title";
      title.textContent = src.name || src.id || "未知源";
      body.appendChild(title);

      const meta = document.createElement("div");
      meta.className = "health-item-meta";
      const latencyText = src.latency_ms != null ? ` · 耗时 ${Math.round(src.latency_ms)}ms` : "";
      meta.textContent = `ID: ${src.id || "--"} · 抓取要素: ${safeNumber(src.feature_count, 0)}${latencyText}`;
      body.appendChild(meta);

      if (src.error) {
        const err = document.createElement("div");
        err.className = "health-item-err";
        err.textContent = `异常信息: ${src.error}`;
        body.appendChild(err);
      }

      const tag = document.createElement("span");
      tag.className = `health-status-tag ${src.ok ? "ok" : "fail"}`;
      tag.textContent = src.ok ? "正常" : "异常";

      row.appendChild(body);
      row.appendChild(tag);
      listEl.appendChild(row);
    });
  }

  function renderSignalSummary(data) {
    const sig = data.signal || {};
    const metros = Array.isArray(data.metros) ? data.metros : [];
    const totalMetros = metros.length || 45;
    const meta = levelInfo(sig.level);
    const adIndex = Math.max(0, Math.min(100, Math.round(safeNumber(sig.ad_index, 0))));

    // Top Nav Signal Pill
    const navPill = document.getElementById("nav-signal-pill");
    const navText = document.getElementById("nav-signal-text");
    if (navPill) {
      navPill.classList.remove("level-green", "level-yellow", "level-red");
      navPill.classList.add(meta.cls);
    }
    if (navText) {
      navText.textContent = `${meta.navShort} · ${adIndex}/100`;
    }

    // Hero Floating Left Summary Card
    const actionPill = document.getElementById("summary-action-pill");
    const actionText = document.getElementById("summary-action-text");
    if (actionPill) {
      actionPill.classList.remove("level-green", "level-yellow", "level-red");
      actionPill.classList.add(meta.cls);
    }
    if (actionText) {
      actionText.textContent = meta.actionShort;
    }

    const heroPop = document.getElementById("hero-kpi-pop");
    const heroMetros = document.getElementById("hero-kpi-metros");
    const sparkCurrent = document.getElementById("sparkline-current");
    if (heroPop) {
      heroPop.textContent = `${safeNumber(sig.affected_pop_millions, 0).toFixed(1)}M`;
    }
    if (heroMetros) {
      heroMetros.textContent = `${safeNumber(sig.affected_metro_count, 0)} / ${totalMetros}`;
    }
    if (sparkCurrent) {
      sparkCurrent.textContent = `${adIndex} / 100`;
    }

    // Active storms mini chip
    const stormCount = safeNumber(sig.active_storms_count, 0);
    const stormChip = document.getElementById("summary-storm-chip");
    if (stormChip) {
      stormChip.hidden = stormCount <= 0;
      stormChip.textContent = `${stormCount} 活跃热带气旋`;
    }

    // Conditional anti-burn tail warning
    const tailBox = document.getElementById("hero-tail-warning");
    const tailText = document.getElementById("hero-tail-warning-text");
    if (tailBox) {
      const showTail = Boolean(sig.tail_only_warning);
      tailBox.hidden = !showTail;
      if (showTail && typeof sig.tail_only_warning === "string" && tailText) {
        tailText.textContent = sig.tail_only_warning;
      }
    }

    // Brief section signal tags & guidance
    const briefTag = document.getElementById("brief-signal-tag");
    const briefTagLabel = document.getElementById("brief-signal-label");
    if (briefTag) {
      briefTag.classList.remove("level-green", "level-yellow", "level-red");
      briefTag.classList.add(meta.cls);
    }
    if (briefTagLabel) {
      briefTagLabel.textContent = `${sig.label_zh || meta.label} (${adIndex}/100)`;
    }

    const peakEl = document.getElementById("brief-peak-window");
    if (peakEl) {
      peakEl.textContent = `峰值窗口: ${sig.peak_window || "暂无明显峰值"}`;
    }

    const budgetEl = document.getElementById("budget-hint-text");
    if (budgetEl && sig.budget_hint) {
      budgetEl.textContent = sig.budget_hint;
    }

    const gougingText = document.getElementById("gouging-notice-text");
    if (gougingText && sig.price_gouging_notice) {
      gougingText.textContent = sig.price_gouging_notice;
    }

    renderActiveStorms(data.active_storms);
    renderBriefTargetChips(metros);
  }

  function renderActiveStorms(storms) {
    const strip = document.getElementById("active-storms-strip");
    const list = document.getElementById("active-storms-list");
    if (!strip || !list) return;

    const items = Array.isArray(storms) ? storms : [];
    list.innerHTML = "";
    if (items.length === 0) {
      strip.hidden = true;
      return;
    }

    strip.hidden = false;
    items.forEach((storm) => {
      const li = document.createElement("li");
      li.className = "storm-chip";
      if (typeof storm === "string") {
        li.textContent = storm;
      } else {
        const name = storm.name || storm.storm_name || storm.id || "热带系统";
        const cls = storm.classification || storm.category || "";
        const wind = storm.intensity_mph || storm.max_wind_mph;
        const parts = [name];
        if (cls) parts.push(cls);
        if (wind) parts.push(`${wind} mph`);
        li.textContent = parts.join(" · ");
      }
      list.appendChild(li);
    });
  }

  function renderBriefTargetChips(metros) {
    const wrap = document.getElementById("brief-target-metros");
    if (!wrap) return;
    wrap.innerHTML = "";

    const elevated = metros
      .filter((m) => safeNumber(m.score, 0) > 0)
      .sort((a, b) => safeNumber(b.score) - safeNumber(a.score) || safeNumber(b.pop_millions) - safeNumber(a.pop_millions))
      .slice(0, 8);

    if (elevated.length === 0) {
      wrap.innerHTML = '<span class="empty-chip">当前全美 45 城均处于低风险常规状态，维持日常预算即可。</span>';
      return;
    }

    elevated.forEach((m) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "target-metro-chip";
      const meta = levelInfo(m.level);
      const dot = document.createElement("span");
      dot.className = "dot";
      dot.style.background = meta.color;
      dot.setAttribute("aria-hidden", "true");
      btn.appendChild(dot);
      btn.append(`${shortCityName(m)}, ${m.state || ""} · ${safeNumber(m.score)}分`);
      btn.addEventListener("click", () => focusMetroOnMap(m.id, true));
      wrap.appendChild(btn);
    });
  }

  function renderBrief(brief) {
    const b = brief || {};
    const badge = document.getElementById("brief-source-badge");
    const modelEl = document.getElementById("brief-model-text");
    const fallbackNote = document.getElementById("brief-fallback-note");

    const source = b.source || "rules_only";
    if (badge) {
      badge.classList.remove("is-rules");
      if (source === "gemini_ai" || source === "gemini") {
        badge.textContent = "Gemini AI 解读";
      } else {
        badge.textContent = "确定性规则引擎";
        badge.classList.add("is-rules");
      }
    }
    if (modelEl) {
      modelEl.textContent = b.model ? `模型: ${b.model}` : "";
    }
    if (fallbackNote) {
      if (b.fallback_reason && source !== "gemini_ai") {
        fallbackNote.hidden = false;
        fallbackNote.textContent = `说明: ${b.fallback_reason}`;
      } else {
        fallbackNote.hidden = true;
      }
    }

    const setTxt = (id, val, fallback = "--") => {
      const el = document.getElementById(id);
      if (el) el.textContent = val || fallback;
    };

    setTxt("brief-headline", b.headline, "暂无简报标题");
    setTxt("brief-ad-action", b.ad_action, "暂无广告动作建议");
    setTxt("brief-window-analysis", b.window_analysis, "暂无窗口期分析");
    setTxt("brief-risk-notes", b.risk_notes, "暂无额外风险提示");

    const hiBody = document.getElementById("noaa-highlights-body");
    if (hiBody) {
      hiBody.innerHTML = "";
      const hl = b.noaa_highlights;
      if (Array.isArray(hl) && hl.length > 0) {
        const ul = document.createElement("ul");
        hl.forEach((line) => {
          const li = document.createElement("li");
          li.textContent = typeof line === "string" ? line : JSON.stringify(line);
          ul.appendChild(li);
        });
        hiBody.appendChild(ul);
      } else if (typeof hl === "string" && hl.trim()) {
        const p = document.createElement("p");
        p.textContent = hl;
        hiBody.appendChild(p);
      } else {
        hiBody.textContent = "暂无 NOAA 原文要点摘要。";
      }
    }
  }

  /* ------------------------------------------------------------------------
     Floating Bottom-Center 1-14 Day Timeline Dock
     ------------------------------------------------------------------------ */

  function renderTimelineDock(timeline) {
    const track = document.getElementById("timeline-track");
    const detailEl = document.getElementById("timeline-active-detail");
    if (!track) return;

    const phases = Array.isArray(timeline) ? timeline : [];
    track.innerHTML = "";
    if (phases.length === 0) {
      track.innerHTML = '<div class="timeline-loading">暂无 1–14 天窗口数据</div>';
      if (detailEl) detailEl.textContent = "等待数据同步…";
      return;
    }

    // Default active phase: highest max_risk (or day_2_5 golden window)
    let defaultPhase = phases.reduce((best, cur) =>
      safeNumber(cur.max_risk, 0) > safeNumber(best.max_risk, -1) ? cur : best
    );
    if (safeNumber(defaultPhase.max_risk, 0) === 0) {
      defaultPhase = phases.find((p) => p.id === "day_2_5") || phases[0];
    }
    state.activeTimelineId = defaultPhase.id;

    const updateActiveDetail = (phase) => {
      state.activeTimelineId = phase.id;
      track.querySelectorAll(".timeline-stage-btn").forEach((btn) => {
        const active = btn.dataset.phaseId === phase.id;
        btn.classList.toggle("is-selected", active);
        btn.setAttribute("aria-selected", active ? "true" : "false");
      });
      if (detailEl) {
        const title = phase.title || phase.id;
        const text = phase.summary || phase.subtitle || "该窗口期暂无显著洪涝预警。";
        detailEl.textContent = `${title}：${text}`;
        detailEl.title = `${title} — ${phase.subtitle ? `${phase.subtitle} | ` : ""}${text}`;
      }
    };

    phases.forEach((phase) => {
      const meta = levelInfo(phase.level);
      const short = TIMELINE_SHORT_TITLES[phase.id] || {
        range: (phase.title || phase.id || "阶段").split("·")[0].trim(),
        tag: (phase.title || "").split("·")[1]?.trim() || "窗口期",
      };
      const score = safeNumber(phase.max_risk, 0);

      const btn = document.createElement("button");
      btn.type = "button";
      btn.role = "tab";
      btn.className = "timeline-stage-btn";
      btn.dataset.phaseId = phase.id;

      btn.innerHTML = `
        <span class="stage-node ${meta.cls}" aria-hidden="true"></span>
        <span class="stage-score ${meta.cls}">${score}分</span>
        <span class="stage-label">${escapeHtml(short.range)}</span>
        <span class="stage-sub">${escapeHtml(short.tag)}</span>
      `;

      btn.addEventListener("click", () => updateActiveDetail(phase));
      btn.addEventListener("mouseenter", () => updateActiveDetail(phase));
      btn.addEventListener("focus", () => updateActiveDetail(phase));
      track.appendChild(btn);
    });

    updateActiveDetail(defaultPhase);
  }

  /* ------------------------------------------------------------------------
     Floating Bottom-Right Top Risk Metros Card
     ------------------------------------------------------------------------ */

  function renderHeroTopMetros(metros) {
    const list = document.getElementById("hero-top-metros-list");
    if (!list) return;

    const sorted = [...(Array.isArray(metros) ? metros : [])].sort(
      (a, b) => safeNumber(b.score) - safeNumber(a.score) || safeNumber(b.pop_millions) - safeNumber(a.pop_millions)
    );

    const top = sorted.slice(0, 4);
    list.innerHTML = "";
    if (top.length === 0) {
      list.innerHTML = '<li class="hero-metro-empty">暂无风险都市圈数据</li>';
      return;
    }

    top.forEach((metro) => {
      const li = document.createElement("li");
      const meta = levelInfo(metro.level);
      const score = safeNumber(metro.score, 0);
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "hero-metro-btn";

      btn.innerHTML = `
        <span class="hero-metro-left">
          <span class="dot" style="background:${meta.color}" aria-hidden="true"></span>
          <span class="hero-metro-name">${escapeHtml(shortCityName(metro))}, ${escapeHtml(metro.state || "")}</span>
        </span>
        <span class="hero-metro-score ${meta.cls}">${score}分</span>
      `;

      btn.addEventListener("click", () => focusMetroOnMap(metro.id, false));
      li.appendChild(btn);
      list.appendChild(li);
    });
  }

  /* ------------------------------------------------------------------------
     Hero Mini Sparkline + Full 30-Day Trend SVG Chart
     ------------------------------------------------------------------------ */

  function buildSmoothPath(points) {
    if (points.length === 0) return "";
    if (points.length === 1) return `M${points[0].x.toFixed(1)},${points[0].y.toFixed(1)}`;
    let d = `M${points[0].x.toFixed(1)},${points[0].y.toFixed(1)}`;
    for (let i = 0; i < points.length - 1; i++) {
      const p0 = points[i];
      const p1 = points[i + 1];
      const cx = ((p0.x + p1.x) / 2).toFixed(1);
      d += ` C${cx},${p0.y.toFixed(1)} ${cx},${p1.y.toFixed(1)} ${p1.x.toFixed(1)},${p1.y.toFixed(1)}`;
    }
    return d;
  }

  function renderHeroSparkline(historyData) {
    const wrap = document.getElementById("hero-sparkline-wrap");
    if (!wrap) return;

    const entries = Array.isArray(historyData?.entries) ? historyData.entries.slice(-30) : [];
    wrap.innerHTML = "";

    if (entries.length === 0) {
      wrap.innerHTML = '<div class="sparkline-placeholder">首次运行后自动累计 30 天趋势</div>';
      return;
    }

    const W = 270;
    const H = 58;
    const padX = 6;
    const padT = 8;
    const padB = 16;
    const plotW = W - padX * 2;
    const plotH = H - padT - padB;

    const yFor = (v) => padT + plotH - (Math.max(0, Math.min(100, v)) / 100) * plotH;
    const pts =
      entries.length === 1
        ? [
            { x: padX, y: yFor(safeNumber(entries[0].ad_index, 0)), date: entries[0].date_bjt || "" },
            { x: W - padX, y: yFor(safeNumber(entries[0].ad_index, 0)), date: entries[0].date_bjt || "" },
          ]
        : entries.map((e, i) => ({
            x: padX + (i / (entries.length - 1)) * plotW,
            y: yFor(safeNumber(e.ad_index, 0)),
            date: e.date_bjt || e.timestamp_utc || "",
          }));

    const lineD = buildSmoothPath(pts);
    const areaD = `${lineD} L${pts[pts.length - 1].x.toFixed(1)},${(padT + plotH).toFixed(1)} L${pts[0].x.toFixed(
      1
    )},${(padT + plotH).toFixed(1)} Z`;

    const lastPt = pts[pts.length - 1];
    const firstLabel = String(entries[0].date_bjt || "").slice(5, 10) || "起";
    const lastLabel = String(entries[entries.length - 1].date_bjt || "").slice(5, 10) || "今";

    wrap.innerHTML = `
      <svg class="sparkline-svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="近30天广告热度迷你趋势">
        <defs>
          <linearGradient id="miniSparkGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="var(--brand)" stop-opacity="0.22"></stop>
            <stop offset="100%" stop-color="var(--brand)" stop-opacity="0.01"></stop>
          </linearGradient>
        </defs>
        <line x1="${padX}" x2="${W - padX}" y1="${(padT + plotH).toFixed(1)}" y2="${(padT + plotH).toFixed(1)}" stroke="var(--border-subtle)" stroke-width="1"></line>
        <path d="${areaD}" fill="url(#miniSparkGrad)"></path>
        <path d="${lineD}" fill="none" stroke="var(--brand)" stroke-width="2" stroke-linecap="round"></path>
        <circle cx="${lastPt.x.toFixed(1)}" cy="${lastPt.y.toFixed(1)}" r="3.5" fill="var(--brand)" stroke="var(--bg-surface)" stroke-width="1.5"></circle>
        <text x="${padX}" y="${H - 2}" font-size="9.5" fill="var(--text-muted)">${escapeHtml(firstLabel)}</text>
        <text x="${W - padX}" y="${H - 2}" text-anchor="end" font-size="9.5" fill="var(--text-muted)">${escapeHtml(lastLabel)}</text>
      </svg>
    `;
  }

  function renderTrendChart(historyData) {
    const wrap = document.getElementById("trend-chart-wrap");
    const badge = document.getElementById("history-points-badge");
    if (!wrap) return;

    const entries = Array.isArray(historyData?.entries) ? historyData.entries.slice(-30) : [];
    if (badge) badge.textContent = `${entries.length} 条记录`;

    wrap.innerHTML = "";
    if (entries.length === 0) {
      wrap.innerHTML = '<div class="empty-placeholder">暂无历史指数记录，首次运行后将自动累计近 30 天趋势。</div>';
      return;
    }

    const W = 640;
    const H = 228;
    const padL = 36;
    const padR = 18;
    const padT = 18;
    const padB = 34;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;

    const yFor = (val) => padT + plotH - (Math.max(0, Math.min(100, val)) / 100) * plotH;
    const xFor = (idx) => (entries.length === 1 ? padL + plotW / 2 : padL + (idx / (entries.length - 1)) * plotW);

    const points = entries.map((e, i) => ({
      x: xFor(i),
      y: yFor(safeNumber(e.ad_index, 0)),
      val: safeNumber(e.ad_index, 0),
      date: e.date_bjt || e.timestamp_utc || `#${i + 1}`,
      level: e.level || "GREEN",
      metros: safeNumber(e.affected_metros, 0),
    }));

    const linePath = buildSmoothPath(points);
    const areaPath =
      points.length > 1
        ? `${linePath} L${points[points.length - 1].x.toFixed(1)},${(padT + plotH).toFixed(1)} L${points[0].x.toFixed(
            1
          )},${(padT + plotH).toFixed(1)} Z`
        : "";

    const svgNs = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(svgNs, "svg");
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    svg.setAttribute("class", "trend-svg");
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", "近30天美国防汛广告热度指数折线图");

    const defs = document.createElementNS(svgNs, "defs");
    defs.innerHTML = `
      <linearGradient id="trendBlueGrad" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="var(--brand)" stop-opacity="0.22"></stop>
        <stop offset="100%" stop-color="var(--brand)" stop-opacity="0.01"></stop>
      </linearGradient>
    `;
    svg.appendChild(defs);

    [0, 30, 60, 100].forEach((tick) => {
      const y = yFor(tick);
      const line = document.createElementNS(svgNs, "line");
      line.setAttribute("x1", String(padL));
      line.setAttribute("x2", String(W - padR));
      line.setAttribute("y1", y.toFixed(1));
      line.setAttribute("y2", y.toFixed(1));
      line.setAttribute(
        "class",
        tick === 60 ? "trend-threshold-red" : tick === 30 ? "trend-threshold-yellow" : "trend-grid-line"
      );
      svg.appendChild(line);

      const txt = document.createElementNS(svgNs, "text");
      txt.setAttribute("x", String(padL - 7));
      txt.setAttribute("y", (y + 4).toFixed(1));
      txt.setAttribute("text-anchor", "end");
      txt.setAttribute("class", "trend-axis-text");
      txt.textContent = String(tick);
      svg.appendChild(txt);
    });

    if (areaPath) {
      const area = document.createElementNS(svgNs, "path");
      area.setAttribute("d", areaPath);
      area.setAttribute("class", "trend-area");
      svg.appendChild(area);
    }

    if (points.length > 1) {
      const path = document.createElementNS(svgNs, "path");
      path.setAttribute("d", linePath);
      path.setAttribute("class", "trend-line");
      svg.appendChild(path);
    }

    points.forEach((p, idx) => {
      const meta = levelInfo(p.level);
      const circle = document.createElementNS(svgNs, "circle");
      circle.setAttribute("cx", p.x.toFixed(1));
      circle.setAttribute("cy", p.y.toFixed(1));
      circle.setAttribute("r", points.length > 20 ? "3.4" : "4.8");
      circle.setAttribute("fill", meta.color);
      circle.setAttribute("stroke", "var(--bg-surface)");
      circle.setAttribute("stroke-width", "1.8");

      const title = document.createElementNS(svgNs, "title");
      title.textContent = `${p.date} · 指数: ${p.val} (${p.level}) · 预警都市圈: ${p.metros}`;
      circle.appendChild(title);
      svg.appendChild(circle);

      if (idx === 0 || idx === points.length - 1 || (points.length >= 6 && idx === Math.floor(points.length / 2))) {
        const label = document.createElementNS(svgNs, "text");
        label.setAttribute("x", p.x.toFixed(1));
        label.setAttribute("y", String(H - 9));
        label.setAttribute(
          "text-anchor",
          points.length === 1 ? "middle" : idx === 0 ? "start" : idx === points.length - 1 ? "end" : "middle"
        );
        label.setAttribute("class", "trend-axis-text");
        label.textContent = String(p.date).slice(0, 10);
        svg.appendChild(label);
      }
    });

    wrap.appendChild(svg);
  }

  /* ------------------------------------------------------------------------
     Interactive Leaflet Map (Esri Light/Dark Gray Canvas + NOAA Overlays)
     ------------------------------------------------------------------------ */

  function initMap() {
    const container = document.getElementById("map-container");
    const fallbackEl = document.getElementById("map-fallback");
    if (!container) return;

    if (typeof window.L === "undefined") {
      if (fallbackEl) fallbackEl.hidden = false;
      return;
    }

    const map = L.map(container, {
      center: US_DEFAULT_CENTER,
      zoom: US_DEFAULT_ZOOM,
      minZoom: 3,
      maxZoom: 11,
      zoomControl: false,
      scrollWheelZoom: false,
    });

    // Dedicated pane for Esri reference labels ABOVE soft translucent NOAA polygons (400)
    // and BELOW interactive metro markers (600)
    const refPane = map.createPane("referencePane");
    refPane.style.zIndex = "450";
    refPane.style.pointerEvents = "none";

    state.map = map;
    updateMapTiles();

    Object.keys(LAYER_STYLES).forEach((key) => {
      state.layerGroups[key] = L.layerGroup().addTo(map);
    });
    state.metroLayerGroup = L.layerGroup().addTo(map);

    // Custom frosted zoom / reset buttons
    document.querySelectorAll("[data-map-action]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const act = btn.dataset.mapAction;
        if (act === "zoom-in") map.zoomIn();
        else if (act === "zoom-out") map.zoomOut();
        else if (act === "reset") map.flyTo(US_DEFAULT_CENTER, US_DEFAULT_ZOOM, { duration: 0.7 });
      });
    });

    // iOS Layer Switches
    document.querySelectorAll('#layer-toggle-list input[type="checkbox"]').forEach((checkbox) => {
      checkbox.addEventListener("change", () => {
        const key = checkbox.dataset.layerKey;
        const grp = state.layerGroups[key];
        if (!grp || !state.map) return;
        if (checkbox.checked) {
          grp.addTo(state.map);
        } else {
          state.map.removeLayer(grp);
        }
      });
    });
  }

  function updateMapTiles() {
    if (!state.map || typeof window.L === "undefined") return;
    const theme = getEffectiveTheme();
    const urls = theme === "dark" ? BASEMAPS.dark : BASEMAPS.light;

    if (state.baseTileLayer) state.map.removeLayer(state.baseTileLayer);
    if (state.refTileLayer) state.map.removeLayer(state.refTileLayer);

    state.baseTileLayer = L.tileLayer(urls.base, {
      attribution: "Tiles &copy; Esri &mdash; Esri, HERE, Garmin, NOAA",
      maxZoom: 16,
    }).addTo(state.map);

    state.refTileLayer = L.tileLayer(urls.ref, {
      pane: "referencePane",
      maxZoom: 16,
      opacity: 0.92,
    }).addTo(state.map);
  }

  function renderGeoJsonLayers(geojson) {
    if (!state.map || typeof window.L === "undefined" || !geojson) return;
    Object.values(state.layerGroups).forEach((grp) => grp.clearLayers());

    const features = Array.isArray(geojson.features) ? geojson.features : [];
    features.forEach((feature) => {
      const props = feature.properties || {};
      const key = props.layer_key;
      const targetGroup = state.layerGroups[key];
      if (!targetGroup) return;

      const styleCfg = LAYER_STYLES[key] || LAYER_STYLES.wpc_ero;
      const geoLayer = L.geoJSON(feature, {
        style: () => ({
          color: styleCfg.color,
          fillColor: styleCfg.fillColor,
          fillOpacity: styleCfg.fillOpacity,
          weight: styleCfg.weight,
          opacity: 0.65,
        }),
        pointToLayer: (_ptFeature, latlng) =>
          L.circleMarker(latlng, {
            radius: 6,
            color: "#ffffff",
            fillColor: styleCfg.fillColor,
            fillOpacity: 0.85,
            weight: 1.5,
          }),
      });

      const title = props.title || props.label || props.event || props.storm_name || styleCfg.label;
      const sev = props.severity || props.risk || props.category || (props.qpf_inches ? `累计降雨 ${props.qpf_inches}"` : "");
      const win = props.window || props.valid_time || (props.day ? `Day ${props.day}` : "");
      const desc = props.description || props.headline || props.area_desc || "";

      const html = `
        <div class="map-popup">
          <div class="map-popup-head">
            <h4>${escapeHtml(title)}</h4>
          </div>
          <div class="map-popup-sub">${escapeHtml(styleCfg.label)}</div>
          <div class="map-popup-metrics">
            ${sev ? `<span><strong>级别:</strong> ${escapeHtml(sev)}</span>` : ""}
            ${win ? `<span><strong>窗口:</strong> ${escapeHtml(win)}</span>` : ""}
          </div>
          ${desc ? `<div>${escapeHtml(desc)}</div>` : ""}
        </div>
      `;
      geoLayer.bindPopup(html);
      geoLayer.addTo(targetGroup);
    });
  }

  function buildMetroPopupHtml(metro) {
    const meta = levelInfo(metro.level);
    const score = safeNumber(metro.score, 0);
    const pop = safeNumber(metro.pop_millions, 0);
    const qpf = safeNumber(metro.max_qpf_7d_in, 0);
    const signals = Array.isArray(metro.signals) ? metro.signals : [];

    const hasGolden = signals.some((s) => s.in_golden_window);
    const deliveryNote = metro.tail_warning
      ? "临灾尾声警告：以超短临预警为主，快递恐难在灾前送达，慎防空烧 CPC。"
      : hasGolden
      ? "命中黄金配送窗（Day 2–5）：消费者可赶在灾害前收货，适合精准放量。"
      : score > 0
      ? "处于中期/远期监测窗：建议核查 FBA / WFS 可售库存，提前备词。"
      : "暂无显著洪涝预警信号，维持常规广告节奏。";

    const signalsHtml =
      signals.length > 0
        ? `<ul>${signals
            .map((s) => {
              if (s.label) {
                return `<li>${escapeHtml(s.label)}${s.points != null ? ` (+${escapeHtml(s.points)}分)` : ""}</li>`;
              }
              return `<li><strong>${escapeHtml(s.source || "NOAA")}</strong> (${escapeHtml(
                s.window || "--"
              )}): ${escapeHtml(s.detail || s.severity || "")}</li>`;
            })
            .join("")}</ul>`
        : "";

    return `
      <div class="map-popup">
        <div class="map-popup-head">
          <h4>${escapeHtml(metro.name_zh || metro.id)}</h4>
          <span class="level-pill ${meta.cls}">${score}分</span>
        </div>
        <div class="map-popup-sub">${escapeHtml(metro.name_en || "")} · ${escapeHtml(
      REGION_SHORT_LABELS[metro.region] || metro.region_zh || ""
    )}</div>
        <div class="map-popup-metrics">
          <span><strong>人口:</strong> ${pop.toFixed(2)}M</span>
          <span><strong>7天雨量:</strong> ${qpf.toFixed(2)}&quot;</span>
        </div>
        <div class="map-popup-note">${escapeHtml(deliveryNote)}</div>
        ${signalsHtml}
      </div>
    `;
  }

  function renderMetroMarkers(metros) {
    if (!state.map || !state.metroLayerGroup || typeof window.L === "undefined") return;
    state.metroLayerGroup.clearLayers();
    state.metroMarkersById.clear();
    state.metrosById.clear();

    const list = Array.isArray(metros) ? metros : [];
    list.forEach((m) => {
      if (m.id) state.metrosById.set(m.id, m);
    });

    // Identify elevated metros (score >= 30) and top 5 for crisp micro-labels
    const elevatedSorted = list
      .filter((m) => safeNumber(m.score, 0) >= 30)
      .sort((a, b) => safeNumber(b.score) - safeNumber(a.score) || safeNumber(b.pop_millions) - safeNumber(a.pop_millions));

    const labeledMetros = elevatedSorted.slice(0, 5);
    const labeledIds = new Set(labeledMetros.map((m) => m.id));

    // Render low-risk cities first (subtle slate dots) so elevated radar pins sit cleanly on top
    const ordered = [...list].sort((a, b) => safeNumber(a.score) - safeNumber(b.score));

    ordered.forEach((metro) => {
      const lat = Number(metro.lat);
      const lon = Number(metro.lon);
      if (!Number.isFinite(lat) || !Number.isFinite(lon)) return;

      const score = safeNumber(metro.score, 0);
      const meta = levelInfo(metro.level);
      let marker;

      if (score >= 30) {
        // Elevated metro: Concentric radar pulse rings + crisp micro-label
        const showLabel = labeledIds.has(metro.id);
        let alignLeft = false;
        if (showLabel) {
          // If another labeled metro sits nearby to the east, place this label to the left (e.g., Tampa vs Orlando)
          alignLeft = labeledMetros.some(
            (other) =>
              other.id !== metro.id &&
              Math.abs(Number(other.lat) - lat) < 2.2 &&
              Number(other.lon) > lon &&
              Number(other.lon) - lon < 3.0
          );
        }

        const labelHtml = showLabel
          ? `<span class="radar-micro-label ${alignLeft ? "align-left" : ""}">${escapeHtml(
              shortCityName(metro)
            )}</span>`
          : "";

        const icon = L.divIcon({
          className: "radar-metro-divicon",
          iconSize: [64, 64],
          iconAnchor: [32, 32],
          popupAnchor: [0, -14],
          html: `
            <div class="radar-pin ${meta.cls}">
              <span class="radar-ring radar-ring-3"></span>
              <span class="radar-ring radar-ring-2"></span>
              <span class="radar-ring radar-ring-1"></span>
              <span class="radar-core"></span>
              ${labelHtml}
            </div>
          `,
        });

        marker = L.marker([lat, lon], {
          icon,
          zIndexOffset: score >= 60 ? 500 : 300,
        });
      } else {
        // Low-risk safe metro: tiny subtle muted slate dot so safe cities never clutter the map
        marker = L.circleMarker([lat, lon], {
          radius: 3.5,
          color: "#ffffff",
          weight: 1,
          opacity: 0.75,
          fillColor: "#64748b",
          fillOpacity: 0.45,
        });
      }

      marker.bindPopup(buildMetroPopupHtml(metro), { maxWidth: 300 });
      marker.addTo(state.metroLayerGroup);
      if (metro.id) {
        state.metroMarkersById.set(metro.id, marker);
      }
    });
  }

  function focusMetroOnMap(metroId, scrollToHero = true) {
    const marker = state.metroMarkersById.get(metroId);
    if (!marker || !state.map) return;

    if (scrollToHero) {
      const hero = document.getElementById("hero-map-section");
      if (hero) {
        hero.scrollIntoView({ behavior: "smooth", block: "start" });
      }
    }

    const latlng = marker.getLatLng();
    state.map.flyTo(latlng, 7, { duration: 0.85 });
    state.map.once("moveend", () => {
      marker.openPopup();
    });
    // Also open immediately if already close
    window.setTimeout(() => {
      if (!marker.isPopupOpen()) marker.openPopup();
    }, 920);
  }

  /* ------------------------------------------------------------------------
     Top Nav Instant Metro Search Autocomplete
     ------------------------------------------------------------------------ */

  function setupNavSearch() {
    const input = document.getElementById("nav-search-input");
    const dropdown = document.getElementById("nav-search-dropdown");
    if (!input || !dropdown) return;

    const closeDropdown = () => {
      dropdown.hidden = true;
      input.setAttribute("aria-expanded", "false");
      state.searchActiveIdx = -1;
    };

    const selectMetro = (metro) => {
      if (!metro) return;
      input.value = `${shortCityName(metro)}, ${metro.state || ""}`;
      closeDropdown();
      focusMetroOnMap(metro.id, true);
    };

    const renderDropdown = () => {
      const q = input.value.trim().toLowerCase();
      const all = Array.isArray(state.latest?.metros) ? state.latest.metros : [];
      if (!q) {
        // Show top 6 highest-risk metros on focus
        state.searchResults = [...all]
          .sort((a, b) => safeNumber(b.score) - safeNumber(a.score) || safeNumber(b.pop_millions) - safeNumber(a.pop_millions))
          .slice(0, 6);
      } else {
        state.searchResults = all
          .filter((m) => {
            const sigs = (m.signals || []).map((s) => s.label || s.detail || "").join(" ");
            const hay = `${m.name_zh || ""} ${m.name_en || ""} ${m.state || ""} ${m.region_zh || ""} ${sigs}`.toLowerCase();
            return hay.includes(q);
          })
          .sort((a, b) => safeNumber(b.score) - safeNumber(a.score))
          .slice(0, 8);
      }

      dropdown.innerHTML = "";
      state.searchActiveIdx = -1;

      if (state.searchResults.length === 0) {
        dropdown.innerHTML = '<div class="search-empty">未找到匹配的美国都市圈或预警信号</div>';
      } else {
        state.searchResults.forEach((m, idx) => {
          const meta = levelInfo(m.level);
          const btn = document.createElement("button");
          btn.type = "button";
          btn.role = "option";
          btn.className = "search-option";
          btn.dataset.idx = String(idx);
          btn.innerHTML = `
            <span class="search-option-main">
              <span class="search-option-title">${escapeHtml(m.name_zh || m.id)} (${escapeHtml(m.state || "")})</span>
              <span class="search-option-sub">${escapeHtml(m.name_en || "")} · 人口 ${safeNumber(
            m.pop_millions
          ).toFixed(1)}M</span>
            </span>
            <span class="level-pill ${meta.cls}">${safeNumber(m.score)}分</span>
          `;
          btn.addEventListener("mousedown", (e) => {
            e.preventDefault();
            selectMetro(m);
          });
          dropdown.appendChild(btn);
        });
      }

      dropdown.hidden = false;
      input.setAttribute("aria-expanded", "true");
    };

    input.addEventListener("focus", renderDropdown);
    input.addEventListener("input", renderDropdown);

    input.addEventListener("keydown", (e) => {
      const options = dropdown.querySelectorAll(".search-option");
      if (e.key === "Escape") {
        closeDropdown();
        return;
      }
      if (e.key === "ArrowDown") {
        e.preventDefault();
        if (dropdown.hidden) renderDropdown();
        state.searchActiveIdx = Math.min(options.length - 1, state.searchActiveIdx + 1);
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        state.searchActiveIdx = Math.max(0, state.searchActiveIdx - 1);
      } else if (e.key === "Enter") {
        e.preventDefault();
        const chosen = state.searchResults[state.searchActiveIdx >= 0 ? state.searchActiveIdx : 0];
        if (chosen) selectMetro(chosen);
        return;
      } else {
        return;
      }

      options.forEach((opt, i) => {
        opt.classList.toggle("is-active", i === state.searchActiveIdx);
        if (i === state.searchActiveIdx) opt.scrollIntoView({ block: "nearest" });
      });
    });

    document.addEventListener("click", (e) => {
      if (!e.target.closest(".nav-search")) {
        closeDropdown();
      }
    });
  }

  /* ------------------------------------------------------------------------
     45 Metros Sortable & Responsive Table (Modern Web Guidance)
     ------------------------------------------------------------------------ */

  function compareMetros(a, b, key, dir) {
    const factor = dir === "ascending" ? 1 : -1;
    let diff = 0;
    if (key === "name") {
      diff = collator.compare(a.name_zh || a.id || "", b.name_zh || b.id || "");
    } else if (key === "state") {
      diff = collator.compare(a.state || "", b.state || "");
    } else if (key === "region") {
      diff = collator.compare(
        REGION_SHORT_LABELS[a.region] || a.region_zh || "",
        REGION_SHORT_LABELS[b.region] || b.region_zh || ""
      );
    } else if (key === "pop") {
      diff = safeNumber(a.pop_millions) - safeNumber(b.pop_millions);
    } else if (key === "qpf") {
      diff = safeNumber(a.max_qpf_7d_in) - safeNumber(b.max_qpf_7d_in);
    } else {
      diff = safeNumber(a.score) - safeNumber(b.score);
    }
    if (diff !== 0) return diff * factor;
    return safeNumber(b.pop_millions) - safeNumber(a.pop_millions);
  }

  function renderMetrosTable() {
    const tbody = document.getElementById("metros-tbody");
    const countBadge = document.getElementById("metros-count-badge");
    if (!tbody) return;

    const allMetros = Array.isArray(state.latest?.metros) ? state.latest.metros : [];
    const q = state.tableQuery.trim().toLowerCase();

    const filtered = allMetros.filter((m) => {
      if (state.regionFilter !== "all" && m.region !== state.regionFilter) return false;
      if (state.riskFilter === "alert" && safeNumber(m.score, 0) <= 0 && String(m.level).toUpperCase() === "GREEN") {
        return false;
      }
      if (q) {
        const sigs = (m.signals || []).map((s) => s.label || s.detail || "").join(" ");
        const hay = `${m.name_zh || ""} ${m.name_en || ""} ${m.state || ""} ${m.region_zh || ""} ${sigs}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    filtered.sort((a, b) => compareMetros(a, b, state.sortKey, state.sortDirection));

    if (countBadge) {
      countBadge.textContent = `显示 ${filtered.length} / ${allMetros.length} 个都市圈`;
    }

    tbody.innerHTML = "";
    if (filtered.length === 0) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 7;
      td.className = "table-empty-cell";
      td.textContent = allMetros.length === 0 ? "暂无都市圈数据。" : "当前筛选条件下没有匹配的都市圈。";
      tr.appendChild(td);
      tbody.appendChild(tr);
      return;
    }

    filtered.forEach((metro) => {
      const tr = document.createElement("tr");
      tr.dataset.metroId = metro.id || "";
      tr.tabIndex = 0;
      const meta = levelInfo(metro.level);
      const score = safeNumber(metro.score, 0);
      const pop = safeNumber(metro.pop_millions, 0);
      const qpf = safeNumber(metro.max_qpf_7d_in, 0);

      // Col 1: Sticky Row Header
      const th = document.createElement("th");
      th.scope = "row";
      th.dataset.value = metro.name_zh || metro.id || "";
      th.innerHTML = `
        <div class="metro-name-cell">
          <span>${escapeHtml(metro.name_zh || metro.id || "--")}</span>
          ${metro.name_en ? `<span class="metro-en-sub">${escapeHtml(metro.name_en)}</span>` : ""}
        </div>
      `;
      tr.appendChild(th);

      // Col 2: State
      const tdState = document.createElement("td");
      tdState.dataset.value = metro.state || "";
      tdState.textContent = metro.state || "--";
      tr.appendChild(tdState);

      // Col 3: Region
      const tdRegion = document.createElement("td");
      const regText = REGION_SHORT_LABELS[metro.region] || metro.region_zh || metro.region || "--";
      tdRegion.dataset.value = regText;
      tdRegion.textContent = regText;
      tr.appendChild(tdRegion);

      // Col 4: Population
      const tdPop = document.createElement("td");
      tdPop.className = "num-cell";
      tdPop.dataset.value = String(pop);
      tdPop.textContent = `${pop.toFixed(2)}M`;
      tr.appendChild(tdPop);

      // Col 5: Risk Score + horizontal bar + pill
      const tdScore = document.createElement("td");
      tdScore.className = "num-cell";
      tdScore.dataset.value = String(score);
      const barPct = Math.max(0, Math.min(100, score));
      tdScore.innerHTML = `
        <div class="score-cell-inner">
          <span class="level-pill score-pill ${meta.cls}">${score}</span>
          <span class="score-bar-track" aria-hidden="true">
            <span class="score-bar-fill ${meta.cls}" style="width:${barPct}%"></span>
          </span>
          ${metro.tail_warning ? '<span class="tail-tag">尾声</span>' : ""}
        </div>
      `;
      tr.appendChild(tdScore);

      // Col 6: 7-day QPF
      const tdQpf = document.createElement("td");
      tdQpf.className = "num-cell";
      tdQpf.dataset.value = String(qpf);
      tdQpf.textContent = `${qpf.toFixed(2)}"`;
      tr.appendChild(tdQpf);

      // Col 7: Core Signals
      const tdSignals = document.createElement("td");
      const signals = Array.isArray(metro.signals) ? metro.signals : [];
      if (signals.length === 0) {
        tdSignals.innerHTML = '<span class="signal-none">常规 · 无预警</span>';
      } else {
        const ul = document.createElement("ul");
        ul.className = "signals-cell-list";
        signals.forEach((s) => {
          const li = document.createElement("li");
          li.className = "signal-tag";
          if (s.label) {
            li.textContent = `${s.label}${s.points != null ? ` (+${s.points})` : ""}`;
          } else {
            li.textContent = `${s.source || "NOAA"}: ${s.detail || s.severity || "--"}`;
          }
          ul.appendChild(li);
        });
        tdSignals.appendChild(ul);
      }
      tr.appendChild(tdSignals);

      // Click or Enter row -> fly smoothly to metro on map
      tr.addEventListener("click", () => focusMetroOnMap(metro.id, true));
      tr.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          focusMetroOnMap(metro.id, true);
        }
      });

      tbody.appendChild(tr);
    });
  }

  function setupSortableTable() {
    const table = document.getElementById("metros-table");
    const tbody = document.getElementById("metros-tbody");
    const statusEl = document.getElementById("table-sort-status");
    if (!table || !tbody) return;

    const sortByButton = (button) => {
      const th = button.closest("th");
      if (!th) return;
      const key = th.dataset.sortKey || "score";
      const type = th.dataset.type || "text";
      const current = th.getAttribute("aria-sort");
      const nextDir = current === "ascending" ? "descending" : current === "descending" ? "ascending" : type === "number" ? "descending" : "ascending";

      for (const header of table.tHead.rows[0].cells) {
        header.removeAttribute("aria-sort");
      }
      th.setAttribute("aria-sort", nextDir);

      state.sortKey = key;
      state.sortDirection = nextDir;

      // Reorder existing <tr> nodes in-place without rebuilding DOM (sortable-table guide)
      const rows = [...tbody.rows].filter((r) => r.cells.length > 1);
      if (rows.length > 1) {
        const colIdx = th.cellIndex;
        const factor = nextDir === "ascending" ? 1 : -1;
        const valOf = (row) => row.cells[colIdx]?.dataset.value ?? row.cells[colIdx]?.textContent.trim() ?? "";

        rows.sort((a, b) => {
          const va = valOf(a);
          const vb = valOf(b);
          const diff = type === "number" ? Number(va) - Number(vb) : collator.compare(va, vb);
          return diff * factor;
        });

        const moveNode = typeof tbody.moveBefore === "function"
          ? (row) => tbody.moveBefore(row, null)
          : (row) => tbody.appendChild(row);
        rows.forEach(moveNode);
      }

      if (statusEl) {
        const dirZh = nextDir === "ascending" ? "升序" : "降序";
        statusEl.textContent = `已按 ${button.textContent.trim()} ${dirZh}排列，共 ${rows.length} 条记录`;
      }
    };

    // Invoker commands listener
    table.addEventListener("command", (event) => {
      if (event.command === "--sort" && event.source) {
        sortByButton(event.source);
      }
    });

    // Feature-detected click fallback (only when invoker commands are unsupported to prevent double-sorting)
    if (!("commandForElement" in HTMLButtonElement.prototype)) {
      table.tHead.querySelectorAll('button[command="--sort"]').forEach((button) => {
        button.addEventListener("click", () => sortByButton(button));
      });
    }
  }

  /* ------------------------------------------------------------------------
     Official Links
     ------------------------------------------------------------------------ */

  function renderOfficialLinks(links) {
    const list = document.getElementById("official-links-list");
    if (!list) return;
    const items = Array.isArray(links) && links.length > 0 ? links : DEFAULT_LINKS;
    list.innerHTML = "";

    items.forEach((item) => {
      if (!item || !item.url) return;
      const li = document.createElement("li");
      const a = document.createElement("a");
      a.href = item.url;
      a.target = "_blank";
      a.rel = "noopener noreferrer";

      const spanName = document.createElement("span");
      spanName.textContent = item.name || item.label || item.url;
      const spanArrow = document.createElement("span");
      spanArrow.setAttribute("aria-hidden", "true");
      spanArrow.textContent = "↗";

      a.appendChild(spanName);
      a.appendChild(spanArrow);
      li.appendChild(a);
      list.appendChild(li);
    });
  }

  /* ------------------------------------------------------------------------
     Bootstrap & Event Bindings
     ------------------------------------------------------------------------ */

  async function loadDashboardData() {
    const [latestRes, historyRes, geoRes] = await Promise.allSettled([
      fetchJsonSafe(DATA_PATHS.latest),
      fetchJsonSafe(DATA_PATHS.history),
      fetchJsonSafe(DATA_PATHS.layers),
    ]);

    if (latestRes.status === "fulfilled") {
      state.latest = latestRes.value;
      hideWaitingNotice();
      renderProfileAndMeta(state.latest);
      renderSourceHealth(state.latest.source_health);
      renderSignalSummary(state.latest);
      renderBrief(state.latest.brief);
      renderTimelineDock(state.latest.timeline);
      renderHeroTopMetros(state.latest.metros);
      renderMetroMarkers(state.latest.metros);
      renderMetrosTable();
      renderOfficialLinks(state.latest.official_links);
    } else {
      showWaitingNotice(latestRes.reason?.message || "数据尚未生成");
      renderSourceHealth([]);
      renderOfficialLinks(DEFAULT_LINKS);
      renderMetrosTable();
    }

    if (historyRes.status === "fulfilled") {
      state.history = historyRes.value;
      renderHeroSparkline(state.history);
      renderTrendChart(state.history);
    } else {
      renderHeroSparkline(null);
      renderTrendChart(null);
    }

    if (geoRes.status === "fulfilled") {
      state.geojson = geoRes.value;
      renderGeoJsonLayers(state.geojson);
    }
  }

  function bindEvents() {
    // 3-state theme switcher
    document.querySelectorAll('input[name="theme-mode"]').forEach((radio) => {
      radio.addEventListener("change", () => {
        if (radio.checked) applyThemeMode(radio.value, true);
      });
    });

    colorSchemeMedia.addEventListener("change", () => {
      syncThemeControls();
      if (getStoredTheme() === "system") {
        updateMapTiles();
      }
    });

    window.addEventListener("storage", (e) => {
      if (e.key === "color-scheme") {
        applyThemeMode(getStoredTheme(), false);
      }
    });

    // Top Nav signal pill scrolls to Brief
    const navSignalPill = document.getElementById("nav-signal-pill");
    if (navSignalPill) {
      navSignalPill.addEventListener("click", () => {
        document.getElementById("section-brief")?.scrollIntoView({ behavior: "smooth", block: "start" });
      });
    }

    // Left Summary Card Quick Action rows
    document.querySelectorAll("[data-scroll-target]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const sel = btn.dataset.scrollTarget;
        const target = sel ? document.querySelector(sel) : null;
        if (!target) return;
        if (btn.dataset.openDetails === "true" && target.tagName === "DETAILS") {
          target.open = true;
        }
        target.scrollIntoView({ behavior: "smooth", block: "start" });
      });
    });

    // Region filter pills
    document.querySelectorAll("#region-filter-pills .filter-pill").forEach((pill) => {
      pill.addEventListener("click", () => {
        state.regionFilter = pill.dataset.region || "all";
        document.querySelectorAll("#region-filter-pills .filter-pill").forEach((p) => {
          const active = p === pill;
          p.classList.toggle("is-active", active);
          p.setAttribute("aria-pressed", active ? "true" : "false");
        });
        renderMetrosTable();
      });
    });

    // Risk segmented toggle
    document.querySelectorAll("#risk-filter-group .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.riskFilter = btn.dataset.risk || "all";
        document.querySelectorAll("#risk-filter-group .seg-btn").forEach((b) => {
          const active = b === btn;
          b.classList.toggle("is-active", active);
          b.setAttribute("aria-pressed", active ? "true" : "false");
        });
        renderMetrosTable();
      });
    });

    // Table inline search
    const tableSearch = document.getElementById("table-search-input");
    if (tableSearch) {
      tableSearch.addEventListener("input", () => {
        state.tableQuery = tableSearch.value;
        renderMetrosTable();
      });
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    applyThemeMode(getStoredTheme(), false);
    updateClocks();
    window.setInterval(updateClocks, 1000);

    setupHealthDialog();
    setupNavSearch();
    setupSortableTable();
    bindEvents();
    initMap();
    loadDashboardData();
  });
})();
