"""Tests for the dates and transformation stage (Project 13).

Run:  python tests/test_transformation.py

  1. every founding-date text shape is parsed to the expected years (BCE, centuries, ranges, decades)
  2. accounting of a real run: rows in = rows out, months = cities x 12, February has 29 days
  3. the monthly table equals an independent calculation for one city
  4. nothing is imputed: cities without a Wikipedia match have no founding date
"""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import transformation as T          # noqa: E402

PASSED = []


def check(label, condition, detail=""):
    assert condition, f"{label}: {detail}"
    PASSED.append(label)
    print(f"PASS: {label}")


def f(raw):
    r = T.parse_founding(raw)
    return (r["founding_year_min"], r["founding_year_max"], r["founding_year"],
            r["founding_precision"], r["founding_approx"])


# 1. founding-date parsing --------------------------------------------------------------
check("plain CE year", f("968 CE") == (968, 968, 968, "year", False))
check("AD before and after", f("636 AD")[2] == 636 and f("AD 944")[2] == 944)
check("no era word means CE", f("1923")[2] == 1923)
check("BCE year is negative", f("332 BCE") == (-332, -332, -332, "year", False))
check("BC and BCE are the same", f("2335 BC")[2] == f("2335 BCE")[2] == -2335)
check("century CE", f("7th century") == (601, 700, 650, "century", False))
check("century is case-insensitive", f("10th Century")[2] == f("10th century")[2] == 950)
check("century BC", f("15th century BC") == (-1500, -1401, -1451, "century", False))
check("half century", f("first half of the 12th century CE") == (1101, 1150, 1125, "half-century", False))
check("decade", f("1760s") == (1760, 1769, 1764, "decade", False))
check("range CE", f("800–909") == (800, 909, 854, "range", False))
check("approximate range BCE with commas",
      f("~8,000–10,000 BCE") == (-10000, -8000, -9000, "range", True))
check("approximate flags", f("~500 BCE (possibly earlier)")[4] and f("1345 or earlier")[4]
      and f("~3000 BCE (outer estimate)")[4])
check("missing and garbage", T.parse_founding(None)["founding_parse_status"] == "missing"
      and T.parse_founding("unknown")["founding_parse_status"] == "unparsed")
check("city age, CE and BCE (no year 0)", T.city_age(968, 2026) == 1058 and T.city_age(-332, 2026) == 2357)

# 2. real run: accounting ---------------------------------------------------------------
R = T.run()
cities, monthly, daily, wide = R["cities"], R["monthly"], R["daily"], R["wide"]
clean_c = pd.read_csv(ROOT / "data" / "interim" / "cities_clean.csv")
clean_w = pd.read_csv(ROOT / "data" / "interim" / "weather_clean.csv")
check("cities in = cities out", len(cities) == len(clean_c))
check("daily rows in = daily rows out", len(daily) == len(clean_w))
check("monthly = cities x 12", len(monthly) == len(clean_c) * 12)
check("wide has one row per city", len(wide) == len(clean_c) and wide["geoname_id"].is_unique)
check("all 46 Wikipedia founding texts parse", (R["founding"]["founding_parse_status"] == "ok").all())
check("days per month match the 2024 calendar",
      (monthly.groupby("month")["days"].unique().map(lambda a: list(a)[0])
       == pd.Series([31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31], index=range(1, 13))).all())
check("daily dates are real dates inside 2024", daily["date"].dt.year.eq(2024).all())
check("daily date parts agree", (daily["date"].dt.month == daily["month"]).all()
      and daily.loc[daily["month"] == 7, "season"].eq("summer").all())

# 3. monthly table equals an independent calculation -----------------------------------
sub = clean_w[(clean_w["city_name"] == "Cairo") & (clean_w["time"].str[:7] == "2024-01")]
row = monthly[(monthly["city_name"] == "Cairo") & (monthly["month"] == 1)].iloc[0]
check("Cairo January mean temperature", abs(row["temp_mean_c"] - sub["temperature_2m_mean"].mean()) < 0.01)
check("Cairo January precipitation", abs(row["precip_total_mm"] - sub["precipitation_sum"].sum()) < 0.1)
check("Cairo January rainy days", row["rainy_days"] == (sub["precipitation_sum"] >= 1.0).sum())
check("annual precipitation = sum of the 12 months",
      (monthly.groupby("geoname_id")["precip_total_mm"].sum().round(1)
       - cities.set_index("geoname_id")["annual_precip_mm"]).abs().max() < 0.2)

# 4. nothing imputed --------------------------------------------------------------------
no_wiki = cities["wiki_rank"].isna()
check("no Wikipedia match -> no founding date", cities.loc[no_wiki, "founding_year"].isna().all())
check("Wikipedia match -> founding date", cities.loc[~no_wiki, "founding_year"].notna().all())
check("rank 1 is the biggest city", cities.loc[cities["pop_rank_geonames"] == 1, "city_name"].iloc[0] == "Cairo")

print(f"\n{len(PASSED)} checks passed")
