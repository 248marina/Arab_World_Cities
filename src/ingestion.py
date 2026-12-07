"""Stage 1 - Ingestion, files part (Project 13: Arab World Cities Dataset).

Owner: person 1 (Files & profiling lead).

1. GeoNames cities15000: download once, keep raw zip untouched, read it with
   column names from the GeoNames readme, keep Arab League countries only.
2. Every raw file is recorded in data/raw/MANIFEST.csv (sha256, rows, ...).
3. Save the selected cities table (hand-off file for the API lead).

Offline re-run: if a raw file already exists it is reused, nothing is downloaded.
Run:  python src/ingestion.py
"""
import csv
import hashlib
import io
import logging
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests
import yaml

ROOT = Path(__file__).resolve().parents[1]

# Column names taken from the GeoNames readme (the file has no header row)
GEONAMES_COLUMNS = [
    "geonameid", "name", "asciiname", "alternatenames", "latitude", "longitude",
    "feature_class", "feature_code", "country_code", "cc2",
    "admin1_code", "admin2_code", "admin3_code", "admin4_code",
    "population", "elevation", "dem", "timezone", "modification_date",
]
MANIFEST_FIELDS = ["file", "source_url", "retrieved_at_utc", "sha256", "rows", "notes"]


# ----------------------------------------------------------------- helpers
def load_config(path=None):
    with open(path or ROOT / "config.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def setup_logging(cfg):
    log_path = ROOT / cfg["paths"]["log"]
    log_path.parent.mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
    fmt.converter = time.gmtime  # timestamps in UTC
    handlers = [logging.FileHandler(log_path, encoding="utf-8"), logging.StreamHandler()]
    for h in handlers:
        h.setFormatter(fmt)
    logging.basicConfig(level=logging.INFO, handlers=handlers, force=True)


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def add_to_manifest(cfg, file_path, source_url, rows, notes=""):
    """Shared with the other team members: they call this after saving a raw file."""
    manifest = ROOT / cfg["paths"]["manifest"]
    manifest.parent.mkdir(parents=True, exist_ok=True)
    rel = Path(file_path).relative_to(ROOT).as_posix()
    if manifest.exists():  # do not register the same file twice
        with open(manifest, encoding="utf-8") as f:
            if any(r["file"].replace("\\", "/") == rel for r in csv.DictReader(f)):
                return
    new = not manifest.exists()
    with open(manifest, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=MANIFEST_FIELDS)
        if new:
            w.writeheader()
        w.writerow({"file": rel, "source_url": source_url, "retrieved_at_utc": utc_now(),
                    "sha256": sha256_of(file_path), "rows": rows, "notes": notes})


# ------------------------------------------------------- 1) GeoNames file
def fetch_geonames_raw(cfg):
    """Return path of the raw GeoNames zip; download only if no snapshot exists."""
    raw_dir = ROOT / cfg["paths"]["raw"]
    raw_dir.mkdir(parents=True, exist_ok=True)
    existing = sorted(raw_dir.glob("cities15000_*.zip"))
    if existing:
        logging.info("Using existing raw snapshot %s (offline mode)", existing[-1].name)
        return existing[-1]
    url = cfg["geonames"]["url"]
    logging.info("Downloading %s", url)
    r = requests.get(url, headers={"User-Agent": cfg["http"]["user_agent"]},
                     timeout=cfg["http"]["timeout_s"])
    r.raise_for_status()
    path = raw_dir / f"cities15000_{datetime.now(timezone.utc):%Y%m%d}.zip"
    path.write_bytes(r.content)
    with zipfile.ZipFile(path) as z:
        rows = sum(1 for _ in z.open(cfg["geonames"]["member"]))
    add_to_manifest(cfg, path, url, rows, "GeoNames cities with population > 15000, no header")
    return path


def read_geonames(cfg, zip_path):
    """Read raw file with explicit column names, keep Arab League countries."""
    with zipfile.ZipFile(zip_path) as z:
        with z.open(cfg["geonames"]["member"]) as f:
            df = pd.read_csv(
                io.TextIOWrapper(f, encoding="utf-8"), sep="\t", header=None,
                names=GEONAMES_COLUMNS, dtype=str,
                keep_default_na=False,  # no NaN conversion (e.g. country code "NA")
                quoting=csv.QUOTE_NONE,
            )
    n_raw = len(df)
    for col in ["latitude", "longitude", "population", "elevation", "dem"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")  # empty -> NaN, not dropped
    df["geonameid"] = df["geonameid"].astype(int)

    countries = cfg["geonames"]["countries"] or cfg["geonames"]["arab_league"]
    df = df[df["country_code"].isin(countries)].copy()
    logging.info("GeoNames: %d raw rows -> %d rows in %d Arab League countries",
                 n_raw, len(df), df["country_code"].nunique())
    return df


def select_cities(cfg, df):
    """Largest cities by population (population 0 is unknown, so it sorts last)."""
    sel = (df.sort_values("population", ascending=False)
             .head(cfg["geonames"]["max_cities"])
             .reset_index(drop=True))
    out = ROOT / cfg["paths"]["interim"]
    out.mkdir(parents=True, exist_ok=True)
    sel.to_csv(out / "arab_cities_selected.csv", index=False, encoding="utf-8")
    logging.info("Selected %d cities (hand-off table for the API lead)", len(sel))
    return sel


# ------------------------------------------------------------------- main
def run(config_path=None):
    cfg = load_config(config_path)
    setup_logging(cfg)
    zip_path = fetch_geonames_raw(cfg)
    return select_cities(cfg, read_geonames(cfg, zip_path))


if __name__ == "__main__":
    run()