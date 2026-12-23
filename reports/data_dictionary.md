# Data dictionary

Describes every column of the final tables in `data/processed/`. The validation stage (`src/validation.py`, check `data_dictionary_complete`) fails if a column is missing here or described here but absent from the file. `Missing` is the number of empty cells; an empty cell means the source did not give the value (nothing is imputed).

## `cities_transformed.csv` (38 rows x 37 columns)

One row per city (38). The main table: identity, population, time zone, founding date and annual climate summary.

| column | type | missing | description |
|---|---|---|---|
| `row_id` | text | 0 | Row label made by cleaning (CITY-#### / WEATHER-#####); traces a row back to its raw line. |
| `geoname_id` | integer | 0 | GeoNames id of the city (the key that joins every table). |
| `city_name` | text | 0 | City name as written in GeoNames. |
| `country_code` | text | 0 | ISO-3166 alpha-2 country code. |
| `country_name` | text | 0 | Country name derived from `country_code`. |
| `latitude` | decimal | 0 | Latitude of the city in decimal degrees (GeoNames). |
| `longitude` | decimal | 0 | Longitude of the city in decimal degrees (GeoNames). |
| `timezone` | text | 0 | IANA time zone name from GeoNames, e.g. Africa/Cairo. |
| `utc_offset_jan_h` | decimal | 0 | UTC offset in hours on 15 January of the weather year (IANA database). |
| `utc_offset_jul_h` | decimal | 0 | UTC offset in hours on 15 July of the weather year (IANA database). |
| `utc_offset_changes` | true/false | 0 | True if the UTC offset differs in any month of the year (daylight saving or Ramadan time). |
| `population_geonames` | integer | 0 | Population from GeoNames; 0 was turned into missing during cleaning. |
| `population_millions` | decimal | 0 | `population_geonames` divided by 1,000,000. |
| `pop_rank_geonames` | integer | 0 | Rank of the city by GeoNames population (1 = largest of the 38). |
| `size_class` | text | 0 | Size band by GeoNames population: 1-1.5M, 1.5-3M or 3M+. |
| `population_wiki` | decimal | 8 | Population on the Wikipedia list; empty if the city has no Wikipedia row. Year and city-proper/metro definition are not stated, so it is not comparable with GeoNames. |
| `pop_ratio` | decimal | 8 | `population_wiki` / `population_geonames`; empty without a Wikipedia row. |
| `wiki_rank` | decimal | 8 | Rank on the Wikipedia list of largest Arab cities; empty without a match. |
| `match_method` | text | 8 | How the GeoNames and Wikipedia rows were linked: exact name key or alias. |
| `dem` | integer | 0 | Digital elevation model height in metres (GeoNames `dem`); not the same as `elevation`, which is empty for every city and was dropped. |
| `geonames_modified` | text | 0 | Date GeoNames last modified the record. |
| `founding_raw` | text | 8 | Founding date exactly as the Wikipedia text gives it. |
| `founding_year` | decimal | 8 | Founding year as a signed integer (BCE negative, no year 0); the middle of the range when precision is not `year`, so an estimate. |
| `founding_year_min` | decimal | 8 | Earliest year the founding text allows. |
| `founding_year_max` | decimal | 8 | Latest year the founding text allows. |
| `founding_precision` | text | 8 | Precision of the founding text: year, century, half-century, decade or range. |
| `founding_approx` | text | 8 | True if the text says ~, possibly, outer estimate or or earlier. |
| `founding_era` | text | 8 | Era word found in the text (BCE or CE); CE when none is given. |
| `city_age_years` | decimal | 8 | Reference year (2026) minus `founding_year`; reliable only to the stated precision. |
| `annual_temp_mean_c` | decimal | 0 | Mean of the daily mean temperatures over 2024, in degrees C. |
| `annual_precip_mm` | decimal | 0 | Total precipitation over 2024, in mm. |
| `hottest_month` | text | 0 | Month name with the highest mean temperature. |
| `coldest_month` | text | 0 | Month name with the lowest mean temperature. |
| `wettest_month` | text | 0 | Month name with the most rain; empty for a city with no rain at all. |
| `seasonal_range_c` | decimal | 0 | Hottest monthly mean temperature minus coldest, in degrees C. |
| `rainy_days_year` | integer | 0 | Number of days in 2024 with at least 1.0 mm of precipitation. |
| `precip_class` | text | 0 | arid below 250 mm a year, semi-arid below 500 mm, moist otherwise. |

## `climate_monthly.csv` (456 rows x 14 columns)

One row per city and month (38 x 12 = 456). Built from the daily rows.

| column | type | missing | description |
|---|---|---|---|
| `geoname_id` | integer | 0 | GeoNames id of the city (the key that joins every table). |
| `city_name` | text | 0 | City name as written in GeoNames. |
| `country_code` | text | 0 | ISO-3166 alpha-2 country code. |
| `month` | integer | 0 | Month number, 1-12. |
| `month_name` | text | 0 | Month name in English. |
| `days` | integer | 0 | Number of days in the month (February 2024 = 29). |
| `temp_mean_c` | decimal | 0 | Mean of the daily mean temperatures of the month, in degrees C. |
| `tmax_mean_c` | decimal | 0 | Mean of the daily maximum temperatures of the month, in degrees C. |
| `tmin_mean_c` | decimal | 0 | Mean of the daily minimum temperatures of the month, in degrees C. |
| `tmax_peak_c` | decimal | 0 | Hottest daily maximum of the month, in degrees C. |
| `tmin_low_c` | decimal | 0 | Coldest daily minimum of the month, in degrees C. |
| `precip_total_mm` | decimal | 0 | Sum of the daily precipitation of the month, in mm. |
| `rainy_days` | integer | 0 | Days of the month with at least 1.0 mm of precipitation. |
| `diurnal_range_c` | decimal | 0 | `tmax_mean_c` minus `tmin_mean_c`, in degrees C. |

## `climate_monthly_wide.csv` (38 rows x 15 columns)

Mean monthly temperature, one row per city, 12 month columns (38 rows).

| column | type | missing | description |
|---|---|---|---|
| `geoname_id` | integer | 0 | GeoNames id of the city (the key that joins every table). |
| `city_name` | text | 0 | City name as written in GeoNames. |
| `country_code` | text | 0 | ISO-3166 alpha-2 country code. |
| `temp_jan_c` | decimal | 0 | Mean temperature in Jan 2024, degrees C. |
| `temp_feb_c` | decimal | 0 | Mean temperature in Feb 2024, degrees C. |
| `temp_mar_c` | decimal | 0 | Mean temperature in Mar 2024, degrees C. |
| `temp_apr_c` | decimal | 0 | Mean temperature in Apr 2024, degrees C. |
| `temp_may_c` | decimal | 0 | Mean temperature in May 2024, degrees C. |
| `temp_jun_c` | decimal | 0 | Mean temperature in Jun 2024, degrees C. |
| `temp_jul_c` | decimal | 0 | Mean temperature in Jul 2024, degrees C. |
| `temp_aug_c` | decimal | 0 | Mean temperature in Aug 2024, degrees C. |
| `temp_sep_c` | decimal | 0 | Mean temperature in Sep 2024, degrees C. |
| `temp_oct_c` | decimal | 0 | Mean temperature in Oct 2024, degrees C. |
| `temp_nov_c` | decimal | 0 | Mean temperature in Nov 2024, degrees C. |
| `temp_dec_c` | decimal | 0 | Mean temperature in Dec 2024, degrees C. |

## `weather_daily_dates.csv` (13,908 rows x 27 columns)

One row per city and day (38 x 366 = 13,908), with date parts and city attributes added.

| column | type | missing | description |
|---|---|---|---|
| `row_id` | text | 0 | Row label made by cleaning (CITY-#### / WEATHER-#####); traces a row back to its raw line. |
| `source_row` | integer | 0 | Line number of the row in the file it came from before cleaning. |
| `geoname_id` | integer | 0 | GeoNames id of the city (the key that joins every table). |
| `city_name` | text | 0 | City name as written in GeoNames. |
| `country_code` | text | 0 | ISO-3166 alpha-2 country code. |
| `latitude` | decimal | 0 | Latitude of the city in decimal degrees (GeoNames). |
| `longitude` | decimal | 0 | Longitude of the city in decimal degrees (GeoNames). |
| `dem` | integer | 0 | Digital elevation model height in metres (GeoNames `dem`); not the same as `elevation`, which is empty for every city and was dropped. |
| `timezone` | text | 0 | IANA time zone name from GeoNames, e.g. Africa/Cairo. |
| `population_geonames` | integer | 0 | Population from GeoNames; 0 was turned into missing during cleaning. |
| `population_wiki` | decimal | 2928 | Population on the Wikipedia list; empty if the city has no Wikipedia row. Year and city-proper/metro definition are not stated, so it is not comparable with GeoNames. |
| `match_method` | text | 2928 | How the GeoNames and Wikipedia rows were linked: exact name key or alias. |
| `temperature_2m_max` | decimal | 0 | Daily maximum air temperature at 2 m, degrees C (Open-Meteo). |
| `temperature_2m_min` | decimal | 0 | Daily minimum air temperature at 2 m, degrees C (Open-Meteo). |
| `temperature_2m_mean` | decimal | 0 | Daily mean air temperature at 2 m, degrees C (Open-Meteo). |
| `precipitation_sum` | decimal | 0 | Daily precipitation total, mm (Open-Meteo). |
| `api_latitude` | decimal | 0 | Latitude of the weather grid cell Open-Meteo used. |
| `api_longitude` | decimal | 0 | Longitude of the weather grid cell Open-Meteo used. |
| `api_utc_offset_seconds` | integer | 0 | UTC offset in seconds that the API reported (see the Morocco note in `reports/transformation_report.md`). |
| `api_elevation` | decimal | 0 | Elevation in metres of the weather grid cell. |
| `date` | text | 0 | Local calendar date (YYYY-MM-DD). |
| `year` | integer | 0 | Year of `date`. |
| `month` | integer | 0 | Month number, 1-12. |
| `month_name` | text | 0 | Month name in English. |
| `quarter` | integer | 0 | Calendar quarter of `date`, 1-4. |
| `day_of_year` | integer | 0 | Day number in the year, 1-366. |
| `season` | text | 0 | Meteorological season in the northern hemisphere (winter, spring, summer, autumn) for every city. |

## `founding_dates_parsed.csv` (46 rows x 11 columns)

One row per Wikipedia city (46), the founding text parsed into numbers; 30 of these cities are among the 38.

| column | type | missing | description |
|---|---|---|---|
| `wiki_rank` | integer | 0 | Rank on the Wikipedia list of largest Arab cities; empty without a match. |
| `city_wiki` | text | 0 | City name as written on the Wikipedia list. |
| `founding_raw` | text | 0 | Founding date exactly as the Wikipedia text gives it. |
| `founding_year_min` | integer | 0 | Earliest year the founding text allows. |
| `founding_year_max` | integer | 0 | Latest year the founding text allows. |
| `founding_year` | integer | 0 | Founding year as a signed integer (BCE negative, no year 0); the middle of the range when precision is not `year`, so an estimate. |
| `founding_precision` | text | 0 | Precision of the founding text: year, century, half-century, decade or range. |
| `founding_approx` | true/false | 0 | True if the text says ~, possibly, outer estimate or or earlier. |
| `founding_era` | text | 0 | Era word found in the text (BCE or CE); CE when none is given. |
| `founding_parse_status` | text | 0 | Result of parsing the founding text (ok = parsed). |
| `city_age_years` | integer | 0 | Reference year (2026) minus `founding_year`; reliable only to the stated precision. |
