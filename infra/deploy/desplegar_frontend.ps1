<#
.SYNOPSIS
    Compila el frontend en modo "aws", lo revisa y lo publica en S3 + CloudFront.

.DESCRIPTION
    1. npm run build -- --mode aws  (usa frontend/.env.aws: VITE_API_URL=/api y
       sin ninguna key: el dashboard usa el token de sesion del login).
    2. Chequeos sobre dist/ SIN imprimir valores: la clave de frontend/.env no aparece,
       "/api" si aparece y no queda ninguna ruta de disco (C:\, E:/...).
    3. Revisa que no se suba ningun .env* ni *.tfstate.
    4. Con distribucion de CloudFront: aws s3 sync --delete al bucket del frontend e
       invalidacion. SIN distribucion (plan B): sube dist/ al bucket de deploy
       (frontend/<id>/) y por SSM lo baja a /srv/pfi-frontend (symlink atomico, lo sirve
       Caddy). Requiere la instancia running; no la prende.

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
$dist_cf = Get-Distribucion

if ($null -ne $dist_cf) {
    # Con CloudFront: bucket del frontend (origen S3 privado) + invalidacion.
    $bucket = Get-BucketFrontend $cuenta
    Invoke-Aws -Argumentos @('s3', 'sync', $dist, ('s3://' + $bucket + '/'), '--delete') | Out-Null
    if (-not (Test-DryRun)) { Escribir-Ok ('Sincronizado con s3://' + $bucket + '/') }
    Invoke-Aws -Argumentos @('cloudfront', 'create-invalidation', '--distribution-id', $dist_cf.Id, '--paths', '/*') | Out-Null
    if (-not (Test-DryRun)) { Escribir-Ok 'Invalidacion de CloudFront creada.' }
    Write-Host ''
    Write-Host ('Dashboard: https://' + $dist_cf.Dominio)
    return
}

# --- Plan B (sin CloudFront): dist/ -> bucket de deploy -> /srv/pfi-frontend por SSM ----------------
# La instancia ya puede leer todo el bucket de deploy (IAM LeerBucketDeDeploy); el bucket del
# frontend no es legible por ella. limitacion conocida: no se borran los dist/ viejos del bucket (pesan poco).
$bucket = Get-BucketDeploy $cuenta
$id = Get-Date -Format 'yyyyMMdd-HHmmss'
$instancia = Get-InstanciaId
if ((Get-EstadoInstancia -InstanciaId $instancia -EnSeco 'running') -ne 'running') {
    Escribir-Error 'La instancia no esta running. Este script no la prende: corre .\prender.ps1 y vuelve a intentar.'
    exit 1
}
if (-not (Esperar-SsmOnline -InstanciaId $instancia -EsperaSegundos 120)) {
    Escribir-Error 'La instancia esta running pero no figura Online en SSM (docs/infra/runbook_demo.md).'
    exit 1
}

Invoke-Aws -Argumentos @('s3', 'sync', $dist, ('s3://' + $bucket + '/frontend/' + $id + '/'), '--delete', '--only-show-errors') | Out-Null
if (-not (Test-DryRun)) { Escribir-Ok ('Subido a s3://' + $bucket + '/frontend/' + $id + '/') }

# Bajada, permisos y swap atomico (symlink + mv -T, igual que /opt/scoring/current).
$comandos = @(
    'set -euo pipefail',
    ('R=/srv/pfi-frontend-releases; ID=' + $id),
    'mkdir -p $R && rm -rf $R/.tmp-$ID',
    ('aws s3 sync s3://' + $bucket + '/frontend/$ID/ $R/.tmp-$ID --region ' + $Region + ' --only-show-errors'),
    'test -f $R/.tmp-$ID/index.html',
    'chown -R caddy:caddy $R/.tmp-$ID && chmod -R u=rX,g=rX,o=rX $R/.tmp-$ID',
    'rm -rf $R/$ID && mv $R/.tmp-$ID $R/$ID',
    'if [ -d /srv/pfi-frontend ] && [ ! -L /srv/pfi-frontend ]; then mv /srv/pfi-frontend /srv/pfi-frontend.previo-$ID; fi',
    'ln -sfn $R/$ID /srv/pfi-frontend.new && mv -T /srv/pfi-frontend.new /srv/pfi-frontend',
    'ls -1dt $R/[0-9]* | tail -n +3 | xargs -r rm -rf',
    'echo "frontend activo: $(readlink -f /srv/pfi-frontend)"'
)
$r = Invoke-SsmComando -InstanciaId $instancia -Comandos $comandos -Comentario ('pfi-ueba desplegar_frontend ' + $id) -TimeoutEjecucionSeg 300 -EsperaMaximaSeg 400
if (Test-DryRun) { Escribir-Aviso 'DryRun: no se ejecuto nada en la instancia.'; return }

Write-Host ''
Write-Host '--- salida de la instancia ---'
if ($r.Salida.Trim() -ne '') { Write-Host $r.Salida }
if ($r.Error.Trim() -ne '') { Write-Host $r.Error -ForegroundColor DarkYellow }
Write-Host '------------------------------'
if ($r.Estado -ne 'Success') {
    Escribir-Error ('El deploy del frontend termino con estado ' + $r.Estado + ' (codigo ' + $r.Codigo + ').')
    exit 1
}
Escribir-Ok ('Frontend ' + $id + ' activo.')
Write-Host ''
Write-Host ('Dashboard: https://' + (Get-HostSslip $instancia))
