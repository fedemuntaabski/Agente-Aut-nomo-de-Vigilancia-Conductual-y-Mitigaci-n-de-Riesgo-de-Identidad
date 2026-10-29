# H8. Discrepancias de `run_regression_test.py`: causa raíz (tercer `/goal`, 28-29/10)

Estado: **causa raíz encontrada; las 6 son del test, no de producción**. Arreglo en `scripts/run_regression_test.py`, sin tocar el score de producción. Verificación: ver §4.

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

Corrida de verificación (`data/sandbox/20261029/h8/regresion_corregida.txt`) **cortada por falta de memoria** el 29/10 (corría junto a H4 y H5): queda pendiente. El arreglo del blend está verificado sobre el caso del 2020-05-15 (tabla de §2); el del dedup, no.

## 5. Hallazgo lateral: 27 eventos duplicados en `data/processed` [V]
`data/sandbox/20261029/h8/duplicados_processed.py` → `duplicados_processed.json`: 50.522.959 filas en los 103 parquets, 27 con `id` repetido en dos archivos, **de los mismos 2 uids del test** (24 de `digital-harlequin`, 3 de `big-maroon-lynx`), siempre con `clean_valid_017`. Origen: `data/processed` (02/09, con el que se entrenó v1) salió de `clue_combinado.json`, que incluía los **replays del propio test de regresión** capturados en `eventos_crudos`; el filtro `motivo_exclusion()` de `export_clue_combinado.py` llegó el 06/10. Efecto en el entrenamiento: 27 de 50,5 M filas, despreciable; efecto en el esperado del test: el ISO de Fase6 del 2020-05-15 se calculó con 8 eventos en vez de 4 (97,278 contra 97,254 sin duplicar). Se corrige solo en el próximo reentrenamiento (el filtro ya está); no se toca `data/processed` (regla 2).
