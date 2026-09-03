# Implementación: endpoint reload interno + entrypoint reentrenamiento containerizado (AWS prep)

Fecha: 2026-09-02. Rama: `feature/aws-reentrenamiento-standalone` (creada desde
`feature/iam-adapter-keycloak`, working tree previo — 2 docs de diagnóstico
untracked, `docs/general/diagnostico_migracion_aws_20260902.md` y
`diagnostico_migracion_aws_reentrenamiento_20260902.md` — viajan a esta rama).
Sin commit/push — todo queda en el working tree, el autor decide. Sin
coautoría de Claude en ningún commit futuro de esta rama (instrucción del
autor para esta sesión).

Plan seguido: `implementaci-n-endpoint-de-reload-moonlit-pumpkin.md` (aprobado
antes de escribir código). Todo aditivo — no se tocó `docker-compose.yml`,
`Dockerfile.api`, `Dockerfile.ml_core`, ni ningún comando de arranque local
documentado en README.

## Qué se implementó

### Parte 1 — `POST /admin/reload-artifacts`

- `api/app/scoring/schemas.py`: nuevo `ReloadArtifactsOut(reloaded: bool, detalle: str)`, junto a `ResetOut`.
- `api/app/scoring/routes.py`: nueva ruta `POST /admin/reload-artifacts` (tier `require_admin_key`, mismo que el resto de acciones admin/ops), ubicada junto a `delete_usuario`. Envuelve `reload_artifacts()` en `try/except Exception` — éxito devuelve 200 (`reloaded=True`), falla devuelve `HTTPException(500, detalle=...)` sin crashear el proceso (decisión confirmada con el autor: 500, no 200 con body). Logging mirror de `comparar_y_promover()`: `logger.warning` en éxito, `logger.error` en falla. Se agregó `import logging` + `logger = logging.getLogger(__name__)` a `routes.py` (no tenía logger propio antes).
- `api/tests/test_reload_artifacts_endpoint.py` (nuevo): 4 tests — sin key → 403, key incorrecta → 403, key correcta + artefactos sanos → 200, key correcta + reload simulado roto (`monkeypatch.setattr(routes, "reload_artifacts", ...)`) → 500 sin crashear `TestClient`.

**Decisión propia no anticipada en el plan, corregida en el momento**: la primera versión del test seteaba `SCORING_ADMIN_KEY` a un valor real a **nivel de módulo** (mismo lugar donde otros archivos de test la dejan en `""`). Esto rompió 2 tests preexistentes (`test_historial_scores_explicacion.py`, `test_hybrid_service_backdated.py`) porque pytest importa (ejecuta código a nivel de módulo de) todos los archivos de test durante la fase de *collection*, antes de correr ningún test — así que el último archivo importado alfabéticamente (`test_reload_artifacts_endpoint.py`) dejaba `SCORING_ADMIN_KEY` con un valor real para *toda* la sesión de pytest, apagando el fail-open que esos otros tests dependen para que `POST /eventos` no pida `X-API-Key`. Confirmado reproduciendo el fallo (`git stash` → 25 passed sin mis cambios) y corrigiendo con `monkeypatch.setenv()` **dentro de cada test función**, no a nivel de módulo — scoped y revertido automáticamente por pytest al terminar cada test.

### Parte 2 — `scripts/run_reentrenamiento_task.py` + Docker

- `api/app/scoring/reentrenamiento_scheduler.py`: **sin cambios**, confirmado innecesario — `debe_reentrenar()`, `construir_comandos_pipeline()`, `ejecutar_pipeline_reentrenamiento()` ya eran puras/async sin acoplamiento a FastAPI, importables directo.
- `scripts/run_reentrenamiento_task.py` (nuevo): entrypoint sync (`asyncio.run` por dentro). Chequea `debe_reentrenar()` primero — si `False`, loguea motivo y sale con código 0 de inmediato. Si `True`: corre el pipeline, escribe `historial_reentrenamientos` (`actor="scheduler-standalone-task"`), si éxito llama `comparar_y_promover()`, y si promovió hace `POST` a `SCORING_RELOAD_URL` (default `http://localhost:8001/admin/reload-artifacts`) con `X-API-Key: $SCORING_ADMIN_KEY` — decisión de naming confirmada con el autor (`SCORING_RELOAD_URL`, sigue la convención `SCORING_*` ya usada). Docstring documenta explícitamente por qué el script no llama `reload_artifacts()` directo (el hot-swap de `comparar_y_promover()` solo muta la memoria de ese proceso standalone, nunca el proceso uvicorn real).
- `docker_config/Dockerfile.reentrenamiento` (nuevo): `python:3.12-slim` (no 3.11 como los otros dos Dockerfiles — replica el `.venv` sano confirmado en el diagnóstico), instala `scripts/requirements.txt` tal cual (ya trae `requests`/`python-dotenv`/`redis`/`sqlalchemy`/`psycopg2-binary` — sin requirements combinado nuevo), copia `scripts/` completo + `api/app/__init__.py` + `api/app/scoring/` completo (paquete entero, no allowlist archivo-por-archivo — más robusto contra el próximo import nuevo que alguien agregue en `metricas_service.py`/`artifacts.py`), usuario no-root (uid 1000), `data/clue.json` explícitamente excluido con comentario. No wireado a `docker-compose.yml`.

## Qué se validó (resultados reales)

1. **pytest suite completa**: `cd api && python -m pytest tests/ -v` → **29 passed** (25 preexistentes + 4 nuevos), 0 failed. (Confirmado también que sin mis cambios da 25 passed — ningún test preexistente se rompió.)

2. **Corrida del script directo en el host venv** (antes de containerizar, paso conservador extra no forzado por el plan pero razonable dado lo que sigue): `python scripts/run_reentrenamiento_task.py` contra el `.env` real de la raíz.

3. **`docker build`**: **NO se pudo ejecutar** — Docker no está instalado/disponible en este entorno de ejecución (`docker --version` → `command not found` tanto en Bash como en PowerShell). El `Dockerfile.reentrenamiento` quedó escrito y razonado contra los Dockerfiles existentes del repo (mismo patrón de `COPY`/`WORKDIR`/contexto-raíz que `Dockerfile.api`/`Dockerfile.ml_core`), pero **sin build real que lo confirme**. El autor necesita correr `docker build -f docker_config/Dockerfile.reentrenamiento -t reentrenamiento-task:dev .` desde la raíz del repo en un entorno con Docker antes de confiar en esta imagen.

4. **Corrida real contra Redis/Postgres remoto (Upstash/Supabase)**: **bloqueada por un problema de conectividad de este entorno específico, no relacionado con el código nuevo.** Al correr el script (paso 2), la conexión a Redis (Upstash, `rediss://...`) falló con `ConnectionResetError [WinError 10054]` durante el handshake TLS. Para descartar que fuera un bug introducido por mí, reproduje el mismo fallo **fuera** de mi script, con el código ya existente y sin cambios (`redis.Redis.from_url(REDIS_URL, ...)`, exactamente como lo llama `redis_state.py` hoy) — mismo error. También probé Postgres (Supabase) con el mismo patrón que usa `history_store.py` — **timeout total** contra las 3 IPs del pooler (`aws-1-sa-east-1.pooler.supabase.com`), sin siquiera completar el handshake TCP. Para descartar un problema de red genérico de este entorno, confirmé que HTTPS saliente hacia un host arbitrario (`api.github.com`) funciona sin problema (200 OK) — así que no es un bloqueo de red general, es específico a estos dos hosts/credenciales desde esta máquina en este momento. **No intenté nada más invasivo** (rotar credenciales, tocar TLS ciphers, etc.) — está fuera de alcance de esta sesión y es un problema de infraestructura/entorno del autor, no del código entregado.

## Decisiones que el autor debería revisar antes de comitear

- **500 vs. 200 en `POST /admin/reload-artifacts`**: confirmado con el autor durante el planning → se implementó `HTTPException(500, ...)`. Si se prefiere 200 con `reloaded=False` en el body (para que `run_reentrenamiento_task.py` no necesite chequear status code, solo el JSON), es un cambio de una línea en `routes.py` y otra en el test de 500.
- **`SCORING_RELOAD_URL`**: confirmado con el autor → sigue la convención `SCORING_*`. Alternativa descartada: `RELOAD_ENDPOINT_URL` (nombre literal del pedido original, sin prefijo).
- **Copiar `api/app/scoring/` completo** en el Dockerfile en vez de listar archivo por archivo (`config_store.py`, `history_store.py`, `redis_state.py`, `reentrenamiento_scheduler.py`, `metricas_service.py`, `artifacts.py`): decisión mía, no confirmada explícitamente con el autor — prioricé robustez (no romperse con el próximo import nuevo) sobre tamaño de imagen mínimo. `routes.py`/`main.py`/`auth.py` quedan copiados pero nunca importados por este script (sin costo de dependencias, ya que no se instala `api/requirements.txt`).
- **`build-essential` en el Dockerfile**: incluido preventivamente (mismo que `Dockerfile.ml_core`, por si `tensorflow`/`scipy` necesitan compilar algo en `python:3.12-slim`) — sin confirmar con un build real si hace falta o no. Candidato a sacar si un build real muestra que no se usa.

## Dudas / pendientes que surgieron y no estaban cubiertas de antemano

- **Docker no está instalado en este entorno de ejecución** — no pude validar que el Dockerfile efectivamente builda. Es la validación más importante que falta antes de confiar en esta pieza.
- **Upstash/Supabase no son alcanzables desde esta máquina ahora mismo** (TLS reset en Redis, timeout total en Postgres) — esto es independiente de todo lo implementado en esta sesión (reproducido con código ya existente, sin tocar nada mío) y bloqueó la validación de punta a punta pedida en el plan (correr el script/container contra la infra real para confirmar que `debe_reentrenar()=False` sale limpio). Recomendación: el autor debería correr `python scripts/run_reentrenamiento_task.py` (o el container, una vez buildeado) desde una máquina/red donde esas dos credenciales sí conecten, antes de dar por válido este camino. No se descarta que sea simplemente que las instancias demo (free tier) hayan expirado o cambiado de IP permitida desde que se escribieron los diagnósticos de hoy — vale confirmarlo por fuera de esta sesión.
- Como el pipeline pesado nunca llegó a dispararse (la corrida no pasó del intento de conexión a Redis), tampoco se ejercitó el camino `debe_reentrenar()=True` ni el `POST` final a `/admin/reload-artifacts` end-to-end — coherente con lo pedido ("no ejecutar el pipeline real en esta sesión"), pero vale que el autor sepa que ese camino sigue sin probarse de punta a punta, más allá de los 4 tests unitarios de la Parte 1 que sí lo cubren con mocks.
