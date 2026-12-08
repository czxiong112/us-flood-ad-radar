"""State persistence and rolling history management."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.config.settings import DOCS_DATA_DIR, SIGNAL_THRESHOLDS, STATE_FILE

DEFAULT_STATE: dict[str, Any] = {
    "last_level": "GREEN",
    "last_email_at": None,
    "last_top_metros": [],
    "last_ad_index": 0,
    "last_run_utc": None,
    "last_metro_scores": {},
}

DEFAULT_HISTORY_PATH = DOCS_DATA_DIR / "history.json"


def _default_state_copy() -> dict[str, Any]:
    return {
        "last_level": "GREEN",
        "last_email_at": None,
        "last_top_metros": [],
        "last_ad_index": 0,
        "last_run_utc": None,
        "last_metro_scores": {},
    }


def load_state(path: Path = STATE_FILE) -> dict[str, Any]:
    """Load persisted monitor state safely, returning default initial state if missing/corrupt."""
    target = Path(path)
    if not target.exists():
        return _default_state_copy()
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError):
        return _default_state_copy()

    if not isinstance(data, dict):
        return _default_state_copy()

    merged = _default_state_copy()
    merged.update(data)
    if not isinstance(merged.get("last_top_metros"), list):
        merged["last_top_metros"] = []
    if not isinstance(merged.get("last_metro_scores"), dict):
        merged["last_metro_scores"] = {}
    if merged.get("last_level") not in {"GREEN", "YELLOW", "RED"}:
        merged["last_level"] = "GREEN"
    return merged


def save_state(state: dict[str, Any], path: Path = STATE_FILE) -> None:
    """Persist state dictionary as UTF-8 JSON, creating parent directories if needed."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_history(path: Path = DEFAULT_HISTORY_PATH) -> dict[str, Any]:
    """Load rolling history JSON safely."""
    target = Path(path)
    if not target.exists():
        return {"updated_at_utc": None, "entries": []}
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError):
        return {"updated_at_utc": None, "entries": []}

    if not isinstance(data, dict):
        return {"updated_at_utc": None, "entries": []}

    entries = data.get("entries")
    if not isinstance(entries, list):
        entries = []
    return {
        "updated_at_utc": data.get("updated_at_utc"),
        "entries": [entry for entry in entries if isinstance(entry, dict)],
    }


def _extract_history_entry(latest_doc: dict[str, Any]) -> dict[str, Any]:
    """Build a compact history record from a latest.json document."""
    timestamp_utc = latest_doc.get("generated_at_utc") or datetime.now(timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
    raw_bjt = str(latest_doc.get("generated_at_bjt") or "")
    date_bjt = str(latest_doc.get("date_bjt") or raw_bjt[:16] or str(timestamp_utc)[:16])

    signal = latest_doc.get("signal") or {}
    summary = latest_doc.get("summary") or {}
    metros = latest_doc.get("metros") or []

    affected_list = [m for m in metros if isinstance(m, dict) and (m.get("score") or 0) > 0]
    affected_metros = summary.get("affected_metros_count")
    if affected_metros is None:
        affected_metros = len(affected_list)

    affected_pop = summary.get("affected_pop_millions")
    if affected_pop is None:
        affected_pop = round(sum(float(m.get("pop_millions") or 0) for m in affected_list), 2)

    return {
        "timestamp_utc": str(timestamp_utc),
        "date_bjt": date_bjt,
        "ad_index": int(signal.get("ad_index") or 0),
        "level": str(signal.get("level") or "GREEN"),
        "affected_metros": int(affected_metros),
        "affected_pop_millions": round(float(affected_pop), 2),
    }


def append_history(
    latest_doc: dict[str, Any],
    path: Path = DEFAULT_HISTORY_PATH,
    max_entries: int = 60,
) -> dict[str, Any]:
    """Append snapshot to history.json, deduplicating by timestamp_utc and keeping max_entries."""
    target = Path(path)
    history = load_history(target)
    entry = _extract_history_entry(latest_doc)

    by_ts: dict[str, dict[str, Any]] = {}
    for existing in history["entries"]:
        ts = existing.get("timestamp_utc")
        if ts:
            by_ts[str(ts)] = existing
    by_ts[entry["timestamp_utc"]] = entry

    sorted_entries = sorted(by_ts.values(), key=lambda item: str(item.get("timestamp_utc") or ""))
    if max_entries > 0:
        sorted_entries = sorted_entries[-max_entries:]

    updated = {
        "updated_at_utc": entry["timestamp_utc"],
        "entries": sorted_entries,
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(updated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return updated


def _parse_iso_utc(value: Any) -> datetime | None:
    """Parse an ISO-8601 UTC timestamp string safely."""
    if not value or not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _score_level_rank(score: int) -> int:
    """Map numeric risk score to discrete rank: 0=GREEN, 1=YELLOW, 2=RED."""
    if score >= SIGNAL_THRESHOLDS["RED"]:
        return 2
    if score >= SIGNAL_THRESHOLDS["YELLOW"]:
        return 1
    return 0


def compute_state_diff(
    latest_doc: dict[str, Any],
    prev_state: dict[str, Any] | None,
) -> dict[str, Any]:
    """Compute run-over-run delta metrics between current latest_doc and previous state."""
    state = prev_state if isinstance(prev_state, dict) else {}
    prev_run_utc = state.get("last_run_utc")
    prev_run_utc_str = str(prev_run_utc).strip() if prev_run_utc else None
    prev_level = str(state.get("last_level") or "GREEN")
    if prev_level not in {"GREEN", "YELLOW", "RED"}:
        prev_level = "GREEN"
    try:
        prev_ad_index = int(state.get("last_ad_index") or 0)
    except (TypeError, ValueError):
        prev_ad_index = 0

    raw_prev_scores = state.get("last_metro_scores")
    prev_scores: dict[str, int] = {}
    if isinstance(raw_prev_scores, dict):
        for k, v in raw_prev_scores.items():
            try:
                prev_scores[str(k)] = int(v)
            except (TypeError, ValueError):
                continue

    has_prev = bool(prev_run_utc_str or prev_scores or prev_ad_index > 0)

    signal = latest_doc.get("signal") or {}
    try:
        curr_ad_index = int(signal.get("ad_index") or 0)
    except (TypeError, ValueError):
        curr_ad_index = 0

    hours_since_prev: float | None = None
    if has_prev and prev_run_utc_str:
        prev_dt = _parse_iso_utc(prev_run_utc_str)
        curr_dt = _parse_iso_utc(latest_doc.get("generated_at_utc")) or datetime.now(timezone.utc)
        if prev_dt is not None:
            diff_hours = (curr_dt - prev_dt).total_seconds() / 3600.0
            hours_since_prev = round(max(0.0, diff_hours), 2)

    if not has_prev:
        return {
            "has_prev": False,
            "prev_run_utc": None,
            "hours_since_prev": None,
            "prev_level": prev_level,
            "prev_ad_index": prev_ad_index,
            "ad_index_delta": None,
            "newly_entered": [],
            "escalated": [],
            "cooled_down": [],
            "score_deltas": {},
        }

    newly_entered: list[dict[str, Any]] = []
    escalated: list[dict[str, Any]] = []
    cooled_down: list[dict[str, Any]] = []
    score_deltas: dict[str, int] = {}

    for metro in latest_doc.get("metros") or []:
        if not isinstance(metro, dict):
            continue
        mid = str(metro.get("id") or "")
        if not mid:
            continue
        score = int(metro.get("score") or 0)
        prev_score = int(prev_scores.get(mid, 0))
        delta = score - prev_score
        score_deltas[mid] = delta

        item = {
            "id": mid,
            "name_zh": str(metro.get("name_zh") or ""),
            "name_en": str(metro.get("name_en") or ""),
            "state": str(metro.get("state") or ""),
            "pop_millions": float(metro.get("pop_millions") or 0.0),
            "score": score,
            "prev_score": prev_score,
            "delta": delta,
        }

        if prev_score == 0 and score > 0:
            newly_entered.append(item)
        elif prev_score > 0 and (
            _score_level_rank(score) > _score_level_rank(prev_score) or delta >= 10
        ):
            escalated.append(item)

        if prev_score >= SIGNAL_THRESHOLDS["YELLOW"] and score < SIGNAL_THRESHOLDS["YELLOW"]:
            cooled_down.append(item)

    newly_entered.sort(key=lambda x: (-x["score"], -x["pop_millions"]))
    escalated.sort(key=lambda x: (-x["delta"], -x["score"], -x["pop_millions"]))
    cooled_down.sort(key=lambda x: (-x["prev_score"], -x["pop_millions"]))

    return {
        "has_prev": True,
        "prev_run_utc": prev_run_utc_str,
        "hours_since_prev": hours_since_prev,
        "prev_level": prev_level,
        "prev_ad_index": prev_ad_index,
        "ad_index_delta": curr_ad_index - prev_ad_index,
        "newly_entered": newly_entered,
        "escalated": escalated,
        "cooled_down": cooled_down,
        "score_deltas": score_deltas,
    }


def annotate_metros_with_diff(metros: list[dict[str, Any]], diff: dict[str, Any]) -> None:
    """Attach score_delta and diff_status to each metro dict in place."""
    has_prev = bool(diff and diff.get("has_prev"))
    if not has_prev:
        for metro in metros:
            if isinstance(metro, dict):
                metro["score_delta"] = None
                metro["diff_status"] = None
        return

    new_ids = {str(item.get("id") or "") for item in (diff.get("newly_entered") or [])}
    cooled_ids = {str(item.get("id") or "") for item in (diff.get("cooled_down") or [])}
    score_deltas = diff.get("score_deltas") or {}

    for metro in metros:
        if not isinstance(metro, dict):
            continue
        mid = str(metro.get("id") or "")
        delta = int(score_deltas.get(mid, 0))
        metro["score_delta"] = delta
        if mid in new_ids:
            metro["diff_status"] = "new"
        elif mid in cooled_ids:
            metro["diff_status"] = "cooled"
        elif delta > 0:
            metro["diff_status"] = "up"
        elif delta < 0:
            metro["diff_status"] = "down"
        else:
            metro["diff_status"] = "flat"
