# 06 · Reentrenamiento y pipeline offline

Generado 2026-10-21, solo lectura (nada ejecutado; cifras de outputs guardados en `.ipynb` y archivos en disco). `scripts/` y `api/` desde la raíz del repo. Celdas citadas como `índice (id)`. «NO ENCONTRADO» donde falta. El E90 no está en el repo; los claims se contrastan con el código.

---

## 1. Pipeline offline Fase 1–6

**DuckDB: ningún notebook lo usa** (0 coincidencias en los 12). Solo `scripts/extract_user_events.py:16,35`.

| Notebook | Qué hace | Entradas | Salidas | Parámetros clave |
|---|---|---|---|---|
| `Fase1_analisis` | Perfilado línea a línea del CLUE: tipos, `uidType`, eventos y entropía por usuario | `data/clue_combinado.json` (celda 1) | `data/user_profile_entropy.csv` (celda 18 `deca6ed8`) | `STEP=33`; corte servicio `500_000` (22 `ff19df88`); baja actividad `20` (23 `7269890d`). 50.522.931 eventos (4); 920 usuarios (15) |
| `Fase2_limpieza` | Clasifica cada uid y escribe parquets | json + csv de Fase1 | `data/processed/clean_{valid,low_activity,service_account,anonymous_ip}_NNN.parquet` | Umbrales celda 0 `6c0321be`; `classify_user` celda 2 `90d42cbd`; `CHUNK_SIZE=500_000` (4) |
| `Fase3_engineering` | Features de ambos modelos | `clean_valid_*`, `clean_low_activity_*` | `data/feature/{type_encoding.pkl, lstm_sequences.npy, sequence_uid_map.pkl, scaler_lstm.pkl, isoforest_features.parquet, scaler_isoforest.pkl}` (v2: + `sequence_end_time.npy`, `lstm_split_seq.npy`) | `SEQUENCE_LENGTH=50` sin solape (7 `47c008bc`); 169.737×50×8 y 61.283×10; 44 tipos |
| `Fase4_forest` | IsolationForest, split temporal | `isoforest_features.parquet` | `scripts/models/isolation_forest.joblib` (7), `isoforest_test_results.parquet` (9) | ver §2 |
| `Fase5_autoencoders` | LSTM autoencoder | `lstm_sequences.npy`, `sequence_uid_map.pkl`, `scaler_lstm.pkl`, `type_encoding.pkl` | `lstm_autoencoder.keras`, `lstm_threshold.pkl`, `lstm_split_users.pkl` (solo v1), `lstm_test_results.parquet` (13) | ver §2–3 |
| `Fase6_score_hibrido` | Percentiles, combinación, decay, umbrales, dataset final | modelos, `data/feature`, csv, `reports/auditoria_pre_score_hibrido/02_cobertura_cruzada/tabla_cobertura.csv` (37) | `data/processed/score_hibrido/{isoforest_risk_full,lstm_risk_full,score_hibrido_final}.parquet`, `models/score_hibrido/config_score_hibrido.json` (35 `a4ba4b06`) | `W_ISO=0.5` (19); `VIDA_MEDIA_DIAS=3.0` (30); `LSTM_USER_PERCENTIL_PISO=95.0` (13); piso en «alto» |

### 1.1 Filtros de usuarios

| Regla | Código | Resultado |
|---|---|---|
| Cuentas de servicio: >500.000 eventos (estricto) | Fase1 celda 22; Fase2 celdas 0 y 2 | 12 usuarios; 41.879.451 filas |
| Baja actividad: <20 eventos | Fase2 celda 2 | 617 usuarios (67,1 %, Fase1 celda 23) |
| **Válidos: 20 a 500.000 inclusive** | Fase2 celda 2, rama `else` | 291 usuarios; 8.494.589 filas, 17 archivos (celda 5) |
| Usuarios por IP | Fase2 celda 3 `314b8193` (`uid_type == 'ipaddress'` → `anonymous_ip`), antes de la regla de volumen | 145.891 filas; 4.469 uids de IP (Auditoria2 celda 3) |
| Descartados | Fase2 celda 4 (`unclassified`: `continue`) | total = suma de categorías (celda 6) |

### 1.2 Auditorías

| Auditoría | Qué hace | Bloqueante |
|---|---|---|
| 1 | 57 usuarios `valid` sin secuencia LSTM (todos <50 eventos); asserts 291/234/57 (celdas 3,5,6) | No |
| **2** | Cruce de cobertura ISO vs LSTM; asserts ambos=234, solo_iso=57, solo_lstm=0 (celda 8); genera `tabla_cobertura.csv` | **Sí: Fase6 celda 37 lo lee** (sin él, `FileNotFoundError`) |
| 3 | Normalización percentil (Spearman ±1,0); tolerancia umbral LSTM 20 % (celda 5) | No |
| 4 | Brecha train/val loss, bootstrap de 300 (seeds 123 y 7) | No |
| 5 | Muestra cualitativa (`SEED=55`, 10 extremos + 18 de banda p90–p95) | No |
| 6 | Baseline z-score `Z_THRESHOLD=2.5`: 35 anomalías vs 97 de IsoForest, Jaccard 0,361 | No |

- Única relación proceso←auditoría: Auditoria2→Fase6 (`docs/scripts/arquitectura_scripts.md:132,147`).
- **«Las dos auditorías de consistencia»: NO ENCONTRADO como término.** Candidatas más cercanas: Auditoria1 y 2 (únicas con asserts duros de conteo). Inferencia, no figura en ningún doc.
- Fase6 celda 37 hoy solo imprime `AVISO` si los conteos no coinciden; `docs/scripts/arquitectura_scripts.md:129,132` (que habla de `assert` duro) está desactualizado.
- **El scheduler nunca corre auditorías** (`_NOTEBOOKS_ORDEN` = Fase1–6, `api/app/scoring/reentrenamiento_scheduler.py:46-53`). Fase6 sobrevive porque `tabla_cobertura.csv` ya está en disco; `reports/*` y `/data/` están en `.gitignore` (líneas 75 y 65): en un clon limpio Fase6 fallaría.
- Salidas de Auditoria3/4 son de una corrida anterior de Fase5 (Auditoria4 usa `0.1474 / 0.0753`, «epoch 20»; Auditoria3 umbral 0,1145; Fase5 vigente: umbral 0,1368).

---

## 2. Partición

**IsolationForest — corte temporal** (`Fase4_forest.ipynb` celda 2 `382e0c07`):
```python
split_date = df_sorted['date'].quantile(0.8)
train_mask = df_sorted['date'] <= split_date
```
El corte 2021-08-02 es el percentil 80 de `date`; primer día de test 2021-08-03. Output guardado: Train 49048 / Test 12235. Constante `CORTE_TEMPORAL="2021-08-02"` en `scripts/_score_common.py` y `metricas_service.py:39`; Fase3 celda 11 (`761762b6`) lo fuerza en v2 con `assert`.

**LSTM — por usuario, semilla fija** (`Fase5_autoencoders.ipynb` celda 3 `32e02528`, rama v1 vigente):
```python
unique_users = np.unique(sequence_uid_map)
np.random.seed(42)
np.random.shuffle(unique_users)
n_train = int(n_users * 0.70); n_val = int(n_users * 0.15)
```
Output: 163 / 35 / 36 usuarios; secuencias 111.742 / 20.741 / 37.254. La rama v2 (`if V2:`) usa split temporal por secuencia (`lstm_split_seq.npy`, Fase3 celda 8 `b4dde309`); el scheduler no fija `PFI_FEATURE_SET` (`_score_common.py`, default `"v1"`), así que corre v1.

---

## 3. Hiperparámetros

| Parámetro | Valor | Dónde | Output guardado |
|---|---|---|---|
| IsoForest | `n_estimators=200`, `contamination=0.02`, `random_state=42`, `max_samples='auto'`, `n_jobs=-1` | Fase4 celda 3 `b8605801` | train 981/49.048 (2,00 %); test 97/12.235 |
| LSTM embedding / `SEQ_LEN` | 8 / 50 | Fase5 celda 4 `2c450f44` | `type_embedding` 352 params |
| LSTM capas | encoder 64→32 (`LATENT_DIM`), decoder 32→64 | Fase5 celda 4 | enc1 20.480, enc2 12.416, salida 975 |
| Parámetros | **67.375**, todos entrenables | Fase5 celda 4 | confirmado `docs/e75/x5_cifras_restantes.md:87` |
| Optimizador/pérdida | Adam / MSE | Fase5 celda 4 | |
| Lote, épocas, paciencia | 128, 60, 8 (early stopping manual) | Fase5 celda 6 `f8cb5fee` | |
| Parada | corta en época **22**; mejor época **14**, val_loss **0,0805** | Fase5 celda 6 | «Early stopping en epoch 22. Mejor val_loss: 0.0805» |
| Umbral | p95 del error de train = 0,1368 | Fase5 celda 9 `d299d036` | 1487/37.254 (3,99 %) anómalos en test |
| Semilla | 42 (v1) | Fase5 celda 0 | |

---

## 4. Planificador (`api/app/scoring/reentrenamiento_scheduler.py`, 329 líneas)

| Elemento | Detalle |
|---|---|
| Loop | `loop_reentrenamiento_periodico` `:316-329`: `_tick()` y después `asyncio.sleep(300)`; `except Exception` amplio evita que muera la Task |
| Intervalo | `INTERVALO_CHEQUEO_SEGUNDOS = 300` `:37` (fijo) |
| `_tick` | `:291-313`: si `reentrenamiento_automatico` es falso no hace nada; si no, `debe_reentrenar` → `correr_reentrenamiento("scheduler-automatico", …)` |
| `debe_reentrenar` | `:222-233`: automático **y** ventana **y** período vencido |
| Ventana | `_dentro_de_ventana` `:188-198`; `None` no restringe; cruza medianoche; bordes inclusivos; `"HH:MM-HH:MM"` |
| Período | `_periodo_vencido` `:212-219`: tabla vacía = vencido; `_a_naive_local` `:201-209` |
| `periodo_dias` | `schemas.py:251` sin rango; validación real `config_store.py:59-61` (default 30, min 1, max **365**), `_validate_periodo_reentrenamiento` `:215-220`; `routes.py:510-512` → HTTP 400; prueba `test_config_atomicidad.py:107` |
| Exportación | paso 1: `export_clue_combinado.py` (ver §4.1) |
| Orden de comandos | `construir_comandos_pipeline` `:236-261`: export → `jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=-1` Fase1…6 → `export_train_references.py` |
| Ejecución | `ejecutar_pipeline_reentrenamiento` `:264-288`: `create_subprocess_exec` secuencial; corta en el primer `returncode != 0`; `CancelledError` mata el proceso |
| Timeout | default `4*3600=14400` s `:39`; env `SCORING_REENTRENAMIENTO_TIMEOUT_SEC` en `_timeout_pipeline` `:42-44`; `asyncio.wait_for` solo sobre el pipeline `:151`. **`comparar_y_promover` queda fuera** `:171` |
| Respaldo | `ARCHIVOS_RESPALDO` `:61-79` (17 rutas: modelos, escaladores, encoding, config, ambas referencias, parquets/CSV de score_hibrido); `respaldar_artefactos` `:86-101` borra `scripts/models_backup/` y copia a `<timestamp>/`; solo el último |
| Restauración | `restaurar_artefactos` `:104-114`: copia de vuelta y **borra** los que el pipeline creó y no existían |
| `correr_reentrenamiento` | `:117-185`: 1) respaldo; 2) cuenta `eventos_crudos`; 3) **inserta fila en `historial_reentrenamientos` antes del pipeline** (`variacion_metrica="pipeline en curso — …"`, `:134-142`); 4) pipeline con timeout; 5) si ok → `comparar_y_promover(id, respaldo)` `:171`; 6) `finally`: promovió → borra respaldo `:181-182`; si no → restaura `:184` |
| Fallos | `_registrar_fallo` `:144-146` → `"fallido: <motivo>"`: timeout `:154`, excepción `:157`, paso `:160`, excepción en comparación `:173` |
| Hot-swap | `artifacts.py:124-136`: `_build_artifacts()` construye en locales y reasigna `_artifacts` de una vez (atómico por GIL); si falla, el global queda intacto; sin lock |
| One-shot | `scripts/run_reentrenamiento_task.py` (146 líneas): un tick; si promovió, `POST` a `SCORING_RELOAD_URL` (`:69,72-97`, default `http://127.0.0.1:8001/admin/reload-artifacts`, con `SCORING_ADMIN_KEY`); fallo del POST = `WARNING`. Existe porque el hot-swap in-process moriría con el proceso (`:9-20`) |
| Desactivado en nube | `SCORING_DISABLE_SCHEDULER` leído en `api/app/scoring/main.py:94-99`; **se fija en `infra/user_data.sh.tftpl:110`** (`=1`; comentario `:106-109`: el pipeline no está en la EC2); prueba `test_deploy_flags.py:61,67` |

### 4.1 Exportación de eventos crudos (`scripts/export_clue_combinado.py`)

Copia `data/clue.json` byte a byte (`:148-153`) y agrega los `payload` de `eventos_crudos`; valida total de líneas (`:225-228`) y muestra de campos (`:180-205`). `motivo_exclusion` (`:77-89`) excluye:

| Línea | Regla |
|---|---|
| 81-82 | `time <= FIN_CLUE_LDS` (`"2022-09-29T23:59:59Z"`, `:65`): replay de CLUE-LDS |
| 83-84 | uid con prefijo `test-` / `smoketest-` (`:66`) |
| 85-86 | uid solo numérico (el `$UID` de Git Bash) |
| 87-88 | `UIDS_EXCLUIDOS` `:67-74`: `agentid-verify-uid`, `ensayo-pep`, `demo-pfi`, `usuario-normal-demo`, `demo-conexion-red`, `demo-canal-no-monitoreado` |

Prueba: `api/tests/test_export_clue_filtro.py` (11 casos). `export_train_references.py` (52 líneas): escribe `iso_train_reference.pkl` (`date <= quantile(0.8)`, `:29-35`) y `lstm_user_mean_error_train_reference.pkl` (`split=="train"`, `:38-46`); no escribe `config_score_hibrido.json` (es de Fase6).

---

## 5. Criterio de promoción (`api/app/scoring/metricas_service.py`, 148 líneas)

```python
MARGEN_AUC = 0.02; MARGEN_FPR = 0.01                      # :45-46
PRIMARIOS = ("S2_k2", "S2_k5", "S2_k10", "S3")            # :41, solo pais == "sin_pais" :73
def decidir(...):  # :85-92  — promueve si
   auc_media_cand >= auc_media_vig - 0.02  and  fpr_alto_cand <= fpr_alto_vig + 0.01
```

| Aspecto | Detalle |
|---|---|
| Métrica | `metricas_benchmark` `:65-82`: AUC de `hibrido_decay` por escenario contra negativos DEV (`world_id == -1`, víctimas); `auc_media`; `fpr_alto` = % de negativos con nivel `alto`/`critico` (`:42`); `n_neg`, `n_victimas`. Bordes inclusivos |
| Datos | solo DEV; HOLDOUT nunca entra. Requiere `data/benchmark/ampliado/{mundos,escenarios}.parquet` |
| Corte temporal | `precondicion` `:50-62`: lee `candidato/scripts/models/isoforest_test_results.parquet`, toma el `date` mínimo y exige `PRIMER_DIA_TEST = "2021-08-03"` `:40` |
| Fail-safes | faltan parquets `:52-54`; falta parquet de test `:55-57`; corte distinto `:59-61`; precondición lanza `:104-106`; puntuado falla `:112-119`. `evaluar_gate` nunca lanza (`:95-123`); motivo prefijado `"no promueve (fail-safe): "` `:120-121` |
| Puntuado | subproceso `python scripts/benchmark/puntuar.py --run ampliado --artifacts-dir <dir> --tag gate_candidato\|gate_vigente` (`:108-111`), mismo ejecutor que el pipeline; escribe `scores_<tag>.parquet` (`puntuar.py:382`) |
| Promoción | `comparar_y_promover` `:126-148`: si pasa → `reload_artifacts()` `:133` |
| `metricas_modelo` | `write_metrica_modelo` (`history_store.py:428-469`): `modelo='benchmark_dev'` (`:47`), `metrica_valor`=AUC media, `cantidad_muestras`=`n_neg`, `es_vigente`, `rol` candidato/vigente, `metricas` JSONB, `motivo`. Con puntuado: `marcar_metrica_no_vigente` + 2 filas (`es_vigente` = el que queda cargado, `:137-142`). Fail-safe: 1 fila del candidato con métricas NULL y `es_vigente=False` (`:143-144`) |
| `historial_reentrenamientos` | `update_variacion_metrica(id, "<motivo> [gate N s]")` `:145-147` (UPDATE de la fila creada al inicio) |

**Criterio anterior** (tasa de anomalías ISO / error LSTM con `nuevo <= vigente`): **no está en código ejecutable** (grep de `tasa_anomal`, `error_medio` en `api/app` y `scripts/*.py`). Solo queda mencionado en el docstring `metricas_service.py:4-7` y en `sql/010_…sql` (filas `'iso'`/`'lstm'` quedan como historial). Las filas pueden seguir en la base; no se consultó. Según `CLAUDE.md`, la tabla tiene 8 filas viejas y ninguna `benchmark_dev`: **el gate nuevo nunca registró una evaluación**, y la promoción con un modelo genuinamente nuevo sigue sin ejercitarse.

Pruebas (conteo estático, sin correr pytest): `test_gate_promocion.py` 12 funciones = **13 casos** (`parametrize` en `:125`); cubren fail-safes (`:73,80,86,94,102`) y borde (`:69`). Otros: `test_reentrenamiento_backup.py` 12/13, `test_reentrenamiento_scheduler_decision.py` 11/23, `test_reload_artifacts_endpoint.py` 4/4, `test_rf22_log_reentrenamiento_y_lecturas.py` 7/10, `test_deploy_flags.py` 4/8.

---

## 6. Verificación contra el E90

| Claim | Veredicto | Evidencia |
|---|---|---|
| Redis: 16 tipos en 8 funciones; dedup 6 h; sesión 8 h; caché IAM 30 min (1 si falla); notificación 10 min | TTL: coincide. «16 tipos»: difiere (18 patrones; 16 según cómo se cuente). «8 funciones»: NO ENCONTRADO como lista | `Estudio/05_estado_y_persistencia.md` §1.6 |
| Postgres: 7 tablas, RLS en 6, falta en `historial_scores`; SHA-256 con hash anterior del mismo usuario | Coincide | `05` §2–3 |
| IsoForest 200 árboles, contaminación 0,02 | Coincide | Fase4 celda 3 |
| Corte 2/8/2021 | Coincide (percentil 80 de `date`; primer día test 03/08) | Fase4 celda 2; `metricas_service.py:39-40` |
| **49.048 train** | Coincide | Fase4 celda 2 |
| **12.236 test** | **Difiere en el output guardado (12.235)**; 12.236 es el parquet vigente del 02/09 (incluye una fila de `agentid-verify-uid`) | Fase4 celda 2; `docs/analysis/sesion_s6b_verificacion_20261008.md:34`; `docs/e75/x5_cifras_restantes.md:79-85` |
| LSTM capas 64 y 32, embedding 8, 67.375 parámetros | Coincide | Fase5 celda 4 |
| Adam, lote 128, early stopping | Coincide (early stopping manual, paciencia 8, máx. 60 épocas) | Fase5 celda 6 |
| **Época 22, val loss 0,0805** | **Difiere**: 22 es donde corta; la mejor es la 14 con 0,0805. Además `x5_cifras_restantes.md:79-87` dice que ambas cifras son de la corrida del 17/07 y las del modelo vigente del 02/09 figuran «no disponible» | Fase5 celda 6 |
| Split 70/15/15 por usuario, semilla fija | Coincide para v1 (semilla 42; 163/35/36 usuarios). Existe rama v2 temporal, no activa por defecto | Fase5 celda 3 |
| Secuencias train | Output guardado 111.742; en disco 111.743 (diferencia de 1) | Fase5 celda 3 |
| Exclusión >500.000 y usuarios por IP; válidos 20–500.000 | Coincide (12 cuentas de servicio; 291 válidos) | Fase2 celdas 2–3 |
| Periodicidad 1–365 días | Coincide | `config_store.py:60-61` |
| Timeout 4 h por defecto, `SCORING_REENTRENAMIENTO_TIMEOUT_SEC` | Coincide | `reentrenamiento_scheduler.py:39-44` |
| Promoción: AUC medio S2 k=2,5,10 y S3 sin país ≥ vigente−0,02 y FPR alto ≤ vigente+0,01, DEV, sin HOLDOUT | Coincide | `metricas_service.py:41,45-46,73,85-92` |
| 13 pruebas automatizadas | Coincide si se cuentan **casos** (12 funciones → 13 casos) | `test_gate_promocion.py:125` |
| Planificador desactivado en la nube | Coincide; se configura en `infra/user_data.sh.tftpl:110` | `main.py:94-99` |
| Anomalías IsoForest en test | Output guardado de Fase4: 97 (0,79 %); los docs y el set vigente en disco: 99 (0,81 %). El output del notebook es de otra corrida; la causa exacta del 97→99 no está documentada (probable: fila extra y re-entrenamiento del 02/09, inferencia) | Fase4 celda 4; `sesion_higiene_pipeline_20261006.md:229` |

---

## 7. Flujo de reentrenamiento con ramas de rechazo

```mermaid
flowchart TD
  T[loop cada 300 s] --> A{reentrenamiento_automatico?}
  A -- no --> T
  A -- si --> V{ventana horaria y periodo vencido?}
  V -- no --> T
  V -- si --> B[respaldar 17 artefactos]
  B --> H[INSERT historial_reentrenamientos<br/>pipeline en curso]
  H --> P[export_clue_combinado, Fase1..6, export_train_references<br/>timeout 4 h]
  P -- timeout --> F1[fallido: tiempo maximo]
  P -- excepcion --> F2[fallido: excepcion]
  P -- paso con returncode distinto de 0 --> F3[fallido: paso]
  F1 --> R[restaurar respaldo<br/>borra lo creado]
  F2 --> R
  F3 --> R
  P -- ok --> G[comparar_y_promover]
  G -- excepcion --> F4[fallido: excepcion en comparacion] --> R
  G --> C{precondicion: faltan mundos/escenarios,<br/>falta parquet test, corte distinto de 2021-08-03,<br/>puntuado falla?}
  C -- si --> N[no promueve fail-safe<br/>1 fila candidato en metricas_modelo] --> R
  C -- no --> D{AUC cand >= vig - 0.02<br/>y FPR cand <= vig + 0.01?}
  D -- no --> N2[rechazo<br/>2 filas metricas_modelo, vigente es_vigente] --> R
  D -- si --> W[reload_artifacts hot-swap<br/>2 filas, candidato es_vigente]
  W --> X[borrar respaldo]
  R --> U[UPDATE variacion_metrica]
  X --> U
```

Salvedad: una excepción dentro de `comparar_y_promover` deja según `CLAUDE.md` la fila en «pipeline en curso»; el código muestra `_registrar_fallo` en `:173` para ese caso — contrastar antes de afirmarlo en la defensa.

---

## 8. Ocho preguntas probables del jurado

1. **¿Por qué corte temporal en IsoForest y partición por usuario en el LSTM?** IsoForest trabaja sobre agregados usuario-día: split por fecha (percentil 80 → 2021-08-02) evita ver el futuro (Fase4 celda 2). El LSTM usa secuencias de 50 eventos; se parte por usuario con semilla 42 para que ningún usuario esté en train y test (Fase5 celda 3). Ojo: el LSTM es in-sample para parte de las víctimas HOLDOUT (CLAUDE.md).
2. **¿Cómo sabe que el modelo nuevo no es peor?** Gate de no inferioridad sobre benchmark DEV: AUC media ≥ vigente−0,02 y FPR alto ≤ vigente+0,01 (`metricas_service.py:85-92`). Márgenes sin calibración propia (`:43-44`). Honestidad: nunca se ejercitó con un modelo genuinamente nuevo.
3. **¿Qué pasa si el pipeline falla a mitad?** Respaldo de 17 artefactos antes; sin promoción se restaura y se borra lo creado; la fila queda como `fallido: …` (`reentrenamiento_scheduler.py:104-114,144-160,184`).
4. **¿Se reinicia la API para usar el modelo nuevo?** No: `reload_artifacts()` reasigna `_artifacts` atómicamente (`artifacts.py:124-136`); si el script corre aparte, `POST /admin/reload-artifacts` (`run_reentrenamiento_task.py:72-97`).
5. **¿Qué impide entrenar con datos de prueba/demo?** `motivo_exclusion` filtra replays de CLUE, `test-`/`smoketest-`, uids numéricos y demos (`export_clue_combinado.py:77-89`).
6. **¿El reentrenamiento corre en AWS?** No: `SCORING_DISABLE_SCHEDULER=1` en `infra/user_data.sh.tftpl:110`; la EC2 no tiene el pipeline de notebooks. Es manual/local.
7. **¿Por qué el LSTM dice «época 22» y val 0,0805?** Cortó en la 22 por early stopping (paciencia 8); mejor época 14 (Fase5 celda 6). Cifras de la corrida del 17/07; las del set vigente del 02/09 no se commitearon (`x5_cifras_restantes.md:79-87`).
8. **¿Hay cobertura de pruebas sobre esto?** Sí: gate 12 funciones/13 casos, backup 13, decisión del scheduler 23, flags de despliegue 8. El camino real Fase1–6 → promoción no tiene prueba automática (requiere artefactos y ~2 h).

---

## 9. Discrepancias de este documento

D1 época 22 vs 14 · D2 12.236 vs 12.235 · D3 111.743 vs 111.742 · D4 97 vs 99 anomalías · D5 rama v2 existente · D6 «dos auditorías» no existe como término · D7 `assert` de Fase6 desactualizado en `docs/scripts/arquitectura_scripts.md` · D8 `docs/general/mapa_dependencias_notebooks_orden_ejecucion.md` no está en el repo (solo en memoria) · D9 salidas de Auditoria3/4 de corrida anterior · «13 pruebas» = casos, no funciones.
