"""Deduplicate likely OSM node/area pairs and summarize USGS exposures with Spark SQL."""
from __future__ import annotations

import os
import sys

from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F

EARTH_RADIUS_M = 6_371_008.8
DUPLICATE_DISTANCE_M = float(os.getenv("OSM_DUPLICATE_DISTANCE_M", "50"))


def read_postgres(spark: SparkSession, jdbc_url: str, user: str, password: str, table: str) -> DataFrame:
    return (
        spark.read.format("jdbc")
        .option("url", jdbc_url)
        .option("dbtable", table)
        .option("user", user)
        .option("password", password)
        .option("driver", "org.postgresql.Driver")
        .option("fetchsize", "1000")
        .load()
    )


def write_postgres(df: DataFrame, jdbc_url: str, user: str, password: str, table: str) -> None:
    (
        df.write.format("jdbc")
        .option("url", jdbc_url)
        .option("dbtable", table)
        .option("user", user)
        .option("password", password)
        .option("driver", "org.postgresql.Driver")
        .mode("overwrite")
        .save()
    )


def write_exports(df: DataFrame, output_root: str, name: str) -> None:
    ordered = df.orderBy(*df.columns)
    ordered.coalesce(1).write.mode("overwrite").option("header", "true").csv(f"{output_root}/{name}_csv")
    ordered.write.mode("overwrite").parquet(f"{output_root}/{name}_parquet")


def find_osm_duplicate_candidates(exposures: DataFrame) -> DataFrame:
    """Find conservative node-vs-area duplicate candidates, without editing OSM rows.

    A candidate needs an exact normalized name and category match, one OSM node,
    one way/relation and <= 50 m geodesic separation. Each node maps to its
    closest matching area per event; the audit output makes the heuristic visible.
    """
    normalized = exposures.withColumn(
        "nom_normalise",
        F.lower(F.trim(F.regexp_replace(F.coalesce(F.col("name"), F.lit("")), r"[^\p{L}\p{N}]+", " "))),
    )
    nodes = normalized.filter(F.col("osm_key").startswith("node/")).alias("n")
    areas = normalized.filter(
        F.col("osm_key").startswith("way/") | F.col("osm_key").startswith("relation/")
    ).alias("a")

    lat_n = F.radians(F.col("n.latitude"))
    lat_a = F.radians(F.col("a.latitude"))
    dlat = F.radians(F.col("a.latitude") - F.col("n.latitude"))
    dlon = F.radians(F.col("a.longitude") - F.col("n.longitude"))
    haversine = (
        F.pow(F.sin(dlat / 2.0), 2)
        + F.cos(lat_n) * F.cos(lat_a) * F.pow(F.sin(dlon / 2.0), 2)
    )
    distance = 2.0 * EARTH_RADIUS_M * F.asin(F.sqrt(F.least(F.lit(1.0), haversine)))

    matches = nodes.join(
        areas,
        (F.col("n.usgs_id") == F.col("a.usgs_id"))
        & (F.col("n.categorie") == F.col("a.categorie"))
        & (F.col("n.nom_normalise") != "")
        & (F.col("n.nom_normalise") == F.col("a.nom_normalise"))
        & (distance <= DUPLICATE_DISTANCE_M),
        "inner",
    ).select(
        F.col("n.usgs_id").alias("usgs_id"),
        F.col("n.categorie").alias("categorie"),
        F.col("n.osm_key").alias("osm_key_noeud"),
        F.col("a.osm_key").alias("osm_key_way_relation"),
        F.col("n.name").alias("nom"),
        distance.alias("distance_m"),
    )
    closest = Window.partitionBy("usgs_id", "categorie", "osm_key_noeud").orderBy(
        F.col("distance_m"), F.col("osm_key_way_relation")
    )
    return matches.withColumn("choix", F.row_number().over(closest)).filter(F.col("choix") == 1).drop("choix")


def main() -> int:
    jdbc_url = os.environ["SPARK_DB_URL"]
    user = os.environ["POSTGRES_USER"]
    password = os.environ["POSTGRES_PASSWORD"]
    output_root = os.getenv("SPARK_EXPOSURE_OUTPUT_PATH", "/output/exposure_analytics")

    spark = (
        SparkSession.builder
        .appName("SeismicRiskExposureAnalytics")
        .config("spark.sql.session.timeZone", "UTC")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")

    try:
        # These are the two PostGIS JDBC inputs. Spatial zones and point-in-polygon
        # decisions are already computed in PostGIS; Spark handles tabular analysis.
        events = (
            read_postgres(spark, jdbc_url, user, password, "app.seismes")
            .where(F.col("source_type") == "USGS")
            .select("usgs_id", "occurred_at", "magnitude", "source_type", "place")
        )
        exposures = (
            read_postgres(spark, jdbc_url, user, password, "app.etablissements_exposes")
            .where(F.col("source_type") == "USGS")
            .select("usgs_id", "source_type", "categorie", "osm_key", "name", "longitude", "latitude")
        )
        joined = exposures.join(events, ["usgs_id", "source_type"], "inner")
        if not events.take(1):
            raise RuntimeError("Aucun séisme USGS; importer d’abord le catalogue dans PostGIS.")

        duplicate_pairs = find_osm_duplicate_candidates(joined)
        duplicate_map = duplicate_pairs.select(
            "usgs_id", "categorie",
            F.col("osm_key_noeud").alias("osm_key_original"),
            F.col("osm_key_way_relation").alias("osm_key_canonique"),
        )

        event_rows = joined.alias("e")
        duplicate_rows = duplicate_map.alias("d")
        annotated = event_rows.join(
            duplicate_rows,
            (F.col("e.usgs_id") == F.col("d.usgs_id"))
            & (F.col("e.categorie") == F.col("d.categorie"))
            & (F.col("e.osm_key") == F.col("d.osm_key_original")),
            "left",
        ).select(
            *[F.col(f"e.{column}") for column in joined.columns],
            F.coalesce(F.col("d.osm_key_canonique"), F.col("e.osm_key")).alias("osm_key_canonique"),
        )
        canonical_order = Window.partitionBy("usgs_id", "categorie", "osm_key_canonique").orderBy(
            F.when(F.col("osm_key") == F.col("osm_key_canonique"), 0).otherwise(1), F.col("osm_key")
        )
        deduplicated = (
            annotated.withColumn("rang_canonique", F.row_number().over(canonical_order))
            .filter(F.col("rang_canonique") == 1)
            .drop("rang_canonique", "osm_key_original")
            .withColumnRenamed("osm_key", "osm_key_source")
            .withColumnRenamed("osm_key_canonique", "osm_key_unique")
        )

        observed_counts = deduplicated.groupBy("usgs_id", "source_type").agg(
            F.sum(F.when(F.col("categorie") == "ecole", 1).otherwise(0)).cast("long").alias("ecoles_uniques_exposees"),
            F.sum(F.when(F.col("categorie") == "hopital", 1).otherwise(0)).cast("long").alias("hopitaux_uniques_exposes"),
        )
        per_event_counts = (
            events.join(observed_counts, ["usgs_id", "source_type"], "left")
            .fillna({"ecoles_uniques_exposees": 0, "hopitaux_uniques_exposes": 0})
            .withColumn("expositions_uniques_totales", F.col("ecoles_uniques_exposees") + F.col("hopitaux_uniques_exposes"))
        )
        per_event_counts = per_event_counts.withColumn(
            "classe_magnitude",
            F.when(F.col("magnitude") < 4, "M < 4")
             .when(F.col("magnitude") < 5, "4 ≤ M < 5")
             .when(F.col("magnitude") < 6, "5 ≤ M < 6")
             .otherwise("M ≥ 6"),
        ).withColumn("annee", F.year("occurred_at"))

        by_class = per_event_counts.groupBy("source_type", "classe_magnitude").agg(
            F.countDistinct("usgs_id").cast("long").alias("nombre_seismes"),
            F.round(F.avg("ecoles_uniques_exposees"), 2).alias("moyenne_ecoles_par_seisme"),
            F.round(F.avg("hopitaux_uniques_exposes"), 2).alias("moyenne_hopitaux_par_seisme"),
            F.round(F.avg("expositions_uniques_totales"), 2).alias("moyenne_expositions_par_seisme"),
        )

        by_year = per_event_counts.groupBy("source_type", "annee").agg(
            F.countDistinct("usgs_id").cast("long").alias("nombre_seismes"),
            F.sum("ecoles_uniques_exposees").cast("long").alias("total_expositions_ecoles_uniques"),
            F.sum("hopitaux_uniques_exposes").cast("long").alias("total_expositions_hopitaux_uniques"),
            F.round(F.avg("expositions_uniques_totales"), 2).alias("moyenne_expositions_par_seisme"),
        )

        top10 = (
            per_event_counts.select("usgs_id", "source_type", "occurred_at", F.col("place").alias("lieu"),
                                    "magnitude", "ecoles_uniques_exposees", "hopitaux_uniques_exposes",
                                    "expositions_uniques_totales")
            .orderBy(F.desc("expositions_uniques_totales"), F.desc("magnitude"), F.asc("usgs_id"))
            .limit(10)
        )

        dedup_audit = duplicate_pairs.groupBy("categorie", "osm_key_noeud", "osm_key_way_relation", "nom").agg(
            F.round(F.min("distance_m"), 2).alias("distance_m_minimale"),
            F.countDistinct("usgs_id").cast("long").alias("nombre_seismes_ou_observations"),
        )

        outputs = {
            "spark_exposition_par_classe": by_class,
            "spark_exposition_par_annee": by_year,
            "spark_top10_seismes_exposition": top10,
            "spark_etablissements_exposes_dedoublonnes": deduplicated,
            "spark_osm_doublons_candidats": dedup_audit,
        }
        for table, df in outputs.items():
            write_postgres(df, jdbc_url, user, password, f"app.{table}")
            stem = table.removeprefix("spark_")
            write_exports(df, output_root, stem)

        print("Analyses Spark calculées sur les événements USGS uniquement :")
        by_class.orderBy("classe_magnitude").show(20, truncate=False)
        by_year.orderBy("annee").show(100, truncate=False)
        top10.show(10, truncate=False)
        print(f"Candidats de doublons OSM audités : {dedup_audit.count()}")
        print(f"Tables PostgreSQL : {', '.join(outputs)} (schéma app)")
        print(f"Exports CSV et Parquet : {output_root}")
        return 0
    finally:
        spark.stop()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Échec des analyses Spark d’exposition : {exc}", file=sys.stderr)
        raise
