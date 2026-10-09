# Resumen de sesión: revisión del entrenamiento de modelos (2026-10-06)

**Rama:** `analysis/revision-entrenamiento-modelos`, creada desde `integracion/plan-b-75` (la rama de feature más reciente). Sin commits ni push.

## Qué se hizo
- Lectura de las celdas de código y de los outputs clave de `Fase1`–`Fase6`.
- Lectura de los servicios de scoring de la API (`artifacts.py`, `features.py`, `isoforest_service.py`, `lstm_service.py`, `hybrid_service.py`, `coverage.py`, `explainability.py`, `metricas_service.py`, `reentrenamiento_scheduler.py`), de `scripts/_score_common.py`, `_audit_common.py`, `export_train_references.py`, `export_clue_combinado.py` y de `agent/collectors.py`.
- Comparación por hash de los artefactos actuales contra `scripts/models_backup_pre_corrida_20260901/`.
- Consulta de la descripción oficial de CLUE-LDS en Zenodo, para saber si trae etiquetas.
- Dos análisis ad-hoc de solo lectura (<2 min cada uno), con scripts guardados en el scratchpad de la sesión, fuera del repo:
  1. IsoForest y referencias: tasas train/test, desvío de `iso_train_reference.pkl` contra el modelo en disco, leakage del scaler, correlación ISO–LSTM por uid y confusión del risk LSTM con el volumen de actividad.
  2. LSTM sobre 3.000 secuencias de test: normas del embedding, descomposición del error por feature y ablación de orden temporal.

## Resultado
Ver `docs/analysis/diagnostico_entrenamiento_modelos.md`. Lo más importante:
- No existe ninguna medida de detección, y RF-21 decide por ruido.
- Las referencias de percentil no se regeneran al reentrenar, y en disco quedó el modelo rechazado del 02/09.
- El error del LSTM está dominado por `country_changed` (66,7%), el orden temporal casi no aporta y su risk correlaciona −0,68 con el volumen de actividad.

## Archivos tocados
- `docs/analysis/diagnostico_entrenamiento_modelos.md` (nuevo)
- `docs/analysis/resumen_sesion_revision_entrenamiento_20261006.md` (nuevo, este archivo)

No se modificaron notebooks, código, artefactos, Redis ni Postgres. No se reentrenó nada.
