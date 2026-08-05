# Estado real de las dependencias Redis (Upstash) y Postgres (Supabase) — 2026-08-04

Auditoría con evidencia de código (`archivo:línea`) y verificación de conexión real, no solo
lectura de código. Reemplaza cualquier suposición de `README.md` sobre estas dos dependencias
por el estado confirmado hoy.

## 0. Actualización 2026-08-04 (sesión tarde) — migración a Upstash real completada

La afirmación de §1 de que `REDIS_URL` era placeholder quedó **desactualizada** (era correcta
cuando se escribió, ~1h antes de esta migración): entre esa auditoría y esta sesión, `.env:29`
pasó a tener una URL Upstash TLS real (`rediss://default:...@caring-caiman-181890.upstash.io:6379`),
mientras que `UPSTASH_REDIS_REST_URL`/`UPSTASH_REDIS_REST_TOKEN` siguen siendo placeholders (no
se usan en código, ver §1 abajo — irrelevante, `redis_state.py` solo lee `REDIS_URL`).

Pasos ejecutados esta sesión:

1. Verificado que `REDIS_URL` está viva: `redis.Redis.from_url(...).ping()` → `True`, más un
   `set`/`get` real, antes de tocar nada — no hizo falta crear cuenta Upstash nueva.
2. `.env:52` `SCORING_FAKE_REDIS=1` → `0`. API reiniciada. `GET /health` →
   `redis_modo="real"`, `redis_ok=true`.
3. Corrido el escenario completo de demo (`scripts/demo_exfil.py --ciclos 14 --pausa 1.2 --vpn RU
   --vpn-desde-ciclo 7`, dry-run) contra Upstash real: `risk_score_hibrido=92.27`,
   `nivel_sugerido=critico`, `accion_id=terminar_y_denegar` — dentro del rango ya visto con Redis
   fake (ver `docs/general/sesiones_1.md`). Confirmado además que la key `scoring:demo-pfi`
   existe de verdad en Upstash (leída con un cliente Redis aparte, no solo vía la API).
4. **Hallazgo real (el único punto de esta migración que no estaba garantizado de antemano):**
   `scripts/ensayo_concurrencia_redis.py` (nuevo) dispara N `POST /eventos` concurrentes para el
   mismo `uid` contra la API con Upstash real. Con 20 requests / 8 workers concurrentes: **3/20
   fallaron con HTTP 500**. Traceback confirma la causa exacta:
   `redis_state.py:248` — `RuntimeError(f"No se pudo actualizar scoring:{uid} tras {max_retries}
   intentos concurrentes")`, es decir, el loop de `update_state()` (WATCH/MULTI/EXEC,
   `redis_state.py:234-248`) **agotó los 5 reintentos** ante `WatchError` repetido.
   - El mecanismo de retry en sí funciona correctamente (reintenta, no crashea en el primer
     `WatchError`) — lo que falta es margen: `max_retries=5` alcanza contra Redis local
     (round-trip ~0ms) pero no necesariamente contra Upstash real, donde cada intento del loop
     tiene latencia de red real y la ventana de contención por evento es más ancha.
   - **No corregido en esta sesión** (`redis_state.py` es código funcional de `api/app/`, fuera
     de alcance salvo lo ya autorizado para A.2). Queda documentado como hallazgo para decidir en
     una sesión futura con evidencia — subir `max_retries`, agregar backoff entre reintentos, o
     ambos.
   - RNF-07 pasa de "Implementado, verificado solo por lectura de código" (estado previo, ver
     `docs/general/sesiones_1.md`) a **"Implementado, verificado contra Redis real — con gap de
     margen bajo concurrencia alta conocido y documentado"**.
5. Plan B si Upstash falla el día de la demo: `SCORING_FAKE_REDIS=1` en `.env` + reiniciar la
   API — es instantáneo (un solo valor de env var, sin dependencias adicionales). Recomendado
   confirmar `GET /health` → `redis_modo="fake"` después del cambio antes de seguir con la demo.

**Modo activo al cierre de esta sesión: Redis real (Upstash), `SCORING_FAKE_REDIS=0`.**

## 0.6 Actualización 2026-08-04 (sesión siguiente) — gap de concurrencia corregido y reverificado

El hallazgo de §0.4 (`max_retries=5` insuficiente bajo latencia real de Upstash) se cerró en
esta sesión. Nada de lo demás en §0 cambió: la migración a Upstash real seguía activa al empezar
(`.env:29` con la misma URL, `SCORING_FAKE_REDIS=0`).

1. **Baseline reproducido antes de tocar código**: `python scripts/ensayo_concurrencia_redis.py
   --n 20 --workers 8` contra la API real → **4/20 fallaron con HTTP 500** (mismo patrón que §0.4,
   consistente con `max_retries=5` agotado ante `WatchError`).
2. **Fix aplicado en `api/app/scoring/redis_state.py:222-254`** (`update_state()`):
   - `max_retries` sube de 5 a **20**.
   - Se agrega backoff aleatorizado entre reintentos ante `WatchError`:
     `time.sleep(random.uniform(0.005, 0.02) * (intento + 1))` — jitter creciente para reducir la
     probabilidad de que dos requests concurrentes vuelvan a colisionar en el mismo instante.
   - Cambio acotado: no toca el contrato del evento ni ningún cálculo de `hybrid_service.py` —
     solo la fiabilidad de la escritura optimista en Redis.
3. **Re-verificación post-fix, 3 corridas independientes contra Upstash real** (API reiniciada
   entre el baseline y el fix):
   - `--n 20 --workers 8` (mismos parámetros que el baseline): **20/20 OK**.
   - `--n 30 --workers 15` (más agresivo): **30/30 OK**.
   - `--n 20 --workers 8` repetido: **20/20 OK**.
   - Total: 70/70 escrituras concurrentes sin error 500 tras el fix.
4. **Demo completa contra Upstash real** (`scripts/demo_exfil.py --ciclos 14 --pausa 1.2 --vpn RU
   --vpn-desde-ciclo 7`, agente real con `--api-key` explícito ya que el proceso del agente no
   carga `.env` automáticamente — necesita `--api-key`/`SCORING_ADMIN_KEY` seteado en el entorno
   del shell que lo lanza): el score escaló correctamente `login_successful` (57.89, medio) →
   ... → `alto` (71.33, `accion_id=terminar_procesos`) en `uid=demo-pfi`, momento en el que el
   enforcement real terminó el proceso de `demo_exfil.py` por policy (comportamiento esperado del
   PEP, marcador `demo_exfil` en `DEFAULT_PROCESS_MARKERS`, `agent/config.py:22` — el script se
   corta a mitad de camino porque el propio "exfil tool" es el objetivo de la mitigación, no un
   bug). A lo largo de toda la secuencia de eventos reales no hubo ni un solo error 500 de Redis —
   confirma el fix en un flujo end-to-end real, no solo en el ensayo sintético. Estado revertido
   después con `python -m agent.main --revert` (confirmado por `icacls` sin denegación activa) y
   `POST /usuarios/demo-pfi/reset`.
5. **Plan B verificado en vivo, no solo documentado**: `SCORING_FAKE_REDIS` flipeado a `1` en
   `.env`, API reiniciada → `GET /health` → `redis_modo="fake"` en ~5s (el tiempo lo domina el
   arranque del proceso — carga de TensorFlow — no el cambio de modo en sí, que es instantáneo).
   Vuelto a `0`, reiniciada de nuevo → `redis_modo="real"` confirmado. `.env` queda en modo real al
   cierre de esta sesión.
6. **No verificado en esta sesión**: `scripts/run_regression_test.py` no pudo correrse en este
   entorno — falta `reports/score_hibrido/ejemplos_decaimiento.csv` (artefacto generado,
   gitignored, ausente en este clon). Gap preexistente del entorno, no relacionado con el fix — el
   cambio en `update_state()` no toca ningún cálculo de `hybrid_service.py`/`isoforest_service.py`
   /`lstm_service.py`, solo el retry de escritura en Redis, así que el riesgo de regresión en el
   score es estructuralmente bajo, pero queda pendiente correrlo formalmente cuando el artefacto
   esté disponible.
7. RNF-07 pasa de "Implementado, verificado contra Redis real — con gap de margen bajo
   concurrencia alta conocido y documentado" a **"Implementado, verificado contra Redis real,
   incluyendo contención concurrente (70/70 escrituras sin error tras el fix) y un flujo end-to-end
   real con enforcement — sin gaps conocidos"**.

**Modo activo al cierre de esta sesión: Redis real (Upstash), `SCORING_FAKE_REDIS=0`,
`max_retries=20` con backoff.**

## 1. Redis — qué guarda y en qué modo corre hoy

Según `README.md`, Redis guarda estado operacional por usuario (`scoring:{uid}`) — confirmado,
es la única fuente de verdad operativa (invariante de `CLAUDE.md`).

Dos modos posibles, decididos por una sola variable:

- `api/app/scoring/redis_state.py:19` — `REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")`.
- `api/app/scoring/redis_state.py:22-49` — clase `_InMemoryRedis`: stand-in en memoria del
  proceso (`get/set/delete/ping/scan_iter/pipeline`), comentario explícito (líneas 23-25):
  *"activado con `SCORING_FAKE_REDIS=1`. Producción siempre usa el redis.Redis real"*.
- `api/app/scoring/redis_state.py:85-88` — `fake_redis_activo()`: `return os.getenv("SCORING_FAKE_REDIS") == "1"`.
  Solo el string `"1"` activa el modo fake; cualquier otro valor o ausencia → Redis real.
- `api/app/scoring/redis_state.py:91-100` — `get_redis_client()`: si `fake_redis_activo()`,
  instancia `_InMemoryRedis()`; si no, `redis.Redis.from_url(REDIS_URL, decode_responses=True, socket_connect_timeout=5)`.
- `api/app/scoring/main.py:35-38` — al boot, si el modo fake está activo, logea warning:
  *"Redis esta sustituido por un stand-in en memoria del proceso. El estado NO persiste al
  reiniciar la API y NO se comparte entre workers"*.
- `api/app/scoring/routes.py:277` — `GET /health` reporta `redis_modo = "fake" | "real"`.

**Modo activo hoy, en este entorno de desarrollo:** `.env:49` tiene `SCORING_FAKE_REDIS=1` →
**Redis real (Upstash) NO está en uso, corre el stand-in en memoria.** Confirmado por lectura
directa del `.env`, no inferido.

Los valores de Upstash en `.env` son placeholders sin resolver, y ninguno se consume todavía:
- `.env:26` — `REDIS_URL=rediss://default:PASSWORD@ENDPOINT:6379` (placeholder).
- `.env:31-32` — `UPSTASH_REDIS_REST_URL=REST_URL` / `UPSTASH_REDIS_REST_TOKEN=REST_TOKEN`
  (placeholders). Comentario en `.env:28-30`: *"Reservadas para uso futuro... no las consume
  ningún código todavía"* — confirmado, cero coincidencias de `UPSTASH_REDIS_REST` en `api/`.

Si se desactivara `SCORING_FAKE_REDIS` sin resolver `REDIS_URL`, la API intentaría conectar
contra el hostname literal `ENDPOINT` y fallaría — no probado en esta sesión (fuera de alcance,
no se tocó código funcional).

## 2. Postgres (Supabase) — qué persiste y qué depende de él

- `api/app/scoring/history_store.py:1-5` (docstring del módulo): *"Cualquier falla acá se
  loguea y se traga: Postgres caído/pausado nunca debe tumbar `POST /eventos`."*
- `write_closed_day()` (`history_store.py:42-77`): upsert `(uid, fecha)` en `historial_scores`
  al cerrar el día — `risk_score_hibrido`, `nivel_sugerido`, `cobertura`, `accion_sugerida`.
  Falla → `except Exception: logger.exception(...)`, silencioso (líneas 76-77).
- `write_audit_entry()` (`history_store.py:130-158`) — RF-17: inserta en `historial_politicas`
  (`form`, `actor`, `before_json`, `after_json`) tras un `PUT` exitoso de config. Falla →
  silenciosa también (líneas 157-158).
- `get_historial()` (`history_store.py:97-127`) — falla → devuelve `[]`, no distingue "sin
  historial" de "Postgres caído".
- `list_historial_uids()` (líneas 80-94) y `list_audit_entries()` (líneas 161-179) — a
  diferencia de las anteriores, estas **re-lanzan** la excepción a propósito, para que la ruta
  HTTP pueda reportar "Postgres caído" en vez de "sin datos" (mismo patrón para historial y
  para auditoría de políticas).
- `get_engine()` (`history_store.py:27-39`): `RuntimeError("SUPABASE_DB_URL no configurada")`
  si la variable no está seteada; si está, `create_engine(..., pool_pre_ping=True,
  connect_args={"connect_timeout": 3})`.

**Endpoints que dependen de esto:**
- `GET /historial/{uid}` (vía `get_historial`) — degrada a `[]` si Postgres falla.
- `GET /config/auditoria` (`routes.py:229-247`, vía `list_audit_entries`) — re-lanza, la ruta
  responde `postgres_ok=False` en vez de 500.
- `POST /config/auditoria` (`routes.py:220-226`, vía `write_audit_entry`) — 200 best-effort
  siempre, con o sin Postgres.
- `GET /health` (`routes.py:250-295`) — reporta `postgres_configurado` (bool, solo si la env
  var está seteada) y `postgres_ok` (probe real vía `list_historial_uids(limit=1)`, líneas
  280-284). **Postgres NO forma parte del veredicto `healthy`/`degraded`** — solo
  `artefactos_cargados and redis_ok` lo determinan (línea 286); Postgres es informativo.

**Confirmado hoy — la degradación silenciosa sigue vigente exactamente como está documentada**
en el docstring de `history_store.py`: no se tocó ese código, y el comportamiento (falla →
log + continuar, nunca 500 en `POST /eventos`) es el mismo que describe el módulo.

## 3. RF-17 — verificación de conexión real (2026-08-04)

Contexto completo del bug de `.env` y la corrección aplicada: ver `docs/general/sesiones_1.md`
§3 (changelog 2026-08-04) y §5 (corrección de la auditoría de `.env`).
Resumen:

1. `.env` tenía `SUPABASE_DB_URL` duplicada (valor real en línea 5, placeholder en línea 18);
   `python-dotenv` resolvía la duplicada ("última gana") → el código siempre leía el
   placeholder. Corregido: se comentó la línea 18, queda un único valor (el real).
2. Con el valor real activo, se probó la conexión real instanciando
   `history_store.get_engine()` + `SELECT 1` (venv del proyecto, `psycopg2` real, no mock).
   Resultado: **DNS resuelve correctamente** a una dirección IPv6 real
   (`db.kfpmfvrfggaqeeiyujnt.supabase.co` → proyecto Supabase existente, no un host inventado),
   pero el `connect()` **timeoutea** (`psycopg2.OperationalError: ... failed: timeout expired`).
3. Diagnóstico de causa: el endpoint de conexión directa de Supabase (puerto 5432,
   `db.<ref>.supabase.co`) es **IPv6-only**. Se confirmó que esta red de desarrollo no tiene
   ruta IPv6 saliente funcional — el mismo timeout ocurre contra un host de control externo
   (`2606:4700:4700::1111`, Cloudflare), y `Get-NetIPAddress -AddressFamily IPv6` en Windows
   solo muestra direcciones link-local (`fe80::...`) en los adaptadores reales (Wi-Fi/Ethernet);
   la única IPv6 global presente es de un adaptador Hamachi (VPN), no de la conexión a
   internet real.
4. **Conclusión: bloqueo real de red/entorno de desarrollo, no un `.env` mal completado, no un
   proyecto Supabase pausado, no credenciales rotadas.** RF-17 se mantiene en estado
   **Parcial** — código completo, verificación end-to-end contra Postgres real sigue sin poder
   confirmarse desde esta máquina/red.
5. No se pudo verificar si las tablas `historial_scores`/`historial_politicas` ya existen en la
   base real (las migraciones `api/app/scoring/sql/00{1,2}_*.sql` se aplican a mano, nunca
   confirmado) — el connect nunca llega a completarse, así que ni siquiera se llega a esa
   pregunta.
6. Fix estándar para este tipo de bloqueo (documentado, **no aplicado** — cambiar el string de
   conexión de un entorno externo real es una decisión del autor, no algo para aplicar sin
   pedir): usar el Session Pooler o Transaction Pooler de Supabase, que corren sobre IPv4 vía
   pgbouncer (`aws-0-<region>.pooler.supabase.com`, puertos 5432/6543 respectivamente, usuario
   `postgres.<project_ref>` en vez de `postgres`). Requiere copiar el connection string desde
   Supabase → Project Settings → Database → Connection Pooling.

## 4. Frontend — dependencia indirecta

El frontend no accede a Redis ni a Postgres directo — invariante de `CLAUDE.md` respetado, sin
evidencia en contra en esta auditoría. Toda lectura pasa por la API:
- `/alertas` y `/usuarios` → `GET /usuarios` (estado Redis, vía API).
- `/auditoria` (`AuditoriaPage.tsx`) → `GET /config/auditoria` (Postgres, vía API, con
  degradación a `postgres_ok=false` si Postgres no responde — el frontend nunca sabe ni le
  importa si la falla es de Postgres o de red, solo lee el flag).
- `/historial/:uid` → `GET /historial/{uid}` (Postgres, vía API, degrada a lista vacía).

## 5. Resumen

| Dependencia | Modo activo al cierre de sesión | Evidencia |
|---|---|---|
| Redis | **Real (Upstash)**, `SCORING_FAKE_REDIS=0` | §0, `GET /health` → `redis_modo=real`, key `scoring:demo-pfi` confirmada en Upstash |
| Retry ante `WatchError` (RNF-07) bajo concurrencia real | **Corregido y reverificado**: `max_retries=5→20` + backoff con jitter, 70/70 escrituras concurrentes sin error tras el fix, sin gaps conocidos | §0.6, `redis_state.py:222-254`, `scripts/ensayo_concurrencia_redis.py` |
| Plan B (volver a fake) | `SCORING_FAKE_REDIS=1` + reiniciar API — verificado en vivo, `redis_modo=fake` confirmado por `GET /health` en ~5s | §0.5, §0.6.5 |
| Postgres (Supabase, conexión directa) | No conecta — bloqueo IPv6 de red, no de config | Ver §3, verificado 2026-08-04 |
| Degradación de Postgres | Silenciosa, no rompe `POST /eventos` | `history_store.py:1-5,76-77,157-158` |
| Frontend → Redis/Postgres | Siempre indirecto, vía API | §4 |
