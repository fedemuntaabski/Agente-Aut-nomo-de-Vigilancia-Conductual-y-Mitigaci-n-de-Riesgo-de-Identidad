# Fase 5: reentrenamiento con D1 y D5

- El pipeline (`reentrenamiento_scheduler.py`: Fase1–4 y `export_train_references.py` en el camino iso) no cambia: D1 y 3d son estado del servicio y reglas de nivel; D5 vive en `_score_common.to_risk_percentile`, que el pipeline ya importa (las referencias de train se exportan crudas y el percentil se calcula al puntuar).
- `config_score_hibrido.json` lleva `puerta_linea_base`; si un reentrenamiento lo regenerara sin la clave, `linea_base_service.parametros` usa los preregistrados (factor 2, ventana 30, mínimo 5). En el camino iso Fase6 no corre, así que el config no se reescribe.
- **El gate compara candidato contra vigente con la misma puerta**: `metricas_service.evaluar_gate` puntúa los dos con `scripts/benchmark/puntuar.py --artifacts-dir` (subproceso que hereda el entorno), y `puntuar.py` aplica D1, D5 y 3d a cualquier raíz de artefactos.
- Corrida real del gate con candidato = vigente = la raíz del repo (`scripts/implementacion/gate_vigente_vs_vigente.py`, 997 s): FPR ≥ alto 1,06 % contra 1,06 %, p90 semanal 2,13 % contra 2,13 %, **promueve**; mismos SHA-256 de artefactos en los dos roles. `reports/implementacion_20261208/gate_vigente_vs_vigente.json`.
- Tests del gate (`api/tests/test_gate_promocion.py`) en verde dentro de la suite api.
- No se reentrenó un modelo nuevo: el goal no lo pide y el corte temporal no cambió.
