# Street-Runner Modules

Each responsibility has its own subpackage. The processing packages do not depend on the command-line parser, so a future FastAPI layer can call them directly. The CLI package imports and orchestrates them.

- `cli/`: parses commands and orchestrates the reusable functions.
- `graph/`: downloads and checks Boston's OSM boundary, builds and projects the road graph, reads/writes the GraphML cache, gives edges stable IDs, and stores include/exclude flags in SQLite.
- `ingest/`: reads Strava `activities.csv`, selects runs, parses compressed FIT record points, and returns projected LineStrings.
- `coverage/`: finds graph edges near a run using an STRtree and length-overlap thresholds, then persists first-run coverage in SQLite.
- `report/`: calculates distance and edge summaries, highway and street-name rollups, and creates the interactive Folium map.

## Data flow

`graph/` supplies the metric graph. `ingest/` supplies metric activity traces. `coverage/` associates traces with edges. `report/` combines graph data with the SQLite state. `cli/` orchestrates those functions.

## Real Person Understanding:
- GRAPH - calls OSMnx with 'Boston' to get the Boston city limits with 'geocode_to_gdf' (if not already cached) as a GeoDataFrame. Then called graph_from_polygon to get streets and paths from Overpass API
    - this python object then projects the graph -> meters and adds edge ids, saving it to boston.graphml in xml format. its in a directed network - intersections and edges = nodes, streets = edges.
- INGEST: turns Strava `.fit.gz` GPS records into dated GPS lines compatible with the graph's coordinates.