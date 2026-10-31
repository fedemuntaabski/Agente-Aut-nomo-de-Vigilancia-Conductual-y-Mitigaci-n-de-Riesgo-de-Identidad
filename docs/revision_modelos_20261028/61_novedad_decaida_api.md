# Novedad decaída en la API (F4 del séptimo `/goal`)

Protocolo `11g_`. `novedad_service` real sobre 2.626.264 eventos de CLUE DEV en orden de tiempo, 6.132 usuario-días, `g7/f4_clue.py`, `f4_clue.json`. Cifras [V].

## Veredicto
**Queda detrás de `SCORING_NOVEDAD_DECAIDA=1`, apagado, sin recomendación de prenderla.** A α 5 % pasa el techo de v1 (5,68 % contra 5,59 %). A α 1 % da lo mismo que N1 a α 1 %: no agrega nada medible en CLUE. Su evidencia sigue siendo exploratoria (`48_` §4). `GUIDE_Test` confirma acumular por cuenta, no esta regla (`60_`).

| regla | α | sola | FPR combinada | p90 | alertas nuevas | usuarios | top 5 |
|---|---|---|---|---|---|---|---|
| base ISO + Markov | — | — | 4,47 % | 7,26 % | — | — | — |
| **N1, default** | 5 % | 1,13 % | **5,37 %** | 8,08 % | 55 | 15 | 74 % |
| N1 | 1 % | 0,44 % | 4,79 % | 7,41 % | 20 | 9 | 81 % |
| V4 | 5 % | 1,42 % | **5,68 %** | 9,24 % | 74 | 11 | 83 % |
| V4 | 1 % | 0,46 % | 4,79 % | 7,41 % | 20 | 9 | 79 % |

Techo v1: 5,59 % y 10,09 %.

## Diferencia con la medición offline
`50_` midió N2 con 6,51 % (α 5 %) y 4,86 % (α 1 %). Acá es menor porque la API solo alerta en un evento de primer acceso; el offline también alertaba días sin recurso nuevo.

## Cambio respecto del plan
`markov_dev.py` no incluye novedad, así que no sirve para esta medición. Se usó `f4_clue.py`, que además corre el servicio real y destapó el error de `59_`.

## Código
`decaida_activa()`, `_resto()`, clave `scoring:umbral_movil:novedad_decaida`, estado `decaida` solo con el flag. Blobs viejos arrancan de cero. Con el flag apagado no cambia estado ni clave. Tests en `test_novedad_service.py`.
