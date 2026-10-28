# H8. Discrepancias de `run_regression_test.py`: diagnóstico parcial (tercer `/goal`)

Estado: **sin resolver**. Corrida de regresión con flags apagados lanzada en background el 28/10 ~17:45 (`data/sandbox/20261028c/regresion/flags_off.txt`, ~25 min); revisar que dé las mismas 6 discrepancias que `33_` §3 (valida que H1/H3 no cambian el default).

## Hipótesis descartada [V]
Las 5 de `digital-harlequin-possum-procuratorfiscal` (2020-05-15 a 2020-09-08, cobertura parcial, `total_events` 4 a 18) **no** vienen del blend personal (`_peso_personal` es rampa lineal desde el primer evento, y el test asume blend nulo bajo `N_MIN`). Replay con `W_PERSONAL_MAX=0` da exactamente los mismos scores (`data/sandbox/20261028c/h8/diag_blend.py` → `diag_blend.txt`):

| fecha | esperado | online (con y sin blend) | diff | total_events |
|---|---|---|---|---|
| 2020-05-15 | 97,199 | 95,152 | 2,05 | 4 |
| 2020-05-19 | 96,917 | 92,943 | 3,97 | 6 |
| 2020-05-20 | 97,007 | 92,322 | 4,69 | 8 |
| 2020-05-22 | 96,701 | 90,806 | 5,89 | 12 |
| 2020-09-08 | 98,742 | 97,660 | 1,08 | 18 |

El blend no actúa porque el baseline personal necesita features con `n ≥ 2` y varianza > 0 (con tan pocos eventos, casi nunca).

## Próximas hipótesis (en orden)
1. Agregado parcial vs día cerrado (E.1): el online puntúa ISO sobre el agregado del día en cada evento; con el decaimiento, días anteriores puntuados con agregado parcial arrastran diferencia (la brecha crece de 05-15 a 05-22 y se diluye después).
2. Referencias de percentil (`*_train_reference.pkl`, regeneradas el 06/10) contra `ejemplos_decaimiento.csv` (salida de Fase6): comparar `risk_score_iso` por día offline vs online antes del decaimiento.
3. Regla de piso / congelamiento distintos en días con anomalía ISO.
La 6.ª (`big-maroon-lynx` 2022-09-29, diff 16,5) es convergencia del LSTM acumulado (docstring del test); revisar si FULL_HISTORY_TOLERANCE es el criterio correcto. Arreglar solo si no cambia el score de producción.
