from __future__ import annotations

import csv
import io
import logging
from typing import Any, Iterable

from . import data_sources
from .db import connect

logger = logging.getLogger(__name__)


def _copy_csv(cur: Any, statement: str, headers: list[str], rows: Iterable[list[Any]]) -> int:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(headers)
    count = 0
    for row in rows:
        writer.writerow(["" if value is None else value for value in row])
        count += 1
    buffer.seek(0)
    with cur.copy(statement) as copy:
        copy.write(buffer.read())
    return count


def import_earthquakes(start_time: str | None = None, min_magnitude: float | None = None) -> int:
    events = data_sources.fetch_earthquakes(start_time, min_magnitude)
    with connect() as conn, conn.cursor() as cur:
        cur.execute("""CREATE TEMP TABLE stage_seismes (
            usgs_id text, occurred_at timestamptz, magnitude double precision,
            depth_km double precision, place text, source_url text,
            longitude double precision, latitude double precision
        ) ON COMMIT DROP""")
        staged = _copy_csv(
            cur,
            "COPY stage_seismes (usgs_id, occurred_at, magnitude, depth_km, place, source_url, longitude, latitude) FROM STDIN WITH (FORMAT CSV, HEADER TRUE)",
            ["usgs_id", "occurred_at", "magnitude", "depth_km", "place", "source_url", "longitude", "latitude"],
            ([e[k] for k in ("usgs_id", "occurred_at", "magnitude", "depth_km", "place", "source_url", "longitude", "latitude")] for e in events),
        )
        cur.execute("""
            INSERT INTO app.seismes (usgs_id, occurred_at, magnitude, depth_km, place, source_url, geom, source_type)
            SELECT usgs_id, occurred_at, magnitude, depth_km, place, source_url,
                   ST_SetSRID(ST_MakePoint(longitude, latitude), 4326), 'USGS'
            FROM stage_seismes
            WHERE usgs_id IS NOT NULL AND magnitude IS NOT NULL
              AND longitude BETWEEN -180 AND 180 AND latitude BETWEEN -90 AND 90
            ON CONFLICT (usgs_id) DO UPDATE SET
                occurred_at = EXCLUDED.occurred_at,
                magnitude = EXCLUDED.magnitude,
                depth_km = EXCLUDED.depth_km,
                place = EXCLUDED.place,
                source_url = EXCLUDED.source_url,
                geom = EXCLUDED.geom,
                source_type = 'USGS',
                ingested_at = now()
        """)
        cur.execute("SELECT app.refresh_risk_zone(usgs_id) FROM stage_seismes WHERE usgs_id IS NOT NULL")
        logger.info("Import USGS terminé: %d lignes copiées en staging.", staged)
    return len(events)


def import_facilities() -> int:
    facilities = data_sources.fetch_facilities()
    with connect() as conn, conn.cursor() as cur:
        cur.execute("""CREATE TEMP TABLE stage_etablissements (
            osm_key text, category text, name text, subtype text,
            longitude double precision, latitude double precision, source_updated_at timestamptz
        ) ON COMMIT DROP""")
        staged = _copy_csv(
            cur,
            "COPY stage_etablissements (osm_key, category, name, subtype, longitude, latitude, source_updated_at) FROM STDIN WITH (FORMAT CSV, HEADER TRUE)",
            ["osm_key", "category", "name", "subtype", "longitude", "latitude", "source_updated_at"],
            ([f[k] for k in ("osm_key", "category", "name", "subtype", "longitude", "latitude", "source_updated_at")] for f in facilities),
        )
        cur.execute("""
            INSERT INTO app.ecoles (osm_key, name, education_type, geom, source_updated_at)
            SELECT osm_key, name, subtype,
                   ST_SetSRID(ST_MakePoint(longitude, latitude), 4326), source_updated_at
            FROM stage_etablissements
            WHERE category = 'school' AND longitude BETWEEN -180 AND 180 AND latitude BETWEEN -90 AND 90
            ON CONFLICT (osm_key) DO UPDATE SET
                name = EXCLUDED.name, education_type = EXCLUDED.education_type,
                geom = EXCLUDED.geom, source_updated_at = EXCLUDED.source_updated_at,
                imported_at = now()
        """)
        schools = cur.rowcount
        cur.execute("""
            INSERT INTO app.hopitaux (osm_key, name, healthcare_type, geom, source_updated_at)
            SELECT osm_key, name, subtype,
                   ST_SetSRID(ST_MakePoint(longitude, latitude), 4326), source_updated_at
            FROM stage_etablissements
            WHERE category = 'hospital' AND longitude BETWEEN -180 AND 180 AND latitude BETWEEN -90 AND 90
            ON CONFLICT (osm_key) DO UPDATE SET
                name = EXCLUDED.name, healthcare_type = EXCLUDED.healthcare_type,
                geom = EXCLUDED.geom, source_updated_at = EXCLUDED.source_updated_at,
                imported_at = now()
        """)
        hospitals = cur.rowcount
        logger.info("Import OSM terminé: %d établissements copiés (%d écoles, %d hôpitaux).", staged, schools, hospitals)
    return staged


def fetch_zone_statistics() -> list[dict[str, Any]]:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("""
            SELECT usgs_id, source_type, occurred_at, magnitude, lieu, niveau, rayon_m,
                   round(surface_km2::numeric, 2) AS surface_km2, ecoles_exposees, hopitaux_exposes
            FROM app.statistiques_zones ORDER BY occurred_at DESC
        """)
        columns = [d.name for d in cur.description]
        return [dict(zip(columns, row)) for row in cur.fetchall()]


def fetch_level_statistics() -> list[dict[str, Any]]:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("""
            SELECT source_type, niveau, nombre_zones, expositions_ecoles, expositions_hopitaux, expositions_totales
            FROM app.statistiques_niveaux
            ORDER BY nombre_zones DESC, niveau
        """)
        columns = [d.name for d in cur.description]
        return [dict(zip(columns, row)) for row in cur.fetchall()]
