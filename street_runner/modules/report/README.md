# Report Module

`report.py` summarizes run coverage and creates the interactive progress map.

## Responsibilities

- Calculate included street distance and covered-edge statistics.
- Break down covered and uncovered length by highway category.
- Roll up progress by named street and list partially covered streets.
- Generate a Folium HTML map with status colors and a layer for each highway type.
- Apply SQLite include flags when calculating totals and rendering edges.

The `street_runner.modules.report` package exports `build_summary`, `generate_map`, and `generate_report`.
