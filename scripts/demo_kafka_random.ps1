param(
    [ValidateRange(1, 10)][int]$Count = 5,
    [int]$Seed = 42
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

& "$PSScriptRoot\start.ps1"
if ($LASTEXITCODE -ne 0) { throw 'Démarrage de PostGIS/Kafka échoué.' }

& '.\.venv\Scripts\python.exe' -m seismic_risk demo-random --count $Count --seed $Seed
if ($LASTEXITCODE -ne 0) { throw 'Le scénario Kafka SIMULATED aléatoire a échoué.' }

& 'C:\Program Files\QGIS 3.40.11\bin\python-qgis-ltr.bat' scripts\build_qgis_project.py
if ($LASTEXITCODE -ne 0) { throw 'Actualisation du projet QGIS échouée.' }

Write-Host "Carte actualisée avec $Count événements SIMULATED (graine $Seed). Rechargez qgis\Carte_risque_sismique_maroc_exposees.qgz dans QGIS."
