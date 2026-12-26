from __future__ import annotations

import csv
import gzip
from pathlib import Path
from types import SimpleNamespace

from pyproj import Transformer
import pytest

from street_runner.modules.graph.graph import METRIC_CRS
from street_runner.modules.ingest import ingest


def _semicircles(degrees: float) -> int:
    return round(degrees * 2**31 / 180)


def test_fit_gz_activity_is_parsed_and_projected(tmp_path: Path, monkeypatch) -> None:
    export_path = tmp_path / "export"
    activities_path = export_path / "activities"
    activities_path.mkdir(parents=True)
    fit_path = activities_path / "98765.fit.gz"
    with gzip.open(fit_path, "wb") as fit_file:
        fit_file.write(b"test-fit-content")

    with (export_path / "activities.csv").open("w", newline="") as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(["Activity ID", "Activity Date", "Activity Type", "Filename"])
        writer.writerow(["12345", "Jun 8, 2025, 6:29:43 PM", "Run", "activities/98765.fit.gz"])

    records = [
        (-71.0, 42.0),
        (-71.0001, 42.0001),
    ]

    class FakeFitFile:
        def __init__(self, stream) -> None:
            assert stream.read() == b"test-fit-content"

        def get_messages(self, message_type: str):
            assert message_type == "record"
            messages = []
            for longitude, latitude in records:
                fields = [
                    SimpleNamespace(name="position_long", value=_semicircles(longitude)),
                    SimpleNamespace(name="position_lat", value=_semicircles(latitude)),
                ]
                messages.append(SimpleNamespace(fields=fields))
            return messages

    monkeypatch.setattr(ingest, "FitFile", FakeFitFile)

    activities = ingest.iter_run_activities(export_path)

    assert len(activities) == 1
    activity = activities[0]
    assert activity.activity_id == "12345"
    assert activity.run_date == "2025-06-08"
    expected_transformer = Transformer.from_crs("EPSG:4326", METRIC_CRS, always_xy=True)
    assert activity.trace.coords[0] == pytest.approx(expected_transformer.transform(-71.0, 42.0))
    assert activity.trace.length > 0
