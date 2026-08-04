# Auditoría de evidencia de código — score híbrido (IsoForest + LSTM), serie 2

Auditoría de código pura (sin cambios funcionales), orientada a defensa del PFI: confirmar con cita archivo+línea que el criterio de riesgo (`risk_score_hibrido` → `nivel_sugerido`) es real y no un placeholder, ante la pregunta esperada del jurado "¿cómo saben que es crítico?". Metodología: 3 agentes de exploración de código en paralelo, cada uno auditando una de las 3 preguntas contra el código fuente real (no contra la documentación). Ningún archivo del repo fue modificado.

## 1. ¿Los modelos son reales o hay un dummy en algún punto de la cadena?

**Artefactos encontrados** (ninguno versionado en git — `.gitignore:46-49,62` excluye `*.joblib`/`*.pkl`/`*.h5`/`*.keras`/`scripts/models/**`; freshness solo verificable por mtime de filesystem, no por historial git):

- `models/score_hibrido/config_score_hibrido.json` (476 B, mtime 31/07 14:49)
- `models/score_hibrido/iso_train_reference.pkl` (392.545 B, mtime 31/07 14:49)
- `models/score_hibrido/lstm_user_mean_error_train_reference.pkl` (1.455 B, mtime 31/07 14:49)
- `scripts/models/isolation_forest.joblib` (1.841.848 B, mtime 31/07 16:36)
- `scripts/models/lstm_autoencoder.keras` (874.373 B, mtime 01/08 08:23)
- `scripts/models/lstm_split_users.pkl`, `scripts/models/lstm_threshold.pkl` (mtime 01/08 08:23)
- `data/feature/scaler_isoforest.pkl`, `data/feature/scaler_lstm.pkl`, `data/feature/type_encoding.pkl` (mtime 17/07 — anteriores a los modelos, consistente con features sin cambio desde entonces)

**Entrenamiento real** (no simulado):
- IsolationForest: `scripts/Fase4_forest.ipynb` cell 3 — `IsolationForest(n_estimators=200, max_samples='auto', contamination=0.02, random_state=42, n_jobs=-1)` seguido de `model.fit(X_train)` real; cell 7 — `joblib.dump(model, MODEL_DIR / 'isolation_forest.joblib')`.
- LSTM autoencoder: `scripts/Fase5_autoencoders.ipynb` cell 4 — arquitectura Keras funcional (`Embedding` → 2×`LSTM` encoder → `RepeatVector` → 2×`LSTM` decoder → `TimeDistributed(Dense)`); cell 6 — loop real de entrenamiento, 60 epochs, batch 128, early stopping (patience 8), `autoencoder.fit(...)` por epoch con `loss`/`val_loss` real, restauración de `best_weights`; cell 11 — `autoencoder.save(...)`.
- Referencias del score híbrido: `scripts/export_train_references.py:28-69` — lee `isoforest_risk_full.parquet`/`lstm_risk_full.parquet` (salida offline de Fase6), computa distribución del train set y dumpea los `.pkl`/`.json` de `models/score_hibrido/`.

**Carga real en el flujo de scoring** (no en el script de entrenamiento): único loader es `api/app/scoring/artifacts.py`, invocado una vez al arrancar la API vía `lifespan()` en `main.py:52` (`load_artifacts()`):

```
artifacts.py:71     isolation_forest = joblib.load(ISOFOREST_MODEL_DIR / "isolation_forest.joblib")
artifacts.py:72-73  scaler_isoforest = pickle.load(...)  # data/feature/scaler_isoforest.pkl
artifacts.py:75     lstm_autoencoder = audit_common.load_autoencoder()  # -> tensorflow.keras.models.load_model(...)
artifacts.py:77-78  scaler_lstm = pickle.load(...)        # data/feature/scaler_lstm.pkl
artifacts.py:79-80  type_encoding = pickle.load(...)
artifacts.py:81-82  lstm_threshold = pickle.load(...)     # scripts/models/lstm_threshold.pkl
artifacts.py:84-85  config = json.load(...)               # config_score_hibrido.json
artifacts.py:86-89  iso_train_reference / lstm_user_mean_error_train_reference = pickle.load(...)
```
La llamada real a `keras.load_model` está un nivel más abajo, en `scripts/_audit_common.py:45` — `load_model(MODEL_DIR / "lstm_autoencoder.keras")`.

**Confirmado: no hay modelo sin fit, ni valor hardcodeado simulando salida de modelo.** No existe en `api/` ninguna instanciación de `IsolationForest()` o `Sequential()`/`Model()` nueva — solo `joblib.load`/`pickle.load`/`load_model`. Matemática 100% determinística:
- `isoforest_service.py:78-81` — `scaler_isoforest.transform(...)`, `isolation_forest.decision_function(...)`, `.predict(...)` reales sobre el modelo cargado.
- `lstm_service.py:59` — `audit_common.reconstruction_error(...)` que internamente (`_audit_common.py:60-64`) llama `autoencoder.predict(...)` (forward pass real) y calcula `np.mean(np.square(Y - Y_pred), ...)`.
- `_score_common.py` (normalización percentil, combinación ponderada, decay, umbrales) — numpy/pandas puro. Grep completo de `api/`: cero ocurrencias de `random.uniform`/`randint`/`np.random` en el path de scoring.
- `artifacts.py:108` — `get_artifacts()` lanza `RuntimeError` si se llama antes de `load_artifacts()`: no hay fallback silencioso a modelo fake.
- `main.py:51-66` — si falta cualquier artefacto, la app hace `SystemExit(1)` al arrancar. No hay fallback a placeholder.

**Búsqueda de bypass tipo `SCORING_FAKE_REDIS` pero para scoring**: existe un único flag "fake" en el repo — `SCORING_FAKE_REDIS` (`.env:52` = `0` por defecto en el `.env` real, no solo en `.env.example`). Afecta exclusivamente `api/app/scoring/redis_state.py:22-25` (clase `_InMemoryRedis` como stand-in de la cache de estado), reportado en `routes.py:277` y logueado en `main.py:35-38`. **No tiene ningún efecto sobre `artifacts.py`, ni sustituye el IsoForest ni el LSTM, ni fabrica `risk_score_iso`/`lstm_risk_user`.** No existe flag equivalente (`SCORING_FAKE_MODEL`, `MOCK_SCORE`) en ningún archivo de `api/`. `docker-compose.yml:10-13,33-36` corre Redis real y no setea `SCORING_FAKE_REDIS`, confirmando default real también en contenedor.

**Freshness / coherencia de schema**: `git log --oneline -- api/app/scoring/features.py` muestra un único commit (`c2fe8e5`, "Comienzo de la API") — el feature set consumido por los modelos no cambió desde que se escribió. `git log -p --follow -- agent/collectors.py` muestra que los campos de schema (`uidType`, `type`, `time`, `location.countryCode`) aparecen sin diff en los 5 commits del archivo, incluyendo el más reciente (`ddce7b7`). Esto es lectura estática de diffs, no verificación por ejecución end-to-end.

> **Conclusión: real y confirmado.** Modelos entrenados con `.fit()` real, artefactos cargados vía `joblib.load`/`load_model`/`pickle.load` en el único loader del flujo de scoring, matemática de inferencia determinística sin ningún atajo simulado, y el único flag "fake" del repo (`SCORING_FAKE_REDIS`) no toca el scoring en absoluto.

## 2. ¿Qué features consume cada modelo?

**IsolationForest** — 8 features exactas en `api/app/scoring/features.py:25-28` (`ISOFOREST_FEATURE_COLS`): `n_events, n_distinct_types, n_distinct_countries, n_file_events, n_login_events, avg_hour, off_hours_ratio, type_entropy`. Todas con sentido de dominio (volumen de eventos, diversidad de tipos/países, eventos de archivo/login, hora promedio, ratio fuera de horario, entropía de tipo) — no genéricas. Construidas incrementalmente por `DailyAggregateAccumulator` (`features.py:101-156`) sobre estado en Redis (`IsoDayState`, `redis_state.py:118-128`); vectorizadas y escaladas en `isoforest_service.py:77-81`:
```
raw_vector = np.array([[feature_dict[col] for col in ISOFOREST_FEATURE_COLS]])   # línea 77
scaled_vector = artifacts.scaler_isoforest.transform(raw_vector)                  # línea 78
```
Mismo nombre y orden que en entrenamiento (`Fase3_engineering.ipynb` cell 11, `Fase4_forest.ipynb` cell 1).

**LSTM autoencoder** — ventana de `SEQUENCE_LENGTH = 50` eventos (`lstm_service.py:19`), 8 campos por evento (`features.py:19-22`, `LSTM_SEQUENCE_FEATURES`): `type_encoded, hour_sin, hour_cos, dow_sin, dow_cos, time_delta_sec, country_changed, type_changed`. Construidos por `compute_lstm_event_features()` (`features.py:59-98`); buffer acumulado en Redis (`update_lstm_buffer()`, `lstm_service.py:29-48`); al llegar a 50 eventos se llama `_score_chunk()` (`lstm_service.py:51-60`), que escala con `scaler_lstm.transform` (línea 55) y separa `x_type` (categórico, sin escalar) de `x_numeric` (escalado), acorde a la arquitectura de doble input del modelo. La función de reconstruction error (`scripts/_audit_common.py`) es literalmente el mismo objeto importado tanto por entrenamiento/auditoría como por el servicio de inferencia (`artifacts.py:25`) — garantía fuerte contra drift en esa pieza específica.

**Contrato agente↔API**: `EventFactory.build()` (`agent/collectors.py:371-382`) vs `EventoIn` (`api/app/scoring/schemas.py:8-17`) — nombres de campo calzan exactamente. El scoring solo lee `time`, `type`, `location.countryCode` y `uidType` — documentado explícitamente en `collectors.py:357-360` ("El motor sólo consume uid, uidType, time, type y location.countryCode"). Los campos `id`, `params`, `role`, `isLocalIP` se completan por contrato pero no son leídos por ningún módulo de `features.py`/`hybrid_service.py`/`coverage.py`/`explainability.py` — confirmado por grep. **No es un mismatch silencioso, es sobre-cumplimiento documentado del contrato.**

**Preprocesamiento/normalización**: `scaler_isoforest.pkl`/`scaler_lstm.pkl` cargados por `pickle.load` en `artifacts.py:72-73,77-78` y aplicados sin refit (`artifacts.py:1-7`, docstring: "No reentrena ni refitea nada"). Son los mismos artefactos volcados en entrenamiento (`Fase3_engineering.ipynb` cell 11 y cell 8 respectivamente) — mismos parámetros en inferencia que en entrenamiento, confirmado.

**Hallazgos adicionales a documentar** (no invalidan el punto 2, pero son relevantes para la defensa):
- **Asimetría de cobertura entre modelos**: IsoForest ve todo evento entrante (`DailyAggregateAccumulator.add_event` sin filtro, `features.py:116-131`); el LSTM descarta silenciosamente eventos cuyo `type` cae fuera del vocabulario de 44 tipos entrenado (`type_encoded=None` → drop, `lstm_service.py:33-34`). No es un bug, pero implica que ambos modelos no ven exactamente el mismo stream de eventos.
- **`lstm_threshold.pkl`**: se carga en `artifacts.py:81-82` pero no se encontró ningún consumidor en `lstm_service.py`/`hybrid_service.py` — el flag de anomalía LSTM usa en cambio `LSTM_USER_PERCENTIL_PISO = 95.0` hardcodeado (`lstm_service.py:20,79`). Posible artefacto muerto en el path de carga; marcar como "a verificar con el autor", no como bug confirmado (no se descarta que el agente de auditoría lo haya pasado por alto).
- **Leakage metodológico en entrenamiento (no en inferencia)**: `scaler_isoforest`/`scaler_lstm` se fitean en `Fase3_engineering.ipynb` sobre el dataset completo, antes de aplicar el split train/test en Fase4 (`quantile(0.8)` sobre fecha) y Fase5 (split por uid). La inferencia en sí es correcta (reusa el scaler ya fiteado, sin refit), pero el fiteo original tiene leakage leve — separado del punto de "consistencia inferencia vs entrenamiento", que se sostiene.
- **Límite explícito**: equivalencia numérica end-to-end (acumulador incremental online vs `groupby` batch de Fase3, entropía de Shannon manual vs `scipy.stats.entropy`) no fue verificada ejecutando código — el mecanismo diseñado para esto es `scripts/run_regression_test.py` (mencionado en `CLAUDE.md:131`), no ejecutado en esta auditoría.

> **Conclusión: real y confirmado, con una asimetría de cobertura documentada (no un bug) y dos puntos a verificar** (`lstm_threshold.pkl` sin consumidor aparente; leakage leve en el fiteo de scalers, no en la inferencia).

## 3. ¿De dónde salen w_iso, vida_media_dias, la regla de piso y los umbrales?

Valores actuales, `models/score_hibrido/config_score_hibrido.json:1-27`:
```json
{
  "w_iso": 0.5,
  "lstm_agregacion": "mean_error_percentil_usuario",
  "vida_media_dias": 3.0,
  "umbrales": {
    "bajo": [0.0, 40.0], "medio": [40.0, 70.0],
    "alto": [70.0, 90.0], "critico": [90.0, 100.0001]
  },
  "regla_piso": {
    "nivel_minimo": "alto",
    "condicion": "is_anomaly_iso (IsoForest, por dia) OR is_anomaly_lstm_user (LSTM, por usuario)"
  }
}
```
Todos los valores trazan a un único notebook, `scripts/Fase6_score_hibrido.ipynb`. La calidad de la evidencia es despareja — se evalúa cada constante por separado:

| Constante | Evidencia encontrada | Veredicto |
|---|---|---|
| `w_iso = 0.5` | `Fase6_score_hibrido.ipynb` cell 18 (markdown): argumenta cualitativamente elegir promedio ponderado sobre max/noisy-OR ("gap anómalos-normales ~50 puntos ambos", sin cita a celda/número concreto). Cell 19: `W_ISO = 0.5` hardcodeado. Sin sweep, sin grid search, sin comparación en validation set de pesos alternativos. Justificación textual del 0.5 específico: "el promedio es el estándar de ensamble más simple de defender ante un tribunal" — defendibilidad, no optimización empírica. | **Sin calibración empírica.** |
| `vida_media_dias = 3.0` | Cell 22-24: mediana real del gap entre días activos consecutivos por usuario (`gap_calibracion.csv`) = 3.0 días — estadístico real sobre toda la población. Cell 25-26: sensibilidad sobre candidatos `[1,3,7]` graficada contra **2 usuarios elegidos a mano** (no un holdout, no un criterio cuantitativo). Cell 27: "vida_media=3 da un balance razonable" — juicio cualitativo sobre el plot de 2 usuarios. | **Parcial** — estadístico real, pero decisión final entre candidatos es eyeballing sobre n=2. |
| `regla_piso` (mecanismo, por qué existe) | Cell 29: razonamiento matemático correcto — promedio ponderado de dos variables ~uniform(0,100) da distribución triangular que diluye señales extremas de un solo modelo (argumento de estadística de orden, válido). | **Fundamento sólido para el mecanismo.** |
| `regla_piso` nivel="alto" (por qué ese nivel y no otro) | Asertado sin comparación contra floor="medio" o floor="critico" — a diferencia de `vida_media_dias`, no hay celda equivalente de sensibilidad. | **Sin calibración empírica.** |
| Percentil 95 (trigger LSTM dentro de `is_anomaly_lstm_user`) | Heredado de `Fase5_autoencoders.ipynb` cell 9: `threshold = np.percentile(reconstruction_error_train, 95)  # ajustable` — el propio comentario admite que es un default de conveniencia. `contamination=0.02` en `Fase4_forest.ipynb` cell 3 comentado `# estimación inicial: 2% de comportamiento anómalo esperado`. `Fase6` cell 13 reusa el percentil 95 para el agregado por usuario sin re-justificar el corte específico. | **Sin calibración empírica** — default arrastrado, nunca re-derivado. |
| `umbrales` 40/70/90 | `scripts/_score_common.py:21-26` — literales sin comentario alguno que los ate a una estadística. `Fase6` cell 29 (markdown) solo los enumera descriptivamente. El único histograma del notebook (cell 28) grafica la distribución de `risk_score_hibrido` pre/post-decay pero no superpone ni discute los cortes 40/70/90. Grep del repo completo (scripts, docs) sin resultado de justificación textual cerca de estos números. `docs/scripts/arquitectura_scripts.md:567-572` marca `DEFAULT_THRESHOLDS` como constante duplicada/no gestionada — nota de calidad de código, no de calibración. | **Sin ninguna calibración empírica.** Números redondos elegidos a mano. |

**Git de `config_score_hibrido.json`**: el archivo **no está versionado** (`.gitignore:59` — `models/**/*.json`; `git check-ignore -v` lo confirma). `git log --follow` sobre el path no devuelve nada — no hay commit, ni blame, ni diff histórico para auditar cambios pasados. El único rastro de metodología es el notebook Fase6 (tracked en git), que a su vez no documenta metodología para `w_iso` ni para `umbrales`.

**Contraste con CLAUDE.md:66** ("Fueron calibrados como punto de partida sobre el dataset disponible — no son valores universales, pero tampoco se tocan a mano: cualquier cambio requiere evidencia documentada"): la afirmación está **sobreestimada para 3 de 4 constantes**. Solo `vida_media_dias` tiene backing real (parcial, con las limitaciones de la tabla). `w_iso`, los `umbrales` 40/70/90 y el nivel del `regla_piso` no tienen backing empírico pese a la afirmación del documento. Además, al no estar versionado el archivo de config, tampoco existe hoy un mecanismo que haga cumplible la segunda mitad de esa frase ("cualquier cambio requiere evidencia documentada") — el único rastro auditable es el notebook, que en sí mismo carece de esa evidencia para 3 de las 4 constantes.

> **Conclusión: parcialmente real.** `vida_media_dias` tiene un estadístico real de partida (mediana de gap entre días activos) con selección final cualitativa sobre 2 usuarios; `w_iso`, el nivel de `regla_piso` y los `umbrales` 40/70/90 son valores elegidos a mano, con racionalización cualitativa post-hoc pero sin sweep/CV/análisis de distribución que los respalde — la afirmación de CLAUDE.md de que están "calibrados... sobre el dataset disponible" no se sostiene para esos tres.

## Limitaciones de esta auditoría

- No se ejecutó `scripts/run_regression_test.py` (el mecanismo que el propio repo define para detectar drift offline/online) — la equivalencia numérica end-to-end entre acumulador incremental y pipeline batch de entrenamiento no fue verificada por ejecución, solo por lectura de código.
- No se corrió el pipeline completo (agente → API → Redis) durante esta auditoría; las conclusiones sobre coherencia de contrato de evento (sección 2) se basan en lectura estática de diffs de git, no en una corrida real.
- Freshness de artefactos se estableció solo por mtime de filesystem — ninguno está versionado en git, así que no hay forma de auditar su historial de cambios más allá de re-ejecutar los notebooks.
- Dos hallazgos quedan marcados como "a verificar con el autor", no como bugs confirmados: `lstm_threshold.pkl` sin consumidor aparente, y si el leakage de fiteo de scalers (anterior al split train/test) tuvo impacto medible en las métricas de Fase4/Fase5.
