# Markov sin piso, O4 (F1 del séptimo `/goal`)

Protocolo `11g_`. Simulación exacta sobre lo capturado en `g6/f4_{chicos,medianos}_nov_*.parquet`, novedad con mínimo 10 como en `52_`. Script `g7/f1_analisis.py`. Cifras [V]. O0 reproducido: 15,48 % y 6,71 %.

**Aclaración (octavo `/goal`):** esta tabla usa la novedad previa al arreglo de `59_`, con mínimo 10 y shards separados. Las cifras vigentes con la novedad corregida, 51 usuarios juntos, están en `59_`: O0 14,04 % y O4 4,70 %. En todo DEV, `63_`.

## Veredicto
**O4 pasa los tres criterios. Flag `SCORING_PISO_MARKOV=0` agregado, default sin cambios: decide el autor.** El criterio 3 se escribió sabiendo el resultado (`11g_`): lo medido de verdad son los criterios 1 y 2.

| grupo | variante | días con algún evento ≥ alto | al cierre | transitorios | p90 cierre | baja relativa |
|---|---|---|---|---|---|---|
| 43 chicos, 2.222 días | O0 | 15,48 % | 6,71 % | 195 | 12,24 % | — |
| | O3 | 9,32 % | 5,40 % | 87 | 10,20 % | 39,8 % |
| | **O4** | **5,76 %** | **3,11 %** | 59 | 7,41 % | **62,8 %** |
| 8 medianos, 1.654 días | O0 | 12,82 % | 2,54 % | 170 | 7,14 % | — |
| | O3 | 7,68 % | 2,24 % | 90 | 6,67 % | 40,1 % |
| | **O4** | **4,11 %** | **0,73 %** | 56 | 2,94 % | **67,9 %** |

## Recall (proxy por hora, LANL 2015 DEV, `g6/f4_lanl.json`)
O4 equivale a ISO solo [I].

| split | ISO o Markov (O0) | ISO solo (O4) | lectura |
|---|---|---|---|
| T | 0,688 [0,591; 0,777], alerta 44,0 %, razón 1,56 | 0,558 [0,444; 0,656], alerta 20,1 %, razón 2,78 | recall baja, carga baja más |
| U | 0,707 [0,542; 0,828], alerta 38,8 %, razón 1,82 | 0,549 [0,353; 0,705], alerta 21,8 %, razón 2,52 | ídem |

## Qué significa
- Cumple: criterio 1 (−62,8 % y −67,9 %), criterio 2 (el cierre también baja) y criterio 3 (la razón sube en T y U).
- **No es gratis.** El recall del proxy baja 0,13 y 0,16: en T queda fuera del IC de O0. Con "recall sin caída" no pasaría. Sostener O4 exige aceptar que esa parte era coincidencia con más carga, lectura apoyada en que Markov evento a evento alerta 31,5 % de usuario-días con recall 0,19 (`52_`), pero no probada.
- O4 también baja el cierre a menos de la mitad (6,71 % → 3,11 %). Sin etiquetas en CLUE no se sabe qué parte son falsos positivos.
- El Markov sigue en el score (`max` calibrado): solo deja de forzar el nivel alto.
- En el agente nada de esto está medido.

## Código
`markov_service.piso_markov()`, aplicado en `hybrid_service.py` y en `puntuar.py` para que el gate use el mismo camino. Sin efecto con `lstm`. Tests en `test_markov_service.py`.
