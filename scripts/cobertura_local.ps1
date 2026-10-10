<#
.SYNOPSIS
Reporte de evidencia de cobertura (objetivo 9 del PFI): API con artefactos de
modelo + agente en Windows, cada uno por separado, en reports/cobertura/.

.DESCRIPTION
Genera, para cada componente, HTML + XML + JSON y un resumen.md con la tabla
por archivo (% lineas y % combinado). Sale con 1 si alguno queda bajo 85 % de
lineas o si falla algun test.

Entorno aislado: los tests corren sin Redis, Postgres, SMTP, Gemini ni IAM
reales. Las variables se fijan dentro del proceso de Python (os.environ) y no
desde PowerShell, porque en Windows una variable de entorno vacia se borra y
load_dotenv volveria a leerla del .env de la raiz.

Requiere los artefactos de modelo en disco (scripts/models, data/feature,
models/score_hibrido/*.pkl); si viven en otro checkout, pasar -RepoRoot (se
exporta como SCORING_REPO_ROOT). Correr desde cualquier carpeta:

    powershell -ExecutionPolicy Bypass -File scripts/cobertura_local.ps1
    powershell -ExecutionPolicy Bypass -File scripts/cobertura_local.ps1 -Python C:\ruta\python.exe
#>
param(
    [string]$Python = "",
    [string]$RepoRoot = "",
    [double]$FailUnder = 85
)

$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
Set-Location $raiz

if (-not $Python) {
    $venv = Join-Path $raiz ".venv\Scripts\python.exe"
    if (Test-Path $venv) { $Python = $venv } else { $Python = "python" }
}

$salida = Join-Path $raiz "reports\cobertura"
if (Test-Path $salida) { Remove-Item -Recurse -Force $salida }
New-Item -ItemType Directory -Force $salida | Out-Null

# Mismo entorno aislado que informes_codigo_e75 (regla 3). Solo comillas simples
# dentro del codigo Python: PowerShell 5.1 rompe las dobles al pasar argumentos.
$entorno = @'
import os, sys
VACIAS = ['SUPABASE_URL', 'SUPABASE_DB_URL', 'SUPABASE_ANON_KEY', 'SUPABASE_SERVICE_KEY',
          'UPSTASH_REDIS_REST_URL', 'UPSTASH_REDIS_REST_TOKEN', 'SCORING_API_KEY', 'SCORING_ADMIN_KEY',
          'SCORING_AGENT_KEY', 'ADMIN_PASSWORD', 'OPERADOR_PASSWORD', 'SMTP_HOST', 'SMTP_USER',
          'SMTP_PASSWORD', 'SMTP_FROM', 'GEMINI_API_KEY']
os.environ.update({v: '' for v in VACIAS})
os.environ.update({'SCORING_FAKE_REDIS': '1', 'REDIS_URL': 'redis://127.0.0.1:1/0', 'IAM_PROVIDER': 'none',
                   'SCORING_DISABLE_SCHEDULER': '1', 'SMTP_PORT': '587'})
import pytest
sys.exit(pytest.main(sys.argv[1:]))
'@

if ($RepoRoot) { $env:SCORING_REPO_ROOT = $RepoRoot }

$fallo = $false
# Include por componente: test_e2e_pdp_pep.py (suite de la API) importa el
# agente, asi que sin este filtro el reporte de la API mezclaria agent/*.
$componentes = @(
    @{ Nombre = "api"; Titulo = "API (suite completa, con artefactos)"; Tests = "api/tests";
       Include = "api/app/*,scripts/_score_common.py,scripts/_audit_common.py" },
    @{ Nombre = "agente"; Titulo = "Agente (suite completa, Windows)"; Tests = "agent/tests";
       Include = "agent/*" }
)
$resumen = @("# Cobertura del producto", "", "Generado: $(Get-Date -Format 'yyyy-MM-dd HH:mm')", "",
    "Alcance: .coveragerc (api/app, scripts/_score_common.py, scripts/_audit_common.py, agent).",
    "Meta: $FailUnder % de lineas por componente. El combinado (lineas + ramas) se informa aparte.", "")

foreach ($c in $componentes) {
    $dir = Join-Path $salida $c.Nombre
    $env:COVERAGE_FILE = Join-Path $dir ".coverage"
    New-Item -ItemType Directory -Force $dir | Out-Null
    & $Python -c $entorno -q -p no:cacheprovider -W ignore $c.Tests --cov --cov-report=
    if ($LASTEXITCODE -ne 0) { Write-Warning "Fallaron tests de $($c.Nombre)"; $fallo = $true }
    & $Python -m coverage report "--include=$($c.Include)"
    & $Python -m coverage html -q "--include=$($c.Include)" -d "$dir/html"
    & $Python -m coverage xml -q "--include=$($c.Include)" -o "$dir/coverage.xml"
    & $Python -m coverage json -q "--include=$($c.Include)" -o "$dir/coverage.json"

    $tabla = & $Python scripts/cobertura_lineas.py "$dir/coverage.json" --titulo $c.Titulo --fail-under $FailUnder
    if ($LASTEXITCODE -ne 0) { $fallo = $true }
    $resumen += $tabla
    $resumen += ""
}
Remove-Item Env:COVERAGE_FILE

$resumen | Out-File -Encoding utf8 (Join-Path $salida "resumen.md")
Write-Host "Reporte en $salida (resumen.md, <componente>/html/index.html, coverage.xml)"
if ($fallo) { exit 1 }
exit 0
