<#
.SYNOPSIS
    "Ataque" simulado y benigno: alguien con la sesion de Lucia empaqueta archivos de prueba de "Sueldos 2026" y los
    "envia" (no sale nada de la PC). Lo lanza demo\atacar.ps1 en una ventana propia.

.DESCRIPTION
    El nombre lleva 'demo_exfil' a proposito: es el marcador de proceso del agente, asi que al llegar a 'critico'
    el agente termina ESTA ventana y deniega la carpeta (se ve en vivo).
    Cada ciclo hace lo que el agente puede ver: crear un .zip en la carpeta (file_created), agregarle datos
    (file_written), un proceso auxiliar de "subida" (app_enabled / app_disabled), renombrarlo a _enviado
    (file_renamed) y borrarlo (file_deleted). Desde el ciclo -VpnDesde la sesion sale por otro pais (override de
    pais del agente, simulacion declarada en DEMO.md).
    Las pausas (default 4 s) superan la latencia de la nube (~3 s por evento): el agente manda un evento a la vez.
#>
[CmdletBinding()]
param([int]$Ciclos = 3, [int]$VpnDesde = 2, [string]$Pais = 'RU', [double]$Pausa = 4, [double]$EsperaAlto = 10)

$ErrorActionPreference = 'Stop'
$Host.UI.RawUI.WindowTitle = 'Copiando archivos - Sueldos 2026'
$raiz = 'C:\Empresa'
$dir = Join-Path $raiz 'Administracion\Sueldos 2026'
$fuentes = @(Get-ChildItem -LiteralPath $dir -File | Where-Object { $_.Name -notlike 'envio_*' })
if ($fuentes.Count -eq 0) { Write-Host 'No hay archivos en Sueldos 2026: correr demo\preparar_estado.ps1' -ForegroundColor Red; exit 1 }

function Paso([string]$Texto, [string]$Color = 'Gray') {
    Write-Host ('  ' + (Get-Date -Format 'HH:mm:ss') + '  ' + $Texto) -ForegroundColor $Color
}

Write-Host ''
Write-Host '  Sesion: lucia.fernandez   Carpeta: \\Administracion\Sueldos 2026' -ForegroundColor Yellow
Write-Host ''
try {
    for ($i = 1; $i -le $Ciclos; $i++) {
        if ($i -eq $VpnDesde) {
            [IO.File]::WriteAllText((Join-Path $raiz 'country_override.txt'), $Pais)
            [IO.File]::WriteAllText((Join-Path $raiz 'islocalip_override.txt'), 'false')
            Paso ('Conectando con servidor externo (' + $Pais + ')...') 'Red'
            Start-Sleep -Seconds $Pausa
        }
        $fuente = $fuentes[($i - 1) % $fuentes.Count]
        $zip = Join-Path $dir ('envio_parte0' + $i + '.zip')
        Paso ('Empaquetando "' + $fuente.Name + '"')
        Copy-Item -LiteralPath $fuente.FullName -Destination $zip -Force
        Start-Sleep -Seconds $Pausa
        Paso 'Agregando mas registros al paquete'
        Add-Content -LiteralPath $zip -Value ('registro ' * 400)
        Start-Sleep -Seconds $Pausa
        Paso 'Subiendo paquete...'
        Start-Process -FilePath powershell.exe -ArgumentList '-NoProfile', '-Command', 'Start-Sleep -Seconds 6' -WindowStyle Hidden -Wait
        Start-Sleep -Seconds $Pausa
        Paso 'Marcando como enviado'
        $enviado = $zip -replace '\.zip$', '_enviado.zip'
        Move-Item -LiteralPath $zip -Destination $enviado -Force
        Start-Sleep -Seconds $Pausa
        if ($i -eq $VpnDesde) { Start-Sleep -Seconds $EsperaAlto }  # deja ver el salto de nivel antes del siguiente
        Paso 'Borrando rastros'
        Remove-Item -LiteralPath $enviado -Force
        Start-Sleep -Seconds $Pausa
    }
    Paso 'Copia terminada: el agente no intervino' 'Yellow'
}
catch [System.UnauthorizedAccessException], [System.IO.IOException] {
    Paso 'ACCESO DENEGADO: la carpeta fue bloqueada' 'Red'
}
catch {
    if ($_.Exception.Message -match 'denegado|denied') { Paso 'ACCESO DENEGADO: la carpeta fue bloqueada' 'Red' } else { throw }
}
Start-Sleep -Seconds 30
