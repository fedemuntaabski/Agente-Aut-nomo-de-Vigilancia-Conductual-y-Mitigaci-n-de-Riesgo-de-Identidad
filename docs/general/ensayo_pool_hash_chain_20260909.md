# Ensayo de carga: pool Postgres (`pool_size=2, max_overflow=3`) vs. hash chain en `write_evento_crudo()`

**Fecha**: 2026-09-09. **Tipo de sesión**: medición pura — sin cambios de código. No se tocó
`history_store.py`, `pool_size`, `max_overflow` ni ningún parámetro de negocio. Ensayo corrido
íntegramente contra un Postgres y un Redis descartables, locales, nunca contra Supabase real.

## Contexto del hallazgo previo

`history_store.py:51-57` fija `pool_size=2, max_overflow=3` (máx. 5 conexiones simultáneas) desde
que Postgres solo se tocaba en escrituras raras (cierre de día, drift). Desde RF-19,
`write_evento_crudo()` corre **incondicionalmente en cada `POST /eventos`**, y desde la migración
`007` cada INSERT en `eventos_crudos` dispara un trigger `BEFORE INSERT`
(`pg_advisory_xact_lock(hashtext(uid))` + SELECT indexado + digest sha256) dentro de la misma
transacción. Faltaba el dato real de si esto convierte al pool de 5 conexiones en un cuello de
botella bajo la concurrencia real del proyecto (máximo ~2 hosts de agente).

## Metodología

**Entorno de prueba** (descartable, nunca producción):
- Postgres 16 en Docker (`docker run postgres:16`, puerto `5433`), migraciones `001`, `005` y `007`
  aplicadas manualmente vía `psql` (solo las necesarias: `eventos_crudos` es standalone, `001` se
  sumó porque `GET /health` también consulta `historial_scores`).
- Redis 7 en Docker (puerto `6380`), real (no el stand-in `SCORING_FAKE_REDIS=1`) para no falsear
  la latencia de `update_state()`.
- `iam_mock/` (`uvicorn main:app --port 8002`) corriendo — sin esto, cada evento paga el timeout de
  conexión de 1.0s a IAM (`IAM_TIMEOUT_SEC`, limitación ya documentada en CLAUDE.md, ajena a este
  ensayo) y contamina la medición de latencia con una constante que no tiene nada que ver con el pool.
- API (`uvicorn app.scoring.main:app --port 8001`, un solo proceso, sin `--workers` — así corre hoy)
  apuntada a ese Postgres/Redis vía `SUPABASE_DB_URL`/`REDIS_URL` seteadas en el entorno de la shell
  del ensayo (nunca se tocó `api/.env` real — `load_dotenv` no pisa variables ya seteadas en el
  proceso, confirmado en `main.py:29-32` antes de arrancar).

**Script 1** — `scripts/ensayo_trigger_hash_chain.py`: microbenchmark directo a Postgres (sin pasar
por la API), aísla el trigger del resto del pipeline y del RTT de red. Fase A con el trigger
deshabilitado (`ALTER TABLE ... DISABLE TRIGGER`), Fase B habilitado, 200 INSERTs cada una, mismo uid.

**Script 2** — `scripts/ensayo_carga_pool_hash_chain.py`: sigue el espíritu de
`scripts/ensayo_concurrencia_redis.py` (mismo `requests`+`ThreadPoolExecutor`, misma auth por
`X-API-Key`) pero con **uid distinto por request** (el lock del trigger es per-uid; compartir uid
mediría contención del lock, no del pool) y **latencia por request** capturada individualmente, no
solo el wall-clock agregado del script precedente. Sweep de concurrencia
`[1, 2, 3, 5, 8, 12, 20, 30, 50]` — el tope de 50 es ~25x la concurrencia real esperada del proyecto
(máximo 2 hosts, per CLAUDE.md sección auth-por-agente), deliberadamente sin ir más alto: no hay
justificación para simular una escala que el proyecto nunca va a alcanzar.

Señal de saturación usada: **no el status HTTP**. `write_evento_crudo()` traga excepciones
(`history_store.py:411-425`) — si el pool se agota, el request no falla, el worker HTTP queda
bloqueado hasta el `pool_timeout` default de SQLAlchemy (30s, no overrideado) y el evento se procesa
igual sin persistir. La señal real es el contador `errores_postgres_total`, expuesto en `GET /health`
(`routes.py:581`), leído antes/después de cada nivel del sweep.

## Hallazgo 1.1 — overhead del trigger, aislado (Script 1)

200 INSERTs por fase, un solo hilo, contra Postgres local (sin RTT de red):

| Fase | mean | p50 | p95 | max |
|---|---|---|---|---|
| Trigger OFF | 0.405 ms | 0.391 ms | 0.468 ms | 1.767 ms |
| Trigger ON | 0.447 ms | 0.427 ms | 0.526 ms | 2.104 ms |
| **Overhead** | **+0.042 ms** | — | **+0.058 ms** | — |

El trigger (advisory lock + SELECT indexado + sha256) agrega **~0.04-0.06 ms por INSERT** —
insignificante frente a cualquier otro componente del pipeline (ver Hallazgo 2). El `007` no es el
problema.

## Hallazgo 2 — saturación del pool bajo `POST /eventos` real (Script 2)

Sweep completo, uid distinto por request, hash chain activo de punta a punta vía la API real:

| Concurrencia | ok/n | mean | p50 | p95 | max | Δ `errores_postgres_total` |
|---|---|---|---|---|---|---|
| 1 | 1/1 | 3119 ms | 3119 ms | 3119 ms | 3119 ms | 0 |
| 2 | 2/2 | 3108 ms | 3108 ms | 3099 ms | 3116 ms | 0 |
| 3 | 3/3 | 3097 ms | 3101 ms | 3101 ms | 3103 ms | 0 |
| 5 | 5/5 | 3144 ms | 3143 ms | 3143 ms | 3151 ms | 0 |
| 8 | 8/8 | 3155 ms | 3159 ms | 3169 ms | 3170 ms | 0 |
| 12 | 12/12 | 3203 ms | 3216 ms | 3217 ms | 3226 ms | 0 |
| 20 | 20/20 | 3268 ms | 3309 ms | 3337 ms | 3342 ms | 0 |
| 30 | 30/30 | 3335 ms | 3402 ms | 3445 ms | 3486 ms | 0 |
| 50 | 50/50 | 3579 ms | 3455 ms | 4279 ms | 4308 ms | 0 |

**`errores_postgres_total` no se movió en ningún nivel del sweep, incluido 50 concurrentes** — 25x
la concurrencia real esperada del proyecto. El pool de 5 conexiones nunca se agotó dentro del rango
probado.

**Por qué**: el hold-time real de una conexión Postgres por request es el de un solo INSERT — del
orden de ~0.4-0.5 ms (Hallazgo 1.1), no los ~3.1-4.3s que tarda el request completo. Ese tiempo
total está dominado por otros componentes del pipeline (inferencia IsoForest+LSTM, dos rondas
WATCH/MULTI/EXEC de Redis, la llamada a IAM) — no por Postgres. Con un hold-time de <1ms por
transacción, 5 conexiones alcanzan para sostener una demanda instantánea muchísimo mayor que 50
requests HTTP concurrentes, porque en cualquier instante dado casi ninguna de esas 50 está
efectivamente dentro de su INSERT.

El único crecimiento observado (p95 pasa de ~3.1s a ~4.3s entre nivel 1 y nivel 50, ~38%) es
consistente con contención de threadpool/GIL sobre la inferencia de los modelos bajo carga
concurrente — un proceso único sin `--workers`, como corre hoy — no con espera de conexión al pool
de Postgres (que el contador de errores descarta explícitamente).

**Nota de alcance**: la latencia base de ~3.1s por evento (incluso con concurrencia=1) es un dato
llamativo pero **fuera del alcance de este ensayo** — no es un efecto del pool ni del trigger
(ambos descartados por evidencia directa arriba). Si se quiere investigar, es un ensayo aparte sobre
el costo de inferencia IsoForest+LSTM/IAM, no sobre el pool de Postgres.

## Recomendación

**No hay evidencia para subir `pool_size`/`max_overflow` ahora.** El pool de 5 conexiones no mostró
ninguna señal de agotamiento ni siquiera a 25x la concurrencia real esperada del proyecto (2 hosts).
El margen actual alcanza sobradamente para la escala real. Mismo criterio de evidencia empírica ya
aplicado en el repo (ej. RMS de `personal_risk`, gap 5.A): sin dato que lo justifique, no se toca el
parámetro.

Si en el futuro el proyecto escalara a un volumen de agentes real order de magnitud mayor (no
previsto en el roadmap actual), este mismo par de scripts (`scripts/ensayo_trigger_hash_chain.py`,
`scripts/ensayo_carga_pool_hash_chain.py`) sirve para volver a medir antes de decidir.

## Reproducibilidad

```bash
# 1. Postgres y Redis descartables
docker run --rm -d --name pg-ensayo -e POSTGRES_PASSWORD=test -p 5433:5432 postgres:16
docker run --rm -d --name redis-ensayo -p 6380:6379 redis:7

# 2. Migraciones necesarias (001 solo por GET /health; 005+007 son las relevantes al ensayo)
docker exec -i pg-ensayo psql -U postgres -d postgres < api/app/scoring/sql/001_create_historial_scores.sql
docker exec -i pg-ensayo psql -U postgres -d postgres < api/app/scoring/sql/005_create_eventos_crudos.sql
docker exec -i pg-ensayo psql -U postgres -d postgres < api/app/scoring/sql/007_add_hash_chain_eventos_crudos.sql

# 3. IAM mock
(cd iam_mock && uvicorn main:app --port 8002 &)

# 4. API contra el entorno de prueba (nunca api/.env real)
export SUPABASE_DB_URL="postgresql://postgres:test@localhost:5433/postgres"
export REDIS_URL="redis://localhost:6380/0"
export SCORING_ADMIN_KEY="<key-local-de-prueba>"
(cd api && uvicorn app.scoring.main:app --port 8001 &)

# 5. Script 1 (mismo SUPABASE_DB_URL de arriba)
python scripts/ensayo_trigger_hash_chain.py --n 200

# 6. Script 2
SCORING_ADMIN_KEY=<key-local-de-prueba> python scripts/ensayo_carga_pool_hash_chain.py --niveles 1,2,3,5,8,12,20,30,50
```
