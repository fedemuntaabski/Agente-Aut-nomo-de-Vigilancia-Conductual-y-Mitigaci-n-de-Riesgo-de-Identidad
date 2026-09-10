# Migración a AWS — diagnóstico previo (recuperado) + preguntas abiertas

Fecha: 2026-09-05. Solo lectura — sin cambios de código, sin IaC, sin instalación de
dependencias, sin commits.

**Dato nuevo respecto al diagnóstico del 02/09**: el reentrenamiento (Fase1-6, notebooks) se
sigue haciendo en local, no migra a AWS — créditos insuficientes para sostener el cómputo que
requiere (medición real: ~20,9h de corrida completa sobre el dataset actual, sesión
`analysis/decisiones-hybrid-service`/`pfi-entorno-python`). Todo lo demás (API en producción
sirviendo `/eventos`/`/score`/etc., frontend, e infraestructura para que agente y dashboard
hablen contra una API viva) sigue en pie como candidato a migrar. Redis (Upstash) y Postgres
(Supabase) quedan externos, no forman parte de la migración — decisión previa, sin cambios.

---

## Sección 1 — Diagnóstico original, `docs/general/diagnostico_migracion_aws_20260902.md` (verbatim)

# Diagnóstico: migración de `api/` y `frontend/` a AWS

Fecha: 2026-09-02. Solo lectura — sin cambios de código, sin IaC, sin instalación de
dependencias.

Alcance: `api/` y `frontend/` migran a AWS. `agent/` queda on-prem/local (Windows,
PEP), sin cambios. Redis (Upstash) y Postgres (Supabase) quedan externos, sin
cambios — ninguna de las dos invariantes de este archivo ("Redis como fuente de
verdad operativa", "toda escritura pasa por la API") se ve afectada por esta
migración en sí.

---

## 1. Inventario de secretos / variables de entorno

### Root `.env.example` (52 líneas)

| Var | file:line | Tipo | Uso |
|---|---|---|---|
| `SUPABASE_DB_URL` | `.env.example:8`, leído en `api/app/scoring/history_store.py:20` | **Secreto real** | Connect string Postgres. Sin ella, `historial_scores` queda silenciosamente deshabilitado (`history_store.py:43,49-52`). |
| `REDIS_URL` | `.env.example:16`, leído en `api/app/scoring/redis_state.py:23` | **Secreto real** | Conexión Upstash. Comentario en el propio `.env.example:11` marca `rediss://` como TLS obligatorio en Upstash — default local es `redis://localhost:6379/0` sin TLS. |
| `UPSTASH_REDIS_REST_URL` / `UPSTASH_REDIS_REST_TOKEN` | `.env.example:21-22` | — | Reservadas, **ningún código las consume** (`.env.example:18-20`). No inventariar como secreto activo. |
| `SCORING_API_KEY` | `.env.example:33`, `api/app/scoring/auth.py:41-43,54` | Config sensible, no secreto crítico | Tier dashboard. Comentario propio del repo: "bundlea en frontend, no es secreto real" (`.env.example:28-30`). |
| `SCORING_ADMIN_KEY` | `.env.example:34`, `auth.py:54,58,108,131` | **Secreto real** | Tier admin/ops. Comentario del repo dice "NUNCA en el browser" (`.env.example:31-32`) — contradicho en la práctica hoy (ver §3). |
| `SCORING_CORS_ORIGINS` | `.env.example:38`, `api/app/scoring/main.py:112` | Config, no secreto | Lista de orígenes permitidos, coma-separada. |
| `ADMIN_PASSWORD` / `OPERADOR_PASSWORD` | `.env.example:46-47`, `auth.py:153,156,166,169` | **Secreto real** | Passwords del login de 2 usuarios hardcodeados. Default si no seteadas: `"admin"`/`"operador"` (password = username). |
| `SCORING_STRICT_AUTH` | no está en `.env.example`, leído en `auth.py:47` | Config, no secreto | Fail-closed (503) vs. fail-open cuando faltan keys. |

### `api/.env.example` (22 líneas)

| Var | file:line | Tipo | Uso |
|---|---|---|---|
| `SCORING_FAKE_REDIS` | `api/.env.example:1`, `redis_state.py:124` | Config | Redis en memoria (testing). |
| `SMTP_HOST/PORT/USER/PASSWORD/FROM` | `api/.env.example:14-18`, `api/app/scoring/notifications.py:287,296-299` | `SMTP_PASSWORD` **secreto real**, resto config | Envío de email para `accion_id="notificar_admin"`. Sin configurar, la acción sigue siendo válida pero no envía nada (`api/.env.example:7-8`). |
| `GEMINI_API_KEY` | `api/.env.example:22`, `notifications.py:206` | **Secreto real** | Generación de narrativa opcional en emails de admin. |

### IAM (HU-16, no está en ningún `.env.example` revisado arriba)

| Var | file:line | Tipo |
|---|---|---|
| `IAM_PROVIDER` | `api/app/scoring/iam_providers.py:180` | Config (default `"mock"`) |
| `IAM_MOCK_URL` | `iam_providers.py:40` | Config (default `http://localhost:8002`) |
| `KEYCLOAK_BASE_URL` / `KEYCLOAK_REALM` / `KEYCLOAK_CLIENT_ID` | `iam_providers.py:65-68` | Config |
| `KEYCLOAK_CLIENT_SECRET` | `iam_providers.py:65-68` | **Secreto real** |

### Módulos no integrados (no tratar como protección activa — CLAUDE.md ya lo marca)

| Var | file:line |
|---|---|
| `HMAC_SECRET_KEY` | `api/app/security/hmac_integrity.py:9` |
| `ANONYMIZATION_SALT` | `api/app/security/anonymization.py:7` |

Ambas siguen apareciendo en `docker_config/docker-compose.yml:12-13` (env del
servicio `api`) aunque el código que las lee nunca se importa en el path activo.

### Frontend

| Var | file:line | Tipo | Uso |
|---|---|---|---|
| `VITE_API_URL` | `frontend/.env.example:1`, `frontend/src/api/client.ts:4` | Config, no secreto | Base URL de la API, consumida por `fetch`. |
| `VITE_SCORING_ADMIN_KEY` | `frontend/.env.example:13`, `frontend/src/lib/dashboardAuth.ts:3` | **Nunca secreto una vez buildeado** | Fallback dev-only de la admin key. Advertencia explícita ya en el repo: "viaja horneada en el bundle de Vite → visible en devtools. Aceptable solo en dev local; NUNCA usar esto en un deploy real" (`frontend/.env.example:10-12`). |

`frontend/.env` existe en disco con valores reales (`VITE_API_URL=http://localhost:8001`,
`VITE_SCORING_ADMIN_KEY=TU_SCORING_ADMIN_KEY`) pero está gitignored
(`frontend/.gitignore:14`), sin historial en git.

### Resumen — qué mover a gestión de secretos AWS

Secretos reales que hoy asumen `.env` local y necesitan salir de ahí:
`SUPABASE_DB_URL`, `REDIS_URL`, `SCORING_ADMIN_KEY`, `SCORING_API_KEY` (sensibilidad
baja pero igual credential), `ADMIN_PASSWORD`, `OPERADOR_PASSWORD`, `SMTP_PASSWORD`,
`GEMINI_API_KEY`, `KEYCLOAK_CLIENT_SECRET`. El resto (`VITE_API_URL`, `IAM_PROVIDER`,
`IAM_MOCK_URL`, `SCORING_CORS_ORIGINS`, `KEYCLOAK_BASE_URL/REALM/CLIENT_ID`) es
config de entorno, no secreto.

---

## 2. TLS y CORS

**CORS** — `api/app/scoring/main.py:112-118`:
```python
origins = os.getenv("SCORING_CORS_ORIGINS", "http://localhost:5173").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["*"],
)
```
Sin `allow_credentials` (default `False` en Starlette). Default de origen es el
dev server de Vite si `SCORING_CORS_ORIGINS` no está seteada.

**TLS** — ausente en toda la pila:
- Sin `ssl_keyfile`/`ssl_certfile` en ningún invocación de uvicorn (grep completo
  sobre `api/`, sin resultados).
- Sin config de nginx/reverse-proxy en el repo.
- `agent/config.py:48` — `DEFAULT_API_URL = "http://localhost:8001"`, HTTP plano.
- `docker_config/docker-compose.yml:9` expone la API en `8001:8001` plano, sin
  terminación TLS.

Este gap ya está documentado como **RF-02** en el repo, no es hallazgo nuevo:
- `docs/general/estado_casos_de_uso.md:24` — "RF-02 | Parcial | ... Gap: sin TLS
  entre agente y API — decisión de alcance ya documentada en CLAUDE.md."
- `docs/general/estado_casos_de_uso.md:80` — CU-01 marcado "Parcial, arrastrado
  de RF-02 (sin TLS, alcance aceptado)".
- `docs/general/diagnostico_estado_real_20260825.md:50` — mismo gap confirmado.

**Criticidad al exponer públicamente**: hoy el gap es aceptable porque tanto
API como frontend viven en localhost/red local de demo. Una vez la API tenga IP/DNS
pública en AWS, HTTP plano expone en tránsito: `X-API-Key` de cada request,
credenciales de login (`admin`/`operador` + password), y el payload completo de
eventos — sube de "simplificación de alcance" a "credenciales interceptables por
cualquiera en la ruta de red". CORS en sí no cambia de criticidad por la migración,
pero su origen default (`localhost:5173`) sí necesitará reflejar el dominio real
del frontend una vez éste deje de correr en `localhost`.

---

## 3. Autenticación

**Login** — `api/app/scoring/auth.py:144-172` (`authenticate()`): dos usuarios
hardcodeados en código, `"admin"` (línea 150) y `"operador"` (línea 163), password
comparada con `hmac.compare_digest` contra `os.getenv("ADMIN_PASSWORD", "admin")`
(línea 156) / `os.getenv("OPERADOR_PASSWORD", "operador")` (línea 169) — **si las
env vars no están seteadas, el password es literalmente el nombre de usuario**.

**Frontend** — `frontend/src/components/AdminKeyForm.tsx:31-44` es un form
username/password plano, sin credenciales hardcodeadas del lado cliente (la
validación es server-side). Tras login exitoso:
- `frontend/src/lib/dashboardAuth.ts:14-16` (`getDashboardKey`) — lee de
  `sessionStorage.getItem('ueba-dashboard-key')`, con fallback a
  `import.meta.env.VITE_SCORING_ADMIN_KEY` (línea 3).
- `frontend/src/api/client.ts:33-38,48-53,57-64,76-83` — header `X-API-Key`
  adjuntado en `get`/`put`/`del`/`postWithKey`, usado contra `/config/*`.
- `client.ts:67-72` (`post`, usado solo para `/auth/login`) — sin `X-API-Key`.

**Fail-open confirmado** en `auth.py`:
- `require_api_key` (`:82-97`): sin `SCORING_API_KEY`/`SCORING_ADMIN_KEY`
  configuradas y sin `SCORING_STRICT_AUTH=1`, **pasa sin validar** (comentario
  explícito en línea 93-94). Con `SCORING_STRICT_AUTH=1`, responde `503` en vez
  de abrir.
- `require_agent_key` (`:100-126`) y `require_admin_key` (`:129-141`) — mismo
  patrón.
- Confirmado en runtime: `api/app/scoring/main.py:50-66`
  (`_avisar_modos_degradados()`) loguea al arrancar "la API corre SIN
  autenticacion, todos los endpoints quedan abiertos" (línea 59-60) cuando no
  hay keys.

**Qué de esto NO es aceptable para internet público:**
- Fail-open sin forzar `SCORING_STRICT_AUTH=1` — en AWS sin las 3 env vars de
  key seteadas, la API queda abierta a cualquiera en internet, no solo en la LAN
  de demo.
- Passwords default `admin`/`operador` — triviales, deben forzarse via las env
  vars antes de exponer.
- `VITE_SCORING_ADMIN_KEY` horneada en el bundle — el propio repo ya advierte
  que es solo para dev local; en un build de producción publicado en S3/CloudFront
  esa env var no debe setearse (el fallback quedaría visible en devtools para
  cualquier visitante).
- Dos usuarios hardcodeados en código fuente, sin mecanismo de rotación/alta de
  usuarios — aceptable para demo PFI, no para un gate real de acceso público.

**Qué sí es aceptable tal cual** (no es hallazgo, es diseño ya consciente):
`X-API-Key` + sessionStorage como mecanismo en sí, dado el alcance del proyecto
(RF 2.3 ya documenta que "key global" es una limitación conocida y aceptada, no
identidad por-agente ni RBAC real).

---

## 4. Ruta de red agente → API

**URL** — `agent/config.py:48-49`:
```python
DEFAULT_API_URL = "http://localhost:8001"
```
Sin env var equivalente (a diferencia de la API key, que sí lee
`SCORING_AGENT_KEY`/`SCORING_ADMIN_KEY` de entorno). Único override: flag CLI
`--api-url` (`agent/main.py:86`). Migrar la API a AWS requiere pasar esa flag
explícitamente en cada invocación/launcher del agente — no hay un cambio de
config centralizado.

**Timeouts y reintentos** — `agent/api_client.py`:
- `timeout_sec: float = 30.0` (línea 38), `connect_retry_attempts: int = 2`
  (línea 39), `connect_retry_backoff_sec: float = 0.25` (línea 40).
- `_request` (`:63-81`) reintenta `ConnectionError`/`Timeout`/HTTP `>=500`; **no**
  reintenta 4xx (comentario explícito: "4xx nunca reintenta, error de cliente").
- Backoff exponencial con jitter (`:83-96`): `backoff * (2 ** (attempt-1)) + jitter(0-0.05s)`.
- Peor caso por request: hasta 3 intentos × 30s + backoff ≈ ~90s bloqueando antes
  de fallar definitivamente una llamada.

**Circuit breaker 401/403** (RF 2.3 iteración 2, ya pensado con fallas de red reales
en mente, no solo localhost):
- `DEFAULT_BREAKER_THRESHOLD = 3`, `DEFAULT_BREAKER_POLL_INTERVAL_SEC = 300.0`
  (`agent/config.py:110-121`). Comentario propio del código ya liga el valor de
  300s al TTL de 3h del buffer: "con el TTL de 3h (10800s) del buffer, caben ~36
  sondeos antes de que el evento mas viejo expire" (`config.py:117-120`).
- `_actualizar_breaker` (`api_client.py:98-119`): abre a 3 401/403 consecutivos,
  cierra solo con un 2xx (un 5xx/timeout no resetea el contador).
- `agent/main.py:256-275`: con breaker abierto, solo el reintento del buffer
  (`flush_pending`) se frena a cada 300s — el loop de captura/envío de eventos
  nuevos sigue corriendo cada `poll_interval_sec` (1s) sin cambios.

**Evaluación del diseño actual frente a un salto real a internet**: el breaker
fue diseñado ya asumiendo que la API puede estar caída/inalcanzable por tiempo
prolongado (de ahí el cálculo explícito contra el TTL del buffer) — no es un
valor pensado ingenuamente para localhost. El umbral de 3 fallos consecutivos y
el sondeo de 300s no cambian de naturaleza al cruzar a internet real: siguen
siendo la misma señal (credencial muerta vía 401/403), independiente de la
distancia de red. Lo que sí cambia es la frecuencia de timeouts/5xx por causas
de red genuinas (latencia variable, pérdida de paquetes) que antes eran
prácticamente inexistentes en localhost — esos no activan el breaker (solo
401/403 lo hacen) pero sí consumen los 30s×3 intentos de `_request` con más
frecuencia de la que el diseño original habría visto en pruebas locales. No hay
evidencia en el repo de que estos valores se hayan validado contra latencia de
internet real — mismo criterio de transparencia que el resto de constantes sin
evidencia empírica documentadas en CLAUDE.md.

**Buffer JSONL** — `agent/event_buffer.py`: TTL 3h (`DEFAULT_BUFFER_TTL_HOURS`),
tope 20000 eventos (`DEFAULT_BUFFER_MAX_EVENTS`), flush oldest-first, corta en el
primer envío fallido del ciclo (`flush_pending`, `:65-113`).

**Cadencia de envío** — `agent/main.py`: poll cada 1s (`DEFAULT_POLL_INTERVAL_SEC`,
`config.py:88-90`), un `POST /eventos` por evento individual, sin batching
(`handle_signal`, `main.py:183-201`). Este es el tráfico que pasa de loopback a
recorrer internet real: 1 request HTTP por evento capturado, con el volumen real
gobernado por `DEFAULT_MAX_EVENTS_PER_MINUTE = 180` (`config.py:97`).

---

## 5. Supuestos de latencia baja / colocación

| Componente | Valor | file:line | Nota |
|---|---|---|---|
| `IAM_TIMEOUT_SEC` | 1.0s | `api/app/scoring/iam_providers.py:40-44` | Comentario propio: "Corto porque vive en el camino de scoring en caliente... pero sigue siendo un mock local" — explícitamente dimensionado para colocación. |
| `KEYCLOAK_TIMEOUT_SEC` | 1.0s | `iam_providers.py:65-71` | Mismo criterio, "sin evidencia empírica propia". |
| `SMTP_TIMEOUT_SEC` | 3s | `notifications.py:44` | — |
| `GEMINI_TIMEOUT_SEC` | 6s (techo total) | `notifications.py:53` | No bloquea `POST /eventos` más que esto. |
| Redis `socket_connect_timeout` | 5s | `redis_state.py:133-135` | Ya apunta a Upstash remoto hoy — sin cambio esperado por esta migración. |
| Postgres `connect_timeout` | 3s, pool `size=2/overflow=3` | `history_store.py:51-56` | Ya remoto (Supabase) — sin cambio esperado. |
| Frontend polling (RNF-02) | `POLL_INTERVAL_MS=2000` | `frontend/src/lib/queryConfig.ts:1` | Usado como `refetchInterval`/`staleTime` en 6 hooks React Query (`useHealth`, `useUserEventosRecientes`, `useUserScore`, `useUsuariosHistorial`, `useUserHistorial`, `useUsersList`) — pasa de loopback a través de internet. |
| `historial_scores` | sin timeout propio | `history_store.py:77,107,117,124,136,139,163,172` | Solo hereda el `connect_timeout=3` del engine compartido; sin retry en ningún path (write/read/delete). |

El punto de mayor riesgo real es `IAM_TIMEOUT_SEC`/`KEYCLOAK_TIMEOUT_SEC = 1.0s`
en el hot path de `POST /eventos` — si el proveedor IAM real (Keycloak) queda en
una red distinta a la API (no necesariamente el caso si ambos van a AWS, pero
sí si Keycloak sigue on-prem), 1.0s puede no alcanzar y degradaría silenciosamente
a `(None, None)` (fail-safe ya documentado en CLAUDE.md). Redis y Postgres ya son
remotos hoy (Upstash/Supabase) — la migración de `api/` a AWS no introduce
colocación nueva ahí, potencialmente la mejora si la región AWS queda más cerca
de esos servicios que la ubicación actual de desarrollo.

---

## 6. Estado de containerización

**Docker Compose confirmado roto/deprioritizado** — bug real verificado en
`docker_config/docker-compose.yml:46`:
```yaml
- VITE_SCORING_API_KEY=${VITE_SCORING_API_KEY:-}
```
Nombre de variable retirado; el frontend solo lee `VITE_SCORING_ADMIN_KEY`
(`frontend/src/lib/dashboardAuth.ts:3`) — con `SCORING_ADMIN_KEY` configurada
del lado API, el stack dockerizado tal cual falla con 403 en `PUT /config/*`.
Ya documentado en CLAUDE.md, confirmado vigente.

**Servicio `api` en compose** (`docker_config/docker-compose.yml:4-17`): setea
`REDIS_URL`, `HMAC_SECRET_KEY`, `ANONYMIZATION_SALT` — **no** setea
`SCORING_API_KEY`/`SCORING_ADMIN_KEY`/`SCORING_CORS_ORIGINS`, por lo que el
container corre fail-open por default.

**Dockerfiles existentes**:
- `docker_config/Dockerfile.api` — funcional en su forma: `python:3.11-slim` +
  `pip install -r requirements.txt` + `CMD uvicorn app.scoring.main:app --host
  0.0.0.0 --port 8001` (sin `--reload`, a diferencia del comando documentado
  para desarrollo). Sin TLS, sin usuario no-root, sin `HEALTHCHECK` directive.
- `docker_config/Dockerfile.ml_core` — existe, no revisado en detalle (fuera del
  alcance de esta migración, `ml_core/` no está en el scope pedido).
- **Frontend no tiene Dockerfile** — compose usa la imagen genérica
  `node:lts-alpine` montando el código fuente y corriendo
  `npm install && npm run dev -- --host` (`docker-compose.yml:39-43`): es un
  contenedor de dev server, no un build de producción containerizado.

Hecho reportado sin recomendación de camino (contenedores vs. sin contenedores
queda en preguntas abiertas).

---

## 7. Frontend — build Vite y URLs de API

**Build estático confirmado**: `frontend/vite.config.ts` (8 líneas) sin `base`
custom, sin `server.proxy`, sin config SSR. `frontend/package.json` scripts:
`"dev": "vite"`, `"build": "tsc -b && vite build"`, `"preview": "vite preview"`.
Dependencias todas client-side (`react`, `react-dom`, `react-router-dom`,
`@tanstack/react-query`, `recharts`) — sin Next.js/Remix/framework con servidor.
Output verificado en disco: `frontend/dist/index.html` + `frontend/dist/assets/`
+ `favicon.svg` — portable tal cual a hosting estático (S3+CloudFront u
equivalente, sin exigir un servidor Node corriendo en producción).

**URL de API ya configurable, sin hardcodear**:
```
frontend/src/api/client.ts:4: const API_URL = (import.meta.env.VITE_API_URL as string).replace(/\/+$/, '')
```
Grep de `localhost|127.0.0.1` sobre `frontend/src` — **sin matches**. El único
lugar donde aparece `localhost` es el valor default en `frontend/.env.example:1`
y en el `.env` local gitignored — no en código fuente. No hace falta ningún
trabajo de "volver configurable" la URL de API: ya lo es, vía `VITE_API_URL` en
tiempo de build.

**Routing** — `frontend/src/App.tsx:2,113` usa `BrowserRouter` (pushState, no
`HashRouter`) de `react-router-dom` v7, con rutas anidadas (`/usuarios/:uid`,
`/historial`, `/alertas`, `/umbrales`, `/auditoria`, `/salud`). Dato técnico
relevante para el hosting elegido: cualquier hosting estático necesitará una
regla de rewrite (todo path desconocido → `index.html`) para que las rutas
anidadas no devuelvan 404 al refrescar o acceder directo por URL.

---

## 8. Health-check / readiness endpoints

- **`GET /health`** — `api/app/scoring/routes.py:513-559`. Sin auth (única
  excepción documentada en el propio código, línea 568: "`/health` es la unica
  excepcion sin auth hoy"). Chequea: presencia de artifacts de modelo, ping a
  Redis, modo Redis (fake/real), Postgres configurado/alcanzable, conteo de
  eventos crudos. Devuelve `"healthy"`/`"degraded"`. Apto tal cual para un
  health-check anónimo de load balancer/target group.
- **`GET /health/metrics`** — `routes.py:562-570`, gated por
  `require_api_key` (tier dashboard). Devuelve métricas de latencia de scoring.
  No apto como check anónimo de infraestructura sin pasar la key.
- No existen `/healthz`, `/ready`, `/status`, `/livez`. Si el target de AWS
  exige un endpoint con nombre/contrato específico, `/health` es el candidato
  más cercano ya existente, sin necesidad de crear uno nuevo — decisión de si
  alcanza queda para la sección de preguntas abiertas.

---

## 9. Cómo se levantan hoy API y frontend vs. arranque production-ready

**Hoy (documentado en README.md y en el propio código):**
- API: `cd api && uvicorn app.scoring.main:app --reload --port 8001`
  (`README.md:217-226`, mismo comando en el docstring de
  `api/app/scoring/main.py:1-6`). `--reload` es flag de desarrollo
  (auto-reload en cambios de archivo), no apto para producción.
- Frontend: `cd frontend && npm run dev` (`README.md:228-235`) — dev server de
  Vite, no el build estático (`vite build` + servir `dist/`).
- Agente: `python -m agent.main --uid demo-pfi --country AR`
  (`README.md:237-243`), explícitamente no containerizado, corre en el host.

**Ausente en todo el repo**: Procfile, config de gunicorn/systemd/supervisor,
config de múltiples workers uvicorn, cualquier script de arranque "production
mode" distinto del comando de dev documentado. El único artefacto más cercano a
producción es `docker_config/Dockerfile.api`, cuyo `CMD` sí omite `--reload`
pero no agrega workers ni proceso manager.

**Brecha concreta a cubrir para un arranque production-ready** (reportado como
hallazgo, sin prescribir la solución AWS): quitar `--reload`, definir cantidad
de workers uvicorn (o un proceso manager delante), servir el build estático del
frontend en vez del dev server de Vite, y decidir dónde vive cada uno de esos
procesos dentro de la arquitectura AWS elegida.

---

## Preguntas abiertas para decidir antes de elegir arquitectura

- **Contenedores vs. sin contenedores**: `Dockerfile.api` ya existe y es
  funcional en su forma pero sin hardening de producción (usuario root, sin
  healthcheck, sin TLS) — ¿conviene invertir en llevarlo a producción (camino
  ECS/Fargate/App Runner) o desplegar directo sobre EC2/Elastic Beanstalk sin
  contenedores? El frontend no tiene ningún Dockerfile hoy — decidir si
  contenedorizarlo tiene sentido dado que su output es 100% estático.
- **TLS**: ¿terminar en un balanceador/gateway administrado de AWS, o
  implementarlo en la propia app (uvicorn con `ssl_keyfile`/`ssl_certfile`)?
  Ninguno de los dos caminos existe hoy en el código.
- **Gestión de secretos**: Secrets Manager vs. SSM Parameter Store para la
  lista de §1 — costo y necesidad real de rotación automática a esta escala
  (PFI, tráfico bajo) son las variables a sopesar.
- **Autenticación real**: el gate actual (2 usuarios hardcodeados, fail-open
  sin `SCORING_STRICT_AUTH=1`, key admin bundleable) — ¿se endurece antes de
  exponer la API a internet, o se acepta como limitación de alcance documentada
  también en este despliegue (mismo criterio que CLAUDE.md ya aplica a la
  versión local)?
- **Circuit breaker del agente** (`threshold=3`, `poll=300s`): ¿se revisan estos
  valores para el nuevo escenario de latencia/fiabilidad de internet real, o se
  mantienen tal cual dado que ya fueron diseñados asumiendo fallas de red
  prolongadas (cálculo contra el TTL del buffer de 3h)?
- **Hosting del frontend**: confirmado 100% estático y portable — falta decidir
  el servicio concreto y la regla de rewrite para `BrowserRouter`.
- **CORS de producción**: `SCORING_CORS_ORIGINS` necesita reflejar el dominio
  real del frontend en AWS — ¿dominio propio, subdominio de un servicio
  administrado, o IP/URL generada por el hosting elegido?
- **`IAM_TIMEOUT_SEC`/`KEYCLOAK_TIMEOUT_SEC` (1.0s)**: si Keycloak real queda en
  una red distinta a la API en AWS, ¿se revisa este valor o se acepta el
  fail-safe existente (degrada a `role`/`department` vacíos sin romper
  `POST /eventos`)?
- **Costo**: proyecto es PFI, presupuesto tipo PyME — para tráfico bajo/demo,
  ¿qué nivel de redundancia/HA se justifica realmente vs. la opción más barata
  disponible en cada punto de decisión de arriba?

---

## Sección 2 — Grupo A: preguntas respondidas investigando el repo (con evidencia)

### ¿Hay dato medido de CPU/RAM de la API hoy, o solo `/health/metrics` de latencia?

Solo latencia. Grep exhaustivo de `psutil`, `memory_info`, `resource.getrusage`, `cpu_percent`
en `api/` — cero resultados. `psutil` sí aparece en `agent/collectors.py`, `agent/enforcement.py`,
`agent/main.py`, `agent/process_filter.py`, pero exclusivamente para vigilar/enforcar sobre
**otros** procesos del host monitoreado (el trabajo del PEP), nunca para medir el propio
consumo del agente o de la API.

`GET /health` (`api/app/scoring/routes.py:536-582`) chequea presencia de artifacts, Redis
reachability, Postgres reachability/configurado, contadores de error — nada de recursos.

`GET /health/metrics` (`routes.py:585-593`, gated `require_api_key`, RF 2.5) expone
`HealthMetrics{muestras, promedio_ms, p95_ms}` — ventana en memoria de las últimas 100 muestras
de `process_event()` (`hybrid_service.py:60-74`). Es latencia end-to-end (incluye 2 round-trips
remotos: Upstash y Supabase, no cómputo puro) — documentado explícitamente en
`docs/general/rf2_5_observabilidad_health_implementacion.md:50`: "si la intención es medir solo
el cálculo de score (CPU, sin red), este endpoint no es la métrica correcta tal como está
diseñado". Único dato cuantitativo real disponible: ~680ms avg / ~1032ms p95 sobre 8 muestras
(mismo doc) — muestra insuficiente para sizing de instancia.

**Conclusión**: sizing de cómputo AWS (CPU/memoria de task Fargate, tipo de instancia EC2,
memoria de Lambda) requiere profiling nuevo — no hay nada reusable del repo.

### Estado real de `docker_config/Dockerfile.api` y `docker-compose.yml` — ¿punto de partida viable o rehacer desde cero?

**Dockerfile.api** (11 líneas) — entrypoint correcto (`app.scoring.main:app`, coincide con el
módulo real; no existe `api/app/main.py` en absoluto, confirmado por listado de `api/app/` —
solo `scoring/`, `security/`, `utils/`, `__init__.py`), puerto correcto (8001), `CMD` ya omite
`--reload`. Gaps: sin `HEALTHCHECK`, corre como root (sin `USER`), sin TLS, sin workers/proceso
manager (gunicorn/supervisor) delante del `uvicorn` bare.

**docker-compose.yml** (49 líneas) — roto, confirmado en código (no solo por CLAUDE.md):
línea 46 sigue mandando `VITE_SCORING_API_KEY` (retirada, el frontend solo lee
`VITE_SCORING_ADMIN_KEY` en `dashboardAuth.ts:3`) → con `SCORING_ADMIN_KEY` seteada del lado
API, el stack dockerizado falla con 403 en `PUT /config/*`. Además: el servicio `api` (líneas
4-17) solo setea `REDIS_URL`, `HMAC_SECRET_KEY`, `ANONYMIZATION_SALT` — **no** setea
`SCORING_API_KEY`/`SCORING_ADMIN_KEY`/`SCORING_CORS_ORIGINS`/`SUPABASE_DB_URL` → corre fail-open
y sin `historial_scores`. `HMAC_SECRET_KEY`/`ANONYMIZATION_SALT` van a módulos no integrados
(confirmado: solo se referencian a sí mismos, ningún import externo) — env vars sin efecto real.
Frontend sin Dockerfile — compose monta código fuente en `node:lts-alpine` genérico y corre
`npm run dev -- --host` (dev server, no build de producción).

**Veredicto**: punto de partida viable para `Dockerfile.api` (base image, deps, entrypoint,
puerto ya correctos) con fixes moderados antes de producción (HEALTHCHECK, usuario no-root,
workers, TLS decision). `docker-compose.yml` necesita reescritura de las env vars del servicio
`api` y de la variable retirada del frontend como mínimo — no es "rehacer desde cero" pero
tampoco "usable tal cual". Frontend necesita Dockerfile nuevo si se decide contenedorizarlo (o
ningún Dockerfile si se opta por hosting estático S3+CloudFront).

### Dependencias externas confirmadas — ¿alguna que se haya escapado del diagnóstico original?

Todas las ya conocidas se confirman, y se agrega detalle de comportamiento fail-open/timeout:

| Servicio | Dónde | Env vars | Comportamiento si falla/no está configurado |
|---|---|---|---|
| Gmail SMTP | `notifications.py:287-357` (`smtplib.SMTP`) | `SMTP_HOST/PORT/USER/PASSWORD/FROM` | Opcional. Sin `SMTP_HOST`, retorna temprano sin error (línea 287-290). Toda la función envuelta en `try/except Exception` que solo loguea — nunca bloquea `POST /eventos`. |
| Gemini API | `notifications.py:36,206-270` (`requests.post`) | `GEMINI_API_KEY` | Opcional. Sin key, skip inmediato. Timeout 6s techo (`GEMINI_TIMEOUT_SEC`). Cualquier error/429/respuesta no parseable → `None`, el email cae a formato mecánico sin narrativa IA. |
| IAM (Mock/Keycloak) | `iam_providers.py`, envuelto por `iam_service.py` | `IAM_PROVIDER` (default `mock`), `IAM_MOCK_URL`, `KEYCLOAK_BASE_URL/REALM/CLIENT_ID/CLIENT_SECRET` | Opcional/fail-open en la capa `iam_service.py` (`resolver_rol_departamento`, líneas 57-69): cualquier excepción del provider → `(None, None)`, nunca bloquea `POST /eventos`. `AzureADIAMProvider` es stub sin implementar (`iam_providers.py:158-175`, `raise NotImplementedError`) — solo evidencia de extensibilidad para la defensa, no integración real. |

Grep exhaustivo de `requests.`/`httpx`/`smtplib`/patrones de API key/base-URL en
`api/app/scoring/` confirma: **solo `iam_providers.py` y `notifications.py` hacen llamadas
salientes**. No hay ninguna otra dependencia externa escondida.

### Variables de entorno/secrets reales — listado completo (raíz, `api/`, `frontend/`)

No existe `agent/.env.example` — el agente no tiene archivo de ejemplo propio; su único
mecanismo de apuntar a una API distinta es el flag CLI `--api-url` (`agent/main.py:86`), sin
variable de entorno equivalente — brecha real para reapuntar el agente a AWS sin tocar cada
invocación a mano.

Ver tabla completa en la Sección 1, §1 (recuperada verbatim del diagnóstico 02/09) — sigue
vigente sin cambios tras la re-verificación de esta sesión. Resumen de qué mover a gestión de
secretos AWS: `SUPABASE_DB_URL`, `REDIS_URL`, `SCORING_ADMIN_KEY`, `SCORING_API_KEY`,
`ADMIN_PASSWORD`, `OPERADOR_PASSWORD`, `SMTP_PASSWORD`, `GEMINI_API_KEY`,
`KEYCLOAK_CLIENT_SECRET`. El resto es config no-secreta.

### TLS (RF-02) vs. diagnóstico de migración del 02/09 — ¿contradicción?

**Sin contradicción.** El diagnóstico TLS (`docs/general/diagnostico_rf02_tls_agente_api_20260905.md`,
05/09) cita textualmente la pregunta abierta que dejó el diagnóstico de migración
("¿terminar TLS en un balanceador/gateway administrado de AWS, o implementarlo en la propia
app? Ninguno de los dos caminos existe hoy en el código") y construye sobre ella, no la
cuestiona. Ambos documentos convergen en la misma preferencia arquitectónica: terminar TLS en
un gateway/balanceador administrado (ALB/API Gateway + ACM), no en la app.

El diagnóstico TLS evalúa 3 opciones para TLS agente↔API local (self-signed en uvicorn, mkcert,
reverse-proxy Caddy en puerto nuevo 8443) y encuentra que **solo el reverse-proxy tiene "alto"
reuso hacia AWS** — porque establece exactamente el patrón ALB+ACM: el proxy/gateway termina
TLS, el backend queda en plaintext interno. Las otras dos opciones (TLS directo en uvicorn) se
descartan explícitamente por "bajo" reuso, ya que ese trabajo se tira si AWS decide terminar TLS
en un ALB. Recomendación de timing del diagnóstico TLS: esperar la decisión de arquitectura AWS
antes de implementar nada — si hay presión académica por cerrar CU-01 antes, el único camino de
bajo arrepentimiento es Caddy en puerto nuevo, nunca self-signed/mkcert directo en el puerto 8001
existente.

Distinción de alcance (no contradicción): el diagnóstico de migración discute TLS en el contexto
de exposición pública API↔frontend/internet; el diagnóstico RF-02 está acotado estrictamente a
agente↔API. Ambos marcan la porción frontend↔API (browser) como gap relacionado pero separado.

### Limitaciones de arquitectura que condicionan qué tan gestionado puede ser el servicio elegido

**`artifacts.py`** (`api/app/scoring/artifacts.py:20-44`): todos los paths de artifacts son
relativos al checkout local en disco — `scripts/models/isolation_forest.joblib`,
`scripts/models/lstm_autoencoder.keras`, `scripts/models/lstm_threshold.pkl`,
`data/feature/scaler_isoforest.pkl`, `data/feature/scaler_lstm.pkl`,
`data/feature/type_encoding.pkl`, `models/score_hibrido/config_score_hibrido.json`,
`models/score_hibrido/iso_train_reference.pkl`,
`models/score_hibrido/lstm_user_mean_error_train_reference.pkl` — cargados una vez al arrancar
vía `load_artifacts()` (`main.py:74`, en `lifespan`). No hay abstracción de storage remoto
(S3/EFS) hoy. En cómputo serverless/efímero, esto exige empaquetar el árbol completo dentro del
deploy o migrar a un storage remoto — trabajo no hecho.

**`reload_artifacts()`** (RF-21 hot-swap, `artifacts.py:123-135`): relee los mismos paths locales
y reemplaza el global `_artifacts` en memoria. En una instancia única esto funciona; en
multi-instancia (ECS con N tasks, escalado horizontal) **solo la instancia que corrió el
pipeline ve el modelo nuevo** — las demás (o una instancia fresca tras cold start) no se enteran
sin storage centralizado.

**`reentrenamiento_scheduler.py`** (`_REPO_ROOT` en línea 25, `construir_comandos_pipeline()`
líneas 87-136): shellea a `python scripts/export_clue_combinado.py` y
`jupyter nbconvert --execute --inplace` sobre los 6 notebooks Fase1-6, con `cwd` en el repo
completo. **Fundamentalmente incompatible con cómputo efímero/stateless tal como está escrito**
— requiere filesystem persistente y escribible con todo `scripts/`, jupyter instalado, y tiempo
de ejecución (~20,9h medidas) que excede cualquier límite típico de serverless. Esto es
**moot para esta migración en particular** porque el reentrenamiento ya no migra (dato nuevo de
esta sesión) — pero confirma una consecuencia concreta: si `reentrenamiento_automatico=True` en
la API remota (AWS), el disparador periódico (`loop_reentrenamiento_periodico`,
`main.py` lifespan) seguiría corriendo en la API de AWS pero ya no tendría ningún pipeline local
que ejecutar ahí — ver Grupo B para la pregunta que esto abre.

**No aplica al lado API**: `agent/event_buffer.py` (buffer JSONL) y `DEMO_ROOT`
(`agent/config.py:24-47`) son enteramente del lado agente (proceso que corre en el host
vigilado), confirmado por grep sin resultados de `DEMO_ROOT`/temp-dir/buffer local en
`api/app/scoring/` más allá de los paths de artifacts y del pipeline de reentrenamiento ya
listados arriba.

---

## Sección 3 — Grupo B: preguntas para el autor (sin responder)

1. Tipo de cuenta AWS disponible (AWS Educate / Free Tier / cuenta paga propia) y créditos
   restantes reales, si se conocen.
2. ¿La API necesita estar disponible 24/7, o alcanza con que esté arriba solo durante
   demos/presentaciones puntuales (habilita opciones más baratas, ej. apagar el cómputo fuera de
   esas ventanas)?
3. Tolerancia a downtime/caídas — ¿es aceptable que se caiga y haya que reiniciarla a mano,
   dado que es un PFI y no un producto con usuarios reales?
4. ¿Cómo se conecta el reentrenamiento local (que sigue en la máquina del autor) con la API una
   vez en AWS? Hoy el reentrenamiento automático dispara reload de artifacts y escribe en
   `historial_reentrenamientos`/`metricas_modelo` (Postgres) — si la API se muda pero el
   reentrenamiento no, ¿ese llamado necesita alcanzar la API en AWS desde la red local del
   autor? ¿Hay alguna restricción de red ahí (firewall de la Facultad, mismo problema que ya
   bloqueó ngrok)?
5. Fecha límite real hasta la cual necesita tener esto migrado (entrega final del PFI) — para
   calibrar cuánto tiempo de aprendizaje/setup de AWS es razonable invertir.
6. Familiaridad previa del autor con AWS — ¿conviene un servicio muy gestionado (App
   Runner/Elastic Beanstalk, menos control pero mucho menos setup), algo más manual (EC2 crudo),
   o container-based (ECS/Fargate, punto medio)?
7. ¿Hace falta Infraestructura como Código (Terraform/CDK/CloudFormation) para el documento
   formal del PFI, o alcanza con configuración manual vía consola dado que es un proyecto
   académico?
8. ¿El frontend se despliega junto con la API en el mismo servicio, o por separado (ej. API en
   un compute service, frontend estático en S3+CloudFront)?
9. Dado que `reentrenamiento_scheduler.py` shellea notebooks completos y asume filesystem
   persistente/escribible, y el reentrenamiento ya no migra: ¿el flag runtime
   `reentrenamiento_automatico` se deja en `False` permanentemente en el entorno AWS, o hay
   intención de que la API en AWS igual dispare algo (aunque sea un webhook hacia la máquina
   local del autor) en vez de correr el pipeline ella misma?
10. Dado que ningún artifact de modelo tiene hoy una ruta de carga remota (S3/EFS) — si el
    servicio elegido termina siendo efímero/serverless, ¿es aceptable bakear los artifacts
    (`scripts/models/`, `data/feature/`, `models/score_hibrido/`) dentro de la imagen/paquete de
    deploy en cada redeploy manual, o se prefiere una instancia con disco persistente para no
    repetir ese paso cada vez que el autor actualiza algo a mano?
11. `iam_mock/` (FastAPI standalone, puerto 8002) es el provider IAM default
    (`IAM_PROVIDER=os.getenv("IAM_PROVIDER", "mock")`, `iam_providers.py:180`) — ¿migra junto
    con `api/` a AWS, se reemplaza por Keycloak/otro provider real en ese momento, o se decide
    explícitamente `IAM_PROVIDER` distinto para el entorno AWS? Si se migra la API sin resolver
    esto, cada evento intenta alcanzar `localhost:8002` desde la instancia AWS, falla, y agrega
    ~1s de latencia silenciosa (vía el fail-safe de `iam_service.py`, degrada a
    `role`/`department` `None` sin romper `POST /eventos`) al 100% del tráfico de
    `POST /eventos` hasta que alguien lo note.
12. Dado que `artifacts.py:20` calcula `REPO_ROOT = Path(__file__).resolve().parents[3]` y que
    `docker_config/Dockerfile.api` hace `COPY api/ .` sobre `WORKDIR /app` — con lo cual dentro de
    la imagen `parents[3]` resuelve a `/` y `SCRIPTS_DIR`/`FEATURE_DIR`/`SCORE_HIBRIDO_MODEL_DIR`
    apuntan a `/scripts`, `/data/feature` y `/models/score_hibrido`, que no existen —, ¿la imagen
    pasa a copiar el repo completo preservando la profundidad de directorios que ese `parents[3]`
    espera, o se vuelve `REPO_ROOT` configurable por variable de entorno? Sin resolver esto la
    imagen no arranca en absoluto (falla antes del `lifespan`, en el `import _audit_common` de
    `artifacts.py:25`), así que bloquea cualquier prueba real en AWS con independencia de la
    decisión de dónde viven los artifacts (pregunta 10).
    **Resuelto (2026-09-10, `fix_dockerfile_api_health_ready_20260910.md`)**: ni una ni otra
    exactamente — `REPO_ROOT` se resuelve contra un ancla estable (`scripts/_score_common.py`,
    `api/app/scoring/paths.py`) con override opcional `SCORING_REPO_ROOT`, y la imagen preserva el
    layout del repo copiando solo código; artefactos montados en runtime (pregunta 10 sigue abierta).
13. `GET /health` devuelve HTTP 200 tanto en `healthy` como en `degraded` (la distinción vive solo
    en el campo `status` del body, `routes.py`), y Postgres ni siquiera participa de esa expresión
    — un `SUPABASE_DB_URL` faltante da `{"status": "healthy", "postgres_ok": false}` con 200. Como
    los health checks de ALB/ECS son por código de estado, ¿se agrega un endpoint estricto separado
    que devuelva no-2xx cuando algo está degradado (dejando `/health` intacto para el dashboard,
    que se rompería si cambia), se cambia el código de estado de `/health` y se adapta el frontend,
    o se acepta que el orquestador nunca saque de rotación una instancia degradada? Y en el caso
    del endpoint nuevo: ¿Postgres caído y `redis_modo=="fake"` deben degradarlo, aunque hoy no
    degraden `status`?
    **Parcialmente resuelto (2026-09-10, `fix_dockerfile_api_health_ready_20260910.md`)**: endpoint
    separado `GET /health/ready` (200/503), `/health` intacto. Criterio = el mismo de `status`
    (artefactos + Redis). **Sigue abierto**: si Postgres caído y `redis_modo=="fake"` deben
    degradarlo — hoy no, a propósito, hasta que se decida.
14. Dado que `frontend/src/api/client.ts:4` hace
    `(import.meta.env.VITE_API_URL as string).replace(...)` a nivel de módulo, sin default ni
    assert, y que `frontend/.env` está gitignoreado (o sea un checkout limpio de CI no lo tiene):
    un build sin `VITE_API_URL` inyectada **no falla**, produce un artefacto que despliega bien y
    queda en pantalla en blanco. ¿Se agrega un default/assert en `client.ts`, se valida la variable
    en el pipeline antes de buildear, o se confía en la disciplina del job? Relacionado: como
    `import.meta.env` es sustitución en tiempo de build y no hay ningún mecanismo de configuración
    en runtime (ni `config.json` al boot, ni placeholder reescribible), un mismo artefacto no puede
    servir dos entornos — ¿se acepta rebuildear para promover de staging a producción, o se opta
    por servir la API en el mismo origen para que `VITE_API_URL` pueda ser relativa (lo que además
    vuelve irrelevante el manejo de `SCORING_CORS_ORIGINS`)?
15. `api/app/scoring/main.py:46` es un `logging.basicConfig` a stdout con formato de texto plano,
    nivel `INFO` hardcodeado (no hay ninguna env var de log level en `api/`), sin request id ni
    correlación (grep de `X-Request-ID|request_id|correlation|trace` sobre `api/` da cero hits de
    aplicación) y con los `logger.exception` emitiendo tracebacks multilínea que CloudWatch parte en
    eventos separados salvo que se configure un patrón. ¿Alcanza con eso para operar en AWS y se
    difiere la observabilidad de logs, o conviene invertir antes en un `log_config` unificado (que
    resolvería de paso que uvicorn y la app escriban dos formatos distintos al mismo stdout) y un
    middleware de request id? Nota: hoy un `POST /eventos` que devuelve 400 **no loguea nada**, y
    uno que devuelve 200 puede haber fallado en persistir a Postgres — sin request id, el único
    correlador es `uid`, que no está en ninguno de esos dos caminos.
16. Dado que el logging no declara colector, grupo de logs ni retención en ninguna parte del repo
    (ni `--log-config` en el CMD, ni log driver en el compose), y que la retención de logs tiene
    costo: ¿qué retención se quiere para el grupo de logs de la API, y se necesita alguna alarma
    sobre el warning de arranque `"la API corre SIN autenticacion"` (`main.py:50-66`) — que hoy es
    la única señal de un fail-open y en un grupo de CloudWatch que nadie mira al momento del deploy
    queda enterrado bajo tráfico INFO?
17. `reentrenamiento_scheduler.py:151` compara `datetime.now()` (naive, hora local del proceso)
    contra `ventana_horaria`, y `:164` registra la fila con `date.today()`: en un contenedor Linux
    (UTC) una ventana `"22:00-02:00"` configurada pensando en hora argentina se corre 3 horas, en
    silencio. El camino de scoring **no** está afectado (`features.py:38` convierte a UTC
    explícitamente y `schemas.py:42` usa `datetime.now(timezone.utc)`), así que el cierre de día y
    `historial_scores` no se desplazan. Dado que el reentrenamiento ya no migra, ¿alcanza con
    documentarlo como latente, se fija `TZ` en la task definition, o se convierte el scheduler a
    UTC-aware? Relacionado con la pregunta 9: como `reentrenamiento_automatico` vive en el Redis
    compartido (no en una env var), cada task de AWS hereda en su primer arranque lo que el autor
    haya seteado por última vez desde localhost — y con más de una instancia cada una corre su
    propio scheduler sin lock ni elección de líder, así que N tasks decidirían disparar por
    separado.
