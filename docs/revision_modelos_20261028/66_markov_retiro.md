# Retiro de Markov del default (F2 del noveno `/goal`)

Protocolo `11i_`, enmienda 2. P-81. Scripts `g9/f2_a2.py`, `g9/replay_g9.py`, `g9/f2_compara.py`. Sin etiquetas: toda alerta cuenta como falso positivo. Cifras [V].

## Veredicto
**A2b pasa y es el default de código.** ISO + novedad, sin Markov. `SCORING_TERCER_MODELO=markov` vuelve al camino anterior, `lstm` a v1. El código de Markov queda. EC2 y artefactos sin tocar.

| medida | techo | O0 (antes) | O4 | A2 | **A2b** |
|---|---|---|---|---|---|
| FPR ≥ alto, CLUE DEV, 6.132 días | 5,59 % | 5,37 % | 2,98 % | 2,50 % | **2,66 %** |
| p90 semanal | 10,09 % | 8,08 % | 4,85 % | 4,85 % | **4,95 %** |
| días con algún evento ≥ alto, 51 usuarios | 7,02 % | 14,04 % | 4,70 % | 1,44 % | **2,66 %** |
| al cierre | — | 4,95 % | 2,12 % | 0,34 % | **1,29 %** |
| días transitorios | — | 352 | 100 | 43 | **53** |
| frío, 130 usuarios, 210 días | 11,43 % | 11,43 % | 11,43 % | 0 % | **11,43 %** |
| demo PEP, alto / crítico | evento 15 / 44 | 15 / 44 | — | **41 / nunca** | **15 / 44** |

Replay real por `POST /eventos`: 462,024 eventos puntuados, hasta 2022-09-29. Contra `g8`: 0 diferencias en ISO y novedad, 0 anómalos Markov, nivel igual a la regla en todos los eventos. Por grupo, algún evento / cierre: 43 chicos 2,70 % / 1,85 %; 8 medianos 2,60 % / 0,54 %.

## A2 falló la demo
A2, el pedido en el plan, pasó los cuatro criterios pero rompió una validación: calibrar el primer día baja el ISO de 98 a ~85 y el guion nunca llega a crítico. Sin acción no hay ciclo PDP→PEP. A2b deja los primeros días como estaban (enmienda 2). **Elegirla fue posterior a ver A2**, y cuesta el 0 % de frío. No agrega comportamiento nuevo en frío, y por eso frío queda justo en su techo.

## Por qué sale Markov
**No sale porque se haya probado que no detecta**, sino porque no hay evidencia admisible a favor y sí un costo medido: era la causa de la oscilación. Ninguna cifra de LANL 2015 entra en este argumento. **La sustitución de cuenta queda sin cobertura teórica:** era la pregunta que Markov respondía, y ningún otro detector mira el orden.

## Límites
- **Menos alertas no es mejor detección.** Sin etiquetas, puede ser ceguera. 1,29 % al cierre es muy bajo.
- Cuantil del replay tomado de `g7/f2a.parquet`, como en `63_`: la novedad no depende del score.
- Con Markov fuera, ISO es el único detector de score, y F7 muestra que el de CLUE no sirve en host (`71_`).
- `.env` local sigue en `SCORING_TERCER_MODELO=markov`: no se tocó.
- Requiere `models/score_hibrido/iso_calibracion.json`, versionado.
