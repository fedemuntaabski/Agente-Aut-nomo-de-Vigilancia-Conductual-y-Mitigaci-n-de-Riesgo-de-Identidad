# Diagnóstico XAI — campos adicionales de explicabilidad (solo lectura)

Fecha relevamiento: 2026-08-27. Metodología: lectura de código, sin modificaciones ni ejecución con efectos. Complementa (no duplica) a `xai_reversibilidad_pfi.md` (2026-08-13) — ese documento cubre `explicar_features`, ausencia total de XAI en LSTM, la cadena Gemini de `notificar_admin` y el bug de exit code de RNF-06; este cubre variables distintas: peso ISO/LSTM efectivo, flag de `regla_piso`, `n` real del Welford personal, y la decisión plantilla-vs-Gemini para una frase de motivo nueva.

## 1. `w_iso` efectivo — no existe como variable

Nunca se guarda en una variable propia, se lee y se descarta en el mismo momento de usarse.

- Cobertura completa (`api/app/scoring/hybrid_service.py:272-277`):
  ```python
  risk_score_hibrido_dia = score_common.combine_weighted_average(
      risk_score_iso_ajustado, lstm_risk_ajustado, artifacts.config["w_iso"]
  )
  ```
  `artifacts.config["w_iso"]` es un lookup de dict inline, pasado como 3er argumento posicional a `combine_weighted_average` (`scripts/_score_common.py:41-42`: `return w_iso * risk_iso + (1 - w_iso) * risk_lstm`).
- Cobertura parcial (`hybrid_service.py:278-280`):
  ```python
  else:
      risk_score_hibrido_dia = risk_score_iso_ajustado
      is_anomaly_lstm_user = False
  ```
  El 100% ISO es implícito en la estructura del `else` — no hay ningún `w_iso_efectivo = 1.0` explícito en el código.

**Costo de exponerlo**: mínimo. Alcanza con asignar a una variable (`w_iso_efectivo = artifacts.config["w_iso"]` en el branch completo, `w_iso_efectivo = 1.0` en el parcial) el valor que ya se usa, antes de que se pierda. Cero cómputo nuevo.

## 2. `regla_piso_aplicada` — no existe como flag, ni transitoriamente

`assign_nivel_con_piso` (`scripts/_score_common.py:85-106`) calcula `nivel_base` internamente y lo compara contra `nivel_piso`:

```python
def assign_nivel_con_piso(score, is_anomaly_iso, is_anomaly_lstm_user, thresholds=DEFAULT_THRESHOLDS, nivel_piso="alto"):
    nivel_base = assign_nivel(score, thresholds)
    if not (is_anomaly_iso or is_anomaly_lstm_user):
        return nivel_base
    ...
    if nivel_orden.index(nivel_base) < nivel_orden.index(nivel_piso):
        return nivel_piso
    return nivel_base
```

La función *sabe* internamente si el piso corrigió el nivel (esa comparación de índices), pero el contrato es `-> str` — solo devuelve el nivel final, nunca el booleano. El caller (`hybrid_service.py:290-293`) recibe solo `nivel_sugerido`.

**Importante**: esta función es compartida con el pipeline offline (`scripts/run_regression_test.py` la usa también para el score offline). Cambiar su firma de retorno requiere correr ese test de regresión antes de dar el cambio por bueno — no es gratis tocarla.

**Alternativa más barata**: en vez de tocar `assign_nivel_con_piso`, recomputar `nivel_base = score_common.assign_nivel(risk_score_hibrido, umbrales)` una segunda vez en `hybrid_service.py` inmediatamente después de la llamada existente, y comparar `nivel_base != nivel_sugerido` para derivar `regla_piso_aplicada`. Duplica un cálculo trivial (`assign_nivel` es una búsqueda lineal sobre pocos umbrales), cero riesgo de romper el contrato offline.

## 3. `n` real del Welford personal — ya resuelto por un diagnóstico previo

CLAUDE.md ya documenta (diagnóstico RMS, rama `analysis/rms-personal-risk`) que **el `n` de Welford es siempre idéntico entre las 8 features de un mismo lado (iso/lstm) para un mismo uid**, porque `update_personal_baseline` actualiza las 8 atómicamente bajo un único gate de congelamiento (`is_anomaly_iso or is_anomaly_lstm_user`).

Consecuencia práctica: no hace falta agregar, promediar ni sumar nada. Alcanza con leer el `n` de una sola feature cualquiera:

```python
state.personal_baseline.iso[ISOFOREST_FEATURE_COLS[0]].n
```

`state` ya está en scope en `_mutate` (`hybrid_service.py`). Cómputo nuevo: cero.

## 4. Explicación ya existente — contexto y gap confirmado

`explicar_features` (`api/app/scoring/explainability.py:35-52`) da hoy el top-3 de features por z-score poblacional, **solo del lado ISO** (usa `artifacts.scaler_isoforest`, nunca toca `decision_function` ni el LSTM). Se calcula para **todo evento** sin gate por nivel de riesgo — solo el envío del mail de `notificar_admin` está gateado por `notif_niveles`. Ya viaja en `EventoScoreOut.explicacion`.

**Gap confirmado**: LSTM no tiene ningún mecanismo de explicabilidad, ni siquiera interno. `reconstruction_error` (`scripts/_audit_common.py:60-64`, `np.mean(np.square(Y - Y_pred), axis=(1, 2))`) promedia sobre tiempo y features simultáneamente — nunca se calcula error por feature. `LstmChunkResult`/`LstmUserRisk` (`api/app/scoring/lstm_service.py:23-27`, `:63-67`) son dataclasses solo-escalar.

Relevancia para este diagnóstico: si `regla_piso` dispara por el lado LSTM (`is_anomaly_lstm_user=True`), hoy no hay forma de explicar *por qué* más allá del booleano crudo — limitación a documentar, no a resolver en esta entrega.

## 5. Dónde encaja en el schema

`EventoScoreOut` actual (`api/app/scoring/schemas.py:64-78`):

```python
class EventoScoreOut(BaseModel):
    uid: str
    risk_score_hibrido: float | None
    nivel_sugerido: str | None
    cobertura: str
    accion_sugerida: str
    accion_id: str | None = None
    explicacion: list[FeatureContribucion] | None = None
    en_aprendizaje: bool
    total_events: int
    umbral_aprendizaje: int
```

Mismo patrón aditivo usado para `en_aprendizaje`/`total_events`/`umbral_aprendizaje` (CU-04, RF-24/25) aplica directo: agregar campos nuevos, opcionales, sin tocar ni renombrar nada existente:

- `w_iso_efectivo: float` — peso real usado (1.0 en cobertura parcial).
- `regla_piso_aplicada: bool`.
- `personal_baseline_n: int | None` — `None` si el uid todavía no tiene baseline personal.

Mirror obligatorio en `frontend/src/types/schemas.ts:15-26` (`EventoScoreOutSchema`, zod) — mismo criterio ya aplicado en CU-04.

## 6. Frase de motivo en lenguaje natural — plantilla vs. Gemini

Ya existe integración Gemini real y funcionando en el repo (`api/app/scoring/notifications.py`), pero acotada al cuerpo del mail de `notificar_admin`:

- REST directo (`requests.post`, no SDK) contra `GEMINI_API_URL`, con `GEMINI_MODELOS = ["gemini-3.1-flash-lite", "gemini-2.5-flash"]` y `GEMINI_TIMEOUT_SEC = 6.0` (`notifications.py:47-54`).
- Prompt (`_armar_prompt_gemini`, `notifications.py:160-192`) instruye explícitamente a Gemini a solo *interpretar* la decisión ya tomada por el motor de scoring, nunca a proponer un score/nivel distinto.
- Fallback mecánico/templado si Gemini falla, no hay key, o la respuesta es inválida — nunca rompe el flujo (`notifications.py:195-270`).

**Diferencia clave de contexto de uso**: `notificar_admin` es raro y desacoplado del hot path — dispara solo si el nivel está en `notif_niveles=True` (default: solo `medio`), y ocurre después de que la respuesta de `POST /eventos` ya se armó. Un campo de motivo en `EventoScoreOut`, en cambio, se calcularía en el 100% de los eventos, dentro de la respuesta síncrona.

**Comparación:**

| | Plantilla en código | Gemini |
|---|---|---|
| Latencia | Cero (string formatting) | +hasta 6s por evento (timeout), en el hot path de `POST /eventos` |
| Costo | Cero | Por evento, no por notificación rara |
| Dependencia externa | Ninguna | Red + `GEMINI_API_KEY` en el camino síncrono core |
| Determinismo/testeable | Sí, con `run_regression_test.py` | No — requiere fallback igual, y el fallback ya cubre el caso |
| Espacio de casos | Finito y ya mapeado (cobertura × piso × en_aprendizaje) | N/A — no aporta valor extra sobre un espacio finito |
| Alineado con filosofía del proyecto | Sí (\"no sobre-invertir en robustez que el alcance no pide\", XAI simple y explicable) | No — cambiaría la naturaleza de `_mutate`/`process_event`, hoy sin I/O externo síncrono |

**Recomendación: plantilla en código.** El espacio de combinaciones relevantes es chico y ya está mapeado (`w_iso_efectivo==1.0` vs. combinado, `regla_piso_aplicada` sí/no, `en_aprendizaje` sí/no) — ejemplo de plantilla:

```python
motivo = (
    ("Piso aplicado. " if regla_piso_aplicada else "")
    + ("Score ajustado 100% a ISO por cobertura parcial." if w_iso_efectivo == 1.0 else "Score combinado ISO/LSTM.")
)
```

Gemini queda bien donde ya está (enriquecimiento raro, asíncrono respecto al cálculo del score) — meterlo en el campo de cada evento rompería esa separación sin necesidad real: no hace falta prosa elaborada para un dato que ya es autoexplicativo en forma de plantilla.

## 7. Puntos de enganche frontend

- `frontend/src/types/schemas.ts:15-26` — agregar los 3 campos nuevos al mirror zod de `EventoScoreOutSchema`.
- `frontend/src/pages/UserDetailPage.tsx:78-88` — pasar los campos nuevos como props a `UserScoreCard`, mismo lugar donde ya se pasan `enAprendizaje`/`totalEvents`/`umbralAprendizaje`.
- `frontend/src/components/UserScoreCard.tsx:9-19` (props) y `:61-65` (render) — lugar natural: ya es donde vive el bloque "Por qué:" que consume `explicacion`. Extender ese bloque, no crear uno nuevo separado.
- `RiskBadge.tsx` — componente dumb, solo recibe `{ nivel: Nivel }` como prop, sin acceso a la respuesta completa. No es buen lugar para esto sin un refactor de props que nadie pidió — no meter ahí sin decisión explícita del autor.

## Ver también

- `xai_reversibilidad_pfi.md` (2026-08-13) — mecanismo real de `explicar_features`, confirmación de ausencia total de XAI en LSTM, cadena de datos completa hacia el prompt de Gemini, y estado del bug RNF-06 (no relacionado a este diagnóstico).
