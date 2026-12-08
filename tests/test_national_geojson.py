from datetime import datetime, timezone

from seismic_risk import data_sources
from seismic_risk.config import settings
from seismic_risk.morocco import is_in_morocco


def _feature(event_id: str, at: datetime, longitude: float, latitude: float) -> dict:
    return {
        "id": event_id,
        "properties": {
            "mag": 2.4,
            "time": int(at.timestamp() * 1000),
            "place": "test event",
            "url": f"https://earthquake.usgs.gov/earthquakes/eventpage/{event_id}",
        },
        "geometry": {"coordinates": [longitude, latitude, 8.0]},
    }


def test_morocco_boundary_excludes_neighboring_country():
    assert is_in_morocco(-7.6, 33.6)  # Casablanca
    assert is_in_morocco(-6.84, 34.02)  # Fès
    assert not is_in_morocco(2.0, 31.0)  # Algeria


def test_historical_geojson_fetch_splits_full_pages_and_filters_country(monkeypatch):
    events = [
        _feature("inside-1", datetime(2000, 1, 2, tzinfo=timezone.utc), -7.6, 33.6),
        _feature("inside-2", datetime(2000, 1, 4, tzinfo=timezone.utc), -6.84, 34.02),
        _feature("outside", datetime(2000, 1, 4, 12, tzinfo=timezone.utc), 2.0, 31.0),
    ]
    calls = []

    class Response:
        def __init__(self, features):
            self._payload = {"type": "FeatureCollection", "features": features}

        def raise_for_status(self):
            return None

        def json(self):
            return self._payload

    def fake_get(url, *, params, headers, timeout):
        calls.append(params.copy())
        start = datetime.fromisoformat(params["starttime"])
        end = datetime.fromisoformat(params["endtime"])
        selected = [
            event for event in events
            if start <= datetime.fromtimestamp(event["properties"]["time"] / 1000, timezone.utc) <= end
        ]
        return Response(selected)

    monkeypatch.setattr(data_sources, "USGS_PAGE_LIMIT", 3)
    monkeypatch.setattr(data_sources.requests, "get", fake_get)
    start = datetime(2000, 1, 1, tzinfo=timezone.utc)
    end = datetime(2000, 1, 5, tzinfo=timezone.utc)
    result = data_sources._fetch_usgs_geojson_interval(start, end, 1.0)

    assert {event["usgs_id"] for event in result} == {"inside-1", "inside-2"}
    assert len(calls) > 1  # the first response was exactly at the page cap
    assert all(call["format"] == "geojson" for call in calls)
    assert all(call["minmagnitude"] == 1.0 for call in calls)
    assert all(call["minlongitude"] == settings.west for call in calls)


def test_full_historical_fetch_deduplicates_ids_across_time_slices(monkeypatch):
    fixed_now = datetime(2002, 1, 5, tzinfo=timezone.utc)

    class FixedDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return fixed_now if tz is not None else fixed_now.replace(tzinfo=None)

    monkeypatch.setattr(data_sources, "datetime", FixedDateTime)
    seen_intervals = []

    def fake_fetch(start, end, min_magnitude):
        seen_intervals.append((start, end, min_magnitude))
        return [{
            "usgs_id": "same-usgs-id",
            "occurred_at": start,
            "magnitude": 2.0,
            "depth_km": 8.0,
            "place": "Morocco",
            "source_url": None,
            "longitude": -7.6,
            "latitude": 33.6,
        }]

    monkeypatch.setattr(data_sources, "_fetch_usgs_geojson_interval", fake_fetch)
    result = data_sources.fetch_earthquakes("2000-01-01", 1.0)

    assert len(seen_intervals) == 3
    assert len(result) == 1
    assert result[0]["usgs_id"] == "same-usgs-id"
    assert all(interval[2] == 1.0 for interval in seen_intervals)
