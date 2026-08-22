-- RF-19 (recopilar eventos crudos para reentrenamiento, ver docs/general/
-- rf19_captura_eventos_crudos.md y docs/general/diagnostico_rf19_20_21_
-- reentrenamiento_automatico.md). Esta migracion cubre EXCLUSIVAMENTE la
-- captura: guarda cada evento recibido en POST /eventos tal cual llego, para
-- que un futuro pipeline de reentrenamiento pueda consumirlo igual que hoy
-- consume clue.json. NO incluye adapter a Fase1-6, scheduler, ni hot-swap de
-- artifacts.py -- todo eso queda fuera de esta entrega, decision consciente.
--
-- uid se guarda CRUDO, sin anonimizar -- decision consciente del autor (no
-- pendiente de resolver), aunque la redaccion original de RF-19 hablaba de
-- "eventos anonimizados" (ver diagnostico, punto 2, "bloqueante").
--
-- payload es el evento crudo (EventoIn.model_dump()), NO features ya
-- transformadas -- necesario para que Fase2_limpieza pueda consumirlo igual
-- que consume clue.json.
--
-- Mismo criterio que 001/002/003/004: append-only, Redis sigue siendo la
-- unica fuente de verdad operacional, esta tabla es solo historial. Nota:
-- esto NO modifica la invariante "Redis sin persistir eventos crudos"
-- (CLAUDE.md, "Decisiones de diseno y trade-offs aceptados") -- esa
-- invariante es sobre Redis, esta tabla vive en Postgres.
--
-- Retencion/poda: DEFERIDO, deuda conocida (ver CLAUDE.md y docs/general/
-- rf19_captura_eventos_crudos.md). No hay TTL ni job de borrado todavia.
--
-- Ejecutar UNA VEZ manualmente (SQL editor de Supabase o
-- `psql "$SUPABASE_DB_URL" -f 005_create_eventos_crudos.sql`).
-- Sin Alembic, mismo criterio que 001/002/003/004.

CREATE TABLE IF NOT EXISTS eventos_crudos (
    id          BIGSERIAL PRIMARY KEY,
    uid         TEXT NOT NULL,
    ts          TIMESTAMPTZ NOT NULL,
    tipo_evento TEXT NOT NULL,
    payload     JSONB NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_eventos_crudos_uid ON eventos_crudos (uid);
CREATE INDEX IF NOT EXISTS idx_eventos_crudos_created_at ON eventos_crudos (created_at DESC);

-- RLS habilitado y SIN politicas: deniega todo a los roles anon/authenticated.
-- La API entra con el rol postgres del Session Pooler, owner de la tabla,
-- no forzado (relforcerowsecurity=false), conserva acceso completo. Mismo
-- criterio que 002/003/004.
ALTER TABLE eventos_crudos ENABLE ROW LEVEL SECURITY;
