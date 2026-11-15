# Cobertura de código ≥ 85 % y CI (D6)

Rama `e75/cobertura`, creada desde `e75/integracion` (D2, D3 y D4) y con `e75/integracion` mergeada después de D5 (`aea1b9f`). Fecha: 2026-10-09.

Parte de `01_cobertura.md` (C1): alcance §4, exclusiones §4.3 y plan §5.

Reglas que se respetaron:
- Sin push.
- Nada con efecto real: Redis falso, sin Postgres, SMTP, Gemini ni IAM, sin `icacls`, y `DEMO_ROOT` apuntado a `tmp_path`.
- No se modificó código de producción.
- No se tocó `metricas_service.py` ni se le escribieron tests.

**Resultado:** las dos metas se cumplen con margen.

| Componente | % líneas antes | **% líneas después** | % combinado antes | % combinado después |
|---|---|---|---|---|
| API (suite completa, con artefactos) | 84.18 | **91.52** | 82.44 | 89.61 |
| Agente (suite completa, Windows) | 69.44 | **89.34** | 66.31 | 88.14 |
| API en el CI (sin artefactos, 4 `--ignore`) | — | 77.70 | — | 75.71 |

- "Antes" es `e75/integracion` con D5, sin los 6 archivos de test nuevos. Se midió con el mismo `.coveragerc` y con la misma suite, quitando esos 6 archivos con `--ignore`.
- El % combinado es (líneas cubiertas + ramas cubiertas) / (sentencias + ramas).

## 1. Alcance y configuración

### `.coveragerc` (raíz, versionado)

**Alcance (C1 §4):**
- `include`: `api/app/*`, `agent/*`, `scripts/_score_common.py` y `scripts/_audit_common.py`.
- `omit`: `*/tests/*`.
- `branch = True`.

**Exclusiones:** solo las dos de C1 §4.3, vía `exclude_also`:
- `if __name__ == .__main__.:`;
- `def load_lstm_split_arrays` (solo la usa `scripts/evidencia/`, offline).

No se aplicó ninguna de las rechazadas en §4.4: `history_store`, `reentrenamiento_scheduler`, `metricas_service`, `notifications`, `collectors` y `enforcement` siguen medidos.

**Cómo se mide cada componente:**
- Se corre `--cov` sin ruta: un `--cov=<ruta>` pisaría el `include`.
- La API y el agente se miden por separado, con su propia suite y filtrando el reporte con `--include`.
- El filtro es necesario porque `api/tests/test_e2e_pdp_pep.py` (D5) importa el agente. Sin `--include`, el reporte de la API mezclaba `agent/*` y daba 72 %.

### Líneas, no combinado

Con `branch=True`, `coverage report --fail-under` y `pytest --cov-fail-under` evalúan el **combinado**. Para la meta de líneas se agregó `scripts/cobertura_lineas.py`:
- lee el `coverage json`;
- imprime una tabla markdown por archivo con % líneas y % combinado;
- sale con 2 si las líneas quedan bajo `--fail-under`.

Lo usan el CI y el script local.

### `requirements-dev.txt`

`pytest==9.1.1`, `pytest-cov==7.1.0`, `coverage==7.16.2`. Son las versiones instaladas en el `.venv`.

### Comandos exactos

Evidencia completa, desde la raíz del repo, en Windows y con los artefactos de modelo en disco:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/cobertura_local.ps1
# opcional: -Python <python.exe>  -RepoRoot <checkout con artefactos>  -FailUnder 85
# salida: reports/cobertura/{api,agente}/{html/,coverage.xml,coverage.json,.coverage} y reports/cobertura/resumen.md
# exit 0 si los dos componentes tienen >= 85 % de lineas y no fallo ningun test
```

El script fija el entorno aislado **dentro del proceso de Python** (`os.environ`), no desde PowerShell. En Windows, una variable de entorno vacía se borra, y `load_dotenv` volvería a leerla del `.env` de la raíz. Se probó en el worktree: exit 0, API 335 passed, agente 177 passed.

Equivalente manual en bash, con el entorno aislado de la regla 3 exportado:

```bash
# API, suite completa con artefactos
COVERAGE_FILE=.coverage.api python -m pytest -q -p no:cacheprovider api/tests --cov --cov-report=
COVERAGE_FILE=.coverage.api python -m coverage json --include="api/app/*,scripts/_score_common.py,scripts/_audit_common.py" -o api.json
python scripts/cobertura_lineas.py api.json --titulo API --fail-under 85

# Agente, suite completa (Windows)
COVERAGE_FILE=.coverage.agent python -m pytest -q -p no:cacheprovider agent/tests --cov --cov-report=
COVERAGE_FILE=.coverage.agent python -m coverage json --include="agent/*" -o agent.json
python scripts/cobertura_lineas.py agent.json --titulo Agente --fail-under 85

# API como el CI (sin artefactos; en el worktree se movieron temporalmente data/feature, scripts/models y models/score_hibrido/*.pkl)
python -m pytest -q api/tests --ignore=api/tests/test_health_ready.py --ignore=api/tests/test_historial_scores_explicacion.py \
  --ignore=api/tests/test_hybrid_service_backdated.py --ignore=api/tests/test_reload_artifacts_endpoint.py --cov --cov-report=
python -m coverage report --include="api/app/*,scripts/_score_common.py,scripts/_audit_common.py" --fail-under=75
```

**Nota sobre la medición en el worktree:**
- En el worktree no había artefactos. Se copiaron (todos gitignored) desde REPO: `data/feature/*.pkl`, `scripts/models/*` y `models/score_hibrido/*.pkl`.
- Por eso no hizo falta `SCORING_REPO_ROOT`, y `scripts/_*_common.py` se midieron desde el worktree.
- Ningún archivo de artefactos quedó versionado.

## 2. Tablas antes/después por archivo

### 2.a API (suite completa, con artefactos)

| Archivo | Stmts | Miss antes | % líneas antes | % comb. antes | Miss después | % líneas después | % comb. después |
|---|---|---|---|---|---|---|---|
| `api/app/scoring/artifacts.py` | 63 | 3 | 95.2 | 92.8 | 3 | 95.2 | 92.8 |
| `api/app/scoring/auth.py` | 124 | 3 | 97.6 | 96.7 | 3 | 97.6 | 96.7 |
| `api/app/scoring/config_store.py` | 147 | 4 | 97.3 | 96.1 | 4 | 97.3 | 96.1 |
| `api/app/scoring/coverage.py` | 13 | 3 | 76.9 | 68.4 | 3 | 76.9 | 68.4 |
| `api/app/scoring/dedup_service.py` | 23 | 4 | 82.6 | 74.1 | 4 | 82.6 | 74.1 |
| `api/app/scoring/drift_service.py` | 35 | 1 | 97.1 | 95.9 | 1 | 97.1 | 95.9 |
| `api/app/scoring/explainability.py` | 20 | 0 | 100.0 | 100.0 | 0 | 100.0 | 100.0 |
| `api/app/scoring/features.py` | 78 | 1 | 98.7 | 97.8 | 1 | 98.7 | 97.8 |
| `api/app/scoring/history_store.py` | 181 | 124 | 31.5 | 30.6 | 17 | **90.6** | 91.2 |
| `api/app/scoring/hybrid_service.py` | 188 | 24 | 87.2 | 85.0 | 24 | 87.2 | 85.0 |
| `api/app/scoring/iam_providers.py` | 75 | 0 | 100.0 | 100.0 | 0 | 100.0 | 100.0 |
| `api/app/scoring/iam_service.py` | 38 | 0 | 100.0 | 100.0 | 0 | 100.0 | 100.0 |
| `api/app/scoring/isoforest_service.py` | 30 | 0 | 100.0 | 100.0 | 0 | 100.0 | 100.0 |
| `api/app/scoring/lstm_service.py` | 40 | 14 | 65.0 | 63.0 | 14 | 65.0 | 63.0 |
| `api/app/scoring/main.py` | 72 | 9 | 87.5 | 81.5 | 9 | 87.5 | 81.5 |
| `api/app/scoring/metricas_service.py` | 75 | 54 | 28.0 | 24.2 | 54 | 28.0 | 24.2 |
| `api/app/scoring/notifications.py` | 186 | 16 | 91.4 | 89.8 | 16 | 91.4 | 89.8 |
| `api/app/scoring/paths.py` | 16 | 5 | 68.8 | 62.5 | 5 | 68.8 | 62.5 |
| `api/app/scoring/personal_baseline_service.py` | 38 | 0 | 100.0 | 98.0 | 0 | 100.0 | 98.0 |
| `api/app/scoring/redis_state.py` | 235 | 9 | 96.2 | 92.7 | 9 | 96.2 | 92.7 |
| `api/app/scoring/reentrenamiento_scheduler.py` | 115 | 57 | 50.4 | 47.1 | 6 | **94.8** | 95.4 |
| `api/app/scoring/routes.py` | 321 | 34 | 89.4 | 88.6 | 13 | **96.0** | 94.5 |
| `api/app/scoring/schemas.py` | 247 | 10 | 96.0 | 92.9 | 10 | 96.0 | 92.9 |
| `scripts/_audit_common.py` | 20 | 5 | 75.0 | 75.0 | 5 | 75.0 | 75.0 |
| `scripts/_score_common.py` | 60 | 6 | 90.0 | 89.2 | 6 | 90.0 | 89.2 |
| **TOTAL** | 2440 | 386 | **84.18** | 82.44 | 207 | **91.52** | 89.61 |

Ramas: 383/516 antes y 416/516 después.

### 2.b Agente (suite completa, Windows)

| Archivo | Stmts | Miss antes | % líneas antes | % comb. antes | Miss después | % líneas después | % comb. después |
|---|---|---|---|---|---|---|---|
| `agent/api_client.py` | 90 | 16 | 82.2 | 79.6 | 16 | 82.2 | 79.6 |
| `agent/collectors.py` | 308 | 144 | 53.2 | 51.0 | 0 | **100.0** | 100.0 |
| `agent/config.py` | 120 | 15 | 87.5 | 79.2 | 0 | **100.0** | 100.0 |
| `agent/enforcement.py` | 332 | 92 | 72.3 | 71.0 | 90 | 72.9 | 71.7 |
| `agent/event_buffer.py` | 82 | 10 | 87.8 | 85.2 | 10 | 87.8 | 85.2 |
| `agent/main.py` | 164 | 63 | 61.6 | 54.4 | 2 | **98.8** | 96.6 |
| `agent/process_filter.py` | 20 | 1 | 95.0 | 93.3 | 1 | 95.0 | 93.3 |
| **TOTAL** | 1116 | 341 | **69.44** | 66.31 | 119 | **89.34** | 88.14 |

Ramas: 164/300 antes y 251/300 después.

### 2.c API como la mide el CI (sin artefactos)

**77.70 % de líneas y 75.71 % combinado** (2440 sentencias, 544 sin cubrir). Resultado: 311 passed y 15 skipped.

Lo que falta en esta medición es el núcleo del scoring, que sin artefactos no se ejercita:
- `hybrid_service` 18 %;
- `features` 40 %;
- `lstm_service` y `isoforest_service` 41-50 %;
- `personal_baseline` 20 %.

## 3. Tests agregados (6 archivos, 94 funciones de test y 132 casos con la parametrización)

Suites:
- **API:** 269 → 335 tests (+66).
- **Agente:** 111 → 177 tests (+66).

Cada test afirma resultados, parámetros o efectos.

### Agente

**`agent/tests/test_collectors_unitarios.py` (C1 ítem 1)**
- `Debouncer`, con `time.monotonic` falso:
  - descarta la misma clave dentro de la ventana;
  - aplica el tope por minuto, con log, y lo libera pasado el minuto;
  - una señal rechazada por el tope no queda marcada como vista.
- `FileSystemCollector`, sobre `tmp_path` real:
  - alta, modificación y baja, con el `dedup_key` exacto;
  - renombre inferido por tamaño igual, y alta/baja de distinto tamaño que no es renombre;
  - entrada con `stat()` fallido, que se ignora;
  - `PermissionError` al arrancar y en el sondeo: no crashea y se reporta una sola vez;
  - recuperación del acceso, con su log y sin fabricar eventos.
- `ProcessCollector`, `AppAccessCollector` y `NetworkCollector` ignoran procesos ilegibles, y `poll` de red devuelve `[]` si el barrido falla.
- Reloj simulado:
  - `base_simulada` (ART→UTC, rango);
  - `time_provider` con desfase fijo, que conserva los intervalos reales.
- País e isLocalIP:
  - `resolve_country` (override, recorte y error de lectura);
  - `country_provider` avisa solo cuando cambia;
  - `detect_real_is_local_ip`: RFC1918, loopback, IPv6 e IP inválida, y fail-open, con `psutil.net_if_addrs` falso;
  - `resolve_is_local_ip` y su provider.

**`agent/tests/test_config_validacion.py` (C1 ítem 3)**
- `default_watch_dirs` lee `AGENT_WATCH_DIRS`.
- Cada rechazo de `validate()`: uid vacío, hora fuera de rango, `network_scope` inválido, `watch_dirs` vacío, carpetas inexistentes (sin crearlas) y canal de la API.
- `auto_create_dirs` crea las carpetas dentro de `DEMO_ROOT`, y su env var.

**`agent/tests/test_main_loop.py` (C1 ítem 4)**
- `handle_signal`:
  - una acción confirmable se aplica y se confirma con estado `parcial` y el detalle `FALLO:`;
  - `alertar` no se confirma, y en dry-run tampoco;
  - tipos inesperados en la respuesta → no hay enforcement;
  - sin nivel ni acción → nada;
  - solo nivel → fallback del Enforcer.
- `_confirmar_accion` distingue en el log un error de auth de uno de red.
- `run()` con `ScoringClient`, `flush_pending`, `psutil.process_iter` y `time.sleep` falsos. Verifica:
  - la secuencia `login_successful` → `file_created` → `logout_occured`, con `uid` y `agent_id`;
  - que con el breaker abierto el flush se espacia (2 flushes, no 3).
- `main()`:
  - config inválida → 1, sin conectar;
  - `--revert` con un override imposible de borrar → 1.
- `_configure_logging` agrega el archivo rotado solo si se pide (1 MB × 5).

### API

**`api/tests/test_history_store_engine_falso.py` (C1 ítem 2, RF-19, RF-22)**

Resuelve el choque con el autouse de `conftest.py`:
- Las funciones reales se capturan al importar el módulo de test, porque la colección corre antes que cualquier fixture.
- Solo se reemplaza `get_engine` por un `MagicMock`, que nunca conecta.
- El guard de `create_engine` de conftest sigue activo en todos los tests salvo en los 2 de `get_engine`, que lo sustituyen por un registro falso que tampoco conecta.

Qué verifica:
- **SQL y parámetros de cada función:**
  - upsert de `historial_scores`, con `explicacion` en NULL de SQL y no el string `"null"`;
  - filtros opcionales de `get_historial`;
  - `RETURNING id` del log;
  - `UPDATE` por id;
  - drift: una fila por lado, con `corrimiento_max` = máximo absoluto;
  - `write_evento_crudo`: payload crudo serializado, en una transacción.
- **Política de errores:**
  - los writers tragan la excepción y suben el contador de errores;
  - `get_historial` devuelve `[]`;
  - los listados, `delete_historial` y `contar_eventos_crudos` re-lanzan.
- **`get_engine`:** sin URL lanza `RuntimeError`; con URL crea un único engine con `pool_size=2`, `max_overflow=3` y `connect_timeout=3`.
- No se testearon `write_metrica_modelo`, `marcar_metrica_no_vigente` ni `get_metrica_vigente`: pertenecen al gate de `metricas_service`, que se va a reemplazar.

**`api/tests/test_reentrenamiento_scheduler_decision.py` (RF-18, RF-20)**
- `_dentro_de_ventana`: sin ventana, bordes inclusivos y ventanas que cruzan la medianoche.
- `debe_reentrenar`:
  - flag apagado;
  - tabla vacía = vencido;
  - fuera de ventana;
  - período exacto y período no cumplido;
  - `created_at` tz-aware convertido a hora local.
- `construir_comandos_pipeline`: el adapter va primero y Fase1-6 en orden con `timeout=-1`.
- `ejecutar_pipeline_reentrenamiento` con `python -c` reales y triviales:
  - corre todos los pasos;
  - corta en el primer `returncode != 0`, sin correr el siguiente.
- `_tick`:
  - con el flag apagado no lee el log;
  - dispara como `scheduler-automatico` si el período venció;
  - no dispara si el último reentrenamiento es reciente.
- `loop_reentrenamiento_periodico` sobrevive a un tick que falla y espera `INTERVALO_CHEQUEO_SEGUNDOS`.

**`api/tests/test_rf22_log_reentrenamiento_y_lecturas.py` (RF-22 funcional)**
- Por HTTP, con `history_store` reemplazado por un almacén en memoria:
  - dos `POST /config/reentrenamiento-log` y un `GET` los devuelve, más reciente primero;
  - `limit`;
  - `actor` opcional;
  - un cuerpo incompleto da 422 y no escribe.
- Las 4 lecturas de Postgres (log, drift alerts, auditoría y uids con historial) con Postgres caído (`OperationalError`) → `items=[]` y `postgres_ok=false`.
- Mapeo de filas de drift, auditoría e historial por usuario, con el límite acotado (200 y 365).

### Plan de C1 §5 no ejecutado (por la regla de frenar)

Después de los ítems 1, 3 y 4 (agente) y 2 (API), más los tres pedidos explícitos, los dos componentes ya superaban el 86 % de líneas. Por la regla "medí después de cada módulo y frená" no se escribieron estos:
- `api_client.py` (9) y `event_buffer.py` (14) en el agente;
- `redis_state.py` (6), `schemas.py` (10) y el lifespan de `main.py` (13) en la API.

Quedan como margen disponible: unas 16 + 10 líneas en el agente y unas 9 + 10 + 9 en la API.

## 4. CI (`.github/workflows/ci.yml`)

**Job `api` (ubuntu, Python 3.11):**
- Instala `api/requirements.txt` + `requirements-dev.txt`.
- Corre la misma suite, con los 4 `--ignore`, más `--cov --cov-report=`.
- Después, en un paso `if: always()`:
  - genera `coverage html`, `xml` y `json` con `--include` de la API;
  - escribe la tabla de `cobertura_lineas.py` en `$GITHUB_STEP_SUMMARY`;
  - aplica `coverage report --include=... --fail-under=75`.
- Sube `cobertura-api/` como artefacto.

**Por qué 75:**
- Es el combinado que se mide hoy sin artefactos (75.71), redondeado hacia abajo. `coverage report --fail-under` evalúa el combinado con `branch=True`.
- Es una red contra regresiones, **no** la evidencia del 85 %.
- Los 4 tests del agente que el job ya corría en Linux se mantienen sin cambios.

**Job nuevo `agent-windows` (`windows-latest`, Python 3.11, `shell: bash`):**
- Instala `agent/requirements.txt` + `requirements-dev.txt`.
- Corre `agent/tests` completo con `--cov` (term, XML, HTML y JSON).
- `scripts/cobertura_lineas.py --fail-under 85` sobre el JSON aplica el umbral a **líneas**, y con `tee` deja la tabla en `$GITHUB_STEP_SUMMARY`. `pipefail` está activo con `shell: bash`, así que el exit 2 hace fallar el paso.
- Sube `cobertura-agente/`.
- Se verificó localmente que la suite del agente no depende de que exista `C:/PFI_DEMO`: con `AGENT_DEMO_ROOT` apuntando a una carpeta inexistente da 175 passed y 89.31 % (antes del merge de D5), y no crea nada.

**Otros:**
- No se versionan artefactos de modelo ni `reports/`. `reports/` ya estaba en `.gitignore`.
- YAML validado con `yaml.safe_load`: jobs `frontend`, `api`, `agent-windows` e `infra`.
- **No se corrió en GitHub**, porque no hubo push. El CI usa Python 3.11 y lo local es 3.12. Las cuentas de ramas pueden variar marginalmente. El margen del job `api` es de 0.7 puntos (~20 unidades); si fallara en la primera corrida, bajarlo a 74 con la cifra real del log.

## 5. Validación final en `e75/cobertura` (después del merge de D5)

| Suite | Resultado |
|---|---|
| API completa con artefactos (`scripts/cobertura_local.ps1`) | 335 passed, 0 failed, 0 errors |
| API como el CI (4 `--ignore`, sin artefactos ni `SCORING_REPO_ROOT`) | 311 passed, 15 skipped, 0 failed |
| `agent/tests` (Windows) | 177 passed, 0 failed |

Salida de `coverage report` (TOTAL):

```
API     TOTAL   2440    207    516     74    90%   -> lineas 91.52 %, combinado 89.61 %
Agente  TOTAL   1116    119    300     31    88%   -> lineas 89.34 %, combinado 88.14 %
```

## 6. Texto propuesto para la tesis

### 10.2 Cobertura de código

> La cobertura se mide con `coverage.py` 7.16 (vía `pytest-cov` 7.1), con medición de ramas activada, sobre todo el código del producto que se ejecuta en operación:
> - el Policy Decision Point (`api/app/**`);
> - los dos módulos de `scripts/` que la API importa en ejecución (`_score_common.py`, `_audit_common.py`);
> - el Policy Enforcement Point (`agent/**`).
>
> El alcance está versionado en `.coveragerc`. Las únicas exclusiones son el envoltorio `if __name__ == "__main__":` del entrypoint del agente y la función `load_lstm_split_arrays`, que solo usa un análisis offline. No se excluyó ningún módulo del producto por depender de servicios externos: la persistencia en Postgres, el scheduler de reentrenamiento, los colectores y el enforcement se prueban con dobles (engine SQLAlchemy falso, subprocesos triviales, psutil y `subprocess.run` falsos, carpetas temporales).
>
> Cada componente se mide por separado con su propia suite: la API con los artefactos de modelo entrenados y el agente en Windows, su sistema operativo soportado. El umbral del 85 % se fija sobre cobertura de líneas. La cobertura combinada de líneas y ramas se informa como dato adicional.
>
> | Componente | Pruebas | Sentencias | % líneas | % líneas + ramas |
> |---|---|---|---|---|
> | API (PDP) | 335 | 2440 | **91,5 %** | 89,6 % |
> | Agente (PEP) | 177 | 1116 | **89,3 %** | 88,1 % |
> | **Total** | **512** | 3556 | **90,9 %** | 89,2 % |
>
> El reporte de evidencia (HTML, XML y resumen) se genera con `scripts/cobertura_local.ps1`. En integración continua, el job `agent-windows` exige el 85 % de líneas sobre el agente en cada push. El job `api` mide la API sin los artefactos de modelo, que no están versionados; ahí el núcleo de scoring no se ejercita y el umbral del CI (75 %) funciona como protección contra regresiones, no como evidencia del objetivo.
>
> **Frontend.** El dashboard (`frontend/`) queda fuera del umbral, y se declara así explícitamente. Por una invariante de la arquitectura, el frontend no contiene lógica de negocio: no calcula el score, no aplica el decay ni combina modelos. Solo muestra lo que expone la API y edita la configuración operativa, que la API valida. El riesgo funcional del sistema vive en la API y en el agente, que son los componentes medidos. El frontend se valida con lint y compilación de tipos (`tsc`) en cada push, y de forma manual contra la API.

El total de la tabla se calcula así:
- Líneas: (2233 + 997) / 3556 = 90.83 %.
- Combinado: (2233 + 416 + 997 + 251) / (3556 + 816) = 89.13 %.
- Redondeado en la tabla: 90,9 % y 89,2 %. Si se prefiere no mostrar un total, se puede quitar la fila: la meta se cumple por componente.

### Fila del objetivo 9 en la tabla 13.I

> | 9 | Alcanzar una cobertura de código mínima del 85 % | Cumplido | 91,5 % de líneas en la API y 89,3 % en el agente, medidos por separado con 335 y 177 pruebas automatizadas (sección 10.2). El CI exige el 85 % de líneas sobre el agente en Windows. El frontend, sin lógica de negocio, se declara fuera del umbral. |

### Reemplazo de los marcadores `[[CODIGO: cantidad de pruebas y cobertura]]`

- **Forma larga:** "512 pruebas automatizadas (335 de la API y 177 del agente), con una cobertura de líneas del 91,5 % en la API y del 89,3 % en el agente".
- **Forma corta:** "512 pruebas automatizadas y más del 89 % de cobertura de líneas en cada componente".

## 7. Bloqueos y observaciones

- **Ningún bloqueo.** El agente llegó a la meta, así que no hace falta fallback.
- **Inyección de dependencias:** ninguna. No se modificó código de producción.
- **El CI no se ejecutó en GitHub**, porque no hubo push. El umbral del job `api` (75) tiene 0.7 puntos de margen sobre lo medido localmente en Python 3.12. Ver la sección 4.
- **Tests de `--revert` existentes:** `test_enforcement_revert.py` usa los archivos de override por defecto (`DEMO_ROOT/country_override.txt`). Con `C:/PFI_DEMO` real, `main(--revert)` hace `unlink(missing_ok=True)` sobre los overrides reales de la máquina. Es preexistente y no se tocó. Los tests nuevos usan `dataclasses.replace` para apuntarlos a `tmp_path`.
- **`metricas_service.py` queda en 28 %** a propósito: según C1 §5, sus tests van después del gate nuevo.
- Las cifras de "antes" corresponden a `e75/integracion` con D5. Difieren un poco de C1, que se midió en otra rama: la suite y el `.coveragerc` cambiaron.
