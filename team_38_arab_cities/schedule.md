# Schedule and retry plan

The pipeline is meant to run on a schedule so that a broken data file or a changed raw file is noticed within a month,
not on the day of the demo. It runs **offline** (reads the saved raw files in `data/raw/`), so a scheduled run needs no
network and cannot change the raw data.

## What runs

```
cd /path/to/Arab_World_Cities && python src/pipeline.py
```

Exit code `0` = every stage and all 12 validation checks passed. Any other code = something failed; the reason is in
`logs/pipeline.log` (UTC) and `reports/validation_report.md`.

## When (cron)

`config.yaml` -> `schedule.cron: "0 3 1 * *"` = 03:00 UTC on the 1st of every month.

```
0 3 1 * *  cd /path/to/Arab_World_Cities && /usr/bin/python3 src/pipeline.py >> logs/cron.out 2>&1
```

On Windows (the team's machines): Task Scheduler -> Create Basic Task -> Monthly, day 1, 03:00 UTC (convert to local time) ->
Action `python src\pipeline.py`, "Start in" = the project folder.

## Retry plan

| failure | what to do | retries |
|---|---|---|
| a stage crashes (exception, file locked, out of disk) | wait 15 minutes and run the whole pipeline again | up to 3 attempts (`schedule.max_attempts`, `schedule.retry_wait_minutes`) |
| a validation check fails | do **not** retry: the data is wrong, not the run. Read `reports/validation_report.md`, fix the stage named there, then run `python src/pipeline.py --from <stage>` | 0 |
| raw guard fails ("data/raw was modified") | do **not** retry. Restore `data/raw/` from the last good copy (compare with the sha256 in `data/raw/MANIFEST.csv`) | 0 |
| a raw file is missing (offline mode) | run `python src/pipeline.py --online` once; it downloads only the missing files | 1 |

Simple retry loop (Linux/macOS), the same numbers as in `config.yaml`:

```
for i in 1 2 3; do python src/pipeline.py && break; echo "attempt $i failed"; sleep 900; done
```

## Refreshing the data (not part of the schedule)

The scheduled run re-validates the saved data; it does not fetch new data. To refresh: delete the old raw snapshots you want
replaced (GeoNames zip, Wikipedia html, weather json), run `python src/pipeline.py --online`, read the validation report, and
update the numbers in `config.yaml` (`validation.expected_*`) and in the README if the counts changed. The validation check
`readme_matches_data` fails until the README matches the new data.

## Where to look when it fails

1. Last lines of `logs/pipeline.log`: the line `--- stage X: FAILED` names the stage and the error.
2. `reports/validation_report.md`: each failed check shows its evidence and the first 10 bad rows.
3. `reports/data_quality_report.md`, `reports/cleaning_policy.md`: why a row was dropped or flagged.
