-- Fase 2b: drift alert del baseline personal por-uid (ver drift_service.py
-- y docs/general/diagnostico_baseline_personal_por_usuario.md, Opcion 4).
-- Cada fila es un hallazgo de corrimiento >DRIFT_THRESHOLD_STD desvios
-- estandar respecto al ancla anterior, detectado al rotar el ancla cada
-- DRIFT_ROTATION_DAYS dias. Es una capa de auditoria/visibilidad -- no
-- bloquea nada ni dispara ningun reset automatico del baseline.
--
-- Mismo criterio que 001/002/003: append-only, Redis sigue siendo la unica
-- fuente de verdad operacional, esta tabla es solo historial.
--
-- Ejecutar UNA VEZ manualmente (SQL editor de Supabase o
-- `psql "$SUPABASE_DB_URL" -f 004_create_drift_alerts.sql`).
-- Sin Alembic, mismo criterio que 001/002/003.

CREATE TABLE IF NOT EXISTS drift_alerts (
    id               BIGSERIAL PRIMARY KEY,
    uid              TEXT NOT NULL,
    fecha            DATE NOT NULL,          -- fecha del evento que disparo la rotacion
    lado             TEXT NOT NULL,          -- 'iso' | 'lstm'
    features         JSONB NOT NULL,         -- [{"feature": str, "corrimiento_std": float}, ...]
    corrimiento_max  DOUBLE PRECISION NOT NULL,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_drift_alerts_created_at
    ON drift_alerts (created_at DESC);

CREATE INDEX IF NOT EXISTS idx_drift_alerts_uid
    ON drift_alerts (uid);

-- RLS habilitado y SIN politicas: deniega todo a los roles `anon` y
-- `authenticated` (las claves publicas de Supabase). La API entra con el rol
-- `postgres` del Session Pooler, que es owner de la tabla y no esta forzado
-- (`relforcerowsecurity=false`), asi que conserva acceso completo. Mismo
-- criterio que 002/003.
ALTER TABLE drift_alerts ENABLE ROW LEVEL SECURITY;
