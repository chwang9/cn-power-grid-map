#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Minimal ESRI Shapefile writer using only the Python standard library.

Supports Point (shape type 1) and PolyLine (shape type 3, including multi-part
lines), dBASE III attribute tables with UTF-8 .cpg, WGS84 .prj, and a
multi-layer .zip bundle. No third-party dependency (pyshp / GDAL not required).

Geometry convention matches the rest of this skill:
    geom = ('Point', (x, y))
    geom = ('PolyLine', [ [(x, y), ...], [(x, y), ...], ... ])
"""

import datetime
import os
import struct
import zipfile

WGS84_PRJ = (
    'GEOGCS["GCS_WGS_1984",DATUM["D_WGS_1984",'
    'SPHEROID["WGS_1984",6378137.0,298.257223563]],'
    'PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]]'
)

SHAPE_POINT = 1
SHAPE_POLYLINE = 3

# Layer field schemas: (name, dBASE type, width, decimals).
# dBASE / Shapefile field names are ASCII and <= 10 characters.
LAYER_SPECS = {
    "power_transmission": {
        "shape_type": SHAPE_POLYLINE,
        "fields": [
            ("year", "N", 4, 0), ("first_year", "N", 4, 0),
            ("line_key", "C", 40, 0), ("voltage_kv", "N", 6, 0),
            ("length_km", "N", 12, 2), ("circuits", "C", 20, 0),
            ("cables", "C", 20, 0), ("line_time", "C", 24, 0),
            ("name_osm", "C", 120, 0),
        ],
    },
    "substation": {
        "shape_type": SHAPE_POINT,
        "fields": [
            ("year", "N", 4, 0), ("layer", "C", 16, 0),
            ("name", "C", 100, 0), ("voltage_kv", "N", 6, 0),
            ("adcity", "C", 40, 0), ("addistrict", "C", 40, 0),
            ("time_image", "C", 24, 0),
        ],
    },
    "power_plant": {
        "shape_type": SHAPE_POINT,
        "fields": [
            ("year", "N", 4, 0), ("layer", "C", 16, 0),
            ("name", "C", 100, 0), ("type", "C", 32, 0),
            ("capacity_mw", "N", 14, 3), ("start_year", "C", 16, 0),
            ("subnational", "C", 40, 0),
        ],
    },
    "GridLinks": {
        "shape_type": SHAPE_POLYLINE,
        "fields": [
            ("year", "N", 4, 0), ("layer", "C", 16, 0),
            ("cap_mw", "N", 14, 3), ("sub_kv", "N", 6, 0),
            ("dist_km", "N", 12, 3), ("match_mth", "C", 24, 0),
        ],
    },
}


def _clip_utf8(text, width):
    """Encode text to UTF-8 without splitting a multi-byte character."""
    b = bytearray()
    for ch in str(text):
        cb = ch.encode("utf-8")
        if len(b) + len(cb) > width:
            break
        b += cb
    return bytes(b)


def _field_bytes(value, ftype, width, decimals):
    if value is None or value == "":
        return b" " * width
    if ftype == "C":
        return _clip_utf8(value, width).ljust(width, b" ")
    # Numeric field
    try:
        num = float(value)
    except (TypeError, ValueError):
        return b"#" * width
    s = ("%.*f" % (decimals, num)) if decimals else ("%d" % round(num))
    if len(s) > width and decimals:
        s = "%.*f" % (max(0, decimals - 1), num)
    if len(s) > width:
        return b"#" * width
    return s.rjust(width).encode("ascii")


def write_dbf(fields, rows):
    """Build a dBASE III table. rows is a list of attribute dicts."""
    now = datetime.date.today()
    nrec = len(rows)
    hlen = 32 + 32 * len(fields) + 1
    rlen = 1 + sum(w for _, _, w, _ in fields)
    hdr = bytearray(32)
    hdr[0] = 0x03
    hdr[1], hdr[2], hdr[3] = now.year % 100, now.month, now.day
    struct.pack_into("<IHH", hdr, 4, nrec, hlen, rlen)
    buf = bytearray(hdr)
    for name, ftype, width, decimals in fields:
        fd = bytearray(32)
        nb = name.encode("ascii")[:10]
        fd[:len(nb)] = nb
        fd[11] = ord(ftype)
        fd[16] = width
        fd[17] = decimals
        buf += fd
    buf.append(0x0D)
    for row in rows:
        rec = bytearray(b" ")
        for name, ftype, width, decimals in fields:
            rec += _field_bytes(row.get(name), ftype, width, decimals)
        buf += rec
    buf.append(0x1A)
    return bytes(buf)


def _valid_features(features, shape_type):
    """Filter out empty geometries so .shp record count always equals .dbf rows."""
    out = []
    for geom, attrs in features:
        kind, data = geom
        if kind == "Point" and len(data) >= 2:
            out.append((geom, attrs))
        elif kind == "PolyLine" and any(part for part in data):
            out.append((geom, attrs))
    return out


def _records_of(features, shape_type):
    """Return (record_blocks, bbox) with contiguous 1-based record numbers."""
    blocks = []
    xmin = ymin = float("inf")
    xmax = ymax = float("-inf")
    for geom, _attrs in features:
        kind, data = geom
        rec_no = len(blocks) + 1
        if kind == "Point":
            x, y = float(data[0]), float(data[1])
            content = struct.pack("<i2d", SHAPE_POINT, x, y)
            bx1 = by1 = x
            bx2 = by2 = y
        elif kind == "PolyLine":
            parts = [[(float(p[0]), float(p[1])) for p in part] for part in data if part]
            flat = [p for part in parts for p in part]
            if not flat:
                continue
            bx1 = min(p[0] for p in flat)
            by1 = min(p[1] for p in flat)
            bx2 = max(p[0] for p in flat)
            by2 = max(p[1] for p in flat)
            offsets = []
            acc = 0
            for part in parts:
                offsets.append(acc)
                acc += len(part)
            content = struct.pack("<i4d2i", SHAPE_POLYLINE, bx1, by1, bx2, by2,
                                  len(parts), len(flat))
            content += struct.pack("<%di" % len(offsets), *offsets)
            content += struct.pack("<%dd" % (2 * len(flat)),
                                   *[v for p in flat for v in p])
        else:
            continue
        blocks.append((rec_no, struct.pack(">ii", rec_no, len(content) // 2) + content))
        xmin, ymin = min(xmin, bx1), min(ymin, by1)
        xmax, ymax = max(xmax, bx2), max(ymax, by2)
    if not blocks:
        xmin = ymin = xmax = ymax = 0.0
    return blocks, (xmin, ymin, xmax, ymax)


def _shp_header(file_length_words, shape_type, bbox):
    hdr = bytearray(100)
    struct.pack_into(">i", hdr, 0, 9994)
    struct.pack_into(">i", hdr, 24, file_length_words)
    struct.pack_into("<i", hdr, 32, 1000)
    struct.pack_into("<i", hdr, 36, shape_type)
    struct.pack_into("<4d", hdr, 40, *bbox)
    return bytes(hdr)


def write_shapefile_pair(features, shape_type, fields):
    """Return (shp_bytes, shx_bytes, dbf_bytes) for one layer."""
    features = _valid_features(features, shape_type)
    blocks, bbox = _records_of(features, shape_type)
    shp_body = b"".join(rec for _, rec in blocks)
    shp = _shp_header((100 + len(shp_body)) // 2, shape_type, bbox) + shp_body
    shx_body = bytearray()
    offset = 50  # 100-byte header expressed in 16-bit words
    for _, rec in blocks:
        length_words = len(rec) // 2 - 4
        shx_body += struct.pack(">ii", offset, length_words)
        offset += len(rec) // 2
    shx = _shp_header((100 + len(shx_body)) // 2, shape_type, bbox) + bytes(shx_body)
    dbf = write_dbf(fields, [attrs for _geom, attrs in features])
    return shp, shx, dbf


def features_from_bundle(bundle, years=None, layer_names=None):
    """Convert a skill province bundle into {layer: [(geom, attrs), ...]}."""
    years = list(years) if years is not None else list(bundle["years"])
    layer_names = list(layer_names) if layer_names is not None else list(LAYER_SPECS)
    first_year = {}
    for y in bundle["years"]:
        for f in bundle["data"][str(y)]["transmission"]:
            key = f.get("k", "")
            if key and key not in first_year:
                first_year[key] = y
    out = {name: [] for name in layer_names}
    for year in years:
        d = bundle["data"][str(year)]
        if "power_transmission" in out:
            for f in d["transmission"]:
                key = f.get("k", "")
                coords = [part for part in f["c"] if part]
                if not coords:
                    continue
                out["power_transmission"].append((
                    ("PolyLine", coords),
                    {"year": year, "first_year": first_year.get(key, years[-1]),
                     "line_key": key, "layer": "power_transmission",
                     "voltage_kv": f.get("kv") or "",
                     "length_km": f.get("km") or "", "circuits": f.get("cir") or "",
                     "cables": f.get("cab") or "", "line_time": f.get("lt") or "",
                     "name_osm": f.get("name") or ""},
                ))
        if "substation" in out:
            for f in d["substation"]:
                out["substation"].append((
                    ("Point", f["c"]),
                    {"year": year, "layer": "substation", "name": f.get("n") or "",
                     "voltage_kv": f.get("kv") or "", "adcity": f.get("city") or "",
                     "addistrict": f.get("dist") or "", "time_image": f.get("t") or ""},
                ))
        if "power_plant" in out:
            for f in d["plant"]:
                out["power_plant"].append((
                    ("Point", f["c"]),
                    {"year": year, "layer": "power_plant", "name": f.get("n") or "",
                     "type": f.get("type") or "", "capacity_mw": f.get("mw") or "",
                     "start_year": f.get("sy") or "", "subnational": f.get("prov") or ""},
                ))
        if "GridLinks" in out:
            for f in d["links"]:
                coords = [part for part in f["c"] if part]
                if not coords:
                    continue
                out["GridLinks"].append((
                    ("PolyLine", coords),
                    {"year": year, "layer": "GridLinks", "cap_mw": f.get("mw") or "",
                     "sub_kv": f.get("kv") or "", "dist_km": f.get("km") or "",
                     "match_mth": f.get("m") or ""},
                ))
    return out


def zip_shapefiles(layer_data, out_zip, province="", note=""):
    """Write a ZIP containing one shapefile set (.shp/.shx/.dbf/.prj/.cpg) per layer.

    layer_data: {layer_name: [(geom, attrs), ...]} or list of
                (layer_name, shape_type, fields, features).
    """
    if isinstance(layer_data, dict):
        items = [(name, LAYER_SPECS[name]["shape_type"], LAYER_SPECS[name]["fields"], feats)
                 for name, feats in layer_data.items() if name in LAYER_SPECS]
    else:
        items = list(layer_data)
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for name, shape_type, fields, features in items:
            shp, shx, dbf = write_shapefile_pair(features, shape_type, fields)
            z.writestr(name + ".shp", shp)
            z.writestr(name + ".shx", shx)
            z.writestr(name + ".dbf", dbf)
            z.writestr(name + ".prj", WGS84_PRJ.encode("ascii"))
            z.writestr(name + ".cpg", b"UTF-8")
        lines = [
            "China Provincial Power Grid Map - Shapefile Export",
            "CRS: WGS 84 / EPSG:4326 (geographic degrees)",
            "DBF encoding: UTF-8 (.cpg)",
            "Layers: " + ", ".join(it[0] for it in items),
        ]
        if province:
            lines.append("Province: " + province)
        if note:
            lines.append(note)
        z.writestr("README.txt", ("\n".join(lines) + "\n").encode("utf-8"))
    return out_zip
