# Diagnóstico del pipeline de datos/modelos (Fase1-6 + Auditorías)

Ver también [arquitectura_data.md](arquitectura_data.md),
[arquitectura_models.md](../models/arquitectura_models.md) y
[arquitectura_scripts.md](../scripts/arquitectura_scripts.md) — este documento es el
análisis de staleness cross-cutting entre los tres; el inventario y orden de ejecución del
pipeline Fase1-6/Auditoria1-6 vive de forma canónica en `arquitectura_scripts.md` §3.

Fecha del diagnóstico: 2026-08-02.
Método: lectura directa de celdas de cada notebook (`.ipynb` completo, no solo nombre/docs) + inventario real de filesystem (`ls`/tamaño/mtime). No se asumió comportamiento a partir de nombres de archivo.

Notebooks localizados en `scripts/`: `Fase1_analisis.ipynb`, `Fase2_limpieza.ipynb`, `Fase3_engineering.ipynb`, `Fase4_forest.ipynb`, `Fase5_autoencoders.ipynb`, `Fase6_score_hibrido.ipynb`, `Auditoria1_usuarios_faltantes.ipynb` … `Auditoria6_baseline_zscore.ipynb` (exactamente 6, no hay más). Módulos compartidos: `scripts/_score_common.py`, `scripts/_audit_common.py`.

---

## 1. Inventario real

### `data/` (raíz)

| Archivo | Tamaño | mtime |
|---|---|---|
| `clue.json` | 14,862,210,499 B (~14.9 GB) | 2022-10-01 05:28:08 |
| `sessions_features.csv` | 90,766,266 B | 2026-04-05 11:00:25 |
| `sessions_features.pkl` | 700,782,428 B | 2026-04-26 20:12:35 |
| `sessions_features_sample.csv` | 77,967 B | 2026-04-26 20:13:01 |
| `summary_of_work.md` | 5,367 B | 2026-04-26 20:13:01 |
| `user_profile_entropy.csv` | 56,213 B | **2026-07-30 18:22:36** |

`clue.json` es la fuente cruda original (2022), estática — no cambia entre corridas. `user_profile_entropy.csv` (salida de Fase1) es el artefacto **más reciente de todo el pipeline**: fue regenerado el 2026-07-30, después de todo lo demás.

### `data/processed/` — conteo exacto por prefijo

103 archivos `clean_*.parquet` en total, todos escritos en la misma ventana de ~14 minutos: **2026-07-17, 14:36 a 14:50**.

| Prefijo | Cantidad exacta | Filas totales (según diagnóstico propio del notebook) |
|---|---|---|
| `clean_valid_*` | **17** (`001`–`017`) | 8,494,589 |
| `clean_service_account_*` | **84** (`001`–`084`) | 41,879,451 |
| `clean_low_activity_*` | **1** (`001`) | 3,000 |
| `clean_anonymous_ip_*` | **1** (`001`) | 145,891 |

**¿Un archivo por usuario o varios usuarios por archivo?** Confirmado leyendo `clean_valid_001.parquet` directamente: 500,000 filas, **86 uids distintos** en ese único archivo (el usuario `little-amber-minnow-reporter` solo aporta 75,830 filas ahí). Es decir: **chunking por cantidad de eventos (500,000 filas por archivo), no por usuario.** El nombre de archivo es un contador secuencial de chunk, no un identificador de uid.

### `data/processed/score_hibrido/`

| Archivo | Tamaño | mtime |
|---|---|---|
| `isoforest_risk_full.parquet` | 1,936,162 B | 2026-07-17 15:52:26 |
| `lstm_risk_full.parquet` | 3,196,746 B | 2026-07-17 15:52:26 |
| `resumen_normalizacion_full.csv` | 173 B | 2026-07-17 15:52:26 |
| `score_hibrido_final.csv` | 4,859,325 B | 2026-07-17 15:52:31 |
| `score_hibrido_final.parquet` | 740,195 B | 2026-07-17 15:52:31 |

### `data/feature/`

| Archivo | Tamaño | mtime |
|---|---|---|
| `type_encoding.pkl` | 943 B | 2026-07-17 15:11:06 |
| `scaler_lstm.pkl` | 641 B | 2026-07-17 15:12:15 |
| `sequence_uid_map.pkl` | 348,057 B | 2026-07-17 15:12:15 |
| `lstm_sequences.npy` | 543,158,528 B | 2026-07-17 15:12:15 |
| `isoforest_features.parquet` | 1,003,533 B | 2026-07-17 15:13:01 |
| `scaler_isoforest.pkl` | 858 B | 2026-07-17 15:13:01 |

### `scripts/models/`

| Archivo | Tamaño | mtime |
|---|---|---|
| `isolation_forest.joblib` | 1,841,848 B | **2026-07-31 16:36:09** |
| `isoforest_test_results.parquet` | 121,852 B | 2026-07-31 16:36:10 |
| `lstm_autoencoder.keras` | 874,373 B | **2026-08-01 08:23:41** |
| `lstm_split_users.pkl` | 41,260 B | 2026-08-01 08:23:41 |
| `lstm_threshold.pkl` | 116 B | 2026-08-01 08:23:41 |

### `models/score_hibrido/`

| Archivo | Tamaño | mtime |
|---|---|---|
| `config_score_hibrido.json` | 476 B | 2026-07-31 14:49:03 |
| `iso_train_reference.pkl` | 392,545 B | 2026-07-31 14:49:03 |
| `lstm_user_mean_error_train_reference.pkl` | 1,455 B | 2026-07-31 14:49:03 |

### `reports/` (salida de Auditoria1-6)

**No existe.** Está en `.gitignore` y, en esta copia de trabajo, la carpeta no fue generada nunca — confirmado con búsqueda recursiva (`find`), cero resultados. Ningún notebook Auditoria1-6 ha producido salida en este entorno. Detalle e implicancia en la sección 4.

---

## 2. Comportamiento real de cada notebook (leído celda por celda)

Grep de `raise`/`assert`/`FileExistsError`/chequeo-de-existencia-antes-de-escribir sobre las 12 notebooks: **cero guards de escritura** en ningún lado (los únicos `assert` que existen son de *validación posterior* en Fase6, no bloquean re-ejecución). Todos los `mkdir` usan `exist_ok=True` (o `parents=True, exist_ok=True`). Ningún notebook depende de estado en memoria de un kernel previo — todos releen sus inputs de disco al arrancar → **todos son seguros para "Restart & Run All" desde cero**, sin excepción.

### Fase1_analisis.ipynb

- Única escritura: `user_profile_df.to_csv('../data/user_profile_entropy.csv', index=False)` — sobrescritura simple, sin chequeo de existencia, sin creación de directorio (asume que `data/` ya existe).
- Idempotente: sí. Muestreo determinístico (`STEP = 33`, no random) + scan completo de `clue.json` → mismo resultado byte-equivalente en cada corrida.
- Sin guards de aborto. Sin dependencia de fases previas — es la fase más upstream.

### Fase2_limpieza.ipynb

- `OUTPUT_DIR.mkdir(exist_ok=True)`.
- Escritura real en `flush_buffer()`:
  ```python
  CHUNK_SIZE = 500_000
  out_path = OUTPUT_DIR / f'clean_{category}_{chunk_counters[category]:03d}.parquet'
  df_chunk.to_parquet(out_path, index=False)   # fallback a .csv si falla
  ```
  `chunk_counters` se reinicia a 0 en cada corrida de la celda. Sobrescritura directa por nombre, sin acumulación.
- `classify_user()`:
  ```python
  def classify_user(row):
      if row['total_events'] > SERVICE_ACCOUNT_VOLUME_THRESHOLD:   # 500_000
          return 'service_account'
      elif row['total_events'] < LOW_ACTIVITY_THRESHOLD:            # 20
          return 'low_activity'
      else:
          return 'valid'
  ```
  (`anonymous_ip` se asigna aparte, por evento, en `clean_record()`, según `uidType == 'ipaddress'` — no viene de `classify_user`).
- Idempotente **con matiz importante**: si dos corridas producen el mismo número de chunks por categoría, la sobrescritura es limpia. Pero si una corrida nueva genera **menos** chunks que la anterior (p. ej. porque `user_profile_entropy.csv` cambió y reclasificó usuarios), los archivos sobrantes de mayor número (`..._015/016/017.parquet`) **no se borran** y quedan mezclados en disco.
- Input: `pd.read_csv('../data/user_profile_entropy.csv')` — releído fresco de disco en cada corrida, dependencia de archivo (no de kernel) con Fase1.

### Fase3_engineering.ipynb

- `OUTPUT_DIR.mkdir(parents=True, exist_ok=True)`.
- Escrituras (todas archivos con nombre fijo, sobrescritura limpia): `type_encoding.pkl`, `lstm_sequences.npy` + `sequence_uid_map.pkl` + `scaler_lstm.pkl`, `isoforest_features.parquet` + `scaler_isoforest.pkl`.
- Input vía glob, no nombre fijo — **este es el punto exacto de riesgo de mezcla**:
  ```python
  valid_files = sorted(glob.glob(str(DATA_DIR / 'clean_valid_*.parquet')))
  low_activity_files = sorted(glob.glob(str(DATA_DIR / 'clean_low_activity_*.parquet')))
  ```
  No lee `clean_service_account_*` ni `clean_anonymous_ip_*`. El glob no distingue "archivos de la corrida actual de Fase2" de "archivos viejos que sobrevivieron" — recoge todo lo que exista con ese prefijo.
- Idempotente en sus propias salidas (nombres fijos). Vulnerable a heredar la contaminación de Fase2 si esta dejó chunks viejos.

### Fase4_forest.ipynb

- `MODEL_DIR.mkdir(exist_ok=True)`. Escribe `isolation_forest.joblib` (`joblib.dump`) y `isoforest_test_results.parquet` — sobrescritura incondicional, sin guard.
- Idempotente (semilla fija `random_state=42`).
- Input único, sin glob: `pd.read_parquet(DATA_DIR / 'isoforest_features.parquet')`.

### Fase5_autoencoders.ipynb

- Escribe `lstm_autoencoder.keras` (`.save()`), `lstm_threshold.pkl`, `lstm_split_users.pkl` — sobrescritura incondicional.
- Idempotente con matiz: split train/val/test usa `np.random.seed(42)` antes del shuffle (reproducible), pero el propio Auditoria4 documenta que "TF/oneDNN no garantiza reproducibilidad bit-a-bit entre runs en CPU" — el umbral (`lstm_threshold`) varía levemente entre corridas (ej. 0.1145 vs 0.1074 recalculado, ~6.2% de diferencia, observado por Auditoria3; y Fase6 registra 0.1117 vs el 0.1084 que el propio Fase5 imprimió). No afecta si hace falta re-ejecutar o no, pero sí implica que "correrlo dos veces" no da resultados bit-idénticos, solo equivalentes dentro de tolerancia.
- Input único: `lstm_sequences.npy`, `sequence_uid_map.pkl`, `type_encoding.pkl`, `scaler_lstm.pkl` — todos por nombre fijo, sin glob.

### Fase6_score_hibrido.ipynb

- Escribe (todo sobrescritura incondicional, nombres fijos, vía `_score_common.py`):
  `data/processed/score_hibrido/{isoforest_risk_full,lstm_risk_full}.parquet`, `resumen_normalizacion_full.csv`, `score_hibrido_final.{parquet,csv}`, `models/score_hibrido/config_score_hibrido.json`, más varios reportes bajo `reports/score_hibrido/` y `reports/auditoria_pre_score_hibrido/`... **No escribe nada en `scripts/models/`** — ese directorio se trata explícitamente como solo-lectura ("Reusamos el modelo ya entrenado, no se reentrena ni se sobrescribe").
- **Dependencia dura confirmada**: hay un bloque de asserts de validación que lee:
  ```python
  # reports/auditoria_pre_score_hibrido/02_cobertura_cruzada/tabla_cobertura.csv
  assert n_completa == esperado_completa == 234, ...
  assert n_parcial == esperado_parcial == 674, ...
  ```
  Ese archivo **no existe** en este entorno (ver sección 4) → si Fase6 se re-ejecuta tal como está escrita hoy, sin correr antes Auditoria1 y Auditoria2, esta celda falla con `FileNotFoundError` o `AssertionError`. El `score_hibrido_final.parquet` que hoy está en disco (07-17) tuvo que haberse generado con una versión anterior del notebook, antes de que se agregara este bloque de asserts — el código actual del notebook y la última ejecución exitosa en disco ya no coinciden.
- Reload completo desde disco de `isolation_forest.joblib`, `lstm_autoencoder.keras`, `lstm_threshold.pkl`, `lstm_split_users.pkl`, `isoforest_features.parquet`, `sequence_uid_map.pkl`, `scaler_isoforest.pkl`, `user_profile_entropy.csv` — nada depende de kernel previo.

### `scripts/export_train_references.py`

- No reentrena nada. Lee **las salidas de Fase6** (`data/processed/score_hibrido/{isoforest_risk_full,lstm_risk_full}.parquet`), no toca `scripts/models/` directamente.
- Escribe `models/score_hibrido/{iso_train_reference.pkl, lstm_user_mean_error_train_reference.pkl, config_score_hibrido.json}` — sobrescritura incondicional, `mkdir(parents=True, exist_ok=True)`.
- Idempotente: sí, 100% determinístico dado el mismo input (constantes `W_ISO`/`VIDA_MEDIA_DIAS` hardcodeadas, comentario explícito: "no son reentrenables, son parametros de combinacion ya elegidos y auditados").
- Nota menor: el texto de `regla_piso.condicion` en el `config_score_hibrido.json` que este script escribe difiere cosméticamente (mismo significado, distinta redacción) del que escribe Fase6 directamente — no afecta lógica, pero si se compara ambos JSON puede confundir.

---

## 3. Análisis de staleness (comparación de timestamps)

| Comparación | Resultado | Interpretación |
|---|---|---|
| `clue.json` vs `data/processed/` | `clue.json` es de 2022, estático — no es la comparación relevante | La comparación real es Fase1 vs Fase2 (ver abajo) |
| `user_profile_entropy.csv` (Fase1, **07-30**) vs `clean_*.parquet` (Fase2, **07-17**) | **Fase2 desactualizada** — Fase1 se regeneró 13 días después de la última corrida de Fase2 | Fase2 nunca se re-corrió tras el último cambio de Fase1 |
| `clean_*.parquet` (07-17 14:50) vs `data/feature/*` (07-17 15:11-15:13) | Fase3 es más nueva — orden correcto, mismo día | Pero hereda la staleness de Fase2 respecto a Fase1 |
| `data/feature/*` (07-17) vs `scripts/models/*.joblib`/`*.keras` (07-31 / 08-01) | Modelos son más nuevos en fecha, pero **entrenados sobre features viejas** (07-17) que ya estaban desactualizadas respecto al Fase1 del 07-30 | El reentrenamiento de Fase4/5 no incorporó la clasificación de usuarios actual |
| `scripts/models/*` (07-31 / **08-01**) vs `data/processed/score_hibrido/*` (Fase6, **07-17**) | **Fase6 muy desactualizada** — su salida es anterior a los modelos actuales de Fase4 y Fase5, que fueron sobrescritos después | `score_hibrido_final.parquet` actual refleja modelos que ya no existen en disco |
| Todo lo anterior vs `models/score_hibrido/*` (`export_train_references.py`, **07-31 14:49**) | Desactualizado doblemente: corrió leyendo el Fase6 viejo (07-17), y además antes de que Fase5 se reentrenara (08-01) | Hay que re-correrlo, y al final de la cadena, no en el medio |

**Conclusión de la cadena:** Fase1 es el artefacto más reciente y autoritativo. Todo lo que viene después (Fase2 → Fase3 → Fase4 → Fase5 → Fase6 → `export_train_references.py`) está desactualizado respecto a él, en cascada, y debe re-ejecutarse en orden.

---

## 4. Auditorías

| Notebook | Qué valida | Inputs clave | Estado |
|---|---|---|---|
| **Auditoria1** (usuarios_faltantes) | Por qué 57 de 291 usuarios `valid` no generaron secuencias LSTM (234 con secuencia vs 291 válidos totales); confirma que los 57 tienen <50 eventos reales, no es una anomalía sin explicar | `user_profile_entropy.csv`, `sequence_uid_map.pkl`, los 17 `clean_valid_*.parquet` | Nunca ejecutada en este entorno (`reports/` no existe) |
| **Auditoria2** (cobertura_cruzada) | Cruce IsoForest vs LSTM por categoría; produce `tabla_cobertura.csv` (234 ambos / 674 solo-isoforest, con asserts) | `user_profile_entropy.csv`, `clean_anonymous_ip_001.parquet`, `isoforest_features.parquet`, `sequence_uid_map.pkl` | Nunca ejecutada — **y Fase6 depende en duro de su salida** |
| **Auditoria3** (normalizacion_scores) | Normalización percentil (rank-based) IsoForest/LSTM, correlación Spearman | `isolation_forest.joblib`, `isoforest_features.parquet`, `isoforest_test_results.parquet`, autoencoder + splits + threshold | Nunca ejecutada; depende de artefactos que hoy están desactualizados (sección 3) |
| **Auditoria4** (train_val_loss) | Investiga gap train/val loss de Fase5 (artefacto de running-average de Keras, no leakage) | autoencoder, `lstm_split_users.pkl`, `lstm_sequences.npy` | Nunca ejecutada; depende de Fase5 actual |
| **Auditoria5** (muestra_cualitativa) | Muestra de errores de reconstrucción extremos + banda p90-p95 para inspección manual | autoencoder, splits, `type_encoding.pkl` | Nunca ejecutada |
| **Auditoria6** (baseline_zscore) | Compara IsoForest contra baseline z-score univariado sobre `n_events` (Jaccard=0.361) | `isoforest_features.parquet`, `isoforest_test_results.parquet` | Nunca ejecutada; depende de Fase4 actual |

Las 6 usan `mkdir(parents=True, exist_ok=True)` y sobrescriben CSV/PNG por nombre fijo — ninguna acumula, ninguna requiere borrado antes de correr. Auditoria3 ya trae tolerancia (~20%) para la no-determinismo de CPU del LSTM, así que no es bloqueante.

---

## 5. Tabla de diagnóstico final

| Fase | ¿Re-ejecutar? | ¿Por qué? | ¿Borrar antes? | Qué borrar exactamente |
|---|---|---|---|---|
| Fase1 | No | Ya es el artefacto más reciente (07-30), nada aguas arriba cambió (`clue.json` es estático) | No | — |
| Fase2 | **Sí** | Desactualizada respecto al `user_profile_entropy.csv` actual (07-30 > 07-17) | **Sí** | Los 103 archivos en `data/processed/clean_valid_*.parquet`, `clean_service_account_*.parquet`, `clean_low_activity_*.parquet`, `clean_anonymous_ip_*.parquet` (riesgo de chunks sobrantes si la nueva corrida genera menos archivos) |
| Fase3 | **Sí** | Depende de la salida de Fase2, que va a cambiar | No | El notebook sobrescribe sus 6 archivos de salida por nombre fijo — no hay riesgo de mezcla, siempre que Fase2 ya se haya limpiado |
| Fase4 | **Sí** | Debe reentrenar sobre `isoforest_features.parquet` corregido | No | `joblib.dump`/`to_parquet` sobrescriben limpio |
| Fase5 | **Sí** | Debe reentrenar sobre `lstm_sequences.npy` corregido | No | `.save()`/`pickle.dump` sobrescriben limpio |
| Auditoria1 | **Sí** | Debe correr antes que Auditoria2, y sus outputs no existen en disco | No | — |
| Auditoria2 | **Sí** | Fase6 tiene un `assert` en duro contra `tabla_cobertura.csv`, que no existe — bloqueante | No | — |
| Fase6 | **Sí** | Su salida actual (07-17) es anterior a los modelos de Fase4/Fase5 vigentes; además fallará si Auditoria2 no corrió antes | No | Sobrescribe sus 5 archivos por nombre fijo |
| Auditoria3 | Recomendado | Valida normalización sobre modelos que van a cambiar; no bloquea nada aguas abajo | No | — |
| Auditoria4 | Recomendado | Valida el gap train/val del LSTM que se va a reentrenar | No | — |
| Auditoria5 | Recomendado | Muestra cualitativa sobre el LSTM que se va a reentrenar | No | — |
| Auditoria6 | Recomendado | Compara baseline contra el IsoForest que se va a reentrenar | No | — |
| `export_train_references.py` | **Sí**, al final | Lee las salidas de Fase6 — debe ser el último paso de toda la cadena | No | Sobrescribe sus 3 archivos por nombre fijo |

---

## 6. Respuestas explícitas pedidas

### Si se re-corren TODAS las fases desde cero, ¿qué hay que borrar antes?

**Solo esto:**
```
data/processed/clean_valid_*.parquet
data/processed/clean_service_account_*.parquet
data/processed/clean_low_activity_*.parquet
data/processed/clean_anonymous_ip_*.parquet
```
Es el único punto del pipeline donde el nombre de archivo es un contador secuencial (no fijo) y donde una corrida nueva puede generar **menos** archivos que la anterior, dejando sobrantes que el glob de Fase3 recoge igual. Todo lo demás (`data/feature/*`, `scripts/models/*`, `data/processed/score_hibrido/*`, `models/score_hibrido/*`, los reportes de auditoría) se puede dejar en su lugar — cada notebook sobrescribe sus archivos de nombre fijo de forma limpia, sin acumulación.

**Orden correcto para una corrida completa:**
1. (Opcional) Fase1 — ya está al día, no hace falta re-correrla.
2. Borrar los 103 `clean_*.parquet`.
3. Fase2 → Fase3 → Fase4 → Fase5.
4. Auditoria1 → Auditoria2 (esta última es bloqueante para Fase6).
5. Fase6.
6. Auditoria3–6 (orden libre entre sí, no bloquean nada).
7. `export_train_references.py` (siempre al final, lee la salida de Fase6).

### Si solo se quiere corregir Fase2 (ej. conteo de usuarios válidos no esperado) sin tocar Fase1

`user_profile_entropy.csv` ya refleja la corrida más reciente de Fase1 (07-30) — no hace falta re-ejecutar Fase1.

Pasos mínimos:
1. Borrar los 103 archivos existentes en `data/processed/` (los 4 prefijos `clean_*`).
2. Re-ejecutar Fase2.
3. Re-ejecutar Fase3 (sus 6 archivos de salida dependen de los `clean_valid_*`/`clean_low_activity_*` nuevos).
4. Re-ejecutar Fase4 y Fase5 (entrenan sobre `data/feature/*`, que cambió).
5. Re-ejecutar Auditoria1 y Auditoria2 (dependen de la clasificación de Fase2/de `sequence_uid_map.pkl` de Fase3).
6. Re-ejecutar Fase6 (depende de todo lo anterior, y de `tabla_cobertura.csv` de Auditoria2).
7. Re-ejecutar `export_train_references.py`.

No hay atajo: aunque el cambio nace en Fase2, todo lo que aguas abajo lee `data/processed/clean_*`, `data/feature/*`, `scripts/models/*` o `data/processed/score_hibrido/*` queda inconsistente si no se recorre la cadena completa.

### ¿Hay riesgo real de mezcla de archivos viejos y nuevos si no se borra nada?

**Sí, pero acotado a un solo punto**: `data/processed/clean_{valid,service_account,low_activity,anonymous_ip}_*.parquet`. El contador de chunk (`_{NNN:03d}`) se reinicia a 0 en cada corrida de Fase2, y Fase3 lee esos archivos con `glob.glob('clean_valid_*.parquet')` sin ningún paso de limpieza previo. Si la corrida nueva de Fase2 genera, por ejemplo, 12 chunks de `valid` en vez de 17, los archivos `clean_valid_013.parquet` a `clean_valid_017.parquet` de la corrida vieja sobreviven y Fase3 los va a leer igual, mezclando datos de dos clasificaciones distintas de usuarios en el mismo dataset de features.

En ningún otro punto del pipeline existe este riesgo: todos los demás outputs (Fase3, Fase4, Fase5, Fase6, Auditoria1-6, `export_train_references.py`) son archivos de nombre fijo que se sobrescriben completos en cada corrida — no hay acumulación ni necesidad de borrado previo.
