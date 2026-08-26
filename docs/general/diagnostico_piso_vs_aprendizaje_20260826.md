# Diagnóstico: `regla_piso` vs. ablande de `accion_id` durante `en_aprendizaje` (insumo para CU-04)

Diagnóstico read-only, sin cambios de código. Objetivo: resolver con evidencia de código si `regla_piso` puede forzar un `accion_id` de bloqueo real durante el período de aprendizaje (`total_events<20`), para redactar correctamente CU-04.

## Respuesta directa

**No.** El ablande de Acción 1 gana siempre sobre `regla_piso`. `regla_piso` (`assign_nivel_con_piso`) solo escribe `nivel_sugerido` — nunca toca `accion_id`. `accion_id` se decide después, en un bloque `if/elif/else` separado que ignora por completo el valor de `nivel_sugerido`.

`api/app/scoring/hybrid_service.py:282-293`:

```python
nivel_sugerido = score_common.assign_nivel_con_piso(
    risk_score_hibrido, iso_result.is_anomaly, is_anomaly_lstm_user,
    thresholds=umbrales, nivel_piso=artifacts.config["regla_piso"]["nivel_minimo"],
)
accion_sugerida = ACCION_SUGERIDA[nivel_sugerido]
if event["type"] in EVENTOS_RECURSO_SENSIBLE:
    accion_id = get_acciones()[nivel_sugerido]
elif state.total_events < UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS:
    accion_id = ACCION_USUARIO_NUEVO
else:
    accion_id = get_acciones()[nivel_sugerido]
```

`nivel_sugerido` queda **sin ablandar** — coherente con lo ya documentado en CLAUDE.md ("el ablande no toca `nivel_sugerido`/`regla_piso`"). Solo `accion_id` se fuerza a `"alertar"`.

## Traza concreta: uid con `total_events=5`, evento no-sensible, `regla_piso` daría "crítico"

1. `hybrid_service.py:283-286` — `nivel_sugerido = "critico"` (vía `regla_piso`). Nadie lo reescribe después: queda igual en la respuesta (`nivel_sugerido`, L305) y en `state.last_nivel_sugerido` (L296).
2. `hybrid_service.py:287` — `accion_sugerida = ACCION_SUGERIDA["critico"]`. Solo texto descriptivo humano, no ejecuta ni decide nada.
3. `hybrid_service.py:288` — `event["type"] in EVENTOS_RECURSO_SENSIBLE` → `False` (evento no sensible).
4. `hybrid_service.py:290` — `state.total_events < UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS` → `5 < 20` → `True`.
5. `hybrid_service.py:291` — `accion_id = ACCION_USUARIO_NUEVO` → `"alertar"`. Asignación incondicional: no consulta `nivel_sugerido` ni `get_acciones()`.

**Resultado final:** `nivel_sugerido="critico"`, `accion_id="alertar"`. Ningún bloqueo real (`terminar_procesos`, `denegar_carpeta`, `terminar_y_denegar`, `suspender_proceso`) es alcanzable en este caso concreto.

## Única excepción real: `EVENTOS_RECURSO_SENSIBLE`

`EVENTOS_RECURSO_SENSIBLE = {"file_created", "file_written", "file_renamed", "file_deleted"}` (`hybrid_service.py:84`). Es el único branch (línea 288) que puede llegar a `get_acciones()[nivel_sugerido]` — y por lo tanto a un `accion_id` de bloqueo real — con `total_events<20`.

**Matiz importante**, no documentado hasta ahora: el chequeo que decide `accion_id` (líneas 288 y 290) es una **relectura independiente e inline** de la misma condición, no una llamada a `state.en_aprendizaje()`. `redis_state.py:225-236` (`UserScoringState.en_aprendizaje(umbral, es_evento_sensible)`) sí existe y sí recibe `es_evento_sensible`, pero solo alimenta el campo de respuesta `en_aprendizaje` expuesto en `EventoScoreOut`/`UsuarioResumen` (`hybrid_service.py:310-312`) — no participa en absoluto del cálculo de `accion_id`. Son dos piezas de código separadas con el mismo predicado (`event["type"] in EVENTOS_RECURSO_SENSIBLE`, luego `total_events < umbral`), hoy lógicamente equivalentes, pero no el mismo código — un cambio futuro en una de las dos no se propaga automáticamente a la otra.

```python
# redis_state.py:225-236
def en_aprendizaje(self, umbral: int, es_evento_sensible: bool = False) -> bool:
    if es_evento_sensible:
        return False
    return self.total_events < umbral
```

No existe ningún otro override, flag o excepción en `hybrid_service.py` que permita un `accion_id` bloqueante con `total_events<20` fuera de este único branch (`EVENTOS_RECURSO_SENSIBLE`).

## Cobertura de test

**Ninguna.** Grep en todo el repo por `regla_piso`/`assign_nivel_con_piso` y por `en_aprendizaje`/`aprendizaje`, juntos o por separado, no da coincidencias en ningún `test_*.py`:

- `api/tests/test_drift_service.py` — sin coincidencias.
- `api/tests/test_hybrid_service_backdated.py` — sin coincidencias (cubre otra cosa: cierre de día por evento backdated, no el path de `accion_id`/`nivel_sugerido`).
- `agent/tests/*` — sin coincidencias (alcance distinto: collectors, enforcement, filtro de procesos).

Es un hallazgo en sí mismo: la interacción `regla_piso` + `en_aprendizaje` nunca se verificó con un test automatizado.

## Resumen para CU-04

Durante el período de aprendizaje, el sistema **muestra** el nivel de riesgo real sin ablandar (incluso "crítico" vía `regla_piso`), pero **nunca ejecuta** una acción de bloqueo real salvo que el evento sea sobre un recurso sensible (creación/escritura/renombrado/borrado de archivo). Esto debería quedar explícito en la descripción de CU-04 como comportamiento intencional (ablande de acción, no de nivel), con la salvedad de que la lógica que lo garantiza está duplicada (no reutiliza `en_aprendizaje()`) y sin cobertura de test.
