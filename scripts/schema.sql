-- Supabase Schema Setup Script
-- Ejecutar en el SQL Editor de Supabase dashboard
-- Este script crea todas las tablas necesarias para el sistema UEBA

-- ========== Enable Extensions ==========
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";


-- ========== Table: users ==========
-- Tabla base de usuarios del sistema
CREATE TABLE IF NOT EXISTS users (
    id BIGINT PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
    username VARCHAR(255) UNIQUE NOT NULL,
    email VARCHAR(255) UNIQUE NOT NULL,
    security_level VARCHAR(50) DEFAULT 'medium' CHECK (security_level IN ('low', 'medium', 'high', 'admin')),
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    last_activity TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    metadata JSONB DEFAULT '{}'::jsonb
);

-- Índices para consultas rápidas
CREATE INDEX IF NOT EXISTS idx_users_username ON users(username);
CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
CREATE INDEX IF NOT EXISTS idx_users_is_active ON users(is_active);

-- Comentarios
COMMENT ON TABLE users IS 'Usuarios del sistema UEBA';
COMMENT ON COLUMN users.security_level IS 'Nivel de seguridad del usuario (afecta umbral de alertas)';
COMMENT ON COLUMN users.last_activity IS 'Última actividad registrada';


-- ========== Table: sessions ==========
-- Registro de eventos/sesiones de cada usuario
CREATE TABLE IF NOT EXISTS sessions (
    id BIGINT PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    ip_address INET NOT NULL,
    hostname VARCHAR(255) NOT NULL,
    process_name VARCHAR(255),
    event_type VARCHAR(50) NOT NULL CHECK (event_type IN ('AUTH', 'PROCESS', 'NETWORK', 'FILE', 'REGISTRY')),
    source_system VARCHAR(100) DEFAULT 'unknown',
    start_time TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    end_time TIMESTAMPTZ,
    duration_seconds INT GENERATED ALWAYS AS (EXTRACT(EPOCH FROM (end_time - start_time))::INT) STORED,
    metadata JSONB DEFAULT '{}'::jsonb
);

-- Índices para consultas rápidas (muy importante para analytics)
CREATE INDEX IF NOT EXISTS idx_sessions_user_id ON sessions(user_id);
CREATE INDEX IF NOT EXISTS idx_sessions_start_time ON sessions(start_time DESC);
CREATE INDEX IF NOT EXISTS idx_sessions_event_type ON sessions(event_type);
CREATE INDEX IF NOT EXISTS idx_sessions_ip_address ON sessions(ip_address);
CREATE INDEX IF NOT EXISTS idx_sessions_user_time ON sessions(user_id, start_time DESC);

-- Comentarios
COMMENT ON TABLE sessions IS 'Registro de eventos/sesiones de usuarios';
COMMENT ON COLUMN sessions.event_type IS 'Tipo de evento (AUTH, PROCESS, NETWORK, FILE, REGISTRY)';
COMMENT ON COLUMN sessions.source_system IS 'Sistema de origen (LANL, endpoint, etc.)';


-- ========== Table: alerts ==========
-- Alertas generadas por el motor UEBA
CREATE TABLE IF NOT EXISTS alerts (
    id BIGINT PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    score DECIMAL(3, 2) NOT NULL CHECK (score >= 0 AND score <= 1),
    reason TEXT NOT NULL,
    severity VARCHAR(50) NOT NULL CHECK (severity IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')),
    event_ids BIGINT[] DEFAULT '{}',
    timestamp TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    resolved BOOLEAN DEFAULT false,
    resolved_at TIMESTAMPTZ,
    resolution_notes TEXT,
    metadata JSONB DEFAULT '{}'::jsonb
);

-- Índices para consultas rápidas
CREATE INDEX IF NOT EXISTS idx_alerts_user_id ON alerts(user_id);
CREATE INDEX IF NOT EXISTS idx_alerts_timestamp ON alerts(timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_alerts_severity ON alerts(severity);
CREATE INDEX IF NOT EXISTS idx_alerts_resolved ON alerts(resolved);
CREATE INDEX IF NOT EXISTS idx_alerts_user_time ON alerts(user_id, timestamp DESC);

-- Comentarios
COMMENT ON TABLE alerts IS 'Alertas generadas por el motor UEBA';
COMMENT ON COLUMN alerts.score IS 'Score de riesgo (0-1)';
COMMENT ON COLUMN alerts.severity IS 'Severidad de la alerta (LOW, MEDIUM, HIGH, CRITICAL)';
COMMENT ON COLUMN alerts.event_ids IS 'IDs de sesiones que gatillaron la alerta';


-- ========== Table: scoring_history ==========
-- Histórico de scores calculados (para análisis/debugging)
CREATE TABLE IF NOT EXISTS scoring_history (
    id BIGINT PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    score DECIMAL(3, 2) NOT NULL,
    features JSONB NOT NULL,
    timestamp TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    cached BOOLEAN DEFAULT false,
    metadata JSONB DEFAULT '{}'::jsonb
);

-- Índices (menos críticos que sessions/alerts)
CREATE INDEX IF NOT EXISTS idx_scoring_history_user_id ON scoring_history(user_id);
CREATE INDEX IF NOT EXISTS idx_scoring_history_timestamp ON scoring_history(timestamp DESC);

-- Comentarios
COMMENT ON TABLE scoring_history IS 'Histórico de scores calculados (para análisis y debugging)';
COMMENT ON COLUMN scoring_history.features IS 'Features JSON usados en el cálculo del score';
COMMENT ON COLUMN scoring_history.cached IS 'Si el score fue cacheado en Redis';


-- ========== Row Level Security (RLS) ==========
-- Opcional: Habilitar RLS si se requiere aislamiento de datos por usuario
-- Para un sistema de alertas administrativo, podría no ser necesario
-- Pero es BUENA PRÁCTICA habilitarlo

ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE alerts ENABLE ROW LEVEL SECURITY;
ALTER TABLE scoring_history ENABLE ROW LEVEL SECURITY;

-- Política: Admin puede ver todo
CREATE POLICY "admins_see_all" ON users USING (auth.jwt() ->> 'role' = 'admin');
CREATE POLICY "admins_see_all" ON sessions USING (auth.jwt() ->> 'role' = 'admin');
CREATE POLICY "admins_see_all" ON alerts USING (auth.jwt() ->> 'role' = 'admin');
CREATE POLICY "admins_see_all" ON scoring_history USING (auth.jwt() ->> 'role' = 'admin');


-- ========== Crear vistas útiles ==========

-- Vista: Top usuarios por alertas en últimas 24h
CREATE OR REPLACE VIEW vw_top_users_alerts_24h AS
SELECT 
    u.id,
    u.username,
    COUNT(a.id) as alert_count,
    AVG(a.score) as avg_risk_score,
    MAX(a.severity) as max_severity
FROM users u
LEFT JOIN alerts a ON u.id = a.user_id 
    AND a.timestamp > NOW() - INTERVAL '24 hours'
GROUP BY u.id, u.username
ORDER BY alert_count DESC
LIMIT 100;

-- Vista: Actividad por hora del día
CREATE OR REPLACE VIEW vw_activity_by_hour AS
SELECT 
    EXTRACT(HOUR FROM start_time)::INT as hour_of_day,
    COUNT(*) as session_count,
    COUNT(DISTINCT user_id) as unique_users
FROM sessions
WHERE start_time > NOW() - INTERVAL '7 days'
GROUP BY EXTRACT(HOUR FROM start_time)
ORDER BY hour_of_day;

-- Vista: IPs únicas por usuario (últimas 24h)
CREATE OR REPLACE VIEW vw_unique_ips_24h AS
SELECT 
    user_id,
    COUNT(DISTINCT ip_address) as unique_ip_count,
    ARRAY_AGG(DISTINCT ip_address) as ips
FROM sessions
WHERE start_time > NOW() - INTERVAL '24 hours'
GROUP BY user_id;

-- COMENTARIO FINAL
COMMENT ON SCHEMA public IS 'Esquema UEBA - Behavioral User Analytics';

-- ========== Verificación ==========
-- Listar todas las tablas creadas
SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tablename NOT LIKE 'pg_%';
