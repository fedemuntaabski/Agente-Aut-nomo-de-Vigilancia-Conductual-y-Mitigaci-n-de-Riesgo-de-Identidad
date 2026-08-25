# RF-21 — Reporte de evidencia: corrida real Fase1-6 + Auditoria1-6 (2026-08-23)

Recolección de evidencia cruda, sin conclusión ni recomendación de promover/rechazar. Esa decisión queda para la sesión siguiente. Ninguna acción de escritura fue tomada durante esta sesión: no se llamó `comparar_y_promover()`, no se llamó `reload_artifacts()`, no se hizo commit, no se escribió en Postgres.

Contexto: autor corrió manualmente los 12 notebooks (orden documentado en `docs/general/mapa_dependencias_notebooks_orden_ejecucion.md`) sobre `data/clue_combinado.json`. Backup pre-corrida en `../backup_pre_reentrenamiento_20260823/` (ver `docs/general/rf21_prep_corrida_real_ejecutada.md`).

## 1. Outputs de notebook — 12/12 sin error

Escaneo de `cells[].outputs[]` de cada `.ipynb` buscando `output_type == "error"` y celdas `stream`/`stderr` con texto que matchee `Traceback|Error|Exception`. También se verificó que todas las celdas de código tengan `execution_count` no-nulo y secuencial (ninguna celda sin correr).

| Notebook | Celdas código | Errores | exec_count range | Celdas sin correr |
|---|---|---|---|---|
| Fase1_analisis.ipynb | 24 | 0 | 1-24 | 0 |
| Fase2_limpieza.ipynb | 7 | 0 | 1-7 | 0 |
| Fase3_engineering.ipynb | 15 | 0 | 1-15 | 0 |
| Fase4_forest.ipynb | 10 | 0 | 1-10 | 0 |
| Fase5_autoencoders.ipynb | 18 | 0 | 1-18 | 0 |
| Auditoria1_usuarios_faltantes.ipynb | 7 | 0 | 1-7 | 0 |
| Auditoria2_cobertura_cruzada.ipynb | 6 | 0 | 1-6 | 0 |
| Auditoria3_normalizacion_scores.ipynb | 6 | 0 | 1-6 | 0 |
| Auditoria4_train_val_loss.ipynb | 8 | 0 | 1-8 | 0 |
| Auditoria5_muestra_cualitativa.ipynb | 5 | 0 | 1-5 | 0 |
| Auditoria6_baseline_zscore.ipynb | 6 | 0 | 1-6 | 0 |
| Fase6_score_hibrido.ipynb | 25 | 0 | 1-25 | 0 |

Cero `output_type: "error"` en las 12. Cero coincidencias de `Traceback/Error/Exception` en outputs `stderr`. Las 12 corrieron limpias de punta a punta.

## 2. Artefactos vs. backup pre-corrida — 9 paths de `artifacts.py:34-44`

Comparación por tamaño+mtime y luego SHA256 completo (los primeros 16 hex mostrados) contra `../backup_pre_reentrenamiento_20260823/<mismo path relativo>`.

| Path | mtime nuevo | mtime backup | Tamaño nuevo | Tamaño backup | Regenerado (mtime) | Hash |
|---|---|---|---|---|---|---|
| scripts/models/isolation_forest.joblib | 2026-08-23 13:38:42 | 2026-08-02 14:23:06 | 1,841,848 | 1,841,848 | SI | **DIFFERENT** (469aa18e… vs 66ac5885…) |
| scripts/models/lstm_autoencoder.keras | 2026-08-23 13:59:13 | 2026-08-02 14:52:35 | 874,373 | 874,373 | SI | **DIFFERENT** (00cbef68… vs e846645e…) |
| scripts/models/lstm_threshold.pkl | 2026-08-23 13:59:13 | 2026-08-02 14:52:35 | 116 | 116 | SI | **DIFFERENT** (8bdb9dbd… vs 40969fe7…) |
| data/feature/scaler_isoforest.pkl | 2026-08-23 13:08:56 | 2026-08-02 14:22:01 | 858 | 858 | SI | IDENTICAL (95ee514e…) |
| data/feature/scaler_lstm.pkl | 2026-08-23 13:08:12 | 2026-08-02 14:21:17 | 641 | 641 | SI | IDENTICAL (72b20eab…) |
| data/feature/type_encoding.pkl | 2026-08-23 13:07:03 | 2026-08-02 14:20:09 | 943 | 943 | SI | IDENTICAL (c88416d5…) |
| models/score_hibrido/config_score_hibrido.json | 2026-08-23 14:04:58 | 2026-08-05 09:45:24 | 514 | 514 | SI | IDENTICAL (ddd6e60e…) |
| models/score_hibrido/iso_train_reference.pkl | 2026-07-17 15:53:26 | 2026-07-17 15:53:26 | 392,544 | 392,544 | **NO — mismo mtime exacto** | IDENTICAL (86e3c72a…) |
| models/score_hibrido/lstm_user_mean_error_train_reference.pkl | 2026-07-17 15:53:26 | 2026-07-17 15:53:26 | 1,454 | 1,454 | **NO — mismo mtime exacto** | IDENTICAL (def282fa…) |

**Nota**: tamaño idéntico en 7/9 archivos vs. backup es coincidencia de formato (joblib/keras/pkl tienen tamaño estable entre reentrenamientos con misma arquitectura/config) — el hash es el criterio real. 3 de los 9 artefactos (los dos modelos + el threshold LSTM) cambiaron de contenido de verdad. Los 4 archivos de features/config no cambiaron de contenido (esperado: scalers/encoding dependen del feature set, no del modelo entrenado; `config_score_hibrido.json` es constante de negocio fija, no tocada por el pipeline). Los 2 `*_train_reference.pkl` **no fueron regenerados en absoluto** por esta corrida — mismo mtime exacto (segundo a segundo) que el backup, no solo mismo hash. Ver sección 6.

## 3. Métricas crudas — nuevas vs. vigentes en Postgres

Cálculo directo sobre los parquets nuevos, mismas operaciones que `metricas_service.calcular_metrica_iso()` / `calcular_metrica_lstm()`:

```
scripts/models/isoforest_test_results.parquet
  columns: uid, date, anomaly_score, is_anomaly (bool)
  rows: 12235
  NaN en is_anomaly: 0
  is_anomaly.mean() = 0.007928075194115243

scripts/models/lstm_test_results.parquet
  columns: uid, reconstruction_error, is_anomaly
  rows: 37254
  NaN en reconstruction_error: 0
  reconstruction_error min=0.0011886558548974931  max=55.3850351677409
  reconstruction_error.mean() = 0.12484055207096778
```

Vigentes actuales en `metricas_modelo` (leído en vivo, `es_vigente=True`):

| id | modelo | metrica_valor (vigente) | cantidad_muestras | created_at (UTC) |
|---|---|---|---|---|
| 15 | iso | 0.00792807519411524 | 12235 | 2026-08-22 20:43:34 |
| 16 | lstm | 0.11553501607593 | 37254 | 2026-08-22 20:43:35 |

Comparación lado a lado (sin aplicar `round(...,6) <= round(...,6)` todavía — solo los números):

| modelo | nuevo | vigente | nuevo − vigente | cantidad_muestras nuevo vs. vigente |
|---|---|---|---|---|
| iso | 0.007928075194115243 | 0.00792807519411524 | ~1.7e-15 | 12235 vs. 12235 (igual) |
| lstm | 0.12484055207096778 | 0.11553501607593 | +0.00930553599503778 | 37254 vs. 37254 (igual) |

Nota: `cantidad_muestras` idéntico entre nuevo y vigente en ambos modelos, y el valor iso nuevo coincide con el vigente hasta ~15 decimales (diferencia de orden ULP). El vigente fue escrito 2026-08-22 20:43 UTC, ~17h antes del mtime de los parquets nuevos (2026-08-23 13:38/13:59 local). Ver sección 6.

## 4. Test de regresión — `scripts/run_regression_test.py`

Comando: `SCORING_API_KEY= SCORING_ADMIN_KEY= ./.venv/Scripts/python.exe scripts/run_regression_test.py` (`SCORING_FAKE_REDIS=1` interno, Postgres real no involucrado en este resultado — ver nota abajo). Duración total: 626.4s para el replay completo del historial de `big-maroon-lynx-radiocontroller` (59249/59249 eventos, 10.6 ms/evento).

**Resultado impreso por el script (texto exacto)**:

```
    ... big-maroon-lynx-radiocontroller evento 59249/59249 (elapsed=626.4s, 10.6 ms/evento)
[MISMATCH] big-maroon-lynx-radiocontroller 2022-09-29: esperado=30.194238 actual=49.632272 diff=19.438034 (tolerancia=0.5, ver docstring del modulo)

FALLO: 6 discrepancia(s) real(es) (cobertura parcial o convergencia de historial completo)
 - digital-harlequin-possum-procuratorfiscal 2020-05-15: esperado=97.198663 actual=95.104571 diff=2.094091
 - digital-harlequin-possum-procuratorfiscal 2020-05-19: esperado=96.917058 actual=92.935623 diff=3.981435
 - digital-harlequin-possum-procuratorfiscal 2020-05-20: esperado=97.007119 actual=92.378101 diff=4.629019
 - digital-harlequin-possum-procuratorfiscal 2020-05-22: esperado=96.700776 actual=90.826723 diff=5.874053
 - digital-harlequin-possum-procuratorfiscal 2020-09-08: esperado=98.742049 actual=97.725902 diff=1.016147
 - big-maroon-lynx-radiocontroller 2022-09-29: esperado=30.194238 actual=49.632272 diff=19.438034
```

6 discrepancias reales reportadas por el script, todas del tipo `[MISMATCH]` (no `[WARMUP]`), sobre 2 usuarios. No se compara aquí contra la lista de 6 discrepancias históricas conocidas previas (fuera de alcance de esta sección per instrucción) — dato crudo únicamente.

**Nota sobre Postgres durante este test**: el output completo (102 líneas) muestra, antes del resultado final, múltiples `RuntimeError: SUPABASE_DB_URL no configurada` al intentar `write_evento_crudo()` — el proceso de este script no tenía `SUPABASE_DB_URL` en su entorno (el script no llama `load_dotenv()`), así que cada intento de persistir `eventos_crudos` falló de forma best-effort (log-and-swallow, comportamiento de diseño documentado en `history_store.py` — no interrumpe `POST /eventos`). Esto no afecta el cálculo de `risk_score_hibrido` comparado arriba, que no depende de esa tabla.

**Anomalía de exit code**: la notificación de la tarea en background reportó `exit code 0`, pero el código fuente (`run_regression_test.py:242-246`) llama `sys.exit(1)` explícitamente cuando `all_errors` no está vacío, y el texto `FALLO: 6 discrepancia(s)...` sí se imprimió — indicando que esa rama se ejecutó. El texto impreso es la fuente de verdad del resultado (FALLO real), independientemente de la discrepancia en el código de salida reportado por el wrapper de background.

## 5. Estado Postgres (solo lectura)

**`metricas_modelo`** — todas las filas:

| id | modelo | metrica_valor | cantidad_muestras | es_vigente | created_at |
|---|---|---|---|---|---|
| 15 | iso | 0.00792807519411524 | 12235 | true | 2026-08-22 20:43:34.870828+00 |
| 16 | lstm | 0.11553501607593 | 37254 | true | 2026-08-22 20:43:35.241573+00 |

Solo 2 filas totales en la tabla (no las 4 que documenta `rf21_fix_ulp_comparacion.md` para ids 15-18 — los ids 17/18 rechazados de ese escenario de validación ya no están presentes, o nunca se persistieron en este entorno).

**`historial_reentrenamientos`** — últimas filas (única fila existente):

| id | fecha | actor | cantidad_eventos | variacion_metrica |
|---|---|---|---|---|
| 6 | 2026-08-22 | scheduler-automatico | 1 | `no capturada — ver hallazgo RF-21 en el diagnostico previo, Fase4/5 no persisten metricas todavia` (texto con artefacto de encoding, ver sección 6) |

**No hay ninguna fila nueva en `historial_reentrenamientos` correspondiente a la corrida manual de hoy** — esperado: el logging automático solo se dispara desde `reentrenamiento_scheduler.py` (path del scheduler), y la corrida de hoy fue manual vía Jupyter, fuera de ese flujo; tampoco se llamó `POST /config/reentrenamiento-log` manualmente.

## 6. Anomalías / hallazgos que llaman la atención

1. **`iso_train_reference.pkl` y `lstm_user_mean_error_train_reference.pkl` no se regeneraron** — mtime idéntico segundo a segundo al backup (2026-07-17 15:53:26), muy anterior incluso al resto de artefactos "viejos" del backup (02/05-ago). Estos dos no fueron tocados por la corrida de hoy ni por la corrida que generó el backup — quedan en un estado más antiguo que el resto del pipeline. Si `Fase6_score_hibrido.ipynb` los debería regenerar y no lo hizo, o si se generan por un script aparte (`export_train_references.py`, mencionado en prereqs de `run_regression_test.py`) que no corrió hoy, queda para confirmar en la sesión de decisión.

2. **Métrica iso nueva vs. vigente casi idéntica (diff ~1e-15) con `cantidad_muestras` exactamente igual (12235)** para una corrida que en teoría entrenó sobre datos nuevos (`clue_combinado.json` vs. lo que generó la fila vigente el 2026-08-22). Coincidencia exacta de tamaño de muestra + coincidencia casi exacta de métrica amerita confirmar en la sesión de decisión si el vigente id=15 ya reflejaba una corrida sobre el mismo dataset combinado (no un baseline realmente distinto), antes de interpretar esto como "el modelo iso no cambió su comportamiento".

3. **Métrica lstm nueva es peor que la vigente en términos absolutos** (0.1248 vs. 0.1155, reconstruction error más alto = +0.0093) — dato crudo, sin aplicar criterio de promoción todavía.

4. **`historial_reentrenamientos` tiene una sola fila total (id=6)**, con `variacion_metrica` mostrando un carácter de reemplazo (`�`) donde debería ir un guion/em-dash — artefacto de encoding (probablemente el texto se escribió con un encoding distinto a UTF-8 en algún punto). No afecta la evidencia numérica pero es cosmético a corregir.

5. **`metricas_modelo` tiene solo 2 filas (ids 15/16)**, no las 4 (ids 15-18) que documenta `docs/general/rf21_fix_ulp_comparacion.md`. Los ids 17/18 (rechazados del escenario 3 de esa sesión) no están en este entorno — puede ser un entorno Postgres distinto al de esa sesión de validación, o esas filas fueron limpiadas en algún momento. Confirmar antes de asumir continuidad de ids entre sesiones.

6. No se detectó ningún NaN en ninguna columna calculada (`is_anomaly`, `reconstruction_error`).

7. No se detectó ningún archivo de 0 bytes entre los 9 artefactos.

8. Test de regresión (sección 4) dio **FALLO real: 6 discrepancias `[MISMATCH]`** sobre 2 usuarios (`digital-harlequin-possum-procuratorfiscal` x5, `big-maroon-lynx-radiocontroller` x1), diffs entre 1.02 y 19.44 puntos de score — primera vez que este test corre contra modelos genuinamente reentrenados (antes siempre corría contra los modelos originales de `clue.json`). Ver sección 4 para el detalle y la anomalía de exit-code asociada.

9. `reconstruction_error` nuevo tiene rango `[0.00119, 55.39]` — el máximo (55.39) es un valor alto en términos absolutos; no hay un rango "esperado" documentado para esta columna en `CLAUDE.md` con el que contrastarlo (a diferencia de risk_score que sí tiene `[0,100]` documentado). Fase6 no expuso ningún `risk_score` fuera de notebook para verificar contra `[0,100]` en esta pasada — no se encontró un artefacto de salida de Fase6 con scores finales evaluables fuera de los notebooks mismos.
