# Cleaning policy and run report - Project 13 (generated 2026-12-23 23:27 UTC)

Written by `src/cleaning.py`. The policy below is the code: the same constants decide what the stage does, and every number in this file comes from the last run.

## 1. Scope

| input (read only) | rows | grain |
|---|---|---|
| `data/interim/cities_integrated.csv` | 40 | one row per GeoNames city |
| `data/interim/weather_daily_with_cities.csv` | 14640 | one row per city and day |
| `data/interim/city_match_review.csv` | 4 | fuzzy pairs proposed by the integration stage |

| output | rows | grain |
|---|---|---|
| `data/interim/cities_clean.csv` | 38 | one row per city |
| `data/interim/weather_clean.csv` | 13908 | one row per city and day |
| `data/rejected/cities_rejected.csv` | 2 | one row per dropped city |
| `data/rejected/weather_rejected.csv` | 732 | one row per dropped day |
| `reports/cleaning_changelog.csv` | 82 | one row per step |
| `reports/cleaning_trace.csv` | 38 | one row per cell a step wrote, copies included |
| `reports/cities_review.csv` | 13 | one row per item for a human |

`data/interim/` holds only the cleaned data. The changelog, the per-cell trace and the review list are audit documents and live in `reports/`.

`reports/cleaning_changelog.csv` **is** the `cleaning_changelog.csv` deliverable the course brief names for this role: one file, in `reports/`, with the brief's columns first. There is no second copy anywhere in the repository, and nothing in `data/interim/` is a changelog.

## 2. Missing values

Four rules, applied everywhere and in this order:

1. **Empty text is missing.** Every text cell is stripped; an empty string becomes a missing value, because `""` is not a category.
2. **A no-data code is missing.** GeoNames writes `-9999` in `dem` and `0` in `population` when it does not know the value. Both become missing, never a number.
3. **Nothing is imputed.** No mean, no forward fill, no nearest neighbour, no fallback from one column to another. A value the source did not give stays empty and is counted in the tables below.
4. **A column empty for 100% of the rows is dropped**, unless 'empty' itself carries information (for example `population_wiki`, where empty means 'this city is not on the Wikipedia list').

What the policy decides for each column, with the reason:

| column | decision | reason |
|---|---|---|
| elevation | left empty (never imputed) | GeoNames ships no elevation for these cities (the measured table below shows the share). dem, a different measurement (the model height), is kept in its own column, so no value is invented and two different measurements are never mixed. |
| population_wiki | left empty when the city has no Wikipedia row | empty means 'this city is not on the Wikipedia list', which is a fact about the source, not a missing measurement. Filling it would invent a second population figure. |
| population_geonames | 0 becomes missing, never kept as 0 | GeoNames writes 0 for 'unknown'. A real 0 would make the city look like a village and would break any mean or ratio. |
| dem | -9999 becomes missing | -9999 is the GeoNames no-data code, not a depth. Keeping it would put the city 9999 m below sea level in every elevation comparison. |
| admin1_code, admin2_code, admin3_code | kept, empty = not recorded | administrative codes are only needed to describe a city; a missing code does not stop any analysis, so no row is dropped and no value is guessed. |
| admin4_code, cc2 | column dropped | empty in 100% of the rows, so the column carries no information at all. |
| city_name | kept exactly as the source writes it | the source spelling is evidence; it is not rewritten. city_name_ascii is added next to it for display and for joins. |
| timezone | kept after validating the IANA name | a wrong time zone silently shifts every daily weather date. |
| modification_date | kept, not used as a freshness test | GeoNames only bumps this date when a record changes, so old dates are normal. Freshness is judged from the raw snapshot date in data/raw/MANIFEST.csv instead. |
| time | parsed as a date, must fall inside the configured weather year | a row outside 2024 cannot belong to this dataset. |
| temperature_2m_mean | kept as the API sends it | the API mean is computed from hourly values, so it is not (max+min)/2; observed differences reach 3.5 C and are correct, not a defect to be 'fixed'. |
| api_timezone, api_timezone_abbreviation | dropped after proving they equal timezone | duplicate columns: 14,640 of 14,640 rows agreed with the city time zone, so the copy adds nothing but a second place to disagree later. |
| city attributes inside the weather table | re-derived from the clean cities table | the weather table carries city name, population and time zone on every day. They are re-read from cities_clean.csv so one city cannot have two populations. |

Missing values left in the clean files (measured, not estimated):

**Cities**

| column | missing | rows |
|---|---|---|
| elevation | 100.00% | 38 |
| admin3_code | 92.11% | 35 |
| admin2_code | 63.16% | 24 |
| match_score | 21.05% | 8 |
| wiki_rank | 21.05% | 8 |
| match_method | 21.05% | 8 |
| population_wiki | 21.05% | 8 |
| city_wiki | 21.05% | 8 |
| pop_ratio | 21.05% | 8 |
| admin1_code | 2.63% | 1 |

**Weather**

| column | missing | rows |
|---|---|---|
| population_wiki | 21.05% | 2928 |
| match_method | 21.05% | 2928 |

## 3. Freshness: how far back is acceptable

The rule this stage enforces: **the raw snapshot must be at most 12 months (365 days) old**, and every weather row must fall inside the configured weather year. A value that is older than that is not cleaned, it is re-downloaded.

- GeoNames snapshot: `2026-12-02T23:57:49Z` in `data/raw/MANIFEST.csv`, **20 days old at this run** -> acceptable.

Two things that are deliberately **not** freshness tests:

- `modification_date` (GeoNames). It is the date the *record* last changed, so a city nobody edited keeps a 2019 date. Its range here is 2019-09-05 to 2026-11-22; all of it is accepted, because the snapshot date above is what says how old the file is.
- A missing `pop_year` on the Wikipedia side. The scraping stage found no year on the page; the column is left empty and the comparison between the two population figures carries that caveat instead of inventing a year.

## 4. Duplicates

Four tests, in this order, because each one changes what the next one can see:

| test | rule | action |
|---|---|---|
| exact duplicate row | every column identical to an earlier row | drop the later row |
| duplicate `geoname_id` | the city primary key repeats | keep the first, drop the later |
| duplicate `country_code` + `city_key` | same country, same normalized name | keep the first, drop the later |
| near-duplicate urban place | same country, closer than 2.0 km, and at least one row a `PPLX` section of a populated place | drop the section row, keep the city |

Distance alone never rejects a row: Rabat and Salé are 5 km apart and Khartoum, Omdurman and Khartoum North are separate cities. A `PPLX` row is a district of another city, and that is the evidence a rejection needs. Every rejection is written out with its reason, so a human can put the row back.

What fired in this run:

| step | what | rows rejected |
|---|---|---|
| C09 | Drop exact duplicate rows | 0 |
| C09 | Drop duplicate geoname_id | 0 |
| C09 | Drop duplicate country + name key | 0 |
| C10 | Reject near-duplicate urban places | 2 |
| W04 | Drop exact duplicate rows | 0 |
| W04 | Drop duplicate city + date | 0 |

### 4.1 Why some suburbs were dropped and others were kept

This is the only rule that can drop a place for being part of another city, and it needs both halves of its evidence: a `PPLX` feature code (a section of a populated place) **and** a distance under 2.0 km, in the same country. Rows that met both halves in this run:

| row_id | city | feature_code | why it was rejected |
|---|---|---|---|
| CITY-0012 | Al Mawşil al Jadīdah | PPLX | same urban place as Mosul (CITY-0019, 1.2 km away, feature_code PPLA); this row is a PPLX section, not an independent city |
| CITY-0029 | Ra’s Bayrūt | PPLX | same urban place as Beirut (CITY-0015, 1.8 km away, feature_code PPLC); this row is a PPLX section, not an independent city |

Places that read like a suburb of a bigger city but do not meet the rule stay in the table, because neither half of the evidence is there: each is its own GeoNames record with its own population, none is a `PPLX` section, and none is inside the distance above. They carry the flag `nearby_larger_city` in `reports/cities_review.csv`:

| row_id | city | country | distance, and why it was kept |
|---|---|---|---|
| CITY-0005 | Giza | EG | 7.1 km from Cairo (CITY-0001, PPLC, 9606916 people); kept: own GeoNames record (PPLA, 4367343 people), not a PPLX section, so the rejection rule does not apply |
| CITY-0016 | Omdurman | SD | 11.9 km from Khartoum (CITY-0013, PPLC, 1974647 people); kept: own GeoNames record (PPL, 1849659 people), not a PPLX section, so the rejection rule does not apply |
| CITY-0030 | Shubrā al Khaymah | EG | 6.9 km from Cairo (CITY-0001, PPLC, 9606916 people); 13.5 km from Giza (CITY-0005, PPLA, 4367343 people); kept: own GeoNames record (PPLA2, 1240289 people), not a PPLX section, so the rejection rule does not apply |
| CITY-0032 | Sadr City | IQ | 7.6 km from Baghdad (CITY-0002, PPLC, 7216000 people); kept: own GeoNames record (PPL, 1211849 people), not a PPLX section, so the rejection rule does not apply |
| CITY-0038 | Khartoum North | SD | 6.1 km from Omdurman (CITY-0016, PPL, 1849659 people); 10.8 km from Khartoum (CITY-0013, PPLC, 1974647 people); kept: own GeoNames record (PPL, 1012211 people), not a PPLX section, so the rejection rule does not apply |
| CITY-0040 | Salé | MA | 5.4 km from Rabat (CITY-0020, PPLC, 1655753 people); kept: own GeoNames record (PPL, 972299 people), not a PPLX section, so the rejection rule does not apply |

The flag is not a rejection and not a recommendation: whether a suburb belongs in the project's city list is a decision for the analysis, and dropping it here would make that decision silently. Giza, Shubrā al Khaymah, Sadr City and Khartoum North are the four a reader is most likely to ask about; Omdurman and Salé are the same case and carry the same flag. Every one of them keeps its own row, its own `row_id` and its own population.

One consequence that belongs next to this decision: Baghdad and Sadr City fall on one Open-Meteo grid cell, so their 366 weather rows are identical (flag `shared_weather_grid` in the same file). Comparing their weather compares one grid point with itself, which is how the API works, not a cleaning defect.

## 5. Fuzzy matching: which names are trusted

The matching itself happens in the integration stage (`src/integration.py`), which compares the city names of the two sources **inside the same country only** and scores each candidate pair with `difflib.SequenceMatcher` on a normalized key (lowercase, no accents, no leading `al-`), plus a direct alias test against the GeoNames alternate names (Mecca = Makkah).

- **0.85 and above: accepted** automatically. A name match that strong is a spelling difference.
- **0.6 to 0.85: needs a human.** The pair is kept as a pair, but the Wikipedia population is **not** attached to the GeoNames city. The city keeps an empty `population_wiki` and `match_method = review_pending`, and the pair is listed in `reports/cities_review.csv` with the flag `fuzzy_match_pending`.
- **below 0.6: not a pair.** The integration stage never proposes it.

This stage is the gate: it re-reads `city_match_review.csv` on every run and takes back any pair whose status is not `accepted`, so a doubtful match cannot enter the clean table because someone forgot to look at it.

Pairs by status in this run: **accepted**: 4.

**On this data the gate never fired, and that is worth stating plainly.** The rule is enforced and tested; this dataset gave it nothing to decide.

- The 4 pairs on record are all `alias` at score 1.0: the GeoNames name is literally one of the Wikipedia name's alternatives (Mecca = Makkah), so no accepted match came from the similarity score.
- Pairs in the 0.6-0.85 band, among the 17 same-country pairs that needed a similarity score: **0**. The band is empty, so no clean row carries `match_method = review_pending` and `cities_review.csv` holds no `fuzzy_match_pending` item.
- The highest score between two different cities among those pairs is **0.50** (Karbala / Basra, IQ), below the 0.6 floor.
- Scored without that restriction - every same-country pair of different names, including rows that already have an exact match - the highest is **0.73** (Khartoum North / Khartoum, SD). Those are two different cities, not two spellings of one, and the pair never becomes a candidate: the integration stage only compares the rows that have no exact match on either side. It is the kind of false positive the band exists to catch.

So this dataset contains no Assiut/Asyut-style case: no pair close enough to look like two spellings of one city, but too weak to accept. The gate is still applied on every run (step `C11` takes back any pair whose status is not `accepted`), and it is covered by `tests/test_cleaning.py::test_unreviewed_fuzzy_pair_is_not_trusted`, which injects a `needs_review` pair and asserts that the Wikipedia population is not attached, that `match_method` becomes `review_pending`, and that the `fuzzy_match_pending` flag is raised. The rule is therefore tested but unexercised here, and this document has no worked example of such a match to show.

## 6. Rows that were dropped

Every dropped row keeps its whole content, its `row_id`, its `source_row`, the step that dropped it (`reject_step`) and the reason (`reject_reason`). A rejection is never a deletion: `data/rejected/` is part of the deliverable and the accounting below counts those rows.

| file | rows | grain |
|---|---|---|
| `data/rejected/cities_rejected.csv` | 2 | one row per dropped city |
| `data/rejected/weather_rejected.csv` | 732 | one row per dropped city-day |

Cities dropped in this run:

| row_id | city | country | step | reason |
|---|---|---|---|---|
| CITY-0012 | Al Mawşil al Jadīdah | IQ | C10 | same urban place as Mosul (CITY-0019, 1.2 km away, feature_code PPLA); this row is a PPLX section, not an independent city |
| CITY-0029 | Ra’s Bayrūt | LB | C10 | same urban place as Beirut (CITY-0015, 1.8 km away, feature_code PPLC); this row is a PPLX section, not an independent city |

Weather rows dropped, by reason:

| reason | rows |
|---|---|
| geoname_id is not in cities_clean.csv (city rejected or never selected) | 732 |

## 7. Accounting: raw = final + rejected

| table | input rows | final rows | rejected rows | reconciles |
|---|---|---|---|---|
| cities | 40 | 38 | 2 | yes |
| weather (city-day) | 14640 | 13908 | 732 | yes |

- The clean weather table must also be `days per city x cities`: 366 x 38 = 13908, actual **13908**.
- Every clean weather row belongs to a clean city: **yes** (1).
- `row_id` is unique in both clean files: **yes** (1).
- These are asserted in the code (`run()`) and again in `tests/test_cleaning.py`, so a run that does not reconcile cannot finish quietly.

## 8. Changelog: every step, its column, its rows, its example

`reports/cleaning_changelog.csv` is the changelog deliverable of this stage: one row per step, including the steps that found nothing (`rows_affected` 0), in the course brief's column order (`step`, `column`, `rule`, `rows_affected`, `before`, `after`) followed by the extra columns the audit needs. `kind` says what happened: `change` (cells rewritten), `reject` (rows dropped), `drop_column`, `derive` (column added), `flag` (sent to a human), `validate` (check only), `decision` (documented, nothing changed).

**`rows_affected` and the trace count different things, and step `C12` is where the difference shows.** `rows_affected` counts the rows whose value the step actually changed. `reports/cleaning_trace.csv` records every cell a step wrote, copies included. `C12` fills the new `city_name_ascii` column on all 38 rows, so the trace holds **38** lines for it, but only **2** of those writes changed anything: in every other row the ASCII form is exactly the source spelling, so the write is a copy. The two that are not copies: `Shubrā al Khaymah` -> `Shubra al Khaymah`; `Salé` -> `Sale`.

Both numbers are right. A reader who counts trace lines and compares them with `rows_affected` is seeing this difference, not a discrepancy. Steps that stamp an id (`C01`, `W01`) or drop a column (`C08`, `W10`) show a row count and no trace lines at all, because no cell value changed: a column appeared or disappeared. The table below gives both numbers for every step that wrote or counted something:

| step | what | rows_affected | trace lines |
|---|---|---|---|
| C01 | Stamp row identity | 40 | 0 |
| C08 | Drop column empty for every row | 40 | 0 |
| C12 | Add ASCII city name | 2 | 38 |
| W01 | Stamp row identity | 14640 | 0 |
| W10 | Drop a redundant time zone column | 13908 | 0 |

The full changelog, step by step:

| step | what | kind | column | rows affected | rows rejected | example before -> after |
|---|---|---|---|---|---|---|
| C01 | Stamp row identity | derive | row_id | 40 | 0 | (no id) -> CITY-0001 |
| C02 | Trim text and empty -> missing | change | city_name | 0 | 0 |  |
| C02 | Trim text and empty -> missing | change | ascii_name | 0 | 0 |  |
| C02 | Trim text and empty -> missing | change | timezone | 0 | 0 |  |
| C02 | Trim text and empty -> missing | change | country_code | 0 | 0 |  |
| C02 | Trim text and empty -> missing | change | feature_class | 0 | 0 |  |
| C02 | Trim text and empty -> missing | change | feature_code | 0 | 0 |  |
| C02 | Trim text and empty -> missing | change | modification_date | 0 | 0 |  |
| C02 | Trim text and empty -> missing | change | city_wiki | 0 | 0 |  |
| C02 | Trim text and empty -> missing | change | match_method | 0 | 0 |  |
| C03 | Cast to integer | change | geoname_id | 0 | 0 |  |
| C03 | Cast to integer | change | population_geonames | 0 | 0 |  |
| C03 | Cast to integer | change | dem | 0 | 0 |  |
| C03 | Cast to integer | change | wiki_rank | 0 | 0 |  |
| C03 | Cast to integer | change | admin1_code | 0 | 0 |  |
| C03 | Cast to integer | change | admin2_code | 0 | 0 |  |
| C03 | Cast to integer | change | admin3_code | 0 | 0 |  |
| C03 | Cast to float | change | latitude | 0 | 0 |  |
| C03 | Cast to float | change | longitude | 0 | 0 |  |
| C03 | Cast to float | change | match_score | 0 | 0 |  |
| C03 | Cast to float | change | population_wiki | 0 | 0 |  |
| C03 | Cast to float | change | pop_ratio | 0 | 0 |  |
| C04 | Validate country code | reject | row | 0 | 0 |  |
| C05 | Zero population is unknown | change | population_geonames | 0 | 0 |  |
| C06 | No-data code is missing | change | dem | 0 | 0 |  |
| C07 | Elevation left empty | decision | elevation | 0 | 0 | 40 of 40 empty -> left empty, documented in reports/cleaning_policy.md |
| C08 | Drop column empty for every row | drop_column | cc2 | 40 | 0 | 40 of 40 empty -> column removed |
| C08 | Drop column empty for every row | drop_column | admin4_code | 40 | 0 | 40 of 40 empty -> column removed |
| C09 | Drop exact duplicate rows | reject | row | 0 | 0 |  |
| C09 | Drop duplicate geoname_id | reject | row | 0 | 0 |  |
| C09 | Drop duplicate country + name key | reject | row | 0 | 0 |  |
| C10 | Reject near-duplicate urban places | reject | row | 0 | 2 | CITY-0012 Al Mawşil al Jadīdah (99071) -> row written to data/rejected/ with its reason |
| C10 | Flag suburbs kept in the table | flag | latitude | 0 | 0 | 6 cities flagged -> listed in reports/cities_review.csv |
| C11 | Check every fuzzy pair is accepted | validate | match_method | 0 | 0 |  |
| C12 | Add ASCII city name | change | city_name_ascii | 2 | 0 | Shubrā al Khaymah (source spelling) -> Shubra al Khaymah (added column) |
| C13 | Reject impossible coordinates | reject | row | 0 | 0 |  |
| C13 | Flag coordinates outside the Arab world | flag | latitude | 0 | 0 | 0 rows outside -> listed in reports/cities_review.csv |
| C14 | Flag population ratios for review | flag | pop_ratio | 0 | 0 | 5 cities flagged -> listed in reports/cities_review.csv |
| W01 | Stamp row identity | derive | row_id | 14640 | 0 | (no id) -> WEATHER-00001 |
| W02 | Trim text and empty -> missing | change | city_name | 0 | 0 |  |
| W02 | Trim text and empty -> missing | change | country_code | 0 | 0 |  |
| W02 | Trim text and empty -> missing | change | timezone | 0 | 0 |  |
| W02 | Trim text and empty -> missing | change | match_method | 0 | 0 |  |
| W02 | Trim text and empty -> missing | change | api_timezone | 0 | 0 |  |
| W02 | Trim text and empty -> missing | change | api_timezone_abbreviation | 0 | 0 |  |
| W03 | Parse the date | change | time | 0 | 0 |  |
| W03 | Cast to float | change | temperature_2m_max | 0 | 0 |  |
| W03 | Cast to float | change | temperature_2m_min | 0 | 0 |  |
| W03 | Cast to float | change | temperature_2m_mean | 0 | 0 |  |
| W03 | Cast to float | change | precipitation_sum | 0 | 0 |  |
| W03 | Cast to float | change | api_latitude | 0 | 0 |  |
| W03 | Cast to float | change | api_longitude | 0 | 0 |  |
| W03 | Cast to float | change | api_elevation | 0 | 0 |  |
| W03 | Cast to float | change | population_wiki | 0 | 0 |  |
| W03 | Cast to integer | change | geoname_id | 0 | 0 |  |
| W03 | Cast to integer | change | dem | 0 | 0 |  |
| W03 | Cast to integer | change | population_geonames | 0 | 0 |  |
| W03 | Cast to integer | change | api_utc_offset_seconds | 0 | 0 |  |
| W04 | Drop exact duplicate rows | reject | row | 0 | 0 |  |
| W04 | Drop duplicate city + date | reject | row | 0 | 0 |  |
| W05 | Reject rows missing a required value | reject | row | 0 | 0 |  |
| W06 | Reject a day whose minimum is above its maximum | reject | row | 0 | 0 |  |
| W06 | Reject an impossible temperature | reject | row | 0 | 0 |  |
| W06 | Reject impossible precipitation | reject | row | 0 | 0 |  |
| W07 | Reject dates outside the weather year | reject | row | 0 | 0 |  |
| W08 | Reject weather for a city that is not clean | reject | row | 0 | 732 | WEATHER-04027 Al Mawşil al Jadīdah (99071) -> row written to data/rejected/ with reject_reason |
| W09 | Re-derive the city column from cities_clean | change | city_name | 0 | 0 |  |
| W09 | Re-derive the city column from cities_clean | change | country_code | 0 | 0 |  |
| W09 | Re-derive the city column from cities_clean | change | latitude | 0 | 0 |  |
| W09 | Re-derive the city column from cities_clean | change | longitude | 0 | 0 |  |
| W09 | Re-derive the city column from cities_clean | change | dem | 0 | 0 |  |
| W09 | Re-derive the city column from cities_clean | change | timezone | 0 | 0 |  |
| W09 | Re-derive the city column from cities_clean | change | population_geonames | 0 | 0 |  |
| W09 | Re-derive the city column from cities_clean | change | population_wiki | 0 | 0 |  |
| W09 | Re-derive the city column from cities_clean | change | match_method | 0 | 0 |  |
| W10 | Drop a redundant time zone column | drop_column | api_timezone | 13908 | 0 | 13908/13908 rows equal to timezone -> column removed |
| W10 | Drop a redundant time zone column | drop_column | api_timezone_abbreviation | 13908 | 0 | e.g. GMT+2 for 7200 s -> column removed |
| W11 | Check every city has a full year | validate | time | 0 | 0 | 0 cities incomplete -> all complete |
| W12 | Flag a weather grid point far from its city | validate | api_latitude | 0 | 0 | 0 cities flagged -> listed in reports/cities_review.csv |
| C15 | Flag cities sharing one weather grid point | flag | latitude | 0 | 0 | 2 cities on a shared cell -> listed in reports/cities_review.csv |
| C16 | Verify against the raw GeoNames record | validate | geonameid | 0 | 0 | 38 of 38 cities match the raw record -> no mismatch |
| W13 | Verify against the raw Open-Meteo file | validate | time | 0 | 0 | 13908 of 13908 rows match the raw file -> no mismatch |

## 9. Tracing a row end to end

`reports/cleaning_trace.csv` has one row per cell a step wrote: `row_id`, `table`, `step_no`, `column`, `before`, `after`. A row with no line there was not written by any step, which is itself an answer: its values are the input's values. Below: one real row traced from its `row_id` back to its input line, through the trace, to its clean output; then the same chain for a row that was dropped; then the commands that trace any row.

**A. One real row, traced end to end: `CITY-0030` (Shubrā al Khaymah)**

*1. Start at the output.* `CITY-0030` is a row of `data/interim/cities_clean.csv`. Its `source_row` is **30**: it is data row 30 of `data/interim/cities_integrated.csv` (file line 31, because line 1 is the header).

*2. The input line.* `data/interim/cities_integrated.csv` data row 30 holds the same row before cleaning. Of its 24 data columns, **24 are identical to the output**, none differ. The cells that matter for this trace:

| column | input data row 30 | clean `CITY-0030` |
|---|---|---|
| geoname_id | 349076 | 349076 |
| city_name | Shubrā al Khaymah | Shubrā al Khaymah |
| feature_code | PPLA2 | PPLA2 |
| country_code | EG | EG |
| population_geonames | 1240289 | 1240289 |
| timezone | Africa/Cairo | Africa/Cairo |
| match_method | (empty) | (empty) |
| city_name_ascii | (not in the input) | Shubra al Khaymah |

*3. The trace entries.* Filtering `reports/cleaning_trace.csv` on `row_id = CITY-0030` gives 1 line, one per cell a step wrote:

| step | column | before | after |
|---|---|---|---|
| C12 | city_name_ascii | (empty) | Shubra al Khaymah |

*4. The result.* The write is not a copy: `city_name` keeps the source spelling Shubrā al Khaymah, and `city_name_ascii` is Shubra al Khaymah. The row is in `data/interim/cities_clean.csv` with `row_id` = `CITY-0030` and `source_row` = 30, and step `C16` compared it cell by cell with its raw GeoNames record (section 8), so the chain reaches the original file, not only the previous stage.

**B. The same chain for a dropped row: `CITY-0012`**

- the output: there is no `CITY-0012` in `data/interim/cities_clean.csv`. The whole row is in `data/rejected/cities_rejected.csv`
- its `source_row` is **12**, so its input line is `data/interim/cities_integrated.csv` line 13 (Al Mawşil al Jadīdah, geoname_id 99071)
- the step that dropped it: `C10`
- the reason, as written on the row: same urban place as Mosul (CITY-0019, 1.2 km away, feature_code PPLA); this row is a PPLX section, not an independent city
- nothing is deleted: the row keeps every column it arrived with, so it can be read, checked against its input line, or put back

**C. The same trace for any row.** Four commands, from the repository root:

1. `row_id` -> `source_row`: `grep '^CITY-0030,' data/interim/cities_clean.csv` (or `data/rejected/cities_rejected.csv` when the row is not in the clean file).
2. `source_row` -> the input line: `sed -n '31p' data/interim/cities_integrated.csv` (add 1 to `source_row` for the header).
3. the cells a step wrote: `grep '^CITY-0030,' reports/cleaning_trace.csv`.
4. the step, its rule and its count: the same `step_no` in `reports/cleaning_changelog.csv`, or the table in section 8.

Steps `C16` and `W13` close the last link: every clean city was compared with its raw GeoNames line, and every clean city-day with the raw Open-Meteo response it came from.

## 10. What this stage does not fix

- **The Wikipedia population year is unknown** (the page states none). The comparison between `population_geonames` and `population_wiki` is kept, with that caveat, and the ratio outliers are in `cities_review.csv` instead of being averaged away.
- **`elevation` is empty for every city.** `dem` is a different measurement and is not substituted; the elevation comparison the project asks for has to use `dem` and say so.
- **Two cities can share one weather grid cell** (see the `shared_weather_grid` flags). Their weather is identical; that is how the API works, not a cleaning defect.
- **Suburbs stay in the table.** A place that sits near a larger city but is not a `PPLX` section is kept and flagged `nearby_larger_city` (section 4.1), not dropped: whether it belongs in the city list is the analysis's decision, not the cleaning lead's.
