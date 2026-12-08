from __future__ import annotations

import argparse
import json
import logging
import sys

from . import __version__
from .config import settings
from .db import connect, initialize_schema
from .importers import fetch_level_statistics, fetch_zone_statistics, import_earthquakes, import_facilities
from .kafka_flow import (
    consume,
    poll_usgs_once,
    publish_latest,
    publish_simulated_marrakech,
    publish_simulated_study_area,
    watch_usgs,
)


def _configure_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="seismic-risk", description="Analyse spatiale de zones d'impact sismique (simulation pédagogique).")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--verbose", action="store_true")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init-db", help="Créer le schéma PostGIS sans supprimer de données")
    earthquakes = commands.add_parser("import-earthquakes", help="Importer le catalogue officiel USGS GeoJSON depuis 2000")
    earthquakes.add_argument("--start", default=None, help=f"Date ISO de début (défaut: {settings.start_time})")
    earthquakes.add_argument("--min-magnitude", type=float, default=None)
    commands.add_parser("import-facilities", help="Importer écoles et hôpitaux OpenStreetMap via Overpass")
    commands.add_parser("stats", help="Afficher les statistiques d'exposition calculées par PostGIS")
    commands.add_parser("publish-latest", help="Publier le dernier séisme USGS importé dans Kafka")
    commands.add_parser("publish-simulated", help="Publier le séisme de démonstration SIMULATED près de Marrakech")
    random_demo = commands.add_parser("demo-random", help="Publier plusieurs séismes SIMULATED reproductibles dans l'emprise OSM")
    random_demo.add_argument("--count", type=int, default=5)
    random_demo.add_argument("--seed", type=int, default=42)
    usgs_demo = commands.add_parser("demo-usgs", help="Faire passer des événements récents USGS de la zone étudiée dans Kafka")
    usgs_demo.add_argument("--lookback-hours", type=int, default=168)
    usgs_demo.add_argument("--max-events", type=int, default=10)
    usgs_demo.add_argument("--timeout", type=int, default=90)
    watcher = commands.add_parser("watch-usgs", help="Producteur Kafka qui surveille périodiquement l'API USGS dans la zone étudiée")
    watcher.add_argument("--poll-seconds", type=int, default=60)
    watcher.add_argument("--lookback-minutes", type=int, default=10)
    watcher.add_argument("--min-magnitude", type=float, default=None)
    watcher.add_argument("--once", action="store_true", help="Faire une seule interrogation puis quitter")
    consumer = commands.add_parser("consume", help="Consommer Kafka et écrire les séismes dans PostGIS")
    consumer.add_argument("--max-messages", type=int, default=None, help="Arrêter après N messages; sinon écouter en continu")
    consumer.add_argument("--event-id", default=None, help="Continuer jusqu’à la consommation de cet identifiant")
    consumer.add_argument("--timeout", type=int, default=60, help="Délai maximal en secondes avec --event-id")
    simulated = commands.add_parser("demo-simulated", help="Publier, consommer et mesurer l’événement SIMULATED Marrakech")
    simulated.add_argument("--timeout", type=int, default=60, help="Délai maximal d’attente du Consumer Kafka")
    health = commands.add_parser("health", help="Vérifier PostGIS et Kafka")
    return parser


def _health() -> None:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT version(), PostGIS_Full_Version()")
        postgres, postgis = cur.fetchone()
        cur.execute("SELECT count(*) FROM app.seismes")
        earthquakes = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM app.ecoles")
        schools = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM app.hopitaux")
        hospitals = cur.fetchone()[0]
    from confluent_kafka.admin import AdminClient
    admin = AdminClient({"bootstrap.servers": settings.kafka_bootstrap_servers})
    topics = sorted(admin.list_topics(timeout=5).topics)
    print(json.dumps({"postgres": postgres, "postgis": postgis, "events": earthquakes, "schools": schools, "hospitals": hospitals, "kafka_topics": topics}, ensure_ascii=False, indent=2))


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    _configure_logging(args.verbose)
    try:
        if args.command == "init-db":
            initialize_schema()
        elif args.command == "import-earthquakes":
            print(f"Séismes USGS importés/mis à jour: {import_earthquakes(args.start, args.min_magnitude)}")
        elif args.command == "import-facilities":
            print(f"Établissements OpenStreetMap importés/mis à jour: {import_facilities()}")
        elif args.command == "stats":
            rows = fetch_zone_statistics()
            levels = fetch_level_statistics()
            print(json.dumps({"par_seisme": rows, "par_niveau": levels}, ensure_ascii=False, indent=2, default=str))
            print(f"Total zones: {len(rows)}; niveaux représentés: {len(levels)}")
        elif args.command == "publish-latest":
            print(f"Séisme envoyé dans Kafka: {publish_latest()}")
        elif args.command == "publish-simulated":
            print(f"Événement SIMULATED publié dans Kafka: {publish_simulated_marrakech()}")
        elif args.command == "demo-random":
            event_ids = publish_simulated_study_area(args.count, args.seed)
            consume(target_event_id=event_ids[-1], target_timeout_seconds=90)
            with connect() as conn, conn.cursor() as cur:
                cur.execute("""
                    SELECT usgs_id, source_type, lieu, magnitude, rayon_m,
                           round(surface_km2::numeric, 2), ecoles_exposees, hopitaux_exposes
                    FROM app.statistiques_zones WHERE usgs_id = ANY(%s) ORDER BY usgs_id
                """, (event_ids,))
                columns = [d.name for d in cur.description]
                rows = [dict(zip(columns, row)) for row in cur.fetchall()]
            print(json.dumps({"seed": args.seed, "events": rows}, ensure_ascii=False, indent=2, default=str))
        elif args.command == "demo-usgs":
            if args.lookback_hours < 1 or args.max_events < 1:
                raise ValueError("lookback-hours et max-events doivent être positifs")
            event_ids = poll_usgs_once(args.lookback_hours * 60, max_events=args.max_events)
            if event_ids:
                consume(target_event_id=event_ids[-1], target_timeout_seconds=args.timeout)
            if not event_ids:
                print("Aucun événement USGS trouvé dans l'emprise et la période demandées.")
            with connect() as conn, conn.cursor() as cur:
                cur.execute("""
                    SELECT usgs_id, source_type, lieu, magnitude, rayon_m,
                           round(surface_km2::numeric, 2), ecoles_exposees, hopitaux_exposes
                    FROM app.statistiques_zones WHERE usgs_id = ANY(%s) ORDER BY occurred_at DESC
                """, (event_ids,))
                columns = [d.name for d in cur.description]
                rows = [dict(zip(columns, row)) for row in cur.fetchall()]
            print(json.dumps({"source": "USGS", "events": rows}, ensure_ascii=False, indent=2, default=str))
        elif args.command == "watch-usgs":
            count = watch_usgs(
                poll_seconds=args.poll_seconds,
                lookback_minutes=args.lookback_minutes,
                min_magnitude=args.min_magnitude,
                max_polls=1 if args.once else None,
            )
            print(f"Événements USGS publiés dans Kafka: {count}")
        elif args.command == "consume":
            print(f"Messages Kafka consommés: {consume(args.max_messages, args.event_id, args.timeout)}")
        elif args.command == "demo-simulated":
            event_id = publish_simulated_marrakech()
            print(f"Producer Kafka: événement SIMULATED publié, id={event_id}")
            processed = consume(target_event_id=event_id, target_timeout_seconds=args.timeout)
            print(f"Consumer Kafka: message ciblé traité ({processed} message(s) lus jusque-là)")
            with connect() as conn, conn.cursor() as cur:
                cur.execute("""
                    SELECT source_type, magnitude, rayon_m,
                           round(surface_km2::numeric, 2), ecoles_exposees, hopitaux_exposes
                    FROM app.statistiques_zones WHERE usgs_id = %s
                """, (event_id,))
                row = cur.fetchone()
            if row is None:
                raise RuntimeError("Le Consumer n’a pas créé la zone PostGIS de l’événement SIMULATED.")
            print(json.dumps({
                "event_id": event_id, "source_type": row[0], "magnitude": row[1],
                "rayon_m": row[2], "surface_km2": float(row[3]),
                "ecoles_exposees": row[4], "hopitaux_exposes": row[5],
            }, ensure_ascii=False, indent=2))
        elif args.command == "health":
            _health()
        return 0
    except Exception as exc:
        logging.getLogger(__name__).exception("Échec de la commande %s", args.command)
        print(f"Erreur: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
