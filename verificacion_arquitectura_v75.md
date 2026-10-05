# Verificación de arquitectura v75

Rama: `fix/textos-dashboard-heuristica`. Solo lectura, sin cambios de código.

| # | Afirmación | Veredicto |
|---|---|---|
| 1 | DuckDB se usa hoy | VERIFICADO (un solo script) |
| 2 | SMTP usa STARTTLS, puerto 587 | VERIFICADO |
| 3 | Keycloak usa `client_credentials` | VERIFICADO |
| 4 | Key de agente solo habilita `POST /eventos` y `confirmar-accion`; rechazada en dashboard/admin | VERIFICADO (con matices) |
| 5 | CORS `SCORING_CORS_ORIGINS` sigue existiendo | VERIFICADO |

## 1. DuckDB — VERIFICADO
- Único `import duckdb`: `scripts/extract_user_events.py:16` (`duckdb.connect()` en `:35`, docstring en `:3`).
- Solo declarado, sin import: `scripts/requirements.txt:15`, `ml_core/requirements.txt:5` (`duckdb==1.5.2`), `README.md:138,155`.
- Ningún notebook ni módulo de `api/` o `agent/` lo importa.

## 2. SMTP — STARTTLS, puerto 587 — VERIFICADO
- `api/app/scoring/notifications.py:353` `smtplib.SMTP(host, port, ...)`, luego `:354` `server.starttls()`.
- Puerto por defecto `587`: `notifications.py:296` (`os.getenv("SMTP_PORT", "587")`), `api/.env.example:14`.
- No hay `SMTP_SSL` en `api/`.

## 3. Keycloak — `client_credentials` — VERIFICADO
- `api/app/scoring/iam_providers.py:117` (`"grant_type": "client_credentials"`).

## 4. Key de agente — VERIFICADO (con matices)
- `require_agent_key` (`api/app/scoring/auth.py:106`) se usa solo en `POST /eventos` (`routes.py:180`) y `POST /usuarios/{uid}/confirmar-accion` (`routes.py:260-263`). Ningún otro endpoint.
- `require_api_key` (`auth.py:88-103`) compara solo con `SCORING_API_KEY`/`SCORING_ADMIN_KEY` (`auth.py:60`) y nunca consulta las agent keys de Redis: una key de agente en endpoints de dashboard devuelve 401.
- `require_admin_key` (`auth.py:135-147`) exige exactamente `SCORING_ADMIN_KEY`: una key de agente en endpoints admin devuelve 403.
- Matices:
  - La admin key también pasa `require_agent_key` (superset, `auth.py:114-116`).
  - Fail-open si no hay admin key ni agent keys provisionadas (`auth.py:121-131`); con `SCORING_STRICT_AUTH=1` devuelve 503.
  - Sin key: `/health`, `/health/ready` (`routes.py:660,684`) y `/auth/login` (`routes.py:719`).

## 5. CORS — VERIFICADO
- `api/app/scoring/main.py:130`: `SCORING_CORS_ORIGINS`, default `http://localhost:5173` (lista separada por comas).
- Métodos `GET/POST/PUT/DELETE`, headers `*` (`main.py:131-136`).
