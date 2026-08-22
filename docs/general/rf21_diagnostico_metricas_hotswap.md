# RF-21 — diagnóstico de métricas comparables y hot-swap de artifacts.py

Sesión read-only, sin código ni notebooks tocados. Continúa el diagnóstico
previo (`docs/general/diagnostico_rf19_20_21_reentrenamiento_automatico.md`),
que había dejado dos puntos sin verificar línea por línea: si
`load_artifacts()` construye el objeto nuevo antes de asignarlo, y qué
métrica usar para comparar modelo nuevo vs. vigente. Ambos se cierran acá.

## 1. Métricas que se calculan hoy

### Fase4_forest.ipynb (IsolationForest, 10 celdas de código)

| Celda | Qué calcula | Destino |
|---|---|---|
| 4 | `anomaly_score`/`is_anomaly` por fila, set de test (`model.decision_function(X_test)`, `model.predict(X_test)`) | Persiste — ver Fase4 celda 9 |
| 4 | Tasa de anomalías en test (`results['is_anomaly'].mean()`) | Solo `print`, descartada |
| 7 | — | `joblib.dump(model, MODEL_DIR / 'isolation_forest.joblib')` (modelo, no métrica) |
| 8 | Tasa de anomalías train vs. test, lado a lado (`train_predictions`, recalcula `results['is_anomaly']`) | Solo `print`. `train_scores`/`train_predictions` mueren con el kernel — no existe archivo equivalente en disco |
| 9 | — | `results.to_parquet(MODEL_DIR / 'isoforest_test_results.parquet', index=False)` |

No hay accuracy/precision/recall/AUC en ningún lado del notebook — no se
usan labels de verdad (no supervisado, sin dataset etiquetado, coherente
con la filosofía del proyecto).

### Fase5_autoencoders.ipynb (LSTM autoencoder, 17 celdas de código)

| Celda | Qué calcula | Destino |
|---|---|---|
| 6 | Loss/val_loss por época (MSE) | Solo `print` + listas Python `history_loss`/`history_val_loss`, graficadas inline en celda 7 (no guardadas a disco), mueren con el kernel |
| 8 | `reconstruction_error` por secuencia, test (`np.mean(np.square(Y_test - Y_pred_test), axis=(1,2))`), min/mean/max | Solo `print`. Array nunca escrito a archivo |
| 9 | `reconstruction_error_train`, `threshold = np.percentile(reconstruction_error_train, 95)`, `is_anomaly_test` | `threshold` se persiste (celda 11). `reconstruction_error_train`/`is_anomaly_test` solo `print`, nunca guardados |
| 11 | — | `autoencoder.save(.../lstm_autoencoder.keras')`, `pickle.dump(threshold, ...)`, `pickle.dump({'train','val','test'}, ...)` (split de usuarios) |
| 12 | Top-10 errores + tabla de percentiles (90/95/99/99.5/99.9/100) | Solo `print` |

**Ningún array de error por secuencia se persiste en Fase5** — a
diferencia de Fase4, no existe un DataFrame por-fila guardado. Fase6 no
reutiliza este cálculo: recarga el modelo y el `threshold` desde disco y
**recalcula `reconstruction_error` desde cero** (líneas ~251, ~447-451 de
`Fase6_score_hibrido.ipynb`).

## 2. Candidata para "modelo nuevo iguala/mejora al vigente"

No hay ganador claro. Dos candidatas razonables, **ninguna con evidencia
empírica propia todavía** (mismo criterio de transparencia que el resto
de constantes de negocio del proyecto):

- **Reconstruction error medio en test (Fase5, celda 8)**: error/pérdida
  sobre un set de test separado del de entrenamiento — la señal más
  limpia para detectar overfitting o degradación real de un modelo entre
  versiones. Contra: hoy se pierde por completo, no hay ningún archivo
  del que leerla (ver sección 3).
- **Tasa de anomalías en test (Fase4)**: `is_anomaly.mean()` sobre
  `isoforest_test_results.parquet`, que sí existe en disco hoy. Contra:
  es una métrica de conteo, dependiente del umbral de contaminación
  configurado del IsolationForest — no es una pérdida, menos directa
  para decir "el modelo mejoró" en términos de ajuste al dato.

Ninguna de las dos tiene contraparte de train persistida, así que ninguna
permite hoy medir el gap train/test (señal clásica de overfitting) sin
una celda nueva. Elegir entre ambas — o usar las dos, una por modelo — es
decisión del autor, no algo que se pueda resolver solo con lo que hay en
el repo hoy.

## 3. Artefactos existentes reutilizables sin tocar el notebook

**`scripts/models/isoforest_test_results.parquet`** (Fase4, celda 9) —
confirmado en disco:

```
columnas: ['uid', 'date', 'anomaly_score', 'is_anomaly']
dtypes: uid=str, date=date, anomaly_score=float64, is_anomaly=bool
shape: (12235, 4)
```

De acá se puede derivar `is_anomaly.mean()` (≈0.79% en la corrida actual)
y `anomaly_score.mean()`/`.median()` **sin tocar el notebook** — ya lo
hacen `Auditoria3_normalizacion_scores.ipynb` y
`Auditoria6_baseline_zscore.ipynb` (`pd.read_parquet(...)` directo). Lo
que **no** se puede derivar de este archivo: no tiene filas de train, así
que el train/test gap de Fase4 celda 8 requeriría una celda nueva que
persista también el resultado de train.

**Fase5: no existe ningún archivo equivalente.** Ni parquet, ni csv, ni
`.npy` con `reconstruction_error` por secuencia ni agregado — confirmado
por grep de `to_parquet|to_csv|to_json|.npy|pickle.dump|joblib.dump|.save(`
en las 6 fases: Fase5 solo escribe el modelo, el `threshold` escalar y el
split de usuarios. **Se necesita obligatoriamente una celda nueva en
Fase5** (persistir el array completo, o al menos un agregado
mean/median/percentiles de test) antes de que RF-21 tenga algo del lado
LSTM de qué leer sin recalcular.

## 4. Persistencia: tabla nueva vs. extender `historial_reentrenamientos`

Sin decidir — evaluación de trade-offs para que elija el autor.

**Schema actual de `historial_reentrenamientos`**
(`api/app/scoring/sql/003_create_historial_reentrenamientos.sql`):
```sql
id                BIGSERIAL PRIMARY KEY,
fecha             DATE NOT NULL,
cantidad_eventos  INTEGER NOT NULL,
variacion_metrica TEXT NOT NULL,   -- texto libre, ej. "AUC 0.91 -> 0.93"
actor             TEXT,
created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
```
`variacion_metrica` hoy se llena de dos formas: texto libre arbitrario
del admin vía `POST /config/reentrenamiento-log`, o un placeholder fijo
hardcodeado que escribe el scheduler automático
(`reentrenamiento_scheduler.py`: `"no capturada — ver hallazgo RF-21 en
el diagnostico previo, Fase4/5 no persisten metricas todavia"`). Ninguna
corrida real escribió todavía un número ahí.

- **Extender `historial_reentrenamientos`** con columnas numéricas
  nuevas. Pro: un solo lugar, sin migración de tabla nueva. Contra: mezcla
  dos conceptos distintos — "quedó registrado que un reentrenamiento
  ocurrió" (RF-22, ya en uso con texto libre) vs. "métricas comparables
  programáticamente" (RF-21). Cambiar el tipo/uso de `variacion_metrica`
  rompe el contrato de las filas ya insertadas (incluida al menos una fila
  real de la validación de RF-20, con el placeholder fijo).
- **Tabla nueva** (versión de modelo + métrica + fecha, mismo patrón
  sin políticas RLS que `historial_reentrenamientos`/`drift_alerts`).
  Pro: no toca el contrato ya en uso de RF-22, permite columnas numéricas
  separadas por modelo (iso/lstm) y por fase (test/train si se agrega
  luego), versionable. Contra: una tabla más, y obliga a definir qué
  identifica una "versión" de modelo — hoy ese concepto **no existe en
  ningún lado**: ni en `artifacts.py`, ni en ningún archivo de
  `scripts/models/` (son solo pesos/scalers/config, sin hash ni tag de
  versión).

Grep de `version|metric` sobre todo `api/app/scoring/sql/*.sql`: no hay
ninguna tabla hoy con un patrón "versión de modelo + métrica" ya armado
para copiar. Cualquiera de las dos opciones es trabajo net-new en ese
sentido.

## 5. Hot-swap de `artifacts.py` — CONFIRMADO

Estaba marcado "no verificado línea por línea" en el diagnóstico previo.
Verificado ahora, código completo de `load_artifacts()`
(`artifacts.py:64-110`):

```python
def load_artifacts() -> Artifacts:
    global _artifacts
    if _artifacts is not None:
        return _artifacts

    isolation_forest = joblib.load(...)
    scaler_isoforest = ...
    lstm_autoencoder = audit_common.load_autoencoder()
    lstm_get_target = audit_common.build_get_target(lstm_autoencoder)
    scaler_lstm = ...
    type_encoding = ...
    lstm_threshold = ...
    config = ...
    iso_train_reference = ...
    lstm_user_mean_error_train_reference = ...

    _artifacts = Artifacts(
        isolation_forest=isolation_forest,
        ...
        lstm_user_mean_error_train_reference=lstm_user_mean_error_train_reference,
    )
    return _artifacts
```

Todos los campos se construyen en variables **locales**; recién la última
línea arma un `Artifacts(...)` nuevo completo y lo asigna a `_artifacts`.
**No hay ningún camino de código que mute un `Artifacts` existente campo
por campo.**

Confirmado además, revisando `hybrid_service.py`, `isoforest_service.py`
y `lstm_service.py`: ninguno cachea campos individuales de `Artifacts` por
fuera del objeto — los tres reciben `Artifacts` como parámetro, fresco en
cada llamada, vía `get_artifacts()` invocado en `routes.py` (líneas 112,
128, 267, 445) y `notifications.py:154`. No hay ningún caché paralelo que
pudiera quedar desincronizado de `_artifacts`.

**Conclusión: la reasignación atómica de `_artifacts = nuevo_artifacts`
(aprovechando el GIL de CPython) es segura con el código actual.** El
punto pendiente del diagnóstico anterior queda cerrado.

Nota aparte, no bloqueante pero relevante para implementar: el guard
actual `if _artifacts is not None: return _artifacts` (líneas 68-69) hace
que hoy `load_artifacts()` sea no-op en cualquier llamada después de la
primera — para un hot-swap real hace falta tocar ese guard (o separar en
una función distinta tipo `reload_artifacts()`), no alcanza con confiar
solo en que la construcción es atómica.

Confirmado también (grep repetido, mismo resultado que el diagnóstico
previo): único `asyncio.create_task` en todo `api/` es el del scheduler
de RF-20 (`main.py:84`); cero `APScheduler`/`BackgroundTasks`/`cron`.
Sigue sin haber ningún lock (`threading.Lock`/`asyncio.Lock`) en `api/`
— la única concurrencia protegida hoy es el WATCH/MULTI/EXEC de Redis,
que no aplica a `artifacts.py`.

## 6. ¿Se puede diseñar/implementar RF-21 sin correr Fase1-6 real?

Parcial. Se puede diseñar y programar completo — esquema de tabla,
endpoint de comparación, lógica de umbral de promoción, mecanismo de
hot-swap de `artifacts.py` — sin una corrida real, porque son piezas de
infraestructura independientes del valor numérico concreto de la métrica.

Lo que **no** se puede validar sin al menos una corrida real de Fase1-6
sobre `clue_combinado.json`: hoy no existe ningún "modelo nuevo" generado
(confirmado — Fase1-6 nunca corrió sobre ese dataset, ver
`docs/general/rf19_adapter_clue_combinado.md`). Cualquier prueba de
comparación tendría que usar datos sintéticos o comparar el modelo
vigente contra sí mismo — no ejerce el camino real (positivo: mejora real
detectada y promovida; negativo: degradación real detectada y
rechazada). Esa corrida real (minutos-horas de cómputo, sobreescribe
`scripts/models/*`) sigue siendo un paso manual pendiente, fuera de
alcance de esta sesión.

## Qué no se hizo (a propósito)

- No se propuso ni escribió ningún código de implementación.
- No se tocó ningún notebook.
- No se modificó ninguna tabla ni se corrió ningún reentrenamiento.
- No se decidió: qué métrica usar, ni tabla nueva vs. extender
  `historial_reentrenamientos`. Ambas quedan para que decida el autor en
  la sesión siguiente.
