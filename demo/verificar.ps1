<#
.SYNOPSIS
    Checklist previo a grabar (solo lectura, salvo el evento de prueba y el -Latido). Sale con 1 si algo falla.

.DESCRIPTION
    - /health/ready 200 y Redis/Postgres OK.
    - Un evento de prueba de punta a punta (uid aparte "prueba.conexion", con su key de agente; se borra despues).
    - Umbrales 40/70/90, critico = terminar_y_denegar, correo en critico, reentrenamiento manual.
    - Panel: todos en bajo, ninguno "sin reportar"; Lucia fuera de aprendizaje.
    - Agente corriendo en esta PC y "Sueldos 2026" accesible, sin pais simulado.
    - Keycloak: Lucia sin nivel de riesgo ni OTP.
.PARAMETER MostrarPassword
    Imprime la contrasena de Lucia en Keycloak (vive en /etc/scoring/keycloak.env de la EC2, no en el repo).
.PARAMETER Latido
    Antes de verificar, manda un evento a cada companero (renueva el "sin reportar" de 15 min).
#>
[CmdletBinding()]
param([switch]$Latido, [switch]$MostrarPassword, [string]$ApiUrlLocal = '')

. "$PSScriptRoot\_demo.ps1"
$fallas = 0
function Chequeo([bool]$Ok, [string]$Texto) {
    if ($Ok) { Escribir-Ok $Texto } else { Escribir-Error $Texto; $script:fallas++ }
}
Escribir-Titulo 'Checklist previo a grabar'
Inicializar-Demo -ApiUrlLocal $ApiUrlLocal
if (-not $script:Local) { Get-KeysDemo -Crear | Out-Null }

try { $h = Invoke-RestMethod -Uri ($script:ApiUrl + '/health') -TimeoutSec 20; $ready = (Invoke-WebRequest -Uri ($script:ApiUrl + '/health/ready') -UseBasicParsing -TimeoutSec 20).StatusCode }
catch { Fallar ('API no responde: ' + $_.Exception.Message) }
Chequeo ($ready -eq 200) '/health/ready 200'
Chequeo ($h.redis_ok -and $h.postgres_ok) ('Redis ' + $h.redis_modo + ' y Postgres OK')

Push-Location (Get-RaizRepo)
try {
    if ($Latido) { & $script:Python demo\sembrar.py latido --api-url $script:ApiUrl }
    if (-not $script:Local) {
        & $script:Python demo\sembrar.py prueba --api-url $script:ApiUrl
        Chequeo ($LASTEXITCODE -eq 0) 'Evento de prueba de punta a punta'
    }
}
finally { Pop-Location }

$u = Invoke-Api GET '/config/umbrales'
Chequeo ($u.medio[0] -eq 40 -and $u.alto[0] -eq 70 -and $u.critico[0] -eq 90) 'Umbrales 40 / 70 / 90'
$a = Invoke-Api GET '/config/acciones'
Chequeo ($a.critico -eq 'terminar_y_denegar') 'critico = terminar_y_denegar'
$n = Invoke-Api GET '/config/notificaciones'
Chequeo ([bool]$n.notif_niveles.critico) ('Correo en critico a ' + (@($n.emails_admin) -join ', '))

$lista = @((Invoke-Api GET '/usuarios?limit=200').items)
$noBajo = @($lista | Where-Object { $_.nivel_sugerido -ne 'bajo' } | ForEach-Object { $_.uid + '=' + $_.nivel_sugerido })
$sinRep = @($lista | Where-Object { $_.sin_reportar } | ForEach-Object { $_.uid })
Chequeo ($noBajo.Count -eq 0 -and $lista.Count -ge 7) ('Panel: ' + $lista.Count + ' usuarios en bajo ' + ($noBajo -join ' '))
Chequeo ($sinRep.Count -eq 0) ('Nadie "sin reportar" ' + ($sinRep -join ' ') + ' (si falla: -Latido)')
$l = $lista | Where-Object { $_.uid -eq $script:Uid }
Chequeo ($l -and -not $l.en_aprendizaje) ('Lucia fuera de aprendizaje (' + $l.total_events + ' eventos)')

$agente = Get-CimInstance Win32_Process -Filter "Name like 'python%'" | Where-Object { $_.CommandLine -match 'agent\.main' -and $_.CommandLine -notmatch '--revert' }
Chequeo ([bool]$agente) 'Agente corriendo en esta PC'
$acceso = $true; try { Get-ChildItem -LiteralPath $script:CarpetaSueldos -ErrorAction Stop | Out-Null } catch { $acceso = $false }
Chequeo $acceso '"Sueldos 2026" accesible'
Chequeo (-not (Test-Path (Join-Path $script:DemoRoot 'country_override.txt'))) 'Sin pais simulado activo'

if (-not $script:Local) {
    $kc = Invoke-KeycloakLucia 'estado'
    $j = $null; if ($kc) { $j = ($kc -split "`n" | Select-Object -Last 1) | ConvertFrom-Json }
    Chequeo ($j -and (-not $j.ueba_risk_level -or @($j.ueba_risk_level)[0] -eq 'bajo') -and ($j.credenciales -notcontains 'otp')) ('Keycloak: ' + ($kc -split "`n" | Select-Object -Last 1))
}
if ($MostrarPassword -and -not $script:Local) { Escribir-Info ('Contrasena de Lucia en Keycloak: ' + (Get-PasswordLucia)) }
Write-Host ''
if ($fallas -gt 0) { Escribir-Error ($fallas.ToString() + ' chequeo(s) fallaron.'); exit 1 }
Escribir-Ok 'Todo listo para grabar.'
Escribir-Info ('Dashboard: ' + $script:DashboardUrl + '   Keycloak de Lucia: ' + $script:DashboardUrl + '/auth/realms/ueba-demo/account')
