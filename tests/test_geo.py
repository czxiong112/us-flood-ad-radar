"""Unit tests for spatial geometry and web GeoJSON generation."""

from __future__ import annotations

import json
import math

from src.geo import (
    _MAX_WEB_GEOJSON_BYTES,
    build_web_layers_geojson,
    douglas_peucker,
    metro_hits_geometry,
    point_in_polygon,
    point_in_ring,
    ring_area_deg2,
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

    # Size check < 200 KB compact
    assert len(json.dumps(fc, separators=(",", ":")).encode("utf-8")) < _MAX_WEB_GEOJSON_BYTES


def test_douglas_peucker_and_ring_area() -> None:
    # Collinear points should collapse to endpoints
    line = [[float(i), float(i) * 0.5] for i in range(50)]
    simplified = douglas_peucker(line, epsilon=0.01)
    assert simplified == [[0.0, 0.0], [49.0, 24.5]]

    # Sharp corner must be preserved
    corner = [[0.0, 0.0], [1.0, 0.001], [2.0, 0.0], [2.0, 3.0], [2.001, 4.0], [2.0, 5.0]]
    simplified_corner = douglas_peucker(corner, epsilon=0.02)
    assert [0.0, 0.0] in simplified_corner
    assert [2.0, 0.0] in simplified_corner
    assert [2.0, 5.0] in simplified_corner
    assert len(simplified_corner) == 3

    # Deep 5000-point curve must run iteratively without recursion errors
    deep_curve = [[i * 0.01, math.sin(i * 0.02)] for i in range(5000)]
    deep_out = douglas_peucker(deep_curve, epsilon=0.02)
    assert 10 < len(deep_out) < 500

    # Shoelace area check
    rect = [[0.0, 0.0], [3.0, 0.0], [3.0, 2.0], [0.0, 2.0], [0.0, 0.0]]
    assert math.isclose(ring_area_deg2(rect), 6.0, rel_tol=1e-9)
    assert math.isclose(ring_area_deg2(rect[:-1]), 6.0, rel_tol=1e-9)
    assert ring_area_deg2([[0.0, 0.0], [1.0, 1.0]]) == 0.0


def test_sliver_filtering_and_hole_pruning() -> None:
    # Tiny exterior sliver: 0.05 x 0.05 = 0.0025 deg^2 (< 0.005) -> dropped
    tiny_sliver = [[[-90.0, 30.0], [-89.95, 30.0], [-89.95, 30.05], [-90.0, 30.05], [-90.0, 30.0]]]
    # Normal exterior (2 x 2 = 4 deg^2) with 1 tiny hole (0.0025 deg^2 -> dropped) and 1 large hole (0.25 deg^2 -> kept)
    outer = [[-85.0, 30.0], [-83.0, 30.0], [-83.0, 32.0], [-85.0, 32.0], [-85.0, 30.0]]
    tiny_hole = [[-84.5, 30.5], [-84.45, 30.5], [-84.45, 30.55], [-84.5, 30.55], [-84.5, 30.5]]
    large_hole = [[-84.0, 31.0], [-83.5, 31.0], [-83.5, 31.5], [-84.0, 31.5], [-84.0, 31.0]]

    raw_data = {
        "wpc_ero": {
            2: [
                {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": tiny_sliver}, "properties": {"dn": 2}},
                {
                    "type": "Feature",
                    "geometry": {"type": "Polygon", "coordinates": [outer, tiny_hole, large_hole]},
                    "properties": {"dn": 3},
                },
            ]
        },
        "cpc_3_7": [
            {
                "type": "Feature",
                "geometry": {"type": "MultiPolygon", "coordinates": [tiny_sliver, [outer]]},
                "properties": {"label": "Flooding Likely"},
            }
        ],
    }

    fc = build_web_layers_geojson(raw_data)
    assert len(fc["features"]) == 2

    ero_feat = next(f for f in fc["features"] if f["properties"]["layer_key"] == "wpc_ero")
    assert ero_feat["properties"]["dn"] == 3
    # Exterior + large_hole only (tiny_hole filtered out)
    assert len(ero_feat["geometry"]["coordinates"]) == 2

    cpc_feat = next(f for f in fc["features"] if f["properties"]["layer_key"] == "cpc_3_7")
    # Only the large sub-polygon remains in MultiPolygon
    assert len(cpc_feat["geometry"]["coordinates"]) == 1


def test_build_web_layers_geojson_200kb_fallback_pass() -> None:
    # Build >200 KB of jagged polygons so Pass 1 exceeds 200 KB and triggers Pass 2 (2 decimals, eps=0.04, area>=0.01)
    feats = []
    for idx in range(180):
        cx = -120.0 + (idx % 20) * 2.0
        cy = 25.0 + (idx // 20) * 1.5
        ring = []
        for k in range(180):
            angle = 2 * math.pi * k / 180
            # Peak-to-peak jitter ~0.03 deg survives Pass 1 (eps=0.02) but is smoothed by Pass 2 (eps=0.04)
            r = 0.6 + (0.015 if k % 2 == 0 else -0.015)
            ring.append([cx + r * math.cos(angle), cy + r * math.sin(angle)])
        ring.append(ring[0])
        feats.append(
            {
                "type": "Feature",
                "geometry": {"type": "Polygon", "coordinates": [ring]},
                "properties": {"dn": 2, "valid_time": "2026-09-01"},
            }
        )
    # Also add an intermediate sliver (area ~ 0.0072 deg^2) that survives Pass 1 (>=0.005) but is dropped by Pass 2 (<0.01)
    mid_sliver = [[[-75.0, 40.0], [-74.91, 40.0], [-74.91, 40.08], [-75.0, 40.08], [-75.0, 40.0]]]
    feats.append(
        {
            "type": "Feature",
            "geometry": {"type": "Polygon", "coordinates": mid_sliver},
            "properties": {"dn": 1, "valid_time": "2026-09-01"},
        }
    )

    raw_data = {"wpc_ero": {2: feats}}
    raw_bytes = len(json.dumps(raw_data, separators=(",", ":")).encode("utf-8"))
    fc = build_web_layers_geojson(raw_data)
    compact_bytes = len(json.dumps(fc, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))

    # Pass 2 must have dropped the 0.0072 deg^2 sliver (< 0.01) and rounded coords to 2 decimal places
    assert len(fc["features"]) == 180
    sample_ring = fc["features"][0]["geometry"]["coordinates"][0]
    for lon, lat in sample_ring:
        assert round(lon, 2) == lon
        assert round(lat, 2) == lat
    assert compact_bytes < _MAX_WEB_GEOJSON_BYTES
    assert compact_bytes < raw_bytes * 0.25
