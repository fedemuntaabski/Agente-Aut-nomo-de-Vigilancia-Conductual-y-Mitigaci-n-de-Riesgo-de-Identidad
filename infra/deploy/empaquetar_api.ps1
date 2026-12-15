<#
.SYNOPSIS
    Arma una release de la API (codigo + artefactos del modelo) y la sube al bucket de deploy.

.DESCRIPTION
    Codigo: `git archive` de HEAD, solo api/, scripts/_audit_common.py y scripts/_score_common.py
    (lo que necesita la EC2, ver infra/user_data.sh.tftpl). Aborta si hay cambios sin commitear
    en esas rutas: la release corresponde siempre a un commit.
    Artefactos: los que lee api/app/scoring/artifacts.py (mas los opcionales si existen), desde
    el disco local, con las mismas rutas relativas. Si falta uno obligatorio, aborta.
    Salida: release.tar.gz + release.tar.gz.sha256 (+ instalar_release.sh) en
    s3://<proyecto>-deploy-<cuenta>/releases/<id>/. Con -SoloLocal no toca AWS.

.PARAMETER SoloLocal
    Arma y deja la release en una carpeta local; no sube nada ni consulta AWS.
.PARAMETER DryRun
    Arma la release local igual, pero los comandos AWS solo se imprimen.
.PARAMETER DirSalida
    Carpeta local donde se arma (default: %TEMP%\pfi-releases).
#>
[CmdletBinding()]
param(
    [Alias('Profile')][string]$PerfilAws = 'pfi',
    [string]$Region = 'us-east-2',
    [string]$Proyecto = 'pfi-ueba',
    [switch]$SoloLocal,
    [switch]$DryRun,
    [string]$DirSalida = (Join-Path ([System.IO.Path]::GetTempPath()) 'pfi-releases')
)

. "$PSScriptRoot\_comun.ps1"

# Los artefactos obligatorios de api/app/scoring/artifacts.py (ARTIFACT_PATHS) + iso_calibracion.json (camino default iso).
$Obligatorios = @(
    'scripts/models/isolation_forest.joblib',
    'scripts/models/lstm_autoencoder.keras',
    'scripts/models/lstm_threshold.pkl',
    'data/feature/scaler_isoforest.pkl',
    'data/feature/scaler_lstm.pkl',
    'data/feature/type_encoding.pkl',
    'models/score_hibrido/config_score_hibrido.json',
    'models/score_hibrido/iso_train_reference.pkl',
    'models/score_hibrido/lstm_user_mean_error_train_reference.pkl',
    'models/score_hibrido/iso_calibracion.json'
)
# Opcionales: metricas_service los lee best-effort; lstm_split_users.pkl lo usa el mensaje de error de main.py.
$Opcionales = @(
    'scripts/models/lstm_split_users.pkl',
    'scripts/models/isoforest_test_results.parquet',
    'scripts/models/lstm_test_results.parquet'
)
$RutasCodigo = @('api', 'scripts/_audit_common.py', 'scripts/_score_common.py')

$raiz = Get-RaizRepo
Escribir-Titulo 'Empaquetar release de la API'
if (Test-DryRun) { Escribir-Aviso 'Modo -DryRun: la release se arma en local, los comandos AWS solo se imprimen.' }

# --- 1. La release tiene que corresponder a un commit --------------------------------
$estadoGit = Invoke-Nativo -Ejecutable 'git' -Directorio $raiz -Argumentos (@('status', '--porcelain', '--') + $RutasCodigo)
if ($estadoGit.Codigo -ne 0) { throw ('git status fallo: ' + $estadoGit.Error) }
if ($estadoGit.Salida.Trim() -ne '') {
    Escribir-Error 'Hay cambios sin commitear en las rutas que van a la EC2:'
    $estadoGit.Salida.Split("`n") | ForEach-Object { Escribir-Info $_ }
    throw 'Commitea (o descarta) esos cambios y volve a correr: la release tiene que salir de un commit.'
}
$commit = (Invoke-Nativo -Ejecutable 'git' -Directorio $raiz -Argumentos @('rev-parse', 'HEAD')).Salida.Trim()
$corto = (Invoke-Nativo -Ejecutable 'git' -Directorio $raiz -Argumentos @('rev-parse', '--short=7', 'HEAD')).Salida.Trim()
$idRelease = (Get-Date).ToString('yyyyMMdd-HHmmss') + '-' + $corto
Escribir-Info ('Commit: ' + $commit)
Escribir-Info ('Release: ' + $idRelease)

# --- 2. Carpeta de trabajo --------------------------------------------------------------
$base = Join-Path $DirSalida $idRelease
$dir = Join-Path $base 'release'
New-Item -ItemType Directory -Force -Path $dir | Out-Null

# --- 3. Codigo: git archive (a archivo, no por tuberia: en 5.1 la tuberia corrompe binarios)
$tarCodigo = Join-Path $base 'codigo.tar'
$ga = Invoke-Nativo -Ejecutable 'git' -Directorio $raiz -Argumentos (@('archive', '--format=tar', '-o', $tarCodigo, 'HEAD', '--') + $RutasCodigo)
if ($ga.Codigo -ne 0) { throw ('git archive fallo: ' + $ga.Error) }
$tx = Invoke-Nativo -Ejecutable 'tar' -Argumentos @('-xf', $tarCodigo, '-C', $dir)
if ($tx.Codigo -ne 0) { throw ('tar (extraer codigo) fallo: ' + $tx.Error) }
Remove-Item -Force $tarCodigo
foreach ($r in @('api/app/scoring/main.py', 'api/requirements.txt', 'scripts/_score_common.py', 'scripts/_audit_common.py')) {
    if (-not (Test-Path (Join-Path $dir $r))) { throw ('El commit no contiene ' + $r) }
}
Escribir-Ok 'Codigo extraido del commit.'

# --- 4. Artefactos desde el disco local ---------------------------------------------------
$artefactos = @()
foreach ($rel in ($Obligatorios + $Opcionales)) {
    $esObligatorio = $Obligatorios -contains $rel
    $origen = Join-Path $raiz ($rel -replace '/', '\')
    if (-not (Test-Path -LiteralPath $origen)) {
        if ($esObligatorio) { throw ('Falta el artefacto obligatorio: ' + $rel + ' (correr Fase4/Fase5/Fase6 o scripts/export_train_references.py).') }
        Escribir-Info ('Opcional ausente, se omite: ' + $rel)
        continue
    }
    $destino = Join-Path $dir ($rel -replace '/', '\')
    New-Item -ItemType Directory -Force -Path (Split-Path $destino) | Out-Null
    Copy-Item -LiteralPath $origen -Destination $destino -Force
    $artefactos += [pscustomobject]@{
        ruta        = $rel
        sha256      = (Get-Sha256 $destino)
        bytes       = (Get-Item -LiteralPath $destino).Length
        obligatorio = $esObligatorio
    }
}
Escribir-Ok ('Artefactos copiados: {0} ({1} obligatorios).' -f $artefactos.Count, @($artefactos | Where-Object { $_.obligatorio }).Count)

# --- 5. SHA256SUMS, requirements.sha256 y manifest.json (LF, UTF-8 sin BOM) --------------------
$sinBom = New-Object System.Text.UTF8Encoding($false)
$sumas = ($artefactos | ForEach-Object { $_.sha256 + '  ' + $_.ruta }) -join "`n"
[System.IO.File]::WriteAllText((Join-Path $dir 'SHA256SUMS'), ($sumas + "`n"), $sinBom)
$hashReq = Get-Sha256 (Join-Path $dir 'api\requirements.txt')
[System.IO.File]::WriteAllText((Join-Path $dir 'requirements.sha256'), ($hashReq + "`n"), $sinBom)
$manifest = [ordered]@{
    release             = $idRelease
    commit              = $commit
    fecha_utc           = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
    requirements_sha256 = $hashReq
    artefactos          = $artefactos
}
[System.IO.File]::WriteAllText((Join-Path $dir 'manifest.json'), (($manifest | ConvertTo-Json -Depth 5) + "`n"), $sinBom)

# --- 6. Nada que no deba subirse ---------------------------------------------------------------
Assert-ArchivosPermitidos -Directorio $dir
Escribir-Ok 'Sin .env ni tfstate en la release.'

# --- 7. tar.gz + sha256 ------------------------------------------------------------------------------
$tgz = Join-Path $base 'release.tar.gz'
$tc = Invoke-Nativo -Ejecutable 'tar' -Argumentos @('-czf', $tgz, '-C', $dir, '.')
if ($tc.Codigo -ne 0) { throw ('tar (empaquetar) fallo: ' + $tc.Error) }
$hashTgz = Get-Sha256 $tgz
[System.IO.File]::WriteAllText((Join-Path $base 'release.tar.gz.sha256'), ($hashTgz + '  release.tar.gz' + "`n"), $sinBom)
$mb = [math]::Round((Get-Item $tgz).Length / 1MB, 2)
Escribir-Ok ('release.tar.gz: ' + $mb + ' MB, sha256 ' + $hashTgz.Substring(0, 12) + '...')
Escribir-Info ('Carpeta local: ' + $base)

# --- 8. Subida ----------------------------------------------------------------------------------------------
if ($SoloLocal) {
    Escribir-Aviso '-SoloLocal: no se sube nada ni se consulta AWS.'
}
else {
    $cuenta = Get-CuentaId
    $bucket = Get-BucketDeploy $cuenta
    $prefijo = 's3://' + $bucket + '/releases/' + $idRelease + '/'
    Escribir-Info ('Destino: ' + $prefijo)
    Invoke-Aws -Argumentos @('s3', 'cp', $tgz, ($prefijo + 'release.tar.gz'), '--only-show-errors') | Out-Null
    Invoke-Aws -Argumentos @('s3', 'cp', (Join-Path $base 'release.tar.gz.sha256'), ($prefijo + 'release.tar.gz.sha256'), '--only-show-errors') | Out-Null
    Invoke-Aws -Argumentos @('s3', 'cp', (Join-Path $PSScriptRoot 'instalar_release.sh'), ($prefijo + 'instalar_release.sh'), '--only-show-errors') | Out-Null
    if (-not (Test-DryRun)) { Escribir-Ok 'Release subida.' }
}

Write-Host ''
Write-Host ('ID DE RELEASE: ' + $idRelease) -ForegroundColor Green
Write-Host ('Siguiente paso: .\desplegar_api.ps1 -Release ' + $idRelease)
