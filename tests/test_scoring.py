"""Unit tests for the weather signal scoring and ad decision engine."""

from __future__ import annotations

from datetime import datetime, timezone

from src.config.settings import load_metros, load_profile
from src.scoring import evaluate_weather_signals, inches_to_dual_str
from src.state import DEFAULT_STATE, annotate_metros_with_diff, compute_state_diff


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


def test_hazsimp_plain_zh_dual_units_and_stage_scores() -> None:
    assert inches_to_dual_str(2.5) == '64mm (2.5")'

    metros = load_metros()
    profile = load_profile()
    raw = _empty_raw()

    miami = next(m for m in metros if m["id"] == "miami_fl")
    geom = _square_around(miami["lat"], miami["lon"])

    raw["wpc_ero"][1].append({"type": "Feature", "geometry": geom, "properties": {"dn": 2}})
    raw["wpc_ero"][2].append({"type": "Feature", "geometry": geom, "properties": {"dn": 3}})
    raw["wpc_ero"][3].append({"type": "Feature", "geometry": geom, "properties": {"dn": 4}})
    raw["wpc_qpf_7d"].append({"type": "Feature", "geometry": geom, "properties": {"qpf": 2.5}})
    raw["nhc"]["cone_features"].append(
        {"type": "Feature", "geometry": geom, "properties": {"stormname": "Delta", "stormtype": "Hurricane"}}
    )
    raw["nhc"]["dev_7d_features"].append(
        {"type": "Feature", "geometry": geom, "properties": {"prob7day": "70%"}}
    )
    raw["cpc_3_7"].append({"type": "Feature", "geometry": geom, "properties": {"label": "Flooding Likely"}})
    raw["cpc_8_14"].append({"type": "Feature", "geometry": geom, "properties": {"label": "Heavy Precipitation"}})
    raw["river_flood"].append({"type": "Feature", "geometry": geom, "properties": {"outlook": "Likely"}})
    raw["nws_alerts"].append({"type": "Feature", "geometry": geom, "properties": {"event": "Flood Watch"}})
    raw["nws_alerts"].append({"type": "Feature", "geometry": geom, "properties": {"event": "Flood Warning"}})

    res = evaluate_weather_signals(raw, metros, profile)
    miami_res = next(m for m in res["metros"] if m["id"] == "miami_fl")

    # Every signal must have plain_zh and action_hint
    assert len(miami_res["signals"]) >= 10
    for sig in miami_res["signals"]:
        assert isinstance(sig.get("plain_zh"), str) and sig["plain_zh"].strip()
        assert isinstance(sig.get("action_hint"), str) and sig["action_hint"].strip()

    qpf_sig = next(s for s in miami_res["signals"] if s["source"] == "wpc_qpf_7d")
    assert '64mm (2.5")' in qpf_sig["plain_zh"]

    ero_mod = next(s for s in miami_res["signals"] if s["source"] == "wpc_ero" and s["dn"] == 3)
    assert "40%" in ero_mod["plain_zh"]

    ero_high = next(s for s in miami_res["signals"] if s["source"] == "wpc_ero" and s["dn"] == 4)
    assert "70%" in ero_high["plain_zh"]

    cone_sig = next(s for s in miami_res["signals"] if s["source"] == "nhc_cone")
    assert "67%" in cone_sig["plain_zh"]

    watch_sig = next(s for s in miami_res["signals"] if s["source"] == "nws_alerts" and "Watch" in s["label"])
    assert "12–48h" in watch_sig["plain_zh"]
    assert watch_sig["action_hint"] == "黄金窗加投"

    warn_sig = next(s for s in miami_res["signals"] if s["source"] == "nws_alerts" and "Warning" in s["label"])
    assert "0–12h" in warn_sig["plain_zh"]
    assert warn_sig["action_hint"] == "临灾防空烧"

    # Per-metro stage_scores must exist on all 45 metros and match timeline buckets
    for m in res["metros"]:
        ss = m["stage_scores"]
        assert set(ss.keys()) == {"day1", "day2_5", "day3_7", "day8_14"}
        for v in ss.values():
            assert isinstance(v, int) and 0 <= v <= 100

    assert miami_res["stage_scores"]["day1"] > 0
    assert miami_res["stage_scores"]["day2_5"] == 100
    assert miami_res["stage_scores"]["day3_7"] > 0
    assert miami_res["stage_scores"]["day8_14"] > 0

    tl_by_id = {t["id"]: t for t in res["timeline"]}
    assert tl_by_id["day_1"]["top_metros"][0]["score"] == miami_res["stage_scores"]["day1"]
    assert tl_by_id["day_2_5"]["top_metros"][0]["score"] == miami_res["stage_scores"]["day2_5"]
    assert tl_by_id["day_3_7"]["top_metros"][0]["score"] == miami_res["stage_scores"]["day3_7"]
    assert tl_by_id["day_8_14"]["top_metros"][0]["score"] == miami_res["stage_scores"]["day8_14"]


def test_profile_and_rule_brief_platform_actions_and_guardrails() -> None:
    profile = load_profile()
    assert "platform_routing" in profile
    assert "Amazon SP / SB" in profile["platform_routing"]["national_budget_platforms"]
    assert "Google Ads" in profile["platform_routing"]["geo_targeted_platforms"]
    assert "compliance_guardrails" in profile
    assert "Repricer" in profile["compliance_guardrails"]["price_gouging_rule"]
    assert "LSR" in profile["compliance_guardrails"]["fbm_lsr_guard"]

    metros = load_metros()
    raw = _empty_raw()
    houston = next(m for m in metros if m["id"] == "houston_tx")
    geom = _square_around(houston["lat"], houston["lon"])
    raw["wpc_ero"][2].append({"type": "Feature", "geometry": geom, "properties": {"dn": 3}})

    res = evaluate_weather_signals(raw, metros, profile)
    rb = res["rule_brief"]
    assert "platform_actions" in rb
    assert "amazon_walmart_sp" in rb["platform_actions"]
    assert "google_meta_dsp" in rb["platform_actions"]
    assert "Top-of-Search" in rb["platform_actions"]["amazon_walmart_sp"]
    assert "TX" in rb["platform_actions"]["google_meta_dsp"]
    assert "10%–20%" in rb["risk_notes"]
    assert "Repricer" in rb["risk_notes"]
    assert "LSR" in rb["risk_notes"]


def test_state_diff_and_annotate_metros() -> None:
    assert "last_metro_scores" in DEFAULT_STATE
    assert DEFAULT_STATE["last_metro_scores"] == {}

    metros_now = [
        {"id": "miami_fl", "name_zh": "迈阿密", "name_en": "Miami, FL", "state": "FL", "pop_millions": 6.1, "score": 45},
        {"id": "houston_tx", "name_zh": "休斯顿", "name_en": "Houston, TX", "state": "TX", "pop_millions": 7.3, "score": 32},
        {"id": "atlanta_ga", "name_zh": "亚特兰大", "name_en": "Atlanta, GA", "state": "GA", "pop_millions": 6.3, "score": 52},
        {"id": "tampa_fl", "name_zh": "坦帕", "name_en": "Tampa, FL", "state": "FL", "pop_millions": 3.3, "score": 10},
        {"id": "dallas_tx", "name_zh": "达拉斯", "name_en": "Dallas, TX", "state": "TX", "pop_millions": 8.1, "score": 20},
        {"id": "seattle_wa", "name_zh": "西雅图", "name_en": "Seattle, WA", "state": "WA", "pop_millions": 4.0, "score": 0},
    ]
    latest_doc = {
        "generated_at_utc": "2026-09-15T12:00:00Z",
        "signal": {"ad_index": 58, "level": "YELLOW"},
        "metros": metros_now,
    }

    # 1. No previous state
    diff_none = compute_state_diff(latest_doc, None)
    assert diff_none["has_prev"] is False
    assert diff_none["ad_index_delta"] is None
    assert diff_none["score_deltas"] == {}
    annotate_metros_with_diff(metros_now, diff_none)
    assert all(m["score_delta"] is None and m["diff_status"] is None for m in metros_now)

    # 2. With previous state
    prev_state = {
        "last_run_utc": "2026-09-15T06:00:00Z",
        "last_level": "YELLOW",
        "last_ad_index": 40,
        "last_metro_scores": {
            "miami_fl": 0,      # newly_entered (0 -> 45)
            "houston_tx": 25,   # escalated via level jump (25 GREEN -> 32 YELLOW, delta +7)
            "atlanta_ga": 38,   # escalated via delta >= 10 (38 -> 52, delta +14)
            "tampa_fl": 65,     # cooled_down (65 >= 30 -> 10 < 30)
            "dallas_tx": 25,    # down (25 -> 20, not cooled since prev < 30)
            "seattle_wa": 0,    # flat (0 -> 0)
        },
    }
    diff = compute_state_diff(latest_doc, prev_state)
    assert diff["has_prev"] is True
    assert diff["hours_since_prev"] == 6.0
    assert diff["ad_index_delta"] == 18
    assert [x["id"] for x in diff["newly_entered"]] == ["miami_fl"]
    assert {x["id"] for x in diff["escalated"]} == {"houston_tx", "atlanta_ga"}
    assert [x["id"] for x in diff["cooled_down"]] == ["tampa_fl"]
    assert diff["score_deltas"]["miami_fl"] == 45
    assert diff["score_deltas"]["tampa_fl"] == -55

    annotate_metros_with_diff(metros_now, diff)
    by_id = {m["id"]: m for m in metros_now}
    assert by_id["miami_fl"]["diff_status"] == "new" and by_id["miami_fl"]["score_delta"] == 45
    assert by_id["houston_tx"]["diff_status"] == "up" and by_id["houston_tx"]["score_delta"] == 7
    assert by_id["atlanta_ga"]["diff_status"] == "up" and by_id["atlanta_ga"]["score_delta"] == 14
    assert by_id["tampa_fl"]["diff_status"] == "cooled" and by_id["tampa_fl"]["score_delta"] == -55
    assert by_id["dallas_tx"]["diff_status"] == "down" and by_id["dallas_tx"]["score_delta"] == -5
    assert by_id["seattle_wa"]["diff_status"] == "flat" and by_id["seattle_wa"]["score_delta"] == 0
