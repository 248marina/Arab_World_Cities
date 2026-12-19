"""Figures made from the FINAL tables (figures 3-5). Figures 1, 2 and 'merge' come from profiling / integration.

    python src/figures.py

Each figure answers one question; the finding is logged with the exact numbers so the README can quote them.
"""
import logging
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")                       # no pop-up windows, works on a server
import matplotlib.pyplot as plt
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ingestion import ROOT, load_config, setup_logging  # noqa: E402


def fig03_top_cities(cities, out):
    top = cities.sort_values("population_millions", ascending=False).head(10).iloc[::-1]
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.barh(top["city_name"] + " (" + top["country_code"] + ")", top["population_millions"], color="#2a6f97")
    ax.set_xlabel("Population, millions (GeoNames)")
    ax.set_title("The 10 largest Arab cities in the dataset")
    fig.tight_layout()
    fig.savefig(out, dpi=130)
    plt.close(fig)
    t = top.iloc[::-1]
    logging.info("figure fig03 | finding: %s (%.2f M) is the largest city and the top 3 (%s) hold %.1f M people; "
                 "the 10th, %s, has %.2f M", t.iloc[0]["city_name"], t.iloc[0]["population_millions"],
                 ", ".join(t["city_name"].head(3)), t["population_millions"].head(3).sum(),
                 t.iloc[-1]["city_name"], t.iloc[-1]["population_millions"])


def fig04_monthly_heatmap(monthly, cities, out):
    order = cities.sort_values("annual_temp_mean_c")["city_name"].tolist()
    piv = monthly.pivot(index="city_name", columns="month", values="temp_mean_c").loc[order]
    fig, ax = plt.subplots(figsize=(8, 9))
    im = ax.imshow(piv.values, aspect="auto", cmap="YlOrRd")
    ax.set_yticks(range(len(piv)))
    ax.set_yticklabels(piv.index, fontsize=7)
    ax.set_xticks(range(12))
    ax.set_xticklabels(["J", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D"])
    ax.set_title("Mean temperature by month, 2024 (cities sorted by annual mean)")
    fig.colorbar(im, ax=ax, label="deg C")
    fig.tight_layout()
    fig.savefig(out, dpi=130)
    plt.close(fig)
    hot = monthly.loc[monthly["temp_mean_c"].idxmax()]
    cold = monthly.loc[monthly["temp_mean_c"].idxmin()]
    logging.info("figure fig04 | finding: hottest city-month is %s in %s (%.1f C), coldest is %s in %s (%.1f C)",
                 hot["city_name"], hot["month_name"], hot["temp_mean_c"],
                 cold["city_name"], cold["month_name"], cold["temp_mean_c"])


def fig05_temp_vs_rain(cities, out):
    col = {"arid": "#d1495b", "semi-arid": "#edae49", "moist": "#00798c"}
    fig, ax = plt.subplots(figsize=(8, 5.5))
    for cls, g in cities.groupby("precip_class"):
        ax.scatter(g["annual_temp_mean_c"], g["annual_precip_mm"], label=f"{cls} ({len(g)})", color=col.get(cls, "grey"))
    for r in cities.nlargest(4, "annual_precip_mm").itertuples():
        ax.annotate(r.city_name, (r.annual_temp_mean_c, r.annual_precip_mm), fontsize=8, xytext=(4, 3),
                    textcoords="offset points")
    ax.set_xlabel("Annual mean temperature, deg C (2024)")
    ax.set_ylabel("Annual precipitation, mm (2024)")
    ax.set_title("Temperature and rain, one point per city")
    ax.legend(title="precip_class")
    fig.tight_layout()
    fig.savefig(out, dpi=130)
    plt.close(fig)
    share = cities["precip_class"].value_counts()
    wet = cities.loc[cities["annual_precip_mm"].idxmax()]
    logging.info("figure fig05 | finding: %d of %d cities are arid (< 250 mm); the wettest is %s with %.0f mm; "
                 "classes: %s", share.get("arid", 0), len(cities), wet["city_name"], wet["annual_precip_mm"],
                 share.to_dict())


def run(cfg=None):
    cfg = cfg or load_config()
    fig_dir = ROOT / "reports" / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    cities = pd.read_csv(ROOT / "data/processed/cities_transformed.csv")
    monthly = pd.read_csv(ROOT / "data/processed/climate_monthly.csv")
    fig03_top_cities(cities, fig_dir / "fig03_top_cities_population.png")
    fig04_monthly_heatmap(monthly, cities, fig_dir / "fig04_monthly_temperature_heatmap.png")
    fig05_temp_vs_rain(cities, fig_dir / "fig05_temperature_vs_precipitation.png")
    logging.info("figures | wrote 3 figures in %s (3 more come from profiling and integration)", fig_dir)


if __name__ == "__main__":
    c = load_config()
    setup_logging(c)
    run(c)
