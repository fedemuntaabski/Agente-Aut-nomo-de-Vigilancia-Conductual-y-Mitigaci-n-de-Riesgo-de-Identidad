# Cierre: segunda ronda integrada y mejora de la matriz (07/12/2026)

Rama `etiquetado/matriz-confusion`. Plan: `G:\pfi\plan_goal_mejora_matriz.md`. Trabajo analítico: **no se cambió el default** (`api/app/scoring/`, `scripts/_score_common.py`, `models/` y `config_score_hibrido.json` intactos; solo se agregaron opciones a scripts de medición de `scripts/revision/`). HOLDOUT no se usó. AWS no se prendió.

## Resumen

**Matriz consolidada del vigente** (R1 ∪ R2, 962 casos, 20 positivos; `03_matriz_consolidada.md`):

| | TP | FP | FN | TN | precision | recall | F1 | MCC |
|---|---|---|---|---|---|---|---|---|
| sin ponderar | 11 | 100 | 9 | 842 | 0,099 (Wilson 0,056–0,169) | 0,550 (0,342–0,742) | 0,168 | 0,198 |
| ponderada (6.132 días DEV) | 11 | 100 | 41,1 | 5.979 | 0,099 (boot 0,045–0,217) | 0,211 (boot 0,035–0,833) | 0,135 | 0,134 |
| solo ronda 2 (ciega) | 0 | 6 | 6 | 547 | 0 (0–0,390) | **0** (0–0,390) | 0 | −0,011 |

- **La ronda 2 trajo 6 positivos nuevos, no los ~20 esperados, y el vigente no detectó ninguno.** Cinco son compartición pública con edición sobre contenido existente; el sexto, un borrado masivo de una cuenta que vuelve tras 8 semanas. Las 6 alertas del vigente sin etiqueta previa fueron FP (5 de U34).
- El recall de 0,786 de la ronda 1 estaba inflado por cómo se armó esa muestra. Con las dos rondas es 0,55 sin ponderar, y ponderado ≈ 0,21, con un IC que depende de un solo caso aleatorio.
- **Acuerdo de la analista** (40 repetidos, ciega contra con propuesta): kappa 0,89 (0,74–1), AC1 0,94, PABAK 0,93, acuerdo positivo 0,93. La etiqueta es estable y no es el techo.
- **Errores** (`04_errores.md`): U34 tiene 57 de 100 FP, y el 64 % de los FP son días normales para el usuario. El 78 % de los FN (7 de 9) son compartición pública, una semántica que el agregado no tiene: el IF los ve raros (`risk_iso` 92–97) y la calibración los deja en medio.

**Palancas** (`05_palancas.md`, preregistradas en `02_preregistro.md`):

| palanca | resultado | veredicto |
|---|---|---|
| D1 | confirmada con la ronda 2 ciega: FP de R2 de 6 a 1 sin perder TP; unión: FP 100 → 48, precision 0,099 → 0,186 (Δ +0,087, IC +0,003 a +0,159), recall igual | **implementar** |
| D5 | corrección sin efecto en la matriz | **implementar** |
| D1 + D4 | pasa todo; 1 alerta menos que D1; frío 9,52 % | opcional (decisión de política) |
| D1b | 25 FP en R2 | descartar |
| D2' | pierde un TP; casi no toca a U34 | descartar |
| umbral único | pierde 7 TP | descartar |
| supervisado | PR-AUC 0,25 (0,33 con compartición) contra 0,20; sin margen 2× | descartar por ahora |
| compartición sobre contenido existente | explicaría 7 de 9 FN, pero es la regla del protocolo y no existe en el host | falta evidencia: censo de los 77 días con link público sin etiqueta y segundo analista |

Recomendaciones completas en `06_recomendaciones.md`.

## Actualizado

- `docs/revision_modelos_20261207/05_propuestas.md` (sección "Ronda 2: confirmación"), `06_cierre.md` (§5) y `07_segunda_ronda.md` (resultado del procedimiento).
- `docs/contexto/estado_modelos.md` (etiquetado: dos rondas, métricas consolidadas) y `docs/contexto/limitaciones.md`.
- `G:\pfi\plan_goal_implementacion_mejoras.md`: fase 1 hecha; D1 confirmada y D5; D4 opcional; D2' descartada.

## Verificaciones finales

- Planillas: fuera de la raíz del repo (copias con el mismo sha en `G:\Analista\segunda_ronda\`); etiquetas congeladas en `reports/revision_modelos/f/`.
- `reports/matriz_confusion/etiquetas_finales.csv` sin tocar (sha `cbb8e5cc…`, verificado por `g_consolidar.py`).
- Default intacto: `git diff 3e04b1b HEAD -- api/app/scoring scripts/_score_common.py models` vacío.
- Commits del goal sin trailers ni menciones (grep vacío). EC2 no se tocó.
- Push hecho; timer cancelado al terminar.
