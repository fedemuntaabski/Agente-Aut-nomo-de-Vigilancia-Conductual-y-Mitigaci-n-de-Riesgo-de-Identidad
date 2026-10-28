-- 011: RLS en historial_scores (LIMITACIONES_Y_ESTADO.md §2: era la unica de las siete tablas sin RLS).
--
-- **NO APLICADA a Supabase**: requiere aprobacion del autor (segundo /goal, G8).
--
-- RLS habilitado y SIN politicas: deniega todo a los roles `anon` y `authenticated` (las claves publicas de
-- Supabase). La API entra con el rol `postgres` del Session Pooler, owner de la tabla y no forzado
-- (`relforcerowsecurity=false`), asi que conserva acceso completo. Mismo criterio que 002/003/004/006/008.
-- Idempotente: habilitar RLS dos veces no falla.
ALTER TABLE historial_scores ENABLE ROW LEVEL SECURITY;
