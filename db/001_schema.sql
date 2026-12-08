-- Spatial schema for the seismic-risk simulation. Safe to re-run; never drops data.
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE SCHEMA IF NOT EXISTS app;

CREATE TABLE IF NOT EXISTS app.seismes (
    usgs_id text PRIMARY KEY,
    occurred_at timestamptz NOT NULL,
    magnitude double precision NOT NULL CHECK (magnitude >= -1 AND magnitude <= 10),
    depth_km double precision CHECK (depth_km IS NULL OR depth_km BETWEEN -10 AND 1000),
    place text,
    source_url text,
    geom geometry(Point, 4326) NOT NULL,
    ingested_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT seismes_geom_valid CHECK (ST_IsValid(geom)),
    CONSTRAINT seismes_lon_lat CHECK (ST_X(geom) BETWEEN -180 AND 180 AND ST_Y(geom) BETWEEN -90 AND 90)
);

-- Existing catalog rows become USGS by default; synthetic demo events stay explicit.
ALTER TABLE app.seismes ADD COLUMN IF NOT EXISTS source_type text NOT NULL DEFAULT 'USGS';
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'seismes_source_type_check'
          AND conrelid = 'app.seismes'::regclass
    ) THEN
        ALTER TABLE app.seismes ADD CONSTRAINT seismes_source_type_check
            CHECK (source_type IN ('USGS', 'SIMULATED'));
    END IF;
END;
$$;

CREATE TABLE IF NOT EXISTS app.ecoles (
    osm_key text PRIMARY KEY,
    name text,
    education_type text NOT NULL,
    geom geometry(Point, 4326) NOT NULL,
    source_updated_at timestamptz,
    imported_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ecoles_geom_valid CHECK (ST_IsValid(geom)),
    CONSTRAINT ecoles_lon_lat CHECK (ST_X(geom) BETWEEN -180 AND 180 AND ST_Y(geom) BETWEEN -90 AND 90)
);

CREATE TABLE IF NOT EXISTS app.hopitaux (
    osm_key text PRIMARY KEY,
    name text,
    healthcare_type text NOT NULL DEFAULT 'hospital',
    geom geometry(Point, 4326) NOT NULL,
    source_updated_at timestamptz,
    imported_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT hopitaux_geom_valid CHECK (ST_IsValid(geom)),
    CONSTRAINT hopitaux_lon_lat CHECK (ST_X(geom) BETWEEN -180 AND 180 AND ST_Y(geom) BETWEEN -90 AND 90)
);

-- The radii are didactic scenario parameters, not scientific estimates.
CREATE TABLE IF NOT EXISTS app.regles_risque (
    niveau text PRIMARY KEY,
    magnitude_min double precision NOT NULL,
    magnitude_max double precision NOT NULL,
    rayon_m integer NOT NULL CHECK (rayon_m > 0),
    couleur text NOT NULL,
    CONSTRAINT regles_risque_range CHECK (magnitude_min < magnitude_max)
);

INSERT INTO app.regles_risque (niveau, magnitude_min, magnitude_max, rayon_m, couleur)
VALUES ('Modere', -1, 4, 5000, '#f4d03f'),
       ('Eleve', 4, 5, 10000, '#f39c12'),
       ('Fort', 5, 6, 25000, '#e74c3c'),
       ('Tres fort', 6, 10.01, 50000, '#8e244d')
ON CONFLICT (niveau) DO UPDATE SET
    magnitude_min = EXCLUDED.magnitude_min,
    magnitude_max = EXCLUDED.magnitude_max,
    rayon_m = EXCLUDED.rayon_m,
    couleur = EXCLUDED.couleur;

CREATE TABLE IF NOT EXISTS app.zones_risque (
    usgs_id text PRIMARY KEY REFERENCES app.seismes(usgs_id) ON DELETE CASCADE,
    niveau text NOT NULL REFERENCES app.regles_risque(niveau),
    rayon_m integer NOT NULL CHECK (rayon_m > 0),
    metric_srid integer NOT NULL,
    geom geometry(Polygon, 4326) NOT NULL,
    calculee_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT zones_geom_valid CHECK (ST_IsValid(geom))
);
ALTER TABLE app.zones_risque ADD COLUMN IF NOT EXISTS metric_srid integer;
UPDATE app.zones_risque z
SET metric_srid = 32600 + floor((ST_X(s.geom) + 180.0) / 6.0)::integer + 1
FROM app.seismes s
WHERE s.usgs_id = z.usgs_id AND z.metric_srid IS NULL;
ALTER TABLE app.zones_risque ALTER COLUMN metric_srid SET NOT NULL;

CREATE INDEX IF NOT EXISTS seismes_geom_gist ON app.seismes USING GIST (geom);
CREATE INDEX IF NOT EXISTS ecoles_geom_gist ON app.ecoles USING GIST (geom);
CREATE INDEX IF NOT EXISTS hopitaux_geom_gist ON app.hopitaux USING GIST (geom);
CREATE INDEX IF NOT EXISTS zones_geom_gist ON app.zones_risque USING GIST (geom);
CREATE INDEX IF NOT EXISTS seismes_time_idx ON app.seismes (occurred_at DESC);
CREATE INDEX IF NOT EXISTS seismes_source_type_idx ON app.seismes (source_type);
-- Geography GiST indexes support national nearest-facility KNN queries.
CREATE INDEX IF NOT EXISTS ecoles_geog_gist ON app.ecoles USING GIST ((geom::geography));
CREATE INDEX IF NOT EXISTS hopitaux_geog_gist ON app.hopitaux USING GIST ((geom::geography));

CREATE OR REPLACE FUNCTION app.refresh_risk_zone(p_usgs_id text)
RETURNS void
LANGUAGE plpgsql
AS $$
DECLARE
    v_magnitude double precision;
    v_geom geometry(Point, 4326);
    v_level text;
    v_radius integer;
    v_metric_srid integer;
BEGIN
    SELECT magnitude, geom INTO v_magnitude, v_geom
    FROM app.seismes WHERE usgs_id = p_usgs_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Unknown USGS event id: %', p_usgs_id;
    END IF;

    -- Each earthquake uses the local UTM zone for its longitude (north hemisphere).
    v_metric_srid := 32600 + floor((ST_X(v_geom) + 180.0) / 6.0)::integer + 1;

    SELECT niveau, rayon_m INTO v_level, v_radius
    FROM app.regles_risque
    WHERE v_magnitude >= magnitude_min AND v_magnitude < magnitude_max
    ORDER BY magnitude_min DESC
    LIMIT 1;

    IF v_level IS NULL THEN
        RAISE EXCEPTION 'No risk rule matches magnitude % for event %', v_magnitude, p_usgs_id;
    END IF;

    INSERT INTO app.zones_risque (usgs_id, niveau, rayon_m, metric_srid, geom, calculee_at)
    VALUES (
        p_usgs_id,
        v_level,
        v_radius,
        v_metric_srid,
        ST_Transform(
            ST_Buffer(ST_Transform(v_geom, v_metric_srid), v_radius),
            4326
        )::geometry(Polygon, 4326),
        now()
    )
    ON CONFLICT (usgs_id) DO UPDATE SET
        niveau = EXCLUDED.niveau,
        rayon_m = EXCLUDED.rayon_m,
        metric_srid = EXCLUDED.metric_srid,
        geom = EXCLUDED.geom,
        calculee_at = EXCLUDED.calculee_at;
END;
$$;

CREATE OR REPLACE VIEW app.ecoles_exposees AS
SELECT DISTINCT z.usgs_id || ':' || e.osm_key AS exposure_id,
       z.usgs_id, z.niveau, e.osm_key, e.name, e.education_type, e.geom, s.source_type
FROM app.zones_risque z
JOIN app.seismes s USING (usgs_id)
JOIN app.ecoles e ON ST_Within(e.geom, z.geom);

CREATE OR REPLACE VIEW app.hopitaux_exposes AS
SELECT DISTINCT z.usgs_id || ':' || h.osm_key AS exposure_id,
       z.usgs_id, z.niveau, h.osm_key, h.name, h.healthcare_type, h.geom, s.source_type
FROM app.zones_risque z
JOIN app.seismes s USING (usgs_id)
JOIN app.hopitaux h ON ST_Within(h.geom, z.geom);

CREATE OR REPLACE VIEW app.zones_risque_cartographie AS
SELECT z.usgs_id, s.source_type, s.place, s.magnitude, z.niveau, z.rayon_m,
       z.geom, z.calculee_at
FROM app.zones_risque z
JOIN app.seismes s USING (usgs_id);

CREATE OR REPLACE VIEW app.ecoles_exposees_simulees AS
SELECT exposure_id, usgs_id, source_type, niveau, osm_key, name, education_type, geom
FROM app.ecoles_exposees
WHERE source_type = 'SIMULATED';

CREATE OR REPLACE VIEW app.hopitaux_exposes_simules AS
SELECT exposure_id, usgs_id, source_type, niveau, osm_key, name, healthcare_type, geom
FROM app.hopitaux_exposes
WHERE source_type = 'SIMULATED';

-- One feature per exposed establishment/event. OSM type is encoded in osm_key
-- (node/ID, way/ID or relation/ID), so distinct nodes and polygons stay traceable.
CREATE OR REPLACE VIEW app.etablissements_exposes AS
SELECT usgs_id, source_type, 'ecole'::text AS categorie, osm_key, name,
       education_type AS sous_type, ST_X(geom) AS longitude, ST_Y(geom) AS latitude
FROM app.ecoles_exposees
UNION ALL
SELECT usgs_id, source_type, 'hopital'::text AS categorie, osm_key, name,
       healthcare_type AS sous_type, ST_X(geom) AS longitude, ST_Y(geom) AS latitude
FROM app.hopitaux_exposes;

-- Unique facilities over all events of the same source, retaining their most
-- severe exposure (largest configured buffer, then largest magnitude).
CREATE OR REPLACE VIEW app.ecoles_uniques_exposees AS
WITH exposed AS (
    SELECT e.osm_key, e.name, e.education_type, e.geom, s.source_type,
           z.usgs_id, s.magnitude, z.niveau, z.rayon_m, s.occurred_at
    FROM app.ecoles_exposees e
    JOIN app.seismes s USING (usgs_id)
    JOIN app.zones_risque z USING (usgs_id)
), ranked AS (
    SELECT exposed.*,
           count(*) OVER (PARTITION BY source_type, osm_key) AS nombre_seismes_exposants,
           row_number() OVER (
               PARTITION BY source_type, osm_key
               ORDER BY rayon_m DESC, magnitude DESC, occurred_at DESC, usgs_id
           ) AS ordre
    FROM exposed
)
SELECT osm_key, name, education_type, geom, source_type,
       usgs_id AS seisme_niveau_max, magnitude AS magnitude_max,
       niveau AS niveau_risque_max, rayon_m AS rayon_max_m,
       nombre_seismes_exposants
FROM ranked WHERE ordre = 1;

CREATE OR REPLACE VIEW app.hopitaux_uniques_exposes AS
WITH exposed AS (
    SELECT h.osm_key, h.name, h.healthcare_type, h.geom, s.source_type,
           z.usgs_id, s.magnitude, z.niveau, z.rayon_m, s.occurred_at
    FROM app.hopitaux_exposes h
    JOIN app.seismes s USING (usgs_id)
    JOIN app.zones_risque z USING (usgs_id)
), ranked AS (
    SELECT exposed.*,
           count(*) OVER (PARTITION BY source_type, osm_key) AS nombre_seismes_exposants,
           row_number() OVER (
               PARTITION BY source_type, osm_key
               ORDER BY rayon_m DESC, magnitude DESC, occurred_at DESC, usgs_id
           ) AS ordre
    FROM exposed
)
SELECT osm_key, name, healthcare_type, geom, source_type,
       usgs_id AS seisme_niveau_max, magnitude AS magnitude_max,
       niveau AS niveau_risque_max, rayon_m AS rayon_max_m,
       nombre_seismes_exposants
FROM ranked WHERE ordre = 1;

CREATE OR REPLACE VIEW app.etablissements_uniques_exposes AS
SELECT source_type || ':ecole:' || osm_key AS unique_feature_id,
       osm_key, name, education_type AS sous_type, geom, source_type,
       seisme_niveau_max, magnitude_max, niveau_risque_max, rayon_max_m,
       nombre_seismes_exposants, 'ecole'::text AS categorie
FROM app.ecoles_uniques_exposees
UNION ALL
SELECT source_type || ':hopital:' || osm_key AS unique_feature_id,
       osm_key, name, healthcare_type AS sous_type, geom, source_type,
       seisme_niveau_max, magnitude_max, niveau_risque_max, rayon_max_m,
       nombre_seismes_exposants, 'hopital'::text AS categorie
FROM app.hopitaux_uniques_exposes;

CREATE OR REPLACE VIEW app.statistiques_etablissements_uniques AS
SELECT source_type, categorie, niveau_risque_max AS niveau_risque,
       count(*) AS etablissements_uniques
FROM app.etablissements_uniques_exposes
GROUP BY source_type, categorie, niveau_risque_max;

-- Three non-overlapping distance rings; every event is buffered in its local UTM zone.
CREATE OR REPLACE VIEW app.anneaux_risque AS
WITH bands AS (
    SELECT * FROM (VALUES
        (0, 10, '0–10 km'::text),
        (10, 25, '10–25 km'::text),
        (25, 50, '25–50 km'::text)
    ) AS v(distance_min_km, distance_max_km, bande)
), buffered AS (
    SELECT s.usgs_id, s.source_type, s.place, s.magnitude, s.geom AS epicentre,
           b.distance_min_km, b.distance_max_km, b.bande,
           32600 + floor((ST_X(s.geom) + 180.0) / 6.0)::integer + 1 AS metric_srid
    FROM app.seismes s CROSS JOIN bands b
), projected AS (
    SELECT buffered.*, ST_Transform(epicentre, metric_srid) AS epicentre_metric
    FROM buffered
)
SELECT usgs_id || ':' || distance_max_km::text AS ring_id,
       usgs_id, source_type, place AS lieu, magnitude,
       distance_min_km, distance_max_km, bande,
       ST_Transform(
           CASE WHEN distance_min_km = 0
                THEN ST_Buffer(epicentre_metric, distance_max_km * 1000.0)
                ELSE ST_Difference(
                    ST_Buffer(epicentre_metric, distance_max_km * 1000.0),
                    ST_Buffer(epicentre_metric, distance_min_km * 1000.0)
                )
           END,
           4326
       ) AS geom
FROM projected;

CREATE OR REPLACE VIEW app.statistiques_anneaux AS
SELECT a.ring_id, a.usgs_id, a.source_type, a.lieu, a.magnitude,
       a.distance_min_km, a.distance_max_km, a.bande, a.geom,
       (SELECT count(*) FROM app.ecoles e
        WHERE ST_Within(e.geom, a.geom)) AS ecoles_dans_anneau,
       (SELECT count(*) FROM app.hopitaux h
        WHERE ST_Within(h.geom, a.geom)) AS hopitaux_dans_anneau
FROM app.anneaux_risque a;

-- KNN selects a candidate using the indexed projected expression; ST_Distance
-- reports the metric distance for that nearest feature.
CREATE OR REPLACE VIEW app.ecoles_plus_proches_seismes AS
SELECT s.usgs_id, s.source_type, s.occurred_at, s.magnitude,
       nearest.osm_key, nearest.name,
       nearest.distance_m AS distance_m,
       nearest.distance_m / 1000.0 AS distance_km,
       nearest.geom
FROM app.seismes s
LEFT JOIN LATERAL (
    SELECT e.osm_key, e.name, e.geom,
           ST_Distance(s.geom::geography, e.geom::geography) AS distance_m
    FROM app.ecoles e
    ORDER BY e.geom::geography <-> s.geom::geography
    LIMIT 1
) AS nearest ON TRUE;

CREATE OR REPLACE VIEW app.hopitaux_plus_proches_seismes AS
SELECT s.usgs_id, s.source_type, s.occurred_at, s.magnitude,
       nearest.osm_key, nearest.name,
       nearest.distance_m AS distance_m,
       nearest.distance_m / 1000.0 AS distance_km,
       nearest.geom
FROM app.seismes s
LEFT JOIN LATERAL (
    SELECT h.osm_key, h.name, h.geom,
           ST_Distance(s.geom::geography, h.geom::geography) AS distance_m
    FROM app.hopitaux h
    ORDER BY h.geom::geography <-> s.geom::geography
    LIMIT 1
) AS nearest ON TRUE;

CREATE OR REPLACE VIEW app.statistiques_zones AS
SELECT z.usgs_id,
       s.occurred_at,
       s.magnitude,
       s.place AS lieu,
       z.niveau,
       z.rayon_m,
       ST_Area(z.geom::geography) / 1000000.0 AS surface_km2,
       (SELECT count(*) FROM app.ecoles e WHERE ST_Within(e.geom, z.geom)) AS ecoles_exposees,
       (SELECT count(*) FROM app.hopitaux h WHERE ST_Within(h.geom, z.geom)) AS hopitaux_exposes,
       s.source_type
FROM app.zones_risque z
JOIN app.seismes s USING (usgs_id);

CREATE OR REPLACE VIEW app.statistiques_niveaux AS
SELECT niveau,
       count(*) AS nombre_zones,
       sum(ecoles_exposees) AS expositions_ecoles,
       sum(hopitaux_exposes) AS expositions_hopitaux,
       sum(ecoles_exposees + hopitaux_exposes) AS expositions_totales,
       source_type
FROM app.statistiques_zones
GROUP BY source_type, niveau;

COMMENT ON TABLE app.zones_risque IS 'Zones tampons théoriques pour une démonstration pédagogique; elles ne prédisent pas les dégâts réels.';
