# Pruebas funcionales y resultados — insumo para el documento formal (PFI75)

Rama `analysis/pruebas-pfi75`, HEAD `34e20aa`, fecha de ejecución 2026-10-04. Sin cambios a archivos existentes, sin commit.

**Convención.** ✔ = verificado hoy (ejecutado o leído en el código). ◐ = inferido (de docstrings, de docs previos o del contenido de un test, sin que el test lo declare). Las cifras de otras fechas se citan con su archivo y se marcan como documentadas, no re-verificadas.

**Condiciones de ejecución.** `.venv` del repo (pytest 9.1.1), `SCORING_FAKE_REDIS=1`, `SUPABASE_*`, `SMTP_HOST`, `GEMINI_API_KEY`, `REDIS_URL`, `UPSTASH_*`, `IAM_MOCK_URL` vacíos, `IAM_PROVIDER=none`, `SCORING_API_KEY`/`SCORING_ADMIN_KEY` vacías. Sin servicios reales, sin enforcement real. Los artefactos de modelo (`scripts/models/*`, `models/score_hibrido/*.pkl`) sí estaban en disco.

---

## 1. Inventario de tests automatizados ✔

Resumen: 25 archivos en `api/tests/` (220 tests recolectados), 10 en `agent/tests/` (86 recolectados), 0 en frontend, 0 en `iam_mock/`. No hay `pytest.ini`/`pyproject`/`setup.cfg`/`.coveragerc`. "n" = tests recolectados (parametrize expandido); entre paréntesis, cantidad de `def test_`.

### 1.1 `api/tests/` (todos sin dependencia de SO)

| Archivo | n (def) | Tipo | Qué prueba | Artefactos de modelo | RF/RNF/HU/CU — declarado en el test ✔ | Inferido ◐ |
|---|---|---|---|---|---|---|
| `test_aislamiento_postgres.py` | 2 (2) | unitario (infra de test) | La suite no toca una base real | No | – | – |
| `test_auditoria_api.py` | 14 (11) | integración API | Cada `PUT /config/*` deja su fila de auditoría; vectores FNV | No (stub) | RF-17 | – |
| `test_auth_agente.py` | 9 (5) | integración API | Tier de la key del agente en `POST /eventos` | No | RF-10 | RF-02, RNF-03 |
| `test_auth_login.py` | 21 (5) | integración API | `POST /auth/login` rechaza passwords vacías, de ejemplo y placeholders | No | RNF-03 | HU-14 |
| `test_config_aprendizaje_put.py` | 7 (3) | integración API | Rango 1–1000 de `PUT /config/aprendizaje` | No | RF-24, HU-12 | – |
| `test_config_atomicidad.py` | 9 (9) | integración API | Un PUT inválido no altera la política vigente | No (stub) | CU-02 | RF-12, RF-13 |
| `test_config_auth_y_validacion.py` | 59 (7) | integración API | Tier admin, bordes de umbrales/acciones, política nueva aplicada al evento siguiente | Stub; 1 test usa artefactos reales | CU-02, HU-14, RF-12/13/14, RNF-03, RNF-07 | – |
| `test_config_mensajes_niveles.py` | 3 (3) | integración API | Mensaje de rechazo nombra niveles sobrantes y faltantes | No (stub) | HU-06 | RF-13 |
| `test_config_umbrales_put.py` | 7 (7) | integración API | `acciones`/`notif_niveles` alineados con los umbrales | Stub; 1 test usa reales | RF-13 | RF-14 |
| `test_cu04_aprendizaje.py` | 5 (5) | E2E de scoring (`POST /eventos`) | `en_aprendizaje`, excepción de recurso sensible | **Sí** | CU-04, RF-23/25/27, HU-11/13 | RF-24, RF-26 (solo campo API) |
| `test_deploy_flags.py` | 8 (4) | integración | `SCORING_DISABLE_DOCS`, `SCORING_DISABLE_SCHEDULER` | No | – | (infra AWS) |
| `test_drift_service.py` | 5 (5) | unitario | `check_and_rotate_anchor` (drift de baseline personal) | No | – | RNF-11 (parcial) |
| `test_eventos_recientes_explicacion.py` | 2 (2) | integración | Cada evento reciente trae top-3 features | 1 test sí | HU-05 | RF-09, RNF-11 |
| `test_health_ready.py` | 3 (3) | contrato / integración | `/health/ready` 200/503, `/health` sigue 200 | **Sí** (lifespan) | – | RNF-05 |
| `test_historial_scores_explicacion.py` | 1 (1) | integración | Cierre de día persiste explicación y motivo | **Sí** | HU-15 | RF-09 |
| `test_hybrid_service_backdated.py` | 1 (1) | regresión | Guard de evento backdated en `_mutate` | **Sí** | – | RF-04 |
| `test_iam_eventos.py` | 3 (3) | integración | IAM caído no rompe `POST /eventos`; rol visible en score | **Sí** | HU-16, RF-28, RF-30 | RF-29 |
| `test_iam_providers.py` | 15 (14) | unitario | Providers y singleton `get_iam_provider` (default `none`) | No | HU-16 | RF-28 |
| `test_iam_service.py` | 6 (6) | unitario | Cache + fail-safe del wrapper | No | HU-16 | RF-29 |
| `test_notificaciones_smtp.py` | 6 (6) | unitario | SMTP mockeado, debounce, cooldown | No | RF-15, HU-07 | – |
| `test_reentrenamiento_backup.py` | 6 (5) | unitario | Backup/restauración de artefactos si no hay promoción | No | RF-21 | RF-20 |
| `test_reload_artifacts_endpoint.py` | 4 (4) | integración | `POST /admin/reload-artifacts` | **Sí** | – | RF-21 |
| `test_require_agent_key.py` | 8 (7) | unitario | `require_agent_key` directo (revocada → 401, etc.) | No | – | RF-02, RNF-03 |
| `test_score_confirmacion.py` | 2 (2) | integración | `GET /usuarios/{uid}/score` expone última confirmación | **Sí** | RF-10 | RF-16 |
| `test_scoring_reglas.py` | 14 (9) | unitario puro | `_score_common` (decay, niveles, regla de piso) y validación de umbrales | No | – | RF-04, RF-05, RF-06 |
| `conftest.py` | – | infra | Bloquea Postgres/SMTP/Gemini; fixture `artefactos_stub` | – | – | – |

### 1.2 `agent/tests/` (unitarios; fingen `psutil`/`subprocess`; sin artefactos)

| Archivo | n (def) | Qué prueba | Declarado ✔ | Inferido ◐ |
|---|---|---|---|---|
| `test_circuit_breaker.py` | 6 (6) | Breaker 401/403 permanente vs. 5xx transitorio | – (docs: "RF 2.3") | RF-02, RNF-05 |
| `test_collectors_snapshot.py` | 15 (15) | Collectors reciben snapshot de procesos | – (auditoría P1) | RF-01 |
| `test_config_demo_root.py` | 5 (5) | `DEMO_ROOT`/`AGENT_DEMO_ROOT` | – (auditoría S3/B2) | RNF-04 (agente solo en `DEMO_ROOT`) |
| `test_confirmacion_estado.py` | 14 (11) | Estados ejecutado/sin_cambios/fallido/parcial | RF-10 | RF-07 |
| `test_enforcement_revert.py` | 10 (10) | `revert()`/reanudar procesos distinguen "nada que hacer" de fallo | RNF-06 | RF-11 |
| `test_event_buffer_4xx.py` | 13 (5) | 4xx definitivo no se bufferiza | RNF-05 | RF-02 |
| `test_event_buffer_oserror.py` | 4 (4) | `OSError` del buffer no corta el loop | RNF-05 | RF-02 |
| `test_event_factory_contract.py` | 3 (3) | Keys del evento agente→API (contrato de esquema) | – (invariante CLAUDE.md) | RF-01, RNF-09 (parcial), RNF-08 |
| `test_no_reversible.py` | 2 (2) | Agente informa que terminar procesos no es reversible | HU-04 | RF-11 |
| `test_process_filter.py` | 14 (14) | `matches_process_filter` | – (auditoría M2) | RF-01, RF-10 |

### 1.3 Otros
- **Frontend**: `package.json` solo define `dev`, `build`, `lint` (`oxlint`), `preview`. Sin vitest/jest ni `*.test.*`. Validación = lint + `tsc -b` + build ✔.
- **`iam_mock/`**: sin tests ✔.
- **Scripts de ensayo** (`scripts/ensayo_*.py`, `smoketest_jsonb_determinism.py`, `run_regression_test.py`): no son pytest; ver §3 y §5.

### 1.4 Agrupación por tipo (cantidad de tests recolectados)

| Tipo | Archivos / tests |
|---|---|
| Unitario | api: aislamiento, drift, iam_providers, iam_service, notificaciones, reentrenamiento_backup, require_agent_key, scoring_reglas (≈57 tests); agent: los 10 archivos (86) |
| Integración API (TestClient, Redis fake) | api: auditoria, auth_agente, auth_login, config_* (5 archivos), deploy_flags, eventos_recientes, health_ready, historial_scores, iam_eventos, reload_artifacts, score_confirmacion (≈150) |
| E2E de scoring (modelos reales en proceso) | `test_cu04_aprendizaje.py` (5) + los que hacen `POST /eventos` con artefactos reales |
| Regresión | `test_hybrid_service_backdated.py` (1) en pytest; `scripts/run_regression_test.py` fuera de pytest (§3) |
| Contrato / esquema | `test_event_factory_contract.py` (3), `test_health_ready.py` (contrato `/health` vs `/health/ready`), validación de rangos en `test_config_*` |

La suma por tipo es aproximada (◐): un archivo puede caer en dos categorías; el total exacto es 220 + 86 = 306 ✔.

---

## 2. Ejecución de suites ✔

| Comando | Resultado | Tiempo |
|---|---|---|
| `pytest api/tests` — comando exacto del CI (4 `--ignore`) | **211 passed**, 0 failed, 0 skipped, 66 warnings | 21.4 s (pytest) / 23 s pared |
| `pytest api/tests` completo (con artefactos en disco) | **220 passed**, 0 failed, 0 skipped, 78 warnings | 18.1 s / 19 s |
| `pytest agent/tests` completo (Windows local) | **86 passed** | 0.97 s / 2 s |
| `pytest` 4 archivos de agente del CI | **23 passed** | 0.58 s |
| `npm run lint` (oxlint) | sin errores (salida sin hallazgos) | 2 s |
| `npm run build` (`tsc -b && vite build`, `VITE_API_URL=/api`) | OK; advertencia de chunk >500 kB (recharts, ya documentado en CLAUDE.md) | 11 s |
| `scripts/ensayo_demo_pep.py` (in-process, `SCORING_DISABLE_TIME_WINDOW=1`) | rc=0; curva 46 eventos: primer `bajo` #2, `medio` #1, `alto` #15, `critico` #44; cobertura `parcial` | 7 s |

Observaciones:
- 211 = 220 − 9 tests de los 4 archivos que el CI ignora (3+1+1+4) ✔. Con artefactos presentes, los skips que el CI sufre sin ellos pasan: acá 0 skipped. CLAUDE.md documenta 198 passed + 13 skipped en árbol limpio sin artefactos (◐, no re-verificado: requeriría ocultar artefactos).
- Test más lento: `test_aislamiento_postgres.py::test_suite_pasa_con_url_invalida_en_el_entorno` (10.6 s; lanza pytest anidado).
- `git status` tras ejecutar: sin cambios a archivos rastreados (`frontend/dist/` está en `.gitignore`).
- Efectos secundarios colaterales en logs: `history_store` loguea "No se pudo persistir eventos_crudos" por Postgres deshabilitado (esperado, best-effort).
- **Cobertura**: no configurada. `pytest-cov`/`coverage` no están en `api/requirements.txt` (solo `pytest==9.1.1`) ni en `.venv`. No se instaló nada. No hay cifra de cobertura.
- **Hallazgo**: `ensayo_demo_pep.py` con parámetros por defecto falla con `422` si el reloj real es anterior a la hora simulada (11:00 ART = 14:00 UTC): los eventos quedan más de 5 min en el futuro (`TIME_MAX_FUTURE`, `schemas.py:17`). Con `--sin-override` falla igual tras ~7 eventos (45 s × n supera la ventana de 5 min). Solo corre completo con `SCORING_DISABLE_TIME_WINDOW=1` (variable que `run_regression_test.py` sí fija internamente). El script quedó desactualizado respecto de la validación de ventana de tiempo (agregada 2026-08-28, `docs/general/rf_validacion_esquema_fix_ventana_tiempo_regresion_20260828.md`).
- En el ensayo, la acción en `alto` sale `terminar demo_exfil` y en `critico` `terminar + denegar carpeta`: refleja el mapeo default de código (`ACCIONES_DEFAULT`), no el override de Redis (`alto→alertar`), porque corre con Redis fake. Es consistente con el riesgo ya documentado en CLAUDE.md.

---

## 3. `scripts/run_regression_test.py`

**Qué compara** ✔ (leído): reproduce historiales reales por `POST /eventos` sobre un `TestClient` in-process y compara el `risk_score_hibrido` online contra el offline, en dos chequeos:
1. Fechas documentadas: `reports/score_hibrido/ejemplos_decaimiento.csv`, último valor del día por uid.
2. Convergencia de historial completo: uid `big-maroon-lynx-radiocontroller` (~59 000 eventos), último día vs. `data/processed/score_hibrido/score_hibrido_final.csv`.

**Criterio vigente** ✔: `TOLERANCE = 0.05` (cobertura offline `parcial`: match exacto); `FULL_HISTORY_TOLERANCE = 0.5`. Diferencias con blend personal activo (`total_events >= umbral_aprendizaje`) o cobertura `completa` se marcan `[WARMUP]` y no cuentan. Sale con rc=1 ante `MISMATCH` o `FALTA`. Fija `SCORING_FAKE_REDIS=1` y `SCORING_DISABLE_TIME_WINDOW=1`; exige `SCORING_API_KEY`/`SCORING_ADMIN_KEY` vacías.

**Estado de ejecución hoy: NO ejecutado — insumos ausentes** ✔. Existen los `.jsonl` de `reports/score_hibrido/regresion_fase7/` y los artefactos, pero faltan `reports/score_hibrido/ejemplos_decaimiento.csv` (solo existe en `ml_core/reports/score_hibrido/`) y `data/processed/score_hibrido/score_hibrido_final.csv` (no existe en el árbol). Regenerarlos exige el pipeline de scripts (`export_train_references.py`, `extract_user_events.py`, Fase6), fuera de alcance de esta tarea de solo lectura. Duración documentada de la corrida completa: 17–58 min.

**Último resultado documentado** (`docs/general/sesion_fix_auditoria_v7_20260928.md`, 2026-09-28; ◐ no re-verificado): `FALLO`, 6 discrepancias.

| uid | fecha | esperado | actual | diff |
|---|---|---|---|---|
| digital-harlequin-possum-procuratorfiscal | 2020-05-15 | 97.198663 | 95.104571 | 2.094091 |
| ídem | 2020-05-19 | 96.917058 | 92.935623 | 3.981435 |
| ídem | 2020-05-20 | 97.007119 | 92.378101 | 4.629019 |
| ídem | 2020-05-22 | 96.700776 | 90.826723 | 5.874053 |
| ídem | 2020-09-08 | 98.742049 | 97.725902 | 1.016147 |
| big-maroon-lynx-radiocontroller | 2022-09-29 | 31.421232 | 49.477848 | 18.056616 |

- Los 5 de harlequin son idénticos a `docs/general/sesiones_44.md` (2026-08-21) y `sesiones_45.md`; causa documentada: blend personal de Fase 2a (decisión de diseño, no regresión del modelo).
- big-maroon: diff 17.848694 (2026-08-21) → 18.056616 (2026-09-28), **cambio sin atribuir** en los docs. Antes de Fase 2a el mismo caso daba diff 0.920245.
- `docs/general/auditoria_requerimientos_v7_20260928.md:388` conserva `REGRESSION_RESULT_PLACEHOLDER`. No hay corrida documentada posterior al 2026-09-28.
- Conclusión honesta para el capítulo: el gate de regresión **no está en verde** contra el criterio de 0.05; la divergencia es conocida y atribuida a Fase 2a salvo el delta de big-maroon.

---

## 4. CI (`.github/workflows/ci.yml`) ✔

Disparadores: `push` y `workflow_dispatch` (sin `pull_request`). `permissions: contents: read`, `concurrency` con cancelación. Sin secrets ni AWS.

| Job | Runner / timeout | Pasos | Qué verifica |
|---|---|---|---|
| `frontend` | ubuntu, 15 min | `npm ci`, `npm run lint`, `npm run build` (Node 24, `VITE_API_URL=/api`) | Lint, type-check y build |
| `api` | ubuntu, 30 min, Python 3.11 | `pip install -r api/requirements.txt`; pytest `api/tests` con `SCORING_FAKE_REDIS=1` y 4 `--ignore` (`test_health_ready`, `test_historial_scores_explicacion`, `test_hybrid_service_backdated`, `test_reload_artifacts_endpoint`); `pip install psutil`; pytest de 4 archivos de agente (`test_no_reversible`, `test_confirmacion_estado`, `test_event_buffer_oserror`, `test_event_factory_contract`) | Suite de API sin artefactos (stub de config) y subconjunto del agente independiente del SO |
| `infra` | ubuntu, 15 min, Terraform 1.16.4 | `terraform fmt -check -recursive`, `init -backend=false`, `validate` | Formato y validez del Terraform; sin plan ni apply |

**Lo que el CI no cubre**: `scripts/run_regression_test.py`; 6 de 10 archivos de `agent/tests`; `iam_mock`, `ml_core`; despliegue; los tests que hacen `POST /eventos` con modelos reales (se saltean sin artefactos); los 4 archivos ignorados (9 tests). Última falla de CI documentada y corregida: 91 passed / 29 failed / 59 errors / 11 skipped en árbol limpio (`docs/general/sesion_fix_ci_tests_sin_artefactos_20261003.md`, ◐).

---

## 5. Scripts de prueba manual / demo

`demo_50/` no existe en la raíz; hay copia archivada en `docs/archivo/demo_50/`. Los docstrings casi no citan RF/CU; la columna RF/CU es declarada (✔) o inferida (◐). Seguridad = riesgo de correrlo contra entorno real.

| Script (`scripts/`) | Escenario | RF/CU | Seguro |
|---|---|---|---|
| `ensayo_demo_pep.py` | Curva de niveles PDP→PEP in-process; independencia de hora real (ver §2) | ◐ RF-03/05/07, CU-01 | **Sí** (Redis fake; ejecutado ✔) |
| `caso_bajo_riesgo.py` (Escena 1) | Usuario normal queda en bajo/medio | ◐ CU-01, RF-05 | Casi: crea archivos en `DEMO_ROOT`, resetea uid |
| `demo_exfil.py` (Escena 2) | Ráfaga real de archivos en `C:/PFI_DEMO/confidencial`, opcional `--vpn RU`; llega a alto/crítico | ◐ CU-01, RF-07/08/10 | **No** sin `--dry-run-enforcement`: mata procesos, `icacls`, overrides de país/IP |
| `caso_app_no_monitoreada.py` (Escena 3) | `app_enabled`/`app_disabled` de Notepad | ◐ RF-01, CU-01 | Casi |
| `catalogo_acciones.py` (Escena 4) | Recorre acciones del catálogo (4 de 6 confirmadas en vivo según docs) | ◐ RF-08, RF-14 | **No** sin precauciones: reconfigura Redis real |
| `caso_conexion_red.py` (Escena 5) | Conexión TCP loopback (`NetworkCollector`) | ◐ RF-01 | Casi |
| `demo_umbrales_config.py` (Escena 6) | GET/PUT `/config/umbrales`, inválido → 400, restauración | ✔ RF-13/14/15/16, CU-02 | Casi: modifica config en Redis real |
| `demo_narracion.py` | Helper de las 6 escenas (banners, `reporte_auditoria`) | – | Solo lectura HTTP |
| `simulate_day_pass.py` | N días de eventos, cierre de día e `historial_scores` | ◐ RF-09, RF-04 | `--dry-run` sí |
| `simulator.py` | Replay de historiales reales `.jsonl` por HTTP | ◐ RF-03/04 | `--dry-run` sí; `--target upstash` gasta cuota |
| `ensayo_concurrencia_redis.py` | N `POST /eventos` concurrentes al mismo uid (retry `WatchError`) | ✔ RNF-07 | No (Redis real) |
| `ensayo_carga_pool_hash_chain.py` | Pool de Postgres vs. trigger de hash chain | ✔ RNF-07 (precedente), ◐ RNF-09 | Solo Postgres de prueba |
| `ensayo_trigger_hash_chain.py` | Microbenchmark del trigger | ◐ RNF-09 | Postgres local (guardrail) |
| `smoketest_jsonb_determinism.py` | `payload::text` estable ante orden de keys | ◐ RNF-09 | Rollback, pero lee `.env` |
| `verify_hash_chain.py` | Recalcula y compara la cadena de `eventos_crudos` | ◐ RNF-09 | Solo lectura sobre Postgres del `.env` |
| `backfill_hash_chain.py` | `UPDATE` retroactivo de `row_hash`/`prev_hash` | ◐ RNF-09 | **No** (escribe) |
| `manage_agent_key.py` | alta/revocar key por agente | ✔ "RF 2.3" it.2 (= RF-02/RF-23 en `auditoria_requerimientos_v7`) | **No** (Redis/Postgres reales) |
| `run_reentrenamiento_task.py` | Una pasada del scheduler + reload | ◐ RF-20/21 | **No** (reentrena y promueve) |
| `run_regression_test.py` | Ver §3 | RF-03/04/05/06 ◐ | Seguro si hay insumos (Redis fake) |

Reportes de las 6 escenas: `docs/general/reportes/` (2026-08-17/18). Guion: `docs/archivo/hoja_comandos_demo_grabada.md`.

---

## 6. Evidencia documentada en `docs/` (resultados y fecha) — ◐ citada, no re-ejecutada

Rutas relativas a `docs/`.

| Tema | Fecha | Archivo | Resultado |
|---|---|---|---|
| Umbral de aprendizaje por percentiles | 2026-08-27 | `general/rf24_25_umbral_aprendizaje_configurable.md` | 291 uids / 8.49 M eventos: tiempo hasta evento 20 → p25 0.58 h, mediana 68.5 h (~2.9 d), p90 2231.7 h (~93 d). Mediana de 11 eventos en el 1.er día; 173/291 (59.5%) con <20 el 1.er día. Validación en vivo (API local vs. Upstash/Supabase): GET=20, PUT 25 persiste, PUT 0 → 400, sin key admin → 403, `POST /eventos` devuelve `umbral_aprendizaje=25` |
| Cierre RF-24/25 | 2026-09-09 | `general/cierre_rf24_25_umbral_aprendizaje_20260909.md` | GET 200/20; PUT 50 → 200; PUT 0 y 2000 → 400; sin key → 403; GET sin key → 401 |
| Timing del chunk LSTM (evento 50) | 2026-09-27 | `general/lstm_chunk1_timing_20260927.md` | 234/291 (80.4%) cierran chunk 1, mediana 191 h (~8 d), p90 2053 h; 57/291 (19.6%) nunca (todos <50 eventos totales) |
| RMS de `personal_risk_percentile` | 2026-08-21 → 2026-09-09 | `general/sesiones_45.md`, `sesiones_46.md`, `sesiones_48.md`, `diagnostico_rms_personal_risk.md`, `rms_personal_risk_beff_ponderado.md`, `verificacion_is_anomaly_origen.md`, `diagnostico_rms_personal_risk_agregacion_20260903.md`, `diagnostico_rms_beff_por_madurez_20260904.md`, `resumen_sesion_3_tareas_20260909.md` | Monte Carlo (k=7): mediana simulada 66.1 (ISO)/65.9 (LSTM). Población 908 uids/11 898 uid-días típicos: mediana 52.2; sesgo concentrado en inmaduros (79.0 con 3–5 días → 51.2 con 100+). Alternativas: `subtract_onetail` (diff maduro −53%, rampa ~2× peor), `max` (mediana 80.6, descartada), B_eff global (diff −95% pero rampa/maduros peor), B_eff por madurez (bucket 100+ de distancia 1.5 a 28.8). Ponderación por `n`: inerte (3.98e-13) |
| 5.A / 5.B / 5.C | 2026-08-26 | `general/diagnostico_decisiones_hybrid_service_20260826.md` | 5.A (piso no persiste en ancla): 0/61 283 filas divergentes en ISO puro; combinado ~43.4%/41.1% bajo supuesto de independencia (estimación analítica, no medición); solo 234/908 (25.8%) llegan a cobertura completa. 5.B (`w_personal` vs. `n` real): 291/908 en techo; 114/291 (39.2%) con algún día congelado; 26/291 (8.9%) con >5% congelados. 5.C: tasas de anomalía 1.76% ISO vs 3.84% LSTM (6 520/169 737) |
| 5.A — gap y rama | 2026-08-26 / 2026-09-04 | `general/gap_5a_dia_intermedio_20260826.md`, `general/diagnostico_mergeabilidad_piso_ancla_xai_20260904.md` | Medición del gap interrumpida por costo de cómputo; rama `feature/piso-ancla-y-xai` (`d032923`): cherry-pick con conflicto en 4/8 archivos, pytest 31/31; `ANCLA_PISO_MINIMO` no aparece en `api/app` hoy |
| Reentrenamiento automático NO promovido | 2026-08-25 | `general/rf20_rf21_corrida_automatica_real_20260825.md` | Corrida real de scheduler: pipeline `exito=True`, ~1 h 50, `cantidad_eventos=30`. `comparar_y_promover` → `promovio=False`: iso 0.007928→0.007928 (empate), lstm 0.115535→0.117471 (**empeora**). Filas `historial_reentrenamientos` id=15, `metricas_modelo` id=21/22; vigentes siguen id=15/16 |
| RF-21 hot-swap y fix ULP | 2026-08-22 | `general/rf21_metricas_hotswap.md`, `general/rf21_fix_ulp_comparacion.md` | "Empata→promueve" con swap verificado por `id()` de `Artifacts`; "empeora→rechaza" con iso fabricado `vigente+0.5`. Ruido de ~1–2 ULP (3.47e-18 iso, 2.50e-16 lstm) hacía fallar el `<=` literal |
| Bug: artefactos pisados antes de decidir | 2026-09-28 | `general/sesion_fix_auditoria_v7_20260928.md` | Backup/restauración (~2.7 MiB), 6 tests nuevos (`test_reentrenamiento_backup.py`); prueba real con hashes sigue pendiente |
| Bug: 4xx definitivos bloqueaban el buffer | 2026-09-28 | idem | Agente descarta 400/413/422; 60 tests agent / 49 api en ese momento |
| Bug: niveles sin `acciones`/`notif_niveles` | 2026-09-28 | idem | PUT que cambia el conjunto de niveles exige las 3 claves, `MSET` atómico |
| Bug: `localhost` lento en Windows | 2026-09-09 | `general/fix_localhost_127001_20260909.md`, `ensayo_latencia_componentes_pipeline_20260909.md`, `profiling_cprofile_pipeline_real_20260909.md` | `localhost` 2067 ms → `127.0.0.1` 16.7 ms (N=5); IAM vía `localhost` 1025 ms vs 9.56 ms. No hay ensayo de latencia de `POST /eventos` posterior al fix |
| Bug: ruido de navegador en `ProcessCollector` | 2026-09-10 | `general/fix_ruido_navegador_coalescencia_20260910.md` | 420 s: 49→41 eventos; navegadores 10→2 (−80%); tiempo a umbral 20: 2.9→3.4 min |
| Bug: validación de `regla_piso` en umbrales | 2026-08-27 | `general/rf13_fix_validacion_regla_piso_umbrales.md` | PUT devolvía 200 y el evento siguiente fallaba 400 |
| Bug: ventana de tiempo rompía la regresión | 2026-08-28 | `general/rf_validacion_esquema_fix_ventana_tiempo_regresion_20260828.md` | `SCORING_DISABLE_TIME_WINDOW` solo dentro del script |
| Bug: login con passwords por defecto (M6) | 2026-10-03 | `general/sesion_fix_m6_login_defaults_20261003.md`, `sesion_fix_m6_placeholders_20261003.md` | `authenticate()` rechaza default/placeholder; cubierto por `test_auth_login.py` |
| Bug: CI sin artefactos | 2026-10-03 | `general/sesion_fix_ci_tests_sin_artefactos_20261003.md` | 91 passed/29 failed/59 errors → fixture `artefactos_stub` |
| Ensayo trigger hash chain / pool | 2026-09-09 | `general/ensayo_pool_hash_chain_20260909.md` | Trigger +0.042 ms media, +0.058 ms p95 (200 INSERTs); concurrencia 1..50: 0 errores de Postgres |
| Crítica híbrido ISO/LSTM | 2026-09-27 | `general/diagnostico_critico_hibrido_iso_lstm_20260927.md` | Correlación ISO/LSTM en 234 uids: Pearson ≈ −0.20, Spearman ≈ −0.20 (p<0.01); `w_iso=0.5` sin respaldo cuantitativo |
| Métricas de modelo sin etiquetas | 2026-10-04 | `dataset_metricas_pfi75.md` §4.4 (raíz) | IsoForest test 97/12 235 anomalías (0.79%); LSTM 1 487/37 254 (3.99%), error medio 0.1248; Jaccard IF–LSTM 0.111 (15 uids comunes); precision/recall/F1 no calculables sin ground truth |
| Demo en vivo (6 escenas) | 2026-08-17/18 | `general/reportes/*.md`, `resumen_historico.md` | Dos bugs de infraestructura de demo (estado sucio de `demo-pfi`; ring-buffer saturado, 30→30 vs. 1→26 corregido); escena 2 con uid reseteado: `medio→bajo→medio`, sin llegar a crítico |
| Verificación de requerimientos | 2026-10-03 | `verificacion/00_resumen.md` | 30 RF (28 Impl., 2 Parcial: RF-02, RF-21) y 13 RNF (5 Impl., 5 Parcial, 1 No impl., 2 No verificable) |
| Infra AWS | 2026-09-29 | `infra/sesion_infra_deploy_v1_20260929.md`, `sesion_infra_deploy_scripts_20260929.md` | EC2 `stopped`; scripts probados solo en `-DryRun`; runbook de demo sin corrida registrada |

---

## 7. Decisiones tomadas a partir de resultados

| # | Resultado observado (fecha, archivo) | Decisión |
|---|---|---|
| D1 | Umbral de aprendizaje: p25 0.58 h vs. p90 2231 h hasta el evento 20; 59.5% con <20 eventos el 1.er día (2026-08-27, `rf24_25_...`) | Mantener default 20 y volverlo **configurable en runtime** (`PUT /config/aprendizaje`, rango 1–1000). Sin recalibrar el valor |
| D2 | RMS de dos colas sesgado en inmaduros (mediana 78–79 con 1–5 días); 5 alternativas evaluadas sin ganadora (2026-08-21 → 2026-09-04) | **Documentar, no rediseñar** (decisión del 2026-09-04, reemplaza la del 2026-09-01 de "rediseñar"). Sin cambio de código; confirmado con Monte Carlo (2026-09-09) |
| D3 | Ponderación por `n` del Welford inerte (3.98e-13) | Descartar esa línea de agregación |
| D4 | 5.A: 0/61 283 divergencias en ISO puro (2026-08-26) | Sin acción en ISO puro. **Sin decisión final documentada** para el caso combinado ni para la rama `feature/piso-ancla-y-xai` (no mergeada) |
| D5 | 5.B: 26/291 uids (8.9%) con >5% de días congelados | Abierto como pregunta al autor; sin cambio |
| D6 | 5.C: asimetría 1.76% ISO vs 3.84% LSTM | Tratada como decisión de negocio; documentada, sin cambio |
| D7 | Reentrenamiento 2026-08-25: lstm empeora (0.115535→0.117471) → `promovio=False` | Se mantiene el modelo vigente; **cierra el ciclo automático RF-20+21+22** pero no demuestra una promoción real (RF-21 queda **Parcial**) |
| D8 | Ruido de ~1–2 ULP hacía fallar un empate genuino (2026-08-22) | Redondeo a 6 decimales antes de `<=` (`PRECISION_COMPARACION_DECIMALES`); "iguala o mejora" sigue literal |
| D9 | Modelo rechazado quedaba en disco y se cargaba al reiniciar (2026-09-28) | Backup/restauración de artefactos en `correr_reentrenamiento()` |
| D10 | `localhost` costaba ~2 s por conexión en Windows (2026-09-09) | Defaults de cliente a `127.0.0.1` en 17 archivos; sin tocar binds de servidor |
| D11 | `brave.exe` aportaba 5/13 eventos en 90 s (2026-09-09) → agotaba el umbral en ~2.3 min | Lista de coalescencia en `ProcessCollector` (colapsa en vez de mutear); 10→2 eventos de navegador |
| D12 | Ventana de tiempo de eventos rompía la regresión con timestamps de 2017 (2026-08-28) | `SCORING_DISABLE_TIME_WINDOW`, usado solo dentro de `run_regression_test.py` |
| D13 | Regresión: 5 diffs de harlequin idénticos a 2026-08-21 (Fase 2a) | Aceptados como divergencia esperada, no bloqueante; **big-maroon (17.85→18.06) queda sin atribuir** |
| D14 | CI en árbol limpio: 29 failed + 59 errors por falta de artefactos (2026-10-03) | Fixture `artefactos_stub`, 2 tests con skip, 4 archivos ignorados en el CI |
| D15 | 19.6% de uids nunca cierra el chunk LSTM (2026-09-27) | Limitación conocida documentada en CLAUDE.md; sin fix aplicado |
| D16 | Trigger de hash chain +0.042 ms; 0 errores hasta concurrencia 50 (2026-09-09) | No subir `pool_size`/`max_overflow` (2/3) |
| D17 | Escena 5 de demo con ring-buffer saturado y escena 2 con uid sucio (2026-08-17/18) | Reset de uid en los scripts de demo; reportes corregidos |
| D18 | Métricas sin etiquetas (2026-10-04) | Reportar estabilidad/tasas de anomalía, no precision/recall |

---

## 8. Matriz RF/RNF ↔ prueba y gaps

Leyenda de la columna "Prueba": **A** = pytest que declara el ID ✔; **a** = pytest que lo cubre por contenido ◐; **R** = `run_regression_test.py` (no verde, §3); **M** = solo demo/ensayo manual; **–** = sin prueba asociada.

### 8.1 RF

| RF | Prueba | Evidencia |
|---|---|---|
| RF-01 agente/metadatos | a, M | `test_collectors_snapshot`, `test_process_filter`, `test_event_factory_contract`; `caso_app_no_monitoreada`, `caso_conexion_red` |
| RF-02 envío autenticado + buffer | a | `test_circuit_breaker`, `test_event_buffer_*`, `test_auth_agente`, `test_require_agent_key`. Sin TLS (RNF-13) |
| RF-03 score híbrido | R, a, M | regresión (no verde); `test_cu04` ejecuta scoring real; `ensayo_demo_pep` |
| RF-04 decay | a, R | `test_scoring_reglas` (decay), `test_hybrid_service_backdated` |
| RF-05 nivel por umbrales | a, M | `test_scoring_reglas`, `test_config_*`; `ensayo_demo_pep` |
| RF-06 regla de piso | a | `test_scoring_reglas` (◐; confirmar casos exactos si el capítulo lo exige) |
| RF-07 `accion_id` al agente | a, M | `test_confirmacion_estado` (lado agente), `ensayo_demo_pep` (mapeo visible). Sin pytest del mapeo `nivel→accion_id` en `hybrid_service` ◐ |
| RF-08 catálogo de 6 acciones | M | `catalogo_acciones.py` (4 de 6 confirmadas según docs). **Sin pytest** del enforcement real (`icacls`, terminar, suspender) — gap parcial |
| RF-09 estado/eventos/historial | A | `test_eventos_recientes_explicacion`, `test_historial_scores_explicacion` (HU-05/15); `simulate_day_pass` (M) |
| RF-10 ejecución y confirmación | A | `test_confirmacion_estado`, `test_auth_agente`, `test_score_confirmacion` |
| RF-11 revertir | A | `test_enforcement_revert`, `test_no_reversible` |
| RF-12/13/14 umbrales, niveles, acciones | A | `test_config_*` |
| RF-15 notificaciones | A | `test_notificaciones_smtp` (SMTP mockeado; envío real sin verificar) |
| RF-16 listado/detalle | a | `test_score_confirmacion`, `test_eventos_recientes`; frontend sin tests |
| RF-17 auditoría | A | `test_auditoria_api` |
| RF-18 periodicidad y ventana horaria | **–** | Ningún test referencia `debe_reentrenar` ni `ventana_horaria` (grep en `api/tests`, `agent/tests`) ✔. Solo validación de formato vía `PUT` (◐ no encontrada) |
| RF-19 captura `eventos_crudos` | **–** (M parcial) | Ningún test referencia `write_evento_crudo` ✔; solo logs de error esperados en el ensayo |
| RF-20 reentrenamiento aislado | a (backup), M | `test_reentrenamiento_backup`; corrida real 2026-08-25 documentada. Sin test de `ejecutar_pipeline_reentrenamiento`/loop |
| RF-21 comparar y hot-swap | a, A | `test_reentrenamiento_backup` (RF-21), `test_reload_artifacts_endpoint`; sin test de `comparar_y_promover` ✔ (grep). Documentado en vivo 2026-08-22/25 |
| RF-22 log de reentrenamientos | **–** | Ningún test referencia `reentrenamiento-log` ni `update_variacion_metrica` ✔ |
| RF-23 alta implícita | A | `test_cu04_aprendizaje` |
| RF-24 umbral de aprendizaje | A | `test_config_aprendizaje_put` |
| RF-25/27 atenuación y salida | A | `test_cu04_aprendizaje` |
| RF-26 indicador en dashboard | **–** | Solo el campo `en_aprendizaje` de la API; `LearningProgressBadge.tsx` sin tests (frontend sin suite) |
| RF-28/30 IAM rol/depto | A | `test_iam_eventos`, `test_iam_providers` |
| RF-29 cache y fail-safe IAM | a | `test_iam_service`. Keycloak real **sin corrida** (`docs`: "pendiente en vivo") |

### 8.2 RNF

| RNF | Prueba | Evidencia |
|---|---|---|
| RNF-01 rendimiento | **–** | Sin umbral ni benchmark; ensayos de 2026-09-09 son diagnósticos puntuales, previos al fix de `127.0.0.1` |
| RNF-02 eficiencia agente | **–** | Sin medición de CPU/RAM del agente |
| RNF-03 seguridad/auth | A | `test_auth_login`, `test_config_auth_y_validacion`, `test_auth_agente`, `test_require_agent_key`. Fail-open sin keys por diseño |
| RNF-04 el agente no decide | a | `test_config_demo_root` (alcance `DEMO_ROOT`); sin test que demuestre que el agente no calcula riesgo |
| RNF-05 disponibilidad | A | `test_event_buffer_4xx`, `test_event_buffer_oserror`, `test_circuit_breaker`, `test_health_ready` |
| RNF-06 reversibilidad | A | `test_enforcement_revert` |
| RNF-07 configurabilidad runtime | A, M | `test_config_auth_y_validacion`; `ensayo_concurrencia_redis` |
| RNF-08 privacidad (solo metadatos) | a | `test_event_factory_contract` (keys del payload) |
| RNF-09 integridad (hash chain, esquema) | M | `verify_hash_chain.py`, `ensayo_*hash_chain`, `smoketest_jsonb_determinism` — todos manuales y contra Postgres. **Sin pytest de `compute_row_hash`** (grep: ningún test referencia hash chain ✔) |
| RNF-10 aislamiento del reentrenamiento | M | Corrida real 2026-08-25 (subproceso separado); sin medición de impacto en latencia |
| RNF-11 explicabilidad | a | `test_eventos_recientes_explicacion`, `test_historial_scores_explicacion`; sin XAI del LSTM (limitación de diseño) |
| RNF-12 portabilidad (Windows) | M | Los tests del agente corren en Windows local ✔; sin matriz de plataformas |
| RNF-13 TLS agente↔API | **–** | No implementado |

### 8.3 Gaps (RF/RNF sin prueba automatizada ni manual registrada)
RF-18, RF-19, RF-22, RF-26; RNF-01, RNF-02, RNF-13. Gaps parciales (cubiertos solo manual o sin test del componente central): RF-07/08 (mapeo y enforcement real), RF-20/21 (`comparar_y_promover`, loop del scheduler, promoción con modelo genuinamente nuevo), RF-29 (Keycloak real), RNF-04, RNF-09 (hash chain), RNF-10, RNF-12. Además: sin cobertura medida, sin tests de frontend, regresión de scoring no verde y sin corrida posterior al 2026-09-28.

---

## 9. Discrepancias detectadas

1. **Conteos de tests**: 220/86 (recolectados, ✔ coincide con CLAUDE.md y `verificacion/00_resumen.md`) vs. 129/75 (`def test_`, `estado_producto_pfi75.md`); además 49/60 (`sesion_fix_auditoria_v7`) y 29/37 (`cierre_rf24_25`) son fotos históricas. Para el capítulo usar 220 + 86 = 306 recolectados, 129 + 75 = 204 definiciones.
2. **`ensayo_demo_pep.py`** no corre completo con defaults (§2): requiere `SCORING_DISABLE_TIME_WINDOW=1`.
3. **Regresión**: insumos CSV ausentes en este checkout; último resultado `FALLO` con 6 discrepancias, una sin atribuir (big-maroon).
4. **RNF-02**: `auditoria_requerimientos_v7` lo da Parcial; `verificacion/00_resumen.md`, No verificable.
5. **Pin de TensorFlow/numpy**: CLAUDE.md y `00_resumen.md` dicen que `api/requirements.txt` no los pinea; `estado_producto_pfi75.md` §3.1 dice que sí. No verificado aquí.
6. **RF-18**: el texto del docx v7 habla de "ventana informativa", pero el scheduler la aplica (`reentrenamiento_scheduler.py:144`, según `estado_producto_pfi75.md`).
7. Los docs citan RF por número de la numeración v7 con "RF 2.3" para la auth por agente (iteración 2); `auditoria_requerimientos_v7` lo mapea a RF-02/RF-23. Conviene unificar la etiqueta en el documento formal.
