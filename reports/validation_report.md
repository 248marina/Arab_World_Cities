# Validation report

Generated (UTC): 2026-12-19 19:28

**Result: 12/12 checks passed - ALL PASSED**

Checks run on the final tables in `data/processed/` and on the files they came from. Thresholds come from `config.yaml` (`validation:` and `cleaning:`).

| # | check | result |
|---|---|---|
| 1 | `unique_keys`: City keys are unique (geoname_id, row_id, country + city) | PASS |
| 2 | `row_counts`: Final tables have the expected number of rows | PASS |
| 3 | `reconciliation`: Row accounting: in = kept + rejected at every stage | PASS |
| 4 | `population_valid`: Population is positive or empty, never 0 | PASS |
| 5 | `coordinates_countries`: Coordinates are valid and every city is in an Arab League country | PASS |
| 6 | `weather_ranges`: Daily temperature and rain are inside the physical limits | PASS |
| 7 | `calendar_complete`: 12 months per city, right days per month, 366 distinct days, no duplicates | PASS |
| 8 | `no_missing_key_columns`: Key columns have no missing values | PASS |
| 9 | `wikipedia_not_mixed`: Wikipedia population is never used to fill GeoNames (or the reverse) | PASS |
| 10 | `raw_untouched`: Raw files still match the sha256 in MANIFEST.csv | PASS |
| 11 | `readme_matches_data`: README rows and columns match the final tables | PASS |
| 12 | `data_dictionary_complete`: Data dictionary describes every column of every final table | PASS |

## Details

### 1. unique_keys - PASS

City keys are unique (geoname_id, row_id, country + city).

Evidence: duplicated geoname_id: 0, duplicated row_id: 0, duplicated country+city: 0 (of 38 cities)

### 2. row_counts - PASS

Final tables have the expected number of rows.

Evidence: rows found vs expected: cities 38/38, monthly 456/456, wide 38/38, daily 13908/13908

### 3. reconciliation - PASS

Row accounting: in = kept + rejected at every stage.

Evidence: cities 40 = kept 38 + rejected 2: ok; city-days 14640 = kept 13908 + rejected 732: ok; rejected cities = 2: ok; rejected city-days = 732: ok; transformation keeps every city (38 -> 38): ok; transformation keeps every city-day (13908 -> 13908): ok

### 4. population_valid - PASS

Population is positive or empty, never 0.

Evidence: population_geonames must be > 0 on every city; population_wiki > 0 or empty (0 means unknown and must be empty); zeros found: 0; bad rows: 0

### 5. coordinates_countries - PASS

Coordinates are valid and every city is in an Arab League country.

Evidence: latitude in [-90,90], longitude in [-180,180], country in the 22 Arab League codes; bad rows: 0

### 6. weather_ranges - PASS

Daily temperature and rain are inside the physical limits.

Evidence: temperature in [-30.0,55.0] C, precipitation in [0.0,300.0] mm, min <= max; bad city-days: 0 of 13908

### 7. calendar_complete - PASS

12 months per city, right days per month, 366 distinct days, no duplicates.

Evidence: every city has 12 months (bad: 0); days per month match the 2024 calendar (bad rows: 0; Feb = 29); duplicate city-dates: 0; cities without 366 distinct days: 0

### 8. no_missing_key_columns - PASS

Key columns have no missing values.

Evidence: 14 key columns of cities_transformed have no missing value (missing: none, absent columns: none); other final tables: {'climate_monthly': 0, 'weather_daily (weather columns)': 0}. Empty founding/Wikipedia columns are allowed on purpose (8 cities have no Wikipedia row: nothing is imputed).

### 9. wikipedia_not_mixed - PASS

Wikipedia population is never used to fill GeoNames (or the reverse).

Evidence: cities with a Wikipedia row: 30, without: 8; rows where population_wiki is filled without a Wikipedia match or the reverse: 0; rows where population_wiki equals population_geonames (a sign of filling one from the other): 0

### 10. raw_untouched - PASS

Raw files still match the sha256 in MANIFEST.csv.

Evidence: 42 manifest entries re-hashed, problems: none; raw files on disk: 42

### 11. readme_matches_data - PASS

README rows and columns match the final tables.

Evidence: 5 final tables compared with the README; problems: none

### 12. data_dictionary_complete - PASS

Data dictionary describes every column of every final table.

Evidence: 5 tables checked column by column; problems: none
