# Data Quality Report - Project 13 (generated 2026-12-07)

Profiling of the raw data **before any cleaning**. Every number comes from the code (`src/profiling.py`).

## 1. Raw file integrity

Every raw file is re-hashed and compared with `data/raw/MANIFEST.csv`.

| file | rows | retrieved_at_utc | sha256_start | hash_ok |
|---|---|---|---|---|
| data/raw/cities15000_20261202.zip | 34256 | 2026-12-02T23:57:49Z | 5603948370fa | True |
| data/raw/weather/openmeteo_360630_2024.json | 366 | 2026-12-04T23:00:18Z | 8039e3da1087 | True |
| data/raw/weather/openmeteo_98182_2024.json | 366 | 2026-12-04T23:00:19Z | 979cbb7193f7 | True |
| data/raw/weather/openmeteo_361058_2024.json | 366 | 2026-12-04T23:00:21Z | b05ddc169928 | True |
| data/raw/weather/openmeteo_105343_2024.json | 366 | 2026-12-04T23:00:22Z | 2bebc788b147 | True |
| data/raw/weather/openmeteo_360995_2024.json | 366 | 2026-12-04T23:00:24Z | a82326ba1121 | True |
| data/raw/weather/openmeteo_108410_2024.json | 366 | 2026-12-04T23:00:25Z | 91fcbb65d87a | True |
| data/raw/weather/openmeteo_292223_2024.json | 366 | 2026-12-04T23:00:27Z | 922f039d5ba5 | True |
| data/raw/weather/openmeteo_2553604_2024.json | 366 | 2026-12-04T23:00:28Z | 5a1538e3321e | True |
| data/raw/weather/openmeteo_53654_2024.json | 366 | 2026-12-04T23:00:30Z | 98eff89a9e7e | True |
| data/raw/weather/openmeteo_2507480_2024.json | 366 | 2026-12-04T23:00:32Z | f205e8d709ea | True |
| data/raw/weather/openmeteo_170063_2024.json | 366 | 2026-12-04T23:00:33Z | c47a8b074a96 | True |
| data/raw/weather/openmeteo_99071_2024.json | 366 | 2026-12-04T23:00:35Z | cfb3b603de10 | True |
| data/raw/weather/openmeteo_379252_2024.json | 366 | 2026-12-04T23:00:36Z | 315ded31bdf1 | True |
| data/raw/weather/openmeteo_71137_2024.json | 366 | 2026-12-04T23:00:38Z | 8c26a0204e42 | True |
| data/raw/weather/openmeteo_276781_2024.json | 366 | 2026-12-04T23:00:40Z | e2e61d6e6998 | True |
| data/raw/weather/openmeteo_365137_2024.json | 366 | 2026-12-04T23:00:41Z | 9797d99233eb | True |
| data/raw/weather/openmeteo_292968_2024.json | 366 | 2026-12-04T23:00:43Z | 4c3f9bb5ae1d | True |
| data/raw/weather/openmeteo_292672_2024.json | 366 | 2026-12-04T23:00:44Z | 5f523cc659f6 | True |
| data/raw/weather/openmeteo_99072_2024.json | 366 | 2026-12-04T23:00:46Z | b33f5c23af9d | True |
| data/raw/weather/openmeteo_2538475_2024.json | 366 | 2026-12-04T23:00:47Z | ba51459c60ae | True |
| data/raw/weather/openmeteo_95446_2024.json | 366 | 2026-12-04T23:00:49Z | a6b60173419a | True |
| data/raw/weather/openmeteo_104515_2024.json | 366 | 2026-12-04T23:00:50Z | a741647d7e43 | True |
| data/raw/weather/openmeteo_170654_2024.json | 366 | 2026-12-04T23:00:52Z | 1d1c358db0a6 | True |
| data/raw/weather/openmeteo_99532_2024.json | 366 | 2026-12-04T23:00:53Z | 6a4771acb91c | True |
| data/raw/weather/openmeteo_2210247_2024.json | 366 | 2026-12-04T23:00:55Z | 4f146cdacf5d | True |
| data/raw/weather/openmeteo_109223_2024.json | 366 | 2026-12-04T23:00:56Z | 16327fe39883 | True |
| data/raw/weather/openmeteo_250441_2024.json | 366 | 2026-12-04T23:00:58Z | a9e714d9cb5c | True |
| data/raw/weather/openmeteo_110336_2024.json | 366 | 2026-12-04T23:01:00Z | 1abf5281d552 | True |
| data/raw/weather/openmeteo_268743_2024.json | 366 | 2026-12-04T23:01:01Z | efc2aa39bab3 | True |
| data/raw/weather/openmeteo_349076_2024.json | 366 | 2026-12-04T23:01:03Z | c52244275768 | True |
| data/raw/weather/openmeteo_94824_2024.json | 366 | 2026-12-04T23:01:04Z | 30434aa95cf7 | True |
| data/raw/weather/openmeteo_7802746_2024.json | 366 | 2026-12-04T23:01:06Z | da28c3d9b4a8 | True |
| data/raw/weather/openmeteo_2548885_2024.json | 366 | 2026-12-04T23:01:07Z | ea30f72e9246 | True |
| data/raw/weather/openmeteo_2377450_2024.json | 366 | 2026-12-04T23:01:09Z | 3141c8a5ffc7 | True |
| data/raw/weather/openmeteo_415189_2024.json | 366 | 2026-12-04T23:01:10Z | ca83591164be | True |
| data/raw/weather/openmeteo_2530335_2024.json | 366 | 2026-12-04T23:01:12Z | df68d3017235 | True |
| data/raw/weather/openmeteo_94787_2024.json | 366 | 2026-12-04T23:01:13Z | 9405721f5752 | True |
| data/raw/weather/openmeteo_379251_2024.json | 366 | 2026-12-04T23:01:15Z | d63aa17cf776 | True |
| data/raw/weather/openmeteo_2542997_2024.json | 366 | 2026-12-04T23:01:17Z | 88bd6b573961 | True |
| data/raw/weather/openmeteo_2537763_2024.json | 366 | 2026-12-04T23:01:18Z | 9b5860f76058 | True |
| data/raw/wikipedia_arab_cities_2026-12-06.html | 46 | 2026-12-06T23:01:50Z | 9a4624b3eba5 | True |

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

- Files: **40**; files with wrong number of days: **0**
- Total missing values: **0**
- Days with min temperature above max: **0**
- Duplicate dates: **0**

## 8. Wikipedia table (scraped)

- File: `data/interim/wikipedia_cities.csv` - **46** rows, **18** columns
- Countries in the table: **20**; Arab League countries with no city: **DJ, KM**; codes outside the Arab League list: **none**
- Same country + city name twice: **0**
- Columns that are empty for every row: **pop_keywords, pop_footnotes, pop_scope, pop_year**

Population parse status:

| pop_parse_status | rows |
|---|---|
| ok | 46 |

Population and rank checks:

| check | value |
|---|---|
| population not a number | 0 |
| population <= 0 | 0 |
| population min | 1021000 |
| population median | 1945000 |
| population max | 23200000 |
| duplicate wiki_rank | 0 |
| population never increases down the table | True |

Row reconciliation: manifest says **46** rows; 46 parsed + 0 rejected; adds up = **True**.

Founding text (`founding_raw`): **25** plain years, **21** in other formats, **0** empty. Examples of other formats: '7th century'; '~8,000–10,000 BCE'; '~500 BCE (possibly earlier)'; '2nd century CE'; '10th Century'; '10th century'

Rows where the matching key differs from the normalized name:

| city_wiki | city_wiki_norm | city_wiki_key |
|---|---|---|
| Al Ain | al ain | ain |

**Preview, not the real merge:** exact match on country + lowercase ASCII name with GeoNames finds **38** of 46 cities. The others need fuzzy matching within the same country:

| wiki_rank | country_code | city_wiki |
|---|---|---|
| 16 | SA | Mecca |
| 21 | PS | Gaza City |
| 25 | IQ | Basra |
| 30 | SA | Medina |
| 33 | SO | Hargeisa |
| 34 | MA | Fez |
| 42 | SA | Hofuf |
| 44 | AE | Al Ain |

## 9. Findings handed to the cleaning lead

- 1595 cities have no elevation: use `dem` as a fallback (after fixing its -9999 values, see next point) or leave it missing, and document it.
- 2 cities have dem = -9999. This is a 'no data' code, not a real height: convert it to missing before any use.
- 4 rows share the same name and country (listed in section 5): compare their coordinates and population to decide if they are duplicates.
- Wikipedia columns empty for every row: pop_keywords, pop_footnotes, pop_scope, pop_year. If `pop_year` is empty, the population year is unknown, so the GeoNames vs Wikipedia comparison needs a documented caveat. Ask the scraping lead if the page really has no year.
- Arab League countries with no city in the Wikipedia table: DJ, KM (a coverage limit, not an error).
- 8 Wikipedia cities have no exact name match in GeoNames (listed in section 8): fuzzy match within the same country and review the doubtful matches.
- 21 founding texts are not plain years (BCE, centuries, ranges, '~'): write a parsing rule with a precision column, or leave the column out and say so.
- Some matching keys drop words from the name (see section 8): check that this does not match two different cities to the same key.
