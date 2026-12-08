$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

& "$PSScriptRoot\start.ps1"
if ($LASTEXITCODE -ne 0) { throw 'Démarrage de PostGIS/Kafka échoué.' }

docker compose --profile analytics run --rm spark-exposure-analytics
if ($LASTEXITCODE -ne 0) { throw 'Les analyses Spark d’exposition ont échoué.' }

Write-Host 'Analyses terminées : tables app.spark_exposition_*, app.spark_top10_* et app.spark_osm_*.'
Write-Host 'Exports CSV et Parquet créés dans data\spark\exposure_analytics.'
