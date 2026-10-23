# Cómo continuar: pipeline 1→6 en sandbox, gate de la corrección de scalers y GPU

Estado al cortar (2026-10-23, ~15:35): rama `analysis/piloto-optc-controles`. Lo que ya está hecho y documentado está en `resumen_sesion_controles_optc_notebooks_20261023.md` y `auditoria_notebooks_20261023.md`. Esto cubre lo que quedó **pendiente** del goal: (1) ejecutar Fase1–6 de punta a punta con kernel limpio, (2) medir la corrección de la fuga de scalers con `puntuar.py` en DEV contra v1, (3) medir CPU contra GPU.

## Estado
| Pieza | Estado |
|---|---|
| Fase1 en sandbox (kernel limpio) | OK, 666 s (`data/sandbox/20261023/e2e_logs/progreso.log`) |
| Fase2 en sandbox | cortada a mitad (se repite entera, ~25 min) |
| Fase3–6 + refs, variante control (scalers globales) y variante `sct` (scalers solo-train) | sin correr |
| Flags en los notebooks | puestos: `PFI_USER_PROFILE`, `PFI_PROCESSED_DIR`, `PFI_DATA_PATH`, `PFI_LOW_MEM`, `PFI_SCALER_TRAIN_ONLY` (se aplican con `scripts/analysis/aplicar_flags_memoria.py`, idempotente) |
| WSL2 + TensorFlow GPU | listo: `G:\wsl\Ubuntu-22.04` (nada en C:), TF 2.16.1 ve la GTX 1660 SUPER usando `data/sandbox/20261023/wsl_env.sh` |
| Artefactos de producción | intactos (SHA-256 final = inicial); verificar de nuevo al terminar |

## Paso 1: pipeline de punta a punta (≈ 3,5 a 4 h, casi todo Fase5 en CPU, dos veces)
Desde la raíz del repo, en Git Bash, sin otras cosas pesadas abiertas (RAM libre ≥ 8 GB):

```bash
bash scripts/analysis/e2e_sandbox.sh > data/sandbox/20261023/e2e_stdout.txt 2>&1 &
tail -f data/sandbox/20261023/e2e_logs/progreso.log
```
- Es **reanudable**: salta los pasos con `FIN <paso> OK` en `progreso.log`; el paso cortado se repite entero. Si se corta durante Fase5 se pierde ese entrenamiento (1 a 1,5 h).
- Secuencia: `e2e` (Fase1→6 + `export_train_references.py`, scalers globales, es el v1 reentrenado = control del ruido de reentrenar) y `sct` (Fase3→6 + refs con `PFI_SCALER_TRAIN_ONLY=1`).
- Todo escribe en `data/sandbox/20261023/{e2e,sct}/`; mide RAM por notebook en `e2e_logs/ram_*.json`. Termina con `TODO OK` en `progreso.log`.
- Para detenerlo limpio (PowerShell): matar `bash.exe` que ejecuta `e2e_sandbox.sh` primero y después los `python`/`jupyter-nbconvert` del proyecto.
- Para empezar de cero: borrar `data/sandbox/20261023/e2e`, `sct` y `e2e_logs`.

## Paso 2: gate sobre DEV y CPU vs GPU (≈ 45 min, con la máquina en reposo)
```bash
bash scripts/analysis/post_e2e.sh
```
Corre `scripts/benchmark/gate_promocion.py` tres veces (control vs vigente, `sct` vs vigente, `sct` vs control; ~7 min cada una) y los tiempos/paridad del LSTM en CPU Windows, CPU WSL2 y GPU WSL2 (`tiempos_*.json`, `paridad_cpu_gpu.txt`). Las salidas del gate (`gate_*.log`) traen AUC media de los primarios sin país (S2_k2/k5/k10/S3) y FPR ≥ alto en negativos DEV. HOLDOUT nunca se usa.

## Paso 3: cerrar los documentos
1. Leer los tres `gate_*.log`: la diferencia `sct` vs control aísla el efecto de los scalers; `control` vs vigente es el ruido de reentrenar sin determinismo (Fase5 v1 no activa `enable_op_determinism`). Si `sct` no supera al control más allá de ese ruido, la fuga no justifica cambiar v1.
2. Verificar paridad de la base de datos limpia: comparar `data/sandbox/20261023/e2e/data/feature/*` y `e2e/processed` contra los de producción (`np.array_equal`, `DataFrame.equals`), igual que se hizo con Fase3. Fase1 reescribe `user_profile_entropy.csv` y puede diferir del versionado (675 contra 674 uids, ver `sesion_higiene_pipeline_20261006.md` hallazgo 5): anotarlo.
3. Agregar los resultados a `auditoria_notebooks_20261023.md` (§2 hallazgo 1 y 2: pasar de "sensibilidad" a "corrección medida"; §4 y §5 con RAM de Fase1–6 y tiempos CPU/GPU) y al resumen de sesión. No se promueve nada.
4. Confirmar SHA-256: `python scripts/optc/hash_artefactos.py data/sandbox/20261023/integridad_final2.json` y `cmp` contra `integridad_inicial.json`.
5. Si se quiere dejar WSL2 limpio: `wsl --unregister Ubuntu-22.04` y borrar `G:\wsl`.

## Archivos nuevos de este tramo (para commitear con el resto)
`scripts/analysis/e2e_sandbox.sh`, `scripts/analysis/post_e2e.sh`, `scripts/analysis/comparar_cpu_gpu.py`, este documento, y los cambios de flags en `scripts/Fase1_analisis.ipynb`, `Fase2_limpieza.ipynb`, `Fase3_engineering.ipynb` y `Fase6_score_hibrido.ipynb` (`aplicar_flags_memoria.py` actualizado).
