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

### 4.1 Reentrenamiento completo con los cambios juntos (`scripts/analysis/e2e_comp.sh`)

Fase2→6 + referencias + referencia Markov en `data/sandbox/20261028/comp/`, con `PFI_CLASIFICACION=comportamiento` (U-1), `PFI_SCALER_TRAIN_ONLY=1` (P-14), `PFI_DETERMINISTA=1` (R-7) y `PFI_LOW_MEM=1` (R-1); Fase1 se reusó del e2e del 23/10. Tiempos y pico de RSS [V, `comp/logs/ram_*.json`]:

| paso | segundos | pico RSS | nota |
|---|---|---|---|
| Fase2 | 1.112 | 2,36 GB | 283 valid / 20 service / 618 low_activity |
| Fase3 | 138 | 5,90 GB | |
| Fase4 | 22 | 0,35 GB | |
| Fase5 | **4.172** | 5,60 GB | con determinismo: **1,8-2,7 veces más lento** que sin él (1.567-2.280 s el 23/10) |
| Fase6 | 60 | 4,76 GB | 226 usuarios con cobertura completa, 675 parcial |
| referencias + Markov | 97 | — | Markov: 46 tipos, 7.202 transiciones, 43.427 días, nudos 89,0 / 97,4 / 99,5 |

El pipeline entero entra en 16 GB (pico 5,9 GB). **Costo de R-7:** el determinismo agrega ~30-45 min a Fase5; con el reentrenamiento automático en una ventana nocturna es aceptable, pero queda anotado.

**Errores encontrados y corregidos en esta corrida:**
- `scripts/analysis/medir_ram.py` no propagaba el código de salida del proceso medido: un paso fallido figuraba "OK" en `progreso.log`. Corregido (`sys.exit(p.returncode)`). Se revisaron las corridas e2e/sct del 23/10: todas con `exit 0`, sus resultados siguen valiendo [V].
- Fase6 reclasificaba los usuarios con la regla por volumen y chocaba con las secuencias de Fase3 (`assert sequence_uid_map <= valid_uids`) cuando Fase2 usaba la regla por comportamiento. Ahora las dos usan `_score_common.clasificar_usuarios()` (una sola definición; sin el flag, idéntico a antes: 291/12/617).
- Una celda ilustrativa de Fase6 (el usuario "sostenido" del ejemplo de decaimiento) suponía que existe un usuario con ≥ 30 % de días anómalos. Con la clasificación nueva no queda ninguno: eran las cuentas automáticas. Ahora cae al de mayor proporción; con los datos de siempre, igual que antes.

### 4.2 Gate sobre ese candidato (`SCORING_GATE=real`, `data/sandbox/20261028/gate_real_comp_vs_vigente.log`, 575 s)

| | candidato (comportamiento + scalers solo-train + determinismo) | vigente v1 |
|---|---|---|
| AUC media S1 sin país (similar / disímil) | **0,636** (0,576 / 0,695) | 0,629 (0,575 / 0,682) |
| FPR ≥ alto, días limpios DEV | 6,30 % | 5,57 % |
| AUC media S2/S3 (sensibilidad) | 0,767 | 0,773 |
| **gate real** | **promueve** (S1 +0,007; FPR +0,007, dentro de +0,01; S2/S3 −0,006, dentro de −0,05) | |
| gate RF-21 (S2/S3 primarios) | también promueve (0,767 ≥ 0,753; FPR ≤ 0,066) | |

**Lectura.** Es la **primera vez que un modelo genuinamente nuevo pasa el gate** (en sandbox, sin hot-swap). Es el v1 de siempre (ISO + LSTM): cambiar qué usuarios entrenan y cómo se escala no cambia la capacidad de detección (S1 +0,007, del orden del ruido). Lo que sí mueve la detección es el componente (Markov, `16_`). La FPR sube 0,7 puntos: está dentro del margen, pero conviene mirarla junto con la FPR por patrón (`15b_` U-3), porque las cuentas automáticas que salieron del entrenamiento eran las que menos falsos positivos daban. El SHA-256 de los 10 artefactos de cada rol queda en el log (R-10).

### 4.3 `post_e2e.sh` (control contra vigente, `sct`, tiempos CPU/GPU), re-ejecutado el 28/10 15:00-15:37

- `e2e_sandbox.sh` reanudado: salta todos los pasos (`TODO OK` del 28/10 10:11), el sandbox estaba cerrado.
- **Gates reproducibles:** los tres dan exactamente las mismas cifras que a la mañana (`07_` actualización) [V, `data/sandbox/20261023/gate_*.log`]:
  - **ruido de reentrenar** (control v1 reentrenado contra vigente): AUC media de primarios +0,0007 (0,7733 contra 0,7726), FPR +0,0004 (5,61 % contra 5,57 %): unas 30 veces por debajo del margen de 0,02;
  - **efecto de la corrección de scalers** (`sct` contra control): −0,0091 (0,7642 contra 0,7733), FPR −0,0003; 13 veces el ruido. Los tres promueven con el gate de RF-21.
- **Tiempos del LSTM:** CPU Windows, 1 época 68,9 s y puntuado del test 7,3 s (TF 2.16.1) [V, `tiempos_cpu_win.log`]. En WSL2 (CPU y GPU) el entorno `/root/tf` no puede cargar `lstm_autoencoder.keras`: su Keras rechaza `quantization_config` (versión distinta a la que guardó el modelo), así que no hay comparación CPU/GPU [V, `tiempos_wsl_*.log`]. No se arregla: la GPU solo serviría al LSTM, que se reemplaza (P-17).
