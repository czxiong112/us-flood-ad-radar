"""Weather signal spatial scoring, golden-window analysis, and ad decision engine."""

from __future__ import annotations

import math
import re
from datetime import datetime, timezone
from typing import Any

from src.config.settings import REGION_LABELS_ZH, SIGNAL_THRESHOLDS
from src.geo import metro_hits_geometry

_ERO_DN_POINTS = {1: 12, 2: 30, 3: 60, 4: 85}
_ERO_DN_ZH = {
    1: "Marginal (轻度)",
    2: "Slight (中等)",
    3: "Moderate (显著)",
    4: "High (极高)",
}
_SIGNAL_LABEL_ZH = {
    "GREEN": "绿灯 · 常态低风险",
    "YELLOW": "黄灯 · 局部蓄势预警",
    "RED": "红灯 · 黄金窗口高危冲击",
}

_DEFAULT_PRICE_GOUGING_RULE = (
    "州紧急状态期间多数州法定涨价红线为 10%–20%，请立即检查自动调价器 (Repricer) 上限并锁死历史稳定售价，"
    "防范 Amazon / Walmart 批量下架及账号申诉移交州总检察长。"
)
_DEFAULT_FBM_LSR_GUARD = (
    "自发货 (FBM) 卖家若主仓位于预警核心区，请提前评估承运商延误并及时开启假期模式或延长备货时间，"
    "防范迟发率 (LSR) 暴跌。"
)


def inches_to_dual_str(inches: float) -> str:
    """Format rainfall in dual metric/imperial units, e.g. 2.5 -> '64mm (2.5\")'."""
    mm = int(math.floor(float(inches) * 25.4 + 0.5))
    return f'{mm}mm ({float(inches):.1f}")'


def translate_signal_hazsimp(
    source: str,
    *,
    dn: int = 0,
    day: int | None = None,
    in_golden_window: bool = False,
    eff_golden_start: int = 2,
    qpf_inches: float = 0.0,
    prob_pct: int = 0,
    points: float = 0.0,
    event: str = "",
    label: str = "",
    is_tail_event: bool = False,
) -> tuple[str, str]:
    """Translate raw NOAA technical signal into NWS HazSimp plain Chinese + action_hint."""
    if source == "wpc_ero":
        ero_plain = {
            1: "零星强降雨与局部积水风险 (1级 · ≥5%)",
            2: "局部强降雨与城市内涝风险 (2级 · ≥15%)",
            3: "大范围山洪与内涝高危 (3级 · ≥40%)",
            4: "极端灾难性洪涝 (4级 · ≥70%)",
        }.get(dn, f"强降雨洪涝风险 ({dn}级)")
        if day is not None and day < eff_golden_start and not in_golden_window:
            return f"{ero_plain}（Day {day} 临灾期，快递难赶上峰值）", "临灾防空烧"
        if in_golden_window and dn >= 2:
            return ero_plain, "黄金窗加投"
        return ero_plain, "提前备货/调价"

    if source == "wpc_qpf_7d":
        dual = inches_to_dual_str(qpf_inches)
        if qpf_inches >= 5.0:
            return f"未来7天极端累计强降雨 {dual}，极易引发大范围城市内涝与倒灌", "黄金窗加投"
        if qpf_inches >= 3.0:
            return f"未来7天显著累计降雨 {dual}，低洼社区与地下室防汛需求抬升", "黄金窗加投"
        return f"未来7天累计降雨 {dual}，局部排水承压，建议提前核查备货", "提前备货/调价"

    if source == "nhc_cone":
        return (
            "飓风核心路径概率区（仅占风眼67%概率，锥外数百公里仍可爆发强暴雨与风暴潮）",
            "黄金窗加投",
        )

    if source == "nhc_dev_7d":
        hint = "提前备货/调价" if prob_pct >= 40 else "仅核查补货"
        return (
            f"未来7天热带气旋潜在生成区（生成概率 {prob_pct}%），提前锁定防汛词包与库存",
            hint,
        )

    if source == "cpc_3_7":
        if points >= 45:
            return "未来3–7天大范围强降水与洪涝高发倾向，正处快递可妥投的黄金蓄势期", "黄金窗加投"
        return "未来3–7天偏强降水信号，局部低洼区存在积水内涝风险", "提前备货/调价"

    if source == "cpc_8_14":
        return "未来8–14天远期强降水雷达信号，尚早于放量投放期，优先核查 FBA/WFS 补货", "仅核查补货"

    if source == "river_flood":
        hint = "黄金窗加投" if points >= 35 else "提前备货/调价"
        return "未来5天显著河流洪水与漫堤风险，沿岸社区与地下室防洪需求升温", hint

    if source == "nws_alerts":
        low = event.lower()
        if "flood watch" in low:
            return "蓄势待发预警 (12–48h)：灾前可妥投，黄金加投信号", "黄金窗加投"
        if "flood warning" in low or is_tail_event:
            return "正在发生警报 (0–12h)：临灾红线期，谨防尾声空烧", "临灾防空烧"
        if "hurricane watch" in low or "tropical storm watch" in low:
            return "热带风暴/飓风蓄势预警 (36–48h)：灾前可妥投，黄金加投信号", "黄金窗加投"
        if "hurricane warning" in low or "tropical storm warning" in low:
            return "热带风暴/飓风正在逼近警报 (0–36h)：临灾红线期，严控履约与空烧风险", "临灾防空烧"
        return f"NWS 官方气象警报：{event or label}", ("黄金窗加投" if in_golden_window else "临灾防空烧")

    return label or source, ("黄金窗加投" if in_golden_window else "仅核查补货")


def _level_from_score(score: int | float) -> str:
    """Convert numeric 0-100 risk score to GREEN / YELLOW / RED."""
    if score >= SIGNAL_THRESHOLDS["RED"]:
        return "RED"
    if score >= SIGNAL_THRESHOLDS["YELLOW"]:
        return "YELLOW"
    return "GREEN"


def _extract_ero_dn(props: dict[str, Any]) -> int:
    """Extract numeric ERO dn (1..4) from feature properties."""
    raw_dn = props.get("dn") or props.get("DN")
    if raw_dn is not None:
        try:
            dn = int(raw_dn)
            if 1 <= dn <= 4:
                return dn
        except (TypeError, ValueError):
            pass
    text = str(props.get("outlook") or props.get("label") or "").lower()
    if "high" in text:
        return 4
    if "moderate" in text:
        return 3
    if "slight" in text:
        return 2
    return 1


def _score_nhc_cone(props: dict[str, Any]) -> tuple[int, str]:
    """Score an NHC cone feature based on storm classification."""
    raw = " ".join(
        str(props.get(k) or "")
        for k in ("stormtype", "STORMTYPE", "classification", "label", "stormname", "STORMNAME")
    ).lower()
    storm_name = str(props.get("stormname") or props.get("STORMNAME") or props.get("label") or "热带系统").strip()
    if "hurricane" in raw or re.search(r"\bhu\b", raw):
        return 90, f"NHC 飓风路径锥 ({storm_name})"
    if "tropical storm" in raw or re.search(r"\bts\b", raw):
        return 55, f"NHC 热带风暴路径锥 ({storm_name})"
    return 35, f"NHC 热带低压/扰动路径锥 ({storm_name})"


def _parse_prob_pct(props: dict[str, Any]) -> int:
    """Extract 7-day tropical formation probability percentage."""
    raw_prob = props.get("prob7day") or props.get("PROB7DAY")
    if raw_prob is not None:
        match = re.search(r"(\d+)", str(raw_prob))
        if match:
            return int(match.group(1))
    risk = str(props.get("risk7day") or props.get("RISK7DAY") or "").lower()
    if "high" in risk:
        return 70
    if "medium" in risk:
        return 50
    if "low" in risk:
        return 20
    return 20


def _score_nhc_dev7d(props: dict[str, Any]) -> tuple[int, str]:
    """Score NHC 7-day tropical development area."""
    pct = _parse_prob_pct(props)
    if pct >= 60:
        return 35, f"NHC 7天热带生成区 (高概率 {pct}%)"
    if pct >= 40:
        return 20, f"NHC 7天热带生成区 (中等概率 {pct}%)"
    return 10, f"NHC 7天热带生成区 (低概率 {pct}%)"


def _score_cpc_3_7(props: dict[str, Any]) -> tuple[int, str]:
    """Score CPC 3-7 day hazard polygon."""
    label = str(props.get("label") or props.get("Hazard") or props.get("PROD_TYPE") or "").strip()
    low = label.lower()
    if "occurring" in low or "imminent" in low:
        return 55, f"CPC 3-7天: {label}"
    if "likely" in low and "flood" in low:
        return 45, f"CPC 3-7天: {label}"
    return 22, f"CPC 3-7天: {label or 'Heavy Precipitation'}"


def _score_river_flood(props: dict[str, Any]) -> tuple[int, str]:
    """Score WPC 5-day significant river flood outlook."""
    outlook = str(props.get("outlook") or props.get("label") or "").strip()
    low = outlook.lower()
    if "occurring" in low:
        return 40, f"WPC 河流洪水: {outlook}"
    if "likely" in low:
        return 35, f"WPC 河流洪水: {outlook}"
    return 18, f"WPC 河流洪水: {outlook or 'Possible'}"


def _score_qpf(qpf_val: float) -> int:
    """Score WPC 7-day cumulative rainfall inches."""
    if qpf_val >= 5.0:
        return 45
    if qpf_val >= 3.0:
        return 25
    if qpf_val >= 2.0:
        return 12
    return 0


def _score_nws_alert(props: dict[str, Any]) -> tuple[int, str, bool, bool]:
    """Score NWS alert; returns (points, event_name, is_tail_only_event, is_forward_event)."""
    event = str(props.get("event") or "").strip()
    low = event.lower()
    if "hurricane warning" in low or "tropical storm warning" in low:
        return 75, event, False, True
    if "hurricane watch" in low or "tropical storm watch" in low:
        return 70, event, False, True
    if "flash flood watch" in low or "flood watch" in low:
        return 38, event, False, True
    if "flood warning" in low:
        return 32, event, True, False
    return 0, event, False, False


def _compute_golden_bounds(profile: dict[str, Any]) -> tuple[int, int, int]:
    """Return (delivery_lead_days, effective_golden_start, effective_golden_end)."""
    lead_days = max(1, int(profile.get("delivery_lead_days", 2)))
    gw = profile.get("golden_window_days") or [2, 5]
    gw_start = int(gw[0]) if len(gw) >= 1 else 2
    gw_end = int(gw[1]) if len(gw) >= 2 else 5

    if lead_days > gw_start:
        eff_start = lead_days
    elif lead_days <= 1 and gw_start <= 2:
        eff_start = 1
    else:
        eff_start = gw_start

    eff_end = max(eff_start, gw_end)
    return lead_days, eff_start, eff_end


def _normalize_active_storms(raw_data: dict[str, Any]) -> list[dict[str, Any]]:
    """Normalize NHC activeStorms entries into consistent dicts."""
    storms_raw = (raw_data.get("nhc") or {}).get("active_storms") or []
    normalized: list[dict[str, Any]] = []
    for s in storms_raw:
        if not isinstance(s, dict):
            continue
        normalized.append(
            {
                "id": str(s.get("id") or s.get("stormId") or ""),
                "name": str(s.get("name") or s.get("stormName") or "Unnamed"),
                "classification": str(s.get("classification") or s.get("stormType") or ""),
                "intensity_mph": s.get("intensity") or s.get("intensityMPH") or s.get("maxWindMph"),
                "pressure_mb": s.get("pressure") or s.get("pressureMB"),
                "movement": str(s.get("movement") or s.get("movementDir") or ""),
                "lat": s.get("latitudeNumeric") or s.get("lat"),
                "lon": s.get("longitudeNumeric") or s.get("lon"),
                "basin": str(s.get("basin") or ""),
            }
        )
    return normalized


def _evaluate_single_metro(
    metro: dict[str, Any],
    raw_data: dict[str, Any],
    eff_golden_start: int,
    eff_golden_end: int,
) -> tuple[dict[str, Any], dict[str, float]]:
    """Evaluate all spatial weather signals for one metro; returns (metro_result, stage_raw_scores)."""
    signals: list[dict[str, Any]] = []
    stage_raw: dict[str, float] = {"day_1": 0.0, "day_2_5": 0.0, "day_3_7": 0.0, "day_8_14": 0.0}

    # 1. WPC ERO Day 1..5
    ero_by_day = raw_data.get("wpc_ero") or {}
    ero_weighted_best = 0.0
    ero_hit_days: list[int] = []
    for day in range(1, 6):
        day_feats = ero_by_day.get(day) or ero_by_day.get(str(day)) or []
        best_dn_for_day = 0
        for feat in day_feats:
            if metro_hits_geometry(metro, feat.get("geometry")):
                dn = _extract_ero_dn(feat.get("properties") or {})
                if dn > best_dn_for_day:
                    best_dn_for_day = dn
        if best_dn_for_day > 0:
            ero_hit_days.append(day)
            base_pts = _ERO_DN_POINTS.get(best_dn_for_day, 12)
            if eff_golden_start <= day <= eff_golden_end:
                weight = 1.1
                in_golden = True
            elif day < eff_golden_start:
                weight = 0.75
                in_golden = False
            else:
                weight = 1.0
                in_golden = False
            weighted = round(base_pts * weight, 2)
            ero_weighted_best = max(ero_weighted_best, weighted)
            plain_zh, action_hint = translate_signal_hazsimp(
                "wpc_ero",
                dn=best_dn_for_day,
                day=day,
                in_golden_window=in_golden,
                eff_golden_start=eff_golden_start,
                points=weighted,
            )
            signals.append(
                {
                    "source": "wpc_ero",
                    "day": day,
                    "dn": best_dn_for_day,
                    "label": f"WPC ERO Day {day} {_ERO_DN_ZH.get(best_dn_for_day, '')}".strip(),
                    "plain_zh": plain_zh,
                    "action_hint": action_hint,
                    "points": weighted,
                    "in_golden_window": in_golden,
                }
            )
            if day == 1:
                stage_raw["day_1"] = max(stage_raw["day_1"], weighted)
            else:
                stage_raw["day_2_5"] = max(stage_raw["day_2_5"], weighted)

    # 2. NHC Cones & 7-Day Development Area
    nhc = raw_data.get("nhc") or {}
    nhc_cone_best = 0
    for feat in nhc.get("cone_features") or []:
        if metro_hits_geometry(metro, feat.get("geometry")):
            pts, label = _score_nhc_cone(feat.get("properties") or {})
            nhc_cone_best = max(nhc_cone_best, pts)
            plain_zh, action_hint = translate_signal_hazsimp(
                "nhc_cone",
                label=label,
                points=pts,
                in_golden_window=True,
            )
            signals.append(
                {
                    "source": "nhc_cone",
                    "label": label,
                    "plain_zh": plain_zh,
                    "action_hint": action_hint,
                    "points": pts,
                    "in_golden_window": True,
                }
            )
    if nhc_cone_best > 0:
        stage_raw["day_2_5"] += nhc_cone_best

    nhc_dev_best = 0
    for feat in nhc.get("dev_7d_features") or []:
        if metro_hits_geometry(metro, feat.get("geometry")):
            props = feat.get("properties") or {}
            pts, label = _score_nhc_dev7d(props)
            pct = _parse_prob_pct(props)
            nhc_dev_best = max(nhc_dev_best, pts)
            plain_zh, action_hint = translate_signal_hazsimp(
                "nhc_dev_7d",
                label=label,
                prob_pct=pct,
                points=pts,
                in_golden_window=True,
            )
            signals.append(
                {
                    "source": "nhc_dev_7d",
                    "label": label,
                    "plain_zh": plain_zh,
                    "action_hint": action_hint,
                    "points": pts,
                    "in_golden_window": True,
                }
            )
    if nhc_dev_best > 0:
        stage_raw["day_3_7"] += nhc_dev_best

    # 3. CPC 3-7 Day
    cpc_3_7_best = 0
    for feat in raw_data.get("cpc_3_7") or []:
        if metro_hits_geometry(metro, feat.get("geometry")):
            pts, label = _score_cpc_3_7(feat.get("properties") or {})
            cpc_3_7_best = max(cpc_3_7_best, pts)
            plain_zh, action_hint = translate_signal_hazsimp(
                "cpc_3_7",
                label=label,
                points=pts,
                in_golden_window=True,
            )
            signals.append(
                {
                    "source": "cpc_3_7",
                    "label": label,
                    "plain_zh": plain_zh,
                    "action_hint": action_hint,
                    "points": pts,
                    "in_golden_window": True,
                }
            )
    if cpc_3_7_best > 0:
        stage_raw["day_3_7"] += cpc_3_7_best

    # 4. CPC 8-14 Day
    cpc_8_14_best = 0
    for feat in raw_data.get("cpc_8_14") or []:
        if metro_hits_geometry(metro, feat.get("geometry")):
            props = feat.get("properties") or {}
            label_text = str(props.get("label") or "Heavy Precipitation").strip()
            cpc_8_14_best = max(cpc_8_14_best, 15)
            plain_zh, action_hint = translate_signal_hazsimp(
                "cpc_8_14",
                label=label_text,
                points=15,
                in_golden_window=False,
            )
            signals.append(
                {
                    "source": "cpc_8_14",
                    "label": f"CPC 8-14天: {label_text}",
                    "plain_zh": plain_zh,
                    "action_hint": action_hint,
                    "points": 15,
                    "in_golden_window": False,
                }
            )
    if cpc_8_14_best > 0:
        stage_raw["day_8_14"] += cpc_8_14_best

    # 5. WPC 5-Day Significant River Flood
    river_best = 0
    for feat in raw_data.get("river_flood") or []:
        if metro_hits_geometry(metro, feat.get("geometry")):
            pts, label = _score_river_flood(feat.get("properties") or {})
            river_best = max(river_best, pts)
            plain_zh, action_hint = translate_signal_hazsimp(
                "river_flood",
                label=label,
                points=pts,
                in_golden_window=True,
            )
            signals.append(
                {
                    "source": "river_flood",
                    "label": label,
                    "plain_zh": plain_zh,
                    "action_hint": action_hint,
                    "points": pts,
                    "in_golden_window": True,
                }
            )
    if river_best > 0:
        stage_raw["day_3_7"] += river_best

    # 6. WPC 7-Day QPF
    max_qpf_7d_in = 0.0
    for feat in raw_data.get("wpc_qpf_7d") or []:
        if metro_hits_geometry(metro, feat.get("geometry")):
            props = feat.get("properties") or {}
            raw_qpf = props.get("qpf_inches", props.get("qpf", props.get("QPF", 0.0)))
            try:
                qpf_val = float(raw_qpf)
            except (TypeError, ValueError):
                qpf_val = 0.0
            if qpf_val > max_qpf_7d_in:
                max_qpf_7d_in = qpf_val
    max_qpf_7d_in = round(max_qpf_7d_in, 2)
    qpf_score = _score_qpf(max_qpf_7d_in)
    if qpf_score > 0:
        plain_zh, action_hint = translate_signal_hazsimp(
            "wpc_qpf_7d",
            qpf_inches=max_qpf_7d_in,
            points=qpf_score,
            in_golden_window=True,
        )
        signals.append(
            {
                "source": "wpc_qpf_7d",
                "label": f"WPC 7天累计雨量 {inches_to_dual_str(max_qpf_7d_in)}",
                "plain_zh": plain_zh,
                "action_hint": action_hint,
                "points": qpf_score,
                "in_golden_window": True,
            }
        )
        stage_raw["day_2_5"] += qpf_score

    # 7. NWS Alerts
    nws_best = 0
    has_flood_warning = False
    has_forward_alert = False
    seen_alerts: set[str] = set()
    for feat in raw_data.get("nws_alerts") or []:
        if metro_hits_geometry(metro, feat.get("geometry")):
            pts, event_name, is_tail_ev, is_fwd_ev = _score_nws_alert(feat.get("properties") or {})
            if pts <= 0:
                continue
            nws_best = max(nws_best, pts)
            if is_tail_ev:
                has_flood_warning = True
            if is_fwd_ev:
                has_forward_alert = True
            if event_name not in seen_alerts:
                seen_alerts.add(event_name)
                plain_zh, action_hint = translate_signal_hazsimp(
                    "nws_alerts",
                    event=event_name,
                    points=pts,
                    in_golden_window=is_fwd_ev,
                    is_tail_event=is_tail_ev,
                )
                signals.append(
                    {
                        "source": "nws_alerts",
                        "label": f"NWS {event_name}",
                        "plain_zh": plain_zh,
                        "action_hint": action_hint,
                        "points": pts,
                        "in_golden_window": is_fwd_ev,
                    }
                )
            if is_tail_ev or "warning" in event_name.lower():
                stage_raw["day_1"] = max(stage_raw["day_1"], float(pts))
            else:
                stage_raw["day_2_5"] += pts

    # Tail-only anti-burn check
    has_tail_signal = any(d < eff_golden_start for d in ero_hit_days) or has_flood_warning
    has_forward_signal = (
        any(d >= eff_golden_start for d in ero_hit_days)
        or nhc_cone_best > 0
        or nhc_dev_best > 0
        or cpc_3_7_best > 0
        or cpc_8_14_best > 0
        or river_best > 0
        or qpf_score > 0
        or has_forward_alert
    )
    tail_warning = bool(has_tail_signal and not has_forward_signal)

    raw_event_score = (
        ero_weighted_best
        + nhc_cone_best
        + nhc_dev_best
        + cpc_3_7_best
        + cpc_8_14_best
        + river_best
        + qpf_score
        + nws_best
    )

    has_tier1_severe = bool(
        any(sig.get("source") == "wpc_ero" and sig.get("dn", 0) >= 3 and sig.get("in_golden_window", True) for sig in signals)
        or nhc_cone_best >= 55
        or cpc_3_7_best >= 55
        or max_qpf_7d_in >= 5.0
        or nws_best >= 70
    )

    flood_factor = float(metro.get("flood_factor", 1.0))
    custom_weight = float(metro.get("custom_weight", 1.0))

    if raw_event_score > 0:
        effective_raw = raw_event_score * (0.55 if tail_warning else 1.0)
        score = min(100, round(effective_raw * flood_factor * custom_weight))
    else:
        score = 0

    stage_scores = {
        k: (min(100, round(v * flood_factor * custom_weight)) if v > 0 else 0.0)
        for k, v in stage_raw.items()
    }
    metro_stage_scores = {
        "day1": int(stage_scores["day_1"]),
        "day2_5": int(stage_scores["day_2_5"]),
        "day3_7": int(stage_scores["day_3_7"]),
        "day8_14": int(stage_scores["day_8_14"]),
    }

    region = str(metro.get("region") or "other")
    metro_result = {
        "id": metro["id"],
        "name_zh": metro["name_zh"],
        "name_en": metro["name_en"],
        "state": metro["state"],
        "region": region,
        "region_zh": REGION_LABELS_ZH.get(region, region),
        "lat": float(metro["lat"]),
        "lon": float(metro["lon"]),
        "pop_millions": float(metro["pop_millions"]),
        "score": score,
        "level": _level_from_score(score),
        "tail_warning": tail_warning,
        "max_qpf_7d_in": max_qpf_7d_in,
        "stage_scores": metro_stage_scores,
        "signals": signals,
        "_has_tier1_severe": has_tier1_severe,
    }

    return metro_result, stage_scores


def _build_timeline(
    evaluated_metros: list[dict[str, Any]],
    stage_scores_by_id: dict[str, dict[str, float]],
    lead_days: int,
    eff_golden_start: int,
    eff_golden_end: int,
) -> list[dict[str, Any]]:
    """Build the 4-stage timeline summary for frontend & briefings."""
    stage_defs = [
        (
            "day_1",
            "Day 1 · 临灾/已发生期",
            f"配送周期 {lead_days} 天：仅命中此窗谨防尾声空烧广告费",
        ),
        (
            "day_2_5",
            f"Day {eff_golden_start}–{eff_golden_end} · 黄金广告备货窗口",
            "防汛需求爆发且快递可赶在灾害前送达的核心放量窗口",
        ),
        (
            "day_3_7",
            "Day 3–7 · 河洪与热带中期窗",
            "CPC 洪涝倾向、显著河流洪水及热带扰动生成期",
        ),
        (
            "day_8_14",
            "Day 8–14 · 远期强降水雷达",
            "提前检查 FBA/WFS 补货与备货库存深度",
        ),
    ]

    timeline: list[dict[str, Any]] = []
    for stage_id, title, subtitle in stage_defs:
        hits: list[dict[str, Any]] = []
        for m in evaluated_metros:
            s = int(round(stage_scores_by_id[m["id"]][stage_id]))
            if s > 0:
                hits.append(
                    {
                        "id": m["id"],
                        "name_zh": m["name_zh"],
                        "state": m["state"],
                        "score": s,
                        "pop_millions": m["pop_millions"],
                    }
                )
        hits.sort(key=lambda x: (-x["score"], -x["pop_millions"]))
        max_risk = hits[0]["score"] if hits else 0
        level = _level_from_score(max_risk)
        if hits:
            names = "、".join(f"{h['name_zh']}({h['score']})" for h in hits[:3])
            summary = f"覆盖 {len(hits)} 个都市圈，最高风险 {max_risk}/100；重点关注 {names}。"
        else:
            summary = "该时间窗口暂无都市圈触发显著气象信号。"
        timeline.append(
            {
                "id": stage_id,
                "title": title,
                "subtitle": subtitle,
                "level": level,
                "max_risk": max_risk,
                "summary": summary,
                "top_metros": hits[:5],
            }
        )
    return timeline


def _build_highlights_and_brief(
    signal: dict[str, Any],
    evaluated_metros: list[dict[str, Any]],
    active_storms: list[dict[str, Any]],
    timeline: list[dict[str, Any]],
    profile: dict[str, Any],
) -> tuple[list[str], dict[str, Any]]:
    """Generate grounded Chinese NOAA highlights and fallback rule_brief."""
    affected = [m for m in evaluated_metros if m["score"] > 0]
    highlights: list[str] = []

    if active_storms:
        storm_desc = "、".join(
            f"{s['classification']} {s['name']}".strip() for s in active_storms[:3]
        )
        highlights.append(f"NHC 当前监测到 {len(active_storms)} 个活跃热带系统：{storm_desc}。")
    else:
        highlights.append("NHC 当前暂无活跃命名热带气旋。")

    if affected:
        top_names = "、".join(f"{m['name_zh']}({m['score']}分)" for m in affected[:4])
        highlights.append(
            f"全美共有 {len(affected)} 个核心都市圈命中风险信号，覆盖约 {signal['affected_pop_millions']:.1f}M 人口；高风险前列：{top_names}。"
        )
        max_qpf_metro = max(affected, key=lambda m: m["max_qpf_7d_in"])
        if max_qpf_metro["max_qpf_7d_in"] >= 2.0:
            highlights.append(
                f"WPC 7天累计降水量峰值出现在 {max_qpf_metro['name_zh']}，预计可达 {inches_to_dual_str(max_qpf_metro['max_qpf_7d_in'])}。"
            )
    else:
        highlights.append("45 个核心都市圈当前均未命中 NOAA 强降雨、洪涝或热带路径信号。")

    golden_stage = next((t for t in timeline if t["id"] == "day_2_5"), None)
    if golden_stage and golden_stage["max_risk"] > 0:
        highlights.append(
            f"黄金备货窗 ({golden_stage['title'].split('·')[0].strip()}) 最高风险 {golden_stage['max_risk']}/100，适合提前承接防汛应急搜索流量。"
        )
    elif signal["tail_only_warning"]:
        highlights.append("当前信号集中于 Day 1 临灾/已发生期，黄金备货窗口暂无新增风险，注意防止尾声广告空烧。")

    level = signal["level"]
    if level == "RED":
        headline = f"【红灯强警】全美广告指数 {signal['ad_index']}/100，{len(affected)} 个都市圈进入防汛爆发期"
    elif level == "YELLOW":
        headline = f"【黄灯预警】全美广告指数 {signal['ad_index']}/100，部分重点区域进入防汛蓄势窗口"
    elif signal["tail_only_warning"]:
        headline = f"【绿灯防烧钱提示】全美广告指数 {signal['ad_index']}/100，仅临灾尾声信号，不建议追高加投"
    else:
        headline = f"【绿灯常态】全美广告指数 {signal['ad_index']}/100，暂维持常规广告投放节奏"

    lead_days = int(profile.get("delivery_lead_days", 2))
    window_analysis = (
        f"按当前 {lead_days} 天妥投周期测算，{signal['peak_window']}。"
        + (
            " 仅命中临灾 Day 1 或现行 Flood Warning 的都市圈已自动降权标记 tail_warning，避免快递未送达先烧预算。"
            if any(m["tail_warning"] for m in affected)
            else ""
        )
    ).strip()

    # Cross-platform routing actions (National-budget SP vs Geo-targeted Ads/DSP)
    top_states = list(dict.fromkeys(m["state"] for m in affected[:6] if m.get("state")))[:4]
    top_city_names = "、".join(m["name_zh"] for m in affected[:3])
    geo_focus = (
        f"{'/'.join(top_states)} 等受灾州（{top_city_names}）"
        if top_states
        else "重点受灾州与都市圈"
    )

    if level == "RED":
        amazon_walmart_sp = (
            "Amazon SP / SB & Walmart SP（无原生州/邮编地域定向）：立即上调防汛核心词全站总预算 +50%–150% "
            "与 Top-of-Search 竞价加权，开启防汛应急词包，并紧急核查 FBA/WFS 区域仓现货深度与闭仓动态。"
        )
        google_meta_dsp = (
            f"Google Ads / Meta Ads / Walmart Display / Amazon DSP：精准地域定向 {geo_focus}，"
            "同步放量防汛应急素材；Google Smart Bidding (tCPA/tROAS) 直接上调预算与目标值，勿依赖无效 Bid Modifier。"
        )
    elif level == "YELLOW":
        amazon_walmart_sp = (
            "Amazon SP / SB & Walmart SP（无原生州/邮编地域定向）：提前 3–5 天小幅上调防汛核心词总预算 +15%–30%，"
            "测试 Top-of-Search 竞价并提前核查 FBA/WFS 区域仓库存与补货节奏。"
        )
        google_meta_dsp = (
            f"Google Ads / Meta Ads / Walmart Display / Amazon DSP：针对 {geo_focus} 开启地域定向预热，"
            "Google Smart Bidding (tCPA/tROAS) 直接调整预算与目标值而非无效的 Bid Modifier。"
        )
    elif signal["tail_only_warning"]:
        amazon_walmart_sp = (
            "Amazon SP / SB & Walmart SP（无原生地域定向）：当前仅临灾尾声信号，切勿加投全站预算或拉高 Top-of-Search 竞价，维持防守预算防空烧。"
        )
        google_meta_dsp = (
            f"Google Ads / Meta Ads / Walmart Display / Amazon DSP：暂停或收缩 {geo_focus} 临灾拉新广告，避免灾前无法妥投导致退单与空烧。"
        )
    else:
        amazon_walmart_sp = (
            "Amazon SP / SB & Walmart SP（无原生地域定向）：维持日常基础预算与常规竞价，按周例行检查 FBA/WFS 防汛类目库存即可。"
        )
        google_meta_dsp = (
            "Google Ads / Meta Ads / Walmart Display / Amazon DSP：暂无需开启洪涝专项地域定向，保持常规投放节奏。"
        )

    guardrails = profile.get("compliance_guardrails") or {}
    pg_rule = str(guardrails.get("price_gouging_rule") or _DEFAULT_PRICE_GOUGING_RULE).strip()
    fbm_guard = str(guardrails.get("fbm_lsr_guard") or _DEFAULT_FBM_LSR_GUARD).strip()
    if level in ("YELLOW", "RED"):
        risk_notes = f"{pg_rule} {fbm_guard}"
    else:
        risk_notes = f"常态合规备忘：{pg_rule} {fbm_guard}"

    rule_brief = {
        "headline": headline,
        "ad_action": signal["budget_hint"],
        "window_analysis": window_analysis,
        "risk_notes": risk_notes,
        "noaa_highlights": highlights,
        "platform_actions": {
            "amazon_walmart_sp": amazon_walmart_sp,
            "google_meta_dsp": google_meta_dsp,
        },
    }
    return highlights, rule_brief


def evaluate_weather_signals(
    raw_data: dict[str, Any],
    metros: list[dict[str, Any]],
    profile: dict[str, Any],
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Evaluate NOAA raw data against US metros and return scoring + ad decision payload."""
    _ = now_utc or datetime.now(timezone.utc)
    lead_days, eff_golden_start, eff_golden_end = _compute_golden_bounds(profile)

    evaluated_metros: list[dict[str, Any]] = []
    stage_scores_by_id: dict[str, dict[str, float]] = {}

    for metro in metros:
        m_res, st_scores = _evaluate_single_metro(
            metro,
            raw_data,
            eff_golden_start=eff_golden_start,
            eff_golden_end=eff_golden_end,
        )
        evaluated_metros.append(m_res)
        stage_scores_by_id[m_res["id"]] = st_scores

    evaluated_metros.sort(key=lambda m: (-m["score"], -m["pop_millions"]))

    active_metros = [m for m in evaluated_metros if m["score"] > 0]
    active_storms = _normalize_active_storms(raw_data)

    if not active_metros:
        ad_index = 0
        tail_only_warning = False
    else:
        tail_only_warning = all(m["tail_warning"] for m in active_metros)
        top_scores = sorted(
            [m["score"] * (0.7 if m["tail_warning"] else 1.0) for m in active_metros],
            reverse=True,
        )[:3]
        weights = [0.6, 0.25, 0.15][: len(top_scores)]
        peak_component = sum(s * w for s, w in zip(top_scores, weights)) / sum(weights)

        weighted_pop = 0.0
        for m in active_metros:
            is_golden = any(sig.get("in_golden_window") for sig in m["signals"])
            g_mult = 1.15 if is_golden else (0.6 if m["tail_warning"] else 0.5)
            weighted_pop += m["pop_millions"] * (m["score"] / 100.0) * g_mult
        pop_component = 100.0 * (1.0 - math.exp(-weighted_pop / 20.0))

        raw_index = 0.45 * peak_component + 0.55 * pop_component
        any_tier1_severe = any(m.get("_has_tier1_severe") for m in active_metros)
        if tail_only_warning:
            raw_index = min(raw_index, 28.0)
        elif not any_tier1_severe:
            raw_index = min(58.0, raw_index * 0.72)
        ad_index = max(0, min(100, round(raw_index)))

    for m in evaluated_metros:
        m.pop("_has_tier1_severe", None)

    level = _level_from_score(ad_index)
    affected_pop = round(sum(m["pop_millions"] for m in active_metros), 2)

    timeline = _build_timeline(
        evaluated_metros,
        stage_scores_by_id,
        lead_days=lead_days,
        eff_golden_start=eff_golden_start,
        eff_golden_end=eff_golden_end,
    )

    if not active_metros:
        peak_window = "未来 14 天暂无显著高危窗口"
    elif tail_only_warning:
        peak_window = "Day 1 临灾尾声（不建议新加投）"
    else:
        best_stage = max(timeline, key=lambda t: t["max_risk"])
        peak_window = best_stage["title"]

    budget_hints = profile.get("budget_hints") or {}
    budget_hint = str(budget_hints.get(level, ""))
    if tail_only_warning:
        budget_hint = "当前仅命中临灾尾声信号，快递大概率赶不上灾害峰值，请勿盲目追高加投，维持基础防守预算即可。"

    price_gouging_notice = ""
    if profile.get("enable_price_gouging_notice", True) and level in ("YELLOW", "RED"):
        price_gouging_notice = (
            "合规提醒：灾害预警期间切勿大幅涨价，保持历史稳定售价以防范 Amazon / Walmart 平台 Price Gouging 审核下架。"
        )

    signal = {
        "level": level,
        "label_zh": _SIGNAL_LABEL_ZH[level],
        "ad_index": ad_index,
        "affected_metro_count": len(active_metros),
        "affected_pop_millions": affected_pop,
        "active_storms_count": len(active_storms),
        "peak_window": peak_window,
        "tail_only_warning": tail_only_warning,
        "budget_hint": budget_hint,
        "price_gouging_notice": price_gouging_notice,
    }

    noaa_highlights, rule_brief = _build_highlights_and_brief(
        signal,
        evaluated_metros,
        active_storms,
        timeline,
        profile,
    )

    return {
        "signal": signal,
        "timeline": timeline,
        "metros": evaluated_metros,
        "active_storms": active_storms,
        "noaa_highlights": noaa_highlights,
        "rule_brief": rule_brief,
    }
