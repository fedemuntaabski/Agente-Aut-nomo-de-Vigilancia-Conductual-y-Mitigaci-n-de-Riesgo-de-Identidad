# 04 · Motor de scoring (`POST /eventos`)

> Generado el 2026-10-21, solo lectura (rama `estudio/defensa-27-10`, base `8e70724`). Salvo aclaración, las rutas son relativas a `api/app/scoring/` y los números de línea son del código local, que **no incluye los 39 commits posteriores a `b499fa3` desplegado en la EC2** (ver `01_mapa_del_repo.md` §6); ninguno de esos commits toca el motor de scoring (verificado con `git diff --stat b499fa3 HEAD`: cambian IAM, agente, auth, scheduler, benchmark).
> Los valores de artefactos (medias del scaler, tamaño de referencias, `offset_` del Isolation Forest) se leyeron de los archivos de `data/feature/`, `scripts/models/` y `models/score_hibrido/` con Python de solo lectura; no se ejecutó la API ni se tocó Redis/Postgres.
> «NO ENCONTRADO» = lo busqué y no está. «Por lectura de código» = deducido, no medido.

---

## 0. Mapa mental en 10 líneas

1. El agente manda un evento crudo. La API lo valida, lo deduplica y lo procesa **dentro de una transacción optimista de Redis** (`update_state`).
2. Por cada evento se mantienen dos acumuladores por usuario: el **agregado diario** (alimenta Isolation Forest) y un **buffer de secuencia de 50 eventos** (alimenta el autoencoder LSTM).
3. Isolation Forest puntúa el agregado *parcial* del día **en cada evento**; se convierte a 0–100 con un percentil contra los días de entrenamiento.
4. El LSTM no aporta nada hasta cerrar el primer bloque de 50 eventos; después aporta la media acumulada de errores, también como percentil 0–100.
5. Cada lado se mezcla con la **línea base personal** del usuario (Welford) con un peso que crece hasta 0,7.
6. Los dos riesgos se promedian (`w_iso` = 0,5). Eso es el score **del día**.
7. El score del día se pliega sobre el **ancla** (último día cerrado) con decaimiento exponencial (vida media 3 días): eso da el `risk_score_hibrido` provisional.
8. Umbrales 40/70/90 dan el nivel; la **regla de piso** lo sube a `alto` como mínimo si cualquiera de los dos modelos marcó anomalía.
9. El nivel se traduce a `accion_id` (config de Redis); un usuario con menos de 20 eventos recibe `alertar` salvo que el evento sea sobre un archivo.
10. Después, fuera de la transacción: eventos recientes, evento crudo a Postgres, mail, IAM; y se cachea la respuesta para el dedup.

---

## 1. Recorrido completo de `POST /eventos`, función por función

Entrada: `post_evento` (`routes.py:207-228`). Trabajo pesado: `process_event` (`hybrid_service.py:244-501`) con el closure `_mutate` (`:263-438`).

| # | Etapa | Función · archivo:línea | Qué hace | I/O externo |
|---|---|---|---|---|
| 0 | Límite de tamaño | `limitar_tamano_body_eventos` · `main.py:138-147` | Corta con 413 si `Content-Length` > 256 KB | — |
| 1 | **Validación** (auth) | `require_agent_key` · `auth.py:166` | Resuelve la key del agente; devuelve su entrada | Redis GET (omitido con admin key) |
| 2 | **Validación** (esquema) | `EventoIn` · `schemas.py:21-69` | Tipos, ventana de tiempo, `uid` reservado → 422 | — |
| 3 | Autorización cruzada | `autorizar_agente` · `auth.py:209`, llamada `routes.py:215` | `agent_id` y `uid` deben corresponder a la key → 403 | — |
| 4 | **Dedup** | `compute_event_hash` `dedup_service.py:35`, `get_cached_response` `:40`, uso `routes.py:217-220` | SHA-256 de 7 campos; si hay respuesta cacheada vigente, la devuelve y termina | Redis GET |
| 5 | Artefactos | `get_artifacts` · `routes.py:222` (def. `artifacts.py:139`) | Modelos ya cargados en memoria | — |
| 6 | **Carga de estado** | `update_state` · `redis_state.py:490-525` | `WATCH` + `GET` del estado `scoring:{uid}`; llama a `_mutate`; `MULTI/SET/EXEC` | Redis |
| 6a | Contadores | `_mutate` · `hybrid_service.py:266-268` | `total_events += 1`, `last_event_epoch`, lee umbral de aprendizaje | Redis GET (config) |
| 6b | Fuera de alcance | `hybrid_service.py:270-273` | `uidType == "ipaddress"` o `total_events > 500 000` → respuesta `sin_score`, sin modelos | — |
| 6c | Guard de eventos viejos | `hybrid_service.py:285-292` | Evento con fecha anterior al día en curso: no cierra el día ni toca el agregado | — |
| 6d | **Cierre de día** | `_fold_in_closed_day` · `hybrid_service.py:199`, uso `:293-307` | Si llega un evento de día nuevo, pliega el último score del día anterior en el ancla y arma la fila para el historial | — (la fila se escribe después) |
| 6e | Features LSTM del evento | `compute_lstm_event_features` · `features.py:109-153`, uso `hybrid_service.py:311` | 8 variables del evento (§3.2) | — |
| 6f | **LSTM: buffer** | `update_lstm_buffer` · `lstm_service.py:29-48`, uso `hybrid_service.py:316` | Agrega al buffer; al llegar a 50 corre el autoencoder | TensorFlow en proceso |
| 6g | **Isolation Forest** | `update_daily_aggregate` `isoforest_service.py:50`, `score_isoforest` `:80`, uso `hybrid_service.py:325-329` | Suma el evento al agregado del día, escala, puntúa, percentil | scikit-learn en proceso |
| 6h | **Explicación** | `explicar_features` · `explainability.py:35`, uso `hybrid_service.py:330` | Top-3 z-scores del agregado del día | — |
| 6i | **Cobertura** | `determine_coverage` · `coverage.py:26`, uso `hybrid_service.py:332` | `sin_score` / `parcial` / `completa` | — |
| 6j | Riesgo LSTM de usuario | `compute_lstm_user_risk` · `lstm_service.py:70`, uso `hybrid_service.py:338` | Percentil de la media acumulada de errores | — |
| 6k | **Línea base personal (lectura)** | `personal_risk_percentile` + `blend_con_personal` · `personal_baseline_service.py:80,93`, uso `hybrid_service.py:352-357` | Mezcla riesgo poblacional y personal; se calcula **antes** de actualizar el baseline | — |
| 6l | Línea base personal (escritura) | `update_personal_baseline` · `personal_baseline_service.py:30`, uso `hybrid_service.py:363` | Welford; se congela si algún modelo marcó anomalía | — |
| 6m | **Drift** | `check_and_rotate_anchor` · `drift_service.py:62`, uso `hybrid_service.py:375` | Rota el ancla cada 7 días y detecta corrimiento > 2 σ (solo auditoría) | — |
| 6n | **Combinación** | `combine_weighted_average` · `_score_common.py:72`, uso `hybrid_service.py:378-386` | `w_iso·ISO + (1−w_iso)·LSTM`; sin LSTM, ISO solo | — |
| 6o | **Decaimiento** | `_fold_in_closed_day` (ancla provisional) · `hybrid_service.py:390-393` → `apply_temporal_decay` `_score_common.py:86` | Pliega el score del día sobre el ancla; **no** persiste la nueva ancla | — |
| 6p | **Nivel + regla de piso** | `assign_nivel_con_piso` · `_score_common.py:117`, uso `hybrid_service.py:395-399` | Umbrales y piso `alto` | Redis GET (umbrales) |
| 6q | **Aprendizaje** | `state.en_aprendizaje` · uso `hybrid_service.py:401`; `accion_atenuada` `:185` | `total_events < umbral` ablanda la acción | — |
| 6r | **Acción** | `_accion_para_nivel` · `hybrid_service.py:109`, uso `:403` | Nivel → `accion_id` | Redis GET (acciones) |
| 6s | Campos XAI | `w_iso_efectivo`, `regla_piso_aplicada`, `personal_baseline_n`, `construir_motivo` · `:144-168`, uso `:408-411` | Texto y flags de explicación | — |
| 6t | Estado y respuesta | `hybrid_service.py:413-437` | Guarda `last_*` en el estado y arma la respuesta | — |
| 6u | Persistencia del estado | `pipe.multi(); pipe.set(...); pipe.execute()` · `redis_state.py:516-518` | Escribe el estado; si otro evento del mismo uid escribió antes → `WatchError` → reintenta desde 6 | Redis |
| 7 | Eventos recientes | `push_recent_event` · `hybrid_service.py:442`, def. `redis_state.py:437` | `LPUSH` + `LTRIM` de `scoring:{uid}:eventos` | Redis |
| 8 | **Persistencia** (evento crudo) | `write_evento_crudo` · `hybrid_service.py:454`, def. `history_store.py:403` | `INSERT` en `eventos_crudos`, todos los eventos | Postgres |
| 8b | Persistencia (día cerrado) | `write_closed_day` · `hybrid_service.py:456` | Solo si se cerró un día | Postgres |
| 8c | Persistencia (drift) | `write_drift_alerts` · `hybrid_service.py:458` | Solo si hubo findings | Postgres |
| 9 | **Notificación** | `notificar_admin_si_corresponde` · `hybrid_service.py:459-467`, def. `notifications.py:366` | Si `notif_niveles[nivel]`, manda mail (cooldown `NOTIF_COOLDOWN_SEC` = 600 s, `notifications.py:58`) | Redis + SMTP |
| 10 | **IAM** (rol/depto) | `resolver_rol_departamento` · `hybrid_service.py:475`, def. `iam_service.py:64` | Con `IAM_PROVIDER=none` (default) devuelve `(None, None)` sin I/O | Cache Redis + HTTP si hay IAM |
| 10b | IAM (UEBA→IAM) | `sincronizar_riesgo_iam` · `hybrid_service.py:481-488`, def. `iam_service.py:93` | Solo si el nivel cambió respecto de `last_iam_nivel` | Redis + HTTP si hay IAM |
| 10c | Estado de IAM | `_mutate_iam` + `update_state` · `hybrid_service.py:490-496` | Segunda transacción optimista para `last_role/department/iam_nivel` | Redis |
| 11 | Latencia | `_registrar_latencia_scoring` · `hybrid_service.py:500` | Últimas 100 muestras en memoria (para `/health/metrics`) | — |
| 12 | **Respuesta** | `store_response` `dedup_service.py:50` + `EventoScoreOut` · `routes.py:227-228` | Cachea 6 h y responde | Redis SET |

Reglas del diseño visibles en el código:
- `_mutate` **puede ejecutarse varias veces** (una por reintento), por eso no hace I/O externo salvo Redis de lectura de config y la inferencia local (`hybrid_service.py:244-249`). Postgres, mail e IAM van **después** (`:440-496`).
- Un `ValueError`/`KeyError` dentro de `process_event` se convierte en **400** (`routes.py:225-226`); un `RuntimeError` por agotar los 20 reintentos **no se captura** y sale como 500 (`redis_state.py:525`).
- El proceso corre con un solo worker de uvicorn (`infra/user_data.sh.tftpl:230`, `docker_config/Dockerfile.api:33`, sin `--workers`).

---

## 2. Isolation Forest

### 2.1 Cómo se arma el agregado diario

Un `DailyAggregateAccumulator` (`features.py:157-196`) vive en el estado de Redis (`IsoDayState`, `redis_state.py:162-172`). Cada evento hace `add_event`; el «día» es el **día calendario UTC** del `time` del evento (`hybrid_service.py:252`). Cuando `event_date` cambia, `update_daily_aggregate` arranca un acumulador limpio (`isoforest_service.py:57-60`).

Consecuencia clave (limitación E.1 de CLAUDE.md): el modelo se **entrenó** con días completos y en producción se evalúa con el **agregado parcial** del día, recalculado en cada evento. Un día que recién empieza tiene `n_events` bajo aunque el comportamiento sea anómalo, y el score cambia a medida que avanza el día. El benchmark mide solo día cerrado.

### 2.2 Las 8 variables (feature set `v1`, el vigente)

Orden exacto del scaler: `ISOFOREST_FEATURE_COLS` (`features.py:27-30`). El `config_score_hibrido.json` no declara `feature_set`, o sea rige `v1` (`features.py:59-62`).

| # | Variable | Fórmula en el acumulador | Fuente |
|---|---|---|---|
| 1 | `n_events` | cantidad de eventos del día | `features.py:186` |
| 2 | `n_distinct_types` | `len(distinct_types)`, tipos de evento distintos | `:187, 221` |
| 3 | `n_distinct_countries` | `len(distinct_countries)`; país = `location.countryCode`, `"unknown"` si falta | `:188, 76-79, 222` |
| 4 | `n_file_events` | eventos con `type ∈ {file_accessed, file_written, file_created}` | `:17, 189-190` |
| 5 | `n_login_events` | eventos con `type ∈ {login_attempt, login_successful, login_failed}` | `:18, 191-192` |
| 6 | `avg_hour` | `sum_hours / n_events`, con `hour` = hora **UTC** del evento | `:193, 216` |
| 7 | `off_hours_ratio` | `n_off_hours / n_events`, con `n_off_hours` = eventos con `hour < 7` o `hour > 20` (UTC) | `:194-195, 217` |
| 8 | `type_entropy` | Shannon base 2: `−Σ pᵢ·log₂ pᵢ` sobre las frecuencias de tipo | `:198-213` |

Detalles que conviene saber:
- **Zona horaria**: en `v1` se usa la hora UTC del evento (`event_time.hour`, `:178, 193`). `SCORING_ZONA_HORARIA` solo se usa en `v2` (`:181`). Esto **resuelve** la duda anotada en `01_mapa_del_repo.md` §7.4: rige UTC, como dice CLAUDE.md. Para un usuario en Argentina (UTC−3) una hora local de 22:00 es 01:00 UTC y cuenta como «fuera de horario».
- `n_file_events` de `v1` solo cuenta 3 tipos. El agente emite `file_created`, `file_written`, `file_deleted` y `file_renamed` (`agent/collectors.py`): **`file_deleted` y `file_renamed` no suman** a esta variable (sí a `n_events` y a `type_entropy`).
- El agente emite `login_successful` solo al arrancar y `logout_occured` al parar (`agent/collectors.py:17-18, 67-68`): `n_login_events` vale ≈ 1 por sesión de agente (no hay eventos `login_attempt`/`login_failed`) y la media/escala de entrenamiento (30,5 / 627,8) hace que su z-score sea ≈ 0 (−0,05 en el ejemplo de §6.4).
- `n_distinct_countries` tiene escala de entrenamiento 0,0962 (§2.3): un segundo país da z ≈ +10. Es el «interruptor de ubicación» de CLAUDE.md.

### 2.3 Escalado

`scaler_isoforest.pkl` (`StandardScaler`, `data/feature/`), aplicado en `isoforest_service.py:82-83`:

```python
raw_vector = np.array([[feature_dict[col] for col in iso_cols]])
scaled_vector = artifacts.scaler_isoforest.transform(raw_vector)   # (x - media) / escala
```

Medias y escalas reales leídas del pickle (redondeadas):

| Variable | media | escala (σ) |
|---|---|---|
| `n_events` | 138,66 | 1136,39 |
| `n_distinct_types` | 3,731 | 2,106 |
| `n_distinct_countries` | 1,009 | 0,0962 |
| `n_file_events` | 88,63 | 910,60 |
| `n_login_events` | 30,55 | 627,78 |
| `avg_hour` | 10,508 | 3,560 |
| `off_hours_ratio` | 0,2856 | 0,3361 |
| `type_entropy` | 1,265 | 0,773 |

El modelo (`isolation_forest.joblib`): `IsolationForest`, 200 árboles, `max_samples` 256, `contamination` 0,02, `offset_` −0,5895 (leído del objeto).

### 2.4 De `decision_function` a riesgo 0–100

```python
decision_function_raw = float(artifacts.isolation_forest.decision_function(scaled_vector)[0])  # isoforest_service.py:85
is_anomaly = bool(artifacts.isolation_forest.predict(scaled_vector)[0] == -1)                  # :86
risk_score_iso = to_risk_percentile(np.array([decision_function_raw]),
                    artifacts.iso_train_reference, higher_is_riskier=False)[0]                 # :87-91
```

`to_risk_percentile` (`scripts/_score_common.py:62-69`) es un **percentil empírico rank-based** (no min-max):

```python
oriented_ref   = np.sort(train_reference if higher_is_riskier else -train_reference)
oriented_query = raw_scores if higher_is_riskier else -raw_scores
ranks = np.searchsorted(oriented_ref, oriented_query, side="right")
return 100.0 * ranks / len(oriented_ref)
```

Para Isolation Forest `decision_function` más **bajo** = más anómalo, por eso `higher_is_riskier=False` (se niega). El resultado es «el % de días de entrenamiento que son **al menos tan normales** como este». Referencia: `iso_train_reference.pkl`, **49.048** valores de `decision_function` sobre el set de train, rango real −0,201 a 0,236, mediana 0,181 (leído del pickle; lo genera `scripts/export_train_references.py`).

### 2.5 Cuándo es anomalía

`predict(...) == -1`, que en scikit-learn equivale a `decision_function < 0` (el modelo ya resta su `offset_`). Con `contamination = 0,02`, por construcción ≈ 2 % de los días de entrenamiento quedan marcados. Esta bandera (`is_anomaly_iso`) es independiente del riesgo percentil y es la que dispara la regla de piso (§6.2).

---

## 3. LSTM autoencoder

### 3.1 Buffer y secuencias de 50 sin solapamiento

`LstmState` (`redis_state.py:155-158`): `buffer` (vectores crudos pendientes), `chunks_completed`, `error_sum`. `update_lstm_buffer` (`lstm_service.py:29-48`):

```python
if event_features.type_encoded is None:                 # tipo no visto en train: no entra
    return state, LstmChunkResult(completed=False)
buffer = state.buffer + [event_features.as_vector(...)]
if len(buffer) < SEQUENCE_LENGTH:                       # SEQUENCE_LENGTH = 50
    return LstmState(buffer=buffer, ...), LstmChunkResult(completed=False)
reconstruction_error = _score_chunk(buffer, artifacts)  # al llegar a 50
new_state = LstmState(buffer=[], chunks_completed=state.chunks_completed + 1,
                      error_sum=state.error_sum + reconstruction_error)
```

- **Sin solapamiento**: al completar 50 el buffer vuelve a `[]` (`:43-47`); replica `build_sequences` de Fase3 (`lstm_service.py:1-8`).
- Solo entran eventos cuyo `type` está en `type_encoding.pkl` (44 tipos, leídos del pickle, incluyen todos los que emite el agente: `app_enabled`, `app_disabled`, `file_*`, `public_share_accessed`, `login_successful`, `logout_occured`). Un tipo no visto igual actualiza `continuity` (`hybrid_service.py:317`) y suma a `total_events`, pero no al buffer.
- La inferencia del chunk ocurre **dentro del closure `_mutate`**, o sea dentro de la transacción de Redis: el evento que cierra cada bloque de 50 es más lento y, si hay `WatchError`, se vuelve a ejecutar. Por lectura de código.

### 3.2 Las 8 variables por evento

`LSTM_SEQUENCE_FEATURES` (`features.py:21-24`), calculadas por `compute_lstm_event_features` (`:109-153`) con el evento y el anterior del mismo uid (`ContinuityState`, `redis_state.py:147-151`):

| # | Variable | Fórmula | Línea |
|---|---|---|---|
| 1 | `type_encoded` | índice del tipo en `type_encoding` (entero); `None` si no visto | `:146` |
| 2 | `hour_sin` | `sin(2π·hora/24)`, hora UTC | `:123-125` |
| 3 | `hour_cos` | `cos(2π·hora/24)` | `:126` |
| 4 | `dow_sin` | `sin(2π·díaSemana/7)`, lunes = 0 | `:124, 127` |
| 5 | `dow_cos` | `cos(2π·díaSemana/7)` | `:128` |
| 6 | `time_delta_sec` | segundos desde el evento anterior del uid (0 si es el primero) | `:130-133` |
| 7 | `country_changed` | 1 si hubo evento previo y el país difiere | `:143` |
| 8 | `type_changed` | 1 si el tipo difiere del anterior (**también 1 en el primer evento**, replicando un comportamiento de pandas) | `:139-144` |

### 3.3 Error de reconstrucción

`_score_chunk` (`lstm_service.py:51-61`): escala con `scaler_lstm` las columnas numéricas (la 0, `type_encoded`, va cruda al embedding), arma `x_type` (50 enteros) y `x_numeric` (50×7) y llama a `reconstruction_error` (`scripts/_audit_common.py:67-71`):

```python
Y = get_target(X_type, X_numeric)                      # embedding congelado del tipo ++ numéricas (_audit_common.py:55-64)
Y_pred = autoencoder.predict([X_type, X_numeric], batch_size=256, verbose=0)
return np.mean(np.square(Y - Y_pred), axis=(1, 2))     # MSE medio sobre los 50 pasos y todas las dimensiones
```

Escalas reales de `scaler_lstm` (leídas): `time_delta_sec` media 1251,8 y σ **82.317**; `country_changed` media 0,0 y σ **0,021** (por eso un cambio de país es un valor enorme tras escalar y, según CLAUDE.md, explica ~72 % del error).

### 3.4 De error a riesgo de usuario (media acumulada)

`compute_lstm_user_risk` (`lstm_service.py:70-80`):

```python
mean_error = state.error_sum / state.chunks_completed
risk = to_risk_percentile(np.array([mean_error]),
         artifacts.lstm_user_mean_error_train_reference, higher_is_riskier=True)[0]
return LstmUserRisk(lstm_risk_user=risk, is_anomaly_lstm_user=risk > LSTM_USER_PERCENTIL_PISO)  # 95.0
```

- Es la **media** de los errores de todos los bloques cerrados, no el máximo (el máximo está sesgado por la cola, `lstm_service.py:1-8`).
- La referencia `lstm_user_mean_error_train_reference.pkl` tiene **163 valores** (uno por usuario de train), rango 0,0019–1167, mediana 0,129, p95 = 17,41 (leído). Con solo 163 puntos el percentil avanza en saltos de ~0,61.
- **Umbral de anomalía en producción**: `risk > 95` (`lstm_service.py:20, 80`), es decir, error medio por encima del percentil 95 de los usuarios de train (≈ 17,4 en escala de error).
- `lstm_threshold.pkl` vale **0,11805** (leído) y es el p95 del error *por secuencia* de train, pero **no participa de la decisión**: solo se carga para el chequeo de `/health` (`artifacts.py:81-90`). Comparar la media por usuario con un umbral por secuencia no es robusto a outliers, y se descartó en Fase6 (comentario `artifacts.py:81-87`).

### 3.5 Dónde ocurre el «salto» al cerrar la primera secuencia

Sin chunk cerrado: `compute_lstm_user_risk` devuelve `lstm_risk_user=None` (`lstm_service.py:71-72`), `determine_coverage` da `parcial` (`coverage.py:31-33`) y el score del día es **solo ISO** (`hybrid_service.py:384-386`, `w_iso_efectivo = 1,0` en `:144-145`).

En el evento que completa el chunk 1: `chunks_completed` pasa a 1 → cobertura `completa` → el score del día pasa a `0,5·ISO + 0,5·LSTM` (`:378-383`) **en un único evento**, sin transición. Como la mediana de la referencia de error es 0,129, un usuario típico queda cerca del percentil 50 en LSTM y eso arrastra hacia abajo un score ISO alto (ejemplo documentado: 93,6 → 56,8, CLAUDE.md). Alcance medido sobre la población `clean_valid` (291 usuarios): 80,4 % cierra el primer chunk con mediana ~191 h (~8 días); 19,6 % nunca (todos con menos de 50 eventos crudos). Detalle y fuente: CLAUDE.md, bullet «Salto de cobertura no anunciado».

---

## 4. Combinación y línea base personal

### 4.1 Fórmula del score híbrido del día

```python
def combine_weighted_average(risk_iso, risk_lstm, w_iso=0.5):
    return w_iso * risk_iso + (1 - w_iso) * risk_lstm          # _score_common.py:72-73
```

Uso (`hybrid_service.py:378-386`):

```python
if coverage == COBERTURA_COMPLETA:
    lstm_risk_ajustado = blend_con_personal(lstm_risk.lstm_risk_user, personal_risk_lstm, w_personal)
    risk_score_hibrido_dia = combine_weighted_average(risk_score_iso_ajustado, lstm_risk_ajustado, artifacts.config["w_iso"])
    is_anomaly_lstm_user = lstm_risk.is_anomaly_lstm_user
else:
    risk_score_hibrido_dia = risk_score_iso_ajustado             # parcial: ISO solo
    is_anomaly_lstm_user = False
```

- `w_iso` viene de `config_score_hibrido.json` = **0,5** (fijo, no editable en runtime).
- **`w_iso` efectivo**: 0,5 con cobertura completa; **1,0** con parcial (`w_iso_efectivo`, `hybrid_service.py:144-145`). El motivo lo dice como «Score ajustado 100% a ISO por cobertura parcial» (`:162-163`).

### 4.2 Línea base personal (Welford)

Estado: `PersonalBaselineState` con una terna `(n, mean, m2)` por cada una de las 16 variables (8 ISO + 8 LSTM), más un ancla (`redis_state.py:184-223`).

```python
def _update_welford(stat, x):                   # personal_baseline_service.py:22-27
    n = stat.n + 1
    delta = x - stat.mean
    mean = stat.mean + delta / n
    m2 = stat.m2 + delta * (x - mean)
    return WelfordStat(n=n, mean=mean, m2=m2)
```

- **Cuándo se actualiza** (`:30-52`): en cada evento, salvo que `is_anomaly_iso or is_anomaly_lstm_user` — en ese caso **ninguna** de las 16 variables se toca (congelamiento contra self-poisoning). La mitad LSTM solo se actualiza si el tipo era conocido (`lstm_feature_dict is not None`, `hybrid_service.py:340-342`).
- **Qué entra**: para ISO, el *agregado parcial del día* tras cada evento (no un valor por día cerrado); para LSTM, las 8 variables del evento. Por lectura de código, la serie ISO personal está muy autocorrelacionada (n_events 1, 2, 3… dentro del día) y la variable `type_encoded` (un índice entero de categoría) se trata como numérica en su z-score. No lo señala la documentación del repo: es una observación a validar, no un hallazgo medido.
- **z de una variable** (`_feature_z`, `:55-65`): `(x − mean) / sqrt(m2/(n−1))`; `None` si `n < 2` o varianza ≤ 0.

### 4.3 Agregación RMS y percentil personal

```python
rms = sqrt(sum(z*z for z in zs) / len(zs))             # personal_baseline_service.py:75
phi = 0.5 * (1 + erf(rms / sqrt(2)))
return clip(100.0 * (2*phi - 1), 0.0, 100.0)           # CDF normal de dos colas, :76-77
```

`personal_risk_percentile` (`:80-90`) agrega solo las variables que califican (`n ≥ 2`, varianza > 0); si ninguna califica devuelve `None` y `blend_con_personal` deja el riesgo poblacional intacto (`:98-100`). **Sesgo conocido** (CLAUDE.md, 5 sesiones de diagnóstico, decisión de no rediseñar): `rms ≥ 0` siempre y el mapeo de dos colas lo empuja hacia percentiles altos incluso en comportamiento típico (mediana ~78 en usuarios inmaduros, ~51 en maduros, ~66 en la simulación Monte Carlo).

### 4.4 Peso de la línea base según `n`

```python
W_PERSONAL_MAX = 0.7                                               # hybrid_service.py:132
def _peso_personal(total_events, umbral_aprendizaje):
    return min(total_events / umbral_aprendizaje, 1.0) * W_PERSONAL_MAX     # :135-136
risk_ajustado = w_personal * z_personal + (1 - w_personal) * z_poblacional  # blend_con_personal, :101
```

- La «n» del peso es `total_events` (incluye eventos de tipo desconocido y eventos que no actualizaron el baseline), no el `n` de Welford (`personal_baseline_n`, `:153-155`, que sí cuenta solo actualizaciones).
- `umbral_aprendizaje` es runtime-editable, default **20** (`config_store.py:315`): el peso crece de 0,035 a 0,7 en los primeros 20 eventos y se queda en **0,7**. Es decir, con el default, **a partir del evento 20 el score personal pesa 70 % y el poblacional 30 %** en cada lado.
- `W_PERSONAL_MAX = 0,7` no tiene evidencia empírica propia (CLAUDE.md).
- La regla de piso **no ve** el blend: usa solo los booleanos poblacionales `iso_result.is_anomaly` y `lstm_risk.is_anomaly_lstm_user` (`hybrid_service.py:396-399`).
- La mitad LSTM del z personal se calcula contra las 8 variables crudas del evento, mientras que el riesgo poblacional LSTM vive en el espacio de error de reconstrucción: discrepancia de dominio aceptada y documentada (CLAUDE.md, glosario `personal_baseline`).

---

## 5. Decaimiento temporal

### 5.1 Fórmula

`apply_temporal_decay` (`scripts/_score_common.py:86-107`):

```python
delta_days = max((dates[i] - dates[i-1]).days, 0)            # :104 (nunca negativo)
weight = 1 - 0.5 ** (delta_days / half_life_days)            # :105
decayed[i] = weight * scores[i] + (1 - weight) * decayed[i-1]    # :106
```

Con `vida_media_dias = 3,0` (`config_score_hibrido.json`):

| Días desde el ancla | peso del score de hoy `w = 1 − 0,5^(Δ/3)` | peso del ancla |
|---|---|---|
| 1 | 0,206 | 0,794 |
| 2 | 0,370 | 0,630 |
| 3 | 0,500 | 0,500 |
| 7 | 0,802 | 0,198 |
| 30 | ≈ 1,000 | ≈ 0 |

(Tras una inactividad larga el historial deja de pesar: `w → 1`, docstring `:89-91`.)

### 5.2 Ancla diaria

`HybridAnchorState(date, score)` (`redis_state.py:176-180`) es el score del **último día cerrado**. Se actualiza solo en `_fold_in_closed_day` (`hybrid_service.py:199-207`):

```python
if anchor.date is None:                                       # primer día del usuario
    return HybridAnchorState(date=closed_day_date, score=closed_day_score)
decayed = apply_temporal_decay([anchor.date, closed_day_date], [anchor.score, closed_day_score], vida_media_dias)
return HybridAnchorState(date=closed_day_date, score=float(decayed[1]))
```

### 5.3 Qué es provisional y qué se consolida

| Concepto | Qué es | Dónde |
|---|---|---|
| `state.last_day_score` | score del día **hasta el último evento**, se pisa en cada evento | `hybrid_service.py:388` |
| `provisional_anchor` | pliegue de `last_day_score` sobre el ancla **sin guardarlo** en `state.hybrid_anchor` | `:390-393` |
| `risk_score_hibrido` (lo que ve el dashboard) | `provisional_anchor.score` | `:393` |
| Consolidación | cuando llega el primer evento de un **día distinto**, `_fold_in_closed_day(state.hybrid_anchor, closing_date, state.last_day_score, …)` sí reemplaza el ancla | `:293-297` |
| Fila de `historial_scores` | se arma en el cierre con el score ya plegado y el nivel/acción/explicación **del último evento del día cerrado** | `:298-307`, `:456` |

Por qué así: la fórmula de decaimiento se validó con **una observación por día** (docstring `hybrid_service.py:1-11`); si cada evento actualizara el ancla, la recursión se rompería. El cierre es **reactivo**: no hay scheduler; un día sin eventos posteriores queda abierto hasta que llegue algún evento (CLAUDE.md, «Flujo de un evento»). Dos matices por lectura de código: con `anchor.date is None` el score provisional es directamente el del día (sin decaimiento); y un evento anterior al ancla (`delta_days < 0`) tiene `w = 0` y deja el score del ancla.

---

## 6. Niveles, regla de piso, aprendizaje, acción y explicabilidad

### 6.1 Niveles

`assign_nivel` (`_score_common.py:110-114`) recorre los rangos `[low, high)`; `get_umbrales` (`config_store.py:64-67`) usa el override de Redis `scoring:config:umbrales` y, si no hay, `config["umbrales"]`:

| Nivel | Rango | Fuente |
|---|---|---|
| `bajo` | [0, 40) | `config_score_hibrido.json` |
| `medio` | [40, 70) | idem |
| `alto` | [70, 90) | idem |
| `critico` | [90, 100,0001) | idem (el techo > 100 evita que 100 exacto quede sin nivel, `config_store.py:132-134`) |

Número de niveles configurable de 3 a 6 (`config_store.py:116-117`). Qué umbrales están **realmente** vigentes en Redis de la EC2: NO VERIFICADO (no se leyó Redis).

### 6.2 Regla de piso

```python
nivel_base = assign_nivel(score, thresholds)
if not (is_anomaly_iso or is_anomaly_lstm_user): return nivel_base
...
if nivel_orden.index(nivel_base) < nivel_orden.index(nivel_piso): return nivel_piso   # _score_common.py:128-138
```

`nivel_piso` = `regla_piso.nivel_minimo` = **`alto`** (`config_score_hibrido.json`; uso `hybrid_service.py:396-399`). No baja niveles superiores (no degrada `critico` a `alto`). El orden de niveles se deriva ordenando los rangos por límite inferior, no por nombre (`:135`). `regla_piso_aplicada` (`hybrid_service.py:148-150`) es `assign_nivel(score) != nivel_sugerido`.

### 6.3 Aprendizaje, acción y explicabilidad

- **Aprendizaje**: `en_aprendizaje = total_events < umbral` (default 20), calculado sobre el estado (`hybrid_service.py:401`). `accion_atenuada = en_aprendizaje and tipo ∉ {file_created, file_written, file_renamed, file_deleted}` (`:182-189`): ablanda **solo** `accion_id` a `alertar` (`:105, 403`); **no** toca `nivel_sugerido` ni la regla de piso.
- **Acción**: `get_acciones()` (Redis o `ACCIONES_DEFAULT`, `config_store.py:146-151` = bajo/medio/alto → `alertar`, crítico → `terminar_y_denegar`); si falta el nivel cae a `alertar` con warning (`hybrid_service.py:109-120`).
- **Explicabilidad** (`explainability.py:21-53`):

```python
TOP_N_FEATURES = 3
Z_SCORE_MINIMO = 1.0
z_scores = artifacts.scaler_isoforest.transform(raw_vector)[0]         # el z-score ES el vector escalado
... if abs(float(z)) >= Z_SCORE_MINIMO ...
contribuciones.sort(key=lambda c: abs(c.z_score), reverse=True); return contribuciones[:TOP_N_FEATURES]
```

Es el z-score de cada variable del agregado del día contra la distribución de **entrenamiento** (no contra el usuario); `direccion` = `por_encima`/`por_debajo` según el signo; valores redondeados a 2 decimales. Explica **solo la parte Isolation Forest**: no hay explicación para el LSTM ni para el blend personal. Si ninguna variable llega a |z| ≥ 1, la lista es vacía.

### 6.4 Ejemplo numérico trabajado

Escenario inventado para ilustrar (v1, umbral de aprendizaje 20, umbrales 40/70/90, `w_iso`=0,5, vida media 3): el usuario lleva `total_events = 120`, ya cerró al menos un chunk LSTM (cobertura `completa`), su ancla es del **día D−2** con score **30**. Hoy, hasta este evento, el agregado parcial es: `n_events=900`, `n_distinct_types=7`, `n_distinct_countries=2`, `n_file_events=700`, `n_login_events=0`, `avg_hour=3,0`, `off_hours_ratio=0,9`, `type_entropy=1,9`.

**Paso 1, z-scores** (`(x − media)/σ`, con la tabla de §2.3):
- `n_distinct_countries`: (2 − 1,0093)/0,0962 = 0,9907/0,0962 = **+10,29**
- `avg_hour`: (3 − 10,5081)/3,5595 = −7,5081/3,5595 = **−2,11**
- `off_hours_ratio`: (0,9 − 0,2856)/0,3361 = 0,6144/0,3361 = **+1,83**
- `n_distinct_types`: (7 − 3,7309)/2,1055 = **+1,55**
- Resto: `n_events` +0,67, `n_file_events` +0,67, `type_entropy` +0,82, `n_login_events` −0,05 (todos < 1).

**Paso 2, explicación** (|z| ≥ 1, ordenados por magnitud, top-3): `n_distinct_countries +10,29 (por_encima)`, `avg_hour −2,11 (por_debajo)`, `off_hours_ratio +1,83 (por_encima)`. `n_distinct_types` (1,55) queda fuera del top-3.

**Paso 3, Isolation Forest.** Escalado el vector, el modelo real da `decision_function = −0,1161` y `predict = −1` (**anomalía ISO**, porque df < 0). Riesgo: 99,73 % de los 49.048 días de train tienen df ≥ −0,1161 → `risk_score_iso = 99,73` (calculado ejecutando el modelo y la referencia reales en solo lectura).

**Paso 4, LSTM.** Supongamos error medio acumulado = 20,0 (> p95 = 17,41 de la referencia): 155 de 163 usuarios de train tienen error ≤ 20 → `lstm_risk_user = 100·155/163 = 95,09` > 95 → **anomalía LSTM**.

**Paso 5, línea base personal** (supuestos: z personales ISO = [0,4; 1,2; 2,0; 0,6; 0,3; 1,8; 1,5; 0,9], z personales LSTM = [0,5; 0,2; 0,4; 0,3; 1,0; 0,8; 0,1; 0,6]).
- ISO: Σz² = 12,35; /8 = 1,544; RMS = 1,2425; percentil = 100·(2Φ(1,2425)−1) = **78,59**.
- LSTM: Σz² = 2,55; /8 = 0,319; RMS = 0,5646; percentil = **42,76**.
- `w_personal = min(120/20, 1)·0,7 = 0,70`.
- ISO ajustado = 0,7·78,59 + 0,3·99,73 = 55,02 + 29,92 = **84,94**.
- LSTM ajustado = 0,7·42,76 + 0,3·95,09 = 29,93 + 28,53 = **58,46**.

**Paso 6, score del día**: 0,5·84,94 + 0,5·58,46 = **71,70**.

**Paso 7, decaimiento**: Δ = 2 días → `w = 1 − 0,5^(2/3) = 0,3700`. `risk_score_hibrido = 0,3700·71,70 + 0,6300·30 = 26,53 + 18,90 =` **45,43**.

**Paso 8, nivel y piso**: 45,43 ∈ [40, 70) → nivel base `medio`. Como `is_anomaly_iso` y `is_anomaly_lstm_user` son verdaderos, el piso sube a **`alto`**. `regla_piso_aplicada = True`. Motivo: «Piso aplicado. Score combinado ISO/LSTM.» (`construir_motivo`, `hybrid_service.py:158-168`; `en_aprendizaje = False` porque 120 ≥ 20).

**Paso 9, acción**: `alto → alertar` (mapeo por defecto). No ablanda (ya es `alertar`).

**Contraste útil**: sin línea base personal (`w_personal = 0`) el score del día sería 0,5·99,73 + 0,5·95,09 = 97,41 y el híbrido 0,3700·97,41 + 0,6300·30 = **54,95**: igual `medio` → piso `alto`. Muestra que, con un ancla bajo, el decaimiento domina el valor visible y que el piso es lo que sostiene el nivel.

Nota: la aritmética a mano se verificó en Python con los artefactos reales; el único dato supuesto es el error LSTM (20,0), los z personales y el estado previo del usuario.

---

## 7. Detección de drift de la línea base personal

Módulo `drift_service.py` (Fase 2b). **Solo detecta y audita**: no modifica `risk_score_hibrido`, `nivel`, `accion_id` ni la regla de piso (docstring `:7-12`). No hay reset automático del baseline.

- Constantes fijas, sin evidencia empírica propia: `DRIFT_ROTATION_DAYS = 7`, `DRIFT_THRESHOLD_STD = 2.0` (`:26, 29`).
- Cada baseline guarda un «ancla» (copia de las 16 ternas Welford + `anchor_date`) (`redis_state.py:217-223`).
- `check_and_rotate_anchor` (`:62-90`), invocada en cada evento **después** de actualizar el baseline (`hybrid_service.py:375`):
  1. Sin `anchor_date` (usuario nuevo): fija el ancla y no compara (`:71-72`).
  2. Si pasaron menos de 7 días: no hace nada (`:74-76`).
  3. Si pasaron ≥ 7: para cada variable calcula `(media_actual − media_ancla)/σ_ancla` (σ con Bessel, `:39-50`) y si `|shift| > 2,0` crea un `DriftFinding`; luego **rota** el ancla (nueva copia, fecha de hoy) (`:78-90`).
- Los findings se persisten **fuera** de `_mutate`: `write_drift_alerts` (`hybrid_service.py:457-458`), tabla `drift_alerts`, una fila por lado con ≥ 1 variable en drift; lectura vía `GET /config/drift-alerts` (`routes.py:555`).
- Límite: un comportamiento malicioso que ningún modelo marque como anómalo entra al baseline; el drift lo **muestra**, no lo corrige.

---

## 8. Verificación contra el E90

| Afirmación del E90 | Veredicto | Valor real y fuente |
|---|---|---|
| 34 endpoints: 4 públicos, 16 consulta, 12 administración, 2 agente | **Coincide** | Ver `03_api_endpoints_y_seguridad.md` §1 |
| Token de sesión vence a las 8 h | **Coincide** | `auth.py:106` |
| Ventana temporal: 90 días atrás, 5 min al futuro | **Coincide** | `schemas.py:17-18` |
| Deduplicación 6 h | **Coincide** | `dedup_service.py:26` |
| Umbrales por defecto 40/70/90 | **Coincide** | `models/score_hibrido/config_score_hibrido.json` y `scripts/_score_common.py:52-57`; el valor *vigente* puede ser un override en Redis (no verificado) |
| `w_iso` 0,5 | **Coincide** | `config_score_hibrido.json`; uso `hybrid_service.py:380-382` |
| Vida media 3 días | **Coincide** | `config_score_hibrido.json` (`3.0`); uso `hybrid_service.py:296, 391` |
| Regla de piso: nivel mínimo `alto` | **Coincide** | `config_score_hibrido.json` (`regla_piso.nivel_minimo = "alto"`); `hybrid_service.py:398` |
| Mapeo por defecto: bajo, medio, alto → alertar; crítico → terminar_y_denegar | **Coincide** | `config_store.py:146-151` (`ACCIONES_DEFAULT`); override en Redis posible (no verificado) |
| Cobertura parcial con < 50 eventos (solo IsoForest) | **Difiere en el matiz** | La condición real es `lstm_chunks_completed < 1` (`coverage.py:31-33`): el chunk se cierra al **50.º evento elegible** (tipo visto en train, `lstm_service.py:33-48`), así que parcial dura **≥ 50 eventos**, y más si hay tipos no vistos. `total_events < 50` no se evalúa en ningún lado. |
| IPs y cuentas > 500.000 eventos sin puntaje | **Coincide** | `uidType == "ipaddress"` o `total_events > 500_000` → `sin_score` (`coverage.py:19, 27-30`; `hybrid_service.py:52, 270`) |
| Umbral LSTM 0,1180 (p95) | **Coincide como valor, no como regla** | `lstm_threshold.pkl` = 0,11805 (leído), descrito como p95 de train (`artifacts.py:81-84`); pero **no decide anomalía**: solo se usa para `/health` (`artifacts.py:81-90`) |
| En producción, anomalía LSTM si el percentil supera 95 | **Coincide** | `LSTM_USER_PERCENTIL_PISO = 95.0`, `risk > 95` (`lstm_service.py:20, 80`) |
| Explicación con hasta 3 variables que superen 1 desviación estándar | **Coincide** (con matiz) | `TOP_N_FEATURES = 3`, `Z_SCORE_MINIMO = 1.0`, comparación `abs(z) >= 1.0` (`explainability.py:21-22, 50`): es ≥ 1 y vale ambas direcciones; solo variables ISO |
| Transacciones optimistas en Redis con hasta 20 reintentos | **Coincide** | `update_state(..., max_retries=20)` con backoff con jitter (`redis_state.py:493, 510-522`); agotar → `RuntimeError` → 500 (`:525`) |
| ~16 comandos a Redis por evento | **Coincide en viajes con admin key; 17 con key de agente** | Ver §8.1 |
| ~4 consultas a Postgres por evento | **Coincide como viajes de red estimados** | Ver §8.1 |

### 8.1 Conteo de Redis y Postgres por evento (por lectura de código)

Supuestos: Redis real, `IAM_PROVIDER=none` (default), nivel sin mail, evento que no cierra día. «Viaje» = ida y vuelta de red; `update_state` ejecuta `WATCH`, `GET` y `MULTI/SET/EXEC` en 3 viajes (5 comandos).

| # | Operación | Comandos | Viajes | Fuente |
|---|---|---|---|---|
| 1 | Key del agente (omitido con admin key local) | `GET` | 1 | `auth.py:102` |
| 2 | Dedup: buscar respuesta | `GET` | 1 | `dedup_service.py:41` |
| 3 | `update_state` #1: WATCH + GET + MULTI/SET/EXEC | 5 | 3 | `redis_state.py:513-518` |
| 4 | Config dentro de `_mutate`: umbral de aprendizaje, umbrales, acciones | 3 `GET` | 3 | `config_store.py:321, 65, 155` |
| 5 | Eventos recientes: límite + `LPUSH` + `LTRIM` | 3 | 3 | `config_store.py:295`, `redis_state.py:456-457` |
| 6 | `notif_niveles` | `GET` | 1 | `hybrid_service.py:459` → `config_store.py:259` |
| 7 | `load_state` para `last_iam_nivel` | `GET` | 1 | `hybrid_service.py:484` |
| 8 | `update_state` #2 (`_mutate_iam`) | 5 | 3 | `hybrid_service.py:496` |
| 9 | Guardar respuesta de dedup | `SET ex` | 1 | `dedup_service.py:54` |
| | **Total** | **21 (20 con admin key)** | **17 (16 con admin key)** | |

Con IAM activo se suman la lectura/escritura de cache de rol y, si cambia el nivel, el `GET` de falla de sync; con mail, lecturas de emails y cooldown más un `SET`. Cada `WatchError` repite el `WATCH/GET` y las 3 lecturas de config del paso 4.

Postgres: un `INSERT` en `eventos_crudos` por evento (`history_store.py:403-425`). El engine usa `pool_pre_ping=True` (`history_store.py:51-57`), así que cada escritura implica, aproximadamente, un ping, `BEGIN`, el `INSERT` y `COMMIT`: **~4 viajes** (estimación por lectura de código, igual que en CLAUDE.md; no se midió). En el cierre de día o con drift se suman escrituras equivalentes. «~4 consultas» es correcto solo si se lee como viajes de red, no como sentencias SQL (hay 1 sentencia de negocio por evento).

CLAUDE.md atribuye el costo: ~124 ms por comando desde la EC2 a Upstash/Supabase, 2480 ms estimados contra 2489 ms medidos dentro de `process_event()` y p95 3110 ms de extremo a extremo; la meta de 500 ms no se cumple con esa topología (el 14,9 ms de RNF-01 es solo cómputo).

---

## 9. Diagrama de secuencia de `POST /eventos`

```mermaid
sequenceDiagram
    autonumber
    participant AG as Agente (PEP)
    participant R as routes.post_evento
    participant AU as auth.py
    participant DD as dedup_service
    participant PE as hybrid_service.process_event
    participant RS as Redis (update_state)
    participant ML as IsoForest / LSTM (en proceso)
    participant PG as Postgres
    participant IAM as IAM (si hay)

    AG->>R: POST /eventos (EventoIn, X-API-Key)
    R->>R: límite 256 KB, validación Pydantic (422)
    R->>AU: require_agent_key + autorizar_agente
    AU->>RS: GET scoring:agent_key:{hash}
    AU-->>R: entrada (agent_id, uids) o 401/403
    R->>DD: compute_event_hash + get_cached_response
    DD->>RS: GET scoring:dedup:{hash}
    alt duplicado vigente (6 h)
        DD-->>R: respuesta cacheada
        R-->>AG: EventoScoreOut (sin reprocesar)
    else evento nuevo
        R->>PE: process_event(uid, event, artifacts)
        PE->>RS: WATCH + GET scoring:{uid}
        Note over PE,ML: _mutate (puede reintentarse hasta 20 veces)
        PE->>PE: ¿ipaddress o >500k? → sin_score
        PE->>PE: ¿día nuevo? → pliega ancla (cierre de día)
        PE->>ML: buffer LSTM (+ inferencia al evento 50)
        PE->>ML: agregado diario → IsoForest → percentil ISO + top-3 z
        PE->>PE: cobertura, riesgo LSTM, blend personal, Welford, drift
        PE->>PE: híbrido = w_iso·ISO + (1-w_iso)·LSTM
        PE->>PE: decaimiento sobre ancla (provisional)
        PE->>PE: nivel (40/70/90) + regla de piso + aprendizaje → accion_id
        PE->>RS: MULTI SET EXEC (o WatchError → reintento)
        PE->>RS: LPUSH/LTRIM eventos recientes
        PE->>PG: INSERT eventos_crudos (+ historial_scores / drift_alerts si corresponde)
        PE->>PE: mail si notif_niveles[nivel] (cooldown 600 s)
        PE->>IAM: resolver rol/depto y, si cambió el nivel, aplicar riesgo
        PE->>RS: update_state (last_role / last_iam_nivel)
        PE-->>R: dict de respuesta
        R->>DD: store_response (SET ex 6 h)
        DD->>RS: SET scoring:dedup:{hash}
        R-->>AG: EventoScoreOut (score, nivel, accion_id, explicacion, motivo)
    end
    AG->>AG: enforcement local según accion_id
```

---

## 10. Diez preguntas probables del jurado sobre el scoring

**1. ¿Por qué dos modelos y por qué pesan 50/50?**
Cubren dos tipos de anomalía: Isolation Forest mira el comportamiento agregado del día y el autoencoder LSTM la secuencia de eventos; ambos son no supervisados porque no hay dataset etiquetado (CLAUDE.md). El 0,5 viene de `config_score_hibrido.json` (`w_iso`) y es un punto de partida razonado **sin barrido ni validación cruzada que lo respalde**; la API no lo edita en runtime (`hybrid_service.py:380-382`). Con cobertura parcial el peso efectivo de ISO sube a 1,0 (`:144-145`).

**2. ¿Cómo pasan de la salida del Isolation Forest a un número de 0 a 100?**
Con un percentil empírico: se niega `decision_function` y se cuenta qué fracción de los 49.048 días de entrenamiento es al menos tan normal que el día evaluado (`_score_common.py:62-69`, `iso_train_reference.pkl`). No es min-max, para no depender de la cola extrema. Un 99,7 significa «solo ~0,3 % de los días de train es más anómalo».

**3. ¿Para qué sirve la regla de piso y puede bajar un nivel?**
Evita que el promedio diluya un modelo que ya marcó una anomalía: si ISO (`predict == -1`) o el LSTM (percentil > 95) disparan, el nivel nunca queda por debajo de `alto` (`_score_common.py:117-138`). No degrada niveles más altos, y usa solo los flags de los modelos poblacionales, no el blend personal (`hybrid_service.py:396-399`). En el ejemplo de §6.4, un score de 45 (medio) sube a alto.

**4. ¿Qué pasa con un usuario nuevo? ¿Se le aplica enforcement fuerte desde el primer evento?**
Cobertura `parcial` (solo ISO) hasta cerrar 50 eventos elegibles. Mientras `total_events < 20` (umbral editable) está `en_aprendizaje`: la **acción** se ablanda a `alertar`, salvo que el evento sea de archivo (`file_*`), pero el **nivel** calculado se muestra igual, incluso `critico` (`hybrid_service.py:182-189, 401-403`). Ablandar el nivel quedó fuera por falta de evidencia empírica.

**5. ¿Qué es el «salto» del evento 50?**
Hasta que se completa la primera secuencia de 50 eventos elegibles el LSTM no aporta (`lstm_risk_user = None`); al completarla, el score del día pasa de 100 % ISO a 50/50 en un solo evento (`hybrid_service.py:378-386`). Un usuario típico queda cerca del percentil 50 en LSTM y puede hacer caer el score (ejemplo documentado 93,6 → 56,8). Medido sobre 291 usuarios: 80,4 % cierra el primer chunk con mediana de ~8 días y 19,6 % nunca. Es una limitación arquitectónica, no un parámetro.

**6. ¿Cuánto aporta realmente el LSTM?**
Hay que admitirlo con datos: según el informe final (CLAUDE.md), permutar los 50 pasos no cambia el ranking (Spearman 0,989); sin país el AUC queda cerca del azar (0,52–0,63) y su riesgo usuario-día está confundido con el volumen; `country_changed` explica ~72 % del error. El valor del LSTM hoy está más en la cobertura de ubicación que en la detección de secuencias.

**7. ¿Qué es la línea base personal y qué sesgo tiene?**
Estadística de Welford por usuario (media y varianza incrementales de 16 variables); el z de cada variable se agrega por RMS y se convierte en percentil con la CDF normal de dos colas (`personal_baseline_service.py:68-77`), y se mezcla con el riesgo poblacional con peso hasta 0,7 (`hybrid_service.py:132-136`). Sesgo conocido y documentado: como el RMS es siempre ≥ 0, el percentil sale alto aun para comportamiento típico (mediana ~78 en usuarios inmaduros, ~51 en maduros). Se evaluaron 5 alternativas y se decidió documentar en vez de rediseñar.

**8. ¿Cómo evitan que un atacante «entrene» la línea base?**
Parcialmente. Si cualquiera de los dos modelos marca anomalía, el evento **no** actualiza ninguna de las 16 variables (`personal_baseline_service.py:42-43`), y el drift service compara la media actual con un ancla de 7 días y registra corrimientos > 2 σ en `drift_alerts` (`drift_service.py:62-90`). Pero no hay reset automático: lo que ningún modelo marca como anómalo sí entra al baseline; el drift lo hace visible, no lo corrige.

**9. ¿Cómo se explica un score al analista?**
Con el z-score de cada variable del agregado del día contra la distribución de entrenamiento: las hasta 3 con |z| ≥ 1, ordenadas por magnitud (`explainability.py:35-53`), más un `motivo` textual (piso aplicado, cobertura, aprendizaje) (`hybrid_service.py:158-168`). Es exacto y barato porque el z-score *es* el vector escalado que ya se calcula. Limitación: no explica el LSTM ni el efecto del blend personal.

**10. ¿Por qué el score «no salta» entre días y cuándo se cierra un día?**
El score visible es el score del día plegado sobre el ancla del último día cerrado con decaimiento exponencial de vida media 3 días (`w = 1 − 0,5^(Δ/3)`; un día de brecha da peso 0,21 al día nuevo y 0,79 al historial). El ancla solo avanza al llegar el primer evento de un día distinto (cierre reactivo, sin scheduler), para respetar la recursión validada con una observación por día (`hybrid_service.py:1-11, 199-207, 390-393`).

*Preguntas de repuesto*: ¿qué pasa con dos eventos simultáneos del mismo usuario? → transacción optimista `WATCH/MULTI/EXEC`, 20 reintentos con backoff, `_mutate` recalcula desde cero (`redis_state.py:490-525`); un agotamiento da 500. ¿Por qué tarda 3 s desde Argentina? → ~16–17 viajes secuenciales a Redis más 4 a Postgres, ~124 ms cada uno desde la EC2 (CLAUDE.md, mediciones del 2026-10-18).

---

## 11. Resumen y discrepancias

**Resumen.** El motor procesa cada evento en un closure puro dentro de una transacción optimista de Redis: acumula el agregado diario (8 variables, UTC) y el buffer LSTM de 50 eventos, puntúa con Isolation Forest (percentil contra 49.048 días de train) y, tras el primer bloque, con el autoencoder (percentil de la media de errores contra 163 usuarios); mezcla cada lado con la línea base personal (peso hasta 0,7 desde el evento 20), promedia 50/50, pliega sobre el ancla con vida media de 3 días, asigna nivel con umbrales 40/70/90 y piso en `alto`, traduce a acción y explica con el top-3 de z-scores. Todo lo que no es el cálculo (Postgres, mail, IAM) ocurre después del closure.

**Discrepancias y observaciones.**
1. **«< 50 eventos»** del E90 no es la condición real: es «ningún chunk LSTM cerrado», es decir ≥ 50 eventos elegibles (`coverage.py:31-33`).
2. **Umbral LSTM 0,1180** existe (0,11805) pero **no decide** nada; la anomalía LSTM es `percentil > 95` del error medio por usuario.
3. **Zona horaria**: `v1` usa UTC (`features.py:178, 193`), `SCORING_ZONA_HORARIA` solo `v2`; esto cierra la duda de `01_mapa_del_repo.md` §7.4.
4. **`n_file_events` v1** no cuenta `file_deleted` ni `file_renamed`, que sí emite el agente; `n_login_events` ≈ 1 por sesión del agente (`login_successful` al arrancar), z ≈ 0.
5. **Viajes a Redis**: 16 (con admin key) o 17 (con key de agente), 20–21 comandos; el «~16» del E90 es correcto solo si se aclara la unidad.
6. **Línea base personal**: la serie ISO es el agregado parcial tras cada evento y `type_encoded` entra como numérica al z-score LSTM (observación por lectura de código, no validada empíricamente).
7. **Inferencia LSTM dentro del closure de Redis**: el evento 50 de cada bloque es más lento y se repite ante un `WatchError`.
8. **No verificado**: los umbrales, el mapeo de acciones y `reentrenamiento_automatico` realmente vigentes en el Redis compartido (solo se leyeron los defaults de código).
9. **Local vs EC2**: `git diff --stat b499fa3 HEAD` sobre `hybrid_service.py`, `isoforest_service.py`, `lstm_service.py`, `features.py`, `scripts/_score_common.py`, `personal_baseline_service.py`, `drift_service.py`, `explainability.py`, `redis_state.py`, `dedup_service.py`, `coverage.py` → **sin cambios**: el motor descrito es el mismo que corre en la EC2. Lo que sí difiere (verificado en esta sesión) es `auth.py` (+7: rechazo de la admin key en modo estricto), `routes.py` (+8, vista de proveedores IAM), `schemas.py` (+1, campo `tenant`) y `main.py` (mensaje de error).
