# B1 — Cobertura de tests del backend (E75)

Fecha de medición: 2026-10-08. Rama `test/cobertura-b1`. Herramientas: `pytest` 9.1.1, `pytest-cov` 7.1.0, `coverage` 7.16.2, Python 3.11.9 (Windows 11). Métrica: cobertura de **líneas** (sentencias).

## Resultado

| Condición | API (`api/app/scoring`) | Agente (`agent`) | Total |
|---|---|---|---|
| Línea de base, local con artefactos | 84,2 % (2307 / 364 sin cubrir) | 66,4 % (901 / 303) | 79,2 % (3208 / 667) |
| **Final, local con artefactos** (cifra del documento) | **95,8 %** (2306 / 97) | **95,0 %** (899 / 45) | **95,6 %** (3205 / 142) |
| Final, sin artefactos, comando del CI | 87,3 % (2306 / 294) | 82,8 % (899 / 155)¹ | 86,0 % (3205 / 449) |

¹ En CI solo corren los 6 archivos del agente que no dependen del SO (el resto de `agent/tests` es Windows-only). Esa cifra se midió en Windows con esos 6 archivos; no se ejecutó en Linux en esta sesión.

Las tres cifras finales superan el 85 % pedido. La diferencia entre condiciones está explicada en [Por qué baja sin artefactos](#por-qué-baja-sin-artefactos).

Tests: API 244 → 350 (con artefactos: 350 passed, 0 failed, 0 skipped; sin artefactos: 325 passed, 16 skipped). Agente 86 → 153 (153 passed, 0 failed, 0 skipped).

## Alcance y exclusiones

Archivo `.coveragerc` en la raíz:

- `source = api/app/scoring, agent`. `api/app/scoring/sql/` no es paquete Python y coverage no lo recorre (contiene scripts operativos de migración, fuera de la API).
- `omit`, con su justificación:

| Excluido | Motivo |
|---|---|
| `agent/tests/*` | Código de prueba, no código bajo prueba (decidido con el autor). |
| `agent/main.py` | Loop de sondeo infinito y CLI del agente, atado a señales del SO; se valida con la demo (`ensayo_demo_pep.py`, `demo_exfil.py`). |
| `api/app/main.py` | No es la app real (el entrypoint es `api/app/scoring/main.py`). Hoy no existe; la línea queda por si reaparece. |
| `*/legacy/*` | Código muerto confirmado. Hoy no existe en el repo. |

- `# pragma: no cover` puntual (único cambio a código de producción, solo comentarios, sin cambio de comportamiento):

| Línea | Motivo |
|---|---|
| `agent/enforcement.py`, `_run_icacls` | Ejecuta `icacls` real sobre el SO. El resto del enforcement se mide reemplazando esta función. |
| `api/app/scoring/history_store.py`, `create_engine(...)` en `get_engine` | Conexión real a Postgres. El resto del módulo se mide con un engine falso en memoria. |

**Lo que se pidió excluir y finalmente se mide** (decisión con el autor: criterio mínimo de exclusión):

- Proveedores IAM reales (`iam_providers`, Keycloak incluido): 99 % con los tests existentes, que falsean el HTTP. No hizo falta excluirlos.
- Envío SMTP: `test_notificaciones_smtp.py` ya reemplaza `smtplib.SMTP`.
- Llamada HTTP a Gemini: se mide con `requests.post` falso (`test_narrativa_gemini.py`); la lógica de reintento por 429, timeout y parseo es de decisión y vale medirla.
- Ejecución del pipeline por nbconvert: `ejecutar_pipeline_reentrenamiento(comandos)` acepta comandos inyectados; se testea con `python -c` de un paso.
- Terminación y suspensión de procesos: se miden con procesos psutil falsos. Ningún test toca un proceso real.

Ningún test toca Postgres, Redis, SMTP, Gemini, IAM ni AWS reales: `api/tests/conftest.py` fija `SUPABASE_DB_URL=""`, `SCORING_FAKE_REDIS=1`, `IAM_PROVIDER=none` y hace fallar cualquier `create_engine`. No se reentrenó, no se tocaron artefactos de modelo y no se ejecutó enforcement real.

## Línea de base (antes de los tests nuevos)

Local, con artefactos. API: 244 passed, 0 failed, 0 skipped. Agente: 86 passed, 0 failed, 0 skipped.

| Módulo | Cobertura | | Módulo | Cobertura |
|---|---|---|---|---|
| `history_store.py` | 29 % | | `agent/collectors.py` | 50 % |
| `reentrenamiento_scheduler.py` | 54 % | | `agent/enforcement.py` | 64 % |
| `lstm_service.py` | 63 % | | `agent/api_client.py` | 79 % |
| `notifications.py` | 65 % | | `agent/config.py` | 87 % |
| `paths.py` | 69 % | | `agent/event_buffer.py` | 88 % |
| `coverage.py` | 77 % | | `agent/process_filter.py` | 95 % |
| `dedup_service.py` | 83 % | | | |
| `hybrid_service.py` | 86 % | | | |
| `routes.py` | 89 % | | | |
| `main.py` | 90 % | | | |
| `auth.py` | 93 % | | | |
| resto de la API | 95-100 % | | | |

`debe_reentrenar` (RF-18) no tenía ningún test. RF-22 solo tenía tests de autorización.

## Tests agregados

173 tests nuevos (106 API, 67 agente). Todos verifican resultados con `assert`, no solo ejecutan líneas.

### a. RF-18 — `api/tests/test_debe_reentrenar.py` (31)

| Test | Verifica |
|---|---|
| `test_ventana_diurna_bordes_inclusivos` (×6) | `02:00-05:00`: 01:59 y 05:01 fuera; 02:00 y 05:00 dentro (bordes inclusivos). |
| `test_ventana_que_cruza_medianoche` (×8) | `22:00-02:00`: 21:59 fuera, 22:00/23:59/00:00/01:30/02:00 dentro, 02:01 y 12:00 fuera. |
| `test_sin_ventana_no_restringe` | Ventana `None` no restringe. |
| `test_periodo_tabla_vacia_cuenta_como_vencido` | Sin reentrenamientos previos = vencido. |
| `test_periodo_borde_exacto_y_un_segundo_antes` | 7 días exactos vence; 1 s antes no. |
| `test_periodo_con_fecha_tz_aware_de_postgres` | `created_at` con zona horaria (TIMESTAMPTZ) se compara sin `TypeError` y con el resultado correcto. |
| `test_a_naive_local_respeta_naive_y_convierte_aware` | Conversión a hora local naive. |
| `test_debe_reentrenar_combina_las_tres_condiciones` (×5) | Flag apagado nunca dispara; dentro/fuera de ventana; vencido/no vencido. |
| `test_tick_dispara_si_corresponde` / `_no_dispara_con_flag_apagado` / `_no_dispara_si_el_ultimo_es_reciente` | El tick del scheduler llama a `correr_reentrenamiento("scheduler-automatico", ...)` solo cuando corresponde. |
| `test_loop_sobrevive_a_un_tick_que_falla` | Una excepción en el tick no mata el loop. |
| `test_comandos_pipeline_orden_y_timeout` | Orden export → Fase1-6 → referencias, con `timeout=-1`. |
| `test_ejecutar_pipeline_corta_en_el_primer_fallo` / `_completo` | Corta en el primer returncode ≠ 0 sin correr el siguiente paso. |

### b. RF-19 — `api/tests/test_history_store.py` (17, engine falso en memoria)

La cadena de hashes la calcula el trigger de Postgres `007_add_hash_chain_eventos_crudos.sql`, no Python: `write_evento_crudo` solo hace el `INSERT`. Por eso el test tiene dos partes. Una verifica el `INSERT`. La otra emula el trigger en un doble en memoria con `scripts/backfill_hash_chain.compute_row_hash`, misma fórmula que el trigger, y verifica la cadena con `scripts/verify_hash_chain.verify_uid`. Esa segunda parte está fuera del porcentaje porque `scripts/` no está en `source`.

| Test | Verifica |
|---|---|
| `test_write_evento_crudo_inserta_payload_crudo` | `INSERT INTO eventos_crudos` con uid/ts/tipo; el payload JSON vuelve idéntico (incluye `params.agent_id` y caracteres no ASCII). |
| `test_write_evento_crudo_postgres_caido_no_propaga_y_cuenta` | Postgres caído no propaga y suma 1 al contador de errores. |
| `test_cadena_de_hashes_integra_por_uid` | Génesis `"0"*64`, `prev_hash` = `row_hash` anterior, cadenas independientes por uid, verificación sin errores. |
| `test_cadena_de_hashes_detecta_payload_alterado` | Alterar un payload produce `RUPTURA` en esa fila y "no verificable" en las siguientes. |
| Resto (13) | SQL, parámetros y criterio best-effort de cada función de `history_store`: los writers tragan y cuentan el error; los lectores lo re-lanzan; `NULL` real (no `"null"`) en `explicacion`; filtros de `get_historial`; una fila de drift por lado con `corrimiento_max` en valor absoluto; `metricas_modelo` y su desmarcado. |

### c. RF-22 — log de reentrenamiento

`api/tests/test_history_store.py`: `test_write_reentrenamiento_log_devuelve_id`, `test_write_reentrenamiento_log_postgres_caido_devuelve_none`, `test_update_variacion_metrica`, `test_list_reentrenamiento_log_y_ultimo`, `test_list_reentrenamiento_log_relanza_si_postgres_caido`.

`api/tests/test_reentrenamiento_log.py` (4, endpoint con store en memoria):

| Test | Verifica |
|---|---|
| `test_post_registra_y_get_devuelve_lo_registrado` | POST devuelve el cuerpo y el GET lo lista con los mismos campos y `timestamp` ISO. |
| `test_get_ordena_mas_reciente_primero_y_respeta_limit` | Orden descendente, `limit=2`, `limit=0` se acota a 1, `actor` opcional. |
| `test_post_valida_tipos` | 422 con `cantidad_eventos` no numérica o faltante, sin escribir nada. |
| `test_get_con_postgres_caido_responde_vacio_y_lo_dice` | Postgres caído → 200 con `items=[]` y `postgres_ok=false`. |

### d. Gate de promoción (RF-21) — `api/tests/test_gate_promocion.py` (+2)

Ya estaba commiteado (commit `bae86d2`) y cubría promueve / rechaza por AUC / rechaza por FPR / borde / faltan mundos / corte temporal distinto / puntuado falla. Se agregó:

| Test | Verifica |
|---|---|
| `test_failsafe_faltan_escenarios_no_puntua` | Falta `escenarios.parquet` (con mundos presentes) → fail-safe que nombra solo ese archivo, sin puntuar. |
| `test_failsafe_sin_resultados_de_test_no_puede_verificar_corte` | Sin `isoforest_test_results.parquet` → fail-safe por corte no verificable, sin puntuar. |

### e. Lógica de decisión y módulos con menor cobertura

`api/tests/test_logica_decision.py` (21): `determine_coverage` (IP anónima, cuenta de servicio con umbral estricto `>`, completa, parcial); buffer LSTM (tipo no visto descartado, cierre en el evento 50 sin solape, forma de entrada al modelo); riesgo LSTM de usuario (media acumulada, piso del percentil 95 estricto); `construir_motivo`; `_derivar_detalle`; métricas de latencia (p95); `process_event` con IP anónima (`sin_score`, sin modelos). El modelo LSTM se reemplaza por un error de reconstrucción fijo.

`api/tests/test_features_y_baseline.py` (16): features LSTM por evento (primer evento, cambio de país, tipo no visto, v2 con `log1p` y backdated recortado); agregado diario IsoForest (conteos, horario 7-20, entropía, v2 con zona horaria); reinicio al cambiar de día; percentil IsoForest invertido y anomalía; explicación top-3 sobre 1σ; Welford contra numpy; congelamiento del baseline ante anomalía; z-score y percentil personal; blend; hash de dedup y vencimiento de la respuesta cacheada.

`api/tests/test_narrativa_gemini.py` (15): sin API key no llama; prompt con contexto; cada falla (red, HTTP 500, JSON inválido, respuesta vacía, texto corto) cae al fallback; 429 reintenta una vez y pasa al modelo siguiente; 429 en todos → fallback; timeout total agotado; error inesperado no propaga.

`agent/tests/test_collectors_logica.py` (31): debouncer (ventana y tope por minuto); colector de archivos sobre carpeta temporal (alta, modificación, renombre por tamaño, baja, carpeta denegada que se loguea una vez y se recupera, inaccesible al arrancar); procesos y conexiones con dobles de psutil; hora simulada ART, país e `isLocalIP` declarados con sus avisos de cambio.

`agent/tests/test_enforcement_acciones.py` (36): dispatch por `accion_id` y fallback por nivel; denegación con backup y una sola vez, re-aplicación si otro proceso la revirtió, desistimiento tras un fallo de icacls, backup existente no se regraba, dry-run sin icacls, revert con descarte del backup; terminar (kill si no responde, fallos reales vs. `NoSuchProcess`); suspender (persistencia del estado, ya suspendidos, ejecutable inaccesible); reanudar (registrados, dry-run, errores).

## Cobertura final por módulo

| Módulo | Con artefactos | Sin artefactos (CI) |
|---|---|---|
| `api/app/scoring/artifacts.py` | 95 % | 62 % |
| `auth.py` | 95 % | 94 % |
| `config_store.py` | 97 % | 97 % |
| `coverage.py` | 100 % | 100 % |
| `dedup_service.py` | 100 % | 100 % |
| `drift_service.py` | 95 % | 95 % |
| `explainability.py` | 100 % | 100 % |
| `features.py` | 99 % | 99 % |
| `history_store.py` | 99 % | 99 % |
| `hybrid_service.py` | 96 % | 57 % |
| `iam_providers.py` | 99 % | 99 % |
| `iam_service.py` | 100 % | 100 % |
| `isoforest_service.py` | 100 % | 100 % |
| `lstm_service.py` | 100 % | 100 % |
| `main.py` | 90 % | 83 % |
| `metricas_service.py` | 100 % | 100 % |
| `notifications.py` | 97 % | 96 % |
| `paths.py` | 69 % | 69 % |
| `personal_baseline_service.py` | 100 % | 97 % |
| `redis_state.py` | 95 % | 88 % |
| `reentrenamiento_scheduler.py` | 95 % | 95 % |
| `routes.py` | 91 % | 72 % |
| `schemas.py` | 96 % | 88 % |
| **API** | **95,8 %** | **87,3 %** |
| `agent/api_client.py` | 79 % | 44 %¹ |
| `agent/collectors.py` | 99 % | 91 %¹ |
| `agent/config.py` | 87 % | 73 %¹ |
| `agent/enforcement.py` | 99 % | 96 %¹ |
| `agent/event_buffer.py` | 88 % | 63 %¹ |
| `agent/process_filter.py` | 95 % | 50 %¹ |
| **Agente** | **95,0 %** | **82,8 %**¹ |
| **Total** | **95,6 %** | **86,0 %** |

¹ Subset de 6 archivos del CI; ver nota de la tabla de resultado.

`paths.py` queda en 69 % en ambas condiciones: las líneas sin cubrir son el override por `SCORING_REPO_ROOT` y el `RuntimeError` cuando no encuentra la raíz del repo, caminos de despliegue que no se ejercitan en un checkout normal.

## Tests salteados

Con artefactos, local: **ninguno**.

Sin artefactos (comando del CI, que además ignora 4 archivos con `--ignore`: `test_health_ready.py`, `test_historial_scores_explicacion.py`, `test_hybrid_service_backdated.py`, `test_reload_artifacts_endpoint.py`, porque el lifespan sale con `SystemExit(1)` sin artefactos): **16 salteados**.

| Archivo:línea | Motivo |
|---|---|
| `test_config_auth_y_validacion.py:170`, `test_config_umbrales_put.py:112` | Ejercitan scoring real (`POST /eventos`): necesitan artefactos de modelo. |
| `test_cu04_aprendizaje.py` (5), `test_eventos_recientes_explicacion.py` (1), `test_iam_eventos.py` (3), `test_score_confirmacion.py` (2) | Faltan artefactos de modelo no versionados (`scripts/models`). |
| `test_paridad_features_v2.py` (3) | Sin `artifacts_v2/` ni `data/processed/`. |

### Por qué baja sin artefactos

Los artefactos de modelo (`scripts/models/*`, `models/score_hibrido/*.pkl`) no están versionados. Sin ellos se saltean los tests que hacen `POST /eventos` con scoring real, y quedan sin ejercitar el cuerpo de `hybrid_service._mutate` (líneas 277-430, la combinación ISO/LSTM con decay y piso), la carga de artefactos (`artifacts.py`) y las rutas de lectura que necesitan usuarios ya puntuados (`routes.py`). Las piezas de esa lógica que no necesitan la red neuronal (cobertura, buffer y riesgo LSTM, features, agregado, percentil, baseline personal, explicación, dedup) se testean aparte con dobles y sí cuentan en CI. Igual la API llega a 87,3 % sin artefactos, así que el CI usa `--cov-fail-under=85`.

## CI

`.github/workflows/ci.yml`, job `api`:

- instala `api/requirements-dev.txt` (que incluye `api/requirements.txt` + `pytest-cov`);
- el paso de la API corre con `--cov=api/app/scoring --cov-report=term-missing --cov-fail-under=85`;
- el paso del agente suma `test_collectors_logica.py` y `test_enforcement_acciones.py` (escritos sin depender del SO) y mide `--cov=agent` sin umbral, a título informativo. **No se verificó en Linux en esta sesión**; los 6 archivos pasan en Windows.

## Reproducir

Desde la raíz del repo, con el `.venv` activado y los artefactos de modelo en disco (PowerShell):

```powershell
pip install -r api/requirements-dev.txt
$env:SUPABASE_DB_URL = ""; $env:SCORING_FAKE_REDIS = "1"
Remove-Item .coverage -ErrorAction SilentlyContinue

# Por suite
python -m pytest api/tests -p no:cacheprovider -rs --cov=api/app/scoring --cov-report=term-missing
python -m pytest agent/tests -p no:cacheprovider -rs --cov=agent --cov-report=term-missing

# Total combinado + reportes (htmlcov/ y docs/e75/coverage.xml)
python -m pytest api/tests -p no:cacheprovider --cov --cov-report=
python -m pytest agent/tests -p no:cacheprovider --cov --cov-append --cov-report=term --cov-report=html --cov-report=xml
```

Condición CI (sin artefactos): mismo comando que el paso `api` de `ci.yml`, sobre un checkout limpio:

```powershell
python -m pytest api/tests -v --tb=short -p no:cacheprovider --cov=api/app/scoring --cov-report=term-missing --cov-fail-under=85 --ignore=api/tests/test_health_ready.py --ignore=api/tests/test_historial_scores_explicacion.py --ignore=api/tests/test_hybrid_service_backdated.py --ignore=api/tests/test_reload_artifacts_endpoint.py
```

En esta sesión la condición sin artefactos se midió sobre una copia de los archivos versionados del repo (sin `scripts/models`, `*.pkl` ni datos) en un directorio temporal, con el mismo `.venv`. Los artefactos reales no se movieron.

El reporte HTML queda en `htmlcov/` (ignorado por git) y el XML en `docs/e75/coverage.xml` (versionado, excepción en `.gitignore`); ambos corresponden a la medición final con artefactos.
