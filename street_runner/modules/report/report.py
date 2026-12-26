"""Summarize run coverage and render a category-layered Folium map."""

from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from pathlib import Path
from typing import Any

import networkx as nx
import folium
from pyproj import Transformer
from shapely.geometry import LineString, mapping
from shapely.ops import transform as transform_geometry

from street_runner.modules.graph.graph import DEFAULT_DATABASE, get_edge_flags, iter_edges, tag_values

METRIC_TO_WGS84 = Transformer.from_crs("EPSG:32619", "EPSG:4326", always_xy=True)
DEFAULT_MAP = Path("data/progress.html")
BOSTON_CENTER = (42.355, -71.06)


def _highway_labels(value: Any) -> list[str]:
    """Normalize highway tags for summaries and map layer names."""
    labels = [tag for tag in tag_values(value) if tag]
    return sorted(set(labels)) or ["unknown"]


def _edge_geometry(graph: nx.MultiDiGraph, u: Any, v: Any, data: dict[str, Any]) -> LineString:
    """Return an edge geometry, creating a straight line for unsimplified edges."""
    geometry = data.get("geometry")
    if geometry is not None:
        return geometry
    return LineString([(graph.nodes[u]["x"], graph.nodes[u]["y"]), (graph.nodes[v]["x"], graph.nodes[v]["y"])])


def _covered_ids(database_path: Path) -> set[str]:
    """Read covered edge IDs from SQLite."""
    if not database_path.exists():
        return set()
    with sqlite3.connect(database_path) as connection:
        return {row[0] for row in connection.execute("SELECT edge_id FROM covered_edges")}


def build_summary(
    graph: nx.MultiDiGraph,
    database_path: Path = DEFAULT_DATABASE,
) -> dict[str, Any]:
    """Compute distance totals, highway breakdown, and named-street progress."""
    flags = get_edge_flags(database_path)
    covered_ids = _covered_ids(database_path)
    total_m = covered_m = 0.0
    included_edges = covered_edges = 0
    highway_totals: dict[str, dict[str, float]] = defaultdict(lambda: {"covered_m": 0.0, "uncovered_m": 0.0})
    street_totals: dict[str, dict[str, float]] = defaultdict(lambda: {"covered_m": 0.0, "total_m": 0.0})

    for edge_id, _, _, _, data in iter_edges(graph):
        include, _ = flags.get(edge_id, (True, None))
        if not include:
            continue
        length = float(data.get("length", 0.0))
        is_covered = edge_id in covered_ids
        included_edges += 1
        covered_edges += int(is_covered)
        total_m += length
        covered_m += length if is_covered else 0.0
        highway_labels = _highway_labels(data.get("highway"))
        for label in highway_labels:
            share = length / len(highway_labels)
            highway_totals[label]["covered_m" if is_covered else "uncovered_m"] += share
        names = [name for name in tag_values(data.get("name")) if name]
        for name in set(names):
            share = length / max(1, len(set(names)))
            street_totals[name]["total_m"] += share
            if is_covered:
                street_totals[name]["covered_m"] += share

    streets = [
        {
            "name": name,
            "total_m": values["total_m"],
            "covered_m": values["covered_m"],
            "percent": 100 * values["covered_m"] / values["total_m"] if values["total_m"] else 0.0,
        }
        for name, values in sorted(street_totals.items())
    ]
    return {
        "total_m": total_m,
        "covered_m": covered_m,
        "percent": 100 * covered_m / total_m if total_m else 0.0,
        "total_edges": included_edges,
        "covered_edges": covered_edges,
        "highways": dict(sorted(highway_totals.items())),
        "streets": streets,
        "partial_streets": [street for street in streets if 0 < street["percent"] < 100],
    }


def print_summary(summary: dict[str, Any]) -> None:
    """Print concise progress totals and highway/street breakdowns."""
    print(f"Runnable street length: {summary['total_m'] / 1000:,.2f} km")
    print(f"Length covered:         {summary['covered_m'] / 1000:,.2f} km")
    print(f"Distance complete:      {summary['percent']:.2f}%")
    print(f"Edges covered:          {summary['covered_edges']:,} / {summary['total_edges']:,}")
    print("\nBy highway type (km covered / uncovered):")
    for highway, lengths in summary["highways"].items():
        print(f"  {highway}: {lengths['covered_m'] / 1000:.2f} / {lengths['uncovered_m'] / 1000:.2f}")
    print("\nPartially covered streets:")
    partials = summary["partial_streets"]
    if not partials:
        print("  None")
    for street in partials:
        print(f"  {street['name']}: {street['percent']:.1f}% ({street['covered_m']:.0f}/{street['total_m']:.0f} m)")


def generate_map(
    graph: nx.MultiDiGraph,
    database_path: Path = DEFAULT_DATABASE,
    output_path: Path = DEFAULT_MAP,
) -> Path:
    """Render included/excluded coverage with one toggle layer per highway type."""
    flags = get_edge_flags(database_path)
    covered_ids = _covered_ids(database_path)
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for edge_id, u, v, _, data in iter_edges(graph):
        include, _ = flags.get(edge_id, (True, None))
        covered = edge_id in covered_ids
        color = "#8a8f98" if not include else ("#168a62" if covered else "#cf4d3d")
        geometry = _edge_geometry(graph, u, v, data)
        wgs_geometry = transform_geometry(METRIC_TO_WGS84.transform, geometry)
        for highway in _highway_labels(data.get("highway")):
            grouped[highway].append(
                {
                    "type": "Feature",
                    "geometry": mapping(wgs_geometry),
                    "properties": {
                        "name": ", ".join(tag_values(data.get("name"))) or "Unnamed road",
                        "highway": highway,
                        "status": "excluded" if not include else ("covered" if covered else "uncovered"),
                        "length_m": round(float(data.get("length", 0.0)), 1),
                        "style": {"color": color, "weight": 3, "opacity": 0.85},
                    },
                }
            )

    map_view = folium.Map(location=BOSTON_CENTER, zoom_start=12, tiles="OpenStreetMap", control_scale=True)
    for highway, features in sorted(grouped.items()):
        layer = folium.FeatureGroup(name=f"{highway} ({len(features):,})", show=True)
        folium.GeoJson(
            {"type": "FeatureCollection", "features": features},
            style_function=lambda feature: feature["properties"]["style"],
            tooltip=folium.GeoJsonTooltip(
                fields=["name", "highway", "status", "length_m"],
                aliases=["Street", "Type", "Status", "Length (m)"],
            ),
        ).add_to(layer)
        layer.add_to(map_view)
    folium.LayerControl(collapsed=False).add_to(map_view)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    map_view.save(output_path)
    return output_path


def generate_report(
    graph: nx.MultiDiGraph,
    database_path: Path = DEFAULT_DATABASE,
    output_path: Path = DEFAULT_MAP,
) -> dict[str, Any]:
    """Print progress, save the HTML map, and return the computed summary."""
    summary = build_summary(graph, database_path)
    print_summary(summary)
    saved_path = generate_map(graph, database_path, output_path)
    print(f"\nMap saved to {saved_path}")
    return summary
