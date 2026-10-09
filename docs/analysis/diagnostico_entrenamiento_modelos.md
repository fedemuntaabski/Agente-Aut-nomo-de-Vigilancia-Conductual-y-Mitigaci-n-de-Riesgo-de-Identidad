# Diagnóstico del entrenamiento de IsolationForest y LSTM Autoencoder

**Fecha:** 2026-10-06 · **Rama:** `analysis/revision-entrenamiento-modelos` · **Tipo:** solo diagnóstico, de solo lectura

Este documento revisa desde cero cómo se entrenan los dos modelos del score híbrido (Fase1 a Fase6 en `scripts/`) y cómo se usan en la API. No se modificó ningún notebook, código, artefacto ni base de datos, y no se reentrenó nada. Las cifras salen de tres fuentes, y cada una se indica donde se usa:

- **Outputs commiteados de los notebooks** (se cita como "FaseN cK" = notebook N, celda K, contando desde 0).
- **Código** (se cita como `archivo:línea`).
- **Análisis ad-hoc livianos** corridos en esta sesión sobre los artefactos que hay hoy en disco (cada uno tardó menos de 2 minutos). Los scripts quedaron en el scratchpad de la sesión, fuera del repo. Se citan como "[ad-hoc]".

Aviso importante para leer las cifras: **los outputs commiteados de los notebooks y los artefactos en disco no salen de la misma corrida** (ver A.3). Cuando la diferencia importa, se aclara.

---

## 1. Resumen ejecutivo

1. **La arquitectura se puede defender (dos detectores no supervisados de granularidad distinta, más normalización por percentil y decay). Lo que hoy no se puede defender es la evaluación:** no hay ninguna medida de capacidad de detección. Las métricas de RF-21 no miden calidad, y los dos rechazos de promoción se decidieron por diferencias del tamaño del ruido de entrenamiento.
2. **El LSTM no hace lo que dice.** En el error de reconstrucción manda una feature casi constante, `country_changed`, que explica el 66,7% del error porque al escalarla un 1 se convierte en ~47. Permutar el orden de los 50 eventos casi no cambia el ranking de errores (Spearman 0,989). Su risk por usuario correlaciona −0,68 con el volumen de actividad. Hoy funciona más como "detector de cambio de país + usuario con poca actividad" que como detector de secuencias.
3. **El pipeline de reentrenamiento tiene una inconsistencia:** no regenera las distribuciones de referencia que convierten scores en percentiles (`export_train_references.py` no forma parte del pipeline). Además, los artefactos que hay en disco hoy son los del modelo **rechazado** el 02/09.
4. Lo más débil frente a un tribunal: no hay forma de demostrar que el sistema detecta algo. El propio dataset trae un método para hacerlo (simular *account hijacking* intercambiando usuarios) y no se usa.

---

## 2. Relevamiento por punto

### A. Inventario: qué produce qué, dónde se carga y qué versión hay hoy

**A.1 Producción de artefactos**

| Notebook / script | Artefacto | Celda |
|---|---|---|
| Fase1_analisis | `data/user_profile_entropy.csv` (perfil por uid: total, entropía, tipos) | Fase1 c18 |
| Fase2_limpieza | `data/processed/clean_{valid,low_activity,service_account,anonymous_ip}_NNN.parquet` | Fase2 c4 |
| Fase3_engineering | `data/feature/type_encoding.pkl` | Fase3 c6 |
| | `data/feature/lstm_sequences.npy`, `sequence_uid_map.pkl`, `scaler_lstm.pkl` | Fase3 c8 |
| | `data/feature/isoforest_features.parquet` (ya escalado), `scaler_isoforest.pkl` | Fase3 c11 |
| Fase4_forest | `scripts/models/isolation_forest.joblib` | Fase4 c7 |
| | `scripts/models/isoforest_test_results.parquet` (métrica RF-21 ISO) | Fase4 c9 |
| Fase5_autoencoders | `scripts/models/lstm_autoencoder.keras`, `lstm_threshold.pkl`, `lstm_split_users.pkl` | Fase5 c11 |
| | `scripts/models/lstm_test_results.parquet` (métrica RF-21 LSTM) | Fase5 c13 |
| Fase6_score_hibrido | `data/processed/score_hibrido/{isoforest,lstm}_risk_full.parquet`, `score_hibrido_final.*` | Fase6 c9, c35 |
| | `models/score_hibrido/config_score_hibrido.json` | Fase6 c35 |
| `scripts/export_train_references.py` (**fuera** del pipeline) | `models/score_hibrido/iso_train_reference.pkl`, `lstm_user_mean_error_train_reference.pkl` y **otra** versión de `config_score_hibrido.json` | `export_train_references.py:28-69` |

Hay dos productores de `config_score_hibrido.json` y escriben textos distintos en `regla_piso.condicion` (Fase6 c35 vs `export_train_references.py:58-63`). Los valores numéricos coinciden.

**A.2 Carga en producción.** `api/app/scoring/artifacts.py:35-109` carga los 9 artefactos al arrancar (`load_artifacts`) o en hot-swap (`reload_artifacts`, RF-21). Los usan `isoforest_service.py:76-89`, `lstm_service.py:51-79`, `explainability.py:35-52` y `hybrid_service.py`. `lstm_threshold.pkl` se carga pero no participa del cálculo (`artifacts.py:81-89`).

**A.3 Qué versión hay en disco hoy** (confirmado por hash MD5 y fechas):

- `scripts/models/*` (02/09, 11:13–11:32) **no coincide** con `scripts/models_backup_pre_corrida_20260901/*` (backup previo a esa corrida). Son los modelos del segundo intento de promoción real, que `comparar_y_promover()` **rechazó** (`docs/general/rf21_promocion_real_intento2_20260902.md` §5-7). Esa corrida es anterior al mecanismo de backup/restore del 28/09, así que nadie restauró los archivos.
- `data/feature/*` (scalers, encoding, secuencias) también es del 02/09, consistente con esos modelos.
- `models/score_hibrido/iso_train_reference.pkl` y `lstm_user_mean_error_train_reference.pkl` son del **28/08**, o sea de un modelo anterior. `config_score_hibrido.json` es del 02/09.
- Los notebooks commiteados (último commit de Fase6: `aac4eb8`, 25/08) muestran outputs de **otra** corrida. Fase1 c4 cuenta 50.522.931 líneas; la corrida del 02/09 tuvo 50.523.023.
- **No verificado:** qué artefactos sirve la API desplegada en EC2.

Consecuencia: si hoy se levanta una API local, carga un modelo que el propio sistema rechazó y lo normaliza contra referencias de otro modelo.

### B. Datos

**B.1 Etiquetas.** CLUE-LDS **no trae etiquetas ni ground truth**. La descripción oficial (Zenodo, DOI 10.5281/zenodo.7119953) dice que *"comprises only normal user behavior, but can be used to evaluate anomaly detection approaches by simulating account hijacking"*. Los autores publican una herramienta para encontrar usuarios similares e **intercambiar pares de usuarios** como forma de simular cambios de comportamiento. Hay un campo `role` (technical/management/…) en ~12% de los eventos (Fase1 c11), no usado. El dataset LANL con etiquetas red-team (`docs/data/arquitectura_data.md:54-58`) es de una iteración anterior y no se consume.

**B.2 CLUE-LDS es real, no sintético.** Son datos reales de la plataforma hBOX, seudonimizados (CLAUDE.md, `docs/data/arquitectura_data.md`). El docstring de `scripts/export_clue_combinado.py:2,13-16` lo llama "dataset sintético original", y eso es incorrecto.

**B.3 Splits.**

- **IsoForest:** split **temporal** por fecha. Corte = percentil 80 de `date` = 2021-08-02. Train 49.048 filas usuario-día, test 12.235 (Fase4 c2). Los mismos usuarios aparecen en train y en test, lo cual es correcto para un split temporal.
- **LSTM:** split **aleatorio por usuario**, 70/15/15 con `np.random.seed(42)` (Fase5 c3): 163/35/36 usuarios, 111.742/20.741/37.254 secuencias. **No es temporal.** Test son usuarios que el modelo nunca vio, en todo su período (2017-2022).
- Fase6 recalcula el mismo corte p80 para la referencia de ISO (Fase6 c4).

**B.4 Leakage.**

| Dónde | Qué | Impacto |
|---|---|---|
| Fase3 c11 | `scaler_isoforest` se ajusta sobre todas las filas (train+test) antes del split de Fase4 | **Nulo para IsoForest.** Un StandardScaler es una transformación afín por feature, y los cortes de IsolationForest se sortean uniformemente entre el mínimo y el máximo de cada feature: la estructura de aislamiento no cambia. [ad-hoc] Las medias solo-train difieren ≤11% de las totales (`n_file_events` 98,3 vs 88,6). Sí afecta los z-scores de la explicación XAI (`explainability.py`), poco. |
| Fase3 c8 | `scaler_lstm` se ajusta sobre todas las secuencias antes del split de Fase5 | Leve (media/desvío incluyen usuarios de val/test). No cuantificado. |
| Fase6 c13-c14 | `lstm_risk_user` = media del error de **todas** las secuencias del usuario (incluidas las posteriores a cada fecha) y se replica **constante** en cada día del usuario | **Alto para la calibración del híbrido.** El sweep de `w_iso`, la regla de piso y el overlay de umbrales se hicieron con una señal LSTM que "ve el futuro" y no varía en el tiempo. En producción el risk es la media acumulada hasta ese momento (`lstm_service.py:73`). |
| Fase6 c4 | Referencia de percentil ISO = `decision_function` sobre las mismas filas de train del modelo (in-sample) | Leve. Los scores in-sample son algo "más normales" que los de datos nuevos. |

**B.5 Mezcla `clue_combinado.json`.** `export_clue_combinado.py:113-128` concatena `clue.json` con `eventos_crudos`, sin dedup. Hoy en `isoforest_features.parquet` hay **una sola** fila usuario-día con fecha ≥2023, del uid `agentid-verify-uid`, que es un fixture de test [ad-hoc]. La parte "real" pesa estadísticamente cero y además incluye datos de pruebas. Detalles:

- Los eventos del agente tienen fecha 2026 y caen **siempre** en el test de IsoForest (posterior al corte), así que cambian la métrica RF-21 ISO sin pasar por train.
- Fase2 clasifica a un uid nuevo según su total en `user_profile_entropy.csv` (Fase2 c2-c3). Un uid de demo con <20 eventos queda como `low_activity` y entra solo a IsoForest. Con 20 a 500k eventos queda `valid` y solo entra al LSTM si junta ≥50 eventos.
- Los eventos del agente son telemetría de host traducida al vocabulario CLUE (ver E.3): no es la misma distribución.

### C. IsolationForest

**C.1 Features** (Fase3 c10, usuario × día calendario UTC): `n_events`, `n_distinct_types`, `n_distinct_countries`, `n_file_events` (solo `file_accessed/written/created`; deja afuera `file_updated`/`deleted`/`renamed`), `n_login_events`, `avg_hour`, `off_hours_ratio` (hora <7 o >20, **en UTC**), `type_entropy`. No hay justificación escrita por feature en el notebook.

- `n_distinct_countries` es casi constante: vale >1 en el 0,9% de los días [ad-hoc], porque la ubicación es nula en el 99,76% de los eventos (Fase1 c6).
- `n_events` tiene una cola extrema: mediana 28, p99 1.166, máximo 132.914 [ad-hoc]. No hay transformación log (para IsoForest es aceptable, porque es invariante a transformaciones monótonas por feature).

**C.2 Hiperparámetros** (Fase4 c3): `n_estimators=200`, `max_samples='auto'` (=256), `contamination=0.02` con el comentario "estimación inicial", `random_state=42`, `max_features` por defecto (1.0), `n_jobs=-1`. No hubo búsqueda ni validación de hiperparámetros.

**C.3 Del score crudo a 0-100.** `decision_function` → percentil empírico contra los `decision_function` de train, invertido para que más alto = más riesgo (`scripts/_score_common.py:31-38`, Fase6 c4, `isoforest_service.py:82-86`). Es rank-based, robusto a escala.

**C.4 De dónde sale el 2%.** Sale de `contamination=0.02`: sklearn fija `offset_` de modo que exactamente el 2% de **train** quede marcado. Verificado: train 2,00%, test 0,79% (Fase4 c8); [ad-hoc] sobre disco: 2,00% / 0,81%. No hay evidencia de que 2% sea la tasa real de días anómalos.

**C.5 ¿Tiene sentido usuario-día?** Para lo que mide (volumen, mezcla de tipos y horario de un día) sí. No ve el orden ni ráfagas intradía, y un evento aislado raro casi no mueve un agregado diario de un usuario activo. En producción se evalúa sobre el **agregado parcial** en cada evento (E.1), que es un régimen distinto del de entrenamiento.

### D. LSTM Autoencoder

**D.1 Arquitectura** (Fase5 c4):
- Entrada: `type_encoded` → `Embedding(44, 8)`, concatenado con 7 numéricas (15 dims por paso).
- Encoder `LSTM(64)` → `LSTM(32)` (latente 32) → `RepeatVector(50)`.
- Decoder `LSTM(32)` → `LSTM(64)` → `TimeDistributed(Dense(15))`.
- Pérdida: MSE.

**D.2 Objetivo de reconstrucción móvil** (Fase5 c5-c6). El target es la **salida del embedding entrenable** concatenada con las numéricas, y se recalcula en cada época. El modelo podría bajar la pérdida achicando el embedding (colapso). [ad-hoc] **No se observa colapso**: normas de fila del embedding entre 0,24 y 1,98, distancia media entre tipos 0,89. Pero el embedding aporta solo el **3%** del error total (D.6), así que la información de tipo pesa poco en el score.

**D.3 Secuencias** (Fase3 c7). El largo de 50 se eligió como "default razonable y documentable … ajustable según la validación", y esa validación nunca se hizo. La ventana es **sin solape** (paso = 50), aunque el comentario de la celda dice "sliding window". Las colas de <50 eventos de cada usuario se descartan. Los usuarios con <50 eventos en total no tienen secuencias: 57 de 291 `valid` (Fase6 c22), más los 617 `low_activity`, que nunca entran al LSTM.

**D.4 Escalado.** StandardScaler sobre las 8 features, incluida `type_encoded`. El escalado de esa columna después se invierte (Fase5 c2), así que es inocuo. [ad-hoc] `scaler_lstm.scale_`: `time_delta_sec` = 82.317 s (cola enorme sin log), **`country_changed` = 0,021** (media ≈ 0). Un cambio de país escalado vale ≈ (1−0)/0,021 ≈ **47**, y su error al cuadrado ≈ 2.200.

**D.5 Entrenamiento** (Fase5 c6): hasta 60 épocas, batch 128, early stopping manual con paciencia 8 sobre `val_loss`, restaurando los mejores pesos. `tf.random.set_seed(42)` y `np.random.seed(42)` (c0), sin `enable_op_determinism`. La pérdida de train (~0,15) es mayor que la de val (~0,08) en todas las épocas: el split por usuario pone usuarios con colas extremas en train.

**D.6 Qué mide realmente** [ad-hoc, 3.000 secuencias de test con el modelo en disco]:

| Componente del error de reconstrucción (agregado) | % |
|---|---|
| `country_changed` | **66,7** |
| `type_changed` | 17,1 |
| `time_delta_sec` | 4,2 |
| hora/día (sin/cos) | 8,9 |
| 8 dims del embedding de tipo | 3,0 |

- **Ablación de orden:** al permutar al azar los 50 pasos de cada secuencia, el error medio sube (0,092 → 0,117) pero el **ranking** de secuencias casi no cambia (Spearman 0,989; mediana idéntica). El orden temporal aporta poco a la capacidad de discriminar.
- Spearman entre error y cantidad de tipos distintos en la secuencia: 0,82.
- Esto explica los "top errores" de Fase5 c12/c16: errores 33-55 con `time_delta` normal son secuencias con un cambio de país.

**D.7 Del error al risk por usuario** (Fase6 c13, `lstm_service.py:69-79`): media de los errores de todas las secuencias del usuario → percentil contra la media de los 163 usuarios de train. Se descartó el máximo con un buen argumento (Fase6 c12: el máximo de N percentiles uniformes satura en 100).
- [ad-hoc] Correlación entre log(nº de secuencias del usuario) y `lstm_risk_user` = **−0,68**. Fase6 c13 ya reportaba −0,418 sin log. El risk LSTM está fuertemente confundido con cuánta actividad tiene el usuario.
- 52% de los usuarios tienen un error medio mayor que el umbral p95 por secuencia [ad-hoc] (cola muy pesada).

**D.8 De dónde sale el "5%".** `is_anomaly_lstm_user = lstm_risk_user > 95` (Fase6 c13, `lstm_service.py:20,79`): es el p95 del **ranking de usuarios** de train (≈ 8 de 163 usuarios de referencia), no el 5% de secuencias. Offline marca 10 de 234 usuarios. `lstm_threshold.pkl` (p95 por secuencia, Fase5 c9) quedó sin uso.

**D.9 ¿Hace falta que sea secuencial?** Con la evidencia de D.6 (orden casi irrelevante para el ranking, embedding 3%, error dominado por una feature binaria rara), **un modelo no secuencial sobre los mismos 50 eventos probablemente rankearía parecido**. No verificado entrenando una alternativa. Opción a evaluar: autoencoder denso / IsoForest sobre agregados de la ventana.

### E. Consistencia entrenamiento ↔ producción (training/serving skew)

**Coincide:** orden de columnas (`features.py:19-28` vs Fase3 c7/c11), mismos `scaler_*` y `type_encoding` (`artifacts.py`), fórmulas de seno/coseno, `time_delta`, `country_changed` con guarda, `type_changed` sin guarda (`features.py:59-98`), entropía base 2 (`features.py:133-142`), chunks de 50 sin solape (`lstm_service.py:29-48`).

**Diferencias:**

| # | Diferencia | Evidencia | Efecto |
|---|---|---|---|
| E.1 | IsoForest se evalúa (y dispara `is_anomaly`/regla de piso) sobre el **agregado parcial del día** en cada evento, no sobre el día cerrado | `hybrid_service.py:312-316`, `isoforest_service.py:48-59` | Muchas evaluaciones por día = más oportunidades de cruzar el umbral del 2%. Régimen de features (n_events chico a la mañana) distinto del de train. |
| E.2 | Tipos fuera del vocabulario se descartan del buffer LSTM, pero **sí** actualizan `last_time`/`last_type` | `lstm_service.py:33-34`, `hybrid_service.py:304` | `time_delta_sec` y `type_changed` de un evento elegible se calculan contra eventos que el LSTM no ve. En train todos los eventos eran del vocabulario. |
| E.3 | Semántica de tipos: el agente traduce señales de host a tipos CLUE (proceso iniciado → `app_enabled`, conexión saliente → `public_share_accessed`, arranque del agente → `login_successful`) | `agent/collectors.py:3-25,60-67` | En CLUE `app_enabled` es "un admin habilitó una app de Nextcloud". **La distribución de producción está fuera del dominio de entrenamiento**: los modelos nunca vieron telemetría de host. |
| E.4 | El agente manda `location.countryCode` real | `agent/collectors.py:495` | Con VPN, `country_changed=1` → escalado ~47 → domina el error LSTM (D.6). **Inferido, no verificado** contra una corrida de `demo_exfil.py`: es probable que la detección de la demo VPN dependa de este artefacto de escala. |
| E.5 | Horas en UTC en ambos lados, pero CLUE es Viena (UTC+1/+2) y el agente corre en Argentina (UTC−3) | `features.py:72,119`, `collectors.py:487,504-505` | `off_hours_ratio`/`avg_hour` corridos ~4-5 h respecto de lo que la población de train considera horario laboral. |
| E.6 | Cobertura: online "completa" = cerró ≥1 chunk; offline = usuario `valid` con ≥50 eventos en todo su historial | `coverage.py:26-33` vs Fase6 c2 | Distinto criterio, mismo nombre. |
| E.7 | Risk LSTM online = media acumulada; offline = media total con futuro | `lstm_service.py:73` vs Fase6 c13 | Los umbrales y el piso se calibraron con la versión offline. |
| E.8 | Referencias de percentil de otro modelo | ver G.3 | Desvío medido en ISO. |
| E.9 | Blend con `personal_baseline` solo existe online | `hybrid_service.py:339-373` | No es entrenamiento. Cambia el score respecto de lo calibrado (fuera de alcance de este documento). |

Nulos: offline `location` nula → `'unknown'` (Fase2 c3); online igual (`features.py:31-34`). Tipos nuevos: online `type_encoded=None` → se descarta del LSTM; para IsoForest sí cuentan en `n_events`/`n_distinct_types`/entropía (igual que offline).

### F. Evaluación

**F.1 Métricas que existen hoy** (`api/app/scoring/metricas_service.py:44-57`, comparación `<=` en :127-128):

- **ISO = tasa de anomalías en test.** La sospecha queda **confirmada con un matiz**. `contamination` fija la tasa de **train** en 2,00% exacto, no la de test (0,79-0,81%). La tasa de test mide cuánto se parece el test al train (shift), no si el modelo detecta algo. Con `nuevo <= vigente` gana el modelo que marca menos: uno que no marque nada sería "el mejor".
- **LSTM = error de reconstrucción medio en test.** Está dominado por la cola de `country_changed` (D.6) y depende de qué usuarios caen en test. Un error menor puede significar que el modelo "reconstruye" mejor incluso las anomalías, o sea que detecta peor.

**F.2 Los rechazos de RF-21 se decidieron por ruido.**

- ISO: 0,007928 → 0,008091 equivale a **~2 filas** de 12.236 de diferencia.
- LSTM [ad-hoc]: backup pre-corrida 0,1167 vs actual 0,1225, con **split de usuarios idéntico** (163/35/36, solapamiento total) y el mismo número de secuencias de test (37.254). Con los datos de entrada del LSTM aparentemente iguales (no verificado bit a bit), la diferencia es variabilidad del entrenamiento (G.1).

**F.3 Otras "evaluaciones" existentes.**

- `scripts/run_regression_test.py` mide **paridad** offline/online, no calidad.
- El sweep de `w_iso` (Fase6 c21) define como "anómalos" a los `is_anomaly` de los propios modelos: es **circular**.
- Auditoria4/5 (curvas de pérdida, muestra cualitativa) son inspección, no medición de detección.

**F.4 ¿Hay hoy alguna forma de saber si un modelo es mejor que otro?** **No.** Opciones que existen sin dataset etiquetado:
- (a) el método de los autores de CLUE-LDS: intercambiar pares de usuarios para simular hijacking, con etiqueta conocida;
- (b) usar escenarios inyectados (`demo_exfil.py`, `caso_*.py`) como casos positivos;
- (c) un conjunto de casos conocidos curados a mano.

### G. Reproducibilidad

**G.1 Determinismo.** IsoForest es determinista dado los datos (`random_state=42`). El LSTM **no** (F.2): las semillas están fijadas, pero no hay `tf.config.experimental.enable_op_determinism()` y el early stopping amplifica pequeñas diferencias.

**G.2 Versiones.** `scripts/requirements.txt` y `api/requirements.txt:12-16` pinnean scikit-learn 1.4.2, TF 2.16.1, numpy 1.26.4 y pandas 2.2.2. Según CLAUDE.md, la imagen Docker resolvió TF 2.21/numpy 2.4 (paridad numérica verificada una vez, no garantizada).

**G.3 El pipeline no es autocontenido.**

- `export_train_references.py` no está en `_NOTEBOOKS_ORDEN` (`reentrenamiento_scheduler.py:36-43`) ni en `ARCHIVOS_RESPALDO` (:49-59), y el comentario en :46-48 lo reconoce. Tras una promoción, `reload_artifacts()` carga el modelo nuevo con referencias de percentil del modelo anterior.
- [ad-hoc] Medido hoy para ISO (modelo 02/09 vs referencia 28/08): diferencia media de 1,29 puntos de risk y máxima de 3,55 (KS = 0,036). No es enorme porque los modelos son parecidos, pero no está acotado en general.
- **No medido** para la referencia LSTM.

**G.4 Fragilidad del pipeline automático.**
- Asserts hardcodeados `== 234` / `== 674` en **Fase6** c2, c23 y c37 (no en Fase5). El bump a 675 del 02/09 (`rf21_promocion_real_intento2_20260902.md` §4) **no quedó commiteado**: el notebook actual vuelve a decir 674 y va a romper en cuanto entre un uid real nuevo.
- `nbconvert --inplace` pisa los outputs commiteados.
- Fase2 c4 tiene `total=50_522_931` en el tqdm (cosmético).

**G.5 ¿Se puede reentrenar con el mismo resultado?** IsoForest sí (mismos datos → mismo modelo). LSTM no, y sus métricas varían ~5% entre corridas.

### H. Combinación híbrida

- **Blend 50/50** (Fase6 c18): elegido por argumento cualitativo ("ninguno domina"). El sweep (c21) es circular (F.3) y el "gap" crece de forma monótona con `w_iso` (0,3 → 17,8; 0,7 → 31,0) sin un óptimo: solo refleja que el `is_anomaly` de ISO es parte de la etiqueta. **Sin sustento empírico.**
- **Fallback 100% ISO** (Fase6 c22-c23, `hybrid_service.py:371-373`): es una necesidad estructural (no hay señal LSTM), no una decisión calibrada. Produce el salto discontinuo al cerrar el primer chunk (ya documentado en CLAUDE.md, confirmado en `coverage.py:31-32`).
- **Correlación** ISO–LSTM por usuario [ad-hoc]: Pearson −0,218, Spearman −0,218, n=234. Los componentes son casi independientes y levemente opuestos, así que promediarlos **diluye** la señal de cada uno hacia 50. Eso es coherente con que solo el 0,27% de los días supere 90 con el promedio (Fase6 c15).
- **Piso asimétrico:** ISO dispara por día (2% de días de train por `contamination`), LSTM por usuario (p95 del ranking de 163 usuarios). Unidades y tasas distintas, nunca re-derivadas en conjunto.
- **Umbrales 40/70/90** (Fase6 c32): con la distribución offline, 94,9% de las filas quedan bajo 70 y 99,5% bajo 90. Fueron elegidos a mano (ya reconocido en CLAUDE.md).

---

## 3. Tabla de hallazgos por severidad

| Sev. | Hallazgo | Evidencia | Impacto | Estado |
|---|---|---|---|---|
| **Crítico** | No existe ninguna medida de capacidad de detección; las métricas RF-21 no miden calidad (ISO: tasa de anomalías; LSTM: error medio) y `<=` premia al modelo que marca menos | `metricas_service.py:44-57,127-128`; Fase4 c8; F.1 | Imposible defender que el sistema detecta algo o que un reentrenamiento mejora | Confirmado |
| **Crítico** | Los dos rechazos reales de promoción se decidieron por diferencias del tamaño del ruido (ISO ~2 filas/12.236; LSTM ±5% con split idéntico) | F.2 [ad-hoc] | RF-21 es un gate aleatorio | Confirmado (LSTM: entrada idéntica no verificada bit a bit) |
| **Crítico** | El reentrenamiento no regenera las referencias de percentil (`export_train_references.py` fuera del pipeline); una promoción combina modelo nuevo + referencia vieja | `reentrenamiento_scheduler.py:36-59`; G.3 | Percentiles descalibrados después de cada promoción; hoy 1,29 pts medio / 3,55 máx en ISO | Confirmado (LSTM no medido) |
| **Crítico** | Los artefactos en disco son el modelo **rechazado** del 02/09 y la API local los cargaría al arrancar | Hash vs `models_backup_pre_corrida_20260901`; `rf21_promocion_real_intento2_20260902.md` §7 | La API puede servir un modelo no vigente sin saberlo | Confirmado local; EC2 no verificado |
| **Alto** | `country_changed` (std 0,021) explica el 66,7% del error LSTM; un cambio de país escala a ~47 | D.4, D.6 [ad-hoc] | El LSTM es en la práctica un detector de cambio de país; la detección por VPN de la demo probablemente dependa de esto | Confirmado (vínculo con la demo: no verificado) |
| **Alto** | El risk LSTM por usuario correlaciona −0,68 con log(volumen de actividad) | D.7 [ad-hoc]; Fase6 c13 (−0,418) | Penaliza a usuarios con poca actividad, no comportamiento anómalo | Confirmado |
| **Alto** | El orden temporal casi no aporta (Spearman 0,989 original vs permutado); embedding de tipo = 3% del error | D.6 [ad-hoc] | El argumento "LSTM capta patrones secuenciales" no se sostiene con este modelo | Confirmado sobre muestra de 3.000 secuencias |
| **Alto** | Producción fuera de dominio: telemetría de host traducida a tipos CLUE con otra semántica | `agent/collectors.py:3-25,60-67` | Los scores de producción no tienen respaldo en el entrenamiento | Confirmado (efecto cuantitativo no medido) |
| **Alto** | Calibración del híbrido (w_iso, piso, umbrales) hecha con `lstm_risk_user` que usa el futuro y es constante por usuario, y con "etiquetas" sacadas de los propios modelos | Fase6 c13-c14, c21 | Las constantes de negocio no tienen validación independiente | Confirmado |
| **Alto** | LSTM no determinista entre corridas | F.2, G.1 | No se puede reproducir ni comparar modelos | Confirmado |
| **Medio** | Split LSTM aleatorio por usuario (no temporal); scaler LSTM ajustado antes del split | Fase5 c3; Fase3 c8 | Evaluación optimista/no comparable con ISO; leakage leve | Confirmado (magnitud no medida) |
| **Medio** | ISO evaluado sobre agregado parcial en cada evento | `hybrid_service.py:312-316` | Más disparos de piso que el 2% diario calibrado | Confirmado (tasa no medida) |
| **Medio** | Horas en UTC con poblaciones en husos distintos (Viena vs Argentina) | `features.py:72,119`; `collectors.py:504-505` | `off_hours_ratio`/`avg_hour` corridos | Confirmado |
| **Medio** | Continuidad (`last_time`/`last_type`) actualizada con tipos que el LSTM descarta | `hybrid_service.py:304`; `lstm_service.py:33` | `time_delta`/`type_changed` distintos a train | Confirmado |
| **Medio** | Asserts 234/674 hardcodeados en Fase6 (c2, c23, c37); el fix a 675 no se commiteó | Fase6 c2/c23/c37; doc intento2 §4 | El pipeline automático rompe con cada uid real nuevo | Confirmado |
| **Medio** | Features casi constantes (`n_distinct_countries` >1 en 0,9% de días; ubicación 99,76% nula) | Fase1 c6; [ad-hoc] | Features que casi no aportan pero dominan cuando disparan | Confirmado |
| **Medio** | "Datos reales" de `clue_combinado` = 1 uid-día de un fixture de test | [ad-hoc] `isoforest_features.parquet` | La captura RF-19 no aporta señal y mete datos de pruebas | Confirmado |
| **Bajo** | Objetivo de reconstrucción móvil (embedding entrenable dentro del target) | Fase5 c5-c6 | Riesgo teórico de colapso | Confirmado el diseño; colapso no observado |
| **Bajo** | Leakage del scaler ISO | Fase3 c11 | Nulo en IsoForest (invariancia afín); leve en z-scores XAI | Confirmado |
| **Bajo** | Dos productores de `config_score_hibrido.json` con textos distintos | Fase6 c35; `export_train_references.py:50-69` | Confusión de procedencia | Confirmado |
| **Bajo** | Outputs commiteados de notebooks ≠ corrida de los artefactos en disco | A.3 | Cifras del notebook no describen el modelo cargado | Confirmado |
| **Bajo** | `lstm_threshold.pkl` cargado y sin uso; comentario "sliding window" en una ventana sin solape | `artifacts.py:81-89`; Fase3 c7 | Confusión | Confirmado |

---

## 4. "Lo que ya sabemos" que resultó falso o desactualizado

| # | Afirmación previa | Estado real |
|---|---|---|
| 1 | `clue_combinado` = clue.json + eventos reales | Correcto en mecánica, pero CLUE-LDS es **real**, no sintético (el docstring de `export_clue_combinado.py` está mal). Y lo "real" agregado hoy es 1 fila usuario-día de un fixture de test. |
| 2 | 8 + 8 features no compartidas | Correcto. Matiz: `country_changed` (LSTM) y `n_distinct_countries` (ISO) usan la misma señal de ubicación, que es casi siempre nula. |
| 3 | Sin baseline por usuario en el entrenamiento | Correcto. `personal_baseline` es solo online. |
| 4 | Triggers 2% ISO / 5% LSTM | El 2% es correcto (contamination, sobre días de train). El "5%" **no** es el 5% de secuencias: es el p95 del ranking de 163 usuarios de train (umbral por usuario). |
| 5 | r ≈ −0,20 (n=234) | Confirmado con los artefactos actuales: −0,218. |
| 6 | La tasa de anomalías ISO la determina contamination | **Parcialmente.** Contamination fija la tasa de train (2%), no la de test (0,8%). La conclusión se mantiene: igual no mide calidad. |
| 7 | Fase5 tenía un assert 674→675 | **Falso en ubicación:** los asserts están en **Fase6** (c2, c23, c37). El bump a 675 no quedó commiteado: hoy dicen 674. |
| 8 | Salto al cerrar el primer chunk; LSTM sin XAI | Confirmado (`coverage.py:31-32`, `explainability.py` solo ISO). Agregado: el LSTM es casi no secuencial (D.6). |
| — | CLAUDE.md: "`api/requirements.txt` sigue sin pin de tensorflow/numpy/pandas" | **Desactualizado:** hoy están pinneados (`api/requirements.txt:12-16`). |

---

## 5. Preguntas abiertas para decidir antes de rediseñar

1. **¿Qué queremos detectar exactamente?** ¿Exfiltración, cuenta comprometida, uso fuera de horario? Sin esto no se puede elegir features, granularidad ni métrica.
2. **¿Adoptamos el método de swap de usuarios de CLUE-LDS como benchmark de detección?** Es el estándar que propone el propio dataset y daría etiquetas para AUC/precision@k.
3. **¿El sistema evalúa telemetría de host o logs de colaboración cloud?** Si es host, CLUE-LDS no representa producción y hay que decidir si entrenar algo sobre datos del propio agente (pocos) o asumir y documentar la brecha de dominio.
4. **¿Mantenemos el LSTM?** La evidencia dice que casi no usa el orden. ¿Vale la pena su complejidad frente a un modelo no secuencial más explicable (y con XAI)?
5. **¿Qué hacemos con `country_changed`/ubicación?** Con 99,76% de nulos en train, ¿se deja, se recodifica o se saca del LSTM? (Ojo: la demo VPN probablemente dependa de esto.)
6. **¿Qué criterio de promoción reemplaza a `<=` literal?** Hay que acordar una métrica de detección y un margen de tolerancia que supere la varianza entre corridas.
7. **¿Fijamos determinismo del LSTM** (op-determinism, varias semillas, promedio) o aceptamos varianza y comparamos con intervalos?
8. **¿Incorporamos `export_train_references.py` y la regeneración de referencias al pipeline**, y qué hacemos con los artefactos rechazados que hay hoy en disco?
9. **¿La calibración del híbrido (w_iso, piso, umbrales) se rehace sin leakage** (risk LSTM acumulado hasta la fecha) y con etiquetas independientes?
10. **¿Ajustamos husos horarios** (hora local del usuario) o documentamos la diferencia?
11. **¿Los eventos de fixtures/tests deben entrar a `eventos_crudos` → reentrenamiento?**

---

## 6. Pendientes que no se corrieron (con costo estimado)

| Pendiente | Por qué no se corrió | Costo estimado |
|---|---|---|
| Medir el desvío de la referencia **LSTM** (modelo 02/09 vs referencia 28/08) | Requiere inferencia sobre las 111.742 secuencias de train | ~5-15 min CPU |
| Benchmark de detección con swap de usuarios de CLUE-LDS (método de los autores) | Hay que reproducir la herramienta de los autores, generar escenarios y puntuarlos con ambos modelos | ~1-3 h de cómputo + armado |
| Varianza del LSTM entre semillas (N corridas de Fase5) | Reentrenar está fuera de alcance | ~20-40 min por corrida |
| Confirmar que la detección VPN de la demo se debe a `country_changed` | Requiere correr `demo_exfil.py`, que escribe en Redis | ~10 min, en sesión aparte |
| Tasa real de disparos de piso ISO con agregado parcial (E.1) | Requiere reproducir eventos por la API | ~20-60 min con `run_regression_test.py`-like |
| Verificar qué artefactos sirve la EC2 | Requiere acceso SSM / infra | ~10 min con acceso |
| Ablación de orden sobre todo el test (no solo 3.000 secuencias) y sobre un modelo no secuencial alternativo | La muestra alcanza para el signo; la alternativa implica entrenar | 5 min (muestra completa) / ~30 min (alternativa) |
| Comprobar que `lstm_sequences.npy` de la corrida del backup es idéntico al actual (para cerrar F.2 bit a bit) | El `.npy` del backup no se conservó | No recuperable; repetir con dos corridas de Fase5 sobre el mismo `.npy` (~40 min) |
