# M2. Arranque en frío (criterio escrito antes de medir, 16/11)

**Línea de base** (`data/sandbox/20261116/pend/n2/resultado_nuevo.json`): con el default vigente, la FPR ≥ alto en los primeros 3 días activos es de **10,00 %** (21 de 210 usuario-días, 130 usuarios que empiezan después del corte y no son HOLDOUT; IC 95 % 6,0–14,1). Crítico 0,95 %.

**Por qué pasa:** sin 3 días previos, el ISO va sin calibrar (`markov_service.historia_iso`) y el percentil crudo se infla. En el iteración 9 (A2), calibrar desde el primer evento dejó la demo sin crítico. En ese momento el crítico de la demo salía del ISO crudo; hoy sale de la regla de ubicación, y ese es el supuesto que hay que verificar de nuevo.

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

## Resultado (16/11)

`python data/sandbox/20261116/mejora/m2/frio_m2.py` → `resultado_m2.json` y `dias_m2.parquet`. Son 130 usuarios y 210 usuario-días; 30 de esos días tienen ≥ 20 eventos sin historia.

| candidato | FPR ≥ alto (IC 95 %) | crítico | alertas | usuarios con alerta | criterio 1 (≤ 7,00 %) |
|---|---|---|---|---|---|
| vigente (D) | 10,00 % (5,99–14,14) | 0,95 % | 21 | 20 | (línea de base, reproduce exacto) |
| (a) calibrar con ≥ 20 eventos | 7,62 % (4,35–11,43) | 0,48 % | 16 | 16 | **no** (−2,38 puntos) |
| (b) techo alto en frío | 10,00 % (5,99–14,14) | 0,00 % | 21 | 20 | **no** (no puede bajarla, como se anticipó) |

**Decisión: (c), no cambia nada.** Ningún candidato cumple el criterio 1, así que no hace falta medir los criterios 2 a 4. El código y los artefactos no cambian.

Lectura para la tesis (resultado negativo):
- Calibrar los días con suficiente actividad baja la FPR de frío unos 2,4 puntos, con los IC superpuestos. Es menos de lo que se pidió de antemano.
- Bajarla más (calibrar desde el primer evento, iteración 9 A2: 0 %) exige calibrar días de muy pocos eventos. Ese candidato no se probó de nuevo para no elegir N mirando los datos.
- (b) baja el crítico de 0,95 % a 0 % en frío. Si el criterio hubiera sido el crítico (la acción que bloquea), (b) pasaría. Queda anotado para el próximo plan como pregunta separada, no como enmienda de este criterio.
