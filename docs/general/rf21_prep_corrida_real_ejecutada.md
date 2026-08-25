# RF-21 — Prep pre-corrida real Fase1-6 (ejecutada)

Sesión de solo-archivos, ejecutada 2026-08-23, previa a que el autor dispare
Fase1→Fase6 manualmente desde Jupyter sobre `clue_combinado.json`. Fuente:
`docs/general/auditoria_calidad_fase1_6_pre_corrida_real.md` y
`docs/general/rf21_auditoria_overwrite_artefactos_pre_corrida_real.md`.

**No se ejecutó ningún notebook ni celda.** No se commiteó ni pusheó nada.

## 0. Regeneración de `data/clue_combinado.json`

`data/clue_combinado.json` no existía al empezar la sesión (gitignored, no
persistió de la sesión RF-19 que originalmente lo generó — el pedido
original asumía que sí estaba). Se corrió `scripts/export_clue_combinado.py`
(script plano, no notebook, `SELECT` de solo lectura sobre `eventos_crudos`
+ concatenación con `data/clue.json`, autovalidado con `assert`):

```
eventos_crudos: 0 filas leídas.
data/clue.json: 50522931 líneas.
Validadas 0 líneas de muestra del bloque nuevo (0 líneas totales agregadas).
=== RESUMEN ===
clue.json:            50522931 líneas
eventos_crudos:       0 filas
clue_combinado.json:  50522931 líneas
```

Tamaño final: **14,862,210,499 bytes** (~13.8 GiB).

**Diferencia con la cifra histórica documentada** (`docs/general/
rf19_adapter_clue_combinado.md`: 50522932 líneas = 50522931 de clue.json + 1
de eventos_crudos): hoy `eventos_crudos` tiene **0 filas**, no 1 — la tabla
debe haberse vaciado o reseteado en algún momento entre esa sesión y esta.
No es un error del script (el `assert` interno de conteo de líneas pasó
limpio, `50522931 == 50522931 + 0`); es simplemente el estado actual real de
Postgres. `clue_combinado.json` hoy es, en la práctica, una copia de
`clue.json` — válido igual como input de Fase1, solo que sin eventos reales
capturados todavía.

Nota: `python-dotenv` tiró warnings de parseo sobre varias líneas de `.env`
al cargar (`Python-dotenv could not parse statement...`) pero
`SUPABASE_DB_URL` se resolvió igual y la conexión a Postgres funcionó — no
bloqueante, no investigado más a fondo (fuera de alcance de esta sesión).

## 1. Backup de los 9 artifacts (`api/app/scoring/artifacts.py`)

Backup fuera del repo en `../backup_pre_reentrenamiento_20260823/`
(hermana del repo, ninguna carpeta seguida por git). Copia (no move),
tamaños verificados byte a byte contra el original:

| Path | Tamaño original | Tamaño copia | Match |
|---|---|---|---|
| `scripts/models/isolation_forest.joblib` | 1,841,848 | 1,841,848 | ✓ |
| `scripts/models/lstm_autoencoder.keras` | 874,373 | 874,373 | ✓ |
| `scripts/models/lstm_threshold.pkl` | 116 | 116 | ✓ |
| `data/feature/scaler_isoforest.pkl` | 858 | 858 | ✓ |
| `data/feature/scaler_lstm.pkl` | 641 | 641 | ✓ |
| `data/feature/type_encoding.pkl` | 943 | 943 | ✓ |
| `models/score_hibrido/config_score_hibrido.json` | 514 | 514 | ✓ |
| `models/score_hibrido/iso_train_reference.pkl` | 392,544 | 392,544 | ✓ |
| `models/score_hibrido/lstm_user_mean_error_train_reference.pkl` | 1,454 | 1,454 | ✓ |

9/9 confirmados. Nota: `models/score_hibrido/config_score_hibrido.json` es
el único de los 9 que está trackeado en git (excepción explícita en
`.gitignore`) — no se modificó su contenido en esta sesión, solo se
respaldó.

## 2. Limpieza de residuales `data/processed/clean_*.parquet`

103 archivos existentes al empezar (17 `valid` + 84 `service_account` + 1
`low_activity` + 1 `anonymous_ip`, ~1.1 GB) — riesgo documentado: el
contador de chunks de Fase2 arranca en 0 cada corrida, así que si la corrida
nueva genera menos chunks por categoría, sobrevivirían archivos viejos de
número alto que Fase3 igual glob-earía.

Movidos (no copiados) a
`../backup_pre_reentrenamiento_20260823/residuales_clean_parquet/`.

- `data/processed/clean_*.parquet` después del move: **0 archivos** (glob
  vacío, confirmado).
- Backup: **103 archivos** confirmados.

## 3. `DATA_PATH` editado en ambos notebooks

Único cambio por notebook — ninguna otra celda tocada.

- `scripts/Fase1_analisis.ipynb`, celda `f824e740`:
  `DATA_PATH = Path('../data/clue.json')` → `DATA_PATH = Path('../data/clue_combinado.json')`
- `scripts/Fase2_limpieza.ipynb`, celda `6c0321be`:
  `DATA_PATH = Path('../data/clue.json')` → `DATA_PATH = Path('../data/clue_combinado.json')`

Verificación textual post-edición (grep, notebooks no ejecutados):

```
scripts/Fase1_analisis.ipynb:  DATA_PATH = Path('../data/clue_combinado.json')  # ajustar según tu estructura de carpetas
scripts/Fase2_limpieza.ipynb:  DATA_PATH = Path('../data/clue_combinado.json')
```

Búsqueda de `clue.json` residual en ambos archivos (excluyendo
`clue_combinado`): **0 resultados**. Confirmado que ambos notebooks son
independientes entre sí (cada uno con su propia constante, sin estado
compartido), consistente con lo que documentaba la auditoría RF-21.

## 4. Hallazgo: `scripts/models/lstm_test_results.parquet` faltante

Confirmado (glob + grep en todo el repo): **no existe en ningún lado**. Es
el output de una celda agregada en la sesión RF-21
(`scripts/Fase5_autoencoders.ipynb`, celda con
`lstm_test_results.to_parquet(MODEL_DIR / 'lstm_test_results.parquet', index=False)`)
que documentaba haberse generado, pero nunca se ejecutó realmente (o se
generó y se perdió — gitignored, no hay forma de distinguir desde el repo).
`api/app/scoring/metricas_service.py` ya lo espera en
`scripts/models/lstm_test_results.parquet` (`LSTM_TEST_RESULTS_PATH`) para
calcular la métrica de comparación del hot-swap.

**No se regenera en esta sesión** — requeriría cargar el modelo LSTM
entrenado, fuera de alcance de una sesión de solo archivos. Se genera solo
cuando el autor corra `Fase5_autoencoders.ipynb` completo.

## Verificación final

```
git status --short
 M scripts/Fase1_analisis.ipynb
 M scripts/Fase2_limpieza.ipynb
?? docs/general/auditoria_calidad_fase1_6_pre_corrida_real.md
?? docs/general/rf19_20_21_limpieza_ejecutada.md
?? docs/general/rf19_20_21_limpieza_pre_commit.md
?? docs/general/rf21_auditoria_overwrite_artefactos_pre_corrida_real.md
```

Solo los dos notebooks editados + docs preexistentes untracked (de sesiones
previas, no de esta). Nada más se movió dentro del árbol seguido por git —
backup, residuales y `clue_combinado.json` viven fuera del repo o están
gitignored.

`../backup_pre_reentrenamiento_20260823/` contiene **112 archivos** (9
artifacts + 103 parquets residuales).

## Checklist manual para el autor

Correr en Jupyter, **Restart & Run All** en cada uno — nunca celdas
sueltas, por las dependencias secuenciales entre fases:

1. `Fase1_analisis.ipynb`
2. `Fase2_limpieza.ipynb`
3. `Fase3_...ipynb`
4. `Fase4_...ipynb`
5. `Fase5_autoencoders.ipynb` (genera `lstm_test_results.parquet`, el
   pendiente del punto 4 de arriba)
6. `Auditoria2_...ipynb` (antes de Fase6 — depende de `tabla_cobertura.csv`
   fresco, orden ya documentado en la auditoría RF-21)
7. `Fase6_score_hibrido.ipynb`

Cómputo de minutos a horas, sin supervisión de esta sesión — a criterio del
autor.
