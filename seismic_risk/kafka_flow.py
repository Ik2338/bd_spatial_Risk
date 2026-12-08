from __future__ import annotations

import json
import logging
import math
import random
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from confluent_kafka import Consumer, KafkaError, KafkaException, Producer
from confluent_kafka.admin import AdminClient, NewTopic

from .db import connect
from . import data_sources
from .message_schema import InvalidEvent, validate_event
from .config import settings
from .morocco import is_in_morocco

logger = logging.getLogger(__name__)
GROUP_ID = "seismic-risk-postgis-v1"
SIMULATED_EVENT_ID = "SIMULATED-MARRAKECH-KAFKA-DEMO"


def _servers() -> str:
    return ",".join(host.strip() for host in settings.kafka_bootstrap_servers.split(",") if host.strip())


def ensure_topics() -> None:
    admin = AdminClient({"bootstrap.servers": _servers(), "client.id": "seismic-risk-admin"})
    existing = set(admin.list_topics(timeout=10).topics)
    missing = [name for name in (settings.kafka_topic, settings.kafka_dlq_topic) if name not in existing]
    if not missing:
        return
    futures = admin.create_topics([NewTopic(name, num_partitions=1, replication_factor=1) for name in missing])
    for topic, future in futures.items():
        try:
            future.result(10)
        except KafkaException as exc:
            error = exc.args[0]
            if error.code() != KafkaError.TOPIC_ALREADY_EXISTS:
                raise RuntimeError(f"Création du topic Kafka {topic} impossible: {error}") from exc


def publish_latest() -> str:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("""
            SELECT usgs_id, occurred_at, magnitude, depth_km, place, source_url,
                   ST_X(geom), ST_Y(geom)
            FROM app.seismes
            WHERE source_type = 'USGS'
            ORDER BY occurred_at DESC, usgs_id
            LIMIT 1
        """)
        row = cur.fetchone()
    if not row:
        raise RuntimeError("Aucun séisme réel n'est importé. Lancez import-earthquakes avant publish-latest.")
    payload = {
        "schema_version": 1,
        "event_type": "earthquake.detected",
        "event_id": row[0],
        "source_type": "USGS",
        "occurred_at": row[1].isoformat(),
        "magnitude": row[2],
        "depth_km": row[3],
        "place": row[4],
        "source_url": row[5],
        "longitude": row[6],
        "latitude": row[7],
    }
    return publish_event(payload)


def publish_simulated_marrakech() -> str:
    """Publish one stable, explicitly synthetic earthquake for the visible demo."""
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM app.ecoles")
        schools = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM app.hopitaux")
        hospitals = cur.fetchone()[0]
    if not schools and not hospitals:
        raise RuntimeError("Aucun établissement OSM n'est chargé. Lancez d'abord import-facilities.")
    payload = {
        "schema_version": 1,
        "event_type": "earthquake.detected",
        "event_id": SIMULATED_EVENT_ID,
        "source_type": "SIMULATED",
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "magnitude": 5.5,
        "depth_km": 10.0,
        "longitude": -7.9811,
        "latitude": 31.6295,
        "place": "M5.5 — Marrakech",
        "source_url": None,
    }
    return publish_event(payload)


def build_simulated_study_events(
    count: int = 5,
    seed: int = 42,
    occurred_at: datetime | None = None,
) -> list[dict[str, Any]]:
    """Build reproducible synthetic events at random points inside Morocco."""
    if not 1 <= count <= 10:
        raise ValueError("count must be between 1 and 10")
    rng = random.Random(seed)
    occurred_at = occurred_at or datetime.now(timezone.utc)
    events = []
    locations: list[tuple[float, float]] = []
    for index in range(1, count + 1):
        magnitude = round(rng.uniform(3.5, 5.8), 1)
        for _ in range(500):
            longitude = round(rng.uniform(settings.west, settings.east), 5)
            latitude = round(rng.uniform(settings.south, settings.north), 5)
            separated = all(
                math.hypot((longitude - other_lon) * math.cos(math.radians(latitude)), latitude - other_lat) >= 0.32
                for other_lon, other_lat in locations
            )
            if separated and is_in_morocco(longitude, latitude):
                break
        if not separated:
            raise ValueError("L'emprise est trop petite pour placer les événements avec un espacement lisible")
        locations.append((longitude, latitude))
        events.append({
            "schema_version": 1,
            "event_type": "earthquake.detected",
            "event_id": f"SIMULATED-MOROCCO-{seed}-{index:02d}",
            "source_type": "SIMULATED",
            "occurred_at": occurred_at.isoformat(),
            "magnitude": magnitude,
            "depth_km": round(rng.uniform(4.0, 18.0), 1),
            "longitude": longitude,
            "latitude": latitude,
            "place": f"M{magnitude:.1f} #{index:02d}",
            "source_url": None,
        })
    return events


def publish_simulated_study_area(count: int = 5, seed: int = 42) -> list[str]:
    """Publish reproducible synthetic events sampled across Morocco."""
    events = build_simulated_study_events(count, seed)
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM app.ecoles")
        schools = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM app.hopitaux")
        hospitals = cur.fetchone()[0]
    if not schools and not hospitals:
        raise RuntimeError("Aucun établissement OSM n'est chargé. Lancez d'abord import-facilities.")

    return publish_events(events)


def _usgs_payload(event: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "event_type": "earthquake.detected",
        "event_id": event["usgs_id"],
        "source_type": "USGS",
        "occurred_at": event["occurred_at"].isoformat(),
        "magnitude": event["magnitude"],
        "depth_km": event["depth_km"],
        "longitude": event["longitude"],
        "latitude": event["latitude"],
        "place": event["place"],
        "source_url": event["source_url"],
    }


def poll_usgs_once(
    lookback_minutes: int = 10,
    min_magnitude: float | None = None,
    max_events: int | None = None,
    seen_event_ids: set[str] | None = None,
) -> list[str]:
    """Fetch one recent USGS window and publish all its events to Kafka."""
    if lookback_minutes < 1:
        raise ValueError("lookback_minutes must be at least 1")
    end_time = datetime.now(timezone.utc)
    events = data_sources.fetch_recent_earthquakes(
        start_time=end_time - timedelta(minutes=lookback_minutes),
        end_time=end_time,
        min_magnitude=min_magnitude,
    )
    if max_events is not None:
        if max_events < 1:
            raise ValueError("max_events must be at least 1")
        events = events[-max_events:]
    payloads: list[dict[str, Any]] = []
    for event in events:
        if seen_event_ids is not None and event["usgs_id"] in seen_event_ids:
            continue
        payloads.append(_usgs_payload(event))
    event_ids = publish_events(payloads)
    by_id = {event["usgs_id"]: event for event in events}
    for event_id in event_ids:
        event = by_id[event_id]
        logger.info("USGS réel publié via Kafka: %s (%s, M%.1f).", event_id, event["place"], event["magnitude"])
    return event_ids


def watch_usgs(
    poll_seconds: int = 60,
    lookback_minutes: int = 10,
    min_magnitude: float | None = None,
    max_polls: int | None = None,
) -> int:
    """Poll USGS repeatedly; the overlapping window plus IDs avoids gaps/duplicates."""
    if poll_seconds < 5:
        raise ValueError("poll_seconds must be at least 5 seconds")
    if lookback_minutes < 1:
        raise ValueError("lookback_minutes must be at least 1")
    safe_lookback_minutes = max(lookback_minutes, math.ceil(poll_seconds / 60) + 2)
    if safe_lookback_minutes != lookback_minutes:
        logger.warning(
            "Fenêtre USGS portée à %d minutes pour chevaucher l'intervalle de polling.",
            safe_lookback_minutes,
        )
    seen: set[str] = set()
    polls = 0
    published_count = 0
    while max_polls is None or polls < max_polls:
        try:
            event_ids = poll_usgs_once(safe_lookback_minutes, min_magnitude, seen_event_ids=seen)
            seen.update(event_ids)
            published_count += len(event_ids)
        except Exception:
            if max_polls == 1:
                raise
            logger.exception("Échec d'une interrogation USGS; le producteur réessaiera au prochain cycle.")
        polls += 1
        if max_polls is not None and polls >= max_polls:
            break
        logger.info("Prochain contrôle USGS dans %d secondes.", poll_seconds)
        time.sleep(poll_seconds)
    return published_count


def publish_event(payload: dict[str, Any]) -> str:
    return publish_events([payload])[0]


def publish_events(payloads: list[dict[str, Any]]) -> list[str]:
    events = [validate_event(payload) for payload in payloads]
    if not events:
        return []
    ensure_topics()
    producer = Producer({
        "bootstrap.servers": _servers(),
        "client.id": "seismic-risk-producer",
        "acks": "all",
        "message.timeout.ms": 15000,
    })
    delivery: list[tuple[Any, Any]] = []
    for event in events:
        producer.produce(
            settings.kafka_topic,
            key=event["event_id"].encode("utf-8"),
            value=json.dumps(event, ensure_ascii=False).encode("utf-8"),
            on_delivery=lambda error, message: delivery.append((error, message)),
        )
    outstanding = producer.flush(15)
    if outstanding:
        raise TimeoutError(f"{outstanding} message(s) Kafka non livrés après 15 secondes")
    if len(delivery) != len(events):
        raise RuntimeError(f"Accusés Kafka reçus pour {len(delivery)}/{len(events)} événements")
    failures = [error for error, _ in delivery if error is not None]
    if failures:
        raise RuntimeError(f"Échec de livraison Kafka: {failures[0]}")
    for event, (_, message) in zip(events, delivery):
        logger.info("Événement %s %s envoyé vers %s (%s/%s).", event["source_type"], event["event_id"], settings.kafka_topic, message.partition(), message.offset())
    return [event["event_id"] for event in events]


def _persist_event(payload: dict[str, Any]) -> bool:
    event = validate_event(payload)
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT 1 FROM app.seismes WHERE usgs_id = %s", (event["event_id"],))
        duplicate = cur.fetchone() is not None
        cur.execute("""
            INSERT INTO app.seismes
                (usgs_id, occurred_at, magnitude, depth_km, place, source_url, geom, source_type)
            VALUES (%s, %s, %s, %s, %s, %s,
                    ST_SetSRID(ST_MakePoint(%s, %s), 4326), %s)
            ON CONFLICT (usgs_id) DO UPDATE SET
                occurred_at = EXCLUDED.occurred_at,
                magnitude = EXCLUDED.magnitude,
                depth_km = EXCLUDED.depth_km,
                place = EXCLUDED.place,
                source_url = EXCLUDED.source_url,
                geom = EXCLUDED.geom,
                source_type = EXCLUDED.source_type,
                ingested_at = now()
        """, (
            event["event_id"], event["occurred_at"], event["magnitude"], event["depth_km"],
            event.get("place"), event.get("source_url"), event["longitude"], event["latitude"],
            event["source_type"],
        ))
        cur.execute("SELECT app.refresh_risk_zone(%s)", (event["event_id"],))
    return duplicate


def consume(
    max_messages: int | None = None,
    target_event_id: str | None = None,
    target_timeout_seconds: int = 60,
) -> int:
    ensure_topics()
    consumer = Consumer({
        "bootstrap.servers": _servers(),
        "client.id": "seismic-risk-consumer",
        "group.id": GROUP_ID,
        "enable.auto.commit": False,
        "auto.offset.reset": "earliest",
    })
    dlq = Producer({"bootstrap.servers": _servers(), "client.id": "seismic-risk-dlq-producer", "acks": "all"})
    consumer.subscribe([settings.kafka_topic])
    processed = 0
    deadline = time.monotonic() + target_timeout_seconds if target_event_id else None
    target_seen = False
    try:
        logger.info("Consumer à l'écoute de %s (groupe %s).", settings.kafka_topic, GROUP_ID)
        while (max_messages is None or processed < max_messages) and not target_seen:
            if deadline is not None and time.monotonic() >= deadline:
                raise TimeoutError(f"L’événement Kafka ciblé {target_event_id} n’a pas été consommé en {target_timeout_seconds}s")
            message = consumer.poll(1.0)
            if message is None:
                continue
            if message.error():
                if message.error().code() == KafkaError._PARTITION_EOF:
                    continue
                raise RuntimeError(f"Erreur Kafka pendant la lecture: {message.error()}")
            event_id = None
            try:
                payload = json.loads(message.value().decode("utf-8"))
                duplicate = _persist_event(payload)
                event_id = payload["event_id"]
                logger.info("%s séisme %s dans PostGIS; zone recalculée.", "Doublon idempotent:" if duplicate else "Inséré:", payload["event_id"])
            except (InvalidEvent, json.JSONDecodeError, UnicodeDecodeError, AttributeError, TypeError, KeyError) as exc:
                raw_bytes = message.value()
                raw = raw_bytes.decode("utf-8", errors="replace") if raw_bytes is not None else "<null>"
                dlq_delivery: list[tuple[Any, Any]] = []
                dlq.produce(
                    settings.kafka_dlq_topic,
                    key=message.key(),
                    value=json.dumps({"error": str(exc), "raw": raw}, ensure_ascii=False).encode("utf-8"),
                    on_delivery=lambda error, result: dlq_delivery.append((error, result)),
                )
                dlq.flush(15)
                if not dlq_delivery or dlq_delivery[0][0] is not None:
                    raise RuntimeError("Échec de publication du message invalide vers le topic DLQ") from exc
                logger.error("Message invalide envoyé vers %s: %s", settings.kafka_dlq_topic, exc)
            consumer.commit(message=message, asynchronous=False)
            processed += 1
            target_seen = target_event_id is not None and event_id == target_event_id
    finally:
        consumer.close()
        dlq.flush(10)
    return processed
