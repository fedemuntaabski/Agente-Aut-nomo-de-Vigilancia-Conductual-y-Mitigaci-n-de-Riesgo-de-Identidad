# RF-13 — fix: validar `regla_piso.nivel_minimo` contra `umbrales` en `PUT /config/umbrales`

Rama: `fix/rf13-validacion-regla-piso`, creada desde `analysis/regla-piso-nivel-minimo-validacion`
(diagnóstico previo, read-only: `docs/general/diagnostico_regla_piso_nivel_minimo_rf13.md`).
Sin commit — pendiente de revisión/commit por el autor.

## Problema

`PUT /config/umbrales` no validaba que `regla_piso.nivel_minimo` (constante fija,
`models/score_hibrido/config_score_hibrido.json`, valor real: `"alto"`) siguiera existiendo
entre las keys del set de `umbrales` que se estaba por persistir. Si un admin excluía o
renombraba ese nivel, la API respondía `200 OK` igual, y el primer evento subsiguiente que
disparara la regla de piso fallaba con `400` dentro de `assign_nivel_con_piso`
(`scripts/_score_common.py:85-106`) — persistente para todo uid hasta corregir la config a mano.

Mismo patrón de cross-check ya existía para `acciones`/`notif_niveles`
(`_validate_acciones`/`_validate_notif_niveles`, `config_store.py`), nunca extendido a
`umbrales` en sí.

## Cambios aplicados

**`api/app/scoring/config_store.py`**
- Nueva función `_validate_regla_piso(umbrales, nivel_minimo)`: `ValueError` si `nivel_minimo`
  no está en las keys de `umbrales`.
- `set_umbrales` ahora recibe un segundo parámetro obligatorio, `nivel_minimo_piso: str`, y
  llama a `_validate_regla_piso` junto con `_validate_umbrales` antes de persistir en Redis.

**`api/app/scoring/routes.py`**
- `put_config_umbrales` resuelve `artifacts = get_artifacts()` y pasa
  `artifacts.config["regla_piso"]["nivel_minimo"]` a `set_umbrales` — mismo patrón que
  `put_config_acciones` (que ya pasa `get_umbrales(get_artifacts())` a `set_acciones`).

Único caller de `set_umbrales` en todo el repo era `routes.py:352` (grep confirmado antes de
tocar la firma) — no hubo otros call sites que actualizar. Ningún test en `api/tests/` llama
`set_umbrales`/`get_umbrales`/`config_store` directo — la suite no requirió cambios.

## Validación

**1. Repro original, ahora corregido** (`TestClient` con `SCORING_FAKE_REDIS=1`, admin key
propia vía `SCORING_ADMIN_KEY`):

- `PUT /config/umbrales` con set que excluye `"alto"` (nivel real de `regla_piso.nivel_minimo`):
  ```
  400 Bad Request
  {'detail': "umbrales no puede excluir el nivel de regla_piso ('alto'): niveles recibidos ['bajo', 'critico_renombrado', 'medio']"}
  ```
  Mensaje deja explícito que el problema es la exclusión del nivel de `regla_piso`, no un error
  genérico de rango/contigüidad.

**2. No regresión del caso sano**: `PUT /config/umbrales` con un set válido que incluye
`"alto"`:
  ```
  200 OK
  {'bajo': [0.0, 40.0], 'medio': [40.0, 70.0], 'alto': [70.0, 90.0], 'critico': [90.0, 100.0]}
  ```
  Confirmado además con `GET /config/umbrales` inmediatamente después — misma persistencia en
  Redis (fake) que antes del fix, sin cambio de comportamiento para el caso sano.

**3. Suite pytest completa** (`api/tests/`, `pytest -q`): **29 passed**, sin fallos ni
warnings nuevos atribuibles a este cambio. Confirma que nada dependía de la firma vieja de
`set_umbrales` (0 call sites adicionales encontrados).

**4. `run_regression_test.py`**: no ejecutado — este fix es de validación de config
(`PUT /config/umbrales`), no toca `hybrid_service.py`/`isoforest_service.py`/`lstm_service.py`
ni el camino de cálculo del score en sí. No bloqueante para este cambio, según lo acordado.

## Qué no se tocó

- `feature/piso-ancla-y-xai` — intacta, sin mergear.
- `nivel_minimo` sigue siendo una constante fija, no runtime-editable (decisión de diseño
  aparte, fuera de alcance de este fix).
- Ningún otro endpoint — solo `PUT /config/umbrales` tenía el caller real de `set_umbrales`.
