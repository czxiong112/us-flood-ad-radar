"""Unit tests for spatial geometry and web GeoJSON generation."""

from __future__ import annotations

import json
import math

from src.geo import (
    build_web_layers_geojson,
    metro_hits_geometry,
    point_in_polygon,
    point_in_ring,
)


def test_point_in_ring_basic_and_boundary() -> None:
    square = [[0.0, 0.0], [10.0, 0.0], [10.0, 10.0], [0.0, 10.0], [0.0, 0.0]]
    assert point_in_ring(5.0, 5.0, square) is True
    assert point_in_ring(12.0, 5.0, square) is False
    # Boundary edge & vertex must count as hit
    assert point_in_ring(0.0, 5.0, square) is True
    assert point_in_ring(10.0, 10.0, square) is True
    # Unclosed ring and degenerate ring
    assert point_in_ring(5.0, 5.0, square[:-1]) is True
    assert point_in_ring(0.0, 0.0, [[0.0, 0.0], [1.0, 1.0]]) is False


def test_point_in_ring_concave_polygon() -> None:
    # U-shaped concave polygon
    u_shape = [
        [0.0, 0.0],
        [10.0, 0.0],
        [10.0, 10.0],
        [7.0, 10.0],
        [7.0, 3.0],
        [3.0, 3.0],
        [3.0, 10.0],
        [0.0, 10.0],
        [0.0, 0.0],
    ]
    assert point_in_ring(1.5, 8.0, u_shape) is True
    assert point_in_ring(8.5, 8.0, u_shape) is True
    assert point_in_ring(5.0, 1.5, u_shape) is True
    # Inside the U notch is outside the polygon
    assert point_in_ring(5.0, 6.0, u_shape) is False


def test_point_in_polygon_with_hole() -> None:
    outer = [[0.0, 0.0], [10.0, 0.0], [10.0, 10.0], [0.0, 10.0], [0.0, 0.0]]
    hole = [[3.0, 3.0], [7.0, 3.0], [7.0, 7.0], [3.0, 7.0], [3.0, 3.0]]
    coords = [outer, hole]
    assert point_in_polygon(1.5, 1.5, coords) is True
    assert point_in_polygon(5.0, 5.0, coords) is False
    assert point_in_polygon(11.0, 5.0, coords) is False


def test_metro_hits_geometry_5_point_sampling_and_cos_lat() -> None:
    # Seattle around lat 47.6062, lon -122.3321
    metro = {"lat": 47.6062, "lon": -122.3321}
    # cos(47.6 deg) ~ 0.674 -> lon_offset ~ 0.22 / 0.674 ~ 0.326 deg
    # Place polygon purely to the east touching center+0.28 deg (outside naive 0.22 lon, inside cos-adjusted 0.326 lon!)
    east_edge_lon = -122.3321 + 0.25
    far_east_lon = -122.3321 + 0.40
    poly = {
        "type": "Polygon",
        "coordinates": [[
            [east_edge_lon, 47.4],
            [far_east_lon, 47.4],
            [far_east_lon, 47.8],
            [east_edge_lon, 47.8],
            [east_edge_lon, 47.4],
        ]],
    }
    assert metro_hits_geometry(metro, poly, offset_deg=0.22) is True
    # Center-only (offset_deg=0) misses it
    assert metro_hits_geometry(metro, poly, offset_deg=0.0) is False
    # None geometry returns False
    assert metro_hits_geometry(metro, None) is False


def test_metro_hits_multipolygon_and_geometry_collection() -> None:
    metro = {"lat": 29.7604, "lon": -95.3698}
    multipoly = {
        "type": "MultiPolygon",
        "coordinates": [
            [[[-80.0, 25.0], [-79.0, 25.0], [-79.0, 26.0], [-80.0, 26.0], [-80.0, 25.0]]],
            [[[-96.0, 29.0], [-95.0, 29.0], [-95.0, 30.2], [-96.0, 30.2], [-96.0, 29.0]]],
        ],
    }
    assert metro_hits_geometry(metro, multipoly) is True

    gc = {
        "type": "GeometryCollection",
        "geometries": [
            {"type": "Polygon", "coordinates": [[[-75.0, 40.0], [-74.0, 40.0], [-74.0, 41.0], [-75.0, 41.0], [-75.0, 40.0]]]},
            multipoly,
        ],
    }
    assert metro_hits_geometry(metro, gc) is True


def test_build_web_layers_geojson_thinning_and_all_layers() -> None:
    # Build dense 400-point circular ring
    dense_ring = []
    for i in range(400):
        angle = 2 * math.pi * i / 400
        dense_ring.append([-95.0 + 1.123456 * math.cos(angle), 29.5 + 1.123456 * math.sin(angle)])
    dense_ring.append(dense_ring[0])

    box = [[[-81.0, 25.0], [-80.0, 25.0], [-80.0, 26.0], [-81.0, 26.0], [-81.0, 25.0]]]

    raw_data = {
        "wpc_ero": {
            1: [{"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [dense_ring]}, "properties": {"dn": 2, "valid_time": "2026-09-01"}}],
        },
        "cpc_3_7": [{"type": "Feature", "geometry": {"type": "Polygon", "coordinates": box}, "properties": {"label": "Flooding Likely"}}],
        "cpc_8_14": [{"type": "Feature", "geometry": {"type": "Polygon", "coordinates": box}, "properties": {"label": "Heavy Precipitation"}}],
        "river_flood": [{"type": "Feature", "geometry": {"type": "Polygon", "coordinates": box}, "properties": {"outlook": "Likely"}}],
        "wpc_qpf_7d": [{"type": "Feature", "geometry": {"type": "Polygon", "coordinates": box}, "properties": {"qpf": 4.25}}],
        "nhc": {
            "dev_7d_features": [{"type": "Feature", "geometry": {"type": "Polygon", "coordinates": box}, "properties": {"prob7day": "70%"}}],
            "cone_features": [{"type": "Feature", "geometry": {"type": "Polygon", "coordinates": box}, "properties": {"stormname": "Alpha", "stormtype": "Hurricane"}}],
            "track_features": [{"type": "Feature", "geometry": {"type": "LineString", "coordinates": [[-80.5, 25.5], [-81.2, 26.5]]}, "properties": {"stormname": "Alpha", "stormtype": "Hurricane"}}],
        },
        "nws_alerts": [
            {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": box}, "properties": {"event": "Flood Watch", "severity": "Moderate", "areaDesc": "Miami-Dade, FL"}},
            {"type": "Feature", "geometry": None, "properties": {"event": "Flood Warning", "severity": "Severe", "areaDesc": "County only"}},
        ],
    }

    fc = build_web_layers_geojson(raw_data)
    assert fc["type"] == "FeatureCollection"
    # None geometry alert must be skipped -> 9 valid features total
    assert len(fc["features"]) == 9

    layer_keys = {f["properties"]["layer_key"] for f in fc["features"]}
    assert layer_keys == {"wpc_ero", "cpc_3_7", "cpc_8_14", "river_flood", "wpc_qpf_7d", "nhc_tropical", "nws_alerts"}

    ero_feat = next(f for f in fc["features"] if f["properties"]["layer_key"] == "wpc_ero")
    ring_out = ero_feat["geometry"]["coordinates"][0]
    assert len(ring_out) <= 250
    assert ring_out[0] == ring_out[-1]
    # Check 3-decimal rounding
    for lon, lat in ring_out:
        assert round(lon, 3) == lon
        assert round(lat, 3) == lat

    # Size check < 1.5 MB
    assert len(json.dumps(fc).encode("utf-8")) < 1_500_000
