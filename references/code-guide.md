# Code guide and reproducibility notes

## 1. Code inventory

| Script | Runtime | Main purpose | Data mutation |
|---|---|---|---|
| `5km阈值可行性分析.py` | ArcGIS Pro / ArcPy | Tests endpoint-matching thresholds of 1, 3, 5, and 10 km for transmission lines flagged with missing nodes | Writes new analysis outputs; source layers are read through temporary selections |
| `analyze_power_network_three_periods.py` | Standard Python | Builds 2015/2020/2025 network graphs and calculates structural metrics | Writes CSV/XLSX outputs; does not intentionally alter source Shapefiles |
| `assign_transmission_line_time.py` | ArcGIS Pro / ArcPy | Transfers substation observation times to transmission endpoints and derives line time | **Updates the target transmission Shapefile in place** |
| `match power plants to substations.py` | ArcGIS Pro / ArcPy | Connects eligible plants to nearest voltage-compatible substations | Creates/recreates derived link Shapefiles and unmatched-record CSV files |
| `回路频率参数.py` | ArcGIS Pro / ArcPy | Spatially aggregates circuits, cables, frequency, wire, and name attributes from OSM/source lines to target transmission lines | **Updates the target transmission Shapefile in place**; executes immediately when loaded |

All five files were parsed successfully as Python source during documentation review. Their hard-coded Windows paths must be changed before reuse.

## 2. Software requirements

### ArcGIS-dependent scripts

Required for four scripts:

- ArcGIS Pro 3.x with a licensed ArcPy environment (the source comments refer to ArcGIS Pro 3.3).
- Python standard-library modules used by the scripts, including `csv`, `math`, `os`, `re`, and `collections`.
- Write permission for the configured output folders/geodatabases.

Run these scripts from the ArcGIS Pro Python Command Prompt or through a compatible ArcGIS Pro project/toolbox environment.

### Standalone network analysis

`analyze_power_network_three_periods.py` requires:

- Python 3.x
- `pyshp`
- `networkx`
- `openpyxl`

Example environment preparation:

```bash
python -m venv .venv
.venv\Scripts\activate
python -m pip install pyshp networkx openpyxl
python analyze_power_network_three_periods.py
```

Record the actual Python and package versions used for the archived results in a `requirements.txt` or environment file before deposit.

## 3. Script descriptions

### 3.1 `match power plants to substations.py`

**Purpose.** Generates plant–substation connection lines for 2015, 2020, and 2025.

**Inputs.** `power_plant_{year}.shp` and `substation_{year}.shp`, interpreted in WGS 84 coordinates.

**Method.** Capacity text is normalized to MW and voltage text to V/kV. Plants are assigned eligible substation-voltage ranges as follows:

- 100–<600 MW: 220–400 kV
- 600–<2,000 MW: 500–750 kV
- ≥2,000 MW: 800–1,100 kV
- <100 MW: excluded from matching

For each eligible plant, the current script selects the geodesically nearest voltage-compatible substation. It does not impose an explicit maximum distance. Output fields include `YEAR`, `PLANT_OID`, `SUB_OID`, `CAP_MW`, `SUB_KV`, `DIST_KM`, `VOLT_MIN`, `VOLT_MAX`, and `MATCH_MTH`.

**Outputs.** `plant_substation_output/plant_sub_{year}.shp` and `unmatched_{year}.csv`.

**Reproducibility note.** The workbook’s 2015/2020 products use `NEAR_KV_50`, whereas the current script writes `NEAREST_KV`. Preserve the exact script version used for each deposited layer, or make the distance threshold an explicit parameter and regenerate all years consistently.

### 3.2 `回路频率参数.py`

**Purpose.** Enriches a target transmission-line layer from spatially intersecting source/OSM power-line features.

**Inputs.** A target transmission Shapefile and a source line layer currently named `电压等级.shp` in the hard-coded configuration.

**Method.** Uses an ArcGIS one-to-many spatial join with `INTERSECT`. For each target line, the script writes the maximum circuits and cables, modal frequency, unique sorted semicolon-delimited wire and English-name values, distinct source-feature count, and a match flag.

**Outputs/side effects.** Adds or updates `cir_osm`, `cab_osm`, `freq_osm`, `wire_osm`, `name_osm`, `osm_count`, and `has_match` in the target Shapefile **in place**.

**Safety note.** This script has no `if __name__ == "__main__":` guard; importing it triggers processing. Work on a copied target dataset and add an explicit main guard before packaging it as a reusable module.

### 3.3 `assign_transmission_line_time.py`

**Purpose.** Assigns observation times from substation endpoints to transmission lines.

**Inputs.** A target transmission-line Shapefile containing `from_id` and `to_id`, and a substation layer containing `ORIG_FID` and `time_image`.

**Method.** Builds a lookup from `ORIG_FID` to `time_image`, maps both line endpoints, and calculates `LINE_TIME` as the later valid endpoint time. With one valid endpoint, that endpoint’s time is used. With no valid numeric endpoint, the script writes `-9999`; duplicate substation identifiers with conflicting times retain the larger value.

**Outputs/side effects.** Creates or updates `FROM_TIME`, `TO_TIME`, and `LINE_TIME` in the target line Shapefile **in place**.

### 3.4 `5km阈值可行性分析.py`

**Purpose.** Evaluates alternative distances for matching unresolved transmission endpoints to substations.

**Inputs.** The configured transmission and substation layers; transmission features are selected where `缺失节 = 1`.

**Method.** Generates line endpoints and geodesic near tables at 1, 3, 5, and 10 km. For each threshold it reports matched endpoints, synthetic nodes, dangling edges, largest-component share, and possible false matches (endpoints with at least two candidate stations within the threshold).

**Outputs.** `analysis_output/sensitivity_analysis.csv`, a corresponding table in `sensitivity.gdb`, and intermediate geodatabase products.

**Interpretation.** The filename emphasizes 5 km, but the script performs a four-threshold sensitivity analysis. The selected operational threshold should be justified from the resulting trade-off rather than inferred from the filename.

### 3.5 `analyze_power_network_three_periods.py`

**Purpose.** Calculates comparable network metrics for the three nominal periods.

**Inputs.** Transmission and substation Shapefiles for 2015, 2020, and 2025. The current 2025 transmission input is hard-coded as `power_transmission_延长.shp`; reconcile this name with the deposited `power_transmission_2025.shp`.

**Method.** Uses `substation.ORIG_FID` as nodes, including isolated substations, and `from_id`/`to_id` as undirected edges. Parallel lines are collapsed into a simple edge with a count stored as weight; self-loops are excluded. Average shortest path and diameter are calculated on the largest connected component. Communities use NetworkX greedy modularity with edge weights, while isolated nodes are counted as individual communities.

**Outputs.** `network_analysis_output/network_metrics_2015_2025.csv`, `network_metrics_2015_2025.xlsx`, and `unmatched_lines_{year}.csv`.

**Reported columns.** `year`, `line_count`, `valid_line_count`, `node_count`, `edge_count`, `network_density`, `component_count`, `largest_component_nodes`, `average_shortest_path`, `network_diameter`, `community_count`, `isolated_nodes`, `unmatched_lines`, and `self_loop_lines`.

## 4. Recommended execution order

Where all products are regenerated from the earliest inputs, use this logical order:

1. Preserve immutable copies of all input Shapefiles.
2. Run `回路频率参数.py` on a working copy if OSM-derived line attributes are required.
3. Run `assign_transmission_line_time.py` on that working copy to add endpoint and line times.
4. Run `5km阈值可行性分析.py` to justify any endpoint-repair threshold.
5. Apply the chosen, documented endpoint-repair method if it is part of the production workflow; that production repair script is not present in the inspected folder.
6. Run `match power plants to substations.py` to create GridLinks.
7. Run `analyze_power_network_three_periods.py` on the finalized period layers.

The threshold-analysis script evaluates candidate repairs but does not itself constitute a fully documented production repair pipeline.

## 5. Changes recommended before archival release

1. Replace hard-coded absolute paths with command-line arguments or a single configuration file.
2. Add a main guard to every script and especially to `回路频率参数.py`.
3. Add a `--dry-run` option and explicit overwrite confirmation to scripts that modify data in place.
4. Write derived outputs to new folders rather than mutating canonical source layers.
5. Pin Python/package versions and state the ArcGIS Pro version and license requirements.
6. Log input filenames, file checksums, parameters, start/end times, counts, and software versions.
7. Use ASCII script aliases in addition to Chinese filenames if cross-platform reuse is expected.
8. Archive the exact script revision used for each published output, including the 50-km versus unlimited GridLinks matching rule.

## 6. Minimal reproducibility record

For every published derived layer or table, record:

```text
output_file:
script_file:
script_version_or_checksum:
input_files_and_checksums:
parameters:
software_and_versions:
run_date:
operator:
record_count:
quality_control_result:
```

This record can be stored as YAML, JSON, or Markdown and uploaded alongside the outputs.
