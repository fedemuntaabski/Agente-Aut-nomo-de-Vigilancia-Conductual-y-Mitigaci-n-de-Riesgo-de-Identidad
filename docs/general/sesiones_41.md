# Sesión 41 — checklist pre-commit Fase 2b (drift alert): tests, bug crítico, E2E real (2026-08-21)

Rama `feature/cu03-reentrenamiento`. Continuación de la sesión que implementó Fase 2b
(`docs/general/fase2b_drift_alert_baseline_personal.md`, ese doc quedó con 3 pendientes
explícitos antes de comitear). Esta sesión resuelve los 3. **Nada comiteado todavía**
(pedido explícito del usuario, sigue en pie).

## Pedido original (3 puntos)

1. Confirmar que `check_and_rotate_anchor()` es testeable sin arrastrar TensorFlow en el import.
2. Tests unitarios standalone (pytest) para esa función, 4 casos concretos.
3. Prueba manual end-to-end contra servidor real (Redis/Postgres reales, sin mocks).

## 1. Import chain — confirmado limpio, sin refactor necesario

`api/app/scoring/drift_service.py` solo importa `math`, `dataclasses`, `datetime`,
`app.scoring.features` y `app.scoring.redis_state`. Cadena recursiva (2 agentes Explore en
paralelo) confirmó cero referencias a `tensorflow`/`keras`/`artifacts.py` en ese árbol de
imports. El único import TF-adjacent de `redis_state.py` (`config_store.py` → `artifacts.py`)
es local a `push_recent_event()`, nunca ejecutado por `check_and_rotate_anchor`. Conclusión:
nada que aislar, la función ya era testeable en aislamiento.

## 2. Tests unitarios — `api/tests/test_drift_service.py` (nuevo)

Repo no tenía pytest instalado ni en `requirements.txt` (confirmado, CLAUDE.md lo documentaba
correctamente). Se agregó `pytest` a `api/requirements.txt` bajo comentario `# Testing`.

5 casos (4 pedidos + 1 de borde agregado):

- `test_caso_a_sin_ancla_la_fija_sin_comparar` — `anchor_date=None` fija sin comparar, sin findings.
- `test_caso_b_menos_de_rotation_days_no_hace_nada` — ancla a 3 días, estado sin cambios.
- `test_caso_c_corrimiento_dentro_de_umbral_rota_sin_findings` — ancla a 7 días, shift=1.0σ, rota sin findings.
- `test_caso_d_corrimiento_sobre_umbral_genera_finding_y_rota` — shift=5.0σ, genera `DriftFinding` y rota.
- `test_boundary_exactamente_dos_std_no_genera_finding` — shift exactamente `DRIFT_THRESHOLD_STD` (2.0), `>` no `>=`, no debe contar (números elegidos para que `std=2.0` sea exacto en float, evita ruido de `sqrt`).

Resultado: **5 passed** (`.venv/Scripts/python.exe -m pytest api/tests/test_drift_service.py -v`).

## 3. Bug crítico encontrado — el E2E real, no el unitario, lo detectó

El E2E manual (servidor uvicorn real, Redis Upstash real, Postgres Supabase real — mismas
credenciales que usa el release, confirmado con el usuario antes de escribir en ellas) reveló
que **el ancla de drift nunca sobrevivía a un segundo evento**: `anchor_iso`/`anchor_lstm` en
Redis quedaban siempre idénticos al estado actual, sin importar cuántos días simulados
pasaran.

**Causa** (`api/app/scoring/personal_baseline_service.py:45`, función `update_personal_baseline`,
Fase 1, preexistente a esta sesión): reconstruía `PersonalBaselineState` en cada evento no-anómalo
sin reenviar `anchor_iso`/`anchor_lstm`/`anchor_date` — los defaults del dataclass los pisaban a
`None`/vacío. Como `check_and_rotate_anchor` (Fase 2b) corre justo después y lee ese mismo
`anchor_date`, veía `None` casi siempre y siempre tomaba la rama "sin ancla todavía, fijar sin
comparar". **El mecanismo de detección de drift estaba completo pero inerte en producción** —
`drift_service.py` en sí es correcto (los 5 tests unitarios lo prueban aislado), el bug estaba
en el llamador.

Repro de 4 líneas:
```python
state = PersonalBaselineState(anchor_date='2026-01-08')
new_state = update_personal_baseline(state, iso_fd, lstm_fd, False, False)
print(new_state.anchor_date)  # None (antes del fix) / '2026-01-08' (después)
```

**Fix aplicado** (`personal_baseline_service.py:45-48`):
```python
return PersonalBaselineState(
    iso=new_iso, lstm=new_lstm,
    anchor_iso=state.anchor_iso, anchor_lstm=state.anchor_lstm, anchor_date=state.anchor_date,
)
```

No detectable por el test unitario del punto 2 (testea `check_and_rotate_anchor` aislado con un
`PersonalBaselineState` armado a mano) ni por lectura de código superficial — solo se vio al
correr la secuencia completa contra el sistema real. Tests re-corridos post-fix: 5/5 verdes.

## 3b. E2E manual — secuencia completa, post-fix

Contra `uvicorn app.scoring.main:app --port 8001` con el intérprete de `.venv` (el intérprete
global `C:\Python312` tiene numpy 2.0, incompatible con TensorFlow instalado — no confundir con
un bug de Fase 2b, es un problema de entorno preexistente y no relacionado).

Refinamiento sobre el plan original: en vez de editar `anchor_date` a mano en Redis, se
condujo el paso de "7 días" enteramente vía el campo `time` de los eventos —
`check_and_rotate_anchor` recibe `event_date` derivado de `event["time"]`, nunca llama
`datetime.now()`, así que no hace falta tocar Redis directamente ni mockear nada. Mismo
mecanismo que ya usa `scripts/simulator.py` para replay histórico.

Secuencia contra uid `drift-fase2b-test`:
1. 24 eventos de baseline (2026-01-01 a 2026-01-06, horario diurno, país AR) → ancla inicial
   degenerada (n=1, varianza indefinida) fijada en el primer evento, como espera el diseño.
2. 1 evento en 2026-01-08 (7 días desde el ancla) → segunda rotación real, compara contra el
   ancla degenerada (se salta, `n<2`), fija ancla nueva no-degenerada: `n=25, mean=2.44, m2=32.16`
   sobre la feature `n_events`.
3. Burst de 20 eventos el mismo día (2026-01-10) → media acumulada sube a `mean=6.02` (`n=45`).
   Shift proyectado: **3.09σ** contra el ancla.
4. 1 evento en 2026-01-15 (7 días desde la segunda ancla) → tercera rotación: **genera
   `DriftFinding`** para `n_events` y `n_file_events` (ambos correlacionados, mismo tipo de
   evento cuenta para las dos features), `corrimiento_std≈3.00`.
5. Verificado: fila nueva en `drift_alerts` (Supabase, vía consulta directa a Redis + `GET
   /config/drift-alerts` con `X-API-Key` tier dashboard) — `postgres_ok: true`, ancla rotada a
   `2026-01-15`.
6. Repetido en uid separado `drift-fase2b-test-broken` con `SUPABASE_DB_URL` roto (override de
   variable de entorno al lanzar el proceso, **nunca se tocó el archivo `.env`** — `load_dotenv`
   no pisa variables ya seteadas, así que es reversible por diseño con solo no volver a
   exportarla). El evento que dispara la tercera rotación (con finding real) devolvió **200**
   igual; el log confirma el intento y el swallow: `ERROR - No se pudo persistir drift_alerts
   uid='drift-fase2b-test-broken' fecha='2026-01-15'` seguido del `OperationalError` de
   conexión rechazada. `write_closed_day` (cierres de día, no relacionado a drift) mostró el
   mismo patrón swallow en los cruces de día previos.

Estado dejado en la nube (real, no local): dos uids de prueba en Redis (`drift-fase2b-test`,
`drift-fase2b-test-broken`) y una fila real en `drift_alerts` (Supabase). **Pendiente de
decisión del usuario**: limpiar o dejar como evidencia — no resuelto todavía en esta sesión.

## Archivos modificados esta sesión

- `api/app/scoring/personal_baseline_service.py` — fix del bug (línea 45).
- `api/requirements.txt` — agregado `pytest`.
- `api/tests/test_drift_service.py` (nuevo) — 5 tests unitarios.
- `docs/general/sesiones_41.md` (nuevo, este archivo).

No se tocó `drift_service.py`, `hybrid_service.py`, `redis_state.py`, `history_store.py`,
`routes.py`, `schemas.py` ni `CLAUDE.md` en esta sesión (esos `M` en `git status` vienen de la
sesión anterior que implementó Fase 2b, no de esta).

## Pendiente antes de comitear

1. Decidir limpieza de `drift-fase2b-test*` (Redis) y la fila de prueba en `drift_alerts`
   (Supabase) — pregunta abierta al usuario, sin responder todavía.
2. `docs/general/fase2b_drift_alert_baseline_personal.md` (sesión anterior) tiene una sección
   "Pendiente antes de considerar esto terminado" con 3 ítems — los ítems 2 (correr
   `004_create_drift_alerts.sql`, ya corrido según el usuario) y 3 (E2E manual, resuelto acá)
   quedaron desactualizados por esta sesión; no se editó ese archivo todavía.
3. `run_regression_test.py` sigue sin poder correr con el intérprete global por el
   numpy/tensorflow mismatch — **sí corre con `.venv/Scripts/python.exe`** (confirmado
   indirectamente: el servidor E2E de esta sesión corrió sobre ese mismo intérprete sin
   problemas). No se corrió ese script específico en esta sesión, solo se confirmó que el
   entorno correcto existe y funciona.
