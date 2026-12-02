from seismic_risk.data_sources import parse_usgs_geojson_feature, parse_usgs_row


def test_parses_realistic_usgs_csv_row():
    event = parse_usgs_row({
        "id": "us7000demo", "time": "2025-01-01T12:30:00.000Z", "latitude": "33.6",
        "longitude": "-7.6", "depth": "12.4", "mag": "4.2", "place": "Near Casablanca", "url": "https://example.org/event",
    })
    assert event is not None
    assert event["usgs_id"] == "us7000demo"
    assert event["longitude"] == -7.6
    assert event["depth_km"] == 12.4
    assert event["occurred_at"].utcoffset().total_seconds() == 0


def test_rejects_invalid_coordinates_and_missing_id():
    invalid = {"id": "bad", "time": "2025-01-01T12:30:00Z", "latitude": "95", "longitude": "0", "depth": "", "mag": "3"}
    assert parse_usgs_row(invalid) is None
    invalid["latitude"] = "33.6"
    invalid["id"] = ""
    assert parse_usgs_row(invalid) is None


def test_parses_recent_usgs_geojson_feature():
    event = parse_usgs_geojson_feature({
        "id": "us7000feed",
        "properties": {
            "mag": 4.7,
            "time": 1735734600000,
            "place": "Near Marrakech",
            "url": "https://earthquake.usgs.gov/earthquakes/eventpage/us7000feed",
        },
        "geometry": {"coordinates": [-8.1, 31.4, 9.5]},
    })
    assert event is not None
    assert event["usgs_id"] == "us7000feed"
    assert event["longitude"] == -8.1
    assert event["latitude"] == 31.4
    assert event["depth_km"] == 9.5
    assert event["place"] == "Near Marrakech"
    assert event["occurred_at"].utcoffset().total_seconds() == 0


def test_rejects_invalid_usgs_geojson_feature():
    assert parse_usgs_geojson_feature({
        "id": "bad", "properties": {"mag": 3, "time": 1735734600000},
        "geometry": {"coordinates": [0, 95, 10]},
    }) is None
