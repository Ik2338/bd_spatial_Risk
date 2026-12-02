from __future__ import annotations

import csv
import io
import logging
from datetime import datetime, timezone
from typing import Any

import requests

from .config import settings

logger = logging.getLogger(__name__)
USGS_QUERY = "https://earthquake.usgs.gov/fdsnws/event/1/query"
USER_AGENT = "seismic-risk-university-project/0.1 (USGS and OpenStreetMap import)"
OVERPASS_FALLBACKS = (
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
)


def parse_usgs_row(row: dict[str, str]) -> dict[str, Any] | None:
    """Validate one USGS CSV row and normalize its source fields."""
    try:
        event_id = (row.get("id") or "").strip()
        magnitude = float(row["mag"])
        longitude = float(row["longitude"])
        latitude = float(row["latitude"])
        occurred_at = datetime.fromisoformat(row["time"].replace("Z", "+00:00"))
        depth_value = row.get("depth", "").strip()
        depth_km = float(depth_value) if depth_value else None
        if not event_id or not -1 <= magnitude <= 10:
            return None
        if not -180 <= longitude <= 180 or not -90 <= latitude <= 90:
            return None
        if occurred_at.tzinfo is None:
            occurred_at = occurred_at.replace(tzinfo=timezone.utc)
        return {
            "usgs_id": event_id,
            "occurred_at": occurred_at.astimezone(timezone.utc),
            "magnitude": magnitude,
            "depth_km": depth_km,
            "place": row.get("place") or None,
            "source_url": row.get("url") or None,
            "longitude": longitude,
            "latitude": latitude,
        }
    except (KeyError, TypeError, ValueError):
        return None


def fetch_earthquakes(start_time: str | None = None, min_magnitude: float | None = None) -> list[dict[str, Any]]:
    params = {
        "format": "csv",
        "starttime": start_time or settings.start_time,
        "minmagnitude": min_magnitude if min_magnitude is not None else settings.min_magnitude,
        "minlatitude": settings.south,
        "maxlatitude": settings.north,
        "minlongitude": settings.west,
        "maxlongitude": settings.east,
        "orderby": "time",
        "limit": 20000,
    }
    response = requests.get(USGS_QUERY, params=params, headers={"User-Agent": USER_AGENT}, timeout=60)
    response.raise_for_status()
    rows = (parse_usgs_row(row) for row in csv.DictReader(io.StringIO(response.text)))
    valid = [row for row in rows if row is not None]
    logger.info("USGS: %d lignes valides récupérées pour %s.", len(valid), settings.region_name)
    return valid


def parse_usgs_geojson_feature(feature: dict[str, Any]) -> dict[str, Any] | None:
    """Normalize one FDSN GeoJSON feature to the project's earthquake record."""
    try:
        properties = feature.get("properties") or {}
        coordinates = (feature.get("geometry") or {}).get("coordinates") or []
        event_id = str(feature.get("id") or properties.get("code") or "").strip()
        magnitude = float(properties["mag"])
        longitude, latitude = float(coordinates[0]), float(coordinates[1])
        timestamp_ms = int(properties["time"])
        occurred_at = datetime.fromtimestamp(timestamp_ms / 1000, tz=timezone.utc)
        depth_value = coordinates[2] if len(coordinates) > 2 else None
        depth_km = float(depth_value) if depth_value is not None else None
        if not event_id or not -1 <= magnitude <= 10:
            return None
        if not -180 <= longitude <= 180 or not -90 <= latitude <= 90:
            return None
        return {
            "usgs_id": event_id,
            "occurred_at": occurred_at,
            "magnitude": magnitude,
            "depth_km": depth_km,
            "place": properties.get("place") or None,
            "source_url": properties.get("url") or None,
            "longitude": longitude,
            "latitude": latitude,
        }
    except (KeyError, IndexError, TypeError, ValueError, OverflowError, OSError):
        return None


def fetch_recent_earthquakes(
    start_time: datetime,
    end_time: datetime | None = None,
    min_magnitude: float | None = None,
) -> list[dict[str, Any]]:
    """Poll recent USGS GeoJSON events in the configured study-area rectangle."""
    end_time = end_time or datetime.now(timezone.utc)
    if start_time.tzinfo is None or end_time.tzinfo is None:
        raise ValueError("USGS polling timestamps must include a timezone")
    params = {
        "format": "geojson",
        "starttime": start_time.astimezone(timezone.utc).isoformat(),
        "endtime": end_time.astimezone(timezone.utc).isoformat(),
        "minmagnitude": min_magnitude if min_magnitude is not None else settings.min_magnitude,
        "minlatitude": settings.south,
        "maxlatitude": settings.north,
        "minlongitude": settings.west,
        "maxlongitude": settings.east,
        "orderby": "time-asc",
        "limit": 2000,
    }
    response = requests.get(USGS_QUERY, params=params, headers={"User-Agent": USER_AGENT}, timeout=30)
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict) or not isinstance(payload.get("features"), list):
        raise ValueError("USGS GeoJSON response has no features array")
    events = [parse_usgs_geojson_feature(feature) for feature in payload["features"]]
    valid = [event for event in events if event is not None]
    logger.info("USGS GeoJSON: %d nouveaux événements valides reçus pour %s.", len(valid), settings.region_name)
    return valid


def fetch_facilities() -> list[dict[str, Any]]:
    bbox = f"{settings.south},{settings.west},{settings.north},{settings.east}"
    query = f"""[out:json][timeout:90];
(
  nwr[\"amenity\"~\"^(school|college|university)$\"]({bbox});
  nwr[\"amenity\"=\"hospital\"]({bbox});
  nwr[\"healthcare\"=\"hospital\"]({bbox});
);
out center tags;"""
    payload = None
    errors: list[str] = []
    for endpoint in dict.fromkeys((settings.overpass_url, *OVERPASS_FALLBACKS)):
        try:
            response = requests.post(
                endpoint,
                data={"data": query},
                headers={"User-Agent": USER_AGENT},
                timeout=(20, 120),
            )
            response.raise_for_status()
            payload = response.json()
            logger.info("OpenStreetMap interrogé via %s.", endpoint)
            break
        except (requests.RequestException, ValueError) as exc:
            errors.append(f"{endpoint}: {exc}")
            logger.warning("Endpoint Overpass indisponible (%s): %s", endpoint, exc)
    if payload is None:
        raise RuntimeError("Tous les endpoints Overpass ont échoué: " + " | ".join(errors))
    results: dict[str, dict[str, Any]] = {}
    for element in payload.get("elements", []):
        tags = element.get("tags") or {}
        amenity = tags.get("amenity", "")
        healthcare = tags.get("healthcare", "")
        if amenity in {"school", "college", "university"}:
            category = "school"
            subtype = amenity
        elif amenity == "hospital" or healthcare == "hospital":
            category = "hospital"
            subtype = healthcare or amenity
        else:
            continue
        lat = element.get("lat", (element.get("center") or {}).get("lat"))
        lon = element.get("lon", (element.get("center") or {}).get("lon"))
        try:
            lat, lon = float(lat), float(lon)
        except (TypeError, ValueError):
            continue
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            continue
        key = f"{element.get('type')}/{element.get('id')}"
        results[key] = {
            "osm_key": key,
            "category": category,
            "name": tags.get("name"),
            "subtype": subtype,
            "longitude": lon,
            "latitude": lat,
            "source_updated_at": element.get("timestamp"),
        }
    facilities = list(results.values())
    logger.info("OpenStreetMap: %d établissements valides récupérés pour %s.", len(facilities), settings.region_name)
    return facilities
