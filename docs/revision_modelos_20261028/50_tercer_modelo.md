# Tercer modelo: novedad de recurso (F1 del sexto `/goal`)

Protocolo `11f_` (commit `549ed0a`, antes de medir). Script `scripts/analysis/tercer_modelo.py`; salidas `data/sandbox/20261031/g6/f1_{lanl2015,lanl2017,clue}.json`. Todo **exploratorio**: LANL 2015 DEV, LANL 2017 dias 1-30 y CLUE DEV ya se miraron. Cifras [V] salvo marca. Controles: N1 coincide 100 % con `destinos_nuevos` de `18b_`/`38_`; CLUE base reproduce 4,47 % y p90 7,26 %; LANL 2017 destino reproduce 2,4 %.

## Veredicto
**N1 (conteo de recursos nuevos del usuario-dia), α 5 %, carpeta de nivel 1 en CLUE.** Es la unica variante que pasa los tres criterios. Se adopta como tercer modelo del camino por defecto. Pasar estos criterios no prueba deteccion en el agente ni en CLUE: en CLUE no hay ataques.

| criterio | N1 | N2 | N3 | perfil P |
|---|---|---|---|---|
| 1. LANL 2015 DEV, α 5 %, T y U | pasa | pasa | pasa | pasa por poco |
| 1. LANL 2015 DEV, α 1 % | pasa | **carga T 96,7 > 91,2** | **carga T 99,1 > 91,2** | **recall T 0,026 < B 0,065** |
| 2. LANL 2017, FPR ≤ 5 % | pasa | pasa | pasa | pasa |
| 3. CLUE DEV, α 5 %, nivel 1 | **pasa (5,46 %; p90 8,08 %)** | 6,51 % | 6,41 % | 6,12 % |
| 3. CLUE DEV, α 5 %, nivel 2 | 5,90 % | 6,16 % | 6,29 % | 6,12 % |
| 3. CLUE DEV, α 1 % | pasa | pasa | pasa | pasa |

## LANL 2015 DEV
B = ISO + Markov. Presupuesto fijo: α/2 por detector en B, α/3 en el OR de tres. Aditiva: B intacto mas la variante a α. Recall [IC 95 %], alertas/dia. T: 155 positivos en 201.696 usuario-dias con umbral; U: 83 en 254.872.

| split, α | B | N1 fijo | N1 aditiva | N2 fijo | N3 fijo |
|---|---|---|---|---|---|
| T, 5 % | 0,116 [0,038; 0,206], 421 | **0,348 [0,256; 0,438], 356** | 0,484 [0,394; 0,567], 646 | 0,445, 419 | 0,490, 415 |
| U, 5 % | 0,108 [0,010; 0,270], 231 | **0,313 [0,183; 0,439], 191** | 0,458 [0,333; 0,581], 329 | 0,482, 211 | 0,422, 218 |
| T, 1 % | 0,065 [0,009; 0,141], 89 | 0,168 [0,108; 0,231], 90 | 0,271 [0,193; 0,350], 149 | 0,219, 97 | 0,277, 99 |
| U, 1 % | 0,072 [0; 0,200], 49 | 0,145 [0,073; 0,221], 44 | 0,241 [0,127; 0,350], 76 | 0,241, 46 | 0,229, 49 |

PR-AUC sola, T / U: N1 0,027 / 0,037; N2 0,027 / 0,040; N3 0,050 / 0,054; P 0,001 / 0,0005. Precision sigue 🔴: N1 fijo T 0,0066.

## LANL 2017, dias 1-30 (sola, cuantil 30 dias)
| recurso | α 5 %: N1 | N2 | N3 | P |
|---|---|---|---|---|
| destino | 2,43 % [2,34; 2,53], 164/dia | 4,77 % | 3,81 % | 4,15 % |
| proceso | 3,42 % [3,34; 3,50], 192/dia | 4,09 % | 3,25 % | 3,99 % |
| ambos | 3,40 % [3,32; 3,47], 234/dia | 4,09 % | 3,29 % | 4,14 % |

α 1 %, N1: 0,38 %, 0,53 % y 0,52 %. Con cuantil 0 la regla alerta a cualquier n > 0: por eso la FPR real queda bajo la pedida.

## CLUE DEV (6.132 usuario-dias, aditiva)
**Nota del 31/10:** cifras offline. La API tenía un error y daba 7,08 %; corregida da 5,37 % (`59_`).

2.626.267 eventos DEV, 55,6 % con `path`. Base 4,47 %, p90 7,26 %. Techo v1: 5,59 % y 10,09 %.

| carpeta, α | variante | sola | FPR comb. | p90 comb. | alertas nuevas | usuarios | top 5 | Jaccard ISO / Markov |
|---|---|---|---|---|---|---|---|---|
| nivel 1, 5 % | **N1** | 1,24 % | **5,46 %** | **8,08 %** | 61 | 17 | 67 % | 0,028 / 0,023 |
| nivel 1, 1 % | N1 | 0,46 % | 4,79 % | 7,41 % | 20 | 10 | 75 % | 0,013 / 0,009 |
| nivel 2, 5 % | N1 | 2,02 % | 5,90 % | 9,35 % | 88 | 22 | 60 % | 0,038 / 0,064 |
| nivel 2, 1 % | N1 | 0,54 % | 4,71 % | 7,26 % | 15 | 12 | 76 % | 0,018 / 0,028 |

Casi disjunta de ISO y Markov: agrega una pregunta distinta. **Se corrige `48_`/`METRICAS`: "novedad no actua en CLUE" era falso.** Actua, con `path`.

## Salvedades
- **α 5 % queda justo:** 5,46 % contra techo 5,59 %, con 10 dias de margen en 6.132. La regla del protocolo elige el mayor α que cumple y no se cambia despues de medir. Bajar a α 1 % es un solo parametro (`SCORING_NOVEDAD_NIVEL_FPR=0.01`): 4,79 % en CLUE, recall aditivo 0,27 y 0,24 en LANL 2015. Queda como decision del autor.
- **El criterio 1 mide presupuesto fijo; la API suma.** Con N1 aditiva a α 5 % LANL 2015 pasa de 421 a 646 alertas/dia (T) y de 231 a 329 (U): +53 % y +42 %. El techo de CLUE es lo que acota esa carga en el dominio propio.
- N2 y N3 detectan mas en LANL (N3 mejor PR-AUC, N2 mejor recall solo) pero se pasan en CLUE. Quedan descartadas por criterio, no porque no sirvan.
- En LANL 2015 el recurso es destino de autenticacion, en CLUE carpeta de nube, en LANL 2017 destino y proceso. Ninguna cifra se transfiere al agente.
- Medicion por usuario-dia: alerta si en algun momento del dia n supera el umbral. Evento a evento lo mide F4.
- Población de 63 usuarios en CLUE DEV: el cuantil movil de la API usa la de produccion.
