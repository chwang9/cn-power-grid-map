# Data dictionary

## 1. Conventions

- Field names are reproduced exactly as stored in the workbook/Shapefiles, including capitalization, underscores, Chinese characters, and Shapefile truncation.
- `FID` in the workbook is an exported feature-row/object identifier and may not be a physical DBF column.
- Types describe the intended analytical content. DBF storage may use text for mixed or multi-valued attributes.
- Availability is stated as `2015/2020/2025` unless otherwise noted.

## 2. GridLinks layers

Files: `GridLinks_2015`, `GridLinks_2020`, and `GridLinks_2025`.

| Field | Intended type | Unit | Definition and reuse note |
|---|---|---|---|
| `FID` | Integer | — | Exported feature/object identifier; unique within a layer but not guaranteed stable after regeneration. |
| `Id` | Integer | — | Auxiliary retained field. Observed values are zero; no analytical meaning was established from the supplied code. |
| `YEAR` | Integer | year | Nominal dataset snapshot year. |
| `PLANT_OID` | Integer | — | Object identifier of the source power-plant feature used to generate the link. |
| `SUB_OID` | Integer | — | Object identifier of the matched substation feature. This is not necessarily the same as substation `ORIG_FID`. |
| `CAP_MW` | Numeric | MW | Installed capacity of the source power plant. |
| `SUB_KV` | Numeric | kV | Selected substation voltage used in matching. |
| `DIST_KM` | Numeric | km | Geodesic distance between the plant and matched substation representative points. |
| `VOLT_MIN` | Numeric | kV | Lower bound of the eligible substation-voltage interval assigned from plant capacity. |
| `VOLT_MAX` | Numeric | kV | Upper bound of the eligible substation-voltage interval assigned from plant capacity. |
| `MATCH_MTH` | Text | — | Matching-method code. `NEAREST_KV` indicates nearest eligible-voltage matching without the current script imposing that limit. |

The supplied matching script applies these capacity-to-voltage rules: 100–<600 MW → 220–400 kV; 600–<2,000 MW → 500–750 kV; ≥2,000 MW → 800–1,100 kV. Plants below 100 MW are excluded from matching by that script.

## 3. Power-plant layers

Files: `power_plant_2015`, `power_plant_2020`, and `power_plant_2025`.

| Field | Intended type | Unit | Availability | Definition and reuse note |
|---|---|---|---|---|
| `FID` | Integer | — | All years | Exported feature/object identifier; unique only within the individual layer. |
| `Type` | Categorical text | — | All years | Generation technology: `wind`, `coal`, `solar`, `hydropower`, `oil/gas`, `bioenergy`, or `nuclear`. |
| `Plant___Pr` | Text | — | All years | English plant or project name; field name is truncated by the Shapefile format. |
| `Plant____1` | Text | — | All years | Chinese plant name; truncated/collision-renamed Shapefile field. |
| `Status` | Categorical text | — | All years | Operating status. The inspected tables contain `operating`. |
| `Start_year` | Text/integer-like | year | All years | Reported commissioning or start year. It is an entity attribute, not the nominal snapshot year. |
| `Latitude` | Numeric stored as text | decimal degrees | All years | WGS 84 latitude of the representative point. |
| `Longitude` | Numeric stored as text | decimal degrees | All years | WGS 84 longitude of the representative point. |
| `Local_area` | Text | — | All years | Local administrative or locality name. |
| `Major_area` | Text | — | All years | Broader administrative area. |
| `Subnationa` | Text | — | All years | Province-level/subnational administrative unit; name truncated by Shapefile. |
| `capacity` | Numeric | MW | All years | Installed generation capacity. |
| `Voltage1` | Numeric | V | 2015, 2025 | First associated voltage value. |
| `voltage2` | Numeric | V | 2015, 2025 | Second associated voltage value. |
| `Voltage3` | Numeric | V | 2015, 2025 | Third associated voltage value. |
| `Voltage4` | Numeric | V | 2015, 2025 | Fourth associated voltage value. |


## 4. Transmission-line layers

Files: `power_transmission_2015`, `power_transmission_2020`, and `power_transmission_2025`.

| Field | Intended type | Unit | Definition and reuse note |
|---|---|---|---|
| `FID` | Integer | — | Exported feature/object identifier. |
| `aplength` | Numeric | m | Stored line-length measure produced during source processing. Use this field, rather than `Shape_Leng`, when a physical length is required, after independently checking the calculation method. |
| `voltage` | Numeric/text | V | Nominal line voltage; text storage can preserve composite source values. |
| `Shape_Leng` | Numeric | degrees | Geometry length in the WGS 84 coordinate system. It is not a geodesic distance. |
| `from_id` | Integer | — | Identifier of the origin endpoint; links to substation `ORIG_FID`. |
| `to_id` | Integer | — | Identifier of the destination endpoint; links to substation `ORIG_FID`. |
| `from_x` | Numeric | decimal degrees | Longitude of the origin endpoint. |
| `from_y` | Numeric | decimal degrees | Latitude of the origin endpoint. |
| `to_x` | Numeric | decimal degrees | Longitude of the destination endpoint. |
| `to_y` | Numeric | decimal degrees | Latitude of the destination endpoint. |
| `缺失节` | Integer flag | — | Missing-node flag used by the threshold analysis: `1` indicates a line with one or more unresolved endpoints; `0` otherwise. |
| `none` | Numeric/flag | — | Auxiliary retained field whose semantic role was not established from the supplied scripts; do not use as an analytical variable without creator confirmation. |
| `cir_osm` | Numeric | circuits | Maximum `circuits` value among spatially intersecting OSM source-line features. Zero may indicate unavailable source information. |
| `cab_osm` | Numeric | cables | Maximum `cables` value among spatially intersecting OSM source-line features. |
| `freq_osm` | Numeric/text | Hz | Modal frequency among matching OSM features; ties are deterministically sorted by the supplied script. |
| `wire_osm` | Text | — | Sorted unique OSM `wires` values joined with semicolons and limited to 254 characters. |
| `name_osm` | Text | — | Sorted unique English OSM line names joined with semicolons and limited to 254 characters. |
| `osm_count` | Integer | features | Number of distinct spatially intersecting/matched OSM source-line features. |
| `has_match` | Integer flag | — | `1` if one or more OSM source-line features were matched; `0` otherwise. |
| `FROM_TIME` | Numeric | year | Observation/image time inherited from the `from_id` substation. Missing numeric values use `-9999`. |
| `TO_TIME` | Numeric | year | Observation/image time inherited from the `to_id` substation. Missing numeric values use `-9999`. |
| `LINE_TIME` | Numeric | year | Later valid endpoint time: `max(FROM_TIME, TO_TIME)`. If only one endpoint is valid, its time is used; if neither is valid, `-9999` is written by the script. A stored zero denotes an unknown/unassigned source time. |

## 5. Substation layers

Files: `substation_2015`, `substation_2020`, and `substation_2025`.

| Field | Intended type | Unit | Availability | Definition and reuse note |
|---|---|---|---|---|
| `FID` | Integer | — | All years | Exported feature/object identifier. |
| `adcity` | Text | — | All years | City-level administrative name. |
| `adcountry` | Text | — | All years | Country name or code. |
| `addistrict` | Text | — | All years | District/county-level administrative name. |
| `addr` | Text | — | 2015, 2020 | Source address text. |
| `cables` | Text | cables | All years | Source cable-count attribute; text permits multiple values. |
| `circuits` | Text | circuits | All years | Source circuit-count attribute; text permits multiple values. |
| `frequency` | Text | Hz | All years | Source frequency attribute; may contain multiple values. |
| `full_name` | Text | — | All years | Normalized or expanded substation name. |
| `location` | Text | — | All years | Location descriptor, for example `outdoor`. |
| `operation` | Text | — | 2015, 2020 | Retained source operational attribute. |
| `operator` | Text | — | 2015, 2020 | Reported operator. |
| `substance` | Text | — | 2015, 2020 | Retained source classification attribute. |
| `substation` | Text | — | 2015, 2020 | Source substation-type/classification attribute. |
| `time` | Text/numeric | year or source code | 2015, 2020 | Retained source time attribute; interpretation requires source-method confirmation. |
| `voltage` | Text | V | All years | Raw voltage string, potentially containing semicolon-delimited values. |
| `voltage_pr` | Text | V | All years | Raw/parsed primary-voltage component. |
| `voltage_se` | Text | V | All years | Raw/parsed secondary-voltage component. |
| `wall` | Text | — | All years | Enclosure or wall descriptor. |
| `wall_heigh` | Text/numeric | m, if numeric | All years | Reported wall-height attribute; field name truncated by Shapefile. |
| `ORIG_FID` | Integer | — | All years | Source identifier used as the transmission-network node key. |
| `字段` | Numeric | — | All years | Generic auxiliary source field; its semantic role is not recoverable from the supplied code. Retain for provenance but do not interpret without creator confirmation. |
| `voltage2` | Text | V | All years | Additional raw/source voltage component. |
| `voltage3` | Text | V | All years | Additional raw/source voltage component. |
| `voltage4` | Text | V | All years | Additional raw/source voltage component. |
| `fid_x` | Numeric | decimal degrees | All years | WGS 84 longitude. |
| `fid_y` | Numeric | decimal degrees | All years | WGS 84 latitude. |
| `voltage_1` | Numeric | V | All years | First normalized voltage value. |
| `voltage_2` | Numeric | V | All years | Second normalized voltage value; zero means unavailable. |
| `voltage_3` | Numeric | V | All years | Third normalized voltage value; zero means unavailable. |
| `voltage_4` | Numeric | V | All years | Fourth normalized voltage value; zero means unavailable. |
| `名称` | Text | — | All years | Chinese substation name. |
| `时间` | Numeric/text | year or source code | 2015, 2020 | Auxiliary source time field; interpretation requires creator confirmation. |
| `名称en` | Text | — | All years | English substation name. |
| `time_image` | Numeric | year | All years | First observation/image period or assigned snapshot year. Zero denotes unknown/unassigned. |

Observed `time_image` distributions are: 2015 layer: 4,008 records assigned 2015; 2020 layer: 4,008 assigned 2015 and 3,351 assigned 2020; 2025 layer: 4,008 assigned 2015, 3,351 assigned 2020, 912 assigned 2025, and 52 assigned 0. This pattern supports interpreting the later layers as cumulative inventories, subject to author confirmation.

## 6. Unresolved metadata requiring depositor confirmation

Before publication, the depositor should confirm:

1. The exact source and derivation of each feature family, including any third-party dataset versions and access dates.
2. Whether plant records represent facilities, projects, generating units, or a mixture.
3. The intended meanings of `Id`, `none`, `字段`, `time`, and `时间`.
4. The physical-length calculation used for `aplength`.
5. The temporal inclusion rule for the nominal 2015 and 2025 plant layers.
6. Whether the reduced root-level substation files or the full-attribute `substation1` files are the archival master.
