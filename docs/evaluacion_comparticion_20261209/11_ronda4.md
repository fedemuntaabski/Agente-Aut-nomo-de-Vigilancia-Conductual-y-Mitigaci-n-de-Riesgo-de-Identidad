# 11. Ronda 4 para la analista: 1.000 casos en 10 entregas (generada el 08/12/2026)

Pedido del autor durante el goal. Contexto: lo que queda sin etiquetar en DEV son **4.942 días-usuario** de 60 usuarios, todos en nivel bajo (4.658) o medio (284). Alertas, exposición, país nuevo y links públicos ya están etiquetados en R1 + R2 + R3. La ronda 3 encontró **0 positivos en 150 aleatorios** de scores bajos, así que 1.000 aleatorios rendirían muy poco. Por eso la muestra se concentra donde el modelo ve algo y conserva una parte aleatoria con pesos para el recall.

## Diseño (`scripts/revision/r4_muestra.py`, semilla 20261208)

| estrato | qué | casos | peso |
|---|---|---|---|
| M | todos los días **medio** sin etiquetar (censo) | 284 | 1 |
| T | los 300 días **bajo** con `risk_iso` más alto (censo de la cola; umbral `risk_iso` ≥ 75,51) | 300 | 1 |
| R/A | aleatorio en el resto de los días bajo de usuarios con algún link público | 265 | 3.137 − (los de T en A) … (`tamaño/cupo`) |
| R/B | ídem, usuarios sin links públicos | 151 | `tamaño/cupo` |

Los pesos de R reconstruyen los 4.358 días bajo fuera de T. **10 entregas** (99 a 102 casos) con la misma composición: dentro de cada estrato se baraja y se reparte por turnos, así cada entrega terminada es una submuestra válida. 53 usuarios. HOLDOUT sin usar; ningún día repetido de R1, R2 o R3. Sin segundo analista: **no resuelve la circularidad** (mismo protocolo). Su objetivo es sumar positivos (meta ≥ 50, para el ítem 12 y para achicar los intervalos).

## Paquete

`fichas.py` (1.000 fichas, sin columnas prohibidas) → `f_paquete_ciego.py --ronda 4 --entrega NN` por entrega → `G:\Analista\Etiquetado_ronda4\entrega_NN\` + `entrega_NN.zip` + `LEEME_PRIMERO.md`. Prueba de punta a punta con `f_prueba_html.cjs` sobre las entregas 01 y 10: carga, aviso de incompleto, criterios, filtro de pendientes, exportación y reimportación en una página limpia.

```
4e269b84c18d32a0d6be1ea46aa38ffcbecd11ac53cdebce7fb9ba6e01f4b604 *data/sandbox/20261208/r4/casos.csv
32a3eae494e420677629fb7dd019a0444b0900d1ccc5bf01711b810c9e0d1140 *data/sandbox/20261208/r4/clave_r4.csv
```

`clave_r4.csv` queda **sellada** (`data/sandbox/20261208/r4/`, no versionado) hasta el commit de congelado de cada planilla.

## Cuando vuelvan las planillas

Pendiente de escribir: un `r4_analisis.py` (congelar por entrega sin leer la clave; analizar uniendo R1 + R2 + R3 + R4 con pesos recalculados). **Preregistrar antes de abrir la clave**: matriz del default con la unión, recall ponderado e IC, y conteo de positivos por estrato (M, T, R).
