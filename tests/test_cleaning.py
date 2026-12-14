"""Tests for the cleaning stage (Project 13).

Run:  python tests/test_cleaning.py

Three kinds of proof:
  1. the accounting of a real run: input rows = final rows + rejected rows
  2. traceability: a random output row is replayed from its input row through the
     changelog's per-cell trace and must come out identical
  3. every rule that found nothing in the real data is fired here on purpose:
     population 0, dem -9999, duplicates, a PPLX near-duplicate, an invalid weather
     row, an unreviewed fuzzy pair, a column empty in every row
"""
import random
import shutil
import sys
import tempfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import cleaning as C          # noqa: E402

INPUTS = ["cities_integrated.csv", "weather_daily_with_cities.csv", "city_match_review.csv"]
PASSED = []


def check(label, condition, detail=""):
    assert condition, f"{label}: {detail}"
    PASSED.append(label)
    print(f"PASS: {label}")


def run_in_temp():
    """Run the whole stage on the repo's real inputs, writing into a throw-away root."""
    tmp = Path(tempfile.mkdtemp(prefix="cleaning-test-"))
    (tmp / "data" / "interim").mkdir(parents=True)
    (tmp / "data" / "raw").mkdir(parents=True)
    shutil.copy(ROOT / "config.yaml", tmp / "config.yaml")
    for name in INPUTS:
        shutil.copy(ROOT / "data" / "interim" / name, tmp / "data" / "interim" / name)
    return tmp, C.run(config_path=tmp / "config.yaml", root=tmp)


def as_number(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def same_cell(a, b):
    a, b = C.fmt(a), C.fmt(b)
    if a == b:
        return True
    na, nb = as_number(a), as_number(b)
    return na is not None and nb is not None and na == nb


# ---------------------------------------------------------------- 1. real run
def test_real_run_accounting():
    tmp, res = run_in_temp()
    c, w = res["recon"]["cities"], res["recon"]["weather"]
    check("cities: input = final + rejected", c["input"] == c["clean"] + c["rejected"],
          f"{c}")
    check("weather: input = final + rejected", w["input"] == w["clean"] + w["rejected"], f"{w}")
    check("weather: final = days per city x cities",
          w["clean"] == res["policy"]["days_per_city"] * c["clean"],
          f"{w['clean']} vs {res['policy']['days_per_city']} x {c['clean']}")
    check("every rejected row has a reason",
          res["cities_rejected"]["reject_reason"].str.len().gt(0).all()
          and res["weather_rejected"]["reject_reason"].str.len().gt(0).all())
    check("row_id unique in both clean files",
          res["cities_clean"]["row_id"].is_unique and res["weather_clean"]["row_id"].is_unique)
    check("one row per city", res["cities_clean"]["geoname_id"].is_unique)
    check("weather only for clean cities",
          set(res["weather_clean"]["geoname_id"]).issubset(set(res["cities_clean"]["geoname_id"])))
    check("every city has weather",
          set(res["cities_clean"]["geoname_id"]) == set(res["weather_clean"]["geoname_id"]))
    for name in ["cities_clean.csv", "weather_clean.csv"]:
        check(f"cleaned data written: {name}", (tmp / "data" / "interim" / name).exists())
    for name in ["cleaning_changelog.csv", "cleaning_trace.csv", "cities_review.csv"]:
        check(f"audit document written: {name}", (tmp / "reports" / name).exists())
    interim_files = sorted(p.name for p in (tmp / "data" / "interim").iterdir())
    check("data/interim holds the cleaned data and no audit document",
          set(interim_files) == set(INPUTS) | {"cities_clean.csv", "weather_clean.csv"},
          interim_files)
    for name in ["cities_rejected.csv", "weather_rejected.csv"]:
        check(f"rejected written: {name}", (tmp / "data" / "rejected" / name).exists())
    ch = pd.read_csv(tmp / "reports" / "cleaning_changelog.csv", dtype=str)
    check("changelog columns start with the brief's names",
          list(ch.columns[:6]) == ["step", "column", "rule", "rows_affected", "before", "after"],
          list(ch.columns))
    check("changelog has a row per step with a column, a rule and a count",
          ch["column"].notna().all() and ch["rule"].notna().all()
          and ch["rows_affected"].notna().all() and len(ch) == len(res["audit"].steps))
    check("the changelog covers every step the code ran",
          set(ch["step_no"]) == {s["step_no"] for s in res["audit"].steps})
    shutil.rmtree(tmp, ignore_errors=True)


def test_random_rows_replay():
    """Take three random output rows and rebuild each one from its input row."""
    tmp, res = run_in_temp()
    src = pd.read_csv(tmp / "data" / "interim" / "cities_integrated.csv", dtype=str,
                      keep_default_na=False)
    out = pd.read_csv(tmp / "data" / "interim" / "cities_clean.csv", dtype=str,
                      keep_default_na=False)
    trace = pd.read_csv(tmp / "reports" / "cleaning_trace.csv", dtype=str,
                        keep_default_na=False)
    rng = random.Random(13)
    for row_id in rng.sample(list(out["row_id"]), 3):
        row = out.loc[out["row_id"] == row_id].iloc[0]
        source_row = int(row["source_row"])
        check(f"{row_id}: source_row points inside the input file",
              1 <= source_row <= len(src))
        values = {c: src.iloc[source_row - 1][c] for c in src.columns}
        for _, t in trace.loc[trace["row_id"] == row_id].iterrows():
            check(f"{row_id}: trace '{t['step_no']}' on {t['column']} starts from the value "
                  f"the row really had", same_cell(values.get(t["column"]), t["before"]),
                  f"{values.get(t['column'])!r} vs {t['before']!r}")
            values[t["column"]] = t["after"]
        for col in out.columns:
            if col in ("row_id", "source_row"):
                continue
            check(f"{row_id}: {col} rebuilt from the input + changelog equals the output",
                  same_cell(values.get(col), row[col]),
                  f"rebuilt {values.get(col)!r} vs output {row[col]!r}")
    shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------ 2. rules fired on purpose
def base_cities(n=4):
    return pd.read_csv(ROOT / "data" / "interim" / "cities_integrated.csv").head(n).copy()


def base_weather(n=6):
    return pd.read_csv(ROOT / "data" / "interim" / "weather_daily_with_cities.csv").head(n).copy()


def test_no_data_codes_and_empty_column():
    df = base_cities()
    df.loc[0, "population_geonames"] = 0
    df.loc[1, "dem"] = -9999
    df["cc2"] = None
    audit = C.Audit()
    clean, rejected, review = C.clean_cities(df, pd.DataFrame(), C.POLICY, audit)
    check("population 0 becomes missing",
          pd.isna(clean.loc[clean["source_row"] == 1, "population_geonames"]).all())
    check("dem -9999 becomes missing",
          pd.isna(clean.loc[clean["source_row"] == 2, "dem"]).all())
    check("a column empty in every row is dropped", "cc2" not in clean.columns)
    check("the no-data steps are in the changelog with a count",
          any(s["step_no"] == "C05" and s["rows_touched"] == 1 for s in audit.steps)
          and any(s["step_no"] == "C06" and s["rows_touched"] == 1 for s in audit.steps))
    check("synthetic cities: input = final + rejected",
          len(df) == len(clean) + len(rejected), f"{len(df)} vs {len(clean)}+{len(rejected)}")


def test_duplicates_are_rejected():
    df = base_cities(3)
    doubled = pd.concat([df, df.iloc[[1]]], ignore_index=True)
    clean, rejected, _ = C.clean_cities(doubled, pd.DataFrame(), C.POLICY, C.Audit())
    check("an exact duplicate row is rejected", len(rejected) == 1 and len(clean) == 3,
          f"{len(clean)} clean, {len(rejected)} rejected")
    check("the rejected duplicate carries a reason",
          rejected["reject_reason"].str.len().gt(0).all())
    same_id = pd.concat([df, df.iloc[[2]].assign(city_name="Same id, other name")],
                        ignore_index=True)
    clean2, rejected2, _ = C.clean_cities(same_id, pd.DataFrame(), C.POLICY, C.Audit())
    check("a repeated geoname_id is rejected", len(rejected2) == 1 and len(clean2) == 3)


def test_near_duplicate_section_is_rejected():
    df = base_cities(2)
    section = df.iloc[[0]].copy()
    section["geoname_id"] = 999999
    section["city_name"] = "Test Section"
    section["ascii_name"] = "Test Section"
    section["city_key"] = "test section"
    section["feature_code"] = "PPLX"
    section["latitude"] = float(df["latitude"].iloc[0]) + 0.005      # ~0.5 km away
    grown = pd.concat([df, section], ignore_index=True)
    clean, rejected, _ = C.clean_cities(grown, pd.DataFrame(), C.POLICY, C.Audit())
    check("a PPLX section 0.5 km from a city in the same country is rejected",
          len(rejected) == 1 and int(rejected["geoname_id"].iloc[0]) == 999999,
          rejected[["geoname_id", "reject_reason"]].to_dict("records"))
    check("the real city of the pair is kept", 999999 not in set(clean["geoname_id"]))
    far = section.copy()
    far["latitude"] = float(df["latitude"].iloc[0]) + 0.5            # ~55 km away
    kept, rejected3, _ = C.clean_cities(pd.concat([df, far], ignore_index=True),
                                        pd.DataFrame(), C.POLICY, C.Audit())
    check("distance alone does not reject a row", len(rejected3) == 0 and len(kept) == 3)


def test_unreviewed_fuzzy_pair_is_not_trusted():
    df = base_cities(3)
    rank = int(df["wiki_rank"].iloc[0])
    review = pd.DataFrame([{"geoname_id": int(df["geoname_id"].iloc[0]), "wiki_rank": rank,
                            "status": "needs_review"}])
    clean, _, flags = C.clean_cities(df, review, C.POLICY, C.Audit())
    row = clean.loc[clean["source_row"] == 1].iloc[0]
    check("a pair below the accept threshold keeps no Wikipedia population",
          pd.isna(row["population_wiki"]) and pd.isna(row["wiki_rank"]))
    check("the pair is marked review_pending", row["match_method"] == "review_pending")
    check("the pair is listed for a human", "fuzzy_match_pending" in set(flags["flag"]))


def test_bad_weather_rows_are_rejected():
    w = base_weather(6)
    w.loc[0, "temperature_2m_min"] = w.loc[0, "temperature_2m_max"] + 5     # min above max
    w.loc[1, "precipitation_sum"] = -1                                     # negative rain
    w.loc[2, "temperature_2m_max"] = 99                                    # impossible
    w.loc[3, "temperature_2m_mean"] = None                                 # missing value
    exact = w.iloc[[4]]                                   # byte-for-byte copy of a row
    dup = w.iloc[[4]].copy()                              # same city and date, other value
    dup["precipitation_sum"] = 0.0 if float(dup["precipitation_sum"].iloc[0]) != 0.0 else 1.0
    orphan = w.iloc[[5]].copy()
    orphan["geoname_id"] = 1                                               # city not in the table
    grown = pd.concat([w, exact, dup, orphan], ignore_index=True)
    gid = int(w["geoname_id"].iloc[0])
    cities = base_cities(40)
    cities = cities.loc[cities["geoname_id"] == gid]
    clean, rejected, _ = C.clean_weather(grown, cities, C.POLICY, C.Audit(),
                                         date_range=("2024-01-01", "2024-12-31"))
    reasons = " | ".join(rejected["reject_reason"].astype(str))
    check("min above max is rejected", "min is above" in reasons, reasons)
    check("negative precipitation is rejected", "precipitation outside" in reasons, reasons)
    check("a 99 C day is rejected", "plausible range" in reasons, reasons)
    check("a missing required value is rejected", "is missing" in reasons, reasons)
    check("an exact copy of a row is rejected", "identical to an earlier row" in reasons, reasons)
    check("a second row for the same city and date is rejected",
          "same city and same date" in reasons, reasons)
    check("weather for a city that is not in the clean table is rejected",
          "not in cities_clean" in reasons, reasons)
    check("synthetic weather: input = final + rejected",
          len(grown) == len(clean) + len(rejected), f"{len(grown)} vs {len(clean)}+{len(rejected)}")


def test_empty_input_does_not_crash():
    empty = base_cities(0)
    clean, rejected, flags = C.clean_cities(empty, pd.DataFrame(), C.POLICY, C.Audit())
    check("an empty cities table returns empty frames", len(clean) == 0 and len(rejected) == 0)
    clean_w, rejected_w, _ = C.clean_weather(base_weather(0), base_cities(1), C.POLICY, C.Audit())
    check("an empty weather table returns empty frames",
          len(clean_w) == 0 and len(rejected_w) == 0)


def main():
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            print(f"\n--- {name}")
            fn()
    print(f"\nAll {len(PASSED)} checks passed.")


if __name__ == "__main__":
    main()
