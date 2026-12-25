#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Export an arbitrary coordinate CSV to WGS84 GeoJSON / Shapefile ZIP / CSV.

Reuses the skill's own shapefile writer and coordinate transform so agents can
handle user-supplied point lists without writing ad-hoc export scripts.

Usage:
    python scripts/export_csv.py 清单.csv --out ./output/
    python scripts/export_csv.py 清单.csv --lon 经度 --lat 纬度 --crs gcj02 --name 清单
    python scripts/export_csv.py 清单.csv --lon longitude --lat latitude --crs wgs84
"""

import argparse
import csv
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import grid_common as G
import shp_writer as SW

LON_HINTS = ("longitude", "lon", "lng", "x", "经度", "东经", "经")
LAT_HINTS = ("latitude", "lat", "y", "纬度", "北纬", "纬")
WKT_HINTS = ("wkt", "geom", "geometry", "线几何", "几何")


def read_csv_any(path):
    """Read a CSV with automatic UTF-8 / GBK detection; return (headers, rows)."""
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "utf-8", "gb18030", "gbk"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise UnicodeDecodeError("unknown", raw, 0, 1, "cannot decode CSV")
    reader = csv.DictReader(text.splitlines())
    headers = [h.strip() for h in (reader.fieldnames or [])]
    rows = []
    for row in reader:
        clean = {}
        for k, v in row.items():
            if k is None:
                continue
            clean[k.strip()] = (v or "").strip()
        if any(clean.values()):
            rows.append(clean)
    return headers, rows


def guess_column(headers, hints, explicit=None):
    if explicit:
        for h in headers:
            if h.lower() == explicit.lower():
                return h
        raise ValueError("指定的列不存在：%s（可用列：%s）" % (explicit, ", ".join(headers)))
    lower = {h.lower(): h for h in headers}
    for hint in hints:
        if hint in lower:
            return lower[hint]
    for hint in hints:
        for h in headers:
            if hint in h.lower():
                return h
    return None


def parse_wkt_line(text):
    m = re.match(r"^\s*(?:LINESTRING|MULTILINESTRING)\s*\((.*)\)\s*$", text or "", re.I)
    if not m:
        return None
    body = m.group(1).replace("(", " ").replace(")", " ")
    parts = []
    for chunk in body.split(","):
        nums = [float(v) for v in chunk.strip().split() if v]
        if len(nums) >= 2:
            parts.append([nums[0], nums[1]])
    return parts or None


def export_csv_file(csv_path, out_dir=None, name=None, lon_col=None, lat_col=None,
                    crs="wgs84", max_attrs=8):
    """Convert a coordinate CSV into WGS84 GeoJSON, Shapefile ZIP and CSV."""
    if crs.lower() not in ("wgs84", "gcj02"):
        raise ValueError("crs 只支持 wgs84 或 gcj02")
    headers, rows = read_csv_any(csv_path)
    lon_key = guess_column(headers, LON_HINTS, lon_col)
    lat_key = guess_column(headers, LAT_HINTS, lat_col)
    if not lon_key or not lat_key:
        raise ValueError("未能自动识别经纬度列，请用 --lon / --lat 指定；可用列：%s" %
                         ", ".join(headers))
    wkt_key = guess_column(headers, WKT_HINTS)

    attr_cols = [h for h in headers if h not in (lon_key, lat_key, wkt_key)][:max_attrs]
    dbf_fields = [("seq", "N", 10, 0), ("lon", "N", 14, 6), ("lat", "N", 14, 6)]
    dbf_fields += [("a%d" % (i + 1), "C", 120, 0) for i in range(len(attr_cols))]

    features = []
    shp_features = []
    csv_rows = []
    skipped = 0
    for idx, row in enumerate(rows, 1):
        try:
            x, y = float(row[lon_key]), float(row[lat_key])
        except ValueError:
            skipped += 1
            continue
        if not (-180 <= x <= 180 and -90 <= y <= 90):
            skipped += 1
            continue
        wlon, wlat = (G.gcj02_to_wgs84(x, y) if crs.lower() == "gcj02" else (x, y))
        props = {h: row.get(h, "") for h in headers}
        props["wgs84_longitude"] = round(wlon, 6)
        props["wgs84_latitude"] = round(wlat, 6)
        wkt = parse_wkt_line(row.get(wkt_key, "")) if wkt_key else None
        if wkt:
            geom = {"type": "MultiLineString", "coordinates": [wkt]}
            shp_geom = ("PolyLine", [wkt])
        else:
            geom = {"type": "Point", "coordinates": [round(wlon, 6), round(wlat, 6)]}
            shp_geom = ("Point", (round(wlon, 6), round(wlat, 6)))
        features.append({"type": "Feature", "geometry": geom, "properties": props})
        shp_features.append((shp_geom, dict(
            {"seq": idx, "lon": round(wlon, 6), "lat": round(wlat, 6)},
            **{"a%d" % (i + 1): row.get(h, "")[:120] for i, h in enumerate(attr_cols)}
        )))
        csv_rows.append(props)

    base = name or os.path.splitext(os.path.basename(csv_path))[0]
    out_dir = os.path.abspath(out_dir or os.path.dirname(csv_path))
    stem = os.path.join(out_dir, base)
    os.makedirs(out_dir, exist_ok=True)
    geo_path = stem + ".geojson"
    shp_path = stem + "_shp.zip"
    csv_out = stem + "_wgs84.csv"

    fc = {"type": "FeatureCollection",
          "crs": {"type": "name", "properties": {"name": "EPSG:4326"}},
          "features": features}
    with open(geo_path, "w", encoding="utf-8") as f:
        f.write(json.dumps(fc, ensure_ascii=False, separators=(",", ":")))
    with open(csv_out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=headers + ["wgs84_longitude", "wgs84_latitude"])
        w.writeheader()
        w.writerows(csv_rows)
    shape_type = SW.SHAPE_POLYLINE if wkt_key and any(
        f["geometry"]["type"] == "MultiLineString" for f in features) else SW.SHAPE_POINT
    SW.zip_shapefiles([("csv_export", shape_type, dbf_fields, shp_features)], shp_path,
                      note=("source_crs=%s; target=EPSG:4326; attributes=%s" %
                            (crs.lower(), "; ".join("a%d=%s" % (i + 1, h)
                                                    for i, h in enumerate(attr_cols)))))
    return geo_path, shp_path, csv_out, len(features), skipped


def main():
    ap = argparse.ArgumentParser(description="任意坐标 CSV 导出 WGS84 GeoJSON / Shapefile ZIP / CSV")
    ap.add_argument("csv", help="输入 CSV 路径")
    ap.add_argument("--out", help="输出目录（默认与输入 CSV 同目录）")
    ap.add_argument("--name", help="输出文件名主干（默认沿用输入文件名）")
    ap.add_argument("--lon", help="经度列名（默认自动识别）")
    ap.add_argument("--lat", help="纬度列名（默认自动识别）")
    ap.add_argument("--crs", default="wgs84", choices=["wgs84", "gcj02"],
                    help="输入坐标系；gcj02 时自动反算为 WGS84")
    args = ap.parse_args()
    geo, shp, csvf, count, skipped = export_csv_file(
        args.csv, args.out, args.name, args.lon, args.lat, args.crs)
    print("已导出 %d 条要素（跳过 %d 条无效坐标）" % (count, skipped))
    print("  GeoJSON: %s" % geo)
    print("  Shapefile ZIP: %s" % shp)
    print("  CSV: %s" % csvf)
    return 0


if __name__ == "__main__":
    sys.exit(main())
