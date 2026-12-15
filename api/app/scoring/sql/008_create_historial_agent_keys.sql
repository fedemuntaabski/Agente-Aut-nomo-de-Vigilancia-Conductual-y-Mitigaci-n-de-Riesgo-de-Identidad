-- RF 2.3, Iteracion 2, Prerequisito 3: log de alta/revocacion de keys de
-- agente. Tabla dedicada (no historial_politicas): mismo argumento que
-- historial_reentrenamientos -- concepto de ciclo de vida de credencial,
-- no cambio de config via dashboard, actor tipico es el script CLI de
-- aprovisionamiento (scripts/manage_agent_key.py), no el dashboard.
--
-- Redis (scoring:agent_key:{sha256_hex(key)}) sigue siendo la unica fuente
-- de verdad para el lookup en caliente; esta tabla es solo historial
-- append-only. Mismo criterio que 002/003/004/005/006.
--
-- Ejecutar UNA VEZ manualmente (SQL editor de Supabase o
-- `psql "$SUPABASE_DB_URL" -f 008_create_historial_agent_keys.sql`).
-- Sin Alembic, mismo criterio que 001-007.

CREATE TABLE IF NOT EXISTS historial_agent_keys (
    id          BIGSERIAL PRIMARY KEY,
    agent_id    TEXT NOT NULL,
    key_hash    TEXT NOT NULL,      -- sha256 hex, nunca la key en claro
    accion      TEXT NOT NULL,      -- 'alta' | 'revocacion'
    actor       TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_historial_agent_keys_created_at
    ON historial_agent_keys (created_at DESC);

CREATE INDEX IF NOT EXISTS idx_historial_agent_keys_agent_id
    ON historial_agent_keys (agent_id);

-- RLS habilitado y SIN politicas: deniega todo a los roles `anon` y
-- `authenticated` (las claves publicas de Supabase). La API/scripts entran
-- con el rol `postgres` del Session Pooler, que es owner de la tabla y no
-- esta forzado (`relforcerowsecurity=false`), asi que conserva acceso
-- completo. Mismo criterio que 002/003/004/005/006.
ALTER TABLE historial_agent_keys ENABLE ROW LEVEL SECURITY;
