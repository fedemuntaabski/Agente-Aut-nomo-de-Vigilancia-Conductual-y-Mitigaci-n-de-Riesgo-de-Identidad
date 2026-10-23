# Auditoría del pipeline de notebooks Fase1–Fase6 (2026-10-23)

Rama `analysis/piloto-optc-controles`. Modelos de producción sin cambios: SHA-256 de los 9 artefactos medido al inicio (`data/sandbox/20261023/integridad_inicial.json`) y al cierre (ver §7). Todo lo que se ejecutó fue en `data/sandbox/20261023/` (gitignorado), con variables de entorno o scripts nuevos; el comportamiento por defecto de v1 no cambió. Marcas: **[V]** ejecutado/verificado, **[I]** inferido. Entorno [V]: Windows 10, Python 3.12.3 (`.venv`), TensorFlow 2.16.1, numpy 1.26.4, pandas 2.2.2, scikit-learn 1.4.2; GTX 1660 SUPER 6 GB; `pip freeze` en `data/sandbox/20261023/pip_freeze.txt`.

## 1. Dependencias entre notebooks (orden 1→6 y estado oculto)

| De → a | Qué pasa | Fuente |
|---|---|---|
| Fase1 → Fase2, Fase6 | `data/user_profile_entropy.csv`, escrito por Fase1 celdas 15-18 con una pasada completa por `clue_combinado.json`. El muestreo `STEP = 33` (celda 2) solo alimenta el EDA (`df`, celdas 3-14 y 16); nada de Fase2 en adelante lee esa muestra [V]. | `Fase1_analisis.ipynb:2,15-18`, `Fase2:1`, `Fase6:2` |
| Fase2 → Fase3 | `data/processed/clean_{valid,low_activity}_*.parquet`. | `Fase2:4`, `Fase3:1,9` |
| Fase3 → Fase4/5/6 | `data/feature/{isoforest_features.parquet, lstm_sequences.npy, sequence_uid_map.pkl, scaler_*.pkl, type_encoding.pkl}`. | `Fase3:6,8,11` |
| Fase4 → Fase5/6 | `scripts/models/isolation_forest.joblib`, `isoforest_test_results.parquet`. | `Fase4:7,9` |
| Fase5 → Fase6 | `lstm_autoencoder.keras`, `lstm_threshold.pkl`, `lstm_split_users.pkl`, `lstm_test_results.parquet`. | `Fase5:11,13` |
| **Auditoria2 → Fase6 (oculta)** | Fase6 celda 37 lee `reports/auditoria_pre_score_hibrido/02_cobertura_cruzada/tabla_cobertura.csv`, que produce `Auditoria2_cobertura_cruzada.ipynb`. No es parte del orden 1→6. | `Fase6:37`; `Auditoria2` |
| Fase6 → API | `models/score_hibrido/config_score_hibrido.json` (único productor, celda `a4ba4b06`). Las referencias de percentil las genera `scripts/export_train_references.py`, fuera de los notebooks. | `Fase6:35` |

Orden 1→6 más Auditoria2 (solo para la tabla de la celda 37) y `export_train_references.py` es lo necesario; no hay variables de celdas borradas: Fase5 celda 17 usa índices fijos (`29244, 29247, 29243`) de una corrida vieja, con guardia `i < len(...)`; es inspección cualitativa y no alimenta nada [V por lectura].

## 2. Hallazgos

Severidad: Alta = puede cambiar un artefacto o una métrica de producción; Media = afecta reproducibilidad, memoria o mantenimiento; Baja = higiene.

| # | Notebook:celda | Hallazgo | Evidencia | Sev. | ¿Afecta producción? | Corrección |
|---|---|---|---|---|---|---|
| 1 | Fase3:8 (v1) | `StandardScaler` del LSTM ajustado con **todas** las secuencias (`fit_transform(X_flat)`), test incluido; v2 lo ajusta solo con train. | Re-escalar las 37.254 secuencias de test con un scaler ajustado solo en train (mismo autoencoder, sin reentrenar) [V]: error medio 0,1225 → 0,1540; mediana 0,00132 → 0,00141; cambio relativo mediano por secuencia 6,0 %, p95 21,5 %; Spearman 0,9915; con el umbral vigente (p95 de train = 0,1180) 1.558 → 1.411 anomalías y **147 predicciones binarias cambian** (0,4 % del test). Escalas train vs. todo difieren hasta 17,5 %. `data/sandbox/20261023/fuga_scaler_lstm.json` (`scripts/analysis/auditoria_fuga_scaler_lstm.py`). | Media | Sí, en el margen: el umbral y las referencias de v1 se calcularon con el scaler "filtrado". Es una medida de sensibilidad (el modelo se entrenó con el scaler global), no un reentrenamiento. | Ya corregido detrás de `PFI_FEATURE_SET=v2` (modelos v2 no superaron a v1: `modelos_v2_20261008.md`); no se promueve. |
| 2 | Fase3:11 (v1) | Mismo problema en el `StandardScaler` de IsolationForest: `fit_transform` sobre todas las filas (train + test). v2 `a5` lo corrige. | Con un scaler ajustado solo con `date <= 2021-08-02`: escalas relativas cambian entre −0,2 % y +11,6 % por feature (máx. `n_distinct_countries` y `n_login_events`); sobre los 12.236 usuario-días de test, 99 anomalías con el scaler vigente y 92 con el de train; **7 predicciones cambian** (0,06 %) [V, `scripts/analysis/auditoria_fuga_scaler_iso.py`]. | Baja | Efecto pequeño. | Ya en v2. Sin acción. |
| 3 | Fase4:2 vs Fase5:3 | Particiones distintas: IsolationForest temporal (corte 2021-08-02), LSTM v1 aleatoria por usuario 70/15/15, seed 42. | Con `lstm_split_users.pkl`: 47 de los 57 uids HOLDOUT evaluados están en `train` del LSTM v1 (0 en val, 0 en test); concuerda con `manifest.json["holdout_usos"]` (`HOLDOUT_sin_insample_v1: 10` de 57 → 47 in-sample) [V]. Los 3 uids restantes del listado `manifest["holdout"]` (60) no tienen secuencias LSTM. | Alta (para la lectura del benchmark) | Solo evaluación: el LSTM v1 es optimista en HOLDOUT; ISO es limpio. Ya documentado en CLAUDE.md. | v2 (split temporal por secuencia) lo resuelve; no promovido. |
| 4 | Fase3:4,10 (v1) | Horas y día calculados en UTC; CLUE es Europe/Vienna. | Sobre 8.497.617 eventos / 61.284 usuario-días ([V], `scripts/analysis/auditoria_tz_utc_vienna.py`, `tz_utc_vienna.json`): 2,90 % de los eventos cambian de fecha; 18,4 % de los usuario-días contienen al menos un evento que cambia de fecha; `avg_hour` se corre 1,67 h de media (p95 2,0 h); `off_hours_ratio` cambia en 29.625 usuario-días (48 %) y por más de 0,10 en 20.747 (33,9 %); cortar el día en hora local da 61.317 usuario-días en lugar de 61.284 (218 solo en UTC, 251 solo en local). | Media | Sí: ISO ve `avg_hour`/`off_hours_ratio` corridos respecto del reloj local. | v2 `a4` convierte la hora a Vienna (el día sigue en UTC). Limitación ya listada en CLAUDE.md. |
| 5 | Fase3:3 | `df_valid.apply(parse_params, axis=1)` sobre 8,49 M filas arma una `pd.Series` por fila; ninguna de las columnas que produce (`file_path`, `login_user_target`, …) se usa en celdas posteriores (secuencias e ISO solo usan `type`, `time`, `location_country` y derivadas). | Con 3 de 17 parquets: pico 6,32 GB y 365,6 s con la celda; 1,64 GB y 26,8 s sin ella y leyendo solo 4 columnas, con salidas idénticas (ver §4) [V]. | Media | No (cálculo muerto). | Flag `PFI_LOW_MEM=1` (§4). |
| 6 | Fase3:7 | `build_sequences` filtra `df[df['uid'] == uid]` sobre el DataFrame completo por cada uno de los ~291 usuarios (O(U·N)). | Lectura de código; sustituido por un `groupby` equivalente en `PFI_LOW_MEM=1` con orden de uids idéntico [V]. | Baja | No. | Idem. |
| 7 | Fase2:0 (hardcode) | `OUTPUT_DIR = Path('../data/processed')`: correr Fase2 pisa los parquets limpios de producción. Fase3 lee siempre de `data/processed` del repo. | Lectura. | Media | Riesgo operativo (viola la regla de sandbox si alguien lo corre). | `PFI_PROCESSED_DIR` (default idéntico). |
| 8 | Fase1:15-18, Fase2:2, Fase6:2 | Los umbrales `500_000` y `20` de `classify_user` están copiados en tres notebooks. Fase1:19 calcula un p99 que Fase1:22 descarta por una constante. | Lectura. | Baja | No hoy; riesgo de deriva. | Mover a `_score_common.py` cuando se reentrene. |
| 9 | Fase5:0 (v1) | Seeds `tf.random.set_seed(42)` y `np.random.seed(42)` sin `enable_op_determinism`: dos corridas de Fase5 v1 probablemente no coinciden bit a bit [I, no se reentrenó]. v2 sí lo activa. | Lectura. | Baja | No (modelo congelado). | Ya en v2. |
| 10 | Fase5:6 | Entrenamiento: un `fit(epochs=1)` por época con `get_target` recalculado (el embedding cambia entre épocas); lectura: ok y coherente con v2. | Lectura. | Baja | No. | — |
| 11 | Fase6:37 | Lee `tabla_cobertura.csv` de Auditoria2 (dependencia oculta, §1). | Lectura. | Media | No productivo, sí para correr 1→6 en limpio. | Documentado aquí; Auditoria2 debe correr antes de la celda 37. |
| 12 | Fase5:3 (v1) y `_audit_common.py:46` | Las secuencias y el scaler se invierten (`inverse_transform`) para recuperar `type_encoded` como entero: dependen de que el scaler guardado sea el mismo con el que se escalaron. | `np.round` sobre el inverso; la celda 3 imprime los tipos recuperados para comprobar el rango (no se re-ejecutó). | Baja | No. | — |

### Reproducibilidad con la API [V]
`api/app/scoring/artifacts.py` (`ARTIFACT_PATHS`) lee exactamente los 9 archivos que producen Fase4/5/6 y `export_train_references.py`; `type_encoding.pkl` y `scaler_*.pkl` guardados en `data/feature/` son los que carga la API. La re-ejecución de Fase3 en sandbox (§4) reproduce **bit a bit** `lstm_sequences.npy`, `isoforest_features.parquet`, `sequence_uid_map.pkl`, `type_encoding.pkl` y ambos scalers de producción (`max abs dif 0,0`): Fase3 es determinista y está sincronizada con `data/processed` actual.

## 3. Regresión offline vs. online (`scripts/run_regression_test.py`, sin cambios)
Ver §6.

## 4. Memoria (16 GB)

Cambios solo detrás de flags (default = comportamiento anterior; `git diff` de los tres notebooks: 3 + 16 + 2 líneas):

| Flag | Notebook:celda | Qué hace |
|---|---|---|
| `PFI_PROCESSED_DIR` | Fase2:0 | Directorio de salida de los parquets limpios. |
| `PFI_LOW_MEM=1` | Fase3:1,3,7 | Lee solo `uid,time,type,location_country`; no calcula las columnas de `parse_params`; arma las secuencias con `groupby`. |
| `PFI_MAX_VALID_FILES` | Fase3:1 | Limita los parquets `valid` (para medir en partes). |
| `PFI_LOW_MEM=1` | Fase5:1 | `np.load(..., mmap_mode='r')`. |

Mediciones [V] (`scripts/analysis/medir_ram.py`: RSS sumado del árbol de procesos, muestreo cada 0,5 s; la regresión corría en paralelo, así que los tiempos son orientativos):

| Prueba | Antes | Después | Salidas |
|---|---|---|---|
| Fase3, 3 de 17 parquets (1,5 M eventos) | 6,32 GB, 365,6 s | 1,64 GB, 26,8 s | `lstm_sequences.npy` (29.960×50×8), `isoforest_features`, mapeos y scalers **idénticos bit a bit** |
| Fase3 completa (17 parquets, 8,49 M eventos) | no se corrió con la celda `parse_params` (la extrapolación del caso anterior superaría los 16 GB [I]) | 6,30 GB, 112,2 s | idéntica bit a bit a `data/feature/*` de producción (`lstm_sequences.npy` 169.738×50×8, `isoforest_features` 61.284×10) |
| Fase2, primeros 7 minutos (se corta por tiempo) | — | pico 2,43 GB (buffers de 500.000 filas por categoría + kernel) | escribe en `PFI_PROCESSED_DIR`; `data/processed` intacto |
| Fase5, carga de celdas 1-3 | 1,47 GB | 1,47 GB con `mmap` | **sin ganancia**: `inverse_transform` materializa una copia de todo el array; el `mmap` no reduce el pico. El flag no se recomienda como optimización; entrenar con `tf.data` sobre memmap no se probó (el cuello de botella no es la RAM de Fase5). |

Conclusión [V/I]: el punto que no entraba en 16 GB es Fase3 (celda 1 + `parse_params`), resuelto con `PFI_LOW_MEM=1` sin cambiar un solo byte de salida. Fase2 ya trabaja por chunks. Fase5 y Fase6 caben en RAM.

## 5. GPU
- [V] TensorFlow 2.16.1 en Windows nativo: `tf.config.list_physical_devices('GPU') == []`; `nvidia-smi` ve una GTX 1660 SUPER (6 GB, driver 596.21, CUDA 13.2). Windows nativo no tiene GPU para TF ≥ 2.11.
- [V] WSL2 solo tiene la distro `docker-desktop` (sin Ubuntu); usar GPU exigiría instalar una distro, CUDA para WSL y `tensorflow[and-cuda]==2.16.1` en un venv aparte (descargas de varios GB). **No se hizo**: no hay una ganancia que lo justifique.
- [V] Línea base en CPU (modelo vigente en memoria, nada guardado; `tiempos_cpu.json`): puntuado de 37.254 secuencias de test 7,27 s; una época de entrenamiento sobre las 111.743 de train 71,1 s (con la regresión corriendo en paralelo). Con 60 épocas máximas, ~71 minutos.
- [I] Con 67.375 parámetros y batch 128 el LSTM está limitado por lanzamiento de kernels pequeños, no por cómputo; una 1660 SUPER no daría con claridad ≥ 2× y el puntuado de `puntuar.py` está dominado por bucles de Python, no por el autoencoder. Además la GPU no es determinista: habría que comprobar paridad binaria contra CPU antes de usarla en el gate RF-21. Decisión: seguir en CPU; el cuello de botella real fue la RAM de Fase3 (§4).
- Procedimiento documentado por si se decide hacerlo: (1) `wsl --install -d Ubuntu-22.04`; (2) en Ubuntu, `python3.12 -m venv ~/tf && pip install "tensorflow[and-cuda]==2.16.1"`; (3) `python -c "import tensorflow as tf; print(tf.config.list_physical_devices('GPU'))"`; (4) correr `scripts/analysis/tiempos_lstm_cpu_gpu.py SALIDA.json gpu` y comparar `err_test_cpu.npy` contra `err_test_gpu.npy` con el umbral vigente. Si ninguna predicción binaria cambia y la ganancia es ≥ 2×, recién ahí se evaluaría para la parte de entrenamiento (nunca para el gate sin esa verificación).

## 6. Regresión offline vs. online [V]
`scripts/run_regression_test.py` sin cambios (`SCORING_API_KEY=`, `SCORING_ADMIN_KEY=`, `SUPABASE_DB_URL=` vacíos, FakeRedis), resumen en `data/sandbox/20261023/regresion_resumen.txt`. Terminó con `FALLO: 6 discrepancia(s)`: las 5 de `digital-harlequin-possum-procuratorfiscal` en cobertura parcial (2020-05-15 diff 2,047; 05-19 3,974; 05-20 4,685; 05-22 5,895; 09-08 1,082) y la convergencia de `big-maroon-lynx-radiocontroller` 2022-09-29 (esperado 33,992771, actual 50,525383, diff 16,532612). Son **las mismas 6 discrepancias conocidas** de `sesion_higiene_pipeline_20261006.md` (la de big-maroon con valores idénticos, línea 54; las 5 de digital-harlequin por el blend personal activo, hallazgo 6 de ese documento y `modelos_v2_20261008.md:286`). Los diff de digital-harlequin difieren levemente de esos documentos (2,126 / 3,819 / 4,432…) porque la configuración del umbral de aprendizaje/baseline en esta máquina no es necesariamente la de esa corrida [I]; ninguna discrepancia es nueva. Las [WARMUP] (23) son las esperadas.

## 7. Integridad de artefactos
Al inicio: `data/sandbox/20261023/integridad_inicial.json` (9 SHA-256). Los controles OpTC verificaron antes/después (`controles/integridad_controles.json`, `iguales: true`). SHA-256 final (`integridad_final.json`) **idéntico** al inicial (`cmp` sin diferencias) tras todas las ejecuciones [V].
