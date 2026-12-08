# Analyse spatiale des risques sismiques

Application universitaire de démonstration pour étudier quels établissements OSM se trouvent dans des zones tampons théoriques calculées autour d’événements du catalogue USGS. Le sujet vient de l’idée du projet et de l’image fournie. Le cours de Bases de données spatiales sert de référence aux méthodes : modélisation, SCR/SRID, `\copy`/chargement en lots, construction des points par `ST_SetSRID(ST_MakePoint(...), 4326)`, transformation métrique, prédicats topologiques et index GiST.

Les zones et rayons sont un scénario pédagogique. Ils ne constituent ni une prévision sismique ni une estimation scientifique des dommages.

## Architecture

```mermaid
flowchart LR
  USGS[Catalogue USGS GeoJSON depuis 2000] --> ING[Importeur Python / COPY staging]
  OSM[OpenStreetMap Overpass] --> ING
  ING --> PG[(PostgreSQL 18 + PostGIS 3.7)]
  USGSRT[USGS FDSN GeoJSON récent] --> WATCH[Producer de surveillance]
  WATCH --> K[(Apache Kafka 4.4 / seismic.events)]
  PG --> QGIS[QGIS Desktop]
  PG --> PROD[Producer Python]
  SIM[Demo event SIMULATED] --> PROD
  PROD --> K
  K --> CONS[Consumer Python]
  CONS --> PG
  PG --> SPARK[Spark SQL batch via JDBC]
  SPARK --> PG
  SPARK --> CSV[Annual summary CSV]
```

PostgreSQL/PostGIS est le stockage et le moteur spatial. Le Producer peut republier un événement USGS réel ou un événement de démonstration fixe `SIMULATED` près de Marrakech; le Consumer valide le JSON, persiste `source_type`, rend l’écriture idempotente et recalcule la zone PostGIS. Les simulations aléatoires sont échantillonnées dans le contour national du Maroc. Les vues et les statistiques séparent les lignes `USGS` des lignes `SIMULATED`. QGIS garde les deux sources dans des couches distinctes. Compose utilise Kafka pour les essais locaux.

Le chemin historique interroge directement l’API officielle USGS FDSN au format GeoJSON, par périodes depuis `USGS_START_TIME` (par défaut 2000-01-01). Les périodes sont subdivisées si l’API atteint sa limite de résultats; les événements sont dédupliqués par identifiant et filtrés contre le contour du Maroc après la requête rectangulaire. L’importeur charge les données normalisées dans une table temporaire PostGIS avec `COPY` (le format CSV de `COPY` est interne au transfert vers PostgreSQL, la source reste GeoJSON). Overpass fournit les établissements OSM nationaux. En parallèle, `watch-usgs` interroge périodiquement la même API GeoJSON, applique le même filtre national et publie les nouveaux événements réels sur Kafka; le Consumer les insère dans PostGIS et recalcule leur zone et leurs expositions. Il s’agit d’une surveillance par polling, pas d’un flux push fourni par Kafka ou par l’USGS.

Le Docker Compose utilise une base isolée sur le port `55432` par défaut (le PostgreSQL local peut déjà utiliser `5432`) et Kafka sur `9092`. Dans l’environnement préparé pour cette démonstration, `POSTGRES_PORT` et `DB_PORT` sont réglés à `55434`. Le volume Docker `postgis_data` conserve les données. Aucun mot de passe n’est inclus dans le dépôt : `scripts/bootstrap.ps1` génère un `.env` local ignoré par Git.

## Notions du cours appliquées

- Les entités ont une géométrie typée `Point` ou `Polygon` et un SRID explicite. Les coordonnées brutes USGS/OSM sont en WGS84/EPSG:4326.
- `ST_MakePoint(longitude, latitude)` respecte l’ordre X/Y du cours; `ST_SetSRID(...,4326)` identifie le SCR des coordonnées d’entrée.
- Chaque buffer est calculé en mètres dans la zone UTM nord locale à l’épicentre (choisie selon sa longitude), puis reprojeté en 4326. La surface et les distances au plus proche utilisent le type `geography` pour une mesure sphéroïdale cohérente sur tout le Maroc.
- `ST_Within(point, zone)` applique la relation topologique demandée par le sujet. Un point exactement sur la frontière n’est pas compté comme situé à l’intérieur.
- Les colonnes géométriques ont des index GiST; les requêtes de proximité et d’inclusion peuvent utiliser le préfiltrage spatial de PostGIS.
- L’import s’effectue par lots dans des tables temporaires `COPY FROM STDIN` à partir des réponses CSV/JSON, puis les géométries sont construites côté PostGIS. Les identifiants source et les `ON CONFLICT` rendent les relances sûres.

## Prérequis

- Windows 10/11, Docker Desktop avec moteur Linux, Python 3.11 ou supérieur et PowerShell.
- QGIS Desktop est nécessaire pour ouvrir la carte; le script de génération nécessite PyQGIS fourni par QGIS.
- Accès Internet lors de l’import des données USGS et OSM.

Le projet a été exécuté avec Docker Desktop, PostgreSQL 18/PostGIS 3.7, Apache Kafka 4.4 native et QGIS Desktop 3.40.11. Les services de la démonstration sont isolés dans Compose.

## Mise en route

Depuis PowerShell, dans le dossier `seismic-risk-app` :

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\bootstrap.ps1
.\scripts\start.ps1
```

`bootstrap.ps1` crée l’environnement Python et un mot de passe local aléatoire si `.env` n’existe pas, puis installe les dépendances. `start.ps1` démarre Docker Desktop si nécessaire, attend PostGIS/Kafka et exécute le script SQL idempotent. Aucun volume ou fichier existant n’est supprimé.

Pour lancer le scénario complet avec les données réelles :

```powershell
.\scripts\demo.ps1
```

Cette commande importe les séismes USGS depuis la date configurée, importe écoles et hôpitaux OSM, publie le dernier événement réel dans Kafka, le fait consommer, puis affiche les statistiques calculées. Elle nécessite un accès Internet et peut être ralentie par les limites du service Overpass.

Pour rendre Kafka visible sur la carte après avoir chargé les données réelles, lancer :

```powershell
.\scripts\demo_kafka_simulated.ps1
```

Ce scénario publie et consomme `SIMULATED-MARRAKECH-KAFKA-DEMO` (M5,5, 25 km) puis régénère le projet QGIS et son aperçu. Les relances mettent à jour le même identifiant; elles n’empilent pas de séismes de démonstration. Le compte USGS reste séparé du test simulé dans les vues statistiques.

Pour tester les événements réels récents USGS à travers Kafka et actualiser QGIS :

```powershell
.\scripts\demo_kafka_usgs.ps1 -LookbackHours 168 -MaxEvents 10
```

Si aucun séisme n’a été signalé dans la zone et la période configurées, la commande l’indique sans créer de fausse donnée réelle.

Commandes séparées :

```powershell
.\.venv\Scripts\python.exe -m seismic_risk health
.\.venv\Scripts\python.exe -m seismic_risk import-earthquakes --start 2015-01-01 --min-magnitude 2
.\.venv\Scripts\python.exe -m seismic_risk import-facilities
.\.venv\Scripts\python.exe -m seismic_risk publish-latest
.\.venv\Scripts\python.exe -m seismic_risk demo-usgs --lookback-hours 168 --max-events 10
.\.venv\Scripts\python.exe -m seismic_risk watch-usgs --poll-seconds 60 --lookback-minutes 10
.\.venv\Scripts\python.exe -m seismic_risk consume
.\.venv\Scripts\python.exe -m seismic_risk demo-random --count 5 --seed 42
.\.venv\Scripts\python.exe -m seismic_risk stats
```

Lancer `consume` sans option garde le processus à l’écoute. `consume --max-messages 1` s’arrête après un message. Les événements invalides sont écrits dans le topic Kafka `seismic.events.dead-letter`; les échecs de base ne sont pas acquittés, de sorte qu’un redémarrage puisse les retraiter.

Pour surveiller les événements réels continuellement, ouvrir deux terminaux : dans le premier, lancer `watch-usgs`; dans le second :

```powershell
.\.venv\Scripts\python.exe -m seismic_risk consume
```

Chaque interrogation reprend une fenêtre qui se chevauche pour éviter de manquer un événement; les identifiants sont dédupliqués durant l’exécution et les upserts PostGIS rendent une relance sûre. `demo-usgs` publie puis consomme les événements USGS réels les plus récents trouvés dans la période demandée. Aucun événement n’est simulé par ces deux commandes.

Pour obtenir plusieurs cercles immédiatement et de façon reproductible :

```powershell
.\scripts\demo_kafka_random.ps1 -Count 5 -Seed 42
```

Les séismes `SIMULATED` sont aléatoires mais reproductibles avec la même graine, et sont échantillonnés à l’intérieur du contour national Natural Earth. Une zone sans établissement dans son rayon affiche zéro exposition; ces résultats ne sont pas remplacés par des données artificielles.

## Données et zone d’étude

Le périmètre est le Maroc entier. L’USGS est interrogé depuis une enveloppe nationale (-17,2 à -0,9°; 20,7 à 36,2°), puis chaque événement est filtré dans le contour du Maroc Natural Earth pour exclure les points hors territoire. La collecte va du 01/01/2000 à la date d’exécution et utilise M1,0 par défaut. OSM est interrogé via l’aire nationale OpenStreetMap (ISO3166-1=MA), puis les établissements sont également contrôlés contre le contour pays. Les objets OSM de type way/relation sont ramenés au centre fourni par Overpass. Lors du chargement national vérifié le 8 décembre 2026, la base contenait 1 214 séismes USGS, 5 636 écoles et 503 hôpitaux. Les vues comptaient 11 611 relations séisme-école et 649 relations séisme-hôpital pour USGS; ces sommes sont des relations par séisme, pas des établissements uniques. Les clés source USGS et OSM assurent les upserts et l’idempotence.

Sources : [USGS FDSN Event Web Service](https://earthquake.usgs.gov/fdsnws/event/1/) et [OpenStreetMap Overpass API](https://wiki.openstreetmap.org/wiki/Overpass_API/Overpass_QL). Respecter les politiques d’utilisation de ces services; pour un travail volumineux, télécharger les extraits plutôt que de solliciter excessivement Overpass.

## Modèle et analyse

| Table/vue | Géométrie | Usage |
|---|---|---|
| `app.seismes` | `Point, 4326` | Événements USGS et attributs temporels/magnitude/profondeur |
| `app.ecoles` | `Point, 4326` | Écoles, collèges et universités OSM |
| `app.hopitaux` | `Point, 4326` | Hôpitaux OSM |
| `app.regles_risque` | sans géométrie | Paramètres explicites de niveau et de rayon |
| `app.zones_risque` | `Polygon, 4326` | Buffer simulé par séisme |
| `app.ecoles_exposees`, `app.hopitaux_exposes` | `Point, 4326` | Établissements inclus dans une zone, avec identifiant du séisme |
| `app.ecoles_uniques_exposees`, `app.hopitaux_uniques_exposes` | `Point, 4326` | Un enregistrement par établissement et par source; niveau maximal et nombre de séismes |
| `app.anneaux_risque` | `Polygon, 4326` | Couronnes 0–10, 10–25 et 25–50 km autour de chaque séisme |
| `app.ecoles_plus_proches_seismes`, `app.hopitaux_plus_proches_seismes` | `Point, 4326` | Établissement le plus proche de chaque épicentre; distance exacte en mètres/km |
| `app.statistiques_zones` | sans géométrie | Surface métrique et décomptes par séisme/niveau |
| `app.statistiques_niveaux` | sans géométrie | Nombre de zones et expositions cumulées par niveau |

Rayons par magnitude : inférieur à 4 → 5 km; 4 à moins de 5 → 10 km; 5 à moins de 6 → 25 km; 6 et plus → 50 km. Ils sont centralisés dans `app.regles_risque` et modifiables. Chaque buffer est construit en UTM nord local selon l’épicentre, puis stocké en 4326. La surface nationale est `ST_Area(zone.geom::geography) / 1 000 000` en km². Les cumuls par niveau comptent les relations zone/établissement; un même établissement peut donc être compté dans plusieurs séismes.

Les vues `*_uniques_exposees` dédupliquent les expositions par identifiant OSM au sein d’une source (USGS ou SIMULATED) et conservent, pour chaque établissement, le niveau correspondant au rayon le plus grand. Les vues de proximité classent les candidats avec l’opérateur KNN `<->` sur `geography`, puis calculent la distance avec `ST_Distance` sur le sphéroïde. Il s’agit d’une distance à vol d’oiseau, pas d’un itinéraire routier. Les index GiST sur les expressions `geom::geography` prennent en charge ces recherches nationales.

`app.anneaux_risque` produit trois bandes non chevauchantes autour de chaque épicentre (0–10, 10–25 et 25–50 km). Les bandes représentent des distances, pas des catégories de risque. Dans QGIS, la couche de l’événement USGS `us7000kufc` est ajoutée désactivée par défaut afin de garder lisible la carte nationale.

## QGIS

Le script `scripts/build_qgis_project.py` définit les couches PostGIS et un cadrage national marocain. Il conserve les tables complètes des écoles et hôpitaux dans le panneau QGIS mais les masque par défaut; la mise en page utilise uniquement les vues `ecoles_exposees` et `hopitaux_exposes`, associées à chaque séisme. Le projet `qgis/Carte_risque_sismique_maroc_exposees.qgz` est généré lorsque PostGIS est démarré et les vues existent. Il faut le régénérer après les imports nationaux pour afficher les données nationales. Les paramètres de connexion sont stockés dans le projet QGIS local; éviter de distribuer ce fichier avec le `.env` ou les identifiants.

Après le démarrage des services et les deux imports, régénérer le projet et l’aperçu avec l’interpréteur PyQGIS (adapter le chemin si QGIS est installé ailleurs) :

```powershell
& "C:\Program Files\QGIS 3.40.11\bin\python-qgis-ltr.bat" .\scripts\build_qgis_project.py
```

Dans QGIS, ouvrir ensuite `qgis\Carte_risque_sismique_maroc_exposees.qgz`. Le script produit aussi `qgis\Apercu_carte_risque_maroc.png`. Les vues d’exposition lient chaque école/hôpital à l’identifiant du séisme; les couches de référence complètes restent décochées.

Les frontières et les villes de contexte sont préparées localement à partir des GeoJSON Natural Earth 5.1.1. Cette couche est cartographique : elle ne participe pas aux opérations spatiales ni aux comptes d’exposition. Les villes Natural Earth constituent une sélection, pas un répertoire exhaustif. Les frontières utilisent la représentation par défaut de Natural Earth; elles servent au repérage et ne constituent pas une délimitation juridique.

## Extension Spark

Apache Spark ajoute un traitement batch facultatif des événements USGS déjà présents dans PostGIS. Spark SQL calcule une synthèse par année et l’écrit dans `app.spark_statistiques_annuelles`, ainsi qu’en CSV dans `data/spark/annual_summary`. Il complète PostGIS sans dupliquer les calculs spatiaux : buffers, `ST_Within` et surfaces restent dans PostGIS. Kafka reste le transport événementiel. Le mode local Spark est un ajout académique et un chemin d’évolution pour des volumes supérieurs; le petit jeu de démonstration ne devient pas plus rapide grâce à Spark. L’image et son exécution ne démarrent qu’à la demande.

```powershell
.\scripts\spark_summary.ps1
```

Le job historique reste inchangé. Un second job, facultatif, calcule les statistiques d’exposition après une règle conservatrice de détection des doublons OSM : même nom normalisé et même catégorie, un objet `node` face à un `way`/`relation`, à moins de 50 m. Les lignes sources OSM ne sont jamais supprimées. Les candidats sont audités et les agrégats dédupliqués sont enregistrés séparément. Les statistiques Spark utilisent uniquement les séismes USGS et incluent aussi les événements sans établissement exposé dans le calcul des moyennes.

```powershell
.\scripts\spark_exposure.ps1
```

Cette extension crée `app.spark_exposition_par_classe`, `app.spark_exposition_par_annee`, `app.spark_top10_seismes_exposition`, `app.spark_etablissements_exposes_dedoublonnes` et `app.spark_osm_doublons_candidats`, ainsi que des exports CSV et Parquet dans `data/spark/exposure_analytics`. Les rapprochements OSM sont des candidats heuristiques, pas une vérité terrain : ils sont uniquement appliqués au calcul Spark et restent auditables. Détails : [docs/spark.md](docs/spark.md).

## Vérification et limites

Les tests unitaires couvrent la validation USGS, les coordonnées, l’horodatage, le schéma Kafka, le filtrage du contour national, et la subdivision des réponses GeoJSON complètes. Les tests de bout en bout exigent Docker démarré et l’accès réseau aux services externes; leur résultat et les comptes réels doivent être consignés dans `PROJECT_STATUS.md` après exécution, jamais déduits à l’avance.

Le catalogue USGS ne recense pas nécessairement tous les petits séismes; OSM peut être incomplet ou présenter des catégories/coordonnées inexactes. Le rectangle d’étude peut être ajusté dans `.env`. Les buffers ne prennent pas en compte la profondeur, le sol, le bâti, la vulnérabilité, les effets de site ni les normes de sécurité civile.
