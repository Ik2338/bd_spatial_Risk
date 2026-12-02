# Analyse spatiale des risques sismiques

Application universitaire de démonstration pour étudier quels établissements OSM se trouvent dans des zones tampons théoriques calculées autour d’événements du catalogue USGS. Le sujet vient de l’idée du projet et de l’image fournie. Le cours de Bases de données spatiales sert de référence aux méthodes : modélisation, SCR/SRID, `\copy`/chargement en lots, construction des points par `ST_SetSRID(ST_MakePoint(...), 4326)`, transformation métrique, prédicats topologiques et index GiST.

Les zones et rayons sont un scénario pédagogique. Ils ne constituent ni une prévision sismique ni une estimation scientifique des dommages.

## Architecture

```mermaid
flowchart LR
  USGS[Catalogue USGS CSV] --> ING[Importeur Python / COPY]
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

PostgreSQL/PostGIS est le stockage et le moteur spatial. Le Producer peut republier un événement USGS réel ou un événement de démonstration fixe `SIMULATED` près de Marrakech; le Consumer valide le JSON, persiste `source_type`, rend l’écriture idempotente et recalcule la zone PostGIS. Les vues et les statistiques séparent les lignes `USGS` des lignes `SIMULATED`. QGIS garde ses événements USGS dans des couches distinctes et montre le scénario Kafka avec un cercle pointillé magenta et des établissements exposés dédiés en rouge. Compose utilise l’image officielle native Kafka 4.4 pour l’environnement local de test; Apache la destine au développement et aux essais, pas à un déploiement de production.

Le chemin batch historique reste direct : CSV USGS et réponse Overpass sont chargés par l’importeur Python vers PostGIS. En complément, `watch-usgs` interroge périodiquement l’API GeoJSON USGS dans le rectangle d’étude configuré, publie chaque événement réel sur Kafka et le `consume` continu l’insère dans PostGIS. Il s’agit d’une surveillance par polling, pas d’un flux push fourni par Kafka ou par l’USGS. Le producteur et le consommateur peuvent être lancés dans deux terminaux.

Le Docker Compose utilise une base isolée sur le port `55432` par défaut (le PostgreSQL local peut déjà utiliser `5432`) et Kafka sur `9092`. Dans l’environnement préparé pour cette démonstration, `POSTGRES_PORT` et `DB_PORT` sont réglés à `55434`. Le volume Docker `postgis_data` conserve les données. Aucun mot de passe n’est inclus dans le dépôt : `scripts/bootstrap.ps1` génère un `.env` local ignoré par Git.

## Notions du cours appliquées

- Les entités ont une géométrie typée `Point` ou `Polygon` et un SRID explicite. Les coordonnées brutes USGS/OSM sont en WGS84/EPSG:4326.
- `ST_MakePoint(longitude, latitude)` respecte l’ordre X/Y du cours; `ST_SetSRID(...,4326)` identifie le SCR des coordonnées d’entrée.
- Le buffer et l’aire sont calculés en mètres sur l’EPSG:32629, projection UTM adaptée à l’emprise Al Haouz–Marrakech. Le polygone est ensuite reprojeté en 4326 pour stockage et affichage QGIS.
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

Les séismes `SIMULATED` sont aléatoires mais reproductibles avec la même graine, et restent dans l’emprise Al Haouz–Marrakech où les établissements OSM du projet ont été chargés. Une simulation à l’échelle de tout le Maroc exigerait un import OSM national avant de présenter des comptes d’établissements comme complets.

## Données et zone d’étude

La zone initiale est le rectangle Al Haouz–Marrakech (longitude -8.8 à -7.0, latitude 30.3 à 32.0), retenu car le sujet ne nomme pas de ville et que cette région permet d’étudier le séisme marocain majeur de 2023 et ses établissements voisins. L’import USGS est filtré par cette emprise et par `USGS_START_TIME` / magnitude minimale; OSM est interrogé sur la même emprise. Les objets OSM de type way/relation sont ramenés à leur centre fourni par Overpass afin de respecter le modèle ponctuel du sujet. Les données importées restent identifiées par les clés source USGS/OSM.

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
| `app.statistiques_zones` | sans géométrie | Surface métrique et décomptes par séisme/niveau |
| `app.statistiques_niveaux` | sans géométrie | Nombre de zones et expositions cumulées par niveau |

Rayons par magnitude : inférieur à 4 → 5 km; 4 à moins de 5 → 10 km; 5 à moins de 6 → 25 km; 6 et plus → 50 km. Ils sont centralisés dans `app.regles_risque` et modifiables. La surface est `ST_Area(ST_Transform(zone.geom, 32629)) / 1 000 000` en km². Les cumuls par niveau comptent les relations zone/établissement; un même établissement peut donc être compté dans plusieurs séismes.

## QGIS

Le script `scripts/build_qgis_project.py` crée `qgis/Carte_risque_sismique.qgz` avec six couches analytiques PostGIS, quatre couches réservées aux événements `SIMULATED` et trois couches de contexte. La mise en page juxtapose le détail Al Haouz-Marrakech avec une carte du Maroc nommant 26 villes et montrant les pays voisins. Les expositions `SIMULATED` sont rouges, chaque épicentre est une étoile et chaque zone un cercle pointillé magenta; les couches USGS restent séparées. Pour voir la carte, ouvrir le `.qgz` dans QGIS via **Projet > Ouvrir**. Un aperçu PNG est disponible dans `qgis/Apercu_carte_risque.png`. Les paramètres de connexion sont stockés dans le projet QGIS local; éviter de distribuer ce fichier avec le `.env` ou les identifiants.

Les frontières et les villes de contexte sont préparées localement à partir des GeoJSON Natural Earth 5.1.1. Cette couche est cartographique : elle ne participe pas aux opérations spatiales ni aux comptes d’exposition. Les villes Natural Earth constituent une sélection, pas un répertoire exhaustif. Les frontières utilisent la représentation par défaut de Natural Earth; elles servent au repérage et ne constituent pas une délimitation juridique.

## Extension Spark

Apache Spark ajoute un traitement batch facultatif des événements USGS déjà présents dans PostGIS. Spark SQL calcule une synthèse par année et l’écrit dans `app.spark_statistiques_annuelles`, ainsi qu’en CSV dans `data/spark/annual_summary`. Il complète PostGIS sans dupliquer les calculs spatiaux : buffers, `ST_Within` et surfaces restent dans PostGIS. Kafka reste le transport événementiel. Le mode local Spark est un ajout académique et un chemin d’évolution pour des volumes supérieurs; le petit jeu de démonstration ne devient pas plus rapide grâce à Spark. L’image et son exécution ne démarrent qu’à la demande.

```powershell
.\scripts\spark_summary.ps1
```

Détails, indicateurs et limites : [docs/spark.md](docs/spark.md).

## Vérification et limites

Les tests unitaires couvrent la validation USGS, les coordonnées, l’horodatage, le schéma Kafka et les bornes de la zone. Les tests de bout en bout exigent Docker démarré et l’accès réseau aux services externes; leur résultat et les comptes réels doivent être consignés dans `PROJECT_STATUS.md` après exécution, jamais déduits à l’avance.

Le catalogue USGS ne recense pas nécessairement tous les petits séismes; OSM peut être incomplet ou présenter des catégories/coordonnées inexactes. Le rectangle d’étude peut être ajusté dans `.env`. Les buffers ne prennent pas en compte la profondeur, le sol, le bâti, la vulnérabilité, les effets de site ni les normes de sécurité civile.
