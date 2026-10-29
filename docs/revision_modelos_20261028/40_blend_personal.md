# H6. Efecto del blend del baseline personal (Fase 2a) en la FPR real (tercer `/goal`, 29/10)

## Método [V]
Replay evento a evento por `POST /eventos` (API en proceso, FakeRedis, sin Postgres) de los **43 usuarios DEV con ≤ 20.000 eventos** (117.321 eventos, 4.015 usuario-días), una variante por proceso para que el cache de dedup no mezcle corridas (`41_` §2): `con` = producción (`W_PERSONAL_MAX = 0,7`), `sin` = `W_PERSONAL_MAX = 0`. Script `data/sandbox/20261029/h6/blend_replay.py`, ~44 min por variante; salida `dias_{con,sin}.parquet` y `resultado.json`. Unidad: usuario-día, último resultado del día (camino v1, flag Markov apagado).

Por qué solo ≤ 20.000 eventos: los 63 usuarios DEV suman 2,6 M eventos (~11 h por variante a ~15 ms/evento). Los incluidos son el régimen donde el blend más pesa (perfil personal joven); los 20 usuarios grandes quedan sin medir.

## Resultado

| | post-corte (2.222 días) | toda la historia (4.015 días) |
|---|---|---|
| FPR ≥ alto con blend (producción) | 7,43 % | 9,56 % |
| FPR ≥ alto sin blend | 8,64 % | 8,62 % |
| p90 FPR semanal, con / sin | 14,3 % / 19,1 % | 35,4 % / 19,2 % |
| días que solo alertan con / solo sin | 105 / 132 | 274 / 236 |
| score, diferencia media con − sin | +11,7 | +11,4 |
| crítico, con / sin | 0 % / 0 % | 0,12 % / 0,07 % |
| usuario inmaduro (< 20 eventos), FPR con / sin | 11,2 % / 11,2 % (89 días) | 11,3 % / 10,6 % (142 días) |

## Lectura
- El blend sube el score ~11-12 puntos en promedio: es el sesgo del RMS de dos colas ya documentado en CLAUDE.md, ahora medido en días reales.
- En la FPR casi no se traduce, porque en estos usuarios las alertas salen sobre todo de la regla de piso (ISO/LSTM anómalos), que el blend no toca. Post-corte el blend alerta algo **menos** (7,4 % contra 8,6 %); en toda la historia algo **más** (9,6 % contra 8,6 %) y con semanas muy inestables (p90 35 %): el blend empuja hacia `alto` los días de los primeros meses.
- No hay evidencia real de que el blend mejore la detección (sin etiquetas en CLUE). Con esta medición tampoco aporta en FPR de forma consistente.
- Estos 43 usuarios dan más falsos positivos que la población DEV entera (5,6 % en el gate): son usuarios chicos, con perfiles cortos.

## Pendiente / decisión del autor
Sostener el blend (statu quo de CLAUDE.md), o apagarlo (`W_PERSONAL_MAX = 0`, cambio de parámetro de negocio: requiere esta evidencia y la medición de los 20 usuarios grandes). No se cambió nada.
