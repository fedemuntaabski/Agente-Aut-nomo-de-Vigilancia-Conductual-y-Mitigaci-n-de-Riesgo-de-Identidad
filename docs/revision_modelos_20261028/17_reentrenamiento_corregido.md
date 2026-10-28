# F3: reentrenamiento ejecutable en 16 GB y gate honesto (2026-10-28)

Antecedente: `07_reentrenamiento.md` (hallazgos R-1 a R-10). Código en el commit `2eb574f`. Producción por defecto: el gate de RF-21 no cambia sin `SCORING_GATE=real`; los cambios del pipeline solo actúan cuando corre un reentrenamiento (automático apagado por defecto, `reentrenamiento_automatico=False`).

## 1. Cambios

| # | cambio | dónde | efecto con los datos actuales |
|---|---|---|---|
| R-1 | cada paso del pipeline recibe `PFI_LOW_MEM=1` | `reentrenamiento_scheduler.ENTORNO_PIPELINE`, `ejecutar_pipeline_reentrenamiento` | salida idéntica bit a bit (verificado el 23/10); pico de Fase5 4,9 GB, el pipeline entra en 16 GB (`07_` actualización) |
| R-2 | `--output-dir reports/reentrenamiento/<timestamp>/` en vez de `--inplace` | `construir_comandos_pipeline(salida_notebooks)` | los `.ipynb` versionados ya no se reescriben |
| R-3 | `Auditoria2_cobertura_cruzada.ipynb` antes de Fase6 | `_NOTEBOOKS_ORDEN` | Fase6 (celda 37) usa la tabla de cobertura de la corrida, no la vieja |
| R-5 | corte temporal fijo y parametrizable: `PFI_CORTE_TEMPORAL` (default `2021-08-02`), `_score_common.corte_para()` reemplaza el percentil 80 dinámico | Fase3 (2 lugares), Fase4, Fase6, `export_train_references.py` | neutro: el p80 actual es exactamente 2021-08-02 en `isoforest_features` y en `isoforest_risk_full` [V]. Con datos nuevos el p80 se movía y el gate rechazaba todo por fail-safe |
| R-7 | `PFI_DETERMINISTA=1` (lo pasa el scheduler) activa `set_random_seed(42)` + `enable_op_determinism` en Fase5 v1 | `Fase5_autoencoders.ipynb` celda 0 | sin la variable, Fase5 v1 igual que antes |
| R-10 | SHA-256 de los 9 artefactos y de la referencia Markov, por rol, dentro de `metricas` del gate | `metricas_service.hashes_artefactos` | queda registrado qué set exacto se evaluó (sin migración: va en el JSONB `metricas`) |
| Markov | `export_markov_reference.py` como último paso, y `markov_reference.json` en `ARCHIVOS_RESPALDO` | scheduler | un rechazo devuelve también la referencia del tercer modelo |
| R-4 | **gate real**, solo con `SCORING_GATE=real` | `metricas_service.decidir_real` | ver §2 |

`PFI_CLASIFICACION`, `PFI_CORTE_TEMPORAL` y `PFI_SCALER_TRAIN_ONLY` no se fuerzan: el pipeline hereda el entorno del proceso de la API, así que se usan si el operador los define.

## 2. Gate real (R-4) y su diferencia con la letra de RF-21

RF-21 pide promover un modelo nuevo solo si "iguala o mejora" al vigente. El gate de 2026-10-08 lo implementa con no inferioridad sobre los primarios **S2 k2/k5/k10 y S3**, que son **sintéticos** (ráfagas inyectadas y horario reubicado). Con el criterio del autor (P-01: solo datos reales en las métricas principales), el gate decidía con la métrica equivocada.

Con `SCORING_GATE=real` (márgenes fijados en `11_protocolo.md` §6, antes de medir):
1. **Primario, identidad:** AUC media de S1 sin país (similar y disímil, intercambio de historiales reales) del candidato ≥ vigente − 0,02.
2. **Primario, falsos positivos reales:** FPR ≥ alto en los días limpios post-corte de las víctimas DEV ≤ vigente + 0,01.
3. **Secundario, no regresión (sensibilidad):** AUC media de S2/S3 sin país ≥ vigente − 0,05.
4. Fail-safes de siempre, más uno nuevo: si el benchmark no trae S1 para los dos roles, no promueve.

Sigue siendo "iguala o mejora" (no inferioridad con margen), así que respeta la intención de RF-21; cambia **qué** se compara. El margen de 0,02 queda unas 30 veces por encima del ruido de reentrenar v1 (+0,0007 de AUC, `07_` actualización). Queda detrás del flag hasta que el autor lo apruebe.

## 3. Tests

- `test_reentrenamiento_scheduler_decision.py`: orden de comandos con Auditoria2 antes de Fase6, `--output-dir` y ningún `--inplace`, salida por defecto en `reports/reentrenamiento/`, referencia Markov al final, y `PFI_LOW_MEM=1`/`PFI_DETERMINISTA=1` en el entorno de cada paso.
- `test_reentrenamiento_backup.py`: `markov_reference.json` en el respaldo y los tres últimos pasos (Fase6, referencias, Markov).
- `test_gate_promocion.py`: `decidir_real` en los tres criterios y su combinación, el gate real solo con el flag (con S1 en caída y S2/S3 iguales el gate de RF-21 promueve y el real rechaza), fail-safe sin S1 y SHA-256 por rol.
- Suite de la API: 493 passed, 4 skipped, 1 failed preexistente y dependiente de la hora (`test_iam_eventos`, falla igual en `6f0b3e7`; ver `16_markov_api.md` §5).

## 4. Resultados en sandbox

(se completa con las corridas de `post_e2e.sh` y `e2e_comp.sh`)
