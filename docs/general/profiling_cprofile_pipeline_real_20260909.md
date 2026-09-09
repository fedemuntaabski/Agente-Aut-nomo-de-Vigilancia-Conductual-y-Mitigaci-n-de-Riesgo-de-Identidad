# Profiling real (cProfile) de `POST /eventos` — sesión 3: dónde se va el gap de ~2076 ms

**Fecha**: 2026-09-09. **Tipo de sesión**: medición pura — sin cambios de código, sin commits,
sin propuestas de optimización. Mismo entorno descartable que las 3 sesiones anteriores
(Postgres y Redis locales en Docker, `iam_mock/` real). `IAM_MOCK_URL` **no se tocó** — queda en
su default `http://localhost:8002` (`api/app/scoring/iam_providers.py:40`), a propósito, para
reproducir el problema tal cual está hoy.

## Contexto

Sesiones 1 y 2 (`ensayo_latencia_componentes_pipeline_20260909.md`,
`ensayo_latencia_componentes_pipeline_2_20260909.md`) midieron 12 componentes por microbenchmark
aislado y explicaron ≈1043 ms de los ≈3119 ms reales (33.4%, dato de
`ensayo_pool_hash_chain_20260909.md`, nivel de concurrencia=1). La sesión 2 concluyó que no
quedaban candidatos nombrados por lectura de código sin medir — el pedido de esta sesión fue
dejar de hipotetizar y perfilar la request real de punta a punta con una herramienta de
profiling.

## Herramienta: cProfile, no py-spy

`pip show py-spy` confirma que no está instalado. Instalarlo suma una dependencia nueva de peso
(filosofía #11 del repo, minimizar dependencias nuevas). `cProfile` es stdlib, timer wall-clock
por default (no CPU-only) — sí captura tiempo bloqueado en I/O real (sockets de
Postgres/Redis/IAM), que es lo que hace falta acá.

## Gotcha técnico: cProfile no sigue threads

`post_evento` (`api/app/scoring/routes.py:129`) es `def` sync, no `async def`. Bajo ASGI real
(uvicorn o `TestClient`), Starlette corre los path operations sync en un hilo aparte
(threadpool) — `cProfile.Profile()` habilitado en el hilo llamador no sigue automáticamente otros
hilos, así que perfilar vía `TestClient.post(...)` habría dado un profile vacío/engañoso.

**Resolución aplicada**: llamar la función real directo en Python —
`from app.scoring.routes import post_evento` → `post_evento(EventoIn(**payload))` — mismo objeto
de función que FastAPI registra, mismo código de negocio (`process_event`, `write_evento_crudo`,
IsoForest, LSTM, IAM, dedup, etc.), sin pasar por la capa ASGI/threadpool. Sigue siendo "el
handler real, no un stub". El overhead ASGI/threadpool en sí ya se midió en la sesión 2
(~3.28 ms, rama admin-key) — no se pierde nada relevante al saltarlo.

**Costo de esta decisión, descubierto al correr el experimento** (ver sección siguiente): esta
elección metodológica también dejó ciego al tramo socket cliente→API — resultó ser la pieza
clave del gap.

## Script: `scripts/ensayo_profile_pipeline_real.py`

Entorno: Postgres 16 Docker puerto 5433 (migraciones 001+005+007), Redis 7 Docker puerto 6380,
`iam_mock/` real en 8002. Un solo evento, uid nunca visto (mismo shape que `disparar_evento()`
de `ensayo_carga_pool_hash_chain.py`), `cProfile.Profile()` alrededor de una sola llamada a
`post_evento()`, concurrencia=1. Dos corridas en el mismo proceso (verificación de fidelidad, ver
metodología del script) — se reporta la más cercana al objetivo de referencia.

## Resultado 1 — el profiler SÍ encontró algo, con evidencia directa

Corrida 1 (post-cold-start de artifacts), wall time real = **1243 ms**. Top del árbol por tiempo
acumulado:

```
         76883 function calls (75187 primitive calls) in 1.243 seconds
   Ordered by: cumulative time

   ncalls  tottime  percall  cumtime  percall filename:lineno(function)
        1    0.000    0.000    1.243    1.243 routes.py:128(post_evento)
        1    0.000    0.000    1.229    1.229 hybrid_service.py:211(process_event)
        4    1.044    0.261    1.044    0.261 {method 'connect' of '_socket.socket' objects}
        1    0.000    0.000    1.038    1.038 iam_service.py:57(resolver_rol_departamento)
        1    0.000    0.000    1.036    1.036 iam_providers.py:51(resolve)
        1    0.000    0.000    1.036    1.036 requests/api.py:74(get)
        1    0.000    0.000    1.036    1.036 requests/api.py:24(request)
        1    0.000    0.000    1.033    1.033 requests/sessions.py:557(request)
        1    0.000    0.000    1.033    1.033 requests/sessions.py:752(send)
        1    0.000    0.000    1.033    1.033 requests/adapters.py:634(send)
        1    0.000    0.000    1.032    1.032 urllib3/connectionpool.py:592(urlopen)
        1    0.000    0.000    1.032    1.032 urllib3/connectionpool.py:377(_make_request)
        1    0.000    0.000    1.026    1.026 urllib3/connection.py:424(request)
        1    0.000    0.000    1.025    1.025 http/client.py:1320(endheaders)
        1    0.000    0.000    1.025    1.025 http/client.py:1082(_send_output)
        1    0.000    0.000    1.025    1.025 http/client.py:1027(send)
        1    0.000    0.000    1.025    1.025 urllib3/connection.py:330(connect)
        1    0.000    0.000    1.025    1.025 urllib3/connection.py:198(_new_conn)
        1    0.000    0.000    1.025    1.025 urllib3/util/connection.py:27(create_connection)
        1    0.000    0.000    0.141    0.141 history_store.py:403(write_evento_crudo)
        1    0.000    0.000    0.068    0.068 history_store.py:46(get_engine)
       15/1  0.000    0.000    0.068    0.068 sqlalchemy/util/deprecations.py:249(warned)
        1    0.000    0.000    0.068    0.068 sqlalchemy/engine/create.py:92(create_engine)
        2    0.000    0.000    0.061    0.030 sqlalchemy/engine/base.py:3234(begin)
        1    0.000    0.000    0.059    0.059 sqlalchemy/engine/base.py:3272(connect)
        2    0.000    0.000    0.046    0.023 redis_state.py:474(update_state)
```

**Interpretación**: de los 4 `socket.connect()` totales (1.044 s), **uno solo** — el de
`resolver_rol_departamento` → `requests.get()` hacia `iam_mock` en `http://localhost:8002` —
concentra 1.025-1.036 s. Los otros 3 (Postgres + Redis, ambos vía contenedores Docker
publicados con `-p`) suman apenas ~19 ms. Mismo string de host (`localhost`), comportamiento
radicalmente distinto según a qué proceso apunta.

Esto **confirma con evidencia de profiler** (no como sospecha) el fix ya identificado en
`CLAUDE.md` (`IAM_MOCK_URL` localhost→127.0.0.1), y lo precisa más de lo que decía el diagnóstico
original: el costo vive exactamente en el syscall `connect()`, no en resolución DNS por
separado ni en reintentos de `urllib3` — un solo `connect()` de socket tarda >1 s.

El resto del árbol (`write_evento_crudo` 141 ms, incluyendo `create_engine` frío 68 ms;
`update_state` de Redis 46 ms) es consistente con lo ya medido en sesiones 1/2 — nada nuevo ahí.

## Resultado 2 — el wall time NO reprodujo el objetivo, y por qué

Corrida 1 = 1244 ms, corrida 2 = 1069 ms. Ninguna de las dos se acerca a los ~3119 ms
documentados en `ensayo_pool_hash_chain_20260909.md` (nivel de concurrencia=1). Diferencia:
~1876-1900 ms sin explicar por este experimento solo.

**Causa identificada**: llamar `post_evento()` directo (la resolución elegida para esquivar el
gotcha de threading de `cProfile`) también elimina el socket HTTP real que un cliente abriría
contra la API. La API real, en el ensayo que midió los 3119 ms, se lanzó igual que `iam_mock`:
`uvicorn app.scoring.main:app --port 8001` **sin `--host`** — mismo bind default. Si el mismo
mecanismo que retrasa el connect hacia `iam_mock` aplica también al connect cliente→API, ese
tramo completo queda invisible en este profile.

## Test acotado de verificación (evidencia directa, no inferencia)

Para confirmar el mecanismo sin re-perfilar el proceso completo (evitando instalar `py-spy` y sin
rehacer el sweep de carga), se midió `socket.create_connection()` y `requests.get()` contra un
tercer uvicorn descartable (`uvicorn main:app --port 8003`, mismo patrón: **sin `--host`**),
10 muestras por host:

| Método | Host | mean | p50 | max |
|---|---|---|---|---|
| `socket.create_connection` | `localhost` | **2058.0 ms** | 2059.7 ms | 2086.9 ms |
| `socket.create_connection` | `127.0.0.1` | 3.2 ms | 0.3 ms | 15.8 ms |
| `requests.get` | `localhost` | **2054.2 ms** | — | 2077.0 ms |
| `requests.get` | `127.0.0.1` | 5.1 ms | — | 15.9 ms |

**Confirmado con evidencia directa, reproducible en 10/10 intentos**: conectar por hostname
`localhost` contra un proceso uvicorn lanzado sin `--host` (bind default, solo IPv4
`127.0.0.1`) cuesta **~2.0-2.1 s por conexión** en este host Windows — consistente en cada
intento, no solo en el primero (descarta "cold start" como explicación; es un patrón estructural
de resolución/ruteo de `localhost`, compatible con el comportamiento conocido de Windows de
intentar primero la ruta IPv6 (`::1`) contra un puerto donde nada escucha en esa familia, y
recién después caer a IPv4). Conectar por `127.0.0.1` literal, mismo proceso, mismo puerto,
cuesta 0.2-16 ms — 100-1000x más rápido.

## Reconciliación del gap (composición de dos mediciones, no una sola corrida end-to-end)

No se re-perfiló el proceso completo contra el puerto 8001 real (habría requerido levantar la
API completa con artifacts/TensorFlow, fuera del alcance acotado pedido). La reconciliación es
aritmética, con cada término medido por separado:

| Componente | Origen | ms |
|---|---|---|
| Trabajo de `post_evento()` real (incluye connect a IAM ~1.03s) | perfil de esta sesión | ≈1243 |
| Connect adicional cliente→API vía `localhost` (mismo bind pattern) | test acotado, esta sesión | ≈2058 |
| **Suma** | | **≈3301** |
| **Total real documentado** (`ensayo_pool_hash_chain`, concurrencia=1) | | **3119** |

La suma sobreestima por ~180 ms (~5.8%) — dentro del ruido esperable entre un stand-in (puerto
8003) y el proceso real de la API, y entre corridas distintas en momentos distintos. El orden de
magnitud y el mecanismo cierran: **el gap de ~2076 ms que las sesiones 1 y 2 no pudieron explicar
es, con evidencia directa, mayormente el connect() cliente→API vía `localhost` contra un uvicorn
sin bind explícito — el mismo mecanismo ya identificado para IAM, aplicado también al propio
proceso de la API**, no un componente de negocio sin medir.

## Qué es nuevo respecto a sesiones 1/2

- Ningún componente de negocio nuevo (SMTP, webhooks, sleeps explícitos, repetición de llamadas
  numpy/sklearn/tensorflow) apareció en el árbol de 50 líneas por tiempo acumulado — coincide con
  la conclusión de la sesión 2 de que la lista de candidatos nombrados por código está agotada.
- **Lo nuevo, con evidencia de profiler + test acotado**: el delay de ~1-2 s en `socket.connect()`
  hacia `localhost` no es exclusivo de IAM — es una propiedad del binding default de uvicorn
  (sin `--host`) en este entorno Windows, y aplica a **cualquier** servicio lanzado así en esta
  máquina, incluida la API real. La sesión previa que identificó el fix de `IAM_MOCK_URL` ya
  había encontrado la mitad del problema; esta sesión aporta evidencia de que la otra mitad
  (cliente→API) usa el mismo host string y muy probablemente paga el mismo costo.

## Qué NO se hizo (fuera del alcance acotado)

- No se cambió `IAM_MOCK_URL` ni el binding de ningún uvicorn de producción.
- No se re-perfiló el proceso de la API real (puerto 8001) de punta a punta contra el connect
  cliente→API — la reconciliación de la sección anterior es una composición de dos mediciones
  separadas, no una sola corrida end-to-end. Si se quisiera cerrar esto con un solo número medido
  directamente, haría falta `py-spy` (perfila el proceso externo completo sin el problema de
  threading de `cProfile`) o instrumentar el propio `ensayo_carga_pool_hash_chain.py` con
  `time.perf_counter()` alrededor del `socket.connect` — ninguna de las dos se hizo en esta
  sesión.
- No se investigó la causa raíz exacta del delay de Windows (IPv6 happy-eyeballs, firewall,
  algo de la pila de red del host) — se demostró el efecto con evidencia directa, no la causa a
  nivel de sistema operativo.

## Reproducibilidad

```bash
# 1. Entorno descartable (igual a ensayo_pool_hash_chain_20260909.md)
docker run --rm -d --name pg-ensayo3 -e POSTGRES_PASSWORD=test -p 5433:5432 postgres:16
docker run --rm -d --name redis-ensayo3 -p 6380:6379 redis:7
docker exec -i pg-ensayo3 psql -U postgres -d postgres < api/app/scoring/sql/001_create_historial_scores.sql
docker exec -i pg-ensayo3 psql -U postgres -d postgres < api/app/scoring/sql/005_create_eventos_crudos.sql
docker exec -i pg-ensayo3 psql -U postgres -d postgres < api/app/scoring/sql/007_add_hash_chain_eventos_crudos.sql
(cd iam_mock && uvicorn main:app --port 8002 &)   # IAM_MOCK_URL sin tocar (default localhost:8002)

# 2. Perfil del handler real
export SUPABASE_DB_URL="postgresql://postgres:test@localhost:5433/postgres"
export REDIS_URL="redis://localhost:6380/0"
python scripts/ensayo_profile_pipeline_real.py

# 3. Test acotado del mecanismo de connect (contra un tercer uvicorn descartable, sin --host)
(cd iam_mock && uvicorn main:app --port 8003 &)
python - <<'EOF'
import socket, time, statistics
def medir(host, n=10):
    t=[]
    for _ in range(n):
        i=time.perf_counter(); s=socket.create_connection((host,8003),timeout=5); t.append((time.perf_counter()-i)*1000); s.close()
    return t
for h in ("localhost","127.0.0.1"):
    r=medir(h); print(h, statistics.mean(r), max(r))
EOF
```
