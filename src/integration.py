import datetime as dt
import glob
import json
import logging
import os
import re
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

import matplotlib
matplotlib.use("Agg")          # no pop-up windows when run from the pipeline
import pandas as pd

def display(obj):               # same display() calls as the notebook, but written to the log
    logging.info("\n%s", obj)

ROOT = Path(__file__).resolve().parents[1]


def make_key(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z0-9 ]", " ", s.lower())
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"^al ", "", s)
    return s


def md_table(df):
    df = df.fillna("")
    lines = ["| " + " | ".join(map(str, df.columns)) + " |",
             "|" + "---|" * len(df.columns)]
    for row in df.itertuples(index=False):
        lines.append("| " + " | ".join(str(v) for v in row) + " |")
    return "\n".join(lines)


def run():
    cities = pd.read_csv(ROOT / "data" / "interim" / "arab_cities_selected.csv")
    wiki   = pd.read_csv(ROOT / "data" / "interim" / "wikipedia_cities.csv")

    frames = []
    for f in sorted(glob.glob(str(ROOT / "data" / "raw" / "weather" / "openmeteo_*.json"))):
        with open(f, encoding="utf-8") as fh:
            data = json.load(fh)
        daily = data.pop("daily")
        data.pop("daily_units"), data.pop("generationtime_ms")

        frames.append(pd.DataFrame(daily).assign(
            geoname_id=int(os.path.basename(f).split("_")[1]),
            **{f"api_{k}": v for k, v in data.items()},
        ))
    weather = pd.concat(frames, ignore_index=True)

    for name, d in {"cities": cities, "wiki": wiki, "weather": weather}.items():
        logging.info("%s %s", name, d.shape)
        logging.info("missing values:\n%s", d.isna().sum()[lambda s: s > 0])

    logging.info("geonameid duplicated: %s", cities["geonameid"].duplicated().sum())
    logging.info("rows per city: %s", weather.groupby("geoname_id").size().unique())

    cities.rename(columns={"geonameid": "geoname_id" , "name": "city_name" , "alternatenames": "alternate_names" , "asciiname": "ascii_name"}, inplace=True)

    wiki.rename(columns={ "city_wiki_norm": "city_normalized" , "city_wiki_key": "city_key"  , "country_wiki": "country" , "population": "population_wiki"}, inplace=True)

    cities["city_key"] = cities["ascii_name"].map(make_key)

    for name, d in {"cities": cities, "wiki": wiki}.items():
        logging.info("%s | duplicated (country+key): %s | missing key: %s", name,
                     d.duplicated(["country_code", "city_key"]).sum(),
                     d["city_key"].isna().sum() + (d["city_key"] == "").sum())

    m1 = cities.merge(wiki, on=["country_code", "city_key"], how="outer",
                      indicator=True, suffixes=("_geonames", "_wiki"),
                      validate="one_to_one")
    logging.info("%s %s", len(m1), m1["_merge"].value_counts().to_dict())
    display(m1.loc[m1["_merge"] == "left_only",  ["country_code", "city_key"]])
    display(m1.loc[m1["_merge"] == "right_only", ["country_code", "city_key"]])
    display(m1.head(15))

    both = m1[m1["_merge"] == "both"]
    exact_links = pd.DataFrame({
        "geoname_id": both["geoname_id"].astype(int),
        "wiki_rank":  both["wiki_rank"].astype(int),
        "method":     "exact",
        "score":      1.0,
    })

    # اللي فضل من غير مقابل في كل جدول
    left_only  = cities[~cities["geoname_id"].isin(exact_links["geoname_id"])]
    right_only = wiki[~wiki["wiki_rank"].isin(exact_links["wiki_rank"])]

    logging.info("exact matched : %s", len(exact_links))
    logging.info("GeoNames only : %s", len(left_only))
    logging.info("Wikipedia only: %s", len(right_only))

    rows = []
    for l in left_only.itertuples():
        alt = [] if pd.isna(l.alternate_names) else str(l.alternate_names).split(",")
        aliases = {make_key(a) for a in alt} - {""}

        same_country = right_only[right_only["country_code"] == l.country_code]
        for r in same_country.itertuples():
            is_alias   = r.city_key in aliases
            similarity = SequenceMatcher(None, l.city_key, r.city_key).ratio()
            rows.append({
                "geoname_id":    int(l.geoname_id),
                "geonames_name": l.ascii_name,
                "wiki_rank":     int(r.wiki_rank),
                "wiki_name":     r.city_wiki,
                "country_code":  l.country_code,
                "method":        "alias" if is_alias else "similarity",
                "score":         1.0 if is_alias else round(similarity, 2)
            })

    CAND_COLS = ["geoname_id", "geonames_name", "wiki_rank", "wiki_name",
                 "country_code", "method", "score"]
    # fixed columns so an empty `rows` still gives a table with columns
    candidates = (pd.DataFrame(rows, columns=CAND_COLS)
                  .sort_values("score", ascending=False))
    logging.info("%s candidate pairs", len(candidates))
    display(candidates)

    ACCEPT, REVIEW = 0.85, 0.60

    used_geo, used_wiki, chosen = set(), set(), []
    for row in candidates.itertuples():
        if row.score < REVIEW:
            continue                                   
        if row.geoname_id in used_geo or row.wiki_rank in used_wiki:
            continue                                  
        used_geo.add(row.geoname_id)
        used_wiki.add(row.wiki_rank)
        status = "accepted" if row.score >= ACCEPT else "needs_review"
        chosen.append({**row._asdict(), "status": status})

    PAIR_COLS = CAND_COLS + ["status"]
    # fixed columns: drops the itertuples "Index" and keeps columns even if chosen == []
    pairs = pd.DataFrame(chosen).reindex(columns=PAIR_COLS)
    display(pairs)

    manual = {}

    decision_map = {"accept": "accepted", "reject": "rejected"}
    pairs["status"] = [decision_map.get(manual.get(name), status)
                       for name, status in zip(pairs["geonames_name"], pairs["status"])]
    logging.info("%s", pairs["status"].value_counts().to_dict())

    accepted = pairs[pairs["status"] == "accepted"]
    fuzzy_links = (accepted[["geoname_id", "wiki_rank", "method", "score"]]
                   .astype({"geoname_id": "int64", "wiki_rank": "int64", "score": "float64"}))

    links = pd.concat([exact_links, fuzzy_links], ignore_index=True)

    assert links["geoname_id"].is_unique, "a GeoNames city is linked twice"
    assert links["wiki_rank"].is_unique,  "a Wikipedia city is linked twice"
    logging.info("%s linked cities", len(links))
    logging.info("%s", links["method"].value_counts().to_dict())
    display(links.head(10))

    wk = (wiki[["wiki_rank", "city_wiki", "population_wiki"]])

    master = (cities.rename(columns={"population": "population_geonames"})
              .merge(links, on="geoname_id", how="left", validate="one_to_one")
              .merge(wk, on="wiki_rank", how="left", validate="many_to_one")
              .rename(columns={"method": "match_method", "score": "match_score"}))

    master["pop_ratio"] = (master["population_wiki"] / master["population_geonames"]).round(2) 
    #A ratio far from 1 (above 2 or below 0.5) usually means there is a gap between the two sources use

    assert len(master) == len(cities), "master must have one row per GeoNames city"
    logging.info("master rows: %s", len(master))
    logging.info("with Wikipedia match: %s", master["wiki_rank"].notna().sum())
    display(master.head(10))

    keep = ["geoname_id", "city_name", "country_code",
            "latitude", "longitude", "dem", "timezone",
            "population_geonames", "population_wiki", "match_method"]

    city_day = master[keep].merge(weather, on="geoname_id", how="left",
                                  indicator=True, validate="one_to_many")

    assert len(city_day) == len(weather), "city_day must have one row per weather day"
    logging.info("city_day rows: %s", len(city_day))
    logging.info("cities with weather: %s of %s",
                 (city_day["_merge"] == "both").groupby(city_day["geoname_id"]).any().sum(), len(master))
    city_day = city_day.drop(columns="_merge")
    display(city_day)

    counts = pd.DataFrame({
        "Exact key only":[len(exact_links), len(left_only),len(right_only)],
        "Exact + accepted fuzzy": [len(links),len(cities) - len(links), len(wiki) - len(links)],
    }, index=["Matched (both sources)", "GeoNames only", "Wikipedia only"])
    display(counts)

    ax = counts.plot.bar(figsize=(8, 5), rot=0, color=["#8172B2", "#55A868"])
    ax.set_title("GeoNames x Wikipedia merge: matched rows vs rows found in one source only")
    ax.set_xlabel("Merge result")
    ax.set_ylabel("Number of cities (rows)")
    for c in ax.containers:
        ax.bar_label(c)
    ax.figure.tight_layout()

    still_geonames = cities[~cities["geoname_id"].isin(links["geoname_id"])][["country_code", "ascii_name", "population"]]
    still_wiki     = wiki[~wiki["wiki_rank"].isin(links["wiki_rank"])][["country_code", "city_wiki", "population_wiki"]]

    logging.info("GeoNames cities without Wikipedia row: %s", len(still_geonames))
    display(still_geonames)
    logging.info("Wikipedia cities without GeoNames city: %s", len(still_wiki))
    display(still_wiki)

    rejected = (wiki[~wiki["wiki_rank"].isin(links["wiki_rank"])]
                .assign(reject_reason="no GeoNames match among the selected cities"))
    (ROOT / "data" / "rejected").mkdir(parents=True, exist_ok=True)
    rejected.to_csv(ROOT / "data" / "rejected" / "wikipedia_unmatched.csv", index=False, encoding="utf-8")
    assert len(wiki) == len(links) + len(rejected), "wiki rows do not reconcile"

    big = master[(master["pop_ratio"] > 2) | (master["pop_ratio"] < 0.5)]

    logging.info("matched cities: %s | median ratio (wiki / geonames): %s",
                 master["pop_ratio"].notna().sum(), master["pop_ratio"].median()) # e.g. 1.3 means Wikipedia's figure is usually about 30% higher than GeoNames
    logging.info("cities where the two differ by more than 2x: %s", len(big))
    display(big[["city_name", "country_code", "population_geonames", "population_wiki", "pop_ratio"]])

    OUT = ROOT / "data" / "interim"
    OUT.mkdir(exist_ok=True)

    master.to_csv(OUT / "cities_integrated.csv", index=False, encoding="utf-8")
    city_day.to_csv(OUT / "weather_daily_with_cities.csv", index=False, encoding="utf-8")
    pairs.to_csv(OUT / "city_match_review.csv", index=False, encoding="utf-8")
    logging.info("saved to %s", OUT.resolve())

    FIG_DIR = ROOT / "reports" / "figures"
    FIG_DIR.mkdir(parents=True, exist_ok=True)

    ax.figure.savefig(FIG_DIR / "fig_merge_matched_vs_one_side.png", dpi=150, bbox_inches="tight")
    logging.info("figure saved to %s", (FIG_DIR / "fig_merge_matched_vs_one_side.png").resolve())

    both_n  = int((m1["_merge"] == "both").sum())
    left_n  = int((m1["_merge"] == "left_only").sum())
    right_n = int((m1["_merge"] == "right_only").sum())
    with_weather = int(master["geoname_id"].isin(weather["geoname_id"]).sum())

    merge_stats = pd.DataFrame([
        {"merge": "GeoNames x Wikipedia (diagnostic, outer)", "keys": "country_code + city_key",
         "cardinality": "one_to_one", "left rows": len(cities), "right rows": len(wiki),
         "rows after": len(m1), "matched": both_n, "left only": left_n, "right only": right_n},
        {"merge": "cities + match links", "keys": "geoname_id",
         "cardinality": "one_to_one", "left rows": len(cities), "right rows": len(links),
         "rows after": len(master), "matched": int(master["wiki_rank"].notna().sum()),
         "left only": int(master["wiki_rank"].isna().sum()), "right only": 0},
        {"merge": "+ Wikipedia columns", "keys": "wiki_rank",
         "cardinality": "many_to_one", "left rows": len(master), "right rows": len(wiki),
         "rows after": len(master), "matched": int(master["population_wiki"].notna().sum()),
         "left only": int(master["population_wiki"].isna().sum()), "right only": "not attached"},
        {"merge": "cities + daily weather", "keys": "geoname_id",
         "cardinality": "one_to_many", "left rows": len(master), "right rows": len(weather),
         "rows after": len(city_day), "matched": with_weather,
         "left only": len(master) - with_weather, "right only": 0},
    ])

    checks = pd.DataFrame([
        ("a GeoNames city is linked at most once",bool(links["geoname_id"].is_unique)),
        ("a Wikipedia city is linked at most once",bool(links["wiki_rank"].is_unique)),
        ("cities table: one row per GeoNames city",len(master) == len(cities)),
        ("city_day: one row per weather day",len(city_day) == len(weather)),
        ("every city has weather",with_weather == len(master)),
    ], columns=["check", "passed"])

    pair_cols = ["geonames_name", "wiki_name", "country_code", "method", "score", "status"]

    L = []
    L += ["# Integration report", "",
          f"Generated (UTC): {dt.datetime.now(dt.timezone.utc):%Y-%m-%d %H:%M}", "",
          "Sources joined: GeoNames cities (base table), Wikipedia city table, Open-Meteo daily weather.", ""]

    L += ["## 1. Merges", "",
          "Every merge uses an explicit cardinality check (`validate=`) and the row counts before and after are listed.", "",
          md_table(merge_stats), "",
          "Checks:", "", md_table(checks), ""]

    L += ["## 2. Fuzzy matching (inside the same country only)", "",
          "Key = `country_code` + normalized city name. Cities with no exact key match were compared with the unmatched "
          "cities of the other source in the same country, in this order: (1) alias: the Wikipedia name is one of the "
          "GeoNames alternate names, (2) string similarity (`difflib.SequenceMatcher`).", "",
          f"- Exact key matches: {len(exact_links)}",
          f"- Candidate pairs scored: {len(candidates)}",
          f"- Thresholds: accepted at {ACCEPT} or above, manual review from {REVIEW} to {ACCEPT}, ignored below {REVIEW}",
          f"- Accepted pairs: {int((pairs['status'] == 'accepted').sum())}, "
          f"needing review: {int((pairs['status'] == 'needs_review').sum())}", "",
          md_table(pairs[pair_cols]), "",
          "The same table is saved as `data/interim/city_match_review.csv`.", ""]

    L += ["## 3. Result of the main merge (GeoNames x Wikipedia)", "",
          md_table(counts.reset_index().rename(columns={"index": "result"})), "",
          "![Matched rows vs rows found in one source only](figures/fig_merge_matched_vs_one_side.png)", ""]

    L += ["## 4. Cities still unmatched", "",
          f"**GeoNames cities without a Wikipedia row: {len(still_geonames)}.** They stay in the final cities table "
          "with empty Wikipedia columns.", "",
          md_table(still_geonames), "",
          f"**Wikipedia cities without a GeoNames city: {len(still_wiki)}.** They are not part of the final table; "
          "they are saved with a reject reason in `data/rejected/`.", "",
          md_table(still_wiki), "",
          f"Reconciliation: GeoNames {len(cities)} = {len(links)} linked + {len(still_geonames)} without Wikipedia row. "
          f"Wikipedia {len(wiki)} = {len(links)} linked + {len(still_wiki)} unmatched.", ""]

    L += ["## 5. Population: GeoNames vs Wikipedia (matched cities)", "",
          "Both columns are kept (`population_geonames`, `population_wiki`). The sources use different definitions "
          "(city proper vs metropolitan area), so neither overwrites the other.", "",
          f"- Matched cities compared: {int(master['pop_ratio'].notna().sum())}",
          f"- Median ratio Wikipedia / GeoNames: {master['pop_ratio'].median():.2f}",
          f"- Cities where the two differ by more than 2x (or less than half): {len(big)}", "",
          md_table(big[["city_name", "country_code", "population_geonames", "population_wiki", "pop_ratio"]]), ""]

    outputs = pd.DataFrame([
        {"output": "data/interim/cities_integrated.csv", "rows": len(master), "columns": master.shape[1],
         "grain": "one row per city"},
        {"output": "data/interim/weather_daily_with_cities.csv", "rows": len(city_day), "columns": city_day.shape[1],
         "grain": "one row per city and day"},
        {"output": "data/interim/city_match_review.csv", "rows": len(pairs), "columns": pairs.shape[1],
         "grain": "one row per fuzzy pair"},
        {"output": "data/rejected/wikipedia_unmatched.csv", "rows": len(rejected), "columns": rejected.shape[1],
         "grain": "one row per unmatched Wikipedia city"},
    ])
    L += ["## 6. Output files", "", md_table(outputs), ""]

    report_path = ROOT / "reports" / "integration_report.md"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(L), encoding="utf-8")
    logging.info("report written to %s", report_path.resolve())
    logging.info("%s lines | merges: %s | checks passed: %s/%s", len(L), len(merge_stats),
                 int(checks["passed"].sum()), len(checks))

    return master, city_day


if __name__ == "__main__":
    from ingestion import load_config, setup_logging     # same logger as the other stages
    setup_logging(load_config())
    run()
