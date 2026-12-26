"""Build, cache, and inspect the unfiltered Boston street graph."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

import networkx as nx
import osmnx as ox
from pyproj import CRS
from shapely.geometry import Polygon

PLACE = "Boston, Massachusetts, USA"
METRIC_CRS = "EPSG:32619"


def _find_project_root(start_dir: Path | None = None) -> Path:
    """Find the repository root from the current directory or source location."""
    current = (start_dir or Path.cwd()).resolve()
    for candidate in (current, *current.parents):
        if (candidate / "pyproject.toml").is_file():
            return candidate
    for candidate in Path(__file__).resolve().parents:
        if (candidate / "pyproject.toml").is_file():
            return candidate
    return current


PROJECT_ROOT = _find_project_root()
DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_CACHE = DATA_DIR / "boston.graphml"
DEFAULT_DATABASE = DATA_DIR / "progress.sqlite3"
EDGE_TAGS = (
    "access",
    "service",
    "tunnel",
    "bridge",
    "foot",
    "sidewalk",
    "surface",
    "oneway",
)


def canonical_tag(value: Any) -> str:
    """Serialize an OSM tag consistently for GraphML storage."""
    if value is None:
        return ""
    if isinstance(value, (list, tuple, set)):
        values = list(value)
        if isinstance(value, set):
            values.sort(key=str)
        return json.dumps(values, ensure_ascii=True, separators=(",", ":"))
    if isinstance(value, bool):
        return str(value)
    return str(value)


def tag_values(value: Any) -> list[str]:
    """Return a tag value as a normalized list, including GraphML JSON lists."""
    if value is None or value == "":
        return []
    if isinstance(value, (list, tuple, set)):
        return [str(item) for item in value]
    if isinstance(value, str):
        try:
            decoded = json.loads(value)
        except json.JSONDecodeError:
            return [value]
        if isinstance(decoded, list):
            return [str(item) for item in decoded]
    return [str(value)]


def make_edge_id(u: Any, v: Any, key: Any, osmid: Any = None) -> str:
    """Create a stable identifier from directed endpoints, key, and OSM way id."""
    osm_value = tag_values(osmid)
    payload = [str(u), str(v), str(key), sorted(osm_value)]
    return json.dumps(payload, ensure_ascii=True, separators=(",", ":"))


def iter_edges(graph: nx.MultiDiGraph) -> Iterator[tuple[str, Any, Any, Any, dict[str, Any]]]:
    """Yield edge IDs and their graph records, adding IDs when absent."""
    for u, v, key, data in graph.edges(keys=True, data=True):
        edge_id = str(data.get("edge_id") or make_edge_id(u, v, key, data.get("osmid")))
        data["edge_id"] = edge_id
        yield edge_id, u, v, key, data


def ensure_database(database_path: Path = DEFAULT_DATABASE) -> None:
    """Create the SQLite tables used for edge flags and incremental ingestion."""
    database_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(database_path) as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS edge_flags (
                edge_id TEXT PRIMARY KEY,
                include INTEGER NOT NULL CHECK (include IN (0, 1)),
                reason TEXT
            );
            CREATE TABLE IF NOT EXISTS covered_edges (
                edge_id TEXT PRIMARY KEY,
                first_run_date TEXT NOT NULL,
                activity_id TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS ingested_activities (
                activity_id TEXT PRIMARY KEY,
                run_date TEXT NOT NULL,
                source_path TEXT NOT NULL,
                trace_hash TEXT NOT NULL
            );
            """
        )


def get_edge_flags(database_path: Path = DEFAULT_DATABASE) -> dict[str, tuple[bool, str | None]]:
    """Load persisted inclusion flags, defaulting unrecorded edges to included."""
    ensure_database(database_path)
    with sqlite3.connect(database_path) as connection:
        rows = connection.execute("SELECT edge_id, include, reason FROM edge_flags")
        return {edge_id: (bool(include), reason) for edge_id, include, reason in rows}


def set_edge_flags(
    edge_reasons: Iterable[tuple[str, str]],
    database_path: Path = DEFAULT_DATABASE,
    *,
    include: bool = False,
) -> int:
    """Persist inclusion changes for the supplied edge IDs and reasons."""
    ensure_database(database_path)
    rows = [(edge_id, int(include), reason) for edge_id, reason in edge_reasons]
    with sqlite3.connect(database_path) as connection:
        connection.executemany(
            """
            INSERT INTO edge_flags(edge_id, include, reason) VALUES (?, ?, ?)
            ON CONFLICT(edge_id) DO UPDATE SET include=excluded.include, reason=excluded.reason
            """,
            rows,
        )
    return len(rows)


def include_all(database_path: Path = DEFAULT_DATABASE) -> int:
    """Reset all explicitly excluded edges to included."""
    ensure_database(database_path)
    with sqlite3.connect(database_path) as connection:
        cursor = connection.execute(
            "UPDATE edge_flags SET include=1, reason=NULL WHERE include=0"
        )
        return cursor.rowcount


def validate_boundary(boundary: Polygon) -> None:
    """Reject empty or implausible geocoding results before downloading a graph."""
    if boundary.is_empty or not boundary.is_valid:
        raise ValueError("The geocoded Boston boundary is empty or invalid")
    min_lon, min_lat, max_lon, max_lat = boundary.bounds
    if not (-72.0 < min_lon < -70.0 and -72.0 < max_lon < -70.0):
        raise ValueError(f"Boston boundary longitude is implausible: {boundary.bounds}")
    if not (41.5 < min_lat < 43.0 and 41.5 < max_lat < 43.0):
        raise ValueError(f"Boston boundary latitude is implausible: {boundary.bounds}")
    area_m2 = boundary.area if CRS.from_user_input("EPSG:4326").is_geographic else boundary.area
    if area_m2 == 0:
        raise ValueError("The geocoded Boston boundary has zero area")


def build_graph(
    cache_path: Path = DEFAULT_CACHE,
    database_path: Path = DEFAULT_DATABASE,
    *,
    force: bool = False,
) -> nx.MultiDiGraph:
    """Download Boston's complete OSM network, project it, and cache as GraphML."""
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    if cache_path.exists() and not force:
        ensure_database(database_path)
        return load_graph(cache_path)
    ox.settings.useful_tags_way = list(
        dict.fromkeys([*ox.settings.useful_tags_way, "highway", "name", *EDGE_TAGS, "osmid"])
    )
    boundary_gdf = ox.geocode_to_gdf(PLACE)
    if boundary_gdf.empty:
        raise ValueError(f"No boundary returned for {PLACE}")
    boundary = boundary_gdf.geometry.iloc[0]
    validate_boundary(boundary)
    projected_boundary = boundary_gdf.to_crs(METRIC_CRS).geometry.iloc[0]
    area_km2 = projected_boundary.area / 1_000_000
    if not 30 <= area_km2 <= 1_000:
        raise ValueError(f"Boston boundary area is implausible: {area_km2:.1f} km^2")

    graph = ox.graph_from_polygon(
        boundary,
        network_type="all",
        retain_all=True,
        simplify=True,
    )
    graph = ox.project_graph(graph, to_crs=METRIC_CRS)
    for _, _, _, data in graph.edges(keys=True, data=True):
        for attribute in (*EDGE_TAGS, "highway", "name", "osmid"):
            if attribute in data:
                data[attribute] = canonical_tag(data[attribute])
        data.setdefault("name", "")
        data.setdefault("highway", "")
    list(iter_edges(graph))
    ox.save_graphml(graph, filepath=cache_path)
    ensure_database(database_path)
    return graph


def load_graph(cache_path: Path = DEFAULT_CACHE) -> nx.MultiDiGraph:
    """Load the cached projected street graph and ensure every edge has an ID."""
    if not cache_path.exists():
        raise FileNotFoundError(f"Graph cache not found at {cache_path}; run build-graph first")
    graph = ox.load_graphml(filepath=cache_path)
    list(iter_edges(graph))
    return graph
