# H2. LANL 2017 completo (host Windows real, CC0): FPR y estabilidad sin etiquetas (tercer `/goal`, 29/10)

## Datos [V]
Los 90 días de `wls_day-XX.bz2`: tamaño igual al `Content-Length` del servidor y extraídos sin error (`bz2` verifica CRC al descomprimir); cada parquet trae solo su día; 13,8 M de tuplas (usuario, día, clase, recurso, n). Inventario final (29/10 ~17:10): **90 de 90 días con `bzip2 -t` ok**, SHA-256 y tamaño igual al servidor, en `data/sandbox/20261028c/verificacion_bz2.tsv` (los 17 días que se volvieron a bajar se re-verificaron; dos filas ERROR anteriores eran de los archivos dañados ya reemplazados). Incidentes de la descarga (doble escritor tras el corte por memoria, token vencido) y su resolución en `34b_`; ningún archivo dañado entró a la medición.

## Protocolo (`11c_`, escrito antes de medir)
DEV = días 1-30, evaluación = 31-90, **una sola pasada**; sin huecos (no hay: primer día faltante = 91); novedad con ≥ 3 días previos activos; día no hábil = usuarios activos < 60 % de la mediana DEV (la fecha real de LANL 2017 no se publica): días 14, 15, 42, 77; umbral por cuantil de los días previos **del mismo tipo** en 14 días; alerta solo si score > umbral (estricto); el α se reparte entre los 3 detectores (`1 − α/3`). Detectores: novedad de destino (logon 4624), novedad de proceso (4688) e ISO-host por tasa (IsolationForest entrenado en DEV sobre totales y distintos por clase, `log1p`). **Markov sobre procesos: no medible** con esta extracción (no guarda el orden de los eventos dentro del día).

Script: `scripts/lanl/evaluar_lanl2017.py DIR SALIDA` (`completo()`), salida `data/sandbox/20261029/h2/completo.json`.

## Resultado (evaluación días 31-90: 465.605 usuario-días, 12.049 usuarios) [V]

| α pedido | FPR observada | dentro de ±1 p.p. | semanas dentro de ±50 % | alertas/día | FPR por detector (destino / proceso / ISO-host) |
|---|---|---|---|---|---|
| 5 % | **3,73 %** (DEV 3,27 %) | no | 9 de 9 (2,8 %-4,5 %) | 299 | 1,04 % / 1,43 % / 1,64 % |
| 1 % | **0,71 %** (DEV 0,65 %) | **sí** | 9 de 9 | 57 | 0,21 % / 0,29 % / 0,27 % |

## Lectura
- **Estable**: la FPR semanal no se va de margen en ninguna de las 9 semanas, y la evaluación queda cerca de DEV. Corrige la medición parcial del segundo `/goal` (`31_`: 7,8 % para 5 %, con huecos y fines de semana en la ventana).
- **Conservador a 5 %**: alerta menos de lo pedido (3,7 %) por el reparto de α entre detectores y porque los conteos enteros empatan en el umbral y no alertan (protocolo). A 1 % cumple.
- **Carga**: 57 alertas/día con α 1 % para ~7.800 usuarios activos por día [I, de 465.605 usuario-días / 60 días] = ~0,7 % de los usuarios; con α 5 %, 299.
- Sin red team en LANL 2017: no hay recall; la detección real sigue siendo la de LANL 2015 (`36_` §3).
