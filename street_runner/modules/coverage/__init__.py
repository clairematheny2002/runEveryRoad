"""Run trace to street-edge matching and persisted coverage."""

from street_runner.modules.coverage.coverage import (
    activity_is_current,
    match_trace_to_edges,
    save_activity_coverage,
)

__all__ = ["activity_is_current", "match_trace_to_edges", "save_activity_coverage"]
