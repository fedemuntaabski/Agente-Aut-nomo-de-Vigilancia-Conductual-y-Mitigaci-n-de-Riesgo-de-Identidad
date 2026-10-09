# Sesión: higiene del pipeline de entrenamiento y dos verificaciones (2026-10-06)

**Rama:** `fix/higiene-pipeline-entrenamiento`, creada desde `integracion/plan-b-75`. Sin commits ni push.
**Punto de partida:** `docs/analysis/diagnostico_entrenamiento_modelos.md`. Viajó a la rama como archivo sin trackear: la rama anterior era `integracion/plan-b-75` más archivos sin commitear, así que no hizo falta cherry-pick.
**Alcance:** no se rediseñó ni se reentrenó ningún modelo. No se escribió en Redis ni en Postgres reales. Las consultas a `eventos_crudos` se hicieron en transacciones `READ ONLY`. Todo lo que necesitaba estado corrió con FakeRedis y `SUPABASE_DB_URL` vacío.

---

## Paso 1: set de modelo consistente

### 1a. Inventario (MD5 y fecha de modificación)

| Ubicación | Contenido | Corrida | ¿Completo? |
|---|---|---|---|
| `scripts/models/` | isolation_forest `70d2…`, lstm_autoencoder `0217…`, lstm_threshold `45ba…`, lstm_split_users `fc94…`, isoforest_test_results `1fe5…`, lstm_test_results `abed…` | 02/09 11:13–11:32 | Solo modelos |
| `data/feature/` | scaler_isoforest `43e5…`, scaler_lstm `52e4…`, type_encoding `f039…`, sequence_uid_map `efd3…`, isoforest_features, lstm_sequences.npy | 02/09 11:11–11:13 | Sí, coherente con `scripts/models/` |
| `data/processed/score_hibrido/`, `reports/score_hibrido/ejemplos_decaimiento.csv`, `tabla_cobertura.csv` | Salidas de Fase6 / Auditoria2 | 02/09 11:36–11:38 | Coherente con lo anterior |
| `models/score_hibrido/config_score_hibrido.json` | `7dbf…` (texto de Fase6, igual al de git) | 02/09 11:38 | — |
| `models/score_hibrido/iso_train_reference.pkl` | `bc74…`, **idéntico** al del backup del 28/08 | 28/08 15:38 | **De otro modelo** |
| `models/score_hibrido/lstm_user_mean_error_train_reference.pkl` | `98c4…`, **distinto** del backup del 28/08 (`1cde…`) | 28/08 15:38 | **De otro modelo** (ninguno que siga en disco) |
| `scripts/models_backup_pre_corrida_20260901/` | Los 6 archivos de `scripts/models/` (iso `bcdf…`, keras `f5d2…`, …) | 01/09 23:21 | **No**: faltan scalers, encoding, secuencias y referencias |
| `_backup_clue_combinado_20260825_20260828_142542/` | Modelos (iso `54f4…`, keras `b389…`), referencias (`bc74…`, `1cde…`), salidas de Fase6 | 28/08 14:25 | **No**: falta `data/feature/` |

### 1b. Decisión: opción 2 (vigente = 02/09, referencias regeneradas)

Ningún backup tiene el set completo: a ninguno le acompañan los scalers ni el `type_encoding` con los que se entrenó su modelo. Restaurar el backup del 01/09 lo combinaría con scalers del 02/09, que es justamente la inconsistencia que se quería eliminar. El único set completo y coherente es el del 02/09 (modelos + `data/feature/` + salidas de Fase6). Solo le faltaban referencias propias, y se regeneraron con `export_train_references.py` a partir de `data/processed/score_hibrido/*.parquet`, también del 02/09. Se llamaron únicamente `export_iso_train_reference()` y `export_lstm_user_mean_error_train_reference()`, para no pisar `config_score_hibrido.json` con el texto alternativo (ver 2c).

Antes de tocar nada se copió el estado a `scripts/models_snapshot_20261006/`, con las mismas rutas (20 archivos; se dejó afuera `lstm_sequences.npy`, de 543 MB, porque no se modifica). Se agregó `scripts/models_snapshot_*/` a `.gitignore`.

| Archivo | Antes (MD5) | Después (MD5) |
|---|---|---|
| `iso_train_reference.pkl` | `bc74f3c0ad4b88eba55dcb6d0d8ec823` (28/08) | `f147b1e7e1245a30e67d1fbb8e56b25e` |
| `lstm_user_mean_error_train_reference.pkl` | `98c4cec2a5e467dec1e7e2dc264a4e67` (28/08) | `bea169bb894c372dd4d47257da9b9266` |
| resto del set | sin cambios | sin cambios |

Chequeos:
- La nueva `iso_train_reference` es **idéntica** (max |diff| = 0,0 con las distribuciones ordenadas) a `decision_function` del modelo en disco sobre las 49.048 filas de train.
- Desvío viejo → nuevo: ISO media 0,16396 → 0,16370 (KS 0,036). LSTM media 13,38 → 14,10 (+5,3%, KS 0,043, 163 usuarios). Queda medido el desvío LSTM que el diagnóstico tenía pendiente (G.3).

### 1c. Regresión y pytest

Las dos validaciones corrieron con `SUPABASE_DB_URL= SCORING_API_KEY= SCORING_ADMIN_KEY= SCORING_AGENT_KEY= SCORING_DISABLE_SCHEDULER=1 SCORING_FAKE_REDIS=1 SMTP_HOST=`.

- **pytest** (después del Paso 1): `api/tests` 220 passed, `agent/tests` 86 passed. Al final de la sesión, con los tests nuevos: 229 + 86 passed.
- **`run_regression_test.py`:** **FALLO con exactamente las 6 discrepancias conocidas, ninguna nueva.** La corrida duró ~25 min (15:12 → 15:37). El exit code del harness fue 0 pese al `sys.exit(1)`; es el bug conocido del harness, no del repo.

| uid / fecha | esperado | actual | diff |
|---|---|---|---|
| digital-harlequin… 2020-05-15 | 97.278176 | 95.151913 | 2.126264 |
| digital-harlequin… 2020-05-19 | 96.761697 | 92.942753 | 3.818944 |
| digital-harlequin… 2020-05-20 | 96.753841 | 92.321981 | 4.431861 |
| digital-harlequin… 2020-05-22 | 96.535940 | 90.805810 | 5.730130 |
| digital-harlequin… 2020-09-08 | 98.627875 | 97.660272 | 0.967603 |
| big-maroon… 2022-09-29 (convergencia) | 33.992771 | 50.525383 | 16.532612 |

- **digital-harlequin (5):** son las mismas fechas de siempre. Para aislar el efecto de las referencias, repetí ese usuario (24 eventos) en proceso con las referencias viejas y con las nuevas. Las nuevas mueven el resultado ≤0,13 puntos (por ejemplo, 2020-05-15: 95,213 con las viejas y 95,152 con las nuevas). La discrepancia viene del blend personal (Fase 2a; ver hallazgo nuevo 6), no de las referencias.
- **big-maroon:** es la misma fecha y el mismo mecanismo (el riesgo LSTM online es la media acumulada, más el blend personal). La magnitud cambia con cada regeneración del pipeline: 17,85 y 19,44 en corridas anteriores, 16,53 hoy. El `esperado` (33,99) sale de `score_hibrido_final.csv` del 02/09, cuya normalización usa la misma distribución que las referencias nuevas. No corrí este usuario con las referencias viejas (son ~22 min de replay), así que **no está medido** cuánto de los 16,53 se debe al cambio de referencias. Por las cifras de ISO (Δ ≤0,13 puntos) y del desvío LSTM (+5% en la media de la referencia), lo esperable es que el aporte sea chico frente al residuo estructural.

---

## Paso 2: que el reentrenamiento no pise lo vigente

### 2a. Cómo funcionaba (mecanismo del 28/09)
`correr_reentrenamiento()` (`api/app/scoring/reentrenamiento_scheduler.py`) llama a `respaldar_artefactos()` **antes** del pipeline: copia `ARCHIVOS_RESPALDO` a `scripts/models_backup/<timestamp>/` y conserva solo el último respaldo. En el `finally`:
- si `comparar_y_promover()` promovió, borra el respaldo;
- si no (rechazo, fallo del pipeline, excepción o `CancelledError`), `restaurar_artefactos()` copia de vuelta y borra los archivos que la corrida creó.

**Sí restauraba automáticamente ante un rechazo**, pero solo 9 archivos: modelos, scalers, `type_encoding` y config. Las referencias de percentil quedaban afuera, y el pipeline tampoco las regeneraba. Una promoción combinaba modelo nuevo con referencia vieja.

### 2b. Cambio (mínimo, sin staging nuevo)
- `construir_comandos_pipeline()` agrega `[python, scripts/export_train_references.py]` como **último** paso, después de Fase6.
- `ARCHIVOS_RESPALDO` pasa de 9 a 17 entradas. Se suman `models/score_hibrido/iso_train_reference.pkl`, `models/score_hibrido/lstm_user_mean_error_train_reference.pkl`, `data/processed/score_hibrido/{isoforest_risk_full.parquet, lstm_risk_full.parquet, score_hibrido_final.parquet, score_hibrido_final.csv, resumen_normalizacion_full.csv}` y `reports/score_hibrido/ejemplos_decaimiento.csv` (~13 MB en total). Las salidas offline de Fase6 entran porque de ellas dependen `export_train_references.py` y `run_regression_test.py`: tras un rechazo, el test de regresión sigue comparando contra el modelo vigente. `data/feature/` (lo que usa la API: scalers y encoding) ya estaba incluido.
- Se actualizaron el comentario de `ARCHIVOS_RESPALDO` y los docstrings del módulo y de `construir_comandos_pipeline`.

### 2c. Un solo productor de `config_score_hibrido.json`: Fase6 (celda `a4ba4b06`, c35)
**Por qué Fase6:**
1. Es donde se definen y justifican `W_ISO`, `VIDA_MEDIA_DIAS` y `LSTM_USER_PERCENTIL_PISO`. `export_train_references.py` los tenía **duplicados a mano** (`W_ISO = 0.5`, `VIDA_MEDIA_DIAS = 3.0`), con riesgo de que se desalinearan.
2. Su texto es el que está versionado en git y el más preciso ("lstm_risk_user > percentil 95, solo cobertura completa").
3. No obliga a tocar el notebook.

En `export_train_references.py` se borraron `export_config_score_hibrido()`, las dos constantes y `import json`, y el docstring ahora dice que Fase6 es el único productor. Se ajustó el mensaje de arranque de `api/app/scoring/main.py`, que mandaba a correr ese script si faltaba el json.

### 2d. Prueba del camino de rechazo
- `api/tests/test_reentrenamiento_backup.py` itera `ARCHIVOS_RESPALDO`, así que sus 6 tests ya cubren los 17 archivos. Se agregó `test_referencias_se_regeneran_y_se_respaldan_con_el_modelo`: las referencias tienen que estar en `ARCHIVOS_RESPALDO` y los dos últimos comandos del pipeline tienen que ser `Fase6_score_hibrido.ipynb` → `export_train_references.py`. Resultado: 7 passed.
- **Prueba con el set real** (script en el scratchpad, fuera del repo): se copiaron los 17 archivos reales a un directorio temporal y se apuntó `_REPO_ROOT` ahí. Un pipeline simulado pisa todo con bytes aleatorios y `comparar_y_promover` devuelve `False`. Resultado `(True, False)` y SHA-256 (primeros 16 caracteres):

| archivo | antes | durante (pisado) | después |
|---|---|---|---|
| scripts/models/isolation_forest.joblib | 8de938982e309557 | b0f442607d3e92c9 | 8de938982e309557 |
| scripts/models/isoforest_test_results.parquet | 688bab6162d40284 | 8da222ef7e1c49ad | 688bab6162d40284 |
| scripts/models/lstm_autoencoder.keras | d5f12c899e0eee48 | 85499baadcb020c0 | d5f12c899e0eee48 |
| scripts/models/lstm_threshold.pkl | 15bb00ffc4b7a4ac | d7438d2e9500de64 | 15bb00ffc4b7a4ac |
| scripts/models/lstm_test_results.parquet | 4f4b2a745b37ab7d | d85c818b2140191d | 4f4b2a745b37ab7d |
| data/feature/scaler_isoforest.pkl | 631698514d3fcc73 | b4c0b8aa25df16b6 | 631698514d3fcc73 |
| data/feature/scaler_lstm.pkl | 51b7f52e44c83b86 | e8efe0ba440c4bea | 51b7f52e44c83b86 |
| data/feature/type_encoding.pkl | c88416d5d7f505fd | 2e5bbea2872f54a5 | c88416d5d7f505fd |
| models/score_hibrido/config_score_hibrido.json | ddd6e60e705114a5 | d21ccbe1e904873c | ddd6e60e705114a5 |
| models/score_hibrido/iso_train_reference.pkl | 95d41f5700268a7e | 0b3bf429e5535625 | 95d41f5700268a7e |
| models/score_hibrido/lstm_user_mean_error_train_reference.pkl | 3bab9693a0d0a32e | de8b3e2120857d25 | 3bab9693a0d0a32e |
| data/processed/score_hibrido/isoforest_risk_full.parquet | eb14ec459fc038d9 | a0943579ef246812 | eb14ec459fc038d9 |
| data/processed/score_hibrido/lstm_risk_full.parquet | 06125fad345e113e | 61d25f8e7906ed43 | 06125fad345e113e |
| data/processed/score_hibrido/score_hibrido_final.parquet | d6de8a9e1a34124e | 809a8423bc3a81b9 | d6de8a9e1a34124e |
| data/processed/score_hibrido/score_hibrido_final.csv | 55b99130d4b87118 | 64cc5b76bc0ad44a | 55b99130d4b87118 |
| data/processed/score_hibrido/resumen_normalizacion_full.csv | 3b49181e8d227dcd | 4d8d523020f320fe | 3b49181e8d227dcd |
| reports/score_hibrido/ejemplos_decaimiento.csv | 59a4c61bd5057206 | c0352ea16b6286cc | 59a4c61bd5057206 |

Los 17 archivos quedan idénticos después del rechazo, y los hashes del repo real no cambiaron durante la prueba.

---

## Paso 3: trampas del pipeline

### 3a. Fase6: asserts hardcodeados → consistencia interna
Solo se editó el `source` de 3 celdas de `scripts/Fase6_score_hibrido.ipynb`. No se re-ejecutó, los outputs no se tocaron y se conservó el formato del JSON (indent 1, CRLF): el diff son solo esas líneas. Cada celda lleva un comentario con el porqué (los conteos cambian con cada uid real nuevo y el pipeline automático rompía).

| Celda (id / índice) | Antes | Después |
|---|---|---|
| `4d6a2406` / c2 | `assert len(cobertura_completa_uids) == 234`; `assert len(cobertura_parcial_uids) == 674` | `completa.isdisjoint(parcial)`; `sequence_uid_map <= valid_uids`; `len(completa) + len(parcial) == len(valid_uids \| low_activity_uids)` |
| `2fac584e` / c23 | `assert df_b["uid"].nunique() == 674` | `assert set(df_b["uid"].unique()) == cobertura_parcial_uids` |
| `439635b1` / c37 | `assert n_completa == esperado_completa == 234` (ídem parcial con 674, cruzando contra `tabla_cobertura.csv`) | `assert n_completa == len(cobertura_completa_uids)` y lo mismo para parcial. El cruce con `tabla_cobertura.csv` pasa a ser un **aviso impreso**: ese CSV lo genera Auditoria2, que no está en el pipeline automático, así que puede estar desactualizado sin que la corrida esté mal (decisión del autor) |

Antes de editar se verificó que las condiciones nuevas se cumplen con los datos actuales.

Pendiente cosmético, no tocado porque solo se pidieron asserts: las etiquetas `"(234)"`/`"(674)"` del histograma de c23 y el `print` final de c37 ("verificados contra tabla_cobertura.csv").

### 3b. Fixtures en el reentrenamiento
`eventos_crudos` (lectura `READ ONLY`): 199 filas, 11 uids.

| uid | filas | ts | ¿Entra? | Motivo |
|---|---|---|---|---|
| digital-harlequin-possum-procuratorfiscal | 24 | 2020-05 a 2021-11 | No | replay de CLUE-LDS (time dentro del período) |
| big-maroon-lynx-radiocontroller | 3 | 2017-07-07 | No | replay de CLUE-LDS |
| 197608 | 8 | 2026-08-28 | No | uid numérico ($UID de Git Bash) |
| 197609 | 25 | 2026-08-30 | No | uid numérico ($UID de Git Bash) |
| agentid-verify-uid | 1 | 2026-08-28 | No | verificación manual de agent_id |
| smoketest-aprendizaje-1788116888 | 25 | 2026-08-30 | No | prefijo `smoketest-` |
| test-config-umbrales-nivel-sin-accion | 8 | 2026-10-03 | No | prefijo `test-` |
| test-hu15-explicacion-uid | 21 | 2026-08-30 a 10-02 | No | prefijo `test-` |
| test-hybrid-backdated-uid | 21 | 2026-08-30 a 10-02 | No | prefijo `test-` |
| ensayo-pep | 46 | 2026-10-04 | No | demo con guion (`ensayo_demo_pep.py`) |
| **FEDE-PC-FEDE** | **17** | 2026-09-28 | **Sí** | agente real (trae `agent_id`) |

**Criterio**, implementado en `scripts/export_clue_combinado.py::motivo_exclusion()` y documentado en el docstring. Se aplica después del fetch y antes de escribir, y no borra nada de la base. Se excluye un evento si:
1. su `time` es ≤ `2022-09-29T23:59:59Z` (fin de CLUE-LDS): es un replay de `clue.json` y duplicaría eventos que ya están;
2. su uid empieza con `test-` o `smoketest-`;
3. su uid es solo numérico (`$UID` de Git Bash que se coló en un script);
4. su uid está en `UIDS_EXCLUIDOS = {agentid-verify-uid, ensayo-pep, demo-pfi}`.

`main()` imprime las filas excluidas por uid y motivo, y valida el total contra lo conservado. Se verificó aplicando el filtro a las 199 filas reales: quedan 17 (FEDE-PC-FEDE). No se corrió `main()` porque copia los 14,8 GB de `clue.json`. Test nuevo: `api/tests/test_export_clue_filtro.py` (8 casos, passed). También se corrigió el docstring: CLUE-LDS son datos reales seudonimizados de hBOX, no "sintéticos".

---

## Paso 4: verificación A, ¿la demo VPN depende de `country_changed`?

Script: `scripts/analysis/verificacion_demo_vpn_country_changed.py`. Arma la secuencia que el agente emitiría con `demo_exfil.py --ciclos 14 --pausa 1.2 --vpn RU --vpn-desde-ciclo 7`, siguiendo la tabla de `agent/collectors.py`: `login_successful` + `app_enabled` al arrancar, y por ciclo `file_created`, `file_written`, `app_enabled`/`app_disabled` del auxiliar (2,5 s), `file_renamed` y `file_deleted`. Son 86 eventos con base 12:00 ART. Se pasan por `hybrid_service.process_event()` en proceso, con FakeRedis. Las variantes difieren **solo** en `countryCode` (`isLocalIP` es igual en las dos y no es feature). Es una aproximación: el agente real hace polling y puede sumar eventos de red que acá no se modelan.

`risk_iso` es el percentil poblacional de IsoForest antes del blend personal. `hibrido` es el score final con blend y decay. Se muestra el último evento de cada ciclo.

**Variante A: AR en los ciclos 1-6, RU desde el ciclo 7**

| ciclo | n | país | risk_iso | anom_iso | risk_lstm | anom_lstm | chunks | híbrido | nivel | piso |
|---|---|---|---|---|---|---|---|---|---|---|
| 0 | 2 | AR | 18.6 | False | — | False | 0 | 18.6 | bajo | False |
| 1 | 8 | AR | 77.1 | False | — | False | 0 | 80.2 | alto | False |
| 2 | 14 | AR | 76.7 | False | — | False | 0 | 77.2 | alto | False |
| 3 | 20 | AR | 76.7 | False | — | False | 0 | 76.9 | alto | False |
| 4 | 26 | AR | 76.8 | False | — | False | 0 | 76.9 | alto | False |
| 5 | 32 | AR | 75.3 | False | — | False | 0 | 76.5 | alto | False |
| 6 | 38 | AR | 75.0 | False | — | False | 0 | 76.4 | alto | False |
| 7 | 44 | RU | 98.4 | True | — | False | 0 | 90.5 | critico | False |
| 8 | 50 | RU | 98.5 | True | 85.9 | False | 1 | 69.2 | alto | True |
| 9 | 56 | RU | 98.5 | True | 85.9 | False | 1 | 70.4 | alto | False |
| 10 | 62 | RU | 98.5 | True | 85.9 | False | 1 | 71.0 | alto | False |
| 11 | 68 | RU | 98.5 | True | 85.9 | False | 1 | 82.3 | alto | False |
| 12 | 74 | RU | 98.5 | True | 85.9 | False | 1 | 71.2 | alto | False |
| 13 | 80 | RU | 98.5 | True | 85.9 | False | 1 | 71.2 | alto | False |
| 14 | 86 | RU | 98.5 | True | 85.9 | False | 1 | 82.4 | alto | False |

Resumen A: máx. híbrido 95,4; niveles {bajo, medio, alto, crítico}; 6 eventos con piso; 48 con `anom_iso`; 0 con `anom_lstm`.

**Variante B: siempre AR**

| ciclo | n | país | risk_iso | anom_iso | risk_lstm | anom_lstm | chunks | híbrido | nivel | piso |
|---|---|---|---|---|---|---|---|---|---|---|
| 0 | 2 | AR | 18.6 | False | — | False | 0 | 18.6 | bajo | False |
| 1 | 8 | AR | 77.1 | False | — | False | 0 | 80.2 | alto | False |
| 2 | 14 | AR | 76.7 | False | — | False | 0 | 77.2 | alto | False |
| 3 | 20 | AR | 76.7 | False | — | False | 0 | 76.9 | alto | False |
| 4 | 26 | AR | 76.8 | False | — | False | 0 | 76.9 | alto | False |
| 5 | 32 | AR | 75.3 | False | — | False | 0 | 76.5 | alto | False |
| 6 | 38 | AR | 75.0 | False | — | False | 0 | 76.4 | alto | False |
| 7 | 44 | AR | 75.2 | False | — | False | 0 | 76.6 | alto | False |
| 8 | 50 | AR | 75.3 | False | 8.0 | False | 1 | 48.8 | medio | False |
| 9 | 56 | AR | 75.8 | False | 8.0 | False | 1 | 48.9 | medio | False |
| 10 | 62 | AR | 75.4 | False | 8.0 | False | 1 | 49.0 | medio | False |
| 11 | 68 | AR | 75.5 | False | 8.0 | False | 1 | 59.3 | medio | False |
| 12 | 74 | AR | 75.5 | False | 8.0 | False | 1 | 49.3 | medio | False |
| 13 | 80 | AR | 75.4 | False | 8.0 | False | 1 | 49.3 | medio | False |
| 14 | 86 | AR | 75.6 | False | 8.0 | False | 1 | 59.3 | medio | False |

Resumen B: máx. híbrido 82,3; niveles {bajo, medio, alto}; 0 eventos con piso; 0 con `anom_iso`; 0 con `anom_lstm`. A y B difieren en nivel en 43 de los 86 eventos: todos a partir del primer evento con RU.

**Conclusión.** En los ciclos 1-6 la ráfaga de archivos alcanza por sí sola para llevar el nivel a `alto` (risk_iso ~75-77), sin cambio de país. Lo que la demo muestra después, el `crítico` del ciclo 7-8 y el `alto` sostenido una vez que entra el LSTM, se explica entero por la ubicación, y **por los dos modelos, no solo por el LSTM**:
- en IsoForest, `n_distinct_countries` = 2 lleva risk_iso de 75 a 98,5 y activa `is_anomaly_iso`, que sostiene el piso;
- en el LSTM, el único `country_changed=1` de la secuencia lleva su risk de 8,0 a 85,9.

Sin cambio de país, al cerrar el primer chunk el LSTM (risk 8) arrastra el híbrido a `medio` (~49-59).

---

## Paso 5: verificación B, ¿importa el orden sin `country_changed`?

### 5a. LSTM: ablación de orden sobre TODO el test
Script: `scripts/analysis/ablacion_orden_lstm.py`. Test completo: 37.254 secuencias de 36 usuarios; el 99,6% no tiene ningún cambio de país. Cada secuencia se permuta al azar (seed 42), aplicando la misma permutación a tipo y numéricas. Valor escalado de "sin cambio" de `country_changed` = −0,02124. Tiempo: 25 s.

| condición | n | Spearman(orig, perm) | error medio orig | error medio perm | Δ medio | Δ % | mediana orig | mediana perm |
|---|---|---|---|---|---|---|---|---|
| 1. original | 37254 | 0.9890 | 0.12253 | 0.14583 | +0.02330 | +19.0% | 0.00132 | 0.00132 |
| 2. country_changed neutralizado | 37254 | 0.9888 | 0.03429 | 0.05252 | +0.01823 | +53.2% | 0.00132 | 0.00132 |
| 3. solo secuencias sin cambio de país | 37096 | 0.9888 | 0.03247 | 0.05064 | +0.01817 | +56.0% | 0.00131 | 0.00132 |

**Conclusión:**
- Sacar `country_changed` no cambia la respuesta: con o sin esa feature, permutar los 50 pasos deja el ranking de errores casi intacto (Spearman 0,989 en las tres condiciones).
- El error medio sube en términos relativos (+53-56% sin país) porque el modelo reconstruye peor secuencias desordenadas. Pero ese aumento casi no cambia qué secuencias quedan arriba, y la mediana no se mueve.
- Además, neutralizar `country_changed` baja el error medio del test de 0,1225 a 0,0343: esa feature explica el ~72% del error medio sobre todo el test (66,7% en la muestra del diagnóstico).
- El orden temporal no es lo que discrimina, tampoco cuando se saca el artefacto de país.

### 5b. IsolationForest: ablación por feature (reemplazo por la mediana de train)
Script: `scripts/analysis/ablacion_features_isoforest.py`. Split p80 por fecha (corte 2021-08-02): train 49.048, test 12.236, 99 anomalías en test (0,81%).

| feature | mediana train (escalada) | filas test ≠ mediana | Spearman(orig, ablada) | anomalías que desaparecen | anomalías que aparecen | anomalías en test tras ablar |
|---|---|---|---|---|---|---|
| n_events | -0.0991 | 12182 | 0.9635 | 57 de 99 | 0 | 42 |
| n_distinct_types | -0.3471 | 8029 | 0.9651 | 15 de 99 | 1 | 85 |
| n_distinct_countries | -0.0972 | 0 | 1.0000 | 0 de 99 | 0 | 99 |
| n_file_events | -0.0918 | 11723 | 0.9906 | 31 de 99 | 0 | 68 |
| n_login_events | -0.0327 | 11571 | 0.9905 | 50 de 99 | 0 | 49 |
| avg_hour | -0.0206 | 12234 | 0.9361 | 10 de 99 | 0 | 89 |
| off_hours_ratio | -0.3538 | 12195 | 0.9363 | 6 de 99 | 0 | 93 |
| type_entropy | 0.0803 | 12236 | 0.9431 | 8 de 99 | 1 | 92 |

`n_distinct_countries` > 1: 573 de 49.048 días en train, **0 de 12.236 en test**. Prueba de sensibilidad: forzar `n_distinct_countries = 2` en todo test hace pasar las anomalías de **99 a 6.075 (49,6% de los días de test)**.

**Conclusión:**
- Sobre el test real ninguna feature domina el ranking: todos los Spearman están entre 0,94 y 0,99. Las anomalías se reparten sobre todo entre volumen (`n_events`, 57/99) y logins (`n_login_events`, 50/99).
- `n_distinct_countries` no aparece en esa ablación solo porque en test nunca vale más de 1. Cuando dispara, decide: con 2 países, la mitad de los días se vuelven anómalos.
- IsoForest tiene el mismo "interruptor de país" que el LSTM. Es latente en los datos de evaluación y decisivo en la demo (Paso 4).

---

## Estado de los hallazgos del diagnóstico

**Cerrados en esta sesión**
- Artefactos rechazados del 02/09 + referencias de otro modelo (Crítico): set coherente del 02/09 con referencias propias (Paso 1). Matiz: el set sigue siendo el que RF-21 rechazó, pero el diagnóstico mostró que ese rechazo fue por ruido y no hay ningún set alternativo completo.
- El reentrenamiento no regeneraba referencias (Crítico): `export_train_references.py` entra al pipeline y al respaldo (Paso 2).
- Dos productores de `config_score_hibrido.json` (Bajo): queda solo Fase6.
- Asserts 234/674 en Fase6 (Medio): reemplazados (Paso 3a).
- Fixtures y replays en `clue_combinado` (Medio): filtro en el adapter (Paso 3b).
- Docstring "sintético" (B.2): corregido.
- Desvío de la referencia LSTM no medido (G.3): medido, +5,3% en la media.
- Vínculo demo VPN ↔ `country_changed` (inferido en E.4): **confirmado** y ampliado a IsoForest (Paso 4).
- Ablación de orden sobre todo el test (pendiente §6): hecha, con y sin país (Paso 5a).
- Afirmación desactualizada de CLAUDE.md sobre la falta de pin de TF/numpy/pandas: corregida.

**Siguen abiertos (sin cambios en esta sesión)**
- No hay ninguna medida de capacidad de detección, y la métrica `<=` de RF-21 decide por ruido (Críticos 1 y 2).
- LSTM: dominado por `country_changed`, confundido con el volumen de actividad (−0,68), no determinista, con split aleatorio por usuario.
- Calibración del híbrido con leakage; skew entrenamiento/producción (E.1-E.7); husos horarios; producción fuera de dominio.
- `lstm_threshold.pkl` cargado sin uso; comentario "sliding window".
- Qué artefactos sirve la EC2: no verificado.

**Hallazgos nuevos**
1. **pytest local escribía en Postgres real.** Los uids `test-hu15-explicacion-uid`, `test-hybrid-backdated-uid` y `test-config-umbrales-nivel-sin-accion` del `eventos_crudos` real tienen `created_at` del 03/10, coincidente con corridas de la suite. Con un `.env` de raíz que define `SUPABASE_DB_URL`, los tests que hacen `POST /eventos` persisten. En esta sesión todo corrió con `SUPABASE_DB_URL=` vacío y quedó anotado en CLAUDE.md. Una fixture en `api/tests/conftest.py` que lo fuerce queda como propuesta.
2. **Fase6 c37 dependía de Auditoria2**, que no está en el pipeline automático: el pipeline rompía aunque el conteo fuera correcto. Se resolvió con un aviso (3a).
3. **IsoForest también tiene un interruptor de país** (5b): `n_distinct_countries=2` vuelve anómalo el 49,6% de los días de test. La pregunta abierta 5 del diagnóstico ("¿qué hacemos con la ubicación?") afecta a los dos modelos, no solo al LSTM.
4. **El ruido de fondo de la demo ya alcanza `alto` sin VPN** (Paso 4, ciclos 1-6): la ráfaga de archivos lleva risk_iso a ~76 desde el primer ciclo. El escalamiento a `crítico` y el `alto` sostenido después del primer chunk dependen de la ubicación.
5. **`data/user_profile_entropy.csv` (salida de Fase1) está versionado en git.** La versión de disco es la commiteada (674 parciales, sin `agentid-verify-uid`) y no la de la corrida del 02/09 (675). No afecta a la API, pero re-ejecutar Fase6 suelto sobre este estado da conteos distintos de los de `score_hibrido_final.csv`. Además, cada reentrenamiento ensucia el árbol de git. Ahora el filtro de 3b saca a `agentid-verify-uid` del próximo reentrenamiento.
6. Las 5 discrepancias de `digital-harlequin…` (cobertura parcial) aparecen con `total_events < 20`, pero el blend personal no está "apagado" ahí: `_peso_personal` es `min(total/N, 1) × 0,7`, mayor que 0 desde el primer evento. El criterio "parcial sin blend activo" del test de regresión clasifica como MISMATCH algo que es efecto del blend. Ya se conocía su origen (Fase 2a); queda anotado el mecanismo.

---

## Archivos tocados (todo sin commitear)

**Modificados**
- `.gitignore`: `scripts/models_snapshot_*/`.
- `CLAUDE.md`: bullet de backup/restauración (set completo, productor único, filtro, `SUPABASE_DB_URL=` en pytest) y pin de TF/numpy/pandas.
- `api/app/scoring/reentrenamiento_scheduler.py`: `ARCHIVOS_RESPALDO` y `construir_comandos_pipeline`.
- `api/app/scoring/main.py`: mensaje de arranque cuando falta un artefacto.
- `api/tests/test_reentrenamiento_backup.py`: +1 test.
- `scripts/export_train_references.py`: ya no escribe `config_score_hibrido.json`.
- `scripts/export_clue_combinado.py`: filtro `motivo_exclusion()`/`filtrar_payloads()` y docstring.
- `scripts/Fase6_score_hibrido.ipynb`: source de las celdas `4d6a2406` (c2), `2fac584e` (c23) y `439635b1` (c37).

**Nuevos (versionables)**
- `api/tests/test_export_clue_filtro.py`
- `scripts/analysis/verificacion_demo_vpn_country_changed.py`
- `scripts/analysis/ablacion_orden_lstm.py`
- `scripts/analysis/ablacion_features_isoforest.py`
- `docs/analysis/sesion_higiene_pipeline_20261006.md` (este archivo)

**Artefactos (ignorados por git)**
- `models/score_hibrido/iso_train_reference.pkl` y `lstm_user_mean_error_train_reference.pkl`: regenerados.
- `scripts/models_snapshot_20261006/`: snapshot previo, 20 archivos.

**`git status --short`** al cierre:

```
 M .claude/settings.json
 M .gitignore
 M CLAUDE.md
 M api/app/scoring/main.py
 M api/app/scoring/reentrenamiento_scheduler.py
 M api/tests/test_reentrenamiento_backup.py
 M scripts/Fase6_score_hibrido.ipynb
 M scripts/export_clue_combinado.py
 M scripts/export_train_references.py
?? api/tests/test_export_clue_filtro.py
?? docs/analysis/
?? docs/general/diagnostico_alternativas_agregacion_rms_20260902.md
?? docs/general/gap_5a_full_run_comandos_20260904.md
?? docs/general/rf21_promocion_real_intento2_20260902.md
?? scripts/analysis/ablacion_features_isoforest.py
?? scripts/analysis/ablacion_orden_lstm.py
?? scripts/analysis/gap_5a_checkpoint/
?? scripts/analysis/gap_5a_full_run.pid
?? scripts/analysis/verificacion_demo_vpn_country_changed.py
```

`.claude/settings.json` venía modificado de antes de la sesión. `docs/general/*.md`, `scripts/analysis/gap_5a_*` y el resto de `docs/analysis/` ya estaban sin trackear: no se tocaron.
