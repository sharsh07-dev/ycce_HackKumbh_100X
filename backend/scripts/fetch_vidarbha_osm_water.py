"""Fetch & simplify real 11 Vidarbha district boundaries and OSM lakes, ponds, reservoirs, and rivers."""

from __future__ import annotations

import json
import math
from pathlib import Path
import re
import time
from typing import Any, Dict, List, Optional, Tuple

import httpx

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "frontend" / "public" / "data"
OUT_DIR.mkdir(parents=True, exist_ok=True)

VIDARBHA_DISTRICTS = [
    ("Akola", "Amravati Division"),
    ("Amravati", "Amravati Division"),
    ("Buldhana", "Amravati Division"),
    ("Washim", "Amravati Division"),
    ("Yavatmal", "Amravati Division"),
    ("Bhandara", "Nagpur Division"),
    ("Chandrapur", "Nagpur Division"),
    ("Gadchiroli", "Nagpur Division"),
    ("Gondia", "Nagpur Division"),
    ("Nagpur", "Nagpur Division"),
    ("Wardha", "Nagpur Division"),
]

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
QLEVER_URL = "https://qlever.cs.uni-freiburg.de/api/osm-planet"
HEADERS = {"User-Agent": "VidarbhaJalrakshak/1.0 (hydrology@jalrakshak.local)"}


def rdp_simplify(coords: List[List[float]], eps: float) -> List[List[float]]:
    """Pure-Python Ramer-Douglas-Peucker simplification for lon/lat rings or lines."""
    if len(coords) <= 4:
        return coords

    def perp_dist(p: List[float], a: List[float], b: List[float]) -> float:
        dx = b[0] - a[0]
        dy = b[1] - a[1]
        if dx == 0.0 and dy == 0.0:
            return math.hypot(p[0] - a[0], p[1] - a[1])
        t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)
        t = max(0.0, min(1.0, t))
        proj_x = a[0] + t * dx
        proj_y = a[1] + t * dy
        return math.hypot(p[0] - proj_x, p[1] - proj_y)

    # Iterative stack-based RDP to avoid recursion limits on detailed river banks
    keep = [False] * len(coords)
    keep[0] = True
    keep[-1] = True
    stack = [(0, len(coords) - 1)]
    while stack:
        start, end = stack.pop()
        max_d = 0.0
        idx = -1
        a, b = coords[start], coords[end]
        for i in range(start + 1, end):
            d = perp_dist(coords[i], a, b)
            if d > max_d:
                max_d = d
                idx = i
        if max_d > eps and idx != -1:
            keep[idx] = True
            stack.append((start, idx))
            stack.append((idx, end))

    out = [[round(c[0], 5), round(c[1], 5)] for i, c in enumerate(coords) if keep[i]]
    return out


def point_in_ring(lon: float, lat: float, ring: List[List[float]]) -> bool:
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if ((yi > lat) != (yj > lat)) and (lon < (xj - xi) * (lat - yi) / (yj - yi + 1e-15) + xi):
            inside = not inside
        j = i
    return inside


def point_in_geometry(lon: float, lat: float, geom: Dict[str, Any]) -> bool:
    gtype = geom.get("type")
    coords = geom.get("coordinates", [])
    if gtype == "Polygon":
        return bool(coords and point_in_ring(lon, lat, coords[0]))
    if gtype == "MultiPolygon":
        return any(poly and point_in_ring(lon, lat, poly[0]) for poly in coords)
    return False


def ring_area_sqkm(ring: List[List[float]]) -> float:
    if len(ring) < 3:
        return 0.0
    # Shoelace approximation scaled at ~20.7 deg N latitude (1 deg lat ~ 110.7km, 1 deg lon ~ 103.8km)
    s = 0.0
    for i in range(len(ring) - 1):
        x1, y1 = ring[i][0] * 103.8, ring[i][1] * 110.7
        x2, y2 = ring[i + 1][0] * 103.8, ring[i + 1][1] * 110.7
        s += x1 * y2 - x2 * y1
    return abs(s) * 0.5


def line_length_km(pts: List[List[float]]) -> float:
    total = 0.0
    for i in range(len(pts) - 1):
        dx = (pts[i + 1][0] - pts[i][0]) * 103.8
        dy = (pts[i + 1][1] - pts[i][1]) * 110.7
        total += math.hypot(dx, dy)
    return total


def _parse_coord_pair_list(s: str) -> List[List[float]]:
    out = []
    for part in s.strip().split(","):
        nums = part.strip().split()
        if len(nums) >= 2:
            out.append([float(nums[0]), float(nums[1])])
    return out


def _split_top_level(s: str) -> List[str]:
    parts: List[str] = []
    depth = 0
    start = 0
    for i, ch in enumerate(s):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append(s[start:i].strip())
            start = i + 1
    tail = s[start:].strip()
    if tail:
        parts.append(tail)
    return parts


def parse_wkt_to_geojson(wkt: str) -> Optional[Dict[str, Any]]:
    wkt = wkt.strip()
    if not wkt:
        return None
    if wkt.startswith("POLYGON((") and wkt.endswith("))"):
        inner = wkt[len("POLYGON(") : -1]
        rings = [_parse_coord_pair_list(r.strip("()")) for r in _split_top_level(inner)]
        rings = [r for r in rings if len(r) >= 4]
        return {"type": "Polygon", "coordinates": rings} if rings else None
    if wkt.startswith("MULTIPOLYGON("):
        inner = wkt[len("MULTIPOLYGON(") : -1]
        polys = []
        for poly_str in _split_top_level(inner):
            p_in = poly_str.strip()
            if p_in.startswith("(") and p_in.endswith(")"):
                p_in = p_in[1:-1]
            rings = [_parse_coord_pair_list(r.strip("()")) for r in _split_top_level(p_in)]
            rings = [r for r in rings if len(r) >= 4]
            if rings:
                polys.append(rings)
        return {"type": "MultiPolygon", "coordinates": polys} if polys else None
    if wkt.startswith("LINESTRING(") and wkt.endswith(")"):
        pts = _parse_coord_pair_list(wkt[len("LINESTRING(") : -1])
        return {"type": "LineString", "coordinates": pts} if len(pts) >= 2 else None
    if wkt.startswith("MULTILINESTRING(") and wkt.endswith(")"):
        inner = wkt[len("MULTILINESTRING(") : -1]
        lines = [_parse_coord_pair_list(l.strip("()")) for l in _split_top_level(inner)]
        lines = [l for l in lines if len(l) >= 2]
        return {"type": "MultiLineString", "coordinates": lines} if lines else None
    if wkt.startswith("GEOMETRYCOLLECTION(") and wkt.endswith(")"):
        inner = wkt[len("GEOMETRYCOLLECTION(") : -1]
        lines: List[List[List[float]]] = []
        polys: List[List[List[List[float]]]] = []
        for sub in _split_top_level(inner):
            g = parse_wkt_to_geojson(sub)
            if not g:
                continue
            if g["type"] == "LineString":
                lines.append(g["coordinates"])
            elif g["type"] == "MultiLineString":
                lines.extend(g["coordinates"])
            elif g["type"] == "Polygon":
                polys.append(g["coordinates"])
            elif g["type"] == "MultiPolygon":
                polys.extend(g["coordinates"])
        if polys:
            return {"type": "Polygon", "coordinates": polys[0]} if len(polys) == 1 else {"type": "MultiPolygon", "coordinates": polys}
        if lines:
            return {"type": "LineString", "coordinates": lines[0]} if len(lines) == 1 else {"type": "MultiLineString", "coordinates": lines}
    return None


def simplify_geom(geom: Dict[str, Any], eps: float) -> Dict[str, Any]:
    t = geom["type"]
    if t == "Polygon":
        rings = [rdp_simplify(r, eps) for r in geom["coordinates"]]
        rings = [r + [r[0]] if len(r) >= 3 and r[0] != r[-1] else r for r in rings if len(r) >= 4]
        return {"type": "Polygon", "coordinates": rings}
    if t == "MultiPolygon":
        out_p = []
        for poly in geom["coordinates"]:
            rings = [rdp_simplify(r, eps) for r in poly]
            rings = [r + [r[0]] if len(r) >= 3 and r[0] != r[-1] else r for r in rings if len(r) >= 4]
            if rings:
                out_p.append(rings)
        return {"type": "MultiPolygon", "coordinates": out_p}
    if t == "LineString":
        return {"type": "LineString", "coordinates": rdp_simplify(geom["coordinates"], eps)}
    if t == "MultiLineString":
        lines = [rdp_simplify(l, eps) for l in geom["coordinates"]]
        return {"type": "MultiLineString", "coordinates": [l for l in lines if len(l) >= 2]}
    return geom


def representative_point(geom: Dict[str, Any]) -> Tuple[float, float]:
    t = geom["type"]
    if t == "Polygon":
        pts = geom["coordinates"][0]
    elif t == "MultiPolygon":
        pts = geom["coordinates"][0][0]
    elif t == "LineString":
        pts = geom["coordinates"]
    elif t == "MultiLineString":
        pts = geom["coordinates"][0]
    else:
        return (79.0, 20.9)
    n = len(pts)
    return (sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n)


def fetch_districts() -> List[Dict[str, Any]]:
    features = []
    query_alias = {"Gondia": "Gondiya district, Maharashtra, India"}
    for name, division in VIDARBHA_DISTRICTS:
        q = query_alias.get(name, f"{name} district, Maharashtra, India")
        r = httpx.get(
            NOMINATIM_URL,
            params={
                "q": q,
                "format": "jsonv2",
                "polygon_geojson": 1,
                "polygon_threshold": 0.004,
                "limit": 5,
            },
            headers=HEADERS,
            timeout=25,
        )
        r.raise_for_status()
        cands = [
            x
            for x in r.json()
            if x.get("geojson", {}).get("type") in ("Polygon", "MultiPolygon")
        ]
        # Prefer administrative state_district / largest bounding box over city town boundary
        cands.sort(
            key=lambda x: (
                1 if x.get("addresstype") == "state_district" else 0,
                abs(float(x["boundingbox"][1]) - float(x["boundingbox"][0]))
                * abs(float(x["boundingbox"][3]) - float(x["boundingbox"][2])),
            ),
            reverse=True,
        )
        if not cands:
            raise RuntimeError(f"No polygon found for district {name}")
        best = cands[0]
        geom = simplify_geom(best["geojson"], 0.004)
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "district": name,
                    "division": division,
                    "centroid_lat": float(best["lat"]),
                    "centroid_lon": float(best["lon"]),
                },
                "geometry": geom,
            }
        )
        print(f"District fetched: {name} ({geom['type']})")
        time.sleep(0.35)
    return features


def _classify_water_type(nat: Optional[str], wat: Optional[str], luse: Optional[str], wway: Optional[str]) -> str:
    if wway == "river" or wat == "river":
        return "river"
    if luse == "reservoir" or wat == "reservoir":
        return "reservoir"
    if wat == "pond":
        return "pond"
    return "lake"


def fetch_qlever_water(district_features: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    # Split Vidarbha into smaller balanced quadrants so every district (including Gondia) gets full coverage
    tiles = [
        ("POLYGON((75.8 19.8, 77.6 19.8, 77.6 21.8, 75.8 21.8, 75.8 19.8))", "west_north"),
        ("POLYGON((75.8 19.3, 78.6 19.3, 78.6 20.6, 75.8 20.6, 75.8 19.3))", "west_south"),
        ("POLYGON((77.6 20.6, 79.75 20.6, 79.75 21.75, 77.6 21.75, 77.6 20.6))", "central_north"),
        ("POLYGON((78.6 18.7, 81.0 18.7, 81.0 20.6, 78.6 20.6, 78.6 18.7))", "east_south"),
        ("POLYGON((79.65 20.55, 80.85 20.55, 80.85 21.75, 79.65 21.75, 79.65 20.55))", "gondia_bhandara"),
    ]

    seen_ids = set()
    water_features: List[Dict[str, Any]] = []

    def assign_district(lon: float, lat: float) -> Optional[str]:
        for df in district_features:
            if point_in_geometry(lon, lat, df["geometry"]):
                return df["properties"]["district"]
        return None

    for poly_wkt, label in tiles:
        # 1) Lakes, reservoirs & ponds (natural=water or landuse=reservoir)
        q_polys = f"""
        PREFIX osmkey: <https://www.openstreetmap.org/wiki/Key:>
        PREFIX geo: <http://www.opengis.net/ont/geosparql#>
        PREFIX geof: <http://www.opengis.net/def/function/geosparql/>
        SELECT ?osm ?name ?nat ?wat ?luse ?geom WHERE {{
          ?osm geo:hasGeometry/geo:asWKT ?geom .
          OPTIONAL {{ ?osm osmkey:name ?name }}
          OPTIONAL {{ ?osm osmkey:natural ?nat }}
          OPTIONAL {{ ?osm osmkey:water ?wat }}
          OPTIONAL {{ ?osm osmkey:landuse ?luse }}
          FILTER(?nat = "water" || ?luse = "reservoir")
          FILTER(geof:sfIntersects(?geom, "{poly_wkt}"^^geo:wktLiteral))
        }}
        LIMIT 2500
        """
        r = httpx.post(
            QLEVER_URL,
            data={"query": q_polys},
            headers={**HEADERS, "Accept": "application/sparql-results+json"},
            timeout=45,
            follow_redirects=True,
        )
        r.raise_for_status()
        rows = r.json()["results"]["bindings"]
        print(f"QLever {label} polygons fetched: {len(rows)}")

        for row in rows:
            osm_uri = row["osm"]["value"]
            if osm_uri in seen_ids:
                continue
            geom = parse_wkt_to_geojson(row["geom"]["value"])
            if not geom or geom["type"] not in ("Polygon", "MultiPolygon"):
                continue

            ring0 = geom["coordinates"][0] if geom["type"] == "Polygon" else geom["coordinates"][0][0]
            area_km2 = ring_area_sqkm(ring0)
            # Filter out tiny <0.015 sqkm micro-tanks unless named so bundle stays fast & crisp
            raw_name = row.get("name", {}).get("value", "").strip()
            if area_km2 < 0.018 and not raw_name:
                continue

            rep_lon, rep_lat = representative_point(geom)
            dist = assign_district(rep_lon, rep_lat)
            if not dist:
                continue

            nat = row.get("nat", {}).get("value")
            wat = row.get("wat", {}).get("value")
            luse = row.get("luse", {}).get("value")
            wtype = _classify_water_type(nat, wat, luse, None)
            if wtype == "lake" and area_km2 < 0.08:
                wtype = "pond"
            if wtype == "river" and not raw_name:
                # Riverbank polygon without river line name
                raw_name = f"{dist} River Basin"

            simp = simplify_geom(geom, 0.0005 if area_km2 < 1.0 else 0.0009)
            if not simp["coordinates"]:
                continue

            seen_ids.add(osm_uri)
            fallback_name = "Unnamed Reservoir" if wtype == "reservoir" else ("Unnamed Pond" if wtype == "pond" else "Unnamed Lake")
            water_features.append(
                {
                    "type": "Feature",
                    "properties": {
                        "id": f"osm_{osm_uri.split('/')[-1]}",
                        "name": raw_name or fallback_name,
                        "waterType": wtype,
                        "district": dist,
                        "areaSqKm": round(area_km2, 3),
                        "minZoom": 9 if wtype == "pond" and area_km2 < 0.06 else 7,
                    },
                    "geometry": simp,
                }
            )

        # 2) Named rivers (waterway=river)
        q_rivers = f"""
        PREFIX osmkey: <https://www.openstreetmap.org/wiki/Key:>
        PREFIX geo: <http://www.opengis.net/ont/geosparql#>
        PREFIX geof: <http://www.opengis.net/def/function/geosparql/>
        SELECT ?osm ?name ?wway ?geom WHERE {{
          ?osm geo:hasGeometry/geo:asWKT ?geom .
          ?osm osmkey:waterway "river" .
          OPTIONAL {{ ?osm osmkey:name ?name }}
          BIND("river" AS ?wway)
          FILTER(geof:sfIntersects(?geom, "{poly_wkt}"^^geo:wktLiteral))
        }}
        LIMIT 800
        """
        rr = httpx.post(
            QLEVER_URL,
            data={"query": q_rivers},
            headers={**HEADERS, "Accept": "application/sparql-results+json"},
            timeout=45,
            follow_redirects=True,
        )
        rr.raise_for_status()
        rrows = rr.json()["results"]["bindings"]
        print(f"QLever {label} rivers fetched: {len(rrows)}")

        for row in rrows:
            osm_uri = row["osm"]["value"]
            if osm_uri in seen_ids:
                continue
            geom = parse_wkt_to_geojson(row["geom"]["value"])
            if not geom or geom["type"] not in ("LineString", "MultiLineString"):
                continue

            pts0 = geom["coordinates"] if geom["type"] == "LineString" else geom["coordinates"][0]
            len_km = line_length_km(pts0)
            raw_name = row.get("name", {}).get("value", "").strip()
            if len_km < 1.5 and not raw_name:
                continue

            rep_lon, rep_lat = representative_point(geom)
            dist = assign_district(rep_lon, rep_lat)
            if not dist:
                continue

            simp = simplify_geom(geom, 0.0012)
            if not simp["coordinates"]:
                continue

            seen_ids.add(osm_uri)
            water_features.append(
                {
                    "type": "Feature",
                    "properties": {
                        "id": f"osm_{osm_uri.split('/')[-1]}",
                        "name": raw_name or "Unnamed Stream / River",
                        "waterType": "river",
                        "district": dist,
                        "lengthKm": round(len_km, 2),
                        "minZoom": 7 if raw_name else 8,
                    },
                    "geometry": simp,
                }
            )

    # Merge any shipped Nagpur named reservoirs/lakes from data/external/nagpur_water_bodies.geojson if missing
    nagpur_file = ROOT / "data" / "external" / "nagpur_water_bodies.geojson"
    if nagpur_file.exists():
        ext = json.load(open(nagpur_file))
        existing_names = {(f["properties"]["district"], f["properties"]["name"].lower()) for f in water_features}
        for ef in ext.get("features", []):
            p = ef.get("properties", {})
            nm = str(p.get("name", "")).strip()
            dist = str(p.get("district", "Nagpur"))
            if not nm or (dist, nm.lower()) in existing_names:
                continue
            kind = str(p.get("kind", "lake")).lower()
            wtype = "reservoir" if "reservoir" in kind else ("pond" if "pond" in kind else "lake")
            simp = simplify_geom(ef["geometry"], 0.0004)
            water_features.append(
                {
                    "type": "Feature",
                    "properties": {
                        "id": str(p.get("id") or f"ngp_{len(water_features)}"),
                        "name": nm,
                        "waterType": wtype,
                        "district": dist,
                        "minZoom": 7,
                    },
                    "geometry": simp,
                }
            )
            existing_names.add((dist, nm.lower()))

    return water_features


def main() -> None:
    district_features = fetch_districts()
    water_features = fetch_qlever_water(district_features)

    # Verify per-district water coverage counts
    by_dist: Dict[str, int] = {}
    by_type: Dict[str, int] = {}
    for wf in water_features:
        d = wf["properties"]["district"]
        t = wf["properties"]["waterType"]
        by_dist[d] = by_dist.get(d, 0) + 1
        by_type[t] = by_type.get(t, 0) + 1

    print("Water bodies per district:", by_dist)
    print("Water bodies by type:", by_type)

    dist_fc = {"type": "FeatureCollection", "name": "vidarbha_districts", "features": district_features}
    water_fc = {"type": "FeatureCollection", "name": "vidarbha_water_bodies", "features": water_features}

    dist_path = OUT_DIR / "vidarbha_districts.geojson"
    water_path = OUT_DIR / "vidarbha_water_bodies.geojson"
    dist_path.write_text(json.dumps(dist_fc, separators=(",", ":")))
    water_path.write_text(json.dumps(water_fc, separators=(",", ":")))
    print(f"Wrote {dist_path} ({dist_path.stat().st_size // 1024} KB)")
    print(f"Wrote {water_path} ({water_path.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
