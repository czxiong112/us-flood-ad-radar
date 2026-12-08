"""Spatial geometry primitives, 5-point metro sampling, and GeoJSON simplification."""

from __future__ import annotations

import json
import math
from typing import Any

_EPS = 1e-9
_MAX_RING_POINTS = 250
_MAX_WEB_GEOJSON_BYTES = 200_000
_DEFAULT_DP_EPSILON = 0.02
_DEFAULT_COORD_DECIMALS = 3
_DEFAULT_MIN_RING_AREA = 0.005
_FALLBACK_DP_EPSILON = 0.04
_FALLBACK_COORD_DECIMALS = 2
_FALLBACK_MIN_RING_AREA = 0.01


def _point_on_segment(
    px: float,
    py: float,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    eps: float = _EPS,
) -> bool:
    """Return True if (px, py) lies on segment (x1, y1)-(x2, y2) within eps."""
    dx = x2 - x1
    dy = y2 - y1
    len_sq = dx * dx + dy * dy
    if len_sq <= eps * eps:
        return ((px - x1) ** 2 + (py - y1) ** 2) <= eps * eps
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / len_sq))
    proj_x = x1 + t * dx
    proj_y = y1 + t * dy
    return ((px - proj_x) ** 2 + (py - proj_y) ** 2) <= eps * eps


def point_in_ring(lon: float, lat: float, ring: list[list[float]]) -> bool:
    """Determine if (lon, lat) is inside or on the boundary of a polygon ring."""
    if not ring or len(ring) < 3:
        return False

    n = len(ring)
    inside = False
    for i in range(n):
        p1 = ring[i]
        p2 = ring[(i + 1) % n]
        x1, y1 = float(p1[0]), float(p1[1])
        x2, y2 = float(p2[0]), float(p2[1])

        if _point_on_segment(lon, lat, x1, y1, x2, y2):
            return True

        if (y1 > lat) != (y2 > lat):
            x_intersect = x1 + (lat - y1) * (x2 - x1) / (y2 - y1)
            if lon < x_intersect:
                inside = not inside

    return inside


def point_in_polygon(lon: float, lat: float, coords: list) -> bool:
    """Determine if (lon, lat) is inside a GeoJSON Polygon (outer ring minus holes)."""
    if not coords:
        return False
    if not point_in_ring(lon, lat, coords[0]):
        return False
    for hole in coords[1:]:
        if hole and point_in_ring(lon, lat, hole):
            return False
    return True


def _ring_bbox(ring: list[list[float]]) -> tuple[float, float, float, float] | None:
    """Compute (min_lon, min_lat, max_lon, max_lat) for a ring."""
    if not ring:
        return None
    xs = [float(pt[0]) for pt in ring]
    ys = [float(pt[1]) for pt in ring]
    return min(xs), min(ys), max(xs), max(ys)


def _bboxes_overlap(
    a: tuple[float, float, float, float],
    b: tuple[float, float, float, float],
) -> bool:
    """Return True if two (minx, miny, maxx, maxy) bounding boxes overlap."""
    return not (a[2] < b[0] or a[0] > b[2] or a[3] < b[1] or a[1] > b[3])


def _sample_points(metro: dict[str, Any], offset_deg: float) -> tuple[list[tuple[float, float]], tuple[float, float, float, float]]:
    """Build 5-point metro sample coordinates and their bounding box."""
    lat = float(metro["lat"])
    lon = float(metro["lon"])
    if offset_deg <= 0:
        return [(lon, lat)], (lon, lat, lon, lat)

    cos_lat = max(0.2, math.cos(math.radians(lat)))
    lon_offset = offset_deg / cos_lat
    points = [
        (lon, lat),
        (lon + lon_offset, lat),
        (lon - lon_offset, lat),
        (lon, lat + offset_deg),
        (lon, lat - offset_deg),
    ]
    bbox = (lon - lon_offset, lat - offset_deg, lon + lon_offset, lat + offset_deg)
    return points, bbox


def _polygon_hits_points(
    coords: list,
    points: list[tuple[float, float]],
    sample_bbox: tuple[float, float, float, float],
) -> bool:
    """Check if any sample point falls inside a single Polygon's coordinates."""
    if not coords or not coords[0]:
        return False
    poly_bbox = _ring_bbox(coords[0])
    if poly_bbox is None or not _bboxes_overlap(sample_bbox, poly_bbox):
        return False
    return any(point_in_polygon(px, py, coords) for px, py in points)


def metro_hits_geometry(
    metro: dict[str, Any],
    geometry: dict[str, Any] | None,
    offset_deg: float = 0.22,
) -> bool:
    """Test whether a metro's 5-point sampling footprint hits a GeoJSON geometry."""
    if not geometry:
        return False

    gtype = geometry.get("type")
    if gtype == "GeometryCollection":
        return any(
            metro_hits_geometry(metro, sub_geom, offset_deg=offset_deg)
            for sub_geom in geometry.get("geometries") or []
        )

    coords = geometry.get("coordinates")
    if not coords:
        return False

    points, sample_bbox = _sample_points(metro, offset_deg)

    if gtype == "Polygon":
        return _polygon_hits_points(coords, points, sample_bbox)
    if gtype == "MultiPolygon":
        return any(
            _polygon_hits_points(poly_coords, points, sample_bbox)
            for poly_coords in coords
        )
    return False


def douglas_peucker(points: list[list[float]], epsilon: float) -> list[list[float]]:
    """Pure-Python iterative Ramer-Douglas-Peucker polyline simplification."""
    pts = [[float(p[0]), float(p[1])] for p in points if len(p) >= 2]
    n = len(pts)
    if n <= 2 or epsilon <= 0:
        return pts

    eps_sq = float(epsilon) * float(epsilon)
    keep = [False] * n
    keep[0] = True
    keep[-1] = True

    stack: list[tuple[int, int]] = [(0, n - 1)]
    while stack:
        start, end = stack.pop()
        if end - start <= 1:
            continue

        x1, y1 = pts[start]
        x2, y2 = pts[end]
        dx = x2 - x1
        dy = y2 - y1
        len_sq = dx * dx + dy * dy

        max_dist_sq = -1.0
        max_idx = -1

        if len_sq <= 0.0:
            for idx in range(start + 1, end):
                px, py = pts[idx]
                dist_sq = (px - x1) * (px - x1) + (py - y1) * (py - y1)
                if dist_sq > max_dist_sq:
                    max_dist_sq = dist_sq
                    max_idx = idx
        else:
            for idx in range(start + 1, end):
                px, py = pts[idx]
                cross = (px - x1) * dy - (py - y1) * dx
                dist_sq = (cross * cross) / len_sq
                if dist_sq > max_dist_sq:
                    max_dist_sq = dist_sq
                    max_idx = idx

        if max_idx != -1 and max_dist_sq > eps_sq:
            keep[max_idx] = True
            stack.append((start, max_idx))
            stack.append((max_idx, end))

    return [pts[i] for i in range(n) if keep[i]]


def ring_area_deg2(ring: list[list[float]]) -> float:
    """Compute unsigned polygon ring area in square degrees via the shoelace formula."""
    if not ring or len(ring) < 3:
        return 0.0
    area2 = 0.0
    n = len(ring)
    for i in range(n):
        p1 = ring[i]
        p2 = ring[(i + 1) % n]
        if len(p1) < 2 or len(p2) < 2:
            continue
        area2 += float(p1[0]) * float(p2[1]) - float(p2[0]) * float(p1[1])
    return abs(area2) * 0.5


def _round_point(pt: list[float], decimals: int = _DEFAULT_COORD_DECIMALS) -> list[float]:
    """Round a [lon, lat, ...] coordinate to the requested decimal places."""
    return [round(float(pt[0]), decimals), round(float(pt[1]), decimals)]


def _simplify_ring(
    ring: list[list[float]],
    epsilon: float = _DEFAULT_DP_EPSILON,
    decimals: int = _DEFAULT_COORD_DECIMALS,
    min_area: float = _DEFAULT_MIN_RING_AREA,
) -> list[list[float]] | None:
    """Filter tiny sliver rings, apply Douglas-Peucker, and round coordinates."""
    if not ring or len(ring) < 3:
        return None
    if min_area > 0 and ring_area_deg2(ring) < min_area:
        return None

    pts = [[float(pt[0]), float(pt[1])] for pt in ring if len(pt) >= 2]
    if len(pts) < 3:
        return None
    if pts[0] != pts[-1]:
        pts.append(pts[0])

    simplified = douglas_peucker(pts, epsilon)
    rounded: list[list[float]] = []
    for pt in simplified:
        rp = [round(pt[0], decimals), round(pt[1], decimals)]
        if not rounded or rounded[-1] != rp:
            rounded.append(rp)

    if len(rounded) >= 3 and rounded[0] != rounded[-1]:
        rounded.append(rounded[0])

    if len(rounded) < 4:
        return None
    if min_area > 0 and ring_area_deg2(rounded) < min_area:
        return None
    return rounded


def _simplify_polygon_coords(
    poly_coords: list,
    epsilon: float = _DEFAULT_DP_EPSILON,
    decimals: int = _DEFAULT_COORD_DECIMALS,
    min_area: float = _DEFAULT_MIN_RING_AREA,
) -> list[list[list[float]]] | None:
    """Simplify a Polygon's exterior ring and filter tiny holes."""
    if not poly_coords:
        return None
    exterior = _simplify_ring(
        poly_coords[0],
        epsilon=epsilon,
        decimals=decimals,
        min_area=min_area,
    )
    if exterior is None:
        return None

    rings = [exterior]
    for hole in poly_coords[1:]:
        simplified_hole = _simplify_ring(
            hole,
            epsilon=epsilon,
            decimals=decimals,
            min_area=min_area,
        )
        if simplified_hole is not None:
            rings.append(simplified_hole)
    return rings


def _simplify_line(
    line: list[list[float]],
    epsilon: float = _DEFAULT_DP_EPSILON,
    decimals: int = _DEFAULT_COORD_DECIMALS,
) -> list[list[float]] | None:
    """Apply Douglas-Peucker and coordinate rounding to a LineString."""
    pts = [[float(pt[0]), float(pt[1])] for pt in line if len(pt) >= 2]
    if len(pts) < 2:
        return None
    simplified = douglas_peucker(pts, epsilon)
    rounded: list[list[float]] = []
    for pt in simplified:
        rp = [round(pt[0], decimals), round(pt[1], decimals)]
        if not rounded or rounded[-1] != rp:
            rounded.append(rp)
    if len(rounded) < 2:
        return None
    return rounded


def _simplify_geometry(
    geometry: dict[str, Any] | None,
    epsilon: float = _DEFAULT_DP_EPSILON,
    decimals: int = _DEFAULT_COORD_DECIMALS,
    min_area: float = _DEFAULT_MIN_RING_AREA,
) -> dict[str, Any] | None:
    """Apply Douglas-Peucker simplification, sliver filtering, and rounding to GeoJSON geometry."""
    if not geometry:
        return None
    gtype = geometry.get("type")
    coords = geometry.get("coordinates")

    if gtype == "Point":
        return {"type": "Point", "coordinates": _round_point(coords, decimals)} if coords else None
    if gtype == "MultiPoint":
        pts = [_round_point(p, decimals) for p in (coords or []) if len(p) >= 2]
        return {"type": "MultiPoint", "coordinates": pts} if pts else None
    if gtype == "LineString":
        line = _simplify_line(coords or [], epsilon=epsilon, decimals=decimals)
        return {"type": "LineString", "coordinates": line} if line else None
    if gtype == "MultiLineString":
        lines = [
            line
            for line in (_simplify_line(raw_line, epsilon=epsilon, decimals=decimals) for raw_line in (coords or []))
            if line is not None
        ]
        return {"type": "MultiLineString", "coordinates": lines} if lines else None
    if gtype == "Polygon":
        rings = _simplify_polygon_coords(coords or [], epsilon=epsilon, decimals=decimals, min_area=min_area)
        return {"type": "Polygon", "coordinates": rings} if rings else None
    if gtype == "MultiPolygon":
        polys = [
            rings
            for rings in (
                _simplify_polygon_coords(poly, epsilon=epsilon, decimals=decimals, min_area=min_area)
                for poly in (coords or [])
            )
            if rings is not None
        ]
        return {"type": "MultiPolygon", "coordinates": polys} if polys else None
    if gtype == "GeometryCollection":
        geoms = [
            g
            for g in (
                _simplify_geometry(sub, epsilon=epsilon, decimals=decimals, min_area=min_area)
                for sub in (geometry.get("geometries") or [])
            )
            if g is not None
        ]
        return {"type": "GeometryCollection", "geometries": geoms} if geoms else None
    return None


def _ero_dn_label(dn: int) -> str:
    """Map WPC ERO numeric risk level to human label."""
    return {
        1: "Marginal (轻度)",
        2: "Slight (中等)",
        3: "Moderate (显著)",
        4: "High (极高)",
    }.get(dn, f"Level {dn}")


def _extract_dn(props: dict[str, Any]) -> int:
    """Extract numeric ERO dn (1..4) from raw properties."""
    raw_dn = props.get("dn") or props.get("DN")
    if raw_dn is not None:
        try:
            return int(raw_dn)
        except (TypeError, ValueError):
            pass
    text = str(props.get("outlook") or props.get("label") or "").lower()
    if "high" in text:
        return 4
    if "moderate" in text:
        return 3
    if "slight" in text:
        return 2
    return 1


def _make_feature(
    geometry: dict[str, Any] | None,
    properties: dict[str, Any],
    epsilon: float = _DEFAULT_DP_EPSILON,
    decimals: int = _DEFAULT_COORD_DECIMALS,
    min_area: float = _DEFAULT_MIN_RING_AREA,
) -> dict[str, Any] | None:
    """Build a simplified GeoJSON Feature or return None if geometry is missing/filtered."""
    simplified = _simplify_geometry(
        geometry,
        epsilon=epsilon,
        decimals=decimals,
        min_area=min_area,
    )
    if not simplified:
        return None
    return {
        "type": "Feature",
        "geometry": simplified,
        "properties": properties,
    }


def _collect_web_features(
    raw_data: dict[str, Any],
    epsilon: float = _DEFAULT_DP_EPSILON,
    decimals: int = _DEFAULT_COORD_DECIMALS,
    min_area: float = _DEFAULT_MIN_RING_AREA,
) -> list[dict[str, Any]]:
    """Collect and normalize all web map features from raw NOAA data."""
    features: list[dict[str, Any]] = []

    def add_feature(geom: dict[str, Any] | None, props: dict[str, Any]) -> None:
        feat = _make_feature(
            geom,
            props,
            epsilon=epsilon,
            decimals=decimals,
            min_area=min_area,
        )
        if feat is not None:
            features.append(feat)

    # 1. WPC ERO Day 1..5
    ero_by_day = raw_data.get("wpc_ero") or {}
    for day_key, day_feats in ero_by_day.items():
        try:
            day = int(day_key)
        except (TypeError, ValueError):
            continue
        for feat in day_feats or []:
            props = feat.get("properties") or {}
            dn = _extract_dn(props)
            label = props.get("label") or props.get("outlook") or _ero_dn_label(dn)
            valid_time = props.get("valid_time") or props.get("VALID") or ""
            add_feature(
                feat.get("geometry"),
                {
                    "layer_key": "wpc_ero",
                    "day": day,
                    "dn": dn,
                    "label": str(label),
                    "valid_time": str(valid_time),
                },
            )

    # 2. CPC 3-7 Day & 8-14 Day
    for key in ("cpc_3_7", "cpc_8_14"):
        for feat in raw_data.get(key) or []:
            props = feat.get("properties") or {}
            label = props.get("label") or props.get("Hazard") or props.get("PROD_TYPE") or key
            valid_time = props.get("valid_time") or props.get("valid_time_dt") or ""
            add_feature(
                feat.get("geometry"),
                {
                    "layer_key": key,
                    "label": str(label),
                    "valid_time": str(valid_time),
                },
            )

    # 3. Significant River Flood Outlook
    for feat in raw_data.get("river_flood") or []:
        props = feat.get("properties") or {}
        label = props.get("label") or props.get("outlook") or "Significant River Flood"
        valid_time = props.get("valid_time") or ""
        add_feature(
            feat.get("geometry"),
            {
                "layer_key": "river_flood",
                "label": str(label),
                "valid_time": str(valid_time),
            },
        )

    # 4. WPC QPF 7-Day
    for feat in raw_data.get("wpc_qpf_7d") or []:
        props = feat.get("properties") or {}
        qpf_raw = props.get("qpf_inches", props.get("qpf", props.get("QPF", 0.0)))
        try:
            qpf_val = round(float(qpf_raw), 2)
        except (TypeError, ValueError):
            qpf_val = 0.0
        label = props.get("label") or f"{qpf_val:.1f}\" 7-Day QPF"
        valid_time = props.get("valid_time") or ""
        add_feature(
            feat.get("geometry"),
            {
                "layer_key": "wpc_qpf_7d",
                "qpf_inches": qpf_val,
                "label": str(label),
                "valid_time": str(valid_time),
            },
        )

    # 5. NHC Tropical (dev_7d, cone, track)
    nhc = raw_data.get("nhc") or {}
    for subtype, list_key in (
        ("dev_7d", "dev_7d_features"),
        ("cone", "cone_features"),
        ("track", "track_features"),
    ):
        for feat in nhc.get(list_key) or []:
            props = feat.get("properties") or {}
            if subtype == "dev_7d":
                prob = props.get("prob7day") or props.get("risk7day") or ""
                label = props.get("label") or f"NHC 7-Day Tropical Dev ({prob})".strip()
            else:
                storm_name = props.get("stormname") or props.get("STORMNAME") or "Tropical System"
                storm_type = props.get("stormtype") or props.get("STORMTYPE") or ""
                label = props.get("label") or f"{storm_type} {storm_name}".strip()
            add_feature(
                feat.get("geometry"),
                {
                    "layer_key": "nhc_tropical",
                    "subtype": subtype,
                    "label": str(label),
                },
            )

    # 6. NWS Alerts
    for feat in raw_data.get("nws_alerts") or []:
        props = feat.get("properties") or {}
        add_feature(
            feat.get("geometry"),
            {
                "layer_key": "nws_alerts",
                "event": str(props.get("event") or ""),
                "severity": str(props.get("severity") or ""),
                "area_desc": str(props.get("area_desc") or props.get("areaDesc") or ""),
            },
        )

    return features


def build_web_layers_geojson(raw_data: dict[str, Any]) -> dict[str, Any]:
    """Build lightweight GeoJSON FeatureCollection for frontend Leaflet rendering.

    Pass 1 uses Douglas-Peucker epsilon=0.02 deg, 3 decimal places, and filters
    sliver rings < 0.005 deg^2. If compact UTF-8 JSON exceeds 200 KB, a fallback
    Pass 2 runs with epsilon=0.04 deg, 2 decimal places, and min_area=0.01 deg^2.
    """
    features = _collect_web_features(
        raw_data,
        epsilon=_DEFAULT_DP_EPSILON,
        decimals=_DEFAULT_COORD_DECIMALS,
        min_area=_DEFAULT_MIN_RING_AREA,
    )
    fc: dict[str, Any] = {"type": "FeatureCollection", "features": features}

    encoded = json.dumps(fc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(encoded) > _MAX_WEB_GEOJSON_BYTES:
        features = _collect_web_features(
            raw_data,
            epsilon=_FALLBACK_DP_EPSILON,
            decimals=_FALLBACK_COORD_DECIMALS,
            min_area=_FALLBACK_MIN_RING_AREA,
        )
        fc = {"type": "FeatureCollection", "features": features}

    return fc
