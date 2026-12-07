# F. Segunda ronda de etiquetado de la analista

## Entrega 1: diseño (fijado antes de generar fichas; 07/12/2026; 500 casos a pedido del autor, 10:16)

Primer diseño: 300 casos (pooling 80 por scorer, aleatorio ~127). El autor pidió 500 antes de generar nada; se agrandaron B y C y se mantuvieron A y D.

**Para qué.** Más positivos para medir recall y precision, la cobertura de las alertas del vigente que la primera muestra no vio, y el acuerdo sin efecto de ancla.

**Universo.** Usuario-días de CLUE DEV posteriores al corte (63 usuarios, `manifest.json`) que no están entre los 403: **5.729** días. HOLDOUT no entra (`puntuar.py` sin `--holdout`).

**Scores usados para elegir** (`data/benchmark/ampliado/`; ninguno se muestra a la analista):

- `scores_rev_vigente.parquet`: el default de AWS (B1). Tiene 6 alertas fuera de la muestra.
- `scores_rev_control_1111.parquet`: el default del 11/11, que reproduce la clave original.

| bloque | regla | n | peso para estimar |
|---|---|---|---|
| A. Alertas del vigente sin etiqueta | todas (`nivel_decay` alto o crítico) | 6 | 1 |
| B. Pooling por score | los 150 de mayor `hibrido_decay` del vigente, los 150 de mayor `risk_iso` (IF sin calibrar) y los 150 de mayor `hibrido_decay` del 11/11; como máximo 12 días por usuario en cada lista; unión con A | ~261 (46 usuarios) | 1 (se incluyen con certeza) |
| C. Aleatorio estratificado | el resto hasta completar 460 casos, sobre los días que no entraron en A ni B. Estratos: nivel del vigente (bajo o medio) × usuario con o sin alertas del vigente en DEV. Asignación proporcional con mínimo 25 por estrato | ~199 | N_h / n_h |
| D. Repetidos de la primera ronda | los 14 `merece_revision` y 26 `no_merece` al azar entre los 389 | 40 | no se usan para estimar; miden el acuerdo sin propuesta |
| **total** | | **500** | |

- Semilla: `20261207`. C completa hasta 460 lo que A y B no cubran.
- Identificadores nuevos (`R001`…), con el orden barajado. Los repetidos no se distinguen de los nuevos. Los usuarios usan la misma máscara `Uxx` que en la primera ronda (`data/sandbox/20261111/etiquetado/mapa_uid.csv`).
- Archivos en `data/sandbox/20261207/f1/`:
  - `casos.csv` (lo único que ve Analista: caso_id, usuario, fecha);
  - `clave_f1.csv` (bloque, scorer, estrato, peso, alerta, score, uid; **sellada**) y `clave_f1.sha256`.
  La clave no se abre hasta el commit de congelado de la planilla.
- Fichas: `scripts/etiquetado/fichas.py` sin cambios (no lee scores; corta si una columna prohibida aparece en la ficha).
- Paquete: `G:\Analista\segunda_ronda\entrega_1\` con `revision.html` en modo ciego (`scripts/revision/f_paquete_ciego.py`), `LEEME.md` de una página, protocolo §3 a §5 y casos ancla. Se prueba de punta a punta antes de entregarlo.

**Análisis previsto** (después del congelado):

- matriz del vigente sobre los bloques A + B + C, con pesos (Horvitz-Thompson por bloque y estrato), y sobre la unión con los 403;
- precision@k de cada scorer del pooling;
- acuerdo la analista(ronda 2, ciega) contra la analista(ronda 1, con propuesta) en los 40 repetidos: kappa, AC1, PABAK y acuerdo positivo;
- reporte de los positivos nuevos por categoría.

**Limitación conocida del diseño.** El pooling sobrerrepresenta los scores altos de estos tres scorers. El recall estimado sobre días de score bajo depende del bloque C, que tiene pocos casos.

## Entrega 1: generada (07/12, 10:16–10:23)

| paso | comando | resultado |
|---|---|---|
| muestra | `python scripts/revision/f1_muestra.py --out data/sandbox/20261207/f1` | A 6 · B 255 · C 199 · D 40 = 500 casos de 58 usuarios. Estratos de C: con alertas/bajo 74, con alertas/medio 25, sin alertas/bajo 75, sin alertas/medio 25; los pesos de C reconstruyen los 5.468 días restantes |
| fichas | `python scripts/etiquetado/fichas.py --dir data/sandbox/20261207/f1 --casos casos.csv --salida fichas` | 500 fichas (sin columnas prohibidas) |
| paquete | `python scripts/revision/f_paquete_ciego.py --dir data/sandbox/20261207/f1 --destino G:/Analista/segunda_ronda/entrega_1 --entrega 1` | `revision.html` (2,4 MB), `LEEME.md`, `criterios.md`, `planilla_ronda2.csv`, `fichas/`; zip `G:/Analista/segunda_ronda/entrega_1.zip` (1,2 MB) |
| prueba de punta a punta | `node scripts/revision/f_prueba_html.cjs frontend <revision.html> <salida.csv>` (jsdom) | carga; 3 casos (uno incompleto, avisa); filtro de pendientes; criterios; export de 500 filas con caso_id, usuario y fecha iguales a `casos.csv`; comillas y comas preservadas; reimportación en una página limpia. La prueba no tocó el paquete |

Hashes (`sha256sum`):

```
88a7fed85080effdb317180013e6e66445a4980b98b0503eee79d477c93adb20 *data/sandbox/20261207/f1/casos.csv
7b3db671cf92606ff428ebb265c26dff27e2562265451f3372ca3cb9f1da8a3a *data/sandbox/20261207/f1/clave_f1.csv
cf8c84978e2b186235c94e357e443d3ed61ef33201047e92b7a62fe9cf2d63af */g/Analista/segunda_ronda/entrega_1.zip
```

`clave_f1.csv` queda **sellada** hasta el commit de congelado de la planilla de esta entrega.

## Entrega 2: diseño

En `05_propuestas.md`, sección "Entrega 2" (25 alertas de variantes sin etiqueta, pooling de 35 por ranking de D2, D3 y D1b, relleno al azar hasta 100). Pendiente de aprobación del autor antes de generar.
