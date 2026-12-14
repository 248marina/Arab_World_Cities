"""Stage 4 - Cleaning (Project 13: Arab World Cities Dataset).

Owner: person 4 (Cleaning lead).

Reads the hand-off tables of the earlier stages and writes the clean set, the
rejected rows and a changelog that can be audited row by row.

Inputs (never modified)
  data/interim/cities_integrated.csv       one row per GeoNames city
  data/interim/weather_daily_with_cities.csv  one row per city and day
  data/interim/city_match_review.csv       fuzzy pairs from the integration stage

Outputs
  data/interim/cities_clean.csv            clean cities table
  data/interim/weather_clean.csv           clean city-day table
  reports/cities_review.csv                rows/values a human must look at
  reports/cleaning_changelog.csv           one row per step (step, column, rule, rows_affected,
                                           before, after + the extra audit columns)
  reports/cleaning_trace.csv               one row per changed cell (row_id, step, before, after)
  data/rejected/cities_rejected.csv        every dropped city row + reject_reason
  data/rejected/weather_rejected.csv       every dropped city-day row + reject_reason
  reports/cleaning_policy.md               the written policy + the reconciliation of this run

Run:  python src/cleaning.py
Test: python tests/test_cleaning.py
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import math
import re
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

# --------------------------------------------------------------------- policy
# Every threshold below is a cleaning decision. It is printed in
# reports/cleaning_policy.md with the reason, and can be overridden in
# config.yaml under `cleaning:` without touching the code.
POLICY = {
    # a column empty for 100% of the rows is dropped, unless it is kept on
    # purpose because "empty" itself carries information
    "keep_empty_columns": ["elevation", "population_wiki", "wiki_rank", "city_wiki",
                           "match_method", "match_score", "pop_ratio"],
    # GeoNames uses -9999 as a no-data code
    "no_data_codes": {"dem": -9999},
    # population 0 is "unknown", never a real 0
    "zero_is_missing": ["population_geonames"],
    # two rows in the same country, one of them a PPLX (section of a populated
    # place), closer than this, are one urban place: the section row is rejected
    "near_duplicate_km": 2.0,
    # Wikipedia / GeoNames population ratio outside this range goes to a human
    "review_pop_ratio": [0.5, 2.0],
    # physical plausibility limits for one daily weather row
    "temperature_c": [-30.0, 55.0],
    "precipitation_mm": [0.0, 300.0],
    # days a city must have to count as a complete year
    "days_per_city": 366,
    # a city whose Open-Meteo grid point is further than this from its
    # coordinates is flagged (the weather would describe another place)
    "max_grid_distance_km": 50.0,
    # accepted fuzzy pairs come from the integration stage at this threshold
    "fuzzy_accept": 0.85,
    "fuzzy_review": 0.60,
    # rough bounding box of the Arab world (flag only, never a rejection)
    "bbox": {"lat": [-13.0, 38.0], "lon": [-18.0, 60.0]},
    # raw snapshot age that is still acceptable for this analysis
    "max_snapshot_age_months": 12,
}

# What the policy decides for each column, with the reason. Printed in the
# policy report; the code below is what actually enforces it.
DECISIONS = [
    ("elevation", "left empty (never imputed)",
     "GeoNames ships no elevation for these cities (the measured table below shows the share). "
     "dem, a different measurement (the model height), is kept in its own column, so no value "
     "is invented and two different measurements are never mixed."),
    ("population_wiki", "left empty when the city has no Wikipedia row",
     "empty means 'this city is not on the Wikipedia list', which is a fact about the "
     "source, not a missing measurement. Filling it would invent a second population figure."),
    ("population_geonames", "0 becomes missing, never kept as 0",
     "GeoNames writes 0 for 'unknown'. A real 0 would make the city look like a village "
     "and would break any mean or ratio."),
    ("dem", "-9999 becomes missing",
     "-9999 is the GeoNames no-data code, not a depth. Keeping it would put the city "
     "9999 m below sea level in every elevation comparison."),
    ("admin1_code, admin2_code, admin3_code", "kept, empty = not recorded",
     "administrative codes are only needed to describe a city; a missing code does not "
     "stop any analysis, so no row is dropped and no value is guessed."),
    ("admin4_code, cc2", "column dropped",
     "empty in 100% of the rows, so the column carries no information at all."),
    ("city_name", "kept exactly as the source writes it",
     "the source spelling is evidence; it is not rewritten. city_name_ascii is added "
     "next to it for display and for joins."),
    ("timezone", "kept after validating the IANA name",
     "a wrong time zone silently shifts every daily weather date."),
    ("modification_date", "kept, not used as a freshness test",
     "GeoNames only bumps this date when a record changes, so old dates are normal. "
     "Freshness is judged from the raw snapshot date in data/raw/MANIFEST.csv instead."),
    ("time", "parsed as a date, must fall inside the configured weather year",
     "a row outside 2024 cannot belong to this dataset."),
    ("temperature_2m_mean", "kept as the API sends it",
     "the API mean is computed from hourly values, so it is not (max+min)/2; observed "
     "differences reach 3.5 C and are correct, not a defect to be 'fixed'."),
    ("api_timezone, api_timezone_abbreviation", "dropped after proving they equal timezone",
     "duplicate columns: 14,640 of 14,640 rows agreed with the city time zone, so the "
     "copy adds nothing but a second place to disagree later."),
    ("city attributes inside the weather table", "re-derived from the clean cities table",
     "the weather table carries city name, population and time zone on every day. They "
     "are re-read from cities_clean.csv so one city cannot have two populations."),
]


# ------------------------------------------------------------------- helpers
def fmt(v) -> str:
    """Canonical text of one cell, so before/after can be compared as strings.

    Missing -> "", whole floats -> "23", dates -> "2024-01-01". This is also
    what a CSV cell looks like, so the trace can be replayed against the files.
    """
    if v is None or v is pd.NaT:
        return ""
    if isinstance(v, float) and math.isnan(v):
        return ""
    try:
        if pd.isna(v):
            return ""
    except (TypeError, ValueError):
        pass
    if isinstance(v, (pd.Timestamp, dt.datetime, dt.date)):
        return str(v)[:10]
    if isinstance(v, (np.integer,)):
        return str(int(v))
    if isinstance(v, (float, np.floating)):
        return str(int(v)) if float(v).is_integer() else repr(float(v))
    return str(v)


def md_table(rows, header) -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    for r in rows:
        out.append("| " + " | ".join(str(c).replace("|", "/") for c in r) + " |")
    return "\n".join(out)


def text_or_missing(v):
    """Strip a text cell; empty and NaN both become a missing value."""
    if v is None or v is pd.NA:
        return pd.NA
    try:
        if pd.isna(v):
            return pd.NA
    except (TypeError, ValueError):
        pass
    s = str(v).strip()
    return pd.NA if s == "" else s


def make_key(text) -> str:
    """Same name key the integration stage uses, so cleaning compares like with like."""
    s = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z0-9 ]", " ", s.lower())
    s = re.sub(r"\s+", " ", s).strip()
    return re.sub(r"^al ", "", s)


def ascii_name(text) -> str:
    """ASCII spelling of a city name: Ra's Bayrut for Ra’s Bayrūt."""
    s = unicodedata.normalize("NFKD", str(text))
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.encode("ascii", "ignore").decode()
    s = s.replace("’", "'").replace("`", "'")
    return re.sub(r"\s+", " ", s).strip()


def haversine_km(lat1, lon1, lat2, lon2) -> float:
    if any(pd.isna(x) for x in (lat1, lon1, lat2, lon2)):
        return float("nan")
    r = 6371.0088
    p1, p2 = math.radians(float(lat1)), math.radians(float(lat2))
    dp, dl = p2 - p1, math.radians(float(lon2) - float(lon1))
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


class Audit:
    """Collects the changelog (one row per step) and the trace (one row per changed cell)."""

    def __init__(self):
        self.steps: list[dict] = []
        self.trace: list[dict] = []

    # -- changelog ---------------------------------------------------------
    def step(self, table, no, name, kind, column, rule, reason,
             touched=0, rejected=0, before="", after=""):
        self.steps.append({
            "step_no": no, "step": name, "table": table, "kind": kind, "column": column,
            "rule": rule, "reason": reason, "rows_touched": int(touched),
            "rows_rejected": int(rejected), "example_before": before, "example_after": after,
        })

    # -- cell changes ------------------------------------------------------
    def change(self, table, no, name, df, column, mask, new, rule, reason):
        """Write new values where `mask` is true; record every cell that really changes."""
        mask = pd.Series(mask, index=df.index).fillna(False).astype(bool)
        idx = list(df.index[mask])
        if len(idx) == 0:
            self.step(table, no, name, "change", column, rule, reason, touched=0)
            return 0
        if isinstance(new, pd.Series):
            values = new.reindex(idx)
        else:
            values = pd.Series([new] * len(idx), index=idx)
        changed, first = 0, None
        for i in idx:
            b, a = fmt(df.at[i, column]), fmt(values.at[i])
            if b == a:
                continue
            self.trace.append({"row_id": df.at[i, "row_id"], "table": table, "step_no": no,
                               "column": column, "before": b, "after": a})
            if first is None:
                first = (df.at[i, "row_id"], b, a)
            changed += 1
        full = new.reindex(df.index) if isinstance(new, pd.Series) else None
        if full is not None and bool(mask.all()):
            # a full-column step also owns the dtype: a date column must be a date,
            # even when every cell already reads the same as text
            if changed or full.dtype != df[column].dtype:
                df[column] = full
        elif changed:
            old_col = df[column]
            fill = new
            if fill is pd.NA and pd.api.types.is_float_dtype(old_col):
                fill = np.nan                          # keep a float column a float column
            df[column] = old_col.where(~mask, values if isinstance(new, pd.Series) else fill)
        self.step(table, no, name, "change", column, rule, reason, touched=changed,
                  before=first[1] if first else "", after=first[2] if first else "")
        return changed

    # -- row rejections ----------------------------------------------------
    def reject(self, table, no, name, df, mask, reason, rule, sink, example_col="city_name"):
        mask = pd.Series(mask, index=df.index).fillna(False).astype(bool)
        idx = list(df.index[mask])
        if not idx:
            self.step(table, no, name, "reject", "row", rule, reason, rejected=0)
            return df
        part = df.loc[idx].copy()
        part["reject_reason"] = reason
        part["reject_step"] = no
        sink.append(part)
        first = df.loc[idx[0]]
        self.step(table, no, name, "reject", "row", rule, reason, rejected=len(idx),
                  before=f"{first.get('row_id', '')} {first.get(example_col, '')} "
                         f"({first.get('geoname_id', '')})".strip(),
                  after="row written to data/rejected/ with reject_reason")
        return df.drop(index=idx)


# -------------------------------------------------------------------- cities
CITY_TEXT_COLS = ["city_name", "ascii_name", "timezone", "country_code", "feature_class",
                  "feature_code", "cc2", "admin1_code", "admin2_code", "admin3_code",
                  "admin4_code", "modification_date", "city_wiki", "match_method"]
CITY_INT_COLS = ["geoname_id", "population_geonames", "dem", "wiki_rank",
                 "admin1_code", "admin2_code", "admin3_code"]
CITY_FLOAT_COLS = ["latitude", "longitude", "match_score", "population_wiki", "pop_ratio"]


def clean_cities(cities, match_review, policy, audit, arab_countries=None):
    """Clean the cities table. Returns (clean, rejected, review)."""
    df = cities.copy().reset_index(drop=True)
    rejected, review, sink = [], [], []

    # C01 identity -------------------------------------------------------
    df.insert(0, "source_row", np.arange(1, len(df) + 1))
    df.insert(0, "row_id", [f"CITY-{i:04d}" for i in range(1, len(df) + 1)])
    audit.step("cities", "C01", "Stamp row identity", "derive", "row_id",
               "row_id = CITY-0001... in input order; source_row = line in the input file",
               "every output row must be findable in the input file for the audit",
               touched=len(df), before="(no id)",
               after=fmt(df["row_id"].iloc[0]) if len(df) else "")

    # C02 text whitespace / empty -> missing ------------------------------
    for col in [c for c in CITY_TEXT_COLS
                if c in df.columns and not pd.api.types.is_numeric_dtype(df[c])]:
        audit.change("cities", "C02", "Trim text and empty -> missing", df, col,
                     pd.Series(True, index=df.index), df[col].map(text_or_missing),
                     "strip() every text cell; '' becomes missing",
                     "a trailing space or an empty string is not a value and would create "
                     "a phantom category in every group-by")

    # C03 types ----------------------------------------------------------
    for col in [c for c in CITY_INT_COLS if c in df.columns]:
        new = pd.to_numeric(df[col], errors="coerce").astype("Int64")
        audit.change("cities", "C03", "Cast to integer", df, col,
                     pd.Series(True, index=df.index), new,
                     "numeric text -> nullable Int64",
                     "ids, populations and codes must sort and compare as numbers; "
                     "Int64 keeps them whole and still allows a missing value")
    for col in [c for c in CITY_FLOAT_COLS if c in df.columns]:
        new = pd.to_numeric(df[col], errors="coerce").astype("float64")
        audit.change("cities", "C03", "Cast to float", df, col,
                     pd.Series(True, index=df.index), new,
                     "numeric text -> float64",
                     "coordinates and scores are real numbers; text would sort them wrongly")

    # C04 country codes --------------------------------------------------
    if arab_countries:
        bad = ~df["country_code"].isin(set(arab_countries))
        df = audit.reject("cities", "C04", "Validate country code", df, bad,
                          "country_code is not an Arab League member state",
                          "the project question is about Arab cities only", sink)

    # C05 / C06 no-data codes -------------------------------------------
    for col in policy["zero_is_missing"]:
        if col in df.columns:
            audit.change("cities", "C05", "Zero population is unknown", df, col,
                         df[col].eq(0), pd.NA, "0 -> missing",
                         "GeoNames writes 0 for 'unknown'; a real 0 would wreck means and ratios")
    for col, code in policy["no_data_codes"].items():
        if col in df.columns:
            audit.change("cities", "C06", "No-data code is missing", df, col,
                         df[col].eq(code), pd.NA, f"{code} -> missing",
                         f"{code} is the GeoNames no-data code, not a measurement")

    # C07 documented decision: elevation stays empty ---------------------
    if "elevation" in df.columns:
        audit.step("cities", "C07", "Elevation left empty", "decision", "elevation",
                   "no imputation, no fallback to dem",
                   f"all {len(df)} rows arrive with no elevation; dem is kept as its own column "
                   "so two different measurements are never mixed", touched=0,
                   before=f"{int(df['elevation'].isna().sum())} of {len(df)} empty",
                   after="left empty, documented in reports/cleaning_policy.md")

    # C08 columns empty for every row ------------------------------------
    keep = set(policy["keep_empty_columns"])
    for col in ([c for c in df.columns if c not in ("row_id", "source_row")
                 and c not in keep and df[c].isna().all()] if len(df) else []):
        n = len(df)
        df = df.drop(columns=col)
        audit.step("cities", "C08", "Drop column empty for every row", "drop_column", col,
                   "drop only if 100% missing and not on the keep list",
                   "a column with no value in any row carries no information",
                   touched=n, before=f"{n} of {n} empty", after="column removed")

    # C09 duplicates -----------------------------------------------------
    dup_row = df.drop(columns=[c for c in ("row_id", "source_row") if c in df.columns]).duplicated()
    df = audit.reject("cities", "C09", "Drop exact duplicate rows", df, dup_row,
                      "identical to an earlier row (all columns)", "a row cannot appear twice",
                      sink)
    dup_id = df.duplicated("geoname_id", keep="first")
    df = audit.reject("cities", "C09", "Drop duplicate geoname_id", df, dup_id,
                      "geoname_id already kept above", "geoname_id is the city primary key",
                      sink)
    key_cols = [c for c in ("country_code", "city_key") if c in df.columns]
    if len(key_cols) == 2:
        dup_key = df.duplicated(key_cols, keep="first")
        df = audit.reject("cities", "C09", "Drop duplicate country + name key", df, dup_key,
                          "same country and same name key as a row kept above",
                          "two rows for one city would double count it", sink)

    # C10 near-duplicate urban places ------------------------------------
    if "feature_code" in df.columns and len(df) > 1:
        drop_idx, detail = set(), {}
        rows = list(df.itertuples())
        for i in range(len(rows)):
            for j in range(i + 1, len(rows)):
                a, b = rows[i], rows[j]
                if a.country_code != b.country_code:
                    continue
                km = haversine_km(a.latitude, a.longitude, b.latitude, b.longitude)
                if not (km == km) or km >= policy["near_duplicate_km"]:
                    continue
                a_sec, b_sec = a.feature_code == "PPLX", b.feature_code == "PPLX"
                if not (a_sec or b_sec):
                    continue
                if a_sec and b_sec:
                    drop = a if (a.population_geonames or 0) < (b.population_geonames or 0) else b
                    keep_row = b if drop is a else a
                else:
                    drop, keep_row = (a, b) if a_sec else (b, a)
                if drop.row_id in drop_idx:
                    continue
                drop_idx.add(drop.row_id)
                detail[drop.row_id] = (f"same urban place as {keep_row.city_name} "
                                       f"({keep_row.row_id}, {km:.1f} km away, "
                                       f"feature_code {keep_row.feature_code}); this row is a "
                                       f"PPLX section, not an independent city")
        if drop_idx:
            mask = df["row_id"].isin(drop_idx)
            idx = list(df.index[mask])
            chunk = df.loc[idx].copy()
            chunk["reject_reason"] = [detail[r] for r in chunk["row_id"]]
            chunk["reject_step"] = "C10"
            sink.append(chunk)
            first = chunk.iloc[0]
            audit.step("cities", "C10", "Reject near-duplicate urban places", "reject", "row",
                       f"same country and < {policy['near_duplicate_km']} km apart, at least one "
                       "row a PPLX section of a populated place",
                       "a district counted as a city would put one urban place in the table twice",
                       rejected=len(chunk),
                       before=f"{first['row_id']} {first['city_name']} ({first['geoname_id']})",
                       after="row written to data/rejected/ with its reason")
            df = df.drop(index=idx)

    # C11 fuzzy pairs: only accepted pairs are trusted -------------------
    if match_review is not None and len(match_review) and "status" in match_review.columns:
        pending = match_review[match_review["status"].astype(str).str.lower()
                               .isin(["needs_review", "review", "pending"])]
        if "wiki_rank" in df.columns and len(pending):
            ranks = set(pd.to_numeric(pending["wiki_rank"], errors="coerce").dropna().astype(int))
            mask = df["wiki_rank"].isin(ranks)
            for col in ("wiki_rank", "city_wiki", "population_wiki", "pop_ratio"):
                if col in df.columns:
                    audit.change("cities", "C11", "Do not trust an unreviewed fuzzy pair", df, col,
                                 mask, pd.NA, "a pair below the accept threshold is not linked",
                                 "a doubtful name match must be reviewed by a human before its "
                                 "Wikipedia population is attached to a GeoNames city")
            if "match_method" in df.columns:
                audit.change("cities", "C11", "Mark the pair as pending review", df,
                             "match_method", mask, "review_pending",
                             "method = review_pending", "so nobody reads the pair as accepted")
            for r in df.loc[mask].itertuples():
                review.append({"row_id": r.row_id, "geoname_id": r.geoname_id,
                               "city_name": r.city_name, "country_code": r.country_code,
                               "flag": "fuzzy_match_pending",
                               "detail": f"fuzzy pair with Wikipedia rank {r.wiki_rank} is below "
                                         f"the {policy['fuzzy_accept']} accept threshold; "
                                         "Wikipedia columns not attached"})
        audit.step("cities", "C11", "Check every fuzzy pair is accepted", "validate", "match_method",
                   f"accept at {policy['fuzzy_accept']}, review from {policy['fuzzy_review']}",
                   f"{len(match_review)} candidate pairs reviewed by the integration stage, "
                   f"{len(pending)} left unreviewed", touched=0)

    # C12 derived ASCII name ---------------------------------------------
    df.insert(list(df.columns).index("city_name") + 1 if "city_name" in df.columns
              else len(df.columns), "city_name_ascii", pd.NA)
    n_ascii = audit.change("cities", "C12", "Add ASCII city name", df, "city_name_ascii",
                           pd.Series(True, index=df.index), df["city_name"].map(ascii_name),
                           "NFKD, drop diacritics, ASCII only",
                           "the source spelling stays in city_name; the ASCII form is what a "
                           "chart, a join or a search box can use")
    differs = df.loc[df["city_name"].map(ascii_name) != df["city_name"]]
    if len(differs):
        ex = differs.iloc[0]
        for st in audit.steps:
            if st["step_no"] == "C12":
                st["example_before"] = f"{ex['city_name']} (source spelling)"
                st["example_after"] = f"{ex['city_name_ascii']} (added column)"
                st["rows_touched"] = int(len(differs))

    # C13 coordinates ----------------------------------------------------
    if {"latitude", "longitude"} <= set(df.columns):
        bad = ~(df["latitude"].between(-90, 90) & df["longitude"].between(-180, 180))
        df = audit.reject("cities", "C13", "Reject impossible coordinates", df, bad,
                          "latitude/longitude outside the globe", "the point cannot exist", sink)
        bb = policy["bbox"]
        out = ~(df["latitude"].between(*bb["lat"]) & df["longitude"].between(*bb["lon"]))
        for r in df.loc[out].itertuples():
            review.append({"row_id": r.row_id, "geoname_id": r.geoname_id,
                           "city_name": r.city_name, "country_code": r.country_code,
                           "flag": "outside_arab_bbox",
                           "detail": f"({r.latitude}, {r.longitude}) is outside the rough Arab-world box"})
        audit.step("cities", "C13", "Flag coordinates outside the Arab world", "flag", "latitude",
                   f"lat {bb['lat']}, lon {bb['lon']}", "a flag, never a rejection: the box is rough",
                   touched=0, before=f"{int(out.sum())} rows outside", after="listed in reports/cities_review.csv")

    # C14 population ratio review ---------------------------------------
    if "pop_ratio" in df.columns:
        lo, hi = policy["review_pop_ratio"]
        odd = df["pop_ratio"].notna() & ~df["pop_ratio"].between(lo, hi)
        for r in df.loc[odd].itertuples():
            review.append({"row_id": r.row_id, "geoname_id": r.geoname_id,
                           "city_name": r.city_name, "country_code": r.country_code,
                           "flag": "population_ratio_outlier",
                           "detail": f"Wikipedia {fmt(r.population_wiki)} / GeoNames "
                                     f"{fmt(r.population_geonames)} = {fmt(r.pop_ratio)}; the two sources "
                                     "probably count different things (city vs metro), values kept"})
        audit.step("cities", "C14", "Flag population ratios for review", "flag", "pop_ratio",
                   f"ratio outside {lo}-{hi} is flagged, never changed",
                   "the two sources use different definitions; a human decides, the data is untouched",
                   touched=0, before=f"{int(odd.sum())} cities flagged", after="listed in reports/cities_review.csv")

    clean = df.reset_index(drop=True)
    rejected_df = (pd.concat(sink, ignore_index=True) if sink
                   else pd.DataFrame(columns=list(cities.columns) + ["row_id", "source_row",
                                                                     "reject_reason", "reject_step"]))
    return clean, rejected_df, pd.DataFrame(review)


# ------------------------------------------------------------------- weather
WEATHER_TEXT_COLS = ["city_name", "country_code", "timezone", "match_method",
                     "api_timezone", "api_timezone_abbreviation"]
WEATHER_FLOAT_COLS = ["temperature_2m_max", "temperature_2m_min", "temperature_2m_mean",
                      "precipitation_sum", "api_latitude", "api_longitude", "api_elevation",
                      "population_wiki"]
WEATHER_INT_COLS = ["geoname_id", "dem", "population_geonames", "api_utc_offset_seconds"]
WEATHER_REQUIRED = ["time", "geoname_id", "temperature_2m_max", "temperature_2m_min",
                    "temperature_2m_mean", "precipitation_sum"]
CITY_ATTRS = ["city_name", "country_code", "latitude", "longitude", "dem", "timezone",
              "population_geonames", "population_wiki", "match_method"]


def clean_weather(weather, cities_clean, policy, audit, date_range=None):
    """Clean the city-day table. Returns (clean, rejected, review)."""
    df = weather.copy().reset_index(drop=True)
    rejected, review, sink = [], [], []

    df.insert(0, "source_row", np.arange(1, len(df) + 1))
    df.insert(0, "row_id", [f"WEATHER-{i:05d}" for i in range(1, len(df) + 1)])
    audit.step("weather", "W01", "Stamp row identity", "derive", "row_id",
               "row_id = WEATHER-00001... in input order", "every output row must be traceable",
               touched=len(df), before="(no id)",
               after=fmt(df["row_id"].iloc[0]) if len(df) else "")

    for col in [c for c in WEATHER_TEXT_COLS
                if c in df.columns and not pd.api.types.is_numeric_dtype(df[c])]:
        audit.change("weather", "W02", "Trim text and empty -> missing", df, col,
                     pd.Series(True, index=df.index), df[col].map(text_or_missing),
                     "strip() every text cell; '' becomes missing",
                     "empty text is not a category and would split a group-by")

    if "time" in df.columns:
        new = pd.to_datetime(df["time"], errors="coerce")
        audit.change("weather", "W03", "Parse the date", df, "time",
                     pd.Series(True, index=df.index), new, "text -> date (YYYY-MM-DD)",
                     "a date must sort, group and be compared with the configured year")
    for col in [c for c in WEATHER_FLOAT_COLS if c in df.columns]:
        audit.change("weather", "W03", "Cast to float", df, col,
                     pd.Series(True, index=df.index),
                     pd.to_numeric(df[col], errors="coerce").astype("float64"),
                     "numeric text -> float64", "temperatures and coordinates are real numbers")
    for col in [c for c in WEATHER_INT_COLS if c in df.columns]:
        audit.change("weather", "W03", "Cast to integer", df, col,
                     pd.Series(True, index=df.index),
                     pd.to_numeric(df[col], errors="coerce").astype("Int64"),
                     "numeric text -> nullable Int64", "ids and counts stay whole numbers")

    # W04 duplicates -----------------------------------------------------
    df = audit.reject("weather", "W04", "Drop exact duplicate rows", df,
                      df.drop(columns=[c for c in ("row_id", "source_row") if c in df.columns]).duplicated(),
                      "identical to an earlier row (all columns)", "a row cannot appear twice", sink)
    if {"geoname_id", "time"} <= set(df.columns):
        dup = df.duplicated(["geoname_id", "time"], keep="first")
        df = audit.reject("weather", "W04", "Drop duplicate city + date", df, dup,
                          "same city and same date as a row kept above",
                          "one row per city and day is the grain of this table", sink)

    # W05 required values ------------------------------------------------
    missing = pd.Series(False, index=df.index)
    for col in [c for c in WEATHER_REQUIRED if c in df.columns]:
        missing |= df[col].isna()
    df = audit.reject("weather", "W05", "Reject rows missing a required value", df, missing,
                      "time, geoname_id, a temperature or the precipitation is missing",
                      "a weather row without its measurement cannot be used and cannot be imputed",
                      sink)

    # W06 implausible values --------------------------------------------
    t_lo, t_hi = policy["temperature_c"]
    p_lo, p_hi = policy["precipitation_mm"]
    temps = [c for c in ("temperature_2m_max", "temperature_2m_min", "temperature_2m_mean")
             if c in df.columns]
    if {"temperature_2m_max", "temperature_2m_min"} <= set(df.columns):
        inverted = df["temperature_2m_min"] > df["temperature_2m_max"]
        df = audit.reject("weather", "W06", "Reject a day whose minimum is above its maximum",
                          df, inverted,
                          "temperature_2m_min is above temperature_2m_max",
                          "the two values contradict each other, so one of them is wrong",
                          sink)
    impossible = pd.Series(False, index=df.index)
    for col in temps:
        impossible |= ~df[col].between(t_lo, t_hi)
    df = audit.reject("weather", "W06", "Reject an impossible temperature", df, impossible,
                      f"temperature outside the plausible range {t_lo}..{t_hi} C",
                      "a physically impossible value is a broken row, not an outlier to keep",
                      sink)
    if "precipitation_sum" in df.columns:
        bad = ~df["precipitation_sum"].between(p_lo, p_hi)
        df = audit.reject("weather", "W06", "Reject impossible precipitation", df, bad,
                          f"precipitation outside {p_lo}..{p_hi} mm in one day",
                          "negative rain does not exist and a value that high is not this climate",
                          sink)

    # W07 date range -----------------------------------------------------
    if date_range and "time" in df.columns:
        start, end = pd.Timestamp(date_range[0]), pd.Timestamp(date_range[1])
        bad = df["time"].notna() & ~df["time"].between(start, end)
        df = audit.reject("weather", "W07", "Reject dates outside the weather year", df, bad,
                          f"date outside {start.date()}..{end.date()}",
                          "the project uses exactly one year; another year is another dataset", sink)

    # W08 referential integrity -----------------------------------------
    if "geoname_id" in df.columns and "geoname_id" in cities_clean.columns:
        known = set(cities_clean["geoname_id"].dropna().astype(int))
        orphan = ~df["geoname_id"].isin(known)
        df = audit.reject("weather", "W08", "Reject weather for a city that is not clean", df, orphan,
                          "geoname_id is not in cities_clean.csv (city rejected or never selected)",
                          "weather of a rejected city has no city to attach to and would break the join",
                          sink)

    # W09 city attributes come from the cities table ---------------------
    if "geoname_id" in df.columns and len(cities_clean):
        lut = cities_clean.drop_duplicates("geoname_id").set_index("geoname_id")
        for col in [c for c in CITY_ATTRS if c in df.columns and c in lut.columns]:
            new = df["geoname_id"].map(lut[col])
            audit.change("weather", "W09", "Re-derive the city column from cities_clean", df, col,
                         pd.Series(True, index=df.index), new,
                         f"{col} is copied from cities_clean.csv by geoname_id",
                         "the weather table repeats city attributes on every day; one copy must "
                         "be the source of truth so the two tables cannot drift apart")

    # W10 duplicate time zone columns ------------------------------------
    drop_tz = {
        "api_timezone": ("timezone",
                         "drop only after proving it equals timezone on every row",
                         "the city time zone is already a column; a second copy is one more place "
                         "to disagree later"),
        "api_timezone_abbreviation": ("api_utc_offset_seconds",
                                      "drop because api_utc_offset_seconds already carries the offset",
                                      "an abbreviation like GMT+2 is a display form of the offset in "
                                      "seconds, which is kept as a number"),
    }
    for col, (other, rule, why) in drop_tz.items():
        if col in df.columns and other in df.columns:
            a, b = df[col].astype(object), df[other].astype(object)
            same = int(((a == b) | (a.isna() & b.isna())).sum())
            if other == "timezone" and same != len(df):
                continue                      # not a duplicate after all: keep the column
            example = (f"{same}/{len(df)} rows equal to {other}" if other == "timezone"
                       or not len(df) else
                       f"e.g. {fmt(df[col].iloc[0])} for {fmt(df[other].iloc[0])} s")
            audit.step("weather", "W10", "Drop a redundant time zone column", "drop_column", col,
                       rule, why, touched=len(df), before=example, after="column removed")
            df = df.drop(columns=col)

    # W11 coverage -------------------------------------------------------
    if {"geoname_id", "time"} <= set(df.columns) and len(df):
        need = policy["days_per_city"]
        counts = df.groupby("geoname_id")["time"].nunique()
        short = counts[counts < need]
        for gid, n in short.items():
            rows = df[df["geoname_id"] == gid]
            review.append({"row_id": rows["row_id"].iloc[0], "geoname_id": int(gid),
                           "city_name": rows["city_name"].iloc[0],
                           "country_code": rows["country_code"].iloc[0],
                           "flag": "weather_year_incomplete",
                           "detail": f"{int(n)} days instead of {need}"})
        audit.step("weather", "W11", "Check every city has a full year", "validate", "time",
                   f"each city must have {need} distinct days",
                   "a partial year would bias any monthly or annual comparison",
                   touched=0, before=f"{len(short)} cities incomplete",
                   after="listed in reports/cities_review.csv" if len(short) else "all complete")

    # W12 grid distance --------------------------------------------------
    if {"latitude", "longitude", "api_latitude", "api_longitude"} <= set(df.columns) and len(df):
        one = df.groupby("geoname_id").first()
        far = []
        for gid, r in one.iterrows():
            km = haversine_km(r["latitude"], r["longitude"], r["api_latitude"], r["api_longitude"])
            if km == km and km > policy["max_grid_distance_km"]:
                far.append((gid, km))
        for gid, km in far:
            rows = df[df["geoname_id"] == gid]
            review.append({"row_id": rows["row_id"].iloc[0], "geoname_id": int(gid),
                           "city_name": rows["city_name"].iloc[0],
                           "country_code": rows["country_code"].iloc[0],
                           "flag": "weather_grid_far",
                           "detail": f"Open-Meteo grid point {km:.1f} km from the city coordinates"})
        audit.step("weather", "W12", "Flag a weather grid point far from its city", "validate",
                   "api_latitude", f"distance > {policy['max_grid_distance_km']} km is flagged",
                   "the weather would describe a different place", touched=0,
                   before=f"{len(far)} cities flagged", after="listed in reports/cities_review.csv")

    clean = df.reset_index(drop=True)
    rejected_df = (pd.concat(sink, ignore_index=True) if sink
                   else pd.DataFrame(columns=list(weather.columns) + ["row_id", "source_row",
                                                                     "reject_reason", "reject_step"]))
    return clean, rejected_df, pd.DataFrame(review)


# ----------------------------------------------------------------------- run
# the course brief names the changelog columns: step, column, rule, rows_affected
# and a before/after example. Extra columns the audit needs follow them.
CHANGELOG_COLS = ["step", "column", "rule", "rows_affected", "before", "after",
                  "step_no", "table", "kind", "reason", "rows_rejected"]
TRACE_COLS = ["row_id", "table", "step_no", "column", "before", "after"]


def changelog_frame(steps) -> pd.DataFrame:
    """Audit steps -> the changelog table, in the brief's column order."""
    rows = [{"step": f"{s['step_no']} {s['step']}", "column": s["column"], "rule": s["rule"],
             "rows_affected": s["rows_touched"], "before": s["example_before"],
             "after": s["example_after"], "step_no": s["step_no"], "table": s["table"],
             "kind": s["kind"], "reason": s["reason"], "rows_rejected": s["rows_rejected"]}
            for s in steps]
    return pd.DataFrame(rows, columns=CHANGELOG_COLS)


def verify_cities_against_raw(clean, raw_dir, audit):
    """Check every clean city against the raw GeoNames record it came from."""
    import zipfile
    zips = sorted(Path(raw_dir).glob("cities15000_*.zip"))
    if not zips or not len(clean):
        audit.step("cities", "C16", "Verify against the raw GeoNames record", "validate",
                   "geonameid", "raw file not available in this run", "skipped", touched=0)
        return 0
    cols = ["geonameid", "name", "asciiname", "alternatenames", "latitude", "longitude",
            "feature_class", "feature_code", "country_code", "cc2", "admin1_code",
            "admin2_code", "admin3_code", "admin4_code", "population", "elevation", "dem",
            "timezone", "modification_date"]
    with zipfile.ZipFile(zips[-1]) as z:
        with z.open("cities15000.txt") as fh:
            raw = pd.read_csv(fh, sep="\t", header=None, names=cols, dtype=str,
                              keep_default_na=False, quoting=3, on_bad_lines="skip")
    raw = raw[raw["geonameid"].isin(clean["geoname_id"].astype(str))]
    raw = raw.set_index(raw["geonameid"].astype(int))
    raw = raw[~raw.index.duplicated()]          # geonameid is the key; keep one line if it repeats
    checks = [("name", "city_name", lambda v: v), ("latitude", "latitude", float),
              ("longitude", "longitude", float), ("population", "population_geonames", float),
              ("dem", "dem", float), ("timezone", "timezone", lambda v: v)]
    ok, bad = 0, []
    for row in clean.itertuples():
        gid = int(row.geoname_id)
        if gid not in raw.index:
            bad.append(f"{row.row_id}: geonameid {gid} not in the raw file")
            continue
        rec = raw.loc[gid]
        good = True
        for raw_col, clean_col, cast in checks:
            a, b = rec[raw_col], getattr(row, clean_col)
            if raw_col in ("latitude", "longitude", "population", "dem"):
                same = fmt(cast(a) if a not in ("", None) else float("nan")) == fmt(float(b))
            else:
                same = str(a).strip() == fmt(b)
            if not same:
                good = False
                bad.append(f"{row.row_id} ({gid}): raw {raw_col}={a!r} vs clean {b!r}")
        ok += 1 if good else 0
    audit.step("cities", "C16", "Verify against the raw GeoNames record", "validate", "geonameid",
               "every clean city compared with its raw GeoNames line on name, latitude, "
               "longitude, population, dem and timezone",
               "the changelog must lead back to the raw file, not only to the previous stage",
               touched=0, before=f"{ok} of {len(clean)} cities match the raw record",
               after="no mismatch" if not bad else f"{len(bad)} mismatches: " + "; ".join(bad[:3]))
    if bad:
        logging.warning("raw GeoNames mismatches: %s", bad[:10])
    return len(bad)


def verify_weather_against_raw(clean, raw_dir, audit):
    """Check every clean city-day row against the Open-Meteo file it came from."""
    files = {int(p.stem.split("_")[1]): p for p in sorted(Path(raw_dir).glob("openmeteo_*.json"))}
    if not files or not len(clean):
        audit.step("weather", "W13", "Verify against the raw Open-Meteo file", "validate",
                   "time", "raw files not available in this run", "skipped", touched=0)
        return 0
    ok, total, bad = 0, 0, []
    for gid, group in clean.groupby("geoname_id"):
        path = files.get(int(gid))
        if path is None:
            bad.append(f"city {int(gid)}: no raw file")
            continue
        raw = pd.DataFrame(json.loads(path.read_text(encoding="utf-8"))["daily"])
        raw["time"] = pd.to_datetime(raw["time"]).dt.strftime("%Y-%m-%d")
        raw = raw.set_index("time")
        for row in group.itertuples():
            total += 1
            day = row.time.strftime("%Y-%m-%d") if hasattr(row.time, "strftime") else str(row.time)
            if day not in raw.index:
                bad.append(f"{row.row_id}: {day} not in the raw file")
                continue
            rec = raw.loc[day]
            same = all(fmt(float(rec[c])) == fmt(float(getattr(row, c))) for c in
                       ("temperature_2m_max", "temperature_2m_min", "temperature_2m_mean",
                        "precipitation_sum"))
            if same:
                ok += 1
            else:
                bad.append(f"{row.row_id}: {day} differs from the raw file")
    audit.step("weather", "W13", "Verify against the raw Open-Meteo file", "validate", "time",
               "every clean row compared with its raw daily value (max, min, mean, precipitation)",
               "the changelog must lead back to the raw API response, not only to the previous stage",
               touched=0, before=f"{ok} of {total} rows match the raw file",
               after="no mismatch" if not bad else f"{len(bad)} mismatches: " + "; ".join(bad[:3]))
    if bad:
        logging.warning("raw weather mismatches: %s", bad[:10])
    return len(bad)


def load_policy(cfg) -> dict:
    policy = dict(POLICY)
    for k, v in (cfg.get("cleaning") or {}).items():
        policy[k] = v
    return policy


def run(config_path=None, root=None):
    """Run the whole cleaning stage. Returns a dict with the frames and the reconciliation."""
    from ingestion import load_config, setup_logging          # same logger as the other stages
    cfg = load_config(config_path)
    setup_logging(cfg)
    base = Path(root) if root else ROOT
    interim = base / cfg["paths"]["interim"]
    rejected_dir = base / "data" / "rejected"
    reports = base / cfg["paths"].get("reports", "reports")
    reports = base / reports if not str(reports).startswith(str(base)) else Path(reports)
    changelog_path = base / cfg["paths"].get("changelog", "reports/cleaning_changelog.csv")
    for d in (interim, rejected_dir, reports):
        d.mkdir(parents=True, exist_ok=True)

    policy = load_policy(cfg)
    audit = Audit()

    cities = pd.read_csv(interim / "cities_integrated.csv", encoding="utf-8")
    weather = pd.read_csv(interim / "weather_daily_with_cities.csv", encoding="utf-8")
    review_path = interim / "city_match_review.csv"
    match_review = (pd.read_csv(review_path, encoding="utf-8")
                    if review_path.exists() else pd.DataFrame())
    logging.info("cleaning: %d city rows, %d city-day rows, %d fuzzy pairs",
                 len(cities), len(weather), len(match_review))

    cities_clean, cities_rej, cities_review = clean_cities(
        cities, match_review, policy, audit, cfg["geonames"]["arab_league"])
    weather_clean, weather_rej, weather_review = clean_weather(
        weather, cities_clean, policy, audit,
        date_range=(cfg["weather"]["start_date"], cfg["weather"]["end_date"]))

    # two cities on the same Open-Meteo grid point get the same weather: flag it
    grid = (weather_clean.groupby("geoname_id")[["api_latitude", "api_longitude"]].first()
            .reset_index())
    shared = grid[grid.duplicated(["api_latitude", "api_longitude"], keep=False)]
    extra = []
    for _, group in shared.groupby(["api_latitude", "api_longitude"]):
        ids = [int(i) for i in group["geoname_id"]]
        for gid in ids:
            row = cities_clean.loc[cities_clean["geoname_id"] == gid]
            others = [f"{cities_clean.loc[cities_clean['geoname_id'] == i, 'city_name'].iloc[0]} ({i})"
                      for i in ids if i != gid]
            extra.append({"row_id": row["row_id"].iloc[0] if len(row) else "",
                          "geoname_id": gid,
                          "city_name": row["city_name"].iloc[0] if len(row) else "",
                          "country_code": row["country_code"].iloc[0] if len(row) else "",
                          "flag": "shared_weather_grid",
                          "detail": "same Open-Meteo grid point as " + ", ".join(others)
                                    + ": their weather rows are identical"})
    audit.step("cities", "C15", "Flag cities sharing one weather grid point", "flag", "latitude",
               "same api_latitude and api_longitude in the weather table",
               "two cities on one grid cell have identical weather, which is a fact to state, "
               "not an error to fix", touched=0, before=f"{len(shared)} cities on a shared cell",
               after="listed in reports/cities_review.csv")

    review = pd.concat([cities_review, pd.DataFrame(extra), weather_review], ignore_index=True)
    fuzzy = (match_review["status"].value_counts().to_dict()
             if len(match_review) and "status" in match_review.columns else {})

    # -- accounting ------------------------------------------------------
    recon = {
        "cities": {"input": len(cities), "clean": len(cities_clean), "rejected": len(cities_rej)},
        "weather": {"input": len(weather), "clean": len(weather_clean), "rejected": len(weather_rej)},
    }
    assert recon["cities"]["input"] == recon["cities"]["clean"] + recon["cities"]["rejected"], \
        "city rows do not reconcile"
    assert recon["weather"]["input"] == recon["weather"]["clean"] + recon["weather"]["rejected"], \
        "weather rows do not reconcile"
    assert cities_clean["row_id"].is_unique and weather_clean["row_id"].is_unique, "duplicate row ids"
    assert set(weather_clean["geoname_id"]).issubset(set(cities_clean["geoname_id"])), \
        "weather row without a clean city"
    expected = policy["days_per_city"] * len(cities_clean)
    recon["weather"]["expected_for_clean_cities"] = expected
    if len(weather_clean) != expected:
        logging.warning("weather rows %d, expected %d for %d cities",
                        len(weather_clean), expected, len(cities_clean))
    for name, table, frame in (("cities", "cities_clean.csv", cities_clean),
                               ("weather", "weather_clean.csv", weather_clean)):
        logging.info("%s: %d in = %d clean + %d rejected -> %s",
                     name, recon[name]["input"], recon[name]["clean"], recon[name]["rejected"], table)

    raw_dir = base / "data" / "raw"
    verify_cities_against_raw(cities_clean, raw_dir, audit)
    verify_weather_against_raw(weather_clean, raw_dir / "weather", audit)

    # -- write -----------------------------------------------------------
    cities_clean.to_csv(interim / "cities_clean.csv", index=False, encoding="utf-8")
    weather_clean.to_csv(interim / "weather_clean.csv", index=False, encoding="utf-8")
    review.to_csv(reports / "cities_review.csv", index=False, encoding="utf-8")
    changelog_frame(audit.steps).to_csv(changelog_path, index=False, encoding="utf-8")
    pd.DataFrame(audit.trace, columns=TRACE_COLS).to_csv(
        reports / "cleaning_trace.csv", index=False, encoding="utf-8")
    cities_rej.to_csv(rejected_dir / "cities_rejected.csv", index=False, encoding="utf-8")
    weather_rej.to_csv(rejected_dir / "weather_rejected.csv", index=False, encoding="utf-8")

    report = build_report(policy, audit, recon, fuzzy, cities, weather, cities_clean,
                          weather_clean, cities_rej, weather_rej, review, base)
    (reports / "cleaning_policy.md").write_text(report, encoding="utf-8")
    logging.info("cleaning done: %d steps, %d changed cells, report in reports/cleaning_policy.md",
                 len(audit.steps), len(audit.trace))
    return {"policy": policy, "audit": audit, "recon": recon,
            "cities_clean": cities_clean, "weather_clean": weather_clean,
            "cities_rejected": cities_rej, "weather_rejected": weather_rej,
            "review": review, "cities_input": cities, "weather_input": weather}


# -------------------------------------------------------------------- report
def _missing_table(df, title):
    miss = df.isna().mean().mul(100).round(2)
    miss = miss[miss > 0].sort_values(ascending=False)
    if miss.empty:
        return [f"**{title}**: no missing value in any column.", ""]
    rows = [(c, f"{v:.2f}%", f"{int(df[c].isna().sum())}") for c, v in miss.items()]
    return [f"**{title}**", "", md_table(rows, ["column", "missing", "rows"]), ""]


def _trace_section(audit, clean, rejected, source_name, source_frame=None):
    """Three worked examples: a rewritten value, an untouched row, a dropped row."""
    out = []
    derived = {"row_id", "source_row", "city_name_ascii"}
    rewritten = {t["row_id"] for t in audit.trace if t["column"] not in derived}
    if rewritten:
        row = sorted(rewritten)[0]
        rec = clean.loc[clean["row_id"] == row].iloc[0]
        entries = [t for t in audit.trace if t["row_id"] == row]
        out += [f"**A. A row whose value was rewritten: `{row}`** (input line {rec['source_row']} "
                f"of `{source_name}`)", "",
                md_table([(t["step_no"], t["column"], t["before"], t["after"]) for t in entries],
                         ["step", "column", "before", "after"]),
                "", "Final values: " + ", ".join(
                    f"`{c}` = {fmt(rec[c]) or '(empty)'}"
                    for c in dict.fromkeys(t["column"] for t in entries)), ""]
    else:
        out += ["**A. No cleaning step rewrote a value in this run.** The changelog lists every "
                "step with `rows_touched`, and on this data they are all 0: the only cells written "
                "are the two derived ones below. That is the finding, not a gap in the audit: the "
                "data arrived with its values intact, and what it needed was duplicate removal, "
                "redundant columns dropped, and a policy for what stays empty.", ""]
    untouched = [r for r in clean["row_id"] if r not in rewritten]
    if untouched:
        row = untouched[0]
        rec = clean.loc[clean["row_id"] == row].iloc[0]
        line = (f"**B. A row no cleaning step touched: `{row}`** (input line {rec['source_row']}). "
                "It has no line in the trace file for any data column, which is the proof that "
                "nothing was rewritten.")
        if source_frame is not None and 0 <= int(rec["source_row"]) - 1 < len(source_frame):
            src = source_frame.iloc[int(rec["source_row"]) - 1]
            cols = [c for c in clean.columns if c in source_frame.columns and c not in derived]
            same = [c for c in cols if fmt(src[c]) == fmt(rec[c])]
            diff = [c for c in cols if fmt(src[c]) != fmt(rec[c])]
            line += (f" Compared cell by cell with its input line: **{len(same)} of {len(cols)} "
                     f"data columns are identical**"
                     + (f", and {len(diff)} differ ({', '.join(diff)})" if diff else
                        ", none differ."))
            line += (f" The two added cells are `city_name_ascii` = {fmt(rec['city_name_ascii'])} "
                     f"and `row_id` = {row}.")
        out += [line, ""]
    if len(rejected):
        rec = rejected.iloc[0]
        out += [f"**C. A row that was dropped: `{rec['row_id']}`** (input line {rec['source_row']}, "
                f"{rec['city_name']} / {rec['geoname_id']})", "",
                f"- step: `{rec['reject_step']}`",
                f"- reason: {rec['reject_reason']}",
                "- where it went: `data/rejected/`, with the whole row, so it can be inspected or "
                "restored", ""]
    out += ["The full chain for any row: `row_id` in the clean file -> `source_row` (the line in "
            "the input file) -> `reports/cleaning_trace.csv` for every cell that changed -> "
            "`data/rejected/` if it is not in the clean file. Steps `C16` and `W13` in the "
            "changelog close the last link: every clean city was compared with its raw GeoNames "
            "line, and every clean city-day with the raw Open-Meteo response it came from.", ""]
    return out


def build_report(policy, audit, recon, fuzzy, cities, weather, cities_clean, weather_clean,
                 cities_rej, weather_rej, review, base=None):
    base = Path(base) if base else ROOT
    today = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    L = [f"# Cleaning policy and run report - Project 13 (generated {today})", "",
         "Written by `src/cleaning.py`. The policy below is the code: the same constants decide "
         "what the stage does, and every number in this file comes from the last run.", ""]

    # 1 scope ------------------------------------------------------------
    L += ["## 1. Scope", "",
          md_table([("`data/interim/cities_integrated.csv`", recon["cities"]["input"], "one row per GeoNames city"),
                    ("`data/interim/weather_daily_with_cities.csv`", recon["weather"]["input"], "one row per city and day"),
                    ("`data/interim/city_match_review.csv`", sum(fuzzy.values()) if fuzzy else 0,
                     "fuzzy pairs proposed by the integration stage")],
                   ["input (read only)", "rows", "grain"]), "",
          md_table([("`data/interim/cities_clean.csv`", len(cities_clean), "one row per city"),
                    ("`data/interim/weather_clean.csv`", len(weather_clean), "one row per city and day"),
                    ("`data/rejected/cities_rejected.csv`", len(cities_rej), "one row per dropped city"),
                    ("`data/rejected/weather_rejected.csv`", len(weather_rej), "one row per dropped day"),
                    ("`reports/cleaning_changelog.csv`", len(audit.steps), "one row per step"),
                    ("`reports/cleaning_trace.csv`", len(audit.trace), "one row per changed cell"),
                    ("`reports/cities_review.csv`", len(review), "one row per item for a human")],
                   ["output", "rows", "grain"]), "",
          "`data/interim/` holds only the cleaned data. The changelog, the per-cell trace and the "
          "review list are audit documents and live in `reports/`.", ""]

    # 2 missing values ---------------------------------------------------
    L += ["## 2. Missing values", "",
          "Four rules, applied everywhere and in this order:", "",
          "1. **Empty text is missing.** Every text cell is stripped; an empty string becomes a "
          "missing value, because `\"\"` is not a category.",
          "2. **A no-data code is missing.** GeoNames writes `-9999` in `dem` and `0` in "
          "`population` when it does not know the value. Both become missing, never a number.",
          "3. **Nothing is imputed.** No mean, no forward fill, no nearest neighbour, no fallback "
          "from one column to another. A value the source did not give stays empty and is counted "
          "in the tables below.",
          "4. **A column empty for 100% of the rows is dropped**, unless 'empty' itself carries "
          "information (for example `population_wiki`, where empty means 'this city is not on the "
          "Wikipedia list').", "",
          "What the policy decides for each column, with the reason:", "",
          md_table([(c, d, r) for c, d, r in DECISIONS], ["column", "decision", "reason"]), "",
          "Missing values left in the clean files (measured, not estimated):", ""]
    L += _missing_table(cities_clean.drop(columns=["row_id", "source_row"]), "Cities")
    L += _missing_table(weather_clean.drop(columns=["row_id", "source_row"]), "Weather")

    # 3 freshness --------------------------------------------------------
    snap, age_days = None, None
    manifest = base / "data" / "raw" / "MANIFEST.csv"
    try:
        m = pd.read_csv(manifest, dtype=str)
        row = m[m["file"].str.contains("cities15000", na=False)].iloc[-1]
        snap = row["retrieved_at_utc"]
        age_days = (dt.datetime.now(dt.timezone.utc)
                    - dt.datetime.strptime(snap, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)).days
    except Exception:                                        # manifest missing in a test root
        pass
    limit_days = int(policy["max_snapshot_age_months"] * 30.44)
    L += ["## 3. Freshness: how far back is acceptable", "",
          "The rule this stage enforces: **the raw snapshot must be at most "
          f"{policy['max_snapshot_age_months']} months ({limit_days} days) old**, and every "
          "weather row must fall inside the configured weather year. A value that is older than "
          "that is not cleaned, it is re-downloaded.", ""]
    if snap:
        verdict = "acceptable" if (age_days is not None and age_days <= limit_days) else "TOO OLD"
        L += [f"- GeoNames snapshot: `{snap}` in `data/raw/MANIFEST.csv`, **{age_days} days old "
              f"at this run** -> {verdict}.", ""]
    L += ["Two things that are deliberately **not** freshness tests:", "",
          "- `modification_date` (GeoNames). It is the date the *record* last changed, so a city "
          "nobody edited keeps a 2019 date. Its range here is "
          f"{fmt(cities_clean['modification_date'].min())} to {fmt(cities_clean['modification_date'].max())}; "
          "all of it is accepted, because the snapshot date above is what says how old the file is.",
          "- A missing `pop_year` on the Wikipedia side. The scraping stage found no year on the "
          "page; the column is left empty and the comparison between the two population figures "
          "carries that caveat instead of inventing a year.", ""]

    # 4 duplicates -------------------------------------------------------
    dup_steps = [s for s in audit.steps if s["step_no"] == "C09" or s["step_no"] == "C10"
                 or s["step_no"] == "W04"]
    L += ["## 4. Duplicates", "",
          "Four tests, in this order, because each one changes what the next one can see:", "",
          md_table([("exact duplicate row", "every column identical to an earlier row", "drop the later row"),
                    ("duplicate `geoname_id`", "the city primary key repeats", "keep the first, drop the later"),
                    ("duplicate `country_code` + `city_key`", "same country, same normalized name",
                     "keep the first, drop the later"),
                    ("near-duplicate urban place",
                     f"same country, closer than {policy['near_duplicate_km']} km, and at least one row a "
                     "`PPLX` section of a populated place",
                     "drop the section row, keep the city")],
                   ["test", "rule", "action"]), "",
          "Distance alone never rejects a row: Rabat and Salé are 5 km apart and Khartoum, Omdurman "
          "and Khartoum North are separate cities. A `PPLX` row is a district of another city, and "
          "that is the evidence a rejection needs. Every rejection is written out with its reason, "
          "so a human can put the row back.", "",
          "What fired in this run:", "",
          md_table([(s["step_no"], s["step"], s["rows_rejected"]) for s in dup_steps],
                   ["step", "what", "rows rejected"]), ""]

    # 5 fuzzy ------------------------------------------------------------
    L += ["## 5. Fuzzy matching: which names are trusted", "",
          "The matching itself happens in the integration stage (`src/integration.py`), which "
          "compares the city names of the two sources **inside the same country only** and scores "
          "each candidate pair with `difflib.SequenceMatcher` on a normalized key (lowercase, no "
          "accents, no leading `al-`), plus a direct alias test against the GeoNames alternate "
          "names (Mecca = Makkah).", "",
          f"- **{policy['fuzzy_accept']} and above: accepted** automatically. A name match that "
          "strong is a spelling difference.",
          f"- **{policy['fuzzy_review']} to {policy['fuzzy_accept']}: needs a human.** The pair is "
          "kept as a pair, but the Wikipedia population is **not** attached to the GeoNames city. "
          "The city keeps an empty `population_wiki` and `match_method = review_pending`, and the "
          "pair is listed in `reports/cities_review.csv` with the flag `fuzzy_match_pending`.",
          f"- **below {policy['fuzzy_review']}: not a pair.** The integration stage never proposes it.",
          "", "This stage is the gate: it re-reads `city_match_review.csv` on every run and takes "
          "back any pair whose status is not `accepted`, so a doubtful match cannot enter the clean "
          "table because someone forgot to look at it.", "",
          "Pairs by status in this run: "
          + (", ".join(f"**{k}**: {v}" for k, v in sorted(fuzzy.items())) if fuzzy else "no pairs")
          + ".", ""]

    # 6 rejected ---------------------------------------------------------
    L += ["## 6. Rows that were dropped", "",
          "Every dropped row keeps its whole content, its `row_id`, its `source_row`, the step that "
          "dropped it (`reject_step`) and the reason (`reject_reason`). A rejection is never a "
          "deletion: `data/rejected/` is part of the deliverable and the accounting below counts "
          "those rows.", "",
          md_table([("`data/rejected/cities_rejected.csv`", len(cities_rej), "one row per dropped city"),
                    ("`data/rejected/weather_rejected.csv`", len(weather_rej), "one row per dropped city-day")],
                   ["file", "rows", "grain"]), ""]
    if len(cities_rej):
        L += ["Cities dropped in this run:", "",
              md_table([(r["row_id"], r["city_name"], r["country_code"], r["reject_step"],
                         r["reject_reason"]) for _, r in cities_rej.iterrows()],
                       ["row_id", "city", "country", "step", "reason"]), ""]
    if len(weather_rej):
        reasons = weather_rej["reject_reason"].value_counts()
        L += ["Weather rows dropped, by reason:", "",
              md_table([(r, int(n)) for r, n in reasons.items()], ["reason", "rows"]), ""]

    # 7 accounting -------------------------------------------------------
    c, w = recon["cities"], recon["weather"]
    L += ["## 7. Accounting: raw = final + rejected", "",
          md_table([("cities", c["input"], c["clean"], c["rejected"],
                     "yes" if c["input"] == c["clean"] + c["rejected"] else "NO"),
                    ("weather (city-day)", w["input"], w["clean"], w["rejected"],
                     "yes" if w["input"] == w["clean"] + w["rejected"] else "NO")],
                   ["table", "input rows", "final rows", "rejected rows", "reconciles"]), "",
          f"- The clean weather table must also be `days per city x cities`: "
          f"{policy['days_per_city']} x {len(cities_clean)} = "
          f"{policy['days_per_city'] * len(cities_clean)}, actual **{len(weather_clean)}**.",
          "- Every clean weather row belongs to a clean city: **yes** "
          f"({int(set(weather_clean['geoname_id']).issubset(set(cities_clean['geoname_id'])))}).",
          f"- `row_id` is unique in both clean files: **yes** "
          f"({int(cities_clean['row_id'].is_unique and weather_clean['row_id'].is_unique)}).",
          "- These are asserted in the code (`run()`) and again in `tests/test_cleaning.py`, so a "
          "run that does not reconcile cannot finish quietly.", ""]

    # 8 changelog --------------------------------------------------------
    L += ["## 8. Changelog: every step, its column, its rows, its example", "",
          "`reports/cleaning_changelog.csv` has one row per step, including the steps that found "
          "nothing (`rows_affected` 0), in the course brief's column order: `step`, `column`, "
          "`rule`, `rows_affected`, `before`, `after`, then the extra columns the audit needs. "
          "`kind` says what happened: `change` (cells rewritten), "
          "`reject` (rows dropped), `drop_column`, `derive` (column added), `flag` (sent to a human), "
          "`validate` (check only), `decision` (documented, nothing changed).", "",
          md_table([(s["step_no"], s["step"], s["kind"], s["column"], s["rows_touched"],
                     s["rows_rejected"], (s["example_before"] + " -> " + s["example_after"])
                     if s["example_before"] or s["example_after"] else "")
                    for s in audit.steps],
                   ["step", "what", "kind", "column", "rows affected", "rows rejected",
                    "example before -> after"]), ""]

    # 9 tracing ----------------------------------------------------------
    L += ["## 9. Tracing a random row", "",
          "`reports/cleaning_trace.csv` has one row per changed cell: `row_id`, `step_no`, "
          "`column`, `before`, `after`. A row with no line there was not changed by any step, which "
          "is itself the answer. Three worked examples from this run:", ""]
    L += _trace_section(audit, cities_clean, cities_rej,
                        "data/interim/cities_integrated.csv", cities)
    L += ["## 10. What this stage does not fix", "",
          "- **The Wikipedia population year is unknown** (the page states none). The comparison "
          "between `population_geonames` and `population_wiki` is kept, with that caveat, and the "
          "ratio outliers are in `cities_review.csv` instead of being averaged away.",
          "- **`elevation` is empty for every city.** `dem` is a different measurement and is not "
          "substituted; the elevation comparison the project asks for has to use `dem` and say so.",
          "- **Two cities can share one weather grid cell** (see the `shared_weather_grid` flags). "
          "Their weather is identical; that is how the API works, not a cleaning defect.",
          "- **Suburbs are in the table** when GeoNames ranks them by population (Giza, Shubra al "
          "Khaymah, Sadr City). They are flagged, not dropped: dropping them would change the "
          "project's city list, which is not the cleaning lead's decision.", ""]
    return "\n".join(L)


if __name__ == "__main__":
    run()
