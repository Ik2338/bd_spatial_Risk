$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

if (-not (Test-Path -LiteralPath '.env')) {
    $Password = [Guid]::NewGuid().ToString('N') + [Guid]::NewGuid().ToString('N')
    $Content = (Get-Content -LiteralPath '.env.example' -Raw).Replace('change-me-local-only', $Password)
    Set-Content -LiteralPath '.env' -Value $Content -Encoding utf8
    Write-Host 'Fichier .env local créé avec un mot de passe aléatoire.'
}

if (-not (Test-Path -LiteralPath '.venv\Scripts\python.exe')) {
    py -3 -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "Création de l'environnement Python impossible." }
}

& '.\.venv\Scripts\python.exe' -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "Mise à jour de pip impossible." }
& '.\.venv\Scripts\python.exe' -m pip install -e . pytest
if ($LASTEXITCODE -ne 0) { throw "Installation des dépendances Python impossible." }
Write-Host 'Préparation Python terminée.'
