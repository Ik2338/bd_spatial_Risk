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
    geom geometry(Polygon, 4326) NOT NULL,
    calculee_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT zones_geom_valid CHECK (ST_IsValid(geom))
);

CREATE INDEX IF NOT EXISTS seismes_geom_gist ON app.seismes USING GIST (geom);
CREATE INDEX IF NOT EXISTS ecoles_geom_gist ON app.ecoles USING GIST (geom);
CREATE INDEX IF NOT EXISTS hopitaux_geom_gist ON app.hopitaux USING GIST (geom);
CREATE INDEX IF NOT EXISTS zones_geom_gist ON app.zones_risque USING GIST (geom);
CREATE INDEX IF NOT EXISTS seismes_time_idx ON app.seismes (occurred_at DESC);
CREATE INDEX IF NOT EXISTS seismes_source_type_idx ON app.seismes (source_type);

CREATE OR REPLACE FUNCTION app.refresh_risk_zone(p_usgs_id text)
RETURNS void
LANGUAGE plpgsql
AS $$
DECLARE
    v_magnitude double precision;
    v_geom geometry(Point, 4326);
    v_level text;
    v_radius integer;
BEGIN
    SELECT magnitude, geom INTO v_magnitude, v_geom
    FROM app.seismes WHERE usgs_id = p_usgs_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Unknown USGS event id: %', p_usgs_id;
    END IF;

    SELECT niveau, rayon_m INTO v_level, v_radius
    FROM app.regles_risque
    WHERE v_magnitude >= magnitude_min AND v_magnitude < magnitude_max
    ORDER BY magnitude_min DESC
    LIMIT 1;

    IF v_level IS NULL THEN
        RAISE EXCEPTION 'No risk rule matches magnitude % for event %', v_magnitude, p_usgs_id;
    END IF;

    INSERT INTO app.zones_risque (usgs_id, niveau, rayon_m, geom, calculee_at)
    VALUES (
        p_usgs_id,
        v_level,
        v_radius,
        ST_Transform(
            ST_Buffer(ST_Transform(v_geom, 32629), v_radius),
            4326
        )::geometry(Polygon, 4326),
        now()
    )
    ON CONFLICT (usgs_id) DO UPDATE SET
        niveau = EXCLUDED.niveau,
        rayon_m = EXCLUDED.rayon_m,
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

CREATE OR REPLACE VIEW app.statistiques_zones AS
SELECT z.usgs_id,
       s.occurred_at,
       s.magnitude,
       s.place AS lieu,
       z.niveau,
       z.rayon_m,
       ST_Area(ST_Transform(z.geom, 32629)) / 1000000.0 AS surface_km2,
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
