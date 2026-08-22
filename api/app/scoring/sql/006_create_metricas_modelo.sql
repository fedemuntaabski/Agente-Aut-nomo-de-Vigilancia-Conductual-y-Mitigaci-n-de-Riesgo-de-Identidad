-- RF-21: metrica comparable por modelo (iso/lstm), usada para decidir si un
-- reentrenamiento nuevo iguala o mejora al modelo vigente antes de hacer
-- hot-swap de artifacts.py. Tabla separada de historial_reentrenamientos
-- (RF-22, texto libre) y de historial_politicas (RF-17, cambios de config):
-- esta es la serie numerica que comparar_y_promover() lee/escribe.
--
-- es_vigente=true marca la fila que describe el modelo actualmente cargado
-- en memoria para ese modelo ('iso'|'lstm') -- a lo sumo una fila vigente
-- por modelo en un momento dado (invariante mantenida por la aplicacion,
-- no por constraint SQL: marcar_metrica_no_vigente() se llama antes de
-- insertar la nueva vigente).
--
-- Mismo criterio que 001/002/003/004/005: append-only, Redis sigue siendo
-- la unica fuente de verdad operacional, esta tabla es solo historial +
-- estado vigente derivado de la fila mas reciente con es_vigente=true.
--
-- Ejecutar UNA VEZ manualmente (SQL editor de Supabase o
-- `psql "$SUPABASE_DB_URL" -f 006_create_metricas_modelo.sql`).
-- Sin Alembic, mismo criterio que 001/002/003/004/005.

CREATE TABLE IF NOT EXISTS metricas_modelo (
    id                BIGSERIAL PRIMARY KEY,
    modelo            TEXT NOT NULL,                    -- 'iso' | 'lstm'
    metrica_valor     DOUBLE PRECISION NOT NULL,
    cantidad_muestras INTEGER NOT NULL,
    es_vigente        BOOLEAN NOT NULL DEFAULT false,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_metricas_modelo_created_at
    ON metricas_modelo (created_at DESC);

CREATE INDEX IF NOT EXISTS idx_metricas_modelo_modelo_vigente
    ON metricas_modelo (modelo, es_vigente);

-- RLS habilitado y SIN politicas: deniega todo a los roles `anon` y
-- `authenticated` (las claves publicas de Supabase). La API entra con el rol
-- `postgres` del Session Pooler, que es owner de la tabla y no esta forzado
-- (`relforcerowsecurity=false`), asi que conserva acceso completo. Mismo
-- criterio que 002/003/004/005.
ALTER TABLE metricas_modelo ENABLE ROW LEVEL SECURITY;
