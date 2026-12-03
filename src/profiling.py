"""Files & profiling lead (Project 13: Arab World Cities Dataset).

What this module does
  1. Makes sure the raw snapshot exists (reuses ingestion.fetch_geonames_raw).
  2. Re-hashes every raw file and compares it with data/raw/MANIFEST.csv.
  3. Reads the GeoNames file correctly (UTF-8, no header, column names from the readme)
     and checks the encoding.
  4. Profiles the data BEFORE cleaning: missing values, duplicates, ranges.
  5. Writes reports/data_quality_report.md with real numbers + 2 figures.

Run:  python src/profiling.py
"""
import json
import logging
import zipfile
from datetime import date
from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # save figures without a screen
import numpy as np
import pandas as pd

from ingestion import (ROOT, MANIFEST_FIELDS, fetch_geonames_raw, load_config,
                       read_geonames, setup_logging, sha256_of)

# Rough bounding box of the Arab world: used only to FLAG suspicious points
LAT_MIN, LAT_MAX, LON_MIN, LON_MAX = -13.0, 38.0, -18.0, 60.0


# ------------------------------------------------------------ small helpers
def md_table(df):
    """DataFrame -> markdown table (no extra library needed)."""
    cols = [str(c) for c in df.columns]
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    for row in df.itertuples(index=False):
        lines.append("| " + " | ".join(str(v) for v in row) + " |")
    return "\n".join(lines)


# --------------------------------------------------- 1) raw vs manifest hash
def verify_manifest(cfg):
    """Recompute the sha256 of each raw file and compare with the manifest."""
    manifest_path = ROOT / cfg["paths"]["manifest"]
    if not manifest_path.exists():
        return pd.DataFrame(columns=["file", "rows", "hash_ok"])
    m = pd.read_csv(manifest_path, dtype=str)
    result = []
    for r in m.itertuples():
        p = ROOT / r.file
        actual = sha256_of(p) if p.exists() else "FILE MISSING"
        result.append({"file": r.file, "rows": r.rows, "retrieved_at_utc": r.retrieved_at_utc,
                       "sha256_start": r.sha256[:12], "hash_ok": actual == r.sha256})
    out = pd.DataFrame(result)
    bad = int((~out["hash_ok"]).sum())
    logging.info("Manifest check: %d files, %d hash mismatches", len(out), bad)
    return out


# ------------------------------------------------------------ 2) read checks
def encoding_check(zip_path, member):
    """Is the raw text valid UTF-8? Any broken characters? How many lines?"""
    with zipfile.ZipFile(zip_path) as z:
        raw = z.read(member)
    try:
        raw.decode("utf-8")
        valid = True
    except UnicodeDecodeError:
        valid = False
    text = raw.decode("utf-8", errors="replace")
    lines = raw.count(b"\n") + (0 if raw.endswith(b"\n") else 1)
    return {"valid_utf8": valid, "bom": raw.startswith(b"\xef\xbb\xbf"),
            "replacement_chars": text.count("\ufffd"), "lines": lines, "bytes": len(raw)}


# --------------------------------------------------------------- 3) profiling
def missing_share(df):
    """Percent missing per column. Empty text counts as missing."""
    empty_text = df.astype(str).apply(lambda c: c.str.strip() == "")
    blank = df.mask(empty_text)
    return (blank.isna().mean() * 100).round(2).sort_values(ascending=False)


def duplicates_summary(df):
    return {
        "fully identical rows": int(df.duplicated().sum()),
        "repeated geonameid": int(df["geonameid"].duplicated().sum()),
        "same asciiname + country": int(
            df.assign(k=df["asciiname"].str.lower().str.strip())
              .duplicated(["k", "country_code"]).sum()),
        "same coordinates (3 decimals), different id": int(
            df.assign(la=df["latitude"].round(3), lo=df["longitude"].round(3))
              .duplicated(["la", "lo"]).sum()),
    }


def same_name_rows(df):
    """The actual rows behind 'same asciiname + country', so people can review them."""
    key = df["asciiname"].str.lower().str.strip()
    dup = df.assign(_k=key).duplicated(["_k", "country_code"], keep=False)
    cols = ["geonameid", "name", "country_code", "admin1_code", "population", "latitude", "longitude"]
    return df.loc[dup, cols].sort_values(["country_code", "name"])


def ranges_summary(df):
    pop = df["population"]
    out_box = ~df["latitude"].between(LAT_MIN, LAT_MAX) | ~df["longitude"].between(LON_MIN, LON_MAX)
    return {
        "population = 0 (unknown)": int((pop == 0).sum()),
        "population missing (NaN)": int(pop.isna().sum()),
        "population min (>0)": int(pop[pop > 0].min()) if (pop > 0).any() else None,
        "population median (>0)": int(pop[pop > 0].median()) if (pop > 0).any() else None,
        "population max": int(pop.max()),
        "elevation missing": int(df["elevation"].isna().sum()),
        "elevation min / max (m)": f"{df['elevation'].min()} / {df['elevation'].max()}",
        "dem min / max (m)": f"{df['dem'].min()} / {df['dem'].max()}",
        "dem = -9999 (no-data code)": int((df["dem"] == -9999).sum()),
        "latitude outside -90..90": int((~df['latitude'].between(-90, 90)).sum()),
        "longitude outside -180..180": int((~df['longitude'].between(-180, 180)).sum()),
        "outside Arab-world box (flag only)": int(out_box.sum()),
    }


def weather_profile(cfg):
    """Profile the saved Open-Meteo JSON files (if any were downloaded)."""
    folder = ROOT / cfg["paths"]["raw_weather"]
    files = sorted(folder.glob("openmeteo_*.json")) if folder.exists() else []
    if not files:
        return None
    w = cfg["weather"]
    expected_days = (pd.Timestamp(w["end_date"]) - pd.Timestamp(w["start_date"])).days + 1
    rows = []
    for f in files:
        d = json.loads(f.read_text(encoding="utf-8"))["daily"]
        df = pd.DataFrame(d)  # parallel lists -> one row per day
        rec = {"city_file": f.name, "days": len(df), "expected_days": expected_days,
               "duplicate_dates": int(df["time"].duplicated().sum())}
        for v in w["daily"]:
            rec[f"missing_{v}"] = int(df[v].isna().sum())
        if {"temperature_2m_max", "temperature_2m_min"} <= set(df.columns):
            rec["min_above_max"] = int((df["temperature_2m_min"] > df["temperature_2m_max"]).sum())
        rows.append(rec)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- 4) figures
def make_figures(df, miss, fig_dir):
    fig_dir.mkdir(parents=True, exist_ok=True)

    # Figure 1: share of missing values per column (BEFORE cleaning)
    ax = miss.sort_values().plot.barh(figsize=(8, 6), color="#4C72B0")
    ax.set_title("Share of missing values per column - before cleaning (GeoNames)")
    ax.set_xlabel("Missing values (% of rows)")
    ax.set_ylabel("Column")
    ax.figure.tight_layout()
    ax.figure.savefig(fig_dir / "fig01_missing_before_cleaning.png", dpi=150)
    ax.figure.clf()

    # Figure 2: population before cleaning (zeros kept, shown at log10(0+1) = 0)
    s = np.log10(df["population"].dropna() + 1)
    ax = s.plot.hist(bins=30, figsize=(8, 5), color="#55A868", edgecolor="white")
    ax.set_title("Population before cleaning (GeoNames, zeros kept)")
    ax.set_xlabel("log10(population + 1), persons")
    ax.set_ylabel("Number of cities")
    ax.figure.tight_layout()
    ax.figure.savefig(fig_dir / "fig02_population_before_cleaning.png", dpi=150)
    ax.figure.clf()


# ------------------------------------------------------------------ 5) report
def build_report(cfg, check, enc, n_raw_lines, df, miss, dups, rng, weather, same_names):
    n = len(df)
    L = [f"# Data Quality Report - Project 13 (generated {date.today()})", "",
         "Profiling of the raw data **before any cleaning**. Every number comes from the code "
         "(`src/profiling.py`).", ""]

    L += ["## 1. Raw file integrity", "",
          "Every raw file is re-hashed and compared with `data/raw/MANIFEST.csv`.", "",
          md_table(check) if len(check) else "_No manifest yet._", ""]

    L += ["## 2. How the GeoNames file was read", "",
          f"- Delimiter: tab. Header row: **none**, so the 19 column names come from the GeoNames readme.",
          f"- Encoding: UTF-8 valid = **{enc['valid_utf8']}**, BOM = {enc['bom']}, "
          f"broken characters = **{enc['replacement_chars']}**.",
          "- Quote characters appear inside names, so quoting is switched off (`QUOTE_NONE`).",
          "- Text is read as strings and country code `NA` is not turned into missing.",
          "- There are no description lines above the data in this file, so nothing is skipped.", ""]

    L += ["## 3. Volume", "",
          f"- Rows in the raw file: **{n_raw_lines}**",
          f"- Rows in Arab League countries (used by the project): **{n}** in "
          f"**{df['country_code'].nunique()}** countries", "",
          "Cities per country (top 10):", "",
          md_table(df["country_code"].value_counts().head(10).rename_axis("country").reset_index(name="cities")), ""]

    L += ["## 4. Missing values", "",
          "Empty text counts as missing. Population `0` is **not** counted here: it is reported in section 6.", "",
          md_table(miss.rename_axis("column").reset_index(name="missing_%")), "",
          "![Missing before cleaning](figures/fig01_missing_before_cleaning.png)", ""]

    L += ["## 5. Duplicates", "", md_table(pd.DataFrame(list(dups.items()), columns=["check", "rows"])), ""]
    if len(same_names):
        L += ["Rows that share the same name and country. Review them: two different cities "
              "with the same name, or one city twice?", "", md_table(same_names), ""]

    L += ["## 6. Ranges and suspicious values", "",
          md_table(pd.DataFrame(list(rng.items()), columns=["check", "value"])), "",
          "![Population before cleaning](figures/fig02_population_before_cleaning.png)", ""]

    L += ["## 7. Open-Meteo raw files", ""]
    if weather is None:
        L += ["_No weather files downloaded yet._", ""]
    else:
        bad_days = int((weather["days"] != weather["expected_days"]).sum())
        L += [f"- Files: **{len(weather)}**; files with wrong number of days: **{bad_days}**",
              f"- Total missing values: **{int(weather.filter(like='missing_').sum().sum())}**",
              f"- Days with min temperature above max: **{int(weather.get('min_above_max', pd.Series([0])).sum())}**",
              f"- Duplicate dates: **{int(weather['duplicate_dates'].sum())}**", ""]

    L += ["## 8. Findings handed to the cleaning lead", ""]
    notes = []
    if rng["population = 0 (unknown)"]:
        notes.append(f"{rng['population = 0 (unknown)']} cities have population 0: treat as missing (project rule).")
    if rng["elevation missing"]:
        notes.append(f"{rng['elevation missing']} cities have no elevation: use `dem` as a fallback "
                     "(after fixing its -9999 values, see next point) or leave it missing, and document it.")
    if rng["dem = -9999 (no-data code)"]:
        notes.append(f"{rng['dem = -9999 (no-data code)']} cities have dem = -9999. This is a 'no data' code, "
                     "not a real height: convert it to missing before any use.")
    if len(same_names):
        notes.append(f"{len(same_names)} rows share the same name and country (listed in section 5): "
                     "compare their coordinates and population to decide if they are duplicates.")
    if dups["repeated geonameid"] or dups["fully identical rows"]:
        notes.append("Duplicate ids or rows exist: remove them and save them in `data/rejected/`.")
    if rng["outside Arab-world box (flag only)"]:
        notes.append(f"{rng['outside Arab-world box (flag only)']} points fall outside the rough Arab-world box: review manually.")
    if not notes:
        notes.append("No major problems found in the checks above.")
    L += [f"- {x}" for x in notes] + [""]
    return "\n".join(L)


# ---------------------------------------------------------------------- main
def run(config_path=None):
    cfg = load_config(config_path)
    setup_logging(cfg)
    zip_path = fetch_geonames_raw(cfg)           # reuses the raw snapshot if present
    enc = encoding_check(zip_path, cfg["geonames"]["member"])
    df = read_geonames(cfg, zip_path)
    miss = missing_share(df)
    check = verify_manifest(cfg)

    interim = ROOT / cfg["paths"]["interim"]
    interim.mkdir(parents=True, exist_ok=True)
    miss.rename("missing_pct").to_csv(interim / "missing_before.csv")  # reused for the "after" figure

    make_figures(df, miss, ROOT / "reports" / "figures")
    report = build_report(cfg, check, enc, enc["lines"], df, miss,
                          duplicates_summary(df), ranges_summary(df), weather_profile(cfg),
                          same_name_rows(df))
    out = ROOT / "reports" / "data_quality_report.md"
    out.write_text(report, encoding="utf-8")
    logging.info("Wrote %s", out)


if __name__ == "__main__":
    run()
