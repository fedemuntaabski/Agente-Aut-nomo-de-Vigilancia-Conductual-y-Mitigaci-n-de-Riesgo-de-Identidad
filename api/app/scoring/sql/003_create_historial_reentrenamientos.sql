-- RF-22: log manual de reentrenamientos. El admin carga a mano fecha,
-- cantidad de eventos usados y variacion de metrica despues de correr los
-- notebooks Fase4-6 (no hay pipeline de entrenamiento invocable desde la
-- API — ver docstring de config_store.py). Tabla separada de
-- historial_politicas: esa es para cambios de config (RF-17), esta es para
-- eventos de reentrenamiento real del modelo.
--
-- Mismo criterio que 001/002: append-only, Redis sigue siendo la unica
-- fuente de verdad operacional, esta tabla es solo historial.
--
-- Ejecutar UNA VEZ manualmente (SQL editor de Supabase o
-- `psql "$SUPABASE_DB_URL" -f 003_create_historial_reentrenamientos.sql`).
-- Sin Alembic, mismo criterio que 001/002.

CREATE TABLE IF NOT EXISTS historial_reentrenamientos (
    id                BIGSERIAL PRIMARY KEY,
    fecha             DATE NOT NULL,          -- fecha del reentrenamiento (ingresada a mano)
    cantidad_eventos  INTEGER NOT NULL,
    variacion_metrica TEXT NOT NULL,           -- texto libre, ej. "AUC 0.91 -> 0.93"
    actor             TEXT,                    -- etiqueta no verificada (no hay identidad real de usuario)
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_historial_reentrenamientos_created_at
    ON historial_reentrenamientos (created_at DESC);

-- RLS habilitado y SIN politicas: deniega todo a los roles `anon` y
-- `authenticated` (las claves publicas de Supabase). La API entra con el rol
-- `postgres` del Session Pooler, que es owner de la tabla y no esta forzado
-- (`relforcerowsecurity=false`), asi que conserva acceso completo. Mismo
-- criterio que 002_create_historial_politicas.sql.
ALTER TABLE historial_reentrenamientos ENABLE ROW LEVEL SECURITY;
