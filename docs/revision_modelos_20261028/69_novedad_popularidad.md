# Novedad con población (F5 del noveno `/goal`)

Protocolo `11i_`, enmienda 1. Script `g9/f5_novedad.py`; salidas `f5_clue.json`, `f5_lanl.json`. Exploratorio. Cifras [V]. "Cobertura" no es detección.

## Veredicto
**No pasa. No se implementa `SCORING_NOVEDAD_POPULARIDAD`.** El criterio pedía −20 % de FPR a α 5 % en los dos dominios. En CLUE ni N2 ni N3 llegan.

| dominio, α 5 % | N1 | N2 | N3 | baja N2 | baja N3 |
|---|---|---|---|---|---|
| CLUE DEV, 6.132 usuario-días, sola | 1,24 % | 1,17 % | 1,17 % | −5,6 % | −5,6 % |
| LANL 2017 días 1-30, sola | 3,40 % | 2,94 % | 2,48 % | −13,5 % | **−27,1 %** |

Controles: N1 reproduce 1,24 % y 3,40 % de `50_`.

## Por α
| dominio | α | N1 FPR / cobertura | N2 | N3 |
|---|---|---|---|---|
| CLUE, todo DEV | 5 % | 3,02 % / 0,360 | 3,04 % / 0,373 | 3,04 % / 0,373 |
| LANL | 1 % | 0,52 % / 0,043 | 0,63 % / 0,055 | 0,44 % / 0,038 |
| LANL | 5 % | 3,40 % / 0,220 | 2,94 % / 0,256 | 2,48 % / 0,216 |
| LANL | 7,5 % | 5,15 % / 0,338 | 4,35 % / 0,378 | 2,60 % / 0,226 |
| LANL | 10 % | 6,64 % / 0,432 | 5,41 % / 0,470 | 2,60 % / 0,226 |

CLUE post-corte, FPR sola por α 1 / 5 / 7,5 / 10 %: N1 0,46 / 1,24 / 1,70 / 3,70 %; N2 y N3 0,44 / 1,17 / 1,84 / 3,57 %. Combinada con A2b a α 5 %, offline: 2,77 % con N1, 2,69 % con N2, p90 5,19 % en ambas.

## Lectura
- **En CLUE no cambia casi nada:** de 1.083 días con recurso nuevo, 1.000 tienen un recurso raro. Con 63 usuarios, "más del 1 %" es "algún otro usuario". El filtro no puede separar en esta población.
- **En LANL N3 sí baja**, y a α ≥ 7,5 % se satura en 2,60 %: los empates en 0 dejan el umbral fijo. Es señal de un filtro que recorta la variable, no de calibración.
- En LANL, `comparten ≥ 2 recursos` conecta a casi todos por procesos comunes, así que N3 se acerca a "nadie más lo usó en 30 días".
- Queda recomendable volver a medir con una población real de empresa, no con estos datos. Riesgo que sigue sin medirse: un ataque sobre un recurso común queda más abajo.
- Sin implementar, no hay costo de memoria que medir. El α no cambió (P-84).
