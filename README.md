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

## 4. Row counts
Wikipedia (scraping stage): 46 rows in the table, 46 kept in `data/interim/wikipedia_cities.csv`, 0 rejected
(`data/rejected/wikipedia_parse_rejected.csv`). All 46 population values parsed (`pop_parse_status = ok`).
**TODO** GeoNames, Open-Meteo, merged and final counts, and how they reconcile.

## 5. Key cleaning decisions
Scraping and text part (more from the cleaning lead: **TODO**):
1. **Population 0 is not a real value.** It means "unknown", so it becomes missing (`pop_parse_status = zero`).
2. **The year is found by context** (in parentheses, "census", "est.", a "2020:" prefix) and removed before the number is read, so `2,020,000` stays a population and `(2020)` is a year.
3. **Footnotes** (`[3]`, `[a]`, `*`) are removed from values and kept in `pop_footnotes`.
4. **City proper vs metro** is never guessed: `pop_scope` is only filled when the cell says it.
5. **Ranges** (`1.2-1.5 million`) use the midpoint and set `pop_range = True`.
6. **City names are matched only inside the same country**, because names repeat across countries. The match key is `city_wiki_key` (lowercase, no accents, no leading al-/el-); GeoNames alternate names are also used as candidates (for example Mecca = Makkah, Fez = Fes).

## 6. Figures
**TODO** (6 figures made by the pipeline, one finding each).

## 7. Limitations
- The Wikipedia table gives one population number per city, with no year, no footnotes and no statement of city proper or metro in the population cells, so it is not directly comparable with GeoNames figures. The year and footnote parsing is implemented but found nothing to parse in this snapshot.
- Some GeoNames cities are suburbs or districts with no row on the Wikipedia list (for example Giza, Sadr City, Shubra al Khaymah).
- **TODO** limitations from the other parts.

## 8. Team roles
| # | Role | Files |
|---|---|---|
| 1 | Files and profiling lead | `src/ingestion.py`, `src/profiling.py` |
| 2 | API and integration lead | `src/API.py` (integration: **TODO**) |
| 3 | Scraping and text lead | `src/scraping.py`, `src/text_features.py`, the `wikipedia:` section of `config.yaml` |
| 4 | Cleaning lead | **TODO** |
| 5 | Dates and transformation lead | **TODO** |
| 6 | Validation and publishing lead | **TODO** |
