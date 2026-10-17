# Decaimiento temporal del score de riesgo

Fecha: 2026-10-17. Rama `analysis/metricas-clasificacion`. Documento de lectura y verificación; no se modificó código de producción.

## 0. Veredicto: ¿está aplicado de verdad?

**Sí.** La afirmación del documento ("la API de scoring (PDP) … aplica el decaimiento temporal") es correcta:

- El decaimiento se calcula **solo en la API**, en `api/app/scoring/hybrid_service.py`, en cada `POST /eventos`.
- El agente (PEP) no lo calcula. El dashboard tampoco: un grep de `decay`, `decaimiento` y `vida_media` en `frontend/src` no encuentra nada.
- El `risk_score_hibrido` que devuelve la API, que define el **nivel** y por lo tanto la **acción de mitigación**, es el valor **ya decaído**.

**Cómo se verificó:**
1. **Lectura del código**: el camino completo se describe en la sección 3.
2. **Tests existentes**: los 3 pasan.
   - `api/tests/test_scoring_reglas.py::test_decay_sin_regresion_delta_cero_y_una_vida_media`
   - `api/tests/test_scoring_reglas.py::test_decay_delta_negativo_se_trata_como_cero`
   - `api/tests/test_hybrid_service_backdated.py::test_evento_backdated_no_corrompe_iso_day_ni_hybrid_anchor_y_sigue_scoreando`
3. **Simulación de punta a punta, nueva**: `scripts/analysis/verificar_decaimiento.py`. Manda 50 eventos reales por `POST /eventos` (API en proceso, Redis en memoria, sin Postgres) repartidos en 5 días: 0, 1, 4, 5 y 14. En cada punto recalcula el valor esperado con la fórmula de forma independiente y hace `assert`. **Resultado: el score de la API coincide con la fórmula en todos los puntos** (ver la tabla de la sección 5).

Hay matices importantes sobre *cuándo* decae y *qué* decae. Están en la sección 6 y conviene tenerlos en cuenta para el texto de la tesis.

---

## 1. Idea en una línea

El score que se muestra no es el riesgo de "hoy" a secas: es un **promedio móvil exponencial por días**. Lo reciente pesa más que lo viejo, y el peso del pasado se reduce a la mitad cada `vida_media_dias` = **3 días**.

## 2. La fórmula

`scripts/_score_common.py:86-107` (`apply_temporal_decay`), la misma función que usa el pipeline offline:

```
w      = 1 - 0.5 ** (Δdías / vida_media)          # peso del día nuevo
score  = w · score_día_nuevo + (1 - w) · score_anterior_decaído
```

- `Δdías` = días calendario enteros entre el día anterior con actividad y el día nuevo. Si da negativo, se toma 0.
- `vida_media = 3.0` sale de `models/score_hibrido/config_score_hibrido.json:4`. Es una constante de negocio: **no se edita en runtime**, ni por API ni desde el dashboard (`config_store.py:3-5`).

Peso que recibe el día nuevo según el hueco desde el último día con actividad:

| Δdías | 0 | 1 | 2 | 3 | 4 | 5 | 7 | 10 | 14 | 30 |
|---|---|---|---|---|---|---|---|---|---|---|
| peso del día nuevo `w` | 0 | 0,21 | 0,37 | **0,50** | 0,60 | 0,69 | 0,80 | 0,90 | 0,96 | ≈1 |
| peso del pasado `1-w` | 1 | 0,79 | 0,63 | **0,50** | 0,40 | 0,31 | 0,20 | 0,10 | 0,04 | ≈0 |

Cómo se lee:
- Con actividad **diaria** (Δ = 1), el día de hoy aporta solo un 21 % y el historial un 79 %. El score se mueve despacio.
- Tras **3 días** sin actividad, hoy y el pasado pesan lo mismo.
- Tras **2 semanas**, el pasado prácticamente se olvida: un usuario que vuelve tras un incidente viejo no queda "marcado".

Esta forma generaliza el α fijo clásico para tolerar huecos irregulares entre días con actividad. Con días consecutivos equivale a un α de 0,21.

## 3. Dónde y cómo se aplica en la API

### 3.1 Estado que se guarda (Redis, `scoring:{uid}`)

En `api/app/scoring/redis_state.py`, dentro de `UserScoringState`:

| Campo | Qué es |
|---|---|
| `hybrid_anchor.date` / `hybrid_anchor.score` | **Ancla**: el último día **cerrado** y su score ya decaído. Es la "memoria" del decaimiento. |
| `last_day_score` | Score híbrido **crudo** (sin decaimiento) del día en curso, recalculado en cada evento. |
| `last_risk_score_hibrido` | Último score **decaído** que se devolvió. Es lo que lee el dashboard. |

### 3.2 Por qué hay un "ancla" y un "día en curso"

La fórmula se validó con **una observación por día** (Fase 6). La API, en cambio, recibe muchos eventos por día. Para no aplicar el decaimiento 200 veces en un mismo día, se separan dos momentos (docstring de `hybrid_service.py:1-11`):

**A) En cada evento: score provisional** (`hybrid_service.py:387-392`)

```python
state.last_day_score = float(risk_score_hibrido_dia)          # crudo de hoy (IsoForest + LSTM + baseline personal)
provisional_anchor = _fold_in_closed_day(
    state.hybrid_anchor, event_date, state.last_day_score, artifacts.config["vida_media_dias"]
)
risk_score_hibrido = provisional_anchor.score                 # ← valor DECAÍDO que se usa
```

- Se combina el crudo de hoy con el ancla, pero **el ancla no se modifica**: el resultado es provisional.
- Cada evento nuevo del mismo día **reemplaza** el crudo de hoy (no lo suma) y repite el cálculo contra la misma ancla.

**B) Al primer evento de un día nuevo: cierre del día anterior** (`hybrid_service.py:292-306`)

```python
elif state.iso_day.date is not None and state.iso_day.date != event_date and state.last_day_score is not None:
    state.hybrid_anchor = _fold_in_closed_day(
        state.hybrid_anchor, closing_date, state.last_day_score, artifacts.config["vida_media_dias"]
    )
```

- El último crudo del día anterior se pliega definitivamente sobre el ancla, y el ancla avanza a ese día.
- Ese valor decaído se persiste en Postgres (`historial_scores`, vía `write_closed_day`, `history_store.py:61`), fuera de la transacción de Redis.
- El cierre es **reactivo**: no hay ningún scheduler; ocurre cuando llega el primer evento con fecha nueva.

**`_fold_in_closed_day`** (`hybrid_service.py:199-207`) es solo un envoltorio de la fórmula:
- Si el ancla está vacía (primer día del usuario), devuelve el score crudo **sin decaer**: todavía no hay pasado.
- Si no, llama a `apply_temporal_decay([fecha_ancla, fecha_nueva], [score_ancla, score_nuevo], 3.0)`.

### 3.3 Qué hace la API con el score decaído

Siguiendo `hybrid_service.py:394-433`:

1. **Nivel**: `assign_nivel_con_piso(risk_score_hibrido, …)` compara el score **decaído** contra los umbrales (40/70/90, editables en runtime).
2. **Regla de piso**: si IsoForest o LSTM marcan anomalía, el nivel nunca baja de `alto`, **aunque el score decaído sea menor**. El piso se aplica **después** del decaimiento, así que el decaimiento no puede "esconder" una anomalía detectada por un modelo.
3. **Acción**: `accion_id` sale del nivel (salvo la atenuación por período de aprendizaje).
4. **Respuesta y estado**: `risk_score_hibrido` (decaído) va en la respuesta al agente y se guarda en `last_risk_score_hibrido`.
5. **Lectura**: `GET /usuarios/{uid}/score` (`routes.py:231`) y `GET /usuarios` devuelven ese último valor guardado. **No lo recalculan** (ver 6.1).

### 3.4 Diagrama del flujo

```
POST /eventos (uid, time)
   │
   ├─ event_date = fecha UTC de event["time"]
   │
   ├─ ¿event_date > día que se venía acumulando?  ── sí ──► CIERRE: ancla ← decay(ancla, crudo_del_día_anterior)
   │                                                                └─► historial_scores (Postgres)
   │
   ├─ crudo_hoy = IsoForest(+LSTM)(+baseline personal) del agregado parcial de hoy
   │
   ├─ score = decay(ancla, crudo_hoy)          ← provisional, el ancla NO cambia
   │
   ├─ nivel = umbrales(score) + regla de piso
   └─ accion_id = mapeo(nivel) → agente (PEP) ejecuta
```

## 4. Coherencia offline ↔ online

La misma función y la misma `vida_media_dias` se usan en:

| Lugar | Uso |
|---|---|
| `scripts/Fase6_score_hibrido.ipynb` | Fija `vida_media_dias=3.0` (mediana real del gap de actividad de la población = 3,0 días) y genera `reports/score_hibrido/ejemplos_decaimiento.csv` |
| `scripts/run_regression_test.py:87, 146-211` | Compara el score online de la API contra `ejemplos_decaimiento.csv` |
| `scripts/benchmark/puntuar.py:16, 199-204, 262` | Variante `hibrido_decay` del benchmark: reproduce el ancla de producción |
| `api/app/scoring/metricas_service.py:14, 66-79` | El gate de promoción RF-21 evalúa el híbrido **con** decaimiento |

## 5. Ejemplo real (salida de `scripts/analysis/verificar_decaimiento.py`)

Un uid con 30 eventos el día 0 (país RU) y después 5 eventos por día en los días 1, 4, 5 y 14 (país AR). Para cada día se muestran el primer y el último evento:

| Día | Evento | Crudo de hoy | Ancla (fecha, score) | **Score API** | Esperado por fórmula | Nivel |
|---|---|---|---|---|---|---|
| +0 | 1/30 | 41,68 | (vacía) | 41,68 | 41,68 | medio |
| +0 | 30/30 | 63,46 | (vacía) | **63,46** | 63,46 | medio |
| +1 | 1/5 | 82,47 | (día 0; 63,46) | 67,38 | 67,38 | medio |
| +1 | 5/5 | 41,85 | (día 0; 63,46) | **59,00** | 59,00 | medio |
| +4 | 1/5 | 82,03 | (día 1; 59,00) | 70,52 | 70,52 | alto |
| +4 | 5/5 | 37,26 | (día 1; 59,00) | **48,13** | 48,13 | medio |
| +5 | 1/5 | 81,20 | (día 4; 48,13) | 54,95 | 54,95 | medio |
| +5 | 5/5 | 34,03 | (día 4; 48,13) | **45,22** | 45,22 | medio |
| +14 | 1/5 | 80,29 | (día 5; 45,22) | 75,91 | 75,91 | alto |
| +14 | 5/5 | 44,20 | (día 5; 45,22) | **44,33** | 44,33 | medio |

Cómo leer tres filas:
- **Día +1, primer evento:** Δ = 1, así que w = 0,21. Score = 0,21·82,47 + 0,79·63,46 = **67,38**. El día de hoy pesa poco: un pico aislado se amortigua.
- **Día +4, primer evento:** el ancla es el día +1 (el último cerrado; los días 2 y 3 no tuvieron actividad), así que Δ = 3 y w = 0,50. Score = 0,5·82,03 + 0,5·59,00 = **70,52**.
- **Día +14:** Δ = 9 respecto del día +5, así que w = 0,875. El pasado casi no pesa y el score sigue al día de hoy: 44,20 → **44,33**.

El crudo del primer evento de cada día es alto (~80) y baja a medida que llegan eventos. Eso **no** es efecto del decaimiento: es el agregado diario parcial de IsoForest, la limitación "E.1" de CLAUDE.md. El decaimiento lo amortigua: con Δ = 1, ese pico de 82 se muestra como 67.

## 6. Matices y limitaciones (para declarar en el texto)

### 6.1 El decaimiento avanza con eventos, no con el reloj

- El score solo se recalcula cuando **llega un evento** de ese usuario. `GET /usuarios/{uid}/score` y `GET /usuarios` devuelven `last_risk_score_hibrido` tal como quedó, **sin aplicar el tiempo transcurrido desde entonces**.
- Consecuencia: un usuario que llegó a `critico` y deja de generar eventos **sigue mostrándose en `critico`** en el dashboard hasta su próximo evento.
- Ese próximo evento sí aplica todo el hueco: con 14 días de Δ, el pasado pesa un 4 %.
- El badge "sin reportar" (`segundos_sin_eventos` > 900 s) avisa que el dato está quieto, pero no lo decae.
- Si el texto dice "el riesgo disminuye con el tiempo", conviene precisar: **"se atenúa al recibir actividad nueva, en función del tiempo transcurrido"**.
- *Si se quisiera decaimiento al leer:* aplicar `_fold_in_closed_day` en `GET /score` con la fecha actual, solo para mostrar, sin persistir. Es un cambio chico en la API, pero cambia la semántica (habría que decidir con qué "crudo de hoy" decaer cuando no hay eventos) y no está hecho.

### 6.2 Granularidad diaria (UTC)

- `Δdías` cuenta días calendario enteros en **UTC** (`features.parse_event_time`). El agente corre en Argentina (UTC−3), así que el "día" del sistema cambia a las 21:00 hora local.
- Dentro de un mismo día **no hay decaimiento entre eventos**: el ancla está fija y el crudo de hoy se reemplaza en cada evento.

### 6.3 Usa la fecha del evento, no la de llegada

`event_date` sale de `event["time"]`, el timestamp que manda el agente (que puede venir simulado con `hora_simulada`). Un reloj del agente desfasado altera el `Δdías`. Esto entra en el supuesto de diseño "reloj del agente ≈ reloj de la API".

### 6.4 Eventos atrasados (*backdated*)

- Si llega un evento con fecha anterior al día en curso (por ejemplo, reenvío del buffer), el guard `is_backdated` (`hybrid_service.py:284-292`) evita que cierre días o mueva el ancla. Lo cubre un test.
- El provisional de ese evento da Δ < 0, que se toma como 0: w = 0 y el score devuelto es el del ancla.
- **Hueco conocido** (CLAUDE.md, resiliencia): `last_day_score` sí se pisa con el crudo del evento atrasado. Si el día cerrara justo después, ese valor entraría al ancla. Es transitorio: el siguiente evento normal del día lo vuelve a pisar.

### 6.5 Primer día y reset

- El primer día de un usuario no tiene ancla: el score es el crudo, sin suavizar.
- `POST /usuarios/{uid}/reset` y `DELETE /usuarios/{uid}` borran el estado completo, incluida el ancla: el usuario arranca sin memoria.

### 6.6 Qué NO decae

- La **explicación** (top-3 features) corresponde al agregado del día en curso, no al score decaído. El dashboard no muestra el aporte del pasado.
- El **baseline personal** (Welford), el **drift** y el **contador del período de aprendizaje** no tienen decaimiento temporal.
- La **regla de piso** no decae: ver 3.3.

### 6.7 Efecto medido sobre la detección

En el benchmark DEV (`docs/analysis/sesion_metricas_clasificacion_20261016.md` §3, `P_sin`, corte ≥ 70), comparando el híbrido sin y con decaimiento:

| Métrica | Sin decaimiento | Con decaimiento |
|---|---|---|
| ROC-AUC | 0,84 | 0,77 |
| Recall | 0,36 | 0,25 |
| FPR | 0,08 | 0,06 |

El decaimiento **reduce falsas alertas a costa de detección**: amortigua tanto los picos benignos como un ataque de un solo día. Es coherente con su propósito (estabilidad del nivel), pero conviene declararlo.

### 6.8 Respaldo de la vida media

- El valor 3,0 parte de un dato real: la mediana del hueco de actividad de la población.
- La elección final entre candidatos fue cualitativa, sobre 2 usuarios (CLAUDE.md, "Configuración fija vs. runtime").
- Cambiarlo requiere editar el JSON y reiniciar la API (o hacer `reload-artifacts`), y volver a correr el test de regresión.

## 7. Resumen para el texto de la tesis

> La API de scoring aplica un decaimiento exponencial por días sobre el puntaje híbrido, con vida media de 3 días: `score = w·score_hoy + (1−w)·score_previo`, con `w = 1 − 0,5^(Δdías/3)`. El puntaje de cada día cerrado se consolida como ancla en Redis y se registra en el historial de PostgreSQL. Cada evento del día en curso calcula un puntaje provisional contra esa ancla, y ese puntaje determina el nivel y la acción. La regla de piso se aplica después del decaimiento. El decaimiento se recalcula al recibir actividad nueva, no en la lectura del panel.

## 8. Reproducir

```
# desde la raíz del repo; no toca Redis ni Postgres reales
.venv/Scripts/python.exe scripts/analysis/verificar_decaimiento.py
SUPABASE_DB_URL= SCORING_FAKE_REDIS=1 .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider \
  api/tests/test_scoring_reglas.py api/tests/test_hybrid_service_backdated.py -k "decay or backdated"
```

El script necesita los artefactos de modelo locales. Cuando intenta escribir en Postgres registra un `RuntimeError: SUPABASE_DB_URL no configurada`: es la escritura best-effort del historial y se ignora a propósito.
