"""Multi-provider SMTP configuration, Strategy A alert debouncing, and 5-Second Decision email rendering."""

from __future__ import annotations

import html
import os
import smtplib
from datetime import datetime, timedelta, timezone
from email.header import Header
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr
from typing import Any, Mapping

from src.config.settings import EMAIL_COOLDOWN_HOURS, REGION_LABELS_ZH, SMTP_PRESETS

LEVEL_RANK = {
    "GREEN": 0,
    "YELLOW": 1,
    "RED": 2,
}

LEVEL_STYLES = {
    "RED": {
        "label_zh": "红色警报 · 高优加投窗口",
        "short_zh": "红灯",
        "emoji": "🔴",
        "bg": "#DC2626",
        "soft_bg": "#FEF2F2",
        "border": "#FECACA",
        "text": "#991B1B",
        "pill_bg": "#FEE2E2",
    },
    "YELLOW": {
        "label_zh": "黄色关注 · 备货预热窗口",
        "short_zh": "黄灯",
        "emoji": "🟡",
        "bg": "#D97706",
        "soft_bg": "#FFFBEB",
        "border": "#FDE68A",
        "text": "#92400E",
        "pill_bg": "#FEF3C7",
    },
    "GREEN": {
        "label_zh": "绿灯平稳 · 常态监控",
        "short_zh": "绿灯",
        "emoji": "🟢",
        "bg": "#16A34A",
        "soft_bg": "#F0FDF4",
        "border": "#BBF7D0",
        "text": "#166534",
        "pill_bg": "#DCFCE7",
    },
}

REGION_SHORT_ZH = {
    "gulf_southeast": "东南/墨湾",
    "northeast": "东北部",
    "west_coast": "西海岸",
    "midwest_river": "中西部",
    "other": "西部内陆",
}

REASON_LABELS_ZH = {
    "forced": "手动强制触发测试",
    "escalated": "信号等级升级触发",
    "deescalated": "风险解除 / 信号回调通知",
    "new_major_metro": "新增 300万+ 人口核心都市圈进入预警",
    "cooldown_refresh": "持续预警满 24 小时周期刷新",
    "debounced": "防抖静默（同级且无新核心大城）",
    "green_quiet": "持续绿灯静默",
}


def resolve_smtp_config(env: Mapping[str, str] | None = None) -> dict[str, Any]:
    """Resolve SMTP host, port, SSL/STARTTLS, and credentials from environment mapping."""
    source = os.environ if env is None else env
    provider = (source.get("SMTP_PROVIDER") or "").strip().lower()
    preset = SMTP_PRESETS.get(provider, {})

    host = (source.get("SMTP_HOST") or "").strip() or str(preset.get("host") or "")

    raw_port = (source.get("SMTP_PORT") or "").strip()
    if raw_port:
        try:
            port: int | None = int(raw_port)
        except ValueError:
            port = preset.get("port")
        use_ssl = port == 465 if port is not None else bool(preset.get("use_ssl", False))
    else:
        port = preset.get("port")
        if port is not None and "use_ssl" in preset:
            use_ssl = bool(preset["use_ssl"])
        else:
            use_ssl = port == 465

    user = (source.get("SMTP_USER") or "").strip()
    password = (source.get("SMTP_PASS") or "").strip()
    mail_from = (source.get("MAIL_FROM") or "").strip() or user
    raw_to = source.get("MAIL_TO") or ""
    mail_to = [addr.strip() for addr in raw_to.split(",") if addr.strip()]

    return {
        "provider": provider,
        "host": host,
        "port": port,
        "use_ssl": use_ssl,
        "user": user,
        "password": password,
        "mail_from": mail_from,
        "mail_to": mail_to,
    }


def is_smtp_configured(cfg: Mapping[str, Any]) -> bool:
    """Return True if resolved SMTP configuration contains all required fields."""
    return bool(
        cfg.get("host")
        and cfg.get("port")
        and cfg.get("user")
        and cfg.get("password")
        and cfg.get("mail_to")
    )


def _parse_utc_iso(value: str | None) -> datetime | None:
    """Parse an ISO-8601 timestamp string into a UTC-aware datetime, or None if invalid."""
    if not value or not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _extract_major_affected_ids(latest_doc: dict[str, Any]) -> list[str]:
    """Return identifiers of currently affected metros with score > 0 and pop >= 3.0M."""
    ids: list[str] = []
    for metro in latest_doc.get("metros") or []:
        if not isinstance(metro, dict):
            continue
        score = float(metro.get("score") or 0)
        pop = float(metro.get("pop_millions") or 0)
        if score > 0 and pop >= 3.0:
            key = metro.get("id") or metro.get("name_en") or metro.get("name_zh")
            if key:
                ids.append(str(key))
    return ids


def should_send_email(
    latest_doc: dict[str, Any],
    prev_state: dict[str, Any],
    force: bool = False,
    now_utc: datetime | None = None,
) -> tuple[bool, str]:
    """Evaluate Strategy A alert debouncing state machine."""
    if force:
        return True, "forced"

    prev_level = str((prev_state or {}).get("last_level") or "GREEN").upper()
    curr_level = str(((latest_doc.get("signal") or {}).get("level")) or "GREEN").upper()

    prev_rank = LEVEL_RANK.get(prev_level, 0)
    curr_rank = LEVEL_RANK.get(curr_level, 0)

    if curr_rank > prev_rank:
        return True, "escalated"

    if curr_level == "GREEN":
        if prev_rank > 0:
            return True, "deescalated"
        return False, "green_quiet"

    prev_top = {str(item) for item in ((prev_state or {}).get("last_top_metros") or []) if item}
    current_major_ids = _extract_major_affected_ids(latest_doc)
    if any(metro_id not in prev_top for metro_id in current_major_ids):
        return True, "new_major_metro"

    current_time = now_utc or datetime.now(timezone.utc)
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=timezone.utc)
    else:
        current_time = current_time.astimezone(timezone.utc)

    last_email_dt = _parse_utc_iso((prev_state or {}).get("last_email_at"))
    if last_email_dt is None or (current_time - last_email_dt) >= timedelta(hours=EMAIL_COOLDOWN_HOURS):
        return True, "cooldown_refresh"

    return False, "debounced"


def _get_top_metros_for_display(latest_doc: dict[str, Any], limit: int = 8) -> list[dict[str, Any]]:
    """Return sorted affected metros for email cards and notifications."""
    affected = [
        m
        for m in (latest_doc.get("metros") or [])
        if isinstance(m, dict) and float(m.get("score") or 0) > 0
    ]
    affected.sort(
        key=lambda m: (float(m.get("score") or 0), float(m.get("pop_millions") or 0)),
        reverse=True,
    )
    return affected[:limit]


def _short_city_name(name: str) -> str:
    """Compact Chinese metro name for 45-char lock-screen subjects."""
    text = str(name or "").strip()
    for suffix in ("大都会区", "都市圈", "城市群"):
        if text.endswith(suffix):
            text = text[: -len(suffix)]
    if "-" in text:
        text = text.split("-", 1)[0]
    if "、" in text:
        text = text.split("、", 1)[0]
    return text.strip() or "全美"


def _metro_level(metro: dict[str, Any]) -> str:
    raw = str(metro.get("level") or "").upper()
    if raw in LEVEL_STYLES:
        return raw
    score = float(metro.get("score") or 0)
    if score >= 60:
        return "RED"
    if score >= 30:
        return "YELLOW"
    return "GREEN"


def _format_reasons(metro: dict[str, Any]) -> str:
    """Format human-friendly Chinese signal descriptions (plain_zh fallback to label/reasons)."""
    signals = metro.get("signals")
    if isinstance(signals, list) and signals:
        parts: list[str] = []
        seen: set[str] = set()
        for sig in signals:
            if not isinstance(sig, dict):
                continue
            plain = str(sig.get("plain_zh") or "").strip()
            label = str(sig.get("label") or "").strip()
            if plain:
                item = plain
            elif label:
                item = label
            else:
                src = str(sig.get("source") or "NOAA").strip()
                sev = str(sig.get("severity") or sig.get("detail") or "").strip()
                item = f"{src}({sev})" if sev else src
            if item and item not in seen:
                seen.add(item)
                parts.append(item)
        if parts:
            return "；".join(parts)

    reasons = metro.get("reasons") or metro.get("triggers")
    if isinstance(reasons, list) and reasons:
        cleaned = [str(r).strip() for r in reasons if str(r).strip()]
        if cleaned:
            return "；".join(cleaned)
    if isinstance(reasons, str) and reasons.strip():
        return reasons.strip()
    return "气象信号叠加"


def _source_label(source: str | None) -> str:
    mapping = {
        "gemini": "Gemini AI 商业解读",
        "gemini_ai": "Gemini AI 商业解读",
        "rules_only": "规则引擎简报（未配置 AI Key）",
        "rules_fallback": "规则引擎兜底简报（AI 降级）",
    }
    return mapping.get(str(source or ""), "规则引擎简报")


def _normalize_diff_item(item: Any, metro_lookup: Mapping[str, dict[str, Any]]) -> dict[str, Any]:
    """Normalize a diff metro entry into a consistent dictionary."""
    if isinstance(item, dict):
        mid = str(item.get("id") or item.get("metro_id") or "")
        ref = metro_lookup.get(mid, {})
        name_zh = str(item.get("name_zh") or ref.get("name_zh") or item.get("name_en") or mid or "-")
        state = str(item.get("state") or ref.get("state") or "")
        score = int(round(float(item.get("score") if item.get("score") is not None else (ref.get("score") or 0))))
        prev_score = int(round(float(item.get("prev_score") or 0)))
        delta_val = item.get("delta")
        if delta_val is None:
            delta_val = score - prev_score
        return {
            "id": mid,
            "name_zh": name_zh,
            "state": state,
            "score": score,
            "prev_score": prev_score,
            "delta": int(round(float(delta_val))),
            "pop_millions": float(item.get("pop_millions") or ref.get("pop_millions") or 0),
        }
    mid = str(item)
    ref = metro_lookup.get(mid, {})
    score = int(round(float(ref.get("score") or 0)))
    return {
        "id": mid,
        "name_zh": str(ref.get("name_zh") or ref.get("name_en") or mid),
        "state": str(ref.get("state") or ""),
        "score": score,
        "prev_score": 0,
        "delta": score,
        "pop_millions": float(ref.get("pop_millions") or 0),
    }


def resolve_diff(
    latest_doc: dict[str, Any],
    prev_state: dict[str, Any] | None = None,
    diff: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Resolve or compute a clean 4-quadrant diff without creating circular imports."""
    signal = latest_doc.get("signal") or {}
    curr_level = str(signal.get("level") or "GREEN").upper()
    curr_ad_index = int(signal.get("ad_index") or 0)
    metros = [m for m in (latest_doc.get("metros") or []) if isinstance(m, dict)]
    metro_lookup = {
        str(m.get("id") or m.get("name_en") or m.get("name_zh")): m
        for m in metros
        if m.get("id") or m.get("name_en") or m.get("name_zh")
    }

    raw_diff: dict[str, Any] | None = None
    if isinstance(diff, dict):
        raw_diff = diff
    elif isinstance(latest_doc.get("diff"), dict) and latest_doc.get("diff"):
        raw_diff = latest_doc["diff"]

    if raw_diff is not None:
        has_prev = bool(raw_diff.get("has_prev", True))
        raw_delta = raw_diff.get("ad_index_delta")
        if raw_delta is None and "delta_ad_index" in raw_diff:
            raw_delta = raw_diff.get("delta_ad_index")
        ad_index_delta = int(round(float(raw_delta))) if raw_delta is not None else None

        newly_raw = raw_diff.get("newly_entered") or raw_diff.get("new_metros") or []
        escalated_raw = raw_diff.get("escalated") or raw_diff.get("worsened") or []
        cooled_raw = raw_diff.get("cooled_down") or raw_diff.get("improved") or raw_diff.get("exited") or []

        newly_entered = [_normalize_diff_item(x, metro_lookup) for x in newly_raw]
        escalated = [_normalize_diff_item(x, metro_lookup) for x in escalated_raw]
        cooled_down = [_normalize_diff_item(x, metro_lookup) for x in cooled_raw]

        metro_deltas: dict[str, int] = {}
        raw_md = raw_diff.get("metro_deltas") or raw_diff.get("score_deltas") or {}
        if isinstance(raw_md, dict):
            for k, v in raw_md.items():
                if v is not None:
                    metro_deltas[str(k)] = int(round(float(v)))
        for bucket in (newly_entered, escalated, cooled_down):
            for entry in bucket:
                if entry["id"] and entry["id"] not in metro_deltas:
                    metro_deltas[entry["id"]] = entry["delta"]

        prev_ad_index = raw_diff.get("prev_ad_index")
        if prev_ad_index is None and ad_index_delta is not None:
            prev_ad_index = curr_ad_index - ad_index_delta

        return {
            "has_prev": has_prev,
            "prev_level": str(raw_diff.get("prev_level") or "").upper() or None,
            "curr_level": curr_level,
            "prev_ad_index": int(prev_ad_index) if prev_ad_index is not None else None,
            "ad_index_delta": ad_index_delta,
            "newly_entered": newly_entered,
            "escalated": escalated,
            "cooled_down": cooled_down,
            "metro_deltas": metro_deltas,
        }

    # Compute diff directly from prev_state if provided
    if not isinstance(prev_state, dict) or not prev_state:
        return {
            "has_prev": False,
            "prev_level": None,
            "curr_level": curr_level,
            "prev_ad_index": None,
            "ad_index_delta": None,
            "newly_entered": [],
            "escalated": [],
            "cooled_down": [],
            "metro_deltas": {},
        }

    has_prev = bool(
        prev_state.get("last_run_utc")
        or prev_state.get("last_email_at")
        or prev_state.get("last_metro_scores")
        or prev_state.get("last_top_metros")
        or (prev_state.get("last_ad_index") is not None and int(prev_state.get("last_ad_index") or 0) > 0)
        or str(prev_state.get("last_level") or "GREEN").upper() != "GREEN"
    )
    if not has_prev:
        return {
            "has_prev": False,
            "prev_level": None,
            "curr_level": curr_level,
            "prev_ad_index": None,
            "ad_index_delta": None,
            "newly_entered": [],
            "escalated": [],
            "cooled_down": [],
            "metro_deltas": {},
        }

    prev_level = str(prev_state.get("last_level") or "GREEN").upper()
    prev_ad_index = int(prev_state.get("last_ad_index") or 0)
    ad_index_delta = curr_ad_index - prev_ad_index

    raw_prev_scores = prev_state.get("last_metro_scores")
    prev_scores: dict[str, int] = {}
    prev_meta: dict[str, dict[str, Any]] = {}
    if isinstance(raw_prev_scores, dict) and raw_prev_scores:
        for mid, val in raw_prev_scores.items():
            key = str(mid)
            if isinstance(val, dict):
                prev_scores[key] = int(round(float(val.get("score") or 0)))
                prev_meta[key] = val
            else:
                prev_scores[key] = int(round(float(val or 0)))

    prev_top_set = {str(x) for x in (prev_state.get("last_top_metros") or []) if x}
    has_score_map = bool(prev_scores)

    newly_entered: list[dict[str, Any]] = []
    escalated: list[dict[str, Any]] = []
    cooled_down: list[dict[str, Any]] = []
    metro_deltas: dict[str, int] = {}

    seen_ids: set[str] = set()
    for metro in metros:
        mid = str(metro.get("id") or metro.get("name_en") or metro.get("name_zh") or "")
        if not mid:
            continue
        seen_ids.add(mid)
        curr_score = int(round(float(metro.get("score") or 0)))
        name_zh = str(metro.get("name_zh") or metro.get("name_en") or mid)
        state = str(metro.get("state") or "")
        pop = float(metro.get("pop_millions") or 0)

        if has_score_map:
            prev_score = prev_scores.get(mid, 0)
            delta = curr_score - prev_score
            if delta != 0:
                metro_deltas[mid] = delta
            entry = {
                "id": mid,
                "name_zh": name_zh,
                "state": state,
                "score": curr_score,
                "prev_score": prev_score,
                "delta": delta,
                "pop_millions": pop,
            }
            if prev_score <= 0 < curr_score:
                newly_entered.append(entry)
            elif prev_score > 0 and curr_score > prev_score:
                escalated.append(entry)
            elif prev_score > 0 and curr_score < prev_score:
                cooled_down.append(entry)
        else:
            was_affected = mid in prev_top_set
            if not was_affected and curr_score > 0:
                metro_deltas[mid] = curr_score
                newly_entered.append(
                    {
                        "id": mid,
                        "name_zh": name_zh,
                        "state": state,
                        "score": curr_score,
                        "prev_score": 0,
                        "delta": curr_score,
                        "pop_millions": pop,
                    }
                )
            elif was_affected and curr_score <= 0:
                cooled_down.append(
                    {
                        "id": mid,
                        "name_zh": name_zh,
                        "state": state,
                        "score": 0,
                        "prev_score": 30,
                        "delta": -30,
                        "pop_millions": pop,
                    }
                )

    # Check previously tracked metros that dropped out of latest_doc entirely
    if has_score_map:
        for mid, prev_score in prev_scores.items():
            if mid not in seen_ids and prev_score > 0:
                meta = prev_meta.get(mid, {})
                cooled_down.append(
                    {
                        "id": mid,
                        "name_zh": str(meta.get("name_zh") or mid),
                        "state": str(meta.get("state") or ""),
                        "score": 0,
                        "prev_score": prev_score,
                        "delta": -prev_score,
                        "pop_millions": float(meta.get("pop_millions") or 0),
                    }
                )
    else:
        for mid in prev_top_set:
            if mid not in seen_ids:
                cooled_down.append(
                    {
                        "id": mid,
                        "name_zh": mid,
                        "state": "",
                        "score": 0,
                        "prev_score": 30,
                        "delta": -30,
                        "pop_millions": 0.0,
                    }
                )

    newly_entered.sort(key=lambda x: (x["score"], x["pop_millions"]), reverse=True)
    escalated.sort(key=lambda x: (x["delta"], x["score"]), reverse=True)
    cooled_down.sort(key=lambda x: (abs(x["delta"]), x["prev_score"]), reverse=True)

    return {
        "has_prev": True,
        "prev_level": prev_level,
        "curr_level": curr_level,
        "prev_ad_index": prev_ad_index,
        "ad_index_delta": ad_index_delta,
        "newly_entered": newly_entered,
        "escalated": escalated,
        "cooled_down": cooled_down,
        "metro_deltas": metro_deltas,
    }


def _format_delta_paren(delta: int | None) -> str:
    if delta is None or delta == 0:
        return ""
    if delta > 0:
        return f"(↑+{delta})"
    return f"(↓-{abs(delta)})"


def _format_delta_arrow(delta: int | None) -> str:
    if delta is None or delta == 0:
        return ""
    if delta > 0:
        return f"▲+{delta}"
    return f"▼-{abs(delta)}"


def _get_summary_counts(latest_doc: dict[str, Any]) -> tuple[int, float]:
    summary = latest_doc.get("summary") or {}
    affected_count = summary.get("affected_metros_count")
    affected_pop = summary.get("affected_pop_millions")
    affected_list = [
        m
        for m in (latest_doc.get("metros") or [])
        if isinstance(m, dict) and float(m.get("score") or 0) > 0
    ]
    if affected_count is None:
        affected_count = len(affected_list)
    if affected_pop is None:
        affected_pop = round(sum(float(m.get("pop_millions") or 0) for m in affected_list), 1)
    return int(affected_count), float(affected_pop)


def _format_source_health_badge(latest_doc: dict[str, Any]) -> tuple[str, bool]:
    """Summarize NOAA source_health array into a concise footer status string."""
    health = latest_doc.get("source_health")
    if not isinstance(health, list) or not health:
        return "NOAA / NWS / NHC / WPC / CPC 官方数据源", True
    total = len(health)
    ok_count = sum(1 for item in health if isinstance(item, dict) and item.get("ok") is True)
    if ok_count == total:
        return f"NOAA 官方源 {ok_count}/{total} 正常", True
    degraded = total - ok_count
    return f"NOAA 官方源 {ok_count}/{total} 正常（{degraded}项降级）", False


def _build_subject(
    latest_doc: dict[str, Any],
    reason: str,
    diff: dict[str, Any] | None = None,
) -> str:
    """Build 45-char mobile lock-screen subject with zero double brackets."""
    signal = latest_doc.get("signal") or {}
    # Read brief with fallback to ai_brief (never leave brief unread)
    _brief = latest_doc.get("brief") or latest_doc.get("ai_brief") or {}
    level = str(signal.get("level") or "GREEN").upper()
    ad_index = int(signal.get("ad_index") or 0)
    resolved = resolve_diff(latest_doc, diff=diff)
    delta_str = _format_delta_paren(resolved.get("ad_index_delta"))

    affected_count, _ = _get_summary_counts(latest_doc)
    top_metros = _get_top_metros_for_display(latest_doc, limit=3)
    top_city = _short_city_name(
        top_metros[0].get("name_zh") or top_metros[0].get("name_en") or ""
    ) if top_metros else "全美"

    if affected_count > 1 and top_metros:
        city_scope = f"{top_city}等{affected_count}城"
    elif affected_count == 1 and top_metros:
        city_scope = top_city
    else:
        city_scope = "全美雷达"

    if reason == "escalated":
        if level == "RED":
            subject = f"🔴红灯升级 {city_scope}·指数{ad_index}{delta_str} 黄金窗加投"
        elif level == "YELLOW":
            subject = f"🟡黄灯升级 {city_scope}·指数{ad_index}{delta_str} 备货预热"
        else:
            subject = f"🟢信号更新 {city_scope}·指数{ad_index}{delta_str} 关注变化"
    elif reason == "new_major_metro":
        new_items = resolved.get("newly_entered") or []
        major_city = top_city
        if new_items:
            major_city = _short_city_name(new_items[0].get("name_zh") or top_city)
        subject = f"🟠新增大城 {major_city}入警·指数{ad_index}{delta_str} 备货预热"
    elif reason == "cooldown_refresh":
        if level == "RED":
            subject = f"🔴持续红灯 {affected_count}城受影响·指数{ad_index}{delta_str} 维持节奏"
        else:
            subject = f"🟡持续预警 {affected_count}城受影响·指数{ad_index}{delta_str} 维持节奏"
    elif reason == "deescalated":
        subject = f"🟢风险解除 全美退回绿灯·指数{ad_index}{delta_str} 回调防汛预算"
    elif reason == "forced":
        if level == "RED":
            subject = f"[测试] 🔴红灯 {city_scope}·指数{ad_index}{delta_str} 黄金窗加投"
        elif level == "YELLOW":
            subject = f"[测试] 🟡黄灯 {city_scope}·指数{ad_index}{delta_str} 备货预热"
        else:
            subject = f"[测试] 🟢绿灯 全美平稳·指数{ad_index}{delta_str} 常态监控"
    else:
        style = LEVEL_STYLES.get(level, LEVEL_STYLES["GREEN"])
        headline = str(_brief.get("headline") or signal.get("headline") or "气象监测简报").strip()
        subject = f"{style['emoji']}{style['short_zh']} 指数{ad_index}{delta_str} {headline}"

    # Strip any accidental double brackets and enforce <= 45 chars for mobile lock-screen
    for bad in ("【【", "】】", "[[", "]]"):
        subject = subject.replace(bad, "")
    if len(subject) > 45:
        subject = subject[:44].rstrip() + "…"
    return subject


def _build_preheader(
    latest_doc: dict[str, Any],
    reason: str,
    resolved_diff: dict[str, Any],
) -> str:
    """Build concise inbox preview text combining Diff and top action."""
    signal = latest_doc.get("signal") or {}
    brief = latest_doc.get("brief") or latest_doc.get("ai_brief") or {}
    ad_index = int(signal.get("ad_index") or 0)
    delta_str = _format_delta_paren(resolved_diff.get("ad_index_delta"))
    parts: list[str] = [f"指数{ad_index}/100{delta_str}"]
    if resolved_diff.get("has_prev"):
        n_new = len(resolved_diff.get("newly_entered") or [])
        n_esc = len(resolved_diff.get("escalated") or [])
        n_cool = len(resolved_diff.get("cooled_down") or [])
        diff_bits = []
        if n_new:
            diff_bits.append(f"新入{n_new}城")
        if n_esc:
            diff_bits.append(f"升级{n_esc}城")
        if n_cool:
            diff_bits.append(f"降温{n_cool}城可回调预算")
        if diff_bits:
            parts.append("·".join(diff_bits))
    if reason == "deescalated":
        parts.append("风险解除，建议回调防汛应急广告预算")
    else:
        headline = str(brief.get("headline") or signal.get("headline") or "").strip()
        if headline:
            parts.append(headline)
    return " | ".join(parts)[:140]


def _render_bulletproof_cta(clean_url: str, label: str = "打开浏览器交互看板 →") -> str:
    """Render Outlook VML + cross-client bulletproof table CTA button (>=44px height)."""
    if not clean_url:
        return ""
    esc_url = html.escape(clean_url, quote=True)
    esc_label = html.escape(label)
    return (
        '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" '
        'style="margin-top:14px;">'
        "<tr>"
        '<td align="center" style="padding:2px 0;">'
        "<!--[if mso]>"
        f'<v:roundrect xmlns:v="urn:schemas-microsoft-com:vml" xmlns:w="urn:schemas-microsoft-com:office:word" '
        f'href="{esc_url}" style="height:46px;v-text-anchor:middle;width:260px;" arcsize="14%" '
        'strokecolor="#0F172A" fillcolor="#0F172A">'
        "<w:anchorlock/>"
        f'<center style="color:#FFFFFF;font-family:\'Microsoft YaHei\',sans-serif;font-size:15px;font-weight:bold;">'
        f"{esc_label}</center>"
        "</v:roundrect>"
        "<![endif]-->"
        "<!--[if !mso]><!-- -->"
        '<table role="presentation" cellspacing="0" cellpadding="0" border="0">'
        "<tr>"
        '<td align="center" bgcolor="#0F172A" '
        'style="background-color:#0F172A;border-radius:8px;">'
        f'<a href="{esc_url}" target="_blank" '
        'style="display:inline-block;min-height:46px;line-height:46px;padding:0 26px;'
        'background-color:#0F172A;color:#FFFFFF;text-decoration:none;border-radius:8px;'
        'font-size:15px;font-weight:700;mso-hide:all;">'
        f"{esc_label}</a>"
        "</td>"
        "</tr>"
        "</table>"
        "<!--<![endif]-->"
        "</td>"
        "</tr>"
        "</table>"
    )


def _format_diff_chips_html(items: list[dict[str, Any]], empty_text: str, mode: str) -> str:
    """Render concise HTML list inside one Diff quadrant."""
    if not items:
        return f'<div style="font-size:13px;color:#64748B;line-height:1.5;">{html.escape(empty_text)}</div>'
    lines: list[str] = []
    for item in items[:4]:
        name = html.escape(_short_city_name(item.get("name_zh") or item.get("id") or "-"))
        state = html.escape(str(item.get("state") or ""))
        loc = f"{name}({state})" if state else name
        score = int(item.get("score") or 0)
        prev_score = int(item.get("prev_score") or 0)
        delta = int(item.get("delta") or 0)
        if mode == "new":
            lines.append(
                f'<div style="font-size:13px;color:#0F172A;line-height:1.55;">'
                f"• <strong>{loc}</strong> {score}分</div>"
            )
        elif mode == "esc":
            lines.append(
                f'<div style="font-size:13px;color:#991B1B;line-height:1.55;">'
                f"• <strong>{loc}</strong> {prev_score}→{score}分 (▲+{abs(delta)})</div>"
            )
        else:
            suffix = "已清零" if score == 0 else f"{prev_score}→{score}分"
            lines.append(
                f'<div style="font-size:13px;color:#166534;line-height:1.55;">'
                f"• <strong>{loc}</strong> {suffix} (▼-{abs(delta)})</div>"
            )
    if len(items) > 4:
        lines.append(
            f'<div style="font-size:12px;color:#64748B;">…另有 {len(items) - 4} 城</div>'
        )
    return "".join(lines)


def _render_diff_quadrant_html(resolved_diff: dict[str, Any], reason: str) -> str:
    """Render Layer 2: 4-Quadrant Diff block when previous snapshot exists."""
    if not resolved_diff.get("has_prev"):
        return ""
    prev_level = resolved_diff.get("prev_level") or "-"
    curr_level = resolved_diff.get("curr_level") or "-"
    prev_idx = resolved_diff.get("prev_ad_index")
    delta = resolved_diff.get("ad_index_delta")
    delta_arrow = _format_delta_arrow(delta) or "持平 (0)"
    delta_color = "#DC2626" if (delta or 0) > 0 else ("#16A34A" if (delta or 0) < 0 else "#475569")

    new_html = _format_diff_chips_html(resolved_diff.get("newly_entered") or [], "无新入雷达都市圈", "new")
    esc_html = _format_diff_chips_html(resolved_diff.get("escalated") or [], "无风险升级都市圈", "esc")
    cool_html = _format_diff_chips_html(
        resolved_diff.get("cooled_down") or [],
        "暂无显著降温都市圈",
        "cool",
    )
    cool_tip = (
        '<div style="margin-top:4px;font-size:12px;color:#15803D;font-weight:600;">'
        "提示：降温区域可回调防汛预算防空烧</div>"
        if resolved_diff.get("cooled_down")
        else ""
    )

    prev_idx_str = f"{prev_idx}" if prev_idx is not None else "-"
    reason_zh = REASON_LABELS_ZH.get(reason, reason)

    return f"""
        <tr>
          <td bgcolor="#FFFFFF" style="padding:16px 18px 6px 18px;background-color:#FFFFFF;">
            <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0"
                   bgcolor="#F8FAFC" style="background-color:#F8FAFC;border:1px solid #CBD5E1;border-radius:8px;">
              <tr>
                <td colspan="2" bgcolor="#F1F5F9"
                    style="padding:10px 14px;background-color:#F1F5F9;border-bottom:1px solid #CBD5E1;
                           font-size:14px;font-weight:700;color:#0F172A;">
                  较上次通报变化 (4-Quadrant Diff)
                  <span style="font-size:13px;font-weight:700;color:{delta_color};margin-left:8px;">
                    指数 {html.escape(delta_arrow)}
                  </span>
                </td>
              </tr>
              <tr>
                <td width="50%" valign="top" bgcolor="#FFFFFF"
                    style="padding:10px 12px;background-color:#FFFFFF;border-right:1px solid #E2E8F0;border-bottom:1px solid #E2E8F0;">
                  <div style="font-size:13px;font-weight:700;color:#B45309;margin-bottom:4px;">🆕 新入雷达</div>
                  {new_html}
                </td>
                <td width="50%" valign="top" bgcolor="#FFFFFF"
                    style="padding:10px 12px;background-color:#FFFFFF;border-bottom:1px solid #E2E8F0;">
                  <div style="font-size:13px;font-weight:700;color:#B91C1C;margin-bottom:4px;">🔺 风险升级</div>
                  {esc_html}
                </td>
              </tr>
              <tr>
                <td width="50%" valign="top" bgcolor="#F0FDF4"
                    style="padding:10px 12px;background-color:#F0FDF4;border-right:1px solid #E2E8F0;">
                  <div style="font-size:13px;font-weight:700;color:#15803D;margin-bottom:4px;">⬇️ 已降温可回调预算</div>
                  {cool_html}
                  {cool_tip}
                </td>
                <td width="50%" valign="top" bgcolor="#F8FAFC"
                    style="padding:10px 12px;background-color:#F8FAFC;">
                  <div style="font-size:13px;font-weight:700;color:#334155;margin-bottom:4px;">📊 状态与触发摘要</div>
                  <div style="font-size:13px;color:#334155;line-height:1.55;">
                    等级：{html.escape(prev_level)} → <strong>{html.escape(curr_level)}</strong><br/>
                    上次指数：{html.escape(prev_idx_str)}<br/>
                    触发：{html.escape(reason_zh)}
                  </div>
                </td>
              </tr>
            </table>
          </td>
        </tr>"""


def _render_metro_cards_html(
    top_metros: list[dict[str, Any]],
    metro_deltas: Mapping[str, int],
) -> str:
    """Render Layer 3: Mobile-friendly 2-row metro cards (zero wide multi-column tables)."""
    if not top_metros:
        return (
            '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" '
            'bgcolor="#F8FAFC" style="background-color:#F8FAFC;border:1px solid #E2E8F0;border-radius:8px;">'
            '<tr><td style="padding:14px;font-size:14px;color:#475569;line-height:1.6;">'
            "当前监测的 45 个美国核心都市圈均处于低风险状态，暂无高风险洪涝或热带风暴覆盖。"
            "</td></tr></table>"
        )

    cards: list[str] = []
    for metro in top_metros:
        mid = str(metro.get("id") or metro.get("name_en") or metro.get("name_zh") or "")
        m_level = _metro_level(metro)
        m_style = LEVEL_STYLES.get(m_level, LEVEL_STYLES["GREEN"])
        score_val = int(round(float(metro.get("score") or 0)))
        pop_val = float(metro.get("pop_millions") or 0)
        metro_name = str(metro.get("name_zh") or metro.get("name_en") or mid or "-")
        state_code = str(metro.get("state") or "-")
        region_key = str(metro.get("region") or "")
        region_short = REGION_SHORT_ZH.get(region_key) or REGION_LABELS_ZH.get(region_key, region_key or "美国")

        delta_val = metro_deltas.get(mid)
        delta_txt = _format_delta_arrow(delta_val)
        badge_parts = [f"{m_style['short_zh']} {score_val}分"]
        if delta_txt:
            badge_parts.append(delta_txt)
        badge_label = " ".join(badge_parts)

        reasons_text = _format_reasons(metro)

        cards.append(
            '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" '
            'bgcolor="#FFFFFF" style="margin-bottom:10px;background-color:#FFFFFF;'
            f'border:1px solid #E2E8F0;border-left:4px solid {m_style["bg"]};border-radius:6px;">'
            "<tr>"
            '<td bgcolor="#F8FAFC" style="padding:10px 12px;background-color:#F8FAFC;'
            'border-bottom:1px solid #EEF2F6;font-size:14px;line-height:1.45;color:#0F172A;">'
            f'<span style="display:inline-block;padding:2px 8px;border-radius:4px;'
            f'background-color:{m_style["pill_bg"]};color:{m_style["text"]};'
            f'font-size:12px;font-weight:700;margin-right:6px;">[{html.escape(badge_label)}]</span>'
            f'<strong>{html.escape(metro_name)}, {html.escape(state_code)}</strong> '
            f'<span style="font-size:13px;color:#475569;">({pop_val:.1f}M · {html.escape(region_short)})</span>'
            "</td>"
            "</tr>"
            "<tr>"
            '<td bgcolor="#FFFFFF" style="padding:9px 12px;background-color:#FFFFFF;'
            'font-size:14px;line-height:1.55;color:#334155;">'
            f"{html.escape(reasons_text)}"
            "</td>"
            "</tr>"
            "</table>"
        )
    return "".join(cards)


def render_email_html(
    latest_doc: dict[str, Any],
    reason: str,
    dashboard_url: str = "",
    prev_state: dict[str, Any] | None = None,
    diff: dict[str, Any] | None = None,
) -> str:
    """Render 5-Second Decision + 4-Quadrant Diff cross-client HTML email (zero flex/grid/float)."""
    signal = latest_doc.get("signal") or {}
    brief = latest_doc.get("brief") or latest_doc.get("ai_brief") or {}
    project = latest_doc.get("profile") or latest_doc.get("project") or {}

    level = str(signal.get("level") or "GREEN").upper()
    style = LEVEL_STYLES.get(level, LEVEL_STYLES["GREEN"])
    ad_index = int(signal.get("ad_index") or 0)
    reason_zh = REASON_LABELS_ZH.get(reason, reason)

    resolved_diff = resolve_diff(latest_doc, prev_state=prev_state, diff=diff)
    delta_arrow = _format_delta_arrow(resolved_diff.get("ad_index_delta"))
    delta_badge_html = ""
    if delta_arrow:
        delta_badge_html = (
            f' <span style="display:inline-block;padding:2px 7px;border-radius:4px;'
            f'background-color:#FFFFFF;color:{style["text"]};font-size:13px;font-weight:700;">'
            f"{html.escape(delta_arrow)}</span>"
        )

    headline = str(brief.get("headline") or signal.get("headline") or "NOAA 气象广告监测简报")
    ad_action = str(brief.get("ad_action") or "请结合库存深度动态调整广告预算。")
    window_analysis = str(brief.get("window_analysis") or "请关注未来 1–7 天区域降水与风暴演变。")
    risk_notes = str(brief.get("risk_notes") or "请严格遵守平台稳价合规要求，防范物流延误风险。")
    highlights = [str(item) for item in (brief.get("noaa_highlights") or []) if str(item).strip()]

    generated_bjt = str(latest_doc.get("generated_at_bjt") or "-")
    generated_et = str(latest_doc.get("generated_at_et") or "-")
    generated_utc = str(latest_doc.get("generated_at_utc") or "-")
    affected_count, affected_pop = _get_summary_counts(latest_doc)
    top_metros = _get_top_metros_for_display(latest_doc, limit=8)

    preheader_text = _build_preheader(latest_doc, reason, resolved_diff)
    preheader_pad = "&#847;&zwnj;&nbsp;" * 24

    clean_url = (dashboard_url or "").strip()
    cta_html = _render_bulletproof_cta(clean_url, "打开浏览器交互看板 →")

    deescalated_banner = ""
    if reason == "deescalated":
        deescalated_banner = (
            "<tr>"
            '<td bgcolor="#ECFDF5" style="padding:14px 18px;background-color:#ECFDF5;'
            'border-bottom:1px solid #A7F3D0;color:#065F46;font-size:14px;line-height:1.6;">'
            "<strong>【风险解除回调提醒】</strong> 当前美国主要都市圈强降水与飓风风险已回落至安全水平，"
            "建议逐步回调此前加投的防汛应急词广告预算，回归常态 ROAS 管控。"
            "</td>"
            "</tr>"
        )

    diff_block_html = _render_diff_quadrant_html(resolved_diff, reason)
    metros_section = _render_metro_cards_html(top_metros, resolved_diff.get("metro_deltas") or {})

    highlights_html = "".join(
        f'<li style="margin:4px 0;font-size:14px;line-height:1.55;">{html.escape(item)}</li>'
        for item in highlights[:5]
    ) or '<li style="margin:4px 0;font-size:14px;">当前无额外 NOAA 讨论要点。</li>'

    health_text, health_all_ok = _format_source_health_badge(latest_doc)
    health_bg = "#DCFCE7" if health_all_ok else "#FEF3C7"
    health_fg = "#166534" if health_all_ok else "#92400E"

    title_text = str(project.get("project_title") or project.get("title") or "美国洪涝与飓风电商广告决策监控")

    return f"""<!DOCTYPE html>
<html lang="zh-CN" xmlns="http://www.w3.org/1999/xhtml" xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<meta http-equiv="X-UA-Compatible" content="IE=edge" />
<meta name="color-scheme" content="light dark" />
<meta name="supported-color-schemes" content="light dark" />
<title>{html.escape(title_text)}</title>
<!--[if mso]>
<noscript>
<xml>
<o:OfficeDocumentSettings>
<o:PixelsPerInch>96</o:PixelsPerInch>
</o:OfficeDocumentSettings>
</xml>
</noscript>
<![endif]-->
<style type="text/css">
  :root {{ color-scheme: light dark; supported-color-schemes: light dark; }}
  body, table, td, a {{ -webkit-text-size-adjust: 100%; -ms-text-size-adjust: 100%; }}
  table, td {{ mso-table-lspace: 0pt; mso-table-rspace: 0pt; }}
  body {{ margin: 0; padding: 0; background-color: #F8FAFC; color: #1E293B; font-size: 14px; }}
</style>
</head>
<body bgcolor="#F8FAFC" style="margin:0;padding:0;background-color:#F8FAFC;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'PingFang SC','Microsoft YaHei',sans-serif;color:#1E293B;font-size:14px;">
<div style="display:none;font-size:1px;line-height:1px;max-height:0px;max-width:0px;opacity:0;overflow:hidden;mso-hide:all;">{html.escape(preheader_text)}{preheader_pad}</div>
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" bgcolor="#F8FAFC" style="background-color:#F8FAFC;padding:12px 8px;">
  <tr>
    <td align="center" bgcolor="#F8FAFC" style="background-color:#F8FAFC;">
      <!--[if mso]><table role="presentation" width="600" align="center" cellpadding="0" cellspacing="0" border="0"><tr><td><![endif]-->
      <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" bgcolor="#FFFFFF"
             style="max-width:600px;background-color:#FFFFFF;border:1px solid #CBD5E1;border-radius:10px;">
        <!-- LAYER 1: Above-the-fold 5-Second Decision Card -->
        <tr>
          <td bgcolor="{style['bg']}" style="padding:18px 18px 16px 18px;background-color:{style['bg']};color:#FFFFFF;border-radius:9px 9px 0 0;">
            <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">
              <tr>
                <td style="font-size:12px;color:#F8FAFC;letter-spacing:0.3px;">
                  {html.escape(title_text)}
                </td>
                <td align="right" style="font-size:12px;color:#F8FAFC;">
                  <span style="display:inline-block;padding:2px 8px;border-radius:999px;background-color:#FFFFFF;color:{style['text']};font-weight:700;">
                    {html.escape(style['emoji'])} {html.escape(level)} · {html.escape(style['short_zh'])}
                  </span>
                </td>
              </tr>
            </table>
            <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="margin-top:12px;">
              <tr>
                <td width="50%" valign="middle" style="padding-right:8px;">
                  <div style="font-size:12px;color:#F8FAFC;">广告投放热度指数</div>
                  <div style="margin-top:2px;font-size:28px;font-weight:800;line-height:1.15;color:#FFFFFF;">
                    {ad_index}/100{delta_badge_html}
                  </div>
                </td>
                <td width="50%" valign="middle" align="right" style="padding-left:8px;">
                  <div style="font-size:12px;color:#F8FAFC;">受影响美国核心都市圈</div>
                  <div style="margin-top:2px;font-size:20px;font-weight:700;line-height:1.25;color:#FFFFFF;">
                    {affected_count} 城 · 约 {affected_pop}M 人口
                  </div>
                </td>
              </tr>
            </table>
            <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0"
                   bgcolor="{style['soft_bg']}" style="margin-top:12px;background-color:{style['soft_bg']};border:1px solid {style['border']};border-radius:8px;">
              <tr>
                <td bgcolor="{style['soft_bg']}" style="padding:11px 13px;background-color:{style['soft_bg']};color:#0F172A;font-size:15px;font-weight:700;line-height:1.5;">
                  {html.escape(headline)}
                </td>
              </tr>
            </table>
            {cta_html}
          </td>
        </tr>
        {deescalated_banner}
        <!-- LAYER 2: 4-Quadrant Diff Block -->
        {diff_block_html}
        <!-- LAYER 3: Mobile-Friendly 2-Row Metro Cards -->
        <tr>
          <td bgcolor="#FFFFFF" style="padding:16px 18px 6px 18px;background-color:#FFFFFF;">
            <div style="font-size:16px;font-weight:700;color:#0F172A;margin-bottom:10px;">
              重点受影响都市圈（Top {len(top_metros) if top_metros else 0}）
            </div>
            {metros_section}
          </td>
        </tr>
        <!-- LAYER 4: Cross-Platform Action Guide & Guardrails -->
        <tr>
          <td bgcolor="#FFFFFF" style="padding:10px 18px 16px 18px;background-color:#FFFFFF;">
            <div style="font-size:16px;font-weight:700;color:#0F172A;margin-bottom:8px;">
              跨平台投放操作指引与窗口分析
            </div>
            <p style="margin:0 0 10px 0;font-size:14px;line-height:1.65;color:#1E293B;">
              {html.escape(ad_action)}
            </p>
            <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="margin-bottom:12px;">
              <tr>
                <td bgcolor="#EFF6FF" style="padding:11px 13px;background-color:#EFF6FF;border:1px solid #BFDBFE;border-radius:8px;font-size:14px;line-height:1.6;color:#1E3A8A;">
                  <strong>Amazon SP / Walmart SP（无原生地域定向）：</strong><br/>
                  采用全站核心防汛词（沙袋、挡水板、抽水泵、篷布）阶梯预算控制；优先核查受灾区域就近 FBA / WFS 仓与海外仓库存深度，防范断货空耗。
                </td>
              </tr>
              <tr><td style="height:8px;font-size:1px;line-height:8px;">&nbsp;</td></tr>
              <tr>
                <td bgcolor="#F0FDF4" style="padding:11px 13px;background-color:#F0FDF4;border:1px solid #BBF7D0;border-radius:8px;font-size:14px;line-height:1.6;color:#14532D;">
                  <strong>Google / Meta / Walmart Display / DSP（受灾州与都市圈定向）：</strong><br/>
                  精准定向上述红/黄灯都市圈与所在州投放防汛应急素材，按 2 天履约提前期卡位 Day 2–5 黄金窗，同步暂停已降温或纯 Day 1 临灾空烧区域。
                </td>
              </tr>
            </table>
            <div style="font-size:15px;font-weight:700;color:#0F172A;margin:12px 0 6px 0;">未来 1–7 天黄金窗口分析</div>
            <p style="margin:0 0 12px 0;font-size:14px;line-height:1.65;color:#334155;">
              {html.escape(window_analysis)}
            </p>
            <div style="font-size:15px;font-weight:700;color:#0F172A;margin:12px 0 6px 0;">NOAA 官方信号要点</div>
            <ul style="margin:0 0 14px 0;padding-left:20px;font-size:14px;color:#334155;">
              {highlights_html}
            </ul>
            <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0"
                   bgcolor="#FFF7ED" style="background-color:#FFF7ED;border:1px solid #FED7AA;border-radius:8px;">
              <tr>
                <td bgcolor="#FFF7ED" style="padding:12px 14px;background-color:#FFF7ED;font-size:14px;line-height:1.6;color:#7C2D12;">
                  <div style="font-weight:700;color:#9A3412;margin-bottom:4px;">
                    ⚠️ 合规稳价与履约红线 (Price Gouging &amp; FBM Guardrails)
                  </div>
                  <div>{html.escape(risk_notes)}</div>
                  <div style="margin-top:6px;font-size:13px;color:#9A3412;">
                    • <strong>Price Gouging 锁价红线：</strong>美国多州应急期限制涨幅 10%–20%，请锁定 Repricer 最高价上限并维持历史售价，防 Amazon / Walmart 公平定价审核下架。<br/>
                    • <strong>FBM 履约防 LSR 考核：</strong>受暴雨洪涝影响区域的 FBM 卖家请及时延长 Handling Time 或启用假期模式，防止末端物流瘫痪触发迟发率 (LSR) 警告。
                  </div>
                </td>
              </tr>
            </table>
          </td>
        </tr>
        <!-- LAYER 5: Footer -->
        <tr>
          <td bgcolor="#F8FAFC" style="padding:14px 18px;background-color:#F8FAFC;border-top:1px solid #E2E8F0;border-radius:0 0 9px 9px;font-size:13px;color:#475569;line-height:1.65;">
            <div>
              <span style="display:inline-block;padding:2px 8px;border-radius:4px;background-color:{health_bg};color:{health_fg};font-size:12px;font-weight:700;">
                {html.escape(health_text)}
              </span>
              <span style="margin-left:8px;font-size:12px;color:#64748B;">
                触发：{html.escape(reason_zh)} · 解读：{html.escape(_source_label(brief.get('source')))}
              </span>
            </div>
            <div style="margin-top:6px;">北京时间 (BJT)：{html.escape(generated_bjt)}</div>
            <div>美东时间 (ET)：{html.escape(generated_et)} &nbsp;|&nbsp; UTC：{html.escape(generated_utc)}</div>
          </td>
        </tr>
      </table>
      <!--[if mso]></td></tr></table><![endif]-->
    </td>
  </tr>
</table>
</body>
</html>"""


def render_email_text(
    latest_doc: dict[str, Any],
    reason: str,
    dashboard_url: str = "",
    prev_state: dict[str, Any] | None = None,
    diff: dict[str, Any] | None = None,
) -> str:
    """Render synced plain-text version of the 5-Second Decision + Diff alert email."""
    signal = latest_doc.get("signal") or {}
    brief = latest_doc.get("brief") or latest_doc.get("ai_brief") or {}

    level = str(signal.get("level") or "GREEN").upper()
    ad_index = int(signal.get("ad_index") or 0)
    reason_zh = REASON_LABELS_ZH.get(reason, reason)
    headline = str(brief.get("headline") or signal.get("headline") or "NOAA 气象广告监测简报")
    ad_action = str(brief.get("ad_action") or "")
    window_analysis = str(brief.get("window_analysis") or "")
    risk_notes = str(brief.get("risk_notes") or "")
    highlights = [str(item) for item in (brief.get("noaa_highlights") or []) if str(item).strip()]

    resolved_diff = resolve_diff(latest_doc, prev_state=prev_state, diff=diff)
    delta_paren = _format_delta_paren(resolved_diff.get("ad_index_delta"))
    affected_count, affected_pop = _get_summary_counts(latest_doc)
    health_text, _ = _format_source_health_badge(latest_doc)

    lines = [
        f"[{level}] 美国洪涝与飓风电商广告决策监控 | 热度指数: {ad_index}/100{delta_paren}",
        f"触发原因: {reason_zh} | 解读来源: {_source_label(brief.get('source'))}",
        f"受影响都市圈: {affected_count} 个 | 覆盖人口: 约 {affected_pop}M",
        "",
    ]

    if reason == "deescalated":
        lines.extend(
            [
                "【风险解除回调提醒】气象威胁已降至安全水平，建议逐步回调防汛应急广告预算。",
                "",
            ]
        )

    if resolved_diff.get("has_prev"):
        lines.append("=== 较上次变化 (DIFF) ===")
        prev_lvl = resolved_diff.get("prev_level") or "-"
        delta_arrow = _format_delta_arrow(resolved_diff.get("ad_index_delta")) or "持平"
        lines.append(f"等级变动: {prev_lvl} -> {level} | 指数变化: {delta_arrow}")
        new_items = resolved_diff.get("newly_entered") or []
        esc_items = resolved_diff.get("escalated") or []
        cool_items = resolved_diff.get("cooled_down") or []
        if new_items:
            summary_new = "、".join(
                f"{_short_city_name(x['name_zh'])}({x['score']}分)" for x in new_items[:5]
            )
            lines.append(f"- 新入雷达: {summary_new}")
        if esc_items:
            summary_esc = "、".join(
                f"{_short_city_name(x['name_zh'])}({x['prev_score']}->{x['score']}分)" for x in esc_items[:5]
            )
            lines.append(f"- 风险升级: {summary_esc}")
        if cool_items:
            summary_cool = "、".join(
                f"{_short_city_name(x['name_zh'])}({x['prev_score']}->{x['score']}分)" for x in cool_items[:5]
            )
            lines.append(f"- 已降温可回调预算: {summary_cool}")
        lines.append("")

    lines.extend(
        [
            f"核心结论: {headline}",
            "",
            f"广告与备货建议: {ad_action}",
            "",
            "=== 跨平台投放分工 ===",
            "- Amazon SP / Walmart SP（无原生地域定向）: 全站核心防汛词阶梯预算调整 + 核查受灾区域就近 FBA/WFS 库存深度。",
            "- Google / Meta / Walmart Display / DSP（支持州/都市圈定向）: 精准锁定红/黄灯都市圈放量，暂停已降温与临灾空烧区。",
            "",
            f"未来1-7天窗口分析: {window_analysis}",
            "",
            "NOAA 信号要点:",
        ]
    )
    for item in highlights:
        lines.append(f"- {item}")

    top_metros = _get_top_metros_for_display(latest_doc, limit=8)
    metro_deltas = resolved_diff.get("metro_deltas") or {}
    lines.append("")
    lines.append("Top 受影响都市圈:")
    if top_metros:
        for metro in top_metros:
            mid = str(metro.get("id") or metro.get("name_en") or metro.get("name_zh") or "")
            name = metro.get("name_zh") or metro.get("name_en") or mid
            state = metro.get("state") or "-"
            pop = float(metro.get("pop_millions") or 0)
            score = int(round(float(metro.get("score") or 0)))
            m_delta = _format_delta_arrow(metro_deltas.get(mid))
            delta_part = f" {m_delta}" if m_delta else ""
            lines.append(
                f"- {name}, {state} | 人口 {pop:.1f}M | 风险分 {score}{delta_part} | {_format_reasons(metro)}"
            )
    else:
        lines.append("- 当前 45 个核心都市圈暂无显著风险。")

    lines.extend(
        [
            "",
            "=== 合规与履约红线 (Price Gouging & FBM) ===",
            f"风险提示: {risk_notes}",
            "- Price Gouging: 应急期多数州限涨 10%-20%，请锁定 Repricer 价格上限并维持历史售价。",
            "- FBM 防 LSR: 受灾区 FBM 卖家请及时延长 Handling Time 或开启假期模式防迟发率考核。",
            "",
            f"数据源健康: {health_text}",
            f"更新时间(BJT): {latest_doc.get('generated_at_bjt', '-')}",
            f"更新时间(ET): {latest_doc.get('generated_at_et', '-')}",
        ]
    )
    if (dashboard_url or "").strip():
        lines.append(f"交互看板链接: {dashboard_url.strip()}")

    return "\n".join(lines)


def send_mime_email(
    cfg: Mapping[str, Any],
    *,
    subject: str,
    text_body: str,
    html_body: str,
) -> None:
    """Send pre-rendered MIME alternative email using resolved SMTP config."""
    msg = MIMEMultipart("alternative")
    msg["Subject"] = str(Header(subject, "utf-8"))
    msg["From"] = formataddr((str(Header("美国洪涝广告监控", "utf-8")), str(cfg["mail_from"])))
    msg["To"] = ", ".join(cfg["mail_to"])
    msg.attach(MIMEText(text_body, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    if cfg["use_ssl"]:
        with smtplib.SMTP_SSL(str(cfg["host"]), int(cfg["port"]), timeout=30) as server:
            server.login(str(cfg["user"]), str(cfg["password"]))
            server.sendmail(str(cfg["mail_from"]), list(cfg["mail_to"]), msg.as_string())
    else:
        with smtplib.SMTP(str(cfg["host"]), int(cfg["port"]), timeout=30) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(str(cfg["user"]), str(cfg["password"]))
            server.sendmail(str(cfg["mail_from"]), list(cfg["mail_to"]), msg.as_string())


def send_alert_email(
    latest_doc: dict[str, Any],
    reason: str,
    env: Mapping[str, str] | None = None,
    prev_state: dict[str, Any] | None = None,
    diff: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Send decision alert email via SMTP SSL or STARTTLS without crashing on missing config."""
    source_env = os.environ if env is None else env
    cfg = resolve_smtp_config(source_env)

    if not is_smtp_configured(cfg):
        return {"sent": False, "error": "missing_smtp_config"}

    resolved_diff = resolve_diff(latest_doc, prev_state=prev_state, diff=diff)
    dashboard_url = (source_env.get("DASHBOARD_URL") or "").strip()
    subject = _build_subject(latest_doc, reason, diff=resolved_diff)
    text_body = render_email_text(latest_doc, reason, dashboard_url=dashboard_url, diff=resolved_diff)
    html_body = render_email_html(latest_doc, reason, dashboard_url=dashboard_url, diff=resolved_diff)

    try:
        send_mime_email(cfg, subject=subject, text_body=text_body, html_body=html_body)
        return {
            "sent": True,
            "recipients": cfg["mail_to"],
            "reason": reason,
            "subject": subject,
        }
    except Exception as exc:
        return {
            "sent": False,
            "error": f"{type(exc).__name__}: {exc}",
            "recipients": cfg["mail_to"],
            "reason": reason,
        }
