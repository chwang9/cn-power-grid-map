# 中国省级输电网络三期地图（cn-power-grid-map v2.0.0）

## 这个技能做什么

输入一个中国省份，自动生成 **2015 / 2020 / 2025 三期输电网络地图**（单文件 HTML），并附带可直接导入 QGIS / ArcGIS 的 **GeoJSON、Shapefile ZIP** 与 **CSV**。地图包含输电线路、变电站、发电厂、厂站连接线四类要素，可看十年演变、按电压分级、点选查属性、在页面内下载数据。

数据已内置在技能包中，**无需联网、无需导入数据、无需安装第三方 Python 库**；整个技能包约 2.6 MB。

**适用提问**：「画一下江苏省 2015、2020、2025 的输电网络」「广东省变电站和电厂分布图」「把这份坐标 CSV 转成 GeoJSON 和 SHP」。

## 三步上手

```bash
# 1. 生成地图（默认输出到当前目录）
python scripts/build_grid_map.py 安徽省

# 2. 也可以指定输出目录，或用简称 / 英文名
python scripts/build_grid_map.py 江苏 --out ./output/
python scripts/build_grid_map.py --list        # 查看支持的 34 个省级行政区

# 3. 打开生成的 HTML 即可交互查看
```

| 参数 | 说明 | 默认 |
|---|---|---|
| `province` | 省份全称 / 简称 / 英文名，如 `安徽省`、`安徽`、`Anhui`、`内蒙` | 必填 |
| `--out` | 输出 HTML 路径或目录 | 当前工作目录 |
| `--buffer` | 周边过境线路纳入的缓冲角距（度，约 10 km/0.12°） | `0.12` |
| `--no-cache` | 忽略缓存重新提取 | 关闭 |
| `--no-sidecar` | 只生成 HTML，不附带数据文件 | 关闭 |
| `--list` | 列出全部省级行政区 | — |

首次解析某省约 1–5 秒，结果写入用户级缓存，之后同一省份约 0.5 秒。

## 输出文件

| 文件 | 用途 |
|---|---|
| `{省份}_输电网络_2015_2020_2025.html` | 交互地图，数据已内嵌，单文件可直接分享 |
| `..._输电网络_三期.geojson` | WGS84（EPSG:4326），三期四类要素，含 `first_year` / `line_key` |
| `..._输电网络_三期_shp.zip` | WGS84 Shapefile 包，四类图层 × 三期，UTF-8 属性 |
| `..._输电线路_三期.csv` | UTF-8 BOM，Excel 直接打开 |

Shapefile ZIP 内每个图层含 `.shp / .shx / .dbf / .prj / .cpg`，字段如下：

| 图层 | 几何 | 主要字段 |
|---|---|---|
| `power_transmission` | 多部件折线 | `year`, `first_year`, `line_key`, `voltage_kv`, `length_km`, `circuits`, `cables`, `line_time`, `name_osm` |
| `substation` | 点 | `year`, `name`, `voltage_kv`, `adcity`, `addistrict`, `time_image` |
| `power_plant` | 点 | `year`, `name`, `type`, `capacity_mw`, `start_year`, `subnational` |
| `GridLinks` | 多部件折线 | `year`, `cap_mw`, `sub_kv`, `dist_km`, `match_mth` |

所有导出数据均为 **WGS84（EPSG:4326）**；地图显示时自动做 WGS84→GCJ-02 纠偏以对齐腾讯底图。

## 地图操作

- **切换年份**：顶部「2015 / 2020 / 2025 / 三期演变」。演变视图按线路首次出现年份着色（蓝=2015 既有、橙=2020 新增、红=2025 新增）；单年视图按电压等级分级着色与线宽。
- **切换底图**：默认卫星影像，可切「素色行政区划」（仅省界与九段线，无路网文字干扰）与「矢量参照」。
- **图层开关**：输电线路、变电站、发电厂、厂站连接线各自独立开关；图例与统计随当前视图实时更新。
- **符号约定**：变电站为方框 + 变压器绕组（≥500 kV 枢纽站、220–330 kV 主干站、<220 kV 一般站）；发电厂为圆形发电机徽章，按能源类型分色；厂站连接线为灰色虚线。
- **下载**：右上角「下载 ▾」提供「当前视图」与「三期全量」两档的 HTML、GeoJSON、Shapefile ZIP 与 CSV。

## 常见问题

**Q：数据从哪来？一定要从网盘下载吗？**
A：不用。技能包内置约 2.34 MB 的紧凑数据包，覆盖三期四类要素，统计口径与完整原始数据一致，开箱即用。原始数据来自网盘「53-输电网络中国」（约 40 MB 的三期 Shapefile zip）；若需要完整高精度几何，可把三份 zip 放到任意目录后运行：

```bash
python scripts/import_data.py                      # 自动探测本机 Downloads / 当前目录
python scripts/import_data.py D:/31569094.zip      # 从网盘整包导入
python scripts/import_data.py D:/data_power        # 从已解压目录导入
```

导入后会自动优先使用原始 zip，并自动刷新对应缓存。

**Q：缓存可以删吗？**
A：可以。缓存在 `~/.workbuddy/cache/cn-power-grid-map`，不占技能包体积，删除后下次运行自动重建。可用 `GRID_DATA_DIR` / `GRID_CACHE_DIR` 指定别的数据/缓存位置。

**Q：我有一份自己的坐标 CSV，怎么转 GeoJSON / SHP？**
A：直接调用导出入口，自动识别 UTF-8/GBK 与常见经纬度列名，支持 `--lon` / `--lat` 指定列、`--crs gcj02` 反算为 WGS84，也支持可选的 WKT `LINESTRING` 列：

```bash
python scripts/export_csv.py 清单.csv --out ./output/ --crs wgs84
python scripts/export_csv.py 清单.csv --lon 经度 --lat 纬度 --crs gcj02 --name 清单
```

输出同名 `.geojson`、`_shp.zip`、`_wgs84.csv`。

**Q：2015 / 2020 / 2025 是线路的建设年份吗？**
A：不是。它们是数据集的名义快照标签；`first_year` 表示线路端点键在三次快照中首次出现的年份，用来表达「既有 / 新增」，不等同于工程投产年。线路长度取 `aplength`（米→公里），电压由伏换算为 kV。

## 合规

底图仅使用腾讯地图 GL JS + WorkBuddy 本地代理免 Key 模式。SDK 脚本地址 `map.qq.com/api/gljs?v=1.exp` 不含 `key` 参数；代理地址中的 `__WB_HTTP_PORT__` / `__WB_TMAP_SECRET__` 是**必须原样保留的占位符**（不是真实密钥），下载 HTML 时会自动恢复占位符，不得内嵌或导出真实端口/密钥。禁止替换为 Google / OSM / Mapbox / 境外 Bing 等非合规底图。省界与九段线取自阿里云 GeoAtlas，港澳台统一表述为「中国香港 / 中国澳门 / 中国台湾」。

## 自测与更多资料

```bash
python scripts/selftest.py            # 快速单元测试
python scripts/selftest.py --full     # 追加真实数据冒烟与干净环境测试
```

- `references/`：原始数据集的字段字典、元数据与数据加工脚本说明
- `CHANGELOG.md`：各版本变更记录
