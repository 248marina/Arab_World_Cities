<p align="center">
  <img src="assets/header.gif" alt="Arab World Cities Dataset: 38 cities, 13,908 city-days, 3 sources, 1 command" width="100%">
</p>

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/Python-pipeline-3776AB?logo=python&logoColor=white">
  <img alt="pandas" src="https://img.shields.io/badge/pandas-wrangling-150458?logo=pandas&logoColor=white">
  <img alt="Sources" src="https://img.shields.io/badge/sources-3-F59E0B">
  <img alt="Cities" src="https://img.shields.io/badge/cities-38-22C55E">
</p>

<p align="center">
  <b>38 Arab cities · 13,908 city-days of weather · 3 sources · 1 command</b><br>
  <sub>Data Wrangling course, Project 13</sub>
</p>

<p align="center">
  <a href="#1-question">Question</a> · <a href="#2-sources">Sources</a> · <a href="#3-how-to-run">Run</a> ·
  <a href="#4-row-counts">Rows</a> · <a href="#5-key-cleaning-decisions">Cleaning</a> ·
  <a href="#6-final-tables-and-figures">Results</a> · <a href="#7-limitations">Limits</a>
</p>

---

## 1. Question
Which are the largest Arab cities, and how do their population, elevation, time zone and recent climate compare?

## 2. Sources
| Source | Contains | Main defects |
|---|---|---|
| **GeoNames** `cities15000` | names, coordinates, time zone, population | no header row; population 0 for some cities |
| **Open-Meteo** historical API | daily weather for 2024 | parallel lists, one request per city |
| **Wikipedia** largest Arab cities | rank, population, founding date | footnotes, different spellings, population year not stated |

Details: [`reports/source_evaluation.md`](reports/source_evaluation.md).

```mermaid
flowchart LR
    G[GeoNames] --> P[Profile] 
    O[Open-Meteo] --> P
    W[Wikipedia] --> P
    P --> I[Integrate] --> C[Clean] --> T[Transform] --> V[Validate] --> F[Figures]
```

## 3. How to run
```bash
pip install -r requirements.txt
python src/pipeline.py      # all stages, offline, from the saved raw files
```
No API key is needed. Options: `--online`, `--from cleaning`, `--only validation`.
Settings are in `config.yaml`, the log in `logs/pipeline.log`, the schedule in `schedule.md`.

| Stage | What it does |
|---|---|
| Ingestion, weather, scraping | get the three sources and keep raw snapshots |
| Profiling | measure missing values and data quality |
| Integration | match GeoNames cities with Wikipedia rows |
| Cleaning | remove duplicates and invalid rows, keeping the reason |
| Transformation | build monthly climate, founding years and time zones |
| Validation | run 12 checks on the final tables |
| Figures | draw the result charts |

## 4. Row counts
| Source | Raw | Rejected | Final |
|---|---|---|---|
| GeoNames | 34,256 (1,620 Arab, 40 selected) | 2 of the 40 | 38 cities |
| Open-Meteo | 14,640 city-days | 732 | 13,908 city-days |
| Wikipedia | 46 | 16 unmatched | 30 cities matched |

40 = 38 + 2, 14,640 = 13,908 + 732 and 46 = 30 + 16. Every rejected row is in `data/rejected/` with a `reject_reason`.

## 5. Key cleaning decisions
1. **Population 0 means unknown**, so it becomes missing: a real city cannot have zero people.
2. **Nothing is imputed.** `elevation` stays empty; `dem` is a different measurement, so it stays in its own column.
3. **Footnotes** are moved to `pop_footnotes`, so markers are not read as part of a number.
4. **Cities are matched only inside the same country**, because names repeat across countries (4 aliases, such as Mecca / Makkah).
5. **A fuzzy match is accepted only above 0.85**, to avoid joining different cities; 0.60 to 0.85 goes to human review.
6. **Duplicates are removed only with evidence**, because close cities can still be separate.
7. **Every change is logged** in `reports/cleaning_changelog.csv`, so any value can be traced.

Full reasoning: [`reports/cleaning_policy.md`](reports/cleaning_policy.md).

## 6. Final tables and figures
Columns are described in [`data/final/data_dictionary.csv`](data/final/data_dictionary.csv).

| file | rows | columns | what it holds |
|---|---|---|---|
| data/final/cities_transformed.csv | 38 | 37 | one row per city |
| data/final/climate_monthly.csv | 456 | 14 | one row per city and month |
| data/final/climate_monthly_wide.csv | 38 | 15 | 12 monthly temperature columns |
| data/final/weather_daily_dates.csv | 13908 | 27 | one row per city and day |
| data/final/founding_dates_parsed.csv | 46 | 11 | founding texts parsed into years |

### 1. Missing values, before and after
<p align="center"><img src="reports/figures/fig01_missing_before_and_after_cleaning.png" width="55%" alt="Missing values, before and after"></p>

Cleaning drops `cc2` and `admin4_code`; `elevation` stays empty because nothing is imputed.

### 2. Population, before and after
<p align="center"><img src="reports/figures/fig02_population_before_and_after_cleaning.png" width="55%" alt="Population, before and after"></p>

Median population is 1.63 M before cleaning (40 cities) and 1.63 M after (38 cities).

### 3. Merge results
<p align="center"><img src="reports/figures/fig03_merge_matched_vs_one_side.png" width="55%" alt="Merge results"></p>

30 cities matched in both sources; 10 are only in GeoNames and 16 only in Wikipedia.

### 4. The 20 largest cities
<p align="center"><img src="reports/figures/fig04_top_cities_population.png" width="55%" alt="The 20 largest cities"></p>

Cairo is the largest city (9.61 M); the top three hold 22.1 M people.

### 5. Monthly temperature, 6 largest cities
<p align="center"><img src="reports/figures/fig05_monthly_temperature_6cities.png" width="55%" alt="Monthly temperature, 6 largest cities"></p>

Among the 6 largest cities, Baghdad has the highest monthly mean (39.1 C) and the widest range between its coldest and hottest month.

### 6. Elevation and temperature
<p align="center"><img src="reports/figures/fig06_elevation_vs_temperature.png" width="55%" alt="Elevation and temperature"></p>

The correlation between elevation and yearly temperature is -0.23; the highest city is Sanaa (2253 m, 19.1 C).

## 7. Limitations
> [!WARNING]
> Wikipedia population has no stated year or city / metro definition, so it is not directly comparable with GeoNames.

- Climate covers 2024 only; it is not a climate normal.
- `elevation` is empty, so the elevation chart uses `dem`, a modelled value.
- 8 of the 38 cities have no Wikipedia row, so no founding date.
- Founding years from centuries or ranges are estimates.
- Baghdad and Sadr City share one weather grid cell.

## 8. Team roles
| # | Name | Role | Main files |
|---|---|---|---|
| 1 | Sama | Files and profiling | `ingestion.py`, `profiling.py` |
| 2 | Marina | API and integration | `API.py`, `integration.py` |
| 3 | Ali | Scraping and text | `scraping.py`, `text_features.py` |
| 4 | Karim | Cleaning | `cleaning.py` |
| 5 | Mohamed | Dates and transformation | `transformation.py` |
| 6 | Noha | Validation and publishing | `pipeline.py`, `validation.py`, `figures.py` |

Tests: `python tests/test_cleaning.py`, `python tests/test_transformation.py`.

## Web app (extra)
A FastAPI + React dashboard that reads the final tables. Setup steps: [`app/README.md`](app/README.md).
