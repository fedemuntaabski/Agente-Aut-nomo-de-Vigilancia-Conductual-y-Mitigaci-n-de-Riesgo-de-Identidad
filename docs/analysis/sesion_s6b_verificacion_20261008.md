# Sesión S6b: verificación y correcciones del informe de modelos (2026-10-08)

**Rama:** `docs/s6b-verificacion`, creada desde `feature/cierre-modelos` (S6) con su working tree sin commitear. Sin commits.
**Restricciones respetadas:** no se escribió en Redis ni en Postgres. Las únicas consultas a Supabase fueron dos lecturas, ambas dentro de una transacción `SET TRANSACTION READ ONLY` (conteo de `eventos_crudos` y esquema de `metricas_modelo`). No se reentrenó, no se tocaron notebooks ni código. Los scripts de simulación quedaron en el scratchpad, fuera del repo.

---

## Parte A: verificaciones

### A1. Corte temporal del gate

**Cómo se calcula el corte.**
- `scripts/Fase4_forest.ipynb`, celda del split: `split_date = df_sorted['date'].quantile(0.8)` sobre las filas usuario-día de `isoforest_features.parquet`, y después `train_mask = date <= split_date`. El `assert str(split_date) == sc.CORTE_TEMPORAL` solo corre `if V2`. En v1 el corte depende de los datos.
- `scripts/Fase3_engineering.ipynb` (~l.1633, rama v2): calcula el mismo cuantil para ajustar el escalador y también lo verifica con `assert`. En v1 el escalador se ajusta sobre todo.
- LSTM: v1 no tiene corte temporal (split aleatorio por usuario, `lstm_split_users.pkl`). v2 usa `sc.CORTE_TEMPORAL` fijo (`fin < CORTE_TEMPORAL + 1 día`).
- La base de IsolationForest es `clean_valid_*` + `clean_low_activity_*` (Fase3 ~l.1263). Fase2 solo saca las cuentas de servicio (>500.000 eventos) y las IP anónimas. Por eso **todo usuario-día que pase `export_clue_combinado.motivo_exclusion` termina siendo una fila del cuantil**, aunque el usuario tenga menos de 20 eventos.
- El gate (`metricas_service.precondicion`) lee el primer día de `isoforest_test_results.parquet` del candidato y exige que sea `2021-08-03`.

**Simulación (sin entrenar).** Se usó pandas 2.2.2, la misma llamada `quantile(0.8)` sobre las fechas de los 61.284 usuario-días actuales de `data/feature/isoforest_features.parquet`, y se agregaron filas posteriores a 2022:

| escenario | uid-días post-2022 | corte resultante |
|---|---|---|
| features actuales (incluye 1 fila `agentid-verify-uid` 2026-08-28) | 1 | 2021-08-02 |
| `eventos_crudos` hoy con el filtro de export (ver abajo) | 1 | **2021-08-02** |
| umbral | 28 | 2021-08-03 |
| | 64 | 2021-08-04 |
| | 99 | 2021-08-05 |
| | 398 | 2021-08-14 |

`eventos_crudos` real (lectura): 199 filas. 17 pasan `motivo_exclusion`, todas de `FEDE-PC-FEDE` y del mismo día (2026-09-28). Eso da 1 usuario-día. El resto son replays de CLUE, fixtures `test-`/`smoketest-`, uids numéricos y `demo-pfi`/`ensayo-pep`/`agentid-verify-uid`. El usuario-día de `agentid-verify-uid` que hoy está en features lo excluiría el filtro actual, así que el conteo neto no cambia.

**Conclusión.** Con los datos de hoy, un reentrenamiento **no** se rechazaría por corte. Pero bastan **28 usuario-días nuevos** posteriores a 2022, del orden de un mes de captura de un equipo (dos semanas con dos), para que el corte pase a 2021-08-03. Desde ese momento el primer día de test pasa a ser 2021-08-04, y el gate rechaza por fail-safe **todo** reentrenamiento con datos nuevos, que es justamente el caso para el que existe RF-20/21.

Hallazgo lateral: el `isoforest_test_results.parquet` vigente tiene 12.236 filas, y una de ellas es `agentid-verify-uid` del 2026-08-28. El conteo de 12.236 usuario-días del "período de test" que usan los documentos incluye esa fila. No cambia ninguna cifra del informe.

**Alternativas (propuestas, no implementadas).**
1. **Fijar el corte al reentrenar.** En Fase3/Fase4 v1, usar `split_date = sc.CORTE_TEMPORAL` en vez del cuantil, como ya hace v2 con su `assert`. El gate no cambia. Cuesta una edición de notebook en una sesión aparte. Con este cambio, los datos nuevos del agente siempre quedan en test de ISO y nunca en train. Si se quiere que el modelo aprenda de ellos, el corte fijo tiene que moverse a mano y el benchmark DEV regenerarse con ese corte.
2. **Gate relativo al corte del candidato.** Leer el corte real del candidato (último día de train), y puntuar candidato y vigente **solo** sobre los días DEV posteriores a ese corte, con el mismo subconjunto para ambos. El fail-safe quedaría solo si quedan menos de N víctimas utilizables. Se mantiene la comparación limpia sin tocar notebooks, a costa de evaluar sobre menos días a medida que el corte avance.
   - Nota sobre la sugerencia "evaluar el gate solo sobre ventanas anteriores al corte vigente": no aplica tal cual. Todos los días DEV son posteriores al corte (2021-08-03 en adelante), y lo que hay que excluir son los días que el candidato absorbió en su train.

### A2. `metricas_modelo`

SQL de la extensión, `api/app/scoring/sql/010_metricas_modelo_gate_benchmark.sql` (untracked, de S6):

```sql
ALTER TABLE metricas_modelo
    ALTER COLUMN metrica_valor DROP NOT NULL,
    ALTER COLUMN cantidad_muestras DROP NOT NULL,
    ADD COLUMN IF NOT EXISTS rol      TEXT,   -- 'candidato' | 'vigente' (NULL en filas viejas)
    ADD COLUMN IF NOT EXISTS metricas JSONB,
    ADD COLUMN IF NOT EXISTS motivo   TEXT;
```

Estado en Supabase (`information_schema.columns`, solo lectura): `id bigint`, `modelo text`, `metrica_valor double NOT NULL`, `cantidad_muestras integer NOT NULL`, `es_vigente boolean`, `created_at timestamptz`. No existen `rol`, `metricas` ni `motivo`. Filas: `iso` ×4, `lstm` ×4, ninguna `benchmark_dev`. **La migración 010 está pendiente de aplicar.** No se aplicó. Hasta que se aplique, `history_store.write_metrica_modelo()` falla de forma best-effort, como ya documenta el encabezado del SQL.

### A3. Artefactos cargados contra el set 02/09

No existe un manifest de artefactos de modelo. El `manifest.json` del benchmark solo guarda MD5 de entradas de datos (`clean_valid_*`, `lstm_split_users.pkl`, `type_encoding.pkl`). La referencia del set 02/09 es el inventario de `sesion_higiene_pipeline_20261006.md`: MD5 en §1a y §1b, SHA-256 (16 caracteres) en §2d.

Se tomaron los 9 archivos de `api/app/scoring/artifacts.py::ARTIFACT_PATHS`:

| archivo | mtime | sha256 | MD5 (8) | HIG | artifacts_v2 (sha256, 16) |
|---|---|---|---|---|---|
| scripts/models/isolation_forest.joblib | 2026-09-02 11:13 | 8de938982e309557522aa7fe6594b81124494bb7818942a17626371673dac470 | 70d292c1 | ✔ §1a `70d2`, §2d | 6c906d825bd2ca26 ✘ |
| scripts/models/lstm_autoencoder.keras | 2026-09-02 11:32 | d5f12c899e0eee4890b1cfdb38965a997480170c8446d99f9e556156b1bae4d2 | 02171124 | ✔ `0217` | c46c72da429ff767 ✘ |
| data/feature/scaler_isoforest.pkl | 2026-09-02 11:13 | 631698514d3fcc73a898d56e01fe4d8bdede7c6dd64f2d35dca51276e60a7607 | 43e58164 | ✔ `43e5` | 9677fe0b86b17ca0 ✘ |
| data/feature/scaler_lstm.pkl | 2026-09-02 11:12 | 51b7f52e44c83b86e105204e191f7f720212dea564c8547f3ce1cda677efb2b8 | 52e4ae39 | ✔ `52e4` | 92e9fb65ed8583b8 ✘ |
| data/feature/type_encoding.pkl | 2026-09-02 11:11 | c88416d5d7f505fd03c864518b22983013a4daf7ef5c0c0cd048922e30af1141 | f039f8c5 | ✔ `f039` | c88416d5d7f505fd = (idéntico) |
| scripts/models/lstm_threshold.pkl | 2026-09-02 11:32 | 15bb00ffc4b7a4ac178697d8ccc4d01a6cc42fe307a62eea1a4b4da1e37fc7d9 | 45ba87ba | ✔ `45ba` | 0751e999f60bd2c8 ✘ |
| models/score_hibrido/config_score_hibrido.json | 2026-09-02 11:38 | ddd6e60e705114a5548b365acd4eae72bf911be4b40e7ae65555e066ea687f0e | 7dbf6050 | ✔ `7dbf` | 5c24cfd6b69c4868 ✘ |
| models/score_hibrido/iso_train_reference.pkl | 2026-10-06 15:11 | 95d41f5700268a7e943284e87797403c2a3fa68aa9c3bdd5f29398fe671a90de | f147b1e7 | ✔ §1b "después" | 19e8df648ad69e11 ✘ |
| models/score_hibrido/lstm_user_mean_error_train_reference.pkl | 2026-10-06 15:11 | 3bab9693a0d0a32e514ff75b4616e0604b10d178aa32859407e586e3270de484 | bea169bb | ✔ §1b "después" | f3ad9811f244c3ac ✘ |

- Los 9 coinciden con el set 02/09, con referencias regeneradas el 06/10. Los SHA-256 coinciden además con la columna "antes" de §2d.
- Ninguno viene de `artifacts_v2/`. La única coincidencia es `type_encoding.pkl`, byte-idéntico porque v2 reusa el mismo encoding, y su mtime es del 02/09.
- `config_score_hibrido.json` no tiene la clave `feature_set`, así que corre v1. `artifacts.py` no referencia `artifacts_v2`.
- El snapshot `scripts/models_snapshot_20261006/` tiene los mismos MD5, salvo las dos referencias, que en el snapshot son las viejas del 28/08 (`bc74…`, `98c4…`), como era de esperar.

### A4. Ramas y lo que arrastraría un merge

- `feature/cierre-modelos` (S6) se creó "from HEAD" según el reflog, en **82c298c**, que es la punta de `feature/modelos-v2`. No tiene commits propios: todo S6 está sin commitear.
- `main` (abb678e) tiene solo "Initial commit". Un merge a `main` traería el repo entero (553 archivos). La rama de integración real es `integracion/plan-b-75` (ff2c5dc). S6 está **6 commits** por delante de ella y 0 por detrás:

| commit | contenido |
|---|---|
| a179c42 | higiene del pipeline (Fase6, `export_train_references.py`, `export_clue_combinado.py`, scheduler, tests) |
| fab0d75 / 0a9b3ef / d453542 | benchmark, candidatos, prueba K (scripts/benchmark, docs) |
| **05eb9a4 "commit1"** | **modelos v2** (detalle abajo) |
| 82c298c | doc `modelos_v2_20261008.md` |

Lo que arrastra 05eb9a4 en notebooks y código:
- **Notebooks** Fase3, Fase4, Fase5 y Fase6 (+145/−46 en total): rama `V2 = sc.FEATURE_SET == 'v2'`, rutas vía `_score_common` (`PFI_OUTPUT_ROOT`/`PFI_FEATURE_SET`), split LSTM por secuencia (`lstm_split_seq.npy`), `assert` del corte en v2, escalador solo con train en v2, referencia LSTM v2 por media de secuencias de train, y `config["feature_set"]` escrito solo si ≠ v1.
- **API**: `features.py` (+92: `FEATURE_SETS`, `feature_set_de`, `columnas`, `zona_horaria`, `n_share_events`). `hybrid_service`, `isoforest_service`, `lstm_service`, `drift_service`, `personal_baseline_service`, `redis_state` (`n_share_events` en `IsoDayState`, deserialización de baseline por columnas), `explainability` y `routes` quedan parametrizados por feature set.
- **Scripts**: `_score_common.py` (+45), `_audit_common.py`, `export_train_references.py`, `scripts/benchmark/*` (v1/v2), `comparar_v1_v2.py`.
- **Tests**: `api/tests/test_paridad_features_v2.py`.
- **Ruido**: binario `scripts/analysis/gap_5a_full_run.pid` (S6 ya lo tiene en staging como borrado) y `gap_5a_checkpoint/meta.json`.

Con config sin `feature_set`, v1 está verificado bit-idéntico según CLAUDE.md, pero el merge introduce el código de v2 en el camino vivo de scoring. Si se quiere integrar S6 sin v2, habría que hacer cherry-pick o rebase sobre a179c42..d453542 excluyendo 05eb9a4. Antes conviene revisar si los cambios de S6 en `generar_escenarios.py`/`metricas.py`/`gate_promocion.py` dependen de lo que 05eb9a4 agregó a `scripts/benchmark/` (`puntuar.py --artifacts-dir`, por ejemplo). No se verificó en esta sesión.

### A5. Comentarios obsoletos "RF-21, sin implementar"

Ya no están. `api/app/scoring/schemas.py:247` dice "La recarga de modelos en la API viva ocurre via RF-21 (implementado, hot-swap condicionado a promocion)", y `api/app/scoring/config_store.py:21` "…ocurre via RF-21 (implementado, condicionada a promocion)". Se corrigieron en el commit 2e8c84c ("documentacion y cierres"). `grep -rn "sin implementar" api/app --include=*.py` devuelve 0 resultados.

---

## Parte B: cambios en `docs/analysis/informe_final_modelos.md`

Ninguna cifra nueva: todas salen de los documentos fuente o de `metricas_v1_holdout.csv`, cuyo sha256 `1a0e2c47…` coincide con el de `manifest.json["holdout_usos"]`.

| sección | antes | después |
|---|---|---|
| Claves | 7 claves | + `[RMS]` (`docs/general/diagnostico_rms_personal_risk_agregacion_20260903.md`) y `[S6B]` (este documento) |
| §4.3 | "27 víctimas… forzadas en DEV" | + definición de **DEV-val (13)** y **DEV-test (14)** como subconjuntos de DEV (split por usuario del LSTM en la primera versión del benchmark) |
| §4.4 | "toda la población de prueba (12.236…)" | "todo el **período de test de IsolationForest** (posterior al corte 2021-08-02: 12.236 usuario-días, 262 usuarios)", y se aclara que "test" es siempre ese período |
| §3, §6.5 | "período de prueba", "en la prueba", "toda la prueba" | "período de test (de IsolationForest)" |
| §5 título | "Resultados finales en HOLDOUT del sistema en producción" | "…, evaluado a día cerrado (sin línea base personal ni agregado parcial)", con una frase que remite a §4.6 |
| §5 | — | **Tabla 5.1b**: ROC-AUC [IC] del híbrido sin decaimiento, DEV/HOLDOUT, sin país, desde las filas `modelo = hibrido` del CSV |
| §5 Tabla 5.3 | fila "población de prueba" | "período de test de IsolationForest" |
| §5 | — | línea explícita: la FPR ante cambios de ubicación legítimos no se midió, porque los negativos no tienen país |
| §5 lectura 1 | "HOLDOUT confirma DEV… no hay indicios de sobreajuste" | "HOLDOUT como estimación limpia del vigente": no se adoptó nada de lo explorado en DEV, así que no había selección que desmentir; las diferencias DEV–HOLDOUT caen dentro de los IC |
| §5 lectura 3 | "sin decaimiento… S2 y S3 (0,86-0,88)" | "(0,80-0,88 en HOLDOUT, Tabla 5.1b; 0,86-0,88 sin contar S2 k=2)". El rango anterior omitía S2 k=2 = 0,80 |
| §6 intro | — | párrafo: VAL/TEST de los documentos fuente pasan a llamarse DEV-val/DEV-test, y sus cifras no son comparables con las de §5/§7 |
| §6.1-§6.3 | "VAL", "TEST", "validación", "prueba", "población de prueba" | "DEV-val", "DEV-test", "período de test de IsolationForest" |
| §6.2 | — | párrafo "Por qué el vigente tiene AUC primaria 0,85 aquí y 0,77 en §5 y §7": 0,845 = DEV-test (14 víctimas, primera versión) [CAND §3; CONF §1]; 0,7726 = 62 víctimas DEV del ampliado [CIERRE §3.3]; DEV-val = 0,68 |
| §7 | — | "Alcance del margen": 0,02 es del orden del ruido entre semillas, así que un candidato equivalente puede quedar rechazado y uno algo peor puede pasar |
| §7 | — | "Fragilidad del corte temporal": 28 usuario-días bastan para que el gate rechace todo (remite a A1) |
| §7 | — | "Desalineación con el requisito formal": la letra de RF-21 ("iguala o mejora") y el paso 5 de CU-03 deben actualizarse en el documento de requerimientos |
| §8 constructo | — | + bullet: FPR ante cambios de ubicación legítimos no medida |
| §8 externa | cita `[BENCH §6; CLAUDE.md]` | `[BENCH §6; RMS]` |
| §10 (nueva) | — | **Conclusiones** con los números titulares (AUC HOLDOUT sin país, recall ≥alto con y sin país, FPR, componentes, no-adopciones, gate) |

## Pendientes que deja la sesión (no ejecutados)

- Aplicar `010_metricas_modelo_gate_benchmark.sql` a mano en Supabase.
- Decidir entre las alternativas de A1 antes de la primera corrida automática con datos del agente. Hoy hay 1 usuario-día y el umbral es 28.
- Actualizar RF-21 y CU-03 en `docs/requerimientos/requerimientos_v7_3_para_latex.md`.
- Decidir cómo se integra S6 (con o sin 05eb9a4) en `integracion/plan-b-75`.
- CLAUDE.md no se tocó. Si se adopta, conviene sumar la fragilidad del corte al bullet RF-21 de "Estado final de los modelos".
