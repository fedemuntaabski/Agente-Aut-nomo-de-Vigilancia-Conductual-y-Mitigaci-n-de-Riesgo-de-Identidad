# Protocolo: pasada única por HOLDOUT del candidato ISO OR Markov (fijado el 2026-10-28, antes de mirar HOLDOUT)

Este documento y el código se commitean **antes** de ejecutar la pasada. El commit es la prueba de que nada se ajustó después.

## Candidato (fijado en DEV, `12_resultados_markov.md` §3 y §6)
- Markov: `scripts/analysis/markov_usuario.py`, modo `clue_online`. Orden 1, α = 1, perfil en línea con mínimo de 3 días, score `llr_markov` (contra la población de días ≤ 2021-08-02). Los días de un mundo se puntúan con el perfil anterior a T.
- ISO: `risk_iso` de producción (v1), tal como está en `data/benchmark/ampliado/scores_v1_holdout.parquet`, puntuado el 08/10.
- Combinación: alerta si `risk_iso > 91,8753` **o** `llr_markov > 0,341834`. Los umbrales salen de `data/sandbox/20261028/markov/umbrales_or_fijados_dev.json`: 65 % del presupuesto para ISO, FPR de la unión 5,0 % en los negativos DEV. **No se recalibran con HOLDOUT.**
- Referencia: híbrido de producción con decaimiento, nivel ≥ alto (`hibrido_decay >= 70`).

## Datos
- Víctimas HOLDOUT de `data/benchmark/ampliado/mundos.parquet` (`bench == "HOLDOUT"`), escenarios sin país: S1_similar y S1_disimil (métrica principal, historiales reales); S2_k2/k5/k10, S2_archivos_k10 y S3 (sensibilidad, sintéticos, rotulados).
- Negativos: días limpios de las víctimas HOLDOUT presentes en `scores_v1_holdout.parquet` con `world_id == -1`.

## Métricas (todas definidas acá)
- Recall de `or_iso_markov` y `hib_alto` por escenario, y FPR de ambos sobre los negativos HOLDOUT, con IC 95 % por bootstrap sobre víctimas (1.000 remuestreos, seed 42).
- ROC-AUC de `llr_markov` y `hibrido_decay` por escenario (IC bootstrap sobre víctimas).

## Criterio de lectura (fijado de antemano)
- **Confirma** si el recall del OR supera al híbrido en S1 similar y S1 disímil, con la FPR del OR ≤ FPR del híbrido + 0,01.
- En S2/S3 (sensibilidad) solo se reporta si el OR pierde más de 0,05 de recall contra el híbrido en algún escenario.

## Uso único
`python scripts/analysis/markov_usuario.py holdout_or`. El script se niega a correr si existe `data/sandbox/20261028/markov/HOLDOUT_USADO.json`. El uso queda registrado en `12_resultados_markov.md` con fecha y SHA-256 de la salida.

## Nota sobre la contaminación
El candidato no usa el LSTM, así que la contaminación in-sample del LSTM v1 (47 de 57 víctimas HOLDOUT) no lo afecta. ISO tiene split temporal limpio. El perfil Markov es en línea y solo usa días reales anteriores. Las víctimas HOLDOUT ya se usaron el 08/10 para medir v1 y v2, pero esta revisión nunca las miró.
