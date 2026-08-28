# Regeneración del baseline offline sobre `clue.json` (2026-08-28)

Sesión de **solo regeneración de artefactos** para destrabar `scripts/run_regression_test.py` —
sin tocar código de entrenamiento/arquitectura, sin usar `clue_combinado.json`, sin nada de RF-21
(promoción/hot-swap). Nada comiteado ni pusheado.

## Estado de partida (por qué hacía falta esto)

`scripts/run_regression_test.py` lee "esperado" de `data/processed/score_hibrido/score_hibrido_final.csv`
y "actual" recalculando con los artefactos que `api/app/scoring/artifacts.py` carga desde
`scripts/models/*.joblib`/`.keras` + `models/score_hibrido/{config_score_hibrido,iso_train_reference,
lstm_user_mean_error_train_reference}`. Al empezar esta sesión esos artefactos estaban en un estado
inconsistente: la mayoría databan del 25/08 (corrida real RF-20/RF-21 sobre `clue_combinado.json`,
ver `docs/general/rf20_rf21_corrida_automatica_real_20260825.md`), pero
`iso_train_reference.pkl`/`lstm_user_mean_error_train_reference.pkl` seguían siendo del 17/07 (era
`clue.json`, nunca regenerados en esa corrida). Ese desfasaje es, con alta probabilidad, el
"artefacto faltante" referido por el usuario (confirmado en sesión previa RF-13).

Corrección de criterio hecha en esta sesión: la cifra "0.920245" que se recordaba como el MISMATCH
histórico de `big-maroon-lynx-radiocontroller` es **anterior a Fase 2a** (pre-`aed9282`). Con Fase 2a
ya mergeada (sin tocar en esta sesión) y corriendo sobre `clue.json`, la línea base correcta es la de
`docs/general/rf19_validacion_e2e.md` (22/08): **6 discrepancias** — 5 fechas de
`digital-harlequin-possum-procuratorfiscal` (deuda conocida de Fase 2a, blend `personal_baseline` en
cobertura parcial) + `big-maroon-lynx-radiocontroller` 2022-09-29, `diff=17.848694`.

## Paso 0 — Preflight

- Intérprete: `.venv/Scripts/python.exe` → `numpy 1.26.4`, `tensorflow 2.16.1`, `psycopg2 2.9.9` —
  coincide exactamente con lo pedido. Usado explícito en todos los comandos.
- Rama `fix/entorno-python` solo existe en `origin`, no mergeada a `analysis/observabilidad-health`
  (rama actual, tree limpio al arrancar). No se cambió de rama — la condición alternativa del pedido
  (intérprete `.venv` explícito confirmado) ya estaba satisfecha.

## Paso 1 — Backup de los artefactos `clue_combinado` (25/08)

Copiados antes de sobreescribir, a `_backup_clue_combinado_20260825_20260828_142542/` (raíz del
repo, fuera del árbol versionado, ~14MB):
- `scripts_models/`: `isolation_forest.joblib`, `lstm_autoencoder.keras`, `lstm_split_users.pkl`,
  `lstm_threshold.pkl`
- `models_score_hibrido/`: `config_score_hibrido.json`, `iso_train_reference.pkl`,
  `lstm_user_mean_error_train_reference.pkl`
- `data_processed_score_hibrido/`: `isoforest_risk_full.parquet`, `lstm_risk_full.parquet`,
  `resumen_normalizacion_full.csv`, `score_hibrido_final.{csv,parquet}`
- `reports_score_hibrido/`: los `.csv` de auditoría de Fase6 (sin `.parquet` ahí, no había)

## Paso 2 — Cambio temporal de `DATA_PATH`

`scripts/Fase1_analisis.ipynb` y `scripts/Fase2_limpieza.ipynb`: `clue_combinado.json` → `clue.json`
(única línea tocada en cada uno, vía `NotebookEdit` sobre la celda de imports). Ningún otro notebook
referencia `DATA_PATH` directamente (confirmado por grep antes de arrancar).

## Paso 3 — Ejecución del pipeline

Orden: `Fase1_analisis` → `Fase2_limpieza` → `Fase3_engineering` → `Fase4_forest` →
`Fase5_autoencoders` → `Auditoria2_cobertura_cruzada` (dependencia dura de Fase6, `tabla_cobertura.csv`)
→ `Fase6_score_hibrido`. Cada uno vía
`jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=-1`, sin tocar
ninguna celda de lógica. Los 7 notebooks terminaron con exit code 0, sin errores.

Timeline aproximado por artefacto de salida (mtimes reales):

| Hora  | Artefacto |
|---|---|
| ~14:26 | arranque (post-backup) |
| 15:06  | `scripts/models/isolation_forest.joblib` (Fase4) |
| 15:37  | `scripts/models/lstm_autoencoder.keras` (Fase5) |
| 15:37  | `reports/.../tabla_cobertura.csv` (Auditoria2) |
| 15:38  | `data/processed/score_hibrido/*`, `models/score_hibrido/config_score_hibrido.json` (Fase6) |

Total end-to-end (Fase1→Fase6): **~1h12min** — más rápido que la corrida clue_combinado del 25/08
(~1h50min) pese a tamaño de archivo casi idéntico (14.86GB ambos), porque esta corrida offline no
escribe a Postgres por evento (a diferencia del regression test del paso 5).

## Paso 4 — `export_train_references.py`

```
iso_train_reference: 49048 valores (split_date=2021-08-02) -> models/score_hibrido/iso_train_reference.pkl
lstm_user_mean_error_train_reference: 163 usuarios -> models/score_hibrido/lstm_user_mean_error_train_reference.pkl
config_score_hibrido: w_iso=0.5, vida_media_dias=3.0 -> models/score_hibrido/config_score_hibrido.json
```

Cierra el desfasaje del paso 0: los 3 artefactos que `artifacts.py` carga quedan consistentes entre sí
y con `clue.json`.

`scripts/extract_user_events.py` **no se re-corrió**: su `CLUE_PATH` está hardcodeado a
`data/clue.json` (no depende de `DATA_PATH`), y los `.jsonl` de los 3 uids en
`reports/score_hibrido/regresion_fase7/` (17/07) seguían presentes y válidos — verificado antes de
saltear este paso.

## Paso 5 — Regression test: **CORTADO A PEDIDO DEL USUARIO, no completado**

```
SCORING_API_KEY= SCORING_ADMIN_KEY= .venv/Scripts/python.exe scripts/run_regression_test.py
```

Arrancó 15:39:07. A las ~55min (16:34) llevaba 13188/59249 eventos (~22%), muy por debajo del ritmo
del baseline histórico (989s totales) — cada evento hace un insert síncrono a `eventos_crudos` contra
Supabase real por red, con varios `OperationalError: server closed the connection unexpectedly`
(swallowed, no rompe el score, solo lentifica) que no aparecían en corridas anteriores. Proyección a
ese ritmo: **~3-3.5 horas más** para terminar. El usuario pidió cortar por tiempo — se detuvo el
proceso (`TaskStop`) sin forzar ni completar nada a mano.

### Lo que sí se alcanzó a validar antes del corte

Orden real de procesamiento (no el orden de declaración en `REGRESSION_TEST_UIDS`):

1. **`structural-teal-starfish-homeeconomist`** (8259/8259 eventos) — **completo**. Todas las
   fechas dieron `[WARMUP]` (esperado, cobertura completa en puntos intermedios de historial — ver
   docstring del script, punto 3). Ninguna marcada como discrepancia real.
2. **`digital-harlequin-possum-procuratorfiscal`** — **completo**. Las 5 fechas dieron
   `[MISMATCH]`, con `diff` **idéntico al baseline conocido**, dígito por dígito:

   ```
   2020-05-15: esperado=97.198663 actual=95.104571 diff=2.094091
   2020-05-19: esperado=96.917058 actual=92.935623 diff=3.981435
   2020-05-20: esperado=97.007119 actual=92.378101 diff=4.629019
   2020-05-22: esperado=96.700776 actual=90.826723 diff=5.874053
   2020-09-08: esperado=98.742049 actual=97.725902 diff=1.016147
   ```

   Coincide exacto con `docs/general/rf19_validacion_e2e.md` — deuda conocida de Fase 2a, no un
   hallazgo nuevo.
3. **`big-maroon-lynx-radiocontroller`** — **en curso al momento del corte, no completado**. Es el
   uid más grande (14.9MB de historial) y el que carga el único MISMATCH aceptado del alcance
   (`2022-09-29`, esperado `diff=17.848694` en el baseline `clue.json`+Fase2a). **No se llegó a esa
   fecha** — el proceso se cortó a mitad de su replay. Ningún resultado (ni match ni mismatch) para
   este uid en esta corrida.

### Conclusión de este paso

2 de los 3 uids del regression test terminaron y coincidieron exactamente con el baseline esperado
(0 hallazgos nuevos ahí). El tercero — que es justamente el que lleva el MISMATCH histórico que había
que re-confirmar — quedó sin terminar. **El regression test no se dio por aprobado ni por fallido:
queda pendiente**, no una decisión tomada con datos parciales.

## Pendiente para una próxima sesión

Todos los artefactos necesarios ya están regenerados y son válidos (pasos 1-4 completos) — **no hace
falta repetir el pipeline Fase1-6 ni `export_train_references.py`** para retomar esto. Alcanza con
volver a correr el paso 5:

```
SCORING_API_KEY= SCORING_ADMIN_KEY= .venv/Scripts/python.exe scripts/run_regression_test.py
```

Dejar reservado un bloque de tiempo de **~1 hora** (ritmo observado, más margen) en vez de los ~16min
del baseline histórico — la escritura síncrona a `eventos_crudos` contra Supabase real parece ser la
causa de la desaceleración; si se quiere confirmar/evitar, se podría investigar aparte (no se tocó
nada al respecto en esta sesión, es solo una observación).

## Estado dejado en el repo

- Notebooks (`Fase1`-`Fase6`, `Auditoria2`) revertidos a HEAD (`git checkout --`) — sin diffs, no se
  modificó su contenido de forma persistente.
- `models/score_hibrido/config_score_hibrido.json` queda **modificado sin commitear** (es el único de
  los 3 artefactos regenerados que está trackeado en git, por excepción explícita en `.gitignore`) —
  a valores `clue.json` (`w_iso=0.5`, `vida_media_dias=3.0`, sin cambios respecto a los fijados en
  Fase6, solo re-derivado). `iso_train_reference.pkl`/`lstm_user_mean_error_train_reference.pkl` son
  gitignored, no aparecen en `git status`.
- `scripts/models/*.joblib`/`.keras`/`.pkl`, `data/processed/score_hibrido/*`,
  `reports/auditoria_pre_score_hibrido/.../tabla_cobertura.csv` — todos gitignored, ahora entrenados
  sobre `clue.json` (sobrescriben lo que había del 25/08, con backup en el paso 1).
- Backup del estado `clue_combinado` previo: `_backup_clue_combinado_20260825_20260828_142542/`
  (sin trackear, fuera del árbol versionado).
- Nada comiteado ni pusheado.

## Nota aparte para el autor (no accionable en esta sesión)

Mientras se investigaba el estado de partida se confirmó que, si la API estuviera corriendo hoy,
cargaría en la práctica los `.joblib`/`.keras` físicos de `scripts/models/` — que ya venían siendo
los de `clue_combinado.json` desde el 25/08 (y ahora, tras esta sesión, son los de `clue.json`) — pese
a que `metricas_modelo` en Postgres sigue marcando como `vigente` la fila de referencia del 22/08 (la
promoción de la corrida del 25/08 fue rechazada, `promovio=False`, así que `es_vigente` nunca rotó).
Es un desfasaje preexistente entre "artefacto físico en disco" y "fila vigente en Postgres" — no
introducido por este cambio, y no es nuevo (ya pasaba antes de esta sesión con el estado
`clue_combinado`). Se deja solo documentado para que el autor decida si amerita seguimiento; no se
tocó nada al respecto.
