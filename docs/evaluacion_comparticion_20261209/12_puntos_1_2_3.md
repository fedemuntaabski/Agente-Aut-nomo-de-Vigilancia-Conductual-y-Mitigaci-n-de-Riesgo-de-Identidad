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

## Resultado (08/12/2026, `reports/evaluacion_comparticion/j_resumen.json`)

### Punto 1: regla U37

| variante | alertas nuevas | FN de U37 recuperados | TP · FP · FN | precision | recall | recall de compartición |
|---|---|---|---|---|---|---|
| default | — | — | 13 · 52 · 9 | 0,200 | 0,591 | 5/12 |
| **≥ 100 rutas, ≤ 2 días previos (preregistrada)** | **3** | **3 de 3** | 16 · 52 · 6 | 0,235 | 0,727 | 8/12 |
| ≥ 50 o ≥ 100 rutas, ≤ 0 días previos | 1 | 1 | 14 · 52 · 8 | 0,212 | 0,636 | 6/12 |
| ≥ 50 o ≥ 100 rutas, ≤ 5 días previos | 3 | 3 | 16 · 52 · 6 | 0,235 | 0,727 | 8/12 |
| ≥ 200 rutas (cualquier tope de días) | 0 | 0 | 13 · 52 · 9 | 0,200 | 0,591 | 5/12 |

C-a (≤ 10 alertas nuevas) **pasa** y C-b (≥ 2 de 3) **pasa**. Las 3 alertas nuevas son justamente los 3 FN de U37: 0 FP nuevos.

**Lectura honesta: es casi una tautología.** La regla se escribió después de leer esos 3 casos y repite el criterio del protocolo de etiquetado. Que los recupere sin falsos positivos no prueba que generalice. Tampoco hay dónde validarla: **todos** los días con link público de DEV ya están etiquetados (por el censo) y la ronda 4 no tiene ninguno. Solo quedaría el HOLDOUT, que no se usa. Por eso, apartándose del preregistro ("si pasa, se implementa detrás de un flag apagado"), **no se implementa en este goal**: un flag que no se puede validar agrega código sin evidencia. Queda como candidata para cuando haya etiquetas independientes o se decida abrir el HOLDOUT.

### Punto 2: sensibilidad

**2a circularidad**

| conjunto | TP · FP · FN | precision | recall |
|---|---|---|---|
| completa (R1 + R2 + R3) | 13 · 52 · 9 | 0,200 | 0,591 |
| sin casos de categoría `comparticion_externa` | 8 · 44 · 2 | 0,154 | 0,800 |
| solo días **sin** link público | 8 · 43 · 2 | 0,157 | 0,800 |

Lectura: 12 de los 22 positivos son de compartición, y ahí está el hueco de recall (5 de 12). Fuera de la compartición, donde el protocolo no puede apoyarse en esa señal, el sistema detecta 8 de 10 positivos, pero con precision más baja (~0,16). La circularidad no infla las dos cifras en la misma dirección. La estimación menos expuesta a ella es **precision ~0,16 y recall ~0,8 sobre solo 10 positivos**, así que también es frágil.

**2b por usuario** (`j2_por_usuario.csv`): dejando afuera un usuario por vez, el recall va de **0,50** (sin U34, 4 positivos) a **0,684** (sin U37, 3 positivos) y la precision de 0,169 a 0,213. Un solo usuario mueve el recall ±0,1: las cifras dependen de muy pocos casos.

**2c qué produce cada alerta del default en DEV** (`j2_motivo_alertas.csv`)

| motivo | alertas | TP | precision |
|---|---|---|---|
| crítico por score (≥ 90) | 5 | 4 | 0,80 |
| alto por piso `anom_iso` | 37 | 7 | 0,19 |
| alto por exposición (3d) | 6 | 2 | 0,33 |
| alto por score (70–90, sin piso) | 17 | **0** | 0,00 |
| crítico o alto por país nuevo | 0 | — | — |

Lectura: en DEV **ningún** crítico viene de la regla de ubicación (país nuevo dispara en el 0 % de los días CLUE). Los 5 críticos son por score, y 4 de ellos son positivos. En la demo de Lucía, en cambio, el crítico **es** de la regla de ubicación (`07_validacion.md`). Las alertas "alto" por score de 70 a 90 no aciertan ninguna vez (0 de 17). Es un hallazgo a mirar con más etiquetas, no un cambio a aplicar (reglas del proyecto: los umbrales se cambian solo con evidencia documentada, y 17 casos no alcanzan).

### Punto 3: precision con presupuesto de alertas

| presupuesto | por score final (`hibrido_decay`) | por `risk_iso` |
|---|---|---|
| K = 25 en todo el período | 0,16 (4) | **0,32 (8)** |
| K = 50 | 0,08 (4) | 0,18 (9) |
| K = 65 (= alertas del default, precision 0,20) | 0,06 (4) | 0,14 (9) |
| K = 100 | 0,05 (5) | 0,12 (12) |
| 1 por día (423 días) | 0,019 (8) | 0,035 (15) |
| 2 por día | 0,019 (16) | 0,021 (18) |

(El top K global está etiquetado al 100 %; en los presupuestos por día, entre el 53 % y el 64 %, y lo no etiquetado cuenta como negativo.)

Lectura: el default (65 alertas, precision 0,20) es **mejor que tomar las 65 de score más alto** (0,06), porque las reglas de piso traen positivos que el score solo no ordena arriba. `risk_iso` ordena mejor que el score final en todos los presupuestos, y sus 25 primeros dan 0,32. Un analista con presupuesto chico rendiría más con `risk_iso` como orden de revisión. Esto describe el orden; no reabre el ítem 5 (la cola por `risk_iso` dentro de la banda media no pasó su criterio).
