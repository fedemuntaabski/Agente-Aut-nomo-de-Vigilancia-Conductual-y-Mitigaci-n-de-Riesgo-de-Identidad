# Revisión técnica independiente — `frontend/` (estado real al 2026-08-08)

Auditoría verificada línea por línea contra el código en disco. No reutiliza texto de
`docs/frontend/arquitectura_frontend.md` ni de los otros `.md` de esta carpeta — donde
coincide con ellos es porque el código coincide, no porque se haya copiado. Cada afirmación
técnica cita archivo y línea real, leída con la herramienta de lectura de archivos, no
inferida.

**Actualizado 2026-08-08**: pase de re-verificación completo contra `frontend/src/*`. La
versión anterior de este documento (2026-08-02/03) quedó desactualizada por una ronda grande
de features agregadas después: cuarta superficie de escritura (`/config/notificaciones`),
consumo de `GET /usuarios/{uid}/eventos-recientes` (RF-09), borrado de usuario demo-only
(`DELETE /usuarios/{uid}`), y una capa entera de "notificaciones demo" (`sonner`, toasts,
notificación de escritorio, pulso de fila, panel de actividad reciente) que no existía en la
sesión original de esta auditoría. Ver §2-§11 y el Changelog al final para el detalle de qué
se corrigió.

**No verificado en este entorno**: no se ejecutó `npm run dev`, `npm run build`, `npm run
lint`, ni se levantó la API real para probar fetch/CORS/auth end-to-end. Todo lo que sigue es
lectura estática de código y comparación contra el backend (`api/app/scoring/`), no ejecución.

---

## 1. Propósito y responsabilidad

`frontend/` es una SPA React que consume por HTTP la API de scoring (`api/app/scoring/`) y
expone:

- **Cuatro vistas de solo lectura**: listado de usuarios (`/`), detalle de un usuario
  (`/usuarios/:uid`, que además muestra hasta 20 eventos recientes vía RF-09 — ver §4.2),
  usuarios con historial cerrado en Postgres (`/historial`), estado de salud del sistema
  (`/salud`).
- **Una vista derivada, de solo lectura salvo por un acuse client-side**: alertas
  (`/alertas`), que no es una entidad nueva de la API — es un filtro sobre la misma respuesta
  de `GET /usuarios` que ya usa `/` (`src/pages/AlertsPage.tsx:16`, mismo hook
  `useUsersList` que `src/pages/UsersListPage.tsx:26`).
- **Una vista de configuración con cuatro formularios de escritura** (`/umbrales`): umbrales de
  nivel, acción por nivel, periodicidad de reentrenamiento, y (nuevo, no cubierto en la
  versión anterior de esta auditoría) email de admin para `accion_id="notificar_admin"` — los
  cuatro `PUT /config/*` (`src/pages/ThresholdsConfigPage.tsx`, ver §4.5).
- **Una vista de auditoría del lado servidor** (`/auditoria`, RF-17), que consume
  `GET /config/auditoria` — ya no `sessionStorage` local, ver §4.6.
- **Una acción de borrado de datos de prueba, marcada demo/dev-only** (nuevo): un botón
  "Borrar usuario (demo)" en `/usuarios/:uid` que llama `DELETE /usuarios/{uid}`. No es una
  quinta vista sino una utilidad de limpieza, comentada explícitamente en el código como "a
  sacar antes de producto final" — ver §4.2.
- **Una capa aditiva de "notificaciones demo"** (nuevo, sin endpoint propio): toasts (`sonner`),
  notificación de escritorio, pulso de color en filas y un panel de "actividad reciente",
  todos derivados pasivamente del mismo `GET /usuarios` que ya pollean `/` y `/alertas` — ver
  §4.8.

Confirmado leyendo cada llamada de red en `src/api/*.ts`: el frontend nunca calcula un score,
nunca aplica decay, nunca combina modelos, y nunca llama `POST /eventos` ni
`POST /usuarios/{uid}/reset` (ambos tier admin — grep confirma cero referencias a `/eventos`
o a `/reset` en `frontend/src`). Tampoco toca Redis, Postgres ni el filesystem del host
directamente; todo pasa por `fetch` a `VITE_API_URL` (`src/api/client.ts:4,16`).

Actos de "escritura" fuera de la API: los 4 `PUT /config/*` de `/umbrales`, más
`DELETE /usuarios/{uid}` (demo/dev-only) y `POST /config/auditoria` (registro de auditoría,
best-effort). Todo lo demás que el frontend "recuerda" (tema, acuses de alerta, key de sesión)
vive en `localStorage`/`sessionStorage` del navegador, nunca en el backend.

---

## 2. Inventario de archivos y módulos

### Arranque

| Archivo | Qué hace |
|---|---|
| `src/main.tsx:1-10` | `createRoot(...).render(<StrictMode><App/></StrictMode>)`. |
| `src/App.tsx:17` | `QueryClient` a nivel de módulo, sin opciones (sin `defaultOptions`). |
| `src/App.tsx:26-65` | `Navbar`: 6 `NavLink` (Usuarios, Con historial, Alertas, Umbrales, Auditoría, Estado del sistema) + `NotificationPermissionButton` (nuevo) + `ThemeToggle`. |
| `src/App.tsx:67-92` | `App`: envuelve todo en `DemoNotificationsProvider` (nuevo), `BrowserRouter` con `Routes` de 7 rutas (`:74-81`, sin catch-all `*`), y monta `<Toaster>` de `sonner` fuera del router, condicionado a `DEMO_TOASTS_ENABLED` (`:86-88`, nuevo). |
| `vite.config.ts:5-7` | Solo plugins `react()` y `tailwindcss()`. Sin proxy, sin alias. |
| `src/vite-env.d.ts:3-6` | Tipa `VITE_API_URL` (obligatoria) y **`VITE_SCORING_ADMIN_KEY`** (opcional, `:5`) — corregido en esta sesión: la variable vieja `VITE_SCORING_API_KEY` **ya no está declarada acá** (ni en ningún otro archivo de `frontend/src`). Ver §6, donde el hallazgo original de este documento sobre esta discrepancia queda resuelto. |

### `src/api/` — una función por endpoint, todas devuelven una `Promise` validada con zod

| Archivo | Endpoint(s) | Líneas |
|---|---|---|
| `client.ts` | infraestructura común: `request`, `get`, `put`, `post`, `postWithKey` (nuevo), `del` (nuevo, DEMO/DEV-ONLY), `ApiError` | 1-84 |
| `auth.ts` | `POST /auth/login` | 5-7 |
| `health.ts` | `GET /health` | 5-7 |
| `scoring.ts` | `GET /usuarios/{uid}/score` | 5-7 |
| `historial.ts` | `GET /usuarios/{uid}/historial` | 5-7 |
| `usuarios.ts` | `GET /usuarios?limit&offset` (5-8) + `deleteUsuario(uid)` → `DELETE /usuarios/{uid}` (nuevo, DEMO/DEV-ONLY, 13-15) | 5-15 |
| `usuariosHistorial.ts` | `GET /usuarios/historial` | 5-7 |
| `umbrales.ts` | `GET`/`PUT /config/umbrales` | 5-11 |
| `acciones.ts` | `GET`/`PUT /config/acciones` | 5-11 |
| `reentrenamiento.ts` | `GET`/`PUT /config/reentrenamiento` | 5-11 |
| `notificaciones.ts` | `GET`/`PUT /config/notificaciones` (nuevo, sin documentar hasta esta sesión) | 5-11 |
| `auditoria.ts` | `GET /config/auditoria` + `POST /config/auditoria` vía `postWithKey` (nuevo, sin documentar hasta esta sesión) | 5-11 |
| `eventosRecientes.ts` | `GET /usuarios/{uid}/eventos-recientes` (RF-09, nuevo, sin documentar hasta esta sesión) | 5-7 |

### `src/hooks/` — todos TanStack Query v5

| Archivo | Query key | Polling | Líneas |
|---|---|---|---|
| `useHealth.ts` | `['health']` | 7000ms | 5-12 |
| `useUsersList.ts` | `['usuarios', params]` | 7000ms | 5-12 |
| `useUserScore.ts` | `['userScore', uid]` | 7000ms, `retry` custom (no reintenta 404, corta en 2) | 6-17 |
| `useUserHistorial.ts` | `['userHistorial', uid]` | 7000ms | 5-12 |
| `useUsuariosHistorial.ts` | `['usuariosHistorial']` | 7000ms | 5-12 |
| `useUserEventosRecientes.ts` | `['userEventosRecientes', uid]` | 7000ms (nuevo) | 5-12 |
| `useUmbrales.ts` | `['umbrales']` | **sin polling**, `useMutation` con `onSuccess` que escribe caché + audita | 5-17 |
| `useAcciones.ts` | `['acciones']` | ídem, calco exacto de `useUmbrales.ts` | 5-17 |
| `useReentrenamiento.ts` | `['reentrenamiento']` | ídem | 5-17 |
| `useNotificaciones.ts` | `['notificaciones']` | ídem (nuevo) | 5-17 |
| `useLogin.ts` | — (`useMutation` puro) | n/a | 4-9 |
| `useDeleteUsuario.ts` | — (`useMutation` puro, invalida `['usuarios']` en `onSuccess`) | n/a (nuevo, DEMO/DEV-ONLY) | 4-15 |
| `useDemoEvents.ts` | — (`useDemoEvents()` lee `DemoEventsContext`; `useRowPulse()` devuelve `(uid, nivel) => clase`) | n/a (nuevo) | 1-36 |

Ninguna de las 4 queries de config (`umbrales`/`acciones`/`reentrenamiento`/`notificaciones`)
define `staleTime` ni `refetchInterval`: con el `QueryClient` sin `defaultOptions`, TanStack
Query v5 usa `staleTime: 0` por default, así que igual se revalidan al remontar el componente
(volver a `/umbrales`) o al recuperar el foco de la pestaña (`refetchOnWindowFocus` true por
default) — no hay push en tiempo real, pero tampoco quedan pegadas a un único fetch inicial.

### `src/lib/`

| Archivo | Qué hace |
|---|---|
| `dashboardAuth.ts:1-38` | Key/rol de sesión: `sessionStorage['ueba-dashboard-key']` + fallback `import.meta.env.VITE_SCORING_ADMIN_KEY` (línea 3). |
| `auditLog.ts:1-39` | `recordAuditEntry(form, before, after)` (`:30-39`) persiste vía `POST /config/auditoria` (best-effort, `.catch` que solo loguea) — ya no `sessionStorage` local. `actorId()`/`shortHash()` (`:9-21`) hashean la key admin (FNV-1a, no criptográfico) para no guardar el secreto en claro en el log. |
| `alertAck.ts:1-20` | Set de uids "reconocidos", `sessionStorage['ueba-alert-ack']`. |
| `queryConfig.ts:1` | `export const POLL_INTERVAL_MS = 7000`. |
| `demoNotifications.ts:1-38` | **Nuevo, no documentado hasta esta sesión.** Flags (`DEMO_TOASTS_ENABLED`, `DEMO_DESKTOP_NOTIFICATIONS_ENABLED`, `DEMO_ROW_PULSE_ENABLED`, `DEMO_ACTIVITY_PANEL_ENABLED`, todos `true` hoy) y constantes (`SCORE_DELTA_MIN=5`, `TOAST_MS=4500`, `TOAST_ENFORCEMENT_MS=7500`, `MAX_VISIBLE_TOASTS=4`, `MAX_TOASTS_POR_TICK=4`, `PULSE_MS=1800`, `MAX_EVENTOS_RECIENTES=10`, `ACCIONES_FUERTES`) de la capa de notificaciones demo — ver §4.8. |
| `demoEventsContext.ts:1-18` | **Nuevo.** `DemoEventsContext`, default vacío intencional (sin provider, los consumidores no rompen). |
| `riskDiff.ts:1-161` | **Nuevo.** Diff puro (sin React) entre dos fotos de `GET /usuarios`: `diffUsuarios(prev, items)` (`:69-115`) decide qué cambios ameritan aviso; `tituloEvento`/`cuerpoEvento` (`:144-161`) arman el texto compartido por el toast y la notificación de escritorio. |
| `desktopNotify.ts:1-65` | **Nuevo.** Wrapper sobre `window.Notification`, siempre en `try/catch`. |

### `src/types/`

| Archivo | Qué hace |
|---|---|
| `schemas.ts:1-182` | Todos los schemas zod: `NivelSchema`/`CoberturaSchema` (3-4), `EventoScoreOutSchema` (12-19, **sin** `accion_id`), `EventoRecienteItemSchema`/`EventosRecientesOutSchema` (60-72, nuevo, **con** `accion_id`), `UmbralesConfigSchema` + `UmbralesConfigWithRulesSchema` (78-113), `ACCION_ID_VALUES` con 6 valores (115-122), `AccionesConfigSchema` (126-131), `ReentrenamientoConfigSchema` + constantes min/max (133-140), `NotificacionesConfigSchema` (142-144, nuevo), `HealthStatusSchema` (146-154), `AuditFormSchema`/`AuditoriaEntry*Schema`/`AuditoriaListOutSchema` (156-176), `LoginOutSchema` (178-181). |
| `index.ts:1-46` | Reexporta tipos vía `z.infer<>` (incluidos `EventoRecienteItem`, `EventosRecientesOut`, `NotificacionesConfig`, nuevos) + dos uniones escritas a mano: `Nivel` (línea 24, incluye `null`) y `Cobertura` (línea 25). |

### Componentes (`src/components/`) y páginas (`src/pages/`)

Ver mapas en §3 y flujos en §4. `AdminKeyForm.tsx` (63 líneas) sigue descrito en detalle en
§6 y §10 — existe en disco, compila, pero **no tiene ningún importador** en el árbol actual.
Nuevos desde la versión anterior de esta auditoría: `NotificacionesForm.tsx` (74 líneas, único
campo `email_admin`, validación con regex manual, no zod), `RecentActivityPanel.tsx` (68
líneas), `DemoNotificationsProvider.tsx` (141 líneas), `DemoToast.tsx` (46 líneas),
`NotificationPermissionButton.tsx` (71 líneas) — ver §4.8.

---

## 3. Mapa de rutas

| Ruta | Página | Componentes que la arman | En Navbar |
|---|---|---|---|
| `/` | `UsersListPage.tsx` | `RiskBadge`, `CoverageBadge`, `LoadingState`, `ErrorState`, `RecentActivityPanel` (nuevo) | Sí (`App.tsx:34-37`) |
| `/usuarios/:uid` | `UserDetailPage.tsx` | `UserScoreCard` (que a su vez usa `RiskBadge`+`CoverageBadge`), `RiskTimeline`, `RiskBadge` (en la tabla de eventos recientes, nuevo), `LoadingState`, `ErrorState` | No — solo alcanzable por link desde `/` (`UsersListPage.tsx:82`), `/historial` (`HistorialUsuariosPage.tsx:47`) o `/alertas` (`AlertsPage.tsx:70`) |
| `/historial` | `HistorialUsuariosPage.tsx` | `LoadingState`, `ErrorState` | Sí (`App.tsx:38-41`) |
| `/alertas` | `AlertsPage.tsx` | `RiskBadge`, `LoadingState`, `ErrorState`, `RecentActivityPanel` (nuevo) | Sí (`App.tsx:42-45`) |
| `/umbrales` | `ThresholdsConfigPage.tsx` | `ThresholdsForm` (→ `ThresholdRangeEditor` ×4), `AccionesForm`, `RetrainingPeriodForm`, `NotificacionesForm` (nuevo, 4ta sección), `LoadingState`, `ErrorState` | Sí (`App.tsx:46-49`) |
| `/auditoria` | `AuditoriaPage.tsx` | `EntryRow` (componente interno, no exportado, `AuditoriaPage.tsx:30-54`) | Sí (`App.tsx:50-53`) |
| `/salud` | `SystemHealthPage.tsx` | `HealthArtifactList`, `LoadingState`, `ErrorState` | Sí (`App.tsx:54-57`) |

Confirmado: **7 rutas**, todas registradas en `App.tsx:74-81`. No hay ruta `*` de catch-all —
una URL desconocida deja `Navbar` renderizado con un `<main>` vacío. Fuera de las rutas, la
navbar ahora también monta `NotificationPermissionButton` (`App.tsx:58`, nuevo) y el árbol
completo está envuelto en `DemoNotificationsProvider` (`App.tsx:70`, nuevo — ver §4.8).

---

## 4. Flujo de datos por feature

### 4.1 Listado de usuarios (`/`)

```
UsersListPage monta
  → useUsersList({limit:100, offset:0})  (UsersListPage.tsx:26)
  → GET /usuarios?limit=100&offset=0     (usuarios.ts:5-8, routes.py:197 y ss., tier dashboard)
  → isPending → LoadingState (UsersListPage.tsx:39)
  → isError   → ErrorState con refetch   (UsersListPage.tsx:40)
  → ok: useMemo filtra por nivel + ordena crítico→alto→medio→bajo→sin-nivel
        (UsersListPage.tsx:29-37, pesos en línea 13)
  → RecentActivityPanel (nuevo, UsersListPage.tsx:62 — ver §4.8) +
    tabla con Link a /usuarios/:uid por fila (UsersListPage.tsx:82), pulso de fila
    vía useRowPulse() (UsersListPage.tsx:27,79 — ver §4.8)
```
Repoll automático cada 7000ms mientras el componente está montado (`useUsersList.ts:9`).

### 4.2 Detalle de usuario (`/usuarios/:uid`)

```
UserDetailPage monta con uid de useParams (UserDetailPage.tsx:16)
  → useUserScore(uid)          → GET /usuarios/{uid}/score            (scoring.ts:5-7)
  → useUserHistorial(uid)      → GET /usuarios/{uid}/historial        (historial.ts:5-7), en paralelo
  → useUserEventosRecientes(uid) → GET /usuarios/{uid}/eventos-recientes (RF-09, nuevo, eventosRecientes.ts:5-7)
  → loading/error SOLO gobernados por useUserScore (UserDetailPage.tsx:33-34)
  → UserScoreCard recibe risk_score_hibrido, nivel_sugerido, cobertura,
    accion_sugerida, explicacion (UserDetailPage.tsx:72-79)
  → gráfico: historial.data?.items filtrados por score no-nulo, invertidos
    cronológicamente (UserDetailPage.tsx:36-39); si no hay historial, cae a un
    punto sintético "Actual" con el score vivo (UserDetailPage.tsx:41-46)
  → tabla "Eventos recientes" (nuevo, UserDetailPage.tsx:94-143): hasta 20 filas,
    columnas timestamp/tipo/score/nivel/accion_id/detalle — es la ÚNICA vista del
    dashboard que muestra accion_id, no solo accion_sugerida (ver §5)
  → botón "Borrar usuario (demo)" (nuevo, DEMO/DEV-ONLY, UserDetailPage.tsx:56-65):
    window.confirm → useDeleteUsuario(uid).mutate() → DELETE /usuarios/{uid}
    (routes.py:132, require_admin_key) → onSuccess: invalidate(['usuarios']) + navigate('/')
```
`useUserScore` no reintenta ante 404 (`useUserScore.ts:12-14`) — corresponde al caso
"uid sin eventos" que la API señala explícitamente.
**El estado de `useUserHistorial` (isPending/isError) nunca se lee** — si Postgres está
caído, el gráfico se degrada en silencio al punto único "Actual" sin ningún aviso (confirmado:
`UserDetailPage.tsx:36` usa `historial.data?.items ?? []`, y ninguna línea del archivo
referencia `historial.isError`/`historial.error`).
**El mismo patrón se repite con `useUserEventosRecientes` (nuevo)**: la tabla solo distingue
`eventosRecientes.isPending` de "hay filas" — si la query falla, `eventosRecientes.isError`
nunca se lee en todo el archivo, y la fila vacía muestra "Sin eventos registrados." como si
no hubiera datos en vez de reportar el error (`UserDetailPage.tsx:133-138`).
El botón de borrado **sí** lee `deleteUsuario.isError` (`:68-70`) — es la única mutación de
la página cuyo estado de error se muestra directamente desde el hook, en vez de solo
capturar el `catch` de un `onSave`.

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
    (AlertsPage.tsx:16, idéntico a UsersListPage.tsx:26; no hay endpoint de alertas)
  → useMemo filtra nivel_sugerido en ['alto','critico'], ordena crítico primero
    (AlertsPage.tsx:22-28)
  → RecentActivityPanel (nuevo, AlertsPage.tsx:45 — ver §4.8)
  → por fila: botón "Reconocer" si !isAcknowledged(uid) (alertAck.ts:12-14),
    pulso de fila vía useRowPulse() (AlertsPage.tsx:20,66 — ver §4.8)
  → click → acknowledge(uid) escribe sessionStorage + forceUpdate((v)=>v+1)
    para re-renderizar, porque escribir sessionStorage no dispara re-render de
    React por sí solo (AlertsPage.tsx:90-93, comentario explícito en líneas 17-18)
```
No hay historial persistente de alertas ni notificaciones push nativas del backend: es un
filtro derivado, con acuse que solo dura la sesión del navegador (confirmado: `alertAck.ts`
usa `sessionStorage`, no `localStorage` ni ninguna llamada de red). Sí hay, aparte, avisos de
la capa de notificaciones demo (toast/desktop) — ver §4.8 — que son un mecanismo enteramente
distinto del acuse de esta página.

### 4.5 Configuración — umbrales/acciones/reentrenamiento/notificaciones (`/umbrales`)

**Cuatro** formularios independientes en la misma página, no tres — corrige una versión
anterior de esta auditoría, que no cubría `notificaciones` (agregado después). Cada uno con
su propio hook `useX()` que devuelve `{ ...query, save }` (patrón idéntico en los cuatro
hooks: `useUmbrales.ts:5-17`, `useAcciones.ts:5-17`, `useReentrenamiento.ts:5-17`,
`useNotificaciones.ts:5-17`):

```
ThresholdsForm (umbrales):
  useUmbrales() → GET /config/umbrales
  submit → UmbralesConfigWithRulesSchema.safeParse (schemas.ts:88-113, validación cliente)
         → si falla: errores en pantalla, no llega a la API (ThresholdsForm.tsx:38-43)
         → si pasa: onSave → guardedSave(save.mutateAsync) (ThresholdsConfigPage.tsx:42-45,23-34)
         → PUT /config/umbrales (require_admin_key, routes.py:225)
         → onSuccess: setQueryData + recordAuditEntry('umbrales', previous, data)
           (useUmbrales.ts:10-14)

AccionesForm: mismo esqueleto, valida con AccionesConfigSchema.safeParse
  (AccionesForm.tsx:32), PUT /config/acciones (routes.py:239). 6 <select> options
  (ACCION_ID_VALUES, schemas.ts:115-122), no 4 — ver §7/§10.

RetrainingPeriodForm: valida a MANO (< MIN || > MAX, RetrainingPeriodForm.tsx:16-22,
  NO usa zod), PUT /config/reentrenamiento (routes.py:253), manda SOLO
  {periodo_dias} (reentrenamiento.ts:10) contra un schema de respuesta que
  además exige reentrenamiento_automatico y nota (ReentrenamientoConfigSchema,
  schemas.ts:133-137) — funciona porque el modelo Pydantic del backend tiene
  defaults para esos dos campos.

NotificacionesForm (nuevo): un solo campo email_admin, validado con una regex
  manual (NO zod, NotificacionesForm.tsx:4,19-23), PUT /config/notificaciones
  (routes.py:269). Configura el destinatario de accion_id="notificar_admin"
  (agregado junto con suspender_proceso en docs/general/sesiones_5.md); el envío
  real depende de credenciales SMTP del proceso de la API (env vars, no
  runtime-editables) — sin ellas, la acción sigue siendo válida pero solo loguea.
```

`guardedSave` (`ThresholdsConfigPage.tsx:23-34`) intercepta específicamente `ApiError` con
`status === 403` y lo traduce a un mensaje accionable de configuración de env var; cualquier
otro error (incluida validación 400 del backend) se re-lanza intacto para que el `catch` del
formulario hijo lo muestre. Cada uno de los cuatro formularios captura el rechazo de `onSave` y
lo pinta en su propio bloque de error (`ThresholdsForm.tsx:49-52`, `AccionesForm.tsx:43-46`,
`RetrainingPeriodForm.tsx:29-32`, `NotificacionesForm.tsx:29-32`) — **el `isError`/`error` de
las 4 mutaciones de TanStack Query nunca se lee directamente en `ThresholdsConfigPage.tsx`**,
solo el resultado de `mutateAsync`.

El mapeo nivel→acción vigente para la demo del 18/08
(`bajo→alertar, medio→alertar, alto→terminar_procesos, critico→terminar_y_denegar`) se aplicó
y confirmó persistido en Redis con reflejo en el frontend el 2026-08-07 — ver
[docs/general/sesiones_8.md](../general/sesiones_8.md). Esa misma sesión confirmó que
`VITE_SCORING_ADMIN_KEY` en `frontend/.env` coincide con el `SCORING_ADMIN_KEY` real del
backend, o sea que `/umbrales` sí puede escribir config vía el flujo de fallback descrito en
§6.

### 4.6 Auditoría (`/auditoria`)

```
AuditoriaPage monta
  → recordAuditEntry() (auditLog.ts:30) llama POST /config/auditoria
    (api/auditoria.ts, postAuditoria) en el onSuccess de los 4 hooks de config
    (umbrales/acciones/reentrenamiento/notificaciones de §4.5), con before/after
    ya disponibles por React Query
  → lectura vía GET /config/auditoria
  → isPending → LoadingState; isError → ErrorState; !postgres_ok → ErrorState
    "Postgres no disponible..." (AuditoriaPage.tsx:62-71) — mismo triaje de 3
    estados que /historial (§4.3), no documentado como tal en una versión
    anterior de esta auditoría
  → cada entrada se lista como tarjeta (EntryRow, AuditoriaPage.tsx:30-54)
```
El endpoint `POST/GET /config/auditoria` existe en `api/app/scoring/routes.py:280,289`. Es
best-effort: si la API no responde, no bloquea ni revierte el cambio de config ya aplicado
(`auditLog.ts:36-38`, `.catch` que solo loguea).

### 4.7 Estado del sistema (`/salud`)

```
SystemHealthPage monta
  → useHealth() → GET /health, SIN autenticación en el backend
    (routes.py:310, sin dependencies=[...])
  → status healthy/degraded, artefactos_cargados, redis_ok (+ redis_modo opcional),
    postgres_configurado/postgres_ok opcionales (SystemHealthPage.tsx:44-63),
    detalle (dict de bool) renderizado por HealthArtifactList (HealthArtifactList.tsx:6-14)
```

### 4.8 Capa de notificaciones demo (nuevo — sin endpoint propio)

No documentada en ninguna versión anterior de esta auditoría; es la adición más grande desde
la última revisión completa. `DemoNotificationsProvider` (montado una sola vez en
`App.tsx:70`, envolviendo toda la app) se suscribe **pasivamente** al `QueryCache` de
TanStack Query sobre la query `['usuarios']` (`DemoNotificationsProvider.tsx:72-76`) — la
misma que ya pollean `/` y `/alertas` cada 7 s — sin agregar ninguna llamada de red nueva.
`riskDiff.ts:diffUsuarios` (`:69-115`) decide qué cambios ameritan aviso: uid nuevo en nivel
medio/alto/crítico, cualquier cambio de `nivel_sugerido`, o un salto de score ≥5
(`SCORE_DELTA_MIN`) en un nivel ya "ruidoso". El primer payload de cada query nunca dispara
avisos (evita un alud al cargar la página).

Cada evento relevante dispara hasta tres avisos, cada uno gateado por su propio flag en
`demoNotifications.ts`:

- **Toast** (`sonner`, vía `DemoToast.tsx`) — variante "fuerte" (ícono `Siren`, estilo de
  alerta crítica, duración 7500ms en vez de 4500ms) si `accion_sugerida` está en
  `ACCIONES_FUERTES` (`terminar_procesos`, `terminar_y_denegar`).
- **Notificación de escritorio** (`window.Notification`, vía `desktopNotify.ts`) — no-op
  silencioso si falta soporte, flag o permiso; requiere un gesto explícito del usuario para
  pedir permiso (botón `NotificationPermissionButton` en la navbar), nunca automático al
  cargar la página.
- **Pulso de color en la fila** (`useRowPulse()`, clase CSS `demo-pulso*`, `PULSE_MS=1800ms`),
  leído por `UsersListPage` y `AlertsPage`.

Además alimenta `RecentActivityPanel` (hasta `MAX_EVENTOS_RECIENTES=10` eventos, más nuevo
primero, montado en las mismas dos páginas). Todo el handler está en `try/catch`
(`DemoNotificationsProvider.tsx:73,123-125`): si falla, el resto del dashboard sigue
funcionando. El título del aviso dice explícitamente "Acción de enforcement", no "Acción
ejecutada" (`riskDiff.ts:144-149`) — el dashboard nunca recibe confirmación de que el agente
ejecutó la acción en el host, solo observa `accion_sugerida` de la API.

---

## 5. Contrato con la API — vista del cliente

| Módulo | Endpoint | Tier backend (`routes.py`) | Método frontend | Schema de respuesta esperado |
|---|---|---|---|---|
| `health.ts:6` | `GET /health` | público, sin `dependencies` (`routes.py:310`) | `get()` | `HealthStatusSchema` |
| `scoring.ts:6` | `GET /usuarios/{uid}/score` | `require_api_key` (`routes.py:80`) | `get()` | `EventoScoreOutSchema` |
| `historial.ts:6` | `GET /usuarios/{uid}/historial` | `require_api_key` (`routes.py:161`) | `get()`, sin mandar `desde`/`hasta`/`limit` aunque la API los acepta | `HistorialScoresOutSchema` |
| `eventosRecientes.ts:6` | `GET /usuarios/{uid}/eventos-recientes` (RF-09, nuevo) | `require_api_key` (`routes.py:153`) | `get()` | `EventosRecientesOutSchema` |
| `usuarios.ts:7` | `GET /usuarios?limit&offset` | `require_api_key` (`routes.py:197`) | `get()` | `UsuariosListOutSchema` |
| `usuarios.ts:14` | `DELETE /usuarios/{uid}` (nuevo, DEMO/DEV-ONLY) | `require_admin_key` (`routes.py:132`) | `del()` (sin schema, respuesta 204) | — |
| `usuariosHistorial.ts:6` | `GET /usuarios/historial` | `require_api_key` (`routes.py:180`) | `get()` | `UsuariosHistorialOutSchema` |
| `umbrales.ts:6,10` | `GET`/`PUT /config/umbrales` | `require_api_key` / `require_admin_key` (`routes.py:219,225`) | `get()` / `put()` | `UmbralesConfigSchema` |
| `acciones.ts:6,10` | `GET`/`PUT /config/acciones` | `require_api_key` / `require_admin_key` (`routes.py:234,239`) | `get()` / `put()` | `AccionesConfigSchema` |
| `reentrenamiento.ts:6,10` | `GET`/`PUT /config/reentrenamiento` | `require_api_key` / `require_admin_key` (`routes.py:248,253`) | `get()` / `put()` | `ReentrenamientoConfigSchema` |
| `notificaciones.ts:6,10` | `GET`/`PUT /config/notificaciones` (nuevo) | `require_api_key` / `require_admin_key` (`routes.py:264,269`) | `get()` / `put()` | `NotificacionesConfigSchema` |
| `auditoria.ts:6,10` | `GET`/`POST /config/auditoria` (nuevo) | `require_api_key` / `require_admin_key` (`routes.py:289,280`) | `get()` / `postWithKey()` | `AuditoriaListOutSchema` / `AuditoriaEntryInSchema` |
| `auth.ts:6` | `POST /auth/login` | público (sin `dependencies`, `routes.py:361`) | `post()`, sin `X-API-Key` | `LoginOutSchema` |

Endpoints que el frontend **nunca** llama: `POST /eventos` (`routes.py:73`, tier admin) y
`POST /usuarios/{uid}/reset` (`routes.py:126`, tier admin) — confirmado por grep, cero
ocurrencias de `/eventos` o `/reset` en `frontend/src`. **Corrige una versión anterior de esta
tabla**, que no cubría `eventosRecientes.ts`, `notificaciones.ts`, `auditoria.ts`, ni el
`deleteUsuario` de `usuarios.ts` — los cuatro se agregaron después de la sesión original de
esta auditoría.

### Manejo de respuesta parcial / campos faltantes

- `nivel_sugerido` puede ser `null` en cualquier respuesta que incluya `NivelSchema`
  (`schemas.ts:3`, `.nullable()`). Los componentes lo tratan explícitamente: `RiskBadge`
  renderiza "Sin datos" cuando `nivel` es `null` (`RiskBadge.tsx:27-28`), `UsersListPage`
  ordena los `null` al final con peso `4` (`UsersListPage.tsx:33-34`, ver `NIVEL_PESO` en la
  línea 13, que no tiene entrada para `null`).
- `risk_score_hibrido` también nullable (`schemas.ts:14,23,49`); `UserScoreCard.tsx:43` cae a
  `'—'` cuando es `null`.
- El backend (`api/app/scoring/schemas.py:33`) incluye un campo `accion_id: str | None = None`
  en `EventoScoreOut` que **`EventoScoreOutSchema` (`schemas.ts:12-19`) sigue sin declarar**
  — sigue vigente para `GET /usuarios/{uid}/score` específicamente. **Corrección respecto de
  una versión anterior de esta auditoría, que afirmaba que el dashboard "no expone `accion_id`
  en ninguna vista"**: eso ya no es cierto. `EventoRecienteItemSchema`
  (`schemas.ts:60-67`, nuevo) sí incluye `accion_id`, y la tabla "Eventos recientes" de
  `UserDetailPage.tsx` (`:129`, RF-09, ver §4.2) lo muestra por fila. `UserScoreCard` y el
  listado de `/`/`/alertas` siguen mostrando solo el texto libre `accion_sugerida`.
- `explicacion` es `nullable().optional()` (`schemas.ts:18`); `UserScoreCard` solo renderiza
  el bloque "Por qué:" si `explicacion && explicacion.length > 0`
  (`UserScoreCard.tsx:46`) — cubre tanto `null`/`undefined` como lista vacía.
- **Cambio de forma inesperado** (p. ej. un `nivel_sugerido` con un valor fuera del enum, o un
  campo obligatorio ausente): `schema.parse()` lanza un `ZodError`, que **no** es una
  `ApiError` (`client.ts:6-13` solo cubre respuestas HTTP no-`ok`). Las páginas hacen
  `(error as Error).message` sin distinguir el tipo — el mensaje de un `ZodError` en zod v4 es
  un volcado estructurado de issues, no un texto pensado para mostrarse a un usuario final.
- Ningún endpoint de lectura del listado maneja el caso de que `cobertura` llegue con un
  valor fuera de `['completa','parcial','sin_score']` de otra forma que fallando el `parse`
  entero de la respuesta (no hay narrowing por campo).

---

## 6. Autenticación / API key del lado del cliente

Verificado leyendo `client.ts`, `dashboardAuth.ts`, `auth.py`, `vite-env.d.ts`,
`.env.example` y `docker_config/docker-compose.yml` completos.

### Estado actual del gate en `/umbrales`: **activo**

`App.tsx` monta la ruta `/login` (`App.tsx:115`) y envuelve las demás rutas, incluida
`/umbrales`, en `ProtectedShell()` (`App.tsx:87-90`), que redirige a `/login` si no hay rol de
sesión activo — desde el commit `27ed13a` (2026-08-09, ver `docs/general/sesiones_17.md`). Esto
revierte lo que documentaba `docs/frontend/login_admin_gate_historia.md` Parte 3/3: esa parte
ya no describe el estado actual del código, solo un estado intermedio ya superado.

Confirmado por grep en `frontend/src`: `AdminKeyForm` y `useLogin` ya tienen importador real —
`LoginPage.tsx` renderiza `AdminKeyForm` y llama `useLogin()`. `api/auth.ts` (que expone
`login()`) sigue consumido solo por `useLogin.ts`, pero ahora `useLogin.ts` sí lo consume
`LoginPage.tsx`. Dejó de ser código muerto en el sentido de "compila, pero no hay ningún camino
de ejecución que lo alcance desde `App.tsx`" — la decisión de "desconectar, no borrar" que
documentaba la sesión anterior fue revertida.

### Cómo se obtiene la key admin — vía login

`client.ts:57-64` (`put()`) llama `getDashboardKey()` **en cada invocación** (no la cachea a
nivel de módulo); lo mismo hacen `get()` (`:48-53`) y `del()` (`:33-43`, nuevo, para el borrado
de usuario demo-only — ver §4.2). `getDashboardKey()` (`dashboardAuth.ts:15-17`) resuelve así:

```
sessionStorage.getItem('ueba-dashboard-key') || import.meta.env.VITE_SCORING_ADMIN_KEY || undefined
```

Con login conectado, `sessionStorage` se puebla tras un login exitoso (`LoginPage.tsx` llama
`setDashboardKey` en éxito), así que en la práctica la fuente real en uso normal es la key que
entrega el backend en `POST /auth/login`. `VITE_SCORING_ADMIN_KEY` — una env var de build —
queda como fallback para acceso directo sin pasar por `/login`. Confirmado en
`.env.example:11` con un comentario explícito de 8 líneas (`.env.example:3-10`) advirtiendo que
es un atajo de desarrollo, no una solución de auth, y que viaja horneada en el bundle.

### Exposición real en el bundle: confirmada

`import.meta.env.*` se resuelve en build time por Vite y queda como literal en el JS servido
(`dashboardAuth.ts:3`) — cualquiera con las devtools del navegador puede leer
`VITE_SCORING_ADMIN_KEY` del bundle de producción si esa env var estuvo definida al buildear.
`get()` (`client.ts:48-53`) nunca manda `X-API-Key` — las lecturas no la requieren en el
backend (`require_api_key` en modo fail-open si no hay ninguna key configurada, o bien porque
ninguna ruta `GET` la exige más allá del tier dashboard, que en este proyecto solo se valida
si `SCORING_API_KEY`/`SCORING_ADMIN_KEY` están seteadas, `auth.py:42-49`). Solo `put()` y
`del()` la mandan: las 4 escrituras de `/umbrales` y el borrado de usuario demo-only.

### Hallazgo previo resuelto: `vite-env.d.ts` ya tipa la variable real

**Corrige el hallazgo original de esta sección de una versión anterior de esta auditoría**,
que quedó obsoleto — se documenta acá el antes/después porque es exactamente el tipo de
discrepancia que esta auditoría existe para detectar:

- **Antes**: `vite-env.d.ts` declaraba `VITE_API_URL` y `VITE_SCORING_API_KEY`, pero el código
  vivo (`dashboardAuth.ts`) leía `VITE_SCORING_ADMIN_KEY` — una propiedad no declarada en la
  interfaz del propio proyecto (compilaba igual solo por el fallback genérico de tipos de
  Vite, `ImportMetaEnv extends Record<ImportMetaEnvFallbackKey, any>`). `VITE_SCORING_API_KEY`
  no se leía en ningún archivo de `frontend/src`.
- **Ahora**: `vite-env.d.ts:3-6` declara `VITE_API_URL` y **`VITE_SCORING_ADMIN_KEY`** — la
  que el código realmente usa. `VITE_SCORING_API_KEY` **ya no está declarada ni leída en
  ningún archivo de `frontend/src`**, confirmado por grep. `.env.example` (11 líneas) solo
  documenta las dos variables reales. `README.md:100` también documenta
  `VITE_SCORING_ADMIN_KEY`, no la variable vieja — ya no hay discrepancia entre lo que el
  código lee y lo que el proyecto tipa/documenta del lado del frontend y del README raíz.

**Lo que sigue sin resolverse, y es la mitad del hallazgo original que todavía aplica**:
`docker_config/docker-compose.yml:46` sigue pasando `VITE_SCORING_API_KEY=${VITE_SCORING_API_KEY:-}`
al contenedor `frontend` — una variable que hoy **no existe en absoluto** en el código del
frontend, ni siquiera como remanente muerto tipado; simplemente no hace nada. El compose
**no pasa `VITE_SCORING_ADMIN_KEY`** en ningún lado. Consecuencia concreta, no verificada con
una corrida real del contenedor: levantando el stack por `docker-compose` tal como está, las 4
escrituras de `/umbrales` recibirían siempre un `X-API-Key` vacío contra un backend con
`SCORING_ADMIN_KEY` configurada, y fallarían con 403.

---

## 7. Validación de formularios (cliente) vs. backend

| Formulario | Validación cliente | Dónde | Validación backend equivalente |
|---|---|---|---|
| Umbrales | zod, `UmbralesConfigWithRulesSchema.safeParse` (`ThresholdsForm.tsx:38`) | `schemas.ts:88-113`: `bajo` empieza en 0, `low < high` por nivel, contigüidad sin huecos/solapes, `critico.high >= 100` | `_validate_umbrales` en `api/app/scoring/config_store.py` — el comentario de `schemas.ts:85-87` afirma explícitamente que replica esas reglas |
| Acciones | zod, `AccionesConfigSchema.safeParse` (`AccionesForm.tsx:32`) | `schemas.ts:126-131`: cada nivel debe ser uno de los **6** valores de `ACCION_ID_VALUES` (`schemas.ts:115-122`) — **no 4**, corrige una versión anterior de esta tabla; `suspender_proceso` y `notificar_admin` se agregaron en `docs/general/sesiones_5.md` | El backend valida vía Pydantic (`AccionesConfig` en `api/app/scoring/schemas.py`, tipado como `str` sin `Literal`/enum — la restricción a los valores válidos vive en `_validate_acciones` de `config_store.py`) |
| Periodicidad de reentrenamiento | **Manual**, comparación `< MIN \|\| > MAX` (`RetrainingPeriodForm.tsx:17`) — no pasa por `.safeParse` de zod | `schemas.ts:139-140`: `PERIODO_REENTRENAMIENTO_MIN_DIAS=1`, `MAX_DIAS=365` | `config_store.py`: mismos valores `1`/`365` — los límites están duplicados a mano en dos lenguajes, sin ningún mecanismo que los mantenga sincronizados si uno cambia sin el otro |
| Notificaciones (nuevo) | **Manual**, regex de email (`NotificacionesForm.tsx:4,19-23`) — tampoco pasa por zod | `schemas.ts:142-144`: `NotificacionesConfigSchema` solo exige `email_admin: string \| null`, sin regex del lado del schema — la validación de formato vive enteramente en el componente | El backend valida vía Pydantic (`NotificacionesConfig`); no se confirmó si aplica una regex propia de formato de email del lado del servidor en esta sesión |

**Dos de los cuatro formularios no pasan por zod** — `RetrainingPeriodForm` y
`NotificacionesForm` — a diferencia de `ThresholdsForm`/`AccionesForm`. En los cuatro casos,
la API es quien tiene la autoridad final: los 4 `PUT` backend revalidan y devuelven `400` con
`HTTPException(status_code=400, detail=str(exc))` si la validación de `config_store.py`
falla, independientemente de que el formulario ya haya pasado su propia validación cliente.
La validación cliente es estrictamente una optimización de UX (feedback inmediato, sin
round-trip), no la fuente de verdad — coherente con el invariante de CLAUDE.md de que la API
es la única con autoridad de decisión.

`putReentrenamiento` (`reentrenamiento.ts:9-11`) manda un body parcial: solo `{periodo_dias}`,
mientras `ReentrenamientoConfigSchema` (el schema que valida la **respuesta**, no lo que se
envía) exige también `reentrenamiento_automatico` y `nota` (`schemas.ts:133-137`). Funciona
porque el modelo Pydantic del backend da default `False` y una nota fija a esos dos campos —
un acoplamiento implícito entre "qué manda el cliente" y "qué defaults tiene el modelo del
servidor", no verificado por ningún tipo compartido.

---

## 8. Manejo de errores y estados degradados

### Patrón común (6 de 7 páginas — corrige una versión anterior de este documento)

```tsx
if (isPending) return <LoadingState label="..." />
if (isError)   return <ErrorState message={(error as Error).message} onRetry={refetch} />
```
Confirmado en `UsersListPage.tsx:39-40`, `UserDetailPage.tsx:33-34`,
`HistorialUsuariosPage.tsx:9-10`, `AlertsPage.tsx:30-31`, `ThresholdsConfigPage.tsx:36-37`,
`SystemHealthPage.tsx:10-11`. **`AuditoriaPage.tsx` también lo sigue** (`:62-63`) — una
versión anterior de este documento decía que era la única página que no lo usaba "porque no
consulta red", pero eso ya no describe el código: `AuditoriaPage` consulta
`GET /config/auditoria` vía `useQuery` y sigue el mismo patrón, más un tercer chequeo de
`postgres_ok` (`:64-71`) igual que `/historial`.

Dentro de `ThresholdsConfigPage.tsx`, las secciones de **acciones** (`:49-58`),
**reentrenamiento** (`:63-79`) y **notificaciones** (`:82-96`, nuevo) no siguen ese patrón:
usan un triaje ad-hoc `data ? <Form/> : <p>{isError ? mensaje : 'Cargando...'}</p>`, sin
`LoadingState` ni `ErrorState`, y **sin botón "Reintentar"** — a diferencia de la sección de
umbrales en la misma página, que sí usa el patrón común a nivel de página completa (el
`isPending`/`isError` de línea 36-37 es el de `useUmbrales`, no el de las otras tres
secciones).

### Tabla de fallas

| Falla | Comportamiento observado en código |
|---|---|
| Red caída / API no responde | `fetch` rechaza (`TypeError`) → TanStack Query reintenta por default, salvo `useUserScore` que corta en 2 intentos y no reintenta 404 (`useUserScore.ts:12-15`) → `ErrorState` con el mensaje crudo del `TypeError`. |
| HTTP no-`ok` | `ApiError(status, detail ?? statusText)` (`client.ts:23-26`), leyendo `detail` de FastAPI si el body es JSON parseable (`.catch(() => null)` en línea 24 cubre el caso de body no-JSON). |
| 401/403 en cualquier `GET` | Tratado como cualquier otro error: `ErrorState` genérico. No hay mensaje específico de autenticación en ninguna de las páginas de lectura. |
| 403 en los 4 `PUT /config/*` | **Único caso con manejo dedicado**: `guardedSave` en `ThresholdsConfigPage.tsx:23-34` intercepta específicamente `status === 403` y sustituye el mensaje por uno accionable sobre `VITE_SCORING_ADMIN_KEY`. No hay manejo específico para 401 (el comentario de líneas 19-22 explica por qué: `require_admin_key` nunca devuelve 401, solo 403 o pasa fail-open). |
| 404 en `GET /usuarios/{uid}/score` | `useUserScore.ts:13` corta el reintento, pero `UserDetailPage.tsx` no distingue este caso del resto de errores: se ve el mismo `ErrorState` genérico, sin mensaje tipo "usuario sin actividad". |
| `postgres_ok: false` (200 con degradación embebida) | Manejado explícitamente en `/historial` (`HistorialUsuariosPage.tsx:11-18`) **y** en `/auditoria` (`AuditoriaPage.tsx:64-71`, nuevo). En `/usuarios/:uid` el mismo tipo de falla se ignora en silencio (§4.2). |
| Fallo en `GET /usuarios/{uid}/eventos-recientes` (nuevo) | **Silencioso, indistinguible de "sin eventos".** `eventosRecientes.isError`/`.error` no se leen en ningún punto de `UserDetailPage.tsx`; la tabla muestra "Sin eventos registrados." tanto si no hay datos como si la query falló (`:133-138`). |
| Cambio de forma en la respuesta (`ZodError`) | No es `ApiError`; se muestra igual que cualquier otro error, con el volcado de issues de zod v4 como texto (§5). |
| Fallo al guardar cualquiera de los 4 formularios de configuración | Capturado dentro de cada formulario (`ThresholdsForm.tsx:49-52`, `AccionesForm.tsx:43-46`, `RetrainingPeriodForm.tsx:29-32`, `NotificacionesForm.tsx:29-32`, este último nuevo), mostrado en un bloque de error propio del formulario. |
| Validación cliente fallida antes de enviar | `ThresholdsForm`/`AccionesForm`: lista de mensajes de zod sin llegar a la API. `RetrainingPeriodForm`/`NotificacionesForm`: un único mensaje manual (comparación de rango / regex de email). |
| Fallo al borrar usuario (nuevo, demo-only) | `deleteUsuario.isError` se lee directamente y se muestra en un párrafo dedicado (`UserDetailPage.tsx:68-70`) — a diferencia de los formularios de config, acá sí se lee el estado de la mutación en vez de solo capturar el rechazo. |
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
| `sonner` | `^2.0.7` | **Nuevo, no documentado en una versión anterior de esta auditoría.** Toasts de la capa de notificaciones demo (`DemoToast.tsx`, `DemoNotificationsProvider.tsx` — ver §4.8). |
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

1. **(Resuelto, ver §6)** Una versión anterior de este hallazgo decía "`VITE_SCORING_API_KEY`
   está tipada y documentada, pero muerta; `VITE_SCORING_ADMIN_KEY` está viva, pero no tipada
   ni pasada por Docker/README". Eso ya no es cierto del lado de `vite-env.d.ts`/`.env.example`/
   `README.md` raíz — los tres documentan hoy la variable real. **Lo que sigue sin resolverse**:
   `docker_config/docker-compose.yml:46` sigue pasando la variable muerta y no la viva —
   siguiendo el compose tal como está, la escritura de configuración desde `/umbrales`
   fallaría con 403 contra un backend con `SCORING_ADMIN_KEY` configurada.

2. **`AdminKeyForm.tsx` y `useLogin.ts` ya tienen importador real — `LoginPage.tsx`. Resuelto.**
   Desde el commit `27ed13a` (2026-08-09, ver `docs/general/sesiones_17.md`), que revirtió la
   decisión de "desconectar, no borrar" documentada en
   `docs/frontend/login_admin_gate_historia.md` Parte 3/3 (ya obsoleta). `getDashboardRole`/
   `setDashboardRole` (`dashboardAuth.ts:32-38`) también dejaron de estar sin llamador vivo —
   los invoca `LoginPage.tsx` en el flujo de login. Re-verificado en esta sesión (2026-08-19):
   ya no es una inconsistencia.

3. **`/umbrales` sí tiene gate de acceso a nivel de ruta. Resuelto.** Desde el mismo commit,
   `ProtectedShell()` (`App.tsx:87-90`) redirige a `/login` antes de mostrar cualquier ruta
   protegida, incluida `/umbrales`, si no hay rol de sesión activo — el control vive un nivel
   arriba de `ThresholdsConfigPage.tsx` (que sigue sin chequeo propio, ya no hace falta). Esto
   ya no contradice lo que documentaban `docs/frontend/login_admin_gate_historia.md` Partes 1/3
   y 2/3 — esas partes volvieron a describir el estado vigente.
   Re-verificado en esta sesión (2026-08-19) leyendo `App.tsx` completo: gate activo.

4. **Postgres caído se maneja de forma inconsistente entre `/historial`/`/auditoria` y
   `/usuarios/:uid`.** Mismo dato (`postgres_ok`/ausencia de historial), tratamiento
   opuesto: error explícito en `/historial` (`HistorialUsuariosPage.tsx:11-18`) y en
   `/auditoria` (`AuditoriaPage.tsx:64-71`, nuevo), degradación silenciosa en
   `/usuarios/:uid` (`UserDetailPage.tsx:36`, §4.2 y §8).

5. **Triaje de carga/error inconsistente dentro de la misma página `/umbrales`.** La sección
   de umbrales usa el patrón `LoadingState`/`ErrorState` de todo el resto de la app (vía el
   `isPending`/`isError` de nivel de página, `ThresholdsConfigPage.tsx:36-37`); las secciones
   de acciones, reentrenamiento y notificaciones (nuevo), en la misma página, usan un triaje
   manual sin botón "Reintentar" (`ThresholdsConfigPage.tsx:49-58,63-79,82-96`).

6. **`accion_id` existe en la respuesta del backend (`schemas.py:33`) pero
   `EventoScoreOutSchema` sigue sin declararlo** (`schemas.ts:12-19`) — se descarta en el
   `parse` para `GET /usuarios/{uid}/score`. **Corrige una versión anterior de este hallazgo**,
   que afirmaba que el dashboard no tenía forma de mostrar `accion_id` en ninguna vista: eso
   ya no es cierto. `EventoRecienteItemSchema` (`schemas.ts:60-67`, nuevo) sí lo incluye, y la
   tabla "Eventos recientes" de `UserDetailPage.tsx` (RF-09, nuevo, ver §4.2) lo muestra por
   fila. Sigue siendo cierto para `UserScoreCard` y para el listado (`/`, `/alertas`), que
   solo muestran `accion_sugerida`.

7. **`RetrainingPeriodForm` y `NotificacionesForm` (nuevo) son los dos formularios sin
   validación zod** — comparación manual de rango y regex de email, respectivamente (§7).
   Nada impide que el duplicado de constantes de `RetrainingPeriodForm` se desincronice
   silenciosamente si cambia `config_store.py` sin tocar `schemas.ts:139-140`.

8. **Sin `ErrorBoundary` en ningún punto del árbol** (§8) — cualquier excepción de render dejaría
   la pantalla en blanco sin fallback.

9. **Sin ruta catch-all** (`App.tsx:74-81`) — una URL desconocida no muestra ningún 404 propio.

10. **`ErrorState.onRetry` tiene un tipo que no coincide con cómo se usa en runtime**
    (`ErrorState.tsx:3,12`, detalle en §8).

11. **`UsuarioResumen`, `UsuarioHistorialItem` y `HistorialScoreItem` (tipos exportados desde
    `types/index.ts`) no tienen ningún importador fuera de la propia inferencia
    interna de zod** — confirmado por grep, no se usan como anotación de tipo explícita en
    ningún componente/página/hook.

12. **`GET /usuarios/{uid}/eventos-recientes` falla en silencio, indistinguible de "sin
    eventos" (nuevo).** `eventosRecientes.isError`/`.error` nunca se leen en
    `UserDetailPage.tsx` (`:133-138`) — mismo patrón de fondo que el hallazgo 4, pero sin
    ningún manejo, ni siquiera el degradado silencioso con log: directamente no se distingue.

13. **`DELETE /usuarios/{uid}` es alcanzable desde la UI, marcado demo/dev-only (nuevo).**
    Botón "Borrar usuario (demo)" en `UserDetailPage.tsx`, comentado explícitamente como "a
    sacar antes de producto final" en 4 puntos distintos del código (`client.ts`,
    `api/usuarios.ts`, `hooks/useDeleteUsuario.ts`, `UserDetailPage.tsx`). No es una
    inconsistencia en sí, pero es una superficie de escritura nueva que las versiones
    anteriores de esta auditoría no cubrían — actualiza el §1/§5.

14. **`frontend/README.md` sigue siendo la plantilla intacta de Vite** (verificado leyendo el
    archivo completo, 32 líneas): habla de React Compiler y `oxlint-tsgolint`, no menciona el
    dashboard UEBA ni sus variables de entorno. Sin cambios respecto de la versión anterior de
    esta auditoría.

15. **`tsconfig.app.json` no activa `"strict": true`** (verificado leyendo el archivo
    completo) — tiene `noUnusedLocals`, `noUnusedParameters` y
    `noFallthroughCasesInSwitch` activados, pero no el modo estricto completo de TypeScript.

16. **`frontend/dist/` no se reverificó en esta sesión** — la observación de una versión
    anterior de esta auditoría (existe en el filesystem de esa sesión, gitignored, no
    trackeado) depende del entorno local de quien la corrió, no del repositorio; no hay
    evidencia de que sea parte del código fuente commiteado.

---

## 11. Comparación contra la documentación existente en `docs/frontend/`

### `arquitectura_frontend.md` — actualizada en el mismo pase que este documento

Una versión anterior de esta sección comparaba esta auditoría contra una versión de
`arquitectura_frontend.md` que estaba desactualizada (536 líneas, sin `/alertas`/`/auditoria`,
"2 escrituras" en vez de 3). Esa comparación quedó obsoleta por partida doble: primero porque
`arquitectura_frontend.md` se actualizó en una sesión posterior (2026-08-04) para agregar esas
rutas y llegar a "tres" superficies de escritura, y ahora porque **ambos documentos se
revisaron en la misma sesión de auditoría de `docs/frontend/`** que generó esta versión
(2026-08-08), incorporando la 4ta superficie de escritura (notificaciones), RF-09, el borrado
de usuario demo-only y la capa de notificaciones demo en los dos a la vez. A partir de esta
sesión, ambos documentos describen el mismo estado del código — las diferencias que quedan
son de **formato y profundidad**, no de contenido:

| Aspecto | `arquitectura_frontend.md` | Este documento |
|---|---|---|
| Estructura | Tablas de inventario por carpeta + flujo numerado + lista de "Observaciones" acumulativa | Narrativo por feature, con tabla de contrato API dedicada (§5) y comparación explícita contra el resto de `docs/frontend/` (esta sección) |
| Auth (`/umbrales` con gate, activo desde `sesiones_17.md`) | Sección `3.0.1` dedicada, agregada recién en esta sesión — antes no tenía ninguna sección de autenticación propia | §6 completo, ya la tenía en detalle desde la versión original de esta auditoría |
| Convención de citas | `archivo.tsx:línea` | Igual |

No se detectó ninguna afirmación sustantiva contradictoria entre ambos tras esta sesión.

### `frontend_key_auditoria_alertas.md` — descripción de diseño superada por una sesión posterior

Ese documento describe un `ThresholdsConfigPage` con gate embebido en la propia página
(`unlocked`, `AdminKeyForm`) — es el estado *anterior* a la reversión que documenta
`docs/frontend/login_admin_gate_historia.md` Parte 3/3 (sesión posterior, mismo día). Ese
diseño puntual (gate dentro de `ThresholdsConfigPage.tsx`) sigue sin existir en el código: el
gate que hay hoy (desde `sesiones_17.md`, 2026-08-09) vive un nivel arriba, en `ProtectedShell`
sobre el router (`App.tsx:87-90`), no dentro de la página — mismo objetivo (exigir login),
mecanismo distinto al que describía este documento. Las otras dos features que describe (key
fuera del bundle vía `sessionStorage`, auditoría client-side, vista de alertas) sí siguen
vigentes tal como las describe.

### `docs/frontend/login_admin_gate_historia.md` — Partes 1/3 y 2/3

Describen la implementación y verificación manual (vía `curl`, no navegador) del login
usuario/contraseña con gate + modo solo lectura por rol. Ese mecanismo backend (`POST
/auth/login`, `authenticate()` en `auth.py:62-80`, tiers `require_api_key`/`require_admin_key`
sin cambios) sigue existiendo, y desde `sesiones_17.md` (2026-08-09) el frontend **vuelve a
tener login conectado** — aunque no exactamente como describen estas dos partes: el gate hoy
vive en `ProtectedShell` sobre el router (`App.tsx:87-90`), no como `unlocked`/modo solo-lectura
dentro de `ThresholdsConfigPage.tsx`. La Parte 3/3 (reversión) describe correctamente el estado
intermedio entre estas dos partes y la reconexión actual, pero ya no describe el estado final.
Los cambios de frontend
que describen (`readOnly` en `ThresholdsForm`/`AccionesForm`/`RetrainingPeriodForm`/
`ThresholdRangeEditor`) siguen presentes en el código como props aceptadas
(`ThresholdsForm.tsx:9`, `AccionesForm.tsx:8`, `RetrainingPeriodForm.tsx:7`,
`ThresholdRangeEditor.tsx:7`) — y **`NotificacionesForm.tsx:9` (nuevo) también acepta
`readOnly`**, siguiendo el mismo patrón — pero **ningún padre las pasa hoy**:
`ThresholdsConfigPage.tsx` no pasa `readOnly` en ninguna de las 4 invocaciones. Son props
"muertas en la práctica", vivas en la firma, y la nueva confirma que el patrón se sigue
copiando por convención aunque no se use.

### `docs/frontend/login_admin_gate_historia.md` — Parte 3/3

**Ya no describe el estado vigente** — desde `sesiones_17.md` (2026-08-09) el login volvió a
conectarse, revirtiendo lo que documenta esta Parte 3/3. Las afirmaciones puntuales sobre qué
se eliminó de `ThresholdsConfigPage.tsx` y qué quedó intacto en `AdminKeyForm.tsx`/`useLogin.ts`
en su momento coincidían con el código de entonces, pero `AdminKeyForm.tsx`/`useLogin.ts` ya
no están sin importador — `LoginPage.tsx` los consume. La única adición de esta auditoría que
sigue vigente es la consecuencia concreta no mencionada ahí: que
`docker-compose.yml` y `README.md` raíz quedaron desalineados con ese cambio de env var (§6,
§10.1) — esa parte se enfoca en el frontend y no llega a auditar Docker/README raíz.

(Nota: los tres documentos de sesión que este §11 discutía por separado —
`login_admin_tier_fix.md`, `verificacion_login_y_fix_403_readonly.md`,
`umbrales_login_gate_reversion.md` — se fusionaron el 2026-08-07 en
`docs/frontend/login_admin_gate_historia.md`; las referencias de arriba ya apuntan al doc
fusionado, ver `docs/general/sesiones_8.md`.)

### No verificado en este entorno

- No se corrió `npm run dev`, `npm run build` ni `npm run lint` en ninguna sesión de esta
  auditoría — toda conclusión de compilación es deducida leyendo el código, no confirmada
  ejecutando el compilador.
- No se levantó la API (`api/app/scoring/main.py`) ni Redis/Postgres reales, así que ningún
  flujo de red — polling, CORS, respuestas reales de los endpoints, comportamiento real de
  `require_api_key`/`require_admin_key` en fail-open, envío efectivo de email vía
  `notificar_admin` — se ejecutó de punta a punta en esta sesión. Todo lo afirmado sobre el
  comportamiento del backend viene de leer `api/app/scoring/routes.py` (confirmado con grep
  de todos los decoradores `@router.*` en esta sesión de actualización), no de observarlo
  corriendo.
- No se inspeccionó `frontend/public/` en esta sesión (favicon, `icons.svg`) — la observación
  sobre `icons.svg` muerto no fue reverificada de nuevo acá.
- El contenido de `frontend/.env` local (gitignored) no se leyó — no es necesario para esta
  auditoría y podría contener una key real de desarrollo. Su existencia y coherencia con el
  `SCORING_ADMIN_KEY` del backend para la demo del 18/08 está confirmada en
  [docs/general/sesiones_8.md](../general/sesiones_8.md) (no releído en detalle acá, solo
  citado).
- No se confirmó si el backend aplica una validación de formato de email propia para
  `email_admin` en `config_store.py`, más allá de que `NotificacionesConfigSchema` (frontend)
  solo exige `string | null` (§7).

## Changelog

**2026-08-08** — Re-verificación completa contra `frontend/src/*` tal como está hoy (sesión de
auditoría de `docs/frontend/`). La versión anterior de este documento (2026-08-02/03) quedó
desactualizada por una ronda grande de features posteriores: 4ta superficie de escritura
(`notificaciones`, §1/§4.5/§7), consumo de `GET /usuarios/{uid}/eventos-recientes` con tabla
propia en `UserDetailPage` que expone `accion_id` (§4.2/§5/§10.6/§10.12 — corrige la
afirmación anterior de que el dashboard "no expone `accion_id` en ninguna vista`), borrado de
usuario demo-only vía `DELETE /usuarios/{uid}` (§4.2/§5/§10.13), y una capa entera de
"notificaciones demo" sin documentar (`sonner`, toasts, notificación de escritorio, pulso de
fila, panel de actividad reciente — §4.8, §2, §9). Se resolvió el hallazgo original de §6/§10.1
sobre `vite-env.d.ts` no tipar `VITE_SCORING_ADMIN_KEY`: hoy sí la tipa, y ya no declara
`VITE_SCORING_API_KEY` — la parte del hallazgo sobre Docker/README sigue vigente solo para
`docker-compose.yml`, ya no para `README.md` raíz. Se corrigió una afirmación stale de §8 sobre
`AuditoriaPage` ("única página que no consulta red") — sí consulta, y sigue el mismo patrón de
`LoadingState`/`ErrorState`/`postgres_ok` que `/historial`. Se re-verificó explícitamente que,
en ese momento, `/umbrales` seguía sin gate de login (§6) — era el hallazgo de mayor valor
confirmado en ese pase. Se re-verificaron todas las citas archivo:línea tocadas por este pase
leyendo el código actual — no se asumió ningún número de línea preexistente.
`arquitectura_frontend.md` se actualizó en la misma sesión (ver §11).

**Actualización 2026-08-19**: §6 y §11 fueron reescritos — el login se reconectó vía commit
`27ed13a` (2026-08-09, ver `docs/general/sesiones_17.md`), un gate a nivel de `ProtectedShell`
en `App.tsx` reemplazó el mecanismo que describían las Partes 1/3-2/3 de
`login_admin_gate_historia.md`. Ver §6 para el estado actual.

**2026-08-03** — Corregida la sección de `AuditoriaPage`: ya no describe el registro de
auditoría como `sessionStorage`-only "pendiente de implementación real" (desactualizado
tras el fix documentado en `docs/api/hallazgos_api_1.md` §3). Ahora
persiste vía `POST/GET /config/auditoria`, con el caveat real de que la verificación
end-to-end contra Postgres sigue bloqueada por `SUPABASE_DB_URL`.
