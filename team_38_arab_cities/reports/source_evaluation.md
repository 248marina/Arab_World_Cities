# Source Evaluation — Project 13: Arab World Cities Dataset

Each source is judged on four questions: **Reliability** (who owns it, can anyone edit it?), **Readability** (how easy is it to read by code?), **Cleanliness** (what defects does it contain?) and **Longevity** (will the link and the data stay the same?). The real numbers behind the "Cleanliness" rows are in `data_quality_report.md`.

| | GeoNames `cities15000` (file) | Open-Meteo archive API | Wikipedia "List of largest cities in the Arab world" (scraped) |
|---|---|---|---|
| **Role in the dataset** | Master list of cities: coordinates, population, elevation, time zone | Daily weather per city (one year) | Second population figure to compare with GeoNames |
| **Reliability** | Medium–high. Open database (CC BY 4.0) built from official sources plus community edits, so single errors are possible. | High for the service, but the values are **reanalysis model data on a grid**, not readings from a weather station. Free, no key, attribution required. | Low–medium. Anyone can edit it. Figures cite sources but come from different years and definitions (city proper or metro). |
| **Readability** | Tab-separated UTF-8 text, **no header row** (column names come from the GeoNames readme), alternate names packed in one comma-separated cell, quote characters inside names. | JSON. Daily values come as **parallel lists** (one list of dates, one list per variable) with a separate units block. Easy to parse, needs reshaping. | HTML table. Readable with `pandas.read_html` or BeautifulSoup, but cells mix number, year and footnote marker. |
| **Cleanliness** | `population = 0` used for unknown, empty elevation cells, transliterated English names, population year not stored. | Missing days appear as `null`; the grid cell can be several km from the city centre; recent days may be incomplete. | Footnote markers (`[1]`), different years per row, spellings that differ from GeoNames. |
| **Longevity** | Stable URL for many years, but the file is **overwritten regularly**. We therefore save a dated snapshot with a SHA-256 hash. | Stable documented API, but it has rate limits and could change version. We save every raw response, so later runs never call it again. | The page can be edited or restructured at any time. We save the HTML once and record the page revision in the manifest notes. |
| **Why we chose it** | Only free global city file with coordinates, elevation and IANA time zone in one table. | Free daily history for any coordinates, same variables for every city. | Gives an independent population figure so we can test which population value to trust. |

## Main risks and how the pipeline handles them

1. **GeoNames changes after we download it** → dated raw snapshot, hash in `MANIFEST.csv`, pipeline reads only the snapshot.
2. **Population mismatch between GeoNames and Wikipedia** → both values are kept side by side; the decision rule is written in the README.
3. **Weather is model data, not a station record** → stated as a limitation; the same source is used for every city so cities stay comparable.
4. **API limits or outages** → retries with growing waits, one cached JSON per city, offline re-runs.
5. **Wikipedia page edited** → one cached copy, scraper never hits the live site again.
