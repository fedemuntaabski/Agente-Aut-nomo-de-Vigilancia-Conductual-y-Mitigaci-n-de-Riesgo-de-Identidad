# Revisión del tratamiento de usuarios en CLUE-LDS (2026-10-28)

Pedido del autor: revisar lo realizado con CLUE-LDS, sobre todo los usuarios, y si tiene sentido. Script: `scripts/analysis/revision_usuarios_clue.py` (solo lectura, ~1 min). Salidas en `data/sandbox/20261028/clue_usuarios/`. Horas en Europe/Vienna. Cifras [V] salvo marca.

## 1. Cómo se clasifican hoy (Fase2, celda 2)

`classify_user` usa **solo el total de eventos del uid en los 5 años**: más de 500.000 es `service_account`, menos de 20 es `low_activity` y el resto es `valid`. Los uid de tipo `ipaddress` son `anonymous_ip`. Solo `valid` alimenta a ISO y al LSTM. Los umbrales 500.000 y 20 están copiados en tres notebooks (`auditoria_notebooks_20261023.md` #8).

| categoría | uids | eventos | eventos por día activo (p10/p50/p90) | días activos (p10/p50/p90) | % fuera de horario (p50) | horas activas por día (p50) |
|---|---|---|---|---|---|---|
| valid | 291 | 8.494.616 (**17 %**) | 4,6 / 25 / 236 | 4 / 68 / 609 | 5 % | 2 |
| service_account | **12** | 41.879.451 (**83 %**) | 628 / 2.198 / 17.605 | 307 / 768 / 1.694 | 43 % | 11 |
| low_activity | 618 | 3.001 | 1 / 3 / 8 | 1 / 1 / 2 | 0 % | 1 |
| anonymous_ip | 4.469 | 145.891 | 1 / 2 / 10 | 1 / 1 / 3 | 0 % | 1 |

## 2. Lo que tiene sentido

- **Excluir `anonymous_ip`** (accesos por link sin cuenta, 1-3 días) y **`low_activity`** (618 uids con menos de 20 eventos y 1-2 días): sin historia no hay perfil posible. Correcto.
- **Separar cuentas automáticas** de humanas: un UEBA perfila personas, y un proceso de sincronización 24/7 distorsiona cualquier agregado. La intención es correcta.

## 3. Lo que no tiene sentido (o es dudoso)

**H-1. La clasificación es por volumen total, no por comportamiento.** El total en 5 años depende de cuánto tiempo se observó al usuario y de cuánto trabaja, no de si es una máquina. Con una regla de comportamiento propuesta [I, sin calibrar]: patrón de máquina si tiene ≥ 30 días activos y (≥ 18 horas distintas por día en la mediana, o ≥ 40 % fuera de horario y ≥ 20 % en fin de semana):

| categoría actual | patrón humano | patrón de máquina |
|---|---|---|
| service_account (12) | **4 uids, 3,7 M eventos** | 8 uids, 38,2 M eventos |
| valid (291) | 277 uids, 6,9 M eventos | **14 uids, 1,6 M eventos** |

- **Cuentas excluidas que parecen personas:** `stupid-orange-ant-tacker` (1,39 M eventos, 878/día, 11 % fuera de horario, 11 % fin de semana, 9 h/día), `horrible-moccasin-mole-licensing` (10 % / 6 % / 8 h), `central-silver-slug-zookeeper` y `ready-silver-angelfish-quarryworker`. Son los empleados más activos, justamente los que más le interesan a un UEBA, y el modelo nunca los vio.
- **Cuentas "válidas" que parecen máquinas:** `vast-fuchsia-lemur-screenprinter` (99,9 % fuera de horario, 1 hora por día, 1.864 días: una tarea nocturna), `purple-harlequin-cow-researcher` (98,9 % fuera de horario, activo en los 1.910 días del dataset), `intact-gray-marlin-trademarkagent` e `individual-chocolate-swordtail-knitter` (24 h/día), y `big-maroon-lynx-radiocontroller` (1.910 días, 50 % fuera de horario, 28 % fin de semana; **es uno de los usuarios del test de regresión**).
- El corte de 500.000 separa por azar: `logical-coral-pig-warehouseman` (494.260, 42 % fuera de horario) queda "válido" y `steady-jade-leech-payrollsupervisor` (531.603 en 43 días, 12.363/día) queda "servicio".

**H-2. El benchmark tiene víctimas que parecen cuentas automáticas.** Con la misma regla: **6 de 62 víctimas DEV** (`big-maroon-lynx-radiocontroller`, `comparative-peach-stingray-funeralfurnisher`, `delicious-ivory-crocodile-textileengineer`, `intact-gray-marlin-trademarkagent`, `meaningful-blue-viper-tankerdriver`, `smiling-lavender-guppy-herbalist`) y **4 de 57 de HOLDOUT** (`chosen-bronze-egret-ticketagent`, `international-fuchsia-pelican-busdriver`, `purple-harlequin-cow-researcher`, `vast-fuchsia-lemur-screenprinter`). Una "toma de cuenta" (S1) sobre una tarea programada no representa el caso de uso. Además, una tarea muy regular es trivial para Markov (cualquier otro historial la rompe), así que podría inflar el AUC de S1 [I, a medir].

**H-3. Las cuentas automáticas sesgan la FPR.** En el período de test de ISO (12.236 usuario-días), los 1.817 días de los 11 uids con patrón de máquina tienen una FPR ≥ alto del híbrido de **0,9 %**, contra **5,1 %** de los 10.419 días humanos. ISO ≥ 70: 41 % contra 24 %. La FPR de 5 % reportada en la tesis está levemente **subestimada** para personas (5,1 % contra 4,6 % del total) [V, `dias_v1.parquet`].

**H-4. El modelo aprende de 17 % de los eventos y de pocos usuarios.** De 291 "válidos", 37 tienen menos de 5 días activos y solo 120 tienen 100 o más; los 10 más activos aportan el 36,5 % de los eventos válidos. Combinado con H-1, la población de entrenamiento está sesgada hacia usuarios de actividad baja o media.

**H-5. Los nombres de uid no son información.** Las profesiones de los seudónimos (`-radiocontroller`, `-licensing`) son aleatorias en CLUE-LDS. No hay roles ni departamentos reales, así que los peer groups por rol no son posibles con este dataset (ver `06_...` alternativa 3).

## 4. Qué hacer

| # | acción | dónde | costo | efecto esperado |
|---|---|---|---|---|
| U-1 | Clasificar por **comportamiento** (horas activas por día, % fuera de horario, % fin de semana, regularidad), no por total; calibrar la regla mirando a mano los ~30 uids de la frontera | Fase2 detrás de flag + `_score_common.py` (una sola definición) | medio, requiere reentrenar | 4 usuarios humanos intensos entran a train; 14 automáticos salen |
| U-2 | **Recalcular las métricas excluyendo las víctimas automáticas** (6 DEV, 4 HOLDOUT) como análisis de sensibilidad. HOLDOUT puede leerse sin reusarlo para elegir: es un filtro sobre cifras ya obtenidas | `scripts/benchmark/metricas.py` o un script nuevo | bajo | saber si S1 o la FPR cambian |
| U-3 | Reportar la FPR **separada por patrón** (humano / automático) | tesis, `02_metricas_antes_despues.md` | bajo | FPR honesta para personas: 5,1 % |
| U-4 | Sacar de la regresión a `big-maroon-lynx-radiocontroller` o documentarlo como cuenta automática | `run_regression_test.py` | bajo | claridad |
| U-5 | En producción, el agente representa a un humano (supuesto de diseño de CLAUDE.md): las cuentas de servicio reales del host deberían filtrarse en el agente (denylist de cuentas `NT AUTHORITY`, como ya hace el extractor de OpTC) | `agent/` (PEP), ya parcialmente | — | coherencia con el entrenamiento |

U-1 cambia el conjunto de entrenamiento: se hace dentro del `/goal`, en el mismo reentrenamiento que incorpore Markov y la corrección de scalers (P-14), nunca aislado.

## 5. U-2 hecho: S1 DEV sin las víctimas automáticas (2026-10-28)

Fuente: `data/sandbox/20261028/clue_usuarios/s1_sin_automaticas.json`. ROC-AUC [IC 95 %, bootstrap sobre víctimas].

| subconjunto | víctimas | Markov S1 similar | híbrido S1 similar | Markov S1 disímil | híbrido S1 disímil | FPR híbrido ≥ alto |
|---|---|---|---|---|---|---|
| todas | 60 | 0,686 | 0,582 | 0,904 | 0,691 | 4,6 % |
| **sin automáticas** | 54 | **0,675** [0,598–0,748] | 0,569 [0,502–0,624] | **0,894** [0,852–0,934] | 0,684 [0,607–0,755] | **5,1 %** |
| solo automáticas | 6 | 0,744 | 0,783 | 0,984 | 0,894 | 0,0 % |

**Lectura.** Sacar las 6 víctimas automáticas casi no cambia nada: Markov pierde 0,01 y el híbrido otro tanto, y la ventaja de Markov se mantiene (+0,11 y +0,21). La sospecha de H-2 de que las cuentas automáticas inflaban el AUC de Markov **no se confirma** en su magnitud. Con 6 víctimas, los IC del subconjunto automático son muy amplios. La FPR del híbrido en víctimas humanas sube de 4,6 % a 5,1 %, consistente con H-3.
