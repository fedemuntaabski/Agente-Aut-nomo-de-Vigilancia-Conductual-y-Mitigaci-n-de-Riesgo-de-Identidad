# H1. Revisión de S1, S2 y S3: solo datos reales (tercer `/goal`)

Protocolo: `11c_protocolo_goal3.md` (con enmienda 1). Estado: inventario, métricas LANL 2015 exactas y gate `solo_real` hechos; tabla de `02_` y búsqueda nueva de exfiltración real, pendientes (`34b_`).

## 1. Dónde se usan S1/S2/S3 [V, grep 28/10]
- Generación: `scripts/benchmark/generar_escenarios.py` (S1-S3), `generar_controlados.py` (S4-S7), `candidatos.py`, `comparar_v1_v2.py`.
- Puntuado/métricas: `scripts/benchmark/puntuar.py`, `metricas.py`, `clasificacion.py`, `gate_promocion.py`.
- Gate RF-21: `api/app/scoring/metricas_service.py` — `PRIMARIOS = ("S2_k2","S2_k5","S2_k10","S3")` (gate por defecto) y `S1` (gate `SCORING_GATE=real`).
- Documentos: `02_`, `METRICAS_SISTEMA.md`, `informe_final_modelos.md`, CLAUDE.md ("Estado final de los modelos").

## 2. Reemplazo por escenario
| Escenario | Hoy | Con solo datos reales |
|---|---|---|
| S1 sustitución de cuenta | intercambio manual de historiales CLUE | recall: red team humano LANL 2015 HOLDOUT (§3); FPR: días reales CLUE (§4) y LANL 2017 (H2). No existe sustitución de cuenta etiquetada real y libre en el dominio CLUE [I, `24_`]. |
| S2 exfiltración | inyectada | **se retira como métrica**; límite de evaluación. Búsqueda nueva de exfiltración real etiquetada no de laboratorio: pendiente. |
| S3 fuera de horario | inyectado | igual que S2. |

El código de S1-S3 **no se borra** (regla 9): queda sin uso en métricas. Borrarlo requiere aprobación del autor.

## 3. LANL 2015 HOLDOUT U: matriz de confusión exacta [V]
Fuente: `data/sandbox/20261028/lanl/dias.parquet` (scores del segundo `/goal`, sin re-puntuar ni re-elegir). Script: `scripts/lanl/clasificacion_lanl.py U_HOLDOUT` (selftest incluido) → `data/sandbox/20261028/lanl/clasificacion_U_HOLDOUT.json`, 28 s. Predictor: umbral móvil de `evaluar_lanl.py` (cuantil 1 − α de los 7 días previos, sin etiquetas; el OR usa 1 − α/3 por detector). IC 95 % bootstrap por usuario, 1000 remuestreos.

259.160 usuario-días, 10.548 usuarios, **77 positivos (prevalencia 0,030 %)**; 45 usuarios atacados (prevalencia por usuario 0,43 %). Con umbral calculable: 254.632 filas.

**α = 5 %, usuario-día**

| Detector | TP | FP | FN | TN | Precision | Recall | F1 | Especificidad | Alertas/día |
|---|---|---|---|---|---|---|---|---|---|
| OR (3 detectores) | 29 | 11.738 | 48 | 242.817 | 0,0025 [0,0013; 0,0038] | 0,377 [0,255; 0,507] | 0,0049 | 0,954 | 222 |
| ISO | 14 | 12.795 | 63 | 241.760 | 0,0011 | 0,182 [0,083; 0,299] | 0,0022 | 0,950 | 242 |
| Markov | 0 | 11.834 | 77 | 242.721 | 0 | 0 | 0 | 0,954 | 223 |
| Rareza de destino | 34 | 11.773 | 43 | 242.782 | 0,0029 [0,0017; 0,0043] | 0,442 [0,321; 0,553] | 0,0057 | 0,954 | 223 |

**α = 1 %, usuario-día**: OR TP 14 / FP 2.587, recall 0,182, precision 0,0054, 49 alertas/día; rareza TP 18 / FP 2.478, recall 0,234 [0,139; 0,343], precision 0,0072, 47 alertas/día; ISO recall 0,078; Markov 0.

**Por usuario** (atacado alertado = ≥ 1 alerta en sus días de ataque; no atacado = ≥ 1 alerta en cualquier día de la ventana, ~55 días): α = 5 %, rareza 24/45 atacados (recall 0,533 [0,386; 0,673]) pero 5.423 de 10.503 no atacados alertados al menos una vez (especificidad 0,48); α = 1 %, rareza 14/45 (0,311), especificidad 0,836. En una ventana de casi dos meses, casi todos los usuarios reciben alguna alerta: la unidad usuario no sirve para operar sin agregación.

**precision@k diaria** (55 días, 11 con ataque): rareza p@10 = 0,018 (0,091 en días con ataque), p@50 = 0,007; ISO p@10 = 0,002; Markov 0.

**ROC-AUC / PR-AUC** (ya calculados en `18b_`, `resultados_U_HOLDOUT.json`, sin recalcular): ISO 0,807 / 0,0011; rareza 0,783 / 0,0205; Markov 0,606 / 0,0004.

Coherencia con `18b_`: recall del OR 0,38 con α 5 % igual [V]. `18b_` reportaba 43/45 atacados alertados en "tiempo hasta alerta" (alertas por hora, cualquier momento posterior al ataque); acá 19/45 (OR) cuentan solo alertas diarias **dentro** de los días de ataque. No es contradicción: distinta unidad y ventana.

Juicio: 🔴 operativamente. Con prevalencia 0,03 %, 1 alerta en ~350 es ataque (rareza, α 5 %); a 1 %, 1 en ~140. La rareza de destino ordena mejor que el azar (PR-AUC 69 veces la prevalencia) pero no alcanza para alertar sola.

## 4. Gate `SCORING_GATE=solo_real` [V]
Implementado en `api/app/scoring/metricas_service.py` (`gate_solo_real`, `decidir_solo_real`); apagado, `metricas_benchmark` lee las mismas columnas y devuelve el mismo dict (test `test_metricas_benchmark_flag_apagado_identico`). Promueve si (1) FPR ≥ alto en días reales DEV ≤ vigente + 0,01 y (2) p90 de la FPR ≥ alto semanal ≤ vigente + 0,01. Detección LANL 2015 no aplica (el candidato es de dominio CLUE). Tests: `api/tests/test_gate_promocion.py` (38 pasan con `test_reentrenamiento_backup.py`).

Medido sobre scores DEV ya puntuados (`data/benchmark/ampliado/scores_*.parquet`, 6.127 días reales negativos, 61 semanas; salida en `data/sandbox/20261028c/h1/gate_solo_real_dev.txt`):

| Tag | FPR ≥ alto | p90 semanal | Decisión vs v1 |
|---|---|---|---|
| v1 (producción) | 0,0557 | 0,0978 | — |
| gate_candidato | 0,0558 | 0,0978 | promueve |
| v2 | 0,0734 | 0,1250 | rechaza (1) y (2) |
| v2_s43 / v2_s44 | 0,0733 / 0,0837 | 0,1204 / 0,1346 | rechaza |
| g6_comp (candidato de `32_`) | 0,0630 | 0,1111 | **rechaza por (2)** |

`g6_comp` pasaba el gate de RF-21 y el `real` (`32_`); con solo datos reales lo frena la estabilidad semanal (p90 0,111 contra máximo 0,108). No contradice `32_`: es otro criterio. Queda para el autor decidir si `solo_real` reemplaza al default (regla 9: no se cambia el default sin aprobación).

## 5. Carga de alertas en CLUE, días reales (v1 en producción) [V]
Fuente: `data/benchmark/ampliado/scores_v1.parquet`, filas sin escenario (`world_id = -1`), nivel con decaimiento; salida en `data/sandbox/20261028c/h1/carga_clue_v1.txt`. Todos los días son posteriores al corte (2021-08-03 a 2022-09-29); la columna `split` es el split de usuarios del LSTM, no temporal.

| Conjunto | Usuario-días | Usuarios | FPR ≥ alto | Crítico | Alertas/día (media / mediana / p95 / máx) | Usuarios activos/día |
|---|---|---|---|---|---|---|
| Víctimas DEV (negativos del gate) | 6.127 | 62 | 5,57 % | 0,08 % | 0,81 / 1 / 2 / 6 | 14,5 |
| Resto de la población de test | 215 | 143 | 13,49 % | 0,93 % | 0,25 / 0 / 1 / 3 | 1,8 |

La población fuera de las víctimas tiene pocos días por usuario (1,5 de media): son usuarios inmaduros y su FPR es más del doble (coherente con el sesgo del RMS en usuarios inmaduros, CLAUDE.md). Con ~15 usuarios activos por día, la carga es menor a una alerta diaria; no escala a una organización sin el umbral móvil.

## 6. Decisión del autor (29/10): solo datos reales, se borra lo construido [V]
Respuesta del autor al pedido de la regla 9: "dejá solo lo real, no dejes nada sintético".

**Borrado** (recuperable desde git): `scripts/benchmark/{generar_escenarios,generar_controlados,metricas,candidatos,control_demo,comparar_v1_v2}.py`; `scripts/analysis/{validacion_escenarios,curva_umbral,markov_usuario,markov_variantes,markov_api_offline,markov_pipeline_variantes,alternativas_tercer_modelo,usuarios_f1b,x4_cifras_vigentes,x5_cifras_restantes}.py`, `scripts/analysis/metricas/` (cálculo y salidas S1/S2/S3); flags `SCORING_GATE=real`/`solo_real` y el criterio con AUC sobre S2/S3. Los demos (`demo_exfil.py`, `caso_*`) no son métricas y quedan. OpTC no es sintético sino de laboratorio: ya estaba fuera de las métricas (regla 3) y sus scripts quedan como historial.

**Queda**:
- `scripts/benchmark/generar_split.py`: solo la partición DEV/HOLDOUT. Reproducida contra el `manifest.json` ya usado: DEV 63, HOLDOUT 60, listas idénticas; el script se niega a escribir otra.
- `scripts/benchmark/puntuar.py`: puntúa la población real y escribe los días post-corte de los usuarios DEV (columnas `dev`/`holdout`), sin mundos.
- `scripts/benchmark/clasificacion.py`: solo matriz de confusión y tasas (la usa `scripts/lanl/clasificacion_lanl.py`).
- Gate RF-21 único (`metricas_service.decidir`): el de §4, sin flag. `metrica_valor` pasa a ser la FPR.

**Gate real, vigente contra sí mismo** (`scripts/benchmark/gate_promocion.py --candidato . --vigente .`, `data/sandbox/20261029/gate_vigente_vs_vigente.log`): promueve; FPR ≥ alto 0,0559, p90 semanal 0,1009, 6.132 días, 63 usuarios, 61 semanas. Difiere levemente de §4 (0,0557 / 0,0978, 6.127 días) porque §4 tomaba las víctimas con mundos (62) y ahora entra el usuario DEV número 63, que no tenía ventanas.

**Exfiltración real etiquetada (búsqueda del 29/10)**: no aparece ningún conjunto libre que sea real, de un insider y con exfiltración etiquetada. CERT es sintético; DARPA OpTC es un ejercicio en red instrumentada con atacante externo (fuera por regla 3); Enron no tiene etiquetas. Una revisión de ML para exfiltración (arXiv 2012.09344) encuentra que 11 de 15 trabajos usan datos no públicos. S2 (exfiltración) y S3 (fuera de horario) se retiran como métricas y quedan como **límite de evaluación declarado**; S1 se reemplaza por el red team de LANL 2015 (§3).
