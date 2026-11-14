# Métricas del sistema — documento vivo

**Se actualiza al cierre de cada `/goal`** (regla dura del plan). Cada cifra con su fuente; [V] verificado, [I] inferido. Juicio: 🟢 bueno, 🟡 aceptable / con salvedades, 🔴 malo. **Solo datos reales** (decisión del autor, 28-29/10): las métricas con escenarios construidos (S1-S7) se retiraron y su código se borró (`36_` §6).

Última actualización: **2026-11-13, etiquetado ciego de CLUE DEV** (rama `analysis/etiquetado-clue`, `77_`; cifras provisionales en §1.0b). Estado de modelos sin cambios desde el noveno `/goal` (2026-10-31, `73_`). Default de código: **ISO + novedad de recurso**, sin Markov ni LSTM (`SCORING_TERCER_MODELO=markov` o `lstm` para volver); EC2 en ISO + novedad desde el 2026-11-08 (release 20261108-175917-5c36b9d). Veredictos: `57_`, `54_`; por modelo: `48_`.

## 1. Ruido, carga y estabilidad (sin recall medible)

| métrica | dato | v1 (LSTM) | Markov (producción local desde 29/10) / otros flags | juicio | fuente | qué haría falta para mejorar |
|---|---|---|---|---|---|---|
| Falsos positivos (FPR ≥ alto) en días reales, puntuado como la API | CLUE DEV, 6.132 días de 63 usuarios, 61 semanas | 5,59 %; p90 semanal 10,09 % | Markov 4,48 %; p90 semanal 7,26 % (con el congelamiento corregido; antes 11,29 %) | 🟢 Markov por debajo del 5 % y más estable | `36_` §6, `43_` [V] | confirmar en LANL 2017 (host) y en más días; la carga es 0,81 alertas/día con ~15 usuarios activos (`36_` §5) |
| FPR en HOLDOUT de CLUE | 4 % negativos HOLDOUT, 5 % población test; crítico ~0 % | — | — | 🟢 | CLAUDE.md "Estado final" [V] | — |
| Umbral móvil con novedad + ISO-host, host Windows | LANL 2017 días 31-90 (pasada única, 465.605 usuario-días, 12.049 usuarios, sin huecos) | — | FPR 3,73 % para 5 % (conservador); **0,71 % para 1 %**; 9 de 9 semanas estables; 57 alertas/día con α 1 % | 🟢 estable en datos nuevos; 🟡 a 5 % alerta de menos | `37_` [V] | repartir α por detector según su FPR en DEV en lugar de α/3 |
| Novedad de destino al nivel (`SCORING_DETECTOR_NOVEDAD=nivel`), regla exacta de la API | LANL 2017 días 31-90 | — | FPR 2,18 %, 172 alertas/día | 🟡 estable en host; en CLUE actúa con `params.path`, no con `ip_remota` (`50_`) | `38_` [V] | decidir el default para el agente de host (autor), con tope de alertas por analista |
| Gate de promoción RF-21 (único criterio desde el 29/10) | CLUE DEV, días reales | vigente contra sí mismo: promueve (FPR 5,59 %, p90 10,09 %) | **candidato real promovido en sandbox (30/10)**, camino Markov: FPR 4,64 % contra 4,76 %, p90 7,81 % contra 7,69 % (59 de 63 usuarios DEV) | 🟢 funciona de punta a punta; 🟡 no inferioridad, no prueba mejor detección | `39_` [V] | decisión del autor de pasar el candidato a producción; avisar si faltan usuarios del manifest |
| Arranque en frío (FPR ≥ alto, primeros 3 días) | CLUE, 130 usuarios nuevos, 210 días | — | hoy (ISO crudo) 11,43 % [7,25; 15,91]; `calibrar(iso)` 0 %; Markov poblacional 2,86 % | 🟡 calibrar baja mucho, sin saber si ciega; 🔴 Markov poblacional descartado | `44_` [V] | decisión del autor sobre calibrar; etiquetas para saber si ciega |
| Sorpresa contra la población en usuarios nuevos | LANL 2017 días 16-30, 710 usuarios, 1.235 días (exploratorio) | — | 15,06 % para 5 % pedido | 🔴 inestable | `46_` [V] | — (descartada) |
| Markov personal sobre procesos, host | LANL 2017 días 16-30, 91.396 usuario-días (exploratorio) | — | FPR 1,91 % para 5 % nominal; 116 alertas/día | 🟡 conservador; sin etiquetas | `46_` [V] | etiquetas reales en host |
| LSTM sin país | CLUE | ROC-AUC 0,52-0,63; permutar la secuencia no cambia nada (Spearman 0,989) | reemplazado por Markov con el flag | 🔴 | CLAUDE.md, `22_` [V] | prender el flag Markov |

**Lectura de una línea:** con datos reales, el sistema mantiene la FPR cerca del 5 % y el umbral móvil la calibra solo. **La detección no está medida en ningún dato propio:** con LANL 2015 fuera (P-80) no hay recall, solo FPR, carga, oscilación y cobertura. La única cifra confirmatoria es GUIDE_Test, que confirma el mecanismo de acumular por cuenta en otro producto (§1.4).

### 1.0 Noveno `/goal`: estado vigente (`73_`)

| medida | antes | ahora | juicio | fuente |
|---|---|---|---|---|
| FPR ≥ alto, CLUE DEV / p90 | 5,37 % / 8,08 % | **2,66 % / 4,95 %** | 🟢 ruido; sin saber si ciega | `66_` [V] |
| Días con algún evento ≥ alto / al cierre, 51 usuarios | 14,04 % / 4,95 % | **2,66 % / 1,29 %** | 🟢 oscilación resuelta en CLUE | `66_` [V] |
| Frío, 130 usuarios | 11,43 % | 11,43 % | 🟡 sin cambios | `66_` [V] |
| Gate RF-21 | no veía la novedad | evalúa el default; candidato 2,95 % contra 2,66 %, promueve | 🟢 | `67_` [V] |
| Cola, GUIDE Train, PR-AUC | 0,2337 base | 0,4703, 7 días | 🟡 exploratorio; flag apagado | `68_` [V] |
| Cola, CLUE DEV, ≥ 2 clases | 0,385 alertas/día | 0,184 cuentas/día, 7 cuentas | 🟡 poco volumen, CV 1,76 | `68_` [V] |
| Popularidad, FPR a α 5 % | N1 1,24 % y 3,40 % | N3 1,17 % y 2,48 % | 🔴 no pasa | `69_` [V] |
| Padre→hijo, LANL 2017 1-30 | — | FPR 3,55 %, 2 de 4 semanas estables | 🔴 informativa | `70_` [V] |
| ISO de CLUE en host contra ISO host | — | **53,66 % contra 4,13 %**, Spearman −0,15 | 🔴 **limitación grave** | `71_` [V] |
| Novedad regla API, LANL 2017 31-90, reuso declarado | — | 3,51 % y 0,63 %, con deriva hacia arriba | 🟡 no es el default en host | `72_` [V] |

### 1.0b Etiquetado ciego de CLUE DEV (`77_`). **Provisional: etiquetas de Claude, sin confirmar por un analista**

Juicio de triage ("¿un analista abriría el caso?") sobre 403 usuario-días: las 163 alertas del default y 240 días sin alerta muestreados con peso. No es verdad de ataque ni cifra de detección.

| medida | dato | valor | juicio | fuente |
|---|---|---|---|---|
| Precisión de alertas frente al juicio de revisión | 163 alertas, 30 usuarios | **14 de 162 = 8,6 %** (IC 3,9 a 15,0, bootstrap por usuario) | 🔴 9 de cada 10 alertas son rutina para un revisor | `77_`, `etiquetado/cruce.md` [V] |
| … origen ISO / solo novedad | 105 / 58 alertas | 13,5 % / **0 de 58** | 🔴 la novedad al nivel no aportó ningún día revisable | ídem [V] |
| Días sin alerta que merecían revisión | 240 de 5.969, ponderado | 3 casos → 1,05 % (IC 0 a 3,8), unos 63 días (0 a 227) | 🟡 existen; la cantidad no se puede afirmar | ídem [V] |
| Consistencia propia del etiquetador | 40 casos reetiquetados | veredicto 40 de 40; categoría kappa 0,91 | 🟡 un solo positivo en la muestra | `76b_` [V] |

Para mejorar: que un analista confirme la planilla (`78_`); un segundo revisor sin ver la etiqueta para medir acuerdo real.

### 1.1 Matriz de confusión, precision, recall y F1

**No hay.** Requiere etiquetas de ataque en datos del dominio. CLUE y LANL 2017 no tienen ataques; LANL 2015 se retiró (P-80). Sin precision ni F1. El historial está en §4.

### 1.2 Vista por modelo (quinto `/goal`, `48_`; actualización del sexto abajo)

Toda alerta de CLUE cuenta como falso positivo: FPR y solapamiento no dicen quién detecta mejor. LANL 2017 días 1-30 es **exploratorio**.

| detector | FPR ≥ alto solo (CLUE) | alertas exclusivas (CLUE) | % en top 5 usuarios | orden: Spearman con permutado | juicio | recomendación |
|---|---|---|---|---|---|---|
| ISO | 15,17 % | 745 | 59,9 % | no aplica | 🟡 ordena sobre el azar; alerta poco | mantener |
| LSTM | 10,01 % | 423 | 68,2 % | 0,989 (`04_`) | 🔴 marca a la persona, no al día | retirar del default |
| Markov | 3,10 % | 123 | 27,4 % | 0,30 (CLUE), 0,00 (LANL 2017) | 🟡 usa el orden; sin evidencia admisible de detección | mantener, sin afirmar detección |
| Novedad de destino | **actúa** con `params.path` (corregido, `50_`) | — | — | no aplica | 🟡 FPR en host y CLUE; sin cifra de detección propia | prender para host, con tope |

Combinados en CLUE: v1 5,59 % (p90 10,09 %), producción local 4,47 % (p90 7,26 %; 4,48 % en `43_`). Los "solo" no están calibrados para operar solos. Alertas casi disjuntas (Jaccard ≤ 0,12).

**FPR evento a evento (E.1, 43 usuarios chicos, `48_` §5.1):** 6,21 % al cierre del día, **14,63 % de días con algún evento ≥ alto** 🔴: es lo que ve el agente. Zona horaria Viena: cambia 2,48 % de los días, FPR igual 🟢.

### 1.3 Tres detectores (sexto `/goal`, `50_`, `52_`, `54_`). Exploratorio

| medida | ISO + Markov | + novedad N1, α 5 % | fuente |
|---|---|---|---|
| CLUE DEV, FPR ≥ alto / p90 | 4,47 % / 7,26 % | **5,37 % / 8,08 %** con el servicio real corregido; 5,46 % offline; 7,08 % antes del arreglo (techo v1 5,59 % / 10,09 %) | `59_` |
| LANL 2017 días 1-30, N1 sola | — | 2,43 % destino, 3,42 % proceso, 3,40 % ambos | `50_` |
| Días con algún evento ≥ alto / al cierre, 43 usuarios chicos, `params` reales | 15,17 % / 6,66 % | 15,48 % / 6,71 % 🔴 | `52_` |

E.1 con `params` reales corrige 14,63 % y 6,21 % [I: deduplicación]. La oscilación viene del piso Markov (177 de 189 días transitorios).

### 1.4 Cierre de modelos (séptimo `/goal`, `57_`)

| medida | base | resultado | estado | fuente |
|---|---|---|---|---|
| **GUIDE_Test, detectores distintos por cuenta contra última alerta, PR-AUC** | 0,239 | **0,493**, diferencia +0,254 [+0,038; +0,382] | **confirmatorio**, otro producto | `60_` |
| GUIDE_Test, suma decaída, secundaria | 0,239 | 0,399, diferencia +0,161 [+0,022; +0,273] | no decidía | `60_` |
| Días con algún evento ≥ alto / al cierre, 51 usuarios, mínimo 50 real | — | **14,04 % / 4,95 %** 🔴 | exploratorio | `59_` |
| O4, Markov sin piso, misma muestra | 14,04 % / 4,95 % | **4,70 % / 2,12 %**, flag apagado | exploratorio | `58_`, `59_` |
| Novedad decaída en CLUE DEV, α 5 % / 1 % | techo 5,59 % | 5,68 % / 4,79 %; flag apagado | exploratorio | `61_` |
| O4 en todo CLUE DEV, ISO + Markov, FPR / p90 | 4,47 % / 7,26 % | 2,04 % / 4,35 % | exploratorio | `63_` |
| O4 en todo CLUE DEV, + novedad, FPR / p90 | 5,37 % / 8,08 % | **2,98 % / 4,85 %**, flag apagado; techo 5,59 % / 10,09 % | exploratorio | `63_` |
| Replay real completo contra simulación F2a | 462.024 eventos | **0 diferencias**; 14,04 % / 4,95 % y 4,70 % / 2,12 % reproducidos, con el cuantil tomado de F2a | comprobación | `63_` |
| FPR que ve el gate RF-21 contra la del default | 4,47 % | 5,37 %: el gate no evalúa la novedad | abierto, decide el autor | `63_` |

## 2. Funcionamiento y calidad

| métrica | valor | juicio | fuente | qué haría falta |
|---|---|---|---|---|
| Latencia `POST /eventos`, local (RNF-01) | p95 14,9 ms | 🟢 | CLAUDE.md [V] | — |
| Latencia `POST /eventos`, nube (EC2 + Upstash + Supabase) | p95 3.110 ms (meta 500 ms) | 🔴 | `mediciones_aws_20261018.md` [V] | con `SCORING_CONFIG_CACHE_SEG` (flag): 16 → 11 viajes a Redis por evento, ≈ −620 ms estimados (`42_`); acercar la API a los datos |
| Demo de punta a punta en la nube (agente Windows → EC2 → agente), 08/11 | ~3-4 s por evento; evento crítico ~6-8 s (correo Gemini + SMTP dentro del request); desde lanzar el ataque: crítico en 33,8-40,3 s y acción `terminar_y_denegar` confirmada en 46,3-49,1 s (3/3 ensayos OK) | 🟡 alcanza para la demo; la latencia de nube sigue siendo la de arriba | `demo/ensayos.md` [V] | sacar la notificación del request (hoy suma ~3 s al evento que dispara la acción) |
| Costo del flag Markov | 31-35 ms/evento como v1; +2,7 MB con 1.000 uids | 🟢 | `33_` [V] | — |
| Regresión offline vs online | convergencia en verde (diff 0,31; antes 16,5); 6 fechas de cobertura parcial por oráculo desactualizado (online = offline sin duplicados, exacto); 30/10: las 6 fechas idénticas valor por valor a las del 29/10, diff 0,31 (camino v1), también tras el séptimo `/goal` | 🟡 el sistema coincide; falta regenerar el oráculo (Fase6) | `41_` [V] | próximo reentrenamiento, o cambiar el oráculo a `puntuar.py` (autor) |
| Reentrenamiento automático (RF-20) de punta a punta | terminó el 30/10 en sandbox: 2 h 30 (pipeline 1 h 57, gate 32 min), tras 4 intentos fallidos el 29/10 | 🟢 | `39_` [V] | ejercitarlo con Postgres para registrar `metricas_modelo` |
| Tests API / agente | 547 / 200 passed | 🟢 | re-verificados al cierre del noveno `/goal` (`73_`) [V] | — |
| Cobertura de tests | API 94,76 % / agente 90,20 % (líneas) | 🟢 | CLAUDE.md [V] | frontend sin tests (RF-26) |
| Demo PEP (alto / crítico) | evento 15 / 44, ciclo cerrado; idéntica con el Markov (re-verificada al cierre del séptimo `/goal`, en `lstm` y default) | 🟢 | `34b_`, `data/sandbox/20261030/cierre/demo.txt` [V] | la demo no ejercita el Markov (un solo día) |
| Blend del baseline personal | +11,7 puntos de score; FPR post-corte 7,4 % con / 8,6 % sin (43 usuarios chicos) | 🟡 no aporta de forma consistente | `40_` [V] | medir los 20 usuarios grandes; decidir `W_PERSONAL_MAX` (autor) |

## 3. Historial de actualizaciones

| fecha | `/goal` | cambio principal en las métricas |
|---|---|---|
| 2026-10-28 | primero (`analysis/metricas-reales`) | Markov detrás de flag (S1 0,11 → 0,59), LANL 2015 con red team real, umbral móvil validado |
| 2026-10-28 | segundo (`analysis/limitaciones-2`) | umbral móvil y novedad en la API (informativos); novedad de proceso descartada; precision/recall/F1 derivados en LANL 2015; LANL 2017 parcial (días 1-10 y 14-17), primera medición no concluyente (`31_`) |
| 2026-10-29 | tercero (`analysis/datos-reales`) | solo datos reales (S1-S7 borrados); gate único real; Markov corregido (11,3 % → 4,5 %) y prendido en producción local; regresión: convergencia en verde; RLS 011 aplicada; 2 bugs de RF-20 corregidos (H4) |
| 2026-10-30 | cuarto (`analysis/datos-reales`) | primera promoción de punta a punta en sandbox (RF-20/21); Markov poblacional y reparto de α descartados; calibrar ISO en frío queda para decidir; Markov sobre procesos medido en host |
| 2026-10-30 | quinto (`analysis/datos-reales`) | revisión por modelo (`48_`): ISO de producción medido contra ataque real; LSTM marca a la persona; Markov pasa la prueba de orden, sin evidencia de detección; FPR evento a evento 14,63 % contra 6,21 % al cierre del día; novedad decaída exploratoria |
| 2026-10-31 | sexto (`analysis/datos-reales`) | default sin LSTM, con novedad de recurso: recall LANL 2015 DEV 0,12 → 0,35 a igual carga, FPR CLUE 5,46 %; oscilación atribuida al piso Markov |
| 2026-10-31 | séptimo (`analysis/datos-reales`) | GUIDE_Test confirma la acumulación por cuenta en otro producto; novedad corregida en la API (7,08 % → 5,37 %); O4 baja la oscilación a 4,70 % detrás de flag; modelos cerrados |
| 2026-10-31 | octavo (`analysis/datos-reales`) | replay real completo sin diferencias con F2a; O4 + novedad 2,98 % en todo CLUE DEV; gate RF-21 no ve la novedad |

| 2026-10-31 | noveno (`analysis/datos-reales`) | LANL 2015 retirado; default sin Markov: oscilación 14,04 % → 2,66 %; gate completo; cola por cuenta detrás de flag; ISO de CLUE no sirve en host |
| 2026-11-13 | etiquetado (`analysis/etiquetado-clue`) | primeras etiquetas propias, de triage y provisionales: 14 de 162 alertas merecían revisión; 0 de 58 en las de solo novedad; 3 de 240 días sin alerta la merecían (§1.0b) |

## 4. Historial retirado: LANL 2015

**No son métricas.** Decisión del autor (P-80, 31/10): una sola intrusión simulada, casi toda desde C17693, según [Larroche 2026](https://arxiv.org/abs/2607.29390). Como S1-S7: quedan como historial, no se citan como evidencia y no sostienen ninguna decisión. Caen "triplica el recall", "mejor señal real" como cifra, "0 aciertos de Markov" y el costo de recall de O4, que pasa a **no medible**.

### Filas retiradas de §1, §1.2, §1.3 y §1.4

| métrica | dato | v1 (LSTM) | Markov / otros | juicio | fuente | qué haría falta |
|---|---|---|---|---|---|---|
| Umbral móvil: FPR observada vs pedida, sin etiquetas | LANL 2015 HOLDOUT (red real) | — | 4,61-4,64 % para 5 %; 0,99-1,02 % para 1 % | 🟢 calibra solo, en datos nuevos | `23_` [V] | confirmar en LANL 2017 (host Windows) |
| Detección de credenciales robadas (red team humano real) | LANL 2015 HOLDOUT U, 45 usuarios atacados | ISO ROC-AUC 0,807; recall 0,17 con FPR 5 % | rareza de destino: AUC 0,783, recall **0,47** con FPR 5 %; OR con umbral móvil: recall 0,38, 43/45 atacados alertados | 🟡 ISO ordena bien pero alerta poco; la novedad de destino es la señal útil | `18b_` [V] | sumar la novedad de destino al nivel (hoy solo informativa, P-24); medir en host Windows |
| Markov contra credenciales robadas | LANL 2015 HOLDOUT | — | ROC-AUC 0,606 (por debajo de ISO) | 🔴 no detecta este ataque | `18b_` [V] | no usarlo como detector general: es para sustitución de cuenta |
| Novedad de proceso sobre rareza de destino | LANL 2015 T DEV | — | +0,017 [−0,013; 0,051] | 🔴 no aporta | `28_` [V] | — (descartar en ese dominio) |
| Novedad de destino al nivel (`SCORING_DETECTOR_NOVEDAD=nivel`), regla exacta de la API | LANL 2015 DEV (referencia) / LANL 2017 31-90 | — | recall 0,40 [0,29; 0,50] con FPR 2,2 % (LANL 2015); FPR 2,18 %, 172 alertas/día (LANL 2017) | 🟡 estable y útil en host; en CLUE actúa con `params.path`, no con `ip_remota` (`50_`) | `38_` [V] | decidir el default para el agente de host (autor), con tope de alertas por analista |

Filas de otras tablas, tal como estaban:

- LANL 2015 DEV, recall T / U, misma carga | 0,116 / 0,108 | **0,348 / 0,313** | `50_`
- LANL 2015 DEV, recall T / U, aditiva | 0,116 / 0,108 | 0,484 / 0,458, con +53 % y +42 % de alertas | `50_`
- O4, proxy por hora LANL 2015 DEV, recall T / U | 0,688 / 0,707 | 0,558 / 0,549; recall/alerta 1,56 → 2,78 y 1,82 → 2,52 | costo declarado | `58_`
- **Alertar distinto, sin modelo nuevo (LANL 2015 DEV, exploratorio, `48_` §4):** con α 1 % y la misma carga, novedad decaída (semivida 3 días) da recall 0,28-0,33 y precision 0,011-0,020, contra 0,16-0,17 y 0,005-0,012 del OR 🟡; la precision sigue 🔴. Acuerdo de 2 detectores: recall ~0,03 🔴.
- Del §1.3: E.1 con `params` reales corrige 14,63 % y 6,21 % [I: deduplicación]. La oscilación viene del piso Markov (177 de 189 días transitorios). Markov en LANL 2015 evento a evento: recall 0,19 con 31,5 % de alertas, peor que azar; al cierre, 0.

### Antiguo §1.1: Matriz de confusión, precision, recall y F1 (solo donde hay etiquetas reales)

Solo LANL 2015 tiene ataques reales etiquetados (red team humano). CLUE y LANL 2017 no tienen ataques: ahí solo hay **especificidad / FPR**, no precision ni F1. LANL 2015 HOLDOUT U: 254.632 usuario-días con umbral, **77 positivos (prevalencia 0,030 %)**, 45 usuarios atacados (prevalencia por usuario 0,43 %). Umbral por cuantil móvil (sin etiquetas). **Matriz exacta** desde los scores guardados (tercer `/goal`, H1: `scripts/lanl/clasificacion_lanl.py`, `36_` §3) [V]; IC 95 % bootstrap por usuario. La versión derivada del segundo `/goal` difería en 3 FP.

| detector | α | TP | FN | FP | TN | precision | recall | F1 | especificidad | alertas/día | juicio |
|---|---|---|---|---|---|---|---|---|---|---|---|
| OR (ISO + Markov + rareza) | 5 % | 29 | 48 | 11.738 | 242.817 | 0,0025 [0,0013; 0,0038] | 0,377 [0,255; 0,507] | 0,005 | 0,954 | 222 | 🔴 precision |
| OR | 1 % | 14 | 63 | 2.587 | 251.968 | 0,0054 | 0,182 | 0,010 | 0,990 | 49 | 🔴 precision |
| rareza de destino sola | 5 % | 34 | 43 | 11.773 | 242.782 | 0,0029 [0,0017; 0,0043] | 0,442 [0,321; 0,553] | 0,006 | 0,954 | 223 | 🔴 precision; mejor recall |
| rareza de destino sola | 1 % | 18 | 59 | 2.478 | 252.077 | 0,0072 | 0,234 [0,139; 0,343] | 0,014 | 0,990 | 47 | 🔴 precision |
| ISO solo | 5 % | 14 | 63 | 12.795 | 241.760 | 0,0011 | 0,182 | 0,002 | 0,950 | 242 | 🔴 |
| Markov solo | 5 % | 0 | 77 | 11.834 | 242.721 | 0 | 0 | 0 | 0,954 | 223 | 🔴 no detecta |

ROC-AUC / PR-AUC (`18b_`, sin recalcular): ISO 0,807 / 0,0011; rareza 0,783 / 0,0205 (**69 veces la prevalencia**); Markov 0,606 / 0,0004.

**Por usuario** (atacado alertado = ≥ 1 alerta en sus días de ataque): rareza α 5 %: 24/45 atacados (0,533 [0,386; 0,673]), pero 5.423 de 10.503 no atacados reciben alguna alerta en ~55 días (especificidad 0,48); α 1 %: 14/45, especificidad 0,84. Los 43/45 de `18b_` §3 cuentan alertas horarias en cualquier momento posterior al ataque (otra unidad).

**precision@k diaria** (55 días, 11 con ataque): rareza p@10 0,018 (0,091 en días con ataque), p@50 0,007; ISO p@10 0,002; Markov 0.

**Lectura.** Con un ataque cada ~3.300 usuario-días, incluso la mejor señal da ~1 ataque cada 350 alertas (α 5 %) o cada 140 (α 1 %), con ~50-220 alertas por día para ~10.500 usuarios. Precision y F1 por usuario-día no sirven solas: siempre junto a la prevalencia, la detección por usuario y la carga.

**Qué haría falta para mejorar:** agregar alertas por usuario en la semana o exigir acuerdo de más de un detector, y medir la novedad de destino como nivel (H3) sobre LANL 2017 31-90.
