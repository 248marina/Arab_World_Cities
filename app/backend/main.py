"""Arab World Cities - FastAPI backend.

Serves the two analysis-ready tables of the project:

    data/processed/cities_transformed.csv
    data/processed/climate_monthly.csv

The files are read on every request (with a small mtime cache), so editing the
CSV files is enough to refresh the interface - nothing is baked into the code.

The data folder is located by walking up from this file until a
``data/processed`` folder that holds both tables is found.  That keeps the app
working no matter how deep the app folder sits inside the repository.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from threading import Lock

import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles

CITIES_FILE = "cities_transformed.csv"
MONTHLY_FILE = "climate_monthly.csv"
REQUIRED_FILES = (CITIES_FILE, MONTHLY_FILE)

BACKEND_DIR = Path(__file__).resolve().parent
FRONTEND_DIST = BACKEND_DIR.parent / "frontend" / "dist"


# --------------------------------------------------------------------------- #
# Locating data/processed
# --------------------------------------------------------------------------- #
def _search_paths() -> list[Path]:
    """Every place we are willing to look for data/processed, in order."""
    paths: list[Path] = []

    override = os.environ.get("AWC_DATA_DIR")
    if override:
        candidate = Path(override).expanduser().resolve()
        paths.append(candidate if candidate.name == "processed" else candidate / "data" / "processed")

    # app/backend/main.py -> app/backend -> app -> <repo root> -> ...
    for parent in Path(__file__).resolve().parents:
        paths.append(parent / "data" / "processed")

    seen, unique = set(), []
    for path in paths:
        if path not in seen:
            seen.add(path)
            unique.append(path)
    return unique


def _locate_data() -> tuple[Path | None, list[Path]]:
    searched = _search_paths()
    for path in searched:
        if all((path / name).is_file() for name in REQUIRED_FILES):
            return path, searched
    return None, searched


DATA_DIR, SEARCHED_PATHS = _locate_data()

DATA_ERROR = None
if DATA_DIR is None:
    lines = [
        "Cannot find data/processed with cities_transformed.csv and climate_monthly.csv.",
        "",
        "Looked in:",
        *(f"  - {path}" for path in SEARCHED_PATHS),
        "",
        "Fix it with one of these:",
        "  1. Keep the app/ folder inside the project root, next to data/ (repo/app/backend).",
        "  2. Point the backend at the right place:",
        "       AWC_DATA_DIR=/full/path/to/Arab_World_Cities-main uvicorn main:app --reload",
        "",
        "Run `python src/pipeline.py` in the project root first if data/processed is empty.",
    ]
    DATA_ERROR = "\n".join(lines)
    print("\n" + "=" * 78 + "\n" + DATA_ERROR + "\n" + "=" * 78 + "\n", file=sys.stderr)


def data_dir() -> Path:
    if DATA_DIR is None:
        raise HTTPException(status_code=503, detail=DATA_ERROR)
    return DATA_DIR


# --------------------------------------------------------------------------- #
# CSV loading (re-read when the file changes on disk)
# --------------------------------------------------------------------------- #
_cache: dict[str, tuple[tuple[int, int], pd.DataFrame]] = {}
_cache_lock = Lock()


def table(name: str) -> pd.DataFrame:
    path = data_dir() / name
    try:
        stat = path.stat()
    except FileNotFoundError:
        raise HTTPException(status_code=503, detail=f"Missing data file: {path}") from None

    key = (stat.st_mtime_ns, stat.st_size)
    with _cache_lock:
        cached = _cache.get(name)
        if cached and cached[0] == key:
            return cached[1]

    frame = pd.read_csv(path, keep_default_na=False, na_values=[""])
    with _cache_lock:
        _cache[name] = (key, frame)
    return frame


def records(frame: pd.DataFrame) -> list[dict]:
    """DataFrame -> plain JSON values (NaN becomes null)."""
    return json.loads(frame.to_json(orient="records", force_ascii=False))


# --------------------------------------------------------------------------- #
# App
# --------------------------------------------------------------------------- #
app = FastAPI(
    title="Arab World Cities API",
    version="2.0",
    description="Cities, population and 2024 monthly climate for 38 Arab cities.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_methods=["GET"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict:
    payload = {"status": "ok" if DATA_DIR else "error", "data_dir": str(DATA_DIR) if DATA_DIR else None}
    if DATA_DIR is None:
        payload["detail"] = DATA_ERROR
        return payload
    cities = table(CITIES_FILE)
    monthly = table(MONTHLY_FILE)
    payload.update(
        cities=len(cities),
        monthly_rows=len(monthly),
        files={name: str(DATA_DIR / name) for name in REQUIRED_FILES},
    )
    return payload


@app.get("/api/cities")
def cities() -> list[dict]:
    return records(table(CITIES_FILE))


@app.get("/api/cities/{geoname_id}")
def city(geoname_id: int) -> dict:
    rows = table(CITIES_FILE)
    hit = rows[rows["geoname_id"] == geoname_id]
    if hit.empty:
        raise HTTPException(status_code=404, detail=f"No city with geoname_id {geoname_id}")
    return records(hit)[0]


@app.get("/api/cities/{geoname_id}/monthly")
def city_monthly(geoname_id: int) -> list[dict]:
    monthly = table(MONTHLY_FILE)
    rows = monthly[monthly["geoname_id"] == geoname_id].sort_values("month")
    if rows.empty:
        raise HTTPException(status_code=404, detail=f"No monthly climate for geoname_id {geoname_id}")
    return records(rows)


@app.get("/api/climate")
def climate(ids: str) -> dict:
    """Monthly rows for several cities at once: /api/climate?ids=360630,98182"""
    wanted: list[int] = []
    for chunk in ids.split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        try:
            wanted.append(int(chunk))
        except ValueError:
            raise HTTPException(status_code=400, detail=f"ids must be integers, got {chunk!r}") from None

    if not wanted:
        raise HTTPException(status_code=400, detail="ids is empty")
    if len(wanted) > 12:
        raise HTTPException(status_code=400, detail="at most 12 cities per request")

    monthly = table(MONTHLY_FILE)
    rows = monthly[monthly["geoname_id"].isin(wanted)].sort_values(["geoname_id", "month"])
    grouped = {str(city_id): [] for city_id in wanted}
    for row in records(rows):
        grouped[str(row["geoname_id"])].append(row)

    missing = [city_id for city_id, items in grouped.items() if not items]
    if missing:
        raise HTTPException(status_code=404, detail=f"No monthly climate for geoname_id {missing}")
    return {"cities": grouped}


@app.get("/api/export/cities.csv")
def export_cities() -> Response:
    """The published cities table as a CSV download (UTF-8 with BOM for Excel)."""
    csv_bytes = table(CITIES_FILE).to_csv(index=False).encode("utf-8")
    return Response(
        content=b"\xef\xbb\xbf" + csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="arab-world-cities.csv"'},
    )


# Serve the built frontend from the same origin when `npm run build` has run.
# Without a build, "/" explains how to start the Vite dev server instead.
if FRONTEND_DIST.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")
else:

    @app.get("/")
    def root() -> dict:
        return {
            "service": "Arab World Cities API",
            "docs": "/docs",
            "frontend": "Run the interface with `npm run dev` in app/frontend (http://localhost:5173).",
        }
