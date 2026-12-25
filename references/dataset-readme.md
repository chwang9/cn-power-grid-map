# Three-period geospatial dataset of power infrastructure in China (2015–2025)

## 1. Dataset overview

This data package contains nominal 2015, 2020, and 2025 snapshots of four related power-infrastructure feature classes in China: power plants, substations, transmission lines, and plant–substation links. The data are supplied as ESRI Shapefiles, with a companion Excel 97–2003 workbook (`table_power_infrastructure.xls`) that exposes the attribute tables for inspection. Python scripts supporting network construction, temporal attribution, plant–substation matching, sensitivity analysis, and OSM-derived transmission-line attribute aggregation are documented in `CODE_GUIDE.md`.

The package is intended to support the Data Record, Technical Validation, and Code Availability sections of a *Scientific Data* Data Descriptor. The nominal year in a filename identifies the dataset release/snapshot label; it should not automatically be interpreted as the construction or commissioning year of every feature.

## 2. Recommended Figshare package structure

```text
power_infrastructure_china_2015_2025/
├── data/
│   ├── grid_links/
│   │   ├── GridLinks_2015.zip
│   │   ├── GridLinks_2020.zip
│   │   └── GridLinks_2025.zip
│   ├── power_plants/
│   │   ├── power_plant_2015.zip
│   │   ├── power_plant_2020.zip
│   │   └── power_plant_2025.zip
│   ├── transmission_lines/
│   │   ├── power_transmission_2015.zip
│   │   ├── power_transmission_2020.zip
│   │   └── power_transmission_2025.zip
│   ├── substations/
│   │   ├── substation_2015.zip
│   │   ├── substation_2020.zip
│   │   └── substation_2025.zip
│   └── tables/
│       └── table_power_infrastructure.xls
├── code/
│   ├── 5km阈值可行性分析.py
│   ├── analyze_power_network_three_periods.py
│   ├── assign_transmission_line_time.py
│   ├── match power plants to substations.py
│   └── 回路频率参数.py
└── documentation/
    ├── README.md
    ├── DATA_DICTIONARY.md
    ├── METADATA.md
    ├── CODE_GUIDE.md
    └── FIGSHARE_UPLOAD_CHECKLIST.md
```

Each Shapefile archive must contain the complete component set (`.shp`, `.shx`, `.dbf`, `.prj`, and `.cpg`; include `.sbn`, `.sbx`, and `.shp.xml` when supplied). These files must retain the same basename and must not be separated.

## 3. Data records

| Feature class | Nominal year | Records | Geometry | Principal role |
|---|---:|---:|---|---|
| GridLinks | 2015 | 4,428 | Line | Derived connection from an eligible power plant to a matched substation |
| GridLinks | 2020 | 3,209 | Line | Derived connection from an eligible power plant to a matched substation |
| GridLinks | 2025 | 5,293 | Line | Derived connection from an eligible power plant to a matched substation |
| Power plants | 2015 | 4008 | Point | Facility/unit locations and attributes |
| Power plants | 2020 | 7,072 | Point | Facility/unit locations and attributes |
| Power plants | 2025 | 9,444 | Point | Facility/unit locations and attributes |
| Transmission lines | 2015 | 4,348 | Line | Power-network edges |
| Transmission lines | 2020 | 10,791 | Line | Power-network edges |
| Transmission lines | 2025 | 12,829 | Line | Power-network edges |
| Substations | 2015 | 4,008 | Point | Power-network nodes |
| Substations | 2020 | 7,359 | Point | Power-network nodes |
| Substations | 2025 | 8,323 | Point | Power-network nodes |

Record counts were obtained directly from the 12 worksheets in `table_power_infrastructure.xls`.

## 4. Coordinate reference system, encoding, and units

- Coordinate reference system: WGS 84 geographic coordinates (`GCS_WGS_1984`; EPSG:4326).
- Horizontal coordinates: decimal degrees; longitude is *x* and latitude is *y*.
- Text encoding: UTF-8, as specified by the supplied `.cpg` files.
- Capacity: megawatts (MW), unless a field description states otherwise.
- Voltage: volts (V) in source and normalized voltage fields; kilovolts (kV) in `SUB_KV`, `VOLT_MIN`, and `VOLT_MAX`.
- Distance: kilometres in `DIST_KM`; metres in `aplength`.
- `Shape_Leng` is a GIS geometry measure in coordinate-system units and is not a physical line distance.

## 5. Relational structure

The feature classes are linked through dataset-specific identifiers:

| Relationship | Link fields | Interpretation |
|---|---|---|
| Plant to derived link | Plant feature object ID ↔ `GridLinks.PLANT_OID` | Identifies the source plant used to construct a link |
| Substation to derived link | Substation feature object ID ↔ `GridLinks.SUB_OID` | Identifies the matched substation |
| Substation to transmission endpoint | `substation.ORIG_FID` ↔ `power_transmission.from_id` / `to_id` | Defines network nodes at both line endpoints |

`FID`, `PLANT_OID`, and `SUB_OID` can be software- or export-order-dependent ArcGIS object identifiers and should not be treated as globally persistent identifiers across independently regenerated files. `ORIG_FID` is the node key used by the supplied network-analysis code and is stable within the released substation/transmission datasets.

## 6. Missing and sentinel values

- Empty strings or blank DBF cells represent missing text attributes.
- `-9999` represents an unavailable numeric endpoint/line time in the temporal-attribution workflow.
- `0` in `voltage_2`–`voltage_4` means that no additional normalized voltage value is available.
- `time_image = 0` represents an unknown or unassigned observation period.
- A zero or blank in a source-derived electrical field may mean unavailable information rather than a measured zero; users should consult the field-level notes in `DATA_DICTIONARY.md`.

## 7. Known limitations and quality-control notes

1. The power-plant worksheets labelled 2015 and 2025 both contain 9,444 rows and identical technology totals. The 2015 table also includes `Start_year` values later than 2015 (up to 2029). The nominal snapshot label and `Start_year` therefore represent different concepts; authors should verify the intended temporal inclusion rule before publication.
2. Plant rows may represent facilities, projects, or generating units. Repeated names or coordinates must not be removed without a documented entity-resolution rule.
3. Matching rules differ across generated GridLinks products. The 2015 and 2020 tables contain `MATCH_MTH = NEAR_KV_50`, consistent with a voltage-compatible nearest match within 50 km. The supplied current matching script writes `MATCH_MTH = NEAREST_KV` and has no explicit distance cutoff; this is consistent with the 2025 table, which includes larger distances.
4. Extensive installations such as wind farms, solar parks, and hydropower facilities can have multiple defensible representative points. Spatial offsets do not necessarily indicate an incorrect facility identity.
5. Chinese and English field names are retained as supplied. Shapefile field names are limited to ten characters, so several names are truncated or collision-renamed.
6. The root-level `substation_*.shp` sets and those in the `substation/` subfolder are byte-identical duplicates. The `substation1/` sets share the same geometries but contain larger, fuller attribute tables. Upload one clearly designated canonical version; if the full-attribute variant is required, rename and document it explicitly rather than uploading ambiguous duplicates.
7. Source-derived OSM attributes and any other third-party data remain subject to their upstream attribution and licensing requirements.

## 8. Suggested manuscript statements

### Data Records

> The dataset is deposited in Figshare as ESRI Shapefiles representing power plants, substations, transmission lines, and derived plant–substation links for nominal 2015, 2020, and 2025 snapshots. All spatial layers use WGS 84 geographic coordinates (EPSG:4326). The complete attribute schema, units, missing-value conventions, identifier relationships, and record counts are provided in the accompanying data dictionary.

### Data Availability

> The power-infrastructure data and supporting metadata are available from Figshare at [DOI to be inserted after reservation/publication]. The repository record contains the spatial layers, tabular export, data dictionary, code documentation, and reuse notes.

### Code Availability

> The Python scripts used for plant–substation matching, transmission-line attribute aggregation, temporal attribution, threshold sensitivity analysis, and three-period network analysis are included in the Figshare record at [DOI to be inserted]. ArcGIS-dependent scripts require ArcGIS Pro with ArcPy; the network-analysis script requires Python with `pyshp`, `networkx`, and `openpyxl`. Input and output paths are user-configurable and must be adapted to the local installation.

## 9. Files in this documentation package

- `DATA_DICTIONARY.md`: field-by-field definitions, units, availability, and missing-value rules.
- `METADATA.md`: ready-to-complete Figshare metadata and citation templates.
- `CODE_GUIDE.md`: script purposes, dependencies, inputs, outputs, methods, and reproducibility cautions.
- `FIGSHARE_UPLOAD_CHECKLIST.md`: pre-deposit validation and packaging checklist.

## 10. Contact and citation

Dataset creators, corresponding author, institutional affiliations, ORCID identifiers, contact email, repository DOI, version, and publication citation must be supplied by the depositor in `METADATA.md`. No author or provenance information has been inferred from filenames.
