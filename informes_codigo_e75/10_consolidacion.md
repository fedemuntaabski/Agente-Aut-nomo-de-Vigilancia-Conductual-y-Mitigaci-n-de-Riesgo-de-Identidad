# E75 / 10: consolidación de la base

Fecha: 2026-10-09. Rama documentación de trabajo previa (no incluida), sin push. Nada con efecto real: ni AWS ni terraform, ni Supabase ni Upstash, ni SMTP ni Gemini. No se copió ningún valor de secreto: los valores se reemplazaron leyéndolos de dentro del propio script, sin imprimirlos.

## 0. Punto de partida (difiere del prompt)

- El prompt pedía la rama desde `integracion/plan-b-75` (`ff2c5dc`) con 101 cambios sin commitear. Al empezar, la rama `revision-codigo-e75` ya tenía **3 commits de hoy** encima de `ff2c5dc`:

  | Commit | Contenido |
  |---|---|
  | `f55268d` | `informes_codigo_documentación de trabajo previa (no incluida) y `01_cobertura.md` |
  | `09cf485` | `_score_common.py`, `_audit_common.py`, notebooks Fase3-6, `export_clue_combinado.py`, `export_train_references.py`, `scripts/benchmark/` y `scripts/evidencia/` (los nuevos) |
  | `cfa154b` | documentación de trabajo previa (no incluida), documentación de trabajo previa (no incluida), `glosario_dominio.md` y 2 docs de documentación de trabajo previa (no incluida) |

- **Decisión del autor** (consultada antes de empezar): documentación de trabajo previa (no incluida) sale de `cfa154b`, conservando esos 3 commits. Los puntos 1a y 1b se verificaron sobre lo ya commiteado.
- Quedaban 84 entradas sin commitear: 76 modificados, `.gitignore` y 7 sin trackear.

Commits de esta sesión (`git log cfa154b..`):

| Commit | Punto | Asunto |
|---|---|---|
| `5eb2852` | 1d | chore(gitignore): ignora data/ entera, snapshot de modelos y checkpoint del gap 5a |
| `dbfec45` | 1c | docs(e75): informes 02-05 y salidas del analisis de modelo |
| `27ded89` | 4 | test(api): un solo criterio de artefactos para los skipif locales |
| `d64d26d` | 5 | docs(seguridad): redacta la App Password de Gmail y quita prefijos de secretos |
| `210a732` | 6 | docs: docstring de notifications y bug de --revert marcado como resuelto |
| (este) | 7 | docs(e75): informe 10 de consolidacion |

Ningún commit lleva atribución. `git status` quedó limpio.

## 1. Clasificación de los cambios

| Grupo | Archivos | Qué se hizo |
|---|---|---|
| a. Código que importa la API | `scripts/_score_common.py` (+38/−7) y `scripts/_audit_common.py` (+13/−6) | Ya estaban en `09cf485`. Verificados: **no cambian el scoring** (§2). Sin [DECISIÓN] |
| b. Notebooks y `scripts/*.py` | Fase3-6, `export_clue_combinado.py`, `export_train_references.py` | Ya estaban en `09cf485`. Son de los dos tipos (detalle abajo). Sin [DECISIÓN] |
| c. Docs y análisis | `informes_codigo_documentación de trabajo previa (no incluida), `informes_codigo_documentación de trabajo previa (no incluida) (329 KB: script, curva csv/md/pdf/png, replay) | Commit `dbfec45` |
| c'. 76 "modificados" en `docs/` y `scripts/*.py` (`caso_*.py`, `catalogo_acciones.py`, `ensayo_*hash_chain.py`, documentación de trabajo previa (no incluida)) | | **Sin diff de contenido**: solo fin de línea (LF en disco, `core.autocrlf=true`; `git diff` vacío). Al stagearlos desaparecieron sin generar cambios. Nada que commitear |
| d. Pesados sin trackear | `scripts/models_snapshot_20261006/` (16 MB), `scripts/evidencia/gap_5a_checkpoint/` (1 GB, `.pkl`) y `scripts/evidencia/gap_5a_full_run.pid` | **Ignorados** (decisión del autor), commit `5eb2852`. El mismo commit agrega `/data/` explícito e incluye el `data/benchmark/` que estaba pendiente |
| e. Los 2 borrados de `data/` | `data/summary_of_work.md y `data/user_profile_entropy.csv` | Ya no figuran como borrados: la `data/` restaurada los trae idénticos a lo commiteado. Nada que hacer |

**Detalle de 1b**, comparando las celdas de código de `ff2c5dc` contra `09cf485`:

- **Experimento v2:** todo está detrás de `PFI_FEATURE_SET=v2`.
  - Fase3: split temporal por secuencia, `log1p` de `time_delta_sec`, sin `country_changed`, scaler ajustado solo con train, hora de Viena y features ISO v2.
  - Fase4: `assert` del corte.
  - Fase5: seeds determinísticas, `lstm_split_seq` y `lstm_history.json`.
  - Fase6: referencia LSTM por secuencia y `feature_set` en el JSON.
- **Rutas:** `../data/feature` y `models` pasan a `sc.FEATURE_DIR` / `sc.ISOFOREST_MODEL_DIR`. Sin `PFI_OUTPUT_ROOT` resuelven al mismo lugar.
- **Higiene del camino v1** (sesión del 06/10):
  - Fase6 reemplaza los `assert == 234 / == 674` fijos por chequeos de partición, porque rompían el pipeline automático con cada uid nuevo.
  - Fase5 protege los índices de ejemplo fijos.
  - `export_clue_combinado.py` filtra fixtures, demos y replays de CLUE-LDS.
  - `export_train_references.py` deja de escribir `config_score_hibrido.json` (su único productor pasa a ser Fase6).
  - Ninguno de estos cambios afecta a los artefactos v1 vigentes ni a la API.

## 2. `_score_common.py` y `_audit_common.py`: diff y veredicto

Diff completo de `ff2c5dc` a HEAD:

```diff
--- a/scripts/_audit_common.py
+++ b/scripts/_audit_common.py
@@ -9,8 +9,10 @@ import pickle
 import numpy as np
 from tensorflow.keras.models import Model, load_model

-FEATURE_DIR = Path(__file__).resolve().parent.parent / "data" / "feature"
-MODEL_DIR = Path(__file__).resolve().parent / "models"
+import _score_common as sc
+
+FEATURE_DIR = sc.FEATURE_DIR      # default: <repo>/data/feature (PFI_OUTPUT_ROOT lo mueve)
+MODEL_DIR = sc.ISOFOREST_MODEL_DIR  # default: <repo>/scripts/models


 def load_lstm_split_arrays() -> dict:
@@ -20,8 +22,12 @@ def load_lstm_split_arrays() -> dict:
         sequence_uid_map = np.array(pickle.load(f))
     with open(FEATURE_DIR / "scaler_lstm.pkl", "rb") as f:
         scaler_lstm = pickle.load(f)
-    with open(MODEL_DIR / "lstm_split_users.pkl", "rb") as f:
-        split_users = pickle.load(f)
+    if sc.FEATURE_SET == "v2":
+        # v2: split temporal por secuencia (Fase3), no por usuario
+        split_seq = np.load(FEATURE_DIR / "lstm_split_seq.npy", allow_pickle=True)
+    else:
+        with open(MODEL_DIR / "lstm_split_users.pkl", "rb") as f:
+            split_users = pickle.load(f)

     n_seq, seq_len, n_feat = X_sequences.shape
     X_flat_original = scaler_lstm.inverse_transform(X_sequences.reshape(-1, n_feat))
@@ -30,8 +36,9 @@ def load_lstm_split_arrays() -> dict:
     X_numeric = X_sequences[:, :, 1:]

     splits = {}
-    for name, uids in split_users.items():
-        mask = np.isin(sequence_uid_map, list(uids))
+    masks = ({name: split_seq == name for name in ("train", "val", "test")} if sc.FEATURE_SET == "v2"
+             else {name: np.isin(sequence_uid_map, list(uids)) for name, uids in split_users.items()})
+    for name, mask in masks.items():
         splits[name] = {
             "X_type": X_type[mask],
             "X_numeric": X_numeric[mask],
--- a/scripts/_score_common.py
+++ b/scripts/_score_common.py
@@ -4,19 +4,50 @@
+import os
 from pathlib import Path

 import numpy as np
 import pandas as pd

 SCRIPTS_DIR = Path(__file__).resolve().parent
-REPO_DIR = SCRIPTS_DIR.parent
-FEATURE_DIR = REPO_DIR / "data" / "feature"
-ISOFOREST_MODEL_DIR = SCRIPTS_DIR / "models"  # artefactos existentes (Fase4/Fase5), solo lectura
-
-OUTPUT_DATA_DIR = REPO_DIR / "data" / "processed" / "score_hibrido"
-OUTPUT_MODEL_DIR = REPO_DIR / "models" / "score_hibrido"
-OUTPUT_REPORT_DIR = REPO_DIR / "reports" / "score_hibrido"
+REPO_DIR = SCRIPTS_DIR.parent  # entradas (data/processed, user_profile_entropy.csv): siempre del repo
+
+FEATURE_SET = os.environ.get("PFI_FEATURE_SET", "v1")
+OUTPUT_ROOT = (REPO_DIR / os.environ.get("PFI_OUTPUT_ROOT", ".")).resolve()
+
+FEATURE_DIR = OUTPUT_ROOT / "data" / "feature"
+ISOFOREST_MODEL_DIR = OUTPUT_ROOT / "scripts" / "models"  # artefactos de Fase4/Fase5
+
+OUTPUT_DATA_DIR = OUTPUT_ROOT / "data" / "processed" / "score_hibrido"
+OUTPUT_MODEL_DIR = OUTPUT_ROOT / "models" / "score_hibrido"
+OUTPUT_REPORT_DIR = OUTPUT_ROOT / "reports" / "score_hibrido"
+
+CORTE_TEMPORAL = "2021-08-02"
+TZ_DATOS = "Europe/Vienna"
+FILE_TYPES_V2 = frozenset({...7 tipos file_*...})
+SHARE_TYPES_V2 = frozenset({...8 tipos shared_*/public_share_*...})
+LOGIN_TYPES = frozenset({"login_attempt", "login_successful", "login_failed"})
+ISO_COLS_V2 = [...8 columnas...]
+LSTM_COLS_V2 = [...7 columnas...]
```

(Las líneas de comentario de `_score_common` y el contenido de los `frozenset` y las listas v2 están abreviados con `...`. El diff exacto sale de `git diff ff2c5dc HEAD -- scripts/_score_common.py scripts/_audit_common.py`.)

**Qué usa la API** (`api/app/scoring/`):

- `apply_temporal_decay`, `assign_nivel`, `assign_nivel_con_piso`, `combine_weighted_average` y `to_risk_percentile` de `_score_common`.
- `build_get_target`, `load_autoencoder` y `reconstruction_error` de `_audit_common`.

**Ninguna de esas funciones cambió.** Las rutas de los artefactos la API las arma sola desde `REPO_ROOT` (`artifacts.py:29-44`), sin usar `FEATURE_DIR`/`MODEL_DIR` de los scripts. Las constantes v2 y `load_lstm_split_arrays` no las usa la API. `.env` no define ninguna `PFI_*`.

**Comprobación**, con el entorno aislado de C0 y dos mirrors en la carpeta temporal (`api/` + artefactos vigentes + los dos módulos de `ff2c5dc` o de HEAD, `SCORING_REPO_ROOT` → mirror, sin `.env`):

| Comprobación | `ff2c5dc` | HEAD |
|---|---|---|
| Suite completa `api/tests` | 220 passed | 220 passed (resultado por test idéntico, `-rA`) |
| Rutas resueltas (`FEATURE_DIR`, `MODEL_DIR`, `OUTPUT_MODEL_DIR`) | `<raíz>/data/feature`, `<raíz>/scripts/models`, `<raíz>/models/score_hibrido` | Iguales |
| Replay de 800 eventos reales por `POST /eventos` (2 uids de `clean_valid_001`, 400 eventos cada uno, fechas corridas en días enteros para pasar el límite de 90 días). Se compararon `risk_score_hibrido`, `nivel_sugerido`, `accion_id`, `cobertura` y `explicacion` | MD5 de la salida `ac31d306` | `ac31d306`: **idéntico byte a byte** |

El replay cubre las dos coberturas (687 completa, 113 parcial) y los cuatro niveles (bajo 19, medio 538, alto 223, crítico 20), con puntajes de 9,0 a 91,5.

**Veredicto:** con el juego v1 vigente no cambian el comportamiento del scoring. Agregan parametrización (`PFI_OUTPUT_ROOT`/`PFI_FEATURE_SET`) que solo usan los notebooks y los scripts. Sin [DECISIÓN].

Matiz: si alguien exportara `PFI_OUTPUT_ROOT` en el entorno del proceso de la API, cambiaría lo que `load_lstm_split_arrays` lee. Igual no tendría efecto, porque la API no llama a esa función.

## 3. Gate de promoción RF-21

**No aparece en esta PC.** Lo busqué (`MARGEN_AUC`, `MARGEN_FPR`, `evaluar_gate`, `benchmark_dev`) en:
- las 154 refs (ramas locales y remotas, tags y `refs/agents/*`);
- los stashes (no hay ninguno);
- los commits colgantes (`git fsck`);
- el working tree;
- con `git log --all -S MARGEN_AUC`.

Solo figura en docs (`cfa154b`: glosario y documentación de trabajo previa (no incluida)*`). Tampoco existe la migración `010_metricas_modelo_gate_benchmark.sql`: `api/app/scoring/sql/` llega hasta `009`. Probablemente esté en la otra PC.

Evidencia de que el gate corrió allá:
- En `data/benchmark/ampliado/` están `gate_vig_vs_vig.log` y `gate_v2_vs_vig.log` (08/10, 10:13 y 10:21) y `{scores,dias,chunks,secuencias}_gate_{candidato,vigente}.parquet`.
- Los `_gate_vigente` son byte a byte iguales a los `_v1` y los `_gate_candidato` a los `_v2`, según el MD5 del Anexo A.

**Problema derivado:** `scripts/benchmark/gate_promocion.py` (ya commiteado en `09cf485`) llama a `metricas_service.evaluar_gate`, que no existe en esta rama. Hoy falla con `AttributeError` y empieza a funcionar cuando llegue el gate. El glosario (`metricas_modelo`) también describe un código que esta rama no tiene.

**Plan de merge** (cuando consigas el código):
1. Traerlo en una rama propia: `git fetch` desde la otra PC, o un bundle o patch.
2. Diff contra documentación de trabajo previa (no incluida) en:
   - `metricas_service.py` (sale `bootstrap_metricas_vigentes`/`get_metrica_vigente`; entra `evaluar_gate`/`comparar_y_promover` nuevo);
   - `main.py:44,93` (import y llamada de `bootstrap_metricas_vigentes` en el lifespan);
   - `reentrenamiento_scheduler.py` (respaldo → `comparar_y_promover(reentrenamiento_id, respaldo)`);
   - la migración `010`.
3. Tests afectados:
   - `api/tests/conftest.py:100` (`mp.setattr(scoring_main, "bootstrap_metricas_vigentes", ...)`) y `test_deploy_flags.py:5,57`. Si el símbolo desaparece, `monkeypatch.setattr` falla con `AttributeError`: hay que sacar esas líneas o reemplazarlas por el símbolo nuevo en el mismo commit del merge.
   - Revisar también `test_reentrenamiento_backup.py`.
4. Correr las 3 suites desde la raíz (§5) y `gate_promocion.py --candidato <copia del vigente>` como humo (necesita `data/benchmark/ampliado/`, que ahora está).
5. La migración `010` la corre el autor a mano. No se toca Supabase.

**[DECISIÓN] pendiente** antes de mergear: revisar el diff real cuando aparezca.

## 4. Estado de `data/` (restaurada de la Papelera, sin cambios)

**a. Inventario completo** en el Anexo A: 204 archivos, 29,3 GB.
- `clue.json` (`c59e85ae`) y `clue_combinado.json` (`dd30665c`): 13,8 GB cada uno.
- `processed/`: 103 parquet (17 `clean_valid`, 84 `clean_service_account`, `clean_anonymous_ip` y `clean_low_activity`), 1,0 GB, todos del 02/09.
- `processed/score_hibrido/`: 5 archivos.
- `feature/`: 6 archivos.
- `benchmark/{base,ampliado,candidatos}`: 86 archivos.
- Los 2 archivos trackeados.

**b. `data/feature/` coincide con el juego vigente**, así que no hizo falta mover nada a `_papelera_no_vigente/`:

| Archivo | Esperado | Encontrado | Fecha |
|---|---|---|---|
| `scaler_isoforest.pkl` | 43e58164 | 43e58164 | 02/09 |
| `scaler_lstm.pkl` | 52e4ae39 | 52e4ae39 | 02/09 |
| `type_encoding.pkl` | f039f8c5 | f039f8c5 | 02/09 |

`isoforest_features.parquet` (`f8aae44c`) y `sequence_uid_map.pkl` (`efd3213a`) también son iguales a los del snapshot. Re-verificados después de la corrida "como CI": no cambiaron.

**c. Referencias de percentil.**
- La API las lee solo de `models/score_hibrido/` (`artifacts.py`, `SCORE_HIBRIDO_MODEL_DIR = REPO_ROOT / "models" / "score_hibrido"`; `paths.py` solo resuelve `REPO_ROOT`). Ahí están `iso_train_reference.pkl` (`f147b1e7`) y `lstm_user_mean_error_train_reference.pkl` (`bea169bb`), las vigentes.
- En `data/` no hay ninguna referencia con ese nombre.
- Los `lstm_a{1,2}_*_train_reference_{neutral,vigente}.pkl` de `data/benchmark/candidatos/` son de los experimentos de candidatos, y ningún módulo de `api/` los referencia.
- Artefactos de `scripts/models` verificados: 70d292c1 / 02171124 / 45ba87ba / 1fe5c778 / abed2035, el juego vigente.

**d. `data/processed/`.**
- `clean_valid_*.parquet`: 17 archivos, **8.494.616 eventos** (metadatos de parquet). **No es la versión del 23/08 (8.494.589)**: es la vigente, con fecha del 02/09.
- Alcanza para el **replay 10.6** (`validacion_escenarios.py`: `clean_valid_*` + `scripts/models/isoforest_test_results.parquet`). Y como es la versión vigente, ahora también se podría usar `curva_umbral.pais()`, que antes se descartaba por el conteo.
- **`run_regression_test.py`** lee `reports/score_hibrido/regresion_fase7/*.jsonl` (presentes) y `data/processed/score_hibrido/score_hibrido_final.csv` (presente, `9380aa16` = vigente). Usa `TestClient` en proceso: no necesita la API levantada aparte. No lo corrí (no estaba pedido).
- **`data/benchmark/ampliado/`** (`mundos`/`escenarios`) ahora existe: el gate nuevo y `x4_cifras_vigentes.py` tendrían sus entradas. HOLDOUT sigue siendo de un solo uso (el `manifest.json` ya registra el uso del 08/10).

**e. `.gitignore`.** Antes `data/` estaba cubierta solo por patrones (`*.parquet`, `*.pkl`, `*.npy`, `data/**/*.{json,csv,png}`, `data/benchmark/`). Ahora también por `/data/` explícito (commit `5eb2852`). `git status --ignored` muestra `data/` entera como ignorada. Solo siguen trackeados `data/summary_of_work.md y `data/user_profile_entropy.csv` (ya lo estaban, sin cambios). Nada de `data/` entró a ningún commit.

## 5. Tests desde la raíz

Corridas con `.venv` (Python 3.12.3), desde la raíz del repo y **sin `SCORING_REPO_ROOT`**.

Entorno aislado de C0:
- `SCORING_FAKE_REDIS=1` y `REDIS_URL=redis://127.0.0.1:1/0`.
- Vacías: `SUPABASE_*`, `UPSTASH_*`, `SCORING_{API,ADMIN,AGENT}_KEY`, `ADMIN/OPERADOR_PASSWORD`, `SMTP_*` y `GEMINI_API_KEY`.
- `IAM_PROVIDER=none`, `SCORING_DISABLE_SCHEDULER=1` y `-p no:cacheprovider -W ignore`.

| Corrida | Esperado | Resultado |
|---|---|---|
| `pytest api/tests` (suite completa, con la `data/` restaurada) | 220 / 0 | **220 passed** (20,0 s) |
| Como el CI: `data/feature` → `data/_feature_tmp_ci` (renombrado temporal y restaurado), con los 4 `--ignore` de `ci.yml` | 198 + 13 skipped / 0 | **198 passed, 13 skipped** (18,0 s) |
| `pytest agent/tests` | 86 / 0 | **86 passed** (1,4 s) |

Los 13 skips son los esperados: 2 de `requiere_artefactos_reales` (`config_auth_y_validacion`, `config_umbrales_put`) y 11 de los `skipif` corregidos (`cu04_aprendizaje` 5, `iam_eventos` 3, `score_confirmacion` 2, `eventos_recientes_explicacion` 1).

**Fix (`27ded89`):** los 4 archivos usaban una lista `_ARTEFACTOS` propia, que solo miraba 4 archivos de `scripts/models`. Uno de ellos, `lstm_split_users.pkl`, ni siquiera lo carga la API: `main.py` solo lo nombra en un mensaje. Ahora importan `_artefactos_reales()` de `conftest`, el mismo criterio que la fixture, con todo `ARTIFACT_PATHS`.
- Se usó `skipif` y no la fixture `requiere_artefactos_reales`, porque varios de estos archivos crean el `TestClient` en una fixture de módulo, que arrancaría el lifespan antes de que la fixture de función alcance a hacer el skip.
- Sin el fix, el árbol sin `data/feature` daba 10 failed + 10 errors (informe 00).

## 6. Secreto y docs (puntos 5 y 6)

**Secreto (`d64d26d`).**
- documentación de trabajo previa (no incluida): en la línea 28, `SMTP_PASSWORD=<REDACTADO>`. En la línea 60, los tres valores reales que listaba (la App Password, la cuenta de Gmail y el prefijo de la key de Gemini) pasaron a `<REDACTADO>`.
- `documentación de trabajo previa (no incluida): 15 valores pasaron de `xx****N` a `****N`. Además se quitó la mención al prefijo de formato de la key de Google y se actualizó la línea 6, que describe el formato.
- Verificado con un grep del valor (leído del propio archivo, sin imprimirlo): 0 coincidencias en archivos versionados. Solo queda en `api/.env`, ignorado por git.
- **El historial de git no se reescribió.**

**Docs (`210a732`).**
- `notifications.py:1-7`: el docstring ahora dice que el disparador es `notif_niveles[nivel]` (`hybrid_service.py:446`) y que `accion_id='notificar_admin'` es un no-op para el agente. Solo texto.
- documentación de trabajo previa (no incluida) (líneas 284, 388 y 406) y documentación de trabajo previa (no incluida): el bug de exit 0 de `--revert` queda marcado como resuelto el 2026-08-24 (`RevertOutcome.ok` → `return 0 if ok else 1`, `agent/main.py:344`, `test_enforcement_revert.py`). El texto original se conserva como registro.

## 7. [DECISIÓN] pendientes y avisos

1. **Gate RF-21:** conseguirlo de la otra PC (código + migración `010`). Después, revisar el diff y el plan de merge del §3 antes de mergear.
2. **`scripts/benchmark/gate_promocion.py` está roto** en esta rama hasta que llegue el gate. Si el gate no aparece: ¿se deja así, o se saca del repo hasta entonces?
3. **Rotar la App Password de Gmail** (acción tuya, del lado de Google). Según el propio `backlog_viejo`, es la misma que sigue en `api/.env` y está en el historial de 49 ramas remotas. Redactar el doc no la invalida.
4. **Avisos de alcance (no tocados):**
   - la cuenta de Gmail real sigue en documentación de trabajo previa (no incluida),404,410` y en documentación de trabajo previa (no incluida), según documentación de trabajo previa (no incluida);
   - el glosario describe el gate nuevo como si estuviera en el código.
5. **Informe 00, dos correcciones:**
   - la `data/` de esta PC ya no está incompleta;
   - `run_regression_test.py` no necesita la API levantada (usa `TestClient`).


## Anexo A: inventario de `data/`

204 archivos, 29.3 GB en total. MD5 con 8 caracteres. Fecha = mtime del archivo restaurado.

| Carpeta | Archivos | Tamaño |
|---|---|---|
| `data/` | 4 | 27.7 GB |
| `data/benchmark/ampliado/` | 50 | 85.6 MB |
| `data/benchmark/base/` | 16 | 18.6 MB |
| `data/benchmark/candidatos/` | 20 | 1.4 MB |
| `data/feature/` | 6 | 519.3 MB |
| `data/processed/` | 103 | 1.0 GB |
| `data/processed/score_hibrido/` | 5 | 10.2 MB |

| Archivo | Tamaño | Fecha | MD5 |
|---|---|---|---|
| `data/benchmark/ampliado/carga_alertas_v1_holdout.csv` | 1.6 KB | 2026-10-08 10:49 | `36d2a0e5` |
| `data/benchmark/ampliado/carga_alertas_v2_holdout.csv` | 420 B | 2026-10-08 10:06 | `7fd59f7a` |
| `data/benchmark/ampliado/chunks_gate_candidato.parquet` | 3.4 MB | 2026-10-08 10:17 | `2d0e4a52` |
| `data/benchmark/ampliado/chunks_gate_vigente.parquet` | 3.3 MB | 2026-10-08 10:21 | `c0a7f98d` |
| `data/benchmark/ampliado/chunks_v1.parquet` | 3.3 MB | 2026-10-07 15:38 | `c0a7f98d` |
| `data/benchmark/ampliado/chunks_v1_holdout.parquet` | 3.7 MB | 2026-10-08 09:58 | `a828c9a9` |
| `data/benchmark/ampliado/chunks_v2.parquet` | 3.4 MB | 2026-10-07 15:42 | `2d0e4a52` |
| `data/benchmark/ampliado/chunks_v2_holdout.parquet` | 3.7 MB | 2026-10-08 10:01 | `23fdab18` |
| `data/benchmark/ampliado/chunks_v2_s43.parquet` | 3.4 MB | 2026-10-07 15:45 | `1f9da87d` |
| `data/benchmark/ampliado/chunks_v2_s44.parquet` | 3.3 MB | 2026-10-07 15:48 | `b63415a0` |
| `data/benchmark/ampliado/comparacion_v1_v2.csv` | 436.2 KB | 2026-10-07 16:21 | `7a879bb7` |
| `data/benchmark/ampliado/comparacion_v1_v2_contexto.json` | 805 B | 2026-10-07 16:21 | `61539442` |
| `data/benchmark/ampliado/dias_gate_candidato.parquet` | 2.9 MB | 2026-10-08 10:17 | `90b14653` |
| `data/benchmark/ampliado/dias_gate_vigente.parquet` | 2.9 MB | 2026-10-08 10:21 | `14014aff` |
| `data/benchmark/ampliado/dias_v1.parquet` | 2.9 MB | 2026-10-07 15:38 | `14014aff` |
| `data/benchmark/ampliado/dias_v1_holdout.parquet` | 2.9 MB | 2026-10-08 09:57 | `14014aff` |
| `data/benchmark/ampliado/dias_v2.parquet` | 2.9 MB | 2026-10-07 15:42 | `90b14653` |
| `data/benchmark/ampliado/dias_v2_holdout.parquet` | 2.9 MB | 2026-10-08 10:01 | `90b14653` |
| `data/benchmark/ampliado/dias_v2_s43.parquet` | 2.9 MB | 2026-10-07 15:45 | `5025db36` |
| `data/benchmark/ampliado/dias_v2_s44.parquet` | 2.9 MB | 2026-10-07 15:48 | `a43e9aa3` |
| `data/benchmark/ampliado/escenarios.parquet` | 17.0 MB | 2026-10-06 21:52 | `a1bbe850` |
| `data/benchmark/ampliado/gate_v2_vs_vig.log` | 10.1 KB | 2026-10-08 10:21 | `16905acd` |
| `data/benchmark/ampliado/gate_vig_vs_vig.log` | 10.1 KB | 2026-10-08 10:13 | `76f09758` |
| `data/benchmark/ampliado/manifest.json` | 14.3 KB | 2026-10-08 10:49 | `45f392f5` |
| `data/benchmark/ampliado/metricas_v1_holdout.csv` | 131.7 KB | 2026-10-08 10:48 | `ba5df9bd` |
| `data/benchmark/ampliado/metricas_v1_holdout.log` | 61.3 KB | 2026-10-08 10:49 | `59032e5d` |
| `data/benchmark/ampliado/metricas_v1_holdout.md` | 66.0 KB | 2026-10-08 10:49 | `c5d2737f` |
| `data/benchmark/ampliado/metricas_v1_holdout_intento1_crash.log` | 1.6 KB | 2026-10-08 10:21 | `71d2d96f` |
| `data/benchmark/ampliado/metricas_v2_holdout.csv` | 29.2 KB | 2026-10-08 10:06 | `ade2574f` |
| `data/benchmark/ampliado/metricas_v2_holdout.log` | 14.1 KB | 2026-10-08 10:06 | `0ffaf892` |
| `data/benchmark/ampliado/metricas_v2_holdout.md` | 14.8 KB | 2026-10-08 10:06 | `f1009a95` |
| `data/benchmark/ampliado/mundos.parquet` | 77.2 KB | 2026-10-06 21:52 | `895e8a6b` |
| `data/benchmark/ampliado/puntuar_holdout.log` | 8.7 KB | 2026-10-08 10:01 | `102c0d99` |
| `data/benchmark/ampliado/puntuar_v1.log` | 1.8 KB | 2026-10-06 21:57 | `bc17f748` |
| `data/benchmark/ampliado/scores_gate_candidato.parquet` | 965.0 KB | 2026-10-08 10:17 | `394aa0c3` |
| `data/benchmark/ampliado/scores_gate_vigente.parquet` | 996.6 KB | 2026-10-08 10:21 | `e3463a1e` |
| `data/benchmark/ampliado/scores_v1.parquet` | 996.6 KB | 2026-10-07 15:38 | `e3463a1e` |
| `data/benchmark/ampliado/scores_v1_holdout.parquet` | 1.7 MB | 2026-10-08 09:58 | `baca4b17` |
| `data/benchmark/ampliado/scores_v2.parquet` | 965.0 KB | 2026-10-07 15:42 | `394aa0c3` |
| `data/benchmark/ampliado/scores_v2_holdout.parquet` | 1.7 MB | 2026-10-08 10:01 | `9d1f3552` |
| `data/benchmark/ampliado/scores_v2_s43.parquet` | 959.8 KB | 2026-10-07 15:45 | `ea7e85e3` |
| `data/benchmark/ampliado/scores_v2_s44.parquet` | 963.7 KB | 2026-10-07 15:48 | `00d72ee7` |
| `data/benchmark/ampliado/secuencias_gate_candidato.parquet` | 853.8 KB | 2026-10-08 10:17 | `74c73c43` |
| `data/benchmark/ampliado/secuencias_gate_vigente.parquet` | 856.1 KB | 2026-10-08 10:21 | `82636f32` |
| `data/benchmark/ampliado/secuencias_v1.parquet` | 856.1 KB | 2026-10-07 15:38 | `82636f32` |
| `data/benchmark/ampliado/secuencias_v1_holdout.parquet` | 1.5 MB | 2026-10-08 09:58 | `75c14a73` |
| `data/benchmark/ampliado/secuencias_v2.parquet` | 853.8 KB | 2026-10-07 15:42 | `74c73c43` |
| `data/benchmark/ampliado/secuencias_v2_holdout.parquet` | 1.5 MB | 2026-10-08 10:01 | `ee5b33b5` |
| `data/benchmark/ampliado/secuencias_v2_s43.parquet` | 853.8 KB | 2026-10-07 15:45 | `0593c381` |
| `data/benchmark/ampliado/secuencias_v2_s44.parquet` | 853.8 KB | 2026-10-07 15:48 | `3aa3903d` |
| `data/benchmark/base/carga_alertas_vigente.csv` | 596 B | 2026-10-06 16:16 | `287e117f` |
| `data/benchmark/base/chunks_neutral.parquet` | 3.0 MB | 2026-10-06 16:39 | `daaaaf6b` |
| `data/benchmark/base/chunks_vigente.parquet` | 3.0 MB | 2026-10-06 16:36 | `406c7581` |
| `data/benchmark/base/control_demo.txt` | 3.8 KB | 2026-10-06 16:17 | `3ee773ce` |
| `data/benchmark/base/dias_neutral.parquet` | 2.9 MB | 2026-10-06 16:39 | `a3c59997` |
| `data/benchmark/base/dias_vigente.parquet` | 2.9 MB | 2026-10-06 16:36 | `14014aff` |
| `data/benchmark/base/escenarios.parquet` | 4.1 MB | 2026-10-06 15:58 | `9dac60fb` |
| `data/benchmark/base/manifest.json` | 3.3 KB | 2026-10-06 15:58 | `42e44d72` |
| `data/benchmark/base/metricas_stdout.txt` | 20.6 KB | 2026-10-06 16:16 | `0e8d51a3` |
| `data/benchmark/base/metricas_vigente.csv` | 43.3 KB | 2026-10-06 16:16 | `9eba710e` |
| `data/benchmark/base/metricas_vigente.md` | 22.3 KB | 2026-10-06 16:16 | `12b775a9` |
| `data/benchmark/base/mundos.parquet` | 24.3 KB | 2026-10-06 15:58 | `abcacccc` |
| `data/benchmark/base/scores_neutral.parquet` | 830.5 KB | 2026-10-06 16:39 | `e309eb1e` |
| `data/benchmark/base/scores_vigente.parquet` | 842.8 KB | 2026-10-06 16:36 | `ffa28304` |
| `data/benchmark/base/secuencias_neutral.parquet` | 448.8 KB | 2026-10-06 16:39 | `d3857d9b` |
| `data/benchmark/base/secuencias_vigente.parquet` | 450.1 KB | 2026-10-06 16:36 | `a461c2c1` |
| `data/benchmark/candidatos/candidatos.md` | 53.8 KB | 2026-10-06 16:43 | `a96ef469` |
| `data/benchmark/candidatos/candidatos_stdout.txt` | 290 B | 2026-10-06 16:43 | `7c5804ee` |
| `data/benchmark/candidatos/confirmatoria.json` | 900 B | 2026-10-06 21:26 | `30e98ed9` |
| `data/benchmark/candidatos/confirmatoria.md` | 1.7 KB | 2026-10-06 21:26 | `e2f66afc` |
| `data/benchmark/candidatos/confirmatoria_gate.csv` | 2.0 KB | 2026-10-06 21:26 | `3db18b9e` |
| `data/benchmark/candidatos/control_demo_candidato.txt` | 311.5 KB | 2026-10-06 16:40 | `5dbffc6d` |
| `data/benchmark/candidatos/control_demo_confirmatoria.txt` | 255.3 KB | 2026-10-06 21:26 | `daf6a9f4` |
| `data/benchmark/candidatos/curva_recall_fpr_ganador.csv` | 1.2 KB | 2026-10-06 16:43 | `0b58cdd2` |
| `data/benchmark/candidatos/curva_recall_fpr_vigente.csv` | 1.2 KB | 2026-10-06 16:46 | `bb4e5615` |
| `data/benchmark/candidatos/final.csv` | 28.1 KB | 2026-10-06 16:43 | `bb77c6d5` |
| `data/benchmark/candidatos/ganador.json` | 523 B | 2026-10-06 16:43 | `4f966f7b` |
| `data/benchmark/candidatos/lstm_a1_media_dia_train_reference_neutral.pkl` | 195.9 KB | 2026-10-06 16:43 | `c53764ca` |
| `data/benchmark/candidatos/lstm_a1_media_dia_train_reference_vigente.pkl` | 195.9 KB | 2026-10-06 21:25 | `ee098612` |
| `data/benchmark/candidatos/lstm_a2_max_dia_train_reference_neutral.pkl` | 195.9 KB | 2026-10-06 16:43 | `948820a1` |
| `data/benchmark/candidatos/lstm_a2_max_dia_train_reference_vigente.pkl` | 195.9 KB | 2026-10-06 21:25 | `741d5dc8` |
| `data/benchmark/candidatos/posthoc.csv` | 766 B | 2026-10-06 16:44 | `3cb89bcd` |
| `data/benchmark/candidatos/posthoc_A0B0C1D1.csv` | 9.9 KB | 2026-10-06 16:44 | `8a7e70e4` |
| `data/benchmark/candidatos/puntuar_neutral.log` | 4.0 KB | 2026-10-06 16:39 | `03f95f43` |
| `data/benchmark/candidatos/puntuar_vigente.log` | 4.2 KB | 2026-10-06 16:36 | `1890cd46` |
| `data/benchmark/candidatos/resumen_pasos.csv` | 3.8 KB | 2026-10-06 16:43 | `13824206` |
| `data/clue.json` | 13.8 GB | 2022-10-01 05:28 | `c59e85ae` |
| `data/clue_combinado.json` | 13.8 GB | 2026-09-02 10:27 | `dd30665c` |
| `data/feature/isoforest_features.parquet` | 980.0 KB | 2026-09-02 11:13 | `f8aae44c` |
| `data/feature/lstm_sequences.npy` | 518.0 MB | 2026-09-02 11:12 | `a6d09e22` |
| `data/feature/scaler_isoforest.pkl` | 858 B | 2026-09-02 11:13 | `43e58164` |
| `data/feature/scaler_lstm.pkl` | 641 B | 2026-09-02 11:12 | `52e4ae39` |
| `data/feature/sequence_uid_map.pkl` | 339.9 KB | 2026-09-02 11:12 | `efd3213a` |
| `data/feature/type_encoding.pkl` | 943 B | 2026-09-02 11:11 | `f039f8c5` |
| `data/processed/clean_anonymous_ip_001.parquet` | 5.2 MB | 2026-09-02 10:43 | `a314801b` |
| `data/processed/clean_low_activity_001.parquet` | 93.3 KB | 2026-09-02 10:43 | `28e2b11c` |
| `data/processed/clean_service_account_001.parquet` | 9.6 MB | 2026-09-02 10:32 | `88372156` |
| `data/processed/clean_service_account_002.parquet` | 17.9 MB | 2026-09-02 10:32 | `ac21096a` |
| `data/processed/clean_service_account_003.parquet` | 14.6 MB | 2026-09-02 10:32 | `393a6ac0` |
| `data/processed/clean_service_account_004.parquet` | 11.8 MB | 2026-09-02 10:32 | `2f51d5b8` |
| `data/processed/clean_service_account_005.parquet` | 11.9 MB | 2026-09-02 10:33 | `77183408` |
| `data/processed/clean_service_account_006.parquet` | 11.5 MB | 2026-09-02 10:33 | `27a7f4c0` |
| `data/processed/clean_service_account_007.parquet` | 11.4 MB | 2026-09-02 10:33 | `1b337735` |
| `data/processed/clean_service_account_008.parquet` | 12.1 MB | 2026-09-02 10:33 | `cf964bad` |
| `data/processed/clean_service_account_009.parquet` | 10.6 MB | 2026-09-02 10:33 | `9db71c14` |
| `data/processed/clean_service_account_010.parquet` | 10.2 MB | 2026-09-02 10:33 | `1ed5df23` |
| `data/processed/clean_service_account_011.parquet` | 10.1 MB | 2026-09-02 10:33 | `d48030b9` |
| `data/processed/clean_service_account_012.parquet` | 12.5 MB | 2026-09-02 10:34 | `8b3f153a` |
| `data/processed/clean_service_account_013.parquet` | 4.2 MB | 2026-09-02 10:34 | `0a4eada6` |
| `data/processed/clean_service_account_014.parquet` | 10.7 MB | 2026-09-02 10:34 | `f8681111` |
| `data/processed/clean_service_account_015.parquet` | 6.5 MB | 2026-09-02 10:34 | `f1a5c99c` |
| `data/processed/clean_service_account_016.parquet` | 10.7 MB | 2026-09-02 10:34 | `21071e2e` |
| `data/processed/clean_service_account_017.parquet` | 4.2 MB | 2026-09-02 10:34 | `e98c3a51` |
| `data/processed/clean_service_account_018.parquet` | 4.6 MB | 2026-09-02 10:34 | `1c1d79f8` |
| `data/processed/clean_service_account_019.parquet` | 22.2 MB | 2026-09-02 10:35 | `328c75b3` |
| `data/processed/clean_service_account_020.parquet` | 27.7 MB | 2026-09-02 10:35 | `8ca0678d` |
| `data/processed/clean_service_account_021.parquet` | 29.3 MB | 2026-09-02 10:35 | `aeffc60e` |
| `data/processed/clean_service_account_022.parquet` | 28.8 MB | 2026-09-02 10:35 | `afe16ba5` |
| `data/processed/clean_service_account_023.parquet` | 26.7 MB | 2026-09-02 10:35 | `dbe07d43` |
| `data/processed/clean_service_account_024.parquet` | 28.5 MB | 2026-09-02 10:35 | `7d6b0ea4` |
| `data/processed/clean_service_account_025.parquet` | 26.7 MB | 2026-09-02 10:35 | `7520a793` |
| `data/processed/clean_service_account_026.parquet` | 31.8 MB | 2026-09-02 10:35 | `74d78d86` |
| `data/processed/clean_service_account_027.parquet` | 31.9 MB | 2026-09-02 10:36 | `0546b46f` |
| `data/processed/clean_service_account_028.parquet` | 32.2 MB | 2026-09-02 10:36 | `bbe87131` |
| `data/processed/clean_service_account_029.parquet` | 32.2 MB | 2026-09-02 10:36 | `033d38b5` |
| `data/processed/clean_service_account_030.parquet` | 24.9 MB | 2026-09-02 10:36 | `fc613134` |
| `data/processed/clean_service_account_031.parquet` | 8.9 MB | 2026-09-02 10:36 | `a91632f6` |
| `data/processed/clean_service_account_032.parquet` | 5.2 MB | 2026-09-02 10:36 | `52337182` |
| `data/processed/clean_service_account_033.parquet` | 10.2 MB | 2026-09-02 10:36 | `c82fd1ec` |
| `data/processed/clean_service_account_034.parquet` | 12.8 MB | 2026-09-02 10:37 | `a0679541` |
| `data/processed/clean_service_account_035.parquet` | 16.5 MB | 2026-09-02 10:37 | `f1e7413d` |
| `data/processed/clean_service_account_036.parquet` | 12.2 MB | 2026-09-02 10:37 | `b4a8ba72` |
| `data/processed/clean_service_account_037.parquet` | 10.4 MB | 2026-09-02 10:37 | `0a9b47ca` |
| `data/processed/clean_service_account_038.parquet` | 9.1 MB | 2026-09-02 10:38 | `ef1af96c` |
| `data/processed/clean_service_account_039.parquet` | 5.5 MB | 2026-09-02 10:38 | `87c345bc` |
| `data/processed/clean_service_account_040.parquet` | 2.9 MB | 2026-09-02 10:38 | `41956db9` |
| `data/processed/clean_service_account_041.parquet` | 2.8 MB | 2026-09-02 10:38 | `84de2435` |
| `data/processed/clean_service_account_042.parquet` | 2.6 MB | 2026-09-02 10:38 | `2d881beb` |
| `data/processed/clean_service_account_043.parquet` | 2.5 MB | 2026-09-02 10:38 | `602e8591` |
| `data/processed/clean_service_account_044.parquet` | 2.5 MB | 2026-09-02 10:38 | `2c56c049` |
| `data/processed/clean_service_account_045.parquet` | 2.5 MB | 2026-09-02 10:38 | `7f281464` |
| `data/processed/clean_service_account_046.parquet` | 2.8 MB | 2026-09-02 10:38 | `0a397530` |
| `data/processed/clean_service_account_047.parquet` | 2.9 MB | 2026-09-02 10:39 | `2be437ff` |
| `data/processed/clean_service_account_048.parquet` | 2.6 MB | 2026-09-02 10:39 | `36b1500a` |
| `data/processed/clean_service_account_049.parquet` | 2.7 MB | 2026-09-02 10:39 | `c146a0ad` |
| `data/processed/clean_service_account_050.parquet` | 2.7 MB | 2026-09-02 10:39 | `ae2b825f` |
| `data/processed/clean_service_account_051.parquet` | 2.6 MB | 2026-09-02 10:39 | `86dc802f` |
| `data/processed/clean_service_account_052.parquet` | 5.7 MB | 2026-09-02 10:39 | `29503173` |
| `data/processed/clean_service_account_053.parquet` | 3.5 MB | 2026-09-02 10:39 | `d4a97243` |
| `data/processed/clean_service_account_054.parquet` | 2.5 MB | 2026-09-02 10:39 | `1ba031d4` |
| `data/processed/clean_service_account_055.parquet` | 6.3 MB | 2026-09-02 10:39 | `a51f09e7` |
| `data/processed/clean_service_account_056.parquet` | 2.5 MB | 2026-09-02 10:40 | `ec020357` |
| `data/processed/clean_service_account_057.parquet` | 2.5 MB | 2026-09-02 10:40 | `e67b36d3` |
| `data/processed/clean_service_account_058.parquet` | 2.5 MB | 2026-09-02 10:40 | `9c56ea39` |
| `data/processed/clean_service_account_059.parquet` | 2.5 MB | 2026-09-02 10:40 | `5ad63b5b` |
| `data/processed/clean_service_account_060.parquet` | 2.8 MB | 2026-09-02 10:40 | `0a13ae0d` |
| `data/processed/clean_service_account_061.parquet` | 2.6 MB | 2026-09-02 10:40 | `035bb73a` |
| `data/processed/clean_service_account_062.parquet` | 2.5 MB | 2026-09-02 10:40 | `3758079e` |
| `data/processed/clean_service_account_063.parquet` | 3.7 MB | 2026-09-02 10:40 | `f16aa52e` |
| `data/processed/clean_service_account_064.parquet` | 6.4 MB | 2026-09-02 10:40 | `52042db8` |
| `data/processed/clean_service_account_065.parquet` | 2.7 MB | 2026-09-02 10:41 | `9bc61d3f` |
| `data/processed/clean_service_account_066.parquet` | 2.8 MB | 2026-09-02 10:41 | `fc9d3d02` |
| `data/processed/clean_service_account_067.parquet` | 2.6 MB | 2026-09-02 10:41 | `b210c32d` |
| `data/processed/clean_service_account_068.parquet` | 2.5 MB | 2026-09-02 10:41 | `82a98623` |
| `data/processed/clean_service_account_069.parquet` | 2.5 MB | 2026-09-02 10:41 | `177700ac` |
| `data/processed/clean_service_account_070.parquet` | 2.5 MB | 2026-09-02 10:41 | `5bb83963` |
| `data/processed/clean_service_account_071.parquet` | 2.5 MB | 2026-09-02 10:41 | `b68510f4` |
| `data/processed/clean_service_account_072.parquet` | 2.5 MB | 2026-09-02 10:41 | `d09c4881` |
| `data/processed/clean_service_account_073.parquet` | 2.7 MB | 2026-09-02 10:41 | `6472eaf0` |
| `data/processed/clean_service_account_074.parquet` | 2.8 MB | 2026-09-02 10:42 | `9b015f1e` |
| `data/processed/clean_service_account_075.parquet` | 2.8 MB | 2026-09-02 10:42 | `32c6ce46` |
| `data/processed/clean_service_account_076.parquet` | 2.7 MB | 2026-09-02 10:42 | `c52a84d6` |
| `data/processed/clean_service_account_077.parquet` | 2.8 MB | 2026-09-02 10:42 | `710d1fbf` |
| `data/processed/clean_service_account_078.parquet` | 2.6 MB | 2026-09-02 10:42 | `ba477a3c` |
| `data/processed/clean_service_account_079.parquet` | 2.5 MB | 2026-09-02 10:42 | `b186e1cc` |
| `data/processed/clean_service_account_080.parquet` | 9.4 MB | 2026-09-02 10:42 | `c4d02a98` |
| `data/processed/clean_service_account_081.parquet` | 10.5 MB | 2026-09-02 10:42 | `438690c2` |
| `data/processed/clean_service_account_082.parquet` | 12.8 MB | 2026-09-02 10:43 | `6e5a37be` |
| `data/processed/clean_service_account_083.parquet` | 9.3 MB | 2026-09-02 10:43 | `7f01357e` |
| `data/processed/clean_service_account_084.parquet` | 10.4 MB | 2026-09-02 10:43 | `f0523ba9` |
| `data/processed/clean_valid_001.parquet` | 11.5 MB | 2026-09-02 10:32 | `98b5a90f` |
| `data/processed/clean_valid_002.parquet` | 14.1 MB | 2026-09-02 10:33 | `8c3de9eb` |
| `data/processed/clean_valid_003.parquet` | 12.6 MB | 2026-09-02 10:33 | `7510893d` |
| `data/processed/clean_valid_004.parquet` | 13.1 MB | 2026-09-02 10:34 | `3ae5c16c` |
| `data/processed/clean_valid_005.parquet` | 7.4 MB | 2026-09-02 10:34 | `53603936` |
| `data/processed/clean_valid_006.parquet` | 15.6 MB | 2026-09-02 10:34 | `46975e6a` |
| `data/processed/clean_valid_007.parquet` | 18.7 MB | 2026-09-02 10:36 | `3708a915` |
| `data/processed/clean_valid_008.parquet` | 15.1 MB | 2026-09-02 10:36 | `f3c6dd28` |
| `data/processed/clean_valid_009.parquet` | 12.7 MB | 2026-09-02 10:37 | `d8b7b773` |
| `data/processed/clean_valid_010.parquet` | 14.6 MB | 2026-09-02 10:37 | `85e3373d` |
| `data/processed/clean_valid_011.parquet` | 16.2 MB | 2026-09-02 10:37 | `c2f5c64d` |
| `data/processed/clean_valid_012.parquet` | 14.4 MB | 2026-09-02 10:37 | `d8fdd45b` |
| `data/processed/clean_valid_013.parquet` | 15.7 MB | 2026-09-02 10:37 | `96d937bc` |
| `data/processed/clean_valid_014.parquet` | 13.8 MB | 2026-09-02 10:42 | `273a3356` |
| `data/processed/clean_valid_015.parquet` | 15.9 MB | 2026-09-02 10:43 | `91e3bab5` |
| `data/processed/clean_valid_016.parquet` | 15.4 MB | 2026-09-02 10:43 | `039007cd` |
| `data/processed/clean_valid_017.parquet` | 15.2 MB | 2026-09-02 10:43 | `ce438863` |
| `data/processed/score_hibrido/isoforest_risk_full.parquet` | 1.9 MB | 2026-09-02 11:38 | `65d19605` |
| `data/processed/score_hibrido/lstm_risk_full.parquet` | 3.0 MB | 2026-09-02 11:38 | `eaae0d1b` |
| `data/processed/score_hibrido/resumen_normalizacion_full.csv` | 172 B | 2026-09-02 11:38 | `03543664` |
| `data/processed/score_hibrido/score_hibrido_final.csv` | 4.6 MB | 2026-09-02 11:38 | `9380aa16` |
| `data/processed/score_hibrido/score_hibrido_final.parquet` | 723.2 KB | 2026-09-02 11:38 | `26b0d28f` |
| `data/summary_of_work.md | 5.2 KB | 2026-08-02 13:44 | `64213212` |
| `data/user_profile_entropy.csv` | 54.9 KB | 2026-10-06 14:23 | `d5ce4162` |
