#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build a single-file HTML map of China's provincial transmission network
for the three nominal snapshots 2015 / 2020 / 2025.

Usage:
    python build_grid_map.py 安徽省
    python build_grid_map.py 青海 --out D:/maps/青海输电网络.html
    python build_grid_map.py --list
"""

import argparse
import csv
import json
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import grid_common as G
import shp_writer as SW

TEMPLATE = os.path.join(G.SKILL_DIR, "assets", "map_template.html")


def cache_dir():
    """User-level cache directory, kept outside the skill package (<=3 MB)."""
    env = os.environ.get("GRID_CACHE_DIR", "").strip()
    if env:
        return os.path.abspath(os.path.expanduser(env))
    return os.path.join(os.path.expanduser("~"), ".workbuddy", "cache", "cn-power-grid-map")


CACHE_DIR = cache_dir()


# ---------------------------------------------------------------------------
# Spatial index for province boundary
# ---------------------------------------------------------------------------
class BoundaryIndex:
    """Bucketed exterior-ring index for point-in-province and distance-to-border.

    Two spatial indexes:
      * xy buckets -> near-boundary distance queries (fast early hit)
      * y buckets  -> exact ray-casting point-in-polygon without scanning all edges
    """

    def __init__(self, rings_gcj, cell=0.1, ycell=0.05):
        self.rings = rings_gcj
        self.bbox = G.bbox_of_rings(rings_gcj)
        self.cell = cell
        self.ycell = ycell
        self.buckets = {}
        self.y_buckets = {}
        for ring in rings_gcj:
            for i in range(len(ring) - 1):
                ax, ay = ring[i][0], ring[i][1]
                bx, by = ring[i + 1][0], ring[i + 1][1]
                seg = (ax, ay, bx, by)
                x0, x1 = int(math.floor(min(ax, bx) / cell)), int(math.floor(max(ax, bx) / cell))
                y0, y1 = int(math.floor(min(ay, by) / cell)), int(math.floor(max(ay, by) / cell))
                for ix in range(x0, x1 + 1):
                    for iy in range(y0, y1 + 1):
                        self.buckets.setdefault((ix, iy), []).append(seg)
                if ay != by:
                    y0b = int(math.floor(min(ay, by) / ycell))
                    y1b = int(math.floor(max(ay, by) / ycell))
                    for iy in range(y0b, y1b + 1):
                        self.y_buckets.setdefault(iy, []).append(seg)

    def contains(self, x, y):
        b = self.bbox
        if x < b[0] or x > b[2] or y < b[1] or y > b[3]:
            return False
        edges = self.y_buckets.get(int(math.floor(y / self.ycell)), ())
        inside = False
        for ax, ay, bx, by in edges:
            if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
                inside = not inside
        return inside

    def near_or_inside(self, x, y, buf):
        b = self.bbox
        if x < b[0] - buf or x > b[2] + buf or y < b[1] - buf or y > b[3] + buf:
            return False
        if buf > 0:
            c = self.cell
            ix, iy = int(math.floor(x / c)), int(math.floor(y / c))
            span = int(math.ceil(buf / c))
            b2 = buf * buf
            buckets = self.buckets
            for dx in range(-span, span + 1):
                for dy in range(-span, span + 1):
                    for ax, ay, bx, by in buckets.get((ix + dx, iy + dy), ()):
                        if G.dist_segment_point_sq(x, y, ax, ay, bx, by) <= b2:
                            return True
        return self.contains(x, y)


def gcj_coords(coords):
    """Convert WGS84 coordinate (point or nested list) to GCJ-02."""
    if isinstance(coords[0], (int, float)):
        return list(G.wgs84_to_gcj02(coords[0], coords[1]))
    return [gcj_coords(c) for c in coords]


def _hit_line(index, coords_gcj, buf, step):
    for line in coords_gcj:
        for x, y in G.sample_polyline(line, step=step):
            if index.near_or_inside(x, y, buf):
                return True
    return False


def _iter_hit_lines(index, source, year, layer, pb, buf, step, tol):
    """Yield (attrs, simplified WGS84 coords) for lines touching the province.

    WGS84 bbox pre-filtering skips >90% of national vertices before GCJ-02
    conversion (the offset is bounded by ~0.01 deg, covered by `pb`).
    """
    for attrs, geom in G.iter_layer(source, layer, year):
        raw = geom["coords"]
        if not G.bbox_overlap(G.bbox_of_coords(raw), pb):
            continue
        g = gcj_coords(raw)
        if not G.bbox_overlap(G.bbox_of_coords(g), index.bbox, buf):
            continue
        if not _hit_line(index, g, buf, step):
            continue
        yield attrs, [G.simplify_polyline(part, tol) for part in G.round_coords(raw, 4)]


def extract_features(index, buf):
    """Extract per-year, per-layer features clipped to the province.

    Key optimization: WGS84 bbox pre-filtering before any GCJ-02 conversion.
    GCJ-02 offset in China is bounded by ~0.01 deg, so a 0.02 deg safety margin
    makes the pre-filter exact while skipping >90% of national line vertices.
    """
    result = {}
    stats = {}
    # Conservative WGS84 pre-filter box (GCJ offset <= 0.01 deg)
    pad = buf + 0.02
    pb = (index.bbox[0] - pad, index.bbox[1] - pad,
          index.bbox[2] + pad, index.bbox[3] + pad)
    step = min(0.05, max(0.015, buf * 0.45)) if buf > 0 else 0.02
    simplify_tol = 0.0025

    for year in G.YEARS:
        source = G.layer_source(year)
        data = {"transmission": [], "substation": [], "plant": [], "links": []}
        st = {"lines": 0, "km": 0.0, "sub": 0, "plant": 0, "links": 0, "volt": {}}
        t0 = time.time()

        for attrs, c in _iter_hit_lines(index, source, year, "power_transmission",
                                        pb, buf, step, simplify_tol):
            km = (G.to_float(attrs.get("aplength")) or 0.0) / 1000.0
            kv = G.voltage_kv(attrs.get("voltage"))
            name = (attrs.get("name_osm") or "").strip()[:120]
            fid = (attrs.get("from_id") or "").strip()
            tid = (attrs.get("to_id") or "").strip()
            key = ("%s:%s" % (fid, tid)) if (fid and tid) else ""
            data["transmission"].append({
                "c": c, "kv": kv, "km": round(km, 2),
                "cir": attrs.get("cir_osm", ""), "cab": attrs.get("cab_osm", ""),
                "lt": attrs.get("LINE_TIME", ""), "name": name, "k": key
            })
            st["lines"] += 1
            st["km"] += km
            if kv:
                st["volt"][str(kv)] = st["volt"].get(str(kv), 0) + 1

        for attrs, geom in G.iter_layer(source, "substation", year):
            lon, lat = geom["coords"][0], geom["coords"][1]
            if not (pb[0] <= lon <= pb[2] and pb[1] <= lat <= pb[3]):
                continue
            c = G.wgs84_to_gcj02(lon, lat)
            if not index.near_or_inside(c[0], c[1], 0.006):
                continue
            kv = G.voltage_kv(attrs.get("voltage_1"))
            data["substation"].append({
                "c": [round(lon, 4), round(lat, 4)],
                "n": (attrs.get("名称") or attrs.get("名称en") or "").strip(),
                "kv": kv, "city": (attrs.get("adcity") or "").strip(),
                "dist": (attrs.get("addistrict") or "").strip(),
                "t": (attrs.get("time_image") or "").strip()
            })
            st["sub"] += 1

        for attrs, geom in G.iter_layer(source, "power_plant", year):
            pt = geom["coords"]
            if not isinstance(pt[0], (int, float)):  # MultiPoint -> first representative point
                pt = pt[0]
            lon, lat = pt[0], pt[1]
            if not (pb[0] <= lon <= pb[2] and pb[1] <= lat <= pb[3]):
                continue
            c = G.wgs84_to_gcj02(lon, lat)
            if not index.near_or_inside(c[0], c[1], 0.006):
                continue
            data["plant"].append({
                "c": [round(lon, 4), round(lat, 4)],
                "n": (attrs.get("Plant____1") or attrs.get("Plant___Pr") or "").strip(),
                "type": (attrs.get("Type") or "").strip(),
                "mw": G.to_float(attrs.get("capacity")),
                "sy": (attrs.get("Start_year") or "").strip(),
                "prov": (attrs.get("Subnationa") or "").strip()
            })
            st["plant"] += 1

        for attrs, c in _iter_hit_lines(index, source, year, "GridLinks",
                                        pb, buf, step, simplify_tol):
            data["links"].append({
                "c": c,
                "mw": G.to_float(attrs.get("CAP_MW")),
                "kv": G.voltage_kv(attrs.get("SUB_KV")),
                "km": G.to_float(attrs.get("DIST_KM")),
                "m": (attrs.get("MATCH_MTH") or "").strip()
            })
            st["links"] += 1

        st["km"] = round(st["km"], 1)
        stats[str(year)] = st
        result[str(year)] = data
        print("  %d: 线路 %d 条 / %.0f km, 变电站 %d, 电厂 %d, 厂站连接 %d (%.1fs)" %
              (year, st["lines"], st["km"], st["sub"], st["plant"], st["links"], time.time() - t0),
              flush=True)
    return result, stats


def get_province_bundle(province, buf, use_cache=True):
    canonical = G.resolve_province(province)
    geom, props = G.get_province_geometry(canonical)
    rings = G.exterior_rings(geom)
    # Full-precision rings for spatial clipping; simplified closed rings (>=4 pts) for drawing
    rings_draw = []
    for ring in rings:
        s = [[round(p[0], 4), round(p[1], 4)] for p in G.simplify_polyline(ring, 0.003)]
        if len(s) >= 4:
            if s[0] == s[-1]:
                s = s[:-1]
            if len(s) >= 3:
                rings_draw.append(s)
    b = G.bbox_of_rings(rings)
    # Auto-scale buffer for small provinces
    diag = math.hypot(b[2] - b[0], b[3] - b[1])
    effective_buf = min(0.25, max(0.05, min(buf, diag * 0.03))) if buf > 0 else 0.0
    # Include the data source in the cache key: importing full-precision zips
    # after using the bundled compact pack must invalidate old cache entries.
    source_kind = G.layer_source(G.YEARS[0])[0]
    cache_key = "%s_%s_%s_%.3f_v4.json" % (
        canonical, "".join(map(str, G.YEARS)), source_kind, effective_buf)
    os.makedirs(CACHE_DIR, exist_ok=True)
    cache_file = os.path.join(CACHE_DIR, cache_key)
    if use_cache and os.path.exists(cache_file):
        with open(cache_file, "r", encoding="utf-8") as f:
            cached = json.load(f)
        cached["province"] = G.display_province(canonical)
        return cached, canonical
    index = BoundaryIndex(rings)
    data, stats = extract_features(index, effective_buf)
    bounds = [round(b[0] - 0.02, 4), round(b[1] - 0.02, 4),
              round(b[2] + 0.02, 4), round(b[3] + 0.02, 4)]
    bundle = {
        "province": G.display_province(canonical), "years": list(G.YEARS),
        "source": source_kind, "buffer": effective_buf, "bounds": bounds,
        "boundary": rings_draw, "data": data, "stats": stats
    }
    # json.dumps + single write uses the C encoder; json.dump(stream) iterates
    # chunks in pure Python and is ~3x slower on multi-MB province bundles.
    with open(cache_file, "w", encoding="utf-8") as f:
        f.write(json.dumps(bundle, ensure_ascii=False, separators=(",", ":")))
    return bundle, canonical


def context_rings(canonical):
    """Provincial outline rings (GCJ-02) for a quiet administrative base map.

    Excludes the target province (drawn separately at higher emphasis) and keeps
    the South China Sea nine-dash line as short polyline segments.
    Returns (province_rings, nine_dash_segments).
    """
    out, nine = [], []
    for f in G.load_provinces()["features"]:
        ad = f["properties"].get("adcode")
        name = f["properties"].get("name")
        if name == canonical:
            continue
        is_nine = (ad == "100000_JD")
        tol = 0.005 if is_nine else 0.04
        dec = 4 if is_nine else 3
        for ring in G.exterior_rings(f["geometry"]):
            s = G.simplify_polyline(ring, tol)
            if is_nine:
                if len(s) >= 2:
                    nine.append([[round(p[0], dec), round(p[1], dec)] for p in s])
            elif len(s) >= 4:
                s = [[round(p[0], dec), round(p[1], dec)] for p in s]
                if s[0] == s[-1]:
                    s = s[:-1]
                if len(s) >= 3:
                    out.append(s)
    return out, nine


def export_sidecars(bundle, out_html):
    """Write GeoJSON (EPSG:4326), CSV and Shapefile ZIP next to the HTML.

    A single conversion (shp_writer.features_from_bundle) feeds both GeoJSON
    and Shapefile so their geometry and attributes cannot drift apart.
    """
    stem = os.path.splitext(out_html)[0]
    geo_path = stem + "_输电网络_三期.geojson"
    csv_path = stem + "_输电线路_三期.csv"
    shp_path = stem + "_输电网络_三期_shp.zip"

    layers = SW.features_from_bundle(bundle)
    first_year = {}
    for _geom, attrs in layers["power_transmission"]:
        key = attrs["line_key"]
        if key and key not in first_year:
            first_year[key] = attrs["first_year"]

    fc = {"type": "FeatureCollection",
          "crs": {"type": "name", "properties": {"name": "EPSG:4326"}},
          "features": []}
    for name, features in layers.items():
        gtype = "Point" if SW.LAYER_SPECS[name]["shape_type"] == SW.SHAPE_POINT else "MultiLineString"
        for geom, attrs in features:
            fc["features"].append({
                "type": "Feature",
                "geometry": {"type": gtype, "coordinates": geom[1]},
                "properties": attrs
            })
    with open(geo_path, "w", encoding="utf-8") as f:
        f.write(json.dumps(fc, ensure_ascii=False, separators=(",", ":")))
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["year", "first_year", "line_key", "voltage_kv", "length_km", "circuits",
                    "cables", "line_time", "name_osm", "longitude", "latitude"])
        for year in G.YEARS:
            for item in bundle["data"][str(year)]["transmission"]:
                p = item["c"][0][0] if item["c"] and item["c"][0] else []
                key = item.get("k", "")
                w.writerow([year, first_year.get(key, G.YEARS[-1]), key,
                            item["kv"] or "", item["km"] or "", item["cir"] or "",
                            item["cab"] or "", item["lt"] or "", item["name"] or "",
                            p[0] if len(p) > 1 else "", p[1] if len(p) > 1 else ""])
    SW.zip_shapefiles(layers, shp_path, province=bundle["province"],
                      note="2015/2020/2025 snapshots; EPSG:4326; UTF-8 DBF")
    return geo_path, csv_path, shp_path


def main():
    ap = argparse.ArgumentParser(description="生成省级输电网络三期（2015/2020/2025）HTML 地图")
    ap.add_argument("province", nargs="?", help="省份名称，如 安徽省 / 安徽 / Anhui / 青海")
    ap.add_argument("--out", help="输出 HTML 路径（默认当前目录）")
    ap.add_argument("--buffer", type=float, default=0.12,
                    help="线路纳入省界的缓冲角距（度，默认 0.12，约 10 km）")
    ap.add_argument("--no-cache", action="store_true", help="忽略缓存重新提取")
    ap.add_argument("--no-sidecar", action="store_true", help="不额外输出 GeoJSON / CSV / Shapefile ZIP 文件")
    ap.add_argument("--list", action="store_true", help="列出全部支持的省级行政区")
    args = ap.parse_args()

    if args.list:
        for name in G.list_provinces():
            print(name)
        return 0
    if not args.province:
        ap.error("请提供省份名称，或使用 --list 查看支持的省份")

    print("准备省份：%s" % args.province, flush=True)
    t0 = time.time()
    bundle, canonical = get_province_bundle(args.province, args.buffer, not args.no_cache)
    display = bundle["province"]
    title = "%s输电网络时空演变（2015 / 2020 / 2025）" % display
    html_name = "%s_输电网络_2015_2020_2025.html" % display
    out_html = os.path.abspath(args.out) if args.out else os.path.join(os.getcwd(), html_name)
    if os.path.isdir(out_html):
        out_html = os.path.join(out_html, html_name)
    os.makedirs(os.path.dirname(out_html), exist_ok=True)

    bundle["filename"] = html_name
    bundle["context"], bundle["nine_dash"] = context_rings(canonical)
    with open(TEMPLATE, "r", encoding="utf-8") as f:
        tpl = f.read()
    payload = json.dumps(bundle, ensure_ascii=False, separators=(",", ":"))
    # Escape sequences that could prematurely close the script tag
    payload = payload.replace("</", "<\\/")
    html = tpl.replace("__PAGE_TITLE__", title).replace("__GRID_DATA__", payload)
    with open(out_html, "w", encoding="utf-8") as f:
        f.write(html)

    print("已生成 %s (%.2f MB)" % (out_html, os.path.getsize(out_html) / 1048576.0))
    if not args.no_sidecar:
        geo, csvf, shpf = export_sidecars(bundle, out_html)
        print("附带数据 %s (%.2f MB)" % (geo, os.path.getsize(geo) / 1048576.0))
        print("附带数据 %s" % csvf)
        print("附带数据 %s (%.2f MB)" % (shpf, os.path.getsize(shpf) / 1048576.0))
    print("总耗时 %.1fs" % (time.time() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
