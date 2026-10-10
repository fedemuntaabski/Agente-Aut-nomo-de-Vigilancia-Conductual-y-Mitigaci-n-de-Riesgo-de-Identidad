-- RF-21, gate de promocion sobre el benchmark DEV (sesion 2026-10-08, ver
-- docs/analysis/sesion_cierre_modelos_20261008.md). Extiende metricas_modelo
-- de la forma minima para registrar, por cada reentrenamiento evaluado, las
-- metricas del candidato y del vigente y el motivo de la decision.
--
-- Filas nuevas: modelo = 'benchmark_dev', rol = 'candidato' | 'vigente',
-- metrica_valor = AUC media del hibrido en los primarios sin pais,
-- cantidad_muestras = dias negativos DEV, metricas = detalle (AUC por
-- escenario, FPR >= alto, n), motivo = texto de la decision. En un fail-safe
-- (faltan mundos, corte distinto, puntuado fallido) se inserta solo la fila
-- del candidato con metrica_valor/cantidad_muestras NULL y el motivo.
-- es_vigente sigue marcando la fila del set cargado en la API.
--
-- Las filas viejas ('iso' | 'lstm', criterio anterior <=) quedan como
-- historial, sin migrar.
--
-- Ejecutar UNA VEZ manualmente (SQL editor de Supabase o
-- `psql "$SUPABASE_DB_URL" -f 010_metricas_modelo_gate_benchmark.sql`).
-- Idempotente. Sin Alembic, mismo criterio que 001-009. Hasta que se corra,
-- history_store.write_metrica_modelo() falla best-effort (queda en el log).

ALTER TABLE metricas_modelo
    ALTER COLUMN metrica_valor DROP NOT NULL,
    ALTER COLUMN cantidad_muestras DROP NOT NULL,
    ADD COLUMN IF NOT EXISTS rol      TEXT,   -- 'candidato' | 'vigente' (NULL en filas viejas)
    ADD COLUMN IF NOT EXISTS metricas JSONB,
    ADD COLUMN IF NOT EXISTS motivo   TEXT;
