# 10 · Pruebas, mediciones y benchmark de detección

Base: rama `estudio/defensa-27-10` @ `8e70724`, generado el 2026-10-21. Rutas desde la raíz del repo. «NO ENCONTRADO» = lo busqué y no está. Los conteos salen de `pytest --collect-only` (no de `grep`, que subcuenta los `parametrize` y los nombres con `ñ`).

**Qué se ejecutó en esta sesión** (todo local, sin servicios externos):

| Acción | Resultado | Cómo se aisló |
|---|---|---|
| `pytest api/tests --collect-only` | 477 casos, 44 archivos | `SUPABASE_DB_URL=`, `SCORING_FAKE_REDIS=1` |
| `pytest agent/tests --collect-only` | 190 casos, 15 archivos | solo colecta: **no se ejecutó** la suite del agente |
| `pytest api/tests` completa (con artefactos de modelo en disco) | **477 passed, 0 skipped**, 35 s | `api/tests/conftest.py:12-14` fuerza vacíos `SUPABASE_DB_URL`/`SMTP_HOST`/`GEMINI_API_KEY`; el autouse de `conftest.py:32-54` neutraliza toda escritura a Postgres y hace fallar cualquier `create_engine`; Redis en memoria |
| `pytest api/tests` emulando el CI (sin artefactos: `SCORING_REPO_ROOT` apuntando a un árbol falso en el scratchpad con solo `_score_common.py`, `_audit_common.py` y el `config_score_hibrido.json`; mismos 4 `--ignore` que `ci.yml:75-79`) | 449 passed, **19 skipped** | ídem |

No corrí la suite del agente porque ejercita `psutil`/`icacls` (aunque hay dobles, no verifiqué uno por uno que ninguna ruta toque el SO real). No corrí benchmark, regresión, hash chain ni ningún script contra Redis/Postgres reales. `git status` al final: solo `Estudio/` sin versionar.

---

## 1. Inventario de tests por componente

Totales: **API 477 casos en 44 archivos (340 funciones `def test_`)**; **agente 190 casos en 15 archivos (150 funciones)**; **667 en total**. La diferencia funciones↔casos son los `@pytest.mark.parametrize` (p. ej. `test_config_auth_y_validacion.py`: 8 funciones, 56 casos).

No hay tests de frontend (`CLAUDE.md`, «Testing y validación»), ni de `scripts/` salvo `test_manage_agent_key.py`, `test_export_clue_filtro.py` y `test_clasificacion_benchmark.py`, que importan scripts. No hay carpeta `tests/` en la raíz (NO ENCONTRADO).

#### api/tests

| Archivo | Funciones | Casos | Qué cubre |
|---|---|---|---|
| `api/tests/test_aislamiento_postgres.py` | 2 | 2 | La suite no abre conexión a Postgres aunque el entorno traiga `SUPABASE_DB_URL`. |
| `api/tests/test_artifacts_carga.py` | 6 | 6 | Carga de artefactos desde disco, recarga en caliente y error si no se cargaron. |
| `api/tests/test_auditoria_api.py` | 11 | 14 | RF-17: cada `PUT /config/*` exitoso deja una fila de auditoría (los inválidos no). |
| `api/tests/test_auth_agente.py` | 15 | 20 | Tier agente de `POST /eventos` y `confirmar-accion` con Redis en memoria (key↔agent_id/uid, 403). |
| `api/tests/test_auth_login.py` | 6 | 22 | `POST /auth/login`: contraseñas obligatorias, rechazo de placeholders, 401 genérico. |
| `api/tests/test_clasificacion_benchmark.py` | 16 | 18 | Benchmark controlado: confusión/tasas, AUC, integridad de artefactos, S4–S7, bootstrap, regresión S6. |
| `api/tests/test_config_aprendizaje_put.py` | 3 | 7 | RF-24: `PUT /config/aprendizaje` valida rango 1–1000, default 20. |
| `api/tests/test_config_atomicidad.py` | 9 | 9 | Un `PUT` de config inválido no modifica la política vigente. |
| `api/tests/test_config_auth_y_validacion.py` | 8 | 56 | Tier admin de las rutas de escritura (11 rutas) y validación de umbrales/acciones/notificaciones. |
| `api/tests/test_config_mensajes_niveles.py` | 3 | 3 | Mensajes de rechazo cuando `acciones`/`notif_niveles` no coinciden con los niveles. |
| `api/tests/test_config_umbrales_put.py` | 7 | 7 | `PUT /config/umbrales` no deja niveles huérfanos; cambio del conjunto de niveles todo-o-nada. |
| `api/tests/test_cu04_aprendizaje.py` | 5 | 5 | CU-04: `en_aprendizaje`, atenuación de acción, excepción de archivos, transición en el evento N. |
| `api/tests/test_dedup_ttl.py` | 2 | 2 | Las claves de dedup se escriben con TTL nativo. |
| `api/tests/test_deploy_flags.py` | 4 | 8 | `SCORING_DISABLE_DOCS` y `SCORING_DISABLE_SCHEDULER`. |
| `api/tests/test_drift_service.py` | 5 | 5 | `check_and_rotate_anchor`: ancla inicial, rotación a 7 días, findings a 2σ. |
| `api/tests/test_e2e_pdp_pep.py` | 2 | 2 | E2E in-process captura → decisión → acción → confirmación (motor real, enforcer falso). |
| `api/tests/test_eventos_recientes_explicacion.py` | 2 | 2 | Cada evento reciente trae su explicación top-3. |
| `api/tests/test_export_clue_filtro.py` | 1 | 11 | Filtro de fixtures/replays de `export_clue_combinado.py`. |
| `api/tests/test_features_unitarias.py` | 15 | 15 | `features.py`: feature sets, features LSTM por evento, agregado diario. |
| `api/tests/test_gate_promocion.py` | 12 | 13 | RF-21: gate de no inferioridad (márgenes, bordes, fail-safe). |
| `api/tests/test_health_ready.py` | 3 | 3 | `GET /health/ready` (503 sin artefactos o con Redis caído). |
| `api/tests/test_historial_scores_explicacion.py` | 1 | 1 | El cierre de día persiste explicación y motivo del último evento. |
| `api/tests/test_history_store_engine_falso.py` | 27 | 33 | `history_store.py` contra un engine SQLAlchemy falso: SQL emitido y errores tragados. |
| `api/tests/test_hybrid_service_backdated.py` | 1 | 1 | Guard de evento retrasado en `_mutate` (no corrompe `iso_day` ni `hybrid_anchor`). |
| `api/tests/test_iam_config.py` | 9 | 14 | `GET/PUT /config/iam` y `/probar`: validación, secretos por nombre de variable, auditoría. |
| `api/tests/test_iam_eventos.py` | 4 | 4 | Un IAM caído o mal configurado no rompe `POST /eventos`. |
| `api/tests/test_iam_providers.py` | 28 | 29 | Mock/Keycloak/Entra/Chain con HTTP simulado; singleton y registro `PROVEEDORES`. |
| `api/tests/test_iam_service.py` | 11 | 11 | Caché de 30 min, caché de fallas 60 s y fail-safe del wrapper. |
| `api/tests/test_manage_agent_key.py` | 3 | 3 | `scripts/manage_agent_key.py` alta/revocar contra Redis en memoria. |
| `api/tests/test_notificaciones_gemini.py` | 13 | 19 | Controles sobre el texto de Gemini (reglas/datos separados, validación de salida, respaldo). |
| `api/tests/test_notificaciones_smtp.py` | 6 | 6 | `notificar_admin_si_corresponde` con `smtplib.SMTP` simulado y cooldown. |
| `api/tests/test_paridad_features_v2.py` | 3 | 3 | Paridad del feature set v2 (producción evento a evento vs. offline). |
| `api/tests/test_personal_baseline_service.py` | 11 | 13 | Welford, congelamiento, z-score, percentil RMS y blend. |
| `api/tests/test_reentrenamiento_backup.py` | 12 | 13 | Backup/restauración de artefactos ante rechazo o fallo del pipeline. |
| `api/tests/test_reentrenamiento_scheduler_decision.py` | 11 | 23 | `debe_reentrenar`, ventana horaria, `_tick`, timeout y loop. |
| `api/tests/test_reload_artifacts_endpoint.py` | 4 | 4 | `POST /admin/reload-artifacts`. |
| `api/tests/test_require_agent_key.py` | 14 | 16 | `require_agent_key` directo: admin, agente válida, revocada, modo estricto, fail-open. |
| `api/tests/test_reset_conserva_sesion_y_agent_key.py` | 2 | 2 | El reset de un uid no toca claves de sesión ni de agente. |
| `api/tests/test_rf22_log_reentrenamiento_y_lecturas.py` | 7 | 10 | RF-22 por HTTP: alta y listado del log; lecturas de historial. |
| `api/tests/test_routes_sin_scoring.py` | 15 | 15 | Rutas que no ejecutan scoring: lecturas de estado, limpieza, salud. |
| `api/tests/test_score_confirmacion.py` | 2 | 2 | RF-10: `GET /score` expone la última confirmación (detalle truncado). |
| `api/tests/test_scoring_reglas.py` | 9 | 14 | Reglas puras de `_score_common` (decay, niveles, piso) y validación de umbrales. |
| `api/tests/test_sesion_dashboard.py` | 9 | 10 | Token de sesión opaco de 8 h: roles, vencimiento, logout. |
| `api/tests/test_sin_reportar.py` | 1 | 1 | `sin_reportar` en `GET /usuarios` pasados 900 s. |
| **Total** | **340** | **477** | 44 archivos |

#### agent/tests

| Archivo | Funciones | Casos | Qué cubre |
|---|---|---|---|
| `agent/tests/test_circuit_breaker.py` | 6 | 6 | Breaker 401/403: abre a 3, cierra en el primer 2xx, sondeo cada 300 s. |
| `agent/tests/test_collectors_snapshot.py` | 15 | 15 | Colectores de procesos/apps/red con procesos falsos: denylist, coalescencia, histéresis. |
| `agent/tests/test_collectors_unitarios.py` | 29 | 41 | Colectores de archivos, debouncer, hora simulada, país, `isLocalIP`. |
| `agent/tests/test_config_api.py` | 8 | 13 | Canal y credencial: https fuera de loopback, `--allow-admin-key`, key de agente. |
| `agent/tests/test_config_demo_root.py` | 5 | 5 | `watch_dirs` y rutas dentro de `DEMO_ROOT`. |
| `agent/tests/test_config_validacion.py` | 9 | 13 | `AgentConfig.validate()`: cada rechazo de arranque. |
| `agent/tests/test_confirmacion_estado.py` | 16 | 22 | Estado confirmado a la API: ejecutado / parcial / fallido, con causa. |
| `agent/tests/test_enforcement_revert.py` | 17 | 20 | Reversión de ACL y reanudación de procesos con `icacls`/psutil falsos. |
| `agent/tests/test_event_buffer_4xx.py` | 5 | 13 | Un 4xx definitivo no entra al buffer ni bloquea el flush. |
| `agent/tests/test_event_buffer_oserror.py` | 4 | 4 | Un `OSError` del buffer se loguea y no tumba al agente. |
| `agent/tests/test_event_buffer_tope.py` | 2 | 2 | En el tope se descarta el evento más antiguo. |
| `agent/tests/test_event_factory_contract.py` | 5 | 5 | Contrato del evento agente→API (`EventFactory.build`). |
| `agent/tests/test_main_loop.py` | 13 | 15 | `handle_signal`: aplica veredicto, confirma, dry-run, sin fallback por nivel. |
| `agent/tests/test_no_reversible.py` | 2 | 2 | Terminar procesos no es reversible y el agente lo informa. |
| `agent/tests/test_process_filter.py` | 14 | 14 | `matches_process_filter` y su uso en terminar/suspender. |
| **Total** | **150** | **190** | 15 archivos |

**Dónde no hay prueba automática** (para no sobreprometer): concurrencia real (RNF-14: `_InMemoryRedis` nunca lanza `WatchError`; ningún test en `api/tests` menciona `update_state` ni `WatchError`, grep vacío), cadena de hashes (RNF-09: ningún test en `api/tests`/`agent/tests` referencia `row_hash`/`verify_hash`), `icacls` y terminación de procesos reales (RF-08/RF-10 se prueban con dobles; la prueba real es manual, `scripts/prueba_manual_revert_acl.ps1`), frontend, y la promoción de un modelo genuinamente nuevo (RF-21).

---

## 2. La prueba E2E PDP→PEP

**Archivo**: `api/tests/test_e2e_pdp_pep.py` (2 funciones). Es la versión automática del guion `scripts/ensayo_demo_pep.py`, que se carga con `importlib` como módulo (`test_e2e_pdp_pep.py:35-42`) y se ejerce sobre un `TestClient` de la app real (`ensayo.app`, `:44-50`).

**Cómo está armada**
- **Captura**: `EventFactory` real del agente (`agent/collectors.py:467`) arma cada evento con reloj, país e `isLocalIP` inyectados (`ensayo_demo_pep.py:167-171`). El evento *n* se sella en `base + 45 s·n`; `base_en_ventana` (`:152`) desplaza la base a un día anterior si el tramo aún no ocurrió hoy, para caer dentro de la ventana −90 d/+5 min de `EventoIn` sin desactivarla (`schemas.py:32-48`).
- **Decisión**: `POST /eventos` con el motor real (modelos reales, FakeRedis `SCORING_FAKE_REDIS=1`). `ClienteInProcess` (`:102-127`) reemplaza a `ScoringClient` y solo implementa `post_event` y `confirmar_accion` sobre el `TestClient`; un HTTP de error se propaga (el agente real lo bufferizaría).
- **Acción**: `agent.main.handle_signal` (`agent/main.py:195`) con un `EnforcerFalso` (`ensayo_demo_pep.py:73-97`) que hereda del `Enforcer` real (mismo despacho `accion_id → acción`, misma idempotencia de la denegación) pero reemplaza `_terminate_marked_processes`, `_suspend_marked_processes` y `_deny_path` por un registro en memoria: **no mata procesos ni corre `icacls`**.
- **Confirmación**: el agente falso llama `POST /usuarios/{uid}/confirmar-accion` y el test lee `GET /usuarios/{uid}/score`.

**Guion** (`construir_guion`, `:139-149`): login + `CALENTAMIENTO = 4` pares archivo/proceso (superar el umbral de aprendizaje de 20), `app_enabled` de `demo_exfil`, 5 ciclos de exfiltración, cambio a país `RU` (`__vpn__`: `pais_vpn="RU"`, `isLocalIP=False`) y 1 ciclo más. El test fija **46 eventos** (`test_e2e_pdp_pep.py:56`).

**Qué verifica** (`test_ciclo_pdp_pep_completo`, `:54-77`, y `verificar`, `ensayo_demo_pep.py:201-235`):
1. Todo evento trae puntaje y un nivel conocido, y su `accion_id` es la configurada para ese nivel (o `alertar` si la API ablandó por aprendizaje).
2. El guion alcanza `alto` antes que `critico`.
3. El primer `critico` pide `terminar_y_denegar` y el PEP ejecuta `["terminar","denegar"]`; la denegación ocurre una sola vez (idempotencia); antes de `critico` no hay efectos (mapeo vigente: bajo/medio/alto → `alertar`).
4. Hay una confirmación por veredicto `terminar_y_denegar`, con detalle exacto, y `GET /score` expone `last_confirmacion_accion_id="terminar_y_denegar"` y `last_confirmacion_estado="ejecutado"`.
5. Segundo test (`:80-89`): un evento 10 min en el futuro sigue dando 422 (el ensayo cae dentro de la ventana sin debilitarla).

**Qué NO cubre** (decirlo antes de que pregunten): el transporte real (`requests`, TLS, reintentos, buffer JSONL, circuit breaker), la autenticación (el ensayo fija `SCORING_API_KEY`/`SCORING_ADMIN_KEY` vacías, `test_e2e_pdp_pep.py:20-21`, es decir **fail-open**), los colectores sobre el SO real y los efectos de `icacls`/terminación de procesos. Se saltea sin artefactos de modelo (`:27-30`) y por eso no corre en CI (`ci.yml` no lo ejecuta).

Cómo correrlo: `pytest api/tests/test_e2e_pdp_pep.py` (con `SUPABASE_DB_URL=`) o el guion con salida legible: `python scripts/ensayo_demo_pep.py [--hora-art 16 | --sin-override]` (docstring `ensayo_demo_pep.py:1-37`).

---

## 3. Regresión, latencia, consumo del agente, hash chain y cobertura

| Qué | Script | Qué hace | Cómo se corre | Evidencia guardada |
|---|---|---|---|---|
| **Regresión de scoring** (gate de cambios en `hybrid_service`/`isoforest_service`/`lstm_service`) | `scripts/run_regression_test.py` | Reproduce vía `POST /eventos` el historial real de usuarios documentados y compara `risk_score_hibrido` online vs. offline: match exacto en cobertura parcial sin blend (`TOLERANCE = 0.05`, `:89`), brecha chica al final del historial completo (`FULL_HISTORY_TOLERANCE = 0.5`, `:93`, uid `big-maroon-lynx-radiocontroller`, `:97`), `[WARMUP]` solo diagnóstico | `SCORING_API_KEY= SCORING_ADMIN_KEY= python scripts/run_regression_test.py` (requiere antes `export_train_references.py` y `extract_user_events.py`; usa FakeRedis, docstring `:1-30`). **No lo corrí.** **CI no lo ejecuta** | Memoria del proyecto: corrida completa 2026-08-30, 6/6 discrepancias conocidas, 0 nuevas, ~1258 s. No hay archivo versionado en el repo (NO ENCONTRADO) |
| **Latencia RNF-01** | `scripts/analysis/bench_rnf01_latencia.py` | Levanta su propia API (uvicorn `:8001`, Redis fake, sin Postgres), manda `warmup + n` eventos reales de mezcla fija (`TIPOS`, `:32-38`) rotando `uids` y mide `perf_counter` alrededor de `POST /eventos` desde un cliente HTTP | `python scripts/analysis/bench_rnf01_latencia.py --out ...json`; defaults: `--n 1000`, `--warmup 50`, `--uids 5`, `--seed 42` (`:84-87`); `--no-spawn` usa una API ya corriendo; `--redis-real` usa el `REDIS_URL` del `.env` (`:1-11`). **No lo corrí** | `scripts/analysis/bench_rnf01_resultado.json`: n=1000, warmup=50, 5 uids, Redis fake, `postgres_configurado:false`; media 16,96 ms, p50 13,35, **p95 14,91**, **p99 148,87**, máx 880,26 ms, 59 ev/s, 0 errores |
| **Consumo del agente RNF-02** | `scripts/analysis/bench_rnf02_agente.py` | Muestrea con `psutil` CPU % (normalizada por núcleos lógicos), RSS y cantidad de hilos del proceso del agente; resumen con media/p95/máx | Con el agente corriendo (`python -m agent.main --dry-run-enforcement`): `python scripts/analysis/bench_rnf02_agente.py --name agent.main --duration 1800 --csv rnf02.csv`; defaults `--duration 1800`, `--interval 5` (`:50-51`). **No lo corrí** | `scripts/analysis/rnf02_agente.csv`: 360 muestras, 2026-10-08 14:56:19 → 15:26:17; recalculado ahora: CPU media 0,0895 %, máx 0,156 %; RSS media 33,02 MB, máx 33,25 MB |
| **Hash chain** | `sql/007_add_hash_chain_eventos_crudos.sql` (trigger), `scripts/backfill_hash_chain.py`, `scripts/verify_hash_chain.py` | El trigger `BEFORE INSERT` fija `row_hash`/`prev_hash` por uid con `pg_advisory_xact_lock`; `backfill` recalcula retroactivo e idempotente; `verify` recorre por uid `ORDER BY id ASC`, recalcula con la misma `compute_row_hash`, imprime `[OK]`/`[FALLO]`/«RUPTURA» y sale con código ≠ 0 si hay una discrepancia | `python scripts/verify_hash_chain.py` (lee `SUPABASE_DB_URL` del `.env`; **toca Postgres real**, no lo corrí). Microbench del trigger: `scripts/ensayo_trigger_hash_chain.py` (guardrail: se niega si la URL contiene `supabase.co`, `:34-41`); carga del pool: `scripts/ensayo_carga_pool_hash_chain.py`; concurrencia Redis sobre un solo uid: `scripts/ensayo_concurrencia_redis.py` (`--n 30 --uid ...`, contra API real con `SCORING_FAKE_REDIS=0`) | Sin test automático. La cadena **detecta, no previene** (sin trigger de UPDATE/DELETE ni `REVOKE`, `Estudio/05_estado_y_persistencia.md`). Verificación manual del 2026-08-28 según el documento de requerimientos (RNF-09) |
| **Cobertura** | `scripts/cobertura_local.ps1` + `scripts/cobertura_lineas.py` | Corre API (con artefactos) y agente por separado en entorno aislado, genera HTML/XML/JSON + `resumen.md` en `reports/cobertura/`; sale 1 si alguno queda bajo 85 % de **líneas** o falla un test. `cobertura_lineas.py` imprime líneas y combinado y sale con 2 bajo el umbral | `powershell -ExecutionPolicy Bypass -File scripts/cobertura_local.ps1`. **No lo corrí** (reescribe `reports/cobertura/`) | `reports/cobertura/resumen.md` (20-oct): API **94,76 %** líneas / 93,51 % combinado (2808 sentencias, 147 sin cubrir); agente **91,78 %** / 91,09 % (1107, 91 sin cubrir) |
| **CI** | `.github/workflows/ci.yml` | 4 jobs: `frontend` (`npm ci`, lint, build, Node 24, `:33-38`); `api` (Python 3.11, pytest de `api/tests` ignorando 4 archivos que necesitan artefactos, `:75-79`, y 4 archivos del agente sin dependencia del SO; `coverage report --fail-under=85` sobre líneas+ramas, `:94`); `agent-windows` (pytest completo, umbral 85 % de **líneas**, `:129-135`); `infra` (`terraform fmt/validate`) | En cada `push` y `workflow_dispatch` | No corre `run_regression_test.py`, ni el E2E (se saltea), ni `plan/apply` de Terraform |

---

## 4. Benchmark de detección

**Código** (`scripts/benchmark/`, README `:1-50`): `generar_escenarios.py` (mundos) → `puntuar.py` (score offline con las funciones de producción) → `metricas.py` (ROC-AUC, PR-AUC, precision@k, recall/FPR a 70 y 90 con IC bootstrap). Para la evaluación controlada: `generar_controlados.py` → `puntuar.py --run controlado` → `clasificacion.py`. Soporte: `integridad_artefactos.py`, `gate_promocion.py`, `candidatos.py`, `control_demo.py`, `comparar_v1_v2.py`. Todo en solo lectura sobre los modelos: `puntuar.py` hashea los 9 artefactos antes y después y falla si cambian (`integridad_artefactos.py:25-33`).

### 4.1 Construcción de los escenarios (`generar_escenarios.py`)

- **Base temporal**: período de test del IsolationForest, desde `CORTE = 2021-08-03` (`:44`; el 80 % de train llega a 2021-08-02).
- **Víctima y ventanas**: usuarios con ≥ `MIN_DIAS_POST = 5` días activos post-corte (`:52`); hasta `VENTANAS_POR_VICTIMA = 3` ventanas de 7 días no solapadas con ≥ 2 días activos (`elegir_ventanas`, `:86-99`). Un **mundo** = historia original hasta *T* + ventana modificada, en versión `sin_pais` (país habitual) y `con_pais` (eventos modificados con `countryCode = "RU"`, `PAIS_ATACANTE`, `:50`).
- **S1 sustitución de cuenta** (`S1_similar`, `S1_disimil`): la ventana de la víctima se reemplaza por la de un **donante** (método de los autores de CLUE-LDS). El donante necesita ≥ 25 días previos (`MIN_DIAS_PRE_DONANTE`, `:54`) y ≥ 2 días en la ventana; se ordenan por similitud con el perfil de la víctima y se toma el más parecido (`donantes[-1]`) y el menos parecido (`donantes[0]`) (`:259`). **Similitud** (`similitud`, `:74-78`): `0,3 · min(epd_a, epd_b)/max(epd_a, epd_b) + 0,7 · Jaccard(tipos_a, tipos_b)`, donde `epd` = eventos por día y Jaccard sobre el conjunto de tipos de evento previos a *T*. Es decir, 0,3 de proporción de volumen y 0,7 de Jaccard de tipos, tal como dice E90.
- **S2 exfiltración inyectada** (`S2_k2`, `S2_k5`, `S2_k10`): por día activo de la ventana, ráfaga de `k × base_file` eventos (mediana diaria de eventos de archivo de la víctima, mínimo 5), separados 2–10 s, con hora de inicio tomada de la distribución horaria de la víctima, tipos `file_accessed, file_copied, file_written, shared_link, shared_email, public_share_accessed` (`EXFIL_TYPES`, `:48`; `rafagas`, `:102-121`). En el modo ampliado se agrega **`S2_archivos_k{2,5,10}`**: igual pero solo tipos de archivo, sin compartición (`:49`).
- **S3 fuera de horario** (`madrugada`, `:124-141`): cada día de la ventana se reubica en 02:00–05:00 hora de Viena (escala lineal si el día supera 3 h).
- **Escenarios en el run ampliado**: 9 (`S1_disimil`, `S1_similar`, `S2_k2/5/10`, `S2_archivos_k2/5/10`, `S3`) × 2 (`sin_pais`/`con_pais`) por (víctima, ventana): 5760 mundos para las 119 víctimas con mundos (consulta a `data/benchmark/ampliado/mundos.parquet`).

### 4.2 Escenarios controlados S4–S7 (`generar_controlados.py`, solo DEV, solo `sin_pais`)

| Escenario | Etiqueta | Qué hace | Mundos (víctimas) |
|---|---|---|---|
| `S4_secuencia` | 1 | Permuta los tipos de evento dentro de cada día (tiempos, conteos y país intactos): ISO no puede verlo por construcción | 138 (50) |
| `S5_pico_corto` | 1 | Por día activo, ráfaga de `K_PICO = 5` × los eventos de archivo habituales en ≤ 300 s, tipos del perfil propio | 167 (62) |
| `S6_control_identidad` | 0 | La ventana original sin modificar | 167 (62) |
| `S7_control_benigno` | 0 | Ventana corrida +1 h y +10 % de eventos duplicados (jitter 1–30 s) | 167 (62) |

Cada mundo usa `Random(f"{seed}|{victima}|{ventana}|{escenario}")` (determinista, `semilla`); un positivo sin ningún evento alterado se omite (29 omitidos, `manifest.json`: 639 mundos). No se tocó `generar_escenarios.py` para no cambiar los SHA-256 del run HOLDOUT ya registrado (docstring `:1-4`).

### 4.3 Partición DEV / HOLDOUT (`dividir_dev_holdout`, `:163-178`)

Modo ampliado: **todas** las víctimas elegibles (usuarios `valid` + `low_activity` con ≥ 5 días post-corte) se parten 50/50 estratificando por cuartil de `log1p(eventos pre-corte)` con `random.Random(42)`; las 27 víctimas del run base van forzadas a DEV. `manifest.json` registra **123 víctimas: DEV 63 / HOLDOUT 60** (listas `dev`/`holdout`, hashes `dev_sha256`/`holdout_sha256`). Efectivas con mundos puntuados: **DEV 62 / HOLDOUT 57** (consulta de `mundos.parquet`), que es lo que reportan `holdout_usos[].subconjuntos` y `CLAUDE.md`. Hay además dos recortes in-sample: 32 DEV y 10 HOLDOUT «sin in-sample del LSTM v1» (el LSTM vio los otros).

**Candado del HOLDOUT**: `puntuar.py:269-272` descarta a las víctimas HOLDOUT salvo `--holdout`; `metricas.py` (`verificar_holdout`, `:81`) se niega a reusar un tag ya registrado en `manifest["holdout_usos"]`. Hay 2 usos registrados el 2026-10-08: `v2_holdout` (10:02, solo `iso`) y `v1_holdout` (10:22–10:49, `iso,lstm,hibrido,hibrido_decay,lstm_seq`), ambos con `n_boot=1000`, `seed=42`, con commit y SHA-256 de las salidas.

### 4.4 Bootstrap y métricas

- **Bootstrap** (`metricas.py:69-78`): remuestrea **víctimas** con reemplazo (`rng.choice(victimas, size=len(victimas), replace=True)`), recalcula la métrica con los índices de positivos y negativos de cada víctima y toma el percentil 2,5 y 97,5 de las réplicas. Default `--n-boot 1000`, `--seed 42` (`:99-100`); `rng = np.random.default_rng(seed)`.
- **`clasificacion.py`** (evaluación controlada): `--n-boot` default **300**, `--seed 42` (`:180-181`); la semilla por celda sale de `zlib.crc32` de la clave (`rng_celda`, `:72-74`); cuenta `n_boot_validas` (remuestreos con ambas clases).
- **Métricas**: `roc_auc`, `pr_auc`, `prec_at_k` (k = nº de positivos, desempate aleatorio), `recall_70/fpr_70` (≥ `alto`) y `recall_90/fpr_90` (`crítico`) (`metricas.py:41-66`); en `clasificacion.py`, además matriz de confusión (tp, fp, tn, fn), precision, recall, F1, especificidad, accuracy, balanced accuracy. Modelos: `iso`, `lstm`, `hibrido`, `hibrido_decay`, `lstm_seq` (chunks de 50 eventos, exploratorio).
- **Umbral = el de producción sin ajustar**: ISO `predict == -1`; LSTM `risk_lstm > 95` con ≥ 1 chunk; híbrido nivel ∈ {alto, crítico} (umbral 70 + piso) (`clasificacion.py:5-14`).
- **Límite declarado**: el blend personal no se reproduce y se mide día cerrado, no el agregado parcial (`puntuar.py:17-18`).

### 4.5 Dónde están guardados los resultados (todo bajo `data/benchmark/`, **gitignorado**: `.gitignore:65 /data/`)

| Carpeta | Contenido |
|---|---|
| `data/benchmark/base/` | Run inicial (27 víctimas): `mundos/escenarios.parquet`, `scores_vigente.parquet`, `metricas_vigente.{csv,md}`, `carga_alertas_vigente.csv`, `control_demo.txt`, variante `*_neutral` (sin país) |
| `data/benchmark/ampliado/` | Run DEV/HOLDOUT: `manifest.json`, `mundos`/`escenarios.parquet`, `scores_v1.parquet`, `scores_v1_holdout.parquet`, **`metricas_v1_holdout.{csv,md}`** (resultado final del HOLDOUT del 08/10), `metricas_v2_holdout.*`, `comparacion_v1_v2.csv`, `scores_gate_{vigente,candidato}.parquet` y logs `gate_*.log` |
| `data/benchmark/candidatos/` | Candidatos de score sin reentrenar (`candidatos.md`, `confirmatoria.md`, curvas recall/FPR) |
| `data/benchmark/controlado/` | S4–S7: `casos.csv`, `confusion_vigente.csv`, `predicciones_{iso,lstm,hibrido,hibrido_decay}.csv`, `reporte_{iso,lstm,hibrido}.md`, `integridad_vigente.json`, `manifest.json` |
| `docs/analysis/` (versionado) | `informe_final_modelos.md`, `benchmark_deteccion_baseline_20261006.md`, `modelos_v2_20261008.md`, `sesion_cierre_modelos_20261008.md`, `evaluacion_controlada_sintetica_20261019.md`, `evaluacion_controlada_latex_20261019.md`, `candidatos_score_20261007.md` |

Consecuencia para la defensa: los resultados numéricos del benchmark **no están en git**; lo versionado son los informes de `docs/analysis/`. Un jurado que clone el repo no puede regenerar `data/benchmark/` sin `data/processed/` y `data/clue.json` (30 GB, fuera de git).

Cómo se corre (README `:10-50`; no ejecutado aquí): `python scripts/benchmark/generar_escenarios.py --run ampliado --seed 42` (~20 s) → `puntuar.py --run ampliado --tag v1` (~2,5–3,7 min) → `metricas.py --run ampliado --tag v1` (~6 min); gate: `gate_promocion.py --candidato RAIZ --vigente .` (~7 min).

---

## 5. Verificación contra E90

Leyenda: ✅ coincide · ⚠️ difiere / matiz · ❌ NO ENCONTRADO.

| Afirmación E90 | Resultado | Evidencia |
|---|---|---|
| 667 pruebas | ✅ | `collect-only`: 477 + 190 = 667 (esta sesión) |
| 477 API en 44 archivos | ✅ | 44 `test_*.py` en `api/tests`, 477 casos; **477 passed, 0 skipped** con artefactos |
| 190 agente en 15 archivos | ✅ | 15 `test_*.py` en `agent/tests` (más `conftest.py` y `__init__.py`), 190 casos. Solo colecté, no ejecuté |
| 23 omitidas en CI | ✅ (total) / ⚠️ (reparto, inferido) | Emulando el CI sin artefactos: 19 skipped = **16 por modelos** (`config_auth_y_validacion` 1, `config_umbrales_put` 1, `cu04_aprendizaje` 5, `e2e_pdp_pep` 2, `eventos_recientes_explicacion` 1, `iam_eventos` 4, `score_confirmacion` 2) + **3 por paridad v2** (`test_paridad_features_v2.py:26`, `sin artifacts_v2/ o data/processed/`). Los otros 4 son de `test_clasificacion_benchmark.py` (`hay_scores`, `:107`, en `:135,149,162,173`): en el CI `data/` no existe, así que se saltean → 23. La partición «3 benchmark + 1 fase 6» es plausible (`test_paridad_iso_contra_fase6` lleva además `skipif(not OFFLINE_ISO.exists())`, `:163`) pero **no la ejecuté**: con ambas condiciones verdaderas pytest informa una sola razón. Además `ci.yml:76-79` **ignora** (no saltea) otros 4 archivos |
| Cobertura API 94,8 % | ✅ | `reports/cobertura/resumen.md`: 94,76 % de líneas |
| Cobertura agente 91,8 % | ✅ con tensión interna | `reports/cobertura/resumen.md`: 91,78 %. **`CLAUDE.md` dice 90,20 %** (y API 94,76 %), y `477/183` pruebas: `CLAUDE.md` está desactualizado respecto de `reports/` |
| Latencia: 1000 eventos + 50 de calentamiento y 5 usuarios | ✅ | `bench_rnf01_latencia.py:84-87`; `bench_rnf01_resultado.json` (`n:1000, warmup:50, uids:5, seed:42`). Condición omitida a veces: Redis en memoria y **sin Postgres** (p95 14,9 ms), no es la latencia extremo a extremo en la nube (p95 3,1 s en la EC2, `docs/verificacion/mediciones_aws_20261018.md`) |
| RNF-02 cada 5 s durante 30 min | ✅ | `bench_rnf02_agente.py:50-51` (`--duration 1800`, `--interval 5`); CSV de 360 muestras, 14:56:19 → 15:26:17 |
| Benchmark con 123 víctimas (DEV 63, HOLDOUT 60) | ✅ con matiz | `manifest.json`: 63 + 60. Con mundos puntuados: **62 + 57 = 119** (`CLAUDE.md` y `holdout_usos` citan 62/57) |
| 1000 remuestreos, semilla 42 | ✅ con matiz | `metricas.py:99-100` y `holdout_usos[].n_boot=1000, seed=42`. **`clasificacion.py` usa 300** por defecto (`:180`) |
| Similitud S1 = 0,3 eventos/día + 0,7 Jaccard | ✅ | `generar_escenarios.py:74-78`. «Eventos/día» es la razón `min/max` de eventos por día, no un valor absoluto |
| 18 pruebas del benchmark adicional | ✅ | `test_clasificacion_benchmark.py`: 16 funciones, 18 casos (el `parametrize` de `:93` suma 2). Cuatro dependen de `data/benchmark/controlado` |

---

## 6. Discrepancias de este documento

1. `CLAUDE.md` (sección Testing) cita 476 pruebas de API / 183 del agente, 94,76 % de líneas API y 90,20 % agente; el repo hoy tiene 477 / 190 y `reports/cobertura/resumen.md` da 91,78 % del agente. E90 coincide con el repo, no con `CLAUDE.md`.
2. `CLAUDE.md` indica «15 archivos» de agente y «44 archivos» de API: coinciden; la tesis vieja (`docs/analysis/informe_discrepancias_tesis_pruebas_20261018.md`) decía 35/14 y 353/177: es histórico.
3. DEV/HOLDOUT: 63/60 (diseño) vs. 62/57 (con mundos). No es un error, pero hay que decir cuál se cita.
4. `clasificacion.py` (300 remuestreos) y `metricas.py` (1000) difieren: las tablas de la evaluación controlada tienen IC más ruidosos que las del HOLDOUT.
5. La regresión offline-vs-online (`run_regression_test.py`) no tiene salida versionada ni corre en CI: solo hay evidencia en memoria/docs.
6. Los resultados del benchmark viven en `data/` (gitignorado): no son reproducibles desde un clon.
7. RNF-14 y RNF-09 no tienen prueba automática; el E2E corre fail-open y no cubre el transporte.
