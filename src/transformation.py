"""Dates and transformation stage (Project 13, role 5).

Reads the cleaned tables and produces the analysis-ready tables:

  data/processed/cities_transformed.csv      one row per city (38)
  data/processed/climate_monthly.csv         one row per city x month (38 x 12)
  data/processed/climate_monthly_wide.csv    one row per city, 12 mean-temperature columns
  data/processed/weather_daily_dates.csv     daily rows (13,908) with date parts added
  data/processed/founding_dates_parsed.csv   every Wikipedia founding date, parsed
  reports/transformation_report.md           decisions, row accounting, parse table

Run:  python src/transformation.py
Nothing is imputed: a value that cannot be parsed or is not in the source stays empty.
"""
import calendar
import logging
import math
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

DEFAULTS = {
    "reference_year": 2026,            # city age is measured to this year
    "rainy_day_mm": 1.0,               # a day with at least this much rain is a rainy day
    "precip_class_mm": [250.0, 500.0],  # annual precipitation: below 1st = arid, below 2nd = semi-arid
    "size_class_bins": [0, 1_500_000, 3_000_000, float("inf")],
    "size_class_labels": ["1-1.5M", "1.5-3M", "3M+"],
}

COUNTRY_NAMES = {
    "DZ": "Algeria", "BH": "Bahrain", "KM": "Comoros", "DJ": "Djibouti", "EG": "Egypt",
    "IQ": "Iraq", "JO": "Jordan", "KW": "Kuwait", "LB": "Lebanon", "LY": "Libya",
    "MR": "Mauritania", "MA": "Morocco", "OM": "Oman", "PS": "Palestine", "QA": "Qatar",
    "SA": "Saudi Arabia", "SO": "Somalia", "SD": "Sudan", "SY": "Syria", "TN": "Tunisia",
    "AE": "United Arab Emirates", "YE": "Yemen",
}
SEASONS = {12: "winter", 1: "winter", 2: "winter", 3: "spring", 4: "spring", 5: "spring",
           6: "summer", 7: "summer", 8: "summer", 9: "autumn", 10: "autumn", 11: "autumn"}


# ----------------------------------------------------------------------------------------
# Founding dates (Wikipedia text -> signed years)
# ----------------------------------------------------------------------------------------
def _num(s):
    return int(s.replace(",", ""))


def _century_range(n, bce, half=None):
    """Century n as (min_year, max_year); BCE years are negative, there is no year 0."""
    lo, hi = (n - 1) * 100 + 1, n * 100
    if half == "first":
        hi = lo + 49
    elif half == "second":
        lo = lo + 50
    return (-hi, -lo) if bce else (lo, hi)


def parse_founding(raw):
    """Parse one founding-date text. Returns a dict; unparsable text gives status 'unparsed'.

    Years are signed (BCE negative). A century, decade or range keeps its min and max and the
    middle of them becomes `founding_year`. Era words missing -> CE.
    """
    out = {"founding_raw": raw, "founding_year_min": None, "founding_year_max": None,
           "founding_year": None, "founding_precision": None, "founding_approx": False,
           "founding_era": None, "founding_parse_status": "missing"}
    if raw is None or (isinstance(raw, float) and math.isnan(raw)) or not str(raw).strip():
        return out
    s = str(raw).strip()
    low = s.lower()
    out["founding_approx"] = bool(re.search(r"~|possibly|outer estimate|or earlier|circa|\bc\.", low))
    bce = bool(re.search(r"\b(bce|bc)\b", low))
    out["founding_era"] = "BCE" if bce else "CE"
    core = re.sub(r"\(.*?\)", " ", low)
    core = re.sub(r"or earlier", " ", core)

    m = re.search(r"(first|second) half of the (\d+)(?:st|nd|rd|th) century", core)
    if m:
        lo, hi = _century_range(int(m.group(2)), bce, m.group(1))
        prec = "half-century"
    elif (m := re.search(r"(\d+)(?:st|nd|rd|th) century", core)):
        lo, hi = _century_range(int(m.group(1)), bce)
        prec = "century"
    elif (m := re.search(r"\b(\d{3,4})s\b", core)):
        lo, hi = int(m.group(1)), int(m.group(1)) + 9
        lo, hi = (-hi, -lo) if bce else (lo, hi)
        prec = "decade"
    elif (m := re.search(r"(\d[\d,]*)\s*(?:[–—-]|to)\s*(\d[\d,]*)", core)):
        a, b = _num(m.group(1)), _num(m.group(2))
        lo, hi = (-max(a, b), -min(a, b)) if bce else (min(a, b), max(a, b))
        prec = "range"
    elif (m := re.search(r"\d[\d,]*", core)):
        y = _num(m.group(0))
        lo = hi = -y if bce else y
        prec = "year"
    else:
        out["founding_parse_status"] = "unparsed"
        return out

    out.update(founding_year_min=lo, founding_year_max=hi,
               founding_year=int(math.floor((lo + hi) / 2)),
               founding_precision=prec, founding_parse_status="ok")
    return out


def city_age(year, reference_year):
    """Years from the founding year to the reference year (no year 0: a BCE year is one longer)."""
    if year is None or pd.isna(year):
        return None
    return int(reference_year - year - (1 if year < 0 else 0))


# ----------------------------------------------------------------------------------------
# Dates and time zones
# ----------------------------------------------------------------------------------------
def add_date_parts(weather):
    """Parse `time` into a real date and add the calendar columns used by every later step."""
    w = weather.copy()
    w["date"] = pd.to_datetime(w["time"], format="%Y-%m-%d", errors="raise")
    w["year"] = w["date"].dt.year
    w["month"] = w["date"].dt.month
    w["month_name"] = w["date"].dt.month_name()
    w["quarter"] = w["date"].dt.quarter
    w["day_of_year"] = w["date"].dt.dayofyear
    w["season"] = w["month"].map(SEASONS)
    return w


def timezone_facts(tz_name, year):
    """UTC offsets read from the IANA database for the 15th of each month of `year`."""
    z = ZoneInfo(tz_name)
    offs = [datetime(year, m, 15, 12, tzinfo=z).utcoffset().total_seconds() / 3600 for m in range(1, 13)]
    return {"utc_offset_jan_h": offs[0], "utc_offset_jul_h": offs[6],
            "utc_offset_changes": len(set(offs)) > 1}


# ----------------------------------------------------------------------------------------
# Monthly climate
# ----------------------------------------------------------------------------------------
def monthly_climate(w, rainy_mm):
    """Daily -> city x month. Means are means of the daily values, never of means."""
    w = w.assign(rainy=(w["precipitation_sum"] >= rainy_mm).astype(int))
    g = w.groupby(["geoname_id", "city_name", "country_code", "month", "month_name"], sort=False)
    m = g.agg(days=("date", "count"),
              temp_mean_c=("temperature_2m_mean", "mean"),
              tmax_mean_c=("temperature_2m_max", "mean"),
              tmin_mean_c=("temperature_2m_min", "mean"),
              tmax_peak_c=("temperature_2m_max", "max"),
              tmin_low_c=("temperature_2m_min", "min"),
              precip_total_mm=("precipitation_sum", "sum"),
              rainy_days=("rainy", "sum")).reset_index()
    m["diurnal_range_c"] = m["tmax_mean_c"] - m["tmin_mean_c"]
    for c in ["temp_mean_c", "tmax_mean_c", "tmin_mean_c", "diurnal_range_c"]:
        m[c] = m[c].round(2)
    m["precip_total_mm"] = m["precip_total_mm"].round(1)
    return m.sort_values(["geoname_id", "month"]).reset_index(drop=True)


def climate_summary(w, monthly, precip_class_mm):
    """One row per city: the year in a few numbers (from daily data, months from the table)."""
    ann = w.groupby("geoname_id").agg(annual_temp_mean_c=("temperature_2m_mean", "mean"),
                                      annual_precip_mm=("precipitation_sum", "sum")).round(2)
    hot = monthly.loc[monthly.groupby("geoname_id")["temp_mean_c"].idxmax()].set_index("geoname_id")
    cold = monthly.loc[monthly.groupby("geoname_id")["temp_mean_c"].idxmin()].set_index("geoname_id")
    wet = monthly.loc[monthly.groupby("geoname_id")["precip_total_mm"].idxmax()].set_index("geoname_id")
    ann["hottest_month"] = hot["month_name"]
    ann["coldest_month"] = cold["month_name"]
    ann["wettest_month"] = wet["month_name"].where(wet["precip_total_mm"] > 0)   # no rain = no wettest month
    ann["seasonal_range_c"] = (hot["temp_mean_c"] - cold["temp_mean_c"]).round(2)
    ann["rainy_days_year"] = monthly.groupby("geoname_id")["rainy_days"].sum()
    lo, hi = precip_class_mm
    ann["precip_class"] = pd.cut(ann["annual_precip_mm"], [-1, lo, hi, float("inf")], right=False,
                                 labels=["arid", "semi-arid", "moist"]).astype(str)
    ann["annual_precip_mm"] = ann["annual_precip_mm"].round(1)
    return ann.reset_index()


# ----------------------------------------------------------------------------------------
# Cities
# ----------------------------------------------------------------------------------------
def transform_cities(cities, founding, summary, cfg):
    c = cities.copy()
    c["country_name"] = c["country_code"].map(COUNTRY_NAMES)
    c["geonames_modified"] = pd.to_datetime(c["modification_date"], format="%Y-%m-%d", errors="raise")
    c["population_millions"] = (c["population_geonames"] / 1e6).round(3)
    c["pop_rank_geonames"] = c["population_geonames"].rank(ascending=False, method="min").astype(int)
    c["size_class"] = pd.cut(c["population_geonames"], cfg["size_class_bins"], right=False,
                             labels=cfg["size_class_labels"]).astype(str)

    tz = pd.DataFrame([{"timezone": t, **timezone_facts(t, cfg["weather_year"])}
                       for t in c["timezone"].dropna().unique()])
    c = c.merge(tz, on="timezone", how="left", validate="many_to_one")

    f = founding[founding["founding_parse_status"] == "ok"].copy()
    f["city_age_years"] = f["founding_year"].map(lambda y: city_age(y, cfg["reference_year"]))
    keep = ["wiki_rank", "founding_raw", "founding_year", "founding_year_min", "founding_year_max",
            "founding_precision", "founding_approx", "founding_era", "city_age_years"]
    c = c.merge(f[keep], on="wiki_rank", how="left", validate="many_to_one")
    c = c.merge(summary, on="geoname_id", how="left", validate="one_to_one")

    cols = ["row_id", "geoname_id", "city_name", "country_code", "country_name", "latitude", "longitude",
            "timezone", "utc_offset_jan_h", "utc_offset_jul_h", "utc_offset_changes",
            "population_geonames", "population_millions", "pop_rank_geonames", "size_class",
            "population_wiki", "pop_ratio", "wiki_rank", "match_method", "dem",
            "geonames_modified",
            "founding_raw", "founding_year", "founding_year_min", "founding_year_max",
            "founding_precision", "founding_approx", "founding_era", "city_age_years",
            "annual_temp_mean_c", "annual_precip_mm", "hottest_month", "coldest_month",
            "wettest_month", "seasonal_range_c", "rainy_days_year", "precip_class"]
    return c[cols]


def wide_temperature(monthly):
    w = monthly.pivot(index=["geoname_id", "city_name", "country_code"], columns="month",
                      values="temp_mean_c")
    w.columns = [f"temp_{calendar.month_abbr[m].lower()}_c" for m in w.columns]
    return w.reset_index()


# ----------------------------------------------------------------------------------------
# Run + report
# ----------------------------------------------------------------------------------------
def md_table(df):
    df = df.fillna("")
    head = "| " + " | ".join(map(str, df.columns)) + " |\n|" + "---|" * len(df.columns)
    return head + "\n" + "\n".join("| " + " | ".join(str(v) for v in r) + " |"
                                   for r in df.itertuples(index=False))


def run(config_path=None, root=None):
    from ingestion import load_config, setup_logging
    cfg = load_config(config_path)
    setup_logging(cfg)
    base = Path(root) if root else ROOT
    t = {**DEFAULTS, **(cfg.get("transformation") or {})}
    if isinstance(t["size_class_bins"][-1], str):
        t["size_class_bins"][-1] = float("inf")
    t["weather_year"] = int(str(cfg["weather"]["start_date"])[:4])
    interim = base / cfg["paths"]["interim"]
    processed = base / cfg["paths"].get("processed", "data/processed")
    reports = base / cfg["paths"].get("reports", "reports")
    processed.mkdir(parents=True, exist_ok=True)
    reports.mkdir(parents=True, exist_ok=True)

    cities = pd.read_csv(interim / "cities_clean.csv", encoding="utf-8")
    weather = pd.read_csv(interim / "weather_clean.csv", encoding="utf-8")
    wiki = pd.read_csv(interim / "wikipedia_cities.csv", encoding="utf-8")
    logging.info("transformation input | cities %s | weather %s | wikipedia %s",
                 cities.shape, weather.shape, wiki.shape)

    # dates
    daily = add_date_parts(weather)
    bad_year = int((daily["year"] != t["weather_year"]).sum())
    days_expected = 366 if calendar.isleap(t["weather_year"]) else 365
    per_city = daily.groupby("geoname_id").size()
    complete = bool((per_city == days_expected).all())
    founding = pd.DataFrame([parse_founding(r) for r in wiki["founding_raw"]])
    founding.insert(0, "wiki_rank", wiki["wiki_rank"].values)
    founding.insert(1, "city_wiki", wiki["city_wiki"].values)
    founding["city_age_years"] = founding["founding_year"].map(lambda y: city_age(y, t["reference_year"]))

    # climate
    monthly = monthly_climate(daily, t["rainy_day_mm"])
    summary = climate_summary(daily, monthly, t["precip_class_mm"])
    wide = wide_temperature(monthly)
    out_cities = transform_cities(cities, founding, summary, t)

    # api offset vs IANA offset on the first weather day (a check, nothing is changed)
    first = daily.groupby("geoname_id").agg(city_name=("city_name", "first"), timezone=("timezone", "first"),
                                            api_h=("api_utc_offset_seconds", "first"))
    first["api_h"] = first["api_h"] / 3600
    first = first.merge(out_cities[["geoname_id", "utc_offset_jan_h"]], on="geoname_id")
    offset_mismatch = first[first["api_h"] != first["utc_offset_jan_h"]]

    # accounting
    acct = {
        "cities in / out": (len(cities), len(out_cities)),
        "daily rows in / out": (len(weather), len(daily)),
        "monthly rows": (len(monthly), cities["geoname_id"].nunique() * 12),
        "wide rows": (len(wide), cities["geoname_id"].nunique()),
        "wikipedia rows in / parsed": (len(wiki), int((founding["founding_parse_status"] == "ok").sum())),
    }
    for k, (a, b) in acct.items():
        logging.info("accounting | %s: %s / %s", k, a, b)
    assert len(out_cities) == len(cities) and len(daily) == len(weather)
    assert len(monthly) == acct["monthly rows"][1] and len(wide) == acct["wide rows"][1]
    assert bad_year == 0 and complete

    # write
    out_cities.to_csv(processed / "cities_transformed.csv", index=False, encoding="utf-8")
    monthly.to_csv(processed / "climate_monthly.csv", index=False, encoding="utf-8")
    wide.to_csv(processed / "climate_monthly_wide.csv", index=False, encoding="utf-8")
    daily.assign(date=daily["date"].dt.strftime("%Y-%m-%d")).drop(columns=["time"]).to_csv(
        processed / "weather_daily_dates.csv", index=False, encoding="utf-8")
    founding.to_csv(processed / "founding_dates_parsed.csv", index=False, encoding="utf-8")
    (reports / "transformation_report.md").write_text(
        build_report(t, acct, founding, out_cities, offset_mismatch, monthly), encoding="utf-8")
    logging.info("transformation done | %s", processed)
    return {"cities": out_cities, "monthly": monthly, "wide": wide, "daily": daily,
            "founding": founding, "offset_mismatch": offset_mismatch, "accounting": acct}


def build_report(t, acct, founding, cities, offset_mismatch, monthly):
    L = ["# Transformation report (dates and transformation stage)", "",
         f"Generated (UTC): {datetime.now(timezone.utc):%Y-%m-%d %H:%M}", "",
         "## 1. Row accounting", "", "| check | rows | expected |", "|---|---|---|"]
    L += [f"| {k} | {a} | {b} |" for k, (a, b) in acct.items()]
    L += ["", "Nothing is dropped in this stage: every city and every city-day that comes in goes out; "
          "monthly rows = cities x 12.", "",
          "## 2. Dates", "",
          "- `time` is parsed with an explicit `%Y-%m-%d` format (an invalid date raises an error, it is never coerced). "
          "Added: `date`, `year`, `month`, `month_name`, `quarter`, `day_of_year`, `season`.",
          "- Seasons are meteorological and northern-hemisphere (Dec-Feb winter, Mar-May spring, Jun-Aug summer, "
          "Sep-Nov autumn), used for every city; Mogadishu (2 degrees N) hardly has seasons, so its `season` is a label of convenience.",
          "- Every city has all 366 days of 2024 (a leap year), so February has 29 days in the monthly table.",
          f"- `geonames_modified` is `modification_date` parsed as a date. City age is measured to {t['reference_year']}.",
          "", "## 3. Founding dates (Wikipedia text to signed years)", "",
          "BCE years are negative and there is no year 0. A century, decade, half-century or range keeps `founding_year_min` and "
          "`founding_year_max`; `founding_year` is the middle of them, so **it is an estimate, not a fact, whenever "
          "`founding_precision` is not `year`**. `founding_approx` is True for `~`, \"possibly\", \"outer estimate\" and "
          "\"or earlier\". A text with no era word is read as CE. `city_age_years` is only meaningful as an order of magnitude "
          "for the approximate rows. Only the cities matched to Wikipedia have a founding date ("
          f"{int(cities['founding_year'].notna().sum())} of {len(cities)}); the others stay empty.", "",
          md_table(founding[["wiki_rank", "city_wiki", "founding_raw", "founding_year", "founding_year_min",
                             "founding_year_max", "founding_precision", "founding_approx", "city_age_years"]]), "",
          "## 4. Time zones", "",
          "`utc_offset_jan_h` and `utc_offset_jul_h` come from the IANA database (`zoneinfo`) for the 15th of January and July "
          "of the weather year; `utc_offset_changes` is True when any month differs (daylight saving or Ramadan time). "
          "The weather dates are already in each city's local time (the API was asked with `timezone=auto`), so no date is shifted.", ""]
    if len(offset_mismatch):
        L += ["The offset the API stored on the first day differs from the IANA offset for these cities. "
              "Nothing is changed (the daily dates are not affected), but whoever validates the data should know:", "",
              md_table(offset_mismatch.rename(columns={"api_h": "api_utc_offset_h",
                                                       "utc_offset_jan_h": "iana_offset_jan_h"})), ""]
    else:
        L += ["The API offset on the first day equals the IANA offset for all cities.", ""]
    L += ["## 5. Monthly climate", "",
          "One row per city x month in `data/processed/climate_monthly.csv`:", "",
          "| column | meaning |", "|---|---|",
          "| `temp_mean_c` | mean of the daily mean temperatures |",
          "| `tmax_mean_c` / `tmin_mean_c` | mean of the daily max / min |",
          "| `tmax_peak_c` / `tmin_low_c` | hottest daily max / coldest daily min of the month |",
          "| `diurnal_range_c` | `tmax_mean_c` - `tmin_mean_c` |",
          f"| `precip_total_mm` | sum of daily precipitation |",
          f"| `rainy_days` | days with at least {t['rainy_day_mm']} mm |",
          "| `days` | days in the month (must equal the calendar) |", "",
          f"City summary (`cities_transformed.csv`): `precip_class` is arid below {t['precip_class_mm'][0]:g} mm a year, "
          f"semi-arid below {t['precip_class_mm'][1]:g} mm, moist above. `wettest_month` is empty for a city with no rain at all. "
          "`climate_monthly_wide.csv` is the same mean temperature with the 12 months as columns.", "",
          "## 6. Other derived columns", "",
          "`country_name` (from the ISO code), `population_millions`, `pop_rank_geonames`, `size_class` "
          f"({', '.join(t['size_class_labels'])} by GeoNames population). Wikipedia population is never used to fill GeoNames "
          "population or the reverse: the two stay side by side with `pop_ratio`.", "",
          "## 7. What this stage does not do", "",
          "- `elevation` stays empty and `dem` is not renamed into it (cleaning decision 7).",
          "- Baghdad and Sadr City share one weather grid cell, so their monthly rows are identical.",
          "- One year (2024) is a snapshot, not a climate normal.", ""]
    return "\n".join(L)


if __name__ == "__main__":
    run()
