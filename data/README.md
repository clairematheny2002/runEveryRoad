# Runtime Data

This folder is for local input and generated data. Its contents are ignored by Git except for this guide and `.gitkeep`.

- `strava_export/`: optional unzipped Strava export, with `activities.csv` and an `activities/` subfolder.
- `boston.graphml`: cached projected OpenStreetMap graph. Reuse it for commands; rebuild deliberately with `build-graph --force`.
- `progress.sqlite3`: local SQLite database containing edge inclusion flags, first-covered-edge records, and import bookkeeping.
- `boston_graph.png`: static graph sanity-check plot.
- The generated public-ready report is written to `docs/progress.html`; review it before committing because it shows my running locations.

The graph cache contains the downloaded graph and OSM attributes. SQLite contains mutable personal state. Keeping them separate means exclusions and run history can survive a graph-cache rebuild.
