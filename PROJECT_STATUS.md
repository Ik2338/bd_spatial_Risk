# Suivi du projet

## Objectif
Construire une application universitaire d’analyse spatiale des risques sismiques avec PostGIS, Kafka et QGIS; Spark a été ajouté ensuite comme extension académique optionnelle.

## Références et portée
- L’image jointe définit le sujet et les opérations attendues : USGS, OSM, points, buffers par magnitude, inclusion `ST_Within`, surface, statistiques.
- Le PDF `Cours spatial DBpart 3.pdf` est la référence pédagogique générale. Notions vérifiées : types géométriques, SRID, WGS84 vs SCR projeté, import CSV en lots, `ST_MakePoint`, `ST_SetSRID`, `ST_Transform`, prédicats topologiques, mesures, index GiST et QGIS.
- Le cours n’est pas le sujet de l’application. Aucun plan antérieur ni fichier de projet n’existait dans l’espace de travail.

## Architecture retenue
- Python CLI : importeurs batch, Producer Kafka, Consumer Kafka, commande de statistiques et vérification santé.
- Surveillance par polling du flux GeoJSON USGS comme Producer Kafka; le chemin batch reste disponible en parallèle.
- Scénario multi-événements SIMULATED reproductible dans l’emprise Al Haouz–Marrakech, qui correspond à la couverture OSM chargée.
- Un scénario Kafka `SIMULATED` fixe près de Marrakech rend le Producer/Consumer visibles dans PostGIS/QGIS; champ `source_type` et couches statistiques séparent les événements synthétiques du catalogue USGS.
- PostgreSQL/PostGIS isolé dans Docker Compose : image PostGIS 18/3.7, port hôte configuré 55434, volume dédié.
- Apache Kafka 4.4.0 (image native officielle pour développement/tests) en mode KRaft, port hôte 9092.
- Apache Spark 4.3.0 (conteneur officiel, mode local, profil Compose `analytics`) pour une synthèse batch annuelle des événements USGS lus par JDBC depuis PostGIS.
- QGIS Desktop : projet `.qgz` construit avec PyQGIS, six couches analytiques PostGIS, quatre couches dédiées à SIMULATED et trois couches GeoJSON de contexte (pays voisins, 26 villes marocaines, emprise); mise en page nationale avec détail régional.
- Zone d’étude initiale configurable Al Haouz–Marrakech; sélectionnée après vérification de la disponibilité d’un séisme USGS majeur de 2023 et d’établissements OSM, modifiable dans `.env`.

## État de la machine
- PostgreSQL 18 local est actif sur 5432; identifiants non disponibles, aucune base locale modifiée.
- Extension PostGIS présente dans l’installation locale; connexion testée sans mot de passe et refusée par l’authentification.
- QGIS Desktop 3.40.11 et Docker Desktop CLI présents.
- Docker Desktop a démarré. Les images PostGIS 18/3.7 et Apache Kafka native 4.4.0 ont été téléchargées séparément après des délais d’attente sur le premier pull concurrent; l’image JVM Kafka 4.4.0 reste non téléchargée mais n’est pas requise par la configuration de développement.
- Le serveur PostgreSQL local sur 5432 n’a pas été modifié. Des clusters jetables ont aussi servi aux premiers essais isolés; les données finales se trouvent dans le volume Compose `postgis_data`.

## Fichiers réalisés
- `docker-compose.yml`, `db/001_schema.sql`, `seismic_risk/`, `scripts/`, `tests/`, `README.md`, `docs/technical.md`.
- Les zones utilisent quatre règles pédagogiques centralisées en base. Buffer métrique en EPSG:32629, géométrie de présentation en EPSG:4326.
- Identifiants source uniques, staging `COPY`, vues d’exposition et vue statistique.
- Kafka : événement JSON versionné, upsert idempotent, recalcul PostGIS, DLQ pour entrées invalides. Producteur/consumer initialement bloqués par la résolution IPv6 de `localhost`; configurés ensuite sur l’adresse IPv4 explicite.
- GeoJSON USGS récent : parsing de l’identifiant, date, magnitude, profondeur, lieu, URL et coordonnées; commandes `demo-usgs` et `watch-usgs` publiées dans le topic avant la persistance par Consumer.
- Démo visible : `scripts/demo_kafka_simulated.ps1` publie `SIMULATED-MARRAKECH-KAFKA-DEMO` (M5,5), consomme le message ciblé, vérifie la zone puis régénère QGIS; le même ID rend les relances idempotentes.
- Spark : job `scripts/spark_annual_summary.py` via le lanceur `scripts/spark_summary.ps1`; agrégation Spark SQL en DataFrame et écriture dédiée dans `app.spark_statistiques_annuelles` et `data/spark/annual_summary`.

## Vérification
- PDF du cours extrait (102 pages); pages d’import batch, SRID, relations spatiales, mesure, index et QGIS consultées.
- Le schéma PostGIS s’applique sans erreur dans Compose. Tests unitaires : 17 passés après les extensions USGS GeoJSON et simulation reproductible.
- Premier essai de données réelles Casablanca : 1 séisme (magnitude 3,8) et 1 089 établissements OSM (975 écoles, 114 hôpitaux); aucun établissement dans le buffer pédagogique de 5 km. Ces données restent dans le cluster distinct.
- Base Compose vérifiée : PostgreSQL 18.7 / PostGIS 3.7; 16 séismes USGS et 280 établissements OSM (247 écoles, 33 hôpitaux) réellement importés pour Al Haouz–Marrakech.
- Le séisme USGS `us7000kufc` (Al Haouz, magnitude 6,8) produit une zone de 50 km et 7 803,61 km²; `ST_Within` compte 22 écoles et 4 hôpitaux exposés dans cette zone. Le cumul tous événements confondus est 23 expositions d’écoles et 4 d’hôpitaux, car un point peut être compté pour plusieurs séismes.
- Flux Kafka réel vérifié : publication de `us7000qtep`, consommation, upsert idempotent dans PostGIS et recalcul de zone. Un JSON volontairement invalide a aussi été acheminé au topic DLQ puis relu avec son erreur et son contenu brut.
- Surveillance USGS testée avec l’API officielle : période courante vide (aucun événement dans l’emprise pendant la fenêtre interrogée); événement historique USGS `us7000qtep` récupéré en GeoJSON, publié dans Kafka, consommé et recalculé idempotemment dans PostGIS.
- Job Spark 4.3.0 réellement exécuté : lecture JDBC des 16 lignes de `app.seismes`, agrégation en 8 années (2000–2025), 0 enregistrement invalide, 0 profondeur absente; vérification PostgreSQL `8|2000|2025|16|0` et export CSV créé.
- Démo Kafka SIMULATED réellement exécutée : Producer puis Consumer sur `seismic.events`, `source_type=SIMULATED`, zone de 25 000 m à Marrakech; résultat PostGIS 1 950,90 km², 149 écoles et 22 hôpitaux. Tous les 149/22 ne figuraient pas dans une zone USGS existante.
- Démo multi-séismes réellement exécutée avec `demo-random --count 5 --seed 42` : cinq événements `SIMULATED` idempotents dans l’emprise OSM, 19 relations d’exposition école et 1 relation hôpital cumulées. Les comptes individuels varient selon la graine choisie.
- Limite documentée : sur seulement 16 événements, Spark n’accélère pas l’application; le job illustre l’analytics tabulaire extensible, tandis que PostGIS reste responsable des buffers, surfaces et prédicats spatiaux.
- Projet QGIS régénéré avec PyQGIS pour la démo : 13/13 couches valides (six analytiques PostGIS, quatre couches d’affichage SIMULATED, trois contextuelles); la carte montre le cercle pointillé magenta, l’étoile étiquetée et les expositions simulées en rouge. Les vues filtrent USGS et SIMULATED séparément.
- Fond de contexte préparé depuis Natural Earth 5.1.1 : 7 polygones de pays/pays voisins et 26 villes marocaines. Ils servent au repérage, pas à l’analyse des expositions. La représentation des frontières suit la politique cartographique par défaut de Natural Earth; elle n’est pas présentée comme une délimitation juridique.
- Aucun chiffre d’exposition ni résultat de données n’a été fabriqué.

## État final
- Application exécutable livrée avec scripts Windows de démarrage et démonstration, documentation, données réelles présentes dans le volume PostGIS et projet QGIS prêt à ouvrir.
- Les rayons sont des règles de démonstration paramétrées (5, 10, 25, 50 km); ils ne sont pas un modèle scientifique de danger ou de dommages.
- Compose utilise l’image officielle Apache Kafka native 4.4.0, destinée au développement et aux tests locaux.
- Le service Spark est facultatif et ne se lance pas avec le démarrage habituel. Le premier lancement télécharge l’image Apache Spark et son pilote JDBC; les statistiques calculées sont reproductibles avec `scripts/spark_summary.ps1`.
