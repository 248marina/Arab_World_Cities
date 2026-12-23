import json, time, logging
import pandas as pd
import requests
from ingestion import ROOT, load_config, add_to_manifest, setup_logging


def get_with_retries(url, cfg, params=None):
    h = cfg["http"]
    headers = {"User-Agent": h["user_agent"]}
    for attempt in range(1, h["max_retries"] + 1):
        try:
            r = requests.get(url, params=params, headers=headers, timeout=h["timeout_s"])
            if r.status_code == 200:
                return r
            if r.status_code in (429, 500, 502, 503, 504):
                logging.warning("HTTP %s from %s (attempt %d/%d)",
                                r.status_code, url, attempt, h["max_retries"])
            else:
                r.raise_for_status()
        except (requests.Timeout, requests.ConnectionError) as e:
            logging.warning("Network error %s (attempt %d/%d)", e, attempt, h["max_retries"])
        time.sleep(h["backoff_base_s"] ** attempt)
    raise RuntimeError(f"Giving up on {url} after {h['max_retries']} attempts")


def fetch_all_weather(cfg, cities):
    w = cfg["weather"]
    out_dir = ROOT / cfg["paths"]["raw_weather"]
    out_dir.mkdir(parents=True, exist_ok=True)

    failed = []
    for city in cities.itertuples():
        path = out_dir / f"openmeteo_{city.geonameid}_{w['start_date'].split('-')[0]}.json"
        if path.exists():                              
            logging.info("Cached: %s", path.name)
            continue

        params = {
            "latitude": city.latitude,
            "longitude": city.longitude,
            "start_date": w["start_date"],
            "end_date": w["end_date"],
            "daily": ",".join(w["daily"]),
            "timezone": w["timezone"],
        }
        try:
            r = get_with_retries(w["url"], cfg, params=params)
            data = r.json() # returns Python Dictionary
            if "daily" not in data:                    
                raise ValueError(f"No 'daily' block: {str(data)[:200]}")
            
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

            add_to_manifest(cfg, path, r.url, len(data["daily"]["time"]),
                            f"{city.name} ({city.country_code})")
            logging.info("Saved %s (%d days)", path.name, len(data["daily"]["time"]))

        except Exception as e:
            logging.error("Failed %s (%s): %s", city.name, city.geonameid, e)
            failed.append(city.geonameid)

        time.sleep(cfg["http"]["pause_between_requests_s"])

    logging.info("Weather done: %d ok, %d failed %s",
                 len(cities) - len(failed), len(failed), failed)
    return failed


if __name__ == "__main__":
    cfg = load_config()
    setup_logging(cfg)                                 # مرة واحدة بس
    cities = pd.read_csv(ROOT / cfg["paths"]["interim"] / "arab_cities_selected.csv")
    fetch_all_weather(cfg, cities)