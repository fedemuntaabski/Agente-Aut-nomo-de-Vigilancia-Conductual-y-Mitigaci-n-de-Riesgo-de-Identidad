# `agent_id` en el contrato de evento — RF 2.3, Iteración 2, prerequisito 1

Sesión 2026-08-28. Dos fases: diagnóstico read-only (rama conceptual `analysis/agent-id-contrato`, nunca commiteada) + implementación real (rama `feature/agent-id-contrato`, sin commits del asistente — quedan para el autor).

## Contexto / problema

`uid` cumplía doble función: usuario monitoreado (semántica de negocio) e identidad del proceso agente (por convención de default `platform.node()-getpass.getuser()`, overrideable por `--uid`). Invariante frágil señalada en `CLAUDE.md`. Prerequisito 1 de iteración 2 de RF 2.3 (identidad de agente en el contrato, mencionado en el bullet `SCORING_AGENT_KEY` de iteración 1) pedía separar ambos conceptos.

## Fase 1 — Diagnóstico read-only

Relevamiento por 3 agentes en paralelo (contrato+validación, hash chain, uso de `uid`), sin tocar código. Hallazgos clave:

1. **Contrato del evento**: `EventoIn` (`api/app/scoring/schemas.py`) sin `extra="forbid"` → agregar un campo es aditivo. No existe un "RF 2.4 = validación de esquema" formal; la validación real está tageada `RF-validacion-esquema`.
2. **Hash chain (RF 2.2, migración 007)**: fórmula `sha256(id|created_at|uid|ts|tipo_evento|payload::text|prev_hash)`, por-uid, calculada en un trigger SQL + replicada en `scripts/backfill_hash_chain.py`/`verify_hash_chain.py`. Meter un campo nuevo en la fórmula rompería la garantía "mismo algoritmo en 3 lugares" e invalidaría hashes viejos retroactivamente — **descartado**. Como columna top-level fuera de la fórmula, quedaría sin protección de integridad.
3. **Lado agente**: `agent/config.py` (`default_uid()`), `agent/main.py` (`--uid`, instanciación de `EventFactory`), `agent/collectors.py` (`EventFactory` fija un único `uid` por proceso) asumen uid=identidad de host. `agent/api_client.py`/`agent/event_buffer.py` confirmados sin contaminación (auth es key global, sin relación a uid).
4. **Lado API**: sin contaminación semántica — todos los usos de `uid` (routes, redis_state, hybrid_service, dedup_service, auth) son consistentemente "usuario monitoreado".
5. **Propuesta**: `agent_id` opcional, default `None`/derivado, viviendo dentro del `payload` JSONB (no columna SQL nueva) para evitar migración y mantener cobertura de integridad gratis vía el hash existente sobre `payload::text`.

## Decisiones tomadas con el autor (a partir del diagnóstico)

1. `agent_id` vive **dentro de `payload`** (JSONB), no columna top-level → cero migración SQL.
2. `agent_id` **no entra** a `dedup_service.CAMPOS_HASH` — mismo evento real reportado por agentes distintos sigue tratándose como duplicado potencial.
3. `agent_id` opcional, sin backfill — compatible con agentes/scripts viejos que no lo envíen.
4. Sin validator adicional más allá del que ya aplica a `uid`.

## Fase 2 — Implementación

Confirmado antes de tocar código:
- `EventoIn.params: dict` ya acepta cualquier key sin schema interno → meter `agent_id` ahí implica **cero cambios en `schemas.py`**, porque `payload` en `eventos_crudos` es `EventoIn.model_dump()` completo.
- `features.py` no consume `params` en el path de scoring vivo → `agent_id` no toca el feature set de los modelos, no rompe el contrato de entrenamiento.
- Ninguna key de `params` usada hoy (`file`, `anterior`, `process`, `categoria`, `pid`, `ip_remota`, `puerto_remoto`) colisiona con `"agent_id"`.

### Cambios de código

- **`agent/config.py`**: nueva `default_agent_id()` (misma convención que `default_uid()`, función separada para permitir divergencia futura) + campo `agent_id: str` en `AgentConfig`.
- **`agent/main.py`**: flag `--agent-id`, wiring en `config_from_args()`, log de arranque, instanciación de `EventFactory(cfg.uid, cfg.agent_id, ...)`.
- **`agent/collectors.py`**: `EventFactory.__init__` acepta `agent_id`; `build()` inyecta `{**signal.params, "agent_id": self._agent_id}`.
- **`api/app/scoring/schemas.py`**: sin cambios (confirmado innecesario).
- **Sin migración SQL, sin backfill.**
- **No tocados** (confirmado sin necesidad): `agent/api_client.py`, `agent/event_buffer.py`.
- **`CLAUDE.md`**: nueva entrada de glosario `agent_id`; amend al bullet `SCORING_AGENT_KEY`/tier agente marcando el prerequisito 1 como resuelto.

### Corrección de rama base

El plan original decía ramificar `feature/agent-id-contrato` desde `main`. Al primer intento, `agent/config.py` no existía en `main` — el repo remoto `main` está congelado en el "Initial commit" (`abb678e`); todo el desarrollo real (131 commits, incluye todo `agent/`) vive en `feature/auth-tier-agente`. Se recreó la rama desde ahí. **Ojo para trabajo futuro**: no asumir que `main` tiene el código vigente.

## Verificación (corrida real, no simulada)

1. `pytest agent/tests/` → 31 tests OK.
2. `python -m agent.main --help` → `--agent-id` presente.
3. `EventFactory.build()` + `EventoIn(**evento)` → valida sin tocar el schema, `agent_id` visible dentro de `params`.
4. `scripts/verify_hash_chain.py` corrido **antes** de insertar evento de prueba: 17 uids, cadena OK.
5. Server local levantado (`uvicorn app.scoring.main:app`), `POST /eventos` real con `agent_id` en `params` → `200 OK`.
6. `scripts/verify_hash_chain.py` corrido **después**: 18 uids, cadena OK — los 17 viejos sin cambios (recalculados desde su `payload` original, hubieran fallado si algo se hubiese tocado), el nuevo también OK.
7. Servidor de prueba detenido (dos procesos `python.exe -m uvicorn`, forzado vía PowerShell tras que `pkill` de git-bash no los matara).

## Estado final

Cambios sin commitear en `feature/agent-id-contrato` (base `feature/auth-tier-agente`, tip `7053aa1`). Queda para el autor: revisar diff y commitear.

## Archivos tocados

- `agent/config.py`
- `agent/main.py`
- `agent/collectors.py`
- `CLAUDE.md`
