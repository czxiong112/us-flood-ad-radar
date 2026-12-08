"""State persistence and rolling history management."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.config.settings import DOCS_DATA_DIR, STATE_FILE

DEFAULT_STATE: dict[str, Any] = {
    "last_level": "GREEN",
    "last_email_at": None,
    "last_top_metros": [],
    "last_ad_index": 0,
    "last_run_utc": None,
}

DEFAULT_HISTORY_PATH = DOCS_DATA_DIR / "history.json"


def _default_state_copy() -> dict[str, Any]:
    return {
        "last_level": "GREEN",
        "last_email_at": None,
        "last_top_metros": [],
        "last_ad_index": 0,
        "last_run_utc": None,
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
