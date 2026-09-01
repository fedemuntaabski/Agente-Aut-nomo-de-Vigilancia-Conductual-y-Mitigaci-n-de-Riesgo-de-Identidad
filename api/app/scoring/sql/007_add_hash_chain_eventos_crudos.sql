-- Hash chain verificable sobre eventos_crudos (rama
-- feature/hash-chain-eventos-crudos), ver docs/general/relevamiento_hash_chain.md
-- para el diagnostico completo y docs/general/hash_chain_eventos_crudos_
-- implementacion.md para el resultado real de esta migracion.
--
-- Objetivo: detectar edicion, borrado o reordenamiento de filas de
-- eventos_crudos despues del hecho. Cadena POR-UID (no global) -- decision
-- del autor: da la garantia relevante (se altero el historial de ESTE
-- usuario?) con la misma granularidad de aislamiento que el resto del
-- sistema ya asume (un agente = un uid), sin convertir la tabla en un
-- cuello de botella global bajo concurrencia real (benchmarks documentados
-- hasta 30 req/15 workers concurrentes contra POST /eventos).
--
-- Mecanismo de concurrencia: pg_advisory_xact_lock(hashtext(uid)) al
-- inicio del trigger BEFORE INSERT. Se libera solo al terminar la
-- transaccion -- encaja natural con engine.begin() en
-- history_store.write_evento_crudo(), que ya delimita una transaccion por
-- INSERT. Resuelve la carrera TOCTOU real de "leer ultimo hash + insertar"
-- en dos pasos separados desde Python.
--
-- Contenido hasheado: sha256(id | created_at | uid | ts | tipo_evento |
-- payload::text | prev_hash), campos unidos con concat_ws('|', ...).
-- id/created_at son server-controlled (ya resueltos antes de que corra un
-- trigger BEFORE INSERT) y se suman al hash porque es practicamente
-- gratis. Delimitador '|' (no concatenacion pura): decision tomada en esta
-- sesion, confirmada con el autor -- cierra la ambiguedad teorica de
-- limites de campo (ej. uid="ab"+ts="c" colisionaria con uid="a"+ts="bc"
-- en concatenacion pura), costo cero.
--
-- payload::text se calcula sobre la columna JSONB (no sobre el json.dumps
-- de Python que arma write_evento_crudo): Postgres normaliza el orden de
-- keys y el whitespace de un valor JSONB al almacenarlo, asi que el texto
-- leido de vuelta es deterministico sin importar como se serializo el
-- INSERT. Confirmado con smoke test real en esta sesion (ver
-- scripts/smoketest_jsonb_determinism.py y el .md de resultado) antes de
-- escribir esta migracion.
--
-- Filas preexistentes: backfill retroactivo completo via
-- scripts/backfill_hash_chain.py (volumen real: 30 filas). Este archivo
-- SOLO agrega columnas/trigger -- no toca datos existentes, quedan con
-- row_hash/prev_hash NULL hasta que corra el backfill.
--
-- Hash genesis (primera fila de cada uid, prev_hash cuando no hay fila
-- anterior para ese uid): repeat('0', 64) -- 64 caracteres hex, mismo
-- largo que un digest sha256. MISMA constante logica en
-- scripts/backfill_hash_chain.py y scripts/verify_hash_chain.py (alli como
-- "0" * 64 en Python) -- no existe en este repo un mecanismo de constante
-- compartida por VALOR entre SQL y Python (confirmado: el unico
-- precedente, DRIFT_THRESHOLD_STD/DRIFT_ROTATION_DAYS en
-- 004_create_drift_alerts.sql, se referencia solo por NOMBRE en un
-- comentario, nunca por valor real), asi que se documenta a mano en los 3
-- lugares.
--
-- Verificacion: scripts/verify_hash_chain.py, no un endpoint nuevo --
-- herramienta de auditoria/diagnostico, encaja con el rol que scripts/ ya
-- cumple (pipeline offline + demo/regresion), no con agregar superficie
-- nueva a la API.
--
-- No toca write_evento_crudo() (history_store.py) ni el contrato del
-- evento: un trigger BEFORE INSERT fija NEW.row_hash/NEW.prev_hash aunque
-- el INSERT de Python no los mencione. Cero cambios de codigo de
-- aplicacion.
--
-- Ejecutar UNA VEZ manualmente (SQL editor de Supabase o
-- `psql "$SUPABASE_DB_URL" -f 007_add_hash_chain_eventos_crudos.sql`).
-- Sin Alembic, mismo criterio que 001/002/003/004/005/006. Seria el primer
-- trigger/funcion plpgsql del repo (confirmado por grep, sin precedente
-- interno a replicar).

CREATE EXTENSION IF NOT EXISTS pgcrypto;

ALTER TABLE eventos_crudos
    ADD COLUMN IF NOT EXISTS row_hash  TEXT,
    ADD COLUMN IF NOT EXISTS prev_hash TEXT;

-- Sirve tanto al trigger (SELECT row_hash ... WHERE uid = :uid ORDER BY id
-- DESC LIMIT 1) como al patron de lectura de backfill/verify (uid, id ASC).
CREATE INDEX IF NOT EXISTS idx_eventos_crudos_uid_id ON eventos_crudos (uid, id);

CREATE OR REPLACE FUNCTION eventos_crudos_hash_chain() RETURNS TRIGGER
LANGUAGE plpgsql AS $$
DECLARE
    v_prev_hash TEXT;
BEGIN
    -- Lock por-uid: se libera solo al terminar la transaccion del INSERT
    -- (engine.begin() en write_evento_crudo). Serializa unicamente los
    -- inserts del MISMO uid entre si, no toda la tabla.
    PERFORM pg_advisory_xact_lock(hashtext(NEW.uid));

    SELECT row_hash INTO v_prev_hash
    FROM eventos_crudos
    WHERE uid = NEW.uid
    ORDER BY id DESC
    LIMIT 1;

    IF v_prev_hash IS NULL THEN
        v_prev_hash := repeat('0', 64);  -- hash genesis, ver comentario de cabecera
    END IF;

    NEW.prev_hash := v_prev_hash;
    -- NEW.id y NEW.created_at ya estan resueltos aca (secuencia/DEFAULT
    -- now() se evaluan antes de que corra un trigger BEFORE INSERT).
    -- Orden y delimitador deben coincidir EXACTO con
    -- scripts/backfill_hash_chain.py y scripts/verify_hash_chain.py.
    NEW.row_hash := encode(
        digest(
            concat_ws('|', NEW.id::text, NEW.created_at::text, NEW.uid, NEW.ts::text,
                      NEW.tipo_evento, NEW.payload::text, v_prev_hash),
            'sha256'
        ),
        'hex'
    );

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_eventos_crudos_hash_chain ON eventos_crudos;

CREATE TRIGGER trg_eventos_crudos_hash_chain
    BEFORE INSERT ON eventos_crudos
    FOR EACH ROW
    EXECUTE FUNCTION eventos_crudos_hash_chain();
