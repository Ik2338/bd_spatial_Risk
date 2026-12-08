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
- Scénario multi-événements SIMULATED reproductible dans l’ancienne emprise Al Haouz–Marrakech (réglage historique; voir l’élargissement national ci-dessous).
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
- Ancien calcul : buffer en EPSG:32629 pour Al Haouz–Marrakech. Le calcul révisé utilise la zone UTM locale de chaque événement; voir l’élargissement national ci-dessous.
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

## Extensions ajoutées le 7 décembre 2026
- `db/001_schema.sql` ajoute des vues d’établissements uniques par source avec le niveau maximal, des vues de plus proche école/hôpital par séisme (`<->` et `ST_Distance`), et trois bandes métriques non chevauchantes par épicentre (`app.anneaux_risque`). La version nationale emploie `geography` pour les proximités.
- Le générateur QGIS ajoute ces couches dans le panneau, désactivées par défaut pour conserver la lisibilité de la carte générale; les anneaux sont filtrés au séisme USGS `us7000kufc` pour une démonstration.
- `scripts/spark_exposure_analytics.py` et `scripts/spark_exposure.ps1` ajoutent un second traitement Spark indépendant du résumé annuel existant. Il calcule la moyenne par classe de magnitude, les agrégats annuels, le top 10, les expositions dédoublonnées et l’audit de candidats node–way/relation. Les statistiques restent limitées aux événements USGS et incluent les séismes sans exposition dans les moyennes.
- Le rapprochement OSM Spark est une heuristique conservatrice de même nom normalisé/catégorie à moins de 50 m; elle ne modifie pas les tables sources et reste auditable.
- Contrôles effectués : compilation Python (`py_compile`) réussie et `docker compose config --quiet` réussi. L’application au PostGIS et l’exécution Spark n’ont pas pu être vérifiées dans cette session : le démon Docker/named pipe est indisponible et Docker Desktop n’est pas localisable par son registre dans l’environnement. Le `.qgz` existant n’a donc pas encore été régénéré avec les nouvelles couches.

## Élargissement national du périmètre
- À la demande de l’étudiante, le périmètre de collecte et de démonstration a été modifié de Al Haouz–Marrakech vers tout le Maroc.
- Les nouveaux réglages utilisent une enveloppe nationale pour demander les événements USGS, puis filtrent les coordonnées au moyen du contour pays Natural Earth. Overpass interroge l’aire nationale OpenStreetMap `ISO3166-1=MA`; les établissements sont eux aussi filtrés par le contour pays.
- Les simulations aléatoires sont désormais échantillonnées dans le polygone Maroc, et la mise en page QGIS prévue utilise un cadrage national.
- Les résultats locaux Al Haouz–Marrakech mentionnés dans les sections antérieures sont historiques. Le chargement national a été effectué le 8 décembre 2026 et ses nombres réels sont listés dans la vérification ci-dessous.
- Les buffers nationaux choisissent une zone UTM nord selon la longitude de chaque séisme. Les surfaces et distances nationales sont calculées sur `geography`, avec index GiST et KNN pour les proximités. Ceci évite d’appliquer une seule zone UTM à tout le territoire.

## Reprise et vérifications du 8 décembre 2026
- Le téléchargement historique utilise l’API USGS FDSN officielle au format GeoJSON depuis la date de `.env` (01/01/2000 par défaut) avec M1,0. Les requêtes sont segmentées par année et subdivisées récursivement si une réponse atteint la limite configurée; les événements sont dédupliqués par ID puis filtrés dans le polygone Natural Earth du Maroc après la requête par enveloppe nationale.
- Le polling Kafka récent passe par le même récupérateur subdivisible et le même filtre exact du pays. Le contrat Kafka refuse les coordonnées hors du périmètre d’étude. L’import batch continue d’utiliser `COPY` vers une table temporaire PostgreSQL; ceci est le protocole de chargement interne et ne change pas la source USGS GeoJSON.
- Le Docker Desktop graphique indiquait « Engine running » et la pile `seismic-risk-app` active. La connexion applicative a confirmé PostgreSQL 18.7, PostGIS 3.7.0 et Kafka. Le CLI Docker, lui, a toujours reçu un refus de permissions sur le named pipe dans l’environnement Codex; ceci n’a pas empêché l’application ni les importeurs d’accéder aux services.
- Imports réels effectués : la requête USGS GeoJSON a couvert la période demandée depuis le 1er janvier 2000 et retourné/chargé 1 214 événements uniques; le premier événement correspondant date du 13 janvier 2000 et le dernier du 18 novembre 2026. Le contrôle Python du polygone a trouvé 0 séisme hors périmètre. Overpass (endpoint de secours après un 502 sur le premier) a fourni 6 139 établissements : 5 636 écoles et 503 hôpitaux; les clés OSM sont toutes uniques et le contrôle pays a trouvé 0 établissement hors périmètre.
- PostGIS contient 1 214 événements USGS et 7 événements `SIMULATED`, avec 1 221 zones calculées et aucune zone manquante. Les vues `ST_Within` comptent 11 611 relations USGS école-séisme et 649 relations USGS hôpital-séisme; leurs clés (séisme, établissement) sont uniques. Les nombres SIMULATED sont séparés : 173 relations école et 23 hôpital.
- Kafka a republié le vrai événement USGS `us7000tyxl` (M4,1); le Consumer l’a reconnu comme doublon déjà importé, a conservé un seul enregistrement et a recalculé sa zone de 10 km. Le contrôle a révélé et corrigé un bug de `publish-latest` qui pouvait sélectionner une ligne SIMULATED; la requête filtre maintenant `source_type='USGS'` et un test unitaire vérifie ce filtre. Une simulation nationale `SIMULATED-MOROCCO-20261208-01` (M4,7; 10 km) a aussi traversé Kafka. Elle compte 0 école et 0 hôpital exposés; ce résultat observé est conservé tel quel.
- Le projet `qgis/Carte_risque_sismique_maroc_exposees.qgz` a été généré avec PyQGIS alors que PostGIS était actif; l’aperçu national `qgis/Apercu_carte_risque_maroc.png` a été rendu avec les couches nationales. Les établissements OSM complets restent masqués et les vues d’exposition par séisme sont visibles. La validation et le rendu PyQGIS ont réussi; le lancement séparé de l’interface QGIS graphique n’a pas exposé de fenêtre cible pendant cette vérification.
- Vérifications réellement passées : `pytest -q -p no:cacheprovider` (26 tests), `compileall` Python, compilation du générateur PyQGIS, `docker compose config --quiet`, aide CLI `import-earthquakes --help`, rendu QGIS et `git diff --check`. Les avertissements de dépréciation PyQGIS et le message GDAL sur le pilote PNG n’ont pas empêché l’écriture du projet ni du rendu.
- Aucun total ni résultat d’exposition n’a été inventé. Les zones sont des rayons pédagogiques (5, 10, 25 et 50 km), pas une prévision sismique ni une estimation de dommages.
