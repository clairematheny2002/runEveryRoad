# Project Architecture

This is a small Python application, not a set of microservices. The CLI runs the modules in one process; the module boundaries keep each job understandable and reusable.

```mermaid
flowchart LR
    OSM[OpenStreetMap] -->|boundary and street network| GRAPH
    EXPORT[Strava bulk export<br/>activities.csv + .fit.gz files] --> INGEST

    subgraph APP[street_runner Python package]
        CLI[CLI<br/>build-graph / ingest / report / exclude]
        GRAPH[Graph module<br/>OSMnx + NetworkX]
        INGEST[Ingest module<br/>FIT records to projected GPS line]
        COVERAGE[Coverage module<br/>nearby edge matching]
        REPORT[Report module<br/>summary + Folium map]

        CLI --> GRAPH
        CLI --> INGEST
        CLI --> COVERAGE
        CLI --> REPORT
        INGEST -->|GPS line| COVERAGE
        GRAPH -->|street edges| COVERAGE
        GRAPH -->|street edges| REPORT
    end

    GRAPH -->|cached street network| GRAPHML[(data/boston.graphml<br/>GraphML)]
    COVERAGE -->|covered edge IDs, dates, activity hashes| DB[(data/progress.sqlite3<br/>SQLite)]
    CLI -->|include/exclude rules| DB
    DB -->|include/exclude flags| CLI
    CLI -->|included edge IDs| COVERAGE
    DB -->|coverage and include flags| REPORT
    REPORT -->|generated report| HTML[docs/progress.html]
    HTML -->|published static page| PAGES[GitHub Pages]
    PAGES --> VISITOR[Browser]
    OSM -->|background map tiles at view time| VISITOR
```

## What Happens

1. `build-graph` asks OSMnx for Boston's OpenStreetMap network, projects it into meters, assigns stable edge IDs, and caches it in `data/boston.graphml`.
2. `ingest` reads run metadata and compressed FIT files from the local Strava export. It converts GPS records to a projected line and hands that line to coverage matching.
3. Coverage checks nearby graph edges against the GPS line and stores covered edge IDs in `data/progress.sqlite3`. Exclusion rules are stored there too, separately from the graph.
4. `report` reads the graph and SQLite state, prints totals, and writes a covered-streets-only HTML map to `docs/progress.html`.
5. GitHub Pages serves the committed HTML file. It does not run the Python app, access SQLite, or connect to Strava; publish a fresh report file to update the page.

The original Strava export, graph cache, and SQLite database are local runtime data and should not be committed. The generated HTML report is the deliberate public artifact, so review it for location privacy before publishing.

## Not Built Yet

There is no Strava API synchronization, routing engine, or interactive web application in this baseline. New run data currently comes from importing the downloaded Strava bulk export.