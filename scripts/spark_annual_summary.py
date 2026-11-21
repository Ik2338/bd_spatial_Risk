"""Build an annual USGS earthquake quality/summary table with Spark SQL."""
from __future__ import annotations

import os
import sys

from pyspark.sql import SparkSession
from pyspark.sql import functions as F


def main() -> int:
    jdbc_url = os.environ["SPARK_DB_URL"]
    user = os.environ["POSTGRES_USER"]
    password = os.environ["POSTGRES_PASSWORD"]
    output_path = os.getenv("SPARK_OUTPUT_PATH", "/output/annual_summary")

    spark = (
        SparkSession.builder
        .appName("SeismicRiskAnnualSummary")
        .config("spark.sql.session.timeZone", "UTC")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")

    try:
        events = (
            spark.read.format("jdbc")
            .option("url", jdbc_url)
            .option("dbtable", "app.seismes")
            .option("user", user)
            .option("password", password)
            .option("driver", "org.postgresql.Driver")
            .option("fetchsize", "1000")
            .load()
            .where(F.col("source_type") == "USGS")
        )

        valid = (
            F.col("usgs_id").isNotNull()
            & F.col("occurred_at").isNotNull()
            & F.col("magnitude").between(-1.0, 10.0)
        )
        annual = (
            events.withColumn("annee", F.year("occurred_at"))
            .groupBy("annee")
            .agg(
                F.count("*").cast("long").alias("evenements_total"),
                F.sum(F.when(valid, 1).otherwise(0)).cast("long").alias("enregistrements_valides"),
                F.sum(F.when(~valid, 1).otherwise(0)).cast("long").alias("enregistrements_invalides"),
                F.sum(F.when(F.col("depth_km").isNull(), 1).otherwise(0)).cast("long").alias("profondeurs_absentes"),
                F.round(F.avg(F.when(valid, F.col("magnitude"))), 2).alias("magnitude_moyenne"),
                F.max(F.when(valid, F.col("magnitude"))).alias("magnitude_max"),
            )
            .orderBy("annee")
        )

        if not annual.take(1):
            raise RuntimeError("Aucun séisme dans app.seismes. Importer d’abord les données USGS.")

        print("Résumé annuel USGS calculé avec Spark SQL :")
        annual.show(100, truncate=False)

        # This table is dedicated to Spark and can safely be replaced on each run.
        (
            annual.write.format("jdbc")
            .option("url", jdbc_url)
            .option("dbtable", "app.spark_statistiques_annuelles")
            .option("user", user)
            .option("password", password)
            .option("driver", "org.postgresql.Driver")
            .mode("overwrite")
            .save()
        )
        (
            annual.coalesce(1).write.mode("overwrite")
            .option("header", "true")
            .csv(output_path)
        )
        print("Table PostgreSQL: app.spark_statistiques_annuelles")
        print(f"Export CSV Spark: {output_path}")
        return 0
    finally:
        spark.stop()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Échec du traitement Spark: {exc}", file=sys.stderr)
        raise
