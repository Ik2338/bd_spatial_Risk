from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_local_env() -> None:
    """Load the project's simple KEY=VALUE .env file without overriding process env."""
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_local_env()


def validate_region(west: float, south: float, east: float, north: float) -> None:
    if not (-180 <= west < east <= 180):
        raise ValueError("Region longitude bounds must satisfy -180 <= west < east <= 180")
    if not (-90 <= south < north <= 90):
        raise ValueError("Region latitude bounds must satisfy -90 <= south < north <= 90")


def _float(name: str, default: float) -> float:
    return float(os.getenv(name, str(default)))


@dataclass(frozen=True)
class Settings:
    db_host: str = os.getenv("DB_HOST", "localhost")
    db_port: int = int(os.getenv("DB_PORT", "55432"))
    db_name: str = os.getenv("DB_NAME", "seismic_risk")
    db_user: str = os.getenv("DB_USER", "seismic_app")
    db_password: str = os.getenv("DB_PASSWORD", "change-me-local-only")
    kafka_bootstrap_servers: str = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "127.0.0.1:9092")
    kafka_topic: str = os.getenv("KAFKA_TOPIC", "seismic.events")
    kafka_dlq_topic: str = os.getenv("KAFKA_DLQ_TOPIC", "seismic.events.dead-letter")
    min_magnitude: float = _float("USGS_MIN_MAGNITUDE", 1.0)
    start_time: str = os.getenv("USGS_START_TIME", "2000-01-01")
    region_name: str = os.getenv("REGION_NAME", "Maroc")
    # Bounding box for USGS/Overpass requests; exact Moroccan land filtering
    # is applied with the Natural Earth country polygon in morocco.py.
    west: float = _float("REGION_WEST", -17.2)
    south: float = _float("REGION_SOUTH", 20.7)
    east: float = _float("REGION_EAST", -0.9)
    north: float = _float("REGION_NORTH", 36.2)
    overpass_url: str = os.getenv("OVERPASS_URL", "https://overpass-api.de/api/interpreter")

    def db_kwargs(self) -> dict[str, object]:
        return {
            "host": self.db_host,
            "port": self.db_port,
            "dbname": self.db_name,
            "user": self.db_user,
            "password": self.db_password,
            "connect_timeout": 8,
            "application_name": "seismic-risk-app",
        }

    def __post_init__(self) -> None:
        validate_region(self.west, self.south, self.east, self.north)


settings = Settings()
