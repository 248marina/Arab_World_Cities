"""The 6 figures of Project 13 (pandas plotting), plus reports/visualization_notes.md.

    python src/figures.py

Runs after profiling and integration. Figures 1 and 2 are redrawn here with a before AND after view.
Reads data only; nothing under data/ is written.
"""
import logging
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ingestion import ROOT, load_config, setup_logging  # noqa: E402


def read(rel):
    return pd.read_csv(ROOT / rel)


def save(fig, out):
    fig.tight_layout()
    fig.savefig(out, dpi=130)
    plt.close(fig)


def fig01_missing(before, after, out):
    t = pd.DataFrame({"before cleaning": before.isna().mean() * 100,
                      "after cleaning": after.reindex(columns=before.columns).isna().mean() * 100})
    dropped = [c for c in before.columns if c not in after.columns]
    t.loc[dropped, "after cleaning"] = float("nan")
    t = t[(t.fillna(0) > 0).any(axis=1)].sort_values("before cleaning")
    t.index = [f"{c} (dropped)" if c in dropped else c for c in t.index]
    ax = t.plot.barh(figsize=(9, max(4, 0.45 * len(t))))
    ax.set_xlabel("Missing values (% of rows)")
    ax.set_ylabel("Column")
    ax.set_title("Missing values per column, before and after cleaning")
    save(ax.figure, out)
    return (f"Columns with missing values went from {int(before.isna().any().sum())} before cleaning to "
            f"{int(after.isna().any().sum())} after; {len(dropped)} columns were dropped. Nothing was imputed.")


def fig02_population(before, after, out):
    col = next(c for c in ("population_geonames", "population") if c in before.columns)
    t = pd.DataFrame({"before cleaning": before[col] / 1e6,
                      "after cleaning": after["population_geonames"] / 1e6})
    ax = t.plot.box(figsize=(8, 5))
    ax.set_ylabel("Population (millions)")
    ax.set_title("City population (GeoNames), before and after cleaning")
    save(ax.figure, out)
    return (f"Median population is {t['before cleaning'].median():.2f} M before cleaning ({len(before)} cities) "
            f"and {t['after cleaning'].median():.2f} M after ({len(after)} cities).")


def fig03_top20(cities, out):
    top = cities.nlargest(20, "population_millions").sort_values("population_millions")
    ax = top.plot.barh(x="city_name", y="population_millions", legend=False, figsize=(9, 7), color="#2a6f97")
    ax.set_xlabel("Population (millions, GeoNames)")
    ax.set_ylabel("City")
    ax.set_title("The 20 largest Arab cities")
    save(ax.figure, out)
    big = top.iloc[::-1]
    return (f"{big.iloc[0]['city_name']} is the largest city ({big.iloc[0]['population_millions']:.2f} M); "
            f"the top three hold {big['population_millions'].head(3).sum():.1f} M people.")


def fig04_monthly_lines(monthly, cities, out):
    six = cities.nlargest(6, "population_millions")["city_name"].tolist()
    piv = monthly[monthly["city_name"].isin(six)].pivot(index="month", columns="city_name", values="temp_mean_c")[six]
    ax = piv.plot(figsize=(9, 5.5), marker="o")
    ax.set_xticks(range(1, 13))
    ax.set_xlabel("Month of 2024")
    ax.set_ylabel("Mean temperature (deg C)")
    ax.set_title("Average monthly temperature, 6 largest cities")
    ax.legend(title="City", ncol=2)
    save(ax.figure, out)
    city = piv.max().idxmax()
    return (f"Among the 6 largest cities, {city} has the highest monthly mean ({piv[city].max():.1f} C); "
            f"{(piv.max() - piv.min()).idxmax()} has the widest range between its coldest and hottest month.")


def fig05_elevation(cities, out):
    ax = cities.plot.scatter(x="dem", y="annual_temp_mean_c", figsize=(9, 5.5), color="#d1495b")
    high = cities.loc[cities["dem"].idxmax()]
    ax.annotate(high["city_name"], (high["dem"], high["annual_temp_mean_c"]), fontsize=9,
                xytext=(-10, 6), textcoords="offset points", ha="right")
    ax.set_xlabel("Elevation (m, GeoNames digital elevation model 'dem')")
    ax.set_ylabel("Annual mean temperature, 2024 (deg C)")
    ax.set_title("Elevation against yearly average temperature")
    save(ax.figure, out)
    r = cities["dem"].corr(cities["annual_temp_mean_c"])
    return (f"The correlation between elevation and yearly temperature is {r:.2f}; the highest city is "
            f"{high['city_name']} ({high['dem']:.0f} m, {high['annual_temp_mean_c']:.1f} C).")


def fig_merge(integrated, wiki, out):
    matched = int(integrated["wiki_rank"].notna().sum())
    t = pd.Series({"Matched (both)": matched, "GeoNames only": len(integrated) - matched,
                   "Wikipedia only": len(wiki) - matched}).sort_values(ascending=False)
    ax = t.plot.bar(figsize=(8, 5), rot=0, color="#2a6f97")
    ax.bar_label(ax.containers[0])
    ax.set_xlabel("Merge result")
    ax.set_ylabel("Number of cities (rows)")
    ax.set_title("GeoNames and Wikipedia merge: matched against one side only")
    save(ax.figure, out)
    return (f"{matched} cities matched in both sources; {len(integrated) - matched} are only in GeoNames and "
            f"{len(wiki) - matched} only in Wikipedia.")


def run(cfg=None):
    cfg = cfg or load_config()
    fig_dir = ROOT / "reports" / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    cities = read("data/final/cities_transformed.csv")
    monthly = read("data/final/climate_monthly.csv")
    before = read("data/interim/cities_integrated.csv")
    after = read("data/interim/cities_clean.csv")
    wiki = read("data/interim/wikipedia_cities.csv")

    jobs = [
        ("fig01_missing_before_and_after_cleaning", lambda p: fig01_missing(before, after, p)),
        ("fig02_population_before_and_after_cleaning", lambda p: fig02_population(before, after, p)),
        ("fig03_merge_matched_vs_one_side", lambda p: fig_merge(before, wiki, p)),
        ("fig04_top_cities_population", lambda p: fig03_top20(cities, p)),
        ("fig05_monthly_temperature_6cities", lambda p: fig04_monthly_lines(monthly, cities, p)),
        ("fig06_elevation_vs_temperature", lambda p: fig05_elevation(cities, p)),
    ]
    notes = ["# Visualization notes", ""]
    for name, draw in jobs:
        finding = draw(fig_dir / f"{name}.png")
        logging.info("figure %s | finding: %s", name, finding)
        notes += [f"## {name}", "", f"![{name}](figures/{name}.png)", "", finding, ""]
    (ROOT / "reports" / "visualization_notes.md").write_text("\n".join(notes), encoding="utf-8")
    for old in ("fig04_monthly_temperature_heatmap.png", "fig05_temperature_vs_precipitation.png",
                "fig01_missing_before_cleaning.png", "fig02_population_before_cleaning.png"):        (fig_dir / old).unlink(missing_ok=True)
    logging.info("figures | wrote 6 figures and visualization_notes.md")


if __name__ == "__main__":
    c = load_config()
    setup_logging(c)
    run(c)