# RF-21: decisión de promoción ejecutada — corrida real 2026-08-23

Continúa `rf21_reporte_evidencia_corrida_real_20260823.md` y cierra el handoff de `rf21_handoff_decision_promocion_20260823.md`. Primera vez que `comparar_y_promover()` corre con métricas genuinamente recalculadas de un modelo genuinamente reentrenado (no fabricadas, no contra parquets sin cambios).

## 1. Comparación de discrepancias del regression test: histórico vs. hoy

Fuente histórica: `docs/general/rf19_validacion_e2e.md` (2026-08-22, confirmada idéntica en `sesiones_42.md`, `sesiones_43.md`, `sesiones_44.md`, `rf21_fix_ulp_comparacion.md`, `rf21_metricas_hotswap.md`). Fuente hoy: `rf21_reporte_evidencia_corrida_real_20260823.md`.

| uid | fecha | esperado (hist.) | esperado (hoy) | actual (hist.) | actual (hoy) | diff (hist.) | diff (hoy) | cambió? |
|---|---|---|---|---|---|---|---|---|
| digital-harlequin-possum-procuratorfiscal | 2020-05-15 | 97.198663 | 97.198663 | 95.104571 | 95.104571 | 2.094091 | 2.094091 | no |
| digital-harlequin-possum-procuratorfiscal | 2020-05-19 | 96.917058 | 96.917058 | 92.935623 | 92.935623 | 3.981435 | 3.981435 | no |
| digital-harlequin-possum-procuratorfiscal | 2020-05-20 | 97.007119 | 97.007119 | 92.378101 | 92.378101 | 4.629019 | 4.629019 | no |
| digital-harlequin-possum-procuratorfiscal | 2020-05-22 | 96.700776 | 96.700776 | 90.826723 | 90.826723 | 5.874053 | 5.874053 | no |
| digital-harlequin-possum-procuratorfiscal | 2020-09-08 | 98.742049 | 98.742049 | 97.725902 | 97.725902 | 1.016147 | 1.016147 | no |
| big-maroon-lynx-radiocontroller | 2022-09-29 | 31.421232 | 30.194238 | 49.269925 | 49.632272 | 17.848694 | 19.438034 | **sí** |

**Mismos 6 uid+fecha** en ambas corridas — ninguna discrepancia nueva en uid+fecha distintos.

5 de 6 filas (todas `digital-harlequin-possum-procuratorfiscal`) son **idénticas byte a byte** al histórico — deuda preexistente de Fase 2a, no tocada por el modelo nuevo.

1 de 6 filas (`big-maroon-lynx-radiocontroller` 2022-09-29) **cambió en ambos lados**: `esperado` (offline, Fase6 con modelo nuevo) bajó de 31.421232 a 30.194238; `actual` (API online, también con modelo nuevo) subió de 49.269925 a 49.632272; el diff creció de 17.848694 a 19.438034. Es la única fila donde el modelo genuinamente nuevo es visible en la regresión — confirma la hipótesis del handoff: **mismo problema estructural preexistente, amplificado por el modelo nuevo en 1 de 6 filas, sin casos nuevos.**

## 2. comparar_y_promover() — resultado real (no simulado, no fabricado)

Script scratch, no commiteado, ejecutado con `.venv/Scripts/python.exe` contra Postgres real (Supabase session pooler). Fuente de las métricas: `scripts/models/isoforest_test_results.parquet` y `scripts/models/lstm_test_results.parquet`, ambos generados por la corrida real de hoy (Fase4/Fase5 sobre `clue_combinado.json`) — sin recalcular nada, `calcular_metrica_iso()`/`calcular_metrica_lstm()` leen esos archivos tal cual.

**Estado antes** (`metricas_modelo`, vigentes):
| id | modelo | metrica_valor | cantidad_muestras | es_vigente |
|---|---|---|---|---|
| 15 | iso | 0.00792807519411524 | 12235 | True |
| 16 | lstm | 0.11553501607593 | 37254 | True |

`id(artifacts)` antes: `2345780706768`.

**`write_reentrenamiento_log`**: fila nueva `historial_reentrenamientos` id=**14**, `fecha=2026-08-23`, `actor=manual-corrida-real`, `cantidad_eventos=50522931` (conteo real de líneas de `data/clue_combinado.json`, JSONL 1 evento/línea).

**`comparar_y_promover(14)`**:
```
promovio: False
detalle: iso: 0.007928 -> 0.007928 (mejora, pero el otro lado no); lstm: 0.115535 -> 0.124841 (rechazado, empeora)
```

- iso: `0.00792807519411524` (nuevo) vs `0.00792807519411524` (vigente) — empate exacto tras redondeo a 6 decimales → `mejora=True`, pero no alcanza porque el criterio exige que **ambos** lados mejoren.
- lstm: `0.124840552070968` (nuevo) vs `0.11553501607593` (vigente) — empeora (+0.0093, reconstruction error más alto) → `mejora=False`.
- `promueve = all(...)` → **False**. No se llamó `reload_artifacts()`.

`id(artifacts)` después: `2345780706768` — **idéntico**. Confirma sin hot-swap.

**Estado después** (`metricas_modelo`, todas las filas):
| id | modelo | metrica_valor | cantidad_muestras | es_vigente |
|---|---|---|---|---|
| 15 | iso | 0.00792807519411524 | 12235 | True (sin cambios, sigue vigente) |
| 16 | lstm | 0.11553501607593 | 37254 | True (sin cambios, sigue vigente) |
| 19 | iso | 0.00792807519411524 | 12235 | False (nueva, persistida pero rechazada porque el otro lado bloqueó) |
| 20 | lstm | 0.124840552070968 | 37254 | False (nueva, rechazada — empeora) |

`historial_reentrenamientos` id=14: `variacion_metrica` actualizado con el `detalle` real de arriba (vía `update_variacion_metrica`).

**Conclusión**: el modelo reentrenado hoy **no calificó para promoción**. Único bloqueante: LSTM, reconstruction error empeoró +0.0093 respecto al vigente. IsoForest solo, hubiera calificado (empate). Artifacts en producción siguen siendo los mismos de antes de esta sesión (`_artifacts` sin reasignar).

## 3. export_train_references.py — no ejecutado

Pendiente identificado, no corrido en esta sesión. Solo relevante si en algún momento se promueve un modelo — hoy, según el resultado de la sección 2, **no correspondía** ejecutarlo (no hubo promoción, no hubo hot-swap).

## 4. Bug exit-code `run_regression_test.py` — diagnóstico

`run_regression_test.py:242-246` funciona correctamente: llama `sys.exit(1)` cuando `all_errors` no está vacío, y el texto `FALLO: 6 discrepancia(s)...` se imprimió en la corrida de hoy — confirma que esa rama efectivamente ejecutó.

Grep confirmado sobre todo el repo: **no existe ningún wrapper/subprocess dentro del código del proyecto** que invoque este script y pueda estar mal-interpretando su código de salida — no aparece en `reentrenamiento_scheduler.py` ni en ningún otro módulo de `api/`/`agent/`/`scripts/`. El script siempre se invoca directo (`python scripts/run_regression_test.py`), nunca subprocess-wrapped desde código de la app.

**Conclusión**: la discrepancia `exit code 0` reportada no es un bug del repo — ocurre en el wrapper de tarea en background del entorno/harness de ejecución (fuera del código del proyecto), no en `run_regression_test.py`. El texto impreso (`FALLO: ...`) sigue siendo la fuente de verdad del resultado, independiente de ese código de salida. No requiere fix de código — si se quiere abordar, es un ajuste del harness, no de este repo.

## No hecho en esta sesión

- No se corrió `export_train_references.py` (sección 3).
- No hot-swap, no cambio de artifacts en memoria (confirmado por `id()`).
- No commit.
