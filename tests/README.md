# Tests

`test_coverage.py` uses small synthetic NetworkX graphs and LineStrings. It checks matching inside and outside the trace buffer, the 5 m default and explicit override, partial coverage, configurable short-edge thresholds, exclusion-aware matching, and invalid thresholds.

Run the suite from the repository root:

```sh
python -m pytest -q
```

The tests do not download OSM data or require a Strava export; they stay fast and deterministic.
