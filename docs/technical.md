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
    geometry_Polygon_4326 geom
  }
```

Les vues d’exposition réalisent la relation spatiale entre chaque point d’établissement et les zones. Elles associent le point au séisme exposant; un établissement peut donc apparaître pour plusieurs événements, mais une seule fois pour un couple établissement/séisme.

## Ingestion CSV / points

Le client Python charge les lignes dans une table temporaire avec `COPY FROM STDIN CSV HEADER`, équivalent contrôlé d’une importation batch `\copy`. Les coordonnées sont converties par `ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)`. Le `ON CONFLICT` sur l’identifiant source actualise la ligne au lieu de créer un doublon.

## Requêtes spatiales importantes

```sql
-- Construire un buffer en mètres puis stocker/reprojeter en WGS84
ST_Transform(ST_Buffer(ST_Transform(seisme.geom, 32629), rayon_m), 4326)

-- Établissements strictement à l'intérieur (frontière exclue)
ST_Within(etablissement.geom, zone.geom)

-- Aire métrique exprimée en km²
ST_Area(ST_Transform(zone.geom, 32629)) / 1000000.0
```

`ST_Within` exprime une inclusion topologique, pas une distance. Les buffers et surfaces sont les calculs métriques; ils ne s’exécutent pas sur des degrés. `ST_IsValid` et des contraintes de coordonnées protègent les géométries ponctuelles et les zones.

## Indexation

Les index GiST sur les géométries permettent au planificateur de filtrer les candidats par rectangles englobants avant le calcul exact du prédicat. `seismes_time_idx` accélère les consultations par date. Pour le rapport, comparer un `EXPLAIN (ANALYZE, BUFFERS)` sur les jointures réelles après l’import.

## Kafka

Le Producer `publish-latest` sélectionne le dernier événement USGS stocké, le valide, et l’envoie avec la clé `event_id` vers `seismic.events`. Le JSON versionné contient type d’événement, identifiant source, date, magnitude, profondeur, longitude, latitude, lieu et URL. Le Consumer a l’auto-commit désactivé; il valide le message, écrit l’événement avec upsert PostGIS, recalcule la zone dans la même transaction, puis acquitte l’offset. Un message invalide part vers `seismic.events.dead-letter`. Le traitement est idempotent via la clé USGS.

## QGIS

Le projet QGIS se connecte au schéma `app` sur le port PostGIS configuré dans `.env`. Les points sources sont conservés en 4326; QGIS effectue la reprojection à l’affichage. Le générateur classe les polygones par niveau, différencie établissements, et affiche les couches d’exposition en rouge.
