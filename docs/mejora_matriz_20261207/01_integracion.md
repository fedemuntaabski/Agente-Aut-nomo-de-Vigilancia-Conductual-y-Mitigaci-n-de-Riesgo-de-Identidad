# A. Integración de las planillas de la ronda 2

Fuentes: `scripts/revision/f_procesar_planilla.py` (congelar y cruzar) y `scripts/revision/g_calidad_planilla.py`. Salidas en `reports/revision_modelos/f/`.

## 1. Planillas recibidas (07/12/2026)

| entrega | archivo recibido (raíz del repo) | sha256 tal como llegó | casos | merece_revision | no_merece | no_se_puede_saber |
|---|---|---|---|---|---|---|
| 1 | `planilla_ronda2_vani_1.csv` | `42fca090a1e46f5838a8cba0e95fa4316eef278a753a68fabf1b4f2d2c6f3e13` | 500 | 19 | 480 | 1 |
| 2 | `planilla_ronda2_vani_2.csv` | `25462008d802946b802b274621a6873584e6f31459c307805e33de31270cfb3f` | 100 | 1 | 99 | 0 |

Se copiaron sin cambios a `G:\Analista\segunda_ronda\entrega_N\planilla_ronda2_entrega_N.csv` (mismo sha) y se sacaron de la raíz del repo al cerrar la fase. Las planillas crudas no se versionan: las etiquetas congeladas tienen todos los campos de la analista.

## 2. Congelado (antes de abrir las claves)

| entrega | validación | etiquetas congeladas | sha256 | commit |
|---|---|---|---|---|
| 1 | caso_id, usuario y fecha iguales a `casos.csv`; dominios válidos; 0 sin veredicto | `reports/revision_modelos/f/etiquetas_e1.csv` | `bc215fdc499b0e63330cb08dec47af38666bb77b8c57c0bf3db6364302dd25bb` | d8bb6c9 |
| 2 | ídem | `reports/revision_modelos/f/etiquetas_e2.csv` | `9ab9976660997ad1bd7114dde7a147f07eee51e7dbbe995851a14df76a381c6d` | 635269b |

Ninguna planilla necesitó corrección: no hubo que detener el goal.

## 3. Control de calidad (sin la clave; se describe, no se corrige)

Fuente: `reports/revision_modelos/f/calidad_planillas.json`.

| | entrega 1 | entrega 2 |
|---|---|---|
| confianza 1 / 2 / 3 | 5 / 41 / 454 | 4 / 8 / 88 |
| confianza de los `merece_revision` (1 / 2 / 3) | **4 / 12 / 3** | 0 / 1 / 0 |
| confianza de los `no_merece` (1 / 2 / 3) | 1 / 28 / 451 | 4 / 7 / 88 |
| categorías (top) | ninguna 224, automatizacion 184, comparticion_externa 60, descarga_masiva 15, borrado_masivo 8, volumen_atipico 7 | automatizacion 52, ninguna 30, descarga_masiva 16 |
| categorías de los `merece_revision` | comparticion_externa 10, descarga_masiva 6, borrado_masivo 3 | borrado_masivo 1 |
| severidad de los `merece_revision` | 1: 11, 2: 8, 3: 0 | 2: 1 |
| comentarios distintos | 373 de 500 (ninguno vacío) | 95 de 100 |
| casos con un comentario repetido | 175 | 6 |

Observaciones:

1. **Los positivos son de confianza baja.** 16 de 19 `merece_revision` de la entrega 1 tienen confianza 1 o 2; los `no_merece` son 3 en el 94 %. la analista está segura de lo que descarta y duda de lo que marca: la sensibilidad a excluir los positivos de confianza 1 va en la fase B.
2. **Comentarios con plantilla.** Los repetidos son descripciones de días triviales ("Solo logins (1 eventos).", 22 veces; "Trabajo normal en sus carpetas: …"). Ninguno de los 19 positivos tiene comentario repetido: todos citan cifras concretas de la ficha. Es consistente con un triage rápido de lo obvio y detallado de lo dudoso.
3. **Referencias al protocolo.** Los comentarios citan reglas del protocolo (A3, A6, "enmienda 2", umbrales "≥ 20" y "≥ 100" rutas previas para compartición). Los positivos de compartición siguen literalmente la regla de "edición pública sobre contenido existente": criterio de triage, no de daño confirmado.
4. **Contexto entre casos.** En R494 (repetido de C223) la analista usa lo que vio en otro caso de la misma entrega (R321) para cambiar el veredicto: la ficha sola no alcanza para algunos casos de compartición y descarga.
5. **El único `no_se_puede_saber`** (R296) es una cuenta con un día de historia: "sin línea base no se puede juzgar".

## 4. Cruce con las claves

`f_procesar_planilla.py cruzar --entrega 1` y `--entrega 2`, después de los commits de congelado. Salidas: `e1_matrices.csv`, `e1_por_scorer.csv`, `e1_repetidos_vs_*.csv`, `e1_resumen.json`, `e2_matrices.csv`, `e2_por_scorer.csv`, `e2_resumen.json`.

| entrega | casos nuevos evaluables | positivos nuevos | vigente: TP / FP / FN | lo que más se destaca |
|---|---|---|---|---|
| 1 (A + B + C) | 459 (sin R296) | **5** | 0 / 6 / 5 | las 6 alertas del bloque A son FP; los 5 positivos nuevos no son alertas |
| 2 (E + F + G) | 100 | **1** | 0 / 0 / 1 | el único positivo (S066) lo alerta D1b |

Precision por scorer del pooling de la entrega 1: `vigente`, `iso_sin_calibrar` y `default_1111`, 4 positivos en 149 casos cada uno (0,027). En la entrega 2: `D1b_ratio` 1 de 35, `D2` 1 de 35, `D3` 0 de 35; alertas de D1b 1 de 17, de D3 0 de 8.

**Se esperaban unos 20 positivos nuevos y llegaron 6.** El pooling por score alto no concentra positivos (2,7 %), cerca de la tasa del bloque aleatorio (1 de 199).
