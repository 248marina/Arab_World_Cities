# Integration report

Generated (UTC): 2026-12-23 23:53

Sources joined: GeoNames cities (base table), Wikipedia city table, Open-Meteo daily weather.

## 1. Merges

Every merge uses an explicit cardinality check (`validate=`) and the row counts before and after are listed.

| merge | keys | cardinality | left rows | right rows | rows after | matched | left only | right only |
|---|---|---|---|---|---|---|---|---|
| GeoNames x Wikipedia (diagnostic, outer) | country_code + city_key | one_to_one | 40 | 46 | 60 | 26 | 14 | 20 |
| cities + match links | geoname_id | one_to_one | 40 | 30 | 40 | 30 | 10 | 0 |
| + Wikipedia columns | wiki_rank | many_to_one | 40 | 46 | 40 | 30 | 10 | not attached |
| cities + daily weather | geoname_id | one_to_many | 40 | 14640 | 14640 | 40 | 0 | 0 |

Checks:

| check | passed |
|---|---|
| a GeoNames city is linked at most once | True |
| a Wikipedia city is linked at most once | True |
| cities table: one row per GeoNames city | True |
| city_day: one row per weather day | True |
| every city has weather | True |

## 2. Fuzzy matching (inside the same country only)

Key = `country_code` + normalized city name. Cities with no exact key match were compared with the unmatched cities of the other source in the same country, in this order: (1) alias: the Wikipedia name is one of the GeoNames alternate names, (2) string similarity (`difflib.SequenceMatcher`).

- Exact key matches: 26
- Candidate pairs scored: 21
- Thresholds: accepted at 0.85 or above, manual review from 0.6 to 0.85, ignored below 0.6
- Accepted pairs: 4, needing review: 0

| geonames_name | wiki_name | country_code | method | score | status |
|---|---|---|---|---|---|
| Makkah | Mecca | SA | alias | 1.0 | accepted |
| Madinah | Medina | SA | alias | 1.0 | accepted |
| Fes | Fez | MA | alias | 1.0 | accepted |
| Basrah | Basra | IQ | alias | 1.0 | accepted |

The same table is saved as `data/interim/city_match_review.csv`.

## 3. Result of the main merge (GeoNames x Wikipedia)

| result | Exact key only | Exact + accepted fuzzy |
|---|---|---|
| Matched (both sources) | 26 | 30 |
| GeoNames only | 14 | 10 |
| Wikipedia only | 20 | 16 |

![Matched rows vs rows found in one source only](figures/fig03_merge_matched_vs_one_side.png)

## 4. Cities still unmatched

**GeoNames cities without a Wikipedia row: 10.** They stay in the final cities table with empty Wikipedia columns.

| country_code | ascii_name | population |
|---|---|---|
| EG | Giza | 4367343 |
| IQ | Al Mawsil al Jadidah | 2065597 |
| SD | Omdurman | 1849659 |
| AE | Sharjah | 1800000 |
| LB | Ra's Bayrut | 1251739 |
| EG | Shubra al Khaymah | 1240289 |
| IQ | Karbala | 1218732 |
| IQ | Sadr City | 1211849 |
| SD | Khartoum North | 1012211 |
| MA | Sale | 972299 |

**Wikipedia cities without a GeoNames city: 16.** They are not part of the final table; they are saved with a reject reason in `data/rejected/`.

| country_code | city_wiki | population_wiki |
|---|---|---|
| KW | Kuwait City | 4825000 |
| TN | Tunis | 2775000 |
| QA | Doha | 2700000 |
| PS | Gaza City | 1990000 |
| OM | Muscat | 1700000 |
| DZ | Oran | 1670000 |
| BH | Manama | 1580000 |
| SO | Hargeisa | 1401000 |
| MA | Agadir | 1300000 |
| YE | Taiz | 1276000 |
| TN | Sousse | 1200000 |
| JO | Irbid | 1090000 |
| SA | Hofuf | 1070000 |
| IQ | Najaf | 1070000 |
| AE | Al Ain | 1060000 |
| SA | Khamis Mushait | 1050000 |

Reconciliation: GeoNames 40 = 30 linked + 10 without Wikipedia row. Wikipedia 46 = 30 linked + 16 unmatched.

## 5. Population: GeoNames vs Wikipedia (matched cities)

Both columns are kept (`population_geonames`, `population_wiki`). The sources use different definitions (city proper vs metropolitan area), so neither overwrites the other.

- Matched cities compared: 30
- Median ratio Wikipedia / GeoNames: 1.27
- Cities where the two differ by more than 2x (or less than half): 5

| city_name | country_code | population_geonames | population_wiki | pop_ratio |
|---|---|---|---|---|
| Cairo | EG | 9606916 | 23200000.0 | 2.41 |
| Khartoum | SD | 1974647 | 7400000.0 | 3.75 |
| Damascus | SY | 1569394 | 4050000.0 | 2.58 |
| Amman | JO | 1275857 | 6300000.0 | 4.94 |
| Dammam | SA | 1252523 | 3000000.0 | 2.4 |

## 6. Output files

| output | rows | columns | grain |
|---|---|---|---|
| data/interim/cities_integrated.csv | 40 | 26 | one row per city |
| data/interim/weather_daily_with_cities.csv | 14640 | 21 | one row per city and day |
| data/interim/city_match_review.csv | 4 | 8 | one row per fuzzy pair |
| data/rejected/wikipedia_unmatched.csv | 16 | 19 | one row per unmatched Wikipedia city |
