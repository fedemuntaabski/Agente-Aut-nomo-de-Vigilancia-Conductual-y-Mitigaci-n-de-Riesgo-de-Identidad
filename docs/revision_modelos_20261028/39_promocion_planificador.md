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

## Reintento de punta a punta (cuarto `/goal`, 30/10, 06:20-08:50) [V]
Misma copia, actualizada con `git archive HEAD` (`aa2572e`), con `markov_reference.json` (faltaba) y `SCORING_TERCER_MODELO=markov` en el driver, para que el gate puntúe el camino de producción local. Claude Code arrancado con `CLAUDE_CODE_DISABLE_BG_SHELL_PRESSURE_REAP=1`. Protocolo: `11d_`.

**Terminó y promovió, por primera vez: 2 h 30 (8.995 s; pipeline 1 h 57, gate 32 min).** `resultado.json`: `exito_pipeline=true`, `promovio=true`. Log: `data/sandbox/20261029/h4/correr_h4.log`.

| criterio del gate (días reales DEV post-corte, camino Markov) | candidato | vigente | máximo | resultado |
|---|---|---|---|---|
| FPR ≥ alto | 4,64 % | 4,76 % | 5,76 % | ok |
| p90 de la FPR semanal | 7,81 % | 7,69 % | 8,69 % | ok |

- Candidato y vigente coinciden en el nivel del 96,1 % de los 5.650 usuario-días; crítico 0,07 % contra 0,09 %.
- Hot-swap aplicado **dentro de la copia**. **Producción no cambió**: SHA-256 de los 9 artefactos iguales (`data/sandbox/20261030/hash_inicial.json` y `hash_h4_fin.json`) y `markov_reference.json` igual. El candidato queda en la copia; pasarlo a producción lo decide el autor.
- Las escrituras a Postgres (`metricas_modelo`, `historial_reentrenamientos`) fallaron de forma best-effort, como se esperaba en el sandbox: la fila `benchmark_dev` sigue sin existir en Supabase.

## Diferencia con `43_` (4,48 % sobre 6.132 días), explicada
El gate midió **59 de los 63 usuarios DEV** (5.650 días). Con `PFI_CLASIFICACION=comportamiento`, 4 usuarios DEV pasan a `service_account` (`big-maroon-lynx-radiocontroller`, `intact-gray-marlin-trademarkagent`, `meaningful-blue-viper-tankerdriver`, `smiling-lavender-guppy-herbalist`) y salen de `clean_*`; población 900 uids contra 908 [V]. Esos 4 aportan 482 días con muy pocas alertas (1,0 % en la versión de `43_` sin corregir), así que quitarlos sube la FPR: ~4,8 % estimado desde 4,48 % [I], coherente con el 4,76 % medido. No es un cambio de modelo. Candidato y vigente se comparan sobre los mismos días.

**Limitación nueva**: `puntuar.py` no avisa si un usuario del manifest no aparece. Con esa clasificación el gate evalúa 59 de 63 sin decirlo. No altera esta comparación, pero el número no es directamente comparable con `43_`.

## Alcance de lo demostrado
Se ejercitó el camino completo con un modelo nuevo (RF-20/21). El gate es de no inferioridad en FPR: **no prueba que el candidato detecte mejor** (no hay etiquetas, `35_`). La mejora de 0,12 puntos está dentro del margen de 1 punto; no es evidencia de que sea mejor.
