"""Country-boundary helpers using the project's Natural Earth Morocco outline."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

BOUNDARY_FILE = Path(__file__).resolve().parents[1] / "qgis" / "data" / "Maroc_Natural_Earth.geojson"


@lru_cache(maxsize=1)
def morocco_geometry() -> dict[str, Any]:
    if not BOUNDARY_FILE.is_file():
        raise FileNotFoundError(
            f"Frontière nationale introuvable: {BOUNDARY_FILE}. "
            "Exécutez scripts/prepare_morocco_context.py pour la créer."
        )
    collection = json.loads(BOUNDARY_FILE.read_text(encoding="utf-8"))
    feature = next(
        (f for f in collection.get("features", []) if f.get("properties", {}).get("admin") == "Morocco"),
        None,
    )
    if not feature or feature.get("geometry", {}).get("type") not in {"Polygon", "MultiPolygon"}:
        raise ValueError("La frontière Natural Earth du Maroc est absente ou invalide.")
    return feature["geometry"]


def _in_ring(longitude: float, latitude: float, ring: list[list[float]]) -> bool:
    inside = False
    previous = ring[-1]
    for current in ring:
        x1, y1 = previous[0], previous[1]
        x2, y2 = current[0], current[1]
        if (y1 > latitude) != (y2 > latitude):
            crossing_x = (x2 - x1) * (latitude - y1) / (y2 - y1) + x1
            if longitude < crossing_x:
                inside = not inside
        previous = current
    return inside


def _in_polygon(longitude: float, latitude: float, polygon: list[list[list[float]]]) -> bool:
    return bool(polygon) and _in_ring(longitude, latitude, polygon[0]) and not any(
        _in_ring(longitude, latitude, hole) for hole in polygon[1:]
    )


def is_in_morocco(longitude: float, latitude: float) -> bool:
    """Return whether a WGS84 point lies in the Morocco polygon (incl. its land parts)."""
    geometry = morocco_geometry()
    if geometry["type"] == "Polygon":
        return _in_polygon(longitude, latitude, geometry["coordinates"])
    return any(_in_polygon(longitude, latitude, polygon) for polygon in geometry["coordinates"])
