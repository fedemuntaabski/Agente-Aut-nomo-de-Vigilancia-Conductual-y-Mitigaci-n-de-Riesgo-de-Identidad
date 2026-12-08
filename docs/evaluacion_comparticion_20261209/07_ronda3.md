# 7. Ronda 3 de la analista: resultados (análisis preregistrado)

Planilla `planilla_ronda3_entrega_1.csv` (sha256 `0080d1c3…`), 227 casos, todos con veredicto. Congelada antes de abrir la clave: `reports/evaluacion_comparticion/etiquetas_h.csv` (sha256 `c8f37c0e…`). Después: `h_analisis.py analizar` (clave `9b468a61…` verificada).

**Desvío del procedimiento:** el validador (`f_procesar_planilla.py`) exigía severidad vacía en `no_merece`; el protocolo (`docs/etiquetado/protocolo_etiquetado.md` §5) pide 0, y la analista puso 0. Se corrigió el validador para aceptar 0 o vacío; ninguna etiqueta se tocó.

## Etiquetas

| bloque | casos | merece_revision |
|---|---|---|
| H1 censo de link público sin etiqueta | 77 | 2 |
| H2 aleatorio en scores bajos (usuarios con link público) | 150 | 0 |

Los dos positivos son de **U37** (2022-01-24 y 2022-09-12): link público sobre carpetas con ≥ 100 rutas previas, siendo un usuario que casi no comparte así. Ninguno alerta en el default ni en 3d. U37 ya tenía un FN en R1 (2022-09-08): son 3 de los 9 FN de la unión.

## Medidas (default D1 + D5 + 3d, unión R1 + R2 + R3: 1.189 casos, 22 positivos)

| medida | valor | IC 95 % |
|---|---|---|
| M1 precision del default (65 alertas, todas etiquetadas) | 0,200 (13/65) | Wilson 0,121–0,313 |
| M2 precision de 3d | 0,333 (2/6) | Wilson 0,097–0,700 |
| M2 censo de link público | TP 5 · FP 9 · FN 7 · TN 132 | — |
| M3 recall de compartición | 0,417 (5/12) | Wilson 0,193–0,680 |
| M4 recall ponderado | 0,591 | bootstrap 0,263–0,833 (ancho 0,57) |

Sin ponderar: precision 0,200, recall 0,591, specificity 0,955, F1 0,299, MCC 0,324. Sin U34: precision 0,176, recall 0,500.

## Criterios

| | criterio | resultado |
|---|---|---|
| C1 | precision de 3d ≥ la del default | **pasa** (0,333 contra 0,200), con n = 6 e IC que se solapan casi por completo |
| C2 | recall de compartición publicado con IC | **pasa** (0,417, IC 0,19–0,68) |
| C3 | ancho del IC del recall ponderado ≤ 0,30 | **no pasa** (0,57) |

## Lectura

- El recall ponderado pasa de 0,25 a 0,59: el aleatorio de 150 días en scores bajos no encontró ningún positivo (0/150, Wilson sup. 2,5 %), así que los pesos ya no dependen solo de R222. El IC sigue ancho porque hay 9 FN repartidos en 7 usuarios y el bootstrap es por usuario.
- 3d confirma lo que se esperaba (mejor precision que el default) pero con 6 alertas no se puede afirmar más. La circularidad del protocolo sigue (sin segundo analista).
- La compartición pública sigue siendo el hueco principal: 7 de 12 positivos de compartición se escapan. Los de U37 sugieren una regla "primer link público (o raro para el usuario) sobre carpeta con muchas rutas previas", pero es literalmente el criterio del protocolo: cualquier medida con estas etiquetas sería circular. Queda como candidata para un goal que tenga etiquetas independientes.

## Re-medición de los ítems 5 y 6 con la unión ampliada

`python scripts/revision/i_cola_d1bp.py --r3` → `reports/evaluacion_comparticion/i*_r3.*`.

- **Ítem 5** (cola de la banda media): con k = 1, 3 TP por `risk_iso` contra 3 por `hibrido_decay` → **no pasa** (igual que con R1 + R2). Con k = 2: 5 contra 4. Los 2 positivos nuevos están en `bajo`, fuera de la cola.
- **Ítem 6** (D1b'): sigue con 0 días nuevos en DEV → **sin efecto**; el criterio da "pasa" solo porque no cambia nada.
- **Ítem 7**: ver `06_arranque.md`; no depende de la unión porque ya falló en frío y demo.
