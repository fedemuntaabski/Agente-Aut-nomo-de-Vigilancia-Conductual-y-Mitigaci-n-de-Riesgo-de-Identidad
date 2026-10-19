# RF-21 — Segundo intento de promoción real (2026-09-02)

## Contexto

Repetición del intento de `docs/general/rf21_promocion_real_rechazada_20260823.md` (2026-08-23), con más eventos acumulados en `eventos_crudos` (replays y tests, ver §1) desde entonces (92 vs 30). Objetivo: ver si esta vez `comparar_y_promover()` promueve un modelo genuinamente nuevo. **Resultado: rechazado de nuevo, ambas métricas peor que la vigente.**

## Qué se hizo, en orden

1. **Re-export** `scripts/export_clue_combinado.py` corrido de nuevo → `data/clue_combinado.json` reconstruido: 50.522.931 líneas de CLUE-LDS real (`clue.json`) + 92 de `eventos_crudos` (antes 30; corrección 2026-10-17: 27 replays de CLUE-LDS de la prueba de regresión + 65 eventos de test, ninguno de actividad real de un usuario — `docs/verificacion/C2_datos_v1.md`) = 50.523.023 líneas totales. Concatenación simple, sin dedup (comportamiento ya validado, sin cambios).
2. **`scripts/Fase1_analisis.ipynb`**: `DATA_PATH` ya apuntaba a `clue_combinado.json` (cambio sin commitear de una sesión anterior) — confirmado, no tocado.
3. **Fase1 → Fase5** corridas vía `jupyter nbconvert --execute --inplace` en orden, sin tocar lógica. Todas OK a la primera.
4. **Fase6 rompió dos veces** por asserts de sanity-check con población hardcodeada, calibrados contra el `clue.json` puro — **no es lógica de negocio ni de scoring, es validación de conteo de uids**:
   - Cell 2 (ya traía un fix de sesión previa, comentario fechado): `assert len(cobertura_parcial_uids) == 675` — este ya estaba bien.
   - Cell 23: `assert df_b["uid"].nunique() == 674` (desalineado) → bump a `675`, con OK explícito del autor.
   - Cell 37: `assert n_parcial == esperado_parcial == 674` (literal desalineado, además cruza contra `reports/auditoria_pre_score_hibrido/02_cobertura_cruzada/tabla_cobertura.csv`) → literal bump a `675`, y el CSV se regeneró corriendo `scripts/Auditoria2_cobertura_cruzada.ipynb` (con OK explícito del autor: "regenerar el CSV" en vez de solo relajar el assert).
   - Verificado: `675 = valid.solo_isoforest(57) + low_activity.solo_isoforest(618)` en el CSV regenerado — consistente.
   - Fase6 corrió OK en el tercer intento.
5. **Métricas nuevas vs vigentes** (script ad-hoc, no forma parte del repo, corrido contra Postgres real vía `metricas_service.calcular_metrica_iso/lstm()` + `comparar_y_promover()`):

   | modelo | vigente | nuevo | veredicto |
   |---|---|---|---|
   | iso (tasa anomalías) | 0.007928 | 0.008091 | peor |
   | lstm (reconstruction error) | 0.115535 | 0.122532 | peor (delta +0.0070, similar orden de magnitud al +0.0093 del intento del 23/08) |

6. **`comparar_y_promover(reentrenamiento_id=17)`**: `promovido=False`. Sin hot-swap (`reload_artifacts()` no corrió). Fila nueva en `historial_reentrenamientos` (`id=17`, `actor="manual-corrida-real"`, `cantidad_eventos=92`, `variacion_metrica` con el detalle real de la comparación).
7. Fase4/Fase5 **sí sobreescribieron** `scripts/models/isolation_forest.joblib` y `lstm_autoencoder.keras` en disco (comportamiento normal del pipeline, sin gate de promoción) — pero como no promovió, esos son ahora los artefactos "en disco" aunque **no son los vigentes que la API serviría** (la fila `es_vigente=True` en Postgres sigue siendo la vieja, del 22/08). Si la API arrancara hoy con `load_artifacts()` sin pasar por `bootstrap_metricas_vigentes()`, cargaría estos archivos nuevos (peores) desde disco sin saber que fueron rechazados — mismo riesgo ya conocido de la arquitectura, no nuevo de esta sesión.
8. No se corrió `run_regression_test.py` (plan: solo si promovía).

## Qué NO se tocó

- Lógica de negocio/scoring de ningún notebook.
- `w_iso`, `vida_media_dias`, umbrales, regla de piso.
- `api/app/scoring/*.py` (solo lectura, vía script ad-hoc).
- Nada se commiteó ni pusheó (pedido explícito del autor).

## Estado del repo al cierre de la sesión

`git status --short`:
```
M data/user_profile_entropy.csv
M scripts/Auditoria2_cobertura_cruzada.ipynb
M scripts/Fase1_analisis.ipynb
M scripts/Fase2_limpieza.ipynb
M scripts/Fase3_engineering.ipynb
M scripts/Fase4_forest.ipynb
M scripts/Fase5_autoencoders.ipynb
M scripts/Fase6_score_hibrido.ipynb
```
(outputs de la corrida real, incluye los 2 asserts parcheados en Fase6). `data/clue_combinado.json`, los parquets/joblib/keras en `scripts/models/`, y `tabla_cobertura.csv` se regeneraron en disco pero están gitignored — no aparecen en el status.

## Relevante para la próxima sesión / próximo intento

- **El patrón de asserts hardcodeados en Fase6 (cell 2/23/37) va a romper de nuevo** cada vez que `eventos_crudos` crezca lo suficiente como para mover el conteo de `cobertura_parcial_uids` — es esperable, no un bug. El comentario en cell 2 ya lo avisa: "si vuelve a cambiar, verificar la causa antes de ajustar el número". La causa siempre va a ser la misma (más eventos reales → más uids nuevos en el bucket `low_activity`/parcial) salvo que aparezca algo raro — en ese caso sí investigar antes de bumpear a ciegas.
- **Regenerar `tabla_cobertura.csv` requiere correr `Auditoria2_cobertura_cruzada.ipynb`** (no `Auditoria1`) — depende solo de outputs de Fase1-3 ya frescos, no de Auditoria1. Ver `docs/general/mapa_dependencias_notebooks_orden_ejecucion.md`: única relación proceso←auditoria es Fase6←Auditoria2.
- **Segundo rechazo consecutivo con datos reales combinados**: con solo 30-92 eventos capturados (replays y tests, no actividad real) sobre 50.5M de CLUE-LDS, la proporción sigue siendo demasiado chica para mover la media poblacional en la dirección correcta — coherente con el diagnóstico de viabilidad ya documentado (`docs/general/rf21_diagnostico_viabilidad_promocion_real_20260830.md`). Insistir con este mismo camino (más eventos reales append-only) probablemente siga sin promover salvo un salto de escala de órdenes de magnitud. La idea futura ya anotada ahí (comparar contra un subconjunto de test 100% real en vez de la población completa) sigue siendo la única vía evaluada que podría cambiar el resultado — sin desarrollar todavía.
- Script ad-hoc usado para correr `comparar_y_promover()` manualmente (fuera del repo, en el scratchpad de la sesión) — no quedó guardado en el proyecto. Si hace falta repetir esto sin pasar por el scheduler completo, el patrón es: `load_dotenv(.env)` antes de importar `app.scoring.history_store`/`metricas_service` (histoy_store lee `SUPABASE_DB_URL` a nivel de módulo), `import tensorflow` antes que nada por el orden de DLLs en Windows (mismo gotcha que `run_regression_test.py`), y `history_store.write_reentrenamiento_log(...)` antes de `metricas_service.comparar_y_promover(reentrenamiento_id)` para que quede loggeado en `historial_reentrenamientos` con `actor="manual-corrida-real"`.
