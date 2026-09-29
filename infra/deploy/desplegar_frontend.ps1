<#
.SYNOPSIS
    Compila el frontend en modo "aws", lo revisa y lo publica en S3 + CloudFront.

.DESCRIPTION
    1. npm run build -- --mode aws  (usa frontend/.env.aws: VITE_API_URL=/api y
       VITE_SCORING_ADMIN_KEY vacia; no hace falta ninguna variable de entorno).
    2. Chequeos sobre dist/ SIN imprimir valores: la clave de frontend/.env no aparece,
       "/api" si aparece y no queda ninguna ruta de disco (C:\, E:/...).
    3. Revisa que no se suba ningun .env* ni *.tfstate.
    4. aws s3 sync --delete al bucket del frontend e invalidacion de CloudFront. Si la
       distribucion todavia no existe, sincroniza y avisa.

.PARAMETER SaltarBuild
    Usa el dist/ existente (los chequeos se hacen igual).
.PARAMETER DryRun
    El build y los chequeos son locales y se ejecutan; los comandos AWS solo se imprimen.
#>
[CmdletBinding()]
param(
    [Alias('Profile')][string]$PerfilAws = 'pfi',
    [string]$Region = 'us-east-2',
    [string]$Proyecto = 'pfi-ueba',
    [switch]$SaltarBuild,
    [switch]$DryRun
)

. "$PSScriptRoot\_comun.ps1"

$raiz = Get-RaizRepo
$front = Join-Path $raiz 'frontend'
$dist = Join-Path $front 'dist'

Escribir-Titulo 'Desplegar el frontend'
if (Test-DryRun) { Escribir-Aviso 'Modo -DryRun: el build y los chequeos son locales; los comandos AWS solo se imprimen.' }

if (-not (Test-Path (Join-Path $front '.env.aws'))) { throw 'Falta frontend/.env.aws (modo de build de AWS).' }

# --- 1. Build ----------------------------------------------------------------------------
if (-not $SaltarBuild) {
    Escribir-Info 'npm run build -- --mode aws ...'
    $b = Invoke-Nativo -Ejecutable 'npm' -Directorio $front -Argumentos @('run', 'build', '--', '--mode', 'aws')
    if ($b.Codigo -ne 0) {
        Write-Host $b.Salida
        Write-Host $b.Error
        throw 'El build del frontend fallo.'
    }
    Escribir-Ok 'Build terminado.'
}
if (-not (Test-Path $dist)) { throw 'No existe frontend/dist. Corre el script sin -SaltarBuild.' }

# --- 2. Chequeos sobre dist/ (solo veredictos, nunca valores) ----------------------------------
$archivos = @(Get-ChildItem -Path $dist -Recurse -File)
if ($archivos.Count -eq 0) { throw 'frontend/dist esta vacio.' }
$textos = @($archivos | ForEach-Object { [System.Text.Encoding]::UTF8.GetString([System.IO.File]::ReadAllBytes($_.FullName)) })

$valorClave = ''
$envLocal = Join-Path $front '.env'
if (Test-Path $envLocal) {
    foreach ($linea in (Get-Content $envLocal)) {
        if ($linea -match '^VITE_SCORING_ADMIN_KEY=(.*)$') { $valorClave = $Matches[1].Trim().Trim('"').Trim("'") }
    }
}
$claveEncontrada = $false
if ($valorClave -ne '') {
    foreach ($t in $textos) { if ($t.Contains($valorClave)) { $claveEncontrada = $true } }
}
$apiEncontrada = $false
foreach ($t in $textos) { if ($t.Contains('/api')) { $apiEncontrada = $true } }
$rutasDisco = 0
foreach ($t in $textos) { $rutasDisco += ([regex]::Matches($t, '(?<![A-Za-z0-9])[A-Z]:[\\/](?=[A-Za-z])')).Count }

Escribir-Info ('Archivos en dist/: ' + $archivos.Count)
if ($valorClave -eq '') { Escribir-Info 'Clave de frontend/.env: no hay valor con el que comparar.' }
elseif ($claveEncontrada) { Escribir-Error 'La clave de frontend/.env: ENCONTRADA en dist/.' }
else { Escribir-Ok 'La clave de frontend/.env: no encontrada en dist/.' }
if ($apiEncontrada) { Escribir-Ok '"/api" en dist/: encontrado.' } else { Escribir-Error '"/api" en dist/: no encontrado.' }
if ($rutasDisco -eq 0) { Escribir-Ok 'Rutas de disco en dist/: ninguna.' } else { Escribir-Error ('Rutas de disco en dist/: ' + $rutasDisco) }
if ($claveEncontrada -or (-not $apiEncontrada) -or ($rutasDisco -ne 0)) { throw 'dist/ no paso los chequeos: no se sube nada.' }

# --- 3. Archivos prohibidos ---------------------------------------------------------------------------
Assert-ArchivosPermitidos -Directorio $dist
Escribir-Ok 'Sin .env ni tfstate en dist/.'

# --- 4. Publicacion ---------------------------------------------------------------------------------------
$cuenta = Get-CuentaId
$bucket = Get-BucketFrontend $cuenta
Invoke-Aws -Argumentos @('s3', 'sync', $dist, ('s3://' + $bucket + '/'), '--delete') | Out-Null
if (-not (Test-DryRun)) { Escribir-Ok ('Sincronizado con s3://' + $bucket + '/') }

$dist_cf = Get-Distribucion
if ($null -eq $dist_cf) {
    Escribir-Aviso ('Todavia no existe la distribucion de CloudFront ("' + $Proyecto + ': dashboard + proxy a la API"). Se sincronizo el bucket, pero no hay URL publica ni invalidacion. Cuando CloudFront este habilitado y creado, volve a correr este script.')
}
else {
    Invoke-Aws -Argumentos @('cloudfront', 'create-invalidation', '--distribution-id', $dist_cf.Id, '--paths', '/*') | Out-Null
    if (-not (Test-DryRun)) { Escribir-Ok 'Invalidacion de CloudFront creada.' }
    Write-Host ''
    Write-Host ('Dashboard: https://' + $dist_cf.Dominio)
}
