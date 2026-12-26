"""Read Strava bulk-export activities and project run GPS traces."""

from __future__ import annotations

import csv
import gzip
import hashlib
import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, BinaryIO

from fitparse import FitFile
from pyproj import Transformer
from shapely.geometry import LineString

from street_runner.modules.graph.graph import METRIC_CRS

LOGGER = logging.getLogger(__name__)
WGS84_TO_METRIC = Transformer.from_crs("EPSG:4326", METRIC_CRS, always_xy=True)
RUN_TYPES = {"run", "trail run", "trailrun", "virtual run", "virtualrun"}


@dataclass(frozen=True)
class Activity:
    """One eligible Strava run and its projected trace metadata."""

    activity_id: str
    run_date: str
    source_path: Path
    trace: LineString
    trace_hash: str


def _parse_date(value: str) -> str:
    """Parse Strava's ``Jan 2, 2025, 8:30:00 AM`` activity date format."""
    return datetime.strptime(value, "%b %d, %Y, %I:%M:%S %p").date().isoformat()


def load_run_metadata(export_path: Path) -> dict[str, tuple[str, str, str]]:
    """Read file path, activity ID, type, and date from the bulk export CSV."""
    csv_path = export_path / "activities.csv"
    if not csv_path.is_file():
        raise FileNotFoundError(f"Strava activities.csv not found at {csv_path}")
    metadata: dict[str, tuple[str, str]] = {}
    with csv_path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        for row in csv.DictReader(csv_file):
            activity_id = (row.get("Activity ID") or "").strip()
            activity_type = (row.get("Activity Type") or "").strip()
            date_value = (row.get("Activity Date") or "").strip()
            filename = (row.get("Filename") or "").strip()
            if not activity_id or not filename:
                continue
            try:
                run_date = _parse_date(date_value)
            except (ValueError, TypeError):
                LOGGER.warning("Skipping activity %s with unrecognized date %r", activity_id, date_value)
                continue
            metadata[Path(filename).as_posix()] = (activity_id, activity_type, run_date)
    return metadata


def _fit_points(stream: BinaryIO) -> list[tuple[float, float]]:
    """Extract ordered longitude/latitude pairs from FIT record messages."""
    points: list[tuple[float, float]] = []
    for message in FitFile(stream).get_messages("record"):
        values: dict[str, Any] = {field.name: field.value for field in message.fields}
        latitude = values.get("position_lat")
        longitude = values.get("position_long")
        if latitude is None or longitude is None:
            continue
        points.append((longitude * 180 / 2**31, latitude * 180 / 2**31))
    return points


def _project_trace(points: list[tuple[float, float]]) -> LineString | None:
    """Project GPS points into the graph CRS, returning None for unusable traces."""
    if len(points) < 2:
        return None
    coordinates = [WGS84_TO_METRIC.transform(longitude, latitude) for longitude, latitude in points]
    trace = LineString(coordinates)
    return trace if trace.length > 0 else None


def _content_hash(path: Path) -> str:
    """Hash the activity file bytes for incremental, idempotent imports."""
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def iter_run_activities(export_path: Path) -> list[Activity]:
    """Parse eligible compressed FIT runs from a Strava export directory."""
    export_path = export_path.expanduser().resolve()
    metadata = load_run_metadata(export_path)
    activities_dir = export_path / "activities"
    if not activities_dir.is_dir():
        raise FileNotFoundError(f"Strava activities directory not found at {activities_dir}")
    activities: list[Activity] = []
    files = sorted(
        path for path in activities_dir.rglob("*")
        if path.is_file() and path.name.lower().endswith(".fit.gz")
    )
    for path in files:
        relative_path = path.relative_to(export_path).as_posix()
        metadata_row = metadata.get(relative_path)
        if metadata_row is None:
            LOGGER.warning("Skipping %s: activity ID is absent from activities.csv", path.name)
            continue
        activity_id, activity_type, run_date = metadata_row
        if activity_type.strip().lower() not in RUN_TYPES:
            continue
        try:
            with gzip.open(path, "rb") as stream:
                points = _fit_points(stream)
        except Exception as error:
            LOGGER.warning("Skipping unreadable activity %s: %s", path.name, error)
            continue
        trace = _project_trace(points)
        if trace is None:
            LOGGER.warning("Skipping activity %s with no usable GPS trace", activity_id)
            continue
        activities.append(Activity(activity_id, run_date, path, trace, _content_hash(path)))
    return activities
