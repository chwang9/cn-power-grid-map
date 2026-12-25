#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Common utilities (Python standard library only).

Shapefile reading, province aliases, WGS84 <-> GCJ-02 conversion,
geometry helpers, and two-tier data source lookup.
"""

import json
import lzma
import math
import os
import struct
import zipfile

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(SKILL_DIR, "data")
USER_DATA_DIR = os.path.join(os.path.expanduser("~"), ".workbuddy", "data", "cn-power-grid-map")
YEARS = (2015, 2020, 2025)
LAYERS = ("power_transmission", "substation", "power_plant", "GridLinks")


def external_data_dir():
    """User-level data directory, kept outside the skill package (<=3 MB)."""
    env = os.environ.get("GRID_DATA_DIR", "").strip()
    if env:
        return os.path.abspath(os.path.expanduser(env))
    return USER_DATA_DIR


def data_dirs():
    """Search order: bundled skill data first, then the external data directory."""
    out, seen = [], set()
    for d in (DATA_DIR, external_data_dir()):
        if d not in seen:
            seen.add(d)
            out.append(d)
    return out


def resolve_data_file(filename):
    """Locate a data file across skill data dir and external data dir."""
    for d in data_dirs():
        p = os.path.join(d, filename)
        if os.path.isfile(p):
            return p
    return os.path.join(external_data_dir(), filename)


PROVINCE_FILE = resolve_data_file("china_provinces.json.xz")
if not os.path.isfile(PROVINCE_FILE):
    PROVINCE_FILE = resolve_data_file("china_provinces.json")


def compact_path():
    """Bundled compact data pack (~2.3 MB); works when raw zips are absent."""
    env = os.environ.get("GRID_COMPACT_DATA", "").strip()
    if env:
        return os.path.abspath(os.path.expanduser(env))
    return os.path.join(DATA_DIR, "grid_compact.bin")

# ---------------------------------------------------------------------------
# Province aliases -> canonical DataV province name
# ---------------------------------------------------------------------------
PROVINCE_ALIASES = {
    "北京市": "北京市", "北京": "北京市", "Beijing": "北京市", "京": "北京市",
    "天津市": "天津市", "天津": "天津市", "Tianjin": "天津市", "津": "天津市",
    "河北省": "河北省", "河北": "河北省", "Hebei": "河北省", "冀": "河北省",
    "山西省": "山西省", "山西": "山西省", "Shanxi": "山西省", "晋": "山西省",
    "内蒙古自治区": "内蒙古自治区", "内蒙古": "内蒙古自治区", "内蒙": "内蒙古自治区",
    "Inner Mongolia": "内蒙古自治区", "蒙": "内蒙古自治区",
    "辽宁省": "辽宁省", "辽宁": "辽宁省", "Liaoning": "辽宁省", "辽": "辽宁省",
    "吉林省": "吉林省", "吉林": "吉林省", "Jilin": "吉林省", "吉": "吉林省",
    "黑龙江省": "黑龙江省", "黑龙江": "黑龙江省", "Heilongjiang": "黑龙江省", "黑": "黑龙江省",
    "上海市": "上海市", "上海": "上海市", "Shanghai": "上海市", "沪": "上海市",
    "江苏省": "江苏省", "江苏": "江苏省", "Jiangsu": "江苏省", "苏": "江苏省",
    "浙江省": "浙江省", "浙江": "浙江省", "Zhejiang": "浙江省", "浙": "浙江省",
    "安徽省": "安徽省", "安徽": "安徽省", "Anhui": "安徽省", "皖": "安徽省",
    "福建省": "福建省", "福建": "福建省", "Fujian": "福建省", "闽": "福建省",
    "江西省": "江西省", "江西": "江西省", "Jiangxi": "江西省", "赣": "江西省",
    "山东省": "山东省", "山东": "山东省", "Shandong": "山东省", "鲁": "山东省",
    "河南省": "河南省", "河南": "河南省", "Henan": "河南省", "豫": "河南省",
    "湖北省": "湖北省", "湖北": "湖北省", "Hubei": "湖北省", "鄂": "湖北省",
    "湖南省": "湖南省", "湖南": "湖南省", "Hunan": "湖南省", "湘": "湖南省",
    "广东省": "广东省", "广东": "广东省", "Guangdong": "广东省", "粤": "广东省",
    "广西壮族自治区": "广西壮族自治区", "广西": "广西壮族自治区",
    "Guangxi": "广西壮族自治区", "桂": "广西壮族自治区",
    "海南省": "海南省", "海南": "海南省", "Hainan": "海南省", "琼": "海南省",
    "重庆市": "重庆市", "重庆": "重庆市", "Chongqing": "重庆市", "渝": "重庆市",
    "四川省": "四川省", "四川": "四川省", "Sichuan": "四川省", "川": "四川省", "蜀": "四川省",
    "贵州省": "贵州省", "贵州": "贵州省", "Guizhou": "贵州省", "黔": "贵州省", "贵": "贵州省",
    "云南省": "云南省", "云南": "云南省", "Yunnan": "云南省", "滇": "云南省", "云": "云南省",
    "西藏自治区": "西藏自治区", "西藏": "西藏自治区", "Tibet": "西藏自治区",
    "Xizang": "西藏自治区", "藏": "西藏自治区",
    "陕西省": "陕西省", "陕西": "陕西省", "Shaanxi": "陕西省", "陕": "陕西省", "秦": "陕西省",
    "甘肃省": "甘肃省", "甘肃": "甘肃省", "Gansu": "甘肃省", "甘": "甘肃省", "陇": "甘肃省",
    "青海省": "青海省", "青海": "青海省", "Qinghai": "青海省", "青": "青海省",
    "宁夏回族自治区": "宁夏回族自治区", "宁夏": "宁夏回族自治区",
    "Ningxia": "宁夏回族自治区", "宁": "宁夏回族自治区",
    "新疆维吾尔自治区": "新疆维吾尔自治区", "新疆": "新疆维吾尔自治区",
    "Xinjiang": "新疆维吾尔自治区", "新": "新疆维吾尔自治区",
    "台湾省": "台湾省", "台湾": "台湾省", "中国台湾": "台湾省", "Taiwan": "台湾省", "台": "台湾省",
    "香港特别行政区": "香港特别行政区", "香港": "香港特别行政区",
    "中国香港": "香港特别行政区", "Hong Kong": "香港特别行政区", "港": "香港特别行政区",
    "澳门特别行政区": "澳门特别行政区", "澳门": "澳门特别行政区",
    "中国澳门": "澳门特别行政区", "Macao": "澳门特别行政区",
    "Macau": "澳门特别行政区", "澳": "澳门特别行政区",
}

def resolve_province(name):
    """Return canonical DataV province name, or raise ValueError with suggestions."""
    if not name:
        raise ValueError("请输入省份名称")
    key = str(name).strip()
    if key in PROVINCE_ALIASES:
        return PROVINCE_ALIASES[key]
    lower = key.lower()
    for alias, canonical in PROVINCE_ALIASES.items():
        if alias.lower() == lower:
            return canonical
    raise ValueError("未识别的省份：%s。示例：安徽省 / 安徽 / Anhui / 青海" % name)


# Display names for HK / Macao / Taiwan per Chinese sovereignty naming convention
DISPLAY_OVERRIDES = {
    "香港特别行政区": "中国香港",
    "澳门特别行政区": "中国澳门",
    "台湾省": "中国台湾",
}


def display_province(canonical_name):
    """Return compliance-safe display name used in titles, filenames and exports."""
    return DISPLAY_OVERRIDES.get(canonical_name, canonical_name)


def list_provinces():
    """Return canonical province names in DataV order (excluding the nine-dash line)."""
    data = load_provinces()
    return [f["properties"]["name"] for f in data["features"] if f["properties"].get("adcode") != "100000_JD"]


def load_provinces():
    if PROVINCE_FILE.endswith(".xz"):
        with lzma.open(PROVINCE_FILE, "rt", encoding="utf-8") as f:
            return json.load(f)
    with open(PROVINCE_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def get_province_geometry(canonical_name):
    data = load_provinces()
    for feat in data["features"]:
        if feat["properties"].get("name") == canonical_name:
            return feat["geometry"], feat["properties"]
    raise ValueError("省界数据中未找到：%s" % canonical_name)


# ---------------------------------------------------------------------------
# WGS84 -> GCJ-02 (for Tencent Maps GL JS)
# ---------------------------------------------------------------------------
def _out_of_china(lon, lat):
    return not (72.004 <= lon <= 137.8347 and 0.8293 <= lat <= 55.8271)


def _transform_lat(x, y):
    ret = -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * math.sqrt(abs(x))
    ret += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
    ret += (20.0 * math.sin(y * math.pi) + 40.0 * math.sin(y / 3.0 * math.pi)) * 2.0 / 3.0
    ret += (160.0 * math.sin(y / 12.0 * math.pi) + 320.0 * math.sin(y * math.pi / 30.0)) * 2.0 / 3.0
    return ret


def _transform_lon(x, y):
    ret = 300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * math.sqrt(abs(x))
    ret += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
    ret += (20.0 * math.sin(x * math.pi) + 40.0 * math.sin(x / 3.0 * math.pi)) * 2.0 / 3.0
    ret += (150.0 * math.sin(x / 12.0 * math.pi) + 300.0 * math.sin(x / 30.0 * math.pi)) * 2.0 / 3.0
    return ret


def wgs84_to_gcj02(lon, lat):
    if _out_of_china(lon, lat):
        return lon, lat
    a = 6378245.0
    ee = 0.00669342162296594323
    dlat = _transform_lat(lon - 105.0, lat - 35.0)
    dlon = _transform_lon(lon - 105.0, lat - 35.0)
    radlat = lat / 180.0 * math.pi
    magic = math.sin(radlat)
    magic = 1.0 - ee * magic * magic
    sqrtmagic = math.sqrt(magic)
    dlat = (dlat * 180.0) / ((a * (1.0 - ee)) / (magic * sqrtmagic) * math.pi)
    dlon = (dlon * 180.0) / (a / sqrtmagic * math.cos(radlat) * math.pi)
    return lon + dlon, lat + dlat


def gcj02_to_wgs84(lon, lat, iterations=8):
    """Inverse of wgs84_to_gcj02 by fixed-point iteration (accuracy < 1e-8 deg)."""
    if _out_of_china(lon, lat):
        return lon, lat
    wlon, wlat = lon, lat
    for _ in range(iterations):
        glon, glat = wgs84_to_gcj02(wlon, wlat)
        dlon, dlat = glon - lon, glat - lat
        wlon -= dlon
        wlat -= dlat
        if abs(dlon) < 1e-10 and abs(dlat) < 1e-10:
            break
    return wlon, wlat


# ---------------------------------------------------------------------------
# Geometry helpers (planar degrees; adequate at provincial scale)
# ---------------------------------------------------------------------------
def geom_polygons(geometry):
    """Normalize GeoJSON Polygon/MultiPolygon into list of polygon coordinate lists."""
    if geometry["type"] == "Polygon":
        return [geometry["coordinates"]]
    if geometry["type"] == "MultiPolygon":
        return geometry["coordinates"]
    raise ValueError("Unsupported boundary geometry: %s" % geometry["type"])


def exterior_rings(geometry):
    """List of exterior rings (each a list of [lon, lat])."""
    return [poly[0] for poly in geom_polygons(geometry)]


def bbox_of_rings(rings):
    pts = [p for r in rings for p in r]
    if not pts:
        return None
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def point_in_ring(x, y, ring):
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def point_in_province(x, y, rings):
    for ring in rings:
        if point_in_ring(x, y, ring):
            return True
    return False


def dist_segment_point_sq(px, py, ax, ay, bx, by):
    vx, vy = bx - ax, by - ay
    wx, wy = px - ax, py - ay
    L2 = vx * vx + vy * vy
    if L2 <= 1e-18:
        return wx * wx + wy * wy
    t = (wx * vx + wy * vy) / L2
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    dx = px - (ax + t * vx)
    dy = py - (ay + t * vy)
    return dx * dx + dy * dy


def bbox_overlap(b1, b2, pad=0.0):
    if b1 is None or b2 is None:
        return False
    return not (b1[2] + pad < b2[0] or b1[0] - pad > b2[2] or
                b1[3] + pad < b2[1] or b1[1] - pad > b2[3])


def bbox_of_coords(coords):
    """Bounding box of a point, ring, MultiPoint or MultiLineString coordinate array.

    Returns None for empty geometry instead of raising IndexError.
    """
    if not coords:
        return None
    if isinstance(coords[0], (int, float)):
        return coords[0], coords[1], coords[0], coords[1]
    if isinstance(coords[0][0], (int, float)):
        xs = [c[0] for c in coords]
        ys = [c[1] for c in coords]
        return min(xs), min(ys), max(xs), max(ys)
    boxes = [bbox_of_coords(c) for c in coords if c]
    if not boxes:
        return None
    return (min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes))


def sample_polyline(coords, step=0.02):
    """Yield vertices plus intermediate samples no further apart than `step` degrees."""
    for i in range(len(coords) - 1):
        ax, ay = coords[i][0], coords[i][1]
        bx, by = coords[i + 1][0], coords[i + 1][1]
        yield ax, ay
        dist = math.hypot(bx - ax, by - ay)
        n = int(dist / step)
        for k in range(1, n + 1):
            t = k / (n + 1)
            yield ax + (bx - ax) * t, ay + (by - ay) * t
    if coords:
        yield coords[-1][0], coords[-1][1]


def simplify_polyline(coords, tol=0.0015):
    """Drop nearly consecutive vertices to keep HTML compact (~150 m at 30N)."""
    if len(coords) <= 2:
        return coords
    out = [coords[0]]
    for p in coords[1:-1]:
        if math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) >= tol:
            out.append(p)
    out.append(coords[-1])
    return out


# ---------------------------------------------------------------------------
# ESRI Shapefile reader (subset)
# ---------------------------------------------------------------------------
def read_dbf(stream):
    hdr = stream.read(32)
    if len(hdr) < 32:
        return []
    nrec = struct.unpack_from("<I", hdr, 4)[0]
    hlen = struct.unpack_from("<H", hdr, 8)[0]
    rlen = struct.unpack_from("<H", hdr, 10)[0]
    fields = []
    while True:
        fd = stream.read(32)
        if not fd or fd[0] == 0x0D:
            break
        name = fd[:11].split(b"\x00")[0].decode("utf-8", "replace")
        ftype = chr(fd[11])
        width = fd[16]
        fields.append((name, ftype, width))
    stream.seek(hlen)
    rows = []
    for _ in range(nrec):
        rec = stream.read(rlen)
        if len(rec) < rlen or rec[0:1] == b"*":
            continue
        pos = 1
        row = {}
        for name, ftype, width in fields:
            raw = rec[pos:pos + width]
            try:
                val = raw.decode("utf-8").strip()
            except UnicodeDecodeError:
                val = raw.decode("gbk", "replace").strip()
            row[name] = val
            pos += width
        rows.append(row)
    return rows


def read_shp_shapes(stream, expected_count):
    """Return list of geometries aligned with DBF rows."""
    stream.seek(100)
    shapes = []
    for _ in range(expected_count):
        rh = stream.read(8)
        if len(rh) < 8:
            break
        content_len = struct.unpack_from(">i", rh, 4)[0]
        content = stream.read(max(0, content_len) * 2)
        if len(content) < 4 or content_len < 2:
            shapes.append(None)
            continue
        stype = struct.unpack_from("<i", content, 0)[0]
        if stype == 1:  # Point
            if len(content) < 20:
                shapes.append(None)
                continue
            x, y = struct.unpack_from("<2d", content, 4)
            shapes.append({"type": "Point", "coords": [x, y]})
        elif stype == 8:  # MultiPoint
            if len(content) < 40:
                shapes.append(None)
                continue
            n = struct.unpack_from("<i", content, 36)[0]
            if n < 0 or 40 + 16 * n > len(content):
                shapes.append(None)
                continue
            flat = struct.unpack_from("<%dd" % (2 * n), content, 40)
            shapes.append({"type": "MultiPoint",
                           "coords": [[flat[2 * i], flat[2 * i + 1]] for i in range(n)]})
        elif stype == 3:  # Polyline
            if len(content) < 44:
                shapes.append(None)
                continue
            nparts, npoints = struct.unpack_from("<2i", content, 36)
            base = 44 + 4 * nparts
            if nparts < 0 or npoints < 0 or base + 16 * npoints > len(content):
                shapes.append(None)
                continue
            part_offsets = list(struct.unpack_from("<%di" % nparts, content, 44)) + [npoints]
            flat = struct.unpack_from("<%dd" % (2 * npoints), content, base)
            lines = []
            for k in range(nparts):
                s, e = part_offsets[k], part_offsets[k + 1]
                if 0 <= s < e <= npoints:
                    lines.append([[flat[2 * i], flat[2 * i + 1]] for i in range(s, e)])
            shapes.append({"type": "MultiLineString", "coords": lines} if lines else None)
        else:
            shapes.append(None)
    return shapes


def read_layer(zip_path, layer, year):
    """Read a shapefile layer from a year archive; returns list of (attrs, geom).

    DBF and SHP record counts are aligned by index; truncated files never crash.
    """
    prefix = "power_infrastructure_%d/" % year
    with zipfile.ZipFile(zip_path) as z:
        with z.open(prefix + layer + "_%d.dbf" % year) as f:
            rows = read_dbf(f)
        with z.open(prefix + layer + "_%d.shp" % year) as f:
            shapes = read_shp_shapes(f, len(rows))
    return [(attrs, geom) for attrs, geom in zip(rows, shapes) if geom is not None]


def archive_path(year):
    return resolve_data_file("power_infrastructure_%d.zip" % year)


def layer_source(year):
    """Choose the full-precision raw zip when present, else the bundled compact pack.

    This two-tier source keeps the original pipeline intact on machines with the
    source archives while making the skill fully self-contained on clean installs.
    """
    p = archive_path(year)
    if os.path.isfile(p):
        return "zip", p
    cp = compact_path()
    if os.path.isfile(cp):
        return "compact", cp
    raise FileNotFoundError(
        "缺少 %d 年原始数据，且内置紧凑数据包不存在：%s\n"
        "请运行 python scripts/compact_store.py --build 或 "
        "python scripts/import_data.py <数据目录>" % (year, cp))


def iter_layer(source, layer, year):
    """Yield (attrs, geom) from a layer_source() tuple."""
    kind, path = source
    if kind == "zip":
        return iter(read_layer(path, layer, year))
    import compact_store as CS
    return CS.iter_compact_layer(year, layer, path)


def to_float(value, default=None):
    try:
        v = float(value)
        return v if math.isfinite(v) else default
    except (TypeError, ValueError):
        return default


def voltage_kv(value):
    """Normalize a voltage string (V) or numeric into kV integer, or None."""
    v = to_float(value)
    if v is None or v <= 0:
        return None
    # Source is normally in volts (220000 -> 220 kV); also accept kV numbers (<10000).
    kv = v / 1000.0 if v >= 10000 else v
    if kv > 1500:
        return None
    return int(round(kv))


def round_coords(coords, digits=5):
    if not coords:
        return []
    if isinstance(coords[0], (int, float)):
        return [round(coords[0], digits), round(coords[1], digits)]
    return [round_coords(c, digits) for c in coords]
