-- RF-17: historial de cambios de politica (umbrales/acciones/reentrenamiento),
-- persistido para dejar de depender de sessionStorage (efimero, por pestaña).
-- Espejo de solo-agregado igual que historial_scores: Redis sigue siendo la
-- unica fuente de verdad operacional para la config vigente; esta tabla es
-- append-only, solo para auditoria.
--
-- Ejecutar UNA VEZ manualmente (SQL editor de Supabase o
-- `psql "$SUPABASE_DB_URL" -f 002_create_historial_politicas.sql`). Mismo
-- criterio que 001_create_historial_scores.sql: sin Alembic, proyecto chico.

CREATE TABLE IF NOT EXISTS historial_politicas (
    id          BIGSERIAL PRIMARY KEY,
    form        TEXT NOT NULL,          -- 'umbrales' | 'acciones' | 'reentrenamiento'
    actor       TEXT,                   -- etiqueta no verificada (no hay identidad real de usuario)
    before_json JSONB,
    after_json  JSONB NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_historial_politicas_created_at
    ON historial_politicas (created_at DESC);
