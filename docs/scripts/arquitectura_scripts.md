# Arquitectura actual — `scripts/`

Relevamiento del código tal como está hoy. Documento de análisis, no documentación oficial
del proyecto. Ver también [arquitectura_data.md](../data/arquitectura_data.md) y
[arquitectura_models.md](../models/arquitectura_models.md).

**Precondición (depende del entorno).** Todos estos paths son gitignoreados — en un clon
limpio sin los datos locales del equipo, ninguno de `reports/`, `models/`, `scripts/models/`,
`data/processed/`, `data/feature/` ni `data/clue.json` existe, y `data/` solo trae
`user_profile_entropy.csv`. **En este entorno de trabajo, verificado el 2026-08-02**
(inventario completo con tamaños/mtimes en
[diagnostico_pipeline_datos.md](../data/diagnostico_pipeline_datos.md) §1): `data/clue.json`,
`data/processed/`, `data/feature/`, `scripts/models/` y `models/score_hibrido/` están todos
presentes — el pipeline local ya corrió de punta a punta al menos una vez. La única
excepción real es `reports/`, que no existe en este entorno porque ninguna `Auditoria1`-`6`
se ejecutó nunca acá (ver §3.2). `scripts/models/` (los 5 archivos generados por
`Fase4_forest.ipynb`/`Fase5_autoencoders.ipynb`, ver §3.1) sigue siendo el único paso
genuinamente manual del pipeline: no hay comando scripteado para generarlo, solo notebooks
interactivos corridos a mano. Ver [arquitectura_api.md](../api/arquitectura_api.md).

**Los 12 generadores de informe Word que describía una versión anterior de este documento
ya no existen.** Fueron borrados en el commit `74a2454` ("inicio de DB") y quedaron
excluidos explícitamente por `.gitignore:140-141` (`# Generadores de informes .docx (no
aportan valor al sistema)` / `scripts/generar_word_*.py`). No se documentan como código
activo; ver la nota histórica en §9.

---

## 1. Propósito y responsabilidad

`scripts/` es la carpeta de **herramientas de línea de comandos**: escenario de riesgo para la
demo en vivo, ensayo del guion sin tocar la máquina, replay de historiales reales contra la
API, test de regresión obligatorio, extracción de datos del dataset crudo y exportación de
artefactos de referencia. Además contiene los notebooks del pipeline de entrenamiento
(`Fase1`-`Fase6`) y las auditorías de validación (`Auditoria1`-`Auditoria6`) — inventario y
orden de ejecución completos en §3.

**Particularidad estructural:** `scripts/` **no es solo una carpeta auxiliar**. Los módulos
`_score_common.py` y `_audit_common.py` son dependencias de **runtime de la API**:
`api/app/scoring/artifacts.py:22-26` inserta `scripts/` en `sys.path` para importarlos.

**Qué NO hace (límites explícitos frente a las otras carpetas):**

- **No ejecuta enforcement.** `demo_exfil.py` es la *víctima* del enforcement, no su ejecutor;
  `ensayo_demo_pep.py` solo imprime qué acción dispararía el PEP, sin tocar la máquina.
- **No implementa lógica de scoring en producción**, con la excepción declarada de
  `_score_common.py`, que es la biblioteca compartida que la API reusa en lugar de duplicar
  las fórmulas.
- **No sirve endpoints.** Todos son procesos de un solo disparo.
- **No corre continuamente.** Ningún script tiene loop infinito ni scheduler.
- **No mantiene estado propio entre corridas**, salvo los archivos que produce en disco.

---

## 2. Inventario de archivos

Excluidos de esta tabla: `scripts/__pycache__/` (ya no existe, ver §9) y los 12 notebooks
`.ipynb` (`Fase1`-`Fase6`, `Auditoria1`-`Auditoria6`), documentados aparte en el nuevo §3.
`scripts/models/` tampoco entra acá (son los binarios entrenados, no scripts) — sí existe en
este entorno de trabajo (5 archivos, ver §3.1 y
[arquitectura_models.md](../models/arquitectura_models.md) §3), aunque está gitignoreado y no
viene en un clon limpio.

### Demo y ensayo

| Archivo | Qué hace |
|---|---|
| `demo_exfil.py` | Escenario de riesgo de la demo en vivo: genera actividad de exfiltración real sobre la carpeta vigilada y, opcionalmente, activa el país simulado. **Exclusivo de demo.** |
| `ensayo_demo_pep.py` | Ensayo in-process del guion de demo contra el motor real, con Redis falso. No toca la máquina ni la red. **Exclusivo de demo/verificación.** |

### Replay y validación

| Archivo | Qué hace |
|---|---|
| `simulator.py` | Replayer HTTP: reproduce historiales reales ya extraídos contra una API de scoring levantada. |
| `run_regression_test.py` | Test de regresión obligatorio de la Fase 7: replay in-process y comparación contra los scores offline documentados. |

### Pipeline de datos y artefactos

| Archivo | Qué hace |
|---|---|
| `extract_user_events.py` | Extrae con DuckDB, desde `data/clue.json` (14.8 GB), el historial completo de 3 uids y lo escribe como `.jsonl`. |
| `export_train_references.py` | Persiste las distribuciones de referencia de train (IsoForest y LSTM) que `to_risk_percentile` necesita. |

### Bibliotecas compartidas (sin `__main__`)

| Archivo | Qué hace |
|---|---|
| `_score_common.py` | Matemática del score híbrido: `to_risk_percentile` (`_score_common.py:31`), `combine_weighted_average` (`:41-42`, la única de las tres funciones de combinación que la API usa — `combine_max`/`combine_noisy_or`, `:45-52`, son código muerto respecto de la API, ver §9), `apply_temporal_decay` (`:55`), `assign_nivel` (`:78`), `assign_nivel_con_piso` (`:85`), `DEFAULT_THRESHOLDS` (`:21`) y `NIVEL_ORDEN` (`:28`). **Importado por la API.** |
| `_audit_common.py` | Recarga read-only del pipeline LSTM de Fase 5: `load_autoencoder` (`_audit_common.py:44`), `build_get_target` (`_audit_common.py:48`) y `reconstruction_error` (`_audit_common.py:60`), **importadas por la API**; `load_lstm_split_arrays` (`_audit_common.py:16`) solo la usan los notebooks de auditoría (código muerto respecto de la API, ver §9). |

### Residual

| Archivo | Qué hace |
|---|---|
| `DuckClue1.py` | 30 líneas de exploración DuckDB ad-hoc. Sin funciones, sin guarda `__main__`. Superado por `extract_user_events.py`. |

### Dato presente en `data/`

`data/user_profile_entropy.csv` es un archivo de `data/`, no de `scripts/` — descripción
completa (quién lo genera, quién lo lee, por qué es el artefacto más reciente de todo el
pipeline) en [arquitectura_data.md](../data/arquitectura_data.md) §3.3.

---

## 3. Pipeline `Fase1`–`Fase6` y `Auditoria1`–`Auditoria6`

Verificado por lectura directa de las celdas de los 12 notebooks + inventario real de
filesystem (tamaños/mtimes) — **no se re-ejecutó ningún notebook en esta sesión de
documentación** (reentrenar de verdad el IsoForest/LSTM no está verificado en este entorno:
requiere TensorFlow y del orden de minutos-horas de cómputo). Detalle completo, con líneas de
celda y el análisis de staleness entre estos artefactos, en
[diagnostico_pipeline_datos.md](../data/diagnostico_pipeline_datos.md); esta sección resume
solo lo necesario como inventario de scripts.

### 3.1 Notebooks de entrenamiento (orden obligatorio)

| Notebook | Lee | Escribe | Qué hace |
|---|---|---|---|
| `Fase1_analisis.ipynb` | `data/clue.json` | `data/user_profile_entropy.csv` | Parseo línea a línea del CLUE-LDS crudo, features de entropía de comportamiento por usuario. Idempotente (muestreo determinístico, sin random). |
| `Fase2_limpieza.ipynb` | `data/clue.json`, `data/user_profile_entropy.csv` | `data/processed/clean_{valid,service_account,low_activity,anonymous_ip}_NNN.parquet` (chunks de 500.000 filas) | Clasifica usuarios por volumen de eventos (`valid`/`service_account`/`low_activity`) y por `uidType` (`anonymous_ip`). **Único punto del pipeline con riesgo real de mezcla**: si una corrida nueva genera menos chunks que la anterior, los sobrantes de numeración alta no se borran solos. |
| `Fase3_engineering.ipynb` | `clean_valid_*.parquet`, `clean_low_activity_*.parquet` (vía `glob`, no nombre fijo) | `data/feature/{type_encoding.pkl, lstm_sequences.npy, sequence_uid_map.pkl, scaler_lstm.pkl, isoforest_features.parquet, scaler_isoforest.pkl}` | Feature engineering para ambos modelos. El `glob` no distingue chunks viejos de nuevos: hereda cualquier contaminación que haya dejado Fase2. |
| `Fase4_forest.ipynb` | `data/feature/isoforest_features.parquet` | `scripts/models/{isolation_forest.joblib, isoforest_test_results.parquet}` | Entrena `IsolationForest` (`n_estimators=200, contamination=0.02`), split temporal por cuantil 0.8. Idempotente (`random_state=42`). |
| `Fase5_autoencoders.ipynb` | `data/feature/{lstm_sequences.npy, sequence_uid_map.pkl, type_encoding.pkl, scaler_lstm.pkl}` | `scripts/models/{lstm_autoencoder.keras, lstm_threshold.pkl, lstm_split_users.pkl}` | Entrena el LSTM autoencoder (`seq_len=50`), split usuario-level 70/15/15, umbral = percentil 95 del error de reconstrucción. Split reproducible (`seed=42`), pero TF/oneDNN no garantiza reproducibilidad bit-a-bit en CPU — el umbral varía ~6% entre corridas equivalentes (documentado por `Auditoria4`). Necesita `--ExecutePreprocessor.timeout=-1` para correr headless vía `nbconvert` (el timeout default de 1800s no alcanza). |
| `Fase6_score_hibrido.ipynb` | `user_profile_entropy.csv`, `data/feature/*`, `scripts/models/*` (reload completo desde disco), `reports/auditoria_pre_score_hibrido/02_cobertura_cruzada/tabla_cobertura.csv` | `data/processed/score_hibrido/*`, `models/score_hibrido/config_score_hibrido.json`, reportes bajo `reports/score_hibrido/` y `reports/auditoria_pre_score_hibrido/` | Combina IsoForest+LSTM en el score híbrido, fija `W_ISO=0.5`/`VIDA_MEDIA_DIAS=3.0`. **No escribe nada en `scripts/models/`** (solo lectura de los modelos ya entrenados). Tiene un `assert` en duro contra `tabla_cobertura.csv` — si `Auditoria2` no corrió antes, esta celda falla. |

### 3.2 Auditorías (`Auditoria1`–`Auditoria6`) — validación read-only, no entrenan nada

| Notebook | Qué valida | Bloqueante para |
|---|---|---|
| `Auditoria1_usuarios_faltantes.ipynb` | Por qué 57 de 291 usuarios `valid` no generaron secuencia LSTM (234 con secuencia) | Nada aguas abajo |
| `Auditoria2_cobertura_cruzada.ipynb` | Cruce de cobertura IsoForest vs LSTM, produce `tabla_cobertura.csv` | **`Fase6`**, que hace `assert` contra su salida |
| `Auditoria3_normalizacion_scores.ipynb` | Normalización percentil (rank-based), correlación Spearman entre ambos modelos | Nada |
| `Auditoria4_train_val_loss.ipynb` | Gap train/val loss del LSTM (confirma que es un artefacto de running-average de Keras, no leakage) | Nada |
| `Auditoria5_muestra_cualitativa.ipynb` | Muestra estratificada (p90-p95 error de reconstrucción) para inspección manual | Nada |
| `Auditoria6_baseline_zscore.ipynb` | Compara IsoForest contra un baseline z-score univariado sobre `n_events` | Nada |

Las 6 sobrescriben CSV/PNG por nombre fijo bajo `reports/auditoria_pre_score_hibrido/` —
ninguna acumula ni requiere borrado previo. **En este entorno de trabajo ninguna de las 6 se
ejecutó nunca** (`reports/` no existe) — lo que explica por qué `Fase6` fallaría hoy si se
re-ejecutara desde cero sin correr antes `Auditoria2`.

### 3.3 Orden de ejecución para una corrida completa desde cero

```
Fase1 → (borrar los 103 clean_*.parquet) → Fase2 → Fase3 → Fase4 → Fase5
      → Auditoria1 → Auditoria2 (bloqueante) → Fase6
      → Auditoria3–6 (orden libre entre sí, no bloquean nada)
      → export_train_references.py (siempre al final — lee la salida de Fase6)
```

`export_train_references.py` no reentrena nada: relee las salidas ya calculadas de `Fase6` y
exporta `models/score_hibrido/{iso_train_reference.pkl,
lstm_user_mean_error_train_reference.pkl, config_score_hibrido.json}` — ver §4.6.

Por qué este orden y qué borrar en escenarios parciales (p. ej. corregir solo `Fase2` sin
tocar `Fase1`), con el análisis completo de qué artefacto quedó desactualizado respecto a
cuál: [diagnostico_pipeline_datos.md](../data/diagnostico_pipeline_datos.md) §5–§6.

---

## 4. Flujo de ejecución principal

Cada script es un flujo independiente. Se describen por separado.

### 4.1 `demo_exfil.py` — escenario de riesgo de la demo

```
python scripts/demo_exfil.py
python scripts/demo_exfil.py --vpn RU
```

`main()` (`demo_exfil.py:79-101`):

1. Chequeo previo: si `--carpeta` no es un directorio → stderr + `return 1`
   (`demo_exfil.py:81-83`).
2. Encabezado por consola (`demo_exfil.py:85-88`).
3. Por cada ciclo `1..--ciclos` (`demo_exfil.py:90-98`):
   - Si `--vpn` está seteado y el índice coincide con `--vpn-desde-ciclo`, escribe el código
     de país en `COUNTRY_OVERRIDE_FILE` (`demo_exfil.py:91-93`).
   - `ciclo_exfiltracion(carpeta, indice, pausa)` (`demo_exfil.py:43-63`):
     crear `dump_NN.dat` → pausa → reescribir al doble de tamaño → pausa → lanzar proceso
     auxiliar efímero → renombrar a `dump_NN.tmp` → pausa → borrar → pausa.
   - Un `PermissionError` significa que el agente ya denegó la carpeta: imprime
     `"ACCESO DENEGADO"` y **retorna 2** (`demo_exfil.py:96-98`).

`_lanzar_auxiliar()` (`demo_exfil.py:33-40`) lanza `python -c "import time; time.sleep(2.5)"`
solo para producir las señales `app_enabled` / `app_disabled`; sin ese par de señales el
agregado diario se queda en 6 tipos distintos y el escenario no llega a `alto`
(`demo_exfil.py:34-38`). `VIDA_AUXILIAR_SEG = 2.5` debe superar el `--poll-interval` del
agente (`demo_exfil.py:30`).

**Resultado observable esperado:** el agente detecta la ráfaga, el PDP escala a `alto` y el
agente **termina este proceso** — la ventana de consola desaparece en vivo. Si sobrevive todos
los ciclos, imprime `"exfiltracion completada (el agente no intervino)"` y sale 0.

**Acoplamiento clave:** el literal `demo_exfil` en `sys.argv` es lo que matchea la allowlist
del agente (`agent/config.py:22`). Advertido en `demo_exfil.py:8-9`.

### 4.2 `ensayo_demo_pep.py` — ensayo sin tocar la máquina

```
python scripts/ensayo_demo_pep.py
python scripts/ensayo_demo_pep.py --hora-art 16
python scripts/ensayo_demo_pep.py --sin-override
```

`os.environ.setdefault("SCORING_FAKE_REDIS", "1")` se ejecuta en `ensayo_demo_pep.py:39`,
**antes** de importar la app. Los `sys.path.insert` de `ensayo_demo_pep.py:41-43` y el orden
de imports (`app.scoring.main` antes que pandas, `ensayo_demo_pep.py:47-49`) resuelven el
problema de DLL de TensorFlow en Windows.

`main()` (`ensayo_demo_pep.py:105-167`):

1. Calcula el reloj base: si `--hora-art`, simula ese reloj de máquina
   (`ensayo_demo_pep.py:109-110`); luego, salvo `--sin-override`, aplica
   `base_simulada(--hora-simulada)` (`ensayo_demo_pep.py:111`). El chequeo central del ensayo
   es que con el override activo el resultado **no dependa** de `--hora-art`
   (`ensayo_demo_pep.py:7-10`).
2. `construir_guion(ciclos_exfil, ciclos_vpn)` (`ensayo_demo_pep.py:74-84`):
   `session_started` + 4×(`file_written`, `app_enabled`) de calentamiento + 1 `app_enabled`
   (arranque de demo_exfil) + `--ciclos-exfil` × el ciclo de 6 eventos
   (`ensayo_demo_pep.py:57-58`) + marcador `__vpn__` + `--ciclos-vpn` ciclos más.
3. `with TestClient(app)`: setea `X-API-Key` si hay `SCORING_ADMIN_KEY`
   (`ensayo_demo_pep.py:119-121`) y hace `POST /usuarios/ensayo-pep/reset`
   (`ensayo_demo_pep.py:122`).
4. Postea cada evento sintético separado por 45 s (`ensayo_demo_pep.py:139`) e imprime score,
   nivel y la acción que dispararía el PEP según `acciones_previstas()`
   (`ensayo_demo_pep.py:62-71`), derivada de las constantes reales de `agent.enforcement`.
5. `GET /usuarios/ensayo-pep/score` para la cobertura final (`ensayo_demo_pep.py:151`).
6. Resumen: primer evento que alcanza cada nivel; aviso si `n >= 50` (se completa un chunk
   LSTM y el score deja de ser IsoForest puro, `ensayo_demo_pep.py:159-161`);
   **exit 1 si nunca se alcanzan `alto` y `critico`** (`ensayo_demo_pep.py:162-165`).

**No hace red, no toca Redis real, no escribe archivos, no toca la máquina.**

### 4.3 `simulator.py` — replay HTTP contra una API levantada

```
python scripts/simulator.py --uid sin-lstm --dry-run
python scripts/simulator.py --uid sin-lstm --speed 5
```

`main()` (`simulator.py:139-168`):

1. Si `--target upstash`, emite un `logger.warning` (`simulator.py:143-148`).
2. `resolve_uid()` (`simulator.py:63-64`) traduce el preset a uid real usando `PRESETS`
   (`simulator.py:54-58`); un uid desconocido se usa tal cual.
3. `load_events()` (`simulator.py:71-88`) lee
   `reports/score_hibrido/regresion_fase7/{uid}.jsonl` línea por línea, aplicando
   `--max-date` y `--max-events`.
4. `with ScoringClient(api_url, api_key)` — **la misma clase que usa el agente**
   (`agent/api_client.py`), importada tras el `sys.path.insert` de `simulator.py:44-48`.
5. `replay()` (`simulator.py:100-117`): por cada evento, `sleep_between()`
   (`simulator.py:91-97`) respeta el delta real escalado por `--speed` (1 día real = X
   segundos de wall-clock); con `--dry-run` solo loguea; si no, `post_event()` y loguea score,
   nivel y cobertura.
6. Resumen final con enviados/total y tiempo transcurrido.

**Asume estado fresco por uid** (`simulator.py:12-20`): reproducir el mismo uid sobre estado
ya poblado compone los valores. Hay que resetear antes.

### 4.4 `run_regression_test.py` — test de regresión de Fase 7

```
python scripts/run_regression_test.py
```

Sin argumentos. `SCORING_FAKE_REDIS=1` en `run_regression_test.py:47`; mismo truco de orden de
imports para TensorFlow (`run_regression_test.py:55-60`).

`main()` (`run_regression_test.py:194-221`):

1. Lee `reports/score_hibrido/ejemplos_decaimiento.csv` y
   `data/processed/score_hibrido/score_hibrido_final.csv`, y arma el mapa de cobertura offline
   (`run_regression_test.py:195-199`).
2. Por cada uid documentado: `replay()` (`run_regression_test.py:95-120`), que llama
   `reset_state(uid)` primero, postea todos los eventos y agrupa por día calendario tomando
   `.last()` — el último valor del día equivale al día ya cerrado.
3. `compare_documented_dates()` (`run_regression_test.py:123-159`) clasifica cada fecha como
   `OK`, `MISMATCH` (falla real: solo cuando la cobertura **offline** es `parcial`) o
   `WARMUP` (esperado, con el porqué en `run_regression_test.py:24-39`).
4. `check_full_history_convergence()` (`run_regression_test.py:162-191`): replay del historial
   completo (~59 k eventos) del uid data-rich y comparación con `FULL_HISTORY_TOLERANCE = 0.5`.
5. `sys.exit(1)` si hay discrepancias reales (`run_regression_test.py:214-218`).

Prerrequisito declarado (`run_regression_test.py:5-7`): haber corrido antes
`export_train_references.py` y `extract_user_events.py`.

### 4.5 `extract_user_events.py`

Sin CLI. `if __name__` (`extract_user_events.py:64-67`) crea `OUTPUT_DIR` y llama
`extract_uid_events(uid)` para los 3 uids de `REGRESSION_TEST_UIDS`
(`extract_user_events.py:22-26`). La query DuckDB (`extract_user_events.py:36-48`) fuerza el
esquema de columnas explícitamente porque `read_json_auto` se saltea la columna `location`,
que solo aparece en algunos eventos. **Ordena por `id`, no por `time`**, con la razón
detallada en `extract_user_events.py:6-11`. Escribe un `.jsonl` por uid.

### 4.6 `export_train_references.py`

Sin CLI. `if __name__` (`export_train_references.py:44-47`) crea `models/score_hibrido/` y
corre tres exportaciones: `export_iso_train_reference()` lee `isoforest_risk_full.parquet` y
toma el split temporal por cuantil 0.8 (`export_train_references.py:22-30`);
`export_lstm_user_mean_error_train_reference()` lee `lstm_risk_full.parquet` y promedia el
error de reconstrucción por uid del split `train` (`export_train_references.py:33-41`) —
ambas hacen `pickle.dump`; y una tercera que vuelve a escribir `config_score_hibrido.json`
(mismas constantes `W_ISO`/`VIDA_MEDIA_DIAS` que usa `Fase6_score_hibrido.ipynb`, ver
[arquitectura_models.md](../models/arquitectura_models.md) §2.1) — confirmado por inventario
directo de archivos en
[diagnostico_pipeline_datos.md](../data/diagnostico_pipeline_datos.md) §2.

### 4.7 `DuckClue1.py`

Sin guarda `__main__`: **se ejecuta al importarse**. Corre una query DuckDB de 200 filas sobre
`file_path = "data2/raw/clue.json"` (`DuckClue1.py:6`) e imprime el resultado.

---

## 5. Dependencias externas

### Librerías declaradas (`scripts/requirements.txt`)

Todas **pineadas** con versión exacta, no solo pandas/numpy: `pandas==2.2.2`,
`numpy==1.26.4`, `matplotlib==3.8.4`, `seaborn==0.13.2`, `jupyter==1.0.0`,
`ipykernel==6.29.4`, `scikit-learn==1.4.2`, `pyarrow==16.0.0`, `tqdm==4.66.4`,
`python-docx==1.2.0` (remanente de los generadores Word ya borrados, ver §9),
`scipy`, `joblib`, `duckdb==1.5.2`, `tensorflow==2.16.1`, `fastapi==0.104.1`,
`httpx==0.25.1`, `redis==5.0.0`.

**Faltan del manifiesto:** `requests` (usado en `simulator.py:42`) y `psutil` (que llega
transitivamente por `agent.enforcement` en `ensayo_demo_pep.py:52`).

### Servicios externos y recursos por script

| Script | Con qué habla |
|---|---|
| `simulator.py` | API de scoring por HTTP (`POST /eventos`); filesystem de solo lectura. |
| `demo_exfil.py` | **Solo filesystem** y `subprocess` para el proceso auxiliar. Nunca habla con la API. |
| `ensayo_demo_pep.py` | Motor de scoring **in-process** (`from app.scoring.main import app`) + fake Redis en memoria. Sin red, sin disco. |
| `run_regression_test.py` | Motor in-process + fake Redis; lee 2 CSVs y los `.jsonl`. |
| `extract_user_events.py` | DuckDB sobre `data/clue.json` (14.9GB, presente en este entorno — ver §3.1; ausente en un clon limpio). Escribe `.jsonl`. |
| `export_train_references.py` | Lee 2 `.parquet` de `data/processed/score_hibrido/` (presentes en este entorno, salida de `Fase6`). Escribe 2 `.pkl` + 1 `.json` (`config_score_hibrido.json`, ver §4.6). |
| `DuckClue1.py` | DuckDB sobre una ruta inexistente (§9). |

### Variables de entorno

| Variable | Dónde | Uso |
|---|---|---|
| `SCORING_ADMIN_KEY` | `simulator.py:130` (default de `--api-key`), `ensayo_demo_pep.py:119` | Header `X-API-Key` |
| `SCORING_FAKE_REDIS` | **Seteada** por `ensayo_demo_pep.py:39` y `run_regression_test.py:47` | Fuerza el stand-in de Redis |

### Comunicación con las otras carpetas

| Contraparte | Medio |
|---|---|
| `agent/` | **Import directo**: `simulator.py:48` importa `ScoringClient`; `demo_exfil.py:27` importa `COUNTRY_OVERRIDE_FILE` y `DEFAULT_WATCH_DIR`; `ensayo_demo_pep.py:51-52` importa `agent.collectors` y `agent.enforcement` (incluido el privado `_alcanza`). |
| `agent/` | **Archivo compartido**: `demo_exfil.py:92` escribe `country_override.txt`, que el agente lee en cada evento. |
| `agent/` | **Observación out-of-band**: el agente detecta la actividad de `demo_exfil.py` por filesystem y por `psutil`; no hay canal explícito. |
| `api/app/scoring/` | HTTP (`simulator.py`) e import in-process (`run_regression_test.py`, `ensayo_demo_pep.py`). |
| `api/app/scoring/` | **Dependencia inversa**: la API importa `_score_common` y `_audit_common` desde acá. |
| `frontend/` | Ninguno. |

### Rutas de datos y artefactos

`data/clue.json`, `data/feature/*.pkl`, `data/processed/score_hibrido/*.{csv,parquet}`,
`models/score_hibrido/*`, `scripts/models/*`, `reports/score_hibrido/regresion_fase7/*.jsonl`.
Todas derivadas de `REPO_DIR = Path(__file__).resolve().parent.parent`, salvo
`DuckClue1.py:6`, que usa una ruta relativa al directorio de trabajo.

**En un clon limpio, ninguna de estas rutas existe.** En este entorno de trabajo (verificado
2026-08-02, ver §3.1), `data/clue.json`, `data/feature/*`, `data/processed/score_hibrido/*`,
`scripts/models/*` y `models/score_hibrido/*` están todos presentes. La excepción real es
`reports/` completo — no existe en este entorno porque ninguna `Auditoria` corrió nunca acá
(ver §3.2) — lo que incluye `reports/score_hibrido/regresion_fase7/*.jsonl` (salida de
`extract_user_events.py`) y `reports/score_hibrido/ejemplos_decaimiento.csv`. Sin esos dos,
ni `run_regression_test.py` ni `simulator.py` tienen datos reales para reproducir tal cual
está el entorno hoy — haría falta correr `extract_user_events.py` primero.

---

## 6. Estado y persistencia

Ningún script mantiene estado entre corridas en memoria: todos son procesos de un disparo.

| Script | Crea | Borra | Vida del artefacto |
|---|---|---|---|
| `demo_exfil.py` | `{carpeta}/dump_NN.dat`, `dump_NN.tmp` | Sus propios dumps, al final de cada ciclo | Efímeros. **Si el agente mata el proceso a mitad de ciclo quedan huérfanos** — que es el desenlace esperado de la demo. |
| `demo_exfil.py` | `C:/PFI_DEMO/country_override.txt` (`demo_exfil.py:92`) | **Nunca** | **Permanente** hasta `python -m agent.main --revert`. |
| `extract_user_events.py` | `reports/score_hibrido/regresion_fase7/{uid}.jsonl` | Sobrescribe | Permanente. |
| `export_train_references.py` | `models/score_hibrido/{iso_train_reference.pkl, lstm_user_mean_error_train_reference.pkl, config_score_hibrido.json}` | Sobrescribe | Permanente. **La API no arranca sin ellos.** |
| `simulator.py` | Nada en disco | Nada | **Pero muta el estado real en Redis** del uid, vía la API. Persiste hasta un reset. |
| `run_regression_test.py` | Nada en disco | `reset_state(uid)` sobre el fake Redis | Solo en memoria del proceso. |
| `ensayo_demo_pep.py` | Nada | `POST /reset` sobre el fake Redis | Solo en memoria del proceso. |
| `DuckClue1.py` | Nada | Nada | — |

---

## 7. Puntos de configuración

### `demo_exfil.py` (`demo_exfil.py:66-76`) — **exclusivo de demo**

| Flag | Tipo | Default |
|---|---|---|
| `--carpeta` | `Path` | `agent.config.DEFAULT_WATCH_DIR` = `C:/PFI_DEMO/confidencial` |
| `--ciclos` | int | `5` |
| `--pausa` | float | `1.5` s |
| `--vpn` | str\|None | `None` |
| `--vpn-desde-ciclo` | int | `1` |

Constantes: `CONTENIDO` (`demo_exfil.py:29`), `VIDA_AUXILIAR_SEG = 2.5` (`demo_exfil.py:30`).

### `ensayo_demo_pep.py` (`ensayo_demo_pep.py:87-102`) — **exclusivo de demo/verificación**

| Flag | Tipo | Default |
|---|---|---|
| `--hora-art` | int\|None | `None` (hora actual) |
| `--hora-simulada` | int | `11` (`HORA_SIMULADA_DEMO`, `ensayo_demo_pep.py:55`) |
| `--sin-override` | store_true | `False` |
| `--ciclos-exfil` | int | `5` |
| `--ciclos-vpn` | int | `1` |
| `--pais` | str | `"AR"` |
| `--pais-vpn` | str | `"RU"` |

Constantes: `UID_ENSAYO = "ensayo-pep"` (`ensayo_demo_pep.py:54`, sin flag),
`CALENTAMIENTO = 4` (`ensayo_demo_pep.py:56`),
`LIMITE_COBERTURA_LSTM = 50` (`ensayo_demo_pep.py:59`).

### `simulator.py` (`simulator.py:120-136`) — uso normal

| Flag | Tipo | Default |
|---|---|---|
| `--uid` | str | **obligatorio**; presets `sin-lstm` / `completa` / `largo` |
| `--speed` | float | `0.0` (sin demora) |
| `--target` | `local`\|`upstash` | `local` |
| `--api-url` | str | `http://localhost:8001` |
| `--api-key` | str\|None | `os.getenv("SCORING_ADMIN_KEY")` |
| `--dry-run` | store_true | `False` |
| `--max-events` | int\|None | `None` |
| `--max-date` | str\|None | `None` |

### Sin CLI

`run_regression_test.py` (constantes `TOLERANCE = 0.05` en `run_regression_test.py:67`,
`FULL_HISTORY_TOLERANCE = 0.5` en `:71`, `FULL_HISTORY_CONVERGENCE_UID` en `:75`,
`PROGRESS_EVERY = 500` en `:80`), `extract_user_events.py` (`REGRESSION_TEST_UIDS` en
`extract_user_events.py:22-26`), `export_train_references.py` y `DuckClue1.py`.

### Uso normal vs. demo

- **Exclusivos de demo:** `demo_exfil.py` completo (con `--vpn` como la simulación declarada
  de país de salida) y `ensayo_demo_pep.py`.
- **Verificación / desarrollo:** `run_regression_test.py`, `simulator.py`.
- **Pipeline de datos, una sola vez:** `extract_user_events.py`, `export_train_references.py`.

Los pasos operativos de la demo, el orden obligatorio de reversión y por qué
`country_override.txt` debe limpiarse están en [DEMO.md](../../DEMO.md) y `README.md`; no se
reproducen acá.

---

## 8. Manejo de errores y modos degradados

**Aclaración de alcance:** salvo `simulator.py`, ninguno tiene "modos degradados" en el
sentido de la API — son procesos de un disparo que fallan rápido o revientan con traceback.
Se documenta lo que efectivamente hay.

| Script | Manejo |
|---|---|
| `simulator.py` | El más defensivo. `FileNotFoundError` → log + `return 1` (`simulator.py:151-155`); `requests.RequestException` alrededor de todo el replay → log + `return 1` (`simulator.py:164-166`). Un HTTP no-2xx sale por `raise_for_status()` dentro de `post_event` y cae en el mismo handler. |
| `demo_exfil.py` | Chequeo previo del directorio → `return 1` (`demo_exfil.py:81-83`). Solo captura `PermissionError` (`demo_exfil.py:96-98`), que **es el resultado esperado** de la demo, no un error, y devuelve el código 2 para distinguirlo. Cualquier otro `OSError` (disco lleno, ruta bloqueada) sale como traceback. |
| `ensayo_demo_pep.py` | Usa códigos de salida semánticamente: **1 = el guion no alcanza `alto`/`critico`** (`ensayo_demo_pep.py:162-165`). Pero `resp.raise_for_status()` (`ensayo_demo_pep.py:144`) no está protegido: una falla del motor es un traceback. El `POST /reset` de `ensayo_demo_pep.py:122` ignora su status a propósito. |
| `run_regression_test.py` | `sys.exit(1)` ante discrepancias reales (`run_regression_test.py:214-218`), pero no ante fallas de infraestructura: `raise_for_status()` (`run_regression_test.py:107`) y los `read_csv` sin guarda revientan. |
| `extract_user_events.py` | **Ninguno.** Un `data/clue.json` ausente (el caso en un clon limpio; presente en este entorno, ver §3.1) o una query fallida salen como traceback de DuckDB. |
| `export_train_references.py` | **Ninguno.** Si los `.parquet` de entrada faltan (el caso en un clon limpio; presentes en este entorno, ver §3.1): revienta con `FileNotFoundError` sin mensaje propio. |
| `DuckClue1.py` | **Ninguno**, y su ruta hardcodeada no existe (§9). |

No hay ningún `except:` desnudo ni `except Exception:` en los scripts. No hay marcadores
`TODO` / `FIXME` / `HACK`.

---

## 9. Observaciones e inconsistencias detectadas

Sin corregir.

1. **`--vpn-desde-ciclo` compara por igualdad exacta, no "a partir de".**
   `demo_exfil.py:91` usa `indice == args.vpn_desde_ciclo`; el help del flag
   (`demo_exfil.py:75`) dice *"ciclo a partir del cual se activa"*. Con
   `--vpn-desde-ciclo 7 --ciclos 5` el país simulado **nunca se activa, en silencio** —
   ningún ciclo llega a 7. El nombre del flag promete un umbral; el código implementa un
   disparo puntual.

2. **`--target local|upstash` de `simulator.py` es decorativo.** `simulator.py:143-148` solo
   emite un `logger.warning`; ninguna rama del código cambia. El backend real es aquel contra
   el que ya esté configurada la API en marcha. Un usuario que pase `--target local` contra
   una API apuntada a Upstash no obtiene ninguna protección, pese a que el docstring
   (`simulator.py:8-10`) lo presenta como el interruptor de seguridad.

3. **`DuckClue1.py` es código muerto con una ruta rota.** `DuckClue1.py:6` usa
   `"data2/raw/clue.json"`; el repositorio nunca tuvo `data2/` — la ruta está rota
   independientemente de que `data/clue.json` sí exista en este entorno (ver §3.1). Además
   no tiene guarda `__main__`, así que importarlo dispara una query de 200 filas. Superado
   por `extract_user_events.py`.

4. **El default de `--ciclos` contradice la documentación.** `demo_exfil.py:69` usa `5`,
   mientras `README.md:189-190` y `DEMO.md:215` indican `--ciclos 2` o `3` porque 5 ciclos
   "sólo entran si la máquina está realmente quieta". El valor seguro no es el default.

5. **`demo_exfil.py` escribe `country_override.txt` y no tiene ninguna ruta de limpieza.**
   `demo_exfil.py:92` lo crea; nada en el script lo borra, ni siquiera en el camino de salida
   0. `DEMO.md:338-340` describe explícitamente el modo de falla resultante (el uid se va a
   `critico` en cada corrida siguiente). Una corrida con `--vpn` que termina normalmente deja
   la máquina armada.

6. **Import de un símbolo privado cruzando el límite de módulo.** `ensayo_demo_pep.py:52`
   importa `_alcanza` de `agent.enforcement`.

7. **`replay()` duplicado con semánticas distintas.** `simulator.py:100-117` y
   `run_regression_test.py:95-120` son dos loops independientes sobre el mismo formato
   `.jsonl`: el segundo resetea el estado y agrupa por día, el primero no. Además
   `--max-date` tiene semántica opuesta entre ambos: `simulator.py:83-84` usa `continue`
   (salta el evento y sigue leyendo el archivo entero), `run_regression_test.py:89-90` usa
   `break` (corta la lectura). Y `simulator.py:67 parse_time` duplica el parseo de
   timestamps que también existe en `api/app/scoring/features.py:37-38`.

8. **Bootstrap manual de `sys.path`, con órdenes y contenido distintos en cada script.**
   `simulator.py:44-46` y `demo_exfil.py:23-25` insertan `REPO_DIR`; `ensayo_demo_pep.py:41-43`
   inserta `api/` y luego `REPO_DIR`; `run_regression_test.py:49-51` inserta **solo** `api/`,
   sin `REPO_DIR` — asimetría que no está declarada en ningún comentario. Dos de los cuatro
   llevan además el mismo comentario copiado sobre importar TensorFlow antes que pandas en
   Windows (`run_regression_test.py:55-58`, `ensayo_demo_pep.py:47-48`).

9. ~~`scripts/__pycache__/` está commiteado~~ — **obsoleta**: no existe en el working tree
   (gitignoreado por `.gitignore:10`) y `git ls-files scripts` no lo lista.

10. **(Resuelto)** `scripts/requirements.txt` estaba desactualizado y mezclaba idiomas.
    Corregido: comentarios traducidos al español, el comentario sobre `fastapi`/`redis`/`httpx`
    ahora aclara que también los usa `ensayo_demo_pep.py`, y se agregaron `requests>=2.32` y
    `psutil>=7.0`.

11. **Tres documentos, tres juegos de números para la misma medición.** El docstring de
    `ensayo_demo_pep.py:15-18` documenta la curva sin override como
    `06:00 → bajo 6.5 · 11:00 → 16.6 · 16:00 → 62`, mientras `README.md:131-136` y
    `DEMO.md:41-46` usan `09:00 → 6.5 · 11:00 → 17-24 · 16:00 → 76`. Sigue divergente.

12. **`ensayo_demo_pep.py` fija `UID_ENSAYO = "ensayo-pep"` sin flag**
    (`ensayo_demo_pep.py:54`), mientras la demo del README usa `demo-pfi`
    (`README.md:147`). El ensayo no se puede apuntar al uid que efectivamente se usa en la
    defensa.

13. **`extract_user_events.py` tiene los 3 uids hardcodeados** (`extract_user_events.py:22-26`)
    y no acepta argumentos: agregar un uid de prueba exige editar el script.

14. ~~`generar_word_migracion_upstash.py` escribe en la carpeta de otro informe~~ —
    **obsoleta**: los 12 generadores Word ya no existen en el repo (ver cabecera del
    documento).

15. **La API depende de `scripts/` en runtime.** `api/app/scoring/artifacts.py:21-26` inyecta
    `scripts/` en `sys.path` para importar `_score_common` y `_audit_common`. Es una decisión
    declarada (no duplicar las fórmulas), pero significa que `scripts/` no puede tratarse como
    carpeta descartable de desarrollo: mover o renombrar esos dos archivos rompe la API. Las
    constantes de ruta de `_score_common.py:12-19` (`SCRIPTS_DIR`, `REPO_DIR`, `FEATURE_DIR`,
    `ISOFOREST_MODEL_DIR`, `OUTPUT_DATA_DIR`, `OUTPUT_MODEL_DIR`, `OUTPUT_REPORT_DIR`) son
    API pública del módulo: `export_train_references.py:18-19` depende de `sc.REPO_DIR` y
    `sc.OUTPUT_MODEL_DIR`.

16. **`_score_common.DEFAULT_THRESHOLDS` es una cuarta copia de los umbrales.**
    `_score_common.py:21-26` los define igual que `models/score_hibrido/config_score_hibrido.json`.
    En el path activo se pasan siempre explícitamente desde `config_store.get_umbrales`, así
    que el default no se usa en producción, pero sigue siendo un valor duplicado que puede
    divergir. Lo mismo con `NIVEL_ORDEN` (`_score_common.py:28`), presente también en
    `api/app/scoring/config_store.py:24` y `agent/enforcement.py:42`.

17. **(Mitigado para el agente, sigue pendiente para `demo_exfil.py`).** Por defecto, ni
    `demo_exfil.py` ni el agente crean `C:\PFI_DEMO\confidencial`; `README.md:108` sigue
    indicando crearla a mano. Ahora `AgentConfig.validate()` (`agent/config.py`) acepta
    `AGENT_AUTO_CREATE_DEMO_DIR=1` para crearla sola (dentro de `DEMO_ROOT`, misma guarda de
    blast radius); sin la env var, sigue abortando igual que antes. `demo_exfil.py:81-83`
    sigue fallando con `return 1` si la carpeta no existe — no fue tocado.

18. **`run_regression_test.py` no tiene CLI ni forma de saltear el tramo largo.** El
    `check_full_history_convergence` (`run_regression_test.py:162`) replica ~59 k eventos
    siempre; contra Redis/Postgres reales el propio código anticipa corridas de horas
    (`run_regression_test.py:77-79`), sin manera de acotarlas. Además `main()`
    (`run_regression_test.py:194-225`) no devuelve `int` y el bloque `if __name__` llama
    `main()` sin `sys.exit()` (`:224-225`) — asimetría con los demás scripts, que sí usan
    `sys.exit(main())`.

19. **`run_regression_test.py` importa `reset_state` de un módulo interno de la API**
    (`from app.scoring.redis_state import reset_state`, `run_regression_test.py:60`, usado en
    `:100`), cruzando el límite HTTP — a diferencia de `ensayo_demo_pep.py:122`, que usa
    `POST /reset`.

20. **`--vpn-desde-ciclo`, `--max-date` y `--max-events` de `simulator.py` interactúan de
    forma no obvia.** `--max-events` (`simulator.py:86-87`) corta con `break` **después** del
    filtro de `--max-date`, así que el conteo es sobre eventos ya filtrados por fecha, no
    sobre el total del archivo.

21. **Divergencia de comportamiento en `ensayo_demo_pep.py`**: el offset horario ART está
    **hardcodeado inline** en dos `print` (`(reloj_real.hour - 3) % 24`,
    `(base.hour - 3) % 24`, `ensayo_demo_pep.py:125-127`) en vez de importar
    `col.ART_UTC_OFFSET_HORAS` (`agent/collectors.py:239`), que el propio script ya podría
    usar. Además `col.base_simulada(args.hora_art, ...)` (`ensayo_demo_pep.py:110`) no tiene
    guarda: un `--hora-art` o `--hora-simulada` fuera de 0..23 revienta con `ValueError` sin
    mensaje propio del script. El `GET /usuarios/{uid}/score` final
    (`ensayo_demo_pep.py:151`) tampoco tiene `raise_for_status` ni guarda: un `KeyError`
    sobre `final['cobertura']` (`:157`) sale como traceback.

22. **Código muerto real en las bibliotecas compartidas.**
    `_audit_common.load_lstm_split_arrays()` (`_audit_common.py:16-41`) no tiene ningún
    llamador fuera de los notebooks de auditoría; la API solo usa `load_autoencoder`
    (`:44-45`), `build_get_target` (`:48-57`) y `reconstruction_error` (`:60-64`). Es
    además la única función que depende de `models/lstm_split_users.pkl` y
    `data/feature/lstm_sequences.npy`. De igual modo, `_score_common.combine_max`
    (`:45-46`) y `combine_noisy_or` (`:49-52`) solo se usan en los notebooks: el path
    activo llama únicamente `combine_weighted_average` (`hybrid_service.py:115`).
