"""Match run traces to graph edges and persist first-covered dates."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Iterable

import networkx as nx
from shapely.geometry import LineString
from shapely.strtree import STRtree

from street_runner.modules.graph.graph import DEFAULT_DATABASE, ensure_database, iter_edges
from street_runner.modules.ingest.ingest import Activity


def match_trace_to_edges(
    graph: nx.MultiDiGraph,
    trace: LineString,
    *,
    buffer_m: float = 5.0,
    overlap_threshold: float = 0.8,
    short_edge_m: float = 30.0,
    short_edge_overlap_threshold: float = 0.5,
    included_edge_ids: set[str] | None = None,
) -> set[str]:
    """Return included edge IDs with sufficient length inside a buffered trace."""
    if buffer_m <= 0:
        raise ValueError("buffer_m must be positive")
    if not 0 < overlap_threshold <= 1 or not 0 < short_edge_overlap_threshold <= 1:
        raise ValueError("overlap thresholds must be in (0, 1]")

    edge_rows = list(iter_edges(graph))
    geometries: list[LineString] = []
    edge_ids: list[str] = []
    for edge_id, u, v, _, data in edge_rows:
        if included_edge_ids is not None and edge_id not in included_edge_ids:
            continue
        geometry = data.get("geometry")
        if geometry is None:
            geometry = LineString(
                [(graph.nodes[u]["x"], graph.nodes[u]["y"]), (graph.nodes[v]["x"], graph.nodes[v]["y"])]
            )
        if geometry.length > 0:
            geometries.append(geometry)
            edge_ids.append(edge_id)
    if not geometries:
        return set()

    search_area = trace.buffer(buffer_m)
    tree = STRtree(geometries)
    covered: set[str] = set()
    for candidate in tree.query(search_area):
        index = int(candidate)
        geometry = geometries[index]
        edge_length = geometry.length
        # Tiny intersection segments tolerate more trace offset to avoid penalizing OSM splits.
        threshold = short_edge_overlap_threshold if edge_length < short_edge_m else overlap_threshold
        overlap_ratio = geometry.intersection(search_area).length / edge_length
        if overlap_ratio >= threshold:
            covered.add(edge_ids[index])
    return covered


def save_activity_coverage(
    activity: Activity,
    covered_edge_ids: Iterable[str],
    database_path: Path = DEFAULT_DATABASE,
) -> int:
    """Persist an activity and its newly or earlier covered edge dates."""
    ensure_database(database_path)
    ids = set(covered_edge_ids)
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            """
            INSERT INTO ingested_activities(activity_id, run_date, source_path, trace_hash)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(activity_id) DO UPDATE SET
                run_date=excluded.run_date,
                source_path=excluded.source_path,
                trace_hash=excluded.trace_hash
            """,
            (activity.activity_id, activity.run_date, str(activity.source_path), activity.trace_hash),
        )
        connection.executemany(
            """
            INSERT INTO covered_edges(edge_id, first_run_date, activity_id) VALUES (?, ?, ?)
            ON CONFLICT(edge_id) DO UPDATE SET
                first_run_date=excluded.first_run_date,
                activity_id=excluded.activity_id
            WHERE excluded.first_run_date < covered_edges.first_run_date
            """,
            [(edge_id, activity.run_date, activity.activity_id) for edge_id in ids],
        )
    return len(ids)


def activity_is_current(activity: Activity, database_path: Path = DEFAULT_DATABASE) -> bool:
    """Check whether an identical activity file has already been ingested."""
    ensure_database(database_path)
    with sqlite3.connect(database_path) as connection:
        row = connection.execute(
            "SELECT trace_hash FROM ingested_activities WHERE activity_id=?",
            (activity.activity_id,),
        ).fetchone()
    return row is not None and row[0] == activity.trace_hash
