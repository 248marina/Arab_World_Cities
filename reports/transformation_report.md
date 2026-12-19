# Transformation report (dates and transformation stage)

Generated (UTC): 2026-12-19 19:28

## 1. Row accounting

| check | rows | expected |
|---|---|---|
| cities in / out | 38 | 38 |
| daily rows in / out | 13908 | 13908 |
| monthly rows | 456 | 456 |
| wide rows | 38 | 38 |
| wikipedia rows in / parsed | 46 | 46 |

Nothing is dropped in this stage: every city and every city-day that comes in goes out; monthly rows = cities x 12.

## 2. Dates

- `time` is parsed with an explicit `%Y-%m-%d` format (an invalid date raises an error, it is never coerced). Added: `date`, `year`, `month`, `month_name`, `quarter`, `day_of_year`, `season`.
- Seasons are meteorological and northern-hemisphere (Dec-Feb winter, Mar-May spring, Jun-Aug summer, Sep-Nov autumn), used for every city; Mogadishu (2 degrees N) hardly has seasons, so its `season` is a label of convenience.
- Every city has all 366 days of 2024 (a leap year), so February has 29 days in the monthly table.
- `geonames_modified` is `modification_date` parsed as a date. City age is measured to 2026.

## 3. Founding dates (Wikipedia text to signed years)

BCE years are negative and there is no year 0. A century, decade, half-century or range keeps `founding_year_min` and `founding_year_max`; `founding_year` is the middle of them, so **it is an estimate, not a fact, whenever `founding_precision` is not `year`**. `founding_approx` is True for `~`, "possibly", "outer estimate" and "or earlier". A text with no era word is read as CE. `city_age_years` is only meaningful as an order of magnitude for the approximate rows. Only the cities matched to Wikipedia have a founding date (30 of 38); the others stay empty.

| wiki_rank | city_wiki | founding_raw | founding_year | founding_year_min | founding_year_max | founding_precision | founding_approx | city_age_years |
|---|---|---|---|---|---|---|---|---|
| 1 | Cairo | 968 CE | 968 | 968 | 968 | year | False | 1058 |
| 2 | Baghdad | 762 CE | 762 | 762 | 762 | year | False | 1264 |
| 3 | Riyadh | 1746 CE | 1746 | 1746 | 1746 | year | False | 280 |
| 4 | Khartoum | 1824 CE | 1824 | 1824 | 1824 | year | False | 202 |
| 5 | Dubai | 1833 CE | 1833 | 1833 | 1833 | year | False | 193 |
| 6 | Alexandria | 332 BCE | -332 | -332 | -332 | year | False | 2357 |
| 7 | Amman | 7250 BCE | -7250 | -7250 | -7250 | year | False | 9275 |
| 8 | Kuwait City | 1613 CE | 1613 | 1613 | 1613 | year | False | 413 |
| 9 | Casablanca | 7th century | 650 | 601 | 700 | century | False | 1376 |
| 10 | Algiers | 944 CE | 944 | 944 | 944 | year | False | 1082 |
| 11 | Damascus | ~8,000–10,000 BCE | -9000 | -10000 | -8000 | range | True | 11025 |
| 12 | Jeddah | 522 BCE | -522 | -522 | -522 | year | False | 2547 |
| 13 | Sanaa | ~500 BCE (possibly earlier) | -500 | -500 | -500 | year | True | 2525 |
| 14 | Dammam | 1923 | 1923 | 1923 | 1923 | year | False | 103 |
| 15 | Tunis | 814 BCE | -814 | -814 | -814 | year | False | 2839 |
| 16 | Mecca | 2nd century CE | 150 | 101 | 200 | century | False | 1876 |
| 17 | Doha | 1823 CE | 1823 | 1823 | 1823 | year | False | 203 |
| 18 | Mogadishu | 10th Century | 950 | 901 | 1000 | century | False | 1076 |
| 19 | Rabat | 10th century | 950 | 901 | 1000 | century | False | 1076 |
| 20 | Aleppo | ~5,000 BCE | -5000 | -5000 | -5000 | year | True | 7025 |
| 21 | Gaza City | 15th century BC | -1451 | -1500 | -1401 | century | False | 3476 |
| 22 | Beirut | ~3000 BCE (outer estimate) | -3000 | -3000 | -3000 | year | True | 5025 |
| 23 | Abu Dhabi | 1761 CE | 1761 | 1761 | 1761 | year | False | 265 |
| 24 | Tripoli | 7th century BC | -651 | -700 | -601 | century | False | 2676 |
| 25 | Basra | 636 AD | 636 | 636 | 636 | year | False | 1390 |
| 26 | Muscat | 550 BCE | -550 | -550 | -550 | year | False | 2575 |
| 27 | Oran | AD 944 | 944 | 944 | 944 | year | False | 1082 |
| 28 | Manama | 1345 or earlier | 1345 | 1345 | 1345 | year | True | 681 |
| 29 | Mosul | ~700 BCE | -700 | -700 | -700 | year | True | 2725 |
| 30 | Medina | 9th century BC | -851 | -900 | -801 | century | False | 2876 |
| 31 | Nouakchott | 1903 | 1903 | 1903 | 1903 | year | False | 123 |
| 32 | Tangier | 10th century BCE | -951 | -1000 | -901 | century | False | 2976 |
| 33 | Hargeisa | 1860 | 1860 | 1860 | 1860 | year | False | 166 |
| 34 | Fez | 789 | 789 | 789 | 789 | year | False | 1237 |
| 35 | Agadir | 12th century | 1150 | 1101 | 1200 | century | False | 876 |
| 36 | Taiz | first half of the 12th century CE | 1125 | 1101 | 1150 | half-century | False | 901 |
| 37 | Erbil | ~2300 BCE | -2300 | -2300 | -2300 | year | True | 4325 |
| 38 | Sousse | 800–909 | 854 | 800 | 909 | range | False | 1172 |
| 39 | Kirkuk | 2335 BC | -2335 | -2335 | -2335 | year | False | 4360 |
| 40 | Marrakesh | 1070 | 1070 | 1070 | 1070 | year | False | 956 |
| 41 | Irbid | ~3,200 BCE (possibly earlier) | -3200 | -3200 | -3200 | year | True | 5225 |
| 42 | Hofuf | 1871 | 1871 | 1871 | 1871 | year | False | 155 |
| 43 | Najaf | 791 AD | 791 | 791 | 791 | year | False | 1235 |
| 44 | Al Ain | 985 CE | 985 | 985 | 985 | year | False | 1041 |
| 45 | Khamis Mushait | 1760s | 1764 | 1760 | 1769 | decade | False | 262 |
| 46 | Aden | 8th century BC | -751 | -800 | -701 | century | False | 2776 |

## 4. Time zones

`utc_offset_jan_h` and `utc_offset_jul_h` come from the IANA database (`zoneinfo`) for the 15th of January and July of the weather year; `utc_offset_changes` is True when any month differs (daylight saving or Ramadan time). The weather dates are already in each city's local time (the API was asked with `timezone=auto`), so no date is shifted.

The offset the API stored on the first day differs from the IANA offset for these cities. Nothing is changed (the daily dates are not affected), but whoever validates the data should know:

| geoname_id | city_name | timezone | api_utc_offset_h | iana_offset_jan_h |
|---|---|---|---|---|
| 2530335 | Tangier | Africa/Casablanca | 0.0 | 1.0 |
| 2537763 | Salé | Africa/Casablanca | 0.0 | 1.0 |
| 2538475 | Rabat | Africa/Casablanca | 0.0 | 1.0 |
| 2542997 | Marrakesh | Africa/Casablanca | 0.0 | 1.0 |
| 2548885 | Fes | Africa/Casablanca | 0.0 | 1.0 |
| 2553604 | Casablanca | Africa/Casablanca | 0.0 | 1.0 |

## 5. Monthly climate

One row per city x month in `data/processed/climate_monthly.csv`:

| column | meaning |
|---|---|
| `temp_mean_c` | mean of the daily mean temperatures |
| `tmax_mean_c` / `tmin_mean_c` | mean of the daily max / min |
| `tmax_peak_c` / `tmin_low_c` | hottest daily max / coldest daily min of the month |
| `diurnal_range_c` | `tmax_mean_c` - `tmin_mean_c` |
| `precip_total_mm` | sum of daily precipitation |
| `rainy_days` | days with at least 1.0 mm |
| `days` | days in the month (must equal the calendar) |

City summary (`cities_transformed.csv`): `precip_class` is arid below 250 mm a year, semi-arid below 500 mm, moist above. `wettest_month` is empty for a city with no rain at all. `climate_monthly_wide.csv` is the same mean temperature with the 12 months as columns.

## 6. Other derived columns

`country_name` (from the ISO code), `population_millions`, `pop_rank_geonames`, `size_class` (1-1.5M, 1.5-3M, 3M+ by GeoNames population). Wikipedia population is never used to fill GeoNames population or the reverse: the two stay side by side with `pop_ratio`.

## 7. What this stage does not do

- `elevation` stays empty and `dem` is not renamed into it (cleaning decision 7).
- Baghdad and Sadr City share one weather grid cell, so their monthly rows are identical.
- One year (2024) is a snapshot, not a climate normal.
