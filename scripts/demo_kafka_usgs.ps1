param(
    [ValidateRange(1, 720)][int]$LookbackHours = 168,
    [ValidateRange(1, 100)][int]$MaxEvents = 10,
    [ValidateRange(5, 600)][int]$Timeout = 90
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

& "$PSScriptRoot\start.ps1"
if ($LASTEXITCODE -ne 0) { throw 'Démarrage de PostGIS/Kafka échoué.' }

& '.\.venv\Scripts\python.exe' -m seismic_risk demo-usgs --lookback-hours $LookbackHours --max-events $MaxEvents --timeout $Timeout
if ($LASTEXITCODE -ne 0) { throw 'Le scénario Kafka USGS a échoué.' }

& 'C:\Program Files\QGIS 3.40.11\bin\python-qgis-ltr.bat' scripts\build_qgis_project.py
if ($LASTEXITCODE -ne 0) { throw 'Actualisation du projet QGIS échouée.' }

Write-Host 'Carte actualisée avec les événements USGS reçus par Kafka. Rechargez qgis\Carte_risque_sismique_maroc_exposees.qgz dans QGIS.'
