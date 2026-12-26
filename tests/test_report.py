from __future__ import annotations

import sqlite3
from pathlib import Path

import networkx as nx
from shapely.geometry import LineString

from street_runner.modules.graph.graph import (
    PROJECT_ROOT,
    _find_project_root,
    ensure_database,
    iter_edges,
    set_edge_flags,
)
from street_runner.modules.cli.cli import _build_parser
from street_runner.modules.report.report import DEFAULT_MAP, generate_map


def test_report_command_defaults_to_pages_output() -> None:
    args = _build_parser().parse_args(["report"])

    assert DEFAULT_MAP == PROJECT_ROOT / "docs/progress.html"
    assert args.output == DEFAULT_MAP


def test_project_root_is_found_when_started_in_package_folder() -> None:
    assert _find_project_root(PROJECT_ROOT / "street_runner") == PROJECT_ROOT


def test_map_contains_only_covered_included_edges(tmp_path: Path) -> None:
    graph = nx.MultiDiGraph(crs="EPSG:32619")
    geometries = [
        LineString([(334000, 4_690_000), (334100, 4_690_000)]),
        LineString([(334000, 4_690_100), (334100, 4_690_100)]),
        LineString([(334000, 4_690_200), (334100, 4_690_200)]),
    ]
    names = ["Covered Street", "Uncovered Street", "Excluded Street"]
    for index, (geometry, name) in enumerate(zip(geometries, names)):
        graph.add_node(index * 2, x=geometry.coords[0][0], y=geometry.coords[0][1])
        graph.add_node(index * 2 + 1, x=geometry.coords[-1][0], y=geometry.coords[-1][1])
        graph.add_edge(
            index * 2,
            index * 2 + 1,
            key=0,
            osmid=index + 1,
            geometry=geometry,
            length=geometry.length,
            highway="residential",
            name=name,
        )

    edge_ids = [edge_id for edge_id, *_ in iter_edges(graph)]
    database_path = tmp_path / "progress.sqlite3"
    ensure_database(database_path)
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            "INSERT INTO covered_edges(edge_id, first_run_date, activity_id) VALUES (?, ?, ?)",
            (edge_ids[0], "2025-01-01", "activity-1"),
        )
        connection.execute(
            "INSERT INTO covered_edges(edge_id, first_run_date, activity_id) VALUES (?, ?, ?)",
            (edge_ids[2], "2025-01-01", "activity-2"),
        )
    set_edge_flags([(edge_ids[2], "test exclusion")], database_path)

    output_path = generate_map(graph, database_path, tmp_path / "progress.html")
    html = output_path.read_text(encoding="utf-8")

    assert "Covered Street" in html
    assert "Uncovered Street" not in html
    assert "Excluded Street" not in html
