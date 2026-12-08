from __future__ import annotations

from datetime import datetime
from typing import Any

from .morocco import is_in_morocco


class InvalidEvent(ValueError):
    pass


def validate_event(payload: Any) -> dict[str, Any]:
    """Validate and normalize the v1 Kafka event contract."""
    if not isinstance(payload, dict):
        raise InvalidEvent("Message root must be a JSON object")
    if payload.get("schema_version") != 1:
        raise InvalidEvent("schema_version must be 1")
    if payload.get("event_type") != "earthquake.detected":
        raise InvalidEvent("event_type must be earthquake.detected")
    event_id = payload.get("event_id")
    if not isinstance(event_id, str) or not event_id.strip():
        raise InvalidEvent("event_id is required")
    source_type = payload.get("source_type", "USGS")
    if source_type not in {"USGS", "SIMULATED"}:
        raise InvalidEvent("source_type must be USGS or SIMULATED")
    try:
        magnitude = float(payload["magnitude"])
        longitude = float(payload["longitude"])
        latitude = float(payload["latitude"])
        occurred_at = datetime.fromisoformat(str(payload["occurred_at"]).replace("Z", "+00:00"))
    except (KeyError, TypeError, ValueError) as exc:
        raise InvalidEvent(f"Invalid or missing numeric/date field: {exc}") from exc
    if not -1 <= magnitude <= 10:
        raise InvalidEvent("magnitude must be between -1 and 10")
    if not -180 <= longitude <= 180 or not -90 <= latitude <= 90:
        raise InvalidEvent("longitude/latitude are outside WGS84 bounds")
    if not is_in_morocco(longitude, latitude):
        raise InvalidEvent("event coordinates are outside the Moroccan study boundary")
    depth = payload.get("depth_km")
    try:
        depth = float(depth) if depth is not None else None
    except (TypeError, ValueError) as exc:
        raise InvalidEvent("depth_km must be numeric or null") from exc
    if depth is not None and not -10 <= depth <= 1000:
        raise InvalidEvent("depth_km must be between -10 and 1000")
    if occurred_at.tzinfo is None:
        raise InvalidEvent("occurred_at must include a timezone")
    return {
        "schema_version": 1,
        "event_type": "earthquake.detected",
        "event_id": event_id.strip(),
        "source_type": source_type,
        "occurred_at": occurred_at.isoformat(),
        "magnitude": magnitude,
        "depth_km": depth,
        "longitude": longitude,
        "latitude": latitude,
        "place": payload.get("place"),
        "source_url": payload.get("source_url"),
    }
