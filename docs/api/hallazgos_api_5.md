# Hallazgos y changelog de sesión — API (PDP), serie 5

Auditoría de estado real (2026-08-06), read-only sobre código. Se arrancó la API temporalmente
(único paso de ejecución de esta auditoría, sin tocar ningún archivo) para verificar `GET /health`
en vivo y confirmar el comportamiento de auth con requests reales; se apagó al terminar. Todo lo
demás es lectura directa de código. `arquitectura_api.md`, `review_funcionamiento_api.md` y
`dependencias_upstash_supabase.md` se trataron como pista a verificar, no como fuente de verdad.

## 1. Cómo se arranca

```
cd api
uvicorn app.scoring.main:app --reload --port 8001
```

Confirmado por `README.md:216-220` y `docker_config/Dockerfile.api:10`
(`CMD ["uvicorn", "app.scoring.main:app", "--host", "0.0.0.0", "--port", "8001"]`, misma semántica
de "correr desde `api/`" — `docker_config/Dockerfile.api:8` hace `COPY api/ .`).

**Working directory**: debe ser `api/`, porque `uvicorn app.scoring.main:app` es una invocación de
módulo que requiere que `app` sea importable como paquete top-level desde el cwd. Esto es
independiente de la resolución de artefactos ML: `api/app/scoring/artifacts.py:20` calcula
`REPO_ROOT = Path(__file__).resolve().parents[3]` (ancla en la ubicación del propio archivo, no en
cwd), así que `models/score_hibrido/config_score_hibrido.json` se encuentra sin importar desde
dónde se lance el proceso — pero el import de `app.scoring.main` sí exige cwd=`api/`.

**Puerto**: 8001. **Confirmado que `api/app/main.py` no existe** en el árbol de trabajo — el
entrypoint viejo fue movido a `legacy/app/main.py`, confirmado roto desde Fase 7
(`legacy/README.md`: `app/routes/ingest.py` importa un módulo `ueba.scoring` inexistente, y
`app/config.py` exige credenciales Supabase reales al importarse). No forma parte del sistema
activo — ver invariante de `CLAUDE.md`.

## 2. Endpoints — 17 rutas reales (`api/app/scoring/routes.py`)

Confirmado por grep exhaustivo de `@(router|app)\.(get|post|put|delete|patch)` en todo `api/`: no
hay ningún `.delete(` ni `.patch(` en el árbol — la tabla de abajo es la lista completa.

| Método | Path | file:línea | Auth | Body/params |
|---|---|---|---|---|
| POST | `/eventos` | `routes.py:58` | admin | `EventoIn` |
| GET | `/usuarios/{uid}/score` | `routes.py:65` | dashboard | path `uid` |
| POST | `/usuarios/{uid}/confirmar-accion` | `routes.py:87-91` | admin | `ConfirmarAccionIn` |
| POST | `/usuarios/{uid}/reset` | `routes.py:111` | admin | path `uid` |
| GET | `/usuarios/{uid}/historial` | `routes.py:117` | dashboard | query `desde`,`hasta`,`limit` (1-365, default 90) |
| GET | `/usuarios/historial` | `routes.py:136` | dashboard | query `limit` (1-1000, default 500) |
| GET | `/usuarios` | `routes.py:153` | dashboard | query `limit` (1-200, default 50), `offset` |
| GET | `/config/umbrales` | `routes.py:175` | dashboard | — |
| PUT | `/config/umbrales` | `routes.py:181` | admin | `UmbralesConfig` |
| GET | `/config/acciones` | `routes.py:190` | dashboard | — |
| PUT | `/config/acciones` | `routes.py:195` | admin | `AccionesConfig` |
| GET | `/config/reentrenamiento` | `routes.py:204` | dashboard | — |
| PUT | `/config/reentrenamiento` | `routes.py:209` | admin | `ReentrenamientoConfig` |
| POST | `/config/auditoria` | `routes.py:220` | admin | `AuditoriaEntryIn` |
| GET | `/config/auditoria` | `routes.py:229` | dashboard | query `limit` (1-200, default 50) |
| GET | `/health` | `routes.py:250` | **ninguna** | — |
| POST | `/auth/login` | `routes.py:301` | **ninguna** | `LoginIn` |

### ⚠ Gap confirmado — no existe endpoint para borrar un usuario

`POST /usuarios/{uid}/reset` (`routes.py:111-114`) es lo único parecido, y **no borra nada
persistente**: llama `reset_state(uid)` → `redis_state.py:220-221` →
`get_redis_client().delete(f"scoring:{uid}")`. Solo limpia la key de estado vivo en Redis. No toca
`historial_scores` ni `historial_politicas` en Postgres, no toca configuración global (excluye
prefijos `config:*` explícitamente, `redis_state.py:171-174`), y no existe ninguna entidad "usuario"
como registro persistido para borrar en primer lugar — los uids son claves implícitas que aparecen
en filas de historial y en la key de Redis, no un row en una tabla `usuarios`.

**Esto es un hallazgo, no una implementación.** Sesión read-only por decisión explícita del autor —
se documenta el gap con una propuesta de contrato, pendiente de decisión, sin tocar código:

```
DELETE /usuarios/{uid}   (tier admin)
  → borra scoring:{uid} en Redis (igual que reset)
  → borra filas de historial_scores WHERE uid = :uid
  → deja historial_politicas intacto (es auditoría de configuración global, no de un usuario)
  → 204 si existía algo que borrar, 404 si el uid no tenía estado ni historial
```
Sin esto, el único "borrado" disponible hoy en la práctica es el reset a nivel Redis vía
`/usuarios/{uid}/reset`, que un evaluador podría confundir con un borrado completo si no lee el
código — vale aclararlo explícitamente en cualquier guion de demo.

## 3. Variables de entorno leídas por `api/`

| Variable | file:línea | Default |
|---|---|---|
| `SCORING_API_KEY` | `auth.py:27-28,35` | ninguno (`None`) |
| `SCORING_ADMIN_KEY` | `auth.py:35,39,54` | ninguno |
| `ADMIN_PASSWORD` | `auth.py:69` | `"admin"` |
| `OPERADOR_PASSWORD` | `auth.py:77` | `"operador"` |
| `SUPABASE_DB_URL` | `history_store.py:17` | ninguno (leída a nivel de módulo) |
| `REDIS_URL` | `redis_state.py:21` | `"redis://localhost:6379/0"` |
| `SCORING_FAKE_REDIS` | `redis_state.py:90` | no-`"1"` → Redis real |
| `SCORING_CORS_ORIGINS` | `main.py:78` | `"http://localhost:5173"` |
| `HMAC_SECRET_KEY` | `security/hmac_integrity.py:9` | `"dev_secret_key"` (módulo no integrado, ver `CLAUDE.md`) |
| `ANONYMIZATION_SALT` | `security/anonymization.py:7` | `b"default_static_salt_for_dev"` (ídem) |

`main.py:13-17` carga `.env` con `load_dotenv()` **antes** de importar `redis_state`/
`history_store`, deliberado porque esos dos módulos leen sus env vars a nivel de import.

### Estado real del `.env` de raíz hoy (redactado, sin exponer secretos)

| Variable | Seteada | Forma |
|---|---|---|
| `SUPABASE_DB_URL` | sí | `postgresql://` apuntando al **Session Pooler** de Supabase (`aws-1-sa-east-1.pooler.supabase.com:5432`), password embebida real, no placeholder |
| `SUPABASE_URL` | sí | HTTPS a un proyecto `*.supabase.co` |
| `SUPABASE_ANON_KEY` / `SUPABASE_SERVICE_KEY` | sí, pero placeholder | literales `your_anon_key_here` / `your_service_role_key_here` — no consumidos por `api/app/scoring/` |
| `REDIS_URL` | sí | `rediss://` (TLS) a un host Upstash, con token/password real embebido |
| `SCORING_API_KEY` / `SCORING_ADMIN_KEY` | sí | valores demo cortos en texto plano (comentario explícito en `.env`: "no secretos") |
| `SCORING_FAKE_REDIS` | sí | `"0"` |
| `HMAC_SECRET_KEY` / `ANONYMIZATION_SALT` | no presentes en este `.env` | caen al default de código (`dev_secret_key` / salt fijo) |
| `SCORING_CORS_ORIGINS` | no presente | cae a `http://localhost:5173` |

## 4. Estado real de Redis y Postgres — verificado ahora, con la API real corriendo

Se levantó `uvicorn app.scoring.main:app --port 8001` desde `api/` con el `.env` real de la raíz, se
esperó a `"Application startup complete"`, y se hizo:

```
$ curl -s http://localhost:8001/health
{"status":"healthy","artefactos_cargados":true,"redis_ok":true,"redis_modo":"real",
 "postgres_configurado":true,"postgres_ok":true,
 "detalle":{"isolation_forest":true,"scaler_isoforest":true,"lstm_autoencoder":true,
            "scaler_lstm":true,"type_encoding":true,"lstm_threshold":true,
            "config_score_hibrido":true,"train_references":true}}
```

**Coincide exactamente** con el estado de cierre documentado en
`docs/api/dependencias_upstash_supabase.md` §3.3 (verificado 2026-08-05: Redis real vía Upstash,
Postgres vía Session Pooler con `postgres_ok=true`, 8/8 artefactos cargados). No hubo drift entre
esa sesión y hoy — se confirma en vivo, no se asume por lectura de `.env` solamente.

También se probó el comportamiento de auth con requests reales (sin `X-API-Key`):

```
GET  /usuarios   (sin header) -> 401
POST /eventos    (sin header) -> 403
```

Confirma que, con `SCORING_API_KEY`/`SCORING_ADMIN_KEY` seteadas como están hoy en el `.env`, la API
**no está en modo fail-open** — el fail-open del código (`auth.py:44-46,54-56`) solo se activa si
esas variables faltan, y hoy no faltan. Después de esta verificación se apagó el proceso
(`taskkill` sobre el PID de uvicorn); no quedó ningún servidor corriendo ni archivo modificado.

## 5. Fail-open — comportamiento y dónde se anuncia

`require_api_key` (`auth.py:42-49`): si ni `SCORING_API_KEY` ni `SCORING_ADMIN_KEY` están seteadas,
retorna sin chequear nada. `require_admin_key` (`auth.py:52-59`): si específicamente
`SCORING_ADMIN_KEY` falta, las rutas admin (`POST /eventos`, `POST /usuarios/{uid}/reset`,
`POST /usuarios/{uid}/confirmar-accion`, los 3 `PUT /config/*`, `POST /config/auditoria`) quedan
abiertas aunque `SCORING_API_KEY` esté seteada. Comparación con `hmac.compare_digest` cuando las
keys sí están configuradas. Warning de arranque en `main.py:39-44` (`_avisar_modos_degradados`) —
confirmado en el log real de esta sesión que **no** apareció ese warning, porque ambas keys están
seteadas en el `.env` actual.

## Notas de convención

Serie numerada `hallazgos_api_N.md` por política de `docs/README.md` §3.
`hallazgos_api_4.md` (278 líneas) ya está en el rango donde el propio índice recomienda arrancar
un número nuevo en vez de seguir agregando — de ahí `_5`, no un append a `_4`.
