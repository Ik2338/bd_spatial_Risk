from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from typing import Any

from confluent_kafka import Consumer, KafkaError, KafkaException, Producer
from confluent_kafka.admin import AdminClient, NewTopic

from .db import connect
from .message_schema import InvalidEvent, validate_event
from .config import settings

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
            FROM app.seismes ORDER BY occurred_at DESC, usgs_id LIMIT 1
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
        "place": "SIMULATED — Marrakech (démo Kafka)",
        "source_url": None,
    }
    return publish_event(payload)


def publish_event(payload: dict[str, Any]) -> str:
    event = validate_event(payload)
    ensure_topics()
    producer = Producer({
        "bootstrap.servers": _servers(),
        "client.id": "seismic-risk-producer",
        "acks": "all",
        "message.timeout.ms": 15000,
    })
    delivery: list[tuple[Any, Any]] = []
    producer.produce(
        settings.kafka_topic,
        key=event["event_id"].encode("utf-8"),
        value=json.dumps(event, ensure_ascii=False).encode("utf-8"),
        on_delivery=lambda error, message: delivery.append((error, message)),
    )
    outstanding = producer.flush(15)
    if outstanding:
        raise TimeoutError(f"{outstanding} message(s) Kafka non livrés après 15 secondes")
    if not delivery or delivery[0][0] is not None:
        error = delivery[0][0] if delivery else "aucun accusé de livraison"
        raise RuntimeError(f"Échec de livraison Kafka: {error}")
    message = delivery[0][1]
    logger.info("Événement %s %s envoyé vers %s (%s/%s).", event["source_type"], event["event_id"], settings.kafka_topic, message.partition(), message.offset())
    return event["event_id"]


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
