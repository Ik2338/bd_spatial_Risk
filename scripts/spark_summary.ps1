$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

& "$PSScriptRoot\start.ps1"
if ($LASTEXITCODE -ne 0) { throw 'Démarrage de PostGIS/Kafka échoué.' }

docker compose --profile analytics run --rm spark-analytics
if ($LASTEXITCODE -ne 0) { throw 'Le traitement Spark a échoué.' }

Write-Host 'Traitement Spark terminé. Résultats dans app.spark_statistiques_annuelles et data\spark\annual_summary.'
