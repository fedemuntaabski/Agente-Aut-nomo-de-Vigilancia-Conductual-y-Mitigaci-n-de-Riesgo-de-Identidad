# Instala (si falta) y levanta Keycloak 26.8.1 con el realm ueba-demo.
# Uso, desde la raiz del repo:
#   powershell -ExecutionPolicy Bypass -File iam_keycloak\instalar_keycloak.ps1
# Idempotente: si ya esta descargado/descomprimido, solo copia el realm y arranca.
# El proceso queda en primer plano; Ctrl+C lo detiene. Los datos persisten en <Destino>\data.
param(
    [string]$Destino = "C:\keycloak-26.8.1",
    [string]$AdminPassword = "admin-demo-local"   # solo local; cambiar fuera de una maquina de demo
)
$ErrorActionPreference = "Stop"
$version = "26.8.1"
$realm = Join-Path $PSScriptRoot "realm-ueba-demo.json"

# 1. Java 21+ (requisito de Keycloak 26)
$java = Get-Command java -ErrorAction SilentlyContinue
if (-not $java) { throw "Falta Java 21+. Instalar (ej. 'winget install EclipseAdoptium.Temurin.21.JRE') y reabrir la terminal." }
$salida = (& cmd /c "java -version 2>&1") -join " "
if ($salida -notmatch 'version "(\d+)') { throw "No pude leer la version de Java: $salida" }
if ([int]$Matches[1] -lt 21) { throw "Java $($Matches[1]) es muy viejo, Keycloak $version necesita 21+." }

# 2. Descargar y descomprimir si no esta
if (-not (Test-Path "$Destino\bin\kc.bat")) {
    $zip = Join-Path $env:TEMP "keycloak-$version.zip"
    if (-not (Test-Path $zip)) {
        Write-Host "Descargando Keycloak $version (~100 MB)..."
        Invoke-WebRequest "https://github.com/keycloak/keycloak/releases/download/$version/keycloak-$version.zip" -OutFile $zip
    }
    $padre = Split-Path $Destino -Parent
    Expand-Archive $zip -DestinationPath $padre -Force
    if ((Split-Path $Destino -Leaf) -ne "keycloak-$version") { Move-Item (Join-Path $padre "keycloak-$version") $Destino }
}

# 3. Realm a importar (solo se aplica si el realm no existe todavia)
New-Item -ItemType Directory -Force "$Destino\data\import" | Out-Null
Copy-Item $realm "$Destino\data\import\" -Force

# 4. Arrancar
$env:KC_BOOTSTRAP_ADMIN_USERNAME = "admin"
$env:KC_BOOTSTRAP_ADMIN_PASSWORD = $AdminPassword
Write-Host "Keycloak en http://127.0.0.1:8080 (admin / $AdminPassword). Realm: ueba-demo."
& "$Destino\bin\kc.bat" start-dev --import-realm
