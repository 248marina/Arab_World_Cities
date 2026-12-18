# Arab World Cities Dataset (Project 13)

> Draft. Sections marked **TODO** belong to other team members.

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
python src/pipeline.py      # one command, all stages (TODO: owned by the validation and publishing lead)
```
No API key is needed. Set the team's real contact email in `config.yaml` (`http.user_agent`) before the first
download; the scraper refuses to run with the `team_XX@university.edu` placeholder.
Wikipedia is downloaded **once** into `data/raw/`; every later run reads the saved copy.
Scraping stage alone: `python src/scraping.py` (`--parse-only` re-runs only the parsing from the saved snapshot).
Cleaning stage alone: `python src/cleaning.py`; its tests: `python tests/test_cleaning.py`.
Transformation stage alone: `python src/transformation.py`; its tests: `python tests/test_transformation.py`.

## 4. Row counts
Wikipedia (scraping stage): 46 rows in the table, 46 kept in `data/interim/wikipedia_cities.csv`, 0 rejected
(`data/rejected/wikipedia_parse_rejected.csv`). All 46 population values parsed (`pop_parse_status = ok`).
**TODO** GeoNames, Open-Meteo and merged counts, and how they reconcile.
Cleaning stage: 40 city rows in, **38** kept in `data/interim/cities_clean.csv`, **2** rejected
(`data/rejected/cities_rejected.csv`); 14,640 city-day rows in, **13,908** kept in
`data/interim/weather_clean.csv`, **732** rejected (`data/rejected/weather_rejected.csv`).
40 = 38 + 2, 14,640 = 13,908 + 732, and 13,908 = 366 days x 38 cities. The full accounting, and the reason
for every rejected row, is in `reports/cleaning_policy.md`.

Transformation stage: 38 cities in, 38 out; 13,908 city-days in, 13,908 out (`data/processed/weather_daily_dates.csv`);
38 cities x 12 months = **456** rows in `data/processed/climate_monthly.csv` (and 38 in `climate_monthly_wide.csv`).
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

## 6. Figures
**TODO** (6 figures made by the pipeline, one finding each).

## 7. Limitations
- The Wikipedia table gives one population number per city, with no year, no footnotes and no statement of city proper or metro in the population cells, so it is not directly comparable with GeoNames figures. The year and footnote parsing is implemented but found nothing to parse in this snapshot.
- Some GeoNames cities are suburbs or districts with no row on the Wikipedia list (for example Giza, Sadr City, Shubra al Khaymah).
- Founding dates are text in Wikipedia and often a century or a range (for example "7th century", "~8,000-10,000 BCE"); `founding_year` and `city_age_years` are the middle of that range, so they are only reliable to the precision in `founding_precision`.
- The climate table covers one year (2024), a snapshot and not a climate normal; Baghdad and Sadr City share one weather grid cell, so their climate rows are identical.
- Seasons are northern-hemisphere meteorological seasons for every city (Mogadishu is at 2 degrees N).
- **TODO** limitations from the other parts.

## 8. Team roles
| # | Role | Files |
|---|---|---|
| 1 | Files and profiling lead | `src/ingestion.py`, `src/profiling.py` |
| 2 | API and integration lead | `src/API.py` (integration: **TODO**) |
| 3 | Scraping and text lead | `src/scraping.py`, `src/text_features.py`, the `wikipedia:` section of `config.yaml` |
| 4 | Cleaning lead | `src/cleaning.py`, `tests/test_cleaning.py`, `reports/cleaning_policy.md`, `reports/cleaning_changelog.csv` (the changelog deliverable), `reports/cleaning_trace.csv`, `reports/cities_review.csv`, the `cleaning:` section of `config.yaml` |
| 5 | Dates and transformation lead | `src/transformation.py`, `tests/test_transformation.py`, `reports/transformation_report.md`, the `transformation:` section of `config.yaml`, `data/processed/` |
| 6 | Validation and publishing lead | **TODO** |
