# Cobertura de código E75

Diagnóstico del 2026-10-09 en la rama `revision-codigo-e75`, partiendo de `integracion/plan-b-75` (`ff2c5dc`) más los cambios sin commitear del working tree, que se describen en `00_inventario.md`.

Reglas que se respetaron:
- No se modificó código, tests, requirements ni `ci.yml`.
- No hubo commits ni push.
- No se usaron servicios reales.

El único cambio fuera de `informes_codigo_e75/` es la instalación de `pytest-cov` en el `.venv`.

Contexto del pedido:
- El profesor exige "Evidencia de testing (reportes de cobertura) cumpliendo el umbral mínimo del 85 %".
- El objetivo específico 9 de la tesis pide "cobertura de código mínima del 85 %".
- Ninguno de los dos aclara si se trata de líneas o de líneas más ramas. Este informe da las dos cifras.

**Definiciones usadas en el informe:**
- **% líneas:** sentencias ejecutadas sobre el total de sentencias.
- **% ramas:** ramas tomadas sobre el total de ramas.
- **% combinado:** (líneas cubiertas + ramas cubiertas) / (sentencias + ramas). Es el número que imprime `coverage`/`pytest-cov` con `--cov-branch` y el que evalúa `--cov-fail-under`.
- **Unidades:** líneas sin cubrir más ramas sin cubrir. Es la medida de brecha que se usa más abajo.

## 1. Comandos usados

### Instalación (solo en el `.venv`; los requirements no se tocaron)

```bash
.venv/Scripts/python -m pip install pytest-cov
# -> Successfully installed coverage-7.16.2 pytest-cov-7.1.0
```

### Entorno de las corridas

Es el mismo entorno aislado que se usó en `00_inventario.md`. Ningún test llega a Redis, Postgres, SMTP, Gemini ni IAM reales, y no se lee nada del `.env` de la raíz, porque `load_dotenv` no pisa variables que ya existen en el proceso.

```bash
export SCORING_FAKE_REDIS=1 REDIS_URL=redis://127.0.0.1:1/0 \
  SUPABASE_URL= SUPABASE_DB_URL= SUPABASE_ANON_KEY= SUPABASE_SERVICE_KEY= \
  UPSTASH_REDIS_REST_URL= UPSTASH_REDIS_REST_TOKEN= SCORING_API_KEY= SCORING_ADMIN_KEY= \
  ADMIN_PASSWORD= OPERADOR_PASSWORD= SMTP_HOST= GEMINI_API_KEY= \
  IAM_PROVIDER=none SCORING_DISABLE_SCHEDULER=1
C=informes_codigo_e75/cobertura
S=<carpeta temporal>   # fuera del repo
```

### Raíces de artefactos para la API (`SCORING_REPO_ROOT`, override documentado en `api/app/scoring/paths.py`)

`data/feature/` no existe en el repo (ver el inventario), así que la API se corre contra dos copias armadas en la carpeta temporal:

- **`$S/root_ci`:** solo `scripts/_score_common.py`, `scripts/_audit_common.py` y `models/score_hibrido/config_score_hibrido.json`. Emula el árbol limpio del CI, sin artefactos de modelo.
- **`$S/root_snap`:** lo mismo, más los artefactos de `scripts/models_snapshot_20261006/` (`scripts/models`, `data/feature`, `models/score_hibrido`). `scripts/models` es idéntico al del repo.
- Las copias de los dos `_*_common.py` son **idénticas** a las del working tree (verificado con `diff -q`).
- En los reportes HTML y XML esos dos archivos aparecen con la ruta de la carpeta temporal. En las tablas de abajo se normalizan a `scripts/...`.

### Configuración de coverage

Vive en `$C/`, que tiene un `.gitignore` con `*` y no se commitea:

- **`.coveragerc` (alcance amplio):** `branch = True`, `omit = */tests/*`, `skip_empty = True`.
- **`.coveragerc_alcance` (alcance propuesto):** lo mismo, más `exclude_also` con `if __name__ == .__main__.:` y `def load_lstm_split_arrays`. La justificación está en la sección 4.

### Corridas

```bash
# a. API, suite del CI (sin artefactos)
COVERAGE_FILE=$C/.coverage.api_ci SCORING_REPO_ROOT=$S/root_ci .venv/Scripts/python -m pytest -q --tb=short \
  -p no:cacheprovider -W ignore --cov-config=$C/.coveragerc --cov-branch \
  --cov=api/app --cov=$S/root_ci/scripts \
  --cov-report=term-missing --cov-report=html:$C/html_api_ci \
  --cov-report=xml:$C/coverage_api_ci.xml --cov-report=json:$C/coverage_api_ci.json \
  api/tests --ignore=api/tests/test_health_ready.py --ignore=api/tests/test_historial_scores_explicacion.py \
  --ignore=api/tests/test_hybrid_service_backdated.py --ignore=api/tests/test_reload_artifacts_endpoint.py
# -> 198 passed, 13 skipped in 34.20s (36.9 s de pared)

# b. API, suite completa (con artefactos del snapshot)
COVERAGE_FILE=$C/.coverage.api_full SCORING_REPO_ROOT=$S/root_snap .venv/Scripts/python -m pytest -q --tb=short \
  -p no:cacheprovider -W ignore --cov-config=$C/.coveragerc --cov-branch \
  --cov=api/app --cov=$S/root_snap/scripts \
  --cov-report=term-missing --cov-report=html:$C/html_api_full \
  --cov-report=xml:$C/coverage_api_full.xml --cov-report=json:$C/coverage_api_full.json api/tests
# -> 220 passed in 32.39s (34.2 s de pared)

# c. Agente, suite completa (Windows, el SO real del agente)
COVERAGE_FILE=$C/.coverage.agent .venv/Scripts/python -m pytest -q --tb=short -p no:cacheprovider -W ignore \
  --cov-config=$C/.coveragerc --cov-branch --cov=agent \
  --cov-report=term-missing --cov-report=html:$C/html_agent \
  --cov-report=xml:$C/coverage_agent.xml --cov-report=json:$C/coverage_agent.json agent/tests
# -> 86 passed in 2.61s (3.5 s de pared)

# d. Agente, solo los 4 archivos que corre el CI (insumo de la sección 7)
COVERAGE_FILE=$C/.coverage.agent_ci .venv/Scripts/python -m pytest -q -p no:cacheprovider -W ignore \
  --cov=agent --cov-config=$C/.coveragerc_alcance --cov-branch --cov-report=term \
  --cov-report=json:$C/coverage_agent_ci_alcance.json \
  agent/tests/test_no_reversible.py agent/tests/test_confirmacion_estado.py \
  agent/tests/test_event_buffer_oserror.py agent/tests/test_event_factory_contract.py
# -> 23 passed; TOTAL 38 %

# Alcance propuesto: se recalcula desde los mismos .coverage, sin volver a correr las suites
for n in api_ci api_full agent; do
  COVERAGE_FILE=$C/.coverage.$n .venv/Scripts/python -m coverage json --rcfile=$C/.coveragerc_alcance -o $C/coverage_${n}_alcance.json
  COVERAGE_FILE=$C/.coverage.$n .venv/Scripts/python -m coverage html --rcfile=$C/.coveragerc_alcance -d $C/html_${n}_alcance
done

# Total del producto (API completa + agente) y total medible hoy por el CI
COVERAGE_FILE=$C/.coverage.producto coverage combine --keep <copias de .coverage.api_full y .coverage.agent>
COVERAGE_FILE=$C/.coverage.producto coverage report --rcfile=$C/.coveragerc_alcance --fail-under=85   # exit 2 (no llega)
COVERAGE_FILE=$C/.coverage.producto coverage html/xml ... -> html_producto_alcance/, coverage_producto_alcance.xml
COVERAGE_FILE=$C/.coverage.ci_comb  coverage combine --keep <copias de .coverage.api_ci y .coverage.agent_ci>
```

Las tablas por archivo salen de los JSON con un script auxiliar en la carpeta temporal (`cov_tablas.py`, fuera del repo). Lee `num_statements`, `missing_lines`, `num_branches`, `covered_branches` y `percent_covered`.

**Artefactos generados en `informes_codigo_e75/cobertura/`:**
- `term_*.txt`: salida `term-missing`.
- `html_*`: incluye `html_producto_alcance/`, el reporte para mostrar.
- `coverage_*.xml` y `coverage_*.json`.
- `.coverage.*`: datos crudos.

## 2. Cobertura total por componente

| Corrida | Alcance | Stmts | Miss | Ramas | Ramas sin cubrir | **% líneas** | **% ramas** | **% combinado** |
|---|---|---|---|---|---|---|---|---|
| API, suite del CI (sin artefactos) | amplio | 2380 | 819 | 486 | 249 | 65.6 | 48.8 | 62.7 |
| API, suite del CI (sin artefactos) | propuesto | 2360 | 800 | 482 | 245 | 66.1 | 49.2 | 63.2 |
| API, suite completa | amplio | 2380 | 454 | 486 | 161 | 80.9 | 66.9 | 78.5 |
| **API, suite completa** | **propuesto** | 2360 | 435 | 482 | 157 | **81.6** | **67.4** | **79.2** |
| Agente, suite completa (Windows) | amplio | 1066 | 367 | 286 | 143 | 65.6 | 50.0 | 62.3 |
| **Agente, suite completa (Windows)** | **propuesto** | 1064 | 366 | 284 | 142 | **65.6** | **50.0** | **62.3** |
| Producto (API completa + agente) | amplio | 3446 | 821 | 772 | 304 | 76.2 | 60.6 | 73.3 |
| **Producto (API completa + agente)** | **propuesto** | 3424 | 801 | 766 | 299 | **76.6** | **61.0** | **73.7** |
| Lo que el CI puede medir hoy (API sin artefactos + 4 archivos del agente) | propuesto | 3424 | 1396 | 766 | — | 59.2 | — | 55 |

**Lectura:**
- El alcance propuesto cambia el total en menos de 1 punto. Las exclusiones defendibles son pocas y chicas, y eso es a propósito (ver sección 4).
- La diferencia grande no viene del alcance. Viene de **con qué se corre**: sin artefactos de modelo, la API cae del 79 al 63 %.

## 3. Tabla por archivo

Las tres tablas usan el alcance propuesto y están ordenadas de menor a mayor % combinado. La columna "Δ" muestra la diferencia contra el alcance amplio, solo cuando hay alguna.

Todo lo que aparece en estas tablas es **código del producto en ejecución**. Las dos suites solo importan código de `api/app`, de los dos módulos `scripts/_*_common.py` (que la API importa en ejecución: features, asignación de nivel con piso y error de reconstrucción del LSTM) y de `agent/`. Los scripts CLI, demos y benchmarks no los importa ningún test, así que no figuran. Ver la clasificación en la sección 4.

### 3.a API, suite completa (`api_full`). Es la medición de referencia de la API.

| Archivo | Tipo | Stmts | Miss | Ramas | Ramas sin cubrir | % líneas | % ramas | % comb. | Δ |
|---|---|---|---|---|---|---|---|---|---|
| `api/app/scoring/metricas_service.py` | producto: gate de promoción RF-21 | 75 | 54 | 20 | 18 | 28 | 10 | 24.2 | |
| `api/app/scoring/history_store.py` | producto: persistencia Postgres | 181 | 124 | 12 | 10 | 31 | 17 | 30.6 | |
| `api/app/scoring/reentrenamiento_scheduler.py` | producto: scheduler RF-20 (subprocesos) | 115 | 57 | 38 | 24 | 50 | 37 | 47.1 | |
| `api/app/scoring/paths.py` | producto: resolución de `REPO_ROOT` | 16 | 5 | 8 | 6 | 69 | 25 | 54.2 | |
| `api/app/scoring/notifications.py` | producto: email + narrativa Gemini | 156 | 54 | 36 | 19 | 65 | 47 | 62.0 | |
| `api/app/scoring/lstm_service.py` | producto: scoring | 40 | 14 | 6 | 3 | 65 | 50 | 63.0 | |
| `api/app/scoring/coverage.py` | producto: scoring (cobertura de modelos) | 13 | 3 | 6 | 3 | 77 | 50 | 68.4 | |
| `api/app/scoring/dedup_service.py` | producto: dedup | 23 | 4 | 4 | 3 | 83 | 25 | 74.1 | |
| `scripts/_audit_common.py` | producto (compartido con el pipeline) | 20 | 5 | 0 | 0 | 75 | 100 | 75.0 | +38.6 |
| `api/app/scoring/main.py` | producto: app y lifespan | 72 | 9 | 20 | 8 | 88 | 60 | 81.5 | |
| `api/app/scoring/hybrid_service.py` | producto: scoring híbrido | 188 | 26 | 38 | 12 | 86 | 68 | 83.2 | |
| `api/app/scoring/routes.py` | producto: rutas HTTP | 314 | 34 | 38 | 7 | 89 | 82 | 88.4 | |
| `scripts/_score_common.py` | producto (compartido con el pipeline) | 60 | 6 | 14 | 2 | 90 | 86 | 89.2 | |
| `api/app/scoring/auth.py` | producto: auth | 84 | 6 | 42 | 6 | 93 | 86 | 90.5 | |
| `api/app/scoring/redis_state.py` | producto: estado vivo | 232 | 11 | 50 | 14 | 95 | 72 | 91.1 | |
| `api/app/scoring/schemas.py` | producto: contratos | 247 | 11 | 22 | 10 | 96 | 55 | 92.2 | |
| `api/app/scoring/artifacts.py` | producto: carga y hot-swap de modelos | 63 | 3 | 6 | 2 | 95 | 67 | 92.8 | |
| `api/app/scoring/features.py` | producto: features | 78 | 3 | 12 | 3 | 96 | 75 | 93.3 | |
| `api/app/scoring/personal_baseline_service.py` | producto: scoring | 38 | 1 | 12 | 2 | 97 | 83 | 94.0 | |
| `api/app/scoring/drift_service.py` | producto: drift | 35 | 1 | 14 | 1 | 97 | 93 | 95.9 | |
| `api/app/scoring/config_store.py` | producto: config runtime | 147 | 4 | 58 | 4 | 97 | 93 | 96.1 | |
| `api/app/scoring/iam_providers.py` | producto: IAM | 75 | 0 | 16 | 0 | 100 | 100 | 100.0 | |
| `api/app/scoring/explainability.py` | producto: XAI | 20 | 0 | 0 | 0 | 100 | 100 | 100.0 | |
| `api/app/scoring/iam_service.py` | producto: IAM | 38 | 0 | 8 | 0 | 100 | 100 | 100.0 | |
| `api/app/scoring/isoforest_service.py` | producto: scoring | 30 | 0 | 2 | 0 | 100 | 100 | 100.0 | |

### 3.b API, suite del CI sin artefactos (`api_ci`)

| Archivo | Stmts | Miss | Ramas | Ramas sin cubrir | % líneas | % ramas | % comb. | Δ |
|---|---|---|---|---|---|---|---|---|
| `api/app/scoring/metricas_service.py` | 75 | 60 | 20 | 20 | 20 | 0 | 15.8 | |
| `api/app/scoring/hybrid_service.py` | 188 | 147 | 38 | 38 | 22 | 0 | 18.1 | |
| `api/app/scoring/personal_baseline_service.py` | 38 | 28 | 12 | 12 | 26 | 0 | 20.0 | |
| `api/app/scoring/history_store.py` | 181 | 130 | 12 | 10 | 28 | 17 | 27.5 | |
| `api/app/scoring/coverage.py` | 13 | 7 | 6 | 6 | 46 | 0 | 31.6 | |
| `api/app/scoring/features.py` | 78 | 42 | 12 | 12 | 46 | 0 | 40.0 | |
| `api/app/scoring/dedup_service.py` | 23 | 12 | 4 | 4 | 48 | 0 | 40.7 | |
| `api/app/scoring/lstm_service.py` | 40 | 21 | 6 | 6 | 48 | 0 | 41.3 | |
| `api/app/scoring/reentrenamiento_scheduler.py` | 115 | 57 | 38 | 24 | 50 | 37 | 47.1 | |
| `scripts/_audit_common.py` | 20 | 10 | 0 | 0 | 50 | 100 | 50.0 | +25.0 |
| `api/app/scoring/isoforest_service.py` | 30 | 14 | 2 | 2 | 53 | 0 | 50.0 | |
| `api/app/scoring/paths.py` | 16 | 5 | 8 | 6 | 69 | 25 | 54.2 | |
| `api/app/scoring/artifacts.py` | 63 | 24 | 6 | 3 | 62 | 50 | 60.9 | |
| `api/app/scoring/notifications.py` | 156 | 55 | 36 | 19 | 65 | 47 | 61.5 | |
| `api/app/scoring/routes.py` | 314 | 92 | 38 | 15 | 71 | 61 | 69.6 | |
| `api/app/scoring/main.py` | 72 | 12 | 20 | 12 | 83 | 40 | 73.9 | |
| `api/app/scoring/explainability.py` | 20 | 5 | 0 | 0 | 75 | 100 | 75.0 | |
| `api/app/scoring/redis_state.py` | 232 | 28 | 50 | 25 | 88 | 50 | 81.2 | |
| `api/app/scoring/schemas.py` | 247 | 29 | 22 | 18 | 88 | 18 | 82.5 | |
| `scripts/_score_common.py` | 60 | 10 | 14 | 2 | 83 | 86 | 83.8 | |
| `api/app/scoring/auth.py` | 84 | 7 | 42 | 6 | 92 | 86 | 89.7 | |
| `api/app/scoring/drift_service.py` | 35 | 1 | 14 | 1 | 97 | 93 | 95.9 | |
| `api/app/scoring/config_store.py` | 147 | 4 | 58 | 4 | 97 | 93 | 96.1 | |
| `api/app/scoring/iam_providers.py` | 75 | 0 | 16 | 0 | 100 | 100 | 100.0 | |
| `api/app/scoring/iam_service.py` | 38 | 0 | 8 | 0 | 100 | 100 | 100.0 | |

Lo que se pierde sin artefactos es el núcleo del scoring: `hybrid_service`, `features`, `lstm`/`isoforest_service` y `personal_baseline`. Esos módulos solo se ejercitan con un `POST /eventos` real. **Por eso la cifra del CI no sirve como evidencia del 85 % sin cambios en el CI** (ver sección 7).

### 3.c Agente, suite completa en Windows (`agent`)

| Archivo | Tipo | Stmts | Miss | Ramas | Ramas sin cubrir | % líneas | % ramas | % comb. | Δ |
|---|---|---|---|---|---|---|---|---|---|
| `agent/collectors.py` | producto: colectores (psutil, filesystem, red); dependiente de Windows en ejecución | 305 | 151 | 74 | 46 | 50 | 38 | 48.0 | |
| `agent/main.py` | producto: loop del PEP + CLI | 163 | 63 | 40 | 30 | 61 | 25 | 54.2 | +0.1 |
| `agent/enforcement.py` | producto: enforcement (psutil, `icacls`, Windows-only) | 302 | 110 | 88 | 36 | 64 | 59 | 62.6 | |
| `agent/api_client.py` | producto: cliente HTTP y circuit breaker | 82 | 17 | 16 | 6 | 79 | 62 | 76.5 | |
| `agent/config.py` | producto: config | 110 | 14 | 30 | 17 | 87 | 43 | 77.9 | |
| `agent/event_buffer.py` | producto: buffer JSONL | 82 | 10 | 26 | 6 | 88 | 77 | 85.2 | |
| `agent/process_filter.py` | producto: filtro de procesos | 20 | 1 | 10 | 1 | 93 | 90 | 93.3 | |

## 4. Alcance defendible del 85 %

### 4.1 Qué se mide (propuesta)

**Todo el código del producto que corre en ejecución:**
- `api/app/**` (PDP).
- `scripts/_score_common.py` y `scripts/_audit_common.py`, porque la API los importa en ejecución.
- `agent/**` (PEP), medido **en Windows**, que es su SO soportado.

**Cómo se mide:**
- La API con su suite completa, **con artefactos de modelo**.
- El agente con su suite completa.

**Umbral:** el 85 % se evalúa sobre el **total combinado del producto**. También se reporta por componente, para que no haya un componente débil escondido detrás del otro.

### 4.2 Qué queda fuera del alcance

No son exclusiones con `omit`: estas piezas no son parte de los paquetes medidos. Hay que declararlas por escrito en la entrega.

| Qué | Justificación | Riesgo de lectura "inflar" |
|---|---|---|
| `frontend/` | Otro lenguaje y otra herramienta (vitest). No contiene lógica de negocio (invariante de). Ver la sección 6. Se propone declararlo con un umbral propio. | **Medio.** Hay que declararlo explícitamente, no omitirlo en silencio. |
| `scripts/` demos y casos (`demo_*.py`, `caso_*.py`, `simulator.py`, `simulate_day_pass.py`, `ensayo_*.py`), `scripts/benchmark/`, `scripts/evidencia/` | Herramientas de demo, ensayo y análisis offline. No forman parte del sistema desplegado. | Bajo |
| `scripts/generar_word_*.py` (15), `catalogo_acciones.py`, `extract_user_events.py` | Generadores de documentos y utilidades de análisis. No forman parte del sistema. | Ninguno |
| Notebooks `Fase1`–`Fase6` y `Auditoria*`, más `export_clue_combinado.py` y `export_train_references.py` | Pipeline de entrenamiento offline, no testeable de forma unitaria como código de aplicación. Se valida con `Auditoria*` y `run_regression_test.py`, que conviene citar como evidencia de otro tipo. Los dos `export_*` los dispara el scheduler (RF-20) como subproceso. | **Bajo-medio.** `export_clue_combinado.py` es el adapter de RF-19 hacia el pipeline. Conviene nombrarlo explícitamente como parte del pipeline offline. |
| `scripts/run_regression_test.py`, `smoketest_jsonb_determinism.py` | Son tests o herramientas de validación, no código bajo prueba. | Ninguno |
| `scripts/manage_agent_key.py`, `backfill_hash_chain.py`, `verify_hash_chain.py`, `run_reentrenamiento_task.py` | CLIs de mantenimiento que escriben en Redis/Postgres reales. No los carga la API ni el agente. | **Medio.** `manage_agent_key.py` es la única forma de dar de alta y revocar credenciales de agente (RF 2.3), así que un evaluador puede considerarlo parte del producto. Recomendación: declararlo como herramienta operativa fuera de alcance o, mejor, sumarle 2-3 tests unitarios (lógica de hash y alta/revocación con Redis falso, esfuerzo S). |
| `iam_mock/` | Doble de prueba del IAM (servicio mock), no producto. | Bajo |
| `ml_core/` | Entrenamiento offline aparte. documentación de trabajo previa (no incluida) lo deja fuera de alcance. | Bajo |
| `legacy/`, `docker_config/` | Código muerto y Docker deprioritizado. | Ninguno |

### 4.3 Exclusiones dentro del código medido (`.coveragerc_alcance`)

| Exclusión | Justificación | Efecto | Riesgo |
|---|---|---|---|
| `if __name__ == "__main__":` (`agent/main.py:353`) | Es solo el envoltorio `sys.exit(main())` del entrypoint. Es una exclusión estándar de coverage. | −1 línea | Ninguno |
| `def load_lstm_split_arrays` (`scripts/_audit_common.py:18-48`) | La API no la llama. Su único uso es `scripts/evidencia/ablacion_orden_lstm.py`, que es offline. Vive en el módulo compartido por conveniencia. | −19 líneas y −4 ramas | **Bajo-medio.** Es código no ejecutado por el producto, no código sin test. Lo más limpio, en otra sesión, sería mover la función a `scripts/evidencia/`. |

### 4.4 Exclusiones rechazadas (RIESGO ALTO, no aplicar)

Los módulos siguientes son producto, y su bajo % se debe **solo a que faltan tests**: todos se pueden testear con mocks. Excluirlos sería inflar el número.

| Módulo | Por qué tentaría excluirlo | Por qué no |
|---|---|---|
| `history_store.py` | "Depende de Postgres real" | Persistencia del historial (RF-19/22, drift, auditoría). Se puede testear con un engine falso o con Postgres en contenedor. |
| `reentrenamiento_scheduler.py`, `metricas_service.py` | "Lanzan notebooks y subprocesos" | RF-20/21 son requisitos del producto. Los subprocesos y las métricas se pueden mockear. |
| `notifications.py` (Gemini, SMTP) | "Servicio externo" | Ya hay tests con SMTP falso. Gemini se mockea igual. |
| `agent/collectors.py`, `agent/enforcement.py` | "Windows / psutil / `icacls`" | Se miden en Windows, su SO real. psutil y `subprocess.run` ya se falsean en tests existentes. |

**Cuánto inflarían:**
- Excluir esas cuatro piezas de la API llevaría la API completa de 79.2 % a ~89.5 % combinado.
- Excluir `collectors` y `enforcement` llevaría el agente de 62.3 % a ~71.5 %.

Las dos cifras serían **indefendibles** ante un evaluador.

### 4.5 Resultado con el alcance propuesto

**Producto: 76.6 % de líneas, 61.0 % de ramas, 73.7 % combinado.** Por componente:

| Componente | % líneas | % ramas | % combinado |
|---|---|---|---|
| API | 81.6 | 67.4 | 79.2 |
| Agente | 65.6 | 50.0 | 62.3 |

**No se llega al 85 %, ni en líneas ni en combinado.**

## 5. Brecha y plan de tests

### Cuánto falta para el 85 %

| Meta | Universo | Cubierto hoy | Necesario | **Faltan** |
|---|---|---|---|---|
| Producto, combinado | 4190 unidades (3424 sentencias + 766 ramas) | 3090 | 3562 | **+472 unidades** |
| Producto, solo líneas | 3424 líneas | 2623 | 2911 | **+288 líneas** |
| API sola, combinado | — | 2250 / 2842 | 2416 | **+166** |
| API sola, solo líneas | — | — | — | **+81 líneas** |
| Agente solo, combinado | — | 840 / 1348 | 1146 | **+306** |
| Agente solo, solo líneas | — | — | — | **+207 líneas** |

### Plan de tests

Los módulos están ordenados por **ganancia sobre esfuerzo**. Pesos del esfuerzo:
- S = 1 (~½ día).
- M = 3 (~1-1½ días).
- L = 8 (~3 días).

La "ganancia" es el máximo recuperable: las líneas más las ramas sin cubrir del módulo. En la práctica conviene esperar recuperar ~85-90 % de eso.

| # | Módulo | Unidades sin cubrir | Qué falta | Tipo de test | Esfuerzo | Ganancia/esfuerzo |
|---|---|---|---|---|---|---|
| 1 | `agent/collectors.py` | 197 | `SignalLimiter.allow` (89-108); `FileSystemCollector` completo: snapshot, poll, renames, inaccesible (125-208); ramas de Process/App/Network; `resolve_country`/`is_local_ip` y sus providers (535-641) | Unitarios con `tmp_path` (archivos reales en un temporal), `time.monotonic` falso y `psutil.Process` falsos. El patrón ya existe en `test_collectors_snapshot.py` y `test_process_filter.py`. | M | **65.7** |
| 2 | `api/app/scoring/history_store.py` | 134 | Los writers y readers de Postgres. Hoy `conftest.py` los neutraliza **a propósito** (aislamiento). | Unitarios con `get_engine` reemplazado por un engine falso (`MagicMock` de `begin()`/`connect()`/`execute`) que verifique parámetros y mapeo de filas. Alternativa más fuerte: integración con Postgres en contenedor (L). | M | **44.7** |
| 3 | `agent/config.py` | 31 | Validaciones y ramas de `validate()` y parsing de env/args (232-270) | Unitarios puros | S | **31** |
| 4 | `agent/main.py` | 93 | `handle_signal` (rama de buffer, tipos inesperados en la respuesta, confirmación), `run()` (242-300), modo de limpieza de overrides (339-350) | Unitarios con `ScoringClient` y `Enforcer` falsos; un ciclo de `run()` cortado por excepción o flag | M | **31** |
| 5 | `api/app/scoring/reentrenamiento_scheduler.py` | 81 | `debe_reentrenar` y ramas de ventana; `ejecutar_pipeline_reentrenamiento`, `_tick`, loop (200-282) | Unitarios async con `asyncio.create_subprocess_exec` falso y config en Redis falso | M | **27** |
| 6 | `api/app/scoring/redis_state.py` | 25 | Ramas de `_InMemoryRedis` y de (de)serialización de blobs viejos (335-354, 507-512) | Unitarios | S | **25** |
| 7 | `api/app/scoring/notifications.py` | 73 | `_generar_narrativa_gemini` (211-270: timeout, fallback de modelo, respuesta vacía), ramas de formato | Unitarios con cliente Gemini o HTTP falso. `GEMINI_API_KEY` ficticia en el test, sin red. | M | **24.3** |
| 8 | `api/app/scoring/metricas_service.py` | 72 | `comparar_y_promover` (106-168), `bootstrap_metricas_vigentes` | Unitarios con `calcular_metrica_*`, `history_store` y `reload_artifacts` mockeados. ⚠️ En esta rama está el criterio **viejo**. El glosario documenta un gate nuevo (2026-10-08) que reemplaza este módulo: **escribir estos tests después de mergear ese cambio**, o se tiran. | M | **24** |
| 9 | `agent/api_client.py` | 23 | Ramas de reintento/5xx/timeout y `reset_uid` (90-114) | Unitarios con `requests.Session` falso | S | **23** |
| 10 | `api/app/scoring/schemas.py` | 21 | Validadores (rangos de umbrales, formatos, 35-69) | Unitarios de pydantic | S | **21** |
| 11 | `agent/enforcement.py` | 146 | `_terminate`/`_suspend_marked_processes` (244-340), `resume` (361-410), `_deny_path`/`_backup_acl` (412-468) | Unitarios con psutil falso y `subprocess.run` falso (`icacls`). Ya existe el patrón en `test_enforcement_revert.py`. | L | **18.3** |
| 12 | `api/app/scoring/lstm_service.py` | 17 | `update_lstm_buffer` al cerrar chunk, `compute_lstm_user_risk` sin chunks | Unitarios con artefactos falsos | S | **17** |
| 13 | `api/app/scoring/main.py` | 17 | Lifespan con fallas (78-91: artefacto faltante → `SystemExit`), flags | TestClient con `load_artifacts` que lanza | S | **17** |
| 14 | `agent/event_buffer.py` | 16 | Ramas de TTL y tope, archivo corrupto | Unitarios con `tmp_path` | S | **16** |
| 15 | `routes.py`, `auth.py`, `paths.py`, `dedup_service.py`, `coverage.py` | 41 + 12 + 11 + 7 + 6 | Endpoints de lectura de historial, auditoría y reentrenamiento-log (346-368, 497-535, 606-618), ramas de auth y del override de `paths` | TestClient con `history_store` mockeado y unitarios | M + S… | ~13-17 |
| 16 | `api/app/scoring/hybrid_service.py` | 38 | Ramas de backdated, cobertura y fallos de IAM | TestClient con artefactos (integración) | M | 12.7 |

**Camino mínimo al 85 % combinado del producto (+472).** Contando ~90 % de recuperación:

| Componente | Ítems | Aporte | Llega a | Esfuerzo |
|---|---|---|---|---|
| Agente | 1 (~177) + 3 (~28) + 4 (~84) + 9 (~21) | ~310 | ≈ 85 % del agente | 3M + 2S ≈ 4-5 días |
| API | 2 (~120) + 6 (~22) + 10 (~19) + 13 (~15) | ~176 | ≈ 85 % de la API | M + 3S ≈ 2-3 días |

**Total: ~6-8 días-persona** para llegar a ≥85 % combinado en **los dos** componentes y en el total. Si la meta es solo de líneas (+288), alcanzan los ítems 1, 2, 3, 4 y 6, unos **4-5 días**.

Con el resto (5, 7, 8, 11) se tiene margen. El ítem 8 conviene hacerlo después del merge del gate nuevo.

## 6. Frontend

**Estado:** no hay ningún test. `frontend/package.json` solo tiene `lint` (oxlint) y `build` (`tsc -b && vite build`); no hay vitest, jest ni Testing Library.

**Qué haría falta para medir (no se instaló nada):**
- Dependencias de desarrollo: `vitest`, `@vitest/coverage-v8`, y para los hooks `jsdom` y `@testing-library/react`.
- Script `"test": "vitest run --coverage"`.
- En `vite.config.ts`, el bloque `test: { environment: 'jsdom', coverage: { provider: 'v8', include: ['src/lib/**', 'src/hooks/**'], thresholds: {...} } }`.

**Qué cubrir primero** (lógica pura, la mejor relación ganancia/esfuerzo):
1. `src/lib/`: `riskDiff.ts`, `nivelDisplay.ts` (color e ícono por posición ordinal), `formatFecha.ts`, `featureLabels.ts`, `alertAck.ts`, `dashboardAuth.ts`, `demoNotifications.ts`. Son funciones puras, testeables sin DOM. Esfuerzo S-M.
2. `src/hooks/useNivelOrden.ts`, que ordena los niveles por límite inferior: es la única lógica de dominio que el frontend replica.
3. Después, los hooks de React Query (`useUserScore`, `useUmbrales`…) con `renderHook` y `fetch` falso. Esfuerzo M.
4. Componentes y páginas: de último, o sin hacer.

**Recomendación:** dejar el frontend **fuera del umbral del 85 %, declarándolo explícitamente** en la entrega.
- Justificación: por invariante ("el frontend no contiene lógica de negocio"), el riesgo funcional vive en la API y el agente.
- Para que no se lea como omisión: agregar tests de `lib/` y de `useNivelOrden` con un umbral propio sobre `src/lib/**` (por ejemplo, 80 %). Son ~1-2 días.
- **Riesgo medio** si se omite sin decirlo: el objetivo 9 habla de "código" sin distinguir componentes.

## 7. Integración con CI

No se modificó `ci.yml`. Los cambios que harían falta:

**1. Dependencia de cobertura.** En el job `api`, después de `pip install -r api/requirements.txt`, agregar `pip install pytest-cov`. Otra opción es un `requirements-dev.txt` nuevo, para no mezclarla con las dependencias de ejecución de la EC2.

**2. Versionar el alcance.** Commitear un `.coveragerc` en la raíz con el contenido de `informes_codigo_e75/cobertura/.coveragerc_alcance`:
- `[run]`: `branch = True` y `omit = */tests/*`.
- `[report]`: `exclude_also` con las dos exclusiones de la sección 4.3, `show_missing = True` y `skip_empty = True`.

**3. Medir en los dos pasos de pytest y acumular:**

```yaml
- run: >
    python -m pytest api/tests ... (ignores actuales)
    --cov=api/app --cov=scripts --cov-branch --cov-report=
  env: { SCORING_FAKE_REDIS: "1" }
- run: >
    python -m pytest agent/tests/... (archivos actuales)
    --cov=agent --cov-branch --cov-append --cov-report=
- run: |
    coverage report --fail-under=85
    coverage xml -o coverage.xml
    coverage html -d htmlcov
- uses: actions/upload-artifact@v4
  if: always()
  with: { name: cobertura, path: "coverage.xml\nhtmlcov/" }
```

Notas sobre ese bloque:
- `--cov=scripts` solo registra los módulos de `scripts/` que se importan: hoy, únicamente los dos `_*_common.py`.
- El `--fail-under` va en un paso final de `coverage report` y no en cada pytest, porque `--cov-fail-under` en el primer paso evaluaría solo la API.

**4. Bloqueante: con el CI actual, el umbral fallaría siempre aunque se escriban los tests del plan.** Hoy el CI mide **55 %** (sección 2) por dos razones:
- **API sin artefactos.** Los tests de scoring se saltean o se ignoran, y la API queda en 63 %. Opciones:
  - a. Versionar los artefactos o publicarlos como release asset. Son ~5 MB: `scripts/models` 3.2 MB, `data/feature` 1.4 MB, `models/score_hibrido` 0.4 MB. Requiere una decisión del autor, porque hoy no están versionados a propósito.
  - b. Un fixture que entrene modelos diminutos sintéticos en el CI. Esfuerzo L y se aleja del modelo real.
  - c. Aceptar que el gate del CI se evalúe sobre la API sin artefactos, con un umbral propio más bajo, y que el 85 % se demuestre con el reporte local completo.
- **Agente.** El CI corre solo 4 archivos en Linux (38 % del agente). Lo más simple es un job `agent` con `runs-on: windows-latest` que corra los 86 tests (~3 s) y suba su propio `.coverage` para combinar.

**Recomendación:** opción (a) o (c) para la API y un job `windows-latest` para el agente. Sin esos cambios, `--cov-fail-under=85` en el CI es una puerta que nunca abre.

**5. Opcional.** Publicar un resumen en `$GITHUB_STEP_SUMMARY` (`coverage report --format=markdown >> $GITHUB_STEP_SUMMARY`) para que el número se vea en cada corrida sin descargar el artefacto.

## Veredicto

**Hoy no se cumple el 85 %, con ningún alcance defendible.**

| Alcance (propuesto, sección 4) | % líneas | % combinado (líneas + ramas) |
|---|---|---|
| Producto: API con artefactos + agente en Windows | 76.6 | 73.7 |
| API | 81.6 | 79.2 |
| Agente | 65.6 | 62.3 |
| Lo que el CI puede medir hoy | 59 | 55 |

La única forma de "llegar" con el código actual sería excluir módulos del producto que no tienen tests (persistencia, scheduler, notificaciones, colectores, enforcement). Eso lleva la API a ~89 %, pero es exactamente la inflación que un evaluador rechazaría (sección 4.4).

**Trabajo que falta:**

| Meta | Qué falta | Esfuerzo |
|---|---|---|
| 85 % de líneas en el producto | +288 líneas | ~4-5 días-persona |
| 85 % combinado en API, agente y total | +472 unidades | ~6-8 días-persona |

El plan de la sección 5 cubre las dos metas, sobre todo con unitarios con mocks. El orden es:
1. `collectors`.
2. `history_store`.
3. `agent/config`.
4. `agent/main`.
5. `redis_state`, `schemas` y `api_client`.

**Además, para que la evidencia salga del CI:**
- Resolver los artefactos de modelo en el CI.
- Correr el agente en `windows-latest`.
- Versionar el `.coveragerc` con el alcance.

Todo esto es aproximadamente ½-1 día más. El ítem de `metricas_service` conviene posponerlo hasta mergear el gate nuevo (2026-10-08).

El frontend se recomienda declararlo fuera del umbral, con un umbral propio sobre `src/lib/` (~1-2 días si se quiere mostrar algo).
