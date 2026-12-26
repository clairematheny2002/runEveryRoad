# Coverage Module

`coverage.py` connects projected run traces to the Boston street graph and persists which edges have been covered.

## Responsibilities

- Query an STRtree to find graph edges near a buffered run trace.
- Apply configurable buffer distance and edge-length overlap thresholds.
- Use a lower threshold for short intersection edges, which are especially sensitive to GPS offset.
- Omit currently excluded edges from new matches when an include set is provided.
- Persist each edge's earliest known run date and activity ID in SQLite.
- Track activity hashes so unchanged source files can be skipped on later imports.

Core functions are exported from `street_runner.modules.coverage`, including `match_trace_to_edges` and `save_activity_coverage`.
