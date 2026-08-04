# Estado real de las dependencias Redis (Upstash) y Postgres (Supabase) — 2026-08-04

Auditoría con evidencia de código (`archivo:línea`) y verificación de conexión real, no solo
lectura de código. Reemplaza cualquier suposición de `README.md` sobre estas dos dependencias
por el estado confirmado hoy.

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

Contexto completo del bug de `.env` y la corrección aplicada: ver changelog 2026-08-04 en
`docs/general/auditoria_requerimientos_20260803.md` y `docs/general/auditoria_env_20260803.md`.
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

| Dependencia | Modo activo hoy | Evidencia |
|---|---|---|
| Redis | Fake (en memoria) | `.env:49` `SCORING_FAKE_REDIS=1`, `redis_state.py:85-88` |
| Upstash (Redis real) | No configurado, no consumido | `.env:26,31-32` placeholders, sin matches de `UPSTASH_REDIS_REST` en `api/` |
| Postgres (Supabase, conexión directa) | No conecta — bloqueo IPv6 de red, no de config | Ver §3, verificado 2026-08-04 |
| Degradación de Postgres | Silenciosa, no rompe `POST /eventos` | `history_store.py:1-5,76-77,157-158` |
| Frontend → Redis/Postgres | Siempre indirecto, vía API | §4 |
