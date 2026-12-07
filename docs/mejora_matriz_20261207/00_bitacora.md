# Bitácora: segunda ronda integrada y mejora de la matriz (07/12/2026)

Plan: `G:\pfi\plan_goal_mejora_matriz.md`. Rama `etiquetado/matriz-confusion`. Goal analítico: no se toca el default, no se prende AWS, HOLDOUT no se usa.

| hora | paso | resultado |
|---|---|---|
| 13:43 | timer de 20 min (CronCreate, job 4f0ecb27) | creado como primer acto |
| 13:43 | sha256 de las planillas tal como llegaron | `planilla_ronda2_vani_1.csv` 42fca090…3e13; `planilla_ronda2_vani_2.csv` 25462008…fb3f |
| 13:43 | copia a `G:\Analista\segunda_ronda\entrega_N\planilla_ronda2_entrega_N.csv` | mismo sha |
| 13:43 | `f_procesar_planilla.py congelar --entrega 1` | 500 casos, 0 sin veredicto: 480 no_merece, 19 merece_revision, 1 no_se_puede_saber. `etiquetas_e1.csv` bc215fdc…25bb |
| 13:43 | `f_procesar_planilla.py congelar --entrega 2` | 100 casos, 0 sin veredicto: 99 no_merece, 1 merece_revision. `etiquetas_e2.csv` 9ab99766…6d |
| 13:43 | decisión conservadora | `reports/*` está en `.gitignore`; las salidas de `reports/revision_modelos/f/` se agregan con `git add -f`, igual que `b2_vigente/`. Las planillas crudas no se versionan (quedan en `G:\Analista`); las etiquetas congeladas contienen todos los campos de la analista |
