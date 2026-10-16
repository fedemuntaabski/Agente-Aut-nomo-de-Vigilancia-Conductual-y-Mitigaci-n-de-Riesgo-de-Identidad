# Funciones compartidas por los scripts de infra/deploy. Se cargan con:
#     . "$PSScriptRoot\_comun.ps1"
# El script que lo carga define (param): $PerfilAws, $Region, $Proyecto, $DryRun.
# Compatible con Windows PowerShell 5.1 y PowerShell 7.
#
# No depende de `terraform output` (el state vive en una sola PC): la instancia se
# busca por tag, los buckets se arman con el id de la cuenta y CloudFront se busca
# por su comment.

$ErrorActionPreference = 'Stop'

# TLS 1.2 para Invoke-WebRequest en Windows PowerShell 5.1.
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

# default_tags de infra/variables.tf (tags_comunes.Proyecto).
$script:TagProyecto = 'PFI-UEBA'

function Escribir-Titulo([string]$Texto) {
    Write-Host ''
    Write-Host ('=== ' + $Texto + ' ===') -ForegroundColor Cyan
}

function Escribir-Info([string]$Texto)  { Write-Host ('    ' + $Texto) }
function Escribir-Ok([string]$Texto)    { Write-Host ('[OK]    ' + $Texto) -ForegroundColor Green }
function Escribir-Aviso([string]$Texto) { Write-Host ('[AVISO] ' + $Texto) -ForegroundColor Yellow }
function Escribir-Error([string]$Texto) { Write-Host ('[ERROR] ' + $Texto) -ForegroundColor Red }

function Get-RaizRepo {
    return (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
}

function Formatear-Argumentos([string[]]$Argumentos) {
    $partes = foreach ($a in $Argumentos) {
        if ($a -match '[\s"''`&|<>()\[\]{}*?]') { '"' + $a + '"' } else { $a }
    }
    return ($partes -join ' ')
}

function Test-DryRun {
    return ($DryRun -eq $true)
}

# Escapa un argumento para la linea de comandos de Windows (reglas de CommandLineToArgvW).
function ConvertTo-ArgumentoWindows([string]$Argumento) {
    if ($Argumento -eq '') { return '""' }
    if ($Argumento -notmatch '[\s"]') { return $Argumento }
    $s = $Argumento -replace '(\\*)"', '$1$1\"'
    $s = $s -replace '(\\+)$', '$1$1'
    return '"' + $s + '"'
}

# Ejecuta un ejecutable local (aws, npm, tar, git) con System.Diagnostics.Process:
# stdout y stderr quedan separados y limpios (redirigir stderr con 2> en Windows
# PowerShell 5.1 lo envuelve en un ErrorRecord con texto de PowerShell) y
# $ErrorActionPreference = 'Stop' no interfiere. No lanza por codigo de salida
# distinto de 0: devuelve @{Codigo; Salida; Error}.
function Invoke-Nativo {
    param(
        [Parameter(Mandatory = $true)][string]$Ejecutable,
        [string[]]$Argumentos = @(),
        [string]$Directorio = ''
    )
    $cmd = Get-Command $Ejecutable -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($null -eq $cmd) { throw ('No se encontro el ejecutable "' + $Ejecutable + '" en el PATH.') }
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $cmd.Source
    $psi.Arguments = (($Argumentos | ForEach-Object { ConvertTo-ArgumentoWindows $_ }) -join ' ')
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.CreateNoWindow = $true
    $psi.StandardOutputEncoding = [System.Text.Encoding]::UTF8
    $psi.StandardErrorEncoding = [System.Text.Encoding]::UTF8
    if ($Directorio -ne '') { $psi.WorkingDirectory = $Directorio }
    $p = New-Object System.Diagnostics.Process
    $p.StartInfo = $psi
    [void]$p.Start()
    $tOut = $p.StandardOutput.ReadToEndAsync()
    $tErr = $p.StandardError.ReadToEndAsync()
    $p.WaitForExit()
    $salida = $tOut.Result
    $error_ = $tErr.Result
    $codigo = $p.ExitCode
    $p.Dispose()
    return [pscustomobject]@{ Codigo = $codigo; Salida = ([string]$salida).TrimEnd("`r", "`n"); Error = ([string]$error_).TrimEnd("`r", "`n") }
}

# Ejecuta `aws` con --profile y --region. En -DryRun solo imprime el comando y
# devuelve $EnSeco (un valor de reemplazo para que el script siga su camino).
# Falla (lanza) si el codigo de salida no es 0; devuelve stdout como texto.
function Invoke-Aws {
    param(
        [Parameter(Mandatory = $true)][string[]]$Argumentos,
        [string]$EnSeco = ''
    )
    $todo = @('--profile', $PerfilAws, '--region', $Region) + $Argumentos
    if (Test-DryRun) {
        Write-Host ('[DRY-RUN] aws ' + (Formatear-Argumentos $todo)) -ForegroundColor DarkYellow
        return $EnSeco
    }
    $r = Invoke-Nativo -Ejecutable 'aws' -Argumentos $todo
    if ($r.Codigo -ne 0) {
        throw ('aws ' + $Argumentos[0] + ' ' + $Argumentos[1] + ' fallo (codigo ' + $r.Codigo + '): ' + $r.Error.Trim())
    }
    return $r.Salida.Trim()
}

function Get-CuentaId {
    return Invoke-Aws -EnSeco '<ACCOUNT_ID>' -Argumentos @('sts', 'get-caller-identity', '--query', 'Account', '--output', 'text')
}

function Get-BucketDeploy([string]$CuentaId)   { return ($Proyecto + '-deploy-' + $CuentaId) }
function Get-BucketFrontend([string]$CuentaId) { return ($Proyecto + '-frontend-' + $CuentaId) }

# Busca la instancia por los tags que pone Terraform: Name=<proyecto>-api y
# Proyecto=PFI-UEBA (default_tags). Debe haber exactamente una no terminada.
function Get-InstanciaId {
    $r = Invoke-Aws -EnSeco '<INSTANCE_ID>' -Argumentos @(
        'ec2', 'describe-instances',
        '--filters', ('Name=tag:Name,Values=' + $Proyecto + '-api'), ('Name=tag:Proyecto,Values=' + $script:TagProyecto),
        'Name=instance-state-name,Values=pending,running,stopping,stopped',
        '--query', 'Reservations[].Instances[].InstanceId', '--output', 'text')
    $ids = @(([string]$r) -split '\s+' | Where-Object { $_ -ne '' -and $_ -ne 'None' })
    if ($ids.Count -eq 0) { throw ('No se encontro ninguna instancia con tag Name=' + $Proyecto + '-api en ' + $Region + '. Se creo con terraform apply?') }
    if ($ids.Count -gt 1) { throw ('Hay ' + $ids.Count + ' instancias con tag Name=' + $Proyecto + '-api (' + ($ids -join ', ') + '). Deja una sola.') }
    return $ids[0]
}

function Get-EstadoInstancia([string]$InstanciaId, [string]$EnSeco = 'stopped') {
    $r = Invoke-Aws -EnSeco $EnSeco -Argumentos @(
        'ec2', 'describe-instances', '--instance-ids', $InstanciaId,
        '--query', 'Reservations[0].Instances[0].State.Name', '--output', 'text')
    return ([string]$r).Trim()
}

# Plan B: nombre sslip.io de la IP publica de la instancia (<ip-con-guiones>.sslip.io).
# Es la Elastic IP, fija entre stop/start; la instancia tiene que estar running para tener IP.
function Get-HostSslip([string]$InstanciaId) {
    $ip = ([string](Invoke-Aws -EnSeco '1.2.3.4' -Argumentos @(
                'ec2', 'describe-instances', '--instance-ids', $InstanciaId,
                '--query', 'Reservations[0].Instances[0].PublicIpAddress', '--output', 'text'))).Trim()
    if ($ip -notmatch '^\d+\.\d+\.\d+\.\d+$') { throw ('La instancia no tiene IP publica (esta prendida?): "' + $ip + '"') }
    return (($ip -replace '\.', '-') + '.sslip.io')
}

# Devuelve @{Id; Dominio} de la distribucion cuyo comment es
# "<proyecto>: dashboard + proxy a la API" (frontend.tf), o $null si no existe.
# Plan B: la cuenta no tiene CloudFront habilitado y list-distributions puede fallar
# (cuenta sin verificar / sin permiso). Eso equivale a "no hay distribucion": se avisa y
# se devuelve $null en vez de abortar estado.ps1 y desplegar_frontend.ps1.
function Get-Distribucion {
    $comment = $Proyecto + ': dashboard + proxy a la API'
    try {
        $r = Invoke-Aws -EnSeco "<DISTRIBUTION_ID>`t<DOMINIO>.cloudfront.net" -Argumentos @(
            'cloudfront', 'list-distributions',
            '--query', ("DistributionList.Items[?Comment=='" + $comment + "'].[Id,DomainName]"),
            '--output', 'text')
    }
    catch {
        Escribir-Aviso ('No se pudo consultar CloudFront (se asume que no hay distribucion): ' + $_.Exception.Message)
        return $null
    }
    $texto = ([string]$r).Trim()
    if ($texto -eq '' -or $texto -eq 'None') { return $null }
    $campos = @($texto -split '\s+' | Where-Object { $_ -ne '' })
    if ($campos.Count -lt 2) { return $null }
    return [pscustomobject]@{ Id = $campos[0]; Dominio = $campos[1] }
}

# Espera a que la instancia figure Online en SSM. Devuelve $true/$false.
function Esperar-SsmOnline {
    param([string]$InstanciaId, [int]$EsperaSegundos = 300)
    $limite = (Get-Date).AddSeconds($EsperaSegundos)
    while ($true) {
        $r = Invoke-Aws -EnSeco 'Online' -Argumentos @(
            'ssm', 'describe-instance-information',
            '--filters', ('Key=InstanceIds,Values=' + $InstanciaId),
            '--query', 'InstanceInformationList[0].PingStatus', '--output', 'text')
        if (([string]$r).Trim() -eq 'Online') { return $true }
        if ((Get-Date) -gt $limite) { return $false }
        Start-Sleep -Seconds 10
    }
}

# Corre comandos de shell en la instancia (AWS-RunShellScript) y espera el
# resultado. El JSON de --parameters va a un archivo temporal UTF-8 SIN BOM (el
# AWS CLI rechaza el BOM). Devuelve @{Estado; Codigo; Salida; Error}.
function Invoke-SsmComando {
    param(
        [Parameter(Mandatory = $true)][string]$InstanciaId,
        [Parameter(Mandatory = $true)][string[]]$Comandos,
        [string]$Comentario = 'pfi-ueba deploy',
        [int]$TimeoutEjecucionSeg = 3600,
        [int]$EsperaMaximaSeg = 3900
    )
    $json = (@{ commands = $Comandos; executionTimeout = @([string]$TimeoutEjecucionSeg) } | ConvertTo-Json -Compress)
    $tmp = [System.IO.Path]::GetTempFileName()
    [System.IO.File]::WriteAllText($tmp, $json, (New-Object System.Text.UTF8Encoding($false)))
    $uri = 'file://' + ($tmp -replace '\\', '/')
    try {
        if (Test-DryRun) {
            Write-Host '[DRY-RUN] comandos que se enviarian a la instancia:' -ForegroundColor DarkYellow
            foreach ($c in $Comandos) { Write-Host ('            ' + $c) -ForegroundColor DarkYellow }
        }
        $id = Invoke-Aws -EnSeco '<COMMAND_ID>' -Argumentos @(
            'ssm', 'send-command', '--instance-ids', $InstanciaId,
            '--document-name', 'AWS-RunShellScript', '--comment', $Comentario,
            '--timeout-seconds', '120', '--parameters', $uri,
            '--query', 'Command.CommandId', '--output', 'text')
    }
    finally {
        Remove-Item -Force -ErrorAction SilentlyContinue $tmp
    }
    if (Test-DryRun) {
        Invoke-Aws -Argumentos @('ssm', 'get-command-invocation', '--command-id', '<COMMAND_ID>', '--instance-id', $InstanciaId) | Out-Null
        return [pscustomobject]@{ Estado = 'DryRun'; Codigo = 0; Salida = ''; Error = '' }
    }
    $id = ([string]$id).Trim()
    $limite = (Get-Date).AddSeconds($EsperaMaximaSeg)
    Start-Sleep -Seconds 3
    while ($true) {
        $estado = ''
        try {
            $estado = ([string](Invoke-Aws -Argumentos @('ssm', 'get-command-invocation', '--command-id', $id, '--instance-id', $InstanciaId, '--query', 'Status', '--output', 'text'))).Trim()
        }
        catch {
            # Justo despues de send-command la invocacion puede no existir todavia.
            if ($_.Exception.Message -notmatch 'InvocationDoesNotExist') { throw }
        }
        if ($estado -ne '' -and $estado -notin @('Pending', 'InProgress', 'Delayed')) { break }
        if ((Get-Date) -gt $limite) { throw ('El comando SSM ' + $id + ' no termino en ' + $EsperaMaximaSeg + ' s.') }
        Start-Sleep -Seconds 5
    }
    $salida = Invoke-Aws -Argumentos @('ssm', 'get-command-invocation', '--command-id', $id, '--instance-id', $InstanciaId, '--query', 'StandardOutputContent', '--output', 'text')
    $errores = Invoke-Aws -Argumentos @('ssm', 'get-command-invocation', '--command-id', $id, '--instance-id', $InstanciaId, '--query', 'StandardErrorContent', '--output', 'text')
    $codigo = Invoke-Aws -Argumentos @('ssm', 'get-command-invocation', '--command-id', $id, '--instance-id', $InstanciaId, '--query', 'ResponseCode', '--output', 'text')
    return [pscustomobject]@{ Estado = $estado; Codigo = $codigo; Salida = [string]$salida; Error = [string]$errores }
}

# Aborta si en $Directorio hay archivos que nunca se deben subir: .env* (salvo
# .env.example, que es una plantilla) o *.tfstate*.
function Assert-ArchivosPermitidos {
    param([Parameter(Mandatory = $true)][string]$Directorio)
    $prohibidos = @(Get-ChildItem -Path $Directorio -Recurse -File -Force | Where-Object {
            ($_.Name -like '.env*' -and $_.Name -ne '.env.example') -or $_.Name -like '*.tfstate*'
        })
    if ($prohibidos.Count -gt 0) {
        $lista = ($prohibidos | ForEach-Object { $_.FullName.Substring($Directorio.Length).TrimStart('\', '/') }) -join ', '
        throw ('Hay archivos que no se pueden subir (.env* o *.tfstate*): ' + $lista)
    }
}

function Get-Sha256([string]$Ruta) {
    return (Get-FileHash -Algorithm SHA256 -LiteralPath $Ruta).Hash.ToLower()
}
