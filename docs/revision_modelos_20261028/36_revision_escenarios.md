# H1. Revisión de S1, S2 y S3 (borrador, tercer `/goal`)

Estado: inventario hecho; reemplazo y gate `solo_real` diseñados, **no implementados**. Ver `34b_avance_goal3_parcial.md`.

## Dónde se usan [V, grep 28/10]
- Generación: `scripts/benchmark/generar_escenarios.py` (S1-S3), `generar_controlados.py` (S4-S7), `candidatos.py`, `comparar_v1_v2.py`.
- Puntuado/métricas: `scripts/benchmark/puntuar.py`, `metricas.py`, `clasificacion.py`, `gate_promocion.py`.
- Gate RF-21: `api/app/scoring/metricas_service.py` — `PRIMARIOS = ("S2_k2","S2_k5","S2_k10","S3")` (gate por defecto) y `S1 = ("S1_similar","S1_disimil")` (gate `SCORING_GATE=real`, con S2/S3 como no regresión).
- Documentos: `02_`, `METRICAS_SISTEMA.md`, `informe_final_modelos.md`, CLAUDE.md (sección "Estado final de los modelos").

## Reemplazo por escenario
| Escenario | Hoy | Con solo datos reales |
|---|---|---|
| S1 sustitución de cuenta | intercambio manual de historiales CLUE | recall: red team humano LANL 2015 HOLDOUT (credenciales robadas usadas por personas); FPR: días reales CLUE y LANL 2017. No existe sustitución de cuenta etiquetada real y libre en el dominio CLUE [I, `24_`]. |
| S2 exfiltración | inyectada | **se retira como métrica**; límite de evaluación declarado. Pendiente: búsqueda nueva de exfiltración real etiquetada no de laboratorio. |
| S3 fuera de horario | inyectado | igual que S2. |

## Gate `SCORING_GATE=solo_real` (diseño, sin código)
Promueve si (a) FPR ≥ alto en días reales CLUE DEV del candidato ≤ vigente + 0,01, (b) FPR por semana estable (±50 % de la pedida) y (c) solo si el candidato es del dominio LANL, recall LANL 2015 ≥ vigente − 0,02. El código de S1-S3 **no se borra** (regla 9): queda sin uso en métricas; borrar requiere aprobación del autor.

## Métricas LANL 2015
Los scores están guardados (`data/sandbox/20261028/lanl/dias.parquet`, columnas `iso`, `rareza`, `markov`, `label`, `split_u`): el recálculo de la matriz exacta, IC bootstrap y precision@k es directo, falta correrlo.
