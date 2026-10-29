# H4. Reentrenamiento y promoción desde el planificador (RF-20/21), de punta a punta (tercer `/goal`, 29/10)

## Qué se corrió
`reentrenamiento_scheduler.correr_reentrenamiento()` (el mismo camino que el loop de la API y `run_reentrenamiento_task.py`) sobre una **copia** del repo (`data/sandbox/20261029/h4/repo`, `SCORING_REPO_ROOT`; código de HEAD por `git archive`, artefactos vigentes copiados, `clue.json` por hard link, sin `.env`), con `PFI_CLASIFICACION=comportamiento`, `PFI_SCALER_TRAIN_ONLY=1`, `PFI_DETERMINISTA=1`, `PFI_LOW_MEM=1`, `PFI_ORIGEN_REENTRENAMIENTO=clue`, FakeRedis y sin Postgres (`contar_eventos_crudos` reemplazado por 0 en el driver: ver §3). Driver: `data/sandbox/20261029/h4/correr_h4.py`. Producción no se tocó (SHA-256 de los 9 artefactos iguales) [V].

## Resultado [V]
**La promoción no se llegó a evaluar**: el pipeline cortó antes del gate en cada intento, por tres bugs del propio reentrenamiento automático, que hasta hoy nunca se había corrido completo en esta máquina con el código actual.

| intento | duración | dónde cortó | causa | arreglo |
|---|---|---|---|---|
| 1 | 25 min | arranque de Fase2 | los notebooks Fase2-6 declaran el kernelspec `pfi-venv`, que no existe en esta máquina (`No such kernel named pfi-venv`) | `construir_comandos_pipeline()` corre `sys.executable -m jupyter nbconvert … --ExecutePreprocessor.kernel_name=python3`: el Python del mismo `.venv` de la API, sin depender del PATH ni del kernelspec (`760049f`) |
| 2 | 2 h 06 | `Auditoria2_cobertura_cruzada.ipynb` | asserts con conteos fijos de la corrida del 02/09 (`valid/ambos == 234`, `valid/solo_isoforest == 57`) | se quitaron (`cf72210`) |
| 3 | ~25 min | arranque de Fase2 | Claude Code cortó por RAM el shell padre; el proceso siguió pero no pudo abrir el paso siguiente | relanzado desde un shell nuevo (no es del código) |
| 4 | 1 h 51 | `Auditoria2` | asserts por categoría de volumen (`service_account` sin cobertura): con la clasificación por comportamiento hay cuentas de servicio por volumen que pasan a `valid` y sí tienen cobertura | queda solo la invariante "ningún usuario con LSTM sin ISO" (`9e4cbae`) |

En los intentos 2 y 4, **Fase1 a Fase5 corrieron completas** (Fase5 con determinismo). En cada corte, el respaldo de `correr_reentrenamiento()` **restauró los artefactos de la copia** y registró el fallo, como está diseñado (`historial_reentrenamientos` best-effort sin Postgres).

## Hallazgos para el código
1. RF-20 no podía terminar en esta máquina: lo cortaban los tres puntos de arriba (kernelspec y dos asserts). Los tres están corregidos y con tests donde aplica (`test_reentrenamiento_scheduler_decision.py`).
2. `history_store.contar_eventos_crudos()` levanta sin `SUPABASE_DB_URL` (no es best-effort como el resto de `history_store`): un reentrenamiento sin Postgres corta antes del pipeline. En producción hay Postgres; queda anotado.
3. Fase5 con determinismo y Fase1-4: ~1 h 50 en total con la máquina compartida; el corte por RAM de Claude Code es un riesgo real para corridas largas (se evita arrancando Claude Code con `CLAUDE_CODE_DISABLE_BG_SHELL_PRESSURE_REAP=1`).

## Pendiente (decisión del autor: no relanzar en este `/goal`)
La promoción de punta a punta (gate único sobre días reales, con el camino Markov si el flag está prendido en el entorno del proceso) queda como **primer paso del cuarto `/goal`** (`35_`), con los tres arreglos ya en el código. Unas 2 h de cómputo.
