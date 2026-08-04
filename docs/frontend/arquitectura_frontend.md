# Arquitectura actual — `frontend/` (dashboard)

Relevamiento del código tal como está hoy. Documento de análisis, no documentación oficial
del proyecto. Para el historial de cambios por ronda de trabajo, ver
[ronda2_agente_cambios.md](../agente/ronda2_agente_cambios.md).

Stack: React 19 + TypeScript + Vite 8 + Tailwind 4, con TanStack Query v5, React Router v7,
zod v4, recharts v3 y lucide-react. Sin tests.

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
evolución y explicación XAI, listado de usuarios con historial en Postgres, historial de
cambios de política en `/auditoria`, estado de salud del sistema), y expone **tres**
superficies de escritura, todas en `/umbrales`: edición de umbrales de nivel, edición del
mapeo nivel→acción (`AccionesForm`), y edición de la periodicidad de reentrenamiento.
(Corregido 2026-08-04 — decía "dos", ya estaba desactualizado antes de esta sesión: no
contaba el mapeo nivel→acción, y tampoco contaba `/alertas`/`/auditoria` como superficies de
lectura nuevas.)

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

Excluidos: `node_modules/`, `dist/` (ya no existe, ver §8), `frontend/README.md` (ver §8).

### Arranque y configuración

| Archivo | Qué hace |
|---|---|
| `frontend/index.html` | Shell HTML, título "UEBA Dashboard", monta `/src/main.tsx`. |
| `frontend/vite.config.ts` | 7 líneas. Solo los plugins `react()` y `tailwindcss()`. **Sin proxy, sin config de server, sin alias de paths.** |
| `frontend/src/main.tsx` | `createRoot(...).render(<StrictMode><App/></StrictMode>)`. |
| `frontend/src/App.tsx` | `QueryClient` (`App.tsx:11`, sin opciones por defecto), `Navbar` (`App.tsx:20-50`), y `App` con `BrowserRouter` + 5 rutas (`App.tsx:52-69`). Sin ruta catch-all `*`. |
| `frontend/src/index.css` | Import de fuentes, `@import "tailwindcss"`, tokens de diseño como custom properties para tema oscuro (`:root`) y claro (`:root[data-theme='light']`), y mapeo a `@theme` de Tailwind. |
| ⚠️ `frontend/src/lib/queryConfig.ts` | **No existe** (ver precondición al inicio del documento). Debería exportar `POLL_INTERVAL_MS = 7000`; 5 hooks lo importan igual y el build falla. |
| `frontend/src/vite-env.d.ts` | Tipa `VITE_API_URL` (obligatoria) y `VITE_SCORING_API_KEY` (opcional). |
| `frontend/.env.example` | Plantilla de las 2 env vars de Vite + advertencia de que la key queda horneada en el bundle. |
| `frontend/.oxlintrc.json` | Config de oxlint — plantilla de Vite sin modificar (2 reglas: `react/rules-of-hooks`, `react/only-export-components`). |
| `frontend/tsconfig.json` / `tsconfig.app.json` / `tsconfig.node.json` | Config de TypeScript. `tsconfig.app.json` **no activa `strict`**. |
| `frontend/public/favicon.svg` | Ícono del sitio, referenciado en `index.html`. |
| `frontend/public/icons.svg` | Código muerto: sprite de íconos sociales (Bluesky) de la plantilla de Vite, sin referencias en `src/` (ver §8). |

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
| `acciones.ts` | **Nuevo.** `getAcciones()` y `putAcciones(config)` → `GET`/`PUT /config/acciones`, calco exacto de `umbrales.ts`. |
| `reentrenamiento.ts` | **Nuevo.** `getReentrenamiento()` (`:5`) y `putReentrenamiento(periodoDias)` (`:9`) → `GET`/`PUT /config/reentrenamiento`. `putReentrenamiento` manda **solo** `{periodo_dias}`, un body parcial respecto del schema de respuesta (ver §8). |

### Hooks — `src/hooks/` (todos TanStack Query)

| Archivo | Qué hace |
|---|---|
| `useHealth.ts` | `useQuery(['health'])`, polling 7 s. |
| `useUsersList.ts` | `useQuery(['usuarios', params])`, polling 7 s. |
| `useUserScore.ts` | `useQuery(['userScore', uid])`, polling 7 s, con `retry` custom: **no reintenta ante 404** y corta en 2 intentos (`useUserScore.ts:12-15`). |
| `useUserHistorial.ts` | `useQuery(['userHistorial', uid])`, polling 7 s. |
| `useUsuariosHistorial.ts` | `useQuery(['usuariosHistorial'])`, polling 7 s. |
| `useUmbrales.ts` | `useQuery(['umbrales'])` **sin polling** + `useMutation` que en `onSuccess` escribe la respuesta directo en la caché (`useUmbrales.ts:9`). Devuelve `{ ...query, save }`. |
| `useAcciones.ts` | **Nuevo.** Calco exacto de `useUmbrales.ts` para `['acciones']`. Devuelve `{ ...query, save }`. |
| `useReentrenamiento.ts` | **Nuevo.** Calco exacto de `useUmbrales.ts` para `['reentrenamiento']`: sin polling, `useMutation` con `setQueryData` en `onSuccess`. Devuelve `{ ...query, save }`. |

### Páginas — `src/pages/`

| Archivo | Qué hace |
|---|---|
| `UsersListPage.tsx` | Vista principal (`/`). Tabla de uids con nivel, cobertura, **columna "Acción"** (`accion_sugerida`, `UsersListPage.tsx:65,84`, agregada 2026-08-03, no estaba documentada) y última actividad; filtro por nivel y ordenamiento, ambos del lado del cliente (`UsersListPage.tsx:26-34`). |
| `UserDetailPage.tsx` | Detalle de un uid (`/usuarios/:uid`): tarjeta de score + explicación XAI + gráfico de evolución. |
| `HistorialUsuariosPage.tsx` | Pestaña "Con historial" (`/historial`): uids con historial cerrado en Postgres. |
| `AlertsPage.tsx` | **No documentada hasta 2026-08-04.** Vista de alertas (`/alertas`), tabla similar a `UsersListPage` con columna "Acción" (`AlertsPage.tsx:48,74-76`), consume `GET /usuarios`. |
| `ThresholdsConfigPage.tsx` | Configuración de umbrales (`/umbrales`). Envuelve `ThresholdsForm` y, en secciones separadas, `AccionesForm` (mismo triaje manual `data ? <Form/> : <p>...</p>` que `RetrainingPeriodForm`) **y** `RetrainingPeriodForm` con un triaje de estados propio, distinto al del resto de la página (ver §7). |
| `AuditoriaPage.tsx` | **No documentada hasta 2026-08-04.** Historial de cambios de política (`/auditoria`, RF-17), consume `GET /config/auditoria` vía `frontend/src/lib/auditLog.ts` (migrado de `sessionStorage` a la API). |
| `SystemHealthPage.tsx` | Estado del sistema (`/salud`): status global, artefactos, Redis. |

### Componentes — `src/components/`

| Archivo | Qué hace |
|---|---|
| `RiskBadge.tsx` | Pastilla de nivel con estilo, etiqueta e ícono; `null` → "Sin datos" (`RiskBadge.tsx:27-28`). |
| `CoverageBadge.tsx` | Pastilla de cobertura completa/parcial/sin_score. |
| `UserScoreCard.tsx` | Tarjeta con el score numérico grande, badges y `accion_sugerida`, más un bloque XAI "Por qué: …" cuando `explicacion` no está vacía (`UserScoreCard.tsx:14-21`, `:46-50`). |
| `RiskTimeline.tsx` | `LineChart` de recharts, eje Y fijo en `[0, 100]` (`RiskTimeline.tsx:12`), colores por CSS custom properties. |
| `ThresholdsForm.tsx` | Estado local + validación zod previa + submit (`ThresholdsForm.tsx:35-52`); `handleRangeChange` propaga los límites a los niveles vecinos para mantener contigüidad (`ThresholdsForm.tsx:16-33`). |
| `AccionesForm.tsx` | **Nuevo.** 4 `<select>` (uno por nivel de `NIVEL_ORDEN`), opciones = `ACCION_ID_VALUES` (4 valores canónicos). Mismo esqueleto de estado/status/errores que `ThresholdsForm`, sin lógica de contigüidad (no aplica a un mapeo nivel→string). Validación con `AccionesConfigSchema.safeParse`. |
| `ThresholdRangeEditor.tsx` | Una fila de rango `[low, high)`, con `lowDisabled` para `bajo`. |
| `RetrainingPeriodForm.tsx` | **Nuevo.** Input numérico + validación de rango **manual** (`:16-22`, sin zod, único formulario del proyecto así) + estados idle/saving/success/error. |
| `LoadingState.tsx` | Spinner + etiqueta. |
| `ErrorState.tsx` | Mensaje de error + botón "Reintentar". |
| `HealthArtifactList.tsx` | Lista OK/FALLA a partir del dict `detalle` de `/health`. |
| `ThemeToggle.tsx` | Alterna tema; persiste en `localStorage` bajo la clave `ueba-theme`, default oscuro (`ThemeToggle.tsx:5-10`). |

### Tipos — `src/types/`

| Archivo | Qué hace |
|---|---|
| `schemas.ts` | Todos los schemas zod, incluidos `FeatureContribucionSchema` (`:6-10`) y `ReentrenamientoConfigSchema` (`:100-104`, nuevos), `NIVEL_ORDEN` (`schemas.ts:61`), `UmbralesConfigWithRulesSchema` (`schemas.ts:73-98`, replica `_validate_umbrales` del backend) y las constantes duplicadas `PERIODO_REENTRENAMIENTO_MIN_DIAS`/`MAX_DIAS` (`:106-107`, ver §8). |
| `index.ts` | Reexporta los tipos vía `z.infer<>` (incluidos `FeatureContribucion` y `ReentrenamientoConfig`, nuevos) + dos uniones escritas a mano: `Nivel` y `Cobertura` (`index.ts:16-17`). |

---

## 3. Flujo de ejecución principal

### 3.0 Arranque

- Dev: `npm run dev` → `vite` (puerto 5173). **Sin proxy**, así que las llamadas van
  cross-origin a `VITE_API_URL` y dependen de que la API mande headers CORS
  (`SCORING_CORS_ORIGINS`, default `http://localhost:5173`).
- Build: `npm run build` → `tsc -b && vite build`. Lint: `npm run lint` → `oxlint`.
- Docker: `docker_config/docker-compose.yml:38-47` define un servicio `frontend`
  (`node:lts-alpine`, bind-mount de `../frontend`, `npm install && npm run dev -- --host`,
  puerto 5173, `VITE_API_URL=http://localhost:8001`). Corregido 2026-08-04 — el dato anterior
  era al revés: compose sí reenvía `VITE_SCORING_API_KEY` (`docker-compose.yml:46`), pero esa
  variable ya es **código muerto** en el frontend actual (superada por
  `VITE_SCORING_ADMIN_KEY`, ver §8/`docs/frontend/umbrales_login_gate_reversion.md`).
  **`VITE_SCORING_ADMIN_KEY`, la que el código realmente usa, no se reenvía** — los 3
  `PUT /config/*` quedarían sin `X-API-Key` (403) si se prueba el stack dockerizado
  end-to-end contra una API con `SCORING_ADMIN_KEY` configurada. No verificado con una corrida
  real del contenedor en esta sesión, solo lectura del compose.

Árbol de render: `main.tsx` → `StrictMode` → `App` → `QueryClientProvider` → `BrowserRouter`
→ `Navbar` (6 `NavLink` + `ThemeToggle`, actualizado 2026-08-04 — eran 4 antes de `/alertas` y
`/auditoria`) + `<main>` → `Routes` (`App.tsx:69-76`):

```
/                 → UsersListPage
/usuarios/:uid    → UserDetailPage
/historial        → HistorialUsuariosPage
/alertas          → AlertsPage        (agregado, no documentado hasta 2026-08-04)
/umbrales         → ThresholdsConfigPage
/auditoria        → AuditoriaPage     (agregado, no documentado hasta 2026-08-04 — RF-17)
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

- `useUserScore(uid)` → `GET /usuarios/{uid}/score` (Redis, snapshot vivo, ahora incluye
  `explicacion`). 404 si el uid nunca tuvo eventos; el hook no reintenta ante 404.
- `useUserHistorial(uid)` → `GET /usuarios/{uid}/historial` (Postgres, días cerrados).

`UserScoreCard` recibe `explicacion={data.explicacion}` (`UserDetailPage.tsx:44`, nuevo) y
renderiza el bloque XAI "Por qué: …" cuando la lista no está vacía.

El gráfico se arma en `UserDetailPage.tsx:18-28`: filtra los puntos con score `null`, invierte
el orden (el backend devuelve más reciente primero) y, **si no hay historial**, cae a un único
punto sintético etiquetado `"Actual"` con el score vivo. El texto de
`UserDetailPage.tsx:49-52` explica que el punto de hoy es provisional.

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
(`schemas.ts:36-38`) solo trae `uid`, replicando `UsuarioHistorialItem` del backend. El texto
de `HistorialUsuariosPage.tsx:28-31` explica por qué esta lista puede diferir del listado
operacional: un uid reseteado en Redis conserva su historial en Postgres.

### 3.4 Escritura de umbrales — `/umbrales`

```
ThresholdsConfigPage (useUmbrales → GET /config/umbrales)
  → ThresholdsForm (estado local, contigüidad automática)
  → submit: UmbralesConfigWithRulesSchema.safeParse (validación cliente)
  → save.mutateAsync → PUT /config/umbrales
  → onSuccess: queryClient.setQueryData(['umbrales'], data)
```

`handleRangeChange` (`ThresholdsForm.tsx:16-33`) propaga el límite modificado al nivel vecino
para no dejar huecos; `bajo.low` está bloqueado (`ThresholdsForm.tsx:63`). La validación
cliente (`schemas.ts:73-98`) replica las cuatro reglas del backend: empezar en 0, `low < high`,
contigüidad, y `critico.high >= 100`. La API revalida y devuelve 400 si falla.
`save.isError`/`save.error` de la mutación nunca se leen en `ThresholdsConfigPage.tsx:20-22`
(el único camino de error cableado es el `catch` dentro de `ThresholdsForm`, ver §8).

### 3.5 Estado del sistema — `/salud`

`useHealth()` → `GET /health` (endpoint sin auth en el backend), repoll cada 7 s. Muestra
`status` (`healthy`/`degraded`), `artefactos_cargados`, `redis_ok`, y la lista de artefactos
del dict `detalle` (`SystemHealthPage.tsx:46`).

### 3.6 Escritura de reentrenamiento — `/umbrales` (nuevo)

Segunda sección de la misma página, independiente del formulario de umbrales:

```
ThresholdsConfigPage (useReentrenamiento → GET /config/reentrenamiento)
  → RetrainingPeriodForm (estado local, validación manual de rango, sin zod)
  → onSave → reentrenamiento.save.mutateAsync(periodoDias) → PUT /config/reentrenamiento
  → onSuccess: queryClient.setQueryData(['reentrenamiento'], data)
```

`putReentrenamiento` (`api/reentrenamiento.ts:9-10`) manda **solo** `{periodo_dias}`, un body
parcial respecto de `ReentrenamientoConfigSchema` (que exige también
`reentrenamiento_automatico` y `nota`); funciona porque el modelo Pydantic del backend tiene
defaults para esos dos campos. `RetrainingPeriodForm.tsx:16-22` valida el rango a mano
(`< MIN || > MAX`), no con zod — el único formulario del proyecto que no pasa por
`safeParse`. El triaje de carga/error de esta sección (`ThresholdsConfigPage.tsx:27`,
`:38-43`) no sigue el patrón `LoadingState`/`ErrorState` del resto de la app (ver §7).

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
| `api/app/scoring/` | HTTP saliente | 7 lecturas + 2 escrituras (ver §3). Requiere que la API tenga `SCORING_CORS_ORIGINS` incluyendo el origen del dashboard. |
| `agent/` | **Ninguno directo** | Influencia indirecta: `PUT /config/umbrales` cambia los umbrales que determinan el `nivel_sugerido` que dispara el enforcement en el agente. |
| `scripts/` | **Ninguno** | |

### Endpoints de la API que el dashboard nunca llama

`POST /eventos` y `POST /usuarios/{uid}/reset` (`api/app/scoring/routes.py:42`,
`api/app/scoring/routes.py:70`), ambos del tier admin.

---

## 5. Estado y persistencia

| Estado | Dónde | Vida |
|---|---|---|
| Caché de queries (`usuarios`, `userScore`, `userHistorial`, `usuariosHistorial`, `umbrales`, `acciones`, `reentrenamiento`, `health`) | Memoria del navegador, `QueryClient` de `App.tsx:11` | Hasta recargar la página. `staleTime = 7000` en las queries con polling; `useUmbrales`, `useAcciones` (nuevo) **y** `useReentrenamiento` no definen `staleTime` ni `refetchInterval`. |
| `filtro` de nivel | `useState` en `UsersListPage.tsx:23` | Hasta desmontar la página. Se pierde al navegar. |
| `umbrales`, `errors`, `status` del formulario | `useState` en `ThresholdsForm.tsx:12-14` | Hasta desmontar. `initial` se congela en el primer render: un refetch posterior de la query no lo actualiza (ver §8). |
| `periodoDias`, `error`, `status` del formulario de reentrenamiento | `useState` en `RetrainingPeriodForm.tsx:10-12` | Hasta desmontar. Mismo problema de `initial` congelado. |
| Preferencia de tema | `localStorage["ueba-theme"]` (`ThemeToggle.tsx:5`, `ThemeToggle.tsx:17`) | **Permanente**, hasta que se limpie el storage del navegador. |
| Atributo `data-theme` del `<html>` | DOM (`ThemeToggle.tsx:16`) | Por sesión de página. |

**El dashboard no tiene ninguna persistencia propia del lado servidor.** Todo lo que muestra
vive en Redis o Postgres, del lado de la API. El `QueryClient` se construye a nivel de módulo
(`App.tsx:11`), así que su caché es única para toda la app y sobrevive a los cambios de ruta.

`frontend/dist/` **ya no existe** en el working tree (ver §8: la observación anterior sobre
un build viejo quedó obsoleta).

---

## 6. Puntos de configuración

### Variables de entorno

`VITE_API_URL` y `VITE_SCORING_API_KEY` (ver §4). No hay más: el resto es constante en código.

### Constantes configurables solo editando código

| Valor | Dónde | Default |
|---|---|---|
| Intervalo de polling | `lib/queryConfig.ts:4` (archivo ausente, ver §8) | `7000` ms, compartido por 5 de las 7 queries |
| Tamaño de página del listado | `UsersListPage.tsx:24` | `{limit: 100, offset: 0}`, hardcodeado |
| Tema inicial | `ThemeToggle.tsx:9` | `'dark'` si no hay nada en `localStorage` |
| Dominio del eje Y del gráfico | `RiskTimeline.tsx:12` | `[0, 100]` |
| Orden y pesos de niveles | `schemas.ts:61`, `UsersListPage.tsx:11` | `bajo, medio, alto, critico` |
| Rango válido de periodicidad de reentrenamiento | `schemas.ts:106-107` (nuevo) | `1..365` días — duplica `PERIODO_REENTRENAMIENTO_MIN_DIAS`/`MAX_DIAS` de `config_store.py` del backend |

### Configuración en caliente desde la UI

**Dos**, no una: los umbrales de nivel (`/umbrales` → `PUT /config/umbrales`) y la
periodicidad de reentrenamiento (`/umbrales` → `PUT /config/reentrenamiento`, nuevo). El
efecto de los umbrales sobre el enforcement del agente y el hecho de que el reset de un uid
**no** los revierte están cubiertos en [DEMO.md](../../DEMO.md). La periodicidad de
reentrenamiento no tiene efecto ejecutable — ver §3.6 y
[docs/xai_y_reentrenamiento.md](../api/xai_y_reentrenamiento.md).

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
`ThresholdsConfigPage.tsx:12-13`, `SystemHealthPage.tsx:10-11`.)

Como el chequeo de `isError` ocurre **antes** de renderizar contenido, un fallo de refetch en
segundo plano reemplaza la tabla ya visible por la tarjeta de error: no se sigue mostrando el
último dato conocido.

**La sección de reentrenamiento en `/umbrales` no sigue este patrón.**
`ThresholdsConfigPage.tsx:27-43` usa un triaje ad-hoc: `reentrenamiento.data ? … : …`, sin
pasar por `LoadingState`/`ErrorState`. El estado de carga es el literal
`'Cargando periodicidad...'` (`:41`) y el de error es `(reentrenamiento.error as Error).message`
en texto plano (`:40`), **sin botón "Reintentar"** — a diferencia de las cinco páginas de
arriba y de la sección de umbrales en la misma página.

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
| Fallo al cargar periodicidad de reentrenamiento | Texto plano sin `ErrorState` ni "Reintentar" (`ThresholdsConfigPage.tsx:38-43`, ver arriba). |
| Fallo al guardar periodicidad de reentrenamiento | `RetrainingPeriodForm.tsx:28-31` captura el rechazo y lo muestra en un párrafo de error del formulario. |
| Validación de periodicidad inválida antes de enviar | Comparación manual `< MIN \|\| > MAX` (`RetrainingPeriodForm.tsx:16-22`), no zod. |
| `VITE_API_URL` sin definir | No hay guarda: las URLs quedan como `"undefined/health"` y todas las queries fallan con error de red. |
| `frontend/src/lib/queryConfig.ts` ausente | El repo commiteado no compila ni levanta el dev server (ver precondición al inicio del documento). |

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

4. **El listado está fijado en 100 uids y no hay paginación.** `UsersListPage.tsx:24` pasa
   `{limit: 100, offset: 0}` sin controles de siguiente/anterior, pero
   `UsersListPage.tsx:43` muestra `data.total`, que es el total real de uids en Redis. Con más
   de 100 usuarios el encabezado y la tabla se contradicen en silencio. La API admite hasta
   200 (`api/app/scoring/routes.py:114`).

5. **Los errores del historial se tragan en el detalle de usuario.**
   `UserDetailPage.tsx:15-16` condiciona el render solo al estado de la query de *score*;
   `UserDetailPage.tsx:18` usa `historial.data?.items ?? []`. Con Postgres caído el gráfico se
   degrada a un punto sin aviso. Es inconsistente con el manejo explícito de `postgres_ok` en
   `/historial`.

6. **Los parámetros `desde` / `hasta` / `limit` de `/usuarios/{uid}/historial` nunca se
   usan.** La API los acepta (`api/app/scoring/routes.py:77-80`) pero `historial.ts:6` no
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

9. **El estado de error de la mutación de umbrales nunca llega a la página.**
   `ThresholdsConfigPage.tsx:20-22` hace `await save.mutateAsync(config)`; el rechazo lo
   captura `ThresholdsForm.tsx:48-51`. Funciona, pero `save.isError` y `save.error` quedan sin
   usar: hay dos caminos de error posibles y solo uno está cableado. **El mismo patrón se
   repite en la mutación de reentrenamiento**: `reentrenamiento.save.isError`/`.error`
   tampoco se leen (`ThresholdsConfigPage.tsx:31-33` vs. `RetrainingPeriodForm.tsx:28-31`).

10. ~~`frontend/dist/` es un build viejo sin trackear~~ — **obsoleta**: `frontend/dist/` ya
    no existe en el working tree.

11. ~~El feature `/historial` está sin commitear~~ — **obsoleta**: todo el árbol está
    commiteado (`git status --porcelain` vacío, HEAD `c2d3ed3`). `HistorialUsuariosPage.tsx`,
    `useUsuariosHistorial.ts` y `usuariosHistorial.ts` están trackeados normalmente.

12. **Dos escrituras de política protegidas solo por el tier de lectura, no una.**
    `PUT /config/umbrales` (`api/app/scoring/routes.py:139`) y, ahora también,
    `PUT /config/reentrenamiento` (`api/app/scoring/routes.py:153`) usan `require_api_key`,
    y esa key la hornea Vite en el bundle. Cualquiera con devtools puede reescribir los
    umbrales globales que gobiernan el enforcement del agente (el reentrenamiento hoy no
    tiene efecto ejecutable, pero comparte la misma falla de tier). Detallado en
    [arquitectura_api.md](../api/arquitectura_api.md).

13. **(Resuelto parcialmente, re-abierto 2026-08-04)** El servicio `frontend` de Docker no
    pasaba ninguna API key y el servicio `api` del mismo compose no publicaba el puerto
    correcto. El puerto sí quedó bien (`docker-compose.yml` mapea `"8001:8001"`). La API key
    quedó a medias: compose pasa `VITE_SCORING_API_KEY` (`docker-compose.yml:46`), pero esa
    variable es **código muerto** hoy (el código real lee `VITE_SCORING_ADMIN_KEY`, ver §8) —
    así que el problema original (escrituras sin auth en el frontend dockerizado) sigue sin
    resolverse, solo cambió de síntoma. `src/lib/queryConfig.ts` (hallazgo 18) sigue resuelto.

14. **`README.md:13` describe el frontend como dashboard de "Risk Visualization and alert
    management"**. Parcialmente cierto desde 2026-08-04: existe `/alertas` (`AlertsPage.tsx`)
    como vista dedicada de alertas con columna "Acción", pero sigue sin haber ninguna UI de
    **gestión** — ni acuse, ni asignación, ni cierre de una alerta puntual. Lo único
    accionable en todo el frontend sigue siendo `/umbrales` (umbrales, mapeo nivel→acción,
    periodicidad de reentrenamiento) — visualización de alertas y gestión de alertas no son
    lo mismo, y solo la primera existe.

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
    `ReentrenamientoConfigSchema` (`schemas.ts:100-104`) requiere también
    `reentrenamiento_automatico` y `nota`. Funciona únicamente porque el modelo Pydantic del
    backend (`api/app/scoring/schemas.py:84-91`) tiene defaults para esos dos campos — un
    acoplamiento implícito no documentado en ningún lado.

20. **`initial` se congela en ambos formularios de configuración.** `useState(initial)` en
    `ThresholdsForm.tsx:12` y `RetrainingPeriodForm.tsx:10` toma el valor de la query en el
    primer render; un refetch posterior (p. ej. tras que otra pestaña cambie el valor) no
    actualiza el formulario ya montado.

21. **Constantes de periodicidad de reentrenamiento duplicadas con el backend.**
    `PERIODO_REENTRENAMIENTO_MIN_DIAS`/`MAX_DIAS` (`schemas.ts:106-107`) repiten a mano los
    valores de `config_store.py` del backend; nada verifica que se mantengan sincronizados,
    igual que `NIVEL_ORDEN` (obs. 14 de [arquitectura_api.md](../api/arquitectura_api.md)).

22. **Triaje de carga/error inconsistente dentro de la misma página.** La sección de
    umbrales de `/umbrales` sigue el patrón `LoadingState`/`ErrorState` del resto de la app;
    la sección de reentrenamiento, agregada en el mismo commit, usa un triaje ad-hoc sin
    botón "Reintentar" (`ThresholdsConfigPage.tsx:27`, `:38-43`, ver §7).

23. **`RetrainingPeriodForm` es el único formulario que no valida con zod.** Compara a mano
    contra `PERIODO_REENTRENAMIENTO_MIN_DIAS`/`MAX_DIAS` (`RetrainingPeriodForm.tsx:16-22`),
    mientras `ThresholdsForm` usa `UmbralesConfigWithRulesSchema.safeParse`
    (`ThresholdsForm.tsx:37`).

24. **Sin ruta catch-all `*`.** `App.tsx:69-76` declara solo las 7 rutas conocidas (corregido
    2026-08-04, eran 5 antes de `/alertas`/`/auditoria`); una URL desconocida renderiza el
    `Navbar` con un `<main>` vacío en vez de un 404 propio.

25. **`strict` de TypeScript no está activado.** `frontend/tsconfig.app.json` no incluye
    `"strict": true`.

26. **`frontend/public/icons.svg` es código muerto.** Sprite de íconos sociales (Bluesky) de
    la plantilla de Vite, sin ninguna referencia en `src/` ni en `index.html`.

## Changelog

**2026-08-04** — Este era el doc de arquitectura más desactualizado de los tres: sin tocar
desde el 2026-08-02, se le habían agregado dos rutas/páginas completas (`/alertas`,
`/auditoria`) y una columna (`accion_sugerida` en `UsersListPage`) sin actualizarlo.
Corregido quirúrgicamente: árbol de rutas 5→7 (§3.0), Navbar 4→6 `NavLink`, inventario de
páginas con `AlertsPage.tsx`/`AuditoriaPage.tsx` agregadas (§2), "dos superficies de
escritura" → tres (umbrales/acciones/reentrenamiento, ya estaba desactualizado antes de esta
sesión) (§1), nota de Docker sobre `VITE_SCORING_API_KEY` corregida (compose sí la pasa, pero
es la variable muerta — la viva, `VITE_SCORING_ADMIN_KEY`, no se pasa), hallazgos 13/14/24
re-escopados. **No se re-verificó el resto del documento línea por línea** — ante duda, el
código manda. Ver también [dependencias_upstash_supabase.md](../api/dependencias_upstash_supabase.md)
para el estado de Redis/Postgres (el frontend nunca accede directo a ninguno de los dos).
