# Comandos — corrida completa gap_5a_replay.py (908 uids, 8.49M eventos)

Runbook operativo para lanzar/monitorear/cortar/retomar la corrida completa de
`scripts/analysis/gap_5a_replay.py` con checkpointing (agregado en la sesión 2026-09-04, ver
memoria `gap5a-replay-checkpointing-20260904`). Correr todo desde la raíz del repo, PowerShell.

## 1. Lanzar (background)

```powershell
Start-Process -FilePath ".\.venv\Scripts\python.exe" `
  -ArgumentList "scripts\analysis\gap_5a_replay.py","--checkpoint-dir","scripts\analysis\gap_5a_checkpoint" `
  -RedirectStandardOutput "scripts\analysis\gap_5a_full_run.log" `
  -RedirectStandardError "scripts\analysis\gap_5a_full_run_err.log" `
  -NoNewWindow -PassThru
```

Sin `--uids`/`--limit-uids` → corre los 908 uids completos. Checkpoint queda en
`scripts\analysis\gap_5a_checkpoint\` (gitignored).

## 2. Encontrar el PID real

El `.venv\Scripts\python.exe` en Windows es un venvlauncher que spawnea un proceso hijo real — el
PID que devuelve `Start-Process` (o cualquier `$PID`) casi nunca es el que hay que matar. Resolver
siempre así:

```powershell
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'gap_5a_replay' } |
  Select-Object ProcessId,ParentProcessId,CommandLine
```

Va a aparecer un proceso `.venv\Scripts\python.exe` (padre) y otro `...\PythonXXX\python.exe`
(hijo, el que realmente hace el trabajo).

## 3. Monitorear progreso

```powershell
Get-Content scripts\analysis\gap_5a_full_run.log -Tail 20 -Wait
```

Imprime cada 50 uids procesados (recalculados o recargados de checkpoint), con tiempo transcurrido
y cantidad de chunks LSTM juntados hasta el momento.

Contar uids ya completados en cualquier momento (sin depender del log, más confiable):

```powershell
(Get-ChildItem scripts\analysis\gap_5a_checkpoint\*.pkl).Count
```

(De 908 totales.)

## 4. Cortar (apagado, suspensión, o kill manual)

Con los PIDs reales del paso 2 (puede haber 1 o 2, matar todos los que matcheen):

```powershell
Stop-Process -Id <PID1>,<PID2> -Force
```

Confirmar que no quedó nada vivo:

```powershell
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'gap_5a_replay' }
```

(Sin salida = todo muerto.) Cortar es seguro en cualquier momento — el uid que estaba a mitad de
procesar en ese instante no queda persistido (nunca corrompe el checkpoint), simplemente se
recalcula en el próximo arranque.

## 5. Retomar tras un corte

**No hace falta ningún comando especial ni flag distinto.** Relanzar exactamente el mismo comando
del paso 1 (mismo `--checkpoint-dir`, sin `--uids`/`--limit-uids` agregados ni sacados). El script
al arrancar:

1. Lee `scripts\analysis\gap_5a_checkpoint\meta.json`, valida que la firma coincide con esta
   corrida (misma lista/orden de 908 uids) — si no coincide, aborta con error explícito en vez de
   mezclar datos de corridas distintas.
2. Para cada uid: si ya tiene `.pkl` en el checkpoint, lo recarga de disco (no lo recalcula); si
   no, lo procesa de cero y lo persiste antes de seguir.
3. Genera los 3 parquets finales recién al terminar el último uid — quedan **bit-idénticos** a los
   de una corrida ininterrumpida (verificado empíricamente en la sesión 2026-09-04 sobre un subset
   de 3 uids: `DataFrame.equals() == True` en los tres parquets, no solo tolerancia).

Si por error se borra o mueve algún `data/processed/clean_valid_*.parquet` entre cortes, la firma
del checkpoint no matchea más y el script aborta al arrancar — no tocar esos archivos mientras dure
la corrida.

## 6. Al terminar

3 parquets en `scripts\analysis\` (gitignored):
- `replay_events_full.parquet`
- `replay_days_classified.parquet`
- `replay_diluidos_clasificados.parquet`

Más el print final del script con el desglose Categoría A / Categoría B (queda también en
`gap_5a_full_run.log`).

## Estado al cierre de la sesión 2026-09-04

Corrida completa lanzada y corriendo (checkpoint ya con progreso real, no es la corrida de prueba
de 3 uids — esa se limpió). Verificar estado actual con el comando del paso 3 antes de asumir que
sigue viva o que ya terminó.
