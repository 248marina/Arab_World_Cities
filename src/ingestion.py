"""Stage 1 - Ingestion (Project 13: Arab World Cities Dataset).

1. GeoNames cities15000: download once, keep raw zip untouched, read it with
   column names from the GeoNames readme, keep Arab League countries only.
2. Open-Meteo archive API: one year of daily weather per selected city,
   one request per city, every raw response saved as JSON.
3. Every raw file is recorded in data/raw/MANIFEST.csv (sha256, rows, ...).

Offline re-run: if a raw file already exists it is reused, nothing is downloaded.
Run:  python src/ingestion.py
"""
import csv
import hashlib
import io
import json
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
    manifest = ROOT / cfg["paths"]["manifest"]
    manifest.parent.mkdir(parents=True, exist_ok=True)
    rel = str(Path(file_path).relative_to(ROOT))
    if manifest.exists():  # do not register the same file twice
        with open(manifest, encoding="utf-8") as f:
            if any(r["file"] == rel for r in csv.DictReader(f)):
                return
    new = not manifest.exists()
    with open(manifest, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=MANIFEST_FIELDS)
        if new:
            w.writeheader()
        w.writerow({"file": rel, "source_url": source_url, "retrieved_at_utc": utc_now(),
                    "sha256": sha256_of(file_path), "rows": rows, "notes": notes})


def get_with_retries(url, cfg, params=None):
    """GET with timeout, exponential backoff on 429 / 5xx / network errors."""
    h = cfg["http"]
    headers = {"User-Agent": h["user_agent"]}
    for attempt in range(1, h["max_retries"] + 1):
        try:
            r = requests.get(url, params=params, headers=headers, timeout=h["timeout_s"])
            if r.status_code == 200:
                return r
            if r.status_code in (429, 500, 502, 503, 504):
                logging.warning("HTTP %s from %s (attempt %d/%d)", r.status_code, url,
                                attempt, h["max_retries"])
            else:
                r.raise_for_status()
        except (requests.Timeout, requests.ConnectionError) as e:
            logging.warning("Network error %s (attempt %d/%d)", e, attempt, h["max_retries"])
        time.sleep(h["backoff_base_s"] ** attempt)
    raise RuntimeError(f"Giving up on {url} after {h['max_retries']} attempts")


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
    r = get_with_retries(url, cfg)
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
    logging.info("Selected %d cities for weather download", len(sel))
    return sel


# ----------------------------------------------------- 2) Open-Meteo API
def fetch_weather_for_city(cfg, city):
    w = cfg["weather"]
    out_dir = ROOT / cfg["paths"]["raw_weather"]
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"openmeteo_{city.geonameid}_{w['start_date']}_{w['end_date']}.json"
    if path.exists():  # cached: never ask the API twice
        logging.info("Cached: %s", path.name)
        return path
    params = {
        "latitude": city.latitude, "longitude": city.longitude,
        "start_date": w["start_date"], "end_date": w["end_date"],
        "daily": ",".join(w["daily"]), "timezone": w["timezone"],
    }
    r = get_with_retries(w["url"], cfg, params=params)
    data = r.json()
    if "daily" not in data:
        raise ValueError(f"No 'daily' block for {city.name}: {str(data)[:200]}")
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    add_to_manifest(cfg, path, r.url, len(data["daily"]["time"]),
                    f"{city.name} ({city.country_code}), tz={data.get('timezone')}")
    logging.info("Saved %s (%d days)", path.name, len(data["daily"]["time"]))
    time.sleep(cfg["http"]["pause_between_requests_s"])
    return path


def fetch_all_weather(cfg, cities):
    failed = []
    for city in cities.itertuples():
        try:
            fetch_weather_for_city(cfg, city)
        except Exception as e:  # one bad city must not stop the run
            logging.error("Weather failed for %s (%s): %s", city.name, city.geonameid, e)
            failed.append(city.geonameid)
    logging.info("Weather done: %d ok, %d failed %s",
                 len(cities) - len(failed), len(failed), failed)
    return failed


# ------------------------------------------------------------------- main
def run(config_path=None):
    cfg = load_config(config_path)
    setup_logging(cfg)
    zip_path = fetch_geonames_raw(cfg)
    cities = select_cities(cfg, read_geonames(cfg, zip_path))
    fetch_all_weather(cfg, cities)
    return cities


if __name__ == "__main__":
    run()
