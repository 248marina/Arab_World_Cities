# Arab World Cities Dataset (Project 13)

> Final version. One command rebuilds everything from the saved raw files: `python src/pipeline.py`.

## 1. Question
Which are the largest Arab cities, and how do their population, elevation, time zone and recent climate compare?
One cities table (GeoNames + Wikipedia population) and one monthly climate table (Open-Meteo) answer it.

## 2. Sources
| Source | Contains | Main defects |
|---|---|---|
| GeoNames `cities15000` (download) | names, coordinates, elevation, time zone, population | no header row; population 0 for some cities; alternate names packed in one cell |
| Open-Meteo historical weather API | daily weather per city for one year | parallel lists, one request per city |
| Wikipedia "List of largest cities in the Arab world" (scraped) | rank, country, city, population, founding date | footnote markers inside cells; English spellings differ from GeoNames; population definition (city proper or metro) and year not stated |

Reliability, readability and cleanliness of each source: `reports/source_evaluation.md`.

## 3. How to run
```
pip install -r requirements.txt
python src/pipeline.py      # one command, all stages, offline (reads the saved raw files, downloads nothing)
```
Options: `--online` (allow downloading raw files that are missing), `--from cleaning` (start at one stage), `--only validation`.
Stages in order: ingestion, weather, scraping, profiling, integration, cleaning, transformation, validation, figures.
A normal run takes about 10 seconds. The exit code is 0 only if every stage and all 12 validation checks passed.
`data/raw/` is fingerprinted (sha256) before and after every run and the run fails if a raw file changed.
Everything is logged in UTC to `logs/pipeline.log`; all settings are in `config.yaml`; the schedule is in `schedule.md`.
Tests: `python tests/test_cleaning.py`, `python tests/test_transformation.py`.
The pytest run of the cleaning tests (8 tests, all passed) is saved in `reports/unit_tests_report.md`; the data checks of the pipeline are in `reports/validation_report.md`.
No API key is needed. Set the team's real contact email in `config.yaml` (`http.user_agent`) before the first
download; the scraper refuses to run with the `team_XX@university.edu` placeholder.
Wikipedia is downloaded **once** into `data/raw/`; every later run reads the saved copy.
Scraping stage alone: `python src/scraping.py` (`--parse-only` re-runs only the parsing from the saved snapshot).
Cleaning stage alone: `python src/cleaning.py`; its tests: `python tests/test_cleaning.py`.
Transformation stage alone: `python src/transformation.py`; its tests: `python tests/test_transformation.py`.

## 4. Row counts
Wikipedia (scraping stage): 46 rows in the table, 46 kept in `data/interim/wikipedia_cities.csv`, 0 rejected
(`data/rejected/wikipedia_parse_rejected.csv`). All 46 population values parsed (`pop_parse_status = ok`).
GeoNames: 34,256 raw rows, 1,620 in the 22 Arab League countries, the 40 largest selected (`max_cities: 40`).
Open-Meteo: 40 city files x 366 days = 14,640 city-days. Integration: 40 cities x 46 Wikipedia rows give 30 matched
(26 exact + 4 alias), 10 GeoNames-only, 16 Wikipedia-only (`reports/integration_report.md`).
How they reconcile: 1,620 -> 40 selected -> 38 kept + 2 rejected; 14,640 city-days -> 13,908 kept + 732 rejected;
the 13,908 are 38 x 366. The validation stage re-checks every one of these sums (check `reconciliation`).
Cleaning stage: 40 city rows in, **38** kept in `data/interim/cities_clean.csv`, **2** rejected
(`data/rejected/cities_rejected.csv`); 14,640 city-day rows in, **13,908** kept in
`data/interim/weather_clean.csv`, **732** rejected (`data/rejected/weather_rejected.csv`).
40 = 38 + 2, 14,640 = 13,908 + 732, and 13,908 = 366 days x 38 cities. The full accounting, and the reason
for every rejected row, is in `reports/cleaning_policy.md`.

Transformation stage: 38 cities in, 38 out; 13,908 city-days in, 13,908 out (`data/final/weather_daily_dates.csv`);
38 cities x 12 months = **456** rows in `data/final/climate_monthly.csv` (and 38 in `climate_monthly_wide.csv`).
All 46 Wikipedia founding-date texts parse; 30 of the 38 cities have a founding date (the other 8 have no Wikipedia row).
Nothing is dropped in this stage. Accounting: `reports/transformation_report.md`.

## 5. Key cleaning decisions
Scraping and text part:
1. **Population 0 is not a real value.** It means "unknown", so it becomes missing (`pop_parse_status = zero`).
2. **The year is found by context** (in parentheses, "census", "est.", a "2020:" prefix) and removed before the number is read, so `2,020,000` stays a population and `(2020)` is a year.
3. **Footnotes** (`[3]`, `[a]`, `*`) are removed from values and kept in `pop_footnotes`.
4. **City proper vs metro** is never guessed: `pop_scope` is only filled when the cell says it.
5. **Ranges** (`1.2-1.5 million`) use the midpoint and set `pop_range = True`.
6. **City names are matched only inside the same country**, because names repeat across countries. The match key is `city_wiki_key` (lowercase, no accents, no leading al-/el-); GeoNames alternate names are also used as candidates (for example Mecca = Makkah, Fez = Fes).

Cleaning part (every decision with its reason: `reports/cleaning_policy.md`):
7. **Nothing is imputed.** A value the source did not give stays empty and is counted. `elevation` is empty for every city and is left empty; `dem` is a different measurement and is not substituted for it.
8. **A no-data code is missing, not a number.** Population `0` and `dem = -9999` become missing. A column empty in 100% of the rows is dropped (`cc2`, `admin4_code`), unless empty itself means something (`population_wiki` = "not on the Wikipedia list").
9. **Duplicates are removed with evidence.** Exact rows, a repeated `geoname_id`, a repeated country + name key, and a `PPLX` section of a populated place closer than 2 km to a city in the same country (Mosul's "new city", Ra's Bayrut next to Beirut). Distance alone never rejects: Rabat/Salé and Khartoum/Omdurman stay. Four places that read like suburbs (Giza, Shubra al Khaymah, Sadr City, Khartoum North) are separate GeoNames records, none of them a `PPLX` section and none within 2 km of its bigger neighbour, so the rule does not reach them: they are kept and flagged `nearby_larger_city` in `reports/cities_review.csv`, with the distance and the reason, instead of being dropped silently. Baghdad and Sadr City share one weather grid cell, so their weather rows are identical (`shared_weather_grid`). Every dropped row keeps a `reject_reason` in `data/rejected/`; the full reasoning for the suburb rows is section 4.1 of `reports/cleaning_policy.md`.
10. **A fuzzy name pair is trusted only above 0.85.** A pair between 0.60 and 0.85 keeps no Wikipedia population (`match_method = review_pending`) and is listed in `reports/cities_review.csv` for a human. On this data the gate never fired: all four pairs are alias matches at score 1.0 (Mecca/Makkah, Medina/Madinah, Fez/Fes, Basra/Basrah), none of the same-country pairs that needed a similarity score lands in the 0.6-0.85 band, and the highest of those scores 0.50 (Karbala/Basra). The rule is enforced on every run and covered by a test, but this dataset contains no Assiut/Asyut-style worked example; section 5 of `reports/cleaning_policy.md` shows exactly what the gate saw.
11. **Every change is recorded twice**: `reports/cleaning_changelog.csv` (step, column, rule, rows affected, before/after example) and `reports/cleaning_trace.csv` (every cell a step wrote). `reports/cleaning_changelog.csv` is the changelog deliverable the role page names: there is one copy, in `reports/`, and no second one. The two counts differ on step C12 and both are right: `rows_affected` counts the cells whose value actually changed (2), while the trace records every row the step wrote (38, copies included). `data/interim/` holds only the cleaned data; the changelog and the review list are audit documents and live in `reports/`. Each output row carries a `row_id` and the `source_row` it came from, so any row can be traced back to its raw line; section 9 of `reports/cleaning_policy.md` works one row through the whole chain. Steps `C16` and `W13` verify the clean rows against the raw GeoNames file and the raw Open-Meteo responses.

Dates and transformation part (details and the full parse table: `reports/transformation_report.md`):
12. **Dates are parsed with an explicit format** (`%Y-%m-%d`); a bad date stops the run, it is never turned into a missing value. Added: `date`, `year`, `month`, `quarter`, `day_of_year`, `season` (meteorological, northern hemisphere).
13. **Founding dates become signed years** (BCE negative, no year 0). A century, decade or range keeps `founding_year_min` / `founding_year_max`; `founding_year` is the middle, so it is an estimate whenever `founding_precision` is not `year`. `~`, "possibly", "outer estimate" and "or earlier" set `founding_approx`. No era word means CE. A city with no Wikipedia row keeps an empty founding date (nothing is imputed).
14. **Time zones come from the IANA database**, not from the API: `utc_offset_jan_h`, `utc_offset_jul_h`, `utc_offset_changes`. The weather dates are already local time, so no date is shifted. The API stored offset 0 for the six Moroccan cities while IANA gives +1 in January; nothing is changed, it is listed in the report.
15. **Monthly climate** is built from the daily rows: means are means of the daily values, `precip_total_mm` is a sum, a rainy day is at least 1 mm (`config.yaml`, `transformation:`). Every month has the right number of days (February 2024 = 29). The annual summary per city (`annual_temp_mean_c`, `annual_precip_mm`, `hottest_month`, `coldest_month`, `precip_class`) is in `cities_transformed.csv`.
16. **Derived city columns**: `country_name`, `population_millions`, `pop_rank_geonames`, `size_class`. GeoNames and Wikipedia population are never used to fill each other.

## 6. Final tables and figures
Final tables (`data/final/`). Every column is described in `reports/data_dictionary.md` (CSV copy: `data/final/data_dictionary.csv`). The validation stage fails if
a number in this table differs from the real file.

| file | rows | columns | what it holds |
|---|---|---|---|
| data/final/cities_transformed.csv | 38 | 37 | one row per city: population, time zone, founding date, annual climate |
| data/final/climate_monthly.csv | 456 | 14 | one row per city and month (38 x 12) |
| data/final/climate_monthly_wide.csv | 38 | 15 | monthly mean temperature, 12 month columns |
| data/final/weather_daily_dates.csv | 13908 | 27 | one row per city and day (38 x 366) with date parts |
| data/final/founding_dates_parsed.csv | 46 | 11 | Wikipedia founding texts parsed into years |

Figures (`reports/figures/`, six, made by the pipeline; one finding each):
1. `fig01_missing_before_cleaning.png`: `admin4_code` and `cc2` are empty in (almost) every GeoNames row and `elevation` in 98.5% of the 1,620 GeoNames rows, so they carry little or no information.
2. `fig02_population_before_cleaning.png`: GeoNames population before cleaning, including the unknown (0) values that cleaning turns into missing.
3. `fig_merge_matched_vs_one_side.png`: accepting the 4 alias pairs raises matched cities from 26 to 30.
4. `fig03_top_cities_population.png`: Cairo is the largest city (9.61 M); the top three (Cairo, Baghdad, Alexandria) hold 22.1 M people; the 10th, Algiers, has 2.36 M.
5. `fig04_monthly_temperature_heatmap.png`: the hottest city-month is Basrah in July (41.0 C) and the coldest is Erbil in December (8.7 C).
6. `fig05_temperature_vs_precipitation.png`: 21 of 38 cities are arid (< 250 mm in 2024); Tangier is the wettest with 719 mm.

## 7. Limitations
- The Wikipedia table gives one population number per city, with no year, no footnotes and no statement of city proper or metro in the population cells, so it is not directly comparable with GeoNames figures. The year and footnote parsing is implemented but found nothing to parse in this snapshot.
- Some GeoNames cities are suburbs or districts with no row on the Wikipedia list (for example Giza, Sadr City, Shubra al Khaymah).
- Founding dates are text in Wikipedia and often a century or a range (for example "7th century", "~8,000-10,000 BCE"); `founding_year` and `city_age_years` are the middle of that range, so they are only reliable to the precision in `founding_precision`.
- The climate table covers one year (2024), a snapshot and not a climate normal; Baghdad and Sadr City share one weather grid cell, so their climate rows are identical.
- Seasons are northern-hemisphere meteorological seasons for every city (Mogadishu is at 2 degrees N).
- GeoNames `elevation` is empty for every city; `dem` is used instead and is a different measurement (cleaning decision 7).
- Integration matches names inside one country only; 10 of the 40 selected GeoNames cities have no Wikipedia row, so 8 of the final 38 have empty Wikipedia and founding columns on purpose.
- Open-Meteo gives gridded reanalysis data, not station readings, and the API stored UTC offset 0 for the six Moroccan cities (IANA gives +1 in January); no dates are affected.
- Validation checks structure, ranges and row accounting. It cannot prove that a Wikipedia population or a founding date is historically correct.
- The scheduled run (`schedule.md`) re-reads the saved raw files: it does not refresh the data. A refresh needs `--online` and a new raw snapshot.
## 8. Team roles
| # | Role | Files |
|---|---|---|
| 1 | Files and profiling lead | `src/ingestion.py`, `src/profiling.py` |
| 2 | API and integration lead | `src/API.py`, `src/integration.py`, `reports/integration_report.md` |
| 3 | Scraping and text lead | `src/scraping.py`, `src/text_features.py`, the `wikipedia:` section of `config.yaml` |
| 4 | Cleaning lead | `src/cleaning.py`, `tests/test_cleaning.py`, `reports/cleaning_policy.md`, `reports/cleaning_changelog.csv` (the changelog deliverable), `reports/cleaning_trace.csv`, `reports/cities_review.csv`, the `cleaning:` section of `config.yaml` |
| 5 | Dates and transformation lead | `src/transformation.py`, `tests/test_transformation.py`, `reports/transformation_report.md`, the `transformation:` section of `config.yaml`, `data/final/` |
| 6 | Validation and publishing lead | `src/pipeline.py`, `src/validation.py`, `src/figures.py`, `reports/validation_report.md`, `reports/data_dictionary.md`, `schedule.md`, `logs/pipeline.log`, the `validation:`, `pipeline:` and `schedule:` sections of `config.yaml`, this README |
