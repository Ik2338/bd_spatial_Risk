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
