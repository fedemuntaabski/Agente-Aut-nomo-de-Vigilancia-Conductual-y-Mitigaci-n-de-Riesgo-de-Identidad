# Bitácora: goal mejora de modelos

Decisiones del autor (16/11): HOLDOUT (a) solo si hay promoción; regla de ubicación en `critico`; alcance M1–M4 + M7 + M8.

| hora | paso | avance | último push |
|---|---|---|---|
| 16/11 ~14:00 | M0 | Timer cada 20 min; rama `modelos/mejora`; `hash_inicial.txt` (15 archivos); `.env` local pasado de `markov` a `iso`; suites API 557 ok, agente 203 ok; RAM libre ~9 GB | 4d6f27c (en entrega/limpieza) |
| 16/11 ~14:45 | M1–M4, M7 (parcial) | M1 corregido, con regresión 0 diferencias. M2 negativo. M3 enmendado (7 tipos de compartición, sin `public_share_accessed`): pasa gate y precisión; falta el criterio 5 (demo) para promover. M4 negativo. M7: docstring y pruebas sin artefactos (cobertura de CI 85,55 % antes de las pruebas nuevas). Se corta por el presupuesto del autor. | este commit |
| 16/11 ~16:45 | M3 v7 criterio 5 | Demo sin VPN: candidato `critico` 90,48, vigente `alto` 89,50 (mismo guion). **M3 negativo**, respaldo restaurado, hash = inicial. Timer 20 min activo. | este commit |
| 16/11 ~16:46 | M7, M8 | Cobertura CI limpia 86,48 %; criterio de explicabilidad commiteado; replay M8 (6 shards, `mejora/m8/replay_m8.py`) en curso; `limitaciones.md` actualizado | 41c76dc |
| 16/11 ~16:47 | M8 | Replay M8 en curso (6 shards); suite agente 203 ok; plan del próximo goal (`plan_goal_mejora_modelos_3.md`) | 1733074 |
| 16/11 ~17:00 | cierre | El autor corta: sin promoción no hace falta el replay ni el frío. Hash final = inicial; suites API 563, agente 203; worktree `ci_wt` borrado; timer cancelado; `cierre.md` y `mejora_modelos_latex.tex` | este commit |

## Para retomar (próxima sesión)
1. Promover M3 v7: respaldar `data/sandbox/20261116/mejora/respaldo_vigente/` (ya está) y copiar desde `data/sandbox/20261116/mejora/m3/v7/cand/` estos 5 archivos: `scripts/models/isolation_forest.joblib`, `data/feature/scaler_isoforest.pkl`, `models/score_hibrido/{iso_train_reference.pkl,iso_calibracion.json,config_score_hibrido.json}`.
2. Criterio 5: API en 127.0.0.1:8011 con `SCORING_ADMIN_KEY` de prueba, agente `--allow-admin-key --dry-run-enforcement` y `demo_exfil.py` sin y con `--vpn RU`. Niveles desde el log del agente. Borrar después `C:\PFI_DEMO\*_override.txt`.
3. Si pasa: `run_regression_test.py --camino iso`, suites y `ensayo_demo_pep.py`. Si no: restaurar el respaldo y dejarlo como resultado negativo.
4. M7: volver a medir la cobertura de CI en un worktree limpio y medir la explicabilidad en el replay de M8.
5. M8: HOLDOUT (4.º uso, solo si se promovió), replay6 + frío, hash final, `estado_modelos.md`, `limitaciones.md` (agregar: la regla de ubicación es ruidosa en IAM-UEBA, 1,82 %, y en el host la red se mapea a `public_share_accessed`), `cierre.md` y el plan del próximo goal (M5, M6, techo `alto` en frío para el crítico).
6. Al terminar, borrar el worktree `git worktree remove` en el scratchpad `ci_wt`.
