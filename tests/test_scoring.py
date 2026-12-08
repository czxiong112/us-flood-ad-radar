"""Unit tests for the weather signal scoring and ad decision engine."""

from __future__ import annotations

from datetime import datetime, timezone

from src.config.settings import load_metros, load_profile
from src.scoring import evaluate_weather_signals


def _square_around(lat: float, lon: float, half_deg: float = 0.5) -> dict:
    return {
        "type": "Polygon",
        "coordinates": [[
            [lon - half_deg, lat - half_deg],
            [lon + half_deg, lat - half_deg],
            [lon + half_deg, lat + half_deg],
            [lon - half_deg, lat + half_deg],
            [lon - half_deg, lat - half_deg],
        ]],
    }


def _empty_raw() -> dict:
    return {
        "fetched_at_utc": "2026-09-01T12:00:00Z",
        "source_health": [],
        "wpc_ero": {1: [], 2: [], 3: [], 4: [], 5: []},
        "cpc_3_7": [],
        "cpc_8_14": [],
        "river_flood": [],
        "wpc_qpf_7d": [],
        "nhc": {
            "active_storms": [],
            "dev_7d_features": [],
            "cone_features": [],
            "track_features": [],
            "rss_summaries": [],
        },
        "nws_alerts": [],
        "discussions": {"wpc_qpf": "", "wpc_extended": "", "nhc_summary": ""},
    }


def test_green_calm_and_minor_marginal() -> None:
    metros = load_metros()
    profile = load_profile()
    now = datetime(2026, 9, 1, 12, 0, tzinfo=timezone.utc)

    # 1. Totally calm
    res_calm = evaluate_weather_signals(_empty_raw(), metros, profile, now_utc=now)
    assert res_calm["signal"]["level"] == "GREEN"
    assert res_calm["signal"]["ad_index"] == 0
    assert res_calm["signal"]["affected_metro_count"] == 0
    assert len(res_calm["metros"]) == 45
    assert len(res_calm["timeline"]) == 4
    assert res_calm["rule_brief"]["headline"]

    # 2. Few small cities with Marginal ERO Day 2 -> still GREEN (<30)
    raw_minor = _empty_raw()
    savannah = next(m for m in metros if m["id"] == "savannah_ga")
    charleston = next(m for m in metros if m["id"] == "charleston_sc")
    raw_minor["wpc_ero"][2] = [
        {"type": "Feature", "geometry": _square_around(savannah["lat"], savannah["lon"]), "properties": {"dn": 1}},
        {"type": "Feature", "geometry": _square_around(charleston["lat"], charleston["lon"]), "properties": {"dn": 1}},
    ]
    res_minor = evaluate_weather_signals(raw_minor, metros, profile, now_utc=now)
    assert res_minor["signal"]["level"] == "GREEN"
    assert res_minor["signal"]["ad_index"] < 30
    assert res_minor["signal"]["affected_metro_count"] == 2


def test_west_coast_atmospheric_river_yellow() -> None:
    metros = load_metros()
    profile = load_profile()
    raw = _empty_raw()

    # SF, Sacramento, Seattle, Portland get Slight ERO Day 2 + CPC 3-7 Heavy Precip + 3.2" QPF
    targets = ["san_francisco_ca", "sacramento_ca", "seattle_wa", "portland_or"]
    for mid in targets:
        m = next(x for x in metros if x["id"] == mid)
        geom = _square_around(m["lat"], m["lon"])
        raw["wpc_ero"][2].append({"type": "Feature", "geometry": geom, "properties": {"dn": 2}})
        raw["cpc_3_7"].append({"type": "Feature", "geometry": geom, "properties": {"label": "Heavy Precipitation"}})
        raw["wpc_qpf_7d"].append({"type": "Feature", "geometry": geom, "properties": {"qpf": 3.2}})

    res = evaluate_weather_signals(raw, metros, profile)
    assert res["signal"]["level"] == "YELLOW"
    assert 30 <= res["signal"]["ad_index"] < 60
    assert res["signal"]["affected_metro_count"] == 4
    assert res["signal"]["price_gouging_notice"] != ""


def test_southeast_hurricane_and_moderate_ero_red() -> None:
    metros = load_metros()
    profile = load_profile()
    raw = _empty_raw()

    raw["nhc"]["active_storms"] = [
        {
            "id": "AL092026",
            "name": "Helene",
            "classification": "Hurricane",
            "intensity": 115,
            "pressure": 958,
            "movement": "NNE at 14 mph",
            "latitudeNumeric": 25.2,
            "longitudeNumeric": -81.0,
            "basin": "Atlantic",
        }
    ]

    for mid in ["miami_fl", "tampa_fl", "orlando_fl", "jacksonville_fl"]:
        m = next(x for x in metros if x["id"] == mid)
        geom = _square_around(m["lat"], m["lon"])
        raw["nhc"]["cone_features"].append(
            {"type": "Feature", "geometry": geom, "properties": {"stormname": "Helene", "stormtype": "Hurricane"}}
        )
        raw["wpc_ero"][3].append({"type": "Feature", "geometry": geom, "properties": {"dn": 3}})
        raw["nws_alerts"].append(
            {"type": "Feature", "geometry": geom, "properties": {"event": "Hurricane Watch", "severity": "Extreme"}}
        )

    res = evaluate_weather_signals(raw, metros, profile)
    assert res["signal"]["level"] == "RED"
    assert res["signal"]["ad_index"] >= 60
    assert res["signal"]["active_storms_count"] == 1
    assert res["active_storms"][0]["name"] == "Helene"
    assert res["metros"][0]["score"] == 100
    assert "红灯" in res["rule_brief"]["headline"]


def test_moderate_ero_scales_with_population() -> None:
    metros = load_metros()
    profile = load_profile()

    # Small city (<1M pop) with Moderate ERO -> YELLOW (not nationwide RED)
    raw_small = _empty_raw()
    savannah = next(m for m in metros if m["id"] == "savannah_ga")
    raw_small["wpc_ero"][3].append(
        {"type": "Feature", "geometry": _square_around(savannah["lat"], savannah["lon"]), "properties": {"dn": 3}}
    )
    res_small = evaluate_weather_signals(raw_small, metros, profile)
    assert res_small["signal"]["level"] == "YELLOW"
    assert 30 <= res_small["signal"]["ad_index"] < 60

    # Mega-metro (>=10M pop) with Moderate ERO -> RED (>=60)
    raw_mega = _empty_raw()
    nyc = next(m for m in metros if m["id"] == "new_york_ny")
    raw_mega["wpc_ero"][3].append(
        {"type": "Feature", "geometry": _square_around(nyc["lat"], nyc["lon"]), "properties": {"dn": 3}}
    )
    res_mega = evaluate_weather_signals(raw_mega, metros, profile)
    assert res_mega["signal"]["level"] == "RED"
    assert res_mega["signal"]["ad_index"] >= 60


def test_ero_takes_max_weighted_not_sum() -> None:
    metros = load_metros()
    profile = load_profile()
    raw = _empty_raw()
    atlanta = next(m for m in metros if m["id"] == "atlanta_ga")  # flood_factor=1.15
    geom = _square_around(atlanta["lat"], atlanta["lon"])

    # Day 2 Slight (30 * 1.1 = 33) AND Day 3 Moderate (60 * 1.1 = 66)
    raw["wpc_ero"][2].append({"type": "Feature", "geometry": geom, "properties": {"dn": 2}})
    raw["wpc_ero"][3].append({"type": "Feature", "geometry": geom, "properties": {"dn": 3}})

    res = evaluate_weather_signals(raw, metros, profile)
    atl_res = next(m for m in res["metros"] if m["id"] == "atlanta_ga")
    # Expected max weighted ERO is 66 * 1.15 = 75.9 -> 76 (NOT (33+66)*1.15 = 100)
    assert atl_res["score"] == 76
    ero_sigs = [s for s in atl_res["signals"] if s["source"] == "wpc_ero"]
    assert len(ero_sigs) == 2


def test_day1_tail_warning_anti_burn() -> None:
    metros = load_metros()
    profile = load_profile()
    raw = _empty_raw()

    for mid in ["houston_tx", "new_orleans_la"]:
        m = next(x for x in metros if x["id"] == mid)
        geom = _square_around(m["lat"], m["lon"])
        # Only Day 1 ERO + NWS Flood Warning (already happening / too late for 2-day delivery)
        raw["wpc_ero"][1].append({"type": "Feature", "geometry": geom, "properties": {"dn": 2}})
        raw["nws_alerts"].append(
            {"type": "Feature", "geometry": geom, "properties": {"event": "Flood Warning", "severity": "Severe"}}
        )

    res = evaluate_weather_signals(raw, metros, profile)
    houston_res = next(m for m in res["metros"] if m["id"] == "houston_tx")
    assert houston_res["tail_warning"] is True
    assert res["signal"]["tail_only_warning"] is True
    assert res["signal"]["level"] == "GREEN"
    assert res["signal"]["ad_index"] < 30
    assert "尾声" in res["signal"]["budget_hint"]


def test_custom_delivery_lead_days() -> None:
    metros = load_metros()
    houston = next(m for m in metros if m["id"] == "houston_tx")
    geom = _square_around(houston["lat"], houston["lon"])

    # Scenario A: Only Day 2 Slight ERO
    raw_day2 = _empty_raw()
    raw_day2["wpc_ero"][2].append({"type": "Feature", "geometry": geom, "properties": {"dn": 2}})

    # With 2-day lead time, Day 2 is in golden window -> NOT tail_warning
    profile_fast = {**load_profile(), "delivery_lead_days": 2}
    res_fast = evaluate_weather_signals(raw_day2, metros, profile_fast)
    h_fast = next(m for m in res_fast["metros"] if m["id"] == "houston_tx")
    assert h_fast["tail_warning"] is False

    # With 4-day lead time, Day 2 arrives too late -> tail_warning=True and lower score
    profile_slow = {**load_profile(), "delivery_lead_days": 4}
    res_slow = evaluate_weather_signals(raw_day2, metros, profile_slow)
    h_slow = next(m for m in res_slow["metros"] if m["id"] == "houston_tx")
    assert h_slow["tail_warning"] is True
    assert h_slow["score"] < h_fast["score"]

    # Scenario B: With 1-day lead time, Day 1 ERO is deliverable in time -> NOT tail_warning
    raw_day1 = _empty_raw()
    raw_day1["wpc_ero"][1].append({"type": "Feature", "geometry": geom, "properties": {"dn": 2}})
    profile_prime = {**load_profile(), "delivery_lead_days": 1}
    res_prime = evaluate_weather_signals(raw_day1, metros, profile_prime)
    h_prime = next(m for m in res_prime["metros"] if m["id"] == "houston_tx")
    assert h_prime["tail_warning"] is False
