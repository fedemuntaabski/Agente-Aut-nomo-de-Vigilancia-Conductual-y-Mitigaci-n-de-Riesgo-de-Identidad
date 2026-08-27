# XAI — 4 campos adicionales implementados

Fecha: 2026-08-27. Rama: `feature/xai-campos-adicionales`. Ejecuta la recomendación de
`xai_diagnostico_campos_explicabilidad.md` (mismo día), sin variantes de diseño. Sin commits en
esta sesión.

## Campos agregados

Todos en `EventoScoreOut` (`api/app/scoring/schemas.py:64-88`), opcionales/`None` por default —
mismo patrón aditivo que `en_aprendizaje`/`total_events`/`umbral_aprendizaje` (CU-04).

| Campo | Tipo | Origen |
|---|---|---|
| `w_iso_efectivo` | `float \| None` | `hybrid_service.w_iso_efectivo()` |
| `regla_piso_aplicada` | `bool \| None` | `hybrid_service.regla_piso_aplicada()` |
| `personal_baseline_n` | `int \| None` | `hybrid_service.personal_baseline_n()` |
| `motivo` | `str \| None` | `hybrid_service.construir_motivo()` |

Las 4 son funciones puras nuevas en `api/app/scoring/hybrid_service.py` (justo después de
`_peso_personal`), llamadas desde dos lugares:

- `_mutate()` dentro de `process_event()` (`hybrid_service.py:~297-304`, tras la llamada existente
  a `assign_nivel_con_piso`) — alimenta `POST /eventos`.
- `get_score()` en `api/app/scoring/routes.py:122-171` — alimenta `GET /usuarios/{uid}/score`.

`scripts/_score_common.py` (incluida `assign_nivel_con_piso`) **no se tocó** — su contrato lo usa
también `run_regression_test.py`.

### `personal_baseline_n`

`state.personal_baseline.iso[ISOFOREST_FEATURE_COLS[0]].n if n > 0 else None`. `n == 0` se lee
como "uid nuevo, sin baseline personal todavía" — el default de `PersonalBaselineState` siempre
puebla el dict con `WelfordStat(n=0)`, así que `n > 0` es la única señal real de que hubo al menos
un evento no congelado por la regla de `self-poisoning`.

### `motivo`

Plantilla en código (decisión ya cerrada en el diagnóstico, sección 6 — no Gemini). Combina piso →
cobertura → aprendizaje, en ese orden, literal según lo pedido.

## Frontend

- `frontend/src/types/schemas.ts:15-30` (`EventoScoreOutSchema`): 4 campos nuevos,
  `.nullable().optional()`, mismo criterio que `explicacion`.
- `frontend/src/components/UserScoreCard.tsx`: prop `motivo` nueva; el bloque existente "Por qué:"
  ahora concatena `motivo` + la explicación de features (no se creó un bloque separado).
  `RiskBadge.tsx` no se tocó (fuera de alcance, confirmado).
- `frontend/src/pages/UserDetailPage.tsx:78-89`: pasa `motivo={data.motivo}` a `UserScoreCard`.

## Hallazgo no cubierto por el diagnóstico original: `GET /usuarios/{uid}/score`

El diagnóstico y el encargo original solo hablaban de `hybrid_service.py`/`POST /eventos`. Pero el
dashboard (`UserScoreCard` vía `useUserScore` → `frontend/src/api/scoring.ts`) **nunca llama a
`POST /eventos`** — solo pollea `GET /usuarios/{uid}/score` cada `POLL_INTERVAL_MS` (2000ms), que
reconstruye `EventoScoreOut` a mano desde `state.last_*` (mismo patrón ya usado ahí para
`en_aprendizaje`/`explicacion`). Sin replicar la derivación en `get_score()`, el bloque "Por qué:
{motivo}" pedido para la UI nunca habría mostrado nada real en el dashboard.

Se extendió `get_score()` (`routes.py:122-171`) para derivar los mismos 4 campos, reusando las
funciones puras de `hybrid_service.py` (sin duplicar lógica). `None` cuando
`state.last_risk_score_hibrido`/`state.last_nivel_sugerido` son `None` (cobertura `sin_score`).
Validado con curl: `GET /score` devuelve exactamente los mismos 4 valores que el `POST /eventos`
que originó ese estado, en los 3 casos probados.

## Segundo hallazgo (bug preexistente, no relacionado a este cambio): `run_regression_test.py`

`scripts/run_regression_test.py:79` importaba `UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS` desde
`hybrid_service.py` — constante eliminada del módulo en la sesión RF-24/25 (reemplazada por
`config_store.get_umbral_aprendizaje()`, ver CLAUDE.md). El script nunca se actualizó: rompía con
`ImportError` **antes** de cualquier cambio de esta sesión (confirmado con `git stash` sobre el
estado sin modificar). Se corrigió mínimamente: el import y el único uso
(`run_regression_test.py:172`) ahora usan `get_umbral_aprendizaje()`, el equivalente runtime que
`hybrid_service.N_MIN` ya usa.

Con ese fix, el script avanza pero encuentra un segundo bloqueo, tampoco relacionado a este cambio:
`reports/score_hibrido/ejemplos_decaimiento.csv` no existe en este checkout — está en
`.gitignore` y solo lo genera correr `Fase6_score_hibrido.ipynb` completo (varios minutos, toca
`scripts/models/`). **No se corrió esa notebook en esta sesión** (decisión explícita del autor:
saltear la corrida completa del regression test y documentar el gap en vez de generar el artefacto
localmente). Consecuencia: **el regression test formal (punto 4 del encargo original) no se pudo
ejecutar de punta a punta en esta sesión** — pendiente de que alguien corra `Fase6_...ipynb` una
vez localmente y vuelva a correr `scripts/run_regression_test.py` antes de mergear.

## Validación

1. **`tsc --noEmit`** (`frontend`, `npx tsc --noEmit`): limpio, cero errores.
2. **`py_compile`**: `hybrid_service.py`, `routes.py`, `schemas.py`, y el
   `run_regression_test.py` corregido — los 4 compilan limpio.
3. **`run_regression_test.py`**: **no se completó** — ver hallazgo de arriba (artefacto de datos
   faltante, preexistente, fuera de esta sesión). El bug de import que sí bloqueaba desde el
   arranque quedó corregido.
4. **Prueba manual con la API local** (`SCORING_FAKE_REDIS=1`, sin auth, `uvicorn` en `:8123`),
   3 casos vía `POST /eventos` + `GET /usuarios/{uid}/score`:

   | Caso | cobertura | en_aprendizaje | w_iso_efectivo | regla_piso_aplicada | motivo |
   |---|---|---|---|---|---|
   | 1 evento, `file_created` (recurso sensible) | parcial | `false` (excepción de recurso sensible) | 1.0 | `false` | "Score ajustado 100% a ISO por cobertura parcial." |
   | 50 eventos normales, 3 tipos alternados | completa | `false` | 0.5 | `false` | "Score combinado ISO/LSTM." |
   | `public_share_accessed` en horario atípico, país `RU` | parcial | `true` | 1.0 | `false` | "Score ajustado 100% a ISO por cobertura parcial. Usuario en período de aprendizaje (acción ablandada)." |

   Los 3 casos pedidos (completa sin piso / parcial / en_aprendizaje=true) quedaron cubiertos y
   `motivo` refleja cada combinación correctamente. `GET /usuarios/{uid}/score` devolvió, en los 3
   casos, exactamente los mismos 4 campos que el `POST /eventos` que generó ese estado (valida el
   hallazgo de arriba).

   **No cubierto**: `regla_piso_aplicada=true` en vivo. Se intentó dos veces (evento aislado
   extremo, luego una ráfaga de 30 eventos `file_deleted` con país `KP`) — en ambos casos el score
   crudo ya superaba el nivel piso por sí solo (llegó a `critico` sin ayuda del piso), así que la
   comparación `nivel_base != nivel_sugerido` da `false` correctamente (el piso no hizo falta, no
   es que la lógica esté rota). No se insistió más por acotar el alcance de esta sesión — la lógica
   de `regla_piso_aplicada()` es una lectura directa de la comparación que ya hace
   `assign_nivel_con_piso()` (sin tocar esa función), así que el riesgo de que esté mal es bajo,
   pero queda como caso sin ejercitar en vivo.

## Pendiente para una sesión futura

- Correr `Fase6_score_hibrido.ipynb` localmente para generar `ejemplos_decaimiento.csv` y volver a
  correr `scripts/run_regression_test.py` de punta a punta antes de mergear esta rama.
- Si se quiere ver `regla_piso_aplicada=true` en vivo, construir un evento cuyo `is_anomaly` sea
  `true` pero cuyo score combinado quede justo por debajo del umbral del nivel piso configurado.
