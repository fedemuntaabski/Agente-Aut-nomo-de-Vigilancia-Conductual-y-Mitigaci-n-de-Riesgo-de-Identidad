# Relevamiento de solo lectura — cálculo del score híbrido (para evaluación fuera de repo, CU-04)

Documento generado por relevamiento de código, sin ningún cambio de código/config/parámetros.
Objetivo: dar a otro chat (sin acceso al repo) suficiente precisión (archivo:línea) para evaluar
si el diseño actual del score híbrido es razonable para un entorno de producción real. No es una
propuesta de cambio — ver sección 7 para el mapa objetivo y las sugerencias sueltas (no
implementadas).

Alcance: todo lo documentado acá corresponde al estado del código al momento de este relevamiento
(2026-08-09). Vigencia sujeta a cambios posteriores del repo.

---

## 1. Features

Dos sets de features **distintos y no compartidos** entre los dos modelos.

### 1.1 IsoForest — agregado diario (8 features)

`ISOFOREST_FEATURE_COLS`, orden exacto que espera `scaler_isoforest`/el modelo
(`api/app/scoring/features.py:25-28`):

| Feature | Qué mide | Derivada de | Comparación |
|---|---|---|---|
| `n_events` | cantidad de eventos del uid en el día calendario (UTC) | conteo de todos los eventos del día | población de train |
| `n_distinct_types` | cantidad de tipos de evento distintos vistos ese día | `event["type"]` únicos | población de train |
| `n_distinct_countries` | cantidad de países distintos desde los que operó ese día | `location.countryCode` único (`location_country()`, `features.py:31-34`) | población de train |
| `n_file_events` | cantidad de eventos de archivo (`file_accessed`/`file_written`/`file_created`) | `FILE_EVENT_TYPES`, `features.py:15` | población de train |
| `n_login_events` | cantidad de eventos de login (`login_attempt`/`login_successful`/`login_failed`) | `LOGIN_EVENT_TYPES`, `features.py:16` | población de train |
| `avg_hour` | hora promedio del día (0-23) en que ocurrieron los eventos | promedio de `event_time.hour` | población de train |
| `off_hours_ratio` | proporción de eventos fuera de horario 07:00-20:00 | `hour < 7 or hour > 20`, `features.py:129` | población de train |
| `type_entropy` | entropía de Shannon (base 2) de la distribución de tipos de evento del día | conteos por tipo, `type_entropy()`, `features.py:133-142` | población de train |

Cálculo incremental por evento (no batch) en `DailyAggregateAccumulator.add_event`
(`features.py:116-131`) y `as_feature_dict()` (`features.py:144-156`). El acumulado vive en Redis
como `IsoDayState` (`api/app/scoring/redis_state.py:134-143`) y se resetea al cambiar el día
calendario (`update_daily_aggregate`, `api/app/scoring/isoforest_service.py:48-59`).

**Comparación**: contra la **distribución de entrenamiento** — `scaler_isoforest` (StandardScaler
fiteado en train) transforma el vector crudo antes de entrar al modelo
(`isoforest_service.py:76-89`). No existe baseline por-usuario: un uid nuevo se mide contra la
población general desde el primer evento, sin margen de aprendizaje individual.

### 1.2 LSTM — secuencia por evento (8 features)

`LSTM_SEQUENCE_FEATURES`, orden exacto que espera `scaler_lstm`/el modelo
(`features.py:19-22`):

| Feature | Qué mide | Derivada de | Comparación |
|---|---|---|---|
| `type_encoded` | tipo de evento codificado a entero (según `type_encoding` de train) | `event["type"]`, mapeado vía `artifacts.type_encoding` | población de train |
| `hour_sin`, `hour_cos` | hora del evento codificada cíclicamente | `event_time.hour` → `sin`/`cos(2π·hora/24)` | población de train |
| `dow_sin`, `dow_cos` | día de la semana codificado cíclicamente | `event_time.weekday()` → `sin`/`cos(2π·dow/7)` | población de train |
| `time_delta_sec` | segundos desde el evento anterior del mismo uid | `event_time - last_time` (0.0 si es el primer evento) | población de train |
| `country_changed` | si el país cambió respecto al evento anterior | comparación con `last_country` (0 si no hay evento previo) | población de train |
| `type_changed` | si el tipo de evento cambió respecto al anterior | comparación con `last_type` (nota: en el primer evento de cada uid da `1`, sin guard — replica intencional de un comportamiento de pandas en el pipeline offline, ver comentario `features.py:84-89`) | población de train |

Cálculo puro por evento en `compute_lstm_event_features()` (`features.py:59-98`), usando el
estado de continuidad (`last_time`/`last_country`/`last_type`) persistido en
`ContinuityState` (`redis_state.py:118-123`).

**Comparación**: también contra población de train — el `scaler_lstm` y el
`lstm_user_mean_error_train_reference` (percentiles del error de reconstrucción medio,
calculados sobre usuarios de entrenamiento) son fijos, no hay baseline propio del usuario más
allá de la ventana de 50 eventos que se está evaluando.

---

## 2. Modelos: cómo entra cada feature, y cómo se combinan

### 2.1 IsolationForest

`score_isoforest()` (`api/app/scoring/isoforest_service.py:76-89`):

1. Vector de las 8 features de §1.1 → `scaler_isoforest.transform()`.
2. `isolation_forest.decision_function()` → valor crudo.
3. `isolation_forest.predict() == -1` → `is_anomaly` (booleano, decisión propia del algoritmo,
   independiente del score combinado).
4. `risk_score_iso` = percentil rank de `decision_function_raw` contra `iso_train_reference`
   (`_score_common.to_risk_percentile`, `scripts/_score_common.py:31-38`) — percentil empírico
   (rank-based, no min-max), invertido porque en IsoForest valores más bajos de
   `decision_function` = más anómalo (`higher_is_riskier=False`).

Se recalcula en **cada evento** sobre el acumulado parcial del día — no espera a que cierre el
día (`isoforest_service.py:1-8`, comentario "Decisión B").

### 2.2 LSTM Autoencoder

`lstm_service.py`:

1. Buffer **no solapado** de 50 eventos (`SEQUENCE_LENGTH = 50`, `lstm_service.py:19`) — se
   acumulan vectores de las 8 features de §1.2 (`update_lstm_buffer`, líneas 29-48). Un evento
   cuyo tipo no se vio en train (`type_encoded is None`) no entra al buffer.
2. Al llegar a 50 eventos, corre `_score_chunk()` (líneas 51-60): escala con `scaler_lstm`,
   corre el autoencoder, calcula `reconstruction_error` del chunk, y reinicia el buffer
   (`chunks_completed += 1`, `error_sum += error`).
3. `compute_lstm_user_risk()` (líneas 69-79): con `chunks_completed == 0` no hay
   `lstm_risk_user` (`None`). Si hay al menos 1 chunk, `lstm_risk_user` = percentil de la
   **media** de errores acumulados (`error_sum / chunks_completed`) contra
   `lstm_user_mean_error_train_reference`, `higher_is_riskier=True`.
   - Deliberadamente la **media**, no el máximo — el docstring del módulo (`lstm_service.py:1-8`)
     remite a un sesgo del máximo documentado en Fase6/`_score_common`.
4. `is_anomaly_lstm_user` = `lstm_risk_user > 95.0` (`LSTM_USER_PERCENTIL_PISO`,
   `lstm_service.py:20`).

### 2.3 Combinación (hybrid_service.py)

`hybrid_service.process_event()`, líneas 139-147:

- Si `cobertura == "completa"` (≥1 chunk LSTM cerrado, ver §4): `risk_score_hibrido_dia =
  w_iso * risk_score_iso + (1 - w_iso) * lstm_risk_user` (`combine_weighted_average`,
  `_score_common.py:41-42`), con `w_iso = 0.5` (`config_score_hibrido.json:2`).
- Si no (`cobertura == "parcial"`): `risk_score_hibrido_dia = risk_score_iso` — 100% IsoForest,
  `is_anomaly_lstm_user` se fuerza a `False` para efectos de la regla de piso (línea 147).
- No hay pesos por feature individual dentro de cada modelo — el peso (`w_iso`) actúa solo a
  nivel de modelo completo, no de feature. Dentro de cada modelo, la importancia relativa de
  cada feature queda implícita en lo que aprendió el modelo entrenado (no hay ponderación manual
  explícita por feature).

---

## 3. Regla de piso

Mecanismo exacto en `assign_nivel_con_piso()` (`scripts/_score_common.py:85-101`), invocado
desde `hybrid_service.py:157-160`:

```python
nivel_base = assign_nivel(score, thresholds)          # nivel por umbral puro
if not (is_anomaly_iso or is_anomaly_lstm_user):
    return nivel_base
if NIVEL_ORDEN.index(nivel_base) < NIVEL_ORDEN.index(nivel_piso):
    return nivel_piso
return nivel_base
```

- **Condición confirmada: `OR`, no corroboración.** Cualquiera de los dos modelos marcando
  anomalía de forma independiente alcanza para forzar el piso — no hace falta que ambos
  coincidan.
- `is_anomaly_iso` = `IsolationForest.predict() == -1` sobre el agregado del día (§2.1),
  alcanzable desde el primer evento del día (no requiere volumen mínimo).
- `is_anomaly_lstm_user` = `lstm_risk_user > percentil 95` (§2.2), solo evaluable con
  `cobertura == completa` (≥50 eventos acumulados en el buffer, ver §4); con `cobertura == parcial`
  siempre es `False` por construcción.
- No degrada niveles ya por encima del piso: si `nivel_base` ya es `critico` y el piso es
  `alto`, se queda en `critico` (líneas 99-100).
- **Parámetro**: `nivel_minimo` vive en `models/score_hibrido/config_score_hibrido.json:23-26`
  (`"regla_piso": {"nivel_minimo": "alto", "condicion": "is_anomaly_iso (...) OR
  is_anomaly_lstm_user (...)"}`) — constante **fija**, cargada una sola vez en
  `Artifacts.config` (`api/app/scoring/artifacts.py:56`, `91-92`). A diferencia de `umbrales` y
  `acciones`, no hay endpoint que la haga runtime-editable vía Redis.

---

## 4. Warm-up / cold-start

**Confirmado explícitamente: no existe ningún mínimo de eventos antes de que la regla de piso
pueda aplicar.**

- `coverage.py:26-33` (`determine_coverage`): clasifica `parcial` desde el evento #1 de un uid
  nuevo (mientras `lstm_chunks_completed == 0`). No hay un tercer estado "insuficiente" que
  bloquee el scoring completamente salvo `uidType == ipaddress` o volumen de cuenta de servicio
  (>500.000 eventos).
- Aun en `cobertura == parcial`, `is_anomaly_iso` ya se calcula sobre el agregado parcial del
  día (§2.1) y por sí solo puede activar la regla de piso — no hay guard de "esperar N eventos"
  en `hybrid_service.py` ni en `isoforest_service.py`.
- **Caso real reproducido y documentado en `docs/general/sesiones_19.md:40-72`**: un uid nunca
  antes visto (sin ningún estado previo en Redis/Postgres, confirmado con `GET
  /usuarios/{uid}/score` → 404 antes de arrancar) recibió, en el **primer evento posteado**
  (`login_successful`), `risk_score_hibrido = 93.6`, `nivel_sugerido = "critico"`,
  `accion_id = "terminar_y_denegar"`, con `avg_hour`/`off_hours_ratio` como features
  disparadoras (evento en horario fuera de lo típico del set de entrenamiento).
- Ese hallazgo fue investigado como posible bug (sospecha de residuo en Redis/Postgres) y se
  concluyó explícitamente que es **comportamiento de diseño esperado**, no un defecto:
  "modelo no supervisado sin baseline propia para un uid nunca visto corriendo en un horario
  atípico" (`sesiones_19.md:70-72`).
- Queda anotado como pendiente **a criterio del autor**, no resuelto: "si se quiere suavizar el
  cold-start (...) es un cambio a un parámetro de negocio (`regla_piso`) que requiere evidencia
  documentada antes de tocarse" (`sesiones_19.md:104-110`). No se aplicó ningún cambio.

---

## 5. Decaimiento temporal

`apply_temporal_decay()` (`scripts/_score_common.py:55-75`):

```
w_t = 1 - 0.5 ** (delta_dias / vida_media_dias)
score_t = w_t * score_evento_actual + (1 - w_t) * score_(t-1)
```

- `vida_media_dias = 3.0` (`config_score_hibrido.json:4`) — constante fija, no runtime-editable.
  Si `delta_dias == vida_media_dias`, `w_t = 0.5` (un paso clásico); tras un hueco largo de
  inactividad, `w_t → 1` y el historial deja de pesar casi por completo.
- **Sobre qué actúa**: sobre el "ancla" por día calendario **cerrado**
  (`HybridAnchorState.score`, `redis_state.py:146-151`), no sobre el score de cada evento
  individual. El cierre de día es reactivo: se detecta al llegar el primer evento con fecha
  distinta a la que traía `iso_day.date` (`hybrid_service.py:109-121`,
  `_fold_in_closed_day()` líneas 47-55).
- Dentro del día en curso, cada evento calcula un score **provisional**: pliega el acumulado
  parcial de hoy sobre el ancla del último día cerrado (misma fórmula de decay, pero sin
  persistir el resultado como nueva ancla) — así el endpoint responde evento a evento sin romper
  la recursión del decaimiento (`hybrid_service.py:1-12`, líneas 151-154).

---

## 6. Umbrales

Rangos vigentes (`config_score_hibrido.json:5-21`, default; runtime-editable vía
`PUT /config/umbrales` → `config_store.set_umbrales`/`get_umbrales`, `api/app/scoring/config_store.py:46-53`,
persistido en Redis, con fallback al default del JSON si no hay override):

| Nivel | Rango |
|---|---|
| `bajo` | [0.0, 40.0) |
| `medio` | [40.0, 70.0) |
| `alto` | [70.0, 90.0) |
| `critico` | [90.0, 100.0001) |

Asignación pura por umbral: `assign_nivel()` (`_score_common.py:78-82`), sin corroboración.

**Corroboración de múltiples señales antes de escalar**: no existe a nivel de umbral puro — una
sola desviación fuerte en las 8 features de IsoForest (o del LSTM) puede empujar el percentil
combinado directamente a zona `alto`/`critico` sin que se requiera coincidencia entre modelos.
La única lógica que involucra "dos señales" en todo el pipeline es la regla de piso (§3), y ahí
la condición es `OR`, no corroboración — alcanza una sola señal fuerte para forzar el nivel
mínimo, sin necesidad de que ambos modelos coincidan.

---

## 7. Observaciones para evaluación

Mapa objetivo — sin recomendación de cambio. La decisión se toma fuera de esta sesión.

### 7.1 Partes que maximizan sensibilidad (poco matiz)

- Regla de piso sin warm-up: aplica desde el evento #1 de un uid nunca visto (§3, §4).
- Regla de piso con condición `OR`, no corroboración: una sola señal (IsoForest o LSTM) alcanza
  para forzar el nivel mínimo `alto` — no requiere que ambos modelos coincidan (§3, §6).
- `nivel_minimo` de la regla de piso es una constante fija, sin exposición runtime — a
  diferencia de `umbrales`/`acciones`, no hay forma operativa de ajustarla sin tocar código
  (§3).
- `is_anomaly_iso` es alcanzable con un agregado diario de un solo evento — no hay piso de
  volumen mínimo antes de que IsoForest pueda declarar anomalía (§2.1, §4).
- Todas las features (IsoForest y LSTM) se comparan contra la **población de entrenamiento**,
  nunca contra el histórico propio del usuario — no existe ningún concepto de baseline personal
  ni de aprendizaje incremental por uid; un usuario legítimo con hábitos simplemente distintos a
  los de la población de train queda expuesto a la misma sensibilidad que un usuario nunca visto
  (§1.1, §1.2, §4).
- Caso reproducido en producción-de-prueba: usuario nuevo con horario atípico → score
  crítico + acción de enforcement (`terminar_y_denegar`) en el primer evento (`sesiones_19.md`).

### 7.2 Partes que ya tienen matiz o corroboración parcial

- Decaimiento exponencial con vida media de 3 días: comportamiento antiguo pierde peso
  progresivamente, no hay memoria indefinida de un pico aislado (§5).
- `w_iso = 0.5` amortigua el score combinado cuando hay cobertura completa — un solo modelo
  extremo no domina el 100% del score combinado (aunque sí puede disparar la regla de piso
  igual, ver 7.1) (§2.3).
- `cobertura = parcial` limita el score del día a solo-IsoForest hasta completar el primer chunk
  LSTM (50 eventos) — el LSTM no puede contribuir señal (ni anomalía) antes de eso (§2.2, §4).
- Umbrales sí son ajustables en runtime sin tocar código (`PUT /config/umbrales`), a diferencia
  de la regla de piso y `vida_media_dias`/`w_iso` (§6, y "Configuración: fija vs. runtime" en
  `CLAUDE.md`).
- No degradación: la regla de piso nunca baja un nivel ya calculado por encima del piso mismo
  (§3) — el piso solo empuja hacia arriba, no reemplaza el cálculo por umbral cuando este ya es
  más alto.

### 7.3 Sugerencias sueltas (NO implementadas, solo para evaluar afuera)

- Baseline per-usuario (ej. comparar contra el histórico propio además de/en vez de la
  población de train) — no existe hoy en ningún punto del pipeline.
- Warm-up configurable antes de que la regla de piso pueda aplicar (mínimo de eventos o de días
  de antigüedad del uid).
- Corroboración `AND` en vez de `OR` para la regla de piso, o un nivel piso distinto según sea
  una señal o dos coincidentes.
- Exponer `nivel_minimo` de la regla de piso como runtime-editable, igual que `umbrales` y
  `acciones`.

Estas cuatro ideas son solo anotación para discusión externa — ninguna fue evaluada en
profundidad ni tiene evidencia empírica que la respalde; cualquier cambio real requeriría lo que
`CLAUDE.md` ya exige para parámetros de negocio: evidencia documentada, no intuición.

---

## Fuentes (archivos leídos para este relevamiento)

- `api/app/scoring/features.py`
- `api/app/scoring/hybrid_service.py`
- `api/app/scoring/isoforest_service.py`
- `api/app/scoring/lstm_service.py`
- `api/app/scoring/coverage.py`
- `api/app/scoring/artifacts.py`
- `api/app/scoring/redis_state.py`
- `api/app/scoring/explainability.py`
- `api/app/scoring/config_store.py`
- `scripts/_score_common.py`
- `models/score_hibrido/config_score_hibrido.json`
- `docs/general/sesiones_19.md`
