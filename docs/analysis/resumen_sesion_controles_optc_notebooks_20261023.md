# Resumen detallado de la sesión 2026-10-23: controles OpTC, auditoría de notebooks, memoria y GPU

Rama `analysis/piloto-optc-controles` (creada desde `post-75`). Objetivo (`goal_notebooks_gpu_optc.md`): revisar el pipeline Fase1–6, hacerlo viable en 16 GB de RAM, evaluar GPU y cerrar el piloto OpTC con los controles A (volumen) y B (línea base propia), sin tocar los modelos de producción. Marcas: **[V]** ejecutado/verificado, **[I]** inferido. Salidas intermedias en `data/sandbox/20261023/` (gitignorado). **Sin commit ni push.**

## 0. Preparación [V]
- Python 3.12.3 (`.venv`), TensorFlow 2.16.1, numpy 1.26.4, pandas 2.2.2, scikit-learn 1.4.2. `pip freeze` en `data/sandbox/20261023/pip_freeze.txt`. El `python` del sistema no sirve (numpy 2 rompe TF); se usó `.venv`.
- GPU: NVIDIA GTX 1660 SUPER, 6 GB, driver 596.21. `tf.config.list_physical_devices('GPU')` devuelve `[]` en Windows nativo.
- Hash inicial de los 9 artefactos: `integridad_inicial.json` (script nuevo `scripts/optc/hash_artefactos.py`).
- Hash final: `integridad_final.json`, **idéntico** al inicial (`cmp` sin diferencias). Los controles además verificaron antes/después con `puntuar.P.integridad` (`controles/integridad_controles.json`, `iguales: true`).

## 1. Controles OpTC (Fase 4)

### Datos y método
- Los parquets de `data/optc/` no guardaban archivo, pid, destino ni puerto, así que el control A no se podía hacer con ellos. Se escribió `scripts/optc/extraer_ecar_detalle.py` (copia de `extraer_ecar.py` que conserva `clave`, `ts_local` y `flow_primero`) y se re-extrajeron los 6 eCAR crudos (~300 M de líneas). Control de reproducibilidad [V]: filtrando `flow_primero` se recuperan exactamente los mismos `id` que los 6 parquets originales (2.694.272 eventos, 0 diferencias).
- `scripts/optc/controles_optc.py` puntúa con las funciones de producción de `scripts/benchmark/puntuar.py` (sin reentrenar). Condición base: reproduce 163 usuario-días, híbrido 68,63 / 62,44 / 54,25, FPR ≥ alto 75 %, crítico 2,5 %.
  - **A:** FILE WRITE/MODIFY únicos por (uid, archivo, minuto); FLOW únicos por (uid, pid, destino, puerto, minuto).
  - **B:** z de las 8 features ISO del día contra los otros días no-ataque del mismo uid, con `_update_welford`, `_feature_z` y `_rms_percentile` importados de `personal_baseline_service.py` (n ≥ 2, varianza > 0, RMS). `n_distinct_countries` es constante (`unknown`), así que 6 de 8 features califican.
  - **Normalizado:** `n_events`, `n_file_events` y `n_login_events` divididos por horas activas y llevados a la mediana (10 h).
  - **Zona horaria / C:** corte del día en hora local; agregado por hora de `bantonio` y `sysadmin`.

### Resultados [V] (`controles/resultados_controles.json`)
| Condición | Mediana eventos/uid-día (neg.) | FPR ≥ alto | FPR crítico | `bantonio` híbrido (nivel) | Percentil `bantonio` |
|---|---|---|---|---|---|
| Base | 3.780 | 75,0 % | 2,5 % | 68,6 alto | 96,9 |
| A | 2.052 | 56,9 % | 2,5 % | 69,8 alto | 95,0 |
| Base + normalizado | 3.813 | 86,3 % | 2,5 % | 68,6 alto | 96,9 |
| A + normalizado | 2.136 | 66,9 % | 3,1 % | 69,8 alto | 95,0 |
| Base, día en hora local | 3.909 | 81,5 % | 0,5 % | 68,6 alto | 96,7 |

- Mediana total de eventos por usuario-día: 3.810 → 2.201 con A.
- **B (solo `bantonio` es evaluable; `sysadmin` y `administrator` no tienen otros días benignos):** puntaje personal 77,8 el 24/09, contra 96,6 el 22/09 y 61,0 el 23/09. Percentil 56 entre los 159 negativos con baseline; 70 de 159 negativos puntúan igual o más. Con A: 78,7 (percentil 55). Sin el 25/09 en el baseline (posterior al ataque): 71,5.
- El 24/09 de `bantonio` tuvo 14.384 eventos, menos que el 22/09 (59.349) y el 23/09 (32.277). Su `risk_iso` es 99,6–99,8 en todos sus días con actividad.
- **C (exploratorio):** en la ventana 17:00–19:59 UTC, `bantonio` risk_iso 99,4 / 99,2 / 97,0 (percentiles 84 / 79 / 33 de 63 horas); `sysadmin` 99,6 / 98,8 / 73,9 (percentiles 100 / 100 / 25 de 12 horas).
- **Zona horaria [V]:** todos los eventos vienen con offset `-04:00`; el ataque (14:28–19:28 UTC) cae en un solo día UTC y en un solo día local, así que el corte diario no lo parte. El corte local da 187 usuario-días y baja `administrator` a nivel bajo porque sus 53 eventos se reparten.

### Lectura
Reducir volumen baja la FPR pero no separa el ataque; comparar contra el propio usuario tampoco; normalizar por cobertura empeora la FPR. La brecha no es solo de escala: "no transfiere sin reentrenar" queda más firme. No se ajustaron umbrales ni features. Con 3 positivos no hay ROC ni recall. Detalle y limitaciones en `piloto_optc_20261023.md` (sección "Controles A y B").

## 2. Auditoría de notebooks (Fase 1)
Documento completo: `auditoria_notebooks_20261023.md`. Hallazgos medidos [V]:
1. **Fuga del scaler del LSTM v1 (Fase3 celda 8):** reescalando las 37.254 secuencias de test con un scaler ajustado solo con train (mismo autoencoder), el error medio pasa de 0,1225 a 0,1540, Spearman 0,9915, y **147 predicciones binarias cambian** con el umbral vigente (1.558 → 1.411 anomalías). Es una medida de sensibilidad, no un reentrenamiento. Script: `scripts/analysis/auditoria_fuga_scaler_lstm.py`.
2. **Fuga del scaler de IsolationForest (Fase3 celda 11):** escalas cambian hasta 11,6 %; sobre 12.236 días de test, **7 predicciones cambian** (99 → 92 anomalías). Script: `auditoria_fuga_scaler_iso.py`.
3. **Particiones distintas:** 47 de los 57 uids HOLDOUT evaluados están en `train` del LSTM v1 (0 en val y test), coherente con `manifest.json` (`HOLDOUT_sin_insample_v1: 10`). HOLDOUT solo se usó para pertenencia al split, no para métricas.
4. **UTC vs Europe/Vienna** (8.497.617 eventos, 61.284 usuario-días): 2,90 % de eventos cambian de fecha; `avg_hour` se corre 1,67 h de media; `off_hours_ratio` cambia en 48 % de los usuario-días y en más de 0,10 en 33,9 %. Script: `auditoria_tz_utc_vienna.py`.
5. **Cálculo muerto en Fase3 celda 3:** `parse_params` sobre 8,49 M de filas no alimenta nada posterior.
6. **Dependencia oculta:** Fase6 celda 37 lee `tabla_cobertura.csv` de Auditoria2, fuera del orden 1→6.
7. **Fase2 pisaba `data/processed`** por ruta hardcodeada (ahora parametrizable).
8. **`STEP = 33` de Fase1** solo alimenta el EDA; Fase2 en adelante depende de la pasada completa que escribe `user_profile_entropy.csv`.
9. Menores: umbrales de `classify_user` copiados en 3 notebooks; seeds de Fase5 v1 sin determinismo [I].
10. **Paridad con la API [V]:** re-ejecutar Fase3 en sandbox reproduce bit a bit `lstm_sequences.npy`, `isoforest_features.parquet`, `sequence_uid_map.pkl`, `type_encoding.pkl` y ambos scalers de producción.
11. **Regresión offline/online [V]:** `run_regression_test.py` sin cambios terminó con `FALLO: 6 discrepancia(s)`, las **mismas 6 conocidas** de `sesion_higiene_pipeline_20261006.md` (5 de `digital-harlequin…` por el blend personal; convergencia de `big-maroon…` 33,992771 vs 50,525383, idéntica). 23 casos [WARMUP] esperados. Ninguna discrepancia nueva.

## 3. Memoria en 16 GB (Fase 2)
Cambios solo detrás de variables de entorno (default idéntico). Aplicados con `scripts/analysis/aplicar_flags_memoria.py` (idempotente; conserva CRLF de Fase2 y formato JSON; diff de 3 + 16 + 2 líneas):
- `PFI_PROCESSED_DIR` (Fase2): directorio de salida.
- `PFI_LOW_MEM=1` (Fase3): lee solo `uid,time,type,location_country`, omite `parse_params`, arma secuencias con `groupby`. `PFI_MAX_VALID_FILES` limita parquets para medir en partes.
- `PFI_LOW_MEM=1` (Fase5): `mmap_mode='r'`.

Mediciones [V] (`scripts/analysis/medir_ram.py`; la regresión corría en paralelo, tiempos orientativos):
| Prueba | Antes | Después |
|---|---|---|
| Fase3, 3 de 17 parquets | 6,32 GB, 366 s | 1,64 GB, 27 s; salidas idénticas bit a bit |
| Fase3 completa, 8,49 M eventos | no medida con `parse_params` (extrapolación > 16 GB [I]) | 6,30 GB, 112 s; idéntica a `data/feature/*` de producción |
| Fase2, primeros 7 min (cortado) | — | pico 2,43 GB; `data/processed` intacto |
| Fase5, carga celdas 1–3 | 1,47 GB | 1,47 GB con `mmap`: sin ganancia, no se recomienda |

## 4. GPU (Fase 3)
- TF 2.16.1 en Windows nativo no ve la GPU; WSL2 solo tiene `docker-desktop` (sin Ubuntu). **No se instaló nada.**
- CPU [V] (`tiempos_cpu.json`, sin guardar modelos): puntuado de 37.254 secuencias 7,27 s; una época sobre 111.743 secuencias 71,1 s.
- [I] Con 67.375 parámetros la ganancia de una 1660 SUPER sería incierta y el puntuado de `puntuar.py` está dominado por bucles de Python; además la GPU no es determinista y exigiría verificar paridad binaria antes de tocar el gate RF-21. Decisión: seguir en CPU. El procedimiento WSL2 queda documentado en la auditoría §5 y el script `tiempos_lstm_cpu_gpu.py` admite modo `gpu`.

## 5. Cierre (Fase 5)
- Borrador para el informe LaTeX: `seccion_latex_optc_20261023.md` (cita OpTC, doi:10.21227/edq8-nk52). No se tocó el repo PFI-Latex.
- `DATASETS.md` actualizado con los scripts nuevos y la ubicación de las salidas.

## 6. Archivos para commitear (a confirmar)
**Modificados:** `DATASETS.md`, `docs/analysis/piloto_optc_20261023.md`, `scripts/Fase2_limpieza.ipynb`, `scripts/Fase3_engineering.ipynb`, `scripts/Fase5_autoencoders.ipynb`.

**Nuevos:**
- `docs/analysis/auditoria_notebooks_20261023.md`
- `docs/analysis/seccion_latex_optc_20261023.md`
- `docs/analysis/resumen_sesion_controles_optc_notebooks_20261023.md` (este archivo)
- `scripts/optc/controles_optc.py`, `extraer_ecar_detalle.py`, `hash_artefactos.py`
- `scripts/analysis/aplicar_flags_memoria.py`, `auditoria_fuga_scaler_iso.py`, `auditoria_fuga_scaler_lstm.py`, `auditoria_tz_utc_vienna.py`, `medir_ram.py`, `ram_fase5_carga.py`, `tiempos_lstm_cpu_gpu.py`

## 7. Pendiente / fuera de alcance
- Camino de promoción real (Fase1–6 produciendo un modelo nuevo) sigue sin ejercitarse; los flags de memoria se probaron solo en Fase3 completa y Fase2 parcial, no en una corrida 1→6 completa.
- Control B con un único uid medible: poco poder estadístico.
- No se evaluó GPU real (requiere WSL2 + CUDA).
- Como indicó el usuario, estos trabajos son posteriores al 27/10; no se agregaron recortes por plazo.
