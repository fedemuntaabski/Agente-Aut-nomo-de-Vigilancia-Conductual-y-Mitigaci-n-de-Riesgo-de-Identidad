# Funciones y constantes compartidas por los scripts de demo/ (video 3). Se cargan con:
#     . "$PSScriptRoot\_demo.ps1"
# Reusa infra\deploy\_comun.ps1 (busqueda de la instancia por tag, Invoke-Aws, Invoke-SsmComando).
# Sin acentos a proposito: Windows PowerShell 5.1 lee los .ps1 sin BOM como ANSI.

$PerfilAws = 'pfi'
$Region = 'us-east-2'
$Proyecto = 'pfi-ueba'
$DryRun = $false
. (Join-Path $PSScriptRoot '..\infra\deploy\_comun.ps1')

# --- Elenco y carpetas (ficticios) -----------------------------------------------------------
$script:Uid = 'lucia.fernandez'
$script:AgentId = 'ADMIN-PC-03'
$script:DemoRoot = 'C:\Empresa'
$script:CarpetaSueldos = 'C:\Empresa\Administracion\Sueldos 2026'
$script:CarpetaProveedores = 'C:\Empresa\Administracion\Proveedores'
$script:HoraSimulada = 11
$script:ParamAgentKeys = '/pfi-ueba/DEMO_AGENT_KEYS'
$script:Python = Join-Path (Get-RaizRepo) '.venv\Scripts\python.exe'
if (-not (Test-Path $script:Python)) { $script:Python = 'python' }

function Fallar([string]$Texto) {
    Escribir-Error $Texto
    exit 1
}

# Instancia prendida, URL de la API y admin key (solo en el entorno de este proceso, nunca en disco).
function Inicializar-Demo([switch]$SinAws, [string]$ApiUrlLocal = '') {
    if ($ApiUrlLocal -ne '') {
        # Plan B: API local. La admin key sale del .env de la raiz.
        $script:ApiUrl = $ApiUrlLocal.TrimEnd('/')
        $linea = Get-Content (Join-Path (Get-RaizRepo) '.env') | Where-Object { $_ -match '^SCORING_ADMIN_KEY=' } | Select-Object -First 1
        if (-not $linea) { Fallar 'Plan B: falta SCORING_ADMIN_KEY en el .env de la raiz.' }
        $env:SCORING_ADMIN_KEY = ($linea -replace '^SCORING_ADMIN_KEY=', '').Trim().Trim('"')
        $script:Local = $true
        return
    }
    $script:Local = $false
    $script:Instancia = Get-InstanciaId
    $estado = Get-EstadoInstancia -InstanciaId $script:Instancia
    if ($estado -ne 'running') { Fallar ('La EC2 esta "' + $estado + '". Prenderla con .\infra\deploy\prender.ps1') }
    $script:ApiUrl = 'https://' + (Get-HostSslip $script:Instancia) + '/api'
    $script:DashboardUrl = $script:ApiUrl -replace '/api$', ''
    $env:SCORING_ADMIN_KEY = Invoke-Aws -Argumentos @('ssm', 'get-parameter', '--name', '/pfi-ueba/SCORING_ADMIN_KEY',
        '--with-decryption', '--query', 'Parameter.Value', '--output', 'text')
}

function Invoke-Api([string]$Metodo, [string]$Ruta, $Cuerpo = $null, [int]$Timeout = 30) {
    $h = @{ 'X-API-Key' = $env:SCORING_ADMIN_KEY }
    $p = @{ Method = $Metodo; Uri = ($script:ApiUrl + $Ruta); Headers = $h; TimeoutSec = $Timeout; UseBasicParsing = $true }
    if ($null -ne $Cuerpo) {
        $p.Body = [System.Text.Encoding]::UTF8.GetBytes(($Cuerpo | ConvertTo-Json -Depth 6 -Compress))
        $p.ContentType = 'application/json; charset=utf-8'
    }
    return Invoke-RestMethod @p
}

# Corre demo\keycloak_lucia.py en la EC2 (Keycloak escucha solo en 127.0.0.1:8080 de la instancia).
function Invoke-KeycloakLucia([string]$Accion) {
    if ($script:Local) { Escribir-Aviso 'Plan B local: Keycloak de la EC2 no disponible, se omite.'; return $null }
    $b64 = [Convert]::ToBase64String([IO.File]::ReadAllBytes((Join-Path $PSScriptRoot 'keycloak_lucia.py')))
    $cmd = 'set -a; . /etc/scoring/keycloak.env; set +a; echo ' + $b64 + ' | base64 -d > /tmp/kc_lucia.py; python3 /tmp/kc_lucia.py ' + $Accion + ' ' + $script:Uid + '; rc=$?; rm -f /tmp/kc_lucia.py; exit $rc'
    $r = Invoke-SsmComando -InstanciaId $script:Instancia -Comandos @($cmd) -Comentario ('demo keycloak ' + $Accion) -TimeoutEjecucionSeg 60 -EsperaMaximaSeg 120
    if ($r.Estado -ne 'Success') { Escribir-Error ('Keycloak ' + $Accion + ': ' + $r.Salida + ' ' + $r.Error); return $null }
    return $r.Salida.Trim()
}

function Get-PasswordLucia {
    $cmd = 'grep ^KC_DEMO_PASSWORD= /etc/scoring/keycloak.env | cut -d= -f2-'
    $r = Invoke-SsmComando -InstanciaId $script:Instancia -Comandos @($cmd) -Comentario 'demo password lucia' -TimeoutEjecucionSeg 30 -EsperaMaximaSeg 90
    return $r.Salida.Trim()
}

# Keys de agente del elenco: una por agent_id (modo estricto: /eventos no acepta la admin key). Se dan de alta con
# el mecanismo existente (scripts\manage_agent_key.py) y se guardan como un JSON {uid: key} en Parameter Store
# (SecureString). Nunca en el repo. Deja el JSON en $env:SCORING_DEMO_KEYS para demo\sembrar.py.
function Get-KeysDemo([switch]$Crear) {
    $mapa = @{}
    try {
        $json = Invoke-Aws -Argumentos @('ssm', 'get-parameter', '--name', $script:ParamAgentKeys, '--with-decryption',
            '--query', 'Parameter.Value', '--output', 'text')
        ($json | ConvertFrom-Json).PSObject.Properties | ForEach-Object { $mapa[$_.Name] = $_.Value }
    }
    catch { if ($_.Exception.Message -notmatch 'ParameterNotFound') { throw } }
    $cambios = 0
    $elenco = & $script:Python (Join-Path $PSScriptRoot 'sembrar.py') elenco
    foreach ($linea in $elenco) {
        $uid, $agentId = $linea.Trim() -split '\s+'
        if ($mapa.ContainsKey($uid) -or -not $Crear) { continue }
        Escribir-Info ('Alta de key de agente ' + $agentId + ' para ' + $uid + ' (manage_agent_key.py)...')
        $r = Invoke-Nativo -Ejecutable $script:Python -Argumentos @('scripts\manage_agent_key.py', 'alta', $agentId,
            '--uid', $uid, '--label', 'demo-video3', '--actor', 'demo/preparar_estado.ps1') -Directorio (Get-RaizRepo)
        $k = ($r.Salida -split "`n" | Where-Object { $_ -match '^\s{2}\S{20,}\s*$' } | Select-Object -First 1)
        if ($r.Codigo -ne 0 -or -not $k) { Fallar ('manage_agent_key.py alta fallo: ' + $r.Salida + ' ' + $r.Error) }
        $mapa[$uid] = $k.Trim()
        $cambios++
    }
    $json = ($mapa | ConvertTo-Json -Compress)
    if ($cambios -gt 0) {
        Invoke-Aws -Argumentos @('ssm', 'put-parameter', '--name', $script:ParamAgentKeys, '--type', 'SecureString',
            '--value', $json, '--overwrite', '--description', 'Keys de agente del elenco de la demo del video 3 (uid -> key)') | Out-Null
        Escribir-Ok ($cambios.ToString() + ' key(s) de agente nuevas guardadas en ' + $script:ParamAgentKeys)
    }
    $env:SCORING_DEMO_KEYS = $json
    return $mapa
}

function Get-EstadoLucia {
    return Invoke-Api GET ('/usuarios/' + $script:Uid + '/score')
}
