# X3 — RNF-02: consumo del agente (medición real)

Rama `analysis/rnf02-medicion`, 2026-10-08, 14:56:14–15:26:14 (30 min). Sin cambios a código de agente ni API. Método y script: `benchmark_rnf_pfi75.md` §RNF-02, `scripts/analysis/bench_rnf02_agente.py`. CSV crudo: `scripts/analysis/rnf02_agente.csv`.

## Condiciones (verificado)
- SO: Windows 11 Pro 10.0.26200 (`platform.platform()` reporta `Windows-10-10.0.26200`, build 26200 = Windows 11).
- CPU: AMD64 Family 25 Model 117, **16 núcleos lógicos** (8 físicos); 31.1 GB RAM; Python 3.11.9.
- API local: `python -m uvicorn app.scoring.main:app --host 127.0.0.1 --port 8001` (cwd `api/`), con `SCORING_FAKE_REDIS=1`, `SUPABASE_DB_URL=` (vacío), `SCORING_DISABLE_SCHEDULER=1`, `SCORING_DISABLE_TIME_WINDOW=1` y key efímera. `/health` antes de medir: `redis_modo: fake`, `postgres_configurado: false` (nada escrito en Upstash ni Supabase).
- Agente, **solo simulación de mitigaciones**:
  `python -m agent.main --dry-run-enforcement --api-url http://127.0.0.1:8001 --api-key <efímera> --log-file <scratchpad>/agent.log`.
  Log de arranque: `Agente PEP activo. uid=Santi-PC-User ... vigilando=(C:/PFI_DEMO/confidencial) dry_run=True`. Parámetros por defecto (polling ~1 s, sin hora ni país simulados).
- Proceso medido: PID del intérprete real (`Python311\python.exe -m agent.main ...`). `.venv\Scripts\python.exe` en Windows es un lanzador que crea ese proceso hijo; el lanzador no se midió (no ejecuta código del agente).
- Muestreo: `psutil` cada 5 s durante 1800 s; CPU = `cpu_percent / cpu_count()` (0–100 = % de la máquina entera); memoria = RSS.
- Durante la medición, el autor usó la PC normalmente (uso no controlado).

## Resultados
| métrica | media | p95 | máx |
|---|---|---|---|
| CPU (% de la máquina, 16 lógicos) | 0.09 | 0.14 | 0.16 |
| Memoria residente (MB) | 33.02 | 33.24 | 33.25 |
| hilos | 3.95 | 4 | 7 |

- Muestras: **360** (30 min × 12/min, ninguna perdida).
- p95 nearest-rank, igual que `resumen()` del script.
- Eventos enviados: **~112 durante la ventana medida** (126 en toda la vida del agente, 14:55:54–15:26:34), todos respondidos por la API con score (`-> score=` en el log), 0 warnings/errores. Mezcla: `app_enabled`/`app_disabled` (procesos abiertos y cerrados por el uso normal) y 1 `login_successful` al arrancar; **0 eventos `file_*`** (no se tocaron archivos en `C:\PFI_DEMO\confidencial`). Todas las decisiones fueron `accion_id=alertar` (no hubo mitigación ni siquiera simulada). La API terminó con `total_events=80` para el uid (consultado a ~15:18 h; la diferencia con los eventos del log no se investigó).

## Veredicto
| umbral | medido | resultado |
|---|---|---|
| CPU media ≤ 5 % de la máquina | 0.09 % | **cumple** |
| RSS ≤ 150 MB | máx 33.25 MB | **cumple** |

Con uso normal y polling de ~1 s, el agente ocupa menos de 0.2 % de la CPU de la máquina y ~33 MB estables (sin crecimiento en 30 min), con más de 50 veces de margen frente al umbral de CPU y unas 4,5 veces frente al de memoria.

## Limitaciones
- Mide solo el proceso del agente, no hijos ni el lanzador del venv ni la API.
- Carga baja: sin ráfagas de archivos ni enforcement real (dry-run, y todo fue `alertar`). Una ráfaga tipo `demo_exfil.py` o `max_events_per_minute` saturado no se midió; el p95/máx podría subir allí.
- Una sola máquina (16 lógicos): el % normalizado sería mayor en un equipo con menos núcleos (≈ ×4 con 4 lógicos, todavía < 1 %).
- Redis fake y API en loopback: no afectan el consumo del agente salvo por la latencia de respuesta HTTP.
