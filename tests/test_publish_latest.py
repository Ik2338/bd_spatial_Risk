from datetime import datetime, timezone

from seismic_risk import kafka_flow


def test_publish_latest_selects_only_a_real_usgs_event(monkeypatch):
    captured = {}

    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def execute(self, query):
            captured["query"] = query

        def fetchone(self):
            return (
                "us7000example",
                datetime(2026, 12, 7, tzinfo=timezone.utc),
                3.2,
                8.0,
                "Morocco",
                "https://earthquake.usgs.gov/example",
                -7.6,
                33.6,
            )

    class Connection:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def cursor(self):
            return Cursor()

    monkeypatch.setattr(kafka_flow, "connect", Connection)
    monkeypatch.setattr(kafka_flow, "publish_event", lambda payload: captured.setdefault("payload", payload)["event_id"])

    event_id = kafka_flow.publish_latest()

    assert event_id == "us7000example"
    assert "WHERE source_type = 'USGS'" in captured["query"]
    assert captured["payload"]["source_type"] == "USGS"
