# M2. Arranque en frío (criterio escrito antes de medir, 16/11)

**Línea de base** (`data/sandbox/20261116/pend/n2/resultado_nuevo.json`): con el default vigente, la FPR ≥ alto en los primeros 3 días activos es de **10,00 %** (21 de 210 usuario-días, 130 usuarios que empiezan después del corte y no son HOLDOUT; IC 95 % 6,0–14,1). Crítico 0,95 %.

**Por qué pasa:** sin 3 días previos, el ISO va sin calibrar (`markov_service.historia_iso`) y el percentil crudo se infla. En el goal 9 (A2), calibrar desde el primer evento dejó la demo sin crítico. En ese momento el crítico de la demo salía del ISO crudo; hoy sale de la regla de ubicación, y ese es el supuesto que hay que verificar de nuevo.

## Candidatos (3, fijados antes)
- **(a)** Calibrar con los nudos poblacionales (`iso_calibracion.json`) desde el día 1 si el día lleva al menos **N = 20 eventos**. N es `LOW_ACTIVITY_THRESHOLD` de `scripts/_score_common.py`, ya usado en el repo como corte de "baja actividad"; no se elige mirando los datos. En la API, el conteo es el acumulado del día hasta el evento (`n_events` del agregado); fuera de línea, el del día cerrado.
- **(b)** En frío (sin historia), techo `alto`, salvo la regla de ubicación. Se anticipa que **no puede** bajar la FPR ≥ alto, porque solo convierte crítico en alto. Se mide igual, para dejarlo escrito.
- **(c)** No cambiar nada.

## Criterio (todas deben cumplirse)
1. La FPR ≥ alto de frío baja al menos 3 puntos (≤ 7,00 %).
2. La FPR ≥ alto de CLUE DEV completo (gate RF-21) no sube más de 0,01, y el p90 semanal tampoco.
3. `scripts/ensayo_demo_pep.py` con VPN sigue llegando a crítico con acción confirmada.
4. Se conservan las 14 alertas `merece_revision` de `docs/etiquetado/` (nivel ≥ alto el mismo usuario-día).
5. Entre los que pasan, gana el de menos código. Si ninguno pasa, queda (c) y se documenta como resultado negativo.

## Medición
- Frío: copia de `n2/frio.py` con una columna por candidato → `data/sandbox/20261116/mejora/m2/`.
- DEV: `scripts/benchmark/puntuar.py` con la variante (sin tocar artefactos), más el chequeo de las 14.
- Hash de artefactos antes y después.

## Resultado
(se completa después de medir)
