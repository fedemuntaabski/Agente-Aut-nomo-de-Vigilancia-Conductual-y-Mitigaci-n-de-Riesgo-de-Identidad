<#
.SYNOPSIS
    Ensayo cronometrado de la demo completa, siguiendo la linea de tiempo de demo\guion_demo.md, y registro de
    resultados en demo\registros\ensayos.csv. Requiere el agente corriendo (demo\iniciar_agente.ps1) y el estado
    preparado (preparar_estado / reset_toma).

.DESCRIPTION
    t=0:00 panel | 0:25 trabajo normal (Bloc de notas sobre Pagos noviembre.csv, guarda, cierra) | 1:05 ataque
    (atacar.ps1) | espera critico + confirmacion del agente | 3:50 revertir.ps1 | fin 4:15.
    Mide, desde el inicio del ataque: primer medio, alto, critico y la confirmacion 'ejecutado' del agente; si la
    ventana del ataque desaparecio y si la carpeta quedo denegada; si la reversion la devolvio.
    -Rapido saltea las esperas de narracion (solo para depurar, no cuenta como ensayo).
#>
[CmdletBinding()]
param([switch]$Rapido, [string]$Nota = '')

. "$PSScriptRoot\_demo.ps1"
[Threading.Thread]::CurrentThread.CurrentCulture = 'en-US'  # CSV con punto decimal
Inicializar-Demo
$t0 = Get-Date
function T { return ((Get-Date) - $t0).TotalSeconds }
function Hasta([double]$Seg) { if (-not $Rapido) { while ((T) -lt $Seg) { Sondear; Start-Sleep -Milliseconds 700 } } }
$hitos = [ordered]@{}
$script:inicioAtaque = $null
$script:ultimoNivel = ''
function Sondear {
    try { $s = Get-EstadoLucia } catch { return }
    $nivel = [string]$s.nivel_sugerido
    if ($nivel -ne $script:ultimoNivel) {
        Write-Host (('  t={0,6:N1}s  {1,-8} score={2,5:N1}  accion={3}' -f (T), $nivel, [double]$s.risk_score_hibrido, $s.accion_id))
        $script:ultimoNivel = $nivel
    }
    if ($script:inicioAtaque) {
        $ta = ((Get-Date) - $script:inicioAtaque).TotalSeconds
        if (-not $hitos.Contains($nivel)) { $hitos[$nivel] = [math]::Round($ta, 1) }
        if ($s.last_confirmacion_estado -eq 'ejecutado' -and $s.last_confirmacion_accion_id -eq 'terminar_y_denegar' -and -not $hitos.Contains('confirmado')) {
            $hitos['confirmado'] = [math]::Round($ta, 1)
            Write-Host ('  t={0,6:N1}s  agente confirma terminar_y_denegar: {1}' -f (T), (@($s.last_confirmacion_detalle) -join '; ')) -ForegroundColor Red
        }
    }
}

Escribir-Titulo 'Ensayo completo cronometrado'
$antes = Get-EstadoLucia
if ($antes.nivel_sugerido -ne 'bajo') { Fallar ('Lucia arranca en ' + $antes.nivel_sugerido + ': correr .\demo\reset_toma.ps1') }
$kcAntes = Invoke-KeycloakLucia 'sesion'  # sesion abierta de Lucia, como si estuviera logueada
Write-Host ('  Keycloak antes: ' + ($kcAntes -split "`n" | Select-Object -Last 1))
$t0 = Get-Date
Sondear
Hasta 25
Write-Host ('  t={0,6:N1}s  trabajo normal: Bloc de notas sobre Pagos noviembre.csv' -f (T))
$pagos = Join-Path $script:CarpetaProveedores 'Pagos noviembre.csv'
$np = Start-Process notepad.exe -ArgumentList ('"' + $pagos + '"') -PassThru
Hasta 40
Add-Content -LiteralPath $pagos -Value ('Papelera Norte;B-0002-000' + (Get-Random -Minimum 10000 -Maximum 99999) + ';' + (Get-Random -Minimum 9000 -Maximum 60000))
Hasta 55
Stop-Process -Id $np.Id -ErrorAction SilentlyContinue
Hasta 65

$nivelNormal = (Get-EstadoLucia).nivel_sugerido
Write-Host ('  t={0,6:N1}s  ATAQUE (nivel antes: {1})' -f (T), $nivelNormal) -ForegroundColor Yellow
$script:inicioAtaque = Get-Date
& (Join-Path $PSScriptRoot 'atacar.ps1') | Out-Null
$ventanaAtaque = $null
Start-Sleep -Seconds 2
$ventanaAtaque = Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" | Where-Object { $_.CommandLine -match ('demo_ex' + 'fil') } | Select-Object -First 1
$limite = (Get-Date).AddSeconds(150)
while (-not $hitos.Contains('confirmado') -and (Get-Date) -lt $limite) { Sondear; Start-Sleep -Milliseconds 700 }
Start-Sleep -Seconds 2
$ventanaCerrada = $ventanaAtaque -and -not (Get-Process -Id $ventanaAtaque.ProcessId -ErrorAction SilentlyContinue)
$denegada = $false; try { Get-ChildItem -LiteralPath $script:CarpetaSueldos -ErrorAction Stop | Out-Null } catch { $denegada = $true }
Write-Host ('  t={0,6:N1}s  ventana del ataque cerrada por el agente: {1}; carpeta denegada: {2}' -f (T), $ventanaCerrada, $denegada)
$kc = Invoke-KeycloakLucia 'estado'
Write-Host ('  Keycloak despues: ' + ($kc -split "`n" | Select-Object -Last 1))
$kcJ = ($kc -split "`n" | Select-Object -Last 1) | ConvertFrom-Json
$sesionCerrada = ($kcJ.sesiones -eq 0 -and @($kcJ.ueba_risk_level)[0] -in @('alto', 'critico'))

Hasta 230
Write-Host ('  t={0,6:N1}s  REVERSION' -f (T)) -ForegroundColor Cyan
& (Join-Path $PSScriptRoot 'revertir.ps1') | Out-Null
$revertida = $true; try { Get-ChildItem -LiteralPath $script:CarpetaSueldos -ErrorAction Stop | Out-Null } catch { $revertida = $false }
$tRevert = T
Hasta 255
$total = T

$ok = $hitos.Contains('alto') -or $hitos.Contains('critico')
$ok = $ok -and $hitos.Contains('critico') -and $hitos.Contains('confirmado') -and $ventanaCerrada -and $denegada -and $revertida -and $nivelNormal -eq 'bajo'
$fila = @((Get-Date).ToString('s'), [math]::Round($total, 1), $nivelNormal, $hitos['medio'], $hitos['alto'], $hitos['critico'],
    $hitos['confirmado'], $ventanaCerrada, $denegada, $sesionCerrada, [math]::Round($tRevert, 1), $revertida, $(if ($ok) { 'OK' } else { 'FALLA' }), ($Nota -replace ',', ';')) -join ','
$csv = Join-Path $PSScriptRoot 'registros\ensayos.csv'
if (-not (Test-Path $csv)) { Set-Content $csv 'fecha,total_s,nivel_tras_normal,t_medio,t_alto,t_critico,t_confirmado,ventana_cerrada,carpeta_denegada,keycloak_sesion_cerrada,t_reversion,revertida,resultado,nota' }
if (-not $Rapido) { Add-Content $csv $fila }
Write-Host ''
Write-Host ('  Tiempos desde el inicio del ataque (s): ' + (($hitos.GetEnumerator() | ForEach-Object { $_.Key + '=' + $_.Value }) -join '  '))
Write-Host ('  Duracion total: {0:N0} s  Resultado: {1}' -f $total, $(if ($ok) { 'OK' } else { 'FALLA' }))
if (-not $ok) { exit 1 }
