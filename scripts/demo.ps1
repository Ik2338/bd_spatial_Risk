$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
& "$PSScriptRoot\start.ps1"
if ($LASTEXITCODE -ne 0) { throw 'Démarrage des services échoué.' }
$Python = '.\.venv\Scripts\python.exe'
& $Python -m seismic_risk import-earthquakes
if ($LASTEXITCODE -ne 0) { throw 'Import USGS échoué.' }
& $Python -m seismic_risk import-facilities
if ($LASTEXITCODE -ne 0) { throw 'Import OpenStreetMap échoué.' }
& $Python -m seismic_risk publish-latest
if ($LASTEXITCODE -ne 0) { throw 'Publication Kafka échouée.' }
& $Python -m seismic_risk consume --max-messages 1
if ($LASTEXITCODE -ne 0) { throw 'Consommation Kafka échouée.' }
& $Python -m seismic_risk stats
if ($LASTEXITCODE -ne 0) { throw 'Lecture des statistiques échouée.' }
