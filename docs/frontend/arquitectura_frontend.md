# Arquitectura actual — `frontend/` (dashboard)

Relevamiento del código tal como está hoy. Documento de análisis, no documentación oficial
del proyecto. Para el historial de cambios por ronda de trabajo, ver
[ronda2_agente_cambios.md](../agente/ronda2_agente_cambios.md).

Stack: React 19 + TypeScript + Vite 8 + Tailwind 4, con TanStack Query v5, React Router v7,
zod v4, recharts v3, lucide-react y sonner v2 (toasts de la capa de notificaciones demo, ver
§3.9). Sin tests.

**Precondición (resuelta):** `frontend/src/lib/queryConfig.ts` no existía ni en disco ni en el
historial de git. Causa raíz: `.gitignore` tenía una regla `lib/` sin anclar (boilerplate de
entorno virtual Python) que ignoraba cualquier carpeta llamada `lib` en el repo, incluida
`frontend/src/lib/` — nada ahí podía commitearse nunca. Se quitó esa regla y se creó el
archivo con `export const POLL_INTERVAL_MS = 7000`. `npm run build` y `npm run dev` compilan.
Ver §8.

---

## 1. Propósito y responsabilidad

Es la **capa de visualización y configuración**: consume por HTTP los endpoints de lectura
de la API de scoring y los muestra (listado de usuarios con su nivel de riesgo y acción
sugerida, vista dedicada de alertas en `/alertas`, detalle por usuario con gráfico de
evolución, explicación XAI y tabla de eventos recientes (RF-09), listado de usuarios con
historial en Postgres, historial de cambios de política en `/auditoria`, estado de salud del
sistema), y expone **cuatro** superficies de escritura, todas en `/umbrales`: edición de
umbrales de nivel, edición del mapeo nivel→acción (`AccionesForm`), edición de la
periodicidad de reentrenamiento, y edición del email de admin para `accion_id="notificar_admin"`
(`NotificacionesForm`, ver §2/§3). Actualizado en esta sesión — el doc anterior contaba tres
(faltaba notificaciones, agregado en la sesión de
[docs/general/sesiones_1-10.md](../general/sesiones_1-10.md)).

**Qué NO hace (límites explícitos frente a las otras carpetas):**

- **No calcula nada.** No hay lógica de scoring, ni decaimiento, ni combinación de modelos.
  Todo lo que muestra viene ya resuelto por la API.
- **No dispara `POST /eventos` ni `POST /usuarios/{uid}/reset`** (ambos tier admin; el reset
  se sigue haciendo por `curl` según README/DEMO). **Sí llama a `DELETE /usuarios/{uid}`**
  desde un botón "Borrar usuario (demo)" en `UserDetailPage.tsx` — a diferencia de los otros
  dos, este no es una decisión de negocio sino una herramienta de limpieza de datos de
  prueba, marcada explícitamente `DEMO/DEV-ONLY` en el propio código
  (`client.ts:30-32`, `api/usuarios.ts:10-12`, `hooks/useDeleteUsuario.ts:1-3`) y pensada para
  sacarse antes de un producto final. Ver §3.
- **No dispara ni observa enforcement real.** No sabe que existe `agent/`. La influencia
  indirecta sobre el endpoint es cambiar los umbrales o el mapeo nivel→acción, que a su vez
  cambian qué decide la API y por lo tanto qué hace el agente. La capa de "notificaciones
  demo" (toasts, notificación de escritorio, pulso de fila — ver §3) tampoco observa nada del
  host: solo reacciona a los cambios que ya llegan por polling de `GET /usuarios`.
- **No persiste estado propio del lado servidor.** Lo que guarda vive en el navegador:
  preferencia de tema y acuse de alertas en `localStorage`/`sessionStorage`, caché en memoria
  de TanStack Query. El registro de auditoría (RF-17) sí es servidor, pero vía la API
  (`POST/GET /config/auditoria`), nunca escrito directo por el frontend a Redis/Postgres.
- **No tiene backend propio.** El servidor de Vite sirve estáticos; no hay proxy ni BFF: las
  llamadas van directo cross-origin a `VITE_API_URL`.

---

## 2. Inventario de archivos

Excluidos: `node_modules/`, `dist/` (ya no existe, ver §8), `frontend/README.md` (ver §8).

### Arranque y configuración

| Archivo | Qué hace |
|---|---|
| `frontend/index.html` | Shell HTML, título "UEBA Dashboard", monta `/src/main.tsx`. |
| `frontend/vite.config.ts` | 7 líneas. Solo los plugins `react()` y `tailwindcss()`. **Sin proxy, sin config de server, sin alias de paths.** |
| `frontend/src/main.tsx` | `createRoot(...).render(<StrictMode><App/></StrictMode>)`. |
| `frontend/src/App.tsx` | `QueryClient` a nivel de módulo (`App.tsx:17`, sin opciones por defecto), `Navbar` (`App.tsx:26-65`, 6 `NavLink` + `NotificationPermissionButton` + `ThemeToggle`), y `App` (`App.tsx:67-92`) que envuelve todo en `DemoNotificationsProvider` y monta `<Toaster>` de sonner condicionado a `DEMO_TOASTS_ENABLED` (`App.tsx:70,86-88`). `BrowserRouter` + 7 rutas (`App.tsx:74-82`). Sin ruta catch-all `*`. |
| `frontend/src/index.css` | Import de fuentes, `@import "tailwindcss"`, tokens de diseño como custom properties para tema oscuro (`:root`) y claro (`:root[data-theme='light']`), y mapeo a `@theme` de Tailwind. |
| `frontend/src/lib/queryConfig.ts` | Existe (`:1`, ver precondición al inicio del documento — la causa raíz ya se resolvió). Una sola línea: `export const POLL_INTERVAL_MS = 2000` (bajado de 7000 el 2026-08-17, ver `docs/general/sesiones_34.md`), importado por 6 hooks con polling. |
| `frontend/src/vite-env.d.ts` | Tipa `VITE_API_URL` (obligatoria) y `VITE_SCORING_ADMIN_KEY` (opcional, `:5`). Ya **no** declara `VITE_SCORING_API_KEY` — esa variable fue retirada del todo del código y de esta interfaz (ver §4/§8). |
| `frontend/.env.example` | Plantilla de las 2 env vars de Vite reales (`VITE_API_URL`, `VITE_SCORING_ADMIN_KEY`) + comentario de 8 líneas explicando que el login está desconectado y que la key admin viaja horneada en el bundle, solo aceptable en dev local. |
| `frontend/.oxlintrc.json` | Config de oxlint — plantilla de Vite sin modificar (2 reglas: `react/rules-of-hooks`, `react/only-export-components`). |
| `frontend/tsconfig.json` / `tsconfig.app.json` / `tsconfig.node.json` | Config de TypeScript. `tsconfig.app.json` **no activa `strict`**. |
| `frontend/public/favicon.svg` | Ícono del sitio, referenciado en `index.html`. |
| `frontend/public/icons.svg` | Código muerto: sprite de íconos sociales (Bluesky) de la plantilla de Vite, sin referencias en `src/` (ver §8). |

### Capa de API — `src/api/` (una función por endpoint, todas validadas con zod)

| Archivo | Qué hace |
|---|---|
| `client.ts` | `ApiError` (`:6-13`), `request<T>()` (`:15-28`): `fetch` + `schema.parse`. Ya **no** es una única función con key condicional: hoy son 5 helpers separados — `get()` (`:48-53`, nunca manda `X-API-Key`), `put()` (`:57-64`, key dinámica vía `getDashboardKey()` en cada llamada), `post()` (`:67-72`, sin key, para `/auth/login`), `postWithKey()` (`:76-83`, key + POST, para `/config/auditoria`) y `del()` (`:33-43`, marcado **DEMO/DEV-ONLY** en un comentario de 3 líneas, para `DELETE /usuarios/{uid}`). Todos salvo `post()` pasan por `getDashboardKey()` de `dashboardAuth.ts` (ver §3.0.1). |
| `health.ts` | `getHealth()` → `GET /health`. |
| `scoring.ts` | `getUserScore(uid)` → `GET /usuarios/{uid}/score`. |
| `historial.ts` | `getUserHistorial(uid)` → `GET /usuarios/{uid}/historial`. |
| `usuarios.ts` | `getUsuarios({limit, offset})` → `GET /usuarios?limit&offset` (`:5-8`). **Nuevo en esta sesión**: `deleteUsuario(uid)` (`:13-15`) → `DELETE /usuarios/{uid}` vía `del()`, comentado como DEMO/DEV-ONLY, "sacar junto con el resto de esta feature antes de producto final". |
| `usuariosHistorial.ts` | `getUsuariosHistorial()` → `GET /usuarios/historial`. |
| `umbrales.ts` | `getUmbrales()` y `putUmbrales(config)` → `GET`/`PUT /config/umbrales`. |
| `acciones.ts` | `getAcciones()` y `putAcciones(config)` → `GET`/`PUT /config/acciones`, calco exacto de `umbrales.ts`. |
| `reentrenamiento.ts` | `getReentrenamiento()` (`:5`) y `putReentrenamiento(periodoDias)` (`:9`) → `GET`/`PUT /config/reentrenamiento`. `putReentrenamiento` manda **solo** `{periodo_dias}`, un body parcial respecto del schema de respuesta (ver §8). |
| `notificaciones.ts` | **No documentado hasta esta sesión.** `getNotificaciones()`/`putNotificaciones(config)` (`:5-11`) → `GET`/`PUT /config/notificaciones`, para `email_admin` de `accion_id="notificar_admin"` (ver `docs/general/sesiones_5.md`). Calco del mismo patrón que `umbrales.ts`/`acciones.ts`. |
| `auditoria.ts` | **No documentado hasta esta sesión.** `getAuditoria()` → `GET /config/auditoria`; `postAuditoria(entry)` (`:9-11`) → `POST /config/auditoria` vía `postWithKey`. |
| `auth.ts` | **No documentado hasta esta sesión.** `login(username, password)` (`:5-7`) → `POST /auth/login` sin `X-API-Key`. Único consumidor: `useLogin.ts`, que a su vez no tiene ningún consumidor vivo (ver §3). |
| `eventosRecientes.ts` | **No documentado hasta esta sesión.** `getUserEventosRecientes(uid)` (`:5-7`) → `GET /usuarios/{uid}/eventos-recientes` (RF-09). Sí se consume — ver §3, `UserDetailPage.tsx`. |

### Hooks — `src/hooks/` (todos TanStack Query)

| Archivo | Qué hace |
|---|---|
| `useHealth.ts` | `useQuery(['health'])`, polling 2 s. |
| `useUsersList.ts` | `useQuery(['usuarios', params])`, polling 2 s. |
| `useUserScore.ts` | `useQuery(['userScore', uid])`, polling 2 s, con `retry` custom: **no reintenta ante 404** y corta en 2 intentos (`useUserScore.ts:12-15`). |
| `useUserHistorial.ts` | `useQuery(['userHistorial', uid])`, polling 2 s. |
| `useUsuariosHistorial.ts` | `useQuery(['usuariosHistorial'])`, polling 2 s. |
| `useUserEventosRecientes.ts` | **No documentado hasta esta sesión.** `useQuery(['userEventosRecientes', uid])` (`:5-12`), polling 2 s (`refetchInterval`/`staleTime` = `POLL_INTERVAL_MS`). |
| `useUmbrales.ts` | `useQuery(['umbrales'])` **sin polling** + `useMutation` que en `onSuccess` escribe la respuesta en la caché **y** llama `recordAuditEntry('umbrales', previous, data)` (`useUmbrales.ts:10-14`, nuevo respecto de la versión anterior de este doc — antes no auditaba). Devuelve `{ ...query, save }`. |
| `useAcciones.ts` | Calco exacto de `useUmbrales.ts` para `['acciones']`, mismo `recordAuditEntry`. Devuelve `{ ...query, save }`. |
| `useReentrenamiento.ts` | Calco exacto de `useUmbrales.ts` para `['reentrenamiento']`: sin polling, `useMutation` con `setQueryData` + `recordAuditEntry` en `onSuccess`. Devuelve `{ ...query, save }`. |
| `useNotificaciones.ts` | **No documentado hasta esta sesión.** Calco exacto del mismo patrón (`useNotificaciones.ts:5-17`) para `['notificaciones']`. |
| `useLogin.ts` | **No documentado hasta esta sesión.** `useMutation` puro sobre `login()` (`:4-9`). Sin ningún importador en el árbol actual (ver §3/§6). |
| `useDeleteUsuario.ts` | **No documentado hasta esta sesión.** Comentado DEMO/DEV-ONLY. `useMutation` sobre `deleteUsuario(uid)`; `onSuccess` invalida `['usuarios']` (`:9-14`). Único consumidor: el botón "Borrar usuario (demo)" de `UserDetailPage.tsx`. |
| `useDemoEvents.ts` | **No documentado hasta esta sesión.** Exporta `useDemoEvents()` (lee `DemoEventsContext`, solo lectura) y `useRowPulse()` (`:25-36`, devuelve una función `(uid, nivel) => clase CSS` para el pulso de fila). Ver §3 "Capa de notificaciones demo". |

### Páginas — `src/pages/`

| Archivo | Qué hace |
|---|---|
| `UsersListPage.tsx` | Vista principal (`/`). Tabla de uids con nivel, **columna "Acción"** (`accion_sugerida`, `UsersListPage.tsx:70,89`, agregada en la sesión de `docs/frontend/columna_accion_alertas_20260803.md`), cobertura y última actividad; filtro por nivel y ordenamiento, ambos del lado del cliente (`UsersListPage.tsx:29-37`). Monta `RecentActivityPanel` (`:62`) y usa `useRowPulse()` (`:27`) para resaltar filas recién actualizadas — ver "Capa de notificaciones demo" en §3. |
| `UserDetailPage.tsx` | Detalle de un uid (`/usuarios/:uid`): tarjeta de score + explicación XAI + gráfico de evolución + **tabla "Eventos recientes"** (nuevo, RF-09, `:94-143`, hasta 20 eventos vía `useUserEventosRecientes`, muestra `accion_id` por evento) + botón **"Borrar usuario (demo)"** (nuevo, DEMO/DEV-ONLY, `:26-31,56-65`, llama `DELETE /usuarios/{uid}` y navega a `/` al confirmar). |
| `HistorialUsuariosPage.tsx` | Pestaña "Con historial" (`/historial`): uids con historial cerrado en Postgres. |
| `AlertsPage.tsx` | Vista de alertas (`/alertas`), tabla similar a `UsersListPage` con columna "Acción" (`AlertsPage.tsx:53,79-81`), consume el mismo `GET /usuarios` que `/` (no hay endpoint de alertas dedicado). También monta `RecentActivityPanel` y usa `useRowPulse`. |
| `ThresholdsConfigPage.tsx` | Configuración (`/umbrales`, 101 líneas). Envuelve **cuatro** secciones independientes: `ThresholdsForm` (umbrales, con `LoadingState`/`ErrorState` a nivel de página), `AccionesForm`, `RetrainingPeriodForm` y `NotificacionesForm` (nuevo) — las tres últimas comparten el mismo triaje manual `data ? <Form/> : <p>...</p>` (`:49-58`, `:63-79`, `:84-95`), distinto al del resto de la página (ver §7). `guardedSave` (`:23-34`) intercepta `ApiError` con `status === 403` en las 4 mutaciones y lo traduce a un mensaje accionable sobre `VITE_SCORING_ADMIN_KEY`. Sin ningún gate de login — ver §3 "Autenticación". |
| `AuditoriaPage.tsx` | Historial de cambios de política (`/auditoria`, RF-17), consume `GET /config/auditoria` vía `auditoria.ts`. También verifica `postgres_ok` y muestra `ErrorState` si es `false` (`:64-71`), igual que `/historial`. |
| `SystemHealthPage.tsx` | Estado del sistema (`/salud`): status global, artefactos, Redis, Postgres (`redis_modo`/`postgres_configurado` opcionales del schema, `:39-62`). |

### Componentes — `src/components/`

| Archivo | Qué hace |
|---|---|
| `RiskBadge.tsx` | Pastilla de nivel con estilo, etiqueta e ícono; `null` → "Sin datos" (`RiskBadge.tsx:27-28`). |
| `CoverageBadge.tsx` | Pastilla de cobertura completa/parcial/sin_score. |
| `UserScoreCard.tsx` | Tarjeta con el score numérico grande, badges y `accion_sugerida` (texto libre, no `accion_id`), más un bloque XAI "Por qué: …" cuando `explicacion` no está vacía (`UserScoreCard.tsx:14-21`, `:46-50`). |
| `RiskTimeline.tsx` | `LineChart` de recharts, eje Y fijo en `[0, 100]` (`RiskTimeline.tsx:12`), colores por CSS custom properties. |
| `ThresholdsForm.tsx` | Estado local + validación zod previa + submit (`ThresholdsForm.tsx:36-53`); `handleRangeChange` propaga los límites a los niveles vecinos para mantener contigüidad (`ThresholdsForm.tsx:17-34`). Acepta `readOnly` (`:9`) pero ningún padre lo pasa hoy. |
| `AccionesForm.tsx` | 4 `<select>` (uno por nivel de `NIVEL_ORDEN`), opciones = `ACCION_ID_VALUES` — **6 valores**, no 4: `alertar`, `terminar_procesos`, `denegar_carpeta`, `terminar_y_denegar`, `suspender_proceso`, `notificar_admin` (`AccionesForm.tsx:11-18`, los dos últimos agregados en `docs/general/sesiones_5.md`). Mismo esqueleto de estado/status/errores que `ThresholdsForm`, sin lógica de contigüidad. Validación con `AccionesConfigSchema.safeParse`. |
| `NotificacionesForm.tsx` | **No documentado hasta esta sesión.** Único campo `email_admin` (`:12-49`), validado con una regex simple de email (`:4`, no zod — segundo formulario del proyecto, después de `RetrainingPeriodForm`, que no usa `safeParse`). Guarda vía `PUT /config/notificaciones`. |
| `ThresholdRangeEditor.tsx` | Una fila de rango `[low, high)`, con `lowDisabled` para `bajo`. |
| `RetrainingPeriodForm.tsx` | Input numérico + validación de rango **manual** (`:16-22`, sin zod) + estados idle/saving/success/error. |
| `AdminKeyForm.tsx` | Formulario usuario/contraseña (63 líneas) para `POST /auth/login`. Importado por `LoginPage.tsx` — conectado desde el commit `27ed13a` (2026-08-09, ver §3.0.1 y `docs/general/sesiones_17.md`). |
| `RecentActivityPanel.tsx` | **No documentado hasta esta sesión.** Lista los últimos eventos detectados por el polling (`DemoNotificationsProvider`, vía `useDemoEvents()`), más nuevo primero; se oculta si no hay eventos o si `DEMO_ACTIVITY_PANEL_ENABLED` es `false`. No consulta la API directamente — es puramente derivado de lo que ya trae `GET /usuarios`. Montado en `UsersListPage` y `AlertsPage`. |
| `DemoNotificationsProvider.tsx` / `DemoToast.tsx` / `NotificationPermissionButton.tsx` | **No documentados hasta esta sesión.** Ver "Capa de notificaciones demo" en §3. |
| `LoadingState.tsx` | Spinner + etiqueta. |
| `ErrorState.tsx` | Mensaje de error + botón "Reintentar". |
| `HealthArtifactList.tsx` | Lista OK/FALLA a partir del dict `detalle` de `/health`. |
| `ThemeToggle.tsx` | Alterna tema; persiste en `localStorage` bajo la clave `ueba-theme`, default oscuro (`ThemeToggle.tsx:5-10`). |

### `src/lib/` — utilidades sin JSX

**No existía una tabla dedicada en la versión anterior de este documento** (solo se mencionaba
`queryConfig.ts` en "Arranque"); son 7 archivos:

| Archivo | Qué hace |
|---|---|
| `queryConfig.ts` | `export const POLL_INTERVAL_MS = 2000` (`:1`). |
| `dashboardAuth.ts` | Resuelve la key admin para las 4 escrituras de `PUT /config/*` y para `DELETE /usuarios/{uid}` (ver §3.0.1 para el detalle completo del mecanismo). `getDashboardKey()` (`:15-17`): `sessionStorage['ueba-dashboard-key']` con fallback a `VITE_SCORING_ADMIN_KEY`. También expone `setDashboardKey`/`clearDashboardKey`/`hasDashboardKey`/`getDashboardRole`/`setDashboardRole` (`:19-38`), todas sin ningún llamador vivo salvo `getDashboardKey`. |
| `auditLog.ts` | `recordAuditEntry(form, before, after)` (`:30-39`): llama `POST /config/auditoria` (best-effort, `.catch` que solo loguea) desde el `onSuccess` de los 4 hooks de config. `actorId()` (`:18-21`) hashea la key admin con FNV-1a (`shortHash`, `:9-16`) para no guardar el secreto en claro en el log. |
| `alertAck.ts` | Set de uids "reconocidos" en `/alertas`, persistido en `sessionStorage['ueba-alert-ack']` (`:1,12-20`). |
| `demoNotifications.ts` | Flags y constantes de la capa de notificaciones demo (ver §3): `DEMO_TOASTS_ENABLED`, `DEMO_DESKTOP_NOTIFICATIONS_ENABLED`, `DEMO_ROW_PULSE_ENABLED`, `DEMO_ACTIVITY_PANEL_ENABLED` (todas `true` hoy), `SCORE_DELTA_MIN=5`, `TOAST_MS=4500`, `TOAST_ENFORCEMENT_MS=7500`, `MAX_VISIBLE_TOASTS=4`, `MAX_TOASTS_POR_TICK=4`, `PULSE_MS=1800`, `MAX_EVENTOS_RECIENTES=10`, `ACCIONES_FUERTES=['terminar_procesos','terminar_y_denegar']`. |
| `demoEventsContext.ts` | `DemoEventsContext` (`:15-18`), default vacío intencional: sin `DemoNotificationsProvider` en el árbol, los consumidores no rompen. |
| `riskDiff.ts` | Diff puro (sin React) entre dos fotos de `GET /usuarios`: `diffUsuarios(prev, items)` (`:69-115`) decide qué cambios ameritan aviso (uid nuevo en nivel medio/alto/crítico, cambio de `nivel_sugerido`, o salto de score ≥5 en un nivel ya "ruidoso") y arma los textos compartidos por el toast y la notificación de escritorio (`tituloEvento`/`cuerpoEvento`, `:144-161`). |
| `desktopNotify.ts` | Wrapper sobre `window.Notification`, siempre en `try/catch`: no-op silencioso si falta soporte, flag o permiso (`:46-65`). |

### Tipos — `src/types/`

| Archivo | Qué hace |
|---|---|
| `schemas.ts` | Todos los schemas zod (182 líneas): `FeatureContribucionSchema` (`:6-10`), `EventoScoreOutSchema` (`:12-19`, **no** incluye `accion_id`, solo `accion_sugerida` — ver §8), `EventoRecienteItemSchema`/`EventosRecientesOutSchema` (`:60-72`, nuevo, **sí** incluye `accion_id`), `NIVEL_ORDEN` (`:76`), `UmbralesConfigWithRulesSchema` (`:88-113`, replica `_validate_umbrales` del backend), `ACCION_ID_VALUES` con **6** valores (`:115-122`), `ReentrenamientoConfigSchema` + constantes min/max (`:133-140`), `NotificacionesConfigSchema` (`:142-144`, nuevo), `HealthStatusSchema` (`:146-154`), `AuditFormSchema`/`AuditoriaEntryInSchema`/`AuditoriaEntryOutSchema`/`AuditoriaListOutSchema` (`:156-176`, nuevos) y `LoginOutSchema` (`:178-181`, nuevo). |
| `index.ts` | Reexporta los tipos vía `z.infer<>` (incluidos `EventoRecienteItem`, `EventosRecientesOut`, `NotificacionesConfig`, `LoginOut`, `AuditoriaEntryIn/Out`, `AuditoriaListOut`, todos nuevos) + dos uniones escritas a mano: `Nivel` (incluye `null`) y `Cobertura` (`index.ts:24-25`). |

---

## 3. Flujo de ejecución principal

### 3.0 Arranque

- Dev: `npm run dev` → `vite` (puerto 5173). **Sin proxy**, así que las llamadas van
  cross-origin a `VITE_API_URL` y dependen de que la API mande headers CORS
  (`SCORING_CORS_ORIGINS`, default `http://localhost:5173`).
- Build: `npm run build` → `tsc -b && vite build`. Lint: `npm run lint` → `oxlint`.
- Docker: `docker_config/docker-compose.yml:38-49` define un servicio `frontend`
  (`node:lts-alpine`, bind-mount de `../frontend`, `npm install && npm run dev -- --host`,
  puerto 5173, `VITE_API_URL=http://localhost:8001`). El compose sigue reenviando
  `VITE_SCORING_API_KEY` (`docker-compose.yml:46`) — variable que **ya no existe en absoluto**
  en el frontend (retirada del código y de `vite-env.d.ts`/`.env.example`, ver §2/§8). La
  variable que el código realmente usa, `VITE_SCORING_ADMIN_KEY`, **no está en el compose**
  — los 4 `PUT /config/*` quedarían sin `X-API-Key` (403) si se prueba el stack dockerizado
  end-to-end contra una API con `SCORING_ADMIN_KEY` configurada. No verificado con una corrida
  real del contenedor en esta sesión, solo lectura del compose.

Árbol de render: `main.tsx` → `StrictMode` → `App` → `QueryClientProvider` →
`DemoNotificationsProvider` → `BrowserRouter` → `Navbar` (6 `NavLink` +
`NotificationPermissionButton` + `ThemeToggle`) + `<main>` → `Routes` (`App.tsx:74-81`), y
fuera del router, un `<Toaster>` de sonner condicionado a `DEMO_TOASTS_ENABLED`
(`App.tsx:86-88`):

```
/                 → UsersListPage
/usuarios/:uid    → UserDetailPage
/historial        → HistorialUsuariosPage
/alertas          → AlertsPage
/umbrales         → ThresholdsConfigPage
/auditoria        → AuditoriaPage     (RF-17)
/salud            → SystemHealthPage
```

`/usuarios/:uid` no tiene entrada en la barra de navegación: se llega por link desde el
listado (`UsersListPage.tsx:82`), desde `/alertas` (`AlertsPage.tsx:70`) o desde el historial
(`HistorialUsuariosPage.tsx:47`).

Las lecturas pasan por `get()` (`client.ts:48-53`), que nunca manda `X-API-Key`. Las 4
escrituras de `/umbrales` y el borrado de usuario pasan por `put()`/`del()`
(`client.ts:57-64`, `:33-43`), que sí la mandan, leyendo `getDashboardKey()` en cada llamada
(no cacheada a nivel de módulo — ver "Autenticación" más abajo). Todos pasan por
`request()` (`client.ts:15-28`): arma la URL como `${VITE_API_URL}${path}`, agrega
`Content-Type: application/json`, y si la respuesta no es `ok` lanza `ApiError(status, detail)`
leyendo el campo `detail` de FastAPI si el body es JSON parseable (`client.ts:23-26`). Si es
`ok`, valida el body con el schema zod correspondiente (`client.ts:27`).

### 3.0.1 Autenticación — estado actual: gate activo en todas las rutas del dashboard

**El dashboard completo, incluido `/umbrales`, pide login.** Desde el commit `27ed13a`
(2026-08-09, ver `docs/general/sesiones_17.md`), `App.tsx` monta la ruta `/login`
(`App.tsx:115`) y envuelve las demás rutas en `ProtectedShell()` (`App.tsx:87-90`), que
redirige a `/login` si no hay rol de sesión activo. Esto revierte la decisión documentada en
`docs/frontend/login_admin_gate_historia.md` Parte 3/3 (2026-08-01) — esa parte ya no describe
el estado actual del código, solo un estado intermedio ya superado.

El login usuario/contraseña (`POST /auth/login`, `api/auth.ts:5-7`) está **conectado de punta
a punta**: `LoginPage.tsx` renderiza `AdminKeyForm.tsx` y llama `useLogin()` — ambos ya tienen
importador real (dejaron de ser código sin uso). En éxito, `LoginPage.tsx` llama
`setDashboardRole()`/`setDashboardKey()` (`dashboardAuth.ts`) y navega a `/`. `getDashboardRole`/
`setDashboardRole` (`dashboardAuth.ts:32-38`) también dejaron de ser código sin uso.

Con login, `getDashboardKey()` (`dashboardAuth.ts:15-17`) resuelve así en la práctica:

```
sessionStorage.getItem('ueba-dashboard-key') || import.meta.env.VITE_SCORING_ADMIN_KEY || undefined
```

`sessionStorage` ahora sí se puebla tras un login exitoso (`setDashboardKey` se llama desde
`LoginPage.tsx`), así que la fuente real en uso normal es la key que entrega el backend en
`POST /auth/login`, no `VITE_SCORING_ADMIN_KEY` — esa env var (`frontend/.env`, ver
`.env.example`) queda como fallback para acceso directo sin pasar por `/login` (por ejemplo,
en desarrollo), horneada en el bundle por Vite y visible en devtools si se usa. `vite-env.d.ts`
la tipa correctamente (`:5`) — la variable vieja (`VITE_SCORING_API_KEY`, sin uso real) ya no
está declarada ni leída en ningún archivo de `frontend/src`. `getDashboardKey()` se llama en
cada `get()`/`put()`/`del()`, no una sola vez al cargar el módulo — así que tras el login, no
hace falta recargar la página para que el resto de las llamadas usen la key nueva.

### 3.1 Vista live — `/` (respaldada por Redis)

`useUsersList({limit: 100, offset: 0})` (`UsersListPage.tsx:26`) → `GET /usuarios?limit=100&offset=0`,
repoll cada 2 s. El backend enumera las claves de Redis y devuelve, por uid, el último
snapshot (`nivel_sugerido`, `accion_sugerida`, `cobertura`, `ultima_actividad`).

La página filtra por nivel y ordena `critico → alto → medio → bajo → sin nivel` en un
`useMemo` (`UsersListPage.tsx:29-37`, pesos en `UsersListPage.tsx:13`). Las filas de
`critico` y `alto` llevan una barra de acento a la izquierda (`UsersListPage.tsx:15-20`), más
un pulso de color transitorio si `useRowPulse()` la marca como recién cambiada (`:79`, ver
"Capa de notificaciones demo" más abajo).

### 3.2 Detalle de usuario — `/usuarios/:uid`

Tres queries en paralelo (`UserDetailPage.tsx:18-20`):

- `useUserScore(uid)` → `GET /usuarios/{uid}/score` (Redis, snapshot vivo, incluye
  `explicacion`). 404 si el uid nunca tuvo eventos; el hook no reintenta ante 404.
- `useUserHistorial(uid)` → `GET /usuarios/{uid}/historial` (Postgres, días cerrados).
- `useUserEventosRecientes(uid)` → `GET /usuarios/{uid}/eventos-recientes` (RF-09, nuevo —
  ver más abajo).

`UserScoreCard` recibe `explicacion={data.explicacion}` (`UserDetailPage.tsx:78`) y renderiza
el bloque XAI "Por qué: …" cuando la lista no está vacía.

El gráfico se arma en `UserDetailPage.tsx:36-46`: filtra los puntos con score `null`, invierte
el orden (el backend devuelve más reciente primero) y, **si no hay historial**, cae a un único
punto sintético etiquetado `"Actual"` con el score vivo. El texto de `:83-85` explica que el
punto de hoy es provisional.

Solo el estado de la query de *score* controla loading y error de la página (`:33-34`); ni
`historial` ni `eventosRecientes` bloquean el render (ver §7/§8 para el caso de Postgres
caído).

#### Eventos recientes (RF-09) — `GET /usuarios/{uid}/eventos-recientes`

**Sí se consume**, en una tabla dedicada dentro de `UserDetailPage.tsx` (`:94-143`), debajo
del gráfico. Muestra hasta 20 eventos (`EventosRecientesOutSchema`, `schemas.ts:69-72`), más
reciente primero, con columnas timestamp/tipo/score/nivel/**acción**/detalle — la columna
"Acción" acá muestra `evento.accion_id` (`:129`), a diferencia de `UserScoreCard` y del
listado, que solo muestran `accion_sugerida` (texto libre). El texto de `:96-100` aclara que
es complementaria al score vivo y al histórico diario, "no reemplaza a ninguno de los dos".
Si la query falla (`eventosRecientes.isError`), **no se distingue de "sin eventos"**: el
`colSpan` de la fila vacía solo distingue `isPending` de cualquier otro estado (`:133-138`) —
un error de red deja la tabla mostrando "Sin eventos registrados." en vez de un aviso de
error (ver §8).

#### Borrar usuario (demo/dev-only) — `DELETE /usuarios/{uid}`

**Sí existe una acción de UI**, con un alcance explícitamente acotado a limpieza de datos de
prueba, no a gestión de usuarios como feature de producto. Botón "Borrar usuario (demo)"
(`UserDetailPage.tsx:56-65`), gateado por `window.confirm` (`:26-31`) y `useDeleteUsuario(uid)`
(`hooks/useDeleteUsuario.ts`), que en `onSuccess` invalida `['usuarios']` y navega a `/`.
Borra `scoring:{uid}` en Redis + eventos recientes + `historial_scores` en Postgres (comentario
en `api/usuarios.ts:10-12`, citando `routes.py: delete_usuario`). Todo el camino —
`client.ts:del`, `api/usuarios.ts:deleteUsuario`, `hooks/useDeleteUsuario.ts`, el botón e
import en `UserDetailPage.tsx` — está comentado explícitamente como **DEMO/DEV-ONLY**, "a
sacar antes de producto final".

### 3.3 Vista historial — `/historial` (respaldada por Postgres)

`useUsuariosHistorial()` (`HistorialUsuariosPage.tsx:7`) → `GET /usuarios/historial`, repoll
cada 2 s. El backend devuelve `{items, total, postgres_ok}` y degrada a
`postgres_ok: false` con **status 200** cuando Postgres no responde.

Por eso esta página tiene **tres** estados en vez de dos (`HistorialUsuariosPage.tsx:9-18`):

```
isPending        → LoadingState
isError          → ErrorState(mensaje de transporte)
!data.postgres_ok → ErrorState("Postgres no disponible: no se pudo consultar el historial.")
```

La tabla tiene una sola columna (uid) porque `UsuarioHistorialItemSchema`
(`schemas.ts:37-39`) solo trae `uid`, replicando `UsuarioHistorialItem` del backend. El texto
de `HistorialUsuariosPage.tsx:28-31` explica por qué esta lista puede diferir del listado
operacional: un uid reseteado en Redis conserva su historial en Postgres.

### 3.4 Escritura de umbrales — `/umbrales` (sección 1 de 4)

```
ThresholdsConfigPage (useUmbrales → GET /config/umbrales)
  → ThresholdsForm (estado local, contigüidad automática)
  → submit: UmbralesConfigWithRulesSchema.safeParse (validación cliente)
  → guardedSave(save.mutateAsync) → PUT /config/umbrales
  → onSuccess: setQueryData(['umbrales'], data) + recordAuditEntry('umbrales', previous, data)
```

`handleRangeChange` (`ThresholdsForm.tsx:17-34`) propaga el límite modificado al nivel vecino
para no dejar huecos; `bajo.low` está bloqueado. La validación cliente (`schemas.ts:88-113`)
replica las cuatro reglas del backend: empezar en 0, `low < high`, contigüidad, y
`critico.high >= 100`. La API revalida y devuelve 400 si falla. `guardedSave`
(`ThresholdsConfigPage.tsx:23-34`) intercepta específicamente un `ApiError` con
`status === 403` y lo traduce a un mensaje sobre `VITE_SCORING_ADMIN_KEY`; cualquier otro
error se relanza para que lo muestre el `catch` de `ThresholdsForm`. `save.isError`/
`save.error` de la mutación en sí nunca se leen directamente en `ThresholdsConfigPage.tsx`
(ver §8) — solo el resultado de `mutateAsync`, que sí se captura.

### 3.5 Estado del sistema — `/salud`

`useHealth()` → `GET /health` (endpoint sin auth en el backend), repoll cada 2 s. Muestra
`status` (`healthy`/`degraded`), `artefactos_cargados`, `redis_ok` (con `redis_modo` opcional
"real"/"fake"), y Postgres (`postgres_configurado`/`postgres_ok` opcionales — "No configurado
(dev)" si `postgres_configurado` es falso, `SystemHealthPage.tsx:44-63`), más la lista de
artefactos del dict `detalle`.

### 3.6 Escritura de reentrenamiento — `/umbrales` (sección 2 de 4)

```
ThresholdsConfigPage (useReentrenamiento → GET /config/reentrenamiento)
  → RetrainingPeriodForm (estado local, validación manual de rango, sin zod)
  → onSave → guardedSave(reentrenamiento.save.mutateAsync(periodoDias)) → PUT /config/reentrenamiento
  → onSuccess: setQueryData(['reentrenamiento'], data) + recordAuditEntry(...)
```

`putReentrenamiento` (`api/reentrenamiento.ts:9-10`) manda **solo** `{periodo_dias}`, un body
parcial respecto de `ReentrenamientoConfigSchema` (que exige también
`reentrenamiento_automatico` y `nota`); funciona porque el modelo Pydantic del backend tiene
defaults para esos dos campos. `RetrainingPeriodForm.tsx:16-22` valida el rango a mano
(`< MIN || > MAX`), no con zod. El triaje de carga/error de esta sección
(`ThresholdsConfigPage.tsx:63-79`) no sigue el patrón `LoadingState`/`ErrorState` del resto de
la app (ver §7).

### 3.7 Acción por nivel — `/umbrales` (sección 3 de 4)

```
ThresholdsConfigPage (useAcciones → GET /config/acciones)
  → AccionesForm (4 <select>, uno por nivel, opciones = ACCION_ID_VALUES [6 valores])
  → submit: AccionesConfigSchema.safeParse
  → guardedSave(acciones.save.mutateAsync) → PUT /config/acciones
  → onSuccess: setQueryData(['acciones'], data) + recordAuditEntry(...)
```

Mismo esqueleto de estado/status/errores que `ThresholdsForm`, sin lógica de contigüidad (no
aplica a un mapeo nivel→string). El triaje de esta sección también es ad-hoc
(`ThresholdsConfigPage.tsx:49-58`), igual que reentrenamiento y notificaciones.

### 3.8 Notificaciones — `/umbrales` (sección 4 de 4, nueva)

```
ThresholdsConfigPage (useNotificaciones → GET /config/notificaciones)
  → NotificacionesForm (un solo campo: email_admin)
  → submit: validación manual con regex de email (no zod)
  → guardedSave(notificaciones.save.mutateAsync) → PUT /config/notificaciones
  → onSuccess: setQueryData(['notificaciones'], data) + recordAuditEntry('notificaciones', ...)
```

Configura el email de admin que usa `accion_id="notificar_admin"` (agregado junto con
`suspender_proceso` en la sesión de [docs/general/sesiones_1-10.md](../general/sesiones_1-10.md)).
El envío real depende de credenciales SMTP del proceso de la API (variables de entorno, no
runtime-editables); sin ellas, la acción sigue siendo válida pero no envía nada, solo loguea
— el frontend no tiene forma de saber si el email efectivamente salió, solo de configurar el
destinatario. Triaje ad-hoc igual que las otras dos secciones nuevas
(`ThresholdsConfigPage.tsx:82-96`).

### 3.9 Capa de notificaciones demo (nueva, sin endpoints propios)

`DemoNotificationsProvider` (montado una sola vez en `App.tsx:70`, envolviendo todo el árbol)
observa **pasivamente** el `QueryCache` de TanStack Query: se suscribe a `event.type ===
'updated'` sobre la query `['usuarios']` (`:72-76`) — la misma que ya pollean `/` y
`/alertas` cada 2 s — y no agrega ninguna llamada de red nueva. Cuando detecta un cambio
relevante (`riskDiff.ts:diffUsuarios`, ver §2), dispara hasta tres avisos simultáneos,
cada uno gateado por su propio flag en `demoNotifications.ts`:

- **Toast** (`sonner`, vía `DemoToast.tsx`), con variante "fuerte" (ícono `Siren`, borde rojo,
  duración más larga) si `accion_sugerida` está en `ACCIONES_FUERTES` (`terminar_procesos`,
  `terminar_y_denegar`).
- **Notificación de escritorio** (`window.Notification`, vía `desktopNotify.ts`), no-op si
  falta soporte, permiso o el flag `DEMO_DESKTOP_NOTIFICATIONS_ENABLED`. Requiere un gesto
  explícito del usuario para pedir permiso — botón `NotificationPermissionButton` en la
  navbar, nunca automático al cargar.
- **Pulso de color en la fila** (`useRowPulse()`, clase CSS `demo-pulso*` durante `PULSE_MS`
  = 1800ms), leído por `UsersListPage` y `AlertsPage`.

Además alimenta `RecentActivityPanel` (lista de hasta `MAX_EVENTOS_RECIENTES=10` eventos,
más nuevo primero, montada en las mismas dos páginas). Todo el handler está en
`try/catch` (`DemoNotificationsProvider.tsx:73,123-125`): si algo falla acá, el resto del
dashboard sigue funcionando igual. El primer payload de cada query nunca dispara avisos
(`diffUsuarios` devuelve `[]` con `prev` vacío) — evita un alud de toasts al cargar la página.
Importante: el título de los avisos dice "Acción de enforcement", no "Acción ejecutada"
(`riskDiff.ts:136-142`) — el dashboard nunca recibe confirmación de que el agente ejecutó la
acción en el host, solo observa `accion_sugerida` de la API.

---

## 4. Dependencias externas

### Librerías

Producción: `@tanstack/react-query` ^5, `react` / `react-dom` ^19, `react-router-dom` ^7,
`zod` ^4, `recharts` ^3, `lucide-react` ^1, `sonner` ^2 (nuevo — toasts de la capa de
notificaciones demo, ver §3.9).

Desarrollo: `vite` ^8, `@vitejs/plugin-react`, `tailwindcss` ^4 + `@tailwindcss/vite`,
`typescript` ~6, `oxlint`, `@types/*`.

**No usa axios** — `fetch` nativo. Sin librería de formularios, sin gestor de estado global,
sin runner de tests.

### Servicios externos

Uno solo: la **API de scoring**, por HTTP cross-origin. No habla con Redis, Postgres ni el
filesystem directamente.

### Variables de entorno

| Variable | Dónde | Default | Efecto |
|---|---|---|---|
| `VITE_API_URL` | `client.ts:4` | **ninguno** | Base de todas las URLs. Si falta, cada request va a `"undefined/health"`. |
| `VITE_SCORING_ADMIN_KEY` | `dashboardAuth.ts:3` | opcional | Fallback de `getDashboardKey()` cuando no hay key en `sessionStorage` (ver §3.0.1). Se manda como `X-API-Key` en `put()`/`del()`, nunca en `get()`. |

`VITE_SCORING_API_KEY` (la variable vieja, previa al mecanismo de login) **ya no existe en el
código** — ni tipada en `vite-env.d.ts` ni leída en ningún archivo de `frontend/src` (ver §2,
§8). `VITE_API_URL` se lee una vez al cargar el módulo `client.ts`; `VITE_SCORING_ADMIN_KEY`
se lee en cada llamada de `getDashboardKey()`, no cacheada. Vite hornea ambas en el bundle,
por lo que la key es visible en devtools; `.env.example` lo documenta explícitamente.

URLs base hardcodeadas fuera de `.env`: `docker_config/docker-compose.yml:45`.

### Comunicación con las otras carpetas

| Contraparte | Medio | Detalle |
|---|---|---|
| `api/app/scoring/` | HTTP saliente | 12 lecturas + 5 escrituras (4 `PUT /config/*` + `DELETE /usuarios/{uid}`, dev-only) + `POST /auth/login` (en uso real, gatea el dashboard desde `sesiones_17.md`) — ver §3. Requiere que la API tenga `SCORING_CORS_ORIGINS` incluyendo el origen del dashboard. |
| `agent/` | **Ninguno directo** | Influencia indirecta: `PUT /config/umbrales` y `PUT /config/acciones` cambian qué `nivel_sugerido`/`accion_id` devuelve la API y por lo tanto qué hace el agente. |
| `scripts/` | **Ninguno** | |

### Endpoints de la API que el dashboard nunca llama

`POST /eventos` (`routes.py:73`) y `POST /usuarios/{uid}/reset` (`routes.py:126`), ambos tier
admin — confirmado por grep, cero ocurrencias de `/eventos` o `/reset` en `frontend/src`. A
diferencia de una versión anterior de este documento, **`DELETE /usuarios/{uid}` (`routes.py:132`)
sí se llama hoy** — ver §3.2 "Borrar usuario (demo/dev-only)".

---

## 5. Estado y persistencia

| Estado | Dónde | Vida |
|---|---|---|
| Caché de queries (`usuarios`, `userScore`, `userHistorial`, `userEventosRecientes`, `usuariosHistorial`, `umbrales`, `acciones`, `reentrenamiento`, `notificaciones`, `auditoria`, `health`) | Memoria del navegador, `QueryClient` de `App.tsx:17` | Hasta recargar la página. `staleTime = 2000` en las queries con polling; `useUmbrales`, `useAcciones`, `useReentrenamiento` y `useNotificaciones` no definen `staleTime` ni `refetchInterval` — con el `QueryClient` por default (`staleTime` global 0), TanStack Query igual las revalida al remontar el componente o al refocalizar la pestaña (`refetchOnWindowFocus` por default en v5), aunque no haya polling activo. |
| `filtro` de nivel | `useState` en `UsersListPage.tsx:25` | Hasta desmontar la página. Se pierde al navegar. |
| `umbrales`/`acciones`, `errors`, `status` de cada formulario | `useState` en `ThresholdsForm.tsx:13-15`, `AccionesForm.tsx:21-23` | Hasta desmontar. `initial` se congela en el primer render: un refetch posterior de la query no lo actualiza (ver §8). |
| `periodoDias`/`emailAdmin`, `error`, `status` de reentrenamiento/notificaciones | `useState` en `RetrainingPeriodForm.tsx:11-13`, `NotificacionesForm.tsx:13-15` | Hasta desmontar. Mismo problema de `initial` congelado. |
| Key/rol de sesión admin | `sessionStorage['ueba-dashboard-key']`/`['ueba-dashboard-role']` (`dashboardAuth.ts:1-2`) | Se puebla tras un login exitoso (ver §3.0.1) — persiste mientras dure la pestaña del navegador. |
| Acuse de alertas | `sessionStorage['ueba-alert-ack']` (`alertAck.ts:1`) | Por sesión del navegador; se pierde al cerrar la pestaña. |
| `recentlyChanged` (pulso de fila) / `recentEvents` (panel de actividad) | `useState` en `DemoNotificationsProvider.tsx:42-43`, expuesto vía `DemoEventsContext` | En memoria, por sesión de página. No persiste ni se comparte entre pestañas. |
| Preferencia de tema | `localStorage["ueba-theme"]` (`ThemeToggle.tsx:5`, `ThemeToggle.tsx:17`) | **Permanente**, hasta que se limpie el storage del navegador. |
| Atributo `data-theme` del `<html>` | DOM (`ThemeToggle.tsx:16`) | Por sesión de página. |

**El dashboard no tiene ninguna persistencia propia del lado servidor.** Lo único que
"recuerda" del lado servidor es el registro de auditoría (RF-17), y eso pasa por la API
(`POST /config/auditoria`), no por acceso directo a Redis/Postgres. El `QueryClient` se
construye a nivel de módulo (`App.tsx:17`), así que su caché es única para toda la app y
sobrevive a los cambios de ruta.

`frontend/dist/` **ya no existe** en el working tree (ver §8: la observación anterior sobre
un build viejo quedó obsoleta).

---

## 6. Puntos de configuración

### Variables de entorno

`VITE_API_URL` y `VITE_SCORING_ADMIN_KEY` (ver §4). No hay más: el resto es constante en código.

### Constantes configurables solo editando código

| Valor | Dónde | Default |
|---|---|---|
| Intervalo de polling | `lib/queryConfig.ts:1` | `2000` ms (bajado de `7000` el 2026-08-17, ver `docs/general/sesiones_34.md`), compartido por 6 de las 11 queries (las que pollean: health, usuarios, userScore, userHistorial, usuariosHistorial, userEventosRecientes) |
| Tamaño de página del listado | `UsersListPage.tsx:26` | `{limit: 100, offset: 0}`, hardcodeado |
| Tema inicial | `ThemeToggle.tsx:9` | `'dark'` si no hay nada en `localStorage` |
| Dominio del eje Y del gráfico | `RiskTimeline.tsx:12` | `[0, 100]` |
| Orden y pesos de niveles | `schemas.ts:76`, `UsersListPage.tsx:13` | `bajo, medio, alto, critico` |
| Rango válido de periodicidad de reentrenamiento | `schemas.ts:139-140` | `1..365` días — duplica `PERIODO_REENTRENAMIENTO_MIN_DIAS`/`MAX_DIAS` de `config_store.py` del backend |

### Configuración en caliente desde la UI

**Cuatro**, no dos: los umbrales de nivel (`/umbrales` → `PUT /config/umbrales`), el mapeo
nivel→acción (`/umbrales` → `PUT /config/acciones`), la periodicidad de reentrenamiento
(`/umbrales` → `PUT /config/reentrenamiento`) y el email de admin para `notificar_admin`
(`/umbrales` → `PUT /config/notificaciones`, nuevo — ver §3.8). El efecto de los umbrales y el
mapeo nivel→acción sobre el enforcement del agente, y el hecho de que el reset de un uid
**no** los revierte, están cubiertos en [DEMO.md](../../DEMO.md). El mapeo nivel→acción
vigente para la demo del 18/08 (`bajo→alertar, medio→alertar, alto→terminar_procesos,
critico→terminar_y_denegar`) se aplicó y confirmó persistido en Redis + reflejado en el
frontend el 2026-08-07 — ver
[docs/general/sesiones_8.md](../general/sesiones_8.md). La periodicidad de reentrenamiento no
tiene efecto ejecutable — ver §3.6 y
[docs/xai_y_reentrenamiento.md](../api/xai_y_reentrenamiento.md).

### Sin flags de CLI

El dashboard no tiene argumentos propios; lo configurable por línea de comandos es lo que
expone Vite (`--host`, `--port`, etc.), como usa `docker-compose.yml:43`.

### Uso normal vs. demo

**A diferencia de lo que decía una versión anterior de este documento, sí hay código
explícitamente marcado como exclusivo de demo/dev**, no solo un "valor" de demo:

- La capa completa de "notificaciones demo" (§3.9: toasts, notificación de escritorio, pulso
  de fila, `RecentActivityPanel`) es aditiva y apagable por flag (`demoNotifications.ts`), no
  parte del contrato de datos, pero sí pensada para la demo en vivo — el propio comentario de
  cabecera de `demoNotifications.ts` la llama "capa visual/de notificación para la demo en
  vivo".
- El botón "Borrar usuario (demo)" de `UserDetailPage.tsx` y todo su camino (`client.ts:del`,
  `api/usuarios.ts:deleteUsuario`, `hooks/useDeleteUsuario.ts`) están comentados
  explícitamente como **DEMO/DEV-ONLY**, "a sacar antes de producto final" — no es
  funcionalidad de producto, es una herramienta de limpieza de datos de prueba.

El resto de las siete rutas (listado, detalle, historial, alertas, umbrales, auditoría, salud)
sigue siendo funcionalidad de producción. Bajar el umbral de `alto` desde `/umbrales` durante
la demostración sigue siendo un **valor** de demo, no un mecanismo — ver [DEMO.md](../../DEMO.md).

---

## 7. Manejo de errores y modos degradados

**Aclaración de alcance:** el frontend no tiene "modos degradados" en el sentido de la API
(no hay stand-in de Redis, ni fail-open de auth, ni escritura que se trague silenciosamente).
Lo que existe es manejo de estados de query y propagación de errores de transporte. Se
documenta en esos términos.

### Patrón común

Seis de las siete páginas usan el mismo triaje antes de renderizar contenido:

```tsx
if (isPending) return <LoadingState label="..." />
if (isError)   return <ErrorState message={(error as Error).message} onRetry={refetch} />
```

(`UsersListPage.tsx:39-40`, `UserDetailPage.tsx:33-34`, `HistorialUsuariosPage.tsx:9-10`,
`AlertsPage.tsx:30-31`, `ThresholdsConfigPage.tsx:36-37` — el `isPending`/`isError` de nivel
de página es el de `useUmbrales`, no el de acciones/reentrenamiento/notificaciones —,
`SystemHealthPage.tsx:10-11`. `AuditoriaPage.tsx` sigue el mismo patrón y además verifica
`postgres_ok` (`:62-71`), igual que `/historial`.)

Como el chequeo de `isError` ocurre **antes** de renderizar contenido, un fallo de refetch en
segundo plano reemplaza la tabla ya visible por la tarjeta de error: no se sigue mostrando el
último dato conocido.

**Las tres secciones nuevas de `/umbrales` (acciones, reentrenamiento, notificaciones) no
siguen este patrón.** `ThresholdsConfigPage.tsx:49-58`, `:63-79` y `:82-96` usan un triaje
ad-hoc: `data ? <Form/> : <p>...</p>`, sin pasar por `LoadingState`/`ErrorState` y **sin
botón "Reintentar"** — a diferencia de la sección de umbrales en la misma página y de las
otras seis páginas de arriba.

### Por tipo de falla

| Falla | Comportamiento |
|---|---|
| API caída / error de red | `fetch` rechaza → TanStack Query reintenta (3 veces por default; 2 y sin reintento ante 404 en `useUserScore`) → `ErrorState` con el mensaje del `TypeError` de fetch. |
| Respuesta HTTP no-ok | `ApiError(status, detail ?? statusText)` (`client.ts:23-26`), leyendo el campo `detail` de FastAPI si el body es JSON parseable. |
| 401 en cualquier `GET` | Tratado como cualquier error: `ErrorState` genérico. No hay mensaje específico de autenticación en ninguna página de lectura. |
| 403 en los 4 `PUT /config/*` | **Único caso con manejo dedicado**: `guardedSave` (`ThresholdsConfigPage.tsx:23-34`) intercepta `status === 403` y sustituye el mensaje por uno accionable sobre `VITE_SCORING_ADMIN_KEY`. |
| 404 en `GET /usuarios/{uid}/score` (uid sin eventos) | `useUserScore.ts:13` corta el reintento, pero la página muestra el `ErrorState` genérico: no hay un mensaje tipo "usuario sin actividad todavía". |
| **Cambio de forma en la respuesta** | `schema.parse` (`client.ts:27`) lanza un `ZodError`, que **no** es `ApiError`. Las páginas renderizan `(error as Error).message`, y en zod v4 ese mensaje es un JSON multilínea que se vuelca crudo dentro del `ErrorState`. |
| Postgres caído (200 con `postgres_ok: false`) | Manejado explícitamente en `/historial` (`HistorialUsuariosPage.tsx:11-18`) **y** en `/auditoria` (`AuditoriaPage.tsx:64-71`). |
| Postgres caído en el detalle de usuario | **Silencioso**: `UserDetailPage.tsx:36` usa `historial.data?.items ?? []`, así que el gráfico cae al punto único "Actual" sin ningún aviso. Inconsistente con `/historial`/`/auditoria`. |
| Fallo al cargar eventos recientes (RF-09) | **Silencioso, no distinguido de "sin eventos".** `UserDetailPage.tsx:133-138` solo mira `eventosRecientes.isPending`; si la query falla, la tabla muestra "Sin eventos registrados." como si no hubiera datos, sin leer `eventosRecientes.isError`/`.error` en ningún punto del archivo (nuevo, ver §8). |
| Fallo al guardar cualquiera de los 4 formularios de config | Capturado dentro de cada formulario (`ThresholdsForm.tsx:49-52`, `AccionesForm.tsx:43-46`, `RetrainingPeriodForm.tsx:29-32`, `NotificacionesForm.tsx:29-32`), mostrado en su propio bloque de error. |
| Validación cliente fallida antes de enviar | `ThresholdsForm`/`AccionesForm`: lista de mensajes de zod (`safeParse`). `RetrainingPeriodForm`: comparación manual de rango. `NotificacionesForm`: regex de email manual (`:4,19-23`). Ninguno de los últimos dos usa zod. |
| Fallo al borrar usuario (demo) | `deleteUsuario.isError` se muestra en un párrafo dedicado (`UserDetailPage.tsx:68-70`) — es la única mutación de la página que sí lee `isError` directamente del hook, en vez de solo capturar el rechazo de `mutateAsync`. |
| `VITE_API_URL` sin definir | No hay guarda: las URLs quedan como `"undefined/health"` y todas las queries fallan con error de red. |

Botón **Reintentar** en `ErrorState.tsx:9-17`, cableado a `refetch` de la query
correspondiente.

---

## 8. Observaciones e inconsistencias detectadas

Sin corregir.

1. **`frontend/README.md` es la plantilla intacta de Vite/Oxlint.** Habla de React Compiler y
   `oxlint-tsgolint`; no menciona el dashboard UEBA, ni las variables de entorno, ni la API
   que necesita. La documentación real de setup del frontend está en `README.md:53-67`.

2. **Duplicación entre `types/index.ts` y `types/schemas.ts`.** `index.ts:16-17` escribe a
   mano `Nivel` y `Cobertura` como uniones de literales, mientras `schemas.ts:3-4` ya define
   `NivelSchema` y `CoberturaSchema`, cuyo `z.infer` es idéntico. Dos fuentes de verdad que
   hay que editar juntas.

3. **Tipos exportados sin ningún consumidor.** `UsuarioResumen` (`index.ts:21`),
   `UsuarioHistorialItem` (`index.ts:23`) y `HistorialScoreItem` (`index.ts:25`) no se
   importan en ningún lado. `RiskTimelinePoint` (`RiskTimeline.tsx:3`) se exporta pero solo se
   usa dentro de su propio archivo.

4. **El listado está fijado en 100 uids y no hay paginación.** `UsersListPage.tsx:26` pasa
   `{limit: 100, offset: 0}` sin controles de siguiente/anterior, pero
   `UsersListPage.tsx:46` muestra `data.total`, que es el total real de uids en Redis. Con más
   de 100 usuarios el encabezado y la tabla se contradicen en silencio. La API admite hasta
   200 (`api/app/scoring/routes.py:197` y siguientes).

5. **Los errores del historial se tragan en el detalle de usuario.**
   `UserDetailPage.tsx:33-34` condiciona el render solo al estado de la query de *score*;
   `:36` usa `historial.data?.items ?? []`. Con Postgres caído el gráfico se degrada a un
   punto sin aviso. Es inconsistente con el manejo explícito de `postgres_ok` en `/historial`
   y `/auditoria`. **Lo mismo pasa con `eventosRecientes`** (nuevo, ver §7): un fallo de esa
   query se muestra igual que "sin eventos", no como error.

6. **Los parámetros `desde` / `hasta` / `limit` de `/usuarios/{uid}/historial` nunca se
   usan.** La API los acepta (`api/app/scoring/routes.py:77-80`) pero `historial.ts:6` no
   manda ninguno, así que el gráfico es siempre el default de 90 días y no hay selector de
   rango en la UI.

7. **`ErrorState` pasa el evento de click a `refetch`.** `ErrorState.tsx:12` hace
   `onClick={onRetry}` con `onRetry = refetch`, por lo que `refetch(options?)` de TanStack v5
   recibe un `MouseEvent` como bolsa de opciones. Hoy no rompe nada, pero el tipo declarado
   `onRetry?: () => void` (`ErrorState.tsx:3`) no describe lo que realmente pasa.

8. **`/usuarios/historial` hace polling cada 2 s contra Postgres.**
   `useUsuariosHistorial.ts:9` usa el mismo intervalo que las vistas de Redis, aunque esos
   datos solo cambian al cerrar un día. Cada pestaña abierta mantiene un loop de consultas a
   Supabase cada 2 segundos.

9. **El estado de error de las mutaciones de config nunca llega a la página directamente.**
   `ThresholdsConfigPage.tsx` hace `await mutate()` dentro de `guardedSave` (`:23-34`) para
   las 4 escrituras; el rechazo lo captura cada formulario hijo
   (`ThresholdsForm.tsx:49-52`, `AccionesForm.tsx:43-46`, `RetrainingPeriodForm.tsx:29-32`,
   `NotificacionesForm.tsx:29-32`). Funciona, pero `save.isError`/`save.error` de las 4
   mutaciones de TanStack Query quedan sin leer directamente en `ThresholdsConfigPage.tsx` —
   solo se usa el resultado de `mutateAsync`.

10. ~~`frontend/dist/` es un build viejo sin trackear~~ — **obsoleta**: `frontend/dist/` ya
    no existe en el working tree.

11. ~~El feature `/historial` está sin commitear~~ — **obsoleta**: todo el árbol está
    commiteado (`git status --porcelain` vacío, HEAD `c2d3ed3`). `HistorialUsuariosPage.tsx`,
    `useUsuariosHistorial.ts` y `usuariosHistorial.ts` están trackeados normalmente.

12. **(Actualizado — ya no es el hallazgo de fondo)** Las 4 escrituras de política
    (`PUT /config/umbrales`, `/config/acciones`, `/config/reentrenamiento`,
    `/config/notificaciones`, `routes.py:225,239,253,269`) usan `require_admin_key`, no
    `require_api_key` — ya corregido respecto de una versión anterior de este hallazgo (ver
    `docs/frontend/login_admin_gate_historia.md` Parte 1/3). El riesgo de fondo persiste en otra forma: la
    key admin se hornea en el bundle vía `VITE_SCORING_ADMIN_KEY` (§3.0.1), así que cualquiera
    con devtools puede seguir reescribiendo los umbrales/acciones que gobiernan el enforcement
    del agente si esa variable estuvo definida al buildear. Detallado en
    [arquitectura_api.md](../api/arquitectura_api.md).

13. **El servicio `frontend` de Docker sigue sin pasar la env var real.** El puerto está bien
    (`docker-compose.yml` mapea `"8001:8001"`). La API key sigue mal, y ahora de forma más
    tajante: compose pasa `VITE_SCORING_API_KEY` (`docker-compose.yml:46`), pero esa variable
    **ya no existe en absoluto** en el código del frontend (no está en `vite-env.d.ts` ni se
    lee en ningún archivo de `frontend/src` — retirada del todo esta sesión, ver §2/§4). La
    variable viva, `VITE_SCORING_ADMIN_KEY`, no está en el compose. Consecuencia: levantando
    el stack por `docker-compose` tal como está, los 4 `PUT /config/*` recibirían siempre un
    `X-API-Key` vacío contra un backend con `SCORING_ADMIN_KEY` configurada, y fallarían con
    403. No verificado con una corrida real del contenedor.

14. **`/alertas` sigue siendo visualización, no gestión.** Existe una vista dedicada de
    alertas (`AlertsPage.tsx`) con columna "Acción" y un botón "Reconocer" por fila
    (`alertAck.ts`, acuse client-side en `sessionStorage`, sin historial persistente ni
    notificaciones push), pero no hay asignación ni cierre de una alerta puntual del lado del
    servidor. Lo accionable en todo el frontend sigue siendo `/umbrales` (4 formularios) y el
    botón de borrado de usuario en `/usuarios/:uid` (demo-only) — visualización de alertas y
    gestión de alertas no son lo mismo.

15. **Sin tests y sin runner de tests.** No hay Vitest, Jest ni Testing Library en
    `package.json`, ni ningún archivo `.test.tsx` en `src/`.

16. **Sin `ErrorBoundary`.** Una excepción de render (por ejemplo un `cobertura` inesperado
    que indexe `STYLES` en `CoverageBadge.tsx:17`) deja la pantalla en blanco sin fallback.

17. **No hay marcadores `TODO` / `FIXME` / `HACK` en `frontend/src`.**

18. **(Resuelto)** `frontend/src/lib/queryConfig.ts` no existía ni en disco ni en git — causa
    raíz: `.gitignore` tenía una regla `lib/` sin anclar (boilerplate de entorno virtual
    Python) que matcheaba cualquier carpeta llamada `lib` en el repo, incluida
    `frontend/src/lib/`, así que nada ahí podía commitearse nunca. Se quitó esa regla del
    `.gitignore` y se creó el archivo con `export const POLL_INTERVAL_MS = 7000`. `npm run
    build` y `npm run dev` funcionan.

19. **`putReentrenamiento` manda un body parcial contra un schema de respuesta que exige
    tres campos.** `api/reentrenamiento.ts:10` solo envía `{periodo_dias}`, mientras
    `ReentrenamientoConfigSchema` (`schemas.ts:133-137`) requiere también
    `reentrenamiento_automatico` y `nota`. Funciona únicamente porque el modelo Pydantic del
    backend tiene defaults para esos dos campos — un acoplamiento implícito no documentado en
    ningún lado.

20. **`initial` se congela en los cuatro formularios de configuración.** `useState(initial)`
    en `ThresholdsForm.tsx:13`, `AccionesForm.tsx:21`, `RetrainingPeriodForm.tsx:11` y
    `NotificacionesForm.tsx:13` toma el valor de la query en el primer render; un refetch
    posterior (p. ej. tras que otra pestaña cambie el valor) no actualiza el formulario ya
    montado.

21. **Constantes de periodicidad de reentrenamiento duplicadas con el backend.**
    `PERIODO_REENTRENAMIENTO_MIN_DIAS`/`MAX_DIAS` (`schemas.ts:139-140`) repiten a mano los
    valores de `config_store.py` del backend; nada verifica que se mantengan sincronizados,
    igual que `NIVEL_ORDEN` (obs. 14 de [arquitectura_api.md](../api/arquitectura_api.md)).

22. **Triaje de carga/error inconsistente dentro de la misma página.** La sección de
    umbrales de `/umbrales` sigue el patrón `LoadingState`/`ErrorState` del resto de la app;
    las tres secciones agregadas después (acciones, reentrenamiento, notificaciones) usan un
    triaje ad-hoc sin botón "Reintentar" (`ThresholdsConfigPage.tsx:49-58,63-79,82-96`, ver
    §7).

23. **`RetrainingPeriodForm` y `NotificacionesForm` no validan con zod.** El primero compara a
    mano contra `PERIODO_REENTRENAMIENTO_MIN_DIAS`/`MAX_DIAS` (`RetrainingPeriodForm.tsx:16-22`);
    el segundo usa una regex de email manual (`NotificacionesForm.tsx:4,19-23`). Los otros dos
    (`ThresholdsForm`, `AccionesForm`) sí usan `.safeParse` de zod.

24. **Sin ruta catch-all `*`.** `App.tsx:74-81` declara solo las 7 rutas conocidas; una URL
    desconocida renderiza el `Navbar` con un `<main>` vacío en vez de un 404 propio.

25. **`strict` de TypeScript no está activado.** `frontend/tsconfig.app.json` no incluye
    `"strict": true`, aunque sí tiene `noUnusedLocals`, `noUnusedParameters` y
    `noFallthroughCasesInSwitch`.

26. **`frontend/public/icons.svg` es código muerto.** Sprite de íconos sociales (Bluesky) de
    la plantilla de Vite, sin ninguna referencia en `src/` ni en `index.html`. No reverificado
    en esta sesión — sin cambios esperados en un archivo estático sin referencias.

27. **`AccionesForm` tiene 6 opciones por `<select>`, no 4 (nuevo, corrige una versión
    anterior de este documento).** `ACCION_ID_VALUES` (`schemas.ts:115-122`) hoy es
    `alertar`, `terminar_procesos`, `denegar_carpeta`, `terminar_y_denegar`,
    `suspender_proceso`, `notificar_admin` — los dos últimos se agregaron en la sesión de
    [docs/general/sesiones_1-10.md](../general/sesiones_1-10.md). El componente (`AccionesForm.tsx:60-64`)
    itera `ACCION_ID_VALUES` sin hardcodear la cantidad, así que ya reflejaba las 6 antes de
    esta corrección de doc — el desfase estaba solo en el texto de arquitectura.

28. **`DELETE /usuarios/{uid}` ahora es alcanzable desde la UI (nuevo).** Una versión anterior
    de este documento listaba `POST /usuarios/{uid}/reset` **y** `DELETE /usuarios/{uid}` como
    "endpoints que el dashboard nunca llama". Eso dejó de ser cierto para el segundo: hay un
    botón "Borrar usuario (demo)" en `UserDetailPage.tsx` que sí lo invoca. Todo el camino está
    marcado DEMO/DEV-ONLY en comentarios de código — ver §3.2, §6.

29. **Capa de notificaciones demo sin documentar hasta esta sesión (nuevo).** `sonner`
    (dependencia nueva), `DemoNotificationsProvider`, `RecentActivityPanel`,
    `NotificationPermissionButton`, `DemoToast`, y los módulos `lib/demoNotifications.ts`,
    `lib/riskDiff.ts`, `lib/desktopNotify.ts`, `lib/demoEventsContext.ts` no aparecían en
    ninguna versión anterior de este documento — es la adición más grande desde la última
    revisión completa. Ver §2/§3.9.

30. **`GET /usuarios/{uid}/eventos-recientes` (RF-09) se consume, y muestra `accion_id`
    (nuevo).** No documentado hasta esta sesión. Es la única vista del dashboard que expone
    `accion_id` (no solo `accion_sugerida`) — ver §3.2 y §8 obs. 5 para el error que se traga
    en silencio.

## Changelog

**2026-08-08** — Repaso completo del documento contra `frontend/src/*` tal como está hoy
(sesión de auditoría de `docs/frontend/`). El repo había crecido sustancialmente desde la
última revisión (2026-08-04) sin que este documento lo reflejara: 4ª superficie de escritura
(`notificaciones`, §1/§3.8/§6), `AccionesForm` con 6 opciones no 4 (obs. 27), `DELETE
/usuarios/{uid}` alcanzable vía un botón demo-only (§3.2, obs. 28), consumo de
`GET /usuarios/{uid}/eventos-recientes` con tabla propia en `UserDetailPage` (§3.2, obs. 30),
capa entera de "notificaciones demo" sin documentar (`sonner`, toasts, notificación de
escritorio, pulso de fila, panel de actividad reciente — §3.9, obs. 29), `client.ts`
reestructurado en 5 helpers (`get`/`put`/`post`/`postWithKey`/`del`, §2), `vite-env.d.ts` y
`.env.example` ya sin `VITE_SCORING_API_KEY` (§2/§4/§6, obs. 13 actualizada), y confirmación
explícita de que, en ese momento, `/umbrales` seguía sin gate de login (§3.0.1, nueva — este
documento nunca había tenido una sección de autenticación propia). Se agregó una sección de
auditoría de "Autenticación" (§3.0.1) que antes solo vivía en `review_funcionamiento_frontend.md`.
**Actualización 2026-08-19**: §3.0.1 fue reescrita para reflejar que el gate de login está
activo desde el commit `27ed13a` (2026-08-09) — ver esa sección para el estado actual. Se
revisaron y corrigieron todas las citas archivo:línea tocadas por este pase, leyendo el
código actual — no se asumió ningún número de línea preexistente. Ver también
[dependencias_upstash_supabase.md](../api/dependencias_upstash_supabase.md) para el estado de
Redis/Postgres (el frontend nunca accede directo a ninguno de los dos).

**2026-08-04** — Corregido quirúrgicamente: árbol de rutas 5→7, Navbar 4→6 `NavLink`,
inventario de páginas con `AlertsPage.tsx`/`AuditoriaPage.tsx` agregadas, "dos superficies de
escritura" → tres (umbrales/acciones/reentrenamiento), nota de Docker sobre
`VITE_SCORING_API_KEY` corregida, hallazgos 13/14/24 re-escopados. No se re-verificó el resto
del documento línea por línea en esa sesión.
