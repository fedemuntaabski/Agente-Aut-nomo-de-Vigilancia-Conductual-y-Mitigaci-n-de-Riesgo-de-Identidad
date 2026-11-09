<#
.SYNOPSIS
    Deja la demo del video 3 lista para grabar: config, carpetas, usuarios sembrados, Keycloak y key del agente.

.DESCRIPTION
    Idempotente: se puede correr las veces que haga falta. Pasos:
      1. /health/ready en 200.
      2. Config runtime al default documentado (umbrales 40/70/90, acciones, reentrenamiento manual) y
         notificacion por correo solo en 'critico'. No toca codigo ni parametros del modelo.
      3. Carpetas y archivos ficticios en C:\Empresa (Proveedores y Sueldos 2026), sin denegaciones ni overrides.
      4. Saca de la lista del panel los uids que no son del elenco (POST /reset: su historial queda en Postgres).
      5. Siembra a Lucia y a 6 companeros con historia normal (demo\sembrar.py): todos en 'bajo', fuera de aprendizaje.
      6. Lucia en Keycloak: existe, sin nivel de riesgo, sin OTP, sin sesiones.
      Las keys de agente del elenco viven en Parameter Store (las crea con manage_agent_key.py si faltan).

.PARAMETER SoloLucia
    Entre tomas: re-siembra solo a Lucia (y un latido a los companeros). ~3-4 min.
.PARAMETER ApiUrlLocal
    Plan B: API local (ej. http://127.0.0.1:8001). Saltea Keycloak y Parameter Store.
#>
[CmdletBinding()]
param([switch]$SoloLucia, [string]$ApiUrlLocal = '')

. "$PSScriptRoot\_demo.ps1"
$t0 = Get-Date
Escribir-Titulo 'Preparar estado de la demo (video 3)'
Inicializar-Demo -ApiUrlLocal $ApiUrlLocal
Escribir-Info ('API: ' + $script:ApiUrl)

# 1. Salud ---------------------------------------------------------------------------------------
try { $salud = Invoke-WebRequest -Uri ($script:ApiUrl + '/health/ready') -UseBasicParsing -TimeoutSec 20 }
catch { Fallar ('/health/ready no responde: ' + $_.Exception.Message) }
if ($salud.StatusCode -ne 200) { Fallar ('/health/ready devolvio ' + $salud.StatusCode) }
Escribir-Ok '/health/ready 200'

# 2. Config runtime -------------------------------------------------------------------------------
$umbralesDefault = [ordered]@{ bajo = @(0.0, 40.0); medio = @(40.0, 70.0); alto = @(70.0, 90.0); critico = @(90.0, 100.0001) }
$u = Invoke-Api GET '/config/umbrales'
$igual = ($u.medio[0] -eq 40 -and $u.alto[0] -eq 70 -and $u.critico[0] -eq 90 -and @($u.PSObject.Properties).Count -eq 4)
if (-not $igual) {
    Invoke-Api PUT '/config/umbrales' $umbralesDefault | Out-Null
    Escribir-Ok ('Umbrales vueltos al default 40/70/90 (estaban: ' + ($u | ConvertTo-Json -Compress) + ')')
} else { Escribir-Ok 'Umbrales 40/70/90 (default)' }

$accionesDefault = [ordered]@{ bajo = 'alertar'; medio = 'alertar'; alto = 'alertar'; critico = 'terminar_y_denegar' }
$a = Invoke-Api GET '/config/acciones'
if ($a.critico -ne 'terminar_y_denegar' -or $a.alto -ne 'alertar' -or $a.medio -ne 'alertar' -or $a.bajo -ne 'alertar') {
    Invoke-Api PUT '/config/acciones' $accionesDefault | Out-Null
    Escribir-Ok 'Acciones vueltas al default (critico = terminar_y_denegar)'
} else { Escribir-Ok 'Acciones: critico = terminar_y_denegar, resto alertar' }

$n = Invoke-Api GET '/config/notificaciones'
$quiero = [ordered]@{ bajo = $false; medio = $false; alto = $false; critico = $true }
if (-not $n.notif_niveles.critico -or $n.notif_niveles.alto -or $n.notif_niveles.medio -or $n.notif_niveles.bajo) {
    Invoke-Api PUT '/config/notificaciones' ([ordered]@{ emails_admin = @($n.emails_admin); notif_niveles = $quiero }) | Out-Null
}
Escribir-Ok ('Correo solo en critico, a: ' + (@($n.emails_admin) -join ', '))

$r = Invoke-Api GET '/config/reentrenamiento'
if ($r.reentrenamiento_automatico) { Escribir-Aviso 'reentrenamiento_automatico=True: apagarlo desde el panel antes de grabar.' }
else { Escribir-Ok 'Reentrenamiento manual' }

# 3. Carpetas y archivos ficticios -------------------------------------------------------------------
foreach ($c in @($script:CarpetaProveedores, $script:CarpetaSueldos)) {
    if (-not (Test-Path -LiteralPath $c)) { New-Item -ItemType Directory -Path $c -Force | Out-Null }
}
try { Get-ChildItem -LiteralPath $script:CarpetaSueldos -ErrorAction Stop | Out-Null }
catch { Fallar ('Sin acceso a "' + $script:CarpetaSueldos + '": quedo denegada de una toma anterior. Correr .\demo\revertir.ps1') }
foreach ($f in @('country_override.txt', 'islocalip_override.txt')) {
    $ruta = Join-Path $script:DemoRoot $f
    if (Test-Path -LiteralPath $ruta) { Remove-Item -LiteralPath $ruta -Force; Escribir-Ok ('Override borrado: ' + $f) }
}
Get-ChildItem -LiteralPath $script:CarpetaSueldos -Filter 'envio_*' -ErrorAction SilentlyContinue | Remove-Item -Force
$sueldos = @{
    'Liquidacion sueldos octubre 2026.csv' = "Legajo;Apellido y nombre;Basico;Neto`r`n1001;Empleado Ficticio Uno;850000;702000`r`n1002;Empleado Ficticio Dos;910000;751000"
    'Aumentos 2027 (borrador).txt'         = 'BORRADOR - datos ficticios para la demo de UMBRAL'
    'Legajos personal.csv'                 = "Legajo;CUIL;Ingreso`r`n1001;20-00000001-0;2019-03-01`r`n1002;27-00000002-0;2021-07-15"
}
foreach ($k in $sueldos.Keys) {
    $ruta = Join-Path $script:CarpetaSueldos $k
    if (-not (Test-Path -LiteralPath $ruta)) { [IO.File]::WriteAllText($ruta, $sueldos[$k]) }
}
$pagos = Join-Path $script:CarpetaProveedores 'Pagos noviembre.csv'
if (-not (Test-Path -LiteralPath $pagos)) {
    [IO.File]::WriteAllText($pagos, "Proveedor;Factura;Importe`r`nLibreria El Centro;A-0001-00012345;48500`r`nTransporte Sur;A-0003-00000877;132000`r`n")
}
Escribir-Ok ('Carpetas listas en ' + $script:DemoRoot + ' (sin overrides de pais)')

# 4-5. Usuarios ----------------------------------------------------------------------------------------
if (-not $script:Local) {
    $keys = Get-KeysDemo -Crear
    if (-not $keys.ContainsKey($script:Uid)) { Fallar 'No hay key de agente para Lucia.' }
    Escribir-Ok ('Keys de agente del elenco en ' + $script:ParamAgentKeys)
}
Push-Location (Get-RaizRepo)
try {
    & $script:Python demo\sembrar.py limpiar --api-url $script:ApiUrl
    if ($LASTEXITCODE -ne 0) { Fallar 'sembrar.py limpiar fallo' }
    $modo = 'todo'; if ($SoloLucia) { $modo = 'lucia' }
    Escribir-Info ('Sembrando (' + $modo + '); con ~3 s por evento en la nube tarda 3-4 min...')
    & $script:Python demo\sembrar.py $modo --api-url $script:ApiUrl
    if ($LASTEXITCODE -ne 0) { Fallar 'La siembra no dejo a todos en bajo (ver arriba).' }
    if ($SoloLucia) { & $script:Python demo\sembrar.py latido --api-url $script:ApiUrl }
}
finally { Pop-Location }

# 6. Keycloak --------------------------------------------------------------------------
if (-not $script:Local) {
    $kc = Invoke-KeycloakLucia 'asegurar'
    if ($kc) { Escribir-Ok ('Keycloak: ' + ($kc -split "`n" | Select-Object -Last 1)) } else { Escribir-Aviso 'Keycloak no quedo listo: mostrar la demo sin ese tramo.' }
}

$lista = (Invoke-Api GET '/usuarios?limit=200').items
Escribir-Titulo 'Panel'
foreach ($x in $lista) { Escribir-Info (('{0,-18} {1,-8} {2,5:N1}  eventos={3}' -f $x.uid, $x.nivel_sugerido, $x.risk_score_hibrido, $x.total_events)) }
$malos = @($lista | Where-Object { $_.nivel_sugerido -ne 'bajo' })
if ($malos.Count -gt 0) { Fallar ('Usuarios fuera de bajo: ' + (($malos | ForEach-Object { $_.uid }) -join ', ')) }
Escribir-Ok ('Todo en bajo. Preparacion en ' + [int]((Get-Date) - $t0).TotalSeconds + ' s.')
Escribir-Info 'Siguiente: .\demo\iniciar_agente.ps1 (en su propia ventana) y .\demo\verificar.ps1'
Escribir-Aviso 'Grabar dentro de los 15 min (despues el panel marca "sin reportar"; .\demo\verificar.ps1 -Latido lo renueva).'
