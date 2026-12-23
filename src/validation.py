"""Validation stage: run the checks on the FINAL tables and write reports/validation_report.md.

    python src/validation.py

Every check returns (passed: bool, detail: str, failing_rows: DataFrame | None). The report lists each
check by name with PASS / FAIL, the evidence, and the failing rows (first 10) so a failure can be fixed.
`run(cfg)` returns True only if every check passed. Settings live in config.yaml -> validation:.
"""
import csv
import hashlib
import logging
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ingestion import ROOT, load_config, setup_logging  # noqa: E402

CITIES = "data/final/cities_transformed.csv"
MONTHLY = "data/final/climate_monthly.csv"
DAILY = "data/final/weather_daily_dates.csv"


def _read(rel):
    return pd.read_csv(ROOT / rel)


def _bad(df, mask, cols):
    cols = [c for c in cols if c in df.columns]
    return df.loc[mask, cols].head(10)


# --------------------------------------------------------------------- checks
def check_unique_keys(cfg, v):
    c = _read(CITIES)
    d1 = c["geoname_id"].duplicated(keep=False)
    d2 = c["row_id"].duplicated(keep=False)
    d3 = c.duplicated(["country_code", "city_name"], keep=False)
    bad = d1 | d2 | d3
    return (not bad.any(),
            f"duplicated geoname_id: {int(d1.sum())}, duplicated row_id: {int(d2.sum())}, "
            f"duplicated country+city: {int(d3.sum())} (of {len(c)} cities)",
            _bad(c, bad, ["row_id", "geoname_id", "city_name", "country_code"]))


def check_row_counts(cfg, v):
    c, m, w, d = _read(CITIES), _read(MONTHLY), _read("data/final/climate_monthly_wide.csv"), _read(DAILY)
    n, mo, days = v["expected_cities"], v["expected_months"], v["expected_days_per_city"]
    got = {"cities": len(c), "monthly": len(m), "wide": len(w), "daily": len(d)}
    exp = {"cities": n, "monthly": n * mo, "wide": n, "daily": n * days}
    bad = {k: (got[k], exp[k]) for k in got if got[k] != exp[k]}
    return (not bad,
            "rows found vs expected: " + ", ".join(f"{k} {got[k]}/{exp[k]}" for k in got)
            + (f" | MISMATCH {bad}" if bad else ""), None)


def check_reconciliation(cfg, v):
    """Row accounting across the stages: in = kept + rejected."""
    ci = len(_read("data/interim/cities_integrated.csv"))
    wi = len(_read("data/interim/weather_daily_with_cities.csv"))
    ck = len(_read("data/interim/cities_clean.csv"))
    wk = len(_read("data/interim/weather_clean.csv"))
    cr = len(_read("data/rejected/cities_rejected.csv"))
    wr = len(_read("data/rejected/weather_rejected.csv"))
    ct, dt_ = len(_read(CITIES)), len(_read(DAILY))
    tests = {
        f"cities {ci} = kept {ck} + rejected {cr}": ci == ck + cr,
        f"city-days {wi} = kept {wk} + rejected {wr}": wi == wk + wr,
        f"rejected cities = {v['expected_rejected_cities']}": cr == v["expected_rejected_cities"],
        f"rejected city-days = {v['expected_rejected_weather_rows']}": wr == v["expected_rejected_weather_rows"],
        f"transformation keeps every city ({ck} -> {ct})": ck == ct,
        f"transformation keeps every city-day ({wk} -> {dt_})": wk == dt_,
    }
    bad = [k for k, ok in tests.items() if not ok]
    return (not bad, "; ".join(f"{k}: {'ok' if ok else 'FAIL'}" for k, ok in tests.items()), None)


def check_population(cfg, v):
    c = _read(CITIES)
    bad = ((c["population_geonames"].isna()) | (c["population_geonames"] <= 0)
           | (c["population_wiki"].notna() & (c["population_wiki"] <= 0)))
    zero_text = int((c["population_wiki"] == 0).sum() + (c["population_geonames"] == 0).sum())
    return (not bad.any(),
            f"population_geonames must be > 0 on every city; population_wiki > 0 or empty "
            f"(0 means unknown and must be empty); zeros found: {zero_text}; bad rows: {int(bad.sum())}",
            _bad(c, bad, ["geoname_id", "city_name", "population_geonames", "population_wiki"]))


def check_coordinates_countries(cfg, v):
    c = _read(CITIES)
    allowed = set(v["allowed_country_codes"])
    bad = (~c["latitude"].between(-90, 90)) | (~c["longitude"].between(-180, 180)) \
        | (~c["country_code"].isin(allowed)) | c["country_name"].isna()
    return (not bad.any(),
            f"latitude in [-90,90], longitude in [-180,180], country in the {len(allowed)} Arab League codes; "
            f"bad rows: {int(bad.sum())}",
            _bad(c, bad, ["geoname_id", "city_name", "country_code", "latitude", "longitude"]))


def check_weather_ranges(cfg, v):
    d = _read(DAILY)
    lo, hi = cfg["cleaning"]["temperature_c"]
    plo, phi = cfg["cleaning"]["precipitation_mm"]
    t = d[["temperature_2m_max", "temperature_2m_min", "temperature_2m_mean"]]
    bad = (~t.apply(lambda s: s.between(lo, hi)).all(axis=1)) | (~d["precipitation_sum"].between(plo, phi)) \
        | (d["temperature_2m_min"] > d["temperature_2m_max"])
    return (not bad.any(),
            f"temperature in [{lo},{hi}] C, precipitation in [{plo},{phi}] mm, min <= max; "
            f"bad city-days: {int(bad.sum())} of {len(d)}",
            _bad(d, bad, ["row_id", "city_name", "date", "temperature_2m_max", "temperature_2m_min", "precipitation_sum"]))


def check_calendar(cfg, v):
    m = _read(MONTHLY)
    d = _read(DAILY)
    year = int(cfg["weather"]["start_date"][:4])
    cal = {mo: pd.Period(f"{year}-{mo:02d}").days_in_month for mo in range(1, 13)}
    months_per_city = m.groupby("geoname_id")["month"].nunique()
    bad_cities = months_per_city[months_per_city != v["expected_months"]]
    bad_days = m[m["days"] != m["month"].map(cal)]
    dups = d.duplicated(["geoname_id", "date"]).sum()
    per_city = d.groupby("geoname_id")["date"].nunique()
    bad_per_city = per_city[per_city != v["expected_days_per_city"]]
    ok = bad_cities.empty and bad_days.empty and dups == 0 and bad_per_city.empty
    return (ok,
            f"every city has {v['expected_months']} months (bad: {len(bad_cities)}); days per month match the "
            f"{year} calendar (bad rows: {len(bad_days)}; Feb = {cal[2]}); duplicate city-dates: {int(dups)}; "
            f"cities without {v['expected_days_per_city']} distinct days: {len(bad_per_city)}",
            bad_days[["city_name", "month", "days"]].head(10) if len(bad_days) else None)


def check_missing_values(cfg, v):
    c = _read(CITIES)
    cols = v["not_null_columns"]
    absent = [x for x in cols if x not in c.columns]
    miss = c[[x for x in cols if x in c.columns]].isna().sum()
    miss = miss[miss > 0]
    m, d = _read(MONTHLY), _read(DAILY)
    other = {"climate_monthly": int(m.isna().sum().sum()),
             "weather_daily (weather columns)": int(d[["temperature_2m_max", "temperature_2m_min",
                                                       "temperature_2m_mean", "precipitation_sum", "date"]].isna().sum().sum())}
    bad_rows = c[c[miss.index].isna().any(axis=1)] if len(miss) else None
    ok = not absent and miss.empty and not any(other.values())
    return (ok,
            f"{len(cols)} key columns of cities_transformed have no missing value (missing: {miss.to_dict() or 'none'}, "
            f"absent columns: {absent or 'none'}); other final tables: {other}. Empty founding/Wikipedia columns are "
            "allowed on purpose (8 cities have no Wikipedia row: nothing is imputed).",
            _bad(c, c[miss.index].isna().any(axis=1), ["geoname_id", "city_name"] + list(miss.index)) if len(miss) else None)


def check_wikipedia_separate(cfg, v):
    c = _read(CITIES)
    no_wiki = c["wiki_rank"].isna()
    bad = (no_wiki & c["population_wiki"].notna()) | (~no_wiki & c["population_wiki"].isna())
    # the two populations must not be copies of each other (no filling one from the other)
    same = c["population_wiki"].notna() & (c["population_wiki"] == c["population_geonames"])
    ok = not bad.any() and not same.any()
    return (ok,
            f"cities with a Wikipedia row: {int((~no_wiki).sum())}, without: {int(no_wiki.sum())}; "
            f"rows where population_wiki is filled without a Wikipedia match or the reverse: {int(bad.sum())}; "
            f"rows where population_wiki equals population_geonames (a sign of filling one from the other): {int(same.sum())}",
            _bad(c, bad | same, ["geoname_id", "city_name", "wiki_rank", "population_wiki", "population_geonames"]))


def check_raw_integrity(cfg, v):
    """Every raw file listed in MANIFEST.csv exists and still has its recorded sha256."""
    man = ROOT / cfg["paths"]["manifest"]
    rows = list(csv.DictReader(open(man, encoding="utf-8")))
    problems = []
    for r in rows:
        p = ROOT / r["file"].replace("\\", "/")
        if not p.exists():
            problems.append(f"missing {r['file']}")
            continue
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        if h != r["sha256"]:
            problems.append(f"hash mismatch {r['file']}")
    raw_files = {p.relative_to(ROOT).as_posix() for p in (ROOT / cfg["paths"]["raw"]).rglob("*")
                 if p.is_file() and p.resolve() != man.resolve()}
    listed = {r["file"].replace("\\", "/") for r in rows}
    unlisted = sorted(raw_files - listed)
    # the saved Wikipedia HTML is a raw file too; it is allowed to be outside the manifest only if it is the snapshot
    unlisted_real = [f for f in unlisted if not f.endswith(".html")]
    if unlisted_real:
        problems.append(f"raw files not in the manifest: {unlisted_real[:3]}")
    return (not problems,
            f"{len(rows)} manifest entries re-hashed, problems: {problems[:5] or 'none'}; "
            f"raw files on disk: {len(raw_files)}",
            None)


def _table_after(text, heading_regex):
    """Rows of the first markdown table after a heading."""
    m = re.search(heading_regex, text)
    if not m:
        return None
    rows = []
    for line in text[m.end():].splitlines():
        if line.startswith("|"):
            cells = [x.strip() for x in line.strip().strip("|").split("|")]
            if not set("".join(cells)) <= set("-: "):
                rows.append(cells)
        elif rows:
            break
    return rows[1:] if rows else None          # drop the header row


def check_readme_matches_data(cfg, v):
    """The README's 'Final tables' table must give the real rows and columns of every final file."""
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    rows = _table_after(text, r"## 6\. Final tables[^\n]*\n")
    if not rows:
        return False, "README.md has no '## 6. Final tables' table", None
    claimed = {}
    for cells in rows:
        f = cells[0].strip("`")
        claimed[f] = (int(cells[1].replace(",", "")), int(cells[2]))
    problems = []
    for rel in v["final_tables"]:
        df = _read(rel)
        if rel not in claimed:
            problems.append(f"{rel} is not in the README table")
        elif claimed[rel] != (len(df), df.shape[1]):
            problems.append(f"{rel}: README says {claimed[rel][0]} rows x {claimed[rel][1]} cols, "
                            f"data has {len(df)} x {df.shape[1]}")
    extra = [k for k in claimed if k not in v["final_tables"]]
    problems += [f"README lists {k} which is not a final table" for k in extra]
    return (not problems,
            f"{len(v['final_tables'])} final tables compared with the README; problems: {problems or 'none'}", None)


def check_data_dictionary(cfg, v):
    """Every column of every final table is described in the data dictionary, and nothing else is."""
    text = (ROOT / v["data_dictionary"]).read_text(encoding="utf-8")
    problems = []
    for rel in v["final_tables"]:
        name = Path(rel).name
        rows = _table_after(text, r"## `" + re.escape(name) + r"`[^\n]*\n")
        if rows is None:
            problems.append(f"{name}: no section in the data dictionary")
            continue
        documented = [r[0].strip("`") for r in rows]
        cols = list(_read(rel).columns)
        miss = [c for c in cols if c not in documented]
        extra = [c for c in documented if c not in cols]
        empty_desc = [r[0] for r in rows if len(r) < 4 or not r[3].strip()]
        if miss:
            problems.append(f"{name}: undocumented columns {miss}")
        if extra:
            problems.append(f"{name}: documented but not in the file {extra}")
        if empty_desc:
            problems.append(f"{name}: empty description {empty_desc}")
    return (not problems, f"{len(v['final_tables'])} tables checked column by column; problems: {problems or 'none'}", None)


CHECKS = [
    ("unique_keys", "City keys are unique (geoname_id, row_id, country + city)", check_unique_keys),
    ("row_counts", "Final tables have the expected number of rows", check_row_counts),
    ("reconciliation", "Row accounting: in = kept + rejected at every stage", check_reconciliation),
    ("population_valid", "Population is positive or empty, never 0", check_population),
    ("coordinates_countries", "Coordinates are valid and every city is in an Arab League country", check_coordinates_countries),
    ("weather_ranges", "Daily temperature and rain are inside the physical limits", check_weather_ranges),
    ("calendar_complete", "12 months per city, right days per month, 366 distinct days, no duplicates", check_calendar),
    ("no_missing_key_columns", "Key columns have no missing values", check_missing_values),
    ("wikipedia_not_mixed", "Wikipedia population is never used to fill GeoNames (or the reverse)", check_wikipedia_separate),
    ("raw_untouched", "Raw files still match the sha256 in MANIFEST.csv", check_raw_integrity),
    ("readme_matches_data", "README rows and columns match the final tables", check_readme_matches_data),
    ("data_dictionary_complete", "Data dictionary describes every column of every final table", check_data_dictionary),
]


# ------------------------------------------------------- published dictionary
def write_dictionary_csv(v):
    """Write data/final/data_dictionary.csv from the tables in reports/data_dictionary.md."""
    text = (ROOT / v["data_dictionary"]).read_text(encoding="utf-8")
    header, rows = None, []
    for rel in v["final_tables"]:
        name = Path(rel).name
        section = re.search(r"## `" + re.escape(name) + r"`[^\n]*\n", text)
        if not section:
            continue                              # reported by data_dictionary_complete
        head = next(x for x in text[section.end():].splitlines() if x.startswith("|"))
        header = header or ["file"] + [x.strip() for x in head.strip().strip("|").split("|")]
        for r in _table_after(text, re.escape(section.group(0))):
            rows.append([name] + [x.replace("`", "") for x in r])
    with open(ROOT / "data/final/data_dictionary.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


# --------------------------------------------------------------------- report
def run(cfg=None):
    cfg = cfg or load_config()
    v = cfg["validation"]
    write_dictionary_csv(v)
    results = []
    for key, title, fn in CHECKS:
        try:
            ok, detail, bad = fn(cfg, v)
        except Exception as e:                      # a crashing check is a failed check, not a skipped one
            ok, detail, bad = False, f"the check crashed: {type(e).__name__}: {e}", None
        results.append((key, title, bool(ok), detail, bad))
        logging.info("validation | %-26s | %s | %s", key, "PASS" if ok else "FAIL", detail[:200])

    passed = sum(r[2] for r in results)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
    L = ["# Validation report", "", f"Generated (UTC): {stamp}", "",
         f"**Result: {passed}/{len(results)} checks passed" + (" - ALL PASSED**" if passed == len(results) else " - FAILED**"),
         "", "Checks run on the final tables in `data/final/` and on the files they came from. "
         "Thresholds come from `config.yaml` (`validation:` and `cleaning:`).", "",
         "| # | check | result |", "|---|---|---|"]
    for i, (key, title, ok, _, _) in enumerate(results, 1):
        L.append(f"| {i} | `{key}`: {title} | {'PASS' if ok else '**FAIL**'} |")
    L += ["", "## Details", ""]
    for i, (key, title, ok, detail, bad) in enumerate(results, 1):
        L += [f"### {i}. {key} - {'PASS' if ok else 'FAIL'}", "", title + ".", "", f"Evidence: {detail}", ""]
        if bad is not None and len(bad):
            L += ["Failing rows (first 10):", "", "| " + " | ".join(bad.columns) + " |",
                  "|" + "---|" * len(bad.columns)]
            L += ["| " + " | ".join(str(x) for x in r) + " |" for r in bad.itertuples(index=False)]
            L.append("")
    out = ROOT / v["report"]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L), encoding="utf-8")
    logging.info("validation | %d/%d checks passed | report: %s", passed, len(results), out)
    return passed == len(results)


if __name__ == "__main__":
    c = load_config()
    setup_logging(c)
    sys.exit(0 if run(c) else 1)
