# Fix Dockerfile.api (boot) + readiness probe `/health/ready` — 2026-09-10

Sesión de implementación sobre los dos bloqueantes del camino contenedor que encontró el diagnóstico AWS
del mismo día (`resumen_sesion_2_tareas_20260910.md`, Tarea B, hallazgos 1.1 y 4.1; preguntas 12 y 13 de
`preguntas_abiertas_migracion_aws_20260905.md`). No depende de decidir migrar ni la bloquea.

Requisito de la sesión: el camino local/dev tiene que seguir funcionando exactamente igual. Ver
"Verificación del camino local" — rutas, `/health` y scoring comprobados idénticos.

Nada commiteado: todo queda en el working tree.

Decisiones del autor tomadas al inicio de la sesión:

- Artefactos de modelo **montados en runtime**, no dentro de la imagen. Así no se pre-decide la pregunta 10
  (bakear vs. disco persistente/EFS).
- Readiness con el **mismo criterio que `status`** de `/health`: artefactos + Redis. Postgres y
  `SCORING_FAKE_REDIS` no participan. Esa parte de la pregunta 13 sigue abierta.

---

## Fix 1 — `Dockerfile.api` no podía arrancar

### Síntoma

La imagen muere antes del `lifespan`: el `import _audit_common` de `artifacts.py` falla con
`ModuleNotFoundError`.

### Causa raíz

Tres módulos deducían la raíz del repo **contando niveles de carpeta** desde su propio archivo:

| Archivo | Cálculo | Efecto en la imagen vieja |
|---|---|---|
| `api/app/scoring/artifacts.py:20` | `Path(__file__).resolve().parents[3]` | `/` → `sys.path` recibe `/scripts`, el `import _audit_common` falla. **Esto es lo que impide el boot.** |
| `api/app/scoring/main.py:27-28` | `parents[3] / ".env"`, `parents[2] / ".env"` | `/.env` no existe (falla silenciosa). `parents[2]` = `/app` → leía `/app/.env`, que era `api/.env` horneado en la imagen. |
| `api/app/scoring/reentrenamiento_scheduler.py:25` | `parents[3]` | Pipeline apuntando a `/scripts/...`. Falla solo si el scheduler llega a disparar. |

`parents[3]` asume que el archivo vive en `<raiz>/api/app/scoring/`. El Dockerfile hacía `COPY api/ .` sobre
`WORKDIR /app`, así que el archivo quedaba en `/app/app/scoring/`, un nivel menos: `parents[3]` = `/`.
Reproducido dentro de la imagen nueva copiando `api/` con el layout viejo:

```
parents[3] viejo = /
```

Agravante que no está en el diagnóstico: el repo no tenía ningún `.dockerignore`. El contexto de build
(`..` en el compose, `.` desde la raíz) mandaba al daemon `data/` completo (~30 GB) más `.venv`. Además
`COPY api/` horneaba `api/.env` (SMTP_*/GEMINI_*) dentro de la imagen.

### Fix

Ajustar el número (`parents[2]`) solo mueve el bug a la próxima reestructuración. Las rutas pasan a
resolverse contra un **ancla estable** en vez de contar niveles:

- **Nuevo `api/app/scoring/paths.py`** (solo stdlib, así `main.py` lo importa antes de `load_dotenv`). Exporta
  `REPO_ROOT`, resuelto así:
  1. Si hay `SCORING_REPO_ROOT` en el entorno del proceso, se usa esa ruta. Se valida que contenga el
     marcador; si no, `RuntimeError` con mensaje claro.
  2. Si no, sube por los ancestros de `__file__` hasta el primero que contiene
     `scripts/_score_common.py`. El marcador es el mismo archivo que `artifacts.py` necesita importar:
     si se encuentra, ese import funciona.
  3. Si no hay coincidencia, `RuntimeError` que explica cómo setear `SCORING_REPO_ROOT`. Ya no se resuelve
     a `/` en silencio.
- `artifacts.py`, `reentrenamiento_scheduler.py` y `main.py` importan `REPO_ROOT` de `paths.py`. En `main.py`,
  `_API_ENV` pasa a ser `REPO_ROOT / "api" / ".env"`. `SCORING_REPO_ROOT` tiene que venir del entorno del
  proceso (ENV del Dockerfile, task definition), nunca del `.env`: es la variable que define dónde está el
  `.env`.
- `scripts/_audit_common.py` y `_score_common.py` **no se tocaron**. Resuelven `data/feature` y
  `scripts/models` relativo a `scripts/` (`Path(__file__).parent...`). Por eso lo que hay que preservar es el
  **layout del repo debajo de la raíz**, no la profundidad a la que vive `api/`. La imagen ahora lo preserva.
- **`docker_config/Dockerfile.api`**, reescrito para preservar ese layout y contener solo código:
  - Copia `scripts/_audit_common.py`, `scripts/_score_common.py` y `api/` a `/app/scripts/` y `/app/api/`.
  - Setea `ENV SCORING_REPO_ROOT=/app` y `WORKDIR /app/api`. El `CMD` es el mismo.
  - Los artefactos se montan read-only en `/app/scripts/models`, `/app/data/feature` y
    `/app/models/score_hibrido`. Está documentado en el propio Dockerfile.
- **Nuevo `docker_config/Dockerfile.api.dockerignore`**: ignore específico de BuildKit (`<Dockerfile>.dockerignore`),
  así que no afecta a `Dockerfile.reentrenamiento` ni a `ml_core`.
  - Es una allowlist: `api/`, `scripts/_audit_common.py` y `scripts/_score_common.py`.
  - Excluye `**/.env`, `__pycache__`, `.pytest_cache` y `api/tests/`.
  - Resultado: el contexto de build pasó de ~30 GB a **246 kB**, y la imagen no contiene ningún `.env`
    (verificado con `find / -name .env`).
- `docker_config/docker-compose.yml`: el mount `../api:/app` pasó a `../api:/app/api`, y se agregaron los 3
  mounts `:ro` de artefactos. El mount viejo habría pisado el layout nuevo. El compose sigue
  deprioritizado; es un cambio mínimo para no romperlo más, validado con `docker compose config`.

`Dockerfile.reentrenamiento` no se tocó: ya preservaba el layout (`COPY scripts/ scripts/` +
`COPY api/app/scoring/ api/app/scoring/`), así que `paths.py` viaja con el paquete y la búsqueda del
marcador encuentra `/app`. Esa imagen **no se buildeó** en esta sesión.

---

## Fix 2 — `/health` devolvía 200 incluso degradado

### Causa raíz

`/health` (`routes.py`) se diseñó como endpoint de **diagnóstico para el dashboard**: siempre responde 200 y
expresa el estado en el body (`status: healthy|degraded` + detalle por componente). Un health check de
ALB/ECS decide **solo por status code**, así que para un orquestador `/health` es un probe que siempre dice
que sí. El problema es que un solo endpoint cumplía dos contratos incompatibles: diagnóstico legible y
señal de rotación.

### Decisión: opción (b), endpoint nuevo `/health/ready`

Callers de `/health` encontrados (grep sobre todo el repo, excluyendo docs/legacy/node_modules/dist):

| Caller | Cómo trata un no-2xx | Qué perdería con (a) |
|---|---|---|
| Dashboard: `frontend/src/api/client.ts:23-25` → `useHealth` → `SystemHealthPage.tsx:12` | `!res.ok` → `throw ApiError` → `ErrorState` | La página entera. Justo en estado degradado dejaría de mostrar qué está degradado (pill "Redis caído", artefactos por separado), que es para lo que existe. |
| `scripts/demo_narracion.py:198-199` (`verificar_health`) | `raise_for_status()` → `ok=False` | `redis_modo` en el reporte de la demo. |
| `scripts/ensayo_carga_pool_hash_chain.py:72-73` (`leer_errores_postgres`) | `raise_for_status()` → `None` | `errores_postgres_total`, la métrica que mide el ensayo. |
| `iam_mock/main.py:29` | — | No es caller: es el `/health` propio de otro servicio. |

Los 3 callers reales asumen 2xx y leen el body. La opción (a) rompe a los 3, y justamente en el estado
(degradado) en que más se necesita su información. Con (b) no se toca a ninguno, y el orquestador obtiene
un endpoint con la semántica que necesita. No se encontró ningún caller que se beneficie de (a).

### Implementación

- `routes.py`: los chequeos de artefactos y ping a Redis se extrajeron de `health()` a
  `_chequear_artefactos_y_redis()`, y el criterio a `_es_sano(artefactos_cargados, redis_ok)`. Así hay **un
  solo criterio** para `healthy/degraded` y para `ready/not_ready`, y no pueden divergir.
- **`/health` no cambió**: mismo JSON y mismo status code (verificado byte a byte, ver abajo).
- `GET /health/ready`:
  - Devuelve 200 `{"status":"ready",...}` o **503** `{"status":"not_ready","artefactos_cargados":...,"redis_ok":...}`.
  - Schema nuevo: `ReadinessStatus` en `schemas.py`.
  - **Sin auth**, igual que `/health`: un health check de ALB no puede mandar headers custom.
  - **Sin queries a Postgres**, para que el probe sea barato. `/health` hace 2 queries por llamada, una de
    ellas un `COUNT` sobre una tabla sin retención (hallazgo 4.2).
- Test nuevo `api/tests/test_health_ready.py` (3 casos):
  - Sano → 200.
  - Redis caído → `/health/ready` 503 **y** `/health` sigue 200 `degraded`.
  - Artefactos no cargados → lo mismo.

  Los dos casos degradados verifican a propósito que `/health` siga en 200: ese es el contrato que justifica (b).

### Qué queda abierto (pregunta 13, sin decidir)

- **Postgres caído o no configurado no degrada ninguno de los dos endpoints.** El hallazgo 6.1
  (`SUPABASE_DB_URL` ausente, silencioso) sigue igual. Si se quiere que Postgres saque la instancia de
  rotación, se cambia `_es_sano()` y afecta a ambos endpoints por igual. Hay que evaluar que un Supabase
  lento no termine drenando todas las instancias.
- **`SCORING_FAKE_REDIS=1` sigue dando `ready`.** Es el modo legítimo de dev.
- Preexistente, no tocado: `artefactos_cargados` es `True` aunque algún archivo del `detalle` haya
  desaparecido del disco después de cargarse. El criterio mira la carga en memoria, no el `detalle`.

---

## Verificación

### Camino local (fuera de Docker, como corre hoy)

La instancia local se arrancó con el comando de siempre (`cd api; uvicorn app.scoring.main:app`) en el
puerto 8011. `REDIS_URL` y `SUPABASE_DB_URL` apuntaban a contenedores descartables, para no escribir en
el Supabase real y para que el scheduler leyera config default y no disparara el pipeline. El resto salió
del `.env` raíz como siempre.

- **Rutas resueltas, antes vs. después del fix**: `REPO_ROOT`, `SCRIPTS_DIR`, `FEATURE_DIR`,
  `ISOFOREST_MODEL_DIR`, `SCORE_HIBRIDO_MODEL_DIR`, `main._ROOT_ENV`, `main._API_ENV`,
  `reentrenamiento_scheduler._REPO_ROOT` y el `__file__` de `_audit_common`. `diff` sin diferencias,
  incluidos los mismos 10 warnings preexistentes de `python-dotenv could not parse`.
- **`GET /health`, antes vs. después: JSON idéntico** (`diff` vacío), 200 `healthy`.
- `GET /health/metrics` sin key: **401** antes y después. Esto prueba que el `.env` raíz sigue cargando: las
  keys salen de ahí.
- `GET /health/ready`: 404 antes (no existía), 200 después.
- Redis caído (`docker stop`): `/health` 200 `degraded`, `/health/ready` **503**. Al recuperar Redis vuelve a 200.
- Independencia del cwd: importando desde otro directorio (el scratchpad), `REPO_ROOT` resuelve a la raíz
  correcta. `SCORING_REPO_ROOT` válido → misma raíz. Inválido → `RuntimeError` con el mensaje de arriba.
- `pytest` sobre `api/tests`: **32 passed**. Son los 29 preexistentes más los 3 nuevos, sin fallas.

### Contenedor (`docker build` + `docker run`)

Entorno descartable, mismo patrón que las sesiones del 2026-09-09: red `ueba-ensayo`, `redis:7` y
`postgres:16`, con las migraciones `001`–`009` aplicadas vía `psql`. Todo desmontado al terminar. Solo
queda la imagen `ueba-api:fix1` (3.58 GB); se borra con `docker rmi ueba-api:fix1`.

```
docker build -f docker_config/Dockerfile.api -t ueba-api:fix1 .
#3 transferring context: 246.35kB

docker run -d --name api-ensayo --network ueba-ensayo -p 8012:8001 \
  -e REDIS_URL=redis://redis-ensayo-api:6379 \
  -e SUPABASE_DB_URL=postgresql://postgres:test@pg-ensayo-api:5432/postgres \
  -v <repo>/scripts/models:/app/scripts/models:ro \
  -v <repo>/data/feature:/app/data/feature:ro \
  -v <repo>/models/score_hibrido:/app/models/score_hibrido:ro \
  ueba-api:fix1
```

- Boot: `Artefactos cargados.` → `Application startup complete.`
- `/health` 200 `healthy` (artefactos, Redis y Postgres ok). `/health/ready` 200.
- Redis caído → `/health` 200 `degraded`, `/health/ready` **503** `not_ready`. Redis recuperado → 200.
- `POST /eventos` real → 200, con score, nivel y explicación. `total_eventos_crudos` incrementó en Postgres.
- **Paridad numérica contenedor vs. local.** Se mandaron 60 eventos idénticos a ambas instancias (uids
  distintos). El último evento llegó con `cobertura=completa`, o sea con el LSTM activo. Diff máximo de
  `risk_score_hibrido`: **2.8e-14** (ruido de float); niveles idénticos en los 60. Relevante porque la
  imagen resuelve dependencias distintas a las del venv local (ver "Drift" abajo).
- Negativos:
  - Sin los mounts de artefactos: sale con el mensaje existente del lifespan (`No se pudo arrancar la API:
    falta un artefacto de modelo ([Errno 2] ... '/app/scripts/models/isolation_forest.joblib')`) y exit ≠ 0.
  - `SCORING_REPO_ROOT=/nope`: `RuntimeError: SCORING_REPO_ROOT='/nope' no contiene scripts/_score_common.py ...`.
  - Layout viejo (`api/` copiado sin `scripts/` al lado): `RuntimeError: No se encontro la raiz del repo ...`,
    en vez de resolver a `/`.

### Observaciones de la verificación, no corregidas

- **Drift de dependencias de la imagen.** `api/requirements.txt` no fija `tensorflow`, `numpy` ni `pandas`.
  - Imagen (py3.11): TF 2.21.0, keras 3.15.1, numpy 2.4.6, pandas 3.0.5.
  - Venv local (py3.12): TF 2.16.1, numpy 1.26.4.

  Hoy no rompe nada: la carga funciona y los scores tienen paridad (arriba). Por eso no se aplicó la
  contingencia prevista (pinear y pasar a `python:3.12-slim`). Pero cada rebuild puede resolver otra cosa.
  Pinear es decisión aparte.
- En el contenedor, cada evento loguea un warning de `iam_service` por `127.0.0.1:8002` inalcanzable. Es el
  fail-safe esperado (pregunta 11, `IAM_PROVIDER`), no algo de este fix.

---

## Archivos tocados

- Nuevos:
  - `api/app/scoring/paths.py`
  - `docker_config/Dockerfile.api.dockerignore`
  - `api/tests/test_health_ready.py`
  - este documento
- Modificados:
  - `api/app/scoring/artifacts.py`
  - `api/app/scoring/main.py`
  - `api/app/scoring/reentrenamiento_scheduler.py`
  - `api/app/scoring/routes.py`
  - `api/app/scoring/schemas.py`
  - `docker_config/Dockerfile.api`
  - `docker_config/docker-compose.yml`
  - `CLAUDE.md`
  - `docs/general/preguntas_abiertas_migracion_aws_20260905.md`

Sin cambios en el contrato del evento, el feature set, el pipeline de score, el agente ni el frontend.
