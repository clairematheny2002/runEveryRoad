# CLI Module

`cli.py` is the command-line adapter. It parses arguments and calls the graph, ingest, coverage, and report functions; the domain logic lives in those neighboring packages.

## Commands

- `build-graph`: build or load the Boston graph and save a static sanity plot.
- `ingest`: parse run activities and match them against included graph edges.
- `report`: print progress statistics and write the HTML map.
- `exclude`: preview rule impacts, then optionally persist exclusions.
- `include-all`: clear exclusions.

Run it with `python -m street_runner.modules.cli`, or install the project and use `street-runner`.
