"""Main CLI entrypoint for the US Flood & Hurricane E-Commerce Ad Decision Monitor."""

from __future__ import annotations

import argparse
import inspect
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Sequence

from src.ai_brief import generate_brief
from src.config.settings import (
    DOCS_DATA_DIR,
    STATE_FILE,
    load_dotenv,
    load_metros,
    load_profile,
)
from src.mailer import render_email_html, send_alert_email, should_send_email
from src.state import append_history, load_state, save_state

DEFAULT_PREVIEW_PATH = (
    r"C:\Users\Administrator\.gemini\antigravity\brain\472eb63b-8554-42cd-8bb4-47b6e3096bcc"
    r"\scratch\email_preview.html"
)

OFFICIAL_LINKS: list[dict[str, str]] = [
    {
        "name": "WPC 1–5天强降雨 (ERO)",
        "label": "WPC 1–5天强降雨 (ERO)",
        "url": "https://www.wpc.ncep.noaa.gov/qpf/ero.php?opt=ind",
    },
    {
        "name": "WPC 3–7天全美灾害展望",
        "label": "WPC 3–7天全美灾害展望",
        "url": "https://www.wpc.ncep.noaa.gov/threats/threats.php",
    },
    {
        "name": "NHC 国家飓风中心 7天展望",
        "label": "NHC 国家飓风中心 7天展望",
        "url": "https://www.nhc.noaa.gov/",
    },
    {
        "name": "CPC 8–14天灾害展望",
        "label": "CPC 8–14天灾害展望",
        "url": "https://www.cpc.ncep.noaa.gov/products/predictions/threats/threats.php",
    },
]


def _build_timestamps(now_utc: datetime) -> dict[str, str]:
    """Format UTC, Beijing (UTC+8), and US Eastern (UTC-5) timestamps."""
    utc_dt = now_utc.astimezone(timezone.utc)
    bjt_dt = utc_dt.astimezone(timezone(timedelta(hours=8)))
    et_dt = utc_dt.astimezone(timezone(timedelta(hours=-5)))
    return {
        "generated_at_utc": utc_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "generated_at_bjt": bjt_dt.strftime("%Y-%m-%d %H:%M (UTC+8)"),
        "generated_at_et": et_dt.strftime("%Y-%m-%d %H:%M (UTC-5)"),
    }


def _build_summary(scoring_result: dict[str, Any], metros_input: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute or normalize summary metrics from scoring_result."""
    existing = dict(scoring_result.get("summary") or {})
    scored_metros = scoring_result.get("metros") or []
    affected = [m for m in scored_metros if isinstance(m, dict) and float(m.get("score") or 0) > 0]
    affected_pop = round(sum(float(m.get("pop_millions") or 0) for m in affected), 2)

    existing.setdefault("total_metros", len(metros_input))
    existing.setdefault("affected_metros_count", len(affected))
    existing.setdefault("affected_pop_millions", affected_pop)
    return existing


def _trim_discussions_for_web(discussions: dict[str, Any] | None) -> dict[str, str]:
    """Keep concise NOAA discussion excerpts for latest.json."""
    if not discussions:
        return {}
    out: dict[str, str] = {}
    for key, val in discussions.items():
        if val is None:
            continue
        text = str(val).strip()
        if text:
            out[str(key)] = text[:1800]
    return out


def assemble_latest_doc(
    *,
    now_utc: datetime,
    profile: dict[str, Any],
    metros_input: list[dict[str, Any]],
    raw_data: dict[str, Any],
    scoring_result: dict[str, Any],
    ai_brief: dict[str, Any],
) -> dict[str, Any]:
    """Assemble the canonical docs/data/latest.json document."""
    timestamps = _build_timestamps(now_utc)
    return {
        **timestamps,
        "profile": profile,
        "project": {
            "title": profile.get("project_title", "美国洪涝与飓风电商广告决策监控"),
            "subtitle": profile.get("project_subtitle", ""),
            "platforms": profile.get("platforms", []),
            "product_examples": profile.get("product_examples", []),
            "delivery_lead_days": profile.get("delivery_lead_days", 2),
            "golden_window_days": profile.get("golden_window_days", [2, 5]),
        },
        "signal": scoring_result.get("signal", {}),
        "brief": ai_brief,
        "ai_brief": ai_brief,
        "timeline": scoring_result.get("timeline", []),
        "metros": scoring_result.get("metros", []),
        "active_storms": scoring_result.get("active_storms", []),
        "summary": _build_summary(scoring_result, metros_input),
        "discussions": _trim_discussions_for_web(raw_data.get("discussions")),
        "source_health": raw_data.get("source_health", []),
        "official_links": OFFICIAL_LINKS,
    }


def _call_build_geojson(raw_data: dict[str, Any], scoring_result: dict[str, Any]) -> dict[str, Any]:
    """Invoke src.geo.build_web_layers_geojson safely across 1-arg or 2-arg signatures."""
    from src.geo import build_web_layers_geojson

    sig = inspect.signature(build_web_layers_geojson)
    positional = [
        p
        for p in sig.parameters.values()
        if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
    ]
    if len(positional) >= 2:
        return build_web_layers_geojson(raw_data, scoring_result)
    return build_web_layers_geojson(raw_data)


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        description="US Flood & Hurricane E-Commerce Ad Decision Monitor"
    )
    parser.add_argument(
        "--dry-run-email",
        action="store_true",
        help="Skip real SMTP sending and write HTML preview to --preview-path.",
    )
    parser.add_argument(
        "--force-email",
        action="store_true",
        help="Ignore Strategy A debouncing/cooldown and force email trigger.",
    )
    parser.add_argument(
        "--preview-path",
        default=DEFAULT_PREVIEW_PATH,
        help="Output path for dry-run email HTML preview.",
    )
    return parser.parse_args(argv)


def run_pipeline(
    *,
    dry_run_email: bool = False,
    force_email: bool = False,
    preview_path: str | Path = DEFAULT_PREVIEW_PATH,
) -> dict[str, Any]:
    """Execute full NOAA fetch -> scoring -> Gemini brief -> publish -> email -> state flow."""
    load_dotenv()
    profile = load_profile()
    metros = load_metros()
    prev_state = load_state(STATE_FILE)

    from src.fetchers import fetch_all_noaa_data
    from src.scoring import evaluate_weather_signals

    now_utc = datetime.now(timezone.utc)
    raw_data = fetch_all_noaa_data()
    scoring_result = evaluate_weather_signals(raw_data, metros, profile)
    ai_brief = generate_brief(scoring_result, raw_data.get("discussions", {}), profile)

    latest_doc = assemble_latest_doc(
        now_utc=now_utc,
        profile=profile,
        metros_input=metros,
        raw_data=raw_data,
        scoring_result=scoring_result,
        ai_brief=ai_brief,
    )

    DOCS_DATA_DIR.mkdir(parents=True, exist_ok=True)
    _write_json(DOCS_DATA_DIR / "latest.json", latest_doc)
    append_history(latest_doc, DOCS_DATA_DIR / "history.json")
    layers_geojson = _call_build_geojson(raw_data, scoring_result)
    _write_json(DOCS_DATA_DIR / "layers.geojson", layers_geojson)

    env_force = os.getenv("FORCE_EMAIL", "").strip().lower() in {"1", "true", "yes", "on"}
    effective_force = force_email or env_force
    should_send, reason = should_send_email(
        latest_doc,
        prev_state,
        force=effective_force,
        now_utc=now_utc,
    )

    dashboard_url = os.getenv("DASHBOARD_URL", "").strip()
    last_email_at = prev_state.get("last_email_at")
    email_result: dict[str, Any]

    if dry_run_email:
        preview_target = Path(preview_path)
        preview_target.parent.mkdir(parents=True, exist_ok=True)
        html_content = render_email_html(latest_doc, reason, dashboard_url=dashboard_url)
        preview_target.write_text(html_content, encoding="utf-8")
        email_result = {
            "sent": False,
            "dry_run": True,
            "should_send": should_send,
            "reason": reason,
            "preview_path": str(preview_target),
        }
        print(
            f"[Dry-Run Email] Strategy A decision: should_send={should_send}, "
            f"reason={reason}, preview_saved={preview_target}"
        )
    elif should_send:
        email_result = send_alert_email(latest_doc, reason)
        email_result["should_send"] = True
        if email_result.get("sent"):
            last_email_at = latest_doc["generated_at_utc"]
            print(f"[Email Sent] reason={reason}, recipients={email_result.get('recipients')}")
        else:
            print(f"[Email Skipped/Failed] reason={reason}, error={email_result.get('error')}")
    else:
        email_result = {"sent": False, "should_send": False, "reason": reason}
        print(f"[Email Debounced] reason={reason}")

    top_affected_ids = [
        str(m.get("id"))
        for m in (latest_doc.get("metros") or [])
        if isinstance(m, dict) and float(m.get("score") or 0) > 0 and m.get("id")
    ]
    new_state = {
        "last_level": str((latest_doc.get("signal") or {}).get("level") or "GREEN"),
        "last_email_at": last_email_at,
        "last_top_metros": top_affected_ids,
        "last_ad_index": int((latest_doc.get("signal") or {}).get("ad_index") or 0),
        "last_run_utc": latest_doc["generated_at_utc"],
    }
    save_state(new_state, STATE_FILE)

    return {
        "latest_doc": latest_doc,
        "email_result": email_result,
        "state": new_state,
    }


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint."""
    args = parse_args(argv)
    run_pipeline(
        dry_run_email=args.dry_run_email,
        force_email=args.force_email,
        preview_path=args.preview_path,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
