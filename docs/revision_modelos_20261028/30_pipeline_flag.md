# G3: pipeline con el flag Markov — decaimiento, baseline personal y reparto ISO/Markov (2026-10-28)

Protocolo: `11b_protocolo_goal2.md` §G3 (commit `G0` de esta rama, antes de medir). Script: `scripts/analysis/markov_pipeline_variantes.py` (parte de `markov_api_offline.py`, mismo cálculo que la API con `SCORING_TERCER_MODELO=markov`). Salida: `data/sandbox/20261028b/g3/variantes_dev.json`. CLUE DEV sin país; 6.127 días limpios post-corte de 62 víctimas. Cifras [V].

El caso base reproduce exactamente `16_` §3 (FPR 4,42 %, S1 0,589/0,359, S2 k5 0,12, S3 0,613): el script es el mismo cálculo.

## Resultados (proporción de días en nivel ≥ alto)

| variante | FPR días limpios | S1 disímil | S1 similar | S2 k2 / k5 / k10 (sens.) | S2_archivos k2 / k5 / k10 (sens.) | S3 (sens.) |
|---|---|---|---|---|---|---|
| **base** (máximo calibrado + decaimiento 3 días + piso) | 4,42 % | 0,589 | 0,359 | 0,09 / 0,12 / 0,16 | 0,06 / 0,09 / 0,09 | 0,613 |
| (a) **sin decaimiento** (score del día + piso) | **4,37 %** | **0,601** | **0,364** | 0,10 / **0,15** / 0,18 | 0,31 / 0,36 / 0,08 | 0,628 |
| (b) sin blend del baseline personal | = base | | | | | |
| (c) OR por detector, presupuesto 5 % ISO/Markov 50/50 | 3,02 % | 0,482 | 0,249 | 0,05 / 0,07 / 0,10 | 0,02 / 0,03 / 0,05 | 0,480 |
| (c) OR por detector, 65/35 | 2,56 % | 0,419 | 0,227 | 0,05 / 0,08 / 0,11 | 0,02 / 0,04 / 0,05 | 0,412 |
| producción v1 (referencia, `16_`) | 5,57 % | 0,113 | 0,122 | 0,18 / 0,25 / 0,28 | 0,06 / 0,08 / 0,12 | 0,285 |

(b) **no se puede separar offline**: el benchmark ya es "día cerrado sin Fase 2a" (`CLAUDE.md`, limitaciones de los modelos), así que el caso base **ya es** "sin blend del baseline personal". Medir el efecto del blend exige reproducir la API evento a evento (FakeRedis) sobre los mundos de DEV; no entró en el tiempo de este `/goal` [pendiente].

## Lectura (criterio de `11b_`: FPR ≤ 5,57 %, S1 disímil ≥ 0,569, S2 k5 > 0,12)

- **(a) sin decaimiento cumple el criterio** (4,37 %, 0,601, 0,15): el decaimiento promediaba el día anómalo con días normales y le costaba S2 sin comprar FPR. Recupera una parte de S2 (k5 0,12 → 0,15), lejos todavía de v1 (0,25).
  - **No se aplica**: `vida_media_dias` es constante de negocio (`CLAUDE.md`); quitar el decaimiento solo en el camino del flag es una decisión del autor. Además cambia la semántica del score en el dashboard (deja de "recordar" días anteriores) y S2 es sintético. La evidencia queda para esa decisión.
  - S2_archivos no es monótono en *k* sin decaimiento (k2 0,31, k10 0,08): con días sueltos el resultado depende de qué día cae la inyección; es sensibilidad, no se lee como detección.
- **(c) el OR con umbral por detector no sirve en CLUE**: baja la FPR pero pierde S1 (0,48/0,42 contra 0,59) y S2. El máximo calibrado + piso del Markov es mejor reparto que cualquier división fija del presupuesto. 65/35 (más ISO) no recupera S2: lo que le cuesta S2 al flag es el decaimiento y la escala calibrada, no el reparto.
- **Recomendación para el default (`27_`)**: o se acepta la caída de S2 de forma explícita (S2 es sintético y S1/FPR mejoran), o el autor decide quitar el decaimiento **solo con el flag** (variante a). Ninguna constante se cambió.
