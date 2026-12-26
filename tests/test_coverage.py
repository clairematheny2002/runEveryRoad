from __future__ import annotations

import networkx as nx
from shapely.geometry import LineString

from street_runner.modules.coverage.coverage import match_trace_to_edges
from street_runner.modules.graph.graph import iter_edges


def graph_with_edges(edges: list[LineString]) -> nx.MultiDiGraph:
    graph = nx.MultiDiGraph(crs="EPSG:32619")
    for index, geometry in enumerate(edges):
        start = geometry.coords[0]
        end = geometry.coords[-1]
        graph.add_node(index * 2, x=start[0], y=start[1])
        graph.add_node(index * 2 + 1, x=end[0], y=end[1])
        graph.add_edge(index * 2, index * 2 + 1, key=0, osmid=index + 1, geometry=geometry)
    list(iter_edges(graph))
    return graph


def test_trace_covers_edge_inside_buffer() -> None:
    edge = LineString([(0, 0), (100, 0)])
    graph = graph_with_edges([edge])
    trace = LineString([(0, 5), (100, 5)])

    assert len(match_trace_to_edges(graph, trace)) == 1


def test_default_buffer_is_five_meters_and_can_be_overridden() -> None:
    graph = graph_with_edges([LineString([(0, 0), (100, 0)])])
    trace = LineString([(0, 10), (100, 10)])

    assert match_trace_to_edges(graph, trace) == set()
    assert len(match_trace_to_edges(graph, trace, buffer_m=15)) == 1


def test_trace_does_not_cover_distant_or_partially_run_edge() -> None:
    graph = graph_with_edges(
        [LineString([(0, 0), (100, 0)]), LineString([(0, 80), (100, 80)]), LineString([(0, 0), (30, 0)])]
    )
    trace = LineString([(0, 5), (45, 5)])

    assert len(match_trace_to_edges(graph, trace, overlap_threshold=0.8)) == 1


def test_excluded_edge_is_omitted_from_new_matching() -> None:
    graph = graph_with_edges([LineString([(0, 0), (100, 0)])])
    trace = LineString([(0, 0), (100, 0)])
    edge_id = next(iter_edges(graph))[0]

    assert match_trace_to_edges(graph, trace, included_edge_ids=set()) == set()
    assert match_trace_to_edges(graph, trace, included_edge_ids={edge_id}) == {edge_id}


def test_short_intersection_edge_uses_configurable_threshold() -> None:
    graph = graph_with_edges([LineString([(0, 0), (20, 0)])])
    trace = LineString([(0, 10), (4, 10)])

    assert len(match_trace_to_edges(graph, trace, buffer_m=15, short_edge_overlap_threshold=0.5)) == 1
    assert len(match_trace_to_edges(graph, trace, buffer_m=15, short_edge_overlap_threshold=0.9)) == 0


def test_match_thresholds_are_validated() -> None:
    graph = graph_with_edges([LineString([(0, 0), (100, 0)])])
    trace = LineString([(0, 0), (100, 0)])

    try:
        match_trace_to_edges(graph, trace, overlap_threshold=0)
    except ValueError as error:
        assert "thresholds" in str(error)
    else:
        raise AssertionError("Expected invalid threshold to fail")
