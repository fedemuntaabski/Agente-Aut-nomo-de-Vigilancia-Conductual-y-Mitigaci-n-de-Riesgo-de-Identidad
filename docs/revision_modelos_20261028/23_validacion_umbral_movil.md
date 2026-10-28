# F5: validación del umbral por cuantil móvil en datos nuevos (2026-10-28)

Protocolo: `11_protocolo.md` §5 (más la enmienda 1 para el split T). El HOLDOUT de CLUE **no** se usó (ya se usó el 28/10 para ISO OR Markov; además el control de FPR en usuarios nuevos de CLUE fue inviable, `13_` §4). OpTC no está disponible (`18_`). Conjunto nuevo: **LANL 2015, red team real** (`18b_lanl.md`).

## Qué se valida

El esquema de `13_ecod_y_umbral_movil.md` §2: para cada día *d*, el umbral de cada detector es su cuantil sobre los scores de los días reales anteriores en una ventana (acá 7 días, porque LANL tiene ~10.000 usuario-días por día; en CLUE se usaron 30-90 días), sin etiquetas, con el presupuesto de FPR repartido entre los detectores del OR. Criterio fijado antes de medir: **confirma** si la FPR observada en negativos reales cae en [4 %, 6 %] para el objetivo 5 % y en [0,5 %, 1,5 %] para el 1 %, y ninguna semana supera 8 % (resp. 3 %) salvo la primera.

## Resultados [V]

| conjunto | objetivo 5 %: FPR observada [IC] | peor semana (sin la 1.ª) | objetivo 1 %: FPR observada [IC] | peor semana (sin la 1.ª) | veredicto |
|---|---|---|---|---|---|
| DEV T (días 4-28) | 4,63 % [4,41–4,85] | 4,75 % | 1,09 % [0,99–1,20] | 1,17 % | dentro |
| DEV U | 4,64 % [4,38–4,93] | 5,41 % | 1,05 % [0,95–1,16] | 1,21 % | dentro |
| **HOLDOUT U (pasada única)** | **4,61 % [4,35–4,89]** | 4,99 % | **1,02 % [0,89–1,14]** | 1,14 % | **confirma** |
| **HOLDOUT T (pasada única)** | **4,64 % [4,45–4,82]** | 5,26 % | **0,99 % [0,90–1,07]** | 1,11 % | **confirma** |

Primera semana de los splits que arrancan el día 4 (ventana todavía corta): 6,6-7,4 % y 2,2-2,5 %, por debajo de los topes; en T HOLDOUT la primera semana (días 29-35) ya tiene ventana completa: 4,76 % y 0,96 %. Fuentes: `data/sandbox/20261028/lanl/resultados_{T,U}_{DEV,HOLDOUT}.json`.

## Lectura

- Es la **primera validación del umbral móvil fuera de CLUE**, y sale bien: sin ninguna etiqueta, en un dominio y una escala distintos, la FPR operativa queda a ±0,4 puntos del objetivo. Corrige el problema que vio HOLDOUT de CLUE con umbrales absolutos (6,7 % contra 3,7 %, `12_` §7).
- Lo que el umbral móvil **no** arregla es la capacidad de detección de cada componente (en LANL, el Markov no aporta; `18b_` §3).
- Para producción: el umbral se calcularía en la API (PDP) sobre los scores recientes de todos los usuarios, que ya están en Redis/Postgres; no cambia el contrato. Con pocos usuarios (la demo) la ventana tiene que ser más larga o compartida con una población de referencia [I]. No implementado en este `/goal`.
