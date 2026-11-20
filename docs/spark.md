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

## Précautions méthodologiques

Les catégories d’enregistrement valide vérifient l’identifiant, la date et la plage de magnitude; les contraintes SQL restent le contrôle principal lors de l’import. La somme des établissements exposés, les zones et les surfaces ne sont pas recalculées par Spark : ces mesures utilisent les opérations spatiales PostGIS documentées dans le rapport principal. La table Spark est dérivée, sans géométrie, et peut être recréée à chaque exécution.
