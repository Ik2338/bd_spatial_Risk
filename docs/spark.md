# Extension Apache Spark

## Rôle dans l’architecture

Spark traite en batch les événements sismiques déjà chargés dans `app.seismes`. Il calcule des indicateurs annuels avec Spark SQL : volume, enregistrements valides/invalides, profondeurs absentes, magnitude moyenne et magnitude maximale. Les résultats sont écrits dans la table dédiée `app.spark_statistiques_annuelles` et exportés en CSV sous `data/spark/annual_summary`.

Le périmètre est volontairement distinct des autres technologies :

- **Spark** : préparation et agrégation tabulaire à plus grande échelle, par DataFrames distribués.
- **PostGIS** : géométries, buffers métriques, surfaces et prédicat spatial `ST_Within`; il reste la référence de l’analyse géographique.
- **Kafka** : transport d’événements; la démonstration Kafka existante reste indépendante et facultative.

Le jeu local contient peu d’événements; Spark n’accélère donc pas ce petit exemple. Son intérêt est pédagogique et architectural : exposer une chaîne d’analytics distribués applicable à un catalogue plus volumineux. Cette extension utilise Spark en mode local dans Docker, pas un cluster distribué multi-nœuds.

## Lancer

Avoir importé les événements USGS au moins une fois, puis exécuter depuis PowerShell :

```powershell
.\scripts\spark_summary.ps1
```

Le premier lancement télécharge l’image Apache Spark et le pilote JDBC PostgreSQL si nécessaire. Le job lit PostGIS par JDBC, affiche les résultats et remplace uniquement sa propre table de synthèse. La sortie CSV contient un fichier `part-*` dans le dossier indiqué; elle n’est pas l’entrée de l’analyse PostGIS.

Configuration de l’image Spark et accès à la base : `docker-compose.yml`. Code PySpark : `scripts/spark_annual_summary.py`.

## Nouveau job d’exposition et dédoublonnage prudent OSM

Le job complémentaire `scripts/spark_exposure_analytics.py`, lancé par `scripts/spark_exposure.ps1`, ne modifie pas le job annuel ci-dessus. Il lit deux sources PostGIS par JDBC : les événements (`app.seismes`) et les établissements déjà reconnus comme exposés par PostGIS (`app.etablissements_exposes`). Les simulations sont exclues; les agrégats ci-dessous sont calculés pour les séismes `USGS` uniquement. Les événements sans établissement exposé restent dans la population utilisée pour calculer les moyennes.

Avant agrégation, Spark applique une règle conservatrice aux seules lignes d’exposition : même nom normalisé, même catégorie (école ou hôpital), un objet OSM `node` et un objet `way`/`relation`, coordonnées distantes d’au plus 50 m. Le nœud est alors rattaché à l’objet surfacique le plus proche. Les données OSM sources et les tables métier ne sont jamais supprimées ou réécrites. Les paires rapprochées sont conservées dans une table d’audit afin de rendre la décision visible. Cette règle aide à repérer les représentations ponctuelles et surfaciques d’un même établissement, mais elle reste une heuristique : un contrôle humain des candidats est nécessaire avant de présenter les comptes comme définitifs.

Le job produit :

| Résultat | Lecture |
|---|---|
| `app.spark_exposition_par_classe` | Nombre de séismes et moyenne d’écoles, d’hôpitaux et d’expositions uniques par séisme selon la classe de magnitude. |
| `app.spark_exposition_par_annee` | Nombre de séismes, total des expositions uniques par séisme et moyenne par séisme pour chaque année. |
| `app.spark_top10_seismes_exposition` | Dix séismes avec les plus grands comptes uniques, triés par exposition totale puis magnitude. |
| `app.spark_etablissements_exposes_dedoublonnes` | Lignes d’exposition retenues par Spark avec leur clé OSM canonique. |
| `app.spark_osm_doublons_candidats` | Paires node–way/relation rapprochées, distances et nombre de séismes concernés. |

Chaque résultat est écrit dans PostgreSQL et exporté au format CSV et Parquet sous `data/spark/exposure_analytics`. Parquet illustre un stockage colonne; sur ce jeu régional de petite taille, il ne constitue pas un gain de performance démontré. Le job s’exécute toujours en `local[*]`, sans cluster maître/travailleurs.

## Vues PostGIS de proximité et d’exposition unique

Les vues `app.ecoles_uniques_exposees` et `app.hopitaux_uniques_exposes` comptent chaque `osm_key` une fois par source et gardent le niveau associé au plus grand rayon de zone. Elles ne confondent donc pas nombre d’expositions par séisme avec nombre d’établissements uniques sur toute la période.

Les vues `app.ecoles_plus_proches_seismes` et `app.hopitaux_plus_proches_seismes` sélectionnent le plus proche établissement par épicentre en ordonnant avec `<->` sur `ST_Transform(geom, 32629)`, puis retournent `ST_Distance` et `distance_km`. Les index GiST d’expression permettent au planificateur d’utiliser une recherche KNN métrique. La distance est à vol d’oiseau.

La vue `app.anneaux_risque` génère trois couronnes métriques sans chevauchement : 0–10 km, 10–25 km et 25–50 km autour de chaque séisme. `app.statistiques_anneaux` compte les établissements par bande. Ces anneaux représentent la distance à l’épicentre, pas une nouvelle classe de danger sismique.

## Précautions méthodologiques

Les catégories d’enregistrement valide vérifient l’identifiant, la date et la plage de magnitude; les contraintes SQL restent le contrôle principal lors de l’import. La somme des établissements exposés, les zones et les surfaces ne sont pas recalculées par Spark : ces mesures utilisent les opérations spatiales PostGIS documentées dans le rapport principal. La table Spark est dérivée, sans géométrie, et peut être recréée à chaque exécution.
