# Dataset CLUE-LDS y métricas del modelo — PFI75

Rama `analysis/dataset-metricas-pfi75`, solo lectura. Único código nuevo: `scripts/analysis/metricas_sin_etiquetas.py`.
Convención: **[V]** verificado (leído en repo/artefactos o ejecutado), **[I]** inferido.
Celdas = índice 0-based de celdas de código del notebook (`scripts/`).

## Resumen ejecutivo

- No hay etiquetas de anomalía para CLUE-LDS **[V]**. Las "253 sesiones etiquetadas" son del dataset LANL legado, no de CLUE-LDS.
- Por eso **precision, recall, F1, ROC-AUC, FPR y matriz de confusión no son calculables**, ni con ni sin reentrenar. Lo que sí se mide: tasas de anomalía, distribuciones, acuerdo entre modelos y niveles del híbrido (sección 4).
- Licencia y cita de CLUE-LDS **no están en el repo** **[V]**; hay que obtenerlas de Zenodo/paper (sección 5). No se inventa DOI ni licencia.

## 1. Uso del dataset

Fuente: `data/clue_combinado.json` (JSON por línea; mismo tamaño en bytes que `data/clue.json`, 14.862.210.499) — Fase1 [1], Fase2 [0]. **[V]**

| Etapa | Qué | Cifra | Cita |
|---|---|---|---|
| Dataset completo | eventos | 50.522.931 | Fase1 [4] |
| | uids `uidType=='name'` | 920 | Fase1 [15] |
| | rango temporal (sobre muestra) | 2017-07-07 08:57:57 a 2022-09-29 08:19:10 UTC | Fase1 [9] |
| Muestra EDA | 1 de cada 33 líneas (`STEP=33`) | 1.530.998 filas, 382 uids | Fase1 [2] |
| Limpieza | `valid` | 8.494.589 eventos, 291 uids, 17 parquets | Fase2 [5],[6] |
| | `low_activity` (<20 ev.) | 3.000 eventos, 617 uids | Fase2 [2],[5] |
| | `service_account` (>500.000 ev.) | 41.879.451 eventos, 12 uids | Fase2 [2],[5] |
| | `anonymous_ip` (`uidType=='ipaddress'`) | 145.891 eventos | Fase2 [5] |

**Filtros de limpieza (Fase2 [2]-[4])** **[V]**: no se descartan eventos por contenido; se clasifica por uid. Solo se descartan eventos con `time` no parseable o `unclassified`: el total final coincide con el original (0 descartados). `clean_record` ([3]): rol faltante → `'unknown'`, `location` → `location_country`, `params` → `params_json`.

**Sesiones y días** **[V]**: no hay sesiones. Eventos ordenados por `['uid','time']` (Fase3 [2]).
- LSTM: ventana de `SEQUENCE_LENGTH=50` eventos consecutivos por uid, paso 50 (sin solape); uid con <50 eventos no genera secuencia (Fase3 [7]).
- IsoForest: "día" = `df['time'].dt.date` (UTC), agrupado por `(uid, date)` (Fase3 [10]). Base: `valid` + `low_activity` = 8.497.589 eventos (Fase3 [9]).

**Features IsolationForest** (8, 61.283 filas uid-día, `StandardScaler`; Fase3 [10],[11]) **[V]**:
`n_events` (eventos del día), `n_distinct_types`, `n_distinct_countries`, `n_file_events` (`file_accessed`/`file_written`/`file_created`), `n_login_events` (`login_attempt`/`login_successful`/`login_failed`), `avg_hour`, `off_hours_ratio` (hora <7 o >20), `type_entropy` (Shannon base 2 de la distribución de tipos del día).

**Features LSTM** (secuencia 50×8; 169.737 secuencias, 234 uids; Fase3 [4]-[8]) **[V]**:
`type_encoded` (índice, 44 tipos), `hour_sin`/`hour_cos` (hora/24), `dow_sin`/`dow_cos` (día de semana/7), `time_delta_sec` (seg. desde evento previo del uid, `fillna(0)`), `country_changed`, `type_changed`. Los 57 uids `valid` restantes no llegan a 50 eventos.

**Partición** **[V]**:
- IsoForest (Fase4 [2]): **temporal**, `split_date` = cuantil 0,8 de `date` = 2021-08-02. Train 49.048, test 12.235 filas.
- LSTM (Fase5 [3]): **por uid**, seed 42, 70/15/15. Usuarios 163/35/36; secuencias 111.742/20.741/37.254.
- Los splits difieren entre modelos; el híbrido de test solo tiene 15 uids en común (sección 4).

**Hiperparámetros** **[V]**:
- IsoForest (Fase4 [3]): `n_estimators=200, max_samples='auto', contamination=0.02, random_state=42`.
- LSTM (Fase5 [4],[6],[9]): `EMBEDDING_DIM=8`, `LATENT_DIM=32`; encoder LSTM(64)→LSTM(32), decoder RepeatVector(50)→LSTM(32)→LSTM(64)→TimeDistributed(Dense(15)); MSE, adam, 67.375 params; `EPOCHS=60`, `BATCH_SIZE=128`, `PATIENCE=8` (early stop época 22, mejor `val_loss=0.0805`); umbral = p95 del error en train = 0,1368.
- Híbrido (Fase6 [19],[30],[35], `models/score_hibrido/config_score_hibrido.json`): `w_iso=0.5`, `vida_media_dias=3.0`, umbrales bajo [0,40) / medio [40,70) / alto [70,90) / crítico [90,100.0001), `regla_piso` (nivel mínimo `alto` si `is_anomaly_iso` o `is_anomaly_lstm_user`), `lstm_agregacion="mean_error_percentil_usuario"`, `is_anomaly_lstm_user` = percentil >95 sobre 163 usuarios de train.

## 2. Origen de las "253 sesiones etiquetadas"

- **[V]** Fuente primaria: `data/summary_of_work.md:58-60` — "Anomalous sessions (label=1) 253" de 7.614.573 sesiones (0,003 %). Encabezado: "LANL UEBA Feature Engineering Pipeline", 2026-04-26. La etiqueta es **nativa de LANL**: sale de las ventanas red team (`raw/redteam.txt.gz`, 104 usuarios, 749 eventos) cruzadas por `(src_user, src_computer)`.
- **[V]** `docs/data/arquitectura_data.md:58` lo repite bajo "LANL — legado", y dice que `sessions_features.*` no lo consume ningún script de Fase1–6. Esos archivos **no existen en disco**: las etiquetas no son verificables localmente.
- **[V]** `docs/general/verificacion_is_anomaly_origen.md:50,80`: única etiqueta ground truth que existió fue la de LANL; CLUE-LDS no tiene campo de label.
- **[V]** `data/clue.json`: sondeo de las primeras ~200 KB (771 líneas); claves solo `type, time, params, uid, id, uidType`. Los 14,8 GB completos no se escanearon. Parquets `clean_*` e `isoforest_features.parquet`: sin columna de label.
- **[V]** `is_anomaly` en `isoforest_test_results.parquet` / `lstm_test_results.parquet` es **predicción del modelo**, no etiqueta.
- **[V]** `scripts/simulator.py`, `demo_exfil.py`, `caso_*.py`: grep por label/ground truth/etiqueta sin coincidencias → no emiten manifiesto de etiquetas.
- Conclusión: no hay evidencia de etiquetas CLUE-LDS (ni nativas, ni inyectadas, ni por regla). Las 253 son de otro dataset y otra unidad (sesión usuario-equipo, no uid-día).

## 3. Reconciliación de cifras

| Cifra | Qué es | Fuente | Nota |
|---|---|---|---|
| 50.522.931 (~50 M) | líneas del dataset **completo** CLUE-LDS | Fase1 [4]; `diagnostico_rf19_20_21_reentrenamiento_automatico.md:334` | **[V]** |
| 8.494.589 (~8,49 M) / 291 uids | eventos y uids de `clean_valid_*` (categoría `valid`, 20 ≤ eventos ≤ 500.000) | Fase2 [5]; suma de `num_rows` de los 17 parquets; `lstm_chunk1_timing_20260927.md:19` | **[V]**. Es 16,8 % del total |
| 7.614.573 (~7,6 M) | **sesiones LANL**, no eventos CLUE | `data/summary_of_work.md:58-60` | **[V]**. No tiene relación con CLUE-LDS |
| 908 uids / 61.283 filas | uids y filas uid-día de `isoforest_features.parquet` (291 valid + 617 low_activity) | Fase6 [4]; `data/feature/isoforest_features.parquet` | **[V]** |
| 234 / 57 | de los 291 `valid`: con ≥1 secuencia LSTM / sin ninguna (<50 eventos) | Fase3 [8] | **[V]** |
| "291" (otro sentido) | `diagnostico_decisiones_hybrid_service_20260826.md:50` usa "291 de 908" para uids con `total_events ≥ 20` | | **[V]** coincide numéricamente con `valid`, pero se define por umbral de eventos |
| 50522931 en `historial_reentrenamientos` id=14 | `cantidad_eventos` cargado a mano (2026-08-23) | `diagnostico_estado_real_20260825.md:91,106` | **[V]** que el doc lo trata como "no creíble"; **[I]** que coincide con el conteo de líneas de `clue.json`, es decir que se tipeó el total del dataset, no los eventos en `eventos_crudos` |

Resumen: 50,5 M = dataset completo (incluye service accounts 41,9 M); 8,49 M = subconjunto `valid`; 7,6 M = LANL (otra fuente). No son contradicciones sino tres universos distintos mezclados en la documentación.

## 4. Métricas

### 4.1 Calculadas hoy en notebooks **[V]**
- Fase4 [4],[8]: tasa de anomalías test 97/12.235 (0,79 %) y train 981/49.048 (2,00 %).
- Fase5 [6],[8],[9],[12]: loss/val_loss por época; error de reconstrucción (media test 0,1248; máx 55,385; p99,9 28,51); umbral p95 train 0,1368; anomalías test 1.487/37.254 (3,99 %).
- Fase6 [6],[7],[11],[13],[32],[34]: error medio por split; tasa LSTM 6.520/169.737 (3,84 %); `lstm_risk_user`; 10/234 usuarios `is_anomaly_lstm_user`; cuantiles del híbrido (p50 41,57; p90 61,63; p95 70,20; p99 82,55); niveles con/sin piso.
- Fase6 CSV: `sweep_w_iso.csv`, `resumen_metodos_combinacion.csv`, `gap_calibracion.csv`, `resumen_normalizacion_full.csv`.
- Auditoria3 (Spearman raw vs percentil; riesgo medio anómalos vs normales), Auditoria4 (MSE recalculado, bootstrap IC95), Auditoria6 (baseline z-score 2,5σ; solapamiento con IsoForest, Jaccard — única comparación entre modelos, basada en solapamiento, no en etiquetas).
- Ninguna es precision/recall/AUC.

### 4.2 Persistidas en `metricas_modelo` **[V]**
Una escalar por modelo (`api/app/scoring/metricas_service.py`, `sql/006_create_metricas_modelo.sql`): IsoForest = `is_anomaly.mean()` sobre `isoforest_test_results.parquet`; LSTM = `reconstruction_error.mean()` sobre `lstm_test_results.parquet`. Regla de promoción `nuevo <= vigente` redondeado a 6 decimales. Son métricas de **estabilidad**, no de calidad de detección.

### 4.3 Precision/recall/F1/ROC-AUC/FPR/confusión: no calculables **[V]**
Falta ground truth por `(uid, día)` (IsoForest/híbrido) y por secuencia (LSTM). No existe: CLUE-LDS no lo trae, las 253 son LANL con archivos ausentes y otra unidad, y los scripts de demo no emiten labels. Habría que (a) conseguir etiquetas externas para CLUE-LDS, (b) inyectar ataques con manifiesto y re-medir (no se hizo), o (c) rehacer el pipeline sobre LANL (implica reentrenar). Cualquier número P/R/F1 presentado hoy sería inventado.

### 4.4 Resultados de `scripts/analysis/metricas_sin_etiquetas.py` (ejecutado) **[V]**
Solo lectura de `scripts/models/*test_results.parquet`, `lstm_threshold.pkl` y `models/score_hibrido/*`. Reproduce las tasas de los notebooks (0,79 % y 3,99 %).

| Modelo | n | Anomalías | Distribución |
|---|---|---|---|
| IsoForest test (uid-día, 261 uids) | 12.235 | 97 (0,79 %) | `anomaly_score` media 0,1714, p50 0,1824, p95 0,2269; medio anómalos −0,0648 vs normales 0,1733 |
| LSTM test (secuencias, 36 uids) | 37.254 | 1.487 (3,99 %) | error media 0,1248, p50 0,0027, p95 0,1229, p99 0,2823, máx 55,385 |

Híbrido pre-decay, sobre los **15 uids presentes en ambos splits de test** (1.615 uid-días; `lstm_risk_user` por usuario, sin decay):
- `risk_iso` media 43,8 (p95 82,8); `lstm_risk_user` media 40,0 (máx 85,3); `hibrido` media 41,9 (p95 63,0; máx 81,1).
- Niveles sin piso: bajo 730 / medio 864 / alto 21 / crítico 0. Con piso: 730 / 857 / 28 / 0. Ningún uid con `is_anomaly_lstm_user`.
- Acuerdo IF vs LSTM por uid (test): 26 uids con anomalía IF, 34 LSTM, 6 en ambos, Jaccard 0,111.

Salvedades **[V]**: splits distintos (temporal vs por uid) → intersección de solo 15 uids, el híbrido de test es una muestra pequeña y no el híbrido completo de Fase6 (908 uids; `data/processed/score_hibrido/` está vacío en disco). El acuerdo es indicativo, no una métrica de calidad. No se aplicó decay temporal (el parquet LSTM no tiene fecha).

## 5. Licencia y cita de CLUE-LDS

**[V]** No hay evidencia en el repo:
- `README.md:423-425`: "No se encontró un archivo de licencia en la raíz del repositorio".
- `CLAUDE.md:155`: "Origen y licencia de los datos no confirmados".
- `docs/data/arquitectura_data.md:134`: sin licencia ni atribución explícita para `clue.json`; línea 64 lo describe como dataset **sintético** con usuarios generados proceduralmente.
- Sin `LICENSE` en raíz ni en `data/`; grep de zenodo/doi/CC-BY/citation sin resultados relativos a CLUE-LDS (dos docs que aparecieron en el grep, `docs/analisis-integracion-iam.md` y `docs/auditoria-github-actions.md`, no se abrieron).

**Pendiente (fuera del repo):** tomar de la página de Zenodo del dataset el título, autores, año, DOI y licencia exactos, y citarlos tal cual. No se cita de memoria para evitar un DOI/licencia incorrectos.

## 6. Verificado vs inferido

**Verificado**: cifras y celdas de la sección 1; ausencia de labels en CLUE-LDS (hasta donde se sondeó); origen LANL de las 253; reconciliación de cifras; métricas existentes y persistidas; resultados de la sección 4.4; ausencia de licencia/cita en repo.
**Inferido**: que el 50.522.931 de `historial_reentrenamientos` id=14 sea el conteo de líneas del dataset; que ausencia de labels en el sondeo de 200 KB aplique al archivo completo (consistente con la doc, no escaneado entero).
