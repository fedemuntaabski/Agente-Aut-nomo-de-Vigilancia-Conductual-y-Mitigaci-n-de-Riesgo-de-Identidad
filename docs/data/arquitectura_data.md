# Arquitectura actual — `data/`

Relevamiento del código y del contenido real de la carpeta tal como está hoy. Documento de
análisis, no documentación oficial del proyecto. Para quién genera cada archivo, ver
[arquitectura_scripts.md](../scripts/arquitectura_scripts.md); para quién los consume en
runtime, ver [arquitectura_models.md](../models/arquitectura_models.md) y
[arquitectura_api.md](../api/arquitectura_api.md). Para el diagnóstico de staleness entre
estos artefactos, ver [diagnostico_pipeline_datos.md](diagnostico_pipeline_datos.md).

**Precondición — no viene en un clon limpio, pero en este entorno de trabajo todo está
presente.** `git ls-files data/` solo devuelve dos archivos: `data/summary_of_work.md` y
`data/user_profile_entropy.csv`. Todo lo demás descrito en este documento (`clue.json`,
`data/processed/`, `data/feature/`, `data/sessions_features*`) está gitignoreado
(`.gitignore:34-35,55-57`) — en un clon limpio sin el dataset local copiado a mano, ninguno
de esos paths existe. **En este entorno de trabajo, verificado el 2026-08-02, todos están
presentes** (`clue.json` de 14.9GB, `data/processed/` con 103 parquets, `data/feature/`
completo) — ver inventario exacto con tamaños y mtimes en
[diagnostico_pipeline_datos.md](diagnostico_pipeline_datos.md) §1. Confirmado con
`git check-ignore -v`.

---

## 1. Propósito y responsabilidad

`data/` es el almacén de datasets crudos y derivados que alimenta el pipeline offline de
`scripts/` (`Fase1`–`Fase6`) y, en su subcarpeta `data/feature/`, los artefactos que la API
carga directamente en runtime (vía `api/app/scoring/artifacts.py`).

**Qué NO hace (límites explícitos frente a las otras carpetas):**

- **No se lee en runtime de scoring salvo `data/feature/`.** El resto (`clue.json`,
  `data/processed/`) solo lo consumen los notebooks de `scripts/`, nunca la API en caliente.
- **No tiene lógica propia.** Es solo almacenamiento; toda transformación vive en
  `scripts/Fase*.ipynb`.
- **No es la fuente de verdad operativa.** Eso es Redis (ver `arquitectura_api.md`); `data/`
  es insumo de entrenamiento offline, desconectado del flujo de eventos en vivo del agente.

---

## 2. Dos generaciones de dataset — LANL (legado) vs CLUE-LDS (activo)

Hay dos generaciones de datos superpuestas en la misma carpeta, de origen y vigencia
distintos:

### 2.1 LANL — legado, no consumido por el pipeline actual

`data/summary_of_work.md` (único doc git-tracked de la carpeta) describe un pipeline anterior
sobre el dataset real "Comprehensive Multi-Source Cyber-Security Events" de LANL
(`raw/auth.txt.gz`, `raw/proc.txt.gz`, `raw/redteam.txt.gz`), sesionizado por
`(user, computer)` con corte de 30 minutos de inactividad. Sus salidas:

| Archivo | Contenido |
|---|---|
| `data/sessions_features.csv` (~87MB) | Dataset de sesiones con features + etiqueta red-team |
| `data/sessions_features.pkl` (~669MB) | Mismo dataset, formato pickle |
| `data/sessions_features_sample.csv` (~80KB) | Muestra de 1000 filas |

Incluye 253 sesiones etiquetadas como anómalas sobre 7.6M sesiones totales (~0.003%).
Esas etiquetas son de LANL (`redteam.txt.gz`): **no se usan para entrenar ni para evaluar
los modelos vigentes**, y CLUE-LDS no tiene etiquetas. La evaluación de detección vigente
es el benchmark de escenarios inyectados sobre historiales reales (`scripts/benchmark/`).
**Ningún archivo de `scripts/` referencia estos tres paths** — son un artefacto de una
iteración anterior del proyecto, no forman parte del pipeline `Fase1`–`Fase6` vigente.

### 2.2 CLUE-LDS — activo, fuente real del pipeline vigente

`data/clue.json` (~14GB, JSON Lines, un evento crudo por línea) es el dataset **CLUE-LDS**
(Cloud-based User Entity Behavior Analytics Log Data Set): datos **reales** de usuarios de la
plataforma de almacenamiento en la nube hBOX de Huemer Group (Viena), del 2017-07-07 al
2022-09-29, ~50 M de eventos, con identificadores seudonimizados con nombres descriptivos
(ej. `old-pink-crane-sharedealer`). Licencia CC BY 4.0. Cita: Landauer, M.; Skopik, F.; Höld, G.;
Wurzenberger, M. (2022). *Cloud-based User Entity Behavior Analytics Log Data Set*. Zenodo.
DOI 10.5281/zenodo.7119953. Paper asociado: IEEE BigData 2022,
DOI 10.1109/BigData55660.2022.10020672. Es la fuente
que consumen `scripts/Fase1_analisis.ipynb`, `Fase2_limpieza.ipynb` y
`scripts/extract_user_events.py`. Esquema por línea: `type`, `time`, `uid`, `id`, `uidType`,
`params` — el mismo vocabulario de 44 tipos de evento que produce `agent/collectors.py` en
producción (ver `arquitectura_agent.md`).

**Esta es la única fuente de datos que alimenta el modelo hoy.** Cualquier referencia a "el
dataset" en el resto de la documentación de arquitectura asume CLUE-LDS, no LANL.

---

## 3. Inventario de subcarpetas

### 3.1 `data/processed/` (~1.1GB, salida de `Fase2_limpieza.ipynb`)

104 archivos parquet, clasificados por `classify_user()` (Fase2) en 4 categorías:

| Prefijo | Cantidad | Categoría |
|---|---|---|
| `clean_valid_*.parquet` | 17 | Usuarios normales — insumo real de `Fase3_engineering.ipynb` |
| `clean_service_account_*.parquet` | 84 | Cuentas de servicio |
| `clean_low_activity_*.parquet` | 1 | Baja actividad |
| `clean_anonymous_ip_*.parquet` | 1 | IP anónima (`uidType="ipaddress"`, excluido del scoring — ver `coverage.py`) |

Esquema común (10 columnas): `type, time, uid, id, uidType, role, isLocalIP, location_country,
params_json, entity_category`.

`data/processed/score_hibrido/` — salidas de `Fase6_score_hibrido.ipynb`:
`isoforest_risk_full.parquet`, `lstm_risk_full.parquet`, `resumen_normalizacion_full.csv`,
`score_hibrido_final.{csv,parquet}` (este último es el fixture contra el que corre
`scripts/run_regression_test.py`, ver `arquitectura_scripts.md`).

### 3.2 `data/feature/` (~520MB) — el único subdirectorio que la API lee en runtime

Generado por `Fase3_engineering.ipynb` a partir de `clean_valid_*.parquet`. Cargado
directamente por `api/app/scoring/artifacts.py:28` (`FEATURE_DIR = REPO_ROOT / "data" /
"feature"`):

| Archivo | Uso en runtime |
|---|---|
| `isoforest_features.parquet` | Referencia de features agregadas diarias (entrenamiento, no runtime directo) |
| `lstm_sequences.npy` (~543MB) | Secuencias de entrenamiento del LSTM (no runtime directo) |
| `scaler_isoforest.pkl` | Cargado por la API para normalizar features del IsoForest en vivo |
| `scaler_lstm.pkl` | Cargado por la API para normalizar features del LSTM en vivo |
| `sequence_uid_map.pkl` | Mapeo usuario↔secuencia (entrenamiento) |
| `type_encoding.pkl` | Cargado por la API: traduce `type` de evento a embedding — es el vocabulario cerrado de 44 tipos; un evento fuera de este vocabulario no se computa (ver `arquitectura_agent.md` §collectors) |

### 3.3 Archivos sueltos

- `data/user_profile_entropy.csv` (56KB) — git-tracked, junto a `summary_of_work.md`. Escrito
  por `Fase1_analisis.ipynb`, y sí tiene consumidores dentro del pipeline: lo relee
  `Fase2_limpieza.ipynb` (para clasificar usuarios en `valid`/`service_account`/
  `low_activity`) y `Fase6_score_hibrido.ipynb`. Es además el artefacto más reciente de todo
  el pipeline (mtime 2026-07-30, posterior a todo lo demás — ver el análisis de staleness en
  [diagnostico_pipeline_datos.md](diagnostico_pipeline_datos.md) §3). Nota aparte: pese a que
  `.gitignore` tiene una regla `data/**/*.csv` que debería excluirlo, está trackeado en git —
  probablemente un `git add -f` histórico anterior a esa regla; no investigado más a fondo.

---

## 4. Observaciones

1. **La documentación previa del proyecto (README histórico, `CLAUDE.md`) describe `data/`
   como "dataset estilo LANL"** — es impreciso para el estado actual: LANL es un remanente no
   usado; el dataset activo es CLUE-LDS (`clue.json`). Este documento es la referencia
   corregida.
2. `data/sessions_features.pkl` (669MB) es, junto con `data/feature/lstm_sequences.npy`
   (543MB), de los archivos más pesados del repo — ambos gitignoreados, ninguno se
   distribuye con el código.
3. No hay ningún archivo de licencia ni atribución explícita para `clue.json` ni para el
   dataset LANL dentro de `data/` — confirmar procedencia con el autor antes de publicar o
   redistribuir (ver CLAUDE.md, "Fuera de alcance de este documento").
