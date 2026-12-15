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
| 13:44 | control de calidad sin clave (`g_calidad_planilla.py`) | 16 de 19 positivos de E1 con confianza 1 o 2; 175 casos con comentario repetido (plantillas de días triviales) |
| 13:44 | `cruzar --entrega 1` y `--entrega 2` | positivos nuevos: 5 + 1; vigente 0 TP, 6 FP, 6 FN; acuerdo en repetidos kappa 0,89, acuerdo positivo 0,93 |
| 13:46 | `g_consolidar.py` (fase B) | reproduce R1 (11/94/3/295); pesos de la unión suman 6.132. Unión: TP 11, FP 100, FN 9, precision 0,099, recall 0,55 (pond. 0,21) |
| 13:47 | decisión conservadora | en la unión, los 40 repetidos cuentan con la etiqueta de la ronda 1 (la ciega va como sensibilidad); R1 con peso 1 (censo) y el bloque C de E1 con N_h' sin los días de E2 |
| 13:47 | planillas fuera de la raíz | sha de las copias en `G:\Analista` verificado antes de borrar |
| 13:48 | pedido del autor | verificado: ningún commit del goal tiene trailer ni menciones (grep 0); no hace falta rollback; el timer sigue activo |
| 13:49 | `g_errores.py` (fase C) | 7 de 9 FN son compartición pública; 57 de 100 FP son de U34; los 6 FP nuevos son días normales para el usuario |
| 13:55 | preregistro P1 a P6 (`02_preregistro.md`) | commiteado antes de medir |
| 13:51 | P2: `g_d2p_exclusiones.py` y re-puntuación DEV (`scores_rev_d2p`, 6.100 filas) | 1.116 exclusiones en 7 usuarios; U34 solo 30 |
| 13:52 | frío D4 (`d_frio.py --d4`) | 9,52 % (20/210) |
| 13:54 | frío P2 (`d_frio.py --exclusiones`) | 10,00 % (21/210) |
| 13:55 | `g_palancas.py` | D1 se confirma (R2: FP 6 → 1, TP =; E5 =); D1 + D4 pasa todo con 1 FP menos que D1; D2' y P4 no pasan E5; P5 sin margen 2× |
| 13:55 | decisión conservadora | demo de D1 + D4 no se re-corrió: un solo día ⇒ `nivel_decay = nivel` (`apply_temporal_decay`) |
| 13:56 | censo posible | 153 días post-corte con link público, 76 etiquetados, 77 sin etiquetar (25 usuarios) |
| 13:58 | E y F: `06_recomendaciones.md`, `07_cierre.md` | D1 y D5 al próximo goal; D4 opcional; D1b, D2', umbral único y supervisado descartados; compartición: falta evidencia |
| 13:58 | documentos actualizados | `05_propuestas.md`, `06_cierre.md` y `07_segunda_ronda.md` de la revisión; `estado_modelos.md`; `limitaciones.md`; `G:\pfi\plan_goal_implementacion_mejoras.md` |
| 13:59 | verificaciones | default intacto (`git diff 3e04b1b HEAD -- api/app/scoring scripts/_score_common.py models` vacío); `etiquetas_finales.csv` cbb8e5cc…; planillas fuera de la raíz; EC2 no tocada; commits sin trailers |
| 13:59 | cierre | push y cancelación del timer (job 4f0ecb27) |
