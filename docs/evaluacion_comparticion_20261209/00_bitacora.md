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
| 07/12 21:34 | 2 | ítem 7 commiteado detrás de flag apagado (`SCORING_ARRANQUE_UMBRAL`) | — |
| 07/12 21:35 | 3 | vuelve la planilla de la analista (227/227). El validador rechazaba severidad 0 en `no_merece`, que es lo que pide el protocolo §5: se corrige el validador, no la planilla | congelado y commiteado antes de abrir la clave |
| 07/12 21:35 | 3 | `h_analisis.py analizar` (`07_ronda3.md`) | 2 positivos nuevos (los dos de U37, ninguno alertado). Precision default 0,200; 3d 0,333 (2/6); recall de compartición 0,417; recall ponderado 0,591 (IC 0,26–0,83). C1 y C2 pasan, C3 no |
| 07/12 21:39 | 3 | ítems 5 y 6 re-medidos con R1 + R2 + R3; ítem 7 medido en frío (`06_arranque.md`) | 5 no pasa (3–3); 6 sin efecto; 7 no pasa (frío 0 %, demo en medio). Ningún cambio al default |
| 07/12 21:42–22:17 | 4 | ítem 11 (`08_latencia.md`): viajes a Redis por evento 17 → 10 (cache de config 5 s en EC2 + LPUSH/LTRIM en un pipeline); regresión 0 diferencias; latencia local p95 13,33 ms; suites api 588, agente 206 | código listo; **falta medir en la nube** |
| 07/12 22:18 | cierre | **goal cortado por el autor** después de la regresión. Pendientes en `alternativas_proximo_goal.md` (raíz) | sin cambios al default; flags nuevos apagados |
| 08/12 13:15 | A | goal nuevo (A + B del plan; el autor suma 1, 2 y 3 del análisis: regla U37 detrás de flag, sensibilidad de la circularidad y por usuario con desglose de críticos, precision con presupuesto de alertas). Timer de 20 min primero. AWS autorizado por el pedido de seguir el plan; se apaga siempre | — |
| 08/12 13:16 | A | suites con HEAD (incluye la auditoría 821991d del autor): api 592, agente 206; viajes a Redis con cache 10 | sin regresión |
| 08/12 13:19–13:47 | A | nube (`08_latencia.md`): línea de base p95 3.513 → release 20261208-131900-821991d p95 **3.296 ms** (p50 −19 %); replay A3 0 diferencias; demo de Lucía OK (crítico 30,1 s, confirmado 35,3 s); EC2 **apagada** (USD 1,48) | p95 **no pasa** el criterio de 3.110 ms (la red domina); sin PR a `main`: decisión del autor |
| 08/12 13:50 | B | diagnóstico (`10_ruido_procesos.md`): reposo 2 señales en 180 s; actividad de consola 323 en 150 s, mismo usuario y sesión, ancestro shell | filtro por dueño o sesión descartado: no separa |
| 08/12 14:03 | B | preregistro P1–P5 y coalescencia de consola en `ProcessCollector` | — |
| 08/12 14:08–14:18 | B | P1 falla con histéresis 2 (31 %); ajuste 1: histéresis 10; ajuste 2: herramientas MSYS huérfanas (`ppid` muerto). Corrida nueva: 17/319 (5,3 %) | ajustes declarados en el doc |
| 08/12 14:19–14:25 | B | P3 con API local en :8011 (Redis en memoria) y ruido: control crítico por ruido; nuevo sin VPN máximo alto; nuevo con VPN crítico + terminar; P4 igual; P5 93,38 % | **pasa: encendida por defecto**. La `SCORING_AGENT_KEY` vieja del entorno del autor tapaba la admin key en el arnés (se anuló solo ahí) |
| 08/12 14:26–14:32 | R4 | pedido del autor: 1.000 casos para la analista (`11_ronda4.md`): censo de medio (284), cola de `risk_iso` en bajo (300) y aleatorio con pesos (416), 10 entregas de ~100 en `G:\Analista\Etiquetado_ronda4\`; clave sellada `32a3eae4…` | paquetes probados con jsdom (entregas 01 y 10) |
| 08/12 14:33 | 1–3 | preregistro commiteado antes de calcular (`12_puntos_1_2_3.md`) | — |
| 08/12 14:35 | 1–3 | regla U37: pasa (3 alertas nuevas = los 3 FN de U37) pero casi tautológica y sin datos donde validarla: **no se implementa** (desvío declarado). Sin compartición: precision 0,16, recall 0,8. Un usuario mueve el recall 0,50–0,68. Alto por score 70–90: 0 de 17. `risk_iso` top 25: 0,32 | ningún cambio al default |
| 08/12 14:38 | cierre | `estado_modelos.md` (unión R1 + R2 + R3, análisis del 08/12, latencia y demo en la nube, ruido) y `limitaciones.md` (latencia, etiquetado, alto por score, regla U37) actualizados | EC2 apagada; sin PR a `main` (decisión del autor) |
