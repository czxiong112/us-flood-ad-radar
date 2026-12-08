"""Main CLI entrypoint for the US Flood & Hurricane E-Commerce Ad Decision Monitor."""

from __future__ import annotations

import argparse
import inspect
import json
import os
import subprocess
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
from src.mailer import render_email_html, render_email_text, should_send_email
from src.notify import AlertPayload, NotificationDispatcher
from src.state import (
    annotate_metros_with_diff,
    append_history,
    compute_state_diff,
    load_state,
    save_state,
)

DEFAULT_PREVIEW_PATH = Path("scratch") / "email_preview.html"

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


def _write_json(path: Path, payload: dict[str, Any], *, compact: bool = False) -> None:
    """Write UTF-8 JSON file, using compact separators when compact=True."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if compact:
        content = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    else:
        content = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    path.write_text(content, encoding="utf-8")


def _env_truthy(name: str) -> bool:
    """Return True if environment variable is set to a truthy value."""
    return os.getenv(name, "").strip().lower() in {"1", "true", "yes", "on"}


def _check_gha_cron_keepalive() -> None:
    """Emit a GitHub Actions notice when repo approaches the 60-day cron auto-disable window."""
    if os.getenv("GITHUB_ACTIONS", "").strip().lower() != "true":
        return
    try:
        proc = subprocess.run(
            ["git", "log", "-1", "--format=%ct"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if proc.returncode != 0:
            return
        last_commit_ts = int(proc.stdout.strip())
        age_days = (datetime.now(timezone.utc).timestamp() - last_commit_ts) / 86400.0
        if age_days >= 50.0:
            print(
                f"::notice title=GitHub Actions Cron Keepalive::Last commit on main was "
                f"{int(age_days)} days ago. GitHub disables scheduled workflows after 60 days "
                f"of repository inactivity; push a small commit or re-enable the workflow soon."
            )
    except Exception:
        return


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        description="US Flood & Hurricane E-Commerce Ad Decision Monitor"
    )
    parser.add_argument(
        "--dry-run-email",
        action="store_true",
        help="Skip real notification sending and write HTML preview to --preview-path.",
    )
    parser.add_argument(
        "--force-email",
        "--force-notify",
        dest="force_email",
        action="store_true",
        help="Ignore Strategy A debouncing/cooldown and force notification trigger.",
    )
    parser.add_argument(
        "--preview-path",
        default=str(DEFAULT_PREVIEW_PATH),
        help="Output path for dry-run email HTML preview.",
    )
    return parser.parse_args(argv)


def run_pipeline(
    *,
    dry_run_email: bool = False,
    force_email: bool = False,
    preview_path: str | Path = DEFAULT_PREVIEW_PATH,
) -> dict[str, Any]:
    """Execute full NOAA fetch -> scoring -> diff -> Gemini brief -> publish -> notify -> state flow."""
    load_dotenv()
    _check_gha_cron_keepalive()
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

    # Compute run-over-run diff and annotate metros BEFORE publishing or notifying
    diff = compute_state_diff(latest_doc, prev_state)
    annotate_metros_with_diff(latest_doc.get("metros") or [], diff)
    latest_doc["diff"] = diff

    DOCS_DATA_DIR.mkdir(parents=True, exist_ok=True)
    _write_json(DOCS_DATA_DIR / "latest.json", latest_doc, compact=True)
    append_history(latest_doc, DOCS_DATA_DIR / "history.json")
    layers_geojson = _call_build_geojson(raw_data, scoring_result)
    _write_json(DOCS_DATA_DIR / "layers.geojson", layers_geojson, compact=True)

    effective_force = force_email or _env_truthy("FORCE_EMAIL") or _env_truthy("FORCE_NOTIFY")
    should_send, reason = should_send_email(
        latest_doc,
        prev_state,
        force=effective_force,
        now_utc=now_utc,
    )

    dashboard_url = os.getenv("DASHBOARD_URL", "").strip()
    last_email_at = prev_state.get("last_email_at")
    notify_result: dict[str, Any]

    if dry_run_email:
        preview_target = Path(preview_path)
        preview_target.parent.mkdir(parents=True, exist_ok=True)
        html_content = render_email_html(
            latest_doc,
            reason,
            dashboard_url=dashboard_url,
            diff=diff,
        )
        preview_target.write_text(html_content, encoding="utf-8")
        notify_result = {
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
        html_body = render_email_html(
            latest_doc,
            reason,
            dashboard_url=dashboard_url,
            diff=diff,
        )
        text_body = render_email_text(
            latest_doc,
            reason,
            dashboard_url=dashboard_url,
            diff=diff,
        )
        payload = AlertPayload.from_latest_doc(
            latest_doc,
            reason,
            dashboard_url=dashboard_url,
            diff=diff,
            html_body=html_body,
            text_body=text_body,
        )
        notify_result = NotificationDispatcher().dispatch(payload)
        notify_result["should_send"] = True
        notify_result["reason"] = reason

        configured_count = int(notify_result.get("configured_count") or 0)
        sent_count = int(notify_result.get("sent_count") or 0)
        channel_results = notify_result.get("results") or []

        if configured_count == 0:
            print("[Notify Skipped] No notification channel configured; dashboard updated cleanly.")
        elif notify_result.get("sent"):
            last_email_at = latest_doc["generated_at_utc"]
            ok_channels = [str(r.get("channel")) for r in channel_results if r.get("sent")]
            fail_channels = [str(r.get("channel")) for r in channel_results if not r.get("sent")]
            msg = f"[Notify Sent] reason={reason}, sent={sent_count}/{configured_count}, channels={ok_channels}"
            if fail_channels:
                msg += f", failed={fail_channels}"
            print(msg)
        else:
            fail_summary = [
                f"{r.get('channel')}(status={r.get('status_code')})"
                for r in channel_results
            ]
            print(
                f"[Notify Failed] reason={reason}, sent=0/{configured_count}, "
                f"channels={fail_summary}"
            )
    else:
        notify_result = {"sent": False, "should_send": False, "reason": reason}
        print(f"[Notify Debounced] reason={reason}")

    top_affected_ids = [
        str(m.get("id"))
        for m in (latest_doc.get("metros") or [])
        if isinstance(m, dict) and float(m.get("score") or 0) > 0 and m.get("id")
    ]
    last_metro_scores = {
        str(m["id"]): int(round(float(m.get("score") or 0)))
        for m in (latest_doc.get("metros") or [])
        if isinstance(m, dict) and m.get("id")
    }
    new_state = {
        "last_level": str((latest_doc.get("signal") or {}).get("level") or "GREEN"),
        "last_email_at": last_email_at,
        "last_top_metros": top_affected_ids,
        "last_ad_index": int((latest_doc.get("signal") or {}).get("ad_index") or 0),
        "last_run_utc": latest_doc["generated_at_utc"],
        "last_metro_scores": last_metro_scores,
    }
    save_state(new_state, STATE_FILE)

    return {
        "latest_doc": latest_doc,
        "email_result": notify_result,
        "notify_result": notify_result,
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
