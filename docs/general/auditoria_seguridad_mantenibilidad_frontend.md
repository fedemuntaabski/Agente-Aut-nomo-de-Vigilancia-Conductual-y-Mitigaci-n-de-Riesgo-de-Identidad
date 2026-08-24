# Auditoría de seguridad, mantenibilidad, performance y buenas prácticas — `frontend/`

Auditoría 100% read-only sobre `frontend/` (dashboard React 19 + TypeScript + Vite 8 +
Tailwind 4), sin `agent/`/`api/`/notebooks (ya auditados aparte). Sin fixes aplicados —
diagnóstico puro.

## Alcance excluido (decisiones de diseño ya conscientes, no repetidas como hallazgo)

- Login `admin`/`operador` con gate vía `sessionStorage`: la autorización real de
  `PUT /config/*` sigue siendo `X-API-Key` del lado de la API — verificado, el comentario en
  `frontend/src/pages/ThresholdsConfigPage.tsx:46-51` lo deja explícito en el propio código
  ("es solo gate de UX/routing vía sessionStorage... no cambia la autorización real de los
  `PUT /config/*`, que sigue siendo exclusivamente `X-API-Key`"). No se encontró ningún dato
  sensible mostrado condicionado solo a ese gate sin respaldo de la API.
- RF-13 (4 niveles fijos, sin creación de reglas) — sin cambios.
- Rediseño visual — fuera de foco, no se repite feedback de estilo.
- Comentario de `frontend/.env.example` sobre la key horneada en el bundle (distinto del
  comentario sobre el estado del login, ver hallazgo N2 más abajo) — dejado a propósito.
- 72 archivos de `frontend/src` sin huérfanos — no re-relevado.

## Documentos ya existentes usados como base (no se repite lo ya señalado ahí salvo para dar
formato de severidad/costo)

`docs/frontend/arquitectura_frontend.md` (823 líneas, última actualización 2026-08-19),
`hallazgos_frontend_1.md`, `hallazgos_frontend_2.md`, `login_admin_gate_historia.md`.

---

## 1. Seguridad

### 1.1 Manejo de la API key en el cliente — confirmado, sin hallazgo nuevo

`frontend/src/lib/dashboardAuth.ts:1-16`: `getDashboardKey()` resuelve
`sessionStorage.getItem('ueba-dashboard-key') || import.meta.env.VITE_SCORING_ADMIN_KEY`. La
env var se hornea en el bundle de Vite en build time (visible en devtools) — documentado
explícitamente como atajo de dev en `.env.example` y en `arquitectura_frontend.md` obs. 12. No
es hallazgo nuevo. `frontend/src/api/client.ts`: `get()` nunca manda `X-API-Key`; `put()`/`del()`
la mandan en cada llamada vía `getDashboardKey()` (no cacheada a nivel de módulo).

**Severidad:** informativo (ya documentado) · **Costo:** n/a

### 1.2 [NUEVO] Rol `operador` sin distinción real en la UI de `/umbrales`

`readOnly?: boolean` está declarado y cableado (`disabled={readOnly}`) en 5 componentes:
`AccionesForm.tsx`, `ThresholdsForm.tsx`, `NotificacionesForm.tsx`, `RetrainingPeriodForm.tsx`,
`RetrainingLogForm.tsx`. Pero `ThresholdsConfigPage.tsx` (único caller de los 5, ver
`ThresholdsConfigPage.tsx:84-178`) nunca les pasa un valor, y no llama `getDashboardRole()` en
ningún punto del archivo.

Esta pieza existió completa una vez: `docs/frontend/login_admin_gate_historia.md` Parte 2/3
(2026-08-01) implementó exactamente este flujo — banner "Modo solo lectura", `readOnly={isOperador}`
pasado a los 3 forms de esa época. La Parte 3/3 (mismo día) la desconectó junto con todo el
login al posponerlo. Cuando el login se reconectó de punta a punta (commit `27ed13a`,
2026-08-09, confirmado por `frontend/src/App.tsx:87-90` `ProtectedShell` + `hasDashboardRole()`
+ `frontend/src/pages/LoginPage.tsx`), esta pieza específica no se restauró.

Consecuencia concreta: un usuario que loguea como `operador` (rol legítimo, con key de tier
dashboard) ve los 4 formularios de `/umbrales` completamente editables. Al intentar guardar,
recibe un 403 del backend que `guardedSave()` traduce a un mensaje fijo: *"Falta configurar
VITE_SCORING_ADMIN_KEY en frontend/.env, o no coincide con SCORING_ADMIN_KEY del backend."*
(`ThresholdsConfigPage.tsx:56-59`) — engañoso para un operador con credenciales válidas: no le
falta configurar nada, simplemente su rol no tiene permiso de escritura. No es un agujero de
seguridad (el backend bloquea igual con 403), es una regresión de UX/mantenibilidad con
solución ya escrita una vez en el historial del repo.

Mismo hueco en el botón "Borrar usuario (demo)" de `UserDetailPage.tsx`: visible para cualquier
rol logueado, sin distinción — consistente con que ya está marcado DEMO/DEV-ONLY, pero el gap
de rol es el mismo.

**Severidad:** medio · **Costo:** bajo-medio (el patrón completo ya existe en el historial de
git, es reconectar — `getDashboardRole()` ya expuesto por `dashboardAuth.ts`, las 5 props
`readOnly` ya cableadas en los componentes hijos)

### 1.3 [NUEVO] `frontend/.env.example` con comentario desactualizado sobre el estado del login

El comentario dice: *"el login usuario/contraseña de /umbrales esta implementado pero
desconectado (pospuesto a una iteración futura, ver
docs/frontend/login_admin_gate_historia.md, Parte 3/3)"*. Eso era cierto el 2026-08-01. Hoy el
login está activo y gatea **todas** las rutas del dashboard desde el commit `27ed13a`
(2026-08-09) — confirmado por `App.tsx:87-90` y `LoginPage.tsx`. El comentario describe un
estado ya superado. (No confundir con el otro comentario del mismo archivo, sobre la key
horneada en el bundle — ese sigue vigente y es el que el usuario ya marcó como conocido/a
propósito.)

**Severidad:** bajo · **Costo:** bajo (editar el comentario)

### 1.4 [NUEVO] `hasDashboardKey()` sin ningún llamador vivo

`frontend/src/lib/dashboardAuth.ts:27-29`. Confirmado por grep sobre todo `frontend/src`: cero
ocurrencias fuera de la propia definición. Función muerta, sin impacto pero sin motivo para
quedarse.

**Severidad:** bajo · **Costo:** trivial

### 1.5 XSS, dependencias, CORS — sin hallazgos

- Sin `dangerouslySetInnerHTML`, `innerHTML`, `eval(` ni `new Function(` en todo
  `frontend/src` (confirmado por grep exhaustivo).
- `frontend/package.json`: `react`/`react-dom` ^19.2.7, `react-router-dom` ^7.18.1, `zod`
  ^4.4.3, `recharts` ^3.9.2, `@tanstack/react-query` ^5.101.2, `sonner` ^2.0.7,
  `lucide-react` ^1.25.0; dev: `vite` ^8.1.1, `typescript` ~6.0.2, `tailwindcss` ^4.3.3. Todas
  en versión mayor vigente al momento de esta auditoría, nada obsoleto a simple vista (sin
  acceso a base de CVEs en vivo).
- Sin config de CORS del lado del cliente — esperado, `vite.config.ts` (7 líneas) solo tiene
  los plugins `react()`/`tailwindcss()`, sin `server.proxy`; el fetch es cross-origin directo,
  depende de `SCORING_CORS_ORIGINS` del backend (documentado en `arquitectura_frontend.md`
  §3.0).
- Sobre-consulta: no se encontró ningún endpoint consultado por el frontend cuyos campos de
  respuesta no se rendericen en ningún lado (revisión de `LoginOutSchema` y los schemas de
  umbrales/auditoría, sin campos huérfanos evidentes).

**Severidad:** n/a · **Costo:** n/a

---

## 2. Mantenibilidad

### 2.1 [NUEVO] Duplicación estructural entre páginas de listado

`UsersListPage.tsx`, `AlertsPage.tsx` y `HistorialUsuariosPage.tsx` repiten el mismo esqueleto:
hook de polling (`useUsersList`/`useUsuariosHistorial`) → `useMemo` de filtro/orden →
`TableShell`/`<table>` con columna uid enlazada a `/usuarios/:uid` → fila vacía — sin ningún
componente de tabla compartido. `UsersListPage.tsx` y `AlertsPage.tsx` en particular llaman
ambas `useUsersList({limit: 100, offset: 0})` con el mismo literal inline en dos archivos
distintos (`UsersListPage.tsx:31`, `AlertsPage.tsx:19`) en vez de una constante compartida.

Los 6 hooks de polling (`useUsersList`, `useUsuariosHistorial`, `useUserHistorial`,
`useHealth`, `useUserScore`, `useUserEventosRecientes`) son cada uno un wrapper de ~12 líneas
sobre `useQuery` con `refetchInterval`/`staleTime` = `POLL_INTERVAL_MS` — sin una factory
genérica compartida.

**Severidad:** medio · **Costo:** medio (extraer un componente de tabla y/o un hook genérico
de query-con-polling; solo se justifica si se agrega una 4ª vista similar)

### 2.2 [NUEVO] Duplicación entre los 5 formularios de `/umbrales`

`AccionesForm.tsx`, `ThresholdsForm.tsx`, `NotificacionesForm.tsx`, `RetrainingPeriodForm.tsx`
y `RetrainingLogForm.tsx` repiten el mismo estado local `useState<'idle'|'saving'|'success'|'error'>`,
el mismo `try { await onSave(...); setStatus('success') } catch { setStatus('error') }`, y el
mismo markup de botón de submit — sin hook ni wrapper compartido (ej. `useSaveableForm`).

**Severidad:** medio · **Costo:** medio

### 2.3 Prop drilling — sin hallazgo

No se encontró ninguna cadena de 3+ niveles pasando el mismo prop; los padres pasan directo a
un único hijo formulario/tabla.

### 2.4 [NUEVO] Prop `readOnly` muerta en 5 componentes

Consecuencia directa del hallazgo 1.2: la prop está declarada y consumida (`disabled={readOnly}`)
en los 5 formularios pero ningún caller le pasa valor hoy. Se resuelve junto con 1.2.

**Severidad:** bajo · **Costo:** bajo (mismo fix que 1.2)

### 2.5 Testing, `strict` de TS, otras observaciones heredadas — confirmadas vigentes

- Sin tests: cero `*.test.*`/`*.spec.*`/`__tests__`, sin Vitest/Jest en `package.json`, sin
  script `test`. Ya documentado como limitación conocida en `CLAUDE.md` ("El frontend no tiene
  suite de tests") — no es hallazgo nuevo, se reafirma para completar el formato.
  **Severidad:** medio (proyecto sin cobertura automatizada del lado UI) · **Costo:** alto
  (introducir un runner + suite desde cero) — decisión de alcance ya tomada conscientemente
  para este PFI, no una omisión.
- `tsconfig.app.json` sin `"strict": true` (obs. 25 de `arquitectura_frontend.md`, confirmado
  vigente). **Severidad:** bajo · **Costo:** medio (activar `strict` puede destapar errores de
  tipo en cascada en un proyecto sin tests que los atajen).
- Duplicación `types/index.ts` (`Nivel`/`Cobertura` escritos a mano) vs. `types/schemas.ts`
  (`NivelSchema`/`CoberturaSchema`, mismo `z.infer`) — obs. 2. **Severidad:** bajo · **Costo:**
  bajo.
- Tipos exportados sin consumidor (`UsuarioResumen`, `UsuarioHistorialItem`,
  `HistorialScoreItem`) — obs. 3. **Severidad:** bajo · **Costo:** trivial.
- `putReentrenamiento` manda body parcial, funciona solo por defaults de Pydantic del backend
  — obs. 19. **Severidad:** bajo · **Costo:** bajo.
- `initial` congelado en los 4 formularios de config (un refetch no actualiza el form ya
  montado) — obs. 20. **Severidad:** bajo · **Costo:** medio.
- `docker-compose.yml` sigue mandando `VITE_SCORING_API_KEY` (variable retirada del código
  hace varias sesiones) en vez de `VITE_SCORING_ADMIN_KEY` — obs. 13. Los 4 `PUT /config/*`
  fallarían con 403 si se levanta el stack dockerizado tal cual contra un backend con
  `SCORING_ADMIN_KEY` configurada. **Severidad:** medio (rompe el flujo end-to-end en Docker,
  no en dev local) · **Costo:** bajo.

---

## 3. Performance / eficiencia

### 3.1 [NUEVO] `POLL_INTERVAL_MS` real es 2000ms, no 7000ms como documentan `CLAUDE.md` y
`arquitectura_frontend.md`

Verificado directamente: `frontend/src/lib/queryConfig.ts:1` — `export const POLL_INTERVAL_MS = 2000`.
`CLAUDE.md` ("dashboard (poll 7s)") y `arquitectura_frontend.md` (múltiples menciones de
"7000 ms"/"7s") documentan 7 segundos. Esto no es solo drift de documentación: 6 hooks pollean
cada 2s en vez de 7s (3.5x más tráfico del que la arquitectura documentada asume), y
`UserDetailPage.tsx` mantiene 3 pollers concurrentes a 2s por pestaña abierta (`useUserScore`,
`useUserHistorial`, `useUserEventosRecientes`, montados en paralelo en
`UserDetailPage.tsx:21-23`). `useUsuariosHistorial` también poll ea Postgres cada 2s aunque esos
datos solo cambian al cerrar un día (obs. 8 de `arquitectura_frontend.md`, agravada por este
hallazgo). No se propone cuál valor es el correcto — es una discrepancia doc↔código que
requiere una decisión consciente del autor: bajar el código a 7s (para que coincida con lo ya
documentado y evaluado) o subir la documentación a 2s con la justificación de por qué se
necesita esa frecuencia.

**Severidad:** medio · **Costo:** bajo (cambio de una constante) — pero requiere decisión
consciente antes de tocarla, no ajuste automático (mismo criterio que "Configuración: fija vs.
runtime" de `CLAUDE.md` para valores operativos).

### 3.2 `useEffect`, memoización — sin hallazgos nuevos

Un solo `eslint-disable-next-line react-hooks/exhaustive-deps` en todo `frontend/src`
(`AlertsPage.tsx:30`, sobre un `useMemo` con deps `[data]` — la lógica interna solo lee además
constantes de módulo estables, la supresión no oculta un bug real). El resto de los `useEffect`
revisados (`DemoNotificationsProvider.tsx`, `ThemeToggle.tsx`, `LoginPage.tsx`) tienen arrays de
dependencias correctos. Las dos únicas transformaciones de listas grandes en render
(`UsersListPage.tsx:34-42`, `AlertsPage.tsx:25-31`) ya están envueltas en `useMemo`. No se
encontró cómputo costoso corriendo sin memoizar en ningún render — no se propone memoización
especulativa adicional sin evidencia de costo real.

### 3.3 Bundle — confirmado, sin hallazgo nuevo

`lucide-react`: los 20 sitios de import usan named imports, tree-shakeable. `recharts`, usado
en un único archivo (`RiskTimeline.tsx`) para un solo `LineChart`, trae igual todo el motor de
charting + `d3-*` porque el paquete no es tree-shakeable a ese nivel — genera el chunk de
764kB ya señalado como preexistente en `hallazgos_frontend_2.md` §1. Sin `rollup-plugin-visualizer`
ni `manualChunks` en `vite.config.ts`. No hay `moment`/`lodash` de por medio.

**Severidad:** bajo (recharts, preexistente) · **Costo:** alto (swap de librería de charting
no se justifica por un único gráfico)

---

## 4. Buenas prácticas / código limpio

### 4.1 Errores silenciosos en `UserDetailPage.tsx` — confirmado vigente, sin hallazgo nuevo

`historial` (`useUserHistorial`) y `eventosRecientes` (`useUserEventosRecientes`) nunca chequean
`isError`: un fallo de red se renderiza igual que "sin datos" (gráfico cae al punto único
"Actual", tabla de eventos muestra "Sin eventos registrados."). Ya documentado como obs. 5 en
`arquitectura_frontend.md`, confirmado que sigue así.

**Severidad:** medio · **Costo:** bajo (agregar rama `isError` en ambos bloques, mismo patrón
ya usado en `/historial` y `/auditoria` para `postgres_ok`)

### 4.2 Triaje ad-hoc sin botón reintentar en `/umbrales` — confirmado vigente

Las 3 secciones agregadas después de umbrales (acciones, reentrenamiento, notificaciones,
log de reentrenamiento) usan `data ? <Form/> : <p>...</p>` en vez de
`LoadingState`/`ErrorState` — sin botón "Reintentar", inconsistente con el resto de la app.
Obs. 22 de `arquitectura_frontend.md`, confirmado vigente en
`ThresholdsConfigPage.tsx:99-108,119-138,150-160,171-178`.

**Severidad:** bajo · **Costo:** bajo

### 4.3 Manejo de errores en mutaciones — sin hallazgo nuevo

No se encontraron `catch` vacíos que traguen errores silenciosamente en `src/api/*.ts` ni
`src/hooks/*.ts`. El único catch-all real (`DemoNotificationsProvider.tsx:123-125`) está
deliberadamente scopeado a la capa cosmética de notificaciones demo, con comentario explícito de
que nunca debe tumbar el resto del dashboard — coherente con el propósito documentado de esa
capa.

### 4.4 Configuración hardcodeada — sin hallazgo nuevo más allá de 2.1

`VITE_API_URL`/`VITE_SCORING_ADMIN_KEY` son las únicas env vars, correctamente externalizadas.
Ningún `http://localhost`/`127.0.0.1` hardcodeado en `frontend/src` (solo en `.env`, que no se
commitea). Las constantes de la capa de notificaciones demo están centralizadas en
`demoNotifications.ts`, no dispersas. El único caso de literal repetido en vez de constante
compartida es `{limit: 100, offset: 0}` en dos call-sites (ver 2.1).

---

## Recomendación priorizada

1. **Reconectar `readOnly`/rol en `/umbrales`** (hallazgos 1.2/2.4) — costo bajo-medio, cierra
   un gap de UX que ya tuvo solución completa en el historial del repo (extender, no
   reescribir — filosofía del proyecto, `CLAUDE.md` punto 9).
2. **Resolver la discrepancia `POLL_INTERVAL_MS` 2s vs. 7s documentado** (hallazgo 3.1) —
   decisión consciente del autor: bajar el código o justificar y actualizar la documentación.
   No ajustar a mano sin decidir cuál es la fuente de verdad.
3. **Limpieza trivial**: actualizar el comentario de `frontend/.env.example` sobre el estado
   del login (1.3), borrar `hasDashboardKey()` muerta (1.4), corregir `docker-compose.yml`
   para mandar `VITE_SCORING_ADMIN_KEY` en vez de la variable retirada (obs. 13).
4. **Agregar manejo de `isError` en `historial`/`eventosRecientes` de `UserDetailPage.tsx`**
   (4.1) y unificar el triaje ad-hoc de las 3 secciones nuevas de `/umbrales` con
   `LoadingState`/`ErrorState` (4.2) — costo bajo, mejora consistencia sin tocar lógica de
   negocio.
5. **Evaluar extraer un componente de tabla compartido** para las 3 páginas de listado y un
   hook de formulario compartido para los 5 forms de `/umbrales` (2.1/2.2) — costo medio, solo
   se justifica si se agrega una vista o formulario adicional similar; con 3-5 instancias
   actuales, la duplicación es tolerable y no urgente.
6. **El resto de los hallazgos heredados de `arquitectura_frontend.md` §8** (duplicación de
   tipos, tipos sin consumidor, body parcial en `putReentrenamiento`, `initial` congelado en
   forms) quedan con severidad/costo bajo, sin prioridad sobre lo de arriba — costo bajo cada
   uno, pero de impacto marginal frente a los puntos 1-4.
7. **Sin tests y `strict` de TS desactivado** quedan fuera de esta priorización: son
   limitaciones de alcance ya reconocidas conscientemente en `CLAUDE.md` para este PFI, no
   deuda a resolver en el corto plazo salvo decisión explícita de ampliar el alcance del
   proyecto.
