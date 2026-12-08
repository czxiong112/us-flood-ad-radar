/* ==========================================================================
   US FLOOD & AD RADAR — V2.0 Light-Mode Mapbox Spatial Workbench Script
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

  const ALL_LAYER_KEYS = [
    "wpc_ero",
    "nhc_tropical",
    "nws_alerts",
    "wpc_qpf_7d",
    "cpc_3_7",
    "cpc_8_14",
    "river_flood",
  ];

  const DEFAULT_ACTIVE_LAYERS = ["wpc_ero", "nhc_tropical", "nws_alerts"];

  /* Time-driven map layer presets */
  const STAGE_LAYER_PRESETS = {
    day_1: ["nws_alerts", "wpc_ero"],
    day_2_5: ["wpc_ero", "nhc_tropical", "wpc_qpf_7d"],
    day_3_7: ["cpc_3_7", "river_flood", "nhc_tropical", "wpc_qpf_7d"],
    day_8_14: ["cpc_8_14"],
  };

  const STAGE_LABELS = {
    day_1: { short: "Day 1", full: "Day 1 临灾" },
    day_2_5: { short: "Day 2–5", full: "Day 2–5 黄金窗" },
    day_3_7: { short: "Day 3–7", full: "Day 3–7 中期" },
    day_8_14: { short: "Day 8–14", full: "Day 8–14 远期" },
  };

  /* Soft luminous Mapbox-style NOAA layer fills */
  const LAYER_STYLES = {
    wpc_ero: { color: "#d97706", fillColor: "#f59e0b", fillOpacity: 0.3, weight: 1.3, label: "WPC 1–5天强降雨" },
    cpc_3_7: { color: "#c2410c", fillColor: "#ea580c", fillOpacity: 0.28, weight: 1.2, label: "CPC 3–7天洪涝倾向" },
    wpc_qpf_7d: { color: "#60a5fa", fillColor: "#3b82f6", fillOpacity: 0.24, weight: 0.9, label: "7天累计雨量 ≥ 50mm (2\")" },
    nhc_tropical: { color: "#db2777", fillColor: "#ec4899", fillOpacity: 0.26, weight: 1.5, label: "NHC 飓风 / 生成区" },
    nws_alerts: { color: "#0284c7", fillColor: "#0ea5e9", fillOpacity: 0.24, weight: 1.2, label: "NWS 实时预警" },
    cpc_8_14: { color: "#ca8a04", fillColor: "#eab308", fillOpacity: 0.22, weight: 1.1, label: "CPC 8–14天远期雷达" },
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
    userLayerSelection: new Set(DEFAULT_ACTIVE_LAYERS),
    activeLayers: new Set(DEFAULT_ACTIVE_LAYERS),
    includeEroLv1: false,
    metroLayerGroup: null,
    metroMarkersById: new Map(),
    metrosById: new Map(),
    activeTimelineId: "all",
    showDiffBadges: true,
    activeDrawerMetroId: null,
    drawerClosing: false,
    regionFilter: "all",
    riskFilter: "all",
    tableQuery: "",
    sortKey: "score",
    sortDirection: "descending",
    searchActiveIdx: -1,
    searchResults: [],
  };

  const colorSchemeMedia = window.matchMedia("(prefers-color-scheme: dark)");
  const reducedMotionMedia = window.matchMedia("(prefers-reduced-motion: reduce)");
  const collator = new Intl.Collator("zh-CN", { numeric: true, sensitivity: "base" });

  /* ------------------------------------------------------------------------
     Helpers, Dual Units & NWS HazSimp Plain-Language Translator
     ------------------------------------------------------------------------ */

  function escapeHtml(value) {
    return String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  function levelFromScore(score) {
    const n = safeNumber(score, 0);
    if (n >= 60) return "RED";
    if (n >= 30) return "YELLOW";
    return "GREEN";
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

  function inchesToMm(inches) {
    return Math.round(safeNumber(inches, 0) * 25.4);
  }

  function formatDualRain(inches, decimals = 1) {
    const val = safeNumber(inches, 0);
    if (val <= 0) return '0mm (0")';
    const mm = Math.round(val * 25.4);
    const inStr = Number.isInteger(val) && decimals === 1 ? val.toFixed(1) : val.toFixed(decimals);
    return `${mm}mm (${inStr}")`;
  }

  function getAffectedMetroCount(data) {
    const sig = data?.signal || {};
    if (sig.affected_metro_count != null) return safeNumber(sig.affected_metro_count, 0);
    if (sig.affected_metros_count != null) return safeNumber(sig.affected_metros_count, 0);
    const metros = Array.isArray(data?.metros) ? data.metros : [];
    return metros.filter((m) => safeNumber(m.score, 0) > 0).length;
  }

  function extractEroDn(props) {
    const rawDn = props?.dn ?? props?.DN;
    if (rawDn != null && Number.isFinite(Number(rawDn))) {
      return Number(rawDn);
    }
    const text = String(props?.outlook || props?.label || "").toLowerCase();
    if (text.includes("high")) return 4;
    if (text.includes("moderate")) return 3;
    if (text.includes("slight")) return 2;
    return 1;
  }

  /**
   * NWS HazSimp Plain-Language + Dual-Unit Translator.
   * Uses backend-supplied plain_zh / action_hint when available,
   * and cleanly translates legacy/raw NOAA signals as fallback.
   */
  function translateSignalPlain(signal) {
    const s = signal || {};
    const rawLabel = String(s.label || s.detail || s.source || "NOAA 气象信号").trim();
    const low = rawLabel.toLowerCase();
    const src = String(s.source || "").toLowerCase();
    const points = s.points != null ? Math.round(safeNumber(s.points, 0)) : null;

    if (s.plain_zh && String(s.plain_zh).trim()) {
      return {
        plain_zh: String(s.plain_zh).trim(),
        action_hint: s.action_hint ? String(s.action_hint).trim() : inferActionHint(src, low, s),
        raw_label: rawLabel,
        points,
      };
    }

    // 1. WPC 7-Day QPF (Dual Unit mm + inches)
    if (src === "wpc_qpf_7d" || low.includes("累计雨量") || low.includes("qpf")) {
      const m = rawLabel.match(/(\d+(?:\.\d+)?)/);
      const inches = m ? Number(m[1]) : 2.0;
      const dual = formatDualRain(inches, 1);
      if (inches >= 5.0) {
        return {
          plain_zh: `未来 7 天累计降雨达 ${dual}（极端暴雨，严重内涝与道路积水高发）`,
          action_hint: "核心防汛刚需爆发：立即拉高沙袋/抽水泵/挡水板预算并锁死稳价上限",
          raw_label: rawLabel,
          points,
        };
      }
      if (inches >= 3.0) {
        return {
          plain_zh: `未来 7 天累计降雨约 ${dual}（持续强暴雨，低洼区与车库易倒灌积水）`,
          action_hint: "黄金预热期：核查区域库存深度，提升防汛词包预算 +30%–80%",
          raw_label: rawLabel,
          points,
        };
      }
      return {
        plain_zh: `未来 7 天累计降雨约 ${dual}（中到大雨持续叠加，局部易积水）`,
        action_hint: "启动备战词包，关注后续是否叠加 ERO 或 Flood Watch",
        raw_label: rawLabel,
        points,
      };
    }

    // 2. WPC ERO Day 1-5
    if (src === "wpc_ero" || low.includes("wpc ero")) {
      const dayMatch = rawLabel.match(/day\s*(\d)/i);
      const day = s.day != null ? Number(s.day) : dayMatch ? Number(dayMatch[1]) : 2;
      const dn = s.dn != null ? Number(s.dn) : extractEroDn({ label: rawLabel });
      const dnText = {
        4: "极高致洪暴雨风险 (Lv4 High · 极端罕见严重内涝)",
        3: "显著致洪暴雨风险 (Lv3 Moderate · 广泛积水与道路受阻)",
        2: "中等强降雨风险 (Lv2 Slight · 低洼区与排水薄弱点易积水)",
        1: "轻度边缘降雨风险 (Lv1 Marginal · 零星短时积水)",
      }[dn] || "强降雨风险";
      const hint =
        day <= 1
          ? "临灾期 (Day 1)：快递恐难在暴雨前送达，控制短临 CPC 防空烧"
          : "命中 Day 2–5 黄金配送窗：快递可赶在灾前送达，适合加速放量";
      return {
        plain_zh: `第 ${day} 天 ${dnText}`,
        action_hint: hint,
        raw_label: rawLabel,
        points,
      };
    }

    // 3. NWS Alerts (Watch vs Warning HazSimp distinction)
    if (src === "nws_alerts" || src === "nws_alert" || low.includes("watch") || low.includes("warning")) {
      const isWarning = low.includes("warning");
      const isWatch = low.includes("watch");
      const isHurricane = low.includes("hurricane") || low.includes("tropical storm");

      if (isHurricane && isWarning) {
        return {
          plain_zh: "NWS 飓风/热带风暴实时警报 (Warning · 36h内强风暴雨来袭)",
          action_hint: "临灾防空烧 + 履约护栏：暂停纯本地 FBM 承诺时效，防退单与 LSR 飙升",
          raw_label: rawLabel,
          points,
        };
      }
      if (isHurricane && isWatch) {
        return {
          plain_zh: "NWS 飓风/热带风暴关注 (Watch · 48h内具备成灾条件)",
          action_hint: "黄金预热加投：消费者囤货搜索暴涨，立刻加投应急电源/挡水板/沙袋",
          raw_label: rawLabel,
          points,
        };
      }
      if (isWarning) {
        return {
          plain_zh: "NWS 洪水/山洪实时警报 (Warning · 积水内涝正在发生或即将袭击)",
          action_hint: "临灾防空烧：快递大概率灾后才到，收紧受灾邮编出价防高退单",
          raw_label: rawLabel,
          points,
        };
      }
      if (isWatch) {
        return {
          plain_zh: "NWS 洪水/山洪关注 (Watch · 暴雨致洪条件已具备，随时可能升级)",
          action_hint: "黄金预热加投：提前抢占防汛搜索词，确保灾前完成派送转化",
          raw_label: rawLabel,
          points,
        };
      }
    }

    // 4. CPC 3-7 Day
    if (src === "cpc_3_7" || low.includes("cpc 3-7")) {
      if (low.includes("occurring") || low.includes("imminent")) {
        return {
          plain_zh: "3–7 天中期洪涝正在发生或迫在眉睫 (Flooding Occurring/Imminent)",
          action_hint: "高危战区：集中主力预算转化，同步核查该州 FBA/WFS 仓可售天数",
          raw_label: rawLabel,
          points,
        };
      }
      if (low.includes("likely")) {
        return {
          plain_zh: "未来 3–7 天大概率爆发洪涝灾害 (Flooding Likely)",
          action_hint: "黄金提前备货窗：立即上调核心词预算，精准承接灾前需求",
          raw_label: rawLabel,
          points,
        };
      }
      return {
        plain_zh: "未来 3–7 天持续强降雨倾向 (Heavy Precipitation)",
        action_hint: "预热加词：小幅提预算测试转化并备好防汛应急素材",
        raw_label: rawLabel,
        points,
      };
    }

    // 5. CPC 8-14 Day
    if (src === "cpc_8_14" || low.includes("cpc 8-14")) {
      return {
        plain_zh: "8–14 天远期强降水雷达信号（提前 1–2 周预警潜在湿润暴雨带）",
        action_hint: "远期备货期：暂不盲目飙高广告费，优先核对海外仓补货与调拨",
        raw_label: rawLabel,
        points,
      };
    }

    // 6. WPC River Flood
    if (src === "river_flood" || low.includes("河流洪水")) {
      if (low.includes("occurring")) {
        return {
          plain_zh: "流域河流水位已超警戒（河流洪水正在发生 · Occurring）",
          action_hint: "关注下游沿河社区长尾防洪需求，同时避开已封路断运区",
          raw_label: rawLabel,
          points,
        };
      }
      if (low.includes("likely")) {
        return {
          plain_zh: "未来 5 天流域大概率爆发河流洪水 (Likely)",
          action_hint: "黄金备货窗：重点主推家用抽水泵、吸水沙袋与防洪门闸",
          raw_label: rawLabel,
          points,
        };
      }
      return {
        plain_zh: "未来 5 天存在河流漫堤洪水潜势 (Possible)",
        action_hint: "保持监测并提前检查相关类目广告组就绪状态",
        raw_label: rawLabel,
        points,
      };
    }

    // 7. NHC Tropical Cone / Dev 7d
    if (src.startsWith("nhc") || low.includes("nhc") || low.includes("飓风") || low.includes("热带")) {
      if (low.includes("生成区") || src === "nhc_dev_7d") {
        return {
          plain_zh: `${rawLabel}（未来 7 天洋面热带扰动发展区，关注路径西移）`,
          action_hint: "提前检查东南/墨西哥湾仓区库存，准备 Geo 定向广告预案",
          raw_label: rawLabel,
          points,
        };
      }
      return {
        plain_zh: `${rawLabel}（注：路径锥仅含风眼67%概率，锥外数百公里仍可爆暴雨）`,
        action_hint: "最高级别黄金加投信号：立刻拉满预算并严格锁死售价防 Price Gouging",
        raw_label: rawLabel,
        points,
      };
    }

    return {
      plain_zh: rawLabel,
      action_hint: inferActionHint(src, low, s),
      raw_label: rawLabel,
      points,
    };
  }

  function inferActionHint(src, low, signal) {
    if (low.includes("warning")) return "临灾防空烧：快递恐难灾前送达，严控受灾区 CPC";
    if (low.includes("watch")) return "黄金预热加投：搜索起量快且快递可赶在灾前送达";
    if (signal?.in_golden_window) return "命中黄金配送窗，适合加速抢占防汛核心词";
    if (src === "cpc_8_14") return "远期雷达信号，优先盘点库存与备货计划";
    return "结合配送提前期动态调整预算与竞价";
  }

  /* ------------------------------------------------------------------------
     Metro Stage Scores (Reads V2 stage_scores with Graceful V1 Fallback)
     ------------------------------------------------------------------------ */

  function getMetroStageScores(metro) {
    if (!metro) {
      return { day_1: 0, day_2_5: 0, day_3_7: 0, day_8_14: 0 };
    }

    const ss = metro.stage_scores;
    if (ss && typeof ss === "object") {
      return {
        day_1: Math.min(100, Math.round(safeNumber(ss.day1 ?? ss.day_1, 0))),
        day_2_5: Math.min(100, Math.round(safeNumber(ss.day2_5 ?? ss.day_2_5, 0))),
        day_3_7: Math.min(100, Math.round(safeNumber(ss.day3_7 ?? ss.day_3_7, 0))),
        day_8_14: Math.min(100, Math.round(safeNumber(ss.day8_14 ?? ss.day_8_14, 0))),
      };
    }

    // Graceful V1 fallback: derive from signals + timeline top_metros
    const scores = { day_1: 0, day_2_5: 0, day_3_7: 0, day_8_14: 0 };
    const signals = Array.isArray(metro.signals) ? metro.signals : [];

    signals.forEach((s) => {
      const src = String(s.source || "").toLowerCase();
      const pts = safeNumber(s.points, 0);
      if (src === "wpc_ero") {
        const day = s.day != null ? Number(s.day) : Number((String(s.label || "").match(/day\s*(\d)/i) || [])[1] || 2);
        if (day <= 1) scores.day_1 = Math.max(scores.day_1, pts);
        else scores.day_2_5 = Math.max(scores.day_2_5, pts);
      } else if (src === "nws_alerts" || src === "nws_alert") {
        const lbl = String(s.label || "").toLowerCase();
        if (lbl.includes("watch")) scores.day_2_5 += pts;
        else scores.day_1 += pts;
      } else if (src === "nhc_cone") {
        scores.day_2_5 += pts;
      } else if (src === "wpc_qpf_7d") {
        scores.day_2_5 += pts;
      } else if (src === "cpc_3_7" || src === "river_flood" || src === "nhc_dev_7d") {
        scores.day_3_7 += pts;
      } else if (src === "cpc_8_14") {
        scores.day_8_14 += pts;
      }
    });

    // Cross-reference timeline.top_metros (which already has exact stage scores in V1 latest.json)
    const timeline = Array.isArray(state.latest?.timeline) ? state.latest.timeline : [];
    timeline.forEach((phase) => {
      if (!phase || !(phase.id in scores)) return;
      const hit = (phase.top_metros || []).find((tm) => tm.id === metro.id);
      if (hit && hit.score != null) {
        scores[phase.id] = Math.max(scores[phase.id], safeNumber(hit.score, 0));
      }
    });

    return {
      day_1: Math.min(100, Math.round(scores.day_1)),
      day_2_5: Math.min(100, Math.round(scores.day_2_5)),
      day_3_7: Math.min(100, Math.round(scores.day_3_7)),
      day_8_14: Math.min(100, Math.round(scores.day_8_14)),
    };
  }

  function getMetroEffectiveScore(metro, stageId = state.activeTimelineId) {
    if (!metro) return 0;
    if (!stageId || stageId === "all") {
      return Math.round(safeNumber(metro.score, 0));
    }
    const stages = getMetroStageScores(metro);
    return safeNumber(stages[stageId], 0);
  }

  function getPeakStageInfo(metro) {
    const stages = getMetroStageScores(metro);
    const order = ["day_2_5", "day_3_7", "day_1", "day_8_14"];
    let bestKey = null;
    let bestVal = 0;
    order.forEach((k) => {
      if (stages[k] > bestVal) {
        bestVal = stages[k];
        bestKey = k;
      }
    });
    if (!bestKey || bestVal <= 0) return null;
    return { key: bestKey, score: bestVal, label: STAGE_LABELS[bestKey].short };
  }

  function formatMetroDelta(metro) {
    if (!state.latest?.diff?.has_prev) return null;
    if (!metro || metro.score_delta == null) return null;
    const delta = Math.round(safeNumber(metro.score_delta, 0));
    const status = String(metro.diff_status || metro.status || "").toLowerCase();
    if (status === "new" || (delta > 0 && delta === Math.round(safeNumber(metro.score, 0)) && safeNumber(metro.score, 0) > 0 && status !== "up")) {
      return { text: `🆕新进 +${delta}`, cls: "is-new" };
    }
    if (delta > 0) return { text: `▲+${delta}`, cls: "is-up" };
    if (delta < 0) return { text: `▼${delta}`, cls: "is-down" };
    return null;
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
     Right 380px Slide-Over Metro Detail Drawer (Bottom Sheet on <= 768px)
     Modern Web Guidance: navigation-drawer (<dialog> top-layer + light dismiss)
     ------------------------------------------------------------------------ */

  function setupMetroDrawer() {
    const drawer = document.getElementById("metro-drawer");
    const closeBtn = document.getElementById("drawer-close-btn");
    const sheet = drawer?.querySelector(".metro-drawer-sheet");
    if (!drawer || !sheet) return;

    closeBtn?.addEventListener("click", closeMetroDrawer);

    // Light-dismiss on backdrop / outside-sheet click (no closedby="any" so slide-out animation plays)
    drawer.addEventListener("click", (event) => {
      if (!sheet.contains(event.target)) {
        closeMetroDrawer();
      }
    });

    // Escape key: intercept cancel so drawer animates smoothly out
    drawer.addEventListener("cancel", (event) => {
      if (event.cancelable) {
        event.preventDefault();
        closeMetroDrawer();
      }
    });

    drawer.addEventListener("close", () => {
      drawer.classList.remove("is-closing");
      state.drawerClosing = false;
      state.activeDrawerMetroId = null;
    });
  }

  function closeMetroDrawer() {
    const drawer = document.getElementById("metro-drawer");
    if (!drawer || !drawer.open || state.drawerClosing) return;

    if (reducedMotionMedia.matches || typeof drawer.close !== "function") {
      drawer.classList.remove("is-closing");
      if (typeof drawer.close === "function") drawer.close();
      else drawer.removeAttribute("open");
      state.activeDrawerMetroId = null;
      return;
    }

    state.drawerClosing = true;
    drawer.classList.add("is-closing");

    const sheet = drawer.querySelector(".metro-drawer-sheet");
    let finished = false;
    const finish = () => {
      if (finished) return;
      finished = true;
      drawer.classList.remove("is-closing");
      state.drawerClosing = false;
      if (drawer.open) drawer.close();
    };

    sheet?.addEventListener("transitionend", finish, { once: true });
    window.setTimeout(finish, 280);
  }

  function buildDrawerCommercialVerdict(metro, stages) {
    const score = Math.round(safeNumber(metro.score, 0));
    const signals = Array.isArray(metro.signals) ? metro.signals : [];
    const hasGolden = signals.some((s) => s.in_golden_window) || stages.day_2_5 >= 20 || stages.day_3_7 >= 30;

    if (metro.tail_warning) {
      return {
        cls: "level-yellow",
        headline: "临灾尾声警告 · 谨慎放量防空烧",
        desc: "该都市圈以 0–24h 实时警报为主，普通快递大概率无法在灾前送达。建议收紧纯临灾 CPC，重点保障高现货/本地自提转化并防止退单。",
      };
    }
    if (score >= 60) {
      return {
        cls: "level-red",
        headline: hasGolden ? "红灯强攻 · 黄金窗口立即放大预算 (+50%–150%)" : "红灯高危 · 聚焦应急刚需与履约核查",
        desc: hasGolden
          ? "高风险且命中灾前配送黄金窗，防汛刚需搜索正处爆发拐点。立即加投沙袋/抽水泵/挡水板核心词，并同步锁死 Repricer 售价上限。"
          : "风险指数极高，请立刻核查区域 FBA/WFS 库存深度与尾程配送时效，按实际可送达周期分批提预算。",
      };
    }
    if (score >= 30) {
      return {
        cls: "level-yellow",
        headline: "黄灯备战 · 小幅加词预热 (+15%–30%)",
        desc: "已触发中期暴雨/洪涝信号，建议提前开启防汛应急词包，检查该州仓网可售天数，随时准备升级红灯放量。",
      };
    }
    if (score > 0) {
      return {
        cls: "level-green",
        headline: "早期关注 · 维持常态预算并跟踪 8–14 天动向",
        desc: "仅命中低级别或远期降水信号，无需盲目拉高出价，建议提前关注后续 NOAA 预报更新与补货排期。",
      };
    }
    return {
      cls: "level-green",
      headline: "绿灯常态 · 维持正常 ROAS 投放节奏",
      desc: "当前无活跃 NOAA 洪涝、强降雨或热带气旋威胁，保持常规投放即可。",
    };
  }

  function openMetroDrawer(metroId) {
    const metro = state.metrosById.get(metroId);
    const drawer = document.getElementById("metro-drawer");
    if (!metro || !drawer) return;

    state.activeDrawerMetroId = metroId;
    const score = Math.round(safeNumber(metro.score, 0));
    const meta = levelInfo(metro.level || levelFromScore(score));
    const pop = safeNumber(metro.pop_millions, 0);
    const qpf = safeNumber(metro.max_qpf_7d_in, 0);
    const stages = getMetroStageScores(metro);
    const peak = getPeakStageInfo(metro);

    // Header
    const titleEl = document.getElementById("drawer-metro-title");
    const stateEl = document.getElementById("drawer-state-badge");
    const subEl = document.getElementById("drawer-subtitle");
    if (titleEl) titleEl.textContent = metro.name_zh || metro.id;
    if (stateEl) stateEl.textContent = metro.state || "--";
    if (subEl) {
      const reg = REGION_SHORT_LABELS[metro.region] || metro.region_zh || "";
      subEl.textContent = `${metro.name_en || ""}${reg ? ` · ${reg}` : ""}`;
    }

    // Score Strip + Delta Badge
    const scorePill = document.getElementById("drawer-score-pill");
    if (scorePill) {
      scorePill.className = `level-pill ${meta.cls}`;
      scorePill.textContent = `${score}分 · ${meta.navShort}`;
    }

    const deltaEl = document.getElementById("drawer-delta-badge");
    const deltaInfo = formatMetroDelta(metro);
    if (deltaEl) {
      if (deltaInfo) {
        deltaEl.hidden = false;
        deltaEl.className = `delta-badge ${deltaInfo.cls}`;
        deltaEl.textContent = deltaInfo.text;
      } else {
        deltaEl.hidden = true;
      }
    }

    const popEl = document.getElementById("drawer-pop-val");
    const qpfEl = document.getElementById("drawer-qpf-val");
    if (popEl) popEl.textContent = `人口 ${pop.toFixed(1)}M`;
    if (qpfEl) qpfEl.textContent = `7天雨量 ${formatDualRain(qpf, 1)}`;

    // 3-Second Commercial Action Card
    const verdict = buildDrawerCommercialVerdict(metro, stages);
    const actionCard = document.getElementById("drawer-action-card");
    const actionHeadline = document.getElementById("drawer-action-headline");
    const actionDesc = document.getElementById("drawer-action-desc");
    if (actionCard) {
      actionCard.className = `drawer-action-card ${verdict.cls}`;
    }
    if (actionHeadline) actionHeadline.textContent = verdict.headline;
    if (actionDesc) actionDesc.textContent = verdict.desc;

    // 1-14 Day 4-Stage Score Bars
    const barsWrap = document.getElementById("drawer-stage-bars");
    if (barsWrap) {
      barsWrap.innerHTML = "";
      ["day_1", "day_2_5", "day_3_7", "day_8_14"].forEach((key) => {
        const val = safeNumber(stages[key], 0);
        const sMeta = levelInfo(levelFromScore(val));
        const isPeak = peak && peak.key === key && val > 0;
        const row = document.createElement("div");
        row.className = "stage-bar-row";
        row.innerHTML = `
          <span class="stage-bar-label">
            <span>${escapeHtml(STAGE_LABELS[key].short)}</span>
            ${isPeak ? '<span class="stage-peak-tag">峰值</span>' : ""}
          </span>
          <span class="stage-bar-track" aria-hidden="true">
            <span class="stage-bar-fill ${sMeta.cls}" style="width:${Math.max(val > 0 ? 6 : 0, Math.min(100, val))}%"></span>
          </span>
          <span class="stage-bar-val">${val}分</span>
        `;
        barsWrap.appendChild(row);
      });
    }

    // Plain-Language Triggered Signals
    const sigWrap = document.getElementById("drawer-signals-list");
    if (sigWrap) {
      sigWrap.innerHTML = "";
      const signals = Array.isArray(metro.signals) ? metro.signals : [];
      if (signals.length === 0) {
        sigWrap.innerHTML = '<div class="drawer-signals-empty">当前无活跃 NOAA 洪涝或飓风预警信号，维持常态 ROAS 投放。</div>';
      } else {
        signals.forEach((sig) => {
          const t = translateSignalPlain(sig);
          const card = document.createElement("div");
          card.className = "drawer-signal-card";
          card.innerHTML = `
            <div class="drawer-signal-top">
              <div class="drawer-signal-plain">${escapeHtml(t.plain_zh)}</div>
              ${t.points != null ? `<span class="drawer-signal-pts">+${t.points}分</span>` : ""}
            </div>
            ${t.action_hint ? `<div class="drawer-signal-hint">💡 ${escapeHtml(t.action_hint)}</div>` : ""}
            <div class="drawer-signal-meta">原始信号: ${escapeHtml(t.raw_label)}</div>
          `;
          sigWrap.appendChild(card);
        });
      }
    }

    // Cross-Platform 2-Row Action Tips
    const platWrap = document.getElementById("drawer-platform-tips");
    if (platWrap) {
      const stateCode = metro.state || "目标州";
      const enCity = metro.name_en || shortCityName(metro);
      platWrap.innerHTML = `
        <div class="drawer-plat-row">
          <strong>Amazon SP / Walmart SP（全站预算与库存）</strong>
          <span>SP 无法直接圈选 ${escapeHtml(stateCode)} 州：建议按黄金窗上调全站防汛词包预算 / Top-of-Search，并优先核查 ${escapeHtml(stateCode)} 周边 FBA / WFS 仓可售天数与闭仓通知。</span>
        </div>
        <div class="drawer-plat-row">
          <strong>Google / Meta / DSP（精准地域定向）</strong>
          <span>可直接定向 <code>${escapeHtml(enCity)}</code> / <code>${escapeHtml(stateCode)}</code> 投放防汛刚需素材；Smart Bidding 请直接调预算或放宽 tCPA 目标。</span>
        </div>
      `;
    }

    // Recommended Products
    const prodWrap = document.getElementById("drawer-product-chips");
    if (prodWrap) {
      prodWrap.innerHTML = "";
      const examples = Array.isArray(state.latest?.profile?.product_examples)
        ? state.latest.profile.product_examples
        : [
            "吸水膨胀防洪沙袋 (Water Activated Flood Barriers)",
            "防水挡板 / 防洪门闸",
            "家用抽水泵 (Sump Pump)",
            "防水篷布 / 应急储能电源",
          ];
      examples.forEach((item) => {
        const li = document.createElement("li");
        li.textContent = item;
        prodWrap.appendChild(li);
      });
    }

    // Direct NOAA Point Forecast Link
    const noaaLink = document.getElementById("drawer-noaa-link");
    if (noaaLink) {
      const lat = Number(metro.lat);
      const lon = Number(metro.lon);
      noaaLink.href =
        Number.isFinite(lat) && Number.isFinite(lon)
          ? `https://forecast.weather.gov/MapClick.php?lat=${lat.toFixed(4)}&lon=${lon.toFixed(4)}`
          : "https://www.weather.gov/";
    }

    drawer.classList.remove("is-closing");
    state.drawerClosing = false;
    if (!drawer.open) {
      if (typeof drawer.showModal === "function") {
        drawer.showModal();
      } else {
        drawer.setAttribute("open", "");
      }
    }
  }

  /* ------------------------------------------------------------------------
     Copy Button (Modern Web Guidance: copy-button with Invoker Commands + Fallback)
     ------------------------------------------------------------------------ */

  const copyTimers = new WeakMap();
  let lastCopyAnnouncement = "";

  function legacyCopy(text) {
    const previousFocus = document.activeElement;
    const field = Object.assign(document.createElement("textarea"), { value: text });
    field.setAttribute("readonly", "");
    field.style.cssText = "position:fixed;inset-block-start:0;opacity:0";
    document.body.append(field);
    field.select();
    try {
      return document.execCommand("copy");
    } finally {
      field.remove();
      previousFocus?.focus?.({ preventScroll: true });
    }
  }

  function reportCopy(button, ok) {
    const tip = button.nextElementSibling;
    clearTimeout(copyTimers.get(button));
    button.removeAttribute("data-copied");
    button.removeAttribute("data-failed");

    let message = ok ? "已复制州列表" : "复制失败";
    if (message === lastCopyAnnouncement) message += "\u00A0";
    lastCopyAnnouncement = message;

    if (tip) tip.textContent = "";
    void button.offsetWidth;
    button.setAttribute(ok ? "data-copied" : "data-failed", "");
    if (tip) {
      requestAnimationFrame(() => {
        tip.textContent = message;
      });
    }

    copyTimers.set(
      button,
      window.setTimeout(() => {
        button.removeAttribute("data-copied");
        button.removeAttribute("data-failed");
        if (tip) tip.textContent = "";
      }, 2000)
    );
  }

  async function executeCopy(button, target) {
    if (!button || !target) return;
    const text = target.matches("input, textarea") ? target.value.trim() : target.innerText.trim();
    if (!text || text === "暂无高危州" || text === "加载中…") {
      reportCopy(button, false);
      return;
    }
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(text);
      } else if (!legacyCopy(text)) {
        throw new Error("Copy failed");
      }
      reportCopy(button, true);
    } catch {
      if (legacyCopy(text)) {
        reportCopy(button, true);
      } else {
        reportCopy(button, false);
      }
    }
  }

  function setupCopyButtons() {
    // Capture-phase listener for native Invoker Commands (`command` events do not bubble)
    document.addEventListener(
      "command",
      (event) => {
        if (event.command === "--copy" && event.source) {
          executeCopy(event.source, event.target);
        }
      },
      true
    );

    // Feature-detected fallback for browsers without CommandEvent (prevents double-copy)
    if (!("CommandEvent" in window)) {
      document.addEventListener("click", (event) => {
        if (event.defaultPrevented) return;
        const button = event.target.closest('button[command="--copy"]');
        if (!button) return;
        const target = document.getElementById(button.getAttribute("commandfor") || "");
        if (target) executeCopy(button, target);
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
     Renderers: Header, Summary Card, Diff, Brief, Platform Routing, Timeline, Top Metros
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

  function renderDiffIndicators(data) {
    const diff = data?.diff;
    const hasPrev = Boolean(diff && diff.has_prev === true);

    const navBadge = document.getElementById("nav-diff-badge");
    const strip = document.getElementById("summary-diff-strip");
    const idxChip = document.getElementById("summary-diff-index");
    const metrosMeta = document.getElementById("summary-diff-metros");
    const diffToggleWrap = document.getElementById("diff-toggle-wrap");

    if (!hasPrev) {
      if (navBadge) navBadge.hidden = true;
      if (strip) strip.hidden = true;
      if (diffToggleWrap) diffToggleWrap.hidden = true;
      return;
    }

    const idxDelta = Math.round(safeNumber(diff.ad_index_delta, 0));
    const deltaStr = idxDelta > 0 ? `▲+${idxDelta}` : idxDelta < 0 ? `▼${idxDelta}` : "持平";
    const deltaCls = idxDelta > 0 ? "is-up" : idxDelta < 0 ? "is-down" : "is-flat";

    if (navBadge) {
      navBadge.hidden = false;
      navBadge.textContent = deltaStr;
    }

    if (strip && idxChip && metrosMeta) {
      strip.hidden = false;
      idxChip.className = `diff-chip tabular-nums ${deltaCls}`;
      idxChip.textContent = deltaStr;

      const newCount = Array.isArray(diff.new_metros) ? diff.new_metros.length : safeNumber(diff.new_metros_count, 0);
      const dropCount = Array.isArray(diff.dropped_metros) ? diff.dropped_metros.length : safeNumber(diff.dropped_metros_count, 0);
      const parts = [];
      if (newCount > 0) parts.push(`🆕新增 ${newCount} 城`);
      if (dropCount > 0) parts.push(`退警 ${dropCount} 城`);
      if (parts.length === 0) parts.push("预警都市圈格局稳定");
      metrosMeta.textContent = parts.join(" · ");
    }

    if (diffToggleWrap) {
      diffToggleWrap.hidden = false;
    }
  }

  function renderPlatformSplitStates(metros) {
    const list = Array.isArray(metros) ? metros : [];
    const sorted = [...list].sort(
      (a, b) => safeNumber(b.score) - safeNumber(a.score) || safeNumber(b.pop_millions) - safeNumber(a.pop_millions)
    );

    const elevated = sorted.filter((m) => safeNumber(m.score, 0) >= 30);
    const active = elevated.length > 0 ? elevated : sorted.filter((m) => safeNumber(m.score, 0) > 0);

    const uniqueStates = [];
    active.forEach((m) => {
      if (m.state && !uniqueStates.includes(m.state)) {
        uniqueStates.push(m.state);
      }
    });

    const statesStr = uniqueStates.length > 0 ? uniqueStates.join(", ") : "暂无高危州";

    const spEl = document.getElementById("sp-priority-states");
    const copyCode = document.getElementById("copy-states-target");
    if (spEl) {
      spEl.textContent = uniqueStates.length > 0 ? statesStr : "全美仓网低风险（维持常规盘点）";
    }
    if (copyCode) {
      copyCode.textContent = statesStr;
    }
  }

  function renderSignalSummary(data) {
    const sig = data.signal || {};
    const metros = Array.isArray(data.metros) ? data.metros : [];
    const totalMetros = metros.length || 45;
    const affectedCount = getAffectedMetroCount(data);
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
      heroMetros.textContent = `${affectedCount} / ${totalMetros}`;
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
      gougingText.textContent = `${sig.price_gouging_notice}（各州紧急法令红线多为 10%–20%，请提前锁死 Repricer 上限。）`;
    }

    renderDiffIndicators(data);
    renderActiveStorms(data.active_storms);
    renderBriefTargetChips(metros);
    renderPlatformSplitStates(metros);
    updateNhcQuietBadge();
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

  function updateNhcQuietBadge() {
    const badge = document.getElementById("nhc-quiet-badge");
    if (!badge) return;
    const stormsCount = Array.isArray(state.latest?.active_storms)
      ? state.latest.active_storms.length
      : safeNumber(state.latest?.signal?.active_storms_count, 0);
    const features = Array.isArray(state.geojson?.features) ? state.geojson.features : [];
    const hasNhcFeatures = features.some((f) => f?.properties?.layer_key === "nhc_tropical");
    badge.hidden = stormsCount > 0 || hasNhcFeatures;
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
      if (b.fallback_reason && source !== "gemini_ai" && source !== "gemini") {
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
     Floating Bottom-Center 1-14 Day Timeline Dock (Time-Driven Map Filtering)
     ------------------------------------------------------------------------ */

  function applyStageFilter(stageId) {
    const normalized = stageId && STAGE_LAYER_PRESETS[stageId] ? stageId : "all";
    state.activeTimelineId = normalized;

    const track = document.getElementById("timeline-track");
    const detailEl = document.getElementById("timeline-active-detail");
    const stageBadge = document.getElementById("layers-stage-badge");

    if (track) {
      track.querySelectorAll(".timeline-stage-btn").forEach((btn) => {
        const active = btn.dataset.phaseId === normalized;
        btn.classList.toggle("is-selected", active);
        btn.setAttribute("aria-selected", active ? "true" : "false");
      });
    }

    const phases = Array.isArray(state.latest?.timeline) ? state.latest.timeline : [];
    if (detailEl) {
      if (normalized === "all") {
        const peakPhase = phases.reduce(
          (best, cur) => (safeNumber(cur.max_risk, 0) > safeNumber(best?.max_risk, -1) ? cur : best),
          null
        );
        if (peakPhase && safeNumber(peakPhase.max_risk, 0) > 0) {
          detailEl.textContent = `全部窗口综合视图 · 当前峰值：${peakPhase.title || peakPhase.id}（${peakPhase.summary || ""}）`;
        } else {
          detailEl.textContent = "全部窗口综合视图 · 当前全美 45 城均无显著洪涝预警，点击右侧任意阶段可联动筛选图层。";
        }
      } else {
        const phase = phases.find((p) => p.id === normalized);
        const title = phase?.title || STAGE_LABELS[normalized]?.full || normalized;
        const text = phase?.summary || phase?.subtitle || "该窗口期暂无显著洪涝预警。";
        detailEl.textContent = `${title}：${text}`;
      }
    }

    if (stageBadge) {
      if (normalized === "all") {
        stageBadge.hidden = true;
      } else {
        stageBadge.hidden = false;
        stageBadge.textContent = `联动 ${STAGE_LABELS[normalized].short}`;
      }
    }

    // Apply corresponding map layers
    const targetLayers =
      normalized === "all"
        ? new Set(state.userLayerSelection)
        : new Set(STAGE_LAYER_PRESETS[normalized]);

    syncActiveLayers(targetLayers);

    // Re-render GeoJSON (so WPC ERO Day 1 vs Day 2-5 filtering updates immediately)
    if (state.geojson) {
      renderGeoJsonLayers(state.geojson);
    }

    // Re-color & re-size the 45 metro markers using stage_scores[stageId] or composite scores
    if (state.latest?.metros) {
      renderMetroMarkers(state.latest.metros);
      renderHeroTopMetros(state.latest.metros);
    }
  }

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

    // Pill 0: "全部窗口" (All)
    const allScore = Math.max(0, Math.min(100, Math.round(safeNumber(state.latest?.signal?.ad_index, 0))));
    const allBtn = document.createElement("button");
    allBtn.type = "button";
    allBtn.role = "tab";
    allBtn.className = "timeline-stage-btn";
    allBtn.dataset.phaseId = "all";
    allBtn.innerHTML = `
      <span class="stage-node level-all" aria-hidden="true"></span>
      <span class="stage-score level-all">${allScore}分</span>
      <span class="stage-label">全部窗口</span>
      <span class="stage-sub">综合视图</span>
    `;
    allBtn.addEventListener("click", () => applyStageFilter("all"));
    track.appendChild(allBtn);

    // Pills 1..4: Day 1, Day 2-5, Day 3-7, Day 8-14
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

      btn.addEventListener("click", () => applyStageFilter(phase.id));
      track.appendChild(btn);
    });

    // Default to "all" (respecting user's 3/7 default layers and composite scores)
    applyStageFilter("all");
  }

  /* ------------------------------------------------------------------------
     Floating Bottom-Right Card: Top Risk Metros OR Green-Day Calm State
     ------------------------------------------------------------------------ */

  function renderHeroTopMetros(metros) {
    const metrosCard = document.getElementById("floating-metros-card");
    const calmCard = document.getElementById("floating-calm-card");
    const list = document.getElementById("hero-top-metros-list");
    if (!list) return;

    const affectedTotal = getAffectedMetroCount(state.latest);
    const isCalmDay = affectedTotal === 0;

    if (metrosCard && calmCard) {
      if (isCalmDay) {
        metrosCard.hidden = true;
        calmCard.hidden = false;
        return;
      }
      metrosCard.hidden = false;
      calmCard.hidden = true;
    }

    const stageId = state.activeTimelineId;
    const sorted = [...(Array.isArray(metros) ? metros : [])].sort(
      (a, b) =>
        getMetroEffectiveScore(b, stageId) - getMetroEffectiveScore(a, stageId) ||
        safeNumber(b.score) - safeNumber(a.score) ||
        safeNumber(b.pop_millions) - safeNumber(a.pop_millions)
    );

    const top = sorted.slice(0, 4);
    list.innerHTML = "";
    if (top.length === 0) {
      list.innerHTML = '<li class="hero-metro-empty">暂无风险都市圈数据</li>';
      return;
    }

    top.forEach((metro) => {
      const li = document.createElement("li");
      const score = getMetroEffectiveScore(metro, stageId);
      const meta = levelInfo(stageId === "all" ? metro.level : levelFromScore(score));
      const deltaInfo = state.showDiffBadges && stageId === "all" ? formatMetroDelta(metro) : null;

      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "hero-metro-btn";

      btn.innerHTML = `
        <span class="hero-metro-left">
          <span class="dot" style="background:${meta.color}" aria-hidden="true"></span>
          <span class="hero-metro-name">${escapeHtml(shortCityName(metro))}, ${escapeHtml(metro.state || "")}</span>
        </span>
        <span class="hero-metro-right">
          ${deltaInfo ? `<span class="delta-badge ${deltaInfo.cls}">${escapeHtml(deltaInfo.text)}</span>` : ""}
          <span class="hero-metro-score ${meta.cls}">${score}分</span>
        </span>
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
        ? `${linePath} L${points[points.length - 1].x.toFixed(1)},${(padT + plotH).toFixed(1)} L${ptsX0(points)},${(
            padT + plotH
          ).toFixed(1)} Z`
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

  function ptsX0(points) {
    return points[0].x.toFixed(1);
  }

  /* ------------------------------------------------------------------------
     Interactive Leaflet Map (Progressive 3/7 Layers + Light Hover Tooltips)
     ------------------------------------------------------------------------ */

  function updateLayerCountBadge() {
    const pill = document.getElementById("layers-count-pill");
    if (!pill) return;
    pill.textContent = `图层 ${state.activeLayers.size}/${ALL_LAYER_KEYS.length}`;
  }

  function syncActiveLayers(layerSet) {
    state.activeLayers = new Set(layerSet);

    document.querySelectorAll('#layer-toggle-list input[type="checkbox"][data-layer-key]').forEach((checkbox) => {
      const key = checkbox.dataset.layerKey;
      const shouldEnable = state.activeLayers.has(key);
      checkbox.checked = shouldEnable;
      const grp = state.layerGroups[key];
      if (!grp || !state.map) return;
      if (shouldEnable) {
        if (!state.map.hasLayer(grp)) grp.addTo(state.map);
      } else if (state.map.hasLayer(grp)) {
        state.map.removeLayer(grp);
      }
    });

    updateLayerCountBadge();
  }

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

    ALL_LAYER_KEYS.forEach((key) => {
      const grp = L.layerGroup();
      state.layerGroups[key] = grp;
      if (state.activeLayers.has(key)) {
        grp.addTo(map);
      }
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

    // iOS Layer Switches (Progressive Disclosure)
    document.querySelectorAll('#layer-toggle-list input[type="checkbox"][data-layer-key]').forEach((checkbox) => {
      checkbox.addEventListener("change", () => {
        const key = checkbox.dataset.layerKey;
        const grp = state.layerGroups[key];
        if (!grp || !state.map) return;

        if (checkbox.checked) {
          state.activeLayers.add(key);
          if (state.activeTimelineId === "all") state.userLayerSelection.add(key);
          if (!state.map.hasLayer(grp)) grp.addTo(state.map);
        } else {
          state.activeLayers.delete(key);
          if (state.activeTimelineId === "all") state.userLayerSelection.delete(key);
          if (state.map.hasLayer(grp)) state.map.removeLayer(grp);
        }
        updateLayerCountBadge();
      });
    });

    // Inline WPC ERO Lv1 (Marginal) sub-toggle
    const lv1Toggle = document.getElementById("ero-include-lv1");
    if (lv1Toggle) {
      lv1Toggle.checked = state.includeEroLv1;
      lv1Toggle.addEventListener("change", () => {
        state.includeEroLv1 = lv1Toggle.checked;
        if (state.geojson) renderGeoJsonLayers(state.geojson);
      });
    }

    updateLayerCountBadge();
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

  function getFeatureStyle(key, props) {
    const base = LAYER_STYLES[key] || LAYER_STYLES.wpc_ero;

    // Distinguish WPC ERO severity levels (Lv2 Slight / Lv3 Moderate / Lv4 High vs Lv1 Marginal)
    if (key === "wpc_ero") {
      const dn = extractEroDn(props);
      if (dn >= 4) return { color: "#991b1b", fillColor: "#dc2626", fillOpacity: 0.36, weight: 1.8, opacity: 0.85 };
      if (dn === 3) return { color: "#b91c1c", fillColor: "#ef4444", fillOpacity: 0.32, weight: 1.5, opacity: 0.78 };
      if (dn === 2) return { color: "#d97706", fillColor: "#f59e0b", fillOpacity: 0.28, weight: 1.3, opacity: 0.72 };
      return { color: "#65a30d", fillColor: "#84cc16", fillOpacity: 0.16, weight: 1.0, opacity: 0.55, dashArray: "4 4" };
    }

    // Distinguish NWS Watch (dashed golden pre-heat) vs Warning (solid imminent anti-burn)
    if (key === "nws_alerts") {
      const ev = String(props?.event || props?.label || "").toLowerCase();
      const isWatch = ev.includes("watch");
      const isHurricane = ev.includes("hurricane") || ev.includes("tropical storm");
      if (isWatch) {
        return {
          color: isHurricane ? "#d97706" : "#0284c7",
          fillColor: isHurricane ? "#f59e0b" : "#38bdf8",
          fillOpacity: 0.2,
          weight: 1.6,
          opacity: 0.85,
          dashArray: "6 4",
        };
      }
      return {
        color: isHurricane ? "#be123c" : "#0369a1",
        fillColor: isHurricane ? "#f43f5e" : "#0284c7",
        fillOpacity: 0.3,
        weight: 1.6,
        opacity: 0.85,
      };
    }

    return {
      color: base.color,
      fillColor: base.fillColor,
      fillOpacity: base.fillOpacity,
      weight: base.weight,
      opacity: 0.68,
    };
  }

  function renderGeoJsonLayers(geojson) {
    if (!state.map || typeof window.L === "undefined" || !geojson) return;
    Object.values(state.layerGroups).forEach((grp) => grp.clearLayers());

    const features = Array.isArray(geojson.features) ? geojson.features : [];
    const stageId = state.activeTimelineId;

    features.forEach((feature) => {
      const props = feature.properties || {};
      const key = props.layer_key;
      const targetGroup = state.layerGroups[key];
      if (!targetGroup) return;

      // Progressive Disclosure for WPC ERO: default dn >= 2 unless "含轻度(Lv1)" is ON
      if (key === "wpc_ero") {
        const dn = extractEroDn(props);
        if (!state.includeEroLv1 && dn < 2) return;
        const day = props.day != null ? Number(props.day) : null;
        if (stageId === "day_1" && day != null && day !== 1) return;
        if (stageId === "day_2_5" && day != null && (day < 2 || day > 5)) return;
      }

      const styleCfg = LAYER_STYLES[key] || LAYER_STYLES.wpc_ero;
      const featStyle = getFeatureStyle(key, props);

      const geoLayer = L.geoJSON(feature, {
        style: () => featStyle,
        pointToLayer: (_ptFeature, latlng) =>
          L.circleMarker(latlng, {
            radius: 6,
            color: "#ffffff",
            fillColor: featStyle.fillColor,
            fillOpacity: 0.85,
            weight: 1.5,
          }),
      });

      const title = props.title || props.event || props.storm_name || props.label || styleCfg.label;
      let sev = props.severity || props.risk || props.category || "";
      if (props.qpf_inches != null) {
        sev = `7天累计雨量 ${formatDualRain(props.qpf_inches, 1)}`;
      } else if (key === "nws_alerts") {
        const evLow = String(props.event || "").toLowerCase();
        sev = evLow.includes("watch")
          ? "Watch · 黄金预热加投"
          : evLow.includes("warning")
          ? "Warning · 临灾防空烧"
          : sev;
      }

      const win = props.window || props.valid_time || (props.day ? `Day ${props.day}` : "");
      const desc = props.description || props.headline || props.area_desc || "";
      const nhcNote =
        key === "nhc_tropical"
          ? '<div class="map-popup-note">路径锥仅代表风眼67%走向，锥外数百公里仍可能爆发强暴雨。</div>'
          : "";

      const html = `
        <div class="map-popup">
          <div class="map-popup-head">
            <h4>${escapeHtml(title)}</h4>
          </div>
          <div class="map-popup-sub">${escapeHtml(styleCfg.label)}</div>
          <div class="map-popup-metrics">
            ${sev ? `<span><strong>研判:</strong> ${escapeHtml(sev)}</span>` : ""}
            ${win ? `<span><strong>窗口:</strong> ${escapeHtml(win)}</span>` : ""}
          </div>
          ${nhcNote}
          ${desc ? `<div>${escapeHtml(desc)}</div>` : ""}
        </div>
      `;
      geoLayer.bindPopup(html);
      geoLayer.addTo(targetGroup);
    });

    updateNhcQuietBadge();
  }

  function buildMetroTooltipText(metro, effectiveScore, stageId) {
    const city = `${shortCityName(metro)}, ${metro.state || ""}`;
    if (stageId && stageId !== "all") {
      const label = STAGE_LABELS[stageId]?.short || stageId;
      return `${city} · ${effectiveScore}分 · ${label}`;
    }
    const peak = getPeakStageInfo(metro);
    if (effectiveScore > 0 && peak) {
      return `${city} · ${effectiveScore}分 · 命中 ${peak.label}`;
    }
    return `${city} · ${effectiveScore}分 · 常态低风险`;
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

    const stageId = state.activeTimelineId;
    const isCalmDay = getAffectedMetroCount(state.latest) === 0 && stageId === "all";

    const elevatedSorted = list
      .filter((m) => getMetroEffectiveScore(m, stageId) >= 30)
      .sort(
        (a, b) =>
          getMetroEffectiveScore(b, stageId) - getMetroEffectiveScore(a, stageId) ||
          safeNumber(b.pop_millions) - safeNumber(a.pop_millions)
      );

    const labeledMetros = elevatedSorted.slice(0, 5);
    const labeledIds = new Set(labeledMetros.map((m) => m.id));

    const ordered = [...list].sort(
      (a, b) => getMetroEffectiveScore(a, stageId) - getMetroEffectiveScore(b, stageId)
    );

    ordered.forEach((metro) => {
      const lat = Number(metro.lat);
      const lon = Number(metro.lon);
      if (!Number.isFinite(lat) || !Number.isFinite(lon)) return;

      const score = getMetroEffectiveScore(metro, stageId);
      const effLevel = stageId === "all" ? metro.level || levelFromScore(score) : levelFromScore(score);
      const meta = levelInfo(effLevel);
      let marker;

      if (score >= 30) {
        const showLabel = labeledIds.has(metro.id);
        let alignLeft = false;
        if (showLabel) {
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
      } else if (score > 0) {
        // Low-level positive risk (1-29): crisp subtle blue-amber dot scaled slightly
        marker = L.circleMarker([lat, lon], {
          radius: 5,
          color: "#ffffff",
          weight: 1.4,
          opacity: 0.9,
          fillColor: "#3b82f6",
          fillOpacity: 0.72,
        });
      } else {
        // Safe metro: ultra-subtle on Green-Day calm state, tidy slate dot otherwise
        marker = L.circleMarker([lat, lon], {
          radius: isCalmDay ? 2.5 : 3.2,
          color: "#ffffff",
          weight: isCalmDay ? 0.8 : 1,
          opacity: isCalmDay ? 0.45 : 0.72,
          fillColor: "#64748b",
          fillOpacity: isCalmDay ? 0.28 : 0.42,
        });
      }

      // Lightweight hover tooltip (replaces blocking 300px popup!)
      marker.bindTooltip(buildMetroTooltipText(metro, score, stageId), {
        direction: "top",
        offset: score >= 30 ? [0, -14] : [0, -6],
        opacity: 0.96,
        className: "metro-hover-tooltip",
      });

      marker.on("click", () => {
        focusMetroOnMap(metro.id, false);
      });

      marker.addTo(state.metroLayerGroup);
      if (metro.id) {
        state.metroMarkersById.set(metro.id, marker);
      }
    });
  }

  function focusMetroOnMap(metroId, scrollToHero = true) {
    const marker = state.metroMarkersById.get(metroId);
    const metro = state.metrosById.get(metroId);

    if (scrollToHero) {
      const hero = document.getElementById("hero-map-section");
      if (hero) {
        hero.scrollIntoView({ behavior: "smooth", block: "start" });
      }
    }

    if (marker && state.map) {
      const latlng = marker.getLatLng();
      // Slightly offset target longitude east on desktop so pin sits nicely left of the 380px right drawer
      const targetLatLng =
        window.innerWidth > 900 ? [latlng.lat, latlng.lng + 1.35] : [latlng.lat, latlng.lng];
      state.map.flyTo(targetLatLng, 7, { duration: 0.75 });
    }

    if (metro) {
      openMetroDrawer(metro.id);
    }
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
        state.searchResults = [...all]
          .sort((a, b) => safeNumber(b.score) - safeNumber(a.score) || safeNumber(b.pop_millions) - safeNumber(a.pop_millions))
          .slice(0, 6);
      } else {
        state.searchResults = all
          .filter((m) => {
            const sigs = (m.signals || [])
              .map((s) => `${s.label || ""} ${s.plain_zh || ""} ${s.detail || ""}`)
              .join(" ");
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
     45 Metros Sortable & Responsive Table (Dual Units + Plain-Language Signals)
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
        const sigs = (m.signals || [])
          .map((s) => `${s.label || ""} ${s.plain_zh || ""} ${s.detail || ""}`)
          .join(" ");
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
      const deltaInfo = state.showDiffBadges ? formatMetroDelta(metro) : null;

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

      // Col 5: Risk Score + horizontal bar + pill + optional delta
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
          ${deltaInfo ? `<span class="delta-badge ${deltaInfo.cls}">${escapeHtml(deltaInfo.text)}</span>` : ""}
          ${metro.tail_warning ? '<span class="tail-tag">尾声</span>' : ""}
        </div>
      `;
      tr.appendChild(tdScore);

      // Col 6: 7-day QPF (Dual Units: mm + inches)
      const tdQpf = document.createElement("td");
      tdQpf.className = "num-cell";
      tdQpf.dataset.value = String(qpf);
      tdQpf.textContent = formatDualRain(qpf, 1);
      tr.appendChild(tdQpf);

      // Col 7: Core Signals (Plain-Language Chinese)
      const tdSignals = document.createElement("td");
      const signals = Array.isArray(metro.signals) ? metro.signals : [];
      if (signals.length === 0) {
        tdSignals.innerHTML = '<span class="signal-none">常规 · 无预警</span>';
      } else {
        const ul = document.createElement("ul");
        ul.className = "signals-cell-list";
        signals.forEach((s) => {
          const t = translateSignalPlain(s);
          const li = document.createElement("li");
          li.className = "signal-tag";
          li.title = t.action_hint ? `${t.plain_zh} — ${t.action_hint}` : t.plain_zh;
          li.textContent = `${t.plain_zh}${t.points != null ? ` (+${t.points})` : ""}`;
          ul.appendChild(li);
        });
        tdSignals.appendChild(ul);
      }
      tr.appendChild(tdSignals);

      // Click or Enter row -> fly smoothly to metro on map & slide out detail drawer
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
      const nextDir =
        current === "ascending"
          ? "descending"
          : current === "descending"
          ? "ascending"
          : type === "number"
          ? "descending"
          : "ascending";

      for (const header of table.tHead.rows[0].cells) {
        header.removeAttribute("aria-sort");
      }
      th.setAttribute("aria-sort", nextDir);

      state.sortKey = key;
      state.sortDirection = nextDir;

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

        const moveNode =
          typeof tbody.moveBefore === "function"
            ? (row) => tbody.moveBefore(row, null)
            : (row) => tbody.appendChild(row);
        rows.forEach(moveNode);
      }

      if (statusEl) {
        const dirZh = nextDir === "ascending" ? "升序" : "降序";
        statusEl.textContent = `已按 ${button.textContent.trim()} ${dirZh}排列，共 ${rows.length} 条记录`;
      }
    };

    table.addEventListener("command", (event) => {
      if (event.command === "--sort" && event.source) {
        sortByButton(event.source);
      }
    });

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

    if (geoRes.status === "fulfilled") {
      state.geojson = geoRes.value;
    }

    if (latestRes.status === "fulfilled") {
      state.latest = latestRes.value;
      hideWaitingNotice();
      renderProfileAndMeta(state.latest);
      renderSourceHealth(state.latest.source_health);
      renderSignalSummary(state.latest);
      renderBrief(state.latest.brief);
      renderTimelineDock(state.latest.timeline);
      renderMetrosTable();
      renderOfficialLinks(state.latest.official_links);
    } else {
      showWaitingNotice(latestRes.reason?.message || "数据尚未生成");
      renderSourceHealth([]);
      renderOfficialLinks(DEFAULT_LINKS);
      renderMetrosTable();
      if (state.geojson) renderGeoJsonLayers(state.geojson);
    }

    if (historyRes.status === "fulfilled") {
      state.history = historyRes.value;
      renderHeroSparkline(state.history);
      renderTrendChart(state.history);
    } else {
      renderHeroSparkline(null);
      renderTrendChart(null);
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

    // Optional Δ Diff badge toggle on Top Metros & Table
    const diffToggle = document.getElementById("show-diff-toggle");
    if (diffToggle) {
      diffToggle.checked = state.showDiffBadges;
      diffToggle.addEventListener("change", () => {
        state.showDiffBadges = diffToggle.checked;
        if (state.latest?.metros) {
          renderHeroTopMetros(state.latest.metros);
          renderMetrosTable();
        }
      });
    }

    // Green-Day Calm State quick buttons
    const calmTrendBtn = document.getElementById("calm-btn-trend");
    if (calmTrendBtn) {
      calmTrendBtn.addEventListener("click", () => {
        document.getElementById("section-trend")?.scrollIntoView({ behavior: "smooth", block: "start" });
      });
    }

    const calmRadarBtn = document.getElementById("calm-btn-radar");
    if (calmRadarBtn) {
      calmRadarBtn.addEventListener("click", () => {
        const moreDetails = document.getElementById("more-layers-details");
        if (moreDetails) moreDetails.open = true;
        applyStageFilter("day_8_14");
      });
    }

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
    setupMetroDrawer();
    setupCopyButtons();
    setupNavSearch();
    setupSortableTable();
    bindEvents();
    initMap();
    loadDashboardData();
  });
})();
