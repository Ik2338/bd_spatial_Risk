"""Prepare a compact country outline and study-area locator for QGIS."""
from __future__ import annotations

import json
from pathlib import Path

import requests


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "qgis" / "data"
RAW = DATA_DIR / "natural_earth_morocco_pov.geojson"
MOROCCO = DATA_DIR / "Maroc_Natural_Earth.geojson"
STUDY_AREA = DATA_DIR / "Emprise_Al_Haouz_Marrakech.geojson"
SOURCE = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.1/geojson/ne_10m_admin_0_countries_mar.geojson"
COUNTRIES_RAW = DATA_DIR / "natural_earth_countries_10m.geojson"
PLACES_RAW = DATA_DIR / "natural_earth_populated_places_10m.geojson"
REGIONAL_COUNTRIES = DATA_DIR / "Frontieres_region.geojson"
MOROCCAN_CITIES = DATA_DIR / "Villes_maroc.geojson"
COUNTRIES_SOURCE = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.1/geojson/ne_10m_admin_0_countries.geojson"
PLACES_SOURCE = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.1/geojson/ne_10m_populated_places.geojson"
REGIONAL_ADMINS = {"Morocco", "Algeria", "Mauritania", "Western Sahara", "Spain", "Portugal", "Mali"}


def write_geojson(path: Path, feature: dict) -> None:
    if feature.get("type") == "FeatureCollection":
        collection = {"type": "FeatureCollection", "name": path.stem, "features": feature["features"]}
    else:
        collection = {"type": "FeatureCollection", "name": path.stem, "features": [feature]}
    path.write_text(json.dumps(collection, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def valid_collection(path: Path) -> bool:
    if not path.exists():
        return False
    try:
        collection = json.loads(path.read_text(encoding="utf-8"))
        return collection.get("type") == "FeatureCollection" and all(
            feature.get("type") == "Feature" for feature in collection.get("features", [])
        )
    except (OSError, json.JSONDecodeError, AttributeError):
        return False


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not MOROCCO.exists():
        if not RAW.exists():
            response = requests.get(SOURCE, timeout=90)
            response.raise_for_status()
            RAW.write_bytes(response.content)
        collection = json.loads(RAW.read_text(encoding="utf-8"))
        feature = next((f for f in collection["features"] if f.get("properties", {}).get("ADMIN") == "Morocco"), None)
        if feature is None:
            raise RuntimeError("La feature Morocco est absente du fichier Natural Earth POV Maroc.")
        props = feature.get("properties", {})
        outline = {
            "type": "Feature",
            "properties": {
                "name": "Maroc",
                "admin": props.get("ADMIN"),
                "source": "Natural Earth 5.1.1 - Admin 0 Countries, Morocco POV",
            },
            "geometry": feature["geometry"],
        }
        write_geojson(MOROCCO, outline)

    west, south, east, north = -8.8, 30.3, -7.0, 32.0
    locator = {
        "type": "Feature",
        "properties": {"name": "Emprise Al Haouz - Marrakech"},
        "geometry": {"type": "Polygon", "coordinates": [[
            [west, south], [east, south], [east, north], [west, north], [west, south],
        ]]},
    }
    if not STUDY_AREA.exists():
        write_geojson(STUDY_AREA, locator)
    RAW.unlink(missing_ok=True)

    sources = (
        (REGIONAL_COUNTRIES, COUNTRIES_RAW, COUNTRIES_SOURCE),
        (MOROCCAN_CITIES, PLACES_RAW, PLACES_SOURCE),
    )
    for output, path, url in sources:
        if not valid_collection(output) and not path.exists():
            response = requests.get(url, timeout=120)
            response.raise_for_status()
            path.write_bytes(response.content)

    if not valid_collection(REGIONAL_COUNTRIES):
        source_countries = json.loads(COUNTRIES_RAW.read_text(encoding="utf-8"))
        features = []
        for feature in source_countries["features"]:
            props = feature.get("properties", {})
            if props.get("ADMIN") in REGIONAL_ADMINS:
                features.append({
                    "type": "Feature",
                    "properties": {"name": props.get("ADMIN"), "iso_a3": props.get("ADM0_A3")},
                    "geometry": feature["geometry"],
                })
        if not any(f["properties"]["name"] == "Morocco" for f in features):
            raise RuntimeError("Le contour du Maroc est absent du jeu de frontières Natural Earth.")
        write_geojson(REGIONAL_COUNTRIES, {"type": "FeatureCollection", "features": features})

    if not valid_collection(MOROCCAN_CITIES):
        source_places = json.loads(PLACES_RAW.read_text(encoding="utf-8"))
        places = []
        for feature in source_places["features"]:
            props = feature.get("properties", {})
            country = props.get("ADM0NAME") or props.get("ADMIN") or props.get("SOV0NAME")
            name = props.get("NAMEASCII") or props.get("NAME")
            if country != "Morocco" or not name:
                continue
            rank = props.get("LABELRANK", props.get("SCALERANK", 99))
            try:
                rank = int(rank)
            except (TypeError, ValueError):
                rank = 99
            places.append({
                "type": "Feature",
                "properties": {"name": name, "labelrank": rank},
                "geometry": feature["geometry"],
            })
        if not places:
            raise RuntimeError("Aucune ville marocaine n’a été trouvée dans Natural Earth Populated Places.")
        write_geojson(MOROCCAN_CITIES, {"type": "FeatureCollection", "features": places})

    COUNTRIES_RAW.unlink(missing_ok=True)
    PLACES_RAW.unlink(missing_ok=True)
    print(f"Couches de frontières, villes et emprise disponibles dans {DATA_DIR}.")


if __name__ == "__main__":
    main()
