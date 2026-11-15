-- HU-15: persiste la explicacion (FeatureContribucion list) y el motivo del
-- score TAL COMO ERAN al cierre de cada dia -- hoy `historial_scores` solo
-- guarda el resultado numerico/nivel, la explicacion solo existe en vivo
-- (recalculada en GET /usuarios/{uid}/score). No se recalcula nunca contra
-- un modelo mas nuevo (ver RF-21, metricas_modelo/hot-swap en docs/contexto/glosario_dominio.md):
-- se captura en el momento del evento y viaja tal cual hasta esta tabla.
--
-- Ejecutar UNA VEZ manualmente (SQL editor de Supabase o
-- `psql "$SUPABASE_DB_URL" -f 009_add_explicacion_historial_scores.sql`).
-- Mismo criterio que 001-008: sin Alembic, ALTER TABLE directo.

ALTER TABLE historial_scores ADD COLUMN IF NOT EXISTS explicacion JSONB;
ALTER TABLE historial_scores ADD COLUMN IF NOT EXISTS motivo TEXT;
