# Confirmación: Prerequisito 3 (storage key-por-agente) — cierre real de Iteración 2

Sesión 2026-09-09. Diagnóstico read-only + verificación de tests. Sin cambios de código.

## Pregunta original

`docs/general/pfi-eje2-hardening-api.md` supuestamente decía que el storage híbrido de
agent keys fue pedido en rama `feature/agent-key-storage` (base `feature/agent-401-vs-5xx`)
y el resultado nunca se reportó. ¿Ya está hecho y solo falta reportar, o nunca se ejecutó?

## Veredicto

**Prerequisito 3: completo.** Ya implementado, ya commiteado, ya presente en el HEAD de la
rama en curso (`analysis/preguntas-migracion-aws`) sin necesidad de merge. No es aspiracional
— CLAUDE.md describe con exactitud el código real. Único gap real: sin test unitario
dedicado, y sin confirmación de que la migración 008 corrió contra Postgres real.

## 1. `pfi-eje2-hardening-api.md` no existe en el repo

Glob y `git log --all` (todas las ramas, todo el historial) no encuentran ese archivo en
ningún commit. Es un **wikilink suelto estilo Obsidian**, dentro de
`docs/general/diagnostico_auth_por_agente_20260828.md:5`:

> "roadmap post-50% del PFI, RF 2.3 (hardening eje 2 — API, ver `[[pfi-eje2-hardening-api]]`)"

Apunta a una nota del vault personal del autor, fuera de este repositorio git. No es una
feature pedida-y-perdida en control de versiones — es una referencia rota a documentación
externa. La confusión del prompt original nace de ahí, no de un trabajo faltante.

## 2. Rama y commit reales

`feature/agent-key-storage` (remota, base `feature/agent-401-vs-5xx`) existe. Tip
`a13c5b2 "cambios agente"` — **ya es ancestro directo de HEAD** en la rama actual:

```
git merge-base --is-ancestor a13c5b2 HEAD   → sí
git log HEAD..origin/feature/agent-key-storage --oneline   → vacío
```

Todo el código de esa rama ya está en la rama en curso. `analysis/agent-key-storage`
(nombre citado en el diagnóstico del 28/08) no existe como ref — rama de análisis efímera,
descartada tras consolidar; su contenido de todos modos quedó commiteado.

Cronología real, según los dos documentos del propio commit `a13c5b2`:
- `docs/general/diagnostico_agent_key_storage_20260828.md` (28/08): diagnóstico
  pre-implementación, propone el diseño de 5 puntos, termina con "qué falta decidir antes
  de implementar".
- `docs/general/agent_key_storage_implementacion_20260828.md` (28/08, sesión posterior):
  implementación real, cierra con **"Sin commits — quedan para el autor"**.
- `a13c5b2` (30/08, 2 días después): el autor commitea. Es el commit que trae `auth.py`,
  `redis_state.py`, la migración 008 y `scripts/manage_agent_key.py` juntos.

O sea: sí fue reportado, con 2 días de delay entre "implementado en sesión" y "commiteado
por el autor". No se perdió.

## 3. Validación de los 5 puntos del diseño (código actual, sin cambiar de rama)

| # | Punto del diseño | Estado | Evidencia |
|---|---|---|---|
| 1 | `require_agent_key` resuelve `sha256_hex(x_api_key)` contra Redis, sin comparar contra `SCORING_AGENT_KEY` fijo | ✅ | `api/app/scoring/auth.py:73-79` (`_agent_key_lookup`), `:100-126` (`require_agent_key`) |
| 2 | `SCORING_ADMIN_KEY` fuera de Redis, bypass directo por env var, sin cambios | ✅ | `auth.py:108-110` |
| 3 | Sin `agent_id` header/campo nuevo en el contrato del evento | ✅ (correcto, no era parte de este prerequisito — `agent_id` ya viaja dentro de `params` desde el prerequisito 1, sin relación con auth) | confirmado por lectura, `auth.py` no referencia `agent_id` en ningún lado |
| 4 | Tabla `historial_agent_keys` nueva (migración dedicada) | ✅ | `api/app/scoring/sql/008_create_historial_agent_keys.sql` presente, mismo patrón RLS-sin-políticas que 002-006 |
| 5 | `list_uids()` excluye `agent_key:*` del SCAN `scoring:*` | ✅ | `api/app/scoring/redis_state.py`: `AGENT_KEY_PREFIX = "agent_key:"`, chequeado antes de `IAM_CACHE_KEY_PREFIX` en el loop de exclusión |

Código de `require_agent_key` leído completo (`auth.py:100-126`) — confirma:
- Sin fallback a `SCORING_AGENT_KEY`: esa env var no se lee del lado API (documentado
  explícitamente en el docstring del módulo, líneas 1-27, y en el propio método).
- Fail-open acotado: pasa sin validar solo si `SCORING_ADMIN_KEY` no está configurada
  **y** `agent_key_configurada()` (SCAN con early-exit sobre `scoring:agent_key:*`) da
  falso — evita que "admin sin configurar" abra la puerta cuando sí hay agentes reales
  provisionados. Con `SCORING_STRICT_AUTH=1`, ese mismo caso da `503` en vez de pasar.
- `scripts/manage_agent_key.py`: subcomandos `alta` (genera `secrets.token_urlsafe(32)`,
  hashea, `SET` en Redis, `INSERT` en `historial_agent_keys`, imprime la key en claro una
  sola vez) y `revocar` (`enabled=false` sobre la entrada habilitada de ese `agent_id`).
  Confirmado presente y completo (147 líneas).

## 4. Tests

`api/tests/` no tiene ningún archivo dedicado a `require_agent_key` / `manage_agent_key`
(`test_drift_service.py`, `test_historial_scores_explicacion.py`,
`test_hybrid_service_backdated.py`, `test_iam_providers.py`, `test_iam_service.py`,
`test_reload_artifacts_endpoint.py` — ninguno toca auth por agente). El único hit de grep
por "manage_agent_key" en el historial (commit `16bd49f`) es un fix no relacionado
(`_InMemoryRedis.scan_iter` acepta `count=`) más una corrida de
`scripts/run_regression_test.py` — no es un test unitario del mecanismo de auth.

Corrida completa de la suite existente como gate de regresión:

```
python -m pytest tests/ -q
29 passed, 27 warnings in 12.42s
```

Sin fallos. Ningún test rompió con el código de agent-key-storage ya en el HEAD — pero
tampoco hay cobertura positiva de que `require_agent_key`/`manage_agent_key` funcionen
correctamente vía test automatizado. Gap real, no bloqueante para el veredicto de "está
implementado", pero sí para "está testeado".

## 5. Caveat no reflejado en CLAUDE.md

`agent_key_storage_implementacion_20260828.md` admite textualmente que el E2E de punta a
punta contra infraestructura real no se pudo correr en esa sesión: Redis real (Upstash) dio
`ConnectionResetError` en el handshake TLS, Postgres real (Supabase) dio timeout de conexión
desde ese sandbox. La migración 008 específicamente quedó **sin confirmar aplicada** contra
la Postgres real — "queda pendiente que el autor la corra". No verificable desde esta sesión
(sin acceso a esas credenciales/infra). CLAUDE.md no menciona este caveat como abierto.

## Qué falta, en orden de prioridad

1. **Confirmar que la migración `008_create_historial_agent_keys.sql` corrió contra la
   Postgres real** (Supabase) — sin esto, `scripts/manage_agent_key.py alta`/`revocar`
   fallarían al intentar el `INSERT` en `historial_agent_keys` si la tabla no existe ahí.
2. Test unitario para `require_agent_key` (hit válido, revocado, ausente, fail-open) y para
   `scripts/manage_agent_key.py` (alta genera hash correcto, revocar pone `enabled=false`)
   — no existe hoy, no es parte de este pedido resolverlo, pero es la brecha más concreta
   entre "implementado" y "verificado".
3. Nada de esto bloquea empezar la Iteración 2 real de auth-por-agente — el prerequisito 3
   está cerrado en código y en Redis-side logic; el punto 1 es la única duda operativa real
   pendiente de confirmar con el autor.

## No tocado (fuera de alcance de este pedido)

Iteración 1 (identidad de agente, `agent_id`) y los otros 2 prerequisitos de Iteración 2
(clasificación 401/403 + circuit breaker) — solo leídos/citados, sin cambios.
