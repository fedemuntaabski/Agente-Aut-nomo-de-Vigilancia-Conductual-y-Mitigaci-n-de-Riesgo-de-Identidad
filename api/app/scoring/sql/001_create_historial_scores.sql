-- Fase 9: histórico de solo-agregado (append-only) para graficar la
-- evolución del score en el dashboard. Redis sigue siendo la única fuente
-- de verdad operacional; esta tabla nunca se lee para calcular scoring.
--
-- Ejecutar UNA VEZ manualmente (SQL editor de Supabase o
-- `psql "$SUPABASE_DB_URL" -f 001_create_historial_scores.sql`). No hay
-- Alembic ni aplicación automática: proyecto de 2 personas, una sola tabla,
-- sin cambios de schema previstos. Si el proyecto creciera y necesitara
-- versionado real de schema, migrar a Alembic queda como deuda técnica.

CREATE TABLE IF NOT EXISTS historial_scores (
    id                  BIGSERIAL PRIMARY KEY,
    uid                 TEXT NOT NULL,
    fecha               DATE NOT NULL,          -- día calendario CERRADO (UTC)
    risk_score_hibrido  DOUBLE PRECISION,
    nivel_sugerido      TEXT,
    cobertura           TEXT NOT NULL,
    accion_sugerida     TEXT NOT NULL,
    cierre_de_dia       BOOLEAN NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (uid, fecha)
);

CREATE INDEX IF NOT EXISTS idx_historial_scores_uid_timestamp
    ON historial_scores (uid, fecha DESC);
