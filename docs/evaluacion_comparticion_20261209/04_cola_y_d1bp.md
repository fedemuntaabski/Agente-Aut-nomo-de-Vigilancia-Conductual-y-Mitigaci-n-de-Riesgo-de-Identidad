# 4. Ítems 5 y 6: cola de revisión y D1b' (medidos con la unión R1 ∪ R2)

Script: `scripts/revision/i_cola_d1bp.py`. Tablas: `reports/evaluacion_comparticion/i5_cola.csv`, `i6_d1bp.csv`, `i_resumen.json`. Control: con el default, la unión da TP 13 / FP 50 / FN 7 (igual que `cierre.md` del 07/12).

## Ítem 5: cola de la banda media: **no pasa**

363 fechas con días en `medio`; 5 positivos de la unión están en `medio` (el resto de los FN está en `bajo`).

| k por fecha | orden | elegidos | con etiqueta | TP de la cola | precision entre etiquetados |
|---|---|---|---|---|---|
| 1 | `risk_iso` | 363 | 231 | **3** | 0,013 |
| 1 | `hibrido_decay` | 363 | 235 | **3** | 0,013 |
| 2 | `risk_iso` | 593 | 362 | 5 | 0,014 |
| 2 | `hibrido_decay` | 593 | 367 | 4 | 0,011 |

Con k = 1, empate (3 contra 3): el criterio pedía que `risk_iso` superara al orden del default. Con k = 2 encuentra los 5 positivos de la banda, pero a 593 revisiones (~1,6 por fecha) con precision 0,014, la misma que la prevalencia de la unión en `medio`. **La ventaja de orden de `risk_iso` (ROC-AUC 0,856) no se ve dentro de la banda media**: ahí los dos órdenes valen lo mismo que el azar. No se implementa.

## Ítem 6: D1b' **no tiene efecto**

| | default | D1b' |
|---|---|---|
| alertas DEV / FPR ≥ alto | 65 / 1,06 % | 65 / 1,06 % |
| días nuevos (DEV / etiquetados) | — | **0 / 0** |
| unión TP / FP / FN | 13 / 50 / 7 | 13 / 50 / 7 |
| R2 FP | 3 | 3 |

Exigir `anom_iso` vuelve la regla redundante: un día con `anom_iso` ya tiene piso `alto` (regla de piso), y si su volumen supera 5 × p90 la puerta D1 (que baja solo los días dentro de 2 × p90 y sin récord) no lo baja. Cumple la letra del criterio (FP R2 ≤ 6, sin perder TP) pero no recupera nada: los 2 FN de volumen **no** tienen `anom_iso`. Para recuperarlos haría falta una regla sin el IF, que es D1b (descartada por 25 FP). No se implementa.
