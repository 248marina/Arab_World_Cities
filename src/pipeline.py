"""Run the whole project with one command.

    python src/pipeline.py                 # offline: reads the saved raw files, downloads nothing
    python src/pipeline.py --online        # may download missing raw files (GeoNames, Open-Meteo, Wikipedia)
    python src/pipeline.py --from cleaning # start at one stage (earlier outputs must already exist)
    python src/pipeline.py --only validation

Stages, in order: ingestion, weather, scraping, profiling, integration, cleaning,
transformation, validation, figures (the list is `pipeline.stages` in config.yaml).

Safety rules:
  * Offline is the default. A missing raw file stops the run with a clear message; nothing is fetched.
  * data/raw/ is fingerprinted (sha256) before and after the run. If any raw file changed, was added or
    was removed, the run fails (online runs may add new files; they may never change an existing one).
  * Every stage is timed and logged in UTC to logs/pipeline.log. The exit code is 0 only if every stage
    and every validation check passed, so cron / CI can rely on it.
"""
import argparse
import hashlib
import logging
import sys
import time
from pathlib import Path

SRC = Path(__file__).resolve().parent
sys.path.insert(0, str(SRC))

from ingestion import ROOT, load_config, setup_logging  # noqa: E402


# ------------------------------------------------------------------ raw-data guard
def fingerprint_raw(cfg):
    """{relative path: sha256} for every file under data/raw (the manifest is excluded: it may grow online)."""
    raw = ROOT / cfg["paths"]["raw"]
    manifest = (ROOT / cfg["paths"]["manifest"]).resolve()
    out = {}
    for p in sorted(raw.rglob("*")):
        if p.is_file() and p.resolve() != manifest:
            h = hashlib.sha256()
            with open(p, "rb") as f:
                for block in iter(lambda: f.read(1 << 20), b""):
                    h.update(block)
            out[p.relative_to(ROOT).as_posix()] = h.hexdigest()
    return out


def check_raw_unchanged(before, after, offline):
    changed = [k for k in before if k in after and before[k] != after[k]]
    removed = [k for k in before if k not in after]
    added = [k for k in after if k not in before]
    problems = []
    if changed:
        problems.append(f"changed: {changed}")
    if removed:
        problems.append(f"removed: {removed}")
    if added and offline:
        problems.append(f"added in offline mode: {added}")
    if problems:
        raise RuntimeError("data/raw was modified (" + "; ".join(problems) + ")")
    logging.info("Raw guard: %d files, none changed%s", len(after),
                 f", {len(added)} new (online run)" if added else "")


# ---------------------------------------------------------------------- stages
def stage_ingestion(cfg, args):
    import ingestion
    ingestion.run(args.config)


def stage_weather(cfg, args):
    import pandas as pd
    import API
    cities = pd.read_csv(ROOT / cfg["paths"]["interim"] / "arab_cities_selected.csv")
    year = str(cfg["weather"]["start_date"]).split("-")[0]
    wdir = ROOT / cfg["paths"]["raw_weather"]
    missing = [int(g) for g in cities["geonameid"] if not (wdir / f"openmeteo_{g}_{year}.json").exists()]
    if not missing:
        logging.info("Weather: all %d city files are saved in data/raw/weather (nothing to download)", len(cities))
        return
    if args.offline:
        raise RuntimeError(f"offline mode: {len(missing)} weather files are missing {missing[:5]}...; "
                           "run with --online once to download them")
    failed = API.fetch_all_weather(cfg, cities)
    if failed:
        raise RuntimeError(f"weather download failed for geoname ids {failed}")


def stage_scraping(cfg, args):
    import scraping
    snaps = sorted((ROOT / cfg["paths"]["raw"]).glob(cfg["wikipedia"]["raw_name"] + "_*.html"))
    if not snaps and args.offline:
        raise RuntimeError("offline mode: no saved Wikipedia snapshot in data/raw; run with --online once")
    scraping.run(cfg, force=False)       # reads the saved snapshot; downloads only if there is none


def stage_profiling(cfg, args):
    import profiling
    profiling.run(args.config)


def stage_integration(cfg, args):
    import integration
    (ROOT / "data" / "rejected").mkdir(parents=True, exist_ok=True)
    integration.run()


def stage_cleaning(cfg, args):
    import cleaning
    cleaning.run(args.config)


def stage_transformation(cfg, args):
    import transformation
    transformation.run(args.config)


def stage_validation(cfg, args):
    import validation
    ok = validation.run(cfg)
    if not ok:
        raise RuntimeError("validation failed: see reports/validation_report.md")


def stage_figures(cfg, args):
    import figures
    figures.run(cfg)


STAGES = {
    "ingestion": stage_ingestion,
    "weather": stage_weather,
    "scraping": stage_scraping,
    "profiling": stage_profiling,
    "integration": stage_integration,
    "cleaning": stage_cleaning,
    "transformation": stage_transformation,
    "validation": stage_validation,
    "figures": stage_figures,
}


# ------------------------------------------------------------------------ main
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=None, help="path to config.yaml (default: project root)")
    ap.add_argument("--online", action="store_true", help="allow downloads of MISSING raw files")
    ap.add_argument("--from", dest="start", default=None, choices=list(STAGES), help="first stage to run")
    ap.add_argument("--only", default=None, choices=list(STAGES), help="run one stage only")
    args = ap.parse_args(argv)

    cfg = load_config(args.config)
    setup_logging(cfg)
    args.offline = (not args.online) and bool(cfg.get("pipeline", {}).get("offline", True))

    order = cfg.get("pipeline", {}).get("stages") or list(STAGES)
    unknown = [s for s in order if s not in STAGES]
    if unknown:
        logging.error("config.yaml pipeline.stages has unknown stages: %s", unknown)
        return 2
    if args.only:
        order = [args.only]
    elif args.start:
        order = order[order.index(args.start):]

    logging.info("=== pipeline start | mode=%s | stages=%s", "offline" if args.offline else "online", order)
    t_all = time.time()
    before = fingerprint_raw(cfg)
    failures = []
    for name in order:
        t0 = time.time()
        logging.info("--- stage %s: start", name)
        try:
            STAGES[name](cfg, args)
            logging.info("--- stage %s: OK (%.1f s)", name, time.time() - t0)
        except SystemExit as e:                      # a stage that calls sys.exit
            if e.code not in (None, 0):
                failures.append(name)
                logging.error("--- stage %s: FAILED (exit %s)", name, e.code)
                break
        except Exception as e:
            failures.append(name)
            logging.exception("--- stage %s: FAILED (%s)", name, e)
            break                                    # later stages need this stage's output
        finally:
            # a stage may re-configure logging: keep the same UTC file logger for the next one
            setup_logging(cfg)

    try:
        check_raw_unchanged(before, fingerprint_raw(cfg), args.offline)
    except Exception as e:
        failures.append("raw-guard")
        logging.error("%s", e)

    status = "OK" if not failures else f"FAILED ({', '.join(failures)})"
    logging.info("=== pipeline end | %s | %.1f s", status, time.time() - t_all)
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
