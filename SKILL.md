---
name: cn-power-grid-map
version: "2.0.0"
display_name: "中国省级输电网络三期地图"
display_name_en: "China Provincial Power Grid Map (2015 / 2020 / 2025)"
description: "输入中国省份（如安徽省、安徽、Anhui），生成 2015/2020/2025 三期输电网络单文件交互式 HTML 卫星地图，含输电线路、变电站、发电厂与厂站连接线，支持演变着色、电压分级、统计与属性查询、指北针与图形比例尺；可下载 HTML、WGS84 GeoJSON、Shapefile ZIP 与 CSV。内置紧凑数据，开箱即用、无需联网或导入数据；可选导入完整原始 zip。另支持任意坐标 CSV 转为 WGS84 GeoJSON / SHP / CSV。纯 Python 标准库，腾讯地图合规代理底图。"
description_zh: "输入中国省份（如安徽省、安徽、Anhui），生成 2015/2020/2025 三期输电网络单文件交互式 HTML 卫星地图，含输电线路、变电站、发电厂与厂站连接线，支持演变着色、电压分级、统计与属性查询、指北针与图形比例尺；可下载 HTML、WGS84 GeoJSON、Shapefile ZIP 与 CSV。内置紧凑数据，开箱即用、无需联网或导入数据；可选导入完整原始 zip。另支持任意坐标 CSV 转为 WGS84 GeoJSON / SHP / CSV。纯 Python 标准库，腾讯地图合规代理底图。"
description_en: "Generate a single-file interactive HTML satellite map of China's provincial power network for 2015, 2020 and 2025 from a province name (e.g. Anhui, Qinghai): transmission lines, substations, power plants and plant-station links, with evolution coloring, voltage grading, statistics and attribute queries, compass and graphic scale. Download HTML, WGS84 GeoJSON, WGS84 Shapefile ZIP and CSV. A bundled compact data pack works offline out of the box; full-precision source zips can be imported optionally. Also converts arbitrary coordinate CSV files to WGS84 GeoJSON / Shapefile / CSV. Pure Python standard library, Tencent Maps compliant proxy basemap."
agent_created: true
argument-hint: "安徽省  [--out 输出.html] [--buffer 0.12] [--no-cache] [--no-sidecar] [--list]"
---

# 中国省级输电网络三期地图

输入一个省份，生成 2015 / 2020 / 2025 三期输电网络的**单文件 HTML 卫星地图**，同时输出 GeoJSON、Shapefile ZIP 与 CSV。内置数据，开箱即用，不需要联网或安装第三方库。

## 怎么用

```bash
python scripts/build_grid_map.py 安徽省                # 生成地图与配套数据
python scripts/build_grid_map.py 江苏 --out ./output/   # 指定输出目录
python scripts/build_grid_map.py --list                # 查看全部 34 个省级行政区
```

生成后用 `present_files` 打开 HTML 预览。

| 参数 | 说明 | 默认 |
|---|---|---|
| `province` | 省份全称 / 简称 / 英文名，如 `安徽省`、`安徽`、`Anhui`、`内蒙` | 必填 |
| `--out` | 输出 HTML 路径或目录 | 当前工作目录 |
| `--buffer` | 相邻过境线路纳入的缓冲角距（度，约 10 km/0.12°） | `0.12` |
| `--no-cache` | 忽略缓存重新提取 | 关闭 |
| `--no-sidecar` | 只生成 HTML，不附带 GeoJSON / CSV / SHP ZIP | 关闭 |
| `--list` | 列出全部省级行政区 | — |

## 输出什么

默认在输出目录生成四个同名文件：

| 文件 | 内容 |
|---|---|
| `{省份}_输电网络_2015_2020_2025.html` | 单文件交互地图，数据内嵌 |
| `..._输电网络_三期.geojson` | EPSG:4326，三期四类要素合并 |
| `..._输电网络_三期_shp.zip` | EPSG:4326 Shapefile 包，四类图层 × 三期，UTF-8，可直接用于 QGIS / ArcGIS |
| `..._输电线路_三期.csv` | UTF-8 BOM，Excel 可直接打开 |

## 地图里有什么

- **底图**：默认卫星影像（无城市文字干扰），可一键切换「素色行政区划」「矢量参照」；保留九段线与省界
- **三期演变**：按线路首次出现年份着色——2015 既有蓝 / 2020 新增橙 / 2025 新增红
- **单年视图**：按电压等级分级着色与线宽（≥800 至 ≤110 kV），白色细描边
- **电网符号**：变电站方框 + 变压器绕组（按电压三档），发电厂圆形徽章 + 闪电（按能源类型分色），厂站连接线为灰色虚线；四类图层独立开关
- **辅助读数**：点击要素查看属性；极简标题、罗盘式指北针、随缩放和平移更新的真实距离图形比例尺
- **下载**：页面右上角可下载「当前视图」或「三期全量」的 HTML、GeoJSON、Shapefile ZIP 与 CSV

## 数据从哪来

- **开箱即用**：`data/grid_compact.bin`（2.34 MB）内置三期四类要素的压缩版，与完整原始数据口径一致；无外部数据、无缓存、无网络均可直接出图。
- **可选高精度**：若本机有网盘「53-输电网络中国」的三期 `power_infrastructure_2015/2020/2025.zip`，运行 `python scripts/import_data.py` 自动探测导入，或 `python scripts/import_data.py <目录或整包.zip>` 指定位置；导入后自动优先使用原始高精度几何并刷新缓存。
- **缓存**：位于 `~/.workbuddy/cache/cn-power-grid-map`，可随时清空，下次运行自动重建；可用 `GRID_DATA_DIR` / `GRID_CACHE_DIR` 覆盖路径。

## 自带坐标清单

```bash
python scripts/export_csv.py 清单.csv --out ./output/ --crs wgs84
```

自动识别 UTF-8/GBK 与经纬度列名，支持 `--lon` / `--lat` 显式指定、`--crs gcj02` 反算为 WGS84，输出同名 GeoJSON、Shapefile ZIP 与 CSV。

## 合规要点

- 底图仅用腾讯地图 GL JS + WorkBuddy 本地代理模式。SDK 脚本地址 `map.qq.com/api/gljs?v=1.exp` 不含 `key` 参数；`__WB_HTTP_PORT__` 与 `__WB_TMAP_SECRET__` 是**必须原样保留的代理占位符**（不是真实密钥），不得删除或改写，下载 HTML 时会自动恢复占位符。技能不含 `basemap.ini`。
- 禁止替换为 Google / OSM / Mapbox / 境外 Bing 等底图；省界与九段线取自阿里云 GeoAtlas，港澳台统一表述为「中国香港 / 中国澳门 / 中国台湾」。

## 自测与延伸阅读

```bash
python scripts/selftest.py            # 快速自测
python scripts/selftest.py --full     # 含真实数据冒烟测试
```

面向使用者的完整说明见 `README.md`；字段字典与原始数据加工说明见 `references/`；版本记录见 `CHANGELOG.md`。
