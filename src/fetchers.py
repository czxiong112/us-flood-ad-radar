"""NOAA / NWS / NHC data fetchers with exponential-backoff retry and fault isolation."""

from __future__ import annotations

import html
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any

import requests

from src.config.settings import (
    MAX_REQUEST_RETRIES,
    NHC_LAYER_IDS,
    NOAA_ENDPOINTS,
    REQUEST_TIMEOUT_SECONDS,
    USER_AGENT,
)

_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
_ARCGIS_QUERY_PARAMS = {"where": "1=1", "outFields": "*", "f": "geojson"}
_NWS_ALERT_PARAMS = [
    ("status", "actual"),
    ("event", "Flood Watch"),
    ("event", "Flash Flood Watch"),
    ("event", "Hurricane Watch"),
    ("event", "Tropical Storm Watch"),
    ("event", "Hurricane Warning"),
    ("event", "Tropical Storm Warning"),
    ("event", "Flood Warning"),
]
_DISCUSSION_MAX_CHARS = 2500


def _request_with_retry(
    session: requests.Session,
    url: str,
    *,
    params: Any = None,
    headers: dict[str, str] | None = None,
    timeout: int = REQUEST_TIMEOUT_SECONDS,
    max_retries: int = MAX_REQUEST_RETRIES,
    backoff_base: float = 1.0,
) -> requests.Response:
    """Perform HTTP GET with exponential backoff retry on transient errors."""
    merged_headers = {"User-Agent": USER_AGENT}
    if headers:
        merged_headers.update(headers)

    last_exc: Exception | None = None
    for attempt in range(max(1, max_retries)):
        try:
            resp = session.get(
                url,
                params=params,
                headers=merged_headers,
                timeout=timeout,
            )
            if resp.status_code in _RETRYABLE_STATUS_CODES and attempt < max_retries - 1:
                time.sleep(backoff_base * (2 ** attempt))
                continue
            resp.raise_for_status()
            return resp
        except requests.RequestException as exc:
            last_exc = exc
            if attempt < max_retries - 1:
                time.sleep(backoff_base * (2 ** attempt))
                continue
            raise
    assert last_exc is not None
    raise last_exc


def _fetch_geojson_features(session: requests.Session, url: str, params: Any = None, headers: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """Fetch a GeoJSON endpoint and return its features list."""
    resp = _request_with_retry(session, url, params=params, headers=headers)
    payload = resp.json()
    if isinstance(payload, dict) and payload.get("error"):
        err = payload["error"]
        raise RuntimeError(f"ArcGIS error {err.get('code')}: {err.get('message')}")
    features = payload.get("features") if isinstance(payload, dict) else None
    return list(features) if isinstance(features, list) else []


def _clean_wpc_discussion(raw_html: str, max_chars: int = _DISCUSSION_MAX_CHARS) -> str:
    """Extract and clean WPC discussion text from HTML, keeping up to max_chars."""
    if not raw_html:
        return ""
    pre_match = re.search(r"<pre[^>]*>(.*?)</pre>", raw_html, flags=re.IGNORECASE | re.DOTALL)
    body = pre_match.group(1) if pre_match else raw_html
    body = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", body, flags=re.IGNORECASE | re.DOTALL)
    body = re.sub(r"<[^>]+>", " ", body)
    text = html.unescape(body)
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
    cleaned_lines: list[str] = []
    prev_blank = False
    for line in lines:
        if not line:
            if not prev_blank and cleaned_lines:
                cleaned_lines.append("")
            prev_blank = True
        else:
            cleaned_lines.append(line)
            prev_blank = False
    cleaned = "\n".join(cleaned_lines).strip()
    return cleaned[:max_chars]


def _parse_nhc_rss(xml_text: str, basin_label: str) -> list[dict[str, str]]:
    """Parse NHC RSS XML feed into concise summary entries."""
    if not xml_text:
        return []
    root = ET.fromstring(xml_text.strip())
    items: list[dict[str, str]] = []
    for item in root.findall("./channel/item"):
        title = (item.findtext("title") or "").strip()
        desc_raw = item.findtext("description") or ""
        desc = html.unescape(re.sub(r"<[^>]+>", " ", desc_raw))
        desc = re.sub(r"\s+", " ", desc).strip()
        pub_date = (item.findtext("pubDate") or "").strip()
        if title or desc:
            items.append(
                {
                    "basin": basin_label,
                    "title": title,
                    "summary": desc[:500],
                    "pub_date": pub_date,
                }
            )
    return items[:8]


def _filter_qpf_features(features: list[dict[str, Any]], min_inches: float = 2.0) -> list[dict[str, Any]]:
    """Keep only WPC 7-day QPF polygons >= min_inches."""
    kept: list[dict[str, Any]] = []
    for feat in features:
        props = feat.get("properties") or {}
        raw_val = props.get("qpf", props.get("QPF", props.get("qpf_inches")))
        try:
            qpf_val = float(raw_val)
        except (TypeError, ValueError):
            continue
        if qpf_val >= min_inches:
            kept.append(feat)
    return kept


def _detect_active_basins(active_storms: list[dict[str, Any]]) -> set[str]:
    """Infer active NHC basins ('at', 'ep') from activeStorms entries."""
    basins: set[str] = set()
    for storm in active_storms:
        sid = str(storm.get("id") or storm.get("stormId") or "").lower()
        basin = str(storm.get("basin") or "").lower()
        if sid.startswith("al") or sid.startswith("at") or "atlantic" in basin:
            basins.add("at")
        elif sid.startswith("ep") or "pacific" in basin:
            basins.add("ep")
    return basins or {"at", "ep"}


def fetch_all_noaa_data(session: requests.Session | None = None) -> dict[str, Any]:
    """Fetch all required NOAA, NHC, WPC, CPC, and NWS datasets with fault isolation."""
    own_session = session is None
    sess = session or requests.Session()
    source_health: list[dict[str, Any]] = []

    def record_health(source_id: str, name: str, ok: bool, count: int, error: str | None = None) -> None:
        source_health.append(
            {
                "id": source_id,
                "name": name,
                "ok": ok,
                "feature_count": count,
                "error": error,
            }
        )

    def safe_geojson(source_id: str, name: str, url: str, params: Any = None, headers: dict[str, str] | None = None) -> list[dict[str, Any]]:
        try:
            feats = _fetch_geojson_features(sess, url, params=params, headers=headers)
            record_health(source_id, name, True, len(feats), None)
            return feats
        except Exception as exc:
            record_health(source_id, name, False, 0, str(exc))
            return []

    try:
        # 1. WPC ERO Day 1..5 (MapServer layers 0..4)
        wpc_ero: dict[int, list[dict[str, Any]]] = {1: [], 2: [], 3: [], 4: [], 5: []}
        ero_base = NOAA_ENDPOINTS["wpc_ero_base"].rstrip("/")
        for day in range(1, 6):
            layer_id = day - 1
            wpc_ero[day] = safe_geojson(
                f"wpc_ero_d{day}",
                f"WPC Excessive Rainfall Day {day}",
                f"{ero_base}/{layer_id}/query",
                params=_ARCGIS_QUERY_PARAMS,
            )

        # 2. CPC 3-7 Day (layer 4) & 8-14 Day (layer 6) Precipitation/Flooding Hazards
        cpc_base = NOAA_ENDPOINTS["cpc_hazards_base"].rstrip("/")
        cpc_3_7 = safe_geojson(
            "cpc_3_7",
            "CPC 3-7 Day Hazards",
            f"{cpc_base}/4/query",
            params=_ARCGIS_QUERY_PARAMS,
        )
        cpc_8_14 = safe_geojson(
            "cpc_8_14",
            "CPC 8-14 Day Hazards",
            f"{cpc_base}/6/query",
            params=_ARCGIS_QUERY_PARAMS,
        )

        # 3. Significant River Flood Outlook
        river_flood = safe_geojson(
            "river_flood",
            "WPC Significant River Flood Outlook",
            NOAA_ENDPOINTS["sig_river_flood"],
            params=_ARCGIS_QUERY_PARAMS,
        )

        # 4. WPC 7-Day QPF (filter >= 2.0 inches)
        try:
            raw_qpf = _fetch_geojson_features(
                sess,
                NOAA_ENDPOINTS["wpc_qpf_7d"],
                params=_ARCGIS_QUERY_PARAMS,
            )
            wpc_qpf_7d = _filter_qpf_features(raw_qpf, min_inches=2.0)
            record_health("wpc_qpf_7d", "WPC 7-Day QPF (>=2in)", True, len(wpc_qpf_7d), None)
        except Exception as exc:
            wpc_qpf_7d = []
            record_health("wpc_qpf_7d", "WPC 7-Day QPF (>=2in)", False, 0, str(exc))

        # 5. NHC CurrentStorms.json
        active_storms: list[dict[str, Any]] = []
        try:
            resp = _request_with_retry(sess, NOAA_ENDPOINTS["nhc_current_storms"])
            cs_json = resp.json()
            storms = cs_json.get("activeStorms") if isinstance(cs_json, dict) else None
            active_storms = list(storms) if isinstance(storms, list) else []
            record_health("nhc_current_storms", "NHC Active Storms", True, len(active_storms), None)
        except Exception as exc:
            record_health("nhc_current_storms", "NHC Active Storms", False, 0, str(exc))

        # 6. NHC 7-Day Tropical Development Area (layer 3)
        nhc_base = NOAA_ENDPOINTS["nhc_mapserver_base"].rstrip("/")
        dev_7d_features = safe_geojson(
            "nhc_dev_7d",
            "NHC 7-Day Development Area",
            f"{nhc_base}/{NHC_LAYER_IDS['dev_7d']}/query",
            params=_ARCGIS_QUERY_PARAMS,
        )

        # 7. NHC Active Storm Cones & Tracks (only queried when activeStorms is non-empty)
        cone_features: list[dict[str, Any]] = []
        track_features: list[dict[str, Any]] = []
        if active_storms:
            basins = _detect_active_basins(active_storms)
            cone_layer_ids: list[int] = []
            track_layer_ids: list[int] = []
            if "at" in basins:
                cone_layer_ids.extend(NHC_LAYER_IDS["at_cone"])
                track_layer_ids.extend(NHC_LAYER_IDS["at_track"])
            if "ep" in basins:
                cone_layer_ids.extend(NHC_LAYER_IDS["ep_cone"])
                track_layer_ids.extend(NHC_LAYER_IDS["ep_track"])

            cone_errors: list[str] = []
            for lid in cone_layer_ids:
                try:
                    cone_features.extend(
                        _fetch_geojson_features(
                            sess,
                            f"{nhc_base}/{lid}/query",
                            params=_ARCGIS_QUERY_PARAMS,
                        )
                    )
                except Exception as exc:
                    cone_errors.append(f"layer {lid}: {exc}")

            for lid in track_layer_ids:
                try:
                    track_features.extend(
                        _fetch_geojson_features(
                            sess,
                            f"{nhc_base}/{lid}/query",
                            params=_ARCGIS_QUERY_PARAMS,
                        )
                    )
                except Exception as exc:
                    cone_errors.append(f"layer {lid}: {exc}")

            total_ct = len(cone_features) + len(track_features)
            ok = not (cone_errors and total_ct == 0)
            record_health(
                "nhc_cones_tracks",
                "NHC Storm Cones & Tracks",
                ok,
                total_ct,
                "; ".join(cone_errors) if cone_errors else None,
            )
        else:
            record_health("nhc_cones_tracks", "NHC Storm Cones & Tracks", True, 0, None)

        # 8. NWS Active Alerts (exact tuple params, no comma-join, no limit)
        nws_alerts = safe_geojson(
            "nws_alerts",
            "NWS Active Flood/Tropical Alerts",
            NOAA_ENDPOINTS["nws_alerts"],
            params=_NWS_ALERT_PARAMS,
            headers={"Accept": "application/geo+json"},
        )

        # 9. NHC RSS Summaries (AT & EP)
        rss_summaries: list[dict[str, str]] = []
        for rss_id, rss_name, basin_label in (
            ("nhc_rss_at", "NHC Atlantic RSS", "Atlantic"),
            ("nhc_rss_ep", "NHC East Pacific RSS", "East Pacific"),
        ):
            try:
                resp = _request_with_retry(sess, NOAA_ENDPOINTS[rss_id])
                parsed = _parse_nhc_rss(resp.text, basin_label)
                rss_summaries.extend(parsed)
                record_health(rss_id, rss_name, True, len(parsed), None)
            except Exception as exc:
                record_health(rss_id, rss_name, False, 0, str(exc))

        nhc_summary_lines = [
            f"[{item['basin']}] {item['title']}: {item['summary']}"
            for item in rss_summaries
        ]
        nhc_summary = "\n".join(nhc_summary_lines)[:_DISCUSSION_MAX_CHARS]

        # 10. WPC Discussions (QPF & Extended)
        wpc_qpf_disc = ""
        try:
            resp = _request_with_retry(sess, NOAA_ENDPOINTS["wpc_disc_qpf"])
            wpc_qpf_disc = _clean_wpc_discussion(resp.text)
            record_health("wpc_disc_qpf", "WPC QPF Discussion", True, 1 if wpc_qpf_disc else 0, None)
        except Exception as exc:
            record_health("wpc_disc_qpf", "WPC QPF Discussion", False, 0, str(exc))

        wpc_ext_disc = ""
        try:
            resp = _request_with_retry(sess, NOAA_ENDPOINTS["wpc_disc_ext"])
            wpc_ext_disc = _clean_wpc_discussion(resp.text)
            record_health("wpc_disc_ext", "WPC Extended Discussion", True, 1 if wpc_ext_disc else 0, None)
        except Exception as exc:
            record_health("wpc_disc_ext", "WPC Extended Discussion", False, 0, str(exc))

        return {
            "fetched_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "source_health": source_health,
            "wpc_ero": wpc_ero,
            "cpc_3_7": cpc_3_7,
            "cpc_8_14": cpc_8_14,
            "river_flood": river_flood,
            "wpc_qpf_7d": wpc_qpf_7d,
            "nhc": {
                "active_storms": active_storms,
                "dev_7d_features": dev_7d_features,
                "cone_features": cone_features,
                "track_features": track_features,
                "rss_summaries": rss_summaries,
            },
            "nws_alerts": nws_alerts,
            "discussions": {
                "wpc_qpf": wpc_qpf_disc,
                "wpc_extended": wpc_ext_disc,
                "nhc_summary": nhc_summary,
            },
        }
    finally:
        if own_session:
            sess.close()
