#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Self-test for cn-power-grid-map.

Default mode runs fast synthetic unit tests (no real data needed).
Use --full to additionally run a real province extraction smoke test.
"""

import csv
import io
import json
import os
import re
import struct
import sys
import tempfile
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import grid_common as G
import build_grid_map as B
import shp_writer as SW
import compact_store as CS
import export_csv as EC
import import_data as ID

PASS = []
FAIL = []


def check(name, cond, detail=""):
    if cond:
        PASS.append(name)
        print("  [PASS] " + name)
    else:
        FAIL.append((name, detail))
        print("  [FAIL] " + name + (" :: " + detail if detail else ""))


def make_dbf(fields, rows):
    """Build a minimal DBF in memory: fields = [(name, width), ...]."""
    nrec = len(rows)
    hlen = 32 + 32 * len(fields) + 1
    rlen = 1 + sum(w for _, w in fields)
    hdr = bytearray(32)
    struct.pack_into("<I", hdr, 4, nrec)
    struct.pack_into("<HH", hdr, 8, hlen, rlen)
    buf = bytearray(hdr)
    for name, width in fields:
        fd = bytearray(32)
        fd[:len(name)] = name.encode("ascii")
        fd[11] = ord("C")
        fd[16] = width
        buf += fd
    buf.append(0x0D)
    for row in rows:
        rec = bytearray(b" ")
        for (_, width), val in zip(fields, row):
            rec += str(val).encode("utf-8")[:width].ljust(width, b" ")
        buf += rec
    return bytes(buf)


def make_shp(shapes):
    """Build a minimal .shp in memory for Point/Polyline shapes."""
    records = bytearray()
    for idx, sh in enumerate(shapes, 1):
        if sh["type"] == "Point":
            content = struct.pack("<i2d", 1, sh["c"][0], sh["c"][1])
        else:
            pts = sh["c"]
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            content = struct.pack("<i4d2i", 3, min(xs), min(ys), max(xs), max(ys), 1, len(pts))
            content += struct.pack("<i", 0)
            for p in pts:
                content += struct.pack("<2d", p[0], p[1])
        records += struct.pack(">ii", idx, len(content) // 2) + content
    hdr = bytearray(100)
    struct.pack_into(">i", hdr, 0, 9994)
    struct.pack_into(">i", hdr, 24, (100 + len(records)) // 2)
    struct.pack_into("<i", hdr, 32, 1)
    return bytes(hdr) + bytes(records)


def test_shp_reader():
    dbf = make_dbf([("NAME", 12), ("VOLT", 8)], [("变电站甲", "220000"), ("变电站乙", "500000")])
    shp = make_shp([{"type": "Point", "c": [117.2, 31.8]},
                    {"type": "Polyline", "c": [[117.2 + i * 0.01, 31.8] for i in range(64)]}])
    rows = G.read_dbf(io.BytesIO(dbf))
    shapes = G.read_shp_shapes(io.BytesIO(shp), len(rows))
    check("DBF 中文与字段解析", rows[0]["NAME"] == "变电站甲" and rows[1]["VOLT"] == "500000")
    check("SHP Point 读取", shapes[0]["type"] == "Point" and abs(shapes[0]["coords"][0] - 117.2) < 1e-6)
    check("SHP 64 点折线批量解包（防 %d2d 歧义）",
          shapes[1]["type"] == "MultiLineString" and len(shapes[1]["coords"][0]) == 64 and
          abs(shapes[1]["coords"][0][63][0] - (117.2 + 63 * 0.01)) < 1e-6)
    # Truncated / malformed records must not crash the reader
    bad = bytearray(make_shp([{"type": "Point", "c": [117.2, 31.8]}]))
    bad += struct.pack(">ii", 2, 9999) + b"\x01\x00\x00\x00"
    bad_shapes = G.read_shp_shapes(io.BytesIO(bytes(bad)), 2)
    check("畸形 SHP 记录不崩溃", len(bad_shapes) == 2 and bad_shapes[1] is None)
    check("空几何 bbox 返回 None", G.bbox_of_coords([]) is None and
          G.bbox_of_rings([]) is None and not G.bbox_overlap(None, (0, 0, 1, 1)))
    check("空 DBF 头与空坐标不崩溃", G.read_dbf(io.BytesIO(b"short")) == [] and G.round_coords([]) == [])


def test_shp_writer():
    """Round-trip Point / multi-part PolyLine Shapefiles and ZIP packaging."""
    pt_fields = SW.LAYER_SPECS["substation"]["fields"]
    pt_features = [
        (("Point", [117.2, 31.8]),
         {"year": 2025, "layer": "substation", "name": "合肥变电站甲", "voltage_kv": 500,
          "adcity": "合肥市", "addistrict": "瑶海区", "time_image": "2025"}),
        (("Point", [117.3, 31.9]),
         {"year": 2025, "layer": "substation", "name": "电站乙", "voltage_kv": 220,
          "adcity": "合肥市", "addistrict": "包河区", "time_image": ""}),
    ]
    shp, shx, dbf = SW.write_shapefile_pair(pt_features, SW.SHAPE_POINT, pt_fields)
    check("SHP 写出头合法(9994/1000/长度)",
          struct.unpack_from(">i", shp, 0)[0] == 9994 and
          struct.unpack_from("<i", shp, 32)[0] == 1000 and
          struct.unpack_from(">i", shp, 24)[0] == len(shp) // 2)
    check("SHX 写出头合法与首记录偏移 50",
          struct.unpack_from(">i", shx, 0)[0] == 9994 and
          struct.unpack_from(">ii", shx, 100) == (50, 10))
    rows = G.read_dbf(io.BytesIO(dbf))
    shapes = G.read_shp_shapes(io.BytesIO(shp), len(rows))
    check("SHP/DBF 写出读回点数与中文属性一致",
          len(shapes) == 2 and len(rows) == 2 and
          rows[0]["name"] == "合肥变电站甲" and rows[0]["adcity"] == "合肥市" and
          abs(shapes[0]["coords"][0] - 117.2) < 1e-8)
    check("SHP 写出数值字段右对齐解析", rows[0]["voltage_kv"].strip() == "500")

    ln_fields = SW.LAYER_SPECS["power_transmission"]["fields"]
    ln_features = [
        (("PolyLine", [[[117.2, 31.8], [117.3, 31.9], [117.4, 32.0]],
                       [[117.5, 32.1], [117.6, 32.2]]]),
         {"year": 2025, "first_year": 2015, "line_key": "A:B", "voltage_kv": 500,
          "length_km": 123.45, "circuits": "2", "cables": "", "line_time": "2025",
          "name_osm": "跨省特高压通道"}),
        (("PolyLine", []), {"year": 2025, "name_osm": "空几何应被剔除"}),
    ]
    lshp, lshx, ldbf = SW.write_shapefile_pair(ln_features, SW.SHAPE_POLYLINE, ln_fields)
    lrows = G.read_dbf(io.BytesIO(ldbf))
    lshapes = G.read_shp_shapes(io.BytesIO(lshp), len(lrows))
    check("多部件 PolyLine 写出并剔除空几何",
          len(lrows) == 1 and len(lshapes) == 1 and
          len(lshapes[0]["coords"]) == 2 and len(lshapes[0]["coords"][0]) == 3 and
          abs(lshapes[0]["coords"][1][1][0] - 117.6) < 1e-8)
    check("PolyLine 属性含首现年份与长度",
          lrows[0]["first_year"].strip() == "2015" and
          lrows[0]["length_km"].strip() == "123.45")

    with tempfile.TemporaryDirectory() as td:
        zpath = os.path.join(td, "grid.zip")
        SW.zip_shapefiles({k: pt_features if v["shape_type"] == SW.SHAPE_POINT else ln_features
                           for k, v in SW.LAYER_SPECS.items()}, zpath, province="安徽省")
        with zipfile.ZipFile(zpath) as z:
            names = set(z.namelist())
            check("SHP ZIP 结构完整且 CRC 校验通过",
                  z.testzip() is None and
                  all(n + ext in names for n in SW.LAYER_SPECS
                      for ext in (".shp", ".shx", ".dbf", ".prj", ".cpg")) and
                  "README.txt" in names)
            check("SHP ZIP 使用 WGS84 投影与 UTF-8 编码",
                  b"GCS_WGS_1984" in z.read("power_transmission.prj") and
                  z.read("substation.cpg") == b"UTF-8")


def test_provinces():
    check("中文全称解析", G.resolve_province("安徽省") == "安徽省")
    check("中文简称解析", G.resolve_province("安徽") == "安徽省")
    check("英文名解析", G.resolve_province("Anhui") == "安徽省")
    check("陕西/山西不混淆", G.resolve_province("Shaanxi") == "陕西省" and G.resolve_province("Shanxi") == "山西省")
    check("中国台湾规范称呼", G.resolve_province("中国台湾") == "台湾省")
    check("港澳台展示名合规",
          G.display_province("台湾省") == "中国台湾" and
          G.display_province("香港特别行政区") == "中国香港" and
          G.display_province("澳门特别行政区") == "中国澳门" and
          G.display_province("安徽省") == "安徽省")
    check("非法省份报错", raises_value_error(lambda: G.resolve_province("火星省")))
    check("省级列表数量=34", len(G.list_provinces()) == 34)


def raises_value_error(fn):
    try:
        fn()
        return False
    except ValueError:
        return True


def test_crs_and_geometry():
    lon, lat = 116.4074, 39.9042
    glon, glat = G.wgs84_to_gcj02(lon, lat)
    check("WGS84->GCJ02 北京偏移方向", glon > lon and glat > lat, "%s,%s" % (glon, glat))
    check("WGS84->GCJ02 偏移量级(约 0.005°)", 0.001 < abs(glon - lon) < 0.01)
    square = [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]]
    idx = B.BoundaryIndex(square)
    check("点在多边形内", idx.contains(0.5, 0.5))
    check("点在多边形外", not idx.contains(1.5, 0.5))
    check("缓冲命中", idx.near_or_inside(1.05, 0.5, 0.1))
    check("缓冲外不命中", not idx.near_or_inside(1.5, 0.5, 0.1))
    # y-bucket ray casting must agree with brute-force scan on a concave polygon
    concave = [[[0, 0], [4, 0], [4, 4], [2.5, 4], [2.5, 1.5], [1.5, 1.5], [1.5, 4], [0, 4], [0, 0]]]
    cidx = B.BoundaryIndex(concave)
    probes = [(0.5, 0.5), (2.0, 0.5), (3.5, 0.5), (2.0, 3.0), (0.5, 3.0), (3.5, 3.0), (2.0, 1.49), (2.0, 1.51)]
    check("凹多边形 y 桶射线法与暴力法一致",
          all(cidx.contains(x, y) == G.point_in_province(x, y, concave) for x, y in probes))


def test_voltage():
    check("电压 220000V -> 220kV", G.voltage_kv("220000") == 220)
    check("电压 1000kV -> 1000", G.voltage_kv("1000") == 1000)
    check("电压 800000V -> 800kV", G.voltage_kv("800000") == 800)
    check("空电压 -> None", G.voltage_kv("") is None)


def test_template():
    with open(B.TEMPLATE, "r", encoding="utf-8") as f:
        tpl = f.read()
    check("腾讯地图代理占位符保留", "__WB_HTTP_PORT__" in tpl and "__WB_TMAP_SECRET__" in tpl)
    check("SDK URL 不含 key", "map.qq.com/api/gljs?v=1.exp" in tpl and "?key=" not in tpl)
    check("三期年份切换存在", all('data-year="%d"' % y in tpl for y in G.YEARS))
    check("下载功能存在（HTML/GeoJSON/SHP/CSV，当前视图与三期全量）",
          all('data-dl="%s"' % a in tpl for a in
              ("html", "geojson", "shp", "geojson-all", "shp-all", "csv")))
    check("前端纯 JS Shapefile 与 ZIP 生成器（deflate-raw + store 降级）",
          all(k in tpl for k in ("buildShpShx", "buildDbf", "zipFiles", "zipStore", "crc32",
                                 "CompressionStream", "deflate-raw", "WGS84_PRJ",
                                 "SHP_SPECS", "downloadShapefile")))
    bsrc = open(B.__file__, encoding="utf-8").read()
    check("后端 GeoJSON / SHP 共用单一特征转换源",
          "layers = SW.features_from_bundle(bundle)" in bsrc)
    check("后端缓存与 sidecar 使用 C 加速 JSON 写出",
          bsrc.count("f.write(json.dumps(") == 2)
    check("缓存键含数据源标记（导入原始 zip 后自动刷新）",
          "source_kind" in bsrc and "_v4.json" in bsrc)
    check("指北针与图形比例尺存在", "compass" in tpl and "scalebar" in tpl and "updateScale" in tpl)
    check("无境外底图依赖", "openstreetmap" not in tpl.lower() and "leaflet" not in tpl.lower())
    check("按首次出现年份着色逻辑", "FIRST_YEAR" in tpl and "firstYearOf" in tpl)
    check("线路白边与变电站三档电网符号",
          "borderColor: '#ffffff'" in tpl and all(k in tpl for k in ("sub_500", "sub_220", "sub_low")) and
          "substationSvg" in tpl and "plantSvg" in tpl and "PLANT_TYPES" in tpl)
    check("图例复用地图图标", "lg-icon" in tpl and "SUB_ICONS" in tpl and "PLANT_ICONS" in tpl)
    check("下载 HTML 恢复代理占位符", "safeDownloadHtml" in tpl and "___WB_" not in tpl and
          "'__WB_' + 'HTTP_PORT__'" in tpl and "'__WB_' + 'TMAP_SECRET__'" in tpl)
    check("默认卫星影像底图 + 三档切换",
          "baseMap: { type: 'satellite', features: ['base'] }" in tpl and "setBaseMode" in tpl and
          all('data-base="%s"' % m in tpl for m in ("satellite", "clean", "vector")))
    check("卫星模式白色省界与九段线保留、比例尺随平移更新",
          "prov_sat" in tpl and "jd_sat" in tpl and "map.on('center_changed', updateScale)" in tpl)
    check("省界轮廓与九段线参照图层",
          "DATA.context" in tpl and "DATA.nine_dash" in tpl and "layers.context" in tpl)
    check("PolylineStyle 宽度均为整数",
          not re.search(r"PolylineStyle\(\{[^}]*width:\s*\d+\.\d+", tpl))
    check("图形比例尺按真实距离绘制", "inRange" in tpl and "bestPx" in tpl)
    check("CSV 字段转义", "function csvField" in tpl)
    check("当前视图统计口径", "线路总长 · 当前视图" in tpl and "visibleKm" in tpl)
    check("统计面板可折叠", "panel-head" in tpl and "collapsed" in tpl)
    check("下载含首次年份属性", "first_year:firstYearOf(f)" in tpl)
    check("路径 GCJ 转换缓存复用", "const pathCache = new Map()" in tpl and
          "pathCache.get(coords)" in tpl and "pathCache.set(coords, res)" in tpl)
    check("年份排序权重动态生成（无硬编码年份）",
          "const YEAR_RANK = {}" in tpl and "DATA.years.forEach" in tpl and
          "YEAR_RANK[a.styleId.slice(1)]" in tpl)
    check("底图切换仅更新辅助几何、不全量重绘",
          "baseGeomsFor = {" in tpl and "Grid features, legend and statistics do not depend on the basemap" in tpl)


def test_full_anhui():
    print("  [FULL] 安徽省真实数据提取…")
    bundle, canonical = B.get_province_bundle("安徽", 0.12, use_cache=False)
    check("真实省份规范名", canonical == "安徽省")
    src_kind = G.layer_source(G.YEARS[0])[0]
    check("缓存键含数据源标记（zip/compact 互不覆盖）",
          bundle.get("source") == src_kind and
          any("_%s_" % src_kind in n for n in os.listdir(B.CACHE_DIR)),
          str(bundle.get("source")))
    lines = [bundle["stats"][str(y)]["lines"] for y in G.YEARS]
    check("三期线路非空且递增", all(v > 0 for v in lines) and lines[0] < lines[1] < lines[2], str(lines))
    check("三期边界/几何有效", len(bundle["boundary"]) > 0 and len(bundle["bounds"]) == 4)
    for y in G.YEARS:
        d = bundle["data"][str(y)]
        check("%d 线路长度字段有效" % y, all(isinstance(f["km"], (int, float)) for f in d["transmission"]))
        check("%d 线路含端点键 k" % y, all("k" in f for f in d["transmission"]))
    keys = {y: {f["k"] for f in bundle["data"][str(y)]["transmission"] if f["k"]} for y in G.YEARS}
    check("三期线路键严格累积(2015⊆2020⊆2025)",
          keys[2015] <= keys[2020] <= keys[2025],
          "%d/%d/%d" % tuple(len(keys[y]) for y in G.YEARS))
    with tempfile.TemporaryDirectory() as td:
        geo, csvf, shpf = B.export_sidecars(bundle, os.path.join(td, "sample.html"))
        fc = json.load(open(geo, encoding="utf-8"))
        layers = {f["properties"]["layer"] for f in fc["features"]}
        check("Sidecar GeoJSON 含四类要素",
              layers == {"power_transmission", "substation", "power_plant", "GridLinks"}, str(layers))
        check("Sidecar CSV 含首现年份与端点键",
              "first_year,line_key" in open(csvf, encoding="utf-8-sig").readline())
        with zipfile.ZipFile(shpf) as z:
            check("Sidecar Shapefile ZIP 含四类要素且 CRC 通过",
                  z.testzip() is None and
                  all(n + ".shp" in z.namelist() for n in SW.LAYER_SPECS))
            srows = G.read_dbf(io.BytesIO(z.read("substation.dbf")))
            sshapes = G.read_shp_shapes(io.BytesIO(z.read("substation.shp")), len(srows))
            check("Sidecar 变电站 SHP 与 DBF 记录数一致",
                  len(srows) == len(sshapes) == sum(bundle["stats"][str(y)]["sub"] for y in G.YEARS) and
                  sshapes[0] is not None)
            check("GeoJSON 与 SHP 四类图层记录数逐层一致",
                  all(len([f for f in fc["features"] if f["properties"]["layer"] == n]) ==
                      len(G.read_dbf(io.BytesIO(z.read(n + ".dbf")))) for n in SW.LAYER_SPECS))
            gj_years = [f["properties"]["year"] for f in fc["features"]
                        if f["properties"]["layer"] == "power_transmission"]
            dbf_years = [int(r["year"]) for r in G.read_dbf(io.BytesIO(z.read("power_transmission.dbf")))]
            check("GeoJSON 与 SHP 线路年份序列逐条一致", gj_years == dbf_years)


def test_package_layout():
    """Skill package stays <=3 MB; big archives and caches live outside it."""
    total = sum(os.path.getsize(os.path.join(dp, f))
                for dp, _dn, fn in os.walk(G.SKILL_DIR) for f in fn)
    check("技能包总体积 <= 3MB", total <= 3 * 1048576, "%.3f MB" % (total / 1048576.0))
    check("技能目录内无 cache 目录", not os.path.isdir(os.path.join(G.SKILL_DIR, "cache")))
    check("缓存目录外置到用户级目录",
          os.path.commonpath([B.CACHE_DIR, G.SKILL_DIR]) != G.SKILL_DIR, B.CACHE_DIR)
    check("导入脚本覆盖三期数据包", all(n in ID.NEEDED for n in
          ("power_infrastructure_2015.zip", "power_infrastructure_2020.zip",
           "power_infrastructure_2025.zip")))
    skill_md = open(os.path.join(G.SKILL_DIR, "SKILL.md"), encoding="utf-8").read()
    fm = re.match(r"^---\n(.*?)\n---\n", skill_md, re.S)
    check("SKILL.md 存在 YAML frontmatter", fm is not None)
    if fm:
        fields = dict(line.split(":", 1) for line in fm.group(1).splitlines() if ":" in line)
        zh = fields.get("description", "").strip().strip('"')
        zh2 = fields.get("description_zh", "").strip().strip('"')
        en = fields.get("description_en", "").strip().strip('"')
        check("中文描述 <= 500 字", 0 < len(zh) <= 500 and 0 < len(zh2) <= 500,
              "description=%d, description_zh=%d" % (len(zh), len(zh2)))
        check("英文描述 <= 1000 字符", 0 < len(en) <= 1000, str(len(en)))
        meta = json.load(open(os.path.join(G.SKILL_DIR, "_user_meta.json"), encoding="utf-8"))
        check("元数据描述与 SKILL.md 一致", meta["description"] == zh)
        check("合规条款厘清 SDK URL 与代理占位符",
              "SDK 脚本地址" in skill_md and "原样保留" in skill_md and
              "不含 `key` 参数" in skill_md and "basemap.ini" in skill_md)
        readme = open(os.path.join(G.SKILL_DIR, "README.md"), encoding="utf-8").read()
        check("SKILL.md 与 README.md 简明易懂（各 <= 8KB）",
              len(skill_md.encode("utf-8")) <= 8192 and len(readme.encode("utf-8")) <= 8192,
              "SKILL=%dB README=%dB" % (len(skill_md.encode("utf-8")), len(readme.encode("utf-8"))))
    check("内置紧凑数据包存在且 <= 2.6MB",
          os.path.isfile(CS.compact_path()) and
          os.path.getsize(CS.compact_path()) <= 2.6 * 1048576,
          "%.3f MB" % (os.path.getsize(CS.compact_path()) / 1048576.0))
    check("省界压缩包存在", os.path.isfile(os.path.join(G.DATA_DIR, "china_provinces.json.xz")))
    check("本机自助导入探测函数可用", callable(ID.find_local_archives))
    old = os.environ.get("GRID_DATA_DIR")
    try:
        os.environ["GRID_DATA_DIR"] = "D:/mock_grid_data"
        check("GRID_DATA_DIR 可覆盖外部数据目录",
              G.external_data_dir() == os.path.abspath("D:/mock_grid_data") and
              G.archive_path(2015) == os.path.join(G.external_data_dir(), "power_infrastructure_2015.zip"))
    finally:
        if old is None:
            os.environ.pop("GRID_DATA_DIR", None)
        else:
            os.environ["GRID_DATA_DIR"] = old


def test_context_rings():
    rings, nine = B.context_rings("安徽省")
    check("周边省界轮廓非空且已简化", len(rings) > 100 and all(len(r) >= 3 for r in rings), str(len(rings)))
    check("九段线线段完整", len(nine) == 10, str(len(nine)))
    # Target province is drawn separately at higher emphasis
    target = G.get_province_geometry("安徽省")[0]
    anchor = G.exterior_rings(target)[0][0]
    check("周边轮廓不含目标省份主环",
          not any(r[0] == [round(anchor[0], 3), round(anchor[1], 3)] for r in rings))


def test_compact_and_csv():
    """Bundled compact pack decoding, inverse CRS and arbitrary CSV export."""
    data = CS.load_pack()
    check("紧凑包含三期四类图层",
          len(data) == len(G.YEARS) * len(G.LAYERS) and
          all(len(v) > 0 for v in data.values()), str(len(data)))
    sample = data[(2025, "power_transmission")][0][1]["coords"]
    check("紧凑包折线几何坐标有效",
          bool(sample) and all(70 <= p[0] <= 140 and 15 <= p[1] <= 55
                               for part in sample for p in part))
    for lon, lat in ((117.283, 31.861), (118.797, 32.060)):
        wl, wt = G.gcj02_to_wgs84(lon, lat)
        gl, gt = G.wgs84_to_gcj02(wl, wt)
        check("GCJ-02 -> WGS84 反算往返 %.3f" % lon,
              abs(gl - lon) < 1e-7 and abs(gt - lat) < 1e-7)
    with tempfile.TemporaryDirectory() as td:
        src = os.path.join(td, "清单.csv")
        with open(src, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["名称", "经度", "纬度"])
            w.writerow(["合肥站", 117.283, 31.861])
            w.writerow(["南京站", 118.797, 32.060])
            w.writerow(["invalid", "", ""])
        geo, shp, csvf, count, skipped = EC.export_csv_file(src, out_dir=td, crs="gcj02")
        fc = json.load(open(geo, encoding="utf-8"))
        check("任意 CSV 导出三格式且跳过无效行",
              count == 2 and skipped == 1 and len(fc["features"]) == 2 and
              os.path.isfile(shp) and os.path.isfile(csvf))
        check("任意 CSV 中文属性与 WGS84 反算正确",
              fc["features"][0]["properties"]["名称"] == "合肥站" and
              abs(fc["features"][0]["geometry"]["coordinates"][0] -
                  G.gcj02_to_wgs84(117.283, 31.861)[0]) < 1e-6)
        with zipfile.ZipFile(shp) as z:
            check("任意 CSV Shapefile ZIP CRC 与记录数",
                  z.testzip() is None and
                  len(G.read_dbf(io.BytesIO(z.read("csv_export.dbf")))) == 2 and
                  b"GCS_WGS_1984" in z.read("csv_export.prj"))


def test_clean_env_build():
    """Full-data smoke test with empty external data dir and empty cache."""
    with tempfile.TemporaryDirectory() as td:
        empty, cache, out = (os.path.join(td, x) for x in ("empty", "cache", "out"))
        os.makedirs(empty)
        old_data, old_cache = G.USER_DATA_DIR, B.CACHE_DIR
        old_env = os.environ.get("GRID_DATA_DIR")
        try:
            os.environ["GRID_DATA_DIR"] = empty
            G.USER_DATA_DIR = empty
            B.CACHE_DIR = cache
            check("空外部目录时自动回退内置紧凑包",
                  G.layer_source(2025)[0] == "compact")
            bundle, canonical = B.get_province_bundle("内蒙", 0.12, False)
            check("紧凑包缓存键带 compact 标记",
                  bundle.get("source") == "compact" and
                  any("_compact_" in n for n in os.listdir(cache)))
            st = bundle["stats"]["2025"]
            check("无外部数据仍能生成内蒙古三期完整数据",
                  canonical == "内蒙古自治区" and st["lines"] > 0 and st["sub"] > 0 and
                  len(bundle["data"]["2015"]["transmission"]) > 0,
                  str(st))
            out_html = os.path.join(out, "nmg_map.html")
            os.makedirs(out, exist_ok=True)
            with open(out_html, "w", encoding="utf-8") as f:
                f.write("ok")
            geo, csvf, shpf = B.export_sidecars(bundle, out_html)
            check("无外部数据时配套 GeoJSON/SHP/CSV 均落盘",
                  all(os.path.getsize(p) > 0 for p in (geo, csvf, shpf)))
        finally:
            G.USER_DATA_DIR = old_data
            B.CACHE_DIR = old_cache
            if old_env is None:
                os.environ.pop("GRID_DATA_DIR", None)
            else:
                os.environ["GRID_DATA_DIR"] = old_env


def main():
    full = "--full" in sys.argv
    print("cn-power-grid-map selftest" + (" (--full)" if full else ""))
    test_shp_reader()
    test_shp_writer()
    test_provinces()
    test_crs_and_geometry()
    test_voltage()
    test_template()
    test_package_layout()
    test_context_rings()
    test_compact_and_csv()
    if full:
        test_full_anhui()
        test_clean_env_build()
    print("\n结果：%d 通过，%d 失败" % (len(PASS), len(FAIL)))
    if FAIL:
        for n, d in FAIL:
            print("  - %s: %s" % (n, d))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
