"""Scraping stage (Role 3): ethical fetch of the Wikipedia page + table parsing.

Step 1 - fetch_page():  robots.txt, descriptive User-Agent, >= 1 s pause, retries, dated raw snapshot,
                        cache, MANIFEST row (via ingestion.add_to_manifest), UTC log.
                        The live site is contacted at most once.
Step 2 - parse_cached(): read the cached snapshot from disk (offline), separate the population number
                        from its year and footnotes, write data/interim/wikipedia_cities.csv.
                        Rows dropped while parsing go to data/rejected/ with a reject_reason.

Uses the team's shared helpers from ingestion.py (ROOT, load_config, setup_logging, add_to_manifest),
so manifest paths and the log format are the same as for the other sources.

From pipeline.py:   import scraping; scraping.run(cfg)
Stand-alone:        python src/scraping.py [--force] [--parse-only]
"""
from __future__ import annotations

import argparse
import logging
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib import robotparser
from urllib.parse import urlsplit

import pandas as pd
import requests
from bs4 import BeautifulSoup

from ingestion import ROOT, add_to_manifest, load_config, setup_logging
from text_features import extract_footnotes, name_key, normalize_name, parse_population

log = logging.getLogger("pipeline.scraping")

RETRY_STATUS = {429, 500, 502, 503, 504}

# header text (lowercase) -> logical column. First match wins.
HEADER_PATTERNS = [
    ("rank", re.compile(r"^(rank|#|no\.?|position)$")),
    ("country", re.compile(r"country|nation|state")),
    ("city", re.compile(r"^(city|name|city name|city/town)$|\bcity\b(?!.*population)")),
    ("population", re.compile(r"population|inhabitants")),
    ("founding", re.compile(r"found|establish|date")),
    ("image", re.compile(r"image|photo|picture")),
]
COUNTRY_CODES = dict(zip(
    ("Algeria", "Bahrain", "Comoros", "Djibouti", "Egypt", "Iraq", "Jordan", "Kuwait",
     "Lebanon", "Libya", "Mauritania", "Morocco", "Oman", "Palestine", "Qatar",
     "Saudi Arabia", "Somalia", "Sudan", "Syria", "Tunisia", "United Arab Emirates", "Yemen"),
    "DZ BH KM DJ EG IQ JO KW LB LY MR MA OM PS QA SA SO SD SY TN AE YE".split()
))
COUNTRY_CODES.update({"State of Palestine": "PS", "Palestinian territories": "PS",
                      "UAE": "AE", "Syrian Arab Republic": "SY"})
COUNTRY_KEYS = {normalize_name(k): v for k, v in COUNTRY_CODES.items()}

OUTPUT_COLUMNS = [
    "source_row", "snapshot_file", "wiki_rank", "country_wiki", "country_code", "city_wiki", "city_wiki_norm",
    "city_wiki_key", "population_raw", "population", "pop_year", "pop_scope", "pop_approx",
    "pop_range", "pop_footnotes", "pop_keywords", "pop_parse_status", "founding_raw",
]
REJECT_COLUMNS = ["source_row", "snapshot_file", "reject_reason", "row_text"]


# =========================================================================== ethics checks
def check_user_agent(user_agent: str) -> None:
    """Refuse to hit a live site with a placeholder / contact-less User-Agent."""
    if "team_xx" in user_agent.lower() or "@" not in user_agent:
        raise ValueError(
            "User-Agent in config.yaml still has the placeholder contact email "
            "(team_XX@university.edu). Put the team's real email before scraping."
        )


def robots_allowed(url: str, user_agent: str, timeout: float) -> bool:
    """Read robots.txt of the site and check that `url` may be fetched."""
    parts = urlsplit(url)
    robots_url = f"{parts.scheme}://{parts.netloc}/robots.txt"
    parser = robotparser.RobotFileParser()
    try:
        resp = requests.get(robots_url, headers={"User-Agent": user_agent}, timeout=timeout)
    except requests.RequestException as exc:
        log.warning("robots.txt unreachable (%s): %s -> treating as NOT allowed", robots_url, exc)
        return False
    if resp.status_code in (401, 403):
        log.warning("robots.txt returned %s -> treating as NOT allowed", resp.status_code)
        return False
    if resp.status_code in (404, 410):
        log.info("robots.txt not found (%s) -> no restrictions", resp.status_code)
        return True
    if resp.status_code != 200:
        log.warning("robots.txt returned %s -> treating as NOT allowed", resp.status_code)
        return False
    parser.parse(resp.text.splitlines())
    allowed = parser.can_fetch(user_agent, url)
    log.info("robots.txt checked at %s -> allowed=%s", robots_url, allowed)
    return allowed


# =========================================================================== step 1: download
def find_cached(raw_dir: Path, raw_name: str) -> Path | None:
    """Latest dated snapshot, e.g. wikipedia_arab_cities_2026-12-07.html"""
    matches = sorted(raw_dir.glob(f"{raw_name}_*.html"))
    return matches[-1] if matches else None


def count_table_rows(html: bytes) -> int:
    """Data rows (header excluded) of the biggest wikitable on the page."""
    soup = BeautifulSoup(html, "lxml")
    best = 0
    for table in soup.find_all("table", class_="wikitable"):
        best = max(best, len(table.find_all("tr")) - 1)
    return max(best, 0)


def http_get_with_retries(url: str, headers: dict, http_cfg: dict) -> requests.Response:
    """GET with timeout and exponential backoff (waits base, 2*base, 4*base ...)."""
    timeout, retries, base = http_cfg["timeout_s"], http_cfg["max_retries"], http_cfg["backoff_base_s"]
    last_error: Exception | None = None
    for attempt in range(retries + 1):
        try:
            resp = requests.get(url, headers=headers, timeout=timeout)
            if resp.status_code not in RETRY_STATUS:
                resp.raise_for_status()
                return resp
            last_error = requests.HTTPError(f"HTTP {resp.status_code}")
        except requests.HTTPError:
            raise  # 4xx other than 429: retrying will not help
        except requests.RequestException as exc:
            last_error = exc
        if attempt < retries:
            wait = base * (2 ** attempt)
            log.warning("attempt %d/%d failed (%s); retrying in %ss", attempt + 1, retries + 1, last_error, wait)
            time.sleep(max(1, wait, http_cfg["pause_between_requests_s"]))
    raise RuntimeError(f"giving up on {url} after {retries + 1} attempts: {last_error}")


def fetch_page(cfg: dict, force: bool = False) -> Path:
    """Return the path of the raw HTML snapshot, downloading it only if no cache exists."""
    wiki, http_cfg = cfg["wikipedia"], cfg["http"]
    raw_dir = ROOT / cfg["paths"]["raw"]
    raw_dir.mkdir(parents=True, exist_ok=True)

    cached = find_cached(raw_dir, wiki["raw_name"])
    if cached is not None and not force:
        log.info("CACHE HIT: using %s (no request sent to %s)", cached.name, wiki["url"])
        return cached

    user_agent = http_cfg["user_agent"]
    check_user_agent(user_agent)
    if not robots_allowed(wiki["url"], user_agent, http_cfg["timeout_s"]):
        raise PermissionError(f"robots.txt does not allow fetching {wiki['url']}")

    time.sleep(max(1, http_cfg["pause_between_requests_s"]))  # be polite: >= 1 s between requests
    log.info("GET %s", wiki["url"])
    resp = http_get_with_retries(wiki["url"], {"User-Agent": user_agent}, http_cfg)

    filename = f"{wiki['raw_name']}_{datetime.now(timezone.utc):%Y-%m-%d}.html"
    out_path = raw_dir / filename
    if out_path.exists():
        log.warning("%s already exists; keeping the existing snapshot (raw is never overwritten)", filename)
        return out_path
    with open(out_path, "xb") as fh:  # "x" = fail if it exists
        fh.write(resp.content)

    rows = count_table_rows(resp.content)
    add_to_manifest(cfg, out_path, wiki["url"], rows,
                    f"{wiki.get('source_name', 'wikipedia')} html snapshot; rows = data rows of the cities table")
    log.info("saved %s (%d bytes, table rows=%d) and added manifest row", filename, len(resp.content), rows)
    return out_path


# =========================================================================== step 2: parse the table
def _cell_text(cell) -> str:
    """Visible text of a cell, footnote refs kept as '[n]' so they can be collected."""
    for br in cell.find_all("br"):
        br.replace_with(" ")
    text = cell.get_text(" ", strip=True).replace(" ", " ")
    return re.sub(r"\s+", " ", text).strip()


def table_to_grid(table) -> list[list[str]]:
    """Expand rowspan/colspan so every row has one text value per column."""
    grid: list[list[str]] = []
    pending: dict[tuple[int, int], str] = {}   # (row, col) -> text carried down by a rowspan
    for r, tr in enumerate(table.find_all("tr")):
        row: list[str] = []
        c = 0
        for cell in tr.find_all(["th", "td"], recursive=False):
            while (r, c) in pending:
                row.append(pending.pop((r, c)))
                c += 1
            text = _cell_text(cell)
            rowspan = int(re.sub(r"\D", "", cell.get("rowspan", "1")) or 1)
            colspan = int(re.sub(r"\D", "", cell.get("colspan", "1")) or 1)
            for dc in range(colspan):
                row.append(text)
                for dr in range(1, rowspan):
                    pending[(r + dr, c + dc)] = text
            c += colspan
        while (r, c) in pending:
            row.append(pending.pop((r, c)))
            c += 1
        grid.append(row)
    return grid


def map_headers(header_cells: list[str]) -> dict[str, int]:
    """Logical column name -> column index, from the header row text."""
    mapping: dict[str, int] = {}
    for idx, text in enumerate(header_cells):
        t = re.sub(r"\[.*?\]", "", text).strip().lower()
        for name, pat in HEADER_PATTERNS:
            if name not in mapping and pat.search(t):
                mapping[name] = idx
                break
    return mapping


def find_cities_table(soup: BeautifulSoup):
    """The table that has a city column and a population column (largest one if several)."""
    best, best_rows = None, 0
    for table in soup.find_all("table"):
        first = table.find("tr")
        if first is None:
            continue
        m = map_headers([_cell_text(c) for c in first.find_all(["th", "td"])])
        if "city" in m and "population" in m:
            n = len(table.find_all("tr"))
            if n > best_rows:
                best, best_rows = table, n
    return best


def parse_snapshot(html: bytes | str, snapshot_name: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (cities, rejected) DataFrames from the raw HTML."""
    soup = BeautifulSoup(html, "lxml")
    table = find_cities_table(soup)
    if table is None:
        raise ValueError("no table with a City column and a Population column found in the snapshot")
    grid = table_to_grid(table)
    cols = map_headers(grid[0])
    log.info("table found: %d rows, columns mapped: %s", len(grid) - 1, cols)

    def get(row: list[str], name: str) -> str:
        i = cols.get(name)
        return row[i] if i is not None and i < len(row) else ""

    kept, rejected = [], []
    for source_row, row in enumerate(grid[1:], start=1):          # source_row = row number in the table
        row_text = " | ".join(row)
        city, _ = extract_footnotes(get(row, "city"))
        if not any(cell.strip() for cell in row):
            rejected.append((source_row, snapshot_name, "empty_row", row_text))
            continue
        if not city:
            rejected.append((source_row, snapshot_name, "missing_city_name", row_text))
            continue
        pop_raw = get(row, "population")
        country, _ = extract_footnotes(get(row, "country"))
        country_code = COUNTRY_KEYS.get(normalize_name(country))
        if country_code is None:
            log.warning("Unmapped country at row %d: %s", source_row, country)
        rank_digits = re.sub(r"\D", "", get(row, "rank"))
        founding, _ = extract_footnotes(get(row, "founding"))       # "968 CE [ 4 ]" -> "968 CE"
        kept.append({
            "source_row": source_row,
            "snapshot_file": snapshot_name,
            "wiki_rank": int(rank_digits) if rank_digits else None,
            "country_wiki": country,
            "country_code": country_code,
            "city_wiki": city,
            "city_wiki_norm": normalize_name(city),
            "city_wiki_key": name_key(city),
            "population_raw": pop_raw,
            "founding_raw": founding,
            **parse_population(pop_raw),
        })
    cities = pd.DataFrame(kept).reindex(columns=OUTPUT_COLUMNS)
    for col in ("wiki_rank", "population", "pop_year"):
        cities[col] = cities[col].astype("Int64")
    return cities, pd.DataFrame(rejected, columns=REJECT_COLUMNS)


def parse_cached(cfg: dict, snapshot: Path | None = None) -> pd.DataFrame:
    """Parse the snapshot from disk (offline) and write interim + rejected files."""
    snapshot = snapshot or find_cached(ROOT / cfg["paths"]["raw"], cfg["wikipedia"]["raw_name"])
    if snapshot is None:
        raise FileNotFoundError("no Wikipedia snapshot in data/raw/ - run the fetch step first")
    log.info("parsing snapshot %s", snapshot.name)
    cities, rejected = parse_snapshot(snapshot.read_bytes(), snapshot.name)

    interim, rejected_dir = ROOT / cfg["paths"]["interim"], ROOT / "data" / "rejected"
    interim.mkdir(parents=True, exist_ok=True)
    rejected_dir.mkdir(parents=True, exist_ok=True)
    out_path, rej_path = interim / "wikipedia_cities.csv", rejected_dir / "wikipedia_parse_rejected.csv"
    cities.to_csv(out_path, index=False, encoding="utf-8")
    rejected.to_csv(rej_path, index=False, encoding="utf-8")
    log.info("rows: raw=%d, kept=%d, rejected=%d | population parse status: %s | with year: %d | with footnotes: %d",
             len(cities) + len(rejected), len(cities), len(rejected),
             cities["pop_parse_status"].value_counts().to_dict(),
             int(cities["pop_year"].notna().sum()), int((cities["pop_footnotes"] != "").sum()))
    log.info("wrote %s and %s", out_path, rej_path)
    return cities


# =========================================================================== entry points
def run(cfg: dict, force: bool = False) -> pd.DataFrame:
    """The whole scraping stage: fetch (or read the cache), then parse. Called by pipeline.py."""
    snapshot = fetch_page(cfg, force=force)
    return parse_cached(cfg, snapshot)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=None, help="path to config.yaml (default: the one in the project root)")
    ap.add_argument("--force", action="store_true", help="download a new snapshot even if a cached one exists")
    ap.add_argument("--parse-only", action="store_true", help="skip the download step; parse the saved snapshot")
    args = ap.parse_args(argv)
    cfg = load_config(args.config)
    setup_logging(cfg)
    try:
        if args.parse_only:
            parse_cached(cfg)
        else:
            run(cfg, force=args.force)
    except Exception as exc:
        log.error("scraping stage failed: %s", exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
