# 12. Puntos 1, 2 y 3 del análisis (pedido del autor el 08/12): preregistro y resultado

Preregistrado y commiteado **antes de calcular**. Datos: `data/benchmark/ampliado/scores_impl_3d.parquet` (default D1 + D5 + 3d, 6.132 días DEV, HOLDOUT sin usar) y `reports/evaluacion_comparticion/etiquetas_unidas_r3.csv` (R1 + R2 + R3: 1.190 casos, 22 positivos, peso `w`). Script: `scripts/revision/j_puntos.py`. **Nada de esto cambia el default.**

## Punto 1: regla U37 (alternativa C)

Regla: un día con al menos un `shared_link` cuyo destino tiene **≥ 100 rutas previas** del usuario bajo esa carpeta (misma definición que la ficha: `scripts/etiquetado/fichas.py`, `contenido()`), en un usuario con **≤ 2 días previos con `shared_link`** → nivel mínimo **alto**.

| criterio | umbral |
|---|---|
| C-a: alertas nuevas en DEV (días que la regla sube a alto y el default no alertaba) | ≤ 10 |
| C-b: FN de U37 recuperados (2022-01-24, 2022-09-12, 2022-09-08) | ≥ 2 de 3 |

Se informa también la matriz con la unión y el recall de compartición. ⚠ **Circular**: el protocolo de etiquetado usa esta misma señal. Aunque pase, vale como indicio. Si pasa, se implementa detrás de un flag **apagado** (si alcanza el tiempo; si no, queda pendiente). Si no pasa, se descarta. Variantes (≤ 0 y ≤ 5 días previos; ≥ 50 y ≥ 200 rutas) solo como sensibilidad, sin elegir entre ellas.

## Punto 2: sensibilidad (descriptivo, sin criterio)

- **2a circularidad**: matriz del default (i) completa; (ii) sin los casos con categoría `comparticion_externa` (en `categoria` o `categoria_2`); (iii) solo días **sin** link público (`publico == 0`), donde el protocolo no puede apoyarse en la compartición.
- **2b por usuario**: recall y precision dejando afuera un usuario por vez; rango y los usuarios que más mueven las cifras.
- **2c desglose de alertas**: para cada alerta del default en DEV (alto o crítico), qué la produce: score sobre el umbral, piso por `anom_iso`, línea base (D1), exposición (3d) o país nuevo. Lo mismo para los críticos. Se agrega la demo vigente (Lucía), donde el crítico es de la regla de ubicación.

## Punto 3: precision con presupuesto de alertas (descriptivo)

Ranking de los 6.132 días por `hibrido_decay` (score final) y por `risk_iso`. Para presupuestos K = 25, 50, 65 (el número de alertas del default) y 100 en todo el período, y para k = 1 y 2 por día calendario: precision entre los K primeros. Los días sin etiqueta cuentan como negativos (el aleatorio de R3 dio 0/150 en scores bajos), y se informa qué fracción del top K está etiquetada. Relacionado con el ítem 5 (cola por `risk_iso`, que **no pasó**): esto no lo reabre, solo describe el orden.
