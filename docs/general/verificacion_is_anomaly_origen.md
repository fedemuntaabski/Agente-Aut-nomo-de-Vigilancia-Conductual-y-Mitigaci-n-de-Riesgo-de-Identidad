# Verificación: origen de `is_anomaly` en `isoforest_test_results.parquet`

## Pregunta

`docs/general/diagnostico_rms_personal_risk.md` (sección 3) usa la columna `is_anomaly` de `scripts/models/isoforest_test_results.parquet` como proxy de "días normales" para medir el sesgo del percentil RMS del baseline personal. Antes de confiar en ese análisis o rehacerlo, hacía falta confirmar: ¿`is_anomaly` es una etiqueta de verdad de campo (ground truth, independiente de cualquier modelo) o una predicción derivada del propio IsoForest? Si es lo segundo, ¿hay fuga entre ese test set offline y el mecanismo Welford online de `personal_baseline`?

## Hallazgo 1 — `is_anomaly` es predicción del modelo, no ground truth

`scripts/Fase4_forest.ipynb`, celda 4 (código):

```python
# decision_function: score continuo (más negativo = más anómalo)
# predict: -1 (anómalo) o 1 (normal), según el umbral de 'contamination'

anomaly_scores = model.decision_function(X_test)
predictions = model.predict(X_test)

results = df_sorted.loc[test_mask, ['uid', 'date']].copy()
results['anomaly_score'] = anomaly_scores
results['is_anomaly'] = predictions == -1
```

Celda 9 la persiste: `results.to_parquet(MODEL_DIR / 'isoforest_test_results.parquet', index=False)`.

Es decir: `is_anomaly = predictions == -1`, donde `predictions = model.predict(X_test)` — la salida binaria del propio `IsolationForest` entrenado (`contamination=0.02`). Consistente con CLAUDE.md: "no existe dataset etiquetado" (línea 94 del glosario), por eso ambos modelos son no supervisados.

## Hallazgo 2 — split temporal genuino, sin leakage dentro de Fase4

`scripts/Fase4_forest.ipynb`, celda 2:

```python
# Importante: split temporal, no aleatorio (como definimos en la charla de Fase 1),
# para evitar que el modelo "vea" comportamiento futuro del mismo usuario durante el entrenamiento.

df_sorted = df.sort_values('date').reset_index(drop=True)
split_date = df_sorted['date'].quantile(0.8)  # 80% train, 20% test por fecha

train_mask = df_sorted['date'] <= split_date
test_mask = ~train_mask
```

El modelo (celda 3, `IsolationForest(n_estimators=200, contamination=0.02, random_state=42, ...)`) se fitea solo sobre `X_train`. `is_anomaly` (celda 4) se calcula solo sobre `X_test` — filas posteriores a `split_date`, que el modelo nunca vio en entrenamiento. Holdout real, no leakage dentro del propio notebook.

Confirma además la afirmación de CLAUDE.md sobre `metricas_modelo` ("IsoForest = tasa de anomalías en test, `is_anomaly.mean()`, Fase4 celda 9") — la celda 9 es el `.to_parquet(...)`, el cómputo en sí vive en la celda 4, sin discrepancia de fondo.

## Hallazgo 3 — CLUE-LDS no tiene ninguna etiqueta de verdad de campo

`docs/data/arquitectura_data.md` §2.2: `data/clue.json` es el dataset real CLUE-LDS, seudonimizado (corrección 2026-10-17: no es sintético), con esquema `type`, `time`, `uid`, `id`, `uidType`, `params` — sin ningún campo de label. Confirmado también leyendo las celdas de `scripts/Fase1_analisis.ipynb`: columnas usadas son `type`, `uidType`, `uid`, `time`, `location_countryName`, `role`, `params_user`, `isLocalIP`, `location_city`/`location_countryCode` — ninguna es una etiqueta ground-truth.

La única etiqueta ground-truth que existió en el repo es el dataset legado LANL (`data/sessions_features.csv`, con label redteam, 253 sesiones anómalas sobre 7.6M). `docs/data/arquitectura_data.md` §2.1 confirma que está desconectado: "Ningún archivo de `scripts/` referencia estos tres paths — son un artefacto de una iteración anterior del proyecto, no forman parte del pipeline `Fase1`–`Fase6` vigente."

**Conclusión de este punto**: no existe una etiqueta más "limpia" para reemplazar `is_anomaly` — no hay alternativa disponible en este proyecto.

## Hallazgo 4 — sin fuga entre el test parquet offline y el Welford online de `personal_baseline`

Dos caminos totalmente separados:

- **Offline (Path A)**: `isoforest_test_results.parquet` solo lo lee `api/app/scoring/metricas_service.py::calcular_metrica_iso()` — usado exclusivamente para la comparación de métricas de RF-21 (hot-swap de modelos). Nada que ver con scoring en vivo.
- **Online (Path B)**: `api/app/scoring/isoforest_service.py` calcula `is_anomaly` por evento en vivo (`artifacts.isolation_forest.predict(scaled_vector)[0] == -1`). `api/app/scoring/personal_baseline_service.py::update_personal_baseline()` usa ese booleano solo como gate de congelamiento del Welford (`if is_anomaly_iso or is_anomaly_lstm_user: return state`).

Único elemento compartido entre ambos caminos: el mismo objeto de modelo entrenado (`isolation_forest.joblib`), aplicado a conjuntos de filas completamente distintos y no solapados (test histórico post-`split_date` vs. eventos en vivo). El adapter que podría cerrar un loop de feedback (`eventos_crudos` → reentrenamiento vía `export_clue_combinado.py`) **no está implementado** — confirmado en CLAUDE.md ("No implementado en esta entrega: adapter que alimente Fase1-Fase6 con estas filas"). No hay fuga directa ni indirecta hoy.

## Evaluación: impacto sobre `diagnostico_rms_personal_risk.md` §3

**El análisis de la sesión anterior es válido tal cual está — no lo debilita ni lo invalida, y no hace falta rehacerlo con otra etiqueta.**

Esa sección ya calificó la columna correctamente, cita textual (línea 81-83 de ese doc): *"cruzado con `scripts/models/isoforest_test_results.parquet` (12235 filas con etiqueta `is_anomaly` **real del modelo**)"*. El propio doc nunca la trató como ground truth independiente — la usó como proxy de "lo que el modelo de producción vigente llama normal", que es exactamente lo que es, y es el mejor proxy disponible dado que (Hallazgo 3) no existe ninguna etiqueta de verdad de campo en CLUE-LDS. El holdout temporal (Hallazgo 2) y la ausencia de fuga con `personal_baseline` (Hallazgo 4) refuerzan que ese proxy no está contaminado por el propio mecanismo que se estaba auditando.

No se re-ejecuta el análisis de impacto — queda fuera de alcance de esta verificación, según lo pedido.
