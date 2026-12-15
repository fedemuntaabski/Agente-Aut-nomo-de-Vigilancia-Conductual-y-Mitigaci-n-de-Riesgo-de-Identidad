# B. Matriz consolidada del vigente (ronda 1 ∪ ronda 2)

Fuente: `scripts/revision/g_consolidar.py` → `reports/revision_modelos/g/matrices_vigente.csv`, `resumen_consolidado.json` y `etiquetas_unidas.csv`. Predicción: alerta del vigente (`nivel_decay` alto o crítico; `alertas_variantes.parquet`). Referencia: `merece_revision` de la analista; `no_se_puede_saber` excluido salvo en la sensibilidad. IC 95 %: Wilson (sin ponderar) y bootstrap por usuario, 2000 réplicas, semilla 20261207.

## Pesos

- **Ronda 1 sola:** el diseño original (alertas del 11/11 con peso 1; estratos de no alerta 2,15 a 58,5). El script reproduce TP 11, FP 94, FN 3, TN 295 (autocomprobación).
- **Unión** (estima los 6.132 usuario-días DEV post-corte; la suma de pesos da 6.132, autocomprobación): ronda 1 con peso 1 (censo de esos 403 días); bloques A, B, E, F y G con peso 1; bloque C de la entrega 1 con N_h'/n_h, donde N_h' es el estrato original sin los días que después entraron en la entrega 2. Los 40 repetidos cuentan con su etiqueta de la ronda 1.
- Los pesos de C se reconstruyen exactamente desde `scores_rev_vigente.parquet` (autocomprobación).

## 1. Matrices

| muestra | ponderación | positivos | TP | FP | FN | TN | precision (Wilson; boot) | recall (Wilson; boot) | F1 (boot) | MCC (boot) |
|---|---|---|---|---|---|---|---|---|---|---|
| R1 (403) | sin ponderar | 14 | 11 | 94 | 3 | 295 | 0,105 (0,060–0,178; 0,050–0,222) | 0,786 (0,524–0,924; 0,384–1) | 0,185 (0,091–0,351) | 0,227 (0,094–0,392) |
| R1 | diseño original | | 11 | 102,1 | 62,8 | 5.956 | 0,097 (0,042–0,200) | 0,149 (0,025–1) | 0,118 | 0,107 |
| R2 entrega 1 (459) | sin ponderar | 5 | 0 | 6 | 5 | 448 | 0 (0–0,390) | **0 (0–0,434)** | 0 | −0,012 |
| R2 entrega 2 (100) | sin ponderar | 1 | 0 | 0 | 1 | 99 | — | 0 (0–0,794) | 0 | — |
| **R2 (559)** | sin ponderar | 6 | **0** | 6 | **6** | 547 | 0 (0–0,390) | **0 (0–0,390)** | 0 | −0,011 |
| R2 | unión | | 0 | 6 | 38,1 | 5.684 | 0 | 0 | 0 | −0,003 |
| **R1 ∪ R2 (962)** | sin ponderar | **20** | 11 | 100 | 9 | 842 | **0,099** (0,056–0,169; 0,045–0,217) | **0,550** (0,342–0,742; 0,176–0,833) | 0,168 (0,076–0,316) | 0,198 (0,068–0,344) |
| **R1 ∪ R2** | unión | | 11 | 100 | 41,1 | 5.979 | 0,099 (boot 0,045–0,217) | **0,211** (boot 0,035–0,833) | 0,135 (0,044–0,278) | 0,134 (0,036–0,342) |

Specificity: 0,894 sin ponderar y 0,984 ponderada en la unión.

**Lectura.** En la ronda 2, ciega y con pooling, **el vigente no detecta ninguno de los 6 positivos nuevos** y sus 6 alertas sin etiqueta previa son FP. Con las dos rondas: 20 positivos, precision 0,099 y recall 0,55 sin ponderar. El recall de la ronda 1 (0,786) estaba inflado porque esa muestra se armó con las alertas del 11/11: casi todos sus positivos eran alertas. Ponderado, el vigente detecta alrededor de **1 de cada 5** días que la analista marcaría, con un IC que va de 0,04 a 0,83.

## 2. Acuerdo en los 40 repetidos (la analista ciega contra la analista con propuesta)

Fuente: `e1_resumen.json`, `e1_repetidos_vs_*.csv`.

| referencia | n | acuerdo observado | kappa (IC 95 %) | AC1 | PABAK | acuerdo positivo | acuerdo negativo |
|---|---|---|---|---|---|---|---|
| veredicto final de la ronda 1 | 40 | 0,950 | 0,890 (0,742–1) | 0,935 | 0,925 | **0,929** | 0,962 |
| propuesta de la ronda 1 | 40 | 0,975 | 0,946 (0,841–1) | 0,967 | 0,962 | 0,966 | 0,980 |

Dos desacuerdos contra el veredicto final, uno en cada sentido:

- **C223 → R494** (FN del vigente en la ronda 1, descarga de 794 archivos): ciega dice `no_merece` porque en otro caso de la misma entrega vio que la carpeta se la acababan de compartir. Con la etiqueta ciega, el vigente perdería un FN.
- **C156 → R099** (alerta del vigente, `no_merece` en la ronda 1): ciega dice `merece_revision` con confianza 1 (barrida de 5.647 rutas nuevas de una cuenta automática).

**El acuerdo positivo es alto (0,93)**: con este protocolo, el techo de la matriz no lo pone la inconsistencia de la etiqueta. Dos reservas: es la misma analista (consistencia intra-analista, no acuerdo entre analistas) y el IC de kappa con 14 positivos es amplio.

## 3. Recall por bloque: scores altos contra scores bajos

| bloque (unión) | positivos | TP | FN | recall sin ponderar (Wilson) | FN ponderados |
|---|---|---|---|---|---|
| pooling y alertas (A, B, E, F y estrato alerta de R1) | 16 | 11 | 5 | 0,688 (0,444–0,858) | 5 |
| aleatorio y estratos de no alerta (C, G y estratos de no alerta de R1) | 4 | 0 | 4 | 0 (0–0,490) | **36,1** |

Dentro de la ronda 2: pooling 0 de 5 y aleatorio 0 de 1. **El recall sobre días de score bajo descansa en un solo caso aleatorio (R222, peso 33)**, de confianza 1. Que sea uno o ninguno cambia el recall ponderado de 0,21 a 0,61 (sensibilidad abajo): la parte poblacional del recall **no está medida con precisión útil**. Lo que sí está medido: los 5 positivos nuevos del pooling tienen `hibrido_decay` entre 44 y 66 (nivel medio), cerca del umbral alto (70) pero debajo.

## 4. Sensibilidad (unión)

| variante | TP | FP | FN | precision | recall sin ponderar | recall ponderado |
|---|---|---|---|---|---|---|
| principal | 11 | 100 | 9 | 0,099 | 0,550 | 0,211 |
| `no_se_puede_saber` (R296) como negativo | 11 | 100 | 9 | 0,099 | 0,550 | 0,211 |
| positivos con confianza 1 excluidos (R082, R222) | 11 | 100 | 7 | 0,099 | 0,611 | **0,611** |
| repetidos con la etiqueta ciega de la ronda 2 | 12 | 99 | 8 | 0,108 | 0,600 | 0,231 |
| sin U34 | 7 | 43 | 9 | **0,140** | 0,438 | 0,146 |

## 5. Concentración

- **FP:** 100 en 25 usuarios; **U34 tiene 57** y los 5 primeros, el 75 %.
- **Positivos:** 20 en 11 usuarios; los 5 primeros, el 70 % (U34 4, U04 3, U54 3).
- **FN:** 9 en 7 usuarios; U54 tiene 3 (los tres, compartición pública con edición).
- **Casos:** 962 en 61 usuarios; los 5 primeros, el 37 %.

## 6. Score continuo

PR-AUC de `hibrido_decay`: 0,289 en R1, **0,021 en R2** y 0,202 en la unión (ponderada 0,086; prevalencia ponderada 0,0085). En la ronda 2 el score del vigente no ordena los positivos por encima de los negativos: está en el nivel de la prevalencia (0,011).

## Resumen de la fase

1. Con las dos rondas, el vigente tiene precision ≈ 0,10 y recall 0,55 sin ponderar (≈ 0,21 ponderado, IC muy amplio).
2. La ronda 2 confirma el problema de FP (6 de 6 alertas nuevas son FP) y revela uno de recall que la ronda 1 escondía: **0 de 6 positivos nuevos**.
3. La etiqueta es consistente (acuerdo positivo 0,93), así que el techo no es la etiqueta.
4. U34 sigue explicando más de la mitad de los FP.
