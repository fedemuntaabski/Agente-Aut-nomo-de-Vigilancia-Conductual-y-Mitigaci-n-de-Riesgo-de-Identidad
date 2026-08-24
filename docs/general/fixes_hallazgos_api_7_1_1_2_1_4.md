# Fixes implementados — hallazgos_api_7: 1.1, 1.2, 1.4

Sesión de implementación sobre `docs/api/hallazgos_api_7.md` y
`docs/general/opciones_fix_1_1_1_2_y_cierre_1_4.md`, rama `feature/auditoria-api`, sin commits
(el autor commitea manualmente desde VS Code). Implementa las 3 opciones ya decididas por el
autor: 1.4 = validar NaN/Infinity; 1.1 = opción (a); 1.2 = opción (a). No se tocó ningún otro
hallazgo de la serie 7 ni de series anteriores.

## Fix 1 — 1.4: `_validate_umbrales` rechaza NaN/Infinity

`api/app/scoring/config_store.py`:
- Línea 37: agregado `import math`.
- Líneas 68-70 (dentro de `_validate_umbrales`): agregado un chequeo `math.isfinite()` sobre
  `low`/`high` de cada nivel, antes del resto de chequeos existentes. Rechaza con
  `ValueError(f"umbral de {nivel!r} no finito: [{low}, {high})")` — mismo tipo de excepción y
  mismo estilo de mensaje que el resto de la función.

No se tocó `schemas.py` ni `scripts/_score_common.py`, como pedía el encargo.

**Validación puntual**: `PUT /config/umbrales` con `critico=[90.0, NaN]` (via `TestClient`,
`SCORING_FAKE_REDIS=1`) → `400 {"detail":"umbral de 'critico' no finito: [90.0, nan)"}`. Un
payload válido en el mismo proceso sigue devolviendo `200`. `routes.py:272-277` ya atrapaba
`ValueError` → 400 desde antes, no requirió cambios.

## Fix 2 — 1.1: descartar backdated del agregado diario, sin descartar scoring en tiempo real

`api/app/scoring/hybrid_service.py`:
- Línea 15: agregado `import logging`; línea 38: `logger = logging.getLogger(__name__)` (no
  existía logger en este módulo).
- Líneas 164-194: el branch de cierre (antes un único `if`) pasó a `if is_backdated: ... elif
  <condición de cierre original, sin cambios>: ...`. `is_backdated = state.iso_day.date is not
  None and event_date < state.iso_day.date`, calculado antes del `if/elif`. La rama backdated
  solo loguea un WARNING con `uid`/`event_date`/`iso_day.date` — no toca `state.iso_day` ni
  `state.hybrid_anchor`. El caso `event_date == iso_day.date` sigue sin entrar a ninguna rama
  (confirmado por lectura antes de tocar nada, tal como pedía el encargo).
- Líneas 206-215: **hallazgo de esta sesión, no explícito en el encargo original**. Guardar
  solo el branch de cierre no alcanza: la llamada a `update_daily_aggregate(state.iso_day,
  event, event_date)` que sigue más abajo (antes incondicional) también resetea el acumulado
  cuando `event_date != state.iso_day.date` — es el mismo mecanismo interno que el branch de
  cierre, viviendo en `isoforest_service.py`, fuera del área que el encargo señalaba. Sin
  guardar también este punto, un evento backdated seguiría pisando `state.iso_day` con un
  acumulador nuevo fechado en el pasado, aunque el branch de cierre ya estuviera protegido. Fix
  aplicado: `if is_backdated: _, feature_dict = update_daily_aggregate(...)` (resultado
  descartado, `state.iso_day` no se reasigna) `else: state.iso_day, feature_dict =
  update_daily_aggregate(...)` (comportamiento original, sin cambios). El `feature_dict`
  descartable sigue siendo válido para scorear ese evento puntual en tiempo real — mismo
  mecanismo que ya usa el código para "día nuevo", solo que acá el resultado no se persiste.
  No se tocó `isoforest_service.py`.
- El resto de `_mutate` (buffer LSTM, `state.continuity`, `personal_baseline`, cálculo de
  `risk_score_hibrido`/`nivel_sugerido`/`accion_id`) sigue corriendo sin cambios para el evento
  backdated, tal como especificaba la opción (a) — incluyendo `state.continuity`, que sí se
  actualiza con el timestamp del evento backdated (parte del trade-off ya aceptado en la opción
  (a), no un descuido de esta sesión).

**Test nuevo**: `api/tests/test_hybrid_service_backdated.py` (no había nada similar para
extender — `test_drift_service.py` es un test unitario puro de otro módulo). Mismo patrón que
`scripts/run_regression_test.py`: `SCORING_FAKE_REDIS=1`, `TestClient(app)`, `reset_state`.
Escenario: evento día D, evento día D+1 (cierre normal), evento backdated fechado D otra vez.
Verifica: (a) `iso_day.date`/`hybrid_anchor` leídos de Redis después del evento backdated
siguen apuntando a D+1 sin cambios; (b) la respuesta del evento backdated trae
`nivel_sugerido`/`accion_id`/`risk_score_hibrido` no nulos (sigue generando enforcement real);
(c) se logueó un WARNING con "backdated" en el mensaje (via `caplog`). **PASSED.**

## Fix 3 — 1.2: try/except best-effort post-`update_state()`

`api/app/scoring/hybrid_service.py` (líneas ~296-306): `push_recent_event(uid, {...})` quedó
envuelta en `try/except Exception: logger.exception("No se pudo actualizar eventos recientes
uid=%r", uid)` — mismo patrón que `write_closed_day`/`write_evento_crudo` en `history_store.py`.

`api/app/scoring/notifications.py` (`notificar_admin_si_corresponde`, líneas 273-361): en vez
de agregar un segundo `try/except`, se extendió el único `try` ya existente para que arranque
justo después de la firma de la función — ahora envuelve `get_emails_admin()` y
`notif_cooldown_activo(uid)` (antes corrían afuera, sin protección) además de todo lo que ya
protegía. Los dos `return` tempranos (sin SMTP configurado / cooldown activo) siguen
funcionando igual dentro del `try` — un `return` dentro de un `try` no dispara el `except`. No
se agregó un try/except nuevo, tal como pedía el encargo evaluar-y-elegir-la-opción-más-limpia.

**Resultado esperado, no re-verificado end-to-end con una falla real inyectada** (habría
requerido mockear una excepción de Redis a mitad de `push_recent_event`/`get_emails_admin`, no
pedido explícitamente en el encargo): por inspección de código, cualquier excepción en las 3
llamadas ahora protegidas queda contenida antes de llegar a `routes.py:post_evento` — la
respuesta sigue siendo `200` con la decisión ya calculada. `get_notif_niveles()` (otra lectura
Redis en la misma cola, línea ~314) **no** se tocó — no estaba nombrada en el encargo ni en el
hallazgo original como una de las llamadas a proteger, y "no tocar nada fuera de lo detallado"
aplicaba explícitamente.

## Regresión — sorpresa encontrada, documentada sin ocultar

`SCORING_API_KEY= SCORING_ADMIN_KEY= python scripts/run_regression_test.py` (vía
`.venv/Scripts/python.exe`, ~16 min, 59249 eventos del uid data-rich incluidos) dio **6
discrepancias**, no la 1 esperada:

```
FALLO: 6 discrepancia(s) real(es)
 - digital-harlequin-possum-procuratorfiscal 2020-05-15: diff=2.094091
 - digital-harlequin-possum-procuratorfiscal 2020-05-19: diff=3.981435
 - digital-harlequin-possum-procuratorfiscal 2020-05-20: diff=4.629019
 - digital-harlequin-possum-procuratorfiscal 2020-05-22: diff=5.874053
 - digital-harlequin-possum-procuratorfiscal 2020-09-08: diff=1.016147
 - big-maroon-lynx-radiocontroller 2022-09-29 (convergencia historial completo): diff=17.848694
   (tolerancia 0.5 — el hallazgo previo documentaba este mismatch como ya conocido, pero con
   una magnitud mucho menor a 17.85; no se investigó la magnitud exacta previa en esta sesión)
```

**Investigado antes de reportarlo como bug propio**: cero eventos backdated en todo el
historial de ambos uids (`grep "Evento backdated descartado"` sobre el log completo → 0
matches; confirmado también por separado para `digital-harlequin-possum-procuratorfiscal`:
0 pares fuera de orden cronológico en su `.jsonl`). El guard nuevo del Fix 2 nunca se disparó
en todo el replay, así que no pudo haber causado estas discrepancias. Como confirmación
adicional: se guardó temporalmente `git stash` de los 3 archivos modificados de esta sesión
(`config_store.py`, `hybrid_service.py`, `notifications.py` — sin tocar el test nuevo,
untracked) y se reprodujo el replay de `digital-harlequin-possum-procuratorfiscal` contra el
código **previo a esta sesión**: los mismos 5 mismatches, con los mismos diffs exactos,
aparecen sin ninguno de los 3 fixes aplicados. Stash restaurado (`git stash pop`) inmediatamente
después, confirmado que los 3 archivos volvieron a su estado con los fixes.

**Conclusión**: las 6 discrepancias son drift preexistente del repo, no introducido por esta
sesión — probablemente por alguna combinación de features agregadas después de que el baseline
de `ejemplos_decaimiento.csv`/`score_hibrido_final.csv` se generó (Fase 2a blend personal,
Fase 2b drift, u otro cambio no identificado en esta sesión) sin volver a correr
`run_regression_test.py` para confirmar que seguía en verde. **No se investigó la causa raíz
de este drift** — está fuera del alcance de esta sesión (que es implementar 1.1/1.2/1.4, no
diagnosticar una regresión nueva y distinta) y el autor debería decidir si amerita una sesión de
diagnóstico propia. Los 3 fixes de esta sesión quedan validados como correctos en sí mismos
(test dedicado para 1.1, caso puntual para 1.4, inspección de código + patrón ya probado del
repo para 1.2) independientemente de este hallazgo colateral.

## Resumen de archivos tocados

- `api/app/scoring/config_store.py` — Fix 1.
- `api/app/scoring/hybrid_service.py` — Fix 1.1 y Fix 1.2 (logger nuevo compartido por ambos).
- `api/app/scoring/notifications.py` — Fix 1.2.
- `api/tests/test_hybrid_service_backdated.py` — nuevo, test del Fix 1.1.
- `docs/general/fixes_hallazgos_api_7_1_1_2_1_4.md` — este documento.

Sin cambios en `schemas.py`, `isoforest_service.py`, `scripts/_score_common.py`, ni en ningún
otro hallazgo de la serie 7.
