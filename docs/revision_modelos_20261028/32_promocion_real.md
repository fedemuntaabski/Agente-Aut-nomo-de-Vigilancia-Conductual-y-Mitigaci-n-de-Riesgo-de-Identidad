# G6: reentrenamiento — FPR del candidato `comp`, camino del flag y partición por origen (2026-10-28)

Cifras [V] salvo marca. Insumo: el candidato `data/sandbox/20261028/comp` (clasificación por comportamiento + scalers solo-train + determinismo), que pasó los dos gates (`17_` §4.2).

## 1. Por qué la FPR del candidato sube 0,7 puntos (6,30 % contra 5,57 %)

El `scores_gate_candidato.parquet` del 28/10 lo pisaron los gates posteriores (`post_e2e.sh`), así que se re-puntuó el candidato: `puntuar.py --run ampliado --artifacts-dir data/sandbox/20261028/comp --tag g6_comp` (278 s; chequeo LSTM contra Fase5: diferencia 0). Reproduce las cifras del gate: **6,30 % contra 5,57 %** en los 6.127 días limpios post-corte de las 62 víctimas DEV. Script: `scripts/analysis/fpr_por_patron_comp.py` → `data/sandbox/20261028b/g6/fpr_por_patron.json`. Patrón: máquina = reclasificación de `15b_` (`reclasificacion.json`).

| | días | uids | FPR candidato | FPR vigente | FP candidato − vigente |
|---|---|---|---|---|---|
| humano | 5.603 | 56 | 6,89 % | 6,09 % | +45 |
| máquina | 524 | 6 | 0,00 % | 0,00 % | 0 |
| total | 6.127 | 62 | 6,30 % | 5,57 % | +45 |

**Lectura.** La subida **no** viene de las cuentas automáticas (ni el vigente ni el candidato les dan un solo falso positivo): son 45 días más de **humanos**, repartidos (los que más suben: `varying-pink-bobcat-…` +10, `light-fuchsia-cattle-…` +6, `thirsty-pink-scorpion-…` +3). La hipótesis de `17_` ("salieron del entrenamiento las automáticas que menos FP daban") no se sostiene: lo que cambia es que el candidato entrena con 4 humanos intensos más, y su ISO se vuelve algo más estricto con los humanos activos [I]. Sigue dentro del margen del gate (+0,01).

## 2. El camino del flag Markov sobre el candidato

`scripts/analysis/markov_pipeline_variantes.py g6_comp` (mismo cálculo que la API con `SCORING_TERCER_MODELO=markov`, ISO del candidato) → `data/sandbox/20261028b/g3/variantes_dev_g6_comp.json`:

| | FPR | S1 disímil | S1 similar | S2 k5 (sens.) | S3 (sens.) |
|---|---|---|---|---|---|
| flag con ISO vigente (`30_`) | 4,42 % | 0,589 | 0,359 | 0,12 | 0,613 |
| **flag con ISO candidato `comp`** | **4,59 %** | **0,593** | **0,372** | 0,11 | 0,622 |
| flag sin decaimiento, ISO `comp` | 4,67 % | 0,610 | 0,376 | 0,14 | 0,641 |
| v1 vigente sin flag (`16_`) | 5,57 % | 0,113 | 0,122 | 0,25 | 0,285 |

Con el flag, el candidato nuevo da lo mismo que el ISO vigente (diferencias ≤ 0,02, del orden del ruido de reentrenar, `17_` §4.3): **la recomendación de `27_` de prender clasificación por comportamiento junto con el Markov se sostiene** y la subida de FPR del §1 desaparece con el flag (4,59 % < 5,57 %). Con el umbral móvil, en cambio, el candidato da FPR 2,6 % y S1 0,36: el cuantil se calcula sobre la población y el ISO del candidato desplaza a toda la población hacia arriba, así que el umbral sube [I]; es otra razón para no atar el nivel al umbral móvil sin medir por modelo.

**Extender `puntuar.py`** para que el gate puntúe el camino del flag: con este script ya hay una forma reproducible de medirlo (ISO del candidato + Markov). Integrarlo al gate (`gate_promocion.py` / `metricas_service`) queda pendiente: depende de que el autor decida prender el flag (si no, el gate debe seguir midiendo v1, que es lo que corre).

## 3. `correr_reentrenamiento()` de punta a punta desde el planificador

**No se corrió en este `/goal`**: Fase1-6 completo con determinismo tarda > 2 h (Fase5 sola, 4.172 s, `17_` §4.2) y el `/goal` tenía 1 h 45 en total. Lo que haría falta, ya preparado: copia del repo con `SCORING_REPO_ROOT` apuntando a ella (`paths.py` lo soporta), `SCORING_GATE=real`, `PFI_CLASIFICACION=comportamiento`, `PFI_SCALER_TRAIN_ONLY=1`, Redis falso, `SUPABASE_DB_URL=` vacío (la fila de `historial_reentrenamientos` falla best-effort) y lanzar `scripts/run_reentrenamiento_task.py`. Es el único paso del plan que ejercita RF-21 por el planificador (objetivo 6) y sigue pendiente.

## 4. Partición del reentrenamiento por origen (R-6)

- `scripts/export_clue_combinado.py`: `PFI_ORIGEN_REENTRENAMIENTO=clue` arma el archivo de entrenamiento **solo con CLUE** (no lee `eventos_crudos`, no mezcla telemetría de host con logs de nube); default `combinado` = comportamiento de siempre. Valor inválido → error explícito.
- Tests (`api/tests/test_export_clue_filtro.py`): default combinado; con `clue` no abre Postgres y el archivo es byte a byte `clue.json`.
- Lo que **no** se hizo, por ser decisión de arquitectura (P-03): un segundo pipeline para el dominio host con su propio set de artefactos y la elección del set por `uidType`/origen en la API. Hoy no hay datos de host con volumen para entrenarlo (LANL 2017 no está; OpTC sin el 23/09 ni los benignos).
