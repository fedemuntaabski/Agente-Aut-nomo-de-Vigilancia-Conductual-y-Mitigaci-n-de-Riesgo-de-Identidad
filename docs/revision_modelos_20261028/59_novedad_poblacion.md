# Novedad con población real (F2 del séptimo `/goal`)

Protocolo `11g_` y enmienda 2. Scripts `g7/f2a.py`, `g7/replay_g7.py`, `g7/f4_clue.py`. Cifras [V] salvo marca.

## Veredicto
Se midió lo que faltaba y apareció **un error real del default**: la API metía en el cuantil los días sin recursos. El umbral quedaba en 0 y cualquier primer acceso alertaba. Medido con el servicio real en CLUE DEV, el default daba **7,08 %, sobre el techo de 5,59 %**, no los 5,46 % de `50_`. Corregido en `novedad_service.py`: **5,37 %, p90 8,08 %**.

| CLUE DEV, 6.132 usuario-días | N1 sola | FPR combinada | p90 | alertas nuevas |
|---|---|---|---|---|
| offline, `50_` | 1,24 % | 5,46 % | 8,08 % | 61 |
| API antes del arreglo | 3,18 % | **7,08 %** | 11,11 % | 160 |
| API con el arreglo | 1,13 % | **5,37 %** | 8,08 % | 55 |

**Causa:** el offline solo tiene filas para días con recursos; la API registraba también cierres con 0. Es un error de implementación, no un cambio de regla: el arreglo devuelve la API a lo validado. La cifra de LANL no cambia [I]: sale del offline, que ya excluía esos días, y LANL no se repitió con el servicio corregido. El error no llegó a EC2, que corre v1.

## Con 51 usuarios en orden de tiempo
Un FakeRedis, mínimo 50 real, α 5 %, 462.024 eventos puntuados, 3.876 usuario-días post-corte. El umbral deja de ser `None`: 805 consultas, 29 en frío.

| grupo | variante | días con algún evento ≥ alto | al cierre | transitorios | días con novedad al piso |
|---|---|---|---|---|---|
| total | O0 | **14,04 %** | **4,95 %** | 352 | 49 |
| | O4 | **4,70 %** | **2,12 %** | 100 | |
| 43 chicos | O0 | 15,44 % | 6,71 % | 194 | 9 |
| | O4 | 5,58 % | 3,11 % | 55 | |
| 8 medianos | O0 | 12,15 % | 2,60 % | 158 | 40 |
| | O4 | 3,51 % | 0,79 % | 45 | |

Antes del arreglo: total 15,09 % y 4,98 %, con 107 días de novedad al piso.

La novedad pesa poco en la oscilación: 1,3 % de los días. La oscilación sigue siendo del piso Markov: O4 baja el total 66,5 %.

**Límite:** el umbral sale de estos 51 usuarios, no de los 63 de DEV ni de una población de producción.

## Método
**F2a (principal):** `novedad_service` real sobre los eventos ya puntuados, combinado con lo capturado. Es exacta porque `escala_novedad` solo entra al piso. **Validez:** con mínimo 10 y orden original, en dos shards (33.104 y 111.165 eventos), **0 diferencias** con `an_iso_nov` capturado.

**Comprobación con replay real por `POST /eventos`** (`f2_compara.json`). Se cortaron a las 10:44, cuando el autor pidió acelerar: bajaron a ~22 eventos/s y a las 12:15 F2c apenas llegaba al post-corte.

| replay | código | eventos puntuados | hasta | diferencias con la simulación | novedad al piso | anómalos Markov en la regla |
|---|---|---|---|---|---|---|
| F2b | anterior al arreglo | 191.812 | 2020-10-07 | **0** | 253 | 22.675 |
| F2c | corregido, `SCORING_PISO_MARKOV=0` | 143.961 | 2019-05-31 | **0** | 117 | **0** |

La simulación coincide evento a evento y el flag funciona en la API real. **Límite:** ninguno llegó al post-corte. **Actualización (octavo `/goal`, `63_`):** replay completo por shards, 462.024 eventos, 0 diferencias y las mismas cifras post-corte. El cuantil de ese replay vino de F2a: lo comprobaron solo estos dos tramos.
