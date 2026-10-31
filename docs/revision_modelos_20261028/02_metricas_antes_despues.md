# Métricas: antes y después

"Antes" = sistema vigente (v1), cifras ya medidas [V] con su fuente. "Después" = a completar por las fases de `10_plan_goal.md`; queda vacío a propósito (no se inventan cifras).

Columna **Válida sin sintéticos**: sí = la etiqueta o el dato es real; proxy = depende de suponer que días limpios son normales; no = etiqueta inyectada.

## 0. Tabla principal, solo datos reales (tercer `/goal`, H1, desde 2026-10-28)

Por decisión del autor (28-29/10) no cuentan S1-S7, OpTC ni ningún dato construido; su código se borró el 29/10. Las secciones 1 a 1f quedan como historial: **ya no son métricas válidas**. Detalle en `36_revision_escenarios.md`.

| métrica | dato | v1 (LSTM) | Markov (producción local desde 29/10) / mejor señal | fuente |
|---|---|---|---|---|
| FPR ≥ alto, días reales, puntuado como la API | CLUE DEV, 6.132 días, 63 usuarios | 5,59 %; crítico 0,08 % | Markov 4,48 %, crítico 0,08 % (antes de corregir el congelamiento: 11,29 %) | `36_` §6, `43_` [V] |
| FPR ≥ alto, HOLDOUT | CLUE HOLDOUT / población test | 4 % / 5 % | — | CLAUDE.md [V] |
| p90 FPR semanal (estabilidad) | CLUE DEV, 61 semanas | 10,09 % | Markov 7,26 % | `36_` §6, `43_` [V] |
| Alertas por día | CLUE DEV (~15 usuarios activos/día) | 0,81 (p95 2) | — | `36_` §5 [V] |
| Recall usuario-día, credenciales robadas | LANL 2015 HOLDOUT, prevalencia 0,030 % | ISO 0,18 (α 5 %) | rareza de destino 0,44 [0,32; 0,55]; OR 0,38 | `36_` §3 [V] |
| Precision usuario-día | ídem | ISO 0,0011 | rareza 0,0029; OR 0,0025 | `36_` §3 [V] |
| F1 usuario-día | ídem | ISO 0,002 | rareza 0,006 | `36_` §3 [V] |
| Especificidad usuario-día | ídem | ISO 0,950 | rareza 0,954 | `36_` §3 [V] |
| ROC-AUC / PR-AUC | ídem | ISO 0,807 / 0,0011 | rareza 0,783 / 0,0205 | `18b_` [V] |
| Recall por usuario (≥ 1 alerta en días de ataque) | 45 atacados, prevalencia 0,43 % | ISO 0,22 | rareza 0,53, especificidad por usuario 0,48 | `36_` §3 [V] |
| precision@10 diaria | 55 días, 11 con ataque | ISO 0,002 | rareza 0,018 (0,091 en días con ataque) | `36_` §3 [V] |
| Alertas por día | LANL 2015, ~10.500 usuarios | ISO 242 (α 5 %), 46 (α 1 %) | rareza 223 / 47 | `36_` §3 [V] |
| FPR ≥ alto, arranque en frío | CLUE, 130 usuarios nuevos, 210 días | — | hoy (ISO crudo) 11,43 %; con calibración 0 %; Markov poblacional 2,86 %, descartado | `44_` [V] |
| Gate RF-21 con candidato real | CLUE DEV, 5.650 días, 59 usuarios, camino Markov | — | candidato 4,64 % / vigente 4,76 %; p90 7,81 % / 7,69 %; promueve en sandbox | `39_` [V] |
| FPR y estabilidad, host Windows (umbral móvil, sin etiquetas) | LANL 2017 31-90, 465.605 usuario-días | — | 3,73 % para 5 %; 0,71 % para 1 %; 9 de 9 semanas estables; novedad al nivel 2,18 % | `37_`, `38_` [V] |

Sin dato real disponible (límites de evaluación, no se reemplazan por nada construido): exfiltración, actividad fuera de horario, sustitución de cuenta en dominio CLUE.

## 1. Detección en CLUE-LDS (HOLDOUT, sin país) — escenarios inyectados

Fuente: `docs/analysis/informe_final_modelos.md` Tablas 5.1 y 5.2 (`data/benchmark/ampliado/metricas_v1_holdout.csv`).

| métrica | escenario | ISO | LSTM | híbrido | válida sin sintéticos | después |
|---|---|---|---|---|---|---|
| ROC-AUC | S1 similar | 0,46 | 0,56 | 0,58 | sí (historiales reales; criterio del autor, P-01) | |
| ROC-AUC | S1 disímil | 0,62 | 0,62 | 0,68 | sí (ídem) | |
| ROC-AUC | S2 k=2 / 5 / 10 | 0,76 / 0,85 / 0,88 | 0,57 / 0,61 / 0,62 | 0,75 / 0,79 / 0,80 | no (ráfagas inyectadas) | |
| ROC-AUC | S3 | 0,90 | 0,56 | 0,80 | no (horario reubicado) | |
| recall ≥ alto | S1 / S2 k=10 / S3 | — | — | 0,12-0,18 / 0,30 / 0,29 | no | |
| recall ≥ alto con país | S2 k=10 | — | — | 0,99 | no (país inyectado) | |

Lectura: S2/S3 quedan como **sensibilidad ante perturbaciones conocidas**. S1 (intercambio de historiales reales) cuenta como métrica con datos reales por criterio del autor (P-01).

### 1b. Después: tercer modelo (Markov en línea), S1 DEV sin país (`12_resultados_markov.md`)

| métrica | S1 similar | S1 disímil | antes (híbrido prod., mismas filas) |
|---|---|---|---|
| ROC-AUC Markov | **0,686** [0,611–0,751] | **0,904** [0,865–0,937] | 0,582 / 0,691 |
| recall con FPR 5 % | **0,334** | **0,648** | 0,133 / 0,107 |
| FPR proxy en días reales de test (umbral p95 de train) | 2,65 % (11.868 días, 125 usuarios) | | híbrido ≥ alto 5 % |

### 1c. Después: ISO OR Markov (65 % del presupuesto para ISO), DEV, recall con FPR 5,0 % (elegido en DEV: optimista, falta HOLDOUT)

| | S1 similar | S1 disímil | S2 k2/k5/k10 (sens.) | S3 (sens.) | FPR |
|---|---|---|---|---|---|
| antes: híbrido de producción ≥ alto | 0,122 | 0,100 | 0,142 / 0,182 / 0,190 | 0,228 | 4,6 % |
| después: ISO OR Markov | **0,247** | **0,526** | **0,241 / 0,315 / 0,388** | **0,253** | 5,0 % |

### 1d. HOLDOUT (pasada única, umbrales de DEV): no confirma por FPR

| | S1 similar | S1 disímil | FPR |
|---|---|---|---|
| híbrido de producción ≥ alto | 0,115 | 0,170 | 3,7 % |
| ISO OR Markov | 0,187 | 0,492 | **6,7 %** (supera el +0,01 permitido) |
| ROC-AUC Markov / híbrido | 0,705 / 0,585 | 0,913 / 0,700 | — |

Detalle y post hoc en `12_resultados_markov.md` §7.

### 1e. Después: Markov afinado (F1, `15_markov_afinado.md`), DEV sin país, mismas filas

| | S1 similar | S1 disímil | S2 k2/k5/k10 (sens.) | S3 (sens.) | FPR |
|---|---|---|---|---|---|
| ROC-AUC Markov afinado | **0,824** [0,772–0,872] | **0,872** [0,825–0,918] | 0,32 / 0,25 / 0,21 | 0,87 | proxy 3,1 % |
| ROC-AUC prototipo (mismas filas) | 0,688 | 0,904 | 0,55 / 0,60 / 0,61 | 0,52 | proxy 2,7 % |
| recall, máx. percentiles ISO/Markov | **0,363** | **0,634** | 0,14 / 0,22 / 0,26 | 0,66 | 5,0 % |
| recall, híbrido de producción ≥ alto | 0,121 | 0,085 | 0,13 / 0,17 / 0,18 | 0,22 | 4,6 % |

### 1f. Después: pipeline de la API con el flag Markov (F2, `16_markov_api.md`), DEV sin país, nivel ≥ alto con decaimiento y piso

| | FPR días limpios | S1 disímil | S1 similar | S2 k2/k5/k10 (sens.) | S3 (sens.) |
|---|---|---|---|---|---|
| antes: producción v1 (`nivel_decay`) | 5,57 % | 0,113 | 0,122 | 0,18 / 0,25 / 0,28 | 0,285 |
| después: `SCORING_TERCER_MODELO=markov` | **4,42 %** | **0,589** | **0,359** | 0,09 / 0,12 / 0,16 | 0,613 |

## 2. Falsos positivos y carga en CLUE-LDS — datos reales

Fuente: `informe_final_modelos.md` Tabla 5.3.

| métrica | base | ISO ≥70 | LSTM ≥70 | híbrido ≥ alto | híbrido crítico | válida | después |
|---|---|---|---|---|---|---|---|
| FPR | negativos HOLDOUT (5.894 días) | 0,31 | 0,08 | 0,04 | 0,00 | proxy | |
| FPR | período test ISO (12.236 días, 262 usuarios) | 0,26 | 0,09 | 0,05 | 0,00 | proxy | |

### 2b. FPR por patrón de usuario (U-3, `15b_usuarios_clue.md`), período de test de ISO

| patrón | usuario-días | FPR híbrido ≥ 70 (antes) | FPR candidato máx. percentiles ISO/Markov (después) |
|---|---|---|---|
| humano | 10.601 | 5,12 % | 4,90 % |
| automático | 1.635 | 0,0 % | 2,20 % |
| todos | 12.236 | 4,44 % (5,09 % con regla de piso) | 4,54 % |

## 3. OpTC (telemetría Windows real, red team humano) — etiquetas reales

Fuente: `docs/analysis/piloto_optc_20261023.md`. 163 usuario-días, **3 positivos** (no hay ROC ni recall con eso).

| condición | FPR ≥ alto | FPR crítico | percentil bantonio 24/09 | nivel bantonio | válida | después |
|---|---|---|---|---|---|---|
| base (modelo CLUE sin reentrenar) | 75,0 % | 2,5 % | 96,9 | alto | sí (etiquetas reales; n mínimo) | |
| A: dedup por minuto | 56,9 % | 2,5 % | 95,0 | alto | sí | |
| B: baseline propio (score personal) | — | — | 56,0 | — | sí | |
| día 22/09 sin ataque de bantonio | — | — | — | alto (igual que el ataque) | sí | |

## 3b. LANL 2015 (red team real, autenticación), HOLDOUT por usuario, pasada única (`18b_lanl.md`)

77 usuario-días positivos de 45 usuarios en 259.160 (prevalencia 0,030 %). No hay "antes" de producción en este dominio (el modelo de producción es de CLUE); se comparan componentes con variables del dominio.

| detector | ROC-AUC | PR-AUC | recall FPR 1 % | recall FPR 5 % |
|---|---|---|---|---|
| ISO por tasa | 0,807 | 0,0011 | 0,078 | 0,169 |
| Markov en línea | 0,606 | 0,0004 | 0,000 | 0,000 |
| rareza de PC destino | 0,783 | 0,0205 | 0,351 | 0,468 |
| OR, umbral móvil (FPR observada 4,61 % / 1,02 %) | — | — | 0,182 | 0,377 |

## 4. Métricas objetivo del "después" (a completar)

Todas con etiquetas reales. IC 95 % por bootstrap **sobre hosts/usuarios**, no sobre días (mismo criterio que `informe_final_modelos.md` §4.5).

| métrica | dataset | unidad | modelos a comparar | después |
|---|---|---|---|---|
| ROC-AUC, PR-AUC | OpTC ampliado (hosts atacados del ground truth vs resto) | host-día y host-hora | ISO-CLUE (transferido), ISO-host (reentrenado en benignos OpTC), Markov, ECOD | |
| recall ≥ alto / crítico, FPR ≥ alto | OpTC ampliado | host-día | ídem + híbrido | |
| tiempo hasta la primera alerta | OpTC ampliado | minutos desde el primer evento malicioso del ground truth | ídem | |
| ROC-AUC masquerade | RUU / TWOS (si se consigue) | sesión | Markov vs ISO | |
| precision@k (k = 50) + kappa entre 2 revisores | alertas reales de CLUE período test | alerta | híbrido vigente vs candidato | |
| FPR proxy | CLUE período test | usuario-día | todos | |

## 5. Lo que no se puede afirmar

- No hay recall ni precisión del sistema frente a ataques reales en el dominio CLUE: el dataset no trae ataques.
- Precisión, F1 y PR-AUC dependen de la prevalencia; con etiquetas reales de OpTC la prevalencia es ínfima (malicioso ≈ 0,0016 % de los eventos según la literatura), así que PR-AUC será bajo aunque el modelo sea bueno: reportar siempre junto a la prevalencia.
- Una cifra en OpTC no se transfiere a CLUE ni viceversa (dominios distintos).

## 6. Segundo `/goal` (2026-10-28, rama `analysis/limitaciones-2`)

Métricas válidas solamente (S1 de CLUE, FPR sobre días reales, red team humano); S2/S3 aparte como sensibilidad. Todo DEV.

| qué | antes | después | fuente |
|---|---|---|---|
| FPR ≥ alto, CLUE DEV, flag Markov, umbral fijo 70 + piso | 4,42 % | igual (sin cambio de default) | `30_` |
| ídem, umbral por cuantil móvil 30 d (objetivo 5 %) | — | **4,08 %** (S1 0,56/0,33) | `29_` |
| ídem, sin decaimiento (medido, no aplicado) | 4,42 % / S1 0,589 | 4,37 % / S1 0,601 (S2 k5 0,12 → 0,15, sens.) | `30_` |
| candidato `comp`: FPR humano / máquina | vigente 6,09 % / 0 % | 6,89 % / 0 % | `32_` §1 |
| candidato `comp` con flag Markov: FPR / S1 | 4,42 % / 0,589-0,359 (ISO vigente) | 4,59 % / 0,593-0,372 | `32_` §2 |
| LANL T DEV, AUC rareza de destino | 0,785 | combinada con novedad de proceso 0,803 (+0,017 [−0,013; 0,051], no aporta) | `28_` |

## 7. Sexto `/goal` (2026-10-31, `54_`). Exploratorio

| métrica | antes (ISO + Markov) | después (+ novedad N1, α 5 %) | fuente |
|---|---|---|---|
| FPR ≥ alto, CLUE DEV | 4,47 % | 5,46 % offline; 5,37 % con el servicio real corregido, 7,08 % antes del arreglo | `50_`, `59_` |
| p90 semanal, CLUE DEV | 7,26 % | 8,08 % | `50_` |
| Recall LANL 2015 T / U, misma carga | 0,116 / 0,108 | 0,348 / 0,313 | `50_` |
| Días con algún evento ≥ alto, usuarios chicos | 15,17 % | 15,48 % | `52_` |
