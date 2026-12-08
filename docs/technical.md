# Documentation technique

## Diagramme de données

```mermaid
erDiagram
  SEISMES ||--o| ZONES_RISQUE : genere
  REGLES_RISQUE ||--o{ ZONES_RISQUE : parametre
  SEISMES {
    text usgs_id PK
    timestamptz occurred_at
    float magnitude
    float depth_km
    text source_type
    geometry_Point_4326 geom
  }
  ECOLES {
    text osm_key PK
    text name
    text education_type
    geometry_Point_4326 geom
  }
  HOPITAUX {
    text osm_key PK
    text name
    text healthcare_type
    geometry_Point_4326 geom
  }
  REGLES_RISQUE {
    text niveau PK
    float magnitude_min
    float magnitude_max
    int rayon_m
  }
  ZONES_RISQUE {
    text usgs_id PK,FK
    text niveau FK
    int rayon_m
    int metric_srid
    geometry_Polygon_4326 geom
  }
```

Les vues d’exposition réalisent la relation spatiale entre chaque point d’établissement et les zones. Elles associent le point au séisme exposant; un établissement peut donc apparaître pour plusieurs événements, mais une seule fois pour un couple établissement/séisme.

## Ingestion CSV / points

Le client Python charge les lignes dans une table temporaire avec `COPY FROM STDIN CSV HEADER`, équivalent contrôlé d’une importation batch `\copy`. Les coordonnées sont converties par `ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)`. Le `ON CONFLICT` sur l’identifiant source actualise la ligne au lieu de créer un doublon.

## Requêtes spatiales importantes

```sql
-- Construire un buffer en mètres puis stocker/reprojeter en WGS84
ST_Transform(ST_Buffer(ST_Transform(seisme.geom, metric_srid), rayon_m), 4326)

-- Établissements strictement à l'intérieur (frontière exclue)
ST_Within(etablissement.geom, zone.geom)

-- Aire métrique exprimée en km²
ST_Area(zone.geom::geography) / 1000000.0

-- Hôpital le plus proche d'un séisme : KNN pour le candidat, ST_Distance pour la valeur
SELECT s.usgs_id, nearest.osm_key,
       ST_Distance(s.geom::geography, nearest.geom::geography) AS distance_m
FROM app.seismes s
CROSS JOIN LATERAL (
    SELECT h.osm_key, h.geom
    FROM app.hopitaux h
    ORDER BY h.geom::geography <-> s.geom::geography
    LIMIT 1
) AS nearest
WHERE s.usgs_id = 'us7000kufc';
```

`ST_Within` exprime une inclusion topologique, pas une distance. Les buffers utilisent la zone UTM nord locale de chaque épicentre, puis sont stockés en 4326; les surfaces et distances nationales utilisent geography. `ST_IsValid` et des contraintes de coordonnées protègent les géométries ponctuelles et les zones.

Les vues `app.ecoles_uniques_exposees` et `app.hopitaux_uniques_exposes` regroupent les relations d’exposition par identifiant OSM et source. Elles donnent le niveau maximal selon le plus grand rayon de risque, le séisme qui l’a produit et le nombre de séismes exposants. Ce décompte est distinct du total des relations zone/établissement.

Les index `ecoles_geog_gist` et `hopitaux_geog_gist` sont des index GiST sur `geom::geography`. Les vues de proximité utilisent `<->` pour classer les candidats et `ST_Distance` pour produire la distance métrique. Il s’agit d’une distance à vol d’oiseau, sans réseau routier.

La vue `app.anneaux_risque` construit trois couronnes métriques non chevauchantes, identiques pour chaque séisme. Ce sont des classes de distance, pas des classes de magnitude. `app.statistiques_anneaux` compte les points contenus dans chacune des bandes.

## Indexation

Les index GiST sur les géométries permettent au planificateur de filtrer les candidats par rectangles englobants avant le calcul exact du prédicat. `seismes_time_idx` accélère les consultations par date. Pour le rapport, comparer un `EXPLAIN (ANALYZE, BUFFERS)` sur les jointures réelles après l’import.

## Kafka

L’import batch CSV USGS et l’import OSM Overpass restent des flux distincts de Kafka. En complément, `watch-usgs` interroge l’API FDSN au format GeoJSON toutes les 60 secondes par défaut, sur une enveloppe nationale, puis filtre chaque événement au moyen du contour pays Natural Earth et une fenêtre temporelle chevauchante de 10 minutes. Le producteur normalise les propriétés GeoJSON (`id`, `time`, `mag`, `place`, `url`, coordonnées et profondeur), publie un message par événement avec `source_type=USGS`, puis le consommateur continu le valide, fait l’upsert et recalcule la zone. C’est du polling périodique d’une API USGS, pas une connexion push temps réel. `demo-usgs` fait un essai borné (période et nombre d’événements configurables) et attend le traitement de chaque identifiant.

`publish-latest` reste disponible pour rejouer le dernier événement importé et vérifier l’idempotence. `publish-simulated` publie le scénario fixe M5,5 à Marrakech. `demo-random --count 5 --seed 42` crée plusieurs événements synthétiques reproductibles à l’intérieur de l’emprise OSM; changer la graine produit un autre ensemble et garder la même graine réutilise les mêmes identifiants. Les événements sont échantillonnés dans le polygone national du Maroc. Les comptes nationaux d’exposition nécessitent l’exécution de l’import national des établissements OSM.

Le JSON versionné contient l’origine, le type d’événement, l’identifiant, la date, la magnitude, la profondeur, la longitude, la latitude, le lieu et l’URL. Le Consumer a l’auto-commit désactivé; il écrit `source_type` avec upsert PostGIS, recalcule la zone dans la même transaction, puis acquitte l’offset. Un message invalide part vers `seismic.events.dead-letter`. Les vues et statistiques séparent les lignes `USGS` et `SIMULATED`.

## QGIS

Le projet QGIS se connecte au schéma `app` sur le port PostGIS configuré dans `.env`. Les points sources sont conservés en 4326; QGIS effectue la reprojection à l’affichage. Le générateur filtre les couches USGS sur `source_type='USGS'`, et ajoute des couches dédiées `SIMULATED` pour l’épicentre, le cercle et les établissements; cela rend le scénario Kafka visible sans mélanger ses objets au catalogue réel.
