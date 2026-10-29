# H8. Discrepancias de `run_regression_test.py`: causa raíz (tercer `/goal`, 28-29/10)

Estado: **causa raíz encontrada; las 6 son del test y de su oráculo, no de producción** (convergencia ya en verde; quedan 6 fechas por el CSV esperado desactualizado, §4). Arreglo en `scripts/run_regression_test.py`, sin tocar el score de producción. Verificación: ver §4.

## 1. Línea de base [V]
`data/sandbox/20261028c/regresion/flags_off.txt` (29/10, flags apagados, después de H1/H3): las **mismas 6 discrepancias con los mismos valores** que `33_` §3 — 5 de `digital-harlequin-possum-procuratorfiscal` (2020-05-15 a 2020-09-08, cobertura parcial) y la convergencia de `big-maroon-lynx-radiocontroller` (2022-09-29, diff 16,53). El default no cambió.

## 2. Las 5 de cobertura parcial: blend personal, no descartado [V]
La versión del 28/10 de este documento daba el blend "descartado". **Era un error del diagnóstico**: `diag_blend.py` reproducía el uid dos veces en el mismo proceso y el segundo replay (con `W_PERSONAL_MAX=0`) recibía las respuestas **cacheadas por `dedup_service`** (mismo hash de evento, TTL 6 h), sin procesar nada. Por eso los dos daban idéntico.

Replay limpio, un proceso por variante (`data/sandbox/20261029/h8/api_dia.py`), 4 eventos del 2020-05-15:

| evento | con blend (producción) | sin blend (`W_PERSONAL_MAX=0`) |
|---|---|---|
| 1 | 79,750 | 79,750 |
| 2 | 97,496 | 97,496 |
| 3 | 96,249 | 97,572 |
| 4 (fin del día) | **95,152** | **97,254** |

ISO de día cerrado con las funciones de producción (`puntuar.py`) sobre los mismos 4 eventos: **97,254** — idéntico al online sin blend. El blend actúa desde el primer evento (`_peso_personal` = `min(n/N_MIN,1)·0,7`, 0,14 en el 4.º) en cuanto el baseline personal tiene alguna feature con `n ≥ 2` y varianza > 0. El test solo lo exceptuaba con `total_events ≥ N_MIN`: con 4 a 18 eventos lo contaba como bug. Fase6 (la referencia offline) no corre el blend.

## 3. La de convergencia: el mismo cache de dedup [I fuerte, ver §4]
`main()` reproduce `big-maroon-lynx` dos veces: truncado (hasta 2017-07-21, fechas documentadas) y después el historial completo. `reset_state(uid)` borra `scoring:{uid}` pero no `scoring:dedup:*`: en el segundo replay los eventos hasta el 21/07 vuelven del cache **sin actualizar el estado**, así que la historia completa arranca sin esos días (chunks LSTM corridos de lugar, agregado y decaimiento distintos).

## 4. Arreglo y verificación
`scripts/run_regression_test.py`:
- `replay()` borra también las claves `scoring:dedup:*` después de `reset_state`.
- `main()` fija `hybrid_service.W_PERSONAL_MAX = 0.0` solo en el proceso del test, para comparar el mismo cálculo que Fase6; se quitó la excepción por `total_events ≥ N_MIN` (ya no hace falta). Producción no cambia.

Corrida de verificación (29/10, `data/sandbox/20261029/h8/regresion_corregida.txt`, en serie tras un primer intento cortado por memoria):
- **Convergencia `big-maroon-lynx` 2022-09-29: OK**, diff 0,307 (antes 16,53; tolerancia 0,5). El arreglo de dedup se confirma [V].
- `digital-harlequin`: siguen 6 fechas fuera de 0,05, pero ahora el online coincide **exacto** con el recálculo offline de `puntuar.py` (funciones de producción, día cerrado) sobre los eventos sin duplicar (`offline_dedup.txt`):

| fecha | esperado (CSV) | online corregido | offline sin duplicados | offline con duplicados |
|---|---|---|---|---|
| 2020-05-15 | 97,199 | 97,254 | 97,254 | 97,278 |
| 2020-05-20 | 97,007 | 96,927 | 96,927 | 96,754 |
| 2020-09-08 | 98,742 | 98,565 | 98,565 | 98,628 |
| 2020-11-19 | 13,683 | 9,213 | 9,213 | 8,594 |
| 2021-02-16 | 97,148 | 96,956 | 96,956 | 96,795 |
| 2021-11-08 | 63,048 | 61,152 | 61,152 | 63,715 |

Las 6 que quedan son del **oráculo**, no del sistema: `reports/score_hibrido/ejemplos_decaimiento.csv` lo escribió Fase6 el 02/09 con los 24 eventos duplicados de §5 y con las referencias de percentil de ese momento (las de producción se regeneraron el 06/10; ni con duplicados se reproduce el CSV). Regenerarlo requiere correr Fase6, que pisa artefactos (regla 2): queda para el próximo reentrenamiento, o para que el autor decida cambiar el oráculo del test a `puntuar.py`.

## 5. Hallazgo lateral: 27 eventos duplicados en `data/processed` [V]
`data/sandbox/20261029/h8/duplicados_processed.py` → `duplicados_processed.json`: 50.522.959 filas en los 103 parquets, 27 con `id` repetido en dos archivos, **de los mismos 2 uids del test** (24 de `digital-harlequin`, 3 de `big-maroon-lynx`), siempre con `clean_valid_017`. Origen: `data/processed` (02/09, con el que se entrenó v1) salió de `clue_combinado.json`, que incluía los **replays del propio test de regresión** capturados en `eventos_crudos`; el filtro `motivo_exclusion()` de `export_clue_combinado.py` llegó el 06/10. Efecto en el entrenamiento: 27 de 50,5 M filas, despreciable; efecto en el esperado del test: el ISO de Fase6 del 2020-05-15 se calculó con 8 eventos en vez de 4 (97,278 contra 97,254 sin duplicar). Se corrige solo en el próximo reentrenamiento (el filtro ya está); no se toca `data/processed` (regla 2).
