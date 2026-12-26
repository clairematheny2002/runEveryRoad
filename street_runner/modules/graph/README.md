# Graph Module

`graph.py` builds and loads the Boston OpenStreetMap network and manages edge identity and inclusion flags.

## Responsibilities

- Geocode and sanity-check the Boston boundary.
- Request the network using OSMnx `network_type="all"` and `retain_all=True`.
- Project the graph to EPSG:32619 so geometry calculations use meters.
- Serialize OSM tag values consistently and assign stable edge IDs.
- Cache the graph in GraphML.
- Store include/exclude flags in SQLite, separately from the graph cache.

The `street_runner.modules.graph` package exports the commonly used graph functions and constants.
