# Bitácora: evaluación de compartición y mejoras sin etiquetas (goal del 07/12/2026, noche)

Rama `evaluacion/comparticion` (desde `modelos/implementacion-d1-d5`, 34885d8). Fuente del goal: `alternativas_proximo_goal.md` (raíz del repo). Sin merge a `main`, sin reescritura de historia, HOLDOUT sin usar.

| hora | fase | qué | resultado / decisión |
|---|---|---|---|
| 07/12 21:26 | 0 | rama, timer de 20 min (primer acto), lectura de contexto | el pipeline de la ronda 2 (`f*_muestra.py` → `fichas.py` → `f_paquete_ciego.py` → congelar/cruzar) se reusa |
| 07/12 21:30 | 1 | tamaños antes de diseñar (sin etiquetas nuevas) | censo: **77** días post-corte con link público sin etiqueta, de **21** usuarios (el "25 usuarios" de `06_recomendaciones.md` es el total de usuarios con algún link público en DEV). Las **2 alertas** del default sin etiqueta tienen link público: **ya están dentro del censo** (ítem 3 cubierto sin fichas extra) |
| 07/12 21:35 | 1 | decisión conservadora: un solo paquete para la analista (censo + aleatorio, barajados) en vez de dos | así el censo no se distingue del aleatorio y la analista no sabe qué estrato mira |
| 07/12 21:28 | 1 | muestra, fichas y paquete (`02_paquete.md`) | 227 casos; paquete en `C:\Users\FEDE\Desktop\Etiquetado_ronda3\`, probado de punta a punta |
| 07/12 21:30 | 1 | **el autor retira el segundo analista** | no se genera ese paquete; `01_diseno.md` actualizado (sin C4). La muestra de la analista no cambia: sus sorteos van antes (sha de la clave igual) |
| 07/12 21:33 | 1 | `h_analisis.py` (congelar + analizar) probado con una planilla **simulada** en el scratchpad (prueba de estructura, no medición): congela 227, pesos suman 6.132, 0 alertas sin etiqueta, todas las medidas M1–M4 y los criterios C1–C3 se calculan | listo para cuando vuelva la planilla |
| 07/12 21:36 | 2 | preregistro de los ítems 5, 6, 7 y 10 (`03_preregistro_mejoras.md`) antes de medir | 8 (ETW) fuera de este goal por costo; 9 y 11 se preregistran al aislar la causa |
| 07/12 21:36 | 2 | ítems 5 y 6 medidos (`04_cola_y_d1bp.md`) | 5 no pasa (empate 3–3 con k = 1); 6 no tiene efecto (0 días nuevos: el piso por `anom_iso` ya los alerta). Ninguno se implementa |
| 07/12 21:38 | 2 | ítem 10 implementado detrás de flag y medido (`05_critico_dos_senales.md`) | no pasa: la demo con VPN pierde terminar (una sola señal); en DEV los 5 críticos son solo por score. Flag **apagado**. Decisión del autor: usar la demo con `--exponer` si quiere la política |
