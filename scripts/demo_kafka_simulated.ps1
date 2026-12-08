$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

& "$PSScriptRoot\start.ps1"
if ($LASTEXITCODE -ne 0) { throw 'Démarrage de PostGIS/Kafka échoué.' }

& '.\.venv\Scripts\python.exe' -m seismic_risk demo-simulated --timeout 90
if ($LASTEXITCODE -ne 0) { throw "Le flux Kafka SIMULATED n'a pas abouti." }

& 'C:\Program Files\QGIS 3.40.11\bin\python-qgis-ltr.bat' scripts\build_qgis_project.py
if ($LASTEXITCODE -ne 0) { throw 'Actualisation du projet QGIS échouée.' }

Write-Host 'Carte actualisée : ouvrez ou rechargez qgis\Carte_risque_sismique_maroc_exposees.qgz dans QGIS.'
