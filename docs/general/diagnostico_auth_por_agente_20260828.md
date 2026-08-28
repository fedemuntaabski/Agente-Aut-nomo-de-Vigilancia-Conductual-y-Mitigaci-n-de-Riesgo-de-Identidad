# Diagnóstico: esquema de auth actual (X-API-Key global) → key por agente/host revocable

**Fecha**: 2026-08-28
**Rama**: `analysis/auth-por-agente`
**Motivo**: roadmap post-50% del PFI, RF 2.3 (hardening eje 2 — API, ver `[[pfi-eje2-hardening-api]]`). Objetivo final: migrar de dos keys globales (`SCORING_API_KEY`/`SCORING_ADMIN_KEY`) a una key individual por agente/host, revocable sin reiniciar el proceso.

Este documento es puro relevamiento de solo lectura contra el estado actual del código — no propone una implementación cerrada, no incluye cambios de código. La decisión de diseño concreta (punto 5) queda pendiente de sesión aparte con el autor.

## 1. Esquema de auth actual

Único módulo: `api/app/scoring/auth.py`. Sin `Settings`/`BaseSettings` — `os.getenv` directo. Sin `.env.example` en `api/`; `.env` raíz se carga completo en `main.py:27-32`, `api/.env` solo para `SMTP_*`/`GEMINI_*`.

Variables de auth:
- `SCORING_API_KEY` — tier dashboard (auth.py:39)
- `SCORING_ADMIN_KEY` — tier admin/ops (auth.py:39,43,66)
- `SCORING_STRICT_AUTH` — `"1"` fuerza 503 si falta key, en vez de fail-open (auth.py:32)
- `ADMIN_PASSWORD` / `OPERADOR_PASSWORD` — passwords del login hardcodeado (`admin`/`operador`), default `"admin"`/`"operador"` si no seteadas (auth.py:91,104)

Mecanismo (confirmado leyendo `auth.py` completo):
- Header `X-API-Key`, comparación con `hmac.compare_digest` (constant-time, no `==` plano) — auth.py:59,74,91,104.
- `require_api_key` (auth.py:46-61): acepta `SCORING_API_KEY` **o** `SCORING_ADMIN_KEY` (admin es superset). Si ninguna está configurada → fail-open (pasa sin validar) salvo `SCORING_STRICT_AUTH=1` → 503. Mismatch → 401.
- `require_admin_key` (auth.py:64-76): exige exactamente `SCORING_ADMIN_KEY`. Mismo fail-open/503. Mismatch → 403.
- `authenticate()` (auth.py:79-107): tabla hardcodeada de 2 usuarios en memoria. `admin` → devuelve la `SCORING_ADMIN_KEY` cruda; `operador` → devuelve `SCORING_API_KEY` cruda. El login **no crea una credencial nueva**, solo entrega de vuelta una de las dos keys globales ya existentes.

## 2. Mapa completo de endpoints (`api/app/scoring/routes.py`)

Único router activo: `app.scoring.routes.router`, incluido en `api/app/scoring/main.py:128`. (`api/app/main.py`, mencionado en comentarios como decoy incompatible con Supabase, **no existe** en este checkout — confirmado por glob.)

| Endpoint | Auth |
|---|---|
| **POST /eventos** | **`require_admin_key`** (routes.py:125) |
| GET /usuarios/{uid}/score | require_api_key (146) |
| POST /usuarios/{uid}/confirmar-accion | require_admin_key (202) |
| POST /usuarios/{uid}/reset | require_admin_key (223) |
| DELETE /usuarios/{uid} | require_admin_key (230) |
| GET /usuarios/{uid}/eventos-recientes | require_api_key (252) |
| GET /usuarios/{uid}/historial | require_api_key (261) |
| GET /usuarios/historial | require_api_key (280) |
| GET /usuarios | require_api_key (288) |
| GET /config/umbrales | require_api_key (317) |
| PUT /config/umbrales | require_admin_key (323) |
| GET /config/acciones | require_api_key (332) |
| PUT /config/acciones | require_admin_key (337) |
| GET /config/reentrenamiento | require_api_key (346) |
| PUT /config/reentrenamiento | require_admin_key (355) |
| POST /config/reentrenamiento-log | require_admin_key (374) |
| GET /config/reentrenamiento-log | require_api_key (387) |
| GET /config/drift-alerts | require_api_key (408) |
| GET /config/eventos | require_api_key (434) |
| PUT /config/eventos | require_admin_key (439) |
| GET /config/aprendizaje | require_api_key (451) |
| PUT /config/aprendizaje | require_admin_key (456) |
| GET /config/notificaciones | require_api_key (468) |
| PUT /config/notificaciones | require_admin_key (473) |
| POST /config/auditoria | require_admin_key (483) |
| GET /config/auditoria | require_api_key (492) |
| GET /health | **sin auth** (509 — única excepción, documentada en comentario 561-565) |
| GET /health/metrics | require_api_key (558) |
| POST /auth/login | sin auth (572 — no puede exigir la key que entrega) |

**Confirmado: `POST /eventos` usa `require_admin_key`** — el mismo tier que `PUT /config/umbrales`, `PUT /config/acciones`, `PUT /config/reentrenamiento`, etc.

**Evaluación de sentido de negocio**: no lo tiene. Un agente que solo reporta eventos de captura queda con el mismo privilegio que quien reconfigura umbrales/acciones/reentrenamiento de todo el sistema o borra usuarios (`DELETE /usuarios/{uid}`). Es un caso claro de sobre-privilegio: la superficie de daño de una key de agente filtrada (hoy inevitablemente la admin key completa, ver punto 3) incluye reconfigurar el sistema entero, no solo inyectar eventos falsos. Separar "reportar eventos" en su propio tier (ni dashboard-read ni admin-write) es un prerequisito natural de RF 2.3, independiente de si se llega a key-por-agente.

## 3. Quién llama con qué key

**Agente** (`agent/`):
- `agent/api_client.py:32-33` — `ScoringClient` setea header `X-API-Key` con `self.api_key` en la sesión; toda request (incluido `post_event`, POST /eventos) lo hereda.
- `agent/config.py:52,137-139` — `DEFAULT_API_KEY_ENV = "SCORING_AGENT_KEY"`; `AgentConfig.api_key` lee `os.getenv("SCORING_AGENT_KEY") or os.getenv("SCORING_ADMIN_KEY")`.
- **Hallazgo clave**: `SCORING_AGENT_KEY` está previsto del lado agente pero **nunca implementado del lado API** — `auth.py` solo reconoce `SCORING_API_KEY`/`SCORING_ADMIN_KEY`. En la práctica el agente siempre termina autenticando con **`SCORING_ADMIN_KEY` completa**. Ya señalado como riesgo en `docs/general/diagnostico_buenas_practicas.md:14,28`: "host comprometido = control admin total". Este diagnóstico lo re-confirma contra el código actual.
- También configurable por `--api-key` en CLI (`agent/main.py:85-86,124`), visible a cualquier proceso local vía `tasklist` (mismo doc, línea 30).
- Identidad por-host ya existe pero sin peso de auth: `agent/config.py:118-119`, `default_uid() = f"{platform.node()}-{getpass.getuser()}"` (hostname+usuario OS), viaja como `uid` en el evento. Candidato natural a duplicar como identidad de key, hoy es solo dato.

**Frontend** (`frontend/`):
- `frontend/src/api/client.ts:57-64,76-83` — `put()`/`postWithKey()` (usados por `PUT /config/*` y `POST /config/auditoria`) mandan `X-API-Key: getDashboardKey()`.
- `frontend/src/lib/dashboardAuth.ts:1-16` — `getDashboardKey()` = `sessionStorage['ueba-dashboard-key']` o, si no hay, `import.meta.env.VITE_SCORING_ADMIN_KEY`.
- Origen de esa key: build-time (`VITE_SCORING_ADMIN_KEY`, `frontend/.env.example:13`, documentado ahí mismo como "horneada en el bundle de Vite, visible en devtools, nunca usar en deploy real") o vía `POST /auth/login` cacheada en `sessionStorage`.
- **Login es gate de UI, no de auth real**: `frontend/src/App.tsx:84-89`, comentario explícito "no reemplaza la auth real del backend (X-API-Key por tier, sin tocar)". La autorización real de cada `PUT /config/*` sigue siendo el header `X-API-Key` validado server-side por `require_admin_key` — el login solo decide qué se muestra en el dashboard.

## 4. Multi-agente real

Diseño asume un agente único por defecto (CLAUDE.md: *"Un agente representa un único usuario, sobre un único endpoint"*), pero **sí hubo un incidente real con 2 agentes simultáneos**: `docs/general/sesiones_34.md:102-119` — dos agentes (`demo-pfi` y `catalogo-acciones-demo`) sondeando el mismo `DEMO_ROOT` en paralelo, contaminación cruzada que escaló falsamente a "crítico", corregido a mano con `POST /usuarios/demo-pfi/reset`. Multi-agente **existe como posibilidad y ya rompió algo**, pero no es un escenario de primera clase — nunca se aisló como variable de prueba.

`scripts/demo_exfil.py`/`scripts/ensayo_demo_pep.py` asumen exactamente un agente/uid por corrida (parámetro `--uid` único). Ningún código o doc contempla una flota de agentes con credenciales distintas; `uid` (hostname+usuario) es el único diferenciador hoy, sin peso de auth.

**Conclusión para dimensionar el esfuerzo**: hoy hay 1 agente real de demo, con evidencia de que 2 concurrentes ya causaron un bug de contaminación de estado (no de auth, pero mismo síntoma de "el sistema no distingue agentes"). Migrar a key-por-agente tiene sentido arquitectónico igual — resuelve tanto el sobre-privilegio (punto 2) como parte de la causa raíz del incidente de sesiones_34 (el sistema no tiene noción de "agente" como entidad, solo de `uid` como dato de evento).

## 5. Dónde vivirían las keys nuevas — evaluación de opciones

Patrones existentes relevados:

- **Redis (`config_store.py`)**: convención `scoring:config:<name>`, 7 keys hoy (umbrales, acciones, reentrenamiento, emails_admin, notif_niveles, eventos_recientes, umbral_aprendizaje), todo JSON vía `set`/`get` planos, **sin TTL, sin caché en proceso** — cada `get_*` relee Redis en cada call, por lo que un cambio vía `PUT` tiene efecto inmediato en el siguiente `GET`, sin reiniciar la API. Es exactamente el mecanismo de "revocar sin reiniciar" que RF 2.3 necesita, y ya es el patrón establecido para config runtime.
- **Postgres**: 7 tablas (001-007), sin Alembic, migraciones manuales vía `psql` (proyecto de 2 personas, decisión documentada). Patrón "RLS-sin-políticas": `ENABLE ROW LEVEL SECURITY` sin `CREATE POLICY`, la API conecta como owner (`postgres`) así que no le afecta — es aislamiento pensado para roles Supabase externos, no para la API misma. Precedente directo más relevante: `metricas_modelo` (006) con flag `es_vigente` (a lo sumo una fila vigente por modelo, hot-swap de `artifacts.py` sin reiniciar el proceso, ver RF-21) — mismo shape conceptual que "a lo sumo una key vigente por agente, revocable sin reiniciar". `eventos_crudos` (005) es el otro precedente de "tabla que crece con cada request", con deuda de retención ya documentada y aceptada como conocida.
- **Auth actual no tiene precedente de revocación**: `SCORING_API_KEY`/`SCORING_ADMIN_KEY` se leen de env var en cada request (no cacheadas — `os.getenv` es barato) pero **cambiarlas requiere reiniciar el proceso**, no hay endpoint de rotación. CLAUDE.md:108 lo confirma: "No hay proceso de bootstrap de identidad."

Pros/contras para una tabla/store de keys por-agente:

| Opción | Pros | Contras |
|---|---|---|
| **Redis puro** (`scoring:agents:{agent_id}` → `{key_hash, revocada, creado}`) | Encaja 1:1 con el patrón ya usado para config runtime; revocación inmediata sin restart (mismo mecanismo que ya resuelve el punto 3); sin dependencia nueva | Sin índice/listado nativo más allá de key lookup (necesitaría un SET aparte tipo `scoring:agents:index` para enumerar agentes); sin historial/auditoría de alta o revocación por sí solo |
| **Postgres puro** (tabla nueva, patrón `metricas_modelo`/`es_vigente`) | Encaja con el patrón ya usado para estado "vigente" (RF-21) y para auditoría (`historial_politicas`); persiste más allá de un flush de Redis; permite listar/auditar agentes con SQL | Se ejecutaría en el hot path de **cada** request (a diferencia de `metricas_modelo`, que se lee una vez al arrancar) — introduce una consulta Postgres donde hoy hay una comparación de string en memoria; rompe la latencia O(1) actual del auth check |
| **Híbrido** (Redis para el lookup en caliente + Postgres solo para el log de alta/revocación, mismo rol que `historial_politicas` hoy cumple para cambios de config) | Mantiene el hot path tan rápido como hoy; reutiliza dos patrones ya existentes sin inventar uno nuevo; da auditoría real (quién emitió/revocó qué key y cuándo) sin tocar el hot path | Dos lugares para razonar en vez de uno; requiere mantener ambos consistentes (mismo problema que ya maneja `comparar_y_promover`/`bootstrap_metricas_vigentes` para modelos, así que hay precedente de cómo resolverlo) |

Dado el volumen esperado (1 agente de demo hoy, escala de PFI, filosofía "no sobre-invertir en robustez productiva sin decisión consciente"), la opción híbrida es la que más se apoya en convenciones ya existentes del repo (Redis-para-estado-vivo + Postgres-para-historial es literalmente la invariante arquitectónica ya vigente) sin ser sobre-ingeniería nueva. Esto es una observación de encaje, no una decisión — la decisión de diseño concreta queda para una sesión de implementación aparte, con el autor.

## Fuera de alcance de este diagnóstico

- Diseño concreto del formato/generación de la key por-agente (random token, hash almacenado, prefijo identificable, etc.).
- Migración del `accion_id`/tier de `POST /eventos` a un tercer nivel de auth propio (señalado como necesario en el punto 2, no diseñado acá).
- Bootstrap de identidad (cómo un agente nuevo obtiene su primera key) — CLAUDE.md ya documenta que hoy "no hay proceso de bootstrap de identidad", y este diagnóstico no lo resuelve.
- Cualquier cambio de código, config o `docs/`. Este documento es puramente de lectura contra el estado del repo en la rama `analysis/auth-por-agente`, sin commits.
