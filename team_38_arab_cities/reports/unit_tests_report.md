# Unit tests report (pytest, cleaning stage)

**Run date:** 2026-12-19 (run by the validation lead on Windows)
**Command:** `python -m pytest tests -v`
**Environment:** Python 3.14.3, pytest 9.2.0, pluggy 1.7.0, win32
**Collected:** 8 tests (all in `tests/test_cleaning.py`)

## Test results

| Test | Result |
|---|---|
| test_real_run_accounting | PASS |
| test_random_rows_replay | PASS |
| test_no_data_codes_and_empty_column | PASS |
| test_duplicates_are_rejected | PASS |
| test_near_duplicate_section_is_rejected | PASS |
| test_unreviewed_fuzzy_pair_is_not_trusted | PASS |
| test_bad_weather_rows_are_rejected | PASS |
| test_empty_input_does_not_crash | PASS |

## Summary

- Total tests: 8
- Passed: 8
- Failed: 0
- Warnings: 1
- Time: 24.01 seconds

## Warning (not a failure)

`src/transformation.py:131` uses `Series.dt.dayofyear`, which pandas 4 will remove (`Pandas4Warning`).
The replacement is `Series.dt.day_of_year`. It does not affect the current results; it is listed here so the
transformation owner can change one word later.

## Other test file

`tests/test_transformation.py` is a plain script, not a pytest file, so pytest does not collect it.
Run it with `python tests/test_transformation.py`; on the validation lead's check it ended with "30 checks passed".

## Overall status

PASS - 8 of 8 pytest tests passed. The data checks of the pipeline itself (12 checks) are in `reports/validation_report.md`.
