# Data Quality Report - Project 13 (generated 2026-12-03)

Profiling of the raw data **before any cleaning**. Every number comes from the code (`src/profiling.py`).

## 1. Raw file integrity

Every raw file is re-hashed and compared with `data/raw/MANIFEST.csv`.

| file | rows | retrieved_at_utc | sha256_start | hash_ok |
|---|---|---|---|---|
| data\raw\cities15000_20261202.zip | 34256 | 2026-12-02T23:57:49Z | 5603948370fa | True |

## 2. How the GeoNames file was read

- Delimiter: tab. Header row: **none**, so the 19 column names come from the GeoNames readme.
- Encoding: UTF-8 valid = **True**, BOM = False, broken characters = **0**.
- Quote characters appear inside names, so quoting is switched off (`QUOTE_NONE`).
- Text is read as strings and country code `NA` is not turned into missing.
- There are no description lines above the data in this file, so nothing is skipped.

## 3. Volume

- Rows in the raw file: **34256**
- Rows in Arab League countries (used by the project): **1620** in **22** countries

Cities per country (top 10):

| country | cities |
|---|---|
| DZ | 295 |
| EG | 242 |
| MA | 180 |
| TN | 130 |
| IQ | 106 |
| SA | 98 |
| SY | 90 |
| SD | 76 |
| AE | 63 |
| LY | 59 |

## 4. Missing values

Empty text counts as missing. Population `0` is **not** counted here: it is reported in section 6.

| column | missing_% |
|---|---|
| admin4_code | 100.0 |
| cc2 | 99.81 |
| elevation | 98.46 |
| admin3_code | 73.4 |
| admin2_code | 54.81 |
| alternatenames | 5.19 |
| admin1_code | 0.06 |
| asciiname | 0.0 |
| name | 0.0 |
| geonameid | 0.0 |
| latitude | 0.0 |
| feature_code | 0.0 |
| country_code | 0.0 |
| longitude | 0.0 |
| feature_class | 0.0 |
| population | 0.0 |
| dem | 0.0 |
| timezone | 0.0 |
| modification_date | 0.0 |

![Missing before cleaning](figures/fig01_missing_before_cleaning.png)

## 5. Duplicates

| check | rows |
|---|---|
| fully identical rows | 0 |
| repeated geonameid | 0 |
| same asciiname + country | 2 |
| same coordinates (3 decimals), different id | 0 |

Rows that share the same name and country. Review them: two different cities with the same name, or one city twice?

| geonameid | name | country_code | admin1_code | population | latitude | longitude |
|---|---|---|---|---|---|---|
| 415561 | Badr | EG | 11 | 32940 | 30.136 | 31.715 |
| 421600 | Badr | EG | 03 | 28091 | 30.575 | 30.71111 |
| 110059 | Al ‘Aqīq | SA | 02 | 19269 | 20.65 | 41.41667 |
| 110060 | Al ‘Aqīq | SA | 02 | 19269 | 20.27358 | 41.66434 |

## 6. Ranges and suspicious values

| check | value |
|---|---|
| population = 0 (unknown) | 0 |
| population missing (NaN) | 0 |
| population min (>0) | 15030 |
| population median (>0) | 45026 |
| population max | 9606916 |
| elevation missing | 1595 |
| elevation min / max (m) | 0.0 / 2800.0 |
| dem min / max (m) | -9999 / 2626 |
| dem = -9999 (no-data code) | 2 |
| latitude outside -90..90 | 0 |
| longitude outside -180..180 | 0 |
| outside Arab-world box (flag only) | 0 |

![Population before cleaning](figures/fig02_population_before_cleaning.png)

## 7. Open-Meteo raw files

_No weather files downloaded yet._

## 8. Findings handed to the cleaning lead

- 1595 cities have no elevation: use `dem` as a fallback (after fixing its -9999 values, see next point) or leave it missing, and document it.
- 2 cities have dem = -9999. This is a 'no data' code, not a real height: convert it to missing before any use.
- 4 rows share the same name and country (listed in section 5): compare their coordinates and population to decide if they are duplicates.
