# Eje 3 (b): mock IAM + enriquecimiento rol/departamento

Fecha: 2026-08-31
Rama: `feature/hu15-iam-b`
Contexto: diagnóstico previo (`docs/general/diagnostico_rnf13_hu15_iam_20260831.md`, Eje 3) evaluó 3 interpretaciones de "integración IAM" y recomendó la (b) — la API consulta un IAM externo para resolver rol/departamento — como la de menor esfuerzo relativo: `EventoIn.role` ya existe en el contrato, no requiere IdP real ni reescribir el login, y no toca el pipeline de scoring (rol no es feature de ningún modelo).

## Hecho

1. **`iam_mock/`** (carpeta top-level nueva, hermana de `agent`/`api`/`frontend`/`scripts`): servicio FastAPI standalone, proceso propio, sin Docker. `main.py` expone `GET /Users/{uid}` → `{id, role, department}` leyendo `dataset.json` (cargado una vez en memoria al arranque) y `GET /health`. uid no encontrado → `404` con body JSON. Puerto **8002** (8001 ya es la API real, 8000 puede colisionar con `api/app/main.py` corrido por error). `dataset.json` con 3 uids de prueba propios, desacoplado de `clue.json`/tablas reales. `requirements.txt` mismo pin de `fastapi`/`uvicorn` que `api/requirements.txt`.
2. **`api/app/scoring/iam_service.py`** (nuevo): `resolver_rol_departamento(uid)` — cache Redis epoch-en-valor (`scoring:iam_cache:{uid}`, TTL 30 min, mismo patrón que `dedup_service.py`) → en miss, `requests.get(f"{IAM_MOCK_URL}/Users/{uid}", timeout=1.5s)`. Cualquier fallo (timeout, conexión, 404, JSON inválido) devuelve `(None, None)` sin levantar excepción, mismo criterio best-effort que `notifications.py`. Solo se cachean respuestas exitosas.
3. **`redis_state.py`**: nuevos campos `last_role`/`last_department` en `UserScoringState` (mismo patrón tolerante en `_deserialize`). Nuevo `IAM_CACHE_KEY_PREFIX = "iam_cache:"` excluido explícitamente en `list_uids()` — sin esto, las keys de cache aparecerían como uids fantasma (mismo problema ya resuelto para `dedup:`/`agent_key:`).
4. **`hybrid_service.py::process_event()`**: después de `update_state(uid, _mutate)` y antes de `return response`, se resuelve rol/departamento (try/except propio, nunca deja pasar una excepción) y se persiste con un segundo `update_state()` chico, separado del `_mutate` principal — la llamada HTTP no puede vivir dentro del closure de reintento WATCH/MULTI/EXEC. Se ejecuta siempre (éxito o fallo), y `role`/`department` se agregan directo a `response` para que `POST /eventos` también los devuelva sin una segunda vuelta a Redis.
5. **`schemas.py::EventoScoreOut`** y **`routes.py::get_score()`**: nuevos campos `role`/`department`, poblados desde `state.last_role`/`state.last_department`. `UsuarioResumen`/`GET /usuarios` sin tocar (fuera de alcance, solo se pidió `UserDetailPage.tsx`).
6. **Frontend**: `EventoScoreOutSchema` (zod) con `role`/`department` opcionales; `UserScoreCard.tsx` los recibe como props y los renderiza inline bajo el `uid` (`role · department`, solo si al menos uno está presente) — sin componente nuevo, son dos strings planos sin lógica derivada. `UserDetailPage.tsx` los pasa desde `data.role`/`data.department`.
7. **CLAUDE.md**: nuevo bullet en "Restricciones y limitaciones conocidas" documentando el mecanismo completo y qué cambiaría al conectar contra un IdP real (base URL + auth header, mapeo de nombres de campo aislado en `iam_service.py`); nuevo bullet en "Configuración: fija vs. runtime" para `IAM_CACHE_TTL_SECONDS`/`IAM_TIMEOUT_SEC`.

## Validado

- **`EventoIn.role` sin tocar y confirmado no usado como feature** (requisito explícito de la tarea, no un hallazgo a corregir): grep en `features.py`/`isoforest_service.py`/`lstm_service.py`/`hybrid_service.py` sin resultados sobre `role`; los únicos 2 usos en `api/app/scoring/` son `dedup_service.py` (hash de dedup) y `routes.py::LoginOut` (rol de sesión del dashboard, concepto no relacionado). El agente sigue sin tocarse — `EventFactory.build()` sigue hardcodeando `"role": None`.
- **End-to-end manual, con procesos reales**: `iam_mock` corrido con `uvicorn main:app --port 8002`, API real levantada con `TestClient` + `IAM_MOCK_URL=http://localhost:8002`.
  - `POST /eventos` para `uid="test-uid"` (presente en `dataset.json`) → `role="Operador SOC"`, `department="Seguridad"` en la respuesta; `GET /usuarios/test-uid/score` inmediatamente después devuelve los mismos valores leídos de `state.last_role`/`last_department` (confirma que persiste, no solo que viaja en la respuesta del POST).
  - Con el mock corriendo pero el uid ausente del dataset → `404` del mock, API responde `200` igual con `role=None, department=None`.
  - Con el proceso del mock **matado** (puerto 8002 cerrado, no solo un 404) → `POST /eventos` sigue devolviendo `200`, `role=None, department=None`, warning logueado (`iam_service: fallo de red...ConnectTimeoutError`). Confirma que un mock caído no bloquea ni degrada el flujo principal.
- **Frontend**: `npx tsc --noEmit` sin errores tras los cambios en `schemas.ts`/`UserScoreCard.tsx`/`UserDetailPage.tsx`.
- **No corrido**: `scripts/run_regression_test.py` — mismo motivo que en la tarea HU-15 (requiere artefactos previos no generados en este entorno). Confianza por construcción: el enriquecimiento IAM vive enteramente después de `update_state(uid, _mutate)` retorna, ninguna línea de `_mutate` (donde vive el cálculo de `risk_score_hibrido`/`nivel_sugerido`/`accion_id`) fue tocada.

## Pendiente / fuera de alcance de esta sesión

- `UsuarioResumen`/`GET /usuarios` (listado) no expone rol/departamento — solo se pidió para el detalle.
- Sin auth en `iam_mock/` — test double local, no pensado para exponerse más allá de `localhost`.
- Interpretaciones (a) (SSO/OIDC real para el login del dashboard) y (c) (exponer eventos de riesgo hacia un IAM/IdP externo) quedan fuera, evaluadas y descartadas por mayor costo/distancia de la arquitectura actual en el diagnóstico previo.
- El "swap a IdP real" es solo documentación (CLAUDE.md) — no se implementó ningún adapter real contra Azure AD/Okta/etc., ni se probó contra uno.
