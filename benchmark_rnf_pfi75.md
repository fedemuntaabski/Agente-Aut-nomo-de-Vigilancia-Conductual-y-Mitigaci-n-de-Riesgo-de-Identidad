# Benchmark RNF-01 / RNF-02 (PFI 75)

Rama `analysis/benchmark-rnf-pfi75`. Sin cambios a código de producción; scripts nuevos en `scripts/analysis/`.

## Condiciones (verificado)
- Windows 10 Pro 10.0.19045, Intel64 Family 6 Model 165 (12 núcleos lógicos), 15.9 GB RAM, Python 3.12.3.
- API local `uvicorn app.scoring.main:app` en `127.0.0.1:8001`, lanzada por el propio script, con `SCORING_FAKE_REDIS=1`, `SCORING_DISABLE_TIME_WINDOW=1`, `SUPABASE_DB_URL=""`, `SCORING_DISABLE_SCHEDULER=1`, keys efímeras.
- `/health` durante la corrida: `redis_modo: fake`, `postgres_configurado: false` → nada escrito en Postgres/Supabase.
- Sin agente ni enforcement involucrado en RNF-01.

## RNF-01 — latencia de `POST /eventos`

### Método
`scripts/analysis/bench_rnf01_latencia.py`: 50 eventos de warmup (descartados) + 1000 medidos, HTTP real con `requests.Session`, `perf_counter` alrededor de cada POST (extremo a extremo del lado cliente). 5 uids `bench-0..4` en round-robin, semilla 42, mezcla de tipos del agente (`file_written` 40 %, `file_created` 20 %, `file_deleted` 8 %, `file_renamed` 7 %, `app_enabled`/`app_disabled` 8 % c/u, `public_share_accessed` 4 %, `login_successful` 3 %, `logout_occured` 2 %). Resultado crudo: `scripts/analysis/bench_rnf01_resultado.json`.

### Resultados (verificado, Redis fake, loopback)
| métrica | ms |
|---|---|
| media | 16.96 |
| p50 | 13.35 |
| p95 | 14.91 |
| p99 | 148.87 |
| máx | 880.26 |
| mín | 12.22 |
| errores | 0 / 1000 |
| throughput (secuencial) | 59 ev/s |

`/health/metrics` (latencia interna de `process_event`, **solo últimas 100 muestras**, deque `maxlen=100`): promedio 18.2 ms, p95 16.09 ms.

Corrida previa descartada del informe (misma config, primera vez tras arrancar): máx 4233 ms, p99 152 ms. El máx de ~4 s apareció en la primera corrida y bajó a ~0.9 s en la segunda.

### Umbral propuesto
**RNF-01: p95 ≤ 500 ms extremo a extremo en red local (loopback/LAN), con Redis en el mismo host; p99 ≤ 1 s.**
Justificación: el dashboard pollea cada 2 s (`POLL_INTERVAL_MS`) y el agente captura por polling a ~1 s, así que un evento procesado en <0.5 s no se acumula; el enforcement no espera IAM (`CLAUDE.md`, latencia IAM).
**Cumple**: p95 = 14.9 ms (≈33× de margen) y p99 = 148.9 ms, con Redis fake.

### Inferido (no medido directamente)
- Las latencias lentas (880, 177, 170, 169, 164 ms) caen en índices 195, 446–448, 948: coinciden con el cierre de un chunk de 50 eventos por uid, que dispara la inferencia del LSTM (≈ eventos 50, 100, 200 de cada uid). El máx de 4 s de la primera corrida es consistente con el costo de primera inferencia/compilación de TensorFlow. No se instrumentó para confirmarlo.
- Redis fake es in-memory: **no representa** a Upstash. Con Redis real se suma la latencia de red por cada operación WATCH/MULTI/EXEC; el p95 real puede ser bastante mayor y debe medirse. No se corrió (requiere `--redis-real`, solo si lo pasás vos).
- `errores_postgres_total: 2` en `/health` aparece con Postgres deliberadamente sin configurar; se asume que viene del arranque (bootstrap de métricas), no de eventos. No verificado.
- 5 uids y 1000 eventos secuenciales: no es carga concurrente. Con varios agentes simultáneos la latencia puede degradarse (modelos in-process, un solo worker).

### Limitación del script
`DELETE /usuarios/{uid}` llama a `delete_historial` (Postgres) y da 500 sin `SUPABASE_DB_URL`: el borrado de uids `bench-*` dio **0/5**. Con la API spawneada no queda residuo porque el Redis fake muere con el proceso (verificado: puerto 8001 libre al terminar). Con `--no-spawn` contra una API con Redis real y Postgres configurado, el DELETE sí funcionaría; no probado.

### Cómo repetir
```
python scripts/analysis/bench_rnf01_latencia.py --out scripts/analysis/bench_rnf01_resultado.json
# Redis real (solo si lo decidís vos): agregar --redis-real (usa REDIS_URL del .env)
```

## RNF-02 — consumo del agente

### Estado
Scripts listos (`scripts/analysis/bench_rnf02_agente.py`, compilado y con `--help`). **No se corrió medición**: el agente no estaba corriendo y no se lanzó. Sin resultados de RNF-02.

### Método
`psutil` cada 5 s sobre el proceso del agente: CPU % normalizado por núcleos lógicos (0–100 = % de la máquina), RSS en MB, cantidad de hilos. CSV incremental + resumen media/p95/máx (también con Ctrl+C). Mide solo el proceso, no hijos.

### Instrucciones para correrlo (30 min, uso normal)
1. Terminal A, desde la raíz del repo, con la API arriba:
   ```
   python -m agent.main --dry-run-enforcement
   ```
2. Usá la máquina normalmente (abrir/guardar archivos, apps vigiladas, navegador).
3. Terminal B:
   ```
   python scripts/analysis/bench_rnf02_agente.py --name agent.main --duration 1800 --csv scripts/analysis/rnf02_agente.csv
   ```
   Si hay más de un match por cmdline: `--pid <PID>` (`Get-CimInstance Win32_Process | ? CommandLine -match 'agent.main'`).
4. Prueba de humo de 60 s: mismo comando con `--duration 60`.
5. Pegá el resumen impreso (y el CSV) en este informe.

### Límites propuestos (inferido, sin medición de respaldo)
CPU media ≤ 5 % de la máquina, RSS ≤ 150 MB. Son puntos de partida a ajustar con la primera corrida real.
