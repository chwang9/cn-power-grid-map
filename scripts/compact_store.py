#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Compact, self-contained copy of the three-snapshot power grid source data.

Why: the full raw Shapefile archives are ~40 MB and cannot live inside a <=3 MB
skill package. This module stores the exact attributes used by build_grid_map.py
plus geometries simplified at the skill's own output tolerance (0.0025 deg,
4 decimal places), delta-varint encoded and LZMA compressed (~2 MB total).

The compact pack is a fallback, not a downgrade of the primary path: whenever
the original power_infrastructure_{2015,2020,2025}.zip archives are available,
build_grid_map.py reads them directly. When they are absent (clean install,
offline agent, empty cache), the bundled pack makes the skill work out of the
box without network access or manual data import.

Usage:
    python scripts/compact_store.py --build        # rebuild data/grid_compact.bin from raw zips
    python scripts/compact_store.py --verify       # decode and report record counts
"""

import argparse
import lzma
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import grid_common as G

MAGIC = b"GRIDCMP1"
SCALE = 10000.0
SIMPLIFY_TOL = 0.0025
FIELDS = {
    "power_transmission": ("aplength", "voltage", "name_osm", "cir_osm", "cab_osm",
                           "LINE_TIME", "from_id", "to_id"),
    "substation": ("voltage_1", "名称", "名称en", "adcity", "addistrict", "time_image"),
    "power_plant": ("Plant____1", "Plant___Pr", "Type", "capacity", "Start_year", "Subnationa"),
    "GridLinks": ("CAP_MW", "SUB_KV", "DIST_KM", "MATCH_MTH"),
}


def compact_path():
    return G.compact_path()


# ---------------------------------------------------------------------------
# varint primitives
# ---------------------------------------------------------------------------
def _uvarint(n):
    out = bytearray()
    while n >= 0x80:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    out.append(n)
    return bytes(out)


def _svarint(n):
    return _uvarint((n << 1) ^ (n >> 31) if n < 0 else (n << 1))


def _read_uvarint(buf, pos):
    n = shift = 0
    while True:
        if pos >= len(buf):
            raise ValueError("truncated varint")
        b = buf[pos]
        pos += 1
        n |= (b & 0x7F) << shift
        if not (b & 0x80):
            return n, pos
        shift += 7
        if shift > 35:
            raise ValueError("invalid varint length")


def _read_svarint(buf, pos):
    n, pos = _read_uvarint(buf, pos)
    return ((n >> 1) ^ -(n & 1)), pos


def _q(v):
    return int(round(float(v) * SCALE))


def _encode_geometry(geom, layer):
    """Encode a geometry into the compact binary form."""
    c = geom["coords"]
    if layer in ("power_transmission", "GridLinks"):
        parts = [G.simplify_polyline(G.round_coords(p, 4), SIMPLIFY_TOL) for p in c]
        parts = [p for p in parts if len(p) >= 2]
        if not parts:
            return None
        out = bytearray([1]) + _uvarint(len(parts))
        for part in parts:
            out += _uvarint(len(part))
            px = py = 0
            for x, y in part:
                qx, qy = _q(x), _q(y)
                out += _svarint(qx - px) + _svarint(qy - py)
                px, py = qx, qy
        return bytes(out)
    # Point / MultiPoint: build_grid_map only uses the first representative point
    pt = c if isinstance(c[0], (int, float)) else c[0]
    return b"\x00" + _svarint(_q(pt[0])) + _svarint(_q(pt[1]))


def _decode_geometry(buf, pos):
    kind = buf[pos]
    pos += 1
    if kind == 0:
        x, pos = _read_svarint(buf, pos)
        y, pos = _read_svarint(buf, pos)
        return {"type": "Point", "coords": [x / SCALE, y / SCALE]}, pos
    if kind == 1:
        nparts, pos = _read_uvarint(buf, pos)
        if nparts < 0 or nparts > 100000:
            raise ValueError("invalid part count")
        parts = []
        for _ in range(nparts):
            npts, pos = _read_uvarint(buf, pos)
            if npts < 0 or npts > 1000000:
                raise ValueError("invalid point count")
            line = []
            px = py = 0
            for _ in range(npts):
                dx, pos = _read_svarint(buf, pos)
                dy, pos = _read_svarint(buf, pos)
                px += dx
                py += dy
                line.append([px / SCALE, py / SCALE])
            parts.append(line)
        return {"type": "MultiLineString", "coords": parts}, pos
    raise ValueError("unknown geometry kind: %d" % kind)


def _encode_record(attrs, geom, fields, layer):
    out = bytearray()
    for key in fields:
        v = str(attrs.get(key) or "").replace("\x1f", " ").replace("\n", " ")
        raw = v.encode("utf-8")
        out += _uvarint(len(raw)) + raw
    g = _encode_geometry(geom, layer)
    return bytes(out) + g


def build_pack(out_path=None, source_dir=None):
    """Build data/grid_compact.bin from the three raw source zip archives."""
    out_path = out_path or compact_path()
    source_dir = source_dir or G.external_data_dir()
    payload = bytearray(MAGIC)
    summary = {}
    for year in G.YEARS:
        zpath = os.path.join(source_dir, "power_infrastructure_%d.zip" % year)
        if not os.path.isfile(zpath):
            raise FileNotFoundError("缺少原始数据包：" + zpath)
        for layer in G.LAYERS:
            fields = FIELDS[layer]
            items = G.read_layer(zpath, layer, year)
            body = bytearray(_uvarint(len(items)))
            used = 0
            for attrs, geom in items:
                enc = _encode_record(attrs, geom, fields, layer)
                if enc is None:
                    continue
                body += _uvarint(len(enc)) + enc
                used += 1
            payload += _uvarint(len(body)) + body
            summary[(year, layer)] = used
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    compressed = lzma.compress(bytes(payload), preset=9)
    with open(out_path, "wb") as f:
        f.write(compressed)
    return out_path, compressed, summary


_CACHE = None


def load_pack(path=None):
    """Decode the bundled compact pack once and cache in memory.

    Returns {(year, layer): [(attrs, geom), ...]} matching grid_common.read_layer.
    """
    global _CACHE
    path = path or compact_path()
    if _CACHE is not None and _CACHE[0] == path:
        return _CACHE[1]
    with open(path, "rb") as f:
        raw = lzma.decompress(f.read())
    if not raw.startswith(MAGIC):
        raise ValueError("紧凑数据包格式无效：" + path)
    pos = len(MAGIC)
    data = {}
    for year in G.YEARS:
        for layer in G.LAYERS:
            block_len, pos = _read_uvarint(raw, pos)
            block = raw[pos:pos + block_len]
            pos += block_len
            bpos = 0
            count, bpos = _read_uvarint(block, bpos)
            fields = FIELDS[layer]
            items = []
            for _ in range(count):
                rec_len, bpos = _read_uvarint(block, bpos)
                rec = block[bpos:bpos + rec_len]
                bpos += rec_len
                rpos = 0
                attrs = {}
                for key in fields:
                    n, rpos = _read_uvarint(rec, rpos)
                    attrs[key] = rec[rpos:rpos + n].decode("utf-8")
                    rpos += n
                geom, rpos = _decode_geometry(rec, rpos)
                if rpos != len(rec):
                    raise ValueError("紧凑数据包记录长度不符")
                items.append((attrs, geom))
            data[(year, layer)] = items
    _CACHE = (path, data)
    return data


def iter_compact_layer(year, layer, path=None):
    """Yield (attrs, geom) for one year/layer from the bundled compact pack."""
    return iter(load_pack(path).get((year, layer), ()))


def main():
    ap = argparse.ArgumentParser(description="内置紧凑数据包生成与校验")
    ap.add_argument("--build", action="store_true", help="从三期原始 zip 重建 data/grid_compact.bin")
    ap.add_argument("--verify", action="store_true", help="解码校验内置数据包")
    ap.add_argument("--source", help="原始数据目录（默认外部数据目录）")
    ap.add_argument("--out", help="输出路径（默认 data/grid_compact.bin）")
    args = ap.parse_args()
    if args.build:
        p, comp, summary = build_pack(args.out, args.source)
        print("已生成 %s (%.3f MB)" % (p, len(comp) / 1048576.0))
        for k, v in sorted(summary.items()):
            print("  %d %-20s %d 条" % (k[0], k[1], v))
    if args.verify or not args.build:
        p = args.out or compact_path()
        data = load_pack(p)
        print("校验通过 %s (%.3f MB)" % (p, os.path.getsize(p) / 1048576.0))
        for k, v in sorted(data.items()):
            print("  %d %-20s %d 条" % (k[0], k[1], len(v)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
