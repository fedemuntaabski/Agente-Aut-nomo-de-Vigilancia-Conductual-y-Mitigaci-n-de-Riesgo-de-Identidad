# Revisión técnica independiente — `frontend/` (estado real al 2026-08-02)

Auditoría verificada línea por línea contra el código en disco en esta sesión (rama
`feature/data-preprocessing`). No reutiliza texto de `docs/frontend/arquitectura_frontend.md`
ni de los otros `.md` de esta carpeta — donde coincide con ellos es porque el código coincide,
no porque se haya copiado. Cada afirmación técnica cita archivo y línea real, leída con la
herramienta de lectura de archivos, no inferida.

**No verificado en este entorno**: no se ejecutó `npm run dev`, `npm run build`, `npm run
lint`, ni se levantó la API real para probar fetch/CORS/auth end-to-end. Todo lo que sigue es
lectura estática de código y comparación contra el backend (`api/app/scoring/`), no ejecución.

---

## 1. Propósito y responsabilidad

`frontend/` es una SPA React que consume por HTTP la API de scoring (`api/app/scoring/`) y
expone:

- **Cuatro vistas de solo lectura**: listado de usuarios (`/`), detalle de un usuario
  (`/usuarios/:uid`), usuarios con historial cerrado en Postgres (`/historial`), estado de
  salud del sistema (`/salud`).
- **Una vista derivada, de solo lectura salvo por un acuse client-side**: alertas
  (`/alertas`), que no es una entidad nueva de la API — es un filtro sobre la misma respuesta
  de `GET /usuarios` que ya usa `/` (`src/pages/AlertsPage.tsx:14`, mismo hook
  `useUsersList` que `src/pages/UsersListPage.tsx:24`).
- **Una vista de configuración con tres formularios de escritura** (`/umbrales`): umbrales de
  nivel, acción por nivel, periodicidad de reentrenamiento — los tres `PUT /config/*`
  (`src/pages/ThresholdsConfigPage.tsx:39-77`).
- **Una vista de auditoría local** (`/auditoria`), que lee un registro guardado enteramente en
  `sessionStorage` del propio navegador, sin ningún endpoint de API detrás
  (`src/lib/auditLog.ts:32-43`, `src/pages/AuditoriaPage.tsx:53`).

Confirmado leyendo cada llamada de red en `src/api/*.ts`: el frontend nunca calcula un score,
nunca aplica decay, nunca combina modelos, y nunca llama `POST /eventos` ni
`POST /usuarios/{uid}/reset` (ambos existen en `api/app/scoring/routes.py:47` y `:75`, tier
admin — grep confirma cero referencias a `/eventos` o a `/reset` en `frontend/src`). Tampoco
toca Redis, Postgres ni el filesystem del host directamente; todo pasa por `fetch` a
`VITE_API_URL` (`src/api/client.ts:4,16`).

Único acto de "escritura" fuera de la API: los 3 `PUT /config/*` de `/umbrales`. Todo lo demás
que el frontend "recuerda" (tema, acuses de alerta, log de auditoría, key de sesión) vive en
`localStorage`/`sessionStorage` del navegador, nunca en el backend.

---

## 2. Inventario de archivos y módulos

### Arranque

| Archivo | Qué hace |
|---|---|
| `src/main.tsx:6-10` | `createRoot(...).render(<StrictMode><App/></StrictMode>)`. |
| `src/App.tsx:13` | `QueryClient` a nivel de módulo, sin opciones (sin `defaultOptions`). |
| `src/App.tsx:22-60` | `Navbar`: 6 `NavLink` (Usuarios, Con historial, Alertas, Umbrales, Auditoría, Estado del sistema) + `ThemeToggle`. |
| `src/App.tsx:68-76` | `Routes`: 7 rutas. Sin ruta catch-all `*`. |
| `vite.config.ts:5-7` | Solo plugins `react()` y `tailwindcss()`. Sin proxy, sin alias. |
| `src/vite-env.d.ts:3-6` | Tipa `VITE_API_URL` (obligatoria) y `VITE_SCORING_API_KEY` (opcional) — **no** tipa `VITE_SCORING_ADMIN_KEY` (ver §6). |

### `src/api/` — una función por endpoint, todas devuelven una `Promise` validada con zod

| Archivo | Endpoint(s) | Líneas |
|---|---|---|
| `client.ts` | infraestructura común (`request`, `get`, `put`, `post`, `ApiError`) | 1-53 |
| `auth.ts` | `POST /auth/login` | 5-7 |
| `health.ts` | `GET /health` | 5-7 |
| `scoring.ts` | `GET /usuarios/{uid}/score` | 5-7 |
| `historial.ts` | `GET /usuarios/{uid}/historial` | 5-7 |
| `usuarios.ts` | `GET /usuarios?limit&offset` | 5-8 |
| `usuariosHistorial.ts` | `GET /usuarios/historial` | 5-7 |
| `umbrales.ts` | `GET`/`PUT /config/umbrales` | 5-11 |
| `acciones.ts` | `GET`/`PUT /config/acciones` | 5-11 |
| `reentrenamiento.ts` | `GET`/`PUT /config/reentrenamiento` | 5-11 |

### `src/hooks/` — todos TanStack Query v5

| Archivo | Query key | Polling | Líneas |
|---|---|---|---|
| `useHealth.ts` | `['health']` | 7000ms | 5-12 |
| `useUsersList.ts` | `['usuarios', params]` | 7000ms | 5-12 |
| `useUserScore.ts` | `['userScore', uid]` | 7000ms, `retry` custom (no reintenta 404, corta en 2) | 6-17 |
| `useUserHistorial.ts` | `['userHistorial', uid]` | 7000ms | 5-12 |
| `useUsuariosHistorial.ts` | `['usuariosHistorial']` | 7000ms | 5-12 |
| `useUmbrales.ts` | `['umbrales']` | **sin polling**, `useMutation` con `onSuccess` que escribe caché + audita | 5-17 |
| `useAcciones.ts` | `['acciones']` | ídem, calco exacto de `useUmbrales.ts` | 5-17 |
| `useReentrenamiento.ts` | `['reentrenamiento']` | ídem | 5-17 |
| `useLogin.ts` | — (`useMutation` puro) | n/a | 4-9 |

### `src/lib/`

| Archivo | Qué hace |
|---|---|
| `dashboardAuth.ts:1-38` | Key/rol de sesión: `sessionStorage['ueba-dashboard-key']` + fallback `import.meta.env.VITE_SCORING_ADMIN_KEY` (línea 3). |
| `auditLog.ts:1-63` | Registro de auditoría 100% client-side, `sessionStorage['ueba-audit-log']`, hash FNV-1a no criptográfico del actor (líneas 18-25). |
| `alertAck.ts:1-21` | Set de uids "reconocidos", `sessionStorage['ueba-alert-ack']`. |
| `queryConfig.ts:1` | `export const POLL_INTERVAL_MS = 7000`. |

### `src/types/`

| Archivo | Qué hace |
|---|---|
| `schemas.ts:1-131` | Todos los schemas zod: `NivelSchema`/`CoberturaSchema` (3-4), `EventoScoreOutSchema` (12-19), `UmbralesConfigSchema` + `UmbralesConfigWithRulesSchema` (63-98), `AccionesConfigSchema` (100-109), `ReentrenamientoConfigSchema` + constantes min/max (111-118), `HealthStatusSchema` (120-125), `LoginOutSchema` (127-130). |
| `index.ts:1-34` | Reexporta tipos vía `z.infer<>` + dos uniones escritas a mano: `Nivel` (línea 18, incluye `null`) y `Cobertura` (línea 19). |

### Componentes (`src/components/`) y páginas (`src/pages/`)

Ver mapas en §3 y flujos en §4. `AdminKeyForm.tsx` (63 líneas) está descrito en detalle en §6
y §10 — existe en disco, compila, pero **no tiene ningún importador** en el árbol actual.

---

## 3. Mapa de rutas

| Ruta | Página | Componentes que la arman | En Navbar |
|---|---|---|---|
| `/` | `UsersListPage.tsx` | `RiskBadge`, `CoverageBadge`, `LoadingState`, `ErrorState` | Sí (`App.tsx:30-33`) |
| `/usuarios/:uid` | `UserDetailPage.tsx` | `UserScoreCard` (que a su vez usa `RiskBadge`+`CoverageBadge`), `RiskTimeline`, `LoadingState`, `ErrorState` | No — solo alcanzable por link desde `/` (`UsersListPage.tsx:76`), `/historial` (`HistorialUsuariosPage.tsx:47`) o `/alertas` (`AlertsPage.tsx:64`) |
| `/historial` | `HistorialUsuariosPage.tsx` | `LoadingState`, `ErrorState` | Sí (`App.tsx:34-37`) |
| `/alertas` | `AlertsPage.tsx` | `RiskBadge`, `LoadingState`, `ErrorState` | Sí (`App.tsx:38-41`) |
| `/umbrales` | `ThresholdsConfigPage.tsx` | `ThresholdsForm` (→ `ThresholdRangeEditor` ×4), `AccionesForm`, `RetrainingPeriodForm`, `LoadingState`, `ErrorState` | Sí (`App.tsx:42-45`) |
| `/auditoria` | `AuditoriaPage.tsx` | `EntryRow` (componente interno, no exportado, `AuditoriaPage.tsx:24-48`) | Sí (`App.tsx:46-49`) |
| `/salud` | `SystemHealthPage.tsx` | `HealthArtifactList`, `LoadingState`, `ErrorState` | Sí (`App.tsx:50-53`) |

Confirmado: **7 rutas**, todas registradas en `App.tsx:69-75`. No hay ruta `*` de catch-all —
una URL desconocida deja `Navbar` renderizado con un `<main>` vacío (verificado leyendo
`App.tsx:68-76` completo, sin ningún `<Route path="*">`).

---

## 4. Flujo de datos por feature

### 4.1 Listado de usuarios (`/`)

```
UsersListPage monta
  → useUsersList({limit:100, offset:0})  (UsersListPage.tsx:24)
  → GET /usuarios?limit=100&offset=0     (usuarios.ts:5-8, routes.py:117-135, tier dashboard)
  → isPending → LoadingState (UsersListPage.tsx:36)
  → isError   → ErrorState con refetch   (UsersListPage.tsx:37)
  → ok: useMemo filtra por nivel + ordena crítico→alto→medio→bajo→sin-nivel
        (UsersListPage.tsx:26-34, pesos en línea 11)
  → tabla con Link a /usuarios/:uid por fila (UsersListPage.tsx:76)
```
Repoll automático cada 7000ms mientras el componente está montado (`useUsersList.ts:9`).

### 4.2 Detalle de usuario (`/usuarios/:uid`)

```
UserDetailPage monta con uid de useParams (UserDetailPage.tsx:11)
  → useUserScore(uid)     → GET /usuarios/{uid}/score     (scoring.ts:5-7)
  → useUserHistorial(uid) → GET /usuarios/{uid}/historial (historial.ts:5-7), en paralelo
  → loading/error SOLO gobernados por useUserScore (UserDetailPage.tsx:15-16)
  → UserScoreCard recibe risk_score_hibrido, nivel_sugerido, cobertura,
    accion_sugerida, explicacion (UserDetailPage.tsx:38-45)
  → gráfico: historial.data?.items filtrados por score no-nulo, invertidos
    cronológicamente (UserDetailPage.tsx:18-21); si no hay historial, cae a un
    punto sintético "Actual" con el score vivo (UserDetailPage.tsx:23-28)
```
`useUserScore` no reintenta ante 404 (`useUserScore.ts:12-14`) — corresponde al caso
"uid sin eventos" que la API señala explícitamente (`routes.py:57-58`).
**El estado de `useUserHistorial` (isPending/isError) nunca se lee** — si Postgres está
caído, el gráfico se degrada en silencio al punto único "Actual" sin ningún aviso (confirmado:
`UserDetailPage.tsx:18` usa `historial.data?.items ?? []`, y ninguna línea del archivo
referencia `historial.isError` o `historial.error`).

### 4.3 Usuarios con historial (`/historial`)

```
HistorialUsuariosPage monta
  → useUsuariosHistorial() → GET /usuarios/historial (usuariosHistorial.ts:5-7)
  → isPending → LoadingState (HistorialUsuariosPage.tsx:9)
  → isError   → ErrorState (HistorialUsuariosPage.tsx:10)
  → !data.postgres_ok → ErrorState "Postgres no disponible..." (HistorialUsuariosPage.tsx:11-18)
  → ok: tabla de una sola columna (uid), cada fila linkea a /usuarios/:uid
```
Este es el único endpoint de lectura que puede responder `200 OK` con un booleano de fallo
embebido (`postgres_ok: false`, `routes.py:100-114`) en vez de un error HTTP — y es la única
página que lo maneja explícitamente. Contraste directo con §4.2, donde el mismo tipo de falla
(Postgres caído) para el mismo uid se ignora en silencio.

### 4.4 Alertas (`/alertas`)

```
AlertsPage monta
  → useUsersList({limit:100, offset:0})  — MISMO hook y MISMOS datos que "/"
    (AlertsPage.tsx:14, idéntico a UsersListPage.tsx:24; no hay endpoint de alertas)
  → useMemo filtra nivel_sugerido en ['alto','critico'], ordena crítico primero
    (AlertsPage.tsx:19-25)
  → por fila: botón "Reconocer" si !isAcknowledged(uid) (alertAck.ts:12-14)
  → click → acknowledge(uid) escribe sessionStorage + forceUpdate((v)=>v+1)
    para re-renderizar, porque escribir sessionStorage no dispara re-render de
    React por sí solo (AlertsPage.tsx:81-84, comentario explícito en línea 15-16)
```
No hay historial persistente de alertas ni notificaciones: es un filtro derivado, con acuse
que solo dura la sesión del navegador (confirmado: `alertAck.ts` usa `sessionStorage`, no
`localStorage` ni ninguna llamada de red).

### 4.5 Configuración — umbrales/acciones/reentrenamiento (`/umbrales`)

Tres formularios independientes en la misma página, cada uno con su propio hook
`useX()` que devuelve `{ ...query, save }` (patrón idéntico en los tres hooks:
`useUmbrales.ts:5-17`, `useAcciones.ts:5-17`, `useReentrenamiento.ts:5-17`):

```
ThresholdsForm (umbrales):
  useUmbrales() → GET /config/umbrales
  submit → UmbralesConfigWithRulesSchema.safeParse (schemas.ts:73-98, validación cliente)
         → si falla: errores en pantalla, no llega a la API (ThresholdsForm.tsx:38-43)
         → si pasa: onSave → guardedSave(save.mutateAsync) (ThresholdsConfigPage.tsx:41,20-31)
         → PUT /config/umbrales (require_admin_key, routes.py:144)
         → onSuccess: setQueryData + recordAuditEntry('umbrales', previous, data)
           (useUmbrales.ts:10-14)

AccionesForm: mismo esqueleto, valida con AccionesConfigSchema.safeParse
  (AccionesForm.tsx:30), PUT /config/acciones (routes.py:158)

RetrainingPeriodForm: valida a MANO (< MIN || > MAX, RetrainingPeriodForm.tsx:16-22,
  NO usa zod), PUT /config/reentrenamiento (routes.py:172), manda SOLO
  {periodo_dias} (reentrenamiento.ts:10) contra un schema de respuesta que
  además exige reentrenamiento_automatico y nota (ReentrenamientoConfigSchema,
  schemas.ts:111-115) — funciona porque el modelo Pydantic del backend tiene
  defaults para esos dos campos (schemas.py:98-99).
```

`guardedSave` (`ThresholdsConfigPage.tsx:20-31`) intercepta específicamente `ApiError` con
`status === 403` y lo traduce a un mensaje accionable de configuración de env var; cualquier
otro error (incluida validación 400 del backend) se re-lanza intacto para que el `catch` del
formulario hijo lo muestre. Cada uno de los tres formularios captura el rechazo de `onSave` y
lo pinta en su propio bloque de error (`ThresholdsForm.tsx:49-52`,
`RetrainingPeriodForm.tsx:29-32`) — **el `isError`/`error` de la mutación de TanStack Query
nunca se lee directamente en `ThresholdsConfigPage.tsx`**, solo el resultado de `mutateAsync`.

### 4.6 Auditoría (`/auditoria`)

```
AuditoriaPage monta
  → recordAuditEntry() (auditLog.ts:30) llama POST /config/auditoria
    (api/auditoria.ts, postAuditoria) en el onSuccess de los 3 hooks de config
    (umbrales/acciones/reentrenamiento de §4.5), con before/after ya disponibles
    por React Query
  → lectura vía GET /config/auditoria
  → cada entrada se lista como tarjeta
```
El endpoint `POST/GET /config/auditoria` ya existe en `api/app/scoring/routes.py`
(implementado en `docs/general/fix_isLocalIP_y_versionado_politicas_20260803.md`, Parte
2) — el frontend dejó de usar `sessionStorage` y persiste vía la API. Es best-effort: si
la API no responde, no bloquea ni revierte el cambio de config ya aplicado
(`auditLog.ts:36-38`, `.catch` que solo loguea). **Caveat real, no simulado**: la
verificación end-to-end contra Postgres real quedó bloqueada por `SUPABASE_DB_URL` sin
completar en `.env` — la API degrada de forma controlada (`GET /config/auditoria` → 200
`{"items":[],"postgres_ok":false}`), pero el round-trip real de escritura/lectura no fue
confirmado (ver auditoría de requerimientos, RF-17).

### 4.7 Estado del sistema (`/salud`)

```
SystemHealthPage monta
  → useHealth() → GET /health, SIN autenticación en el backend
    (routes.py:183, sin dependencies=[...])
  → status healthy/degraded, artefactos_cargados, redis_ok, detalle (dict de bool)
    renderizado por HealthArtifactList (HealthArtifactList.tsx:6-14)
```

---

## 5. Contrato con la API — vista del cliente

| Módulo | Endpoint | Tier backend (`routes.py`) | Método frontend | Schema de respuesta esperado |
|---|---|---|---|---|
| `health.ts:6` | `GET /health` | público, sin `dependencies` (`routes.py:183`) | `get()` | `HealthStatusSchema` |
| `scoring.ts:6` | `GET /usuarios/{uid}/score` | `require_api_key` (`routes.py:54`) | `get()` | `EventoScoreOutSchema` |
| `historial.ts:6` | `GET /usuarios/{uid}/historial` | `require_api_key` (`routes.py:81`) | `get()`, sin mandar `desde`/`hasta`/`limit` aunque la API los acepta (`routes.py:82-83`) | `HistorialScoresOutSchema` |
| `usuarios.ts:7` | `GET /usuarios?limit&offset` | `require_api_key` (`routes.py:117`) | `get()` | `UsuariosListOutSchema` |
| `usuariosHistorial.ts:6` | `GET /usuarios/historial` | `require_api_key` (`routes.py:100`) | `get()` | `UsuariosHistorialOutSchema` |
| `umbrales.ts:6,10` | `GET`/`PUT /config/umbrales` | `require_api_key` / `require_admin_key` (`routes.py:138,144`) | `get()` / `put()` | `UmbralesConfigSchema` |
| `acciones.ts:6,10` | `GET`/`PUT /config/acciones` | `require_api_key` / `require_admin_key` (`routes.py:153,158`) | `get()` / `put()` | `AccionesConfigSchema` |
| `reentrenamiento.ts:6,10` | `GET`/`PUT /config/reentrenamiento` | `require_api_key` / `require_admin_key` (`routes.py:167,172`) | `get()` / `put()` | `ReentrenamientoConfigSchema` |
| `auth.ts:6` | `POST /auth/login` | público (sin `dependencies`, `routes.py:215`) | `post()`, sin `X-API-Key` | `LoginOutSchema` |

Endpoints que el frontend **nunca** llama: `POST /eventos` (`routes.py:47`, tier admin) y
`POST /usuarios/{uid}/reset` (`routes.py:75`, tier admin) — confirmado por grep, cero
ocurrencias de `/eventos` o `/reset` en `frontend/src`.

### Manejo de respuesta parcial / campos faltantes

- `nivel_sugerido` puede ser `null` en cualquier respuesta que incluya `NivelSchema`
  (`schemas.ts:3`, `.nullable()`). Los componentes lo tratan explícitamente: `RiskBadge`
  renderiza "Sin datos" cuando `nivel` es `null` (`RiskBadge.tsx:27-28`), `UsersListPage`
  ordena los `null` al final con peso `4` (`UsersListPage.tsx:30-31`, ver `NIVEL_PESO` en la
  línea 11, que no tiene entrada para `null`).
- `risk_score_hibrido` también nullable (`schemas.ts:14,23,48`); `UserScoreCard.tsx:43` cae a
  `'—'` cuando es `null`.
- El backend (`api/app/scoring/schemas.py:33`) incluye un campo `accion_id: str | None = None`
  en `EventoScoreOut` que **el frontend nunca declara ni lee**:
  `EventoScoreOutSchema` (`schemas.ts:12-19`) no tiene esa clave. Como el objeto zod no está
  en modo `.strict()`, `schema.parse()` simplemente descarta esa propiedad al validar
  (`client.ts:27`) — no es un error, pero significa que el dashboard no expone `accion_id`
  en ninguna vista, solo el texto libre `accion_sugerida`.
- `explicacion` es `nullable().optional()` (`schemas.ts:18`); `UserScoreCard` solo renderiza
  el bloque "Por qué:" si `explicacion && explicacion.length > 0`
  (`UserScoreCard.tsx:46`) — cubre tanto `null`/`undefined` como lista vacía.
- **Cambio de forma inesperado** (p. ej. un `nivel_sugerido` con un valor fuera del enum, o un
  campo obligatorio ausente): `schema.parse()` lanza un `ZodError`, que **no** es una
  `ApiError` (`client.ts:6-13` solo cubre respuestas HTTP no-`ok`). Las páginas hacen
  `(error as Error).message` sin distinguir el tipo (`UsersListPage.tsx:37`,
  `UserDetailPage.tsx:16`, etc.) — el mensaje de un `ZodError` en zod v4 es un volcado
  estructurado de issues, no un texto pensado para mostrarse a un usuario final.
- Ningún endpoint de lectura del listado maneja el caso de que `cobertura` llegue con un
  valor fuera de `['completa','parcial','sin_score']` de otra forma que fallando el `parse`
  entero de la respuesta (no hay narrowing por campo).

---

## 6. Autenticación / API key del lado del cliente

Verificado leyendo `client.ts`, `dashboardAuth.ts`, `auth.py`, `vite-env.d.ts`,
`.env.example` y `docker_config/docker-compose.yml` completos.

### Estado actual del gate en `/umbrales`: **no existe**

`ThresholdsConfigPage.tsx` no tiene ningún `if (!unlocked)` ni ningún chequeo de rol — se
confirma leyendo el archivo completo (83 líneas): entra directo a
`isPending`/`isError`/formularios (líneas 33-35). El comentario en las líneas 16-19 lo dice
explícitamente: *"Login desconectado (pospuesto) -> no hay gate ni rol que reaccionar"*. Esto
coincide con lo que documenta `docs/frontend/umbrales_login_gate_reversion.md`: una sesión
anterior había agregado gate + rol + modo solo-lectura, y una sesión posterior (2026-08-01) lo
revirtió explícitamente, dejando el código de login **intacto pero sin importar desde ningún
lado que no sea él mismo**.

Confirmado por grep en `frontend/src`: `AdminKeyForm` y `useLogin` solo aparecen en sus
propios archivos de definición (`components/AdminKeyForm.tsx`, `hooks/useLogin.ts`) — **cero
importadores**. `api/auth.ts` (que expone `login()`) solo lo consume `useLogin.ts`, que a su
vez no lo consume nadie. Es código muerto en el sentido estricto de "compila, pero no hay
ningún camino de ejecución que lo alcance desde `App.tsx`" — no un residuo accidental, sino
una decisión documentada de "desconectar, no borrar" (cita textual del propio doc de la sesión
que lo hizo).

### Cómo se obtiene la key admin sin login

`client.ts:37-44` (`put()`) llama `getDashboardKey()` **en cada invocación** (no la cachea a
nivel de módulo). `getDashboardKey()` (`dashboardAuth.ts:15-17`) resuelve así:

```
sessionStorage.getItem('ueba-dashboard-key') || import.meta.env.VITE_SCORING_ADMIN_KEY || undefined
```

Sin login conectado, `sessionStorage` nunca se puebla (nada llama `setDashboardKey` en el
código vivo), así que en la práctica **la única fuente real es
`VITE_SCORING_ADMIN_KEY`** — una env var de build. Confirmado en `.env.example:11` con un
comentario explícito de 8 líneas (`.env.example:3-10`) advirtiendo que es un atajo de
desarrollo, no una solución de auth, y que viaja horneada en el bundle.

### Exposición real en el bundle: confirmada

`import.meta.env.*` se resuelve en build time por Vite y queda como literal en el JS servido
(`dashboardAuth.ts:3`) — cualquiera con las devtools del navegador puede leer
`VITE_SCORING_ADMIN_KEY` del bundle de producción si esa env var estuvo definida al buildear.
`get()` (`client.ts:31-33`) nunca manda `X-API-Key` — las lecturas no la requieren en el
backend (`require_api_key` en modo fail-open si no hay ninguna key configurada, o bien porque
ninguna ruta `GET` la exige más allá del tier dashboard, que en este proyecto solo se valida
si `SCORING_API_KEY`/`SCORING_ADMIN_KEY` están seteadas, `auth.py:42-49`). Solo `put()` la
manda, y solo en las 3 escrituras de `/umbrales`.

### Hallazgo no documentado en ningún `.md` existente: la env var real usada no está tipada, y la tipada no se usa

- `vite-env.d.ts:3-6` declara `ImportMetaEnv` con **`VITE_API_URL`** y **`VITE_SCORING_API_KEY`**
  únicamente. No declara `VITE_SCORING_ADMIN_KEY`.
- `dashboardAuth.ts:3` lee `import.meta.env.VITE_SCORING_ADMIN_KEY` — una propiedad que no
  existe en la interfaz declarada por el propio proyecto. Esto compila igual porque
  `node_modules/vite/types/importMeta.d.ts:14` declara `ImportMetaEnv extends
  Record<ImportMetaEnvFallbackKey, any>` (fallback genérico de Vite cuando
  `strictImportMetaEnv` no está activado), así que TypeScript funde ambas declaraciones y
  permite acceder a cualquier clave como `any` — sin error de compilación, pero también sin la
  seguridad de tipo `string | undefined` que si tiene `VITE_API_URL`.
- `VITE_SCORING_API_KEY`, la que **sí** está tipada en `vite-env.d.ts:5`, no aparece leída en
  ningún archivo de `frontend/src` (confirmado por grep) — es un remanente de una versión
  anterior del mecanismo de auth (antes de que `ENV_FALLBACK` pasara de
  `VITE_SCORING_API_KEY` a `VITE_SCORING_ADMIN_KEY`, cambio documentado explícitamente en
  `docs/frontend/umbrales_login_gate_reversion.md` líneas 76-79).
- Esa misma variable muerta, `VITE_SCORING_API_KEY`, sigue siendo la única que
  `docker_config/docker-compose.yml:46` pasa al contenedor `frontend`
  (`VITE_SCORING_API_KEY=${VITE_SCORING_API_KEY:-}`) y la única que documenta
  `README.md:100` en la tabla de variables de entorno del frontend. **Ninguno de los dos
  pasa `VITE_SCORING_ADMIN_KEY`.** Consecuencia concreta: levantando el stack por
  `docker-compose` tal como está documentado en la raíz del repo, los 3 `PUT /config/*` de
  `/umbrales` recibirían siempre un `X-API-Key` vacío (o ninguno) contra un backend con
  `SCORING_ADMIN_KEY` configurada, y fallarían con 403 — nada en el Compose ni en el README
  raíz refleja el mecanismo real que terminó vigente tras la reversión del login. Esto no
  está señalado en ninguno de los `.md` de `docs/frontend/` leídos para esta auditoría.

---

## 7. Validación de formularios (cliente) vs. backend

| Formulario | Validación cliente | Dónde | Validación backend equivalente |
|---|---|---|---|
| Umbrales | zod, `UmbralesConfigWithRulesSchema.safeParse` (`ThresholdsForm.tsx:38`) | `schemas.ts:73-98`: `bajo` empieza en 0, `low < high` por nivel, contigüidad sin huecos/solapes, `critico.high >= 100` | `_validate_umbrales` en `api/app/scoring/config_store.py` (no leída línea a línea en esta sesión más allá de confirmar que existe y se invoca desde `set_umbrales`, `config_store.py:39-40`) — el comentario de `schemas.ts:70-72` afirma explícitamente que replica esas reglas |
| Acciones | zod, `AccionesConfigSchema.safeParse` (`AccionesForm.tsx:30`) | `schemas.ts:100-109`: cada nivel debe ser uno de los 4 valores de `ACCION_ID_VALUES` | El backend valida vía Pydantic (`AccionesConfig` en `api/app/scoring/schemas.py:85-92`, tipado como `str` sin `Literal`/enum — la restricción a los 4 valores válidos vive en `_validate_acciones` de `config_store.py`, no confirmada línea por línea en esta sesión) |
| Periodicidad de reentrenamiento | **Manual**, comparación `< MIN \|\| > MAX` (`RetrainingPeriodForm.tsx:17`) — el único formulario del proyecto que no pasa por `.safeParse` de zod | `schemas.ts:117-118`: `PERIODO_REENTRENAMIENTO_MIN_DIAS=1`, `MAX_DIAS=365` | `config_store.py:29-30,103-108`: mismos valores `1`/`365`, verificado leyendo el archivo — los límites están duplicados a mano en dos lenguajes, sin ningún mecanismo que los mantenga sincronizados si uno cambia sin el otro |

En los tres casos, la API es quien tiene la autoridad final: los tres `PUT` backend revalidan
y devuelven `400` con `HTTPException(status_code=400, detail=str(exc))` si la validación de
`config_store.py` falla (`routes.py:148-149,162-163,178-179`), independientemente de que el
formulario ya haya pasado su propia validación cliente. La validación cliente es
estrictamente una optimización de UX (feedback inmediato, sin round-trip), no la fuente de
verdad — coherente con el invariante de CLAUDE.md de que la API es la única con autoridad de
decisión.

`putReentrenamiento` (`reentrenamiento.ts:9-11`) manda un body parcial: solo `{periodo_dias}`,
mientras `ReentrenamientoConfigSchema` (el schema que valida la **respuesta**, no lo que se
envía) exige también `reentrenamiento_automatico` y `nota` (`schemas.ts:111-115`). Funciona
porque el modelo Pydantic del backend (`schemas.py:95-102`) da default `False` y una nota fija
a esos dos campos — un acoplamiento implícito entre "qué manda el cliente" y "qué defaults
tiene el modelo del servidor", no verificado por ningún tipo compartido.

---

## 8. Manejo de errores y estados degradados

### Patrón común (6 de 7 páginas)

```tsx
if (isPending) return <LoadingState label="..." />
if (isError)   return <ErrorState message={(error as Error).message} onRetry={refetch} />
```
Confirmado en `UsersListPage.tsx:36-37`, `UserDetailPage.tsx:15-16`,
`HistorialUsuariosPage.tsx:9-10`, `AlertsPage.tsx:27-28`, `ThresholdsConfigPage.tsx:33-34`,
`SystemHealthPage.tsx:10-11`. `AuditoriaPage.tsx` es la única que no lo usa porque no consulta
red (§4.6).

Dentro de `ThresholdsConfigPage.tsx`, las secciones de **acciones** (líneas 46-55) y
**reentrenamiento** (líneas 60-77) no siguen ese patrón: usan un triaje ad-hoc
`data ? <Form/> : <p>{isError ? mensaje : 'Cargando...'}</p>`, sin `LoadingState` ni
`ErrorState`, y **sin botón "Reintentar"** — a diferencia de la sección de umbrales en la
misma página, que sí usa el patrón común a nivel de página completa (el `isPending`/`isError`
de línea 33-34 es el de `useUmbrales`, no el de `acciones`/`reentrenamiento`).

### Tabla de fallas

| Falla | Comportamiento observado en código |
|---|---|
| Red caída / API no responde | `fetch` rechaza (`TypeError`) → TanStack Query reintenta por default, salvo `useUserScore` que corta en 2 intentos y no reintenta 404 (`useUserScore.ts:12-15`) → `ErrorState` con el mensaje crudo del `TypeError`. |
| HTTP no-`ok` | `ApiError(status, detail ?? statusText)` (`client.ts:23-26`), leyendo `detail` de FastAPI si el body es JSON parseable (`.catch(() => null)` en línea 24 cubre el caso de body no-JSON). |
| 401/403 en cualquier `GET` | Tratado como cualquier otro error: `ErrorState` genérico. No hay mensaje específico de autenticación en ninguna de las páginas de lectura. |
| 403 en los 3 `PUT /config/*` | **Único caso con manejo dedicado**: `guardedSave` en `ThresholdsConfigPage.tsx:20-31` intercepta específicamente `status === 403` y sustituye el mensaje por uno accionable sobre `VITE_SCORING_ADMIN_KEY`. No hay manejo específico para 401 (el comentario de línea 18-19 explica por qué: `require_admin_key` nunca devuelve 401, solo 403 o pasa fail-open, `auth.py:52-59`). |
| 404 en `GET /usuarios/{uid}/score` | `useUserScore.ts:13` corta el reintento, pero `UserDetailPage.tsx` no distingue este caso del resto de errores: se ve el mismo `ErrorState` genérico, sin mensaje tipo "usuario sin actividad". |
| `postgres_ok: false` (200 con degradación embebida) | Manejado explícitamente solo en `/historial` (`HistorialUsuariosPage.tsx:11-18`). En `/usuarios/:uid` el mismo tipo de falla se ignora en silencio (§4.2). |
| Cambio de forma en la respuesta (`ZodError`) | No es `ApiError`; se muestra igual que cualquier otro error, con el volcado de issues de zod v4 como texto (§5). |
| Fallo al guardar cualquiera de los 3 formularios de configuración | Capturado dentro de cada formulario (`ThresholdsForm.tsx:49-52`, `AccionesForm.tsx:41-44`, `RetrainingPeriodForm.tsx:29-32`), mostrado en un bloque de error propio del formulario. |
| Validación cliente fallida antes de enviar | `ThresholdsForm`/`AccionesForm`: lista de mensajes de zod sin llegar a la API. `RetrainingPeriodForm`: un único mensaje manual. |
| `VITE_API_URL` no definida | Sin guarda explícita: `client.ts:16` arma la URL como `${undefined}${path}`, y todo falla como error de red. |
| Excepción de render inesperada (p. ej. un valor de `cobertura` fuera de las 3 claves de `CoverageBadge.tsx:3-7`, si llegara a pasar el `parse` de zod) | No hay `ErrorBoundary` en ningún punto del árbol (`App.tsx` completo, `main.tsx` completo: cero menciones de `ErrorBoundary` o `componentDidCatch`). Una excepción de render deja la pantalla en blanco. |

Botón "Reintentar" de `ErrorState.tsx:9-17`: hace `onClick={onRetry}` con `onRetry = refetch`
de TanStack Query — el tipo declarado en `ErrorState.tsx:3` es `onRetry?: () => void`, pero
`refetch` real acepta un objeto de opciones; en la práctica React pasa el `MouseEvent` del
click como si fuera ese argumento. No rompe nada porque `refetch` ignora argumentos que no
reconoce, pero el tipo declarado no describe lo que realmente ocurre en runtime.

---

## 9. Dependencias externas (`package.json`)

| Paquete | Versión fijada | Uso |
|---|---|---|
| `react` / `react-dom` | `^19.2.7` | Runtime UI. |
| `react-router-dom` | `^7.18.1` | Enrutado (`BrowserRouter`, `Routes`, `NavLink`). |
| `@tanstack/react-query` | `^5.101.2` | Toda la capa de datos (fetch, caché, polling, mutaciones). |
| `zod` | `^4.4.3` | Validación de toda respuesta de red + de los formularios de escritura. |
| `recharts` | `^3.9.2` | Único gráfico del proyecto, `RiskTimeline.tsx`. |
| `lucide-react` | `^1.25.0` | Iconografía (todos los íconos de `Navbar`, badges, estados). |
| `vite` | `^8.1.1` | Bundler/dev server. |
| `@tailwindcss/vite` + `tailwindcss` | `^4.3.3` | Estilos utility-first, vía `@theme` en `index.css:90-127`. |
| `typescript` | `~6.0.2` | Tipado estático. |
| `oxlint` | `^1.71.0` | Único linter configurado (`npm run lint`). |

Sin librería de formularios (`react-hook-form`, `formik`, etc.) — cada formulario maneja su
propio `useState`. Sin gestor de estado global. Sin librería de fetch adicional (`fetch`
nativo del navegador, envuelto en `client.ts`). Sin ningún framework/runner de tests en
`devDependencies` (ni `vitest`, ni `jest`, ni `@testing-library/*`) — consistente con lo que
dice CLAUDE.md: "El frontend no tiene suite de tests".

---

## 10. Inconsistencias y deuda técnica

Enumeradas sin suavizar, cada una verificada leyendo el archivo referenciado:

1. **`VITE_SCORING_API_KEY` está tipada y documentada, pero muerta; `VITE_SCORING_ADMIN_KEY`
   está viva, pero no tipada ni pasada por Docker/README.** Detalle completo en §6. Es el
   hallazgo más operacionalmente relevante de esta auditoría: siguiendo el `docker-compose.yml`
   y el `README.md` raíz tal como están hoy, la escritura de configuración desde `/umbrales`
   fallaría con 403 contra un backend con `SCORING_ADMIN_KEY` configurada.

2. **`AdminKeyForm.tsx` y `useLogin.ts` compilan pero no tienen ningún importador fuera de sí
   mismos.** No es un descuido — está documentado como decisión explícita en
   `docs/frontend/umbrales_login_gate_reversion.md` ("desconectar, no borrar") — pero sigue
   siendo código de producción sin ningún camino de ejecución alcanzable desde `App.tsx`.
   `getDashboardRole`/`setDashboardRole` (`dashboardAuth.ts:32-38`) están en la misma
   situación: definidas, sin ningún llamador vivo.

3. **`/umbrales` no tiene ningún gate de acceso.** Cualquiera que abra la URL ve los tres
   formularios de configuración editables de entrada, sin pedir credenciales — el único
   control real es si el `PUT` subyacente tiene o no la key admin correcta, que se descubre
   recién al intentar guardar. No es un bug de esta sesión: es el estado post-reversión
   documentado, pero conviene tenerlo explícito porque contradice lo que documentaban las dos
   sesiones anteriores (`login_admin_tier_fix.md`,
   `verificacion_login_y_fix_403_readonly.md`), ambas ya obsoletas para el código actual.

4. **Postgres caído se maneja de forma inconsistente entre `/historial` y
   `/usuarios/:uid`.** Mismo dato (`postgres_ok`/ausencia de historial), tratamiento
   opuesto: error explícito en un caso (`HistorialUsuariosPage.tsx:11-18`), degradación
   silenciosa en el otro (`UserDetailPage.tsx:18`, §4.2 y §8).

5. **Triaje de carga/error inconsistente dentro de la misma página `/umbrales`.** La sección
   de umbrales usa el patrón `LoadingState`/`ErrorState` de todo el resto de la app (vía el
   `isPending`/`isError` de nivel de página, `ThresholdsConfigPage.tsx:33-34`); las secciones
   de acciones y reentrenamiento, en la misma página, usan un triaje manual sin botón
   "Reintentar" (`ThresholdsConfigPage.tsx:46-55,60-77`).

6. **`accion_id` existe en la respuesta del backend (`schemas.py:33`) pero el frontend ni
   siquiera lo declara en su schema zod** (`EventoScoreOutSchema`, `schemas.ts:12-19`) — se
   descarta en el `parse`. El dashboard no tiene forma de mostrar la acción de enforcement
   codificada, solo el texto libre `accion_sugerida`.

7. **`RetrainingPeriodForm` es el único formulario sin validación zod**, comparación manual
   contra constantes duplicadas del backend (§7). Nada impide que ese duplicado se desincronice
   silenciosamente si cambia `config_store.py` sin tocar `schemas.ts:117-118`.

8. **Sin `ErrorBoundary` en ningún punto del árbol** (§8) — cualquier excepción de render dejaría
   la pantalla en blanco sin fallback.

9. **Sin ruta catch-all** (`App.tsx:68-76`) — una URL desconocida no muestra ningún 404 propio.

10. **`ErrorState.onRetry` tiene un tipo que no coincide con cómo se usa en runtime**
    (`ErrorState.tsx:3,12`, detalle en §8).

11. **`UsuarioResumen`, `UsuarioHistorialItem` y `HistorialScoreItem` (tipos exportados desde
    `types/index.ts:23,25,27`) no tienen ningún importador fuera de la propia inferencia
    interna de zod** — confirmado por grep, no se usan como anotación de tipo explícita en
    ningún componente/página/hook.

12. **`frontend/dist/` existe en el filesystem de este entorno** (verificado con `ls`), pero
    está en `.gitignore` (`frontend/.gitignore` línea `dist`) y `git status --porcelain` lo
    confirma como no trackeado — es un artefacto de un build local anterior, no parte del
    repositorio. No se puede confirmar en este entorno si corresponde al código fuente
    actual (no se ejecutó ningún build en esta sesión).

13. **`frontend/README.md` sigue siendo la plantilla intacta de Vite** (verificado leyendo el
    archivo completo, 32 líneas): habla de React Compiler y `oxlint-tsgolint`, no menciona el
    dashboard UEBA ni sus variables de entorno.

14. **`tsconfig.app.json` no activa `"strict": true`** (verificado leyendo el archivo
    completo) — tiene `noUnusedLocals`, `noUnusedParameters` y
    `noFallthroughCasesInSwitch` activados, pero no el modo estricto completo de TypeScript.

---

## 11. Comparación contra la documentación existente en `docs/frontend/`

### `arquitectura_frontend.md` (536 líneas) — desactualizada en la superficie, mayormente correcta en el fondo

| Punto | Estado verificado en esta sesión |
|---|---|
| "5 rutas" (`App.tsx:52-69` según ese doc) | **Desactualizado.** Hoy son 7 rutas (`App.tsx:69-75`): faltan `/alertas` y `/auditoria`, agregadas en una sesión posterior (`frontend_key_auditoria_alertas.md`). |
| "2 escrituras" (umbrales + reentrenamiento) | **Desactualizado.** Hoy son 3: umbrales, acciones, reentrenamiento (`ThresholdsConfigPage.tsx:39-77`). El propio doc ya mencionaba `AccionesForm`/`acciones.ts` como "nuevo" en varias secciones — es una actualización parcial que no llegó a corregir el resumen ejecutivo del §1. |
| Precondición de `queryConfig.ts` ausente | **Obsoleta y así lo marca el propio doc** (§8, hallazgos 10, 18) — el archivo existe hoy en `src/lib/queryConfig.ts:1` con una sola línea, confirmado por lectura directa. |
| `client.ts` con `X-API-Key` condicional en un único `request()` | **Desactualizado en el detalle, correcto en el espíritu.** El doc describe una única función `request` con key condicional; el código actual separa `get()` (nunca manda key) de `put()` (key dinámica vía `getDashboardKey()`) y agrega `post()` (nunca manda key, para login) — ver `client.ts:31-52`. El mecanismo de fondo (key opcional, leída dinámicamente, no horneada en `client.ts`) sigue siendo correcto. |
| Gate de `/umbrales` con `AdminKeyForm` | **No aplica al doc leído** (ese doc es anterior incluso al login; no lo menciona). Ver comparación específica contra `umbrales_login_gate_reversion.md` abajo. |
| Observaciones 1-9, 11, 13-18, 20-26 (números originales) | Verificadas como **siguen vigentes** en el código actual: plantilla de README sin tocar (13), duplicación `Nivel`/`Cobertura` entre `schemas.ts`/`index.ts` (2 en el doc original), tipos sin consumidor (3/11 en este doc), listado fijo en 100 sin paginación (4), historial con parámetros no usados (6), `ErrorState.onRetry` mal tipado (7), polling de `/usuarios/historial` cada 7s contra Postgres (8), `save.isError` sin leer (9), `initial` congelado en los formularios (20), duplicación de constantes de periodicidad (21), triaje inconsistente en `/umbrales` (22), `RetrainingPeriodForm` sin zod (23), sin catch-all (24), sin `strict` (25), `icons.svg` muerto (26, no reverificado en esta sesión — no se inspeccionó `public/`). |
| Observación 12 (las 3 escrituras protegidas solo por tier dashboard) | **Ya no aplica tal como está escrita.** El propio `login_admin_tier_fix.md` documenta el fix: los 3 `PUT /config/*` pasaron de `require_api_key` a `require_admin_key` (`routes.py:144,158,172`, confirmado en esta sesión). El riesgo de fondo persiste en otra forma: la key admin ahora se hornea vía `VITE_SCORING_ADMIN_KEY` (§6), así que "cualquiera con devtools puede reescribir los umbrales" sigue siendo cierto, solo que la key filtrada es la de admin, no la de dashboard. |
| Observación 14 (README describe "alert management" inexistente) | **Resuelto de dos formas a la vez.** `README.md` ya no contiene esa frase (grep confirma cero coincidencias de "alert management" en el archivo), y además ahora sí existe una vista de alertas real (`/alertas`, `AlertsPage.tsx`), aunque acotada a acuse client-side sin persistencia (§4.4). |
| Observación 19 (`putReentrenamiento` manda body parcial) | **Sigue vigente**, confirmado en `reentrenamiento.ts:9-11` (§7). |

### `frontend_key_auditoria_alertas.md` — descripción de diseño consistente con el código actual

Verificado que las tres features que documenta (key fuera del bundle vía `sessionStorage`,
auditoría client-side, vista de alertas) están efectivamente en el código tal como las
describe, **con una diferencia importante**: ese documento describe un `ThresholdsConfigPage`
con gate (`unlocked`, `AdminKeyForm`) como si siguiera vigente — es el estado *anterior* a la
reversión de `umbrales_login_gate_reversion.md` (sesión posterior, mismo día). Leído en orden
cronológico junto a los otros tres documentos de la carpeta, no hay contradicción real: es una
foto de un estado intermedio, superada por el documento de reversión. Quien lea solo
`frontend_key_auditoria_alertas.md` sin los otros tres se llevaría una imagen del gate que ya
no existe en el código.

### `login_admin_tier_fix.md` y `verificacion_login_y_fix_403_readonly.md`

Ambos describen la implementación y verificación manual (vía `curl`, no navegador) del login
usuario/contraseña con gate + modo solo lectura por rol. Confirmado que ese mecanismo **sigue
existiendo en el backend** (`POST /auth/login`, `authenticate()` en `auth.py:62-80`, tiers
`require_api_key`/`require_admin_key` sin cambios) pero **ya no está conectado en el
frontend** — superado por `umbrales_login_gate_reversion.md`. Los cambios de frontend que
describen (`readOnly` en `ThresholdsForm`/`AccionesForm`/`RetrainingPeriodForm`,
`ThresholdRangeEditor`) siguen presentes en el código como props aceptadas
(`ThresholdsForm.tsx:9`, `AccionesForm.tsx:8`, `RetrainingPeriodForm.tsx:7`,
`ThresholdRangeEditor.tsx:7`) pero **ningún padre las pasa hoy** (`ThresholdsConfigPage.tsx`
no pasa `readOnly` en ninguna de las tres invocaciones, líneas 39-41, 47-50, 62-67) — son props
"muertas en la práctica", vivas en la firma.

### `umbrales_login_gate_reversion.md`

Es el documento más alineado con el estado real del código de los cinco leídos. Todas las
afirmaciones puntuales verificadas en esta sesión (qué se eliminó de
`ThresholdsConfigPage.tsx`, qué quedó intacto en `AdminKeyForm.tsx`/`useLogin.ts`, el cambio
de `ENV_FALLBACK` en `dashboardAuth.ts`) coinciden con el código leído directamente. La única
adición de esta auditoría es la consecuencia concreta no mencionada ahí: que
`docker-compose.yml` y `README.md` raíz quedaron desalineados con ese cambio de env var (§6,
§10.1) — ese documento se enfoca en el frontend y no llega a auditar Docker/README raíz.

### No verificado en este entorno

- No se corrió `npm run dev`, `npm run build` ni `npm run lint` — toda conclusión de
  compilación (p. ej. que `VITE_SCORING_ADMIN_KEY` no rompe `tsc` por el fallback de tipos de
  Vite) es deducida leyendo las declaraciones de tipo, no confirmada ejecutando el compilador.
- No se levantó la API (`api/app/scoring/main.py`) ni Redis/Postgres reales, así que ningún
  flujo de red — polling, CORS, respuestas reales de los 9 endpoints, comportamiento real de
  `require_api_key`/`require_admin_key` en fail-open — se ejecutó de punta a punta en esta
  sesión. Todo lo afirmado sobre el comportamiento del backend viene de leer
  `api/app/scoring/routes.py`, `auth.py`, `schemas.py` y `config_store.py` (parcialmente, sin
  leer `_validate_umbrales`/`_validate_acciones` línea por línea), no de observarlo corriendo.
- No se inspeccionó `frontend/public/` en esta sesión (favicon, `icons.svg`) — la observación
  26 del doc anterior sobre `icons.svg` muerto no fue reverificada acá.
- El contenido de `frontend/.env` local (gitignored) no se leyó — no es necesario para esta
  auditoría y podría contener una key real de desarrollo.

## Changelog

**2026-08-03** — Corregida la sección de `AuditoriaPage`: ya no describe el registro de
auditoría como `sessionStorage`-only "pendiente de implementación real" (desactualizado
tras `docs/general/fix_isLocalIP_y_versionado_politicas_20260803.md`, Parte 2). Ahora
persiste vía `POST/GET /config/auditoria`, con el caveat real de que la verificación
end-to-end contra Postgres sigue bloqueada por `SUPABASE_DB_URL`.
