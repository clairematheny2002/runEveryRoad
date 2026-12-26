"""Command-line interface for the Boston street-running data foundation."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import osmnx as ox
from tqdm import tqdm

from street_runner.modules.coverage.coverage import activity_is_current, match_trace_to_edges, save_activity_coverage
from street_runner.modules.graph.graph import (
    DEFAULT_CACHE,
    DEFAULT_DATABASE,
    DATA_DIR,
    build_graph,
    get_edge_flags,
    include_all,
    iter_edges,
    load_graph,
    set_edge_flags,
    tag_values,
)
from street_runner.modules.ingest.ingest import iter_run_activities
from street_runner.modules.report.report import DEFAULT_MAP, generate_report


def _add_paths(parser: argparse.ArgumentParser) -> None:
    """Add shared graph and database path options."""
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE, help="GraphML cache path")
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE, help="SQLite database path")


def _edge_length(data: dict[str, Any]) -> float:
    """Return an edge length in meters, tolerating GraphML string values."""
    return float(data.get("length", 0.0))


def _rule_matches(rule: tuple[str, str], data: dict[str, Any]) -> bool:
    """Check a single exclusion rule against an edge's OSM tags."""
    kind, expected = rule
    if kind == "highway":
        return bool(set(tag_values(data.get("highway"))) & set(expected.split(",")))
    if kind == "tunnel":
        return any(value.lower() not in {"no", "false", "0", ""} for value in tag_values(data.get("tunnel")))
    if kind in {"access", "service"}:
        actual_values = {value.lower() for value in tag_values(data.get(kind))}
        return "*" in expected or expected.lower() in actual_values
    if kind == "name":
        return expected.casefold() in " ".join(tag_values(data.get("name"))).casefold()
    return False


def _run_exclude(args: argparse.Namespace) -> int:
    """Preview each exclusion rule and persist the union of matching edges."""
    graph = load_graph(args.cache)
    rules: list[tuple[str, str]] = []
    for value in args.highway:
        rules.append(("highway", ",".join(part.strip() for part in value.split(",") if part.strip())))
    if args.tunnel:
        rules.append(("tunnel", "yes"))
    rules.extend(("access", value) for value in args.access)
    rules.extend(("service", value) for value in args.service)
    rules.extend(("name", value) for value in args.name)
    if not rules:
        raise ValueError("Specify at least one exclusion rule")

    edge_rows = list(iter_edges(graph))
    selected: dict[str, str] = {}
    for kind, expected in rules:
        matches = [(edge_id, data) for edge_id, _, _, _, data in edge_rows if _rule_matches((kind, expected), data)]
        total_m = sum(_edge_length(data) for _, data in matches)
        label = f"{kind}={expected}"
        print(f"{label}: {len(matches):,} edges, {total_m / 1000:.2f} km would be affected")
        for edge_id, _ in matches:
            selected[edge_id] = label
    if not args.yes:
        answer = input(f"Exclude {len(selected):,} unique edges? [y/N] ").strip().lower()
        if answer not in {"y", "yes"}:
            print("No exclusions applied.")
            return 0
    changed = set_edge_flags(selected.items(), args.database, include=False)
    print(f"Excluded {changed:,} unique edges.")
    return 0


def _build_parser() -> argparse.ArgumentParser:
    """Construct the CLI parser and its five commands."""
    parser = argparse.ArgumentParser(prog="street-runner")
    commands = parser.add_subparsers(dest="command", required=True)

    build = commands.add_parser("build-graph", help="Download and cache Boston's OSM street graph")
    _add_paths(build)
    build.add_argument("--plot", type=Path, default=DATA_DIR / "boston_graph.png", help="Static sanity-plot path")
    build.add_argument("--force", action="store_true", help="Redownload and rebuild an existing graph cache")

    ingest = commands.add_parser("ingest", help="Import run traces from a Strava bulk export")
    ingest.add_argument("path_to_export", type=Path)
    _add_paths(ingest)
    ingest.add_argument("--buffer-m", type=float, default=5.0)
    ingest.add_argument("--overlap-threshold", type=float, default=0.8)
    ingest.add_argument("--short-edge-m", type=float, default=30.0)
    ingest.add_argument("--short-edge-overlap-threshold", type=float, default=0.5)

    report = commands.add_parser("report", help="Print progress and generate the interactive map")
    _add_paths(report)
    report.add_argument("--output", type=Path, default=DEFAULT_MAP)

    exclude = commands.add_parser("exclude", help="Preview and exclude edges by OSM tag or name")
    _add_paths(exclude)
    exclude.add_argument("--highway", action="append", default=[], metavar="TYPES", help="Comma-separated highway values")
    exclude.add_argument("--tunnel", action="store_true", help="Exclude edges tagged as tunnels")
    exclude.add_argument("--access", action="append", default=[], metavar="VALUE", help="Exclude an access value, e.g. private")
    exclude.add_argument("--service", action="append", nargs="?", const="*", default=[], metavar="VALUE", help="Exclude service roads, optionally by service value")
    exclude.add_argument("--name", action="append", default=[], metavar="TEXT", help="Exclude names containing this text")
    exclude.add_argument("--yes", action="store_true", help="Apply exclusions without prompting")

    reset = commands.add_parser("include-all", help="Reset all explicitly excluded edges")
    _add_paths(reset)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the selected street-runner command."""
    args = _build_parser().parse_args(argv)
    if args.command == "build-graph":
        graph = build_graph(args.cache, args.database, force=args.force)
        print(f"Boston graph built: {graph.number_of_nodes():,} nodes, {graph.number_of_edges():,} directed edges")
        args.plot.parent.mkdir(parents=True, exist_ok=True)
        ox.plot_graph(graph, show=False, close=True, filepath=args.plot)
        print(f"Static graph plot saved to {args.plot}")
        return 0
    if args.command == "ingest":
        graph = load_graph(args.cache)
        edge_flags = get_edge_flags(args.database)
        included_edge_ids = {
            edge_id
            for edge_id, _, _, _, _ in iter_edges(graph)
            if edge_flags.get(edge_id, (True, None))[0]
        }
        activities = iter_run_activities(args.path_to_export)
        processed = skipped = 0
        for activity in tqdm(activities, desc="Matching runs"):
            if activity_is_current(activity, args.database):
                skipped += 1
                continue
            matched = match_trace_to_edges(
                graph,
                activity.trace,
                buffer_m=args.buffer_m,
                overlap_threshold=args.overlap_threshold,
                short_edge_m=args.short_edge_m,
                short_edge_overlap_threshold=args.short_edge_overlap_threshold,
                included_edge_ids=included_edge_ids,
            )
            save_activity_coverage(activity, matched, args.database)
            processed += 1
        print(f"Ingested {processed} runs; skipped {skipped} unchanged runs.")
        return 0
    if args.command == "report":
        generate_report(load_graph(args.cache), args.database, args.output)
        return 0
    if args.command == "exclude":
        return _run_exclude(args)
    if args.command == "include-all":
        count = include_all(args.database)
        print(f"Included {count:,} previously excluded edges.")
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
