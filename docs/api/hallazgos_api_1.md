# Hallazgos y changelog de sesión — API (PDP), serie 1

Historial de hallazgos y cambios puntuales sobre `api/app/` que no forman parte del relevamiento de arquitectura vigente (`arquitectura_api.md`), del estado de dependencias (`dependencias_upstash_supabase.md`) ni del diagnóstico de salud (`salud_diagnostico_20260803.md`). Consolidado desde `docs/general/` en la reorganización de 2026-08-04 — contenido íntegro, no resumido; ver `docs/general/sesiones_1.md` para el mapa completo viejo→nuevo de esa reorganización.

## 1. `accion_id` null en `GET /usuarios/{uid}/score` — bug real, corregido (2026-08-03)

### Diagnóstico

- `POST /eventos` (`api/app/scoring/routes.py:47-51`) delega en `process_event()` (`api/app/scoring/hybrid_service.py:67-165`), que calcula `accion_id = get_acciones()[nivel_sugerido]` (línea 143) y lo devuelve en el dict de respuesta (línea 157). Ese camino **sí** trae `accion_id` — es el que usa el agente en `agent/api_client.py:post_event`, y por eso el log del agente siempre mostró `accion_id=terminar_procesos` correctamente.
- `GET /usuarios/{uid}/score` (`routes.py:54-72`) es un camino de código **distinto**: no vuelve a calcular nada, arma la respuesta leyendo `UserScoringState` desde Redis (`redis_state.py`). El dataclass `UserScoringState` tenía `last_accion_sugerida` (el texto libre) pero **no tenía ningún campo para `accion_id`** — nunca se persistía. El propio `_mutate()` en `hybrid_service.py` seteaba `state.last_accion_sugerida` pero jamás `state.last_accion_id` (porque no existía). `get_score()` en `routes.py` tampoco pasaba `accion_id=` al construir el `EventoScoreOut`, así que caía al default `None` del schema.
- Conclusión: **no son dos contratos distintos a propósito**, es un campo que se calculaba pero nunca se persistía ni se leía de vuelta — bug puntual, no decisión de diseño.

### Fix aplicado (acotado, 3 archivos)

- `api/app/scoring/redis_state.py`: agregado `last_accion_id: str | None = None` a `UserScoringState`, más su lectura en `_deserialize()`.
- `api/app/scoring/hybrid_service.py`: `state.last_accion_id = accion_id` junto al `state.last_accion_sugerida` ya existente.
- `api/app/scoring/routes.py`: `get_score()` ahora pasa `accion_id=state.last_accion_id` al `EventoScoreOut`.

### Hallazgo colateral (no corregido, mismo patrón)

`GET /usuarios/{uid}/historial` (`routes.py:81-97`) y `HistorialScoreItem` tienen el mismo problema estructural: solo exponen `accion_sugerida` (texto), no `accion_id`. No se tocó — el pedido era puntualmente sobre `GET /usuarios/{uid}/score`, y extender el fix a historial implica decidir si también hay que persistirlo en Postgres (`history_store.write_closed_day`), que es un cambio de superficie mayor. Queda para que decida el autor.

### Validación con corrida real

```json
{"uid":"demo-pfi","risk_score_hibrido":88.42,"nivel_sugerido":"alto",
 "cobertura":"completa","accion_sugerida":"Alertar a equipo de seguridad. Revision manual.",
 "accion_id":"terminar_procesos", ...}
```

`accion_id` ya no es `null`, coincide con lo que el propio log del agente venía mostrando todo el tiempo.

## 2. RF-11 — endpoint de confirmación de ejecución (2026-08-03)

Contexto del lado agente (quién llama, cuándo) en `docs/agente/hallazgos_agente_1.md` — esta entrada cubre el contrato y la implementación del lado API.

### Contrato

```
POST /usuarios/{uid}/confirmar-accion   (require_admin_key, mismo tier que POST /eventos
                                          — el agente ya autentica con esa key)

Body:
  accion_id: str            # la que el agente efectivamente intentó ejecutar
  estado: str                # "ejecutado" | "fallido"
  detalle: list[str] = []    # descripciones que ya devuelve Enforcer.apply()
  timestamp: str             # ISO8601, reloj del agente

Response: { uid, accion_id, estado, registrado: bool }
```

Se persiste en `UserScoringState` (Redis, vía `update_state`, igual que el resto del estado vivo): `last_confirmacion_accion_id`, `last_confirmacion_estado`, `last_confirmacion_timestamp`, `last_confirmacion_detalle`. **No se expuso** en `GET /usuarios/{uid}/score` ni en el dashboard (a la fecha de esta serie) — no fue pedido, y el frontend no debe ganar lógica nueva sin que la API la exponga primero de forma deliberada.

`alertar` no genera confirmación (no hay ejecución real que confirmar). Solo `terminar_procesos`, `denegar_carpeta` y `terminar_y_denegar` la disparan.

### Implementación

- `api/app/scoring/schemas.py`: `ConfirmarAccionIn`, `ConfirmarAccionOut`.
- `api/app/scoring/redis_state.py`: 4 campos nuevos en `UserScoringState` + lectura en `_deserialize`.
- `api/app/scoring/routes.py`: endpoint nuevo, mutación atómica vía `update_state`.

### Validación inicial (2026-08-03, sin ejecutar enforcement real)

1. **Endpoint en vivo**: con la API real corriendo (`SCORING_FAKE_REDIS=1`), se llamó `POST /usuarios/demo-pfi/confirmar-accion` directo por HTTP — `200 OK`, `{"registrado": true}`. Sin `X-API-Key` con `SCORING_ADMIN_KEY` seteada: `403` (confirma que el gate de auth aplica igual que en `POST /eventos`).
2. **Lógica del agente**: validada con mocks, ver `docs/agente/hallazgos_agente_1.md` §4 para el detalle. No fue posible ni se intentó validar el flujo end-to-end real esa sesión.

### Validación end-to-end real (2026-08-04)

Primera corrida real del proyecto sin `--dry-run-enforcement` — confirmó `POST /confirmar-accion` real, `estado=ejecutado`, sin errores. Detalle completo en `docs/agente/hallazgos_agente_1.md` §5 y `docs/general/sesiones_3.md`.

## 3. RF-17 — versionado de políticas (2026-08-03)

### Alcance implementado

Sin tocar los handlers `PUT /config/umbrales` / `PUT /config/acciones` / `PUT /config/reentrenamiento` existentes (`api/app/scoring/routes.py`) ni `config_store.py`: la auditoría se implementó como endpoints **separados** que el frontend llama en el `onSuccess` de la mutación existente, que ya tiene `before`/`after` disponibles vía React Query. Cero cambios a `hybrid_service.py`, cero cambios a `agent/`.

- `api/app/scoring/sql/002_create_historial_politicas.sql` (nuevo, mismo estilo manual que `001_create_historial_scores.sql`, sin Alembic): tabla `historial_politicas` (`form`, `actor`, `before_json`, `after_json`, `created_at`).
- `api/app/scoring/history_store.py`: `write_audit_entry()` (best-effort, traga el error igual que `write_closed_day`) y `list_audit_entries()` (re-lanza igual que `list_historial_uids`, para que la ruta decida el `postgres_ok`).
- `api/app/scoring/schemas.py`: `AuditoriaEntryIn`/`AuditoriaEntryOut`/`AuditoriaListOut`.
- `api/app/scoring/routes.py`: `POST /config/auditoria` (`require_admin_key`, mismo tier que los `PUT` que audita) y `GET /config/auditoria` (`require_api_key`, degrada a `postgres_ok=False` + lista vacía en vez de 500).
- Lado frontend (`auditLog.ts`, `AuditoriaPage.tsx`, `client.ts`): ver `docs/frontend/hallazgos_frontend_1.md`.
- Nota "quién cambió": no hay identidad real de usuario en la API (solo `X-API-Key` de dos niveles). `actor` se acepta como string opcional, client-supplied, mismo criterio no-verificado que ya usaba el hash de key en `auditLog.ts`. No se fuerza a resolver identidad real (fuera de alcance).

### Verificación — bloqueo documentado, no simulado (2026-08-03)

`GET /health` reportaba `postgres_configurado:true` / `postgres_ok:false`. Causa puntual investigada: conectando directo con `get_engine()` desde Python, `psycopg2.OperationalError: could not translate host name "db.PROJECT_REF.supabase.co" to address` — `SUPABASE_DB_URL` en el `.env` de la raíz tenía un **placeholder sin completar**. No se tocó esa variable esa sesión.

Lo que sí se verificó, con la API corriendo en local (`SCORING_FAKE_REDIS=1`):

```
POST /config/auditoria  -> 200 (best-effort: el error de Postgres se loguea y
                            se traga, la respuesta al cliente no lo refleja)
GET  /config/auditoria  -> 200 {"items":[],"postgres_ok":false}
PUT  /config/umbrales   -> 200 (sin cambios de comportamiento respecto de antes
                            de agregar la auditoría)
```

Confirmó que el intento de auditoría fallido no rompe ni degrada el flujo de configuración existente.

### Re-diagnóstico con causa raíz real (2026-08-04)

El placeholder de `SUPABASE_DB_URL` reportado el 2026-08-03 no era la causa completa — ver `docs/general/sesiones_1.md` (auditoría de `.env`, corrección del 2026-08-04) para el hallazgo del duplicado de clave, y `docs/api/dependencias_upstash_supabase.md` §3 para la verificación de conexión real y el diagnóstico final (bloqueo IPv6 de la red de desarrollo, no config). RF-17 se mantiene en estado **Parcial**: código completo, verificación end-to-end contra Postgres real sigue sin poder confirmarse desde esta máquina/red.

## 4. `api/.env` duplicado — limpieza (2026-08-03)

`git status api/.env` → nada (working tree clean). `git check-ignore -v api/.env` → `.gitignore:67:.env`. Confirmado: **ignorado**, nunca estuvo trackeado. No es hallazgo de seguridad de git — el archivo pisaba al `.env` de raíz por cercanía de directorio para `python-dotenv` cuando `uvicorn` corría parado dentro de `api/`.

Contenido original (valores de test, no reales): `SCORING_FAKE_REDIS=1`, `SCORING_API_KEY` (comentada, `test-dashboard-key`), `SCORING_ADMIN_KEY=test-admin-key`, `ADMIN_PASSWORD=admin`, `OPERADOR_PASSWORD=operador`.

Acción: renombrado a `api/.env.example`, valores reemplazados por placeholders (`TU_KEY_ACA` / `TU_ADMIN_KEY_ACA` / `TU_PASSWORD_ACA`). `api/.env` ya no existe — esto también resuelve de raíz el shadowing para cualquier corrida futura. `git status` confirmó `api/.env.example` como untracked, no ignorado. No agregado ni commiteado esa sesión.

Verificado en auditoría posterior (`docs/general/sesiones_1.md`, 2026-08-03): el caso está cerrado, no hay shadowing pendiente.

## 5. Artefactos de modelo faltantes — API no arrancaba (2026-08-03)

Los datos fuente sí estaban en disco (`data/clue.json`, `data/processed/`, `data/feature/`) — no era un problema de dataset ausente, sino de artefactos derivados sin generar. Detalle completo de qué se generó (`scripts/export_train_references.py`) y qué queda pendiente de generar manualmente (`Fase4_forest.ipynb`, `Fase5_autoencoders.ipynb`) en `docs/scripts/hallazgos_scripts_1.md`.

**Resuelto en el mientras tanto**: el `lifespan` de `api/app/scoring/main.py` ahora captura `FileNotFoundError` de `load_artifacts()`, loguea qué archivo falta y cómo generarlo, y hace `SystemExit(1)` — falla clara y accionable en vez de un `FileNotFoundError` crudo sin contexto.
