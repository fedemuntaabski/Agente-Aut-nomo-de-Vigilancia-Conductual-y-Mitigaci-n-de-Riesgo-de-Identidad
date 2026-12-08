# 15. Precision del default: bajar FP sin perder TP (fase A)

Plan: `G:\pfi\plan_goal_precision_identidad.md`, fase A. **Preregistro commiteado antes de medir**, junto con su implementación (`scripts/revision/k_precision.py`). Nada de esto cambia el default: lo que se implemente va detrás de un flag apagado y la decisión de encenderlo es del autor.

## Datos

- Scores por día: `data/benchmark/ampliado/scores_impl_3d.parquet` (default D1 + D5 + 3d, 6.132 días DEV, HOLDOUT sin usar).
- Etiquetas oficiales: unión R1–R3 (`reports/evaluacion_comparticion/etiquetas_unidas_r3.csv`, 22 positivos, peso `w`). Los `no_se_puede_saber` se excluyen como en `j_puntos.py`.
- Sensibilidad: unión R1–R4 (`etiquetas_unidas_r4.csv`, peso `w4`). Se informa aparte y no decide nada.

## Variante A1 (la que se decide)

Un día que el default deja en **alto solo por score** baja a **medio**. Definición operativa sobre el parquet, todas las condiciones a la vez:

1. `nivel_decay == "alto"` (los críticos no se tocan);
2. `hibrido_decay` en la banda de alto del config vigente: 70 ≤ score < 90;
3. sin piso por `anom_iso` (`anom_iso == False`);
4. sin exposición 3d (`exposicion` vacía);
5. sin país nuevo (`pais_nuevo` vacío);
6. sin D1 (`nivel_decay == nivel_decay_sin_puerta`: la puerta de línea base no cambió el nivel).

Es la intersección de las condiciones del plan, que es la lectura más estricta (la que quita menos alertas). Se informa también cuántas de las 17 alertas "alto por score" de `j_puntos.py` (que solo mira el score) cumplen las seis condiciones; si difieren, **decide A1 tal como está definida acá**.

En la API (si pasa): con `SCORING_ALTO_SOLO_CON_SENAL=1`, después de todos los pisos, si el nivel es `alto`, el score cae en la banda de alto y no actuó ninguna señal (piso por `is_anomaly` del IF, novedad al nivel, piso Markov, puerta D1, exposición 3d, país nuevo), el nivel pasa a `medio` y el motivo dice "alto solo por score: pasa a medio (flag)".

## Variante A2 (exploratoria)

Dentro de las alertas "alto por piso `anom_iso`" (clasificación `motivo` de `j_puntos.py`: 37 alertas, 7 TP), subgrupos fijados **antes** de mirar etiquetas. Cada uno baja a medio por separado:

| id | subgrupo |
|---|---|
| A2-1 | el día solo tiene eventos de ldap o de login: todos sus tipos están en {`admin_settings_changed`, `login_successful`, `login_attempt`, `login_failed`, `logout_occured`} (eventos de `eventos_dev.parquet`, día UTC) |
| A2-2 | score final bajo: `hibrido_decay` < 30 |
| A2-3 | día con poca actividad: `n_events` ≤ 20 |

"Cuenta de servicio declarada", que el plan da como ejemplo, **no aplica**: CLUE no tiene cuentas declaradas. Se reemplaza por A2-3.

A2 se informa con los mismos criterios C-A1 y C-A2. Decisión fijada ahora (opción conservadora): **aunque un subgrupo de A2 cumpla, no se implementa en este goal**. Se eligió entre tres subgrupos (comparaciones múltiples) sobre los mismos datos; queda como candidato para el autor.

## Criterios de A1

| id | criterio | cómo se mide |
|---|---|---|
| C-A1 | 0 TP perdidos en la unión R1–R3 | positivos (y = 1) entre las alertas que A1 baja a medio |
| C-A2 | precision ≥ 0,25 | TP / alertas de A1 en DEV. Lectura estricta: el denominador incluye **todas** las alertas que quedan, también las que no tengan etiqueta o sean `no_se_puede_saber` (se informa además la precision sobre las etiquetadas) |
| C-A3 | con el flag encendido, `scripts/demo_exfil.py` (con y sin VPN) y `scripts/ensayo_demo_pep.py` (demo de Lucía) llegan al **mismo nivel y la misma acción** que con el flag apagado | API local, una corrida con cada valor del flag; se compara el nivel máximo y la acción final de cada demo |
| C-A4 | con el flag apagado, `run_regression_test.py --camino iso` da 0 diferencias | regresión completa contra la API local |

Si C-A1 o C-A2 no pasan, A1 no se implementa. Si una demo no se puede correr, C-A3 queda **sin validar**, el flag sigue apagado y la recomendación queda en suspenso.

Se informan también: la matriz del default y de A1 sin ponderar y ponderada con `w` (`g_consolidar.evaluar`, bootstrap por usuario), alertas por día-usuario, la lista de alertas que se van con su veredicto y categoría, y la sensibilidad con R1–R4 (`w4`).

## Advertencia, declarada de antemano

Se decide sobre **los mismos datos** donde se vio el 0/17 (`12_puntos_1_2_3.md`), y el HOLDOUT ya tiene tres usos, así que no se abre. **La cifra de A1 es optimista** y así va en la tesis: es una medición dentro de muestra de una regla sugerida por esos mismos datos. Además, A1 cambia la acción en la banda 70–90, que es un parámetro de negocio: este goal deja la evidencia y la decisión es del autor.
