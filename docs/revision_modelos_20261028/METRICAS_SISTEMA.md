# Métricas del sistema — documento vivo

**Se actualiza al cierre de cada `/goal`** (regla dura del plan). Cada cifra con su fuente; [V] verificado, [I] inferido. Juicio: 🟢 bueno, 🟡 aceptable / con salvedades, 🔴 malo. **Solo datos reales** (decisión del autor, 28-29/10): las métricas con escenarios construidos (S1-S7) se retiraron y su código se borró (`36_` §6).

Última actualización: **2026-10-30, cierre del cuarto `/goal`** (rama `analysis/datos-reales`). En producción local desde el 29/10: **Markov** (`SCORING_TERCER_MODELO=markov`).

## 1. Detección (lo que importa)

| métrica | dato | v1 (LSTM) | Markov (producción local desde 29/10) / otros flags | juicio | fuente | qué haría falta para mejorar |
|---|---|---|---|---|---|---|
| Falsos positivos (FPR ≥ alto) en días reales, puntuado como la API | CLUE DEV, 6.132 días de 63 usuarios, 61 semanas | 5,59 %; p90 semanal 10,09 % | Markov 4,48 %; p90 semanal 7,26 % (con el congelamiento corregido; antes 11,29 %) | 🟢 Markov por debajo del 5 % y más estable | `36_` §6, `43_` [V] | confirmar en LANL 2017 (host) y en más días; la carga es 0,81 alertas/día con ~15 usuarios activos (`36_` §5) |
| FPR en HOLDOUT de CLUE | 4 % negativos HOLDOUT, 5 % población test; crítico ~0 % | — | — | 🟢 | CLAUDE.md "Estado final" [V] | — |
| Umbral móvil con novedad + ISO-host, host Windows | LANL 2017 días 31-90 (pasada única, 465.605 usuario-días, 12.049 usuarios, sin huecos) | — | FPR 3,73 % para 5 % (conservador); **0,71 % para 1 %**; 9 de 9 semanas estables; 57 alertas/día con α 1 % | 🟢 estable en datos nuevos; 🟡 a 5 % alerta de menos | `37_` [V] | repartir α por detector según su FPR en DEV en lugar de α/3 |
| Umbral móvil: FPR observada vs pedida, sin etiquetas | LANL 2015 HOLDOUT (red real) | — | 4,61-4,64 % para 5 %; 0,99-1,02 % para 1 % | 🟢 calibra solo, en datos nuevos | `23_` [V] | confirmar en LANL 2017 (host Windows) |
| Detección de credenciales robadas (red team humano real) | LANL 2015 HOLDOUT U, 45 usuarios atacados | ISO ROC-AUC 0,807; recall 0,17 con FPR 5 % | rareza de destino: AUC 0,783, recall **0,47** con FPR 5 %; OR con umbral móvil: recall 0,38, 43/45 atacados alertados | 🟡 ISO ordena bien pero alerta poco; la novedad de destino es la señal útil | `18b_` [V] | sumar la novedad de destino al nivel (hoy solo informativa, P-24); medir en host Windows |
| Novedad de destino al nivel (`SCORING_DETECTOR_NOVEDAD=nivel`), regla exacta de la API | LANL 2015 DEV (referencia) / LANL 2017 31-90 | — | recall 0,40 [0,29; 0,50] con FPR 2,2 % (LANL 2015); FPR 2,18 %, 172 alertas/día (LANL 2017) | 🟡 estable y útil en host; en CLUE no actúa (sin `ip_remota`) | `38_` [V] | decidir el default para el agente de host (autor), con tope de alertas por analista |
| Markov contra credenciales robadas | LANL 2015 HOLDOUT | — | ROC-AUC 0,606 (por debajo de ISO) | 🔴 no detecta este ataque | `18b_` [V] | no usarlo como detector general: es para sustitución de cuenta |
| Novedad de proceso sobre rareza de destino | LANL 2015 T DEV | — | +0,017 [−0,013; 0,051] | 🔴 no aporta | `28_` [V] | — (descartar en ese dominio) |
| Gate de promoción RF-21 (único criterio desde el 29/10) | CLUE DEV, días reales | vigente contra sí mismo: promueve (FPR 5,59 %, p90 10,09 %) | **candidato real promovido en sandbox (30/10)**, camino Markov: FPR 4,64 % contra 4,76 %, p90 7,81 % contra 7,69 % (59 de 63 usuarios DEV) | 🟢 funciona de punta a punta; 🟡 no inferioridad, no prueba mejor detección | `39_` [V] | decisión del autor de pasar el candidato a producción; avisar si faltan usuarios del manifest |
| Arranque en frío (FPR ≥ alto, primeros 3 días) | CLUE, 130 usuarios nuevos, 210 días | — | hoy (ISO crudo) 11,43 % [7,25; 15,91]; `calibrar(iso)` 0 %; Markov poblacional 2,86 % | 🟡 calibrar baja mucho, sin saber si ciega; 🔴 Markov poblacional descartado | `44_` [V] | decisión del autor sobre calibrar; etiquetas para saber si ciega |
| Sorpresa contra la población en usuarios nuevos | LANL 2017 días 16-30, 710 usuarios, 1.235 días (exploratorio) | — | 15,06 % para 5 % pedido | 🔴 inestable | `46_` [V] | — (descartada) |
| Markov personal sobre procesos, host | LANL 2017 días 16-30, 91.396 usuario-días (exploratorio) | — | FPR 1,91 % para 5 % nominal; 116 alertas/día | 🟡 conservador; sin etiquetas | `46_` [V] | etiquetas reales en host |
| LSTM sin país | CLUE | ROC-AUC 0,52-0,63; permutar la secuencia no cambia nada (Spearman 0,989) | reemplazado por Markov con el flag | 🔴 | CLAUDE.md, `22_` [V] | prender el flag Markov |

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
| Latencia `POST /eventos`, nube (EC2 + Upstash + Supabase) | p95 3.110 ms (meta 500 ms) | 🔴 | `mediciones_aws_20261018.md` [V] | con `SCORING_CONFIG_CACHE_SEG` (flag): 16 → 11 viajes a Redis por evento, ≈ −620 ms estimados (`42_`); acercar la API a los datos |
| Costo del flag Markov | 31-35 ms/evento como v1; +2,7 MB con 1.000 uids | 🟢 | `33_` [V] | — |
| Regresión offline vs online | convergencia en verde (diff 0,31; antes 16,5); 6 fechas de cobertura parcial por oráculo desactualizado (online = offline sin duplicados, exacto); 30/10: las 6 fechas idénticas valor por valor a las del 29/10, diff 0,31 (camino v1) | 🟡 el sistema coincide; falta regenerar el oráculo (Fase6) | `41_` [V] | próximo reentrenamiento, o cambiar el oráculo a `puntuar.py` (autor) |
| Reentrenamiento automático (RF-20) de punta a punta | terminó el 30/10 en sandbox: 2 h 30 (pipeline 1 h 57, gate 32 min), tras 4 intentos fallidos el 29/10 | 🟢 | `39_` [V] | ejercitarlo con Postgres para registrar `metricas_modelo` |
| Tests API / agente | 518 / 190 passed | 🟢 | sesión 30/10 [V] | — |
| Cobertura de tests | API 94,76 % / agente 90,20 % (líneas) | 🟢 | CLAUDE.md [V] | frontend sin tests (RF-26) |
| Demo PEP (alto / crítico) | evento 15 / 44, ciclo cerrado; idéntica con el Markov (re-verificada 30/10) | 🟢 | `34b_`, `data/sandbox/20261030/cierre/demo.txt` [V] | la demo no ejercita el Markov (un solo día) |
| Blend del baseline personal | +11,7 puntos de score; FPR post-corte 7,4 % con / 8,6 % sin (43 usuarios chicos) | 🟡 no aporta de forma consistente | `40_` [V] | medir los 20 usuarios grandes; decidir `W_PERSONAL_MAX` (autor) |

## 3. Historial de actualizaciones

| fecha | `/goal` | cambio principal en las métricas |
|---|---|---|
| 2026-10-28 | primero (`analysis/metricas-reales`) | Markov detrás de flag (S1 0,11 → 0,59), LANL 2015 con red team real, umbral móvil validado |
| 2026-10-28 | segundo (`analysis/limitaciones-2`) | umbral móvil y novedad en la API (informativos); novedad de proceso descartada; precision/recall/F1 derivados en LANL 2015; LANL 2017 parcial (días 1-10 y 14-17), primera medición no concluyente (`31_`) |
| 2026-10-29 | tercero (`analysis/datos-reales`) | solo datos reales (S1-S7 borrados); gate único real; Markov corregido (11,3 % → 4,5 %) y prendido en producción local; regresión: convergencia en verde; RLS 011 aplicada; 2 bugs de RF-20 corregidos (H4) |
| 2026-10-30 | cuarto (`analysis/datos-reales`) | primera promoción de punta a punta en sandbox (RF-20/21); Markov poblacional y reparto de α descartados; calibrar ISO en frío queda para decidir; Markov sobre procesos medido en host |
