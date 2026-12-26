# Ingest Module

`ingest.py` reads a Strava bulk export and converts eligible run activities into projected GPS traces.

## Responsibilities

- Read `activities.csv` and select running activity types.
- Expect the exact CSV headers `Activity ID`, `Activity Type`, `Activity Date`, and `Filename`, with dates like `Jan 2, 2025, 8:30:00 AM`.
- Match each activity file using the CSV `Filename` path; the filename's numeric ID is not necessarily the Strava Activity ID.
- Parse compressed `.fit.gz` files and read GPS coordinates from FIT record messages.
- Ignore GPX files, uncompressed FIT files, and other compressed formats.
- Skip and log unreadable files and activities without usable GPS points.
- Project every usable GPS sample as provided into EPSG:32619; GPS noise cleanup is intentionally not applied yet.
- Hash activity files for incremental ingest checks.

The `street_runner.modules.ingest` package exports `Activity`, `iter_run_activities`, and `load_run_metadata`.
