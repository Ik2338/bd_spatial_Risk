$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

if (-not (Test-Path -LiteralPath '.env')) { & "$PSScriptRoot\bootstrap.ps1" }
docker info *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Host 'Démarrage de Docker Desktop...'
    docker desktop start
    if ($LASTEXITCODE -ne 0) { throw 'Docker Desktop ne démarre pas. Ouvrez Docker Desktop et relancez ce script.' }
}

docker compose up -d --wait
if ($LASTEXITCODE -ne 0) { throw "PostGIS/Kafka n'ont pas démarré correctement." }
if (-not (Test-Path -LiteralPath '.venv\Scripts\python.exe')) { & "$PSScriptRoot\bootstrap.ps1" }
& '.\.venv\Scripts\python.exe' -m seismic_risk init-db
if ($LASTEXITCODE -ne 0) { throw "Initialisation du schéma impossible." }
Write-Host 'Services prêts. Utilisez scripts\demo.ps1 pour importer les données réelles et lancer la démonstration.'
