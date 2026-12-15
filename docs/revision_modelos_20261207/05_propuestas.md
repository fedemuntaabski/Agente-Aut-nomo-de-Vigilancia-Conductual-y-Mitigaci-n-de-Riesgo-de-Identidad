# D. Propuestas medidas contra los criterios preregistrados

Preregistro: `04_criterios.md` (commit f630902, aprobado por el autor antes de medir). Tablas: `reports/revision_modelos/d/`. Scripts: `scripts/revision/d_*.py`, `d2_exclusiones.py`, `d3_raiz.py`, `linea_base.py`, `d5_plataforma.py` y `d_frio.py`. Métricas contra etiquetas: ronda 1 de la analista (403), **frente a su juicio de triage**.

## Resultado por propuesta

| variante | alertas DEV | FPR ≥ alto / p90 semanal | alertas U34 | TP | FP | FN | precision (Wilson) | recall | F1 | MCC | crit. 1 gate | crit. 2 etiquetas | crit. 3 frío | veredicto |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| vigente | 111 | 1,81 % / 5,19 % | 61 | 11 | 94 | 3 | 0,105 (0,060–0,178) | 0,786 | 0,185 | 0,227 | — | — | 10,00 % | referencia |
| **D1** puerta de línea base propia | **59** | **0,96 % / 2,02 %** | **14** | **11** | **47** | 3 | **0,190** (0,109–0,309) | 0,786 | **0,306** | **0,347** | sí | **sí** | 10,00 % (por diseño) | **pasa** |
| D1b (D1 + desvío propio fuerte) ⚠ parcialmente circular | 89 | 1,45 % / 2,97 % | 14 | 12 | 51 | 2 | 0,190 (0,113–0,304) | 0,857 | 0,312 | 0,366 | sí | sí | 10,00 % (por diseño) | pasa, marcada |
| D2 automatismo conocido | 110 | 1,79 % / 4,65 % | 61 | 10 | 94 | 4 | 0,096 | 0,714 | 0,170 | 0,198 | sí | no | no se midió (falló antes) | no pasa |
| D3 IF sin entropía ni horario | 136 | 2,22 % / **6,25 %** | 58 | 10 | 90 | 4 | 0,100 | 0,714 | 0,175 | 0,205 | **no** | no | no se midió | no pasa |
| D3 control (mismo procedimiento, 8 columnas) | 111 | 1,81 % / 5,19 % | 61 | 11 | 94 | 3 | = vigente | | | | | | | reproduce el vigente |
| D4 decaimiento sin arrastre a alerta | 100 | 1,63 % / 4,85 % | 52 | 11 | 87 | 3 | 0,112 | 0,786 | 0,196 | 0,240 | sí | **no** (FP 87 > 70) | no se midió | no pasa |
| D5 percentil con rango medio | 111 | 1,81 % / 5,19 % | 61 | 11 | 94 | 3 | = vigente | | | | sí | = vigente | 10,00 % | **pasa como corrección**: Δ ante 1 ulp, de 0,491 a **0** (1.123 días afectados → 0) |

Ponderado (estima la población): D1, precision 0,190 y recall 0,149, con MCC 0,159 contra 0,107 del vigente. El recall ponderado sigue en los mismos 3 FN de estratos de peso alto (`d_variantes.csv`).

**Techo supervisado (D6):** regresión logística leave-one-user-out con features del IF, `risk_iso` y ratios contra la línea base propia.

| score | PR-AUC fuera de muestra | ROC-AUC |
|---|---|---|
| D6 | 0,150 (pond. 0,102) | 0,885 (pond. 0,911) |
| `hibrido_decay` del vigente | 0,289 (pond. 0,095) | 0,727 (pond. 0,823) |

Ordena mejor en conjunto (ROC-AUC), pero no concentra los positivos arriba. **Con 14 positivos no hay margen para un modelo supervisado**: confirma lo esperado.

**Combinaciones:** solo D1 y D1b pasan 1 y 2 (D5 es una corrección sin efecto en las alertas). No hay combinación de D1 a D4 que medir.

**Criterio 4 (demo):** medido con `scripts/ensayo_demo_pep.py`, que reproduce en proceso el guion de `demo_exfil.py` con el agente real, Redis en memoria y enforcement simulado, envuelto en `scripts/revision/d_demo.py` con el camino `iso` explícito (07/12, 11:31):

| guion | vigente | D5 | D1 / D1b |
|---|---|---|---|
| por defecto (5 ciclos y VPN RU) | alto en el evento 15, **crítico en el 41** (con VPN), `terminar_y_denegar` confirmado | **idéntico evento por evento** | idéntico por diseño: el guion cae en un solo día (desde 2026-12-06 14:00 UTC, +45 s por evento), con 0 días de historia < 5, así que la puerta no se aplica |
| largo sin VPN (14 ciclos) | **crítico en el evento 81** (score 90,79); vuelve a alto en el 93 (89,92) | idéntico | idéntico por diseño |

Lectura: D1 y D5 no cambian la demo respecto del vigente. **La segunda mitad del criterio ("sin VPN no queda en crítico") no la cumple ni el vigente** en este ensayo: el guion largo sin VPN cruza 90 por 0,8 puntos. `limitaciones.md` dice 89,50 (alto) para el guion largo, pero esa cifra es de `demo_exfil.py` real contra la API, con otra cadencia de eventos, el 16/11. El margen sin VPN depende de la cadencia y es menor que un punto en los dos casos. **`demo_exfil.py` real no se corrió**: necesita el agente vivo sobre `DEMO_ROOT` (termina procesos y aplica `icacls`), y D1 y D5 no están en la API, así que solo mediría al vigente. **El autor decidió (07/12, 11:33) que alcanza con el ensayo.**

## Lectura

- **D1** confirma H1: exigir que el día se aparte de la línea base propia (2 veces el p90 de 30 días o récord) **saca la mitad de los FP sin perder ningún TP**. Baja la carga de 1,81 % a 0,96 % y las alertas de U34 de 61 a 14. Reserva: el protocolo de etiquetado usa la misma noción de línea base, así que parte de la mejora es circular. La ronda 2 (ciega, con pooling) es la prueba confirmatoria.
- **D1b** suma 1 TP (C223, la descarga de una carpeta nueva) a costa de 4 FP y 17 alertas fuera de la muestra. Su regla se parece al §4 del protocolo: no cuenta como evidencia independiente.
- **D2 falló por la definición preregistrada de periodicidad**, no por la idea. U34 hace el 92 % de sus intentos a 30–34 s, pero el coeficiente de variación (desvío/media) de sus intervalos da 6,4 por las pausas largas, y el umbral era < 0,2. Una medida robusta (la fracción de intervalos cerca de la mediana) es una propuesta nueva para preregistrar, **no se ajusta acá**.
- **D3:** sacar entropía y horario no baja FP; suben las alertas (136) y falla el gate. Que entropía y horario dominen los FP (C, patrón 3) no significa que sean la causa: sin ellas, el IF encuentra otras rarezas poblacionales.
- **Qué conserva D1**: 37 de las 40 alertas del piso por anomalía del IF (el componente con mejor precision), 21 de las 60 del umbral del día y 1 de las 11 por arrastre.
- **D4** saca las alertas por arrastre (11 en DEV, 7 FP en la muestra), pero no alcanza el umbral de FP. Es una mejora menor y toca un parámetro de negocio.
- **D5** corrige la dependencia de la plataforma sin cambiar ninguna alerta ni el frío.
- **Reproducibilidad:** el procedimiento de Fase4, con la entrada exacta del 16/11 y el país constante, reproduce el IF vigente con Δ 0, y el control da las mismas alertas que el vigente.

## Entrega 2 de la segunda ronda: diseño (fijado antes de generar fichas)

Universo: días DEV post-corte que no están en la ronda 1 ni en la entrega 1.

| bloque | regla | n |
|---|---|---|
| E. Alertas de variantes sin etiqueta | todas las alertas de D1b (17) y D3 (8) que no tienen etiqueta (D1, D2, D4 y D5 no tienen alertas fuera de lo etiquetado) | 25 |
| F. Pooling por prototipo | los 35 de mayor score sin etiqueta de cada ranking propio: `hibrido_decay` de D2, `hibrido_decay` de D3 y el ratio de D1b (máx. de lecturas/p90 y borrados/p90, con ≥ 100 operaciones y ≥ 5 días de historia); como máximo 8 por usuario y por lista; unión con E | hasta ~100 |
| G. Relleno | si E ∪ F da menos de 100: al azar entre el resto, estratificado por nivel del vigente | hasta 100 |

- Semilla `20261208`; identificadores `S001`… barajados; misma máscara `Uxx`.
- Sin repetidos de rondas anteriores.
- Mismo paquete ciego que la entrega 1 (`f_paquete_ciego.py --entrega 2`), en `G:\Analista\segunda_ronda\entrega_2\`.
- Clave sellada: `data/sandbox/20261207/f2/clave_f2.csv`.
- **Uso:** confirmar D1 y D1b fuera de la ronda 1 y medir la precision@K de los rankings de las propuestas. No se elige ningún parámetro con estas etiquetas.


## Ronda 2: confirmación (07/12, `docs/mejora_matriz_20261207/`)

Planillas congeladas (d8bb6c9, 635269b) y cruzadas. Con la unión de las dos rondas (962 casos, 20 positivos; `scripts/revision/g_palancas.py`, `reports/revision_modelos/g/palancas_variantes.csv`):

| variante | R2 TP / FP / FN | unión TP / FP / FN | unión precision (Wilson) | unión recall (pond.) | criterio 5 |
|---|---|---|---|---|---|
| vigente | 0 / 6 / 6 | 11 / 100 / 9 | 0,099 (0,056–0,169) | 0,550 (0,211) | — |
| **D1** | 0 / 1 / 6 | 11 / 48 / 9 | **0,186** (0,107–0,304) | 0,550 (0,211) | **pasa** |
| D1b ⚠ | 1 / 25 / 5 | 13 / 76 / 7 | 0,146 | 0,650 (0,250) | pasa; 25 FP en R2 |
| D1 + D4 | 0 / 0 / 6 | 11 / 47 / 9 | 0,190 | 0,550 (0,211) | pasa |
| D2' (preregistro nuevo) | 0 / 6 / 6 | 10 / 69 / 10 | 0,127 | 0,500 (0,192) | **no pasa** |

**D1 se confirma** con la ronda 2 ciega: no pierde TP y saca 5 de los 6 FP nuevos. No mejora el recall: los 6 positivos nuevos no eran alertas del vigente (5 son compartición pública). Detalle en `docs/mejora_matriz_20261207/05_palancas.md` y `06_recomendaciones.md`.
