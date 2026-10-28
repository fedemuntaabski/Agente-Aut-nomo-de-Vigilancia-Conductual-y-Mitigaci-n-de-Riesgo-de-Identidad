# Revisión del reentrenamiento (RF-19/20/21)

Flujo: `reentrenamiento_scheduler.loop_reentrenamiento_periodico` → `correr_reentrenamiento` (respaldo de artefactos) → `construir_comandos_pipeline` (`export_clue_combinado.py` + nbconvert Fase1-6 + `export_train_references.py`) → `metricas_service.comparar_y_promover` (gate) → `reload_artifacts` o restauración.

## Hallazgos

| # | hallazgo | dónde | severidad | corrección propuesta |
|---|---|---|---|---|
| R-1 | El pipeline automático **no activa `PFI_LOW_MEM=1`**. Sin el flag, Fase3 ejecuta `parse_params` sobre 8,49 M filas; con 3 de 17 parquets ya pica 6,32 GB, la extrapolación supera 16 GB [I] → el reentrenamiento real probablemente hace OOM en esta máquina | `api/app/scoring/reentrenamiento_scheduler.py:236-262` (comandos sin env); medición en `auditoria_notebooks_20261023.md` §4 | alta | Pasar `env={..., "PFI_LOW_MEM": "1"}` al subprocess (salida idéntica bit a bit, verificado) |
| R-2 | nbconvert corre con `--inplace`: cada reentrenamiento reescribe los `.ipynb` versionados con sus outputs | `reentrenamiento_scheduler.py:251-257` | media | `--output-dir` a una carpeta de corrida (`reports/reentrenamiento/<ts>/`), como hace `scripts/analysis/e2e_sandbox.sh` |
| R-3 | Dependencia oculta: Fase6 celda 37 lee `tabla_cobertura.csv` producida por Auditoria2, que no está en la cadena; en un reentrenamiento usa la tabla vieja | `auditoria_notebooks_20261023.md` §1 | media | Sumar Auditoria2 a `_NOTEBOOKS_ORDEN` antes de Fase6, o mover el cálculo a Fase6 |
| R-4 | El gate se apoya en escenarios **sintéticos** (S2_k2/k5/k10, S3) | `api/app/scoring/metricas_service.py:41` (`PRIMARIOS`) | alta bajo la regla del autor | Gate primario con datos reales: FPR proxy en días limpios ≤ vigente + margen, y detección en OpTC/RUU cuando existan; S2/S3 como chequeo secundario de no regresión, rotulado |
| R-5 | Fail-safe por corte temporal: si el primer día de test no es 2021-08-03 no promueve; el corte es p80 dinámico y se corre con ~28 usuario-días nuevos → con datos nuevos el gate rechaza **todo** | `metricas_service.py:39-40,60`; `sesion_s6b_verificacion_20261008.md` A1 | alta | Corte como parámetro fijo del reentrenamiento (Fase4 lo lee de env/config) |
| R-6 | `export_clue_combinado.py` mezcla CLUE (nube) con `eventos_crudos` del agente (host): un solo modelo para dos dominios con escalas incompatibles; OpTC no tiene camino de ingreso | `scripts/export_clue_combinado.py:1-20`; `piloto_optc_20261023.md` | alta para el dataset nuevo | Un pipeline por dominio con su set de artefactos; la API elige set por `uidType`/origen (decisión de arquitectura, P-03) |
| R-7 | LSTM v1 sin determinismo: dos reentrenamientos iguales no coinciden; el margen del gate (0,02 AUC) es del orden del ruido entre seeds | `informe_final_modelos.md` §7 "Alcance del margen" | media | `enable_op_determinism` (v2 ya lo hace) y reportar el ruido medido con el control e2e |
| R-8 | El camino de promoción con un modelo realmente nuevo **nunca se ejercitó**. En sandbox: v1 reentrenado completo (`data/sandbox/20261023/e2e`, Fase5 2.280 s), variante `sct` cortada en Fase5, gate (`scripts/analysis/post_e2e.sh`) nunca corrido | `data/sandbox/20261023/e2e_logs/progreso.log` [V] | media | F1 del `/goal`: terminar `sct` y correr el gate |
| R-9 | `metricas_modelo` sin ninguna fila `benchmark_dev`: el gate nuevo no registró evaluaciones reales | CLAUDE.md "Estado final" | baja | Se resuelve con R-8 |
| R-10 | Sin versionado de modelo (hash/tag) | CLAUDE.md, decisión de alcance | baja | Guardar SHA-256 de artefactos (`scripts/optc/hash_artefactos.py`) en la fila de `metricas_modelo` |

## Orden sugerido de corrección

R-8 (medir lo que hay) → R-1, R-2 (baratos, sin riesgo) → R-5 → R-4 (necesita datos reales, depende de OpTC) → R-6 (arquitectura, confirmar con el autor).

Todas detrás de flag o en scripts nuevos hasta que el autor apruebe; el comportamiento por defecto de producción no cambia.

## Actualización 2026-10-28: reentrenamiento completo en sandbox y primer gate real

- `scripts/analysis/e2e_sandbox.sh` terminó (`TODO OK`, 10:11:48). Fase1→6 + referencias completo para `e2e` (v1 reentrenado tal cual) y `sct` (v1 con scalers ajustados solo con train). Fase5 de `sct`: 1.567 s, pico de RSS 4,91 GB, con `PFI_LOW_MEM=1`. **Con ese flag el pipeline completo entra en 16 GB** [V]. Fuente: `data/sandbox/20261023/e2e_logs/`.
- **Primer ejercicio real del gate RF-21 con un modelo genuinamente reentrenado** (R-8): `gate_promocion.py --candidato data/sandbox/20261023/e2e --vigente .` da **promueve**. AUC media de los primarios sin país: 0,7733 del candidato contra 0,7726 del vigente (S2 k2/k5/k10/S3: 0,740/0,779/0,785/0,789 contra 0,741/0,778/0,781/0,791). FPR ≥ alto en negativos DEV: 0,0561 contra 0,0557. 62 víctimas, 6.127 negativos, 554 s [V, `data/sandbox/20261023/gate_control_vs_vigente.log`]. Mide el **ruido de reentrenar v1 sin determinismo**: +0,0007 de AUC y +0,0005 de FPR, muy por debajo de los márgenes del gate (0,02 y 0,01). El margen es holgado frente a este ruido.
- **Gates de `sct`, relanzados a pedido del autor el 28/10** [V, `data/sandbox/20261023/gate_sct_vs_vigente.log` y `gate_sct_vs_control.log`]:

| comparación | AUC media primarios (S2 k2/k5/k10, S3) | FPR ≥ alto DEV | decisión |
|---|---|---|---|
| control (v1 reentrenado) contra vigente | 0,7733 contra 0,7726 (+0,0007) | 0,0561 contra 0,0557 | promueve |
| `sct` contra vigente | 0,7642 contra 0,7726 (−0,0084) | 0,0558 contra 0,0557 | promueve |
| `sct` contra control | 0,7642 contra 0,7733 (**−0,0091**) | 0,0558 contra 0,0561 | promueve |

  Corregir la fuga de los scalers (R-hallazgos 1 y 2 de la auditoría) **no mejora**: baja la AUC 0,009 frente al control, unas 13 veces el ruido de reentrenar (0,0007), en los cuatro primarios (S2 k2 0,731 contra 0,740; S3 0,784 contra 0,789). La FPR no cambia. Los primarios son escenarios sintéticos (sensibilidad), así que esto no dice cuál es "mejor" frente a ataques reales. **Decisión:** la corrección es metodológicamente correcta (no ver test al escalar), pero no hay evidencia de ganancia. Se adopta solo junto con el próximo cambio de modelo que haya que reentrenar igual (Markov o modelo de dominio host), no como cambio aislado. Los tiempos CPU/GPU de `post_e2e.sh` quedan sin medir (prioridad baja, `auditoria_notebooks_20261023.md` §5).
- Nada de esto tocó producción: el gate se corrió sobre directorios de sandbox, sin `reload_artifacts`.
