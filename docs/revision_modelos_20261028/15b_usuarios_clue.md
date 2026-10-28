# F1b: usuarios de CLUE (2026-10-28)

Protocolo: `11_protocolo.md` §2. Script: `scripts/analysis/usuarios_f1b.py` (`perfil`, `u2u3`); regla en `scripts/_score_common.py::clasificar_comportamiento`; Fase2 detrás de `PFI_CLASIFICACION=comportamiento`. Salidas en `data/sandbox/20261028/f1b/`. Cifras [V] salvo marca. Antecedente: `19_revision_usuarios_clue.md`.

## U-1: regla de clasificación por comportamiento

**Revisión manual** de los 32 uids más cercanos a los cortes de la regla inicial (`frontera.parquet`: días, eventos por día, horas por día, % fuera de horario, % fin de semana, % de la hora modal, regularidad de la hora de inicio, tipos dominantes) y de todos los que cambian de categoría. No se miró ningún score ni etiqueta de benchmark. Ajustes a la regla inicial de `19_` y por qué:

| cambio | caso que lo motivó | lectura |
|---|---|---|
| (b) exige además ≥ 4 horas por día | `delicious-ivory-crocodile-textileengineer`: 1 h/día, 44 % fuera de horario, inicio irregular (29 % de días a la misma hora) | una persona que entra un rato de noche no es una tarea programada |
| (c) nueva: ≥ 10 h/día con un tipo ≥ 90 % | `icy-amaranth-cat-potter`: 12 h/día, 96 % `file_accessed`; `logical-coral-pig-warehouseman`: 92 % | cliente de sincronización o polling |
| (d) nueva: ≥ 90 % fuera de horario | `vast-fuchsia-lemur-screenprinter` (99,9 %), `purple-harlequin-cow-researcher` (98,9 %), que (b) con el corte de 4 h dejaba como humanos | tarea nocturna |
| (e) nueva: ≥ 1.000 eventos por hora activa | `steady-jade-leech-payrollsupervisor`: 12.363 eventos/día en 3 h | volumen que una persona no genera |

Regla final: máquina = ≥ 30 días activos y alguna de (a) mediana ≥ 18 h/día; (b) ≥ 40 % fuera de horario y ≥ 20 % en fin de semana con ≥ 4 h/día; (c); (d); (e). Menos de 20 eventos = `low_activity` (sin cambio). Los umbrales son juicio de revisión, sin calibración contra etiquetas [I].

**Efecto** (`reclasificacion.json`, `perfil_comportamiento.csv`):

| categoría actual (volumen) | humano por comportamiento | máquina por comportamiento |
|---|---|---|
| service_account (12) | 4 uids, 3,7 M eventos | 8 uids, 38,2 M eventos |
| valid (291) | 279 uids, 6,8 M eventos | 12 uids, 1,7 M eventos |

- Pasan a humanos (entran a entrenamiento): `stupid-orange-ant-tacker`, `horrible-moccasin-mole-licensing`, `central-silver-slug-zookeeper`, `ready-silver-angelfish-quarryworker`: los mismos 4 de `19_` H-1.
- Pasan a máquina (salen): `big-maroon-lynx-radiocontroller`, `chosen-bronze-egret-ticketagent`, `definite-apricot-haddock-bookmaker`, `icy-amaranth-cat-potter`, `individual-chocolate-swordtail-knitter`, `intact-gray-marlin-trademarkagent`, `logical-coral-pig-warehouseman`, `meaningful-blue-viper-tankerdriver`, `purple-harlequin-cow-researcher`, `smiling-lavender-guppy-herbalist`, `southern-peach-barracuda-aerobicinstructor`, `vast-fuchsia-lemur-screenprinter`.
- `steady-jade-leech-payrollsupervisor` queda como servicio por las dos reglas.

**Fase2:** sin el flag, el resultado es idéntico al actual (291 valid / 12 service / 617 low_activity); con `PFI_CLASIFICACION=comportamiento`, 283 / 20 / 617 (ejecución de las celdas 0-2 con y sin flag). El perfil se lee de `PFI_PERFIL_COMPORTAMIENTO` (default `data/sandbox/20261028/f1b/perfil_comportamiento.csv`), calculado sobre `data/processed/clean_*.parquet`, que conserva todas las categorías. Un uid sin perfil (nuevo, de `eventos_crudos`) cae a la regla por volumen. Se usa en el reentrenamiento de F3; sin reentrenar, producción no cambia.

## U-2: métricas sin víctimas automáticas (DEV; `u2u3.json`)

Markov afinado (F1) e híbrido de producción (`hibrido_decay`), ROC-AUC [IC 95 %]; recall con el umbral de máximo de percentiles fijado en F1 (FPR 5 % sobre todos los negativos DEV) y del híbrido ≥ 70:

| subconjunto | víctimas | Markov S1 sim. | híbrido S1 sim. | Markov S1 dis. | híbrido S1 dis. | recall candidato S1 sim./dis. | recall híbrido S1 sim./dis. | FPR candidato | FPR híbrido |
|---|---|---|---|---|---|---|---|---|---|
| todas | 60 | 0,824 | 0,585 | 0,872 | 0,685 | 0,363 / 0,634 | 0,121 / 0,085 | 5,0 % | 4,6 % |
| sin las 6 automáticas de H-2 | 54 | 0,806 [0,751–0,856] | 0,570 [0,505–0,627] | 0,860 [0,810–0,906] | 0,674 [0,601–0,746] | 0,342 / 0,631 | 0,133 / 0,090 | 5,35 % | 5,02 % |
| solo las 6 automáticas | 6 | 0,977 | 0,810 | 0,991 | 0,898 | 0,574 / 0,764 | 0,0 / 0,0 | 0,98 % | 0,0 % |

La ventaja del candidato se mantiene sin las cuentas automáticas: el recall en S1 casi no cambia (0,34/0,63) y la FPR sube 0,35 puntos, igual que la del híbrido (las cuentas automáticas casi no generan falsos positivos). HOLDOUT no se volvió a puntuar: el filtro sobre las cifras del 28/10 ya está en `19_` §5.

## U-3: FPR por patrón (período de test de ISO, días reales posteriores al 2021-08-02)

| patrón (regla U-1) | usuario-días | usuarios | FPR híbrido ≥ 70 | FPR candidato (máx. percentiles) |
|---|---|---|---|---|
| todos | 12.236 | 262 | 4,44 % | 4,54 % |
| humano | 10.601 | 254 | **5,12 %** | **4,90 %** |
| automático | 1.635 | 8 | 0,0 % | 2,20 % |

Con la regla de piso, la FPR del híbrido en el mismo período es 5,09 % (todos). El candidato tiene, para personas, una FPR un poco menor que la del sistema actual (4,90 % contra 5,12 %) con el umbral fijado en DEV. Los 481 usuario-días sin Markov (usuarios con menos de 3 días de historia) solo pueden alertar por ISO.
