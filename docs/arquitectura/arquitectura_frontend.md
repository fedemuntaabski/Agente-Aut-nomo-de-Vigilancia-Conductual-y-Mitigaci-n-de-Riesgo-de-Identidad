# Arquitectura actual — `frontend/` (dashboard)

Relevamiento del código tal como está hoy. Documento de análisis, no documentación oficial
del proyecto.

Stack: React 19 + TypeScript + Vite 8 + Tailwind 4, con TanStack Query v5, React Router v7,
zod v4, recharts v3 y lucide-react. Sin tests.

---

## 1. Propósito y responsabilidad

Es la **capa de visualización y configuración**: consume por HTTP los endpoints de lectura
de la API de scoring y los muestra (listado de usuarios con su nivel de riesgo, detalle por
usuario con gráfico de evolución, listado de usuarios con historial en Postgres, estado de
salud del sistema), y expone la única superficie de escritura del dashboard: la edición de
los umbrales de nivel.

**Qué NO hace (límites explícitos frente a las otras carpetas):**

- **No calcula nada.** No hay lógica de scoring, ni decaimiento, ni combinación de modelos.
  Todo lo que muestra viene ya resuelto por la API.
- **No envía eventos.** No llama a `POST /eventos` ni a `POST /usuarios/{uid}/reset`, los dos
  endpoints del tier admin. El reset se hace por `curl` según README/DEMO.
- **No dispara ni observa enforcement.** No sabe que existe `agent/`. La única influencia
  indirecta sobre el endpoint es cambiar los umbrales, que a su vez cambian qué nivel
  devuelve la API y por lo tanto qué hace el agente.
- **No persiste estado propio** más allá de la preferencia de tema en `localStorage` y la
  caché en memoria de TanStack Query.
- **No tiene backend propio.** El servidor de Vite sirve estáticos; no hay proxy ni BFF: las
  llamadas van directo cross-origin a `VITE_API_URL`.

---

## 2. Inventario de archivos

Excluidos: `node_modules/`, `dist/`, `frontend/README.md` (ver §8).

### Arranque y configuración

| Archivo | Qué hace |
|---|---|
| `frontend/index.html` | Shell HTML, título "UEBA Dashboard", monta `/src/main.tsx`. |
| `frontend/vite.config.ts` | 7 líneas. Solo los plugins `react()` y `tailwindcss()`. **Sin proxy, sin config de server, sin alias de paths.** |
| `frontend/src/main.tsx` | `createRoot(...).render(<StrictMode><App/></StrictMode>)`. |
| `frontend/src/App.tsx` | `QueryClient` (`App.tsx:11`, sin opciones por defecto), `Navbar` (`App.tsx:20-50`), y `App` con `BrowserRouter` + 5 rutas (`App.tsx:52-69`). |
| `frontend/src/index.css` | Import de fuentes, `@import "tailwindcss"`, tokens de diseño como custom properties para tema oscuro (`:root`) y claro (`:root[data-theme='light']`), y mapeo a `@theme` de Tailwind. |
| `frontend/src/lib/queryConfig.ts` | `POLL_INTERVAL_MS = 7000` (`queryConfig.ts:4`), única perilla compartida de polling, con la razón comentada en `queryConfig.ts:1-3`. |
| `frontend/src/vite-env.d.ts` | Tipa `VITE_API_URL` (obligatoria) y `VITE_SCORING_API_KEY` (opcional). |

### Capa de API — `src/api/` (una función por endpoint, todas validadas con zod)

| Archivo | Qué hace |
|---|---|
| `client.ts` | `ApiError` (`client.ts:6-13`), `request<T>()` (`client.ts:15-29`): `fetch` + header `X-API-Key` condicional + `schema.parse`. Helpers `get` (`client.ts:31`) y `put` (`client.ts:35`). |
| `health.ts` | `getHealth()` → `GET /health`. |
| `scoring.ts` | `getUserScore(uid)` → `GET /usuarios/{uid}/score`. |
| `historial.ts` | `getUserHistorial(uid)` → `GET /usuarios/{uid}/historial`. |
| `usuarios.ts` | `getUsuarios({limit, offset})` → `GET /usuarios?limit&offset`. |
| `usuariosHistorial.ts` | `getUsuariosHistorial()` → `GET /usuarios/historial`. |
| `umbrales.ts` | `getUmbrales()` y `putUmbrales(config)` → `GET`/`PUT /config/umbrales`. |

### Hooks — `src/hooks/` (todos TanStack Query)

| Archivo | Qué hace |
|---|---|
| `useHealth.ts` | `useQuery(['health'])`, polling 7 s. |
| `useUsersList.ts` | `useQuery(['usuarios', params])`, polling 7 s. |
| `useUserScore.ts` | `useQuery(['userScore', uid])`, polling 7 s, con `retry` custom: **no reintenta ante 404** y corta en 2 intentos (`useUserScore.ts:12-15`). |
| `useUserHistorial.ts` | `useQuery(['userHistorial', uid])`, polling 7 s. |
| `useUsuariosHistorial.ts` | `useQuery(['usuariosHistorial'])`, polling 7 s. |
| `useUmbrales.ts` | El único con escritura: `useQuery(['umbrales'])` **sin polling** + `useMutation` que en `onSuccess` escribe la respuesta directo en la caché (`useUmbrales.ts:9`). Devuelve `{ ...query, save }`. |

### Páginas — `src/pages/`

| Archivo | Qué hace |
|---|---|
| `UsersListPage.tsx` | Vista principal (`/`). Tabla de uids con nivel, cobertura y última actividad; filtro por nivel y ordenamiento, ambos del lado del cliente (`UsersListPage.tsx:26-34`). |
| `UserDetailPage.tsx` | Detalle de un uid (`/usuarios/:uid`): tarjeta de score + gráfico de evolución. |
| `HistorialUsuariosPage.tsx` | Pestaña "Con historial" (`/historial`): uids con historial cerrado en Postgres. |
| `ThresholdsConfigPage.tsx` | Configuración de umbrales (`/umbrales`). Envuelve `ThresholdsForm`. |
| `SystemHealthPage.tsx` | Estado del sistema (`/salud`): status global, artefactos, Redis. |

### Componentes — `src/components/`

| Archivo | Qué hace |
|---|---|
| `RiskBadge.tsx` | Pastilla de nivel con estilo, etiqueta e ícono; `null` → "Sin datos" (`RiskBadge.tsx:27-28`). |
| `CoverageBadge.tsx` | Pastilla de cobertura completa/parcial/sin_score. |
| `UserScoreCard.tsx` | Tarjeta con el score numérico grande, badges y `accion_sugerida`. |
| `RiskTimeline.tsx` | `LineChart` de recharts, eje Y fijo en `[0, 100]` (`RiskTimeline.tsx:12`), colores por CSS custom properties. |
| `ThresholdsForm.tsx` | Estado local + validación zod previa + submit (`ThresholdsForm.tsx:35-52`); `handleRangeChange` propaga los límites a los niveles vecinos para mantener contigüidad (`ThresholdsForm.tsx:16-33`). |
| `ThresholdRangeEditor.tsx` | Una fila de rango `[low, high)`, con `lowDisabled` para `bajo`. |
| `LoadingState.tsx` | Spinner + etiqueta. |
| `ErrorState.tsx` | Mensaje de error + botón "Reintentar". |
| `HealthArtifactList.tsx` | Lista OK/FALLA a partir del dict `detalle` de `/health`. |
| `ThemeToggle.tsx` | Alterna tema; persiste en `localStorage` bajo la clave `ueba-theme`, default oscuro (`ThemeToggle.tsx:5-10`). |

### Tipos — `src/types/`

| Archivo | Qué hace |
|---|---|
| `schemas.ts` | Todos los schemas zod, `NIVEL_ORDEN` (`schemas.ts:54`) y `UmbralesConfigWithRulesSchema` (`schemas.ts:66-91`), que replica `_validate_umbrales` del backend. |
| `index.ts` | Reexporta los tipos vía `z.infer<>` + dos uniones escritas a mano: `Nivel` y `Cobertura` (`index.ts:14-15`). |

---

## 3. Flujo de ejecución principal

### 3.0 Arranque

- Dev: `npm run dev` → `vite` (puerto 5173). **Sin proxy**, así que las llamadas van
  cross-origin a `VITE_API_URL` y dependen de que la API mande headers CORS
  (`SCORING_CORS_ORIGINS`, default `http://localhost:5173`).
- Build: `npm run build` → `tsc -b && vite build`. Lint: `npm run lint` → `oxlint`.
- Docker: `docker_config/docker-compose.yml:38-47` define un servicio `frontend`
  (`node:lts-alpine`, bind-mount de `../frontend`, `npm install && npm run dev -- --host`,
  puerto 5173, `VITE_API_URL=http://localhost:8001`). **No pasa `VITE_SCORING_API_KEY`.**

Árbol de render: `main.tsx` → `StrictMode` → `App` → `QueryClientProvider` → `BrowserRouter`
→ `Navbar` (4 `NavLink` + `ThemeToggle`) + `<main>` → `Routes` (`App.tsx:58-64`):

```
/                 → UsersListPage
/usuarios/:uid    → UserDetailPage
/historial        → HistorialUsuariosPage
/umbrales         → ThresholdsConfigPage
/salud            → SystemHealthPage
```

`/usuarios/:uid` no tiene entrada en la barra de navegación: se llega por link desde el
listado (`UsersListPage.tsx:76`) o desde el historial (`HistorialUsuariosPage.tsx:47`).

Toda llamada pasa por `request()` (`client.ts:15-29`): arma la URL como
`${VITE_API_URL}${path}`, agrega `Content-Type: application/json` y `X-API-Key` solo si la
key existe (`client.ts:20`), y si la respuesta no es `ok` lanza `ApiError(status, detail)`
leyendo el campo `detail` de FastAPI (`client.ts:24-27`). Si es `ok`, valida el body con el
schema zod correspondiente (`client.ts:28`).

### 3.1 Vista live — `/` (respaldada por Redis)

`useUsersList({limit: 100, offset: 0})` (`UsersListPage.tsx:24`) → `GET /usuarios?limit=100&offset=0`,
repoll cada 7 s. El backend enumera las claves de Redis y devuelve, por uid, el último
snapshot (`nivel_sugerido`, `cobertura`, `ultima_actividad`).

La página filtra por nivel y ordena `critico → alto → medio → bajo → sin nivel` en un
`useMemo` (`UsersListPage.tsx:26-34`, pesos en `UsersListPage.tsx:11`). Las filas de
`critico` y `alto` llevan una barra de acento a la izquierda (`UsersListPage.tsx:13-18`).

### 3.2 Detalle de usuario — `/usuarios/:uid`

Dos queries en paralelo (`UserDetailPage.tsx:12-13`):

- `useUserScore(uid)` → `GET /usuarios/{uid}/score` (Redis, snapshot vivo). 404 si el uid
  nunca tuvo eventos; el hook no reintenta ante 404.
- `useUserHistorial(uid)` → `GET /usuarios/{uid}/historial` (Postgres, días cerrados).

El gráfico se arma en `UserDetailPage.tsx:18-28`: filtra los puntos con score `null`, invierte
el orden (el backend devuelve más reciente primero) y, **si no hay historial**, cae a un único
punto sintético etiquetado `"Actual"` con el score vivo. El texto de
`UserDetailPage.tsx:48-51` explica que el punto de hoy es provisional.

Solo el estado de la query de *score* controla loading y error (`UserDetailPage.tsx:15-16`).

### 3.3 Vista historial — `/historial` (respaldada por Postgres)

`useUsuariosHistorial()` (`HistorialUsuariosPage.tsx:7`) → `GET /usuarios/historial`, repoll
cada 7 s. El backend devuelve `{items, total, postgres_ok}` y degrada a
`postgres_ok: false` con **status 200** cuando Postgres no responde.

Por eso esta página tiene **tres** estados en vez de dos (`HistorialUsuariosPage.tsx:9-18`):

```
isPending        → LoadingState
isError          → ErrorState(mensaje de transporte)
!data.postgres_ok → ErrorState("Postgres no disponible: no se pudo consultar el historial.")
```

La tabla tiene una sola columna (uid) porque `UsuarioHistorialItemSchema`
(`schemas.ts:29-31`) solo trae `uid`, replicando `UsuarioHistorialItem` del backend. El texto
de `HistorialUsuariosPage.tsx:28-31` explica por qué esta lista puede diferir del listado
operacional: un uid reseteado en Redis conserva su historial en Postgres.

### 3.4 Escritura — `/umbrales`

Único flujo de escritura del dashboard:

```
ThresholdsConfigPage (useUmbrales → GET /config/umbrales)
  → ThresholdsForm (estado local, contigüidad automática)
  → submit: UmbralesConfigWithRulesSchema.safeParse (validación cliente)
  → save.mutateAsync → PUT /config/umbrales
  → onSuccess: queryClient.setQueryData(['umbrales'], data)
```

`handleRangeChange` (`ThresholdsForm.tsx:16-33`) propaga el límite modificado al nivel vecino
para no dejar huecos; `bajo.low` está bloqueado (`ThresholdsForm.tsx:63`). La validación
cliente (`schemas.ts:66-91`) replica las cuatro reglas del backend: empezar en 0, `low < high`,
contigüidad, y `critico.high >= 100`. La API revalida y devuelve 400 si falla.

### 3.5 Estado del sistema — `/salud`

`useHealth()` → `GET /health` (endpoint sin auth en el backend), repoll cada 7 s. Muestra
`status` (`healthy`/`degraded`), `artefactos_cargados`, `redis_ok`, y la lista de artefactos
del dict `detalle` (`SystemHealthPage.tsx:46`).

---

## 4. Dependencias externas

### Librerías

Producción: `@tanstack/react-query` ^5, `react` / `react-dom` ^19, `react-router-dom` ^7,
`zod` ^4, `recharts` ^3, `lucide-react` ^1.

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
| `VITE_API_URL` | `client.ts:3` | **ninguno** | Base de todas las URLs. Si falta, cada request va a `"undefined/health"`. |
| `VITE_SCORING_API_KEY` | `client.ts:4` | opcional | Se manda como `X-API-Key` solo si es truthy (`client.ts:20`). |

Ambas se leen **una vez al cargar el módulo**, no por request. Vite las hornea en el bundle,
por lo que la key es visible en devtools; `.env.example` lo documenta explícitamente.

URLs base hardcodeadas fuera de `.env`: `docker_config/docker-compose.yml:45`.

### Comunicación con las otras carpetas

| Contraparte | Medio | Detalle |
|---|---|---|
| `api/app/scoring/` | HTTP saliente | 6 lecturas + 1 escritura (ver §3). Requiere que la API tenga `SCORING_CORS_ORIGINS` incluyendo el origen del dashboard. |
| `agent/` | **Ninguno directo** | Influencia indirecta: `PUT /config/umbrales` cambia los umbrales que determinan el `nivel_sugerido` que dispara el enforcement en el agente. |
| `scripts/` | **Ninguno** | |

### Endpoints de la API que el dashboard nunca llama

`POST /eventos` y `POST /usuarios/{uid}/reset` (`api/app/scoring/routes.py:31`,
`api/app/scoring/routes.py:52`), ambos del tier admin.

---

## 5. Estado y persistencia

| Estado | Dónde | Vida |
|---|---|---|
| Caché de queries (`usuarios`, `userScore`, `userHistorial`, `usuariosHistorial`, `umbrales`, `health`) | Memoria del navegador, `QueryClient` de `App.tsx:11` | Hasta recargar la página. `staleTime = 7000` en todas las queries con polling; `useUmbrales` no define `staleTime`. |
| `filtro` de nivel | `useState` en `UsersListPage.tsx:23` | Hasta desmontar la página. Se pierde al navegar. |
| `umbrales`, `errors`, `status` del formulario | `useState` en `ThresholdsForm.tsx:12-14` | Hasta desmontar. |
| Preferencia de tema | `localStorage["ueba-theme"]` (`ThemeToggle.tsx:5`, `ThemeToggle.tsx:17`) | **Permanente**, hasta que se limpie el storage del navegador. |
| Atributo `data-theme` del `<html>` | DOM (`ThemeToggle.tsx:16`) | Por sesión de página. |

**El dashboard no tiene ninguna persistencia propia del lado servidor.** Todo lo que muestra
vive en Redis o Postgres, del lado de la API. El `QueryClient` se construye a nivel de módulo
(`App.tsx:11`), así que su caché es única para toda la app y sobrevive a los cambios de ruta.

`dist/` existe como build estático, pero está desactualizado (ver §8).

---

## 6. Puntos de configuración

### Variables de entorno

`VITE_API_URL` y `VITE_SCORING_API_KEY` (ver §4). No hay más: el resto es constante en código.

### Constantes configurables solo editando código

| Valor | Dónde | Default |
|---|---|---|
| Intervalo de polling | `lib/queryConfig.ts:4` | `7000` ms, compartido por 5 de las 6 queries |
| Tamaño de página del listado | `UsersListPage.tsx:24` | `{limit: 100, offset: 0}`, hardcodeado |
| Tema inicial | `ThemeToggle.tsx:9` | `'dark'` si no hay nada en `localStorage` |
| Dominio del eje Y del gráfico | `RiskTimeline.tsx:12` | `[0, 100]` |
| Orden y pesos de niveles | `schemas.ts:54`, `UsersListPage.tsx:11` | `bajo, medio, alto, critico` |

### Configuración en caliente desde la UI

**Solo los umbrales de nivel**, vía `/umbrales` → `PUT /config/umbrales`. Es la única
superficie de escritura de todo el dashboard. Su efecto sobre el enforcement del agente y el
hecho de que el reset de un uid **no** los revierte están cubiertos en
[DEMO.md](../../DEMO.md).

### Sin flags de CLI

El dashboard no tiene argumentos propios; lo configurable por línea de comandos es lo que
expone Vite (`--host`, `--port`, etc.), como usa `docker-compose.yml:43`.

### Uso normal vs. demo

Nada en `frontend/` es exclusivo de demo: las cinco vistas son funcionalidad de producción.
Lo que sí es un **valor** de demo, no un mecanismo, es bajar el umbral de `alto` desde
`/umbrales` durante la demostración — ver [DEMO.md](../../DEMO.md).

---

## 7. Manejo de errores y modos degradados

**Aclaración de alcance:** el frontend no tiene "modos degradados" en el sentido de la API
(no hay stand-in de Redis, ni fail-open de auth, ni escritura que se trague silenciosamente).
Lo que existe es manejo de estados de query y propagación de errores de transporte. Se
documenta en esos términos.

### Patrón común

Las cinco páginas usan el mismo triaje antes de renderizar contenido:

```tsx
if (isPending) return <LoadingState label="..." />
if (isError)   return <ErrorState message={(error as Error).message} onRetry={refetch} />
```

(`UsersListPage.tsx:36-37`, `UserDetailPage.tsx:15-16`, `HistorialUsuariosPage.tsx:9-10`,
`ThresholdsConfigPage.tsx:9-10`, `SystemHealthPage.tsx:10-11`.)

Como el chequeo de `isError` ocurre **antes** de renderizar contenido, un fallo de refetch en
segundo plano reemplaza la tabla ya visible por la tarjeta de error: no se sigue mostrando el
último dato conocido.

### Por tipo de falla

| Falla | Comportamiento |
|---|---|
| API caída / error de red | `fetch` rechaza → TanStack Query reintenta (3 veces por default; 2 y sin reintento ante 404 en `useUserScore`) → `ErrorState` con el mensaje del `TypeError` de fetch. |
| Respuesta HTTP no-ok | `ApiError(status, detail ?? statusText)` (`client.ts:24-27`), leyendo el campo `detail` de FastAPI. |
| 401 / 403 (key ausente o incorrecta) | Se trata como cualquier error: `ErrorState` con el detalle de la API. No hay pantalla ni mensaje específico de autenticación. |
| 404 en `GET /usuarios/{uid}/score` (uid sin eventos) | `useUserScore.ts:13` corta el reintento, pero la página muestra el `ErrorState` genérico: no hay un mensaje tipo "usuario sin actividad todavía". |
| **Cambio de forma en la respuesta** | `schema.parse` (`client.ts:28`) lanza un `ZodError`, que **no** es `ApiError`. Las páginas renderizan `(error as Error).message`, y en zod v4 ese mensaje es un JSON multilínea que se vuelca crudo dentro del `ErrorState`. |
| Postgres caído (200 con `postgres_ok: false`) | Manejado explícitamente **solo** en `/historial` (`HistorialUsuariosPage.tsx:11-18`). |
| Postgres caído en el detalle de usuario | **Silencioso**: `UserDetailPage.tsx:18` usa `historial.data?.items ?? []`, así que el gráfico cae al punto único "Actual" sin ningún aviso. |
| Fallo al guardar umbrales | `ThresholdsForm.tsx:48-51` captura la rechazo de `onSave` y lo muestra en la lista de errores del formulario. |
| Validación de umbrales inválida antes de enviar | `safeParse` (`ThresholdsForm.tsx:37-42`) muestra los mensajes sin llegar a la API. |
| `VITE_API_URL` sin definir | No hay guarda: las URLs quedan como `"undefined/health"` y todas las queries fallan con error de red. |

Botón **Reintentar** en `ErrorState.tsx:9-17`, cableado a `refetch` de la query
correspondiente.

---

## 8. Observaciones e inconsistencias detectadas

Sin corregir.

1. **`frontend/README.md` es la plantilla intacta de Vite/Oxlint.** Habla de React Compiler y
   `oxlint-tsgolint`; no menciona el dashboard UEBA, ni las variables de entorno, ni la API
   que necesita. La documentación real de setup del frontend está en `README.md:53-67`.

2. **Duplicación entre `types/index.ts` y `types/schemas.ts`.** `index.ts:14-15` escribe a
   mano `Nivel` y `Cobertura` como uniones de literales, mientras `schemas.ts:3-4` ya define
   `NivelSchema` y `CoberturaSchema`, cuyo `z.infer` es idéntico. Dos fuentes de verdad que
   hay que editar juntas.

3. **Tipos exportados sin ningún consumidor.** `UsuarioResumen` (`index.ts:18`),
   `UsuarioHistorialItem` (`index.ts:20`) y `HistorialScoreItem` (`index.ts:22`) no se
   importan en ningún lado. `RiskTimelinePoint` (`RiskTimeline.tsx:3`) se exporta pero solo se
   usa dentro de su propio archivo.

4. **El listado está fijado en 100 uids y no hay paginación.** `UsersListPage.tsx:24` pasa
   `{limit: 100, offset: 0}` sin controles de siguiente/anterior, pero
   `UsersListPage.tsx:43` muestra `data.total`, que es el total real de uids en Redis. Con más
   de 100 usuarios el encabezado y la tabla se contradicen en silencio. La API admite hasta
   200 (`api/app/scoring/routes.py:96`).

5. **Los errores del historial se tragan en el detalle de usuario.**
   `UserDetailPage.tsx:15-16` condiciona el render solo al estado de la query de *score*;
   `UserDetailPage.tsx:18` usa `historial.data?.items ?? []`. Con Postgres caído el gráfico se
   degrada a un punto sin aviso. Es inconsistente con el manejo explícito de `postgres_ok` en
   `/historial`.

6. **Los parámetros `desde` / `hasta` / `limit` de `/usuarios/{uid}/historial` nunca se
   usan.** La API los acepta (`api/app/scoring/routes.py:58-60`) pero `historial.ts:6` no
   manda ninguno, así que el gráfico es siempre el default de 90 días y no hay selector de
   rango en la UI.

7. **`ErrorState` pasa el evento de click a `refetch`.** `ErrorState.tsx:12` hace
   `onClick={onRetry}` con `onRetry = refetch`, por lo que `refetch(options?)` de TanStack v5
   recibe un `MouseEvent` como bolsa de opciones. Hoy no rompe nada, pero el tipo declarado
   `onRetry?: () => void` (`ErrorState.tsx:3`) no describe lo que realmente pasa.

8. **`/usuarios/historial` hace polling cada 7 s contra Postgres.**
   `useUsuariosHistorial.ts:9` usa el mismo intervalo que las vistas de Redis, aunque esos
   datos solo cambian al cerrar un día. Cada pestaña abierta mantiene un loop de consultas a
   Supabase cada 7 segundos.

9. **El estado de error de la mutación nunca llega a la página.**
   `ThresholdsConfigPage.tsx:17-19` hace `await save.mutateAsync(config)`; el rechazo lo
   captura `ThresholdsForm.tsx:48-51`. Funciona, pero `save.isError` y `save.error` quedan sin
   usar: hay dos caminos de error posibles y solo uno está cableado.

10. **`frontend/dist/` es un build viejo sin trackear**, anterior a
    `HistorialUsuariosPage.tsx`. Servir ese `dist/` daría un dashboard sin la pestaña
    "Con historial".

11. **El feature `/historial` está sin commitear.** `HistorialUsuariosPage.tsx`,
    `useUsuariosHistorial.ts` y `usuariosHistorial.ts` figuran como untracked, mientras
    `App.tsx`, `types/index.ts` y `types/schemas.ts` están modificados sin stagear.

12. **`PUT /config/umbrales` solo exige el tier de lectura.** `api/app/scoring/routes.py:121`
    usa `require_api_key`, y esa key la hornea Vite en el bundle. Cualquiera con devtools
    puede reescribir los umbrales globales que gobiernan el enforcement del agente.
    Detallado en [arquitectura_api.md](arquitectura_api.md).

13. **El servicio `frontend` de Docker no pasa `VITE_SCORING_API_KEY`**
    (`docker_config/docker-compose.yml:44-45`): contra una API con `SCORING_API_KEY` seteada,
    todas las queries darían 401. Además apunta a `http://localhost:8001`, que el servicio
    `api` del mismo compose no publica (mapea `8000:8000`).

14. **`README.md:13` describe el frontend como dashboard de "Risk Visualization and alert
    management"**; no existe ninguna UI de gestión de alertas — ni acuse, ni asignación, ni
    cierre. Lo único accionable es la edición de umbrales.

15. **Sin tests y sin runner de tests.** No hay Vitest, Jest ni Testing Library en
    `package.json`, ni ningún archivo `.test.tsx` en `src/`.

16. **Sin `ErrorBoundary`.** Una excepción de render (por ejemplo un `cobertura` inesperado
    que indexe `STYLES` en `CoverageBadge.tsx:17`) deja la pantalla en blanco sin fallback.

17. **No hay marcadores `TODO` / `FIXME` / `HACK` en `frontend/src`.**
