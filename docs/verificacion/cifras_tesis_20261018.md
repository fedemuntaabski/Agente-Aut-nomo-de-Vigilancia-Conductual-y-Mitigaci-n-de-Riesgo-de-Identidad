# Cifras para la tesis: pruebas, cobertura, mapeo CU/HU y verificaciones (2026-10-18)

Informe de referencia: `docs/analysis/informe_discrepancias_tesis_pruebas_20261018.md` (§1, §3).
Solo se midió y se leyó; no se reentrenó, no se generaron datos, no se corrió ninguna migración y no se tocó la EC2.

## 0. Entorno común de todas las mediciones

| Dato | Valor |
|---|---|
| Commit medido | `c3a9addb37e4a7737c648244a808ecdbc8bee76d` (árbol limpio al iniciar; rama de trabajo `analysis/cifras-tesis-20261018`, creada desde `analysis/metricas-clasificacion`) |
| Fecha | domingo 2026-10-18, ~14:56 a ~15:00 (hora local, `date`) |
| SO / Python | Windows 10 Pro 10.0.19045; Python 3.12.3 (`.venv`); pytest 9.1.1; coverage 7.16.2 |
| Artefactos de modelo | presentes en disco: `scripts/models/*` (modelo 2026-09-02), `data/feature/*`, `models/score_hibrido/*` (referencias 2026-10-06) |
| Aislamiento | Redis simulado (`SCORING_FAKE_REDIS=1`, `REDIS_URL=redis://127.0.0.1:1/0`), `SUPABASE_*`, `SMTP_*`, `GEMINI_API_KEY`, claves y contraseñas vaciadas con `os.environ` dentro del proceso de Python, `IAM_PROVIDER=none`, `SCORING_DISABLE_SCHEDULER=1` (`scripts/cobertura_local.ps1`, bloque `$entorno`). `api/tests/conftest.py:13-14` vacía además `SUPABASE_DB_URL`, `SMTP_HOST` y `GEMINI_API_KEY`. `test_aislamiento_postgres.py` y `test_manage_agent_key.py` se leyeron antes: usan Redis simulado y sin Postgres. **Ninguna prueba necesitó un servicio real.** |

## 1. Tarea 1: ejecución y conteos

### 1a. API, suite completa con artefactos

Comando: `powershell -ExecutionPolicy Bypass -File scripts/cobertura_local.ps1` (equivale a `pytest api/tests --cov` en el entorno aislado de §0), 2026-10-18 14:56.

**397 passed, 0 failed, 0 skipped** en 63,51 s (`reports/cobertura`, salida del script).

### 1b. API, configuración del job `api` de CI (sin artefactos)

Cómo: `git archive HEAD` extraído en un directorio limpio (sin `scripts/models`, `data/feature` ni `models/score_hibrido/*.pkl`, que están fuera de git), con el mismo `.venv`. Comando exacto del job (`.github/workflows/ci.yml`), con `SCORING_FAKE_REDIS=1` y las variables de servicios vaciadas:

```
pytest api/tests -v --tb=short -p no:cacheprovider
  --ignore=api/tests/test_health_ready.py
  --ignore=api/tests/test_historial_scores_explicacion.py
  --ignore=api/tests/test_hybrid_service_backdated.py
  --ignore=api/tests/test_reload_artifacts_endpoint.py
  --cov --cov-report=
```

Resultado (2026-10-18 14:58): **369 passed, 19 skipped, 0 failed** en 35,64 s.
- Archivos ignorados: los 4 de arriba (3+1+1+4 = 9 pruebas; 388 + 9 = 397).
- Las 19 omitidas necesitan artefactos de modelo: `test_cu04_aprendizaje` (5), `test_e2e_pdp_pep` (2), `test_iam_eventos` (4), `test_paridad_features_v2` (3), `test_score_confirmacion` (2), `test_eventos_recientes_explicacion` (1), `test_config_auth_y_validacion` (1: `test_politica_de_acciones_nueva_aplica_al_evento_siguiente_sin_reiniciar`), `test_config_umbrales_put` (1: `test_evento_en_nivel_sin_accion_usa_alertar_y_no_devuelve_400`).
- Cobertura del job (`coverage report --include="api/app/*,scripts/_score_common.py,scripts/_audit_common.py"`): **80,04 % combinado (líneas + ramas)**; 81,79 % de líneas; 2784 sentencias, 507 sin cubrir. Pasa el umbral `--fail-under=74`.
- Dos diferencias con el CI real: Python 3.12 local contra 3.11 de CI (el workflow ya lo advierte) y `windows` contra `ubuntu`. Los 4 archivos del agente que corre ese job (`test_no_reversible`, `test_confirmacion_estado`, `test_event_buffer_oserror`, `test_event_factory_contract`): 25 pruebas recolectadas (`--collect-only`), no se ejecutaron por separado porque la suite completa del agente (1c) las incluye.

### 1c. Agente, suite completa en Windows

Mismo comando que 1a (segundo componente del script): **177 passed, 0 failed, 0 skipped** en 2,12 s.

### 1d. Cobertura con `scripts/cobertura_local.ps1`

Fuente: `reports/cobertura/{api,agente}/coverage.json` y `reports/cobertura/resumen.md` (generados 2026-10-18 14:56; la carpeta está en `.gitignore`). Alcance: `.coveragerc` (`api/app`, `agent`, `scripts/_score_common.py`, `scripts/_audit_common.py`; `branch = True`).

| Componente | Sentencias | Cubiertas | % líneas | Ramas | Ramas cubiertas | % líneas + ramas |
|---|---|---|---|---|---|---|
| API | 2784 | 2617 | **94,00 %** | 608 | 524 | **92,60 %** |
| Agente | 1116 | 997 | **89,34 %** | 300 | 251 | **88,14 %** |
| Total (suma) | 3900 | 3614 | 92,67 % | 908 | 775 | 91,29 % |

El total es una suma aritmética de ambos JSON (3614 / 3900; (3614 + 775) / (3900 + 908)), calculada para este informe; el script no la emite.

Contra la tesis (`pruebas.tex:126-143`): API 93,9 % → 94,00 %; agente 89,3 % → 89,34 %. Las cifras de líneas casi no cambian aunque la API pasó de 353 a 397 pruebas.

### 1e. Conteo de pruebas y de archivos

`pytest --collect-only -q -p no:cacheprovider` (2026-10-18): **API 397** pruebas, **agente 177**, **total 574**. La tesis dice 353 / 177 / 530.

| Componente | Archivos `test_*.py` | Otros archivos en `tests/` | Pruebas |
|---|---|---|---|
| API (`api/tests`) | **39** | `conftest.py`, `_fake_smtp.py` (helpers, no cuentan) | 397 |
| Agente (`agent/tests`) | **14** | `conftest.py`, `__init__.py` | 177 |

`find api/tests agent/tests -name "test_*.py"`: no hay subcarpetas. **El informe de discrepancias dice 41 / 12; el conteo real es 39 / 14.** La tesis dice 35 / 14: el 14 del agente coincide con el repo; el de la API (35) está desactualizado y el valor actual es 39. Contando `conftest.py` y los helpers (`_fake_smtp.py`, `__init__.py`) serían 41 / 16: el 41 del informe para la API coincide con ese criterio (39 + 2); el 12 del agente no coincide con ningún criterio (14 archivos de prueba, 16 con conftest e `__init__`).

**Aclaración sobre los conteos por archivo del informe (§3, ítems 3, 5 y 7):** coinciden con el número de funciones `def test_` (no expanden `@pytest.mark.parametrize`). Con `--collect-only` las cifras son otras:

| Archivo | Informe | `collect-only` |
|---|---|---|
| `test_notificaciones_gemini.py` | 13 | **19** |
| `test_notificaciones_smtp.py` | 6 | **6** |
| `test_enforcement_revert.py` (agente) | 17 | **20** |
| `test_require_agent_key.py` | 14 | **16** |
| `test_auth_agente.py` | 11 | **16** |
| `test_sesion_dashboard.py` | 9 | **10** |
| `test_auth_login.py` | 6 | **22** |
| `test_manage_agent_key.py` | 3 | **3** |
| `test_gate_promocion.py` | 12 | **13** |

(`grep -c "def test_"` da 13 / 11 / 14 / 17 / 9 / 6 / 12 respectivamente; la tesis `producto.tex:89` dice 12 para el gate.) Para la tesis conviene usar la columna `collect-only`.

## 2. Tarea 2: meta del 85 %

Las cuatro métricas de la medición local completa quedan por encima de 85 %: API líneas 94,00 %, API líneas + ramas 92,60 %, agente líneas 89,34 %, agente líneas + ramas 88,14 %. **No hizo falta escribir pruebas ni tocar exclusiones.**

Informativo (módulos con menos cobertura de líneas, `resumen.md`): `agent/enforcement.py` 72,9 % (90 sin cubrir), `agent/api_client.py` 82,2 % (16), `api/app/scoring/lstm_service.py` 63,4 % (15), `hybrid_service.py` 87,1 % (26 sin cubrir), `paths.py` 68,8 % (5). No bajan ningún total de 85 %.

**Pregunta para el autor (umbral del job `api` de CI):** hoy el job da **80,04 % combinado** (81,79 % de líneas) sin artefactos, con umbral 74 %. Subirlo a 85 % exige +4,96 puntos combinados, es decir cubrir sin artefactos el núcleo del scoring (`hybrid_service.py`, `lstm_service.py`, `isoforest_service.py`, `routes.py`: lo que hoy salta por falta de modelos) con modelos simulados. No se hizo; falta decidir.

## 3. Tarea 3: mapeo CU/HU → pruebas

Fuentes: nodeids de `--collect-only` (§1e), relaciones CU→HU de `requerimientos.tex` (CU-01: HU-01 a HU-04, HU-15, HU-16; CU-02: HU-05 a HU-07 y HU-14; CU-03: HU-08 a HU-10; CU-04: HU-11 a HU-13) y la matriz `docs/verificacion/e75_matriz_trazabilidad.md` §5. De esa matriz se extrajeron todas las pruebas citadas por nombre (50 referencias archivo::prueba) y se comprobó que **todas existen** en el `collect-only` actual. Los números entre paréntesis son las pruebas del archivo completo; en archivos mixtos (marcados `*`) solo una parte corresponde al CU/HU.

### 3.1 CU → archivos de prueba

| CU | Archivos (pruebas del archivo) | Archivos | Pruebas (suma de los archivos) |
|---|---|---|---|
| CU-01 Evaluar riesgo y mitigar | `test_event_factory_contract` (5), `test_event_buffer_4xx` (13), `test_collectors_unitarios` (41), `test_collectors_snapshot` (15), `test_circuit_breaker` (6), `test_e2e_pdp_pep` (2), `test_scoring_reglas` (14), `test_confirmacion_estado` (14), `test_main_loop` (12), `test_score_confirmacion` (2), `test_enforcement_revert` (20), `test_no_reversible` (2), `test_historial_scores_explicacion` (1), `test_eventos_recientes_explicacion` (2), `test_iam_service` (11), `test_iam_eventos` (4), `test_iam_providers` (29), `test_require_agent_key` (16), `test_auth_agente` (16), `test_manage_agent_key` (3) | 20 | 228 |
| CU-02 Configurar política y consultar | `test_eventos_recientes_explicacion` (2), `test_rf22_log_reentrenamiento_y_lecturas`* (10), `test_sin_reportar` (1), `test_config_umbrales_put` (7), `test_config_mensajes_niveles` (3), `test_config_auth_y_validacion`* (56), `test_notificaciones_smtp` (6), `test_notificaciones_gemini` (19), `test_auditoria_api` (14), `test_auth_login` (22), `test_sesion_dashboard` (10), `test_iam_config` (14) | 12 | 164 |
| CU-03 Reentrenar y promover | `test_config_atomicidad`* (9), `test_reentrenamiento_scheduler_decision` (23), `test_gate_promocion` (13), `test_reentrenamiento_backup` (7), `test_rf22_log_reentrenamiento_y_lecturas`* (10), `test_export_clue_filtro` (8) | 6 | 70 |
| CU-04 Período de aprendizaje | `test_cu04_aprendizaje` (5), `test_config_aprendizaje_put` (7) | 2 | 12 |

Cambios respecto de la propuesta del informe (§3.4): CU-01 suma los archivos del agente que verifican HU-01, HU-03 y HU-04 (la propuesta solo nombraba 3 del lado API), más `test_auth_agente` y `test_manage_agent_key` (RNF-03); CU-02 suma `test_auth_login`, `test_sesion_dashboard` (HU-14), `test_notificaciones_*` (HU-07, RF-31), `test_config_*` (HU-06) y se **quita** `test_historial_scores_explicacion` (pasa a CU-01 por HU-15, ver matriz); CU-03 suma `test_export_clue_filtro` (RF-19) y `test_config_atomicidad` (HU-08). Los archivos de CU-01 y CU-02 se solapan en `test_eventos_recientes_explicacion` (2) y los de CU-02 y CU-03 en `test_rf22_log_reentrenamiento_y_lecturas` (10): la suma por CU cuenta esas pruebas dos veces.

Archivos que no pertenecen a ningún CU (infraestructura o transversales): 15 archivos, 112 pruebas. API (10 archivos, 63 pruebas): `test_aislamiento_postgres` (2), `test_dedup_ttl` (2), `test_deploy_flags` (8), `test_drift_service` (5), `test_health_ready` (3), `test_history_store_engine_falso` (33), `test_hybrid_service_backdated` (1), `test_paridad_features_v2` (3), `test_reload_artifacts_endpoint` (4), `test_reset_conserva_sesion_y_agent_key` (2). Agente (5 archivos, 49 pruebas): `test_config_api` (13), `test_config_demo_root` (5), `test_config_validacion` (13), `test_event_buffer_oserror` (4), `test_process_filter` (14). Los 38 archivos asignados a algún CU suman 462 pruebas (sin repetir archivos); 462 + 112 = 574.

### 3.2 HU → archivos de prueba

| HU | Archivos (pruebas) | Pruebas | Verificación de lo que falta |
|---|---|---|---|
| HU-01 Recolección | `test_event_factory_contract` (5), `test_event_buffer_4xx` (13), `test_collectors_unitarios` (41), `test_collectors_snapshot` (15), `test_circuit_breaker` (6) | 80 | c3 (sin contenido de archivos, teclas ni capturas): ausencia verificada por lectura de código y `grep` (`collectors.py:142-153`), más `test_sin_cmdline_ni_username_ni_rutas` |
| HU-02 Puntaje | `test_e2e_pdp_pep` (2), `test_scoring_reglas` (14) | 16 | `test_e2e_pdp_pep` se omite sin artefactos. Ninguna prueba afirma `0 ≤ puntaje ≤ 100` (matriz, HU-02 c1) |
| HU-03 Mitigación | `test_confirmacion_estado` (14), `test_main_loop` (12), `test_score_confirmacion` (2), `test_e2e_pdp_pep` (2) | 30 | c3 (sin nuevo inicio de sesión): ausencia, sin prueba; ejecución real de acciones sobre el sistema: manual (RF-08) |
| HU-04 Reversión | `test_enforcement_revert` (20), `test_no_reversible` (2) | 22 | `icacls` simulado; la restitución exacta de permisos reales se verifica a mano en Windows |
| HU-05 Estado de riesgo | `test_eventos_recientes_explicacion` (2), `test_rf22_log_reentrenamiento_y_lecturas`* (10), `test_sin_reportar` (1) | 13 | Listado y detalle del dashboard: sin pruebas de frontend, verificación manual contra la API en local |
| HU-06 Umbrales y acciones | `test_config_umbrales_put` (7), `test_config_mensajes_niveles` (3), `test_config_auth_y_validacion`* (56) | 66 | El efecto de un cambio de rangos sobre el evento siguiente no tiene prueba (solo el de acciones) |
| HU-07 Notificaciones y auditoría | `test_notificaciones_smtp` (6), `test_notificaciones_gemini` (19), `test_auditoria_api` (14) | 39 | Envío real de correo: manual; SMTP y Gemini falseados |
| HU-08 Planificación | `test_config_atomicidad`* (9), `test_reentrenamiento_scheduler_decision` (23) | 32 | — |
| HU-09 Reentrenamiento y promoción | `test_reentrenamiento_scheduler_decision` (23), `test_gate_promocion` (13), `test_reentrenamiento_backup` (7) | 43 | Promoción con un modelo genuinamente nuevo producido por Fase1-6: **sin prueba automatizada**, no se ejercitó (verificación manual pendiente) |
| HU-10 Historial de reentrenamientos | `test_rf22_log_reentrenamiento_y_lecturas`* (10) | 10 | La API tiene prueba; la vista del dashboard y el alta manual desde el formulario se verifican a mano |
| HU-11 Período de aprendizaje | `test_cu04_aprendizaje` (5) | 5 | Se omite sin artefactos |
| HU-12 Seguimiento y umbral | `test_config_aprendizaje_put` (7) | 7 | El indicador de progreso del dashboard (`LearningProgressBadge.tsx`) se verifica a mano |
| HU-13 Transición automática | **Sin prueba automatizada propia** (`test_cu04_aprendizaje::test_al_alcanzar_el_umbral_el_evento_de_archivo_sale_de_aprendizaje` ejercita la salida con artefactos; el dashboard no tiene tests) | — | Manual: ver el indicador desaparecer al llegar al umbral |
| HU-14 Autenticación | `test_auth_login` (22), `test_sesion_dashboard` (10), `test_config_auth_y_validacion`* (56) | 88 | Que el panel redirija con el token vencido: manual |
| HU-15 Explicación persistida | `test_historial_scores_explicacion` (1), `test_eventos_recientes_explicacion` (2) | 3 | La explicación se persiste con el cierre de día (1 prueba, se omite sin artefactos); "no se recalcula tras reentrenar": **sin prueba automatizada**, se verifica por lectura de código |
| HU-16 Contexto IAM | `test_iam_service` (11), `test_iam_eventos` (4), `test_iam_providers` (29), `test_iam_config` (14) | 58 | Keycloak real y Entra ID: ensayo manual (Entra sin tenant, solo `requests` simulado) |

Las asignaciones de HU-10, HU-12, HU-13, HU-14 y HU-15 las remite la matriz a otros documentos sin nombrar pruebas; en este informe se completaron leyendo los nombres de las pruebas de cada archivo (`collect-only`), no el cuerpo de cada una.

### 3.3 Conteos pedidos

| Grupo | Archivo | Pruebas (`collect-only`) |
|---|---|---|
| RF-31 | `test_notificaciones_gemini.py` | 19 |
| RF-31 | `test_notificaciones_smtp.py` | 6 |
| RF-08 | `test_enforcement_revert.py` (agente) | 20 |
| RNF-03 | `test_require_agent_key.py` | 16 |
| RNF-03 | `test_auth_agente.py` | 16 |
| RNF-03 | `test_sesion_dashboard.py` | 10 |
| RNF-03 | `test_auth_login.py` | 22 |
| RNF-03 | `test_manage_agent_key.py` | 3 |
| RNF-03 (suma) | los cinco anteriores | 67 |

## 4. Tarea 4: verificaciones puntuales (solo lectura)

### 4.1 Migración `010_metricas_modelo_gate_benchmark.sql`

**Contradicción entre documentos, sin resolver contra la base:**
- `CLAUDE.md` ("Estado final de los modelos") y `docs/analysis/informe_discrepancias_tesis_pruebas_20261018.md:69` dicen "pendiente de correr a mano". Esa afirmación viene de `docs/analysis/sesion_s6b_verificacion_20261008.md:54` (consulta de solo lectura a `information_schema.columns` el 2026-10-08: faltaban `rol`, `metricas` y `motivo`).
- `informes_codigo_e75/21_cifras_finales.md:69-70` (último commit 2026-10-10 13:06) dice que la migración **se corrió el 2026-10-10** con el mismo SQL vía `psycopg2`, que era un no-op porque la tabla ya tenía `rol`, `metricas` y `motivo` y las columnas ya eran nullable, y que hay 8 filas con `rol` NULL.
- No se consultó Supabase (no corresponde sin autorización). Estado más reciente documentado: **aplicada** (informe 21, posterior a la sesión S6B). `CLAUDE.md` y el informe de discrepancias están desactualizados en este punto y conviene corregirlos antes de afirmar en la tesis que está pendiente.

### 4.2 Versión desplegada en la EC2

Sin prender la instancia **no se puede saber qué release corre hoy**. Lo que muestran los documentos y el disco local:
- Releases subidas a S3 (`s3://pfi-ueba-deploy-996918499646/releases/<id>/`, `docs/infra/plan_b_sesion2b.md:34`): `20261006-110357-c8c52f2` (la que cita el informe); `20261010-115202-e1e7450` (`informes_codigo_e75/18_en_vivo.md:3,14` según `docs/verificacion/e75_demo_diagnostico.md:21`, "API release `20261010-115202-e1e7450`"); y, según las carpetas locales `%TEMP%\pfi-releases`, otras armadas el 2026-10-15 (`20261015-142437-5204033`, `20261015-142444-5204033`, `20261015-143709-b499fa3`). Que alguna de las de 2026-10-15 se haya subido o desplegado no está documentado.
- `docs/general/post_75.md:20`: "Según la documentación es `e1e7450`; no se pudo verificar porque faltaban credenciales". `docs/verificacion/e75_matriz_trazabilidad.md:33`: "La EC2 de la demo corre el release `e1e7450`". Es decir, **el informe de discrepancias (`c8c52f2`) está desactualizado**: documentación posterior apunta a `e1e7450` como la última desplegada documentada.
- Artefactos: `empaquetar_api.ps1` empaqueta los 9 obligatorios (`isolation_forest.joblib`, `lstm_autoencoder.keras`, `lstm_threshold.pkl`, `scaler_isoforest.pkl`, `scaler_lstm.pkl`, `type_encoding.pkl`, `config_score_hibrido.json`, `iso_train_reference.pkl`, `lstm_user_mean_error_train_reference.pkl`) desde el disco local, con `manifest.json` y `SHA256SUMS` dentro de cada release. La release local `20261015-143709-b499fa3` (commit `b499fa3`, 2026-10-15T17:37:09Z) lista, entre otros: `isolation_forest.joblib` sha256 `8de938982e3095…` (1 857 512 bytes), `lstm_autoencoder.keras` `d5f12c899e0eee…`, `scaler_isoforest.pkl` `631698514d3fcc…`, `scaler_lstm.pkl` `51b7f52e44c83b…`, `iso_train_reference.pkl` `95d41f57002683…` y `lstm_user_mean_error_train_reference.pkl` `3bab9693a0d0a3…`. **Los seis coinciden con los archivos del disco de hoy** (`sha256sum`, 2026-10-18; fechas de los archivos: modelos 2026-09-02, referencias 2026-10-06). Sirve para la release `b499fa3`, no se sabe si esa es la que está en la EC2.
- Los modelos del 2026-09-02 son los mismos que usa el set v1 "en producción" del cierre de modelos (2026-10-08); entonces la EC2 sirve el set v1 con independencia de cuál de esas releases sea, salvo que `c8c52f2` (2026-10-06) tuviera referencias de percentil anteriores a las regeneradas el 06/10: no se verificó.
- Para saberlo hay que ejecutar `infra\deploy\estado.ps1` (requiere credenciales y la instancia encendida) o leer `/opt/scoring/current` por SSM.

### 4.3 Ensayo de 50 escrituras concurrentes a Postgres

`docs/general/ensayo_pool_hash_chain_20260909.md:5`: "íntegramente contra un Postgres y un Redis descartables, locales, nunca contra Supabase real". `:20`: Postgres 16 en Docker, puerto 5433, migraciones `001`, `005` y `007`. `:132`: `SUPABASE_DB_URL="postgresql://postgres:test@localhost:5433/postgres"`. **Corrió contra Postgres local (Docker)**, no Supabase. `errores_postgres_total` no se movió ni con 50 concurrentes (`:82`).

## 5. Discrepancias encontradas con el informe de referencia

1. Archivos de prueba: 39 (API) / 14 (agente) contando solo `test_*.py`; el informe dice 41 / 12 (el 41 incluye `conftest.py` y `_fake_smtp.py`; el 12 no tiene explicación) (§1e).
2. Conteos por archivo del informe §3 (13, 17, 14, 11, 9, 6) son de `def test_`, no de `collect-only` (§1e).
3. Migración 010: los documentos se contradicen; el más reciente dice que se aplicó el 2026-10-10 (§4.1).
4. Release en la EC2: la documentación posterior dice `e1e7450`, no `c8c52f2` (§4.2).
5. Modelos y cobertura: sin diferencias con la tesis salvo el recuento de pruebas (353 → 397) y los números que ya listaba el informe.
