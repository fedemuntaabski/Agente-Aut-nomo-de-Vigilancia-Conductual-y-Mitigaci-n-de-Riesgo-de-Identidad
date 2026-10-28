# Métricas del sistema — documento vivo

**Se actualiza al cierre de cada `/goal`** (regla dura del plan). Cada cifra con su fuente; [V] verificado, [I] inferido. Juicio: 🟢 bueno, 🟡 aceptable / con salvedades, 🔴 malo. Las cifras con **datos construidos** (S1 armado con cuentas reales intercambiadas; S2/S3 inyectados) se marcan como tales: por decisión del autor (28/10) dejan de ser métricas válidas y se reemplazan en el tercer `/goal` (`34_plan_goal_3.md`, G1).

Última actualización: **2026-10-28, cierre del segundo `/goal`** (rama `analysis/limitaciones-2`).

## 1. Detección (lo que importa)

| métrica | dato | valor actual (producción v1) | con flags propuestos | juicio | fuente | qué haría falta para mejorar |
|---|---|---|---|---|---|---|
| Falsos positivos (FPR ≥ alto) en días reales | CLUE DEV, 6.127 días limpios de 62 usuarios | 5,57 % | Markov: 4,42 %; + umbral móvil: 4,08 % | 🟡 en el orden del objetivo 5 %, pero en un solo dataset y en DEV | `16_`, `29_` [V] | validar en LANL 2017 (días ≥ 15 en este `/goal`, 31-90 en el próximo); prender el umbral móvil |
| FPR en HOLDOUT de CLUE | 4 % negativos HOLDOUT, 5 % población test; crítico ~0 % | — | — | 🟢 | CLAUDE.md "Estado final" [V] | — |
| Umbral móvil con novedad, host Windows | LANL 2017, días 15-17 (descarga parcial) | — | 7,76 % para 5 %; 1,50 % para 1 % | ⚪ no concluyente (faltan días 11-13; fines de semana en la ventana) | `31_` [V] | 90 días sin huecos; ventana por días hábiles |
| Umbral móvil: FPR observada vs pedida, sin etiquetas | LANL 2015 HOLDOUT (red real) | — | 4,61-4,64 % para 5 %; 0,99-1,02 % para 1 % | 🟢 calibra solo, en datos nuevos | `23_` [V] | confirmar en LANL 2017 (host Windows) |
| Detección de credenciales robadas (red team humano real) | LANL 2015 HOLDOUT U, 45 usuarios atacados | ISO ROC-AUC 0,807; recall 0,17 con FPR 5 % | rareza de destino: AUC 0,783, recall **0,47** con FPR 5 %; OR con umbral móvil: recall 0,38, 43/45 atacados alertados | 🟡 ISO ordena bien pero alerta poco; la novedad de destino es la señal útil | `18b_` [V] | sumar la novedad de destino al nivel (hoy solo informativa, P-24); medir en host Windows |
| Markov contra credenciales robadas | LANL 2015 HOLDOUT | — | ROC-AUC 0,606 (por debajo de ISO) | 🔴 no detecta este ataque | `18b_` [V] | no usarlo como detector general: es para sustitución de cuenta |
| Novedad de proceso sobre rareza de destino | LANL 2015 T DEV | — | +0,017 [−0,013; 0,051] | 🔴 no aporta | `28_` [V] | — (descartar en ese dominio) |
| Sustitución de cuenta (**construido**: días reales de otra cuenta) | CLUE DEV, S1 disímil / similar | 0,11 / 0,12 | Markov: 0,59 / 0,36 | 🔴 v1 / 🟡 flag; **dato construido**, deja de valer | `16_` [V] | reemplazar por un caso real (`34_` G1) |
| LSTM sin país | CLUE | ROC-AUC 0,52-0,63; permutar la secuencia no cambia nada (Spearman 0,989) | reemplazado por Markov con el flag | 🔴 | CLAUDE.md, `22_` [V] | prender el flag Markov |
| S2 exfiltración / S3 fuera de horario (**inyectados**) | CLUE DEV | S2 k5 0,25; S3 0,29 | Markov: 0,12; 0,61 | ⚪ no válidas | `16_`, `30_` [V] | eliminarlas como métrica (`34_` G1) |

**Lectura de una línea:** con datos reales, el sistema mantiene la FPR cerca del 5 % y el umbral móvil la calibra solo, pero **detecta poco**: la mejor señal medida contra ataques reales (novedad de destino, recall 0,47 con FPR 5 %) todavía no decide el nivel.

### 1.1 Matriz de confusión, precision, recall y F1 (solo donde hay etiquetas reales)

Solo LANL 2015 tiene ataques reales etiquetados (red team humano). CLUE y LANL 2017 no tienen ataques: ahí solo hay **especificidad / FPR**, no precision ni F1. Unidad: usuario-día. LANL 2015 HOLDOUT U (pasada única): 254.632 usuario-días con umbral, **77 positivos (prevalencia 0,030 %)**, 45 usuarios atacados. Detector: OR (ISO + Markov + rareza de destino) con umbral por cuantil móvil. TP/FP/FN/TN **derivados** de la recall y la FPR medidas (`data/sandbox/20261028/lanl/resultados_U_HOLDOUT.json`) [I: cálculo sobre cifras V, redondeado].

| objetivo de FPR | TP | FN | FP | TN | precision | recall | F1 | especificidad | juicio |
|---|---|---|---|---|---|---|---|---|---|
| 5 % | 29 | 48 | 11.735 | 242.820 | 0,0025 | 0,377 | 0,005 | 0,954 | 🔴 precision |
| 1 % | 14 | 63 | 2.596 | 251.959 | 0,0054 | 0,182 | 0,010 | 0,990 | 🔴 precision |

Contexto: rareza de destino sola, PR-AUC 0,0205 (**69 veces la prevalencia**) y recall 0,47 con FPR 5 %.

**Lectura.** Con un ataque cada ~3.300 usuario-días, incluso un detector bueno da precision baja por día: ~1 de cada 400 alertas es un ataque. Por eso precision y F1 por usuario-día no sirven solas para juzgar al sistema; hay que mirarlas junto a:
- la **prevalencia** (siempre al lado);
- la **detección por usuario**: 43 de 45 usuarios atacados reciben al menos una alerta (`18b_` §3);
- la **carga de alertas por analista y día**: FP / días, a calcular en el tercer `/goal`.

**Qué haría falta para mejorar:** subir la precision sin perder recall, por ejemplo con alertas por usuario agregadas en la semana o con más de un detector de acuerdo, y reportar **precision@k** (de las k alertas más altas del día, cuántas son ataque). El tercer `/goal` calcula la matriz exacta desde los scores, no derivada, por día y por usuario (`34_` H1).

## 2. Funcionamiento y calidad

| métrica | valor | juicio | fuente | qué haría falta |
|---|---|---|---|---|
| Latencia `POST /eventos`, local (RNF-01) | p95 14,9 ms | 🟢 | CLAUDE.md [V] | — |
| Latencia `POST /eventos`, nube (EC2 + Upstash + Supabase) | p95 3.110 ms (meta 500 ms) | 🔴 | `mediciones_aws_20261018.md` [V] | acercar la API a Redis/Postgres o reducir los ~20 viajes por evento |
| Costo del flag Markov | 31-35 ms/evento como v1; +2,7 MB con 1.000 uids | 🟢 | `33_` [V] | — |
| Regresión offline vs online | 6 discrepancias conocidas (cobertura parcial y convergencia), idénticas desde el 23/10 | 🟡 estable, no en verde | `33_` §3 [V] | resolver las 6 de raíz |
| Tests API | 518 passed, 4 skipped | 🟢 | `33_` §3 [V] | — |
| Cobertura de tests | API 94,76 % / agente 90,20 % (líneas) | 🟢 | CLAUDE.md [V] | frontend sin tests (RF-26) |
| Demo PEP (alto / crítico) | evento 15 / 44, ciclo cerrado | 🟢 | `33_` §3 [V] | — |

## 3. Historial de actualizaciones

| fecha | `/goal` | cambio principal en las métricas |
|---|---|---|
| 2026-10-28 | primero (`analysis/metricas-reales`) | Markov detrás de flag (S1 0,11 → 0,59), LANL 2015 con red team real, umbral móvil validado |
| 2026-10-28 | segundo (`analysis/limitaciones-2`) | umbral móvil y novedad en la API (informativos); novedad de proceso descartada; precision/recall/F1 derivados en LANL 2015; LANL 2017 parcial (días 1-10 y 14-17), primera medición no concluyente (`31_`) |
