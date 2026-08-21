# Fase 2b — Drift alert del baseline personal por uid

Resumen de la implementación. Plan completo en
`C:\Users\FEDE\.claude\plans\implementar-fase-2b-del-ticklish-crescent.md`.
**Nada de esto está comiteado** (pedido explícito).

## Qué se hizo

Mecanismo reactivo (sin scheduler, mismo patrón que `_fold_in_closed_day`) que
detecta y audita el corrimiento del `personal_baseline` (Fase 1/2a) contra un
"ancla" fijada cada `DRIFT_ROTATION_DAYS` (7) días. Es **detección/auditoría,
no reset ni enforcement**: no toca `risk_score_hibrido_dia`, `nivel_sugerido`,
`accion_id` ni `regla_piso`.

## Archivos tocados

- `api/app/scoring/redis_state.py` — `PersonalBaselineState` gana 3 campos:
  `anchor_iso`, `anchor_lstm` (copia congelada del `WelfordStat` por feature,
  no solo la media, porque el desvío del corrimiento se calcula con el `m2/n`
  del ancla) y `anchor_date`. `_deserialize_baseline` extendido, tolerante a
  blobs viejos (`anchor_date=None` → dispara la rama "primera vez").
- `api/app/scoring/drift_service.py` (**nuevo**) — `check_and_rotate_anchor()`:
  puro, sin I/O. Si no hay ancla, la fija sin comparar. Si pasaron >=7 días,
  compara media actual vs. media del ancla en desvíos-del-ancla (Bessel,
  mismo criterio que `_feature_z`) contra `DRIFT_THRESHOLD_STD` (2.0), arma
  `DriftFinding`s, y rota el ancla (haya o no drift). Constantes documentadas
  como "sin evidencia empírica propia", mismo criterio que el resto del
  proyecto.
- `api/app/scoring/hybrid_service.py` — llama a `check_and_rotate_anchor` en
  `_mutate`, justo después de `update_personal_baseline` (lee la media ya
  actualizada por Fase 1). Los findings se acumulan en `drift_findings`
  (closure, mismo patrón que `closed_day`) y se persisten **fuera** de
  `_mutate`, después de `update_state()`, best-effort.
- `api/app/scoring/history_store.py` — `write_drift_alerts()` (agrupa
  findings por lado, un INSERT por lado con drift, swallow de excepciones) y
  `list_drift_alerts()` (re-lanza, mismo criterio que el resto del módulo).
- `api/app/scoring/sql/004_create_drift_alerts.sql` (**nuevo**, no ejecutado
  contra Supabase todavía) — tabla `drift_alerts`: `uid`, `fecha`, `lado`,
  `features` (JSONB), `corrimiento_max`, `created_at`. Append-only, RLS
  habilitado sin políticas, clon del patrón de 002/003.
- `api/app/scoring/schemas.py` — `DriftAlertFeature`, `DriftAlertOut`,
  `DriftAlertListOut`. Sin `DriftAlertIn`: la API escribe estas filas
  internamente, no hay carga manual.
- `api/app/scoring/routes.py` — `GET /config/drift-alerts`
  (`require_api_key`, mismo tier que `/config/auditoria`). Solo lectura.
- `CLAUDE.md` — entrada de glosario `personal_baseline` actualizada (la frase
  "sin mecanismo de detección/reset" ahora aclara que la detección ya existe,
  el reset sigue sin existir) + bullet nuevo con el mecanismo completo de
  Fase 2b + bullet nuevo en "Configuración: fija vs. runtime" para
  `DRIFT_ROTATION_DAYS`/`DRIFT_THRESHOLD_STD`.

## Decisiones tomadas durante la implementación

- **Sin frontend**: confirmado con el usuario (pregunta explícita) — solo el
  endpoint GET, nada en `ThresholdsConfigPage` por ahora.
- **Constantes en módulo propio** (`drift_service.py`), no en
  `hybrid_service.py`: la lógica de drift es autocontenida (igual que
  `personal_baseline_service.py` ya vive separado), evita seguir engordando
  `hybrid_service.py`.
- **Tabla `drift_alerts` sin prefijo `historial_`**: nombre descriptivo del
  concepto (son alertas, no un log de acciones manuales), mismo
  patrón append-only + RLS que las tablas `historial_*`.
- **Una fila por lado, no por feature**: si 3 features iso driftean el mismo
  día, es 1 INSERT con `features` como array JSON, no 3 filas — más fácil de
  auditar por evento de rotación.

## Verificación

- **Sintaxis**: `ast.parse` sobre los 6 archivos Python tocados — OK.
- **`scripts/run_regression_test.py`**: **no se pudo ejecutar** en este
  entorno. `import tensorflow` falla de forma standalone (sin ninguno de mis
  cambios en el import chain):
  ```
  AttributeError: `np.complex_` was removed in the NumPy 2.0 release. Use `np.complex128` instead.
  ```
  Confirmado que es preexistente (numpy 2.2.6 instalado, incompatible con la
  versión de TensorFlow instalada) — no relacionado con Fase 2b. Por lectura
  de código: Fase 2b no toca `risk_score_iso`, `lstm_risk_user`,
  `combine_weighted_average` ni `assign_nivel_con_piso` — el chequeo de drift
  se inserta después de que Fase 1 ya mutó `personal_baseline` y su resultado
  no participa del ensamblado de `risk_score_hibrido_dia`. **Pendiente**:
  correr el test en un entorno con numpy/tensorflow compatibles antes de dar
  esto por cerrado — no confirmado empíricamente, solo por lectura.
- **No verificado en runtime** (requeriría Redis + Postgres reales o
  fake-redis + mocks): rotación con ancla ausente, drift real forzado,
  `postgres_ok: false` cuando falta `SUPABASE_DB_URL`, y que `POST /eventos`
  no se rompe si falla la escritura a `drift_alerts`. El diseño sigue
  exactamente el patrón ya probado de `write_closed_day`/`write_reentrenamiento_log`
  (try/except swallow + logger.exception), pero no hay corrida real todavía.

## Pendiente antes de considerar esto terminado

Los 3 ítems originales de esta sección ya están resueltos, en dos sesiones
posteriores (`docs/general/sesiones_41.md` y `docs/general/sesiones_42.md`):

1. **Regression test** — el bloqueo no era el entorno numpy/tensorflow (eso
   se resuelve con `.venv/Scripts/python.exe`, no requiere arreglo), sino que
   el intérprete global tiene un mismatch de numpy/TensorFlow que no afecta a
   `.venv`. Corrido en `sesiones_42.md` con `.venv/Scripts/python.exe`: sin
   discrepancias nuevas atribuibles a Fase 2b ni al fix del ancla (ver detalle
   completo — conteo de OK/WARMUP/MISMATCH y comparación contra el único
   mismatch conocido/aceptado previo — en `sesiones_42.md`).
2. **`004_create_drift_alerts.sql`** — ejecutado contra Supabase (confirmado
   por el usuario en `sesiones_41.md`).
3. **E2E manual** — hecho en `sesiones_41.md` (sección "3b"): secuencia
   completa contra Redis/Postgres reales sobre uid `drift-fase2b-test`, con
   `DriftFinding` real generado (`n_events`/`n_file_events`, corrimiento≈3.00σ)
   y verificado tanto en la fila de `drift_alerts` como en
   `GET /config/drift-alerts`. En el camino se encontró y corrigió un bug
   crítico preexistente (`personal_baseline_service.py:45`): el ancla se
   perdía en cada evento no-anómalo porque `update_personal_baseline`
   reconstruía `PersonalBaselineState` sin reenviar `anchor_iso`/
   `anchor_lstm`/`anchor_date`, dejando el mecanismo de drift inerte en
   producción pese a que `drift_service.py` en sí era correcto (5/5 tests
   unitarios en aislamiento no lo detectaban). Datos de prueba en Supabase
   (fila de `drift_alerts` para `drift-fase2b-test`/2026-01-15) ya borrados
   en `sesiones_42.md`; los uids de prueba en Redis (`drift-fase2b-test`,
   `drift-fase2b-test-broken`) se dejaron como están, sin tocar.
