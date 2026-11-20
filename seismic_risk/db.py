from __future__ import annotations

import logging
from pathlib import Path

import psycopg

from .config import ROOT, settings

logger = logging.getLogger(__name__)


def connect() -> psycopg.Connection:
    return psycopg.connect(**settings.db_kwargs())


def initialize_schema() -> None:
    sql_file = ROOT / "db" / "001_schema.sql"
    sql = sql_file.read_text(encoding="utf-8")
    with connect() as conn:
        conn.execute(sql)
    logger.info("Schéma PostGIS prêt (script idempotent exécuté).")
