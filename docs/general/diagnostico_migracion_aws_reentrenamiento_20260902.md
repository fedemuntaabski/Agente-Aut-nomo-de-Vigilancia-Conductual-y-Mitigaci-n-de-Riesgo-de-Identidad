# Diagnóstico: migración a AWS del subsistema de reentrenamiento (CU-03, RF-19/20/21)

Fecha: 2026-09-02. Solo lectura — sin cambios de código, sin IaC, sin instalación de
dependencias, sin commit/push.

Alcance: subsistema de reentrenamiento (scheduler + pipeline notebooks Fase1-6),
por separado de `api/` y `frontend/` (ver diagnóstico hermano,
`docs/general/diagnostico_migracion_aws_20260902.md`, que cubre esos dos). No se
propone arquitectura AWS ni diseño de task de cómputo — eso queda para después de
este documento.

Entorno sano confirmado por el autor: `.venv` de raíz, Python 3.12.3, numpy 1.26.4,
tensorflow 2.16.1, psycopg2 2.9.9. El Python global del sistema está roto para este
proyecto — cualquier imagen/entorno AWS debe replicar `scripts/requirements.txt`,
no asumir un Python de sistema genérico.

---

## 1. Orquestación del scheduler

**Dónde vive y modelo de proceso**

El loop vive en `api/app/scoring/reentrenamiento_scheduler.py`, función
`loop_reentrenamiento_periodico()` (líneas 190-203), que llama a `_tick()`
(líneas 139-187). Arranca como `asyncio.Task` desde el lifespan de FastAPI —
**mismo proceso Python que uvicorn**, no un proceso separado:

`api/app/scoring/main.py:91`
```python
task = asyncio.create_task(loop_reentrenamiento_periodico())
```
con cleanup en el `finally` del lifespan (`main.py:94-97`):
```python
finally:
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task
```

Solo los **pasos** del pipeline (nbconvert/notebooks) corren como procesos de SO
separados, porque las notebooks importan TensorFlow, incompatible con el proceso
vivo de la API en Windows (docstring de `ejecutar_pipeline_reentrenamiento`,
`reentrenamiento_scheduler.py:115-119`).

**¿Bloquea el event loop?**

Parcialmente sí, parcialmente no:

- La espera de ~2h del subprocess es async real —
  `reentrenamiento_scheduler.py:127-129`:
```python
proc = await asyncio.create_subprocess_exec(*cmd, cwd=str(_REPO_ROOT))
...
returncode = await proc.wait()
```
No bloquea el event loop; otros requests HTTP se siguen sirviendo durante la
corrida de ~2h.

- Gap real documentado en `hallazgos_api_7.md:195-212` (finding 1.8): después de
  una corrida exitosa, `comparar_y_promover()` hace `pd.read_parquet` síncrono
  (`metricas_service.py:48,56`) y, si promueve, `joblib.load`/`pickle.load`/carga
  de modelo Keras vía `reload_artifacts()` (`artifacts.py:64-135`) — nada envuelto
  en `asyncio.to_thread`/`run_in_executor`. Corre dentro de `_tick()`, en el mismo
  event loop que despacha requests:
  > "Mientras se deserializa el modelo Keras desde disco (no trivial, fácilmente
  > 1+ segundo o más), el thread del event loop queda bloqueado — ninguna conexión
  > nueva se acepta/despacha durante ese lapso, no solo un delay en background sino
  > un freeze real de tráfico en vivo."

Resumen: la espera de 2h es async/no bloqueante; el freeze real es de rango
segundos, post-run, durante comparación de métricas + posible hot-swap.

**Muerte/reinicio del proceso a mitad de corrida**

No hay lock/flag/mutex/"en curso" en Redis ni Postgres. Confirmado por grep en
`api/app/scoring` — solo locks no relacionados (WATCH/MULTI/EXEC optimista en
`redis_state.py`, advisory lock de Postgres en
`sql/007_add_hash_chain_eventos_crudos.sql` para hash-chain, sin relación al
reentrenamiento). Diseño puramente idempotente por chequeo de fecha contra
`historial_reentrenamientos`:

`reentrenamiento_scheduler.py:63-70` (`_periodo_vencido`) +
`write_reentrenamiento_log()` (`history_store.py:230-274`) — la fila se escribe
solo *después* de que `ejecutar_pipeline_reentrenamiento()` retorna, nunca antes
ni durante.

Ejercitado en la práctica —
`docs/general/rf20_rf21_corrida_automatica_real_20260825.md:44-51`, la máquina del
autor se apagó a mitad de Fase5 (autoencoder):
> "Corte real, no forzado... Verificado después: `historial_reentrenamientos` no
> tenía ninguna fila nueva — `write_reentrenamiento_log()` solo se llama después de
> que `ejecutar_pipeline_reentrenamiento()` retorna, así que el corte a mitad de
> camino no dejó ningún registro a medias ni corrupto."

Al reiniciar, `debe_reentrenar()` simplemente volvió a evaluar `True` (período
vencido) y el pipeline arrancó de cero limpio.

**Caveat Windows relevante para "API muere mid-run"**: `hallazgos_api_7.md:174-193`
(finding 1.7) — `proc.kill()` (`reentrenamiento_scheduler.py:130-133`, handler de
`CancelledError`) solo mata al hijo inmediato (`jupyter nbconvert`); en Windows no
se propaga al nieto (`ipykernel`/proceso TensorFlow) por falta de Job Object con
`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`. Un kill externo (no el power-off documentado
arriba, que fue un corte total) puede dejar un proceso TensorFlow huérfano
consumiendo CPU/RAM y potencialmente escribiendo en `scripts/models/*` en paralelo
a una corrida siguiente.

---

## 2. Mecánica del subprocess

**Comando exacto**, `construir_comandos_pipeline`
(`reentrenamiento_scheduler.py:87-109`):
```python
comandos = [[sys.executable, str(_REPO_ROOT / "scripts" / "export_clue_combinado.py")]]
for nb in _NOTEBOOKS_ORDEN:
    comandos.append(
        [
            "jupyter",
            "nbconvert",
            "--to",
            "notebook",
            "--execute",
            "--inplace",
            "--ExecutePreprocessor.timeout=-1",
            str(_REPO_ROOT / "scripts" / nb),
        ]
    )
```
Orden de notebooks (`_NOTEBOOKS_ORDEN`, líneas 29-36, fijo, no globbing en
runtime): `Fase1_analisis.ipynb → Fase2_limpieza.ipynb → Fase3_engineering.ipynb →
Fase4_forest.ipynb → Fase5_autoencoders.ipynb → Fase6_score_hibrido.ipynb`.

**Working directory**: `_REPO_ROOT` para todos los pasos —
`ejecutar_pipeline_reentrenamiento`, línea 127. `_REPO_ROOT =
Path(__file__).resolve().parents[3]` (línea 25).

**Variables de entorno**: ninguna pasada explícitamente — `create_subprocess_exec`
se llama solo con `cwd`, sin `env=`, así que el hijo hereda el entorno completo del
padre sin modificar.

**Timeout**: `--ExecutePreprocessor.timeout=-1` desactiva el timeout propio de
nbconvert (default 1800s) porque no alcanza para Fase5 (docstring de
`construir_comandos_pipeline`, líneas 92-94). Sin timeout global propio del
scheduler — `await proc.wait()` espera indefinidamente.

**Manejo de fallos**, `ejecutar_pipeline_reentrenamiento` (líneas 112-136):
```python
for cmd in comandos:
    proc = await asyncio.create_subprocess_exec(*cmd, cwd=str(_REPO_ROOT))
    try:
        returncode = await proc.wait()
    except asyncio.CancelledError:
        proc.kill()
        await proc.wait()
        raise
    if returncode != 0:
        return False, f"fallo en paso {cmd[0]!r} (returncode={returncode})"
return True, "pipeline completo"
```
- Excepción de Python dentro de una notebook → `jupyter nbconvert --execute` sale
  con código ≠0 → el loop corta en ese paso, retorna `(False, "fallo en paso ...")`.
  Sin reintento.
- Con `returncode != 0`, `_tick()` (líneas 160-177) igual escribe una fila en
  `historial_reentrenamientos` incondicionalmente, pero `comparar_y_promover()`
  solo se llama `if exito:` (línea 179) — fallo se loguea y queda registrado, pero
  nunca dispara comparación de métricas ni hot-swap. El siguiente intento real
  ocurre solo en el próximo tick del scheduler, si `debe_reentrenar()` sigue
  evaluando `True`.
- Kill externo (Ctrl+C/deploy) surge como `asyncio.CancelledError`, capturado y
  re-elevado limpio, propaga hasta el cancel/await del lifespan
  (`main.py:95-97`).

**Evidencia de uso de recursos / timing en Fase5**:
`docs/general/rf20_rf21_corrida_automatica_real_20260825.md:48` da el único
benchmark end-to-end real:
> "Pipeline de reentrenamiento terminado exito=True detalle=pipeline completo
> cantidad_eventos=30" — ~1h50min de cómputo real (export + nbconvert Fase1→Fase6
> sobre `clue_combinado.json`)

El corte por power-off confirma que Fase5 (LSTM autoencoder) es la fase
larga/pesada — la máquina se apagó "a mitad de Fase5" tras ~1h de corrida
(inicio 13:55:28, corte ~14:52). **No hay benchmark numérico de CPU/RAM** (GB/vCPU)
en ningún doc — solo el timing cualitativo de arriba y la justificación de por qué
el timeout default de nbconvert no alcanza. `hallazgos_api_7.md:189` nota además
que un ipykernel/TensorFlow huérfano puede retener "CPU/memoria indefinidamente" si
no se mata correctamente en Windows.

---

## 3. `artifacts.py` — hot-swap real, conflicto entre docs resuelto

Archivo completo leído: `api/app/scoring/artifacts.py` (142 líneas).

**El hot-swap es real.** Tres funciones operan sobre el módulo-level
`_artifacts: Artifacts | None` (línea 61):

- `_build_artifacts()` (líneas 64-108): builder puro, construye un `Artifacts`
  nuevo en variables locales, nunca toca el global.
- `load_artifacts()` (líneas 111-120): gateado, no-op si `_artifacts is not None`
  — carga de arranque únicamente.
- `reload_artifacts()` (líneas 123-135): **siempre** reconstruye y reasigna:
```python
def reload_artifacts() -> Artifacts:
    global _artifacts
    _artifacts = _build_artifacts()
    return _artifacts
```
Reconstruye y reasigna la referencia módulo-level con el proceso de la API vivo,
sin necesidad de restart.

**¿Se llama de verdad?** Sí — único call site fuera de `artifacts.py` mismo:
`metricas_service.py:152`, dentro de `comparar_y_promover()`:
```python
if promueve:
    reload_artifacts()
    for modelo in _MODELOS:
        ...
        history_store.write_metrica_modelo(...)
    logger.warning("comparar_y_promover: modelo nuevo promovido, hot-swap aplicado (%s)", detalle)
```
Cadena completa: scheduler tick → pipeline exitoso → `comparar_y_promover()` → (si
ambos modelos igualan/mejoran métrica) → `reload_artifacts()`.

**Lock/mutex y requests concurrentes durante el swap**: sin lock explícito. El
propio docstring (`artifacts.py:126-132`) argumenta que es seguro:
> "Seguro sin lock: cada campo se construye en variables locales de
> `_build_artifacts()` y la reasignacion final es un swap de referencia unico
> (atomico por el GIL de CPython) — ningun servicio cachea campos individuales de
> `Artifacts` por fuera del objeto, todos llaman `get_artifacts()` fresco en cada
> uso"

Corroborado independientemente en `hallazgos_api_7.md:298-300`:
> "`reload_artifacts()` no tiene torn reads: cada request captura `artifacts =
> get_artifacts()` una sola vez al principio, así que un hot-swap concurrente a
> mitad de un request no puede mezclar modelo viejo/nuevo dentro de esa misma
> request."

Sin torn/mixed reads confirmado, pero dos gaps relacionados documentados en
`hallazgos_api_7.md`:
- **1.8** (mismo freeze de event loop de §1): la I/O síncrona de disco durante
  `_build_artifacts()` (joblib/pickle/Keras `load_model`) bloquea el único event
  loop durante el reload (potencialmente 1+ segundo) — no es un problema de
  concurrencia, es un freeze de tráfico en vivo.
- **1.9** (no-atomicidad respecto a Postgres): `reload_artifacts()` (en memoria)
  corre primero, después `marcar_metrica_no_vigente`/`write_metrica_modelo`
  (Postgres, best-effort, swallow de excepciones) — si Postgres falla en el medio,
  el modelo vivo cambió pero `metricas_modelo` sigue mostrando el viejo como
  vigente, sin mecanismo de reconciliación.

**Resolución del conflicto entre docs**: leer el código actual confirma que el
**diagnóstico RF-21 es correcto, y el doc previo "singleton/sin lock/incompatible
con hot-swap" está desactualizado**. `reload_artifacts()` es real, está wireado, y
lo dispara automáticamente el scheduler vía `comparar_y_promover()`. Dato curioso
para la migración: el propio docstring de `config_store.py:19-22` también quedó
stale — sigue diciendo:
> "...nunca recarga los modelos en el proceso vivo de la API (eso es RF-21, sin
> implementad)."

Esa línea contradice `metricas_service.py`/`artifacts.py`, que sí implementan el
hot-swap de RF-21. Además: el camino de promoción real (un modelo genuinamente
mejor disparando un hot-swap real) nunca se ejercitó con datos reales — la única
corrida real de punta a punta (`rf20_rf21_corrida_automatica_real_20260825.md:44-97`)
resultó en `promovio=False` (la métrica LSTM empeoró levemente).

---

## 4. Almacenamiento de artifacts

**Paths** — `api/app/scoring/artifacts.py:20-44`:
```python
REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_DIR = REPO_ROOT / "scripts"
...
FEATURE_DIR = REPO_ROOT / "data" / "feature"
ISOFOREST_MODEL_DIR = SCRIPTS_DIR / "models"
SCORE_HIBRIDO_MODEL_DIR = REPO_ROOT / "models" / "score_hibrido"

ARTIFACT_PATHS: dict[str, Path] = {
    "isolation_forest": ISOFOREST_MODEL_DIR / "isolation_forest.joblib",
    "lstm_autoencoder": ISOFOREST_MODEL_DIR / "lstm_autoencoder.keras",
    "scaler_isoforest": FEATURE_DIR / "scaler_isoforest.pkl",
    "scaler_lstm": FEATURE_DIR / "scaler_lstm.pkl",
    "type_encoding": FEATURE_DIR / "type_encoding.pkl",
    "lstm_threshold": ISOFOREST_MODEL_DIR / "lstm_threshold.pkl",
    "config_score_hibrido": SCORE_HIBRIDO_MODEL_DIR / "config_score_hibrido.json",
    "iso_train_reference": SCORE_HIBRIDO_MODEL_DIR / "iso_train_reference.pkl",
    "lstm_user_mean_error_train_reference": SCORE_HIBRIDO_MODEL_DIR / "lstm_user_mean_error_train_reference.pkl",
}
```
100% hardcodeado, relativo a `REPO_ROOT` — **sin ninguna env var de override** en
este archivo. Carga real en `artifacts.py:70` (`joblib.load(...)`), `:74`
(`.keras` vía `audit_common.load_autoencoder()`), más varios `open(...)/pickle.load`
en líneas 71-95. `reload_artifacts()` reconstruye desde los mismos paths locales —
asume filesystem local del mismo host, swap en memoria de proceso, sin storage
distribuido/compartido.

**Sin abstracción de storage**: imports de `artifacts.py:10-18` son solo
`json, pickle, sys, dataclasses, pathlib, typing, joblib, numpy` — sin `boto3`, sin
cliente S3, sin ningún SDK cloud. Grep de todo el repo por
`boto3|s3://|S3_BUCKET|import boto|awscli|AWS_ACCESS` — **cero coincidencias**.

**Trampa de nombres `models/` vs `scripts/models/`** — confirmada, documentada en
`docs/models/arquitectura_models.md:20-33`:
- `scripts/models/` (listing real): `isoforest_test_results.parquet`,
  `isolation_forest.joblib`, `lstm_autoencoder.keras`, `lstm_split_users.pkl`,
  `lstm_threshold.pkl` — los binarios entrenados reales.
- `models/score_hibrido/` (raíz del repo, listing real): `config_score_hibrido.json`
  (514 B), `iso_train_reference.pkl` (392.544 B),
  `lstm_user_mean_error_train_reference.pkl` (1.454 B) — solo config de negocio
  fija + referencias de normalización, **no** binarios entrenados.

Quote:
> "`models/` (raíz del repo) **no contiene los modelos entrenados**... Los
> binarios realmente entrenados (`.joblib`, `.keras`) viven en **`scripts/models/`**,
> una carpeta distinta. Esta es una fuente de confusión de nombres real, no un
> error de este documento." (`docs/models/arquitectura_models.md:22-27`)

CLAUDE.md ya marca esto (línea 139) y advierte (línea 154) que correr Fase1-6
completo "sobreescribe `scripts/models/*`" — cualquier scripting de
migración/backup que solo copie `models/` raíz se perdería los binarios reales.

---

## 5. Datos de entrenamiento

**`data/clue.json` / `clue_combinado.json`**:
- `data/clue.json` — **14.862.210.499 bytes (~14.8 GB)** en disco, formato
  JSON-lines, ~50.5M líneas (`docs/general/rf19_adapter_clue_combinado.md:105`).
- `data/clue_combinado.json` — **no existe hoy en disco**. Se genera on-demand por
  el adapter, no es artefacto commiteado.

**Adapter**: `scripts/export_clue_combinado.py`
- Propósito: concatena `data/clue.json` (CLUE-LDS, real) con filas leídas de la tabla
  Postgres `eventos_crudos` (`SELECT` read-only).
- Output hardcodeado, no configurable (`export_clue_combinado.py:35-37`):
```python
REPO_DIR = Path(__file__).resolve().parent.parent
CLUE_PATH = REPO_DIR / "data" / "clue.json"
OUTPUT_PATH = REPO_DIR / "data" / "clue_combinado.json"
```
- Conexión DB sí configurable vía `.env`/`SUPABASE_DB_URL`
  (`export_clue_combinado.py:43-44,58-69`), pero el path de salida no.
- Timing: único self-report es el conteo de líneas
  (`export_clue_combinado.py:164`: `"Contando líneas de data/clue.json (puede
  tardar ~20-30s)..."`). Sin instrumentación de tiempo (`time.time()`) en el resto
  del script — duración total del export (fetch DB + copia de 14.8GB + append) sin
  medir ni loguear. El pipeline completo Fase1-6 sobre el archivo combinado se
  documenta cualitativamente como "minutos-horas de cómputo... sin checkpointing"
  (`docs/general/rf19_adapter_clue_combinado.md:104-107`,
  `export_clue_combinado.py:190`).
- Hace `shutil.copyfileobj` completo de los 14.8GB antes de anexar filas de
  `eventos_crudos` (`export_clue_combinado.py:99-104`) — duplica footprint de disco
  transitoriamente antes de que arranque Fase1-6.

**Dependencias de sistema operativo** (además del venv Python):
- `scripts/requirements.txt` pinnea `numpy==1.26.4` y `tensorflow==2.16.1` — el
  entorno sano confirmado por el autor.
- Drift de versiones entre manifests (riesgo de reproducibilidad, no evaluado
  antes): `api/requirements.txt` tiene `numpy`/`tensorflow` **sin pinnear**;
  `ml_core/requirements.txt` pinnea `numpy==1.24.3` (distinto, más viejo) y no
  tiene tensorflow.
- `docker_config/Dockerfile.ml_core` (referencia más cercana, no usado por
  `scripts/`):
```dockerfile
FROM python:3.11-slim
WORKDIR /app
RUN apt-get update && apt-get install -y build-essential && rm -rf /var/lib/apt/lists/*
COPY ml_core/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY ml_core/ .
CMD ["python", "main.py"]
```
Solo `build-essential` vía apt. `docker_config/Dockerfile.api` (para el servicio
que carga tensorflow vía `artifacts.py`) no instala **ningún** paquete apt — solo
`pip install`.
- Sin CUDA/GPU en ningún lado — confirmado CPU-only, grep de
  `CUDA|cuda|GPU|nvidia` sin resultados relevantes (solo warnings propios de
  TensorFlow en notebooks). Corroborado en `docs/api/hallazgos_api_6.md:95`.
- **`scripts/` no tiene Dockerfile propio** — hoy corre directo sobre el host vía
  Jupyter/nbconvert (`scripts/requirements.txt` incluye `jupyter==1.0.0`,
  `ipykernel==6.29.4`; `docs/models/arquitectura_models.md:115-119` confirma
  Fase5 necesitó el timeout desactivado "la última vez que se corrió headless").
  El agente PEP tampoco se containeriza — explícitamente fuera de scope, sin
  relación al reentrenamiento.

---

## 6. Config accesible externamente

**Redis** — `api/app/scoring/redis_state.py:23`:
```python
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
```
Env var con `localhost` solo como fallback, no hardcodeado. Cliente
(`get_redis_client()`, líneas 127-136) vía `redis.Redis.from_url(REDIS_URL, ...)`,
singleton módulo-level (`_redis_client`, línea 103), lazy en primer uso. Hoy ya
apunta a Upstash remoto en producción (confirmado en el diagnóstico hermano,
`diagnostico_migracion_aws_20260902.md:20,236` — `rediss://` TLS,
`socket_connect_timeout=5s`). **Sin asunción de red local que rompa** si el
reentrenamiento corre en compute distinto al de la API — cualquier proceso con el
mismo `REDIS_URL` se conecta igual.

**Postgres** — `api/app/scoring/history_store.py:20`:
```python
SUPABASE_DB_URL = os.getenv("SUPABASE_DB_URL")
```
Sin default (a diferencia de Redis) — `postgres_configurado()` (líneas 41-43)
chequea truthiness, `get_engine()` (líneas 46-58) levanta
`RuntimeError("SUPABASE_DB_URL no configurada")` si falta, sin fallback silencioso
a socket local. Engine vía SQLAlchemy `create_engine(SUPABASE_DB_URL, pool_size=2,
max_overflow=3, pool_pre_ping=True, connect_args={"connect_timeout": 3})`
(líneas 51-57) — connection string TCP estándar (Supabase "Direct Connect"), sin
Unix-socket ni SQLite en ningún lado del módulo.

**`config_store.py` — `periodo_dias`/`ventana_horaria`/`reentrenamiento_automatico`**:
- `REENTRENAMIENTO_REDIS_KEY = "scoring:config:reentrenamiento"` (línea 58) — un
  solo blob JSON con los tres campos.
- `get_periodo_reentrenamiento()`/`set_periodo_reentrenamiento()` (líneas 154-162),
  `get_ventana_horaria()`/`set_ventana_horaria()` (líneas 173-185),
  `get_reentrenamiento_automatico()`/`set_reentrenamiento_automatico()`
  (líneas 193-200) — todos vía `_get_reentrenamiento_dict()` (líneas 149-151), que
  llama `get_redis_client().get(REENTRENAMIENTO_REDIS_KEY)` — mismo cliente/
  `REDIS_URL` singleton de `redis_state.py`. **Cualquier proceso separado con el
  mismo `REDIS_URL` lee/escribe esto sin wiring adicional** — nada en el path es
  process-affine (sin caché en memoria, sin dependencia de PID/socket).

**`historial_reentrenamientos`/`metricas_modelo`** — `history_store.py`:
`write_reentrenamiento_log()` (líneas 230-274), `update_variacion_metrica()`
(277-297), `write_metrica_modelo()` (428-459), `marcar_metrica_no_vigente()`
(462-477), `get_metrica_vigente()` (480-504) — todos `INSERT`/`UPDATE`
parametrizados vía el mismo `get_engine()`/`SUPABASE_DB_URL`. Sin Unix socket, sin
default `localhost`, sin SQLite en todo el archivo. Un proceso de reentrenamiento
en compute AWS separado escribiría a las mismas tablas Postgres sin cambios de
código, mientras tenga la misma env var `SUPABASE_DB_URL`.

Grep de `localhost|127.0.0.1` en `api/` — 4 hits, todos default de env var, no
bloqueantes: `iam_providers.py:40,65` (IAM mock/Keycloak, sin relación),
`main.py:112` (default CORS), `redis_state.py:23` (default Redis). Ninguno
hardcodea una conexión sin override.

**Conclusión**: nada en el mecanismo de config asume colocación con el proceso de
`api/` — correr el reentrenamiento en compute AWS distinto no requiere cambios de
código en esta capa.

---

## 7. Estado real de RF-19/20/21 hoy

`git log --after=2026-08-25` sobre `reentrenamiento_scheduler.py`,
`metricas_service.py`, `history_store.py` devuelve solo 2 commits, ninguno toca
lógica de scheduler/métricas/promoción:
```
7ac4a94 feat(hu-15): persistir explicacion/motivo historicos en historial_scores
310b74b 2.5 observabilidad
```
(Tocaron columnas de explicación/motivo de `write_closed_day` y contadores de
observabilidad — no los paths de retraining.)

`reentrenamiento_scheduler.py:73-84` (`debe_reentrenar`) exige
`reentrenamiento_automatico=True` (default `False`) Y que el tiempo desde
`get_ultimo_reentrenamiento()` (la fila `id=15` de 08-25) supere `periodo_dias`
(default 30 días, `config_store.py:59`). Con defaults, el disparo automático más
próximo posible sería ~2026-09-24 — hoy es 09-02, así que aunque el flag siguiera
en `True`, la condición de período no se cumpliría todavía.

**Sin evidencia documental de una segunda corrida completa**: ningún archivo en
`docs/general/` posterior a 2026-08-25 menciona una fila nueva en
`historial_reentrenamientos`, un segundo disparo `scheduler-automatico`, o una
re-ejecución de RF-20/21. El registro canónico sigue siendo
`docs/general/rf20_rf21_corrida_automatica_real_20260825.md` (`id=15`/`id=16`),
la única corrida automática real.

**Nota aparte encontrada** (no cuenta como segunda corrida del camino automático):
existe una ejecución manual offline posterior,
`docs/general/regeneracion_baseline_clue_json_20260828.md` (commit `9ee54c`,
"Corrida de las Fases V2"), explícitamente descrita como:
> "Sesión de solo regeneración de artefactos... sin nada de RF-21
> (promoción/hot-swap). Nada comiteado ni pusheado."

No pasó por `reentrenamiento_scheduler.py`, no escribió en
`historial_reentrenamientos`/`metricas_modelo`, y ese commit vive solo en rama
`origin/analysis/observabilidad-health` — no es ancestro de `main` ni de
`feature/iam-adapter-keycloak` (rama actual). `main` no tiene commits después de
2026-08-25.

**Conclusión**: el camino 100% automático de punta a punta (scheduler dispara →
pipeline → compara → promueve → loguea) corrió exactamente una vez, el
2026-08-25 (`id=15`/`id=16`), y no volvió a correr al 2026-09-02 — consistente con
que el período default de 30 días aún no venció, y con que la lógica en sí no
cambió desde entonces.

Método de verificación en runtime disponible pero no invocado en este diagnóstico
(sin acceso a API/DB viva): `GET /config/reentrenamiento-log`
(`routes.py:391-398`, `require_api_key`).

---

## Hallazgos y dudas no cubiertos por la lista original de preguntas

- **Freeze de event loop (rango segundos)** durante `_build_artifacts()`/reload
  síncrono (§1 y §3) — relevante si en algún punto se decide correr
  `comparar_y_promover()` en compute distinto al de `api/`: hoy corre en el mismo
  proceso que sirve tráfico HTTP, así que el freeze afecta directamente latencia
  de requests en vivo. Separar el cómputo del pipeline (Fargate) no soluciona esto
  por sí solo — el hot-swap sigue siendo parte del proceso de la API.
- **Orphan process de TensorFlow en Windows** al matar `nbconvert` externamente
  (§1, finding 1.7) — en un contenedor Linux efímero (ej. task de Fargate con
  ciclo de vida propio) este riesgo cambia de naturaleza: el contenedor entero
  muere junto con todos sus procesos hijos, sin necesidad de Job Objects. Diferencia
  favorable del entorno destino vs. el actual, vale la pena registrarla.
- **Duplicación transitoria de ~14.8GB+** en `export_clue_combinado.py` (copia
  completa de `clue.json` antes de anexar `eventos_crudos`) — dimensiona
  directamente el storage temporal necesario en el compute nuevo, más el tamaño
  final de `clue_combinado.json` (≥14.8GB) que Fase1-6 procesa después.
- **Drift de versiones numpy/tensorflow** entre `api/requirements.txt` (sin
  pinnear), `scripts/requirements.txt` (1.26.4/2.16.1, el entorno sano) y
  `ml_core/requirements.txt` (1.24.3, sin tensorflow) — riesgo de reproducibilidad
  si se arma una imagen nueva sin fijarse explícitamente en cuál de los tres
  manifests usar como base.
- **Comentario stale en `config_store.py:19-22`** — sigue diciendo que RF-21 (hot-
  swap) "no implementado", contradicho por el código real de `artifacts.py`/
  `metricas_service.py`. Vale corregirlo en una sesión aparte para que no confunda
  a quien lea el código durante la migración (no corregido acá — diagnóstico
  read-only).
- **Sin Dockerfile para `scripts/`** — el pipeline real de reentrenamiento no
  tiene imagen propia hoy. El único Dockerfile cercano
  (`docker_config/Dockerfile.ml_core`) es para un sistema distinto (`ml_core/`,
  fuera de este alcance) y no es directamente reusable (no instala Jupyter, no
  tiene el pinning correcto de `scripts/requirements.txt`). Cualquier imagen nueva
  para el compute de reentrenamiento parte de cero.
- **Postgres `pool_size=2, max_overflow=3`** (`history_store.py:51-56`) es
  compartido por todo el proceso de la API, no dedicado al reentrenamiento — si el
  pipeline llegara a correr en el mismo proceso/pool que sirve tráfico vivo (no es
  el caso hoy, corre en subprocess separado), agotaría conexiones rápido; al
  migrar a compute separado esto deja de ser un riesgo compartido, pero vale
  notarlo si alguna vez se considera correr partes del pipeline in-process.
