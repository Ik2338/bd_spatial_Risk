from seismic_risk.message_schema import InvalidEvent, validate_event


def valid_event(**updates):
    event = {
        "schema_version": 1,
        "event_type": "earthquake.detected",
        "event_id": "us7000demo",
        "occurred_at": "2025-01-01T12:30:00+00:00",
        "magnitude": 4.2,
        "depth_km": 10,
        "longitude": -7.6,
        "latitude": 33.6,
    }
    event.update(updates)
    return event


def test_valid_event_is_normalized():
    event = validate_event(valid_event())
    assert event["event_id"] == "us7000demo"
    assert event["source_type"] == "USGS"
    assert event["magnitude"] == 4.2
    assert event["occurred_at"].endswith("+00:00")


def test_simulated_source_is_preserved():
    event = validate_event(valid_event(source_type="SIMULATED"))
    assert event["source_type"] == "SIMULATED"


def test_rejects_unknown_source_type():
    try:
        validate_event(valid_event(source_type="NOT-USGS"))
        assert False, "unknown event source should be rejected"
    except InvalidEvent:
        pass


def test_rejects_missing_magnitude():
    event = valid_event()
    del event["magnitude"]
    try:
        validate_event(event)
        assert False, "missing magnitude should be rejected"
    except InvalidEvent:
        pass


def test_rejects_out_of_range_coordinates():
    try:
        validate_event(valid_event(longitude=181))
        assert False, "longitude beyond 180 should be rejected"
    except InvalidEvent:
        pass


def test_rejects_event_outside_morocco():
    try:
        validate_event(valid_event(longitude=2.0, latitude=31.0))
        assert False, "an event outside Morocco should be rejected"
    except InvalidEvent as exc:
        assert "Moroccan study boundary" in str(exc)


def test_rejects_unknown_schema_version():
    try:
        validate_event(valid_event(schema_version=2))
        assert False, "unknown schema version should be rejected"
    except InvalidEvent:
        pass


def test_rejects_naive_timestamp():
    try:
        validate_event(valid_event(occurred_at="2025-01-01T12:30:00"))
        assert False, "timestamp without a timezone should be rejected"
    except InvalidEvent:
        pass







r"""
@'
\timing on
CREATE SCHEMA IF NOT EXISTS test_perf;
DROP TABLE IF EXISTS test_perf.points_test;
CREATE TABLE test_perf.points_test AS
SELECT g AS id, ST_SetSRID(ST_MakePoint(-8.8 + random()*1.8, 30.3 + random()*1.7), 4326) AS geom
FROM generate_series(1, 500000) AS g;
ANALYZE test_perf.points_test;

\echo ===== SANS INDEX =====
EXPLAIN (ANALYZE, BUFFERS)
WITH z AS (SELECT ST_Transform(ST_Buffer(ST_Transform(ST_SetSRID(ST_MakePoint(-8.39, 31.06), 4326), 32629), 5000), 4326) AS geom)
SELECT count(*) FROM test_perf.points_test p, z WHERE ST_Within(p.geom, z.geom);

CREATE INDEX idx_points_test_geom ON test_perf.points_test USING GIST (geom);
ANALYZE test_perf.points_test;

\echo ===== AVEC INDEX GIST =====
EXPLAIN (ANALYZE, BUFFERS)
WITH z AS (SELECT ST_Transform(ST_Buffer(ST_Transform(ST_SetSRID(ST_MakePoint(-8.39, 31.06), 4326), 32629), 5000), 4326) AS geom)
SELECT count(*) FROM test_perf.points_test p, z WHERE ST_Within(p.geom, z.geom);
'@ | docker exec -i seismic-risk-postgis psql -U seismic_app -d seismic_risk

##
"""
