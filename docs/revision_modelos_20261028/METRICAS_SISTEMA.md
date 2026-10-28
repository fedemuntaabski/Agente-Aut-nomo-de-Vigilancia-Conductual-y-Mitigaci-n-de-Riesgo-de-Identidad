# Métricas del sistema — documento vivo

**Se actualiza al cierre de cada `/goal`** (regla dura del plan). Cada cifra con su fuente; [V] verificado, [I] inferido. Juicio: 🟢 bueno, 🟡 aceptable / con salvedades, 🔴 malo. Las cifras con **datos construidos** (S1 armado con cuentas reales intercambiadas; S2/S3 inyectados) se marcan como tales: por decisión del autor (28/10) dejan de ser métricas válidas y se reemplazan en el tercer `/goal` (`34_plan_goal_3.md`, G1).

Última actualización: **2026-10-28, cierre del segundo `/goal`** (rama `analysis/limitaciones-2`).

## 1. Detección (lo que importa)

| métrica | dato | valor actual (producción v1) | con flags propuestos | juicio | fuente | qué haría falta para mejorar |
|---|---|---|---|---|---|---|
| Falsos positivos (FPR ≥ alto) en días reales | CLUE DEV, 6.127 días limpios de 62 usuarios | 5,57 % | Markov: 4,42 %; + umbral móvil: 4,08 % | 🟡 en el orden del objetivo 5 %, pero en un solo dataset y en DEV | `16_`, `29_` [V] | validar en LANL 2017 (días 31-90); prender el umbral móvil. Carga: 0,81 alertas/día con ~15 usuarios activos (`36_` §5) |
| FPR en HOLDOUT de CLUE | 4 % negativos HOLDOUT, 5 % población test; crítico ~0 % | — | — | 🟢 | CLAUDE.md "Estado final" [V] | — |
| Umbral móvil con novedad, host Windows | LANL 2017, días 15-17 (descarga parcial) | — | 7,76 % para 5 %; 1,50 % para 1 % | ⚪ no concluyente (faltan días 11-13; fines de semana en la ventana) | `31_` [V] | 90 días sin huecos; ventana por días hábiles |
| Umbral móvil: FPR observada vs pedida, sin etiquetas | LANL 2015 HOLDOUT (red real) | — | 4,61-4,64 % para 5 %; 0,99-1,02 % para 1 % | 🟢 calibra solo, en datos nuevos | `23_` [V] | confirmar en LANL 2017 (host Windows) |
| Detección de credenciales robadas (red team humano real) | LANL 2015 HOLDOUT U, 45 usuarios atacados | ISO ROC-AUC 0,807; recall 0,17 con FPR 5 % | rareza de destino: AUC 0,783, recall **0,47** con FPR 5 %; OR con umbral móvil: recall 0,38, 43/45 atacados alertados | 🟡 ISO ordena bien pero alerta poco; la novedad de destino es la señal útil | `18b_` [V] | sumar la novedad de destino al nivel (hoy solo informativa, P-24); medir en host Windows |
| Novedad de destino al nivel (`SCORING_DETECTOR_NOVEDAD=nivel`), regla exacta de la API | LANL 2015 DEV (referencia, ya mirado) | — | recall 0,40 [0,29; 0,50], FPR observada 2,2 % (pedida 5 %), precision 0,006 | 🟡 detrás de flag; en CLUE no actúa (sin `ip_remota`) | `38_` [V] | medir en LANL 2017 31-90; decidir default (autor) |
| Markov contra credenciales robadas | LANL 2015 HOLDOUT | — | ROC-AUC 0,606 (por debajo de ISO) | 🔴 no detecta este ataque | `18b_` [V] | no usarlo como detector general: es para sustitución de cuenta |
| Novedad de proceso sobre rareza de destino | LANL 2015 T DEV | — | +0,017 [−0,013; 0,051] | 🔴 no aporta | `28_` [V] | — (descartar en ese dominio) |
| Gate de promoción solo con datos reales (`SCORING_GATE=solo_real`) | CLUE DEV, 6.127 días reales, 61 semanas | — | v1 FPR 5,57 %, p90 semanal 9,78 %; v2 y `g6_comp` rechazados (estabilidad) | 🟡 implementado detrás de flag; default lo decide el autor | `36_` §4 [V] | correr con un candidato nuevo (H4) |
| Sustitución de cuenta (**construido**: días reales de otra cuenta) | CLUE DEV, S1 disímil / similar | 0,11 / 0,12 | Markov: 0,59 / 0,36 | 🔴 v1 / 🟡 flag; **dato construido**, deja de valer | `16_` [V] | reemplazar por un caso real (`34_` G1) |
| LSTM sin país | CLUE | ROC-AUC 0,52-0,63; permutar la secuencia no cambia nada (Spearman 0,989) | reemplazado por Markov con el flag | 🔴 | CLAUDE.md, `22_` [V] | prender el flag Markov |
| S2 exfiltración / S3 fuera de horario (**inyectados**) | CLUE DEV | S2 k5 0,25; S3 0,29 | Markov: 0,12; 0,61 | ⚪ no válidas | `16_`, `30_` [V] | eliminarlas como métrica (`34_` G1) |

**Lectura de una línea:** con datos reales, el sistema mantiene la FPR cerca del 5 % y el umbral móvil la calibra solo, pero **detecta poco**: la mejor señal medida contra ataques reales (novedad de destino, recall 0,47 con FPR 5 %) todavía no decide el nivel.

### 1.1 Matriz de confusión, precision, recall y F1 (solo donde hay etiquetas reales)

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
| 2026-10-28 | tercero, parcial (`analysis/datos-reales`) | matriz exacta LANL 2015 (por día, por usuario, precision@k, alertas/día); gate `solo_real` detrás de flag |
