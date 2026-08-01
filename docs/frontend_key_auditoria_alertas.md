# Frontend: key fuera del bundle, auditoría de configuración y vista de alertas

Documento de la implementación de tres gaps detectados en el relevamiento de
`docs/arquitectura/arquitectura_frontend.md`, atacados en una sola sesión de trabajo sobre
`frontend/`. Los tres son cambios **exclusivamente del lado del dashboard**: no se tocó
`api/`, `agent/` ni `ml_core/`, no se agregaron dependencias nuevas, y ninguno de los tres
compromete la separación PEP/PDP del proyecto (el frontend sigue sin calcular score, sin
emitir eventos y sin observar enforcement).

Orden de prioridad con el que se abordaron, igual al de esta implementación:

1. Sacar `VITE_SCORING_API_KEY` del bundle de Vite (hallazgo #12).
2. Registro de auditoría client-side de cambios de configuración (gap funcional sin número,
   detectado durante la Tarea 1).
3. Vista de gestión de alertas (hallazgo #14).

---

## 1. Sacar la API key del bundle

### Problema

`VITE_SCORING_API_KEY` se leía una sola vez al cargar el módulo `src/api/client.ts` y Vite la
horneaba como string literal en el bundle de producción — visible en devtools por cualquiera
que abra el dashboard. Esa key es la del **tier dashboard** (`SCORING_API_KEY`, ver
`api/app/scoring/auth.py`), no la de admin, pero protegía las tres únicas escrituras que
expone el frontend: `PUT /config/umbrales`, `PUT /config/acciones` y
`PUT /config/reentrenamiento`. Cualquiera con la key filtrada del bundle podía reescribir los
umbrales globales que determinan el `nivel_sugerido` y, en consecuencia, el enforcement que
ejecuta el agente.

**Fuera de alcance, explícitamente**: el fix completo del hallazgo #12 (que esas rutas exijan
el tier *admin*, no el tier *dashboard*) requiere modificar `api/app/scoring/auth.py`. No se
tocó ese archivo. Lo que se implementó es la mitigación del lado frontend: dejar de hornear la
key en un artefacto público de build.

### Diseño

- **`src/lib/dashboardAuth.ts` (nuevo)** — capa de acceso a la key:
  - `getDashboardKey()`: lee `sessionStorage['ueba-dashboard-key']`; si no hay nada, cae a
    `import.meta.env.VITE_SCORING_API_KEY` como fallback opcional de desarrollo.
  - `setDashboardKey(key)` / `clearDashboardKey()`: escriben/borran en `sessionStorage`
    (no `localStorage` — la key no debe sobrevivir a cerrar la pestaña/navegador).
  - `hasDashboardKey()`: booleano de conveniencia para el gate de la página.
  - Comentario en el código aclarando que sigue siendo **una sola key compartida** (tier
    dashboard), no autenticación por usuario, y que el fix real del hallazgo #12 vive en
    `api/app/scoring/auth.py`, fuera de este alcance.

- **`src/components/AdminKeyForm.tsx` (nuevo)** — formulario mínimo: un `<input
  type="password">`, botón "Entrar", mensaje "Clave inválida." condicionado a una prop
  `invalid`. Al enviar, llama `setDashboardKey(key)` y dispara `onSubmit()`.

- **`src/api/client.ts`** — se eliminó la constante de módulo `API_KEY` leída una sola vez.
  - `get()` ya no manda `X-API-Key` en absoluto: las rutas de lectura no la requieren en el
    backend.
  - `put()` llama a `getDashboardKey()` **en cada invocación** (no al cargar el módulo) y
    arma el header `X-API-Key` solo si hay key disponible.

- **`src/pages/ThresholdsConfigPage.tsx`** — gate de entrada a toda la página:
  - Estado local `unlocked = useState(hasDashboardKey)`. Si es `false`, la página renderiza
    únicamente `<AdminKeyForm>` en vez del contenido de configuración (no se disparan los
    `useQuery` de lectura innecesariamente antes de tener key, aunque técnicamente no la
    necesiten — se prioriza la experiencia de "login" pedida).
  - Función `guardedSave()` que envuelve las tres llamadas `save.mutateAsync(...)`
    (umbrales, acciones, reentrenamiento). Si la promesa rechaza con
    `err instanceof ApiError && (err.status === 401 || err.status === 403)`: limpia la key
    (`clearDashboardKey()`), vuelve a `unlocked = false` y marca `keyInvalid = true` para que
    `AdminKeyForm` muestre "Clave inválida." Cualquier otro tipo de error (validación,
    problema de red, 400 de negocio) se re-lanza intacto para que el formulario hijo
    (`ThresholdsForm`/`AccionesForm`/`RetrainingPeriodForm`) lo siga mostrando como ya hacía
    antes de este cambio — no se tocó la lógica de esos tres componentes.

- **`.env.example`** — comentario actualizado: `VITE_SCORING_API_KEY` pasa de ser "la key que
  se manda siempre" a "fallback opcional solo para desarrollo local, no necesaria en
  producción".

### Decisiones y trade-offs

- **`sessionStorage`, no `localStorage`**: pedido explícito del usuario — la key no debe
  persistir entre sesiones del navegador. Se pierde al cerrar la pestaña, hay que volver a
  tipearla.
- **Gate a nivel de página completa, no solo en los formularios de escritura**: aunque las
  lecturas (`GET /config/umbrales`, etc.) no requieren key en el backend, se decidió no
  mostrar ni el contenido de solo-lectura hasta tener key, para que el flujo sea un "login"
  reconocible en vez de una UI parcialmente utilizable. Es una decisión de UX, no una
  restricción del backend.
- **Detección de 401/403 centralizada en `ThresholdsConfigPage.tsx`, no en cada formulario
  hijo**: evita tocar `ThresholdsForm.tsx`, `AccionesForm.tsx` y `RetrainingPeriodForm.tsx`
  (que siguen intactos) y mantiene el conocimiento de "qué hacer ante un 401/403 de este
  endpoint en particular" en un solo lugar.
- **No se validó la key contra el backend al enviarla en el formulario de login**: no existe
  un endpoint de "verificar key" barato; la validación ocurre de forma natural en el primer
  `PUT` real. Se aceptó ese trade-off en vez de agregar una llamada extra solo para validar.

### Archivos tocados

| Archivo | Cambio |
|---|---|
| `frontend/src/lib/dashboardAuth.ts` | **nuevo** — acceso a la key en `sessionStorage` + fallback env |
| `frontend/src/components/AdminKeyForm.tsx` | **nuevo** — formulario de login mínimo |
| `frontend/src/api/client.ts` | key ya no horneada; `put()` la lee dinámico, `get()` no la manda |
| `frontend/src/pages/ThresholdsConfigPage.tsx` | gate de página + `guardedSave()` con manejo de 401/403 |
| `frontend/.env.example` | comentario actualizado (fallback opcional, no requerido en prod) |

---

## 2. Auditoría de cambios de configuración (client-side)

### Problema

Ningún cambio de umbrales, acciones por nivel o periodicidad de reentrenamiento dejaba
rastro de **qué** cambió, **quién** lo cambió ni **cuándo**. No es un hallazgo numerado en
`arquitectura_frontend.md`, pero surgió como gap funcional evidente al endurecer el acceso de
escritura en la Tarea 1: ahora que hay una noción de "quién entra a escribir config", tiene
sentido dejar rastro de qué hizo.

**No existe endpoint de auditoría en la API.** Por eso esto es una solución **intermedia**,
explícitamente no la definitiva: vive enteramente en el navegador, no persiste entre
dispositivos ni sobrevive a cerrar la pestaña.

### Diseño

- **`src/lib/auditLog.ts` (nuevo)**:
  - Tipo `AuditEntry { timestamp, form: 'umbrales'|'acciones'|'reentrenamiento', before,
    after, actor }`.
  - `actor` no guarda la key en claro: se aplica un hash no-criptográfico **FNV-1a**
    (síncrono, sin `crypto.subtle` para no forzar el `onSuccess` de la mutación a volverse
    async) sobre el valor de `getDashboardKey()`, truncado a 8 caracteres hex. Si no hay key
    (auth apagada en el backend), el actor queda como `'sin-key'`.
  - `recordAuditEntry(form, before, after)`: arma la entrada con `timestamp =
    new Date().toISOString()` y la persiste.
  - `persistEntry()`: **único punto de escritura**, marcado con comentario explícito como la
    costura a reemplazar por `POST /config/auditoria` el día que exista ese endpoint en la
    API — hoy hace `sessionStorage.setItem('ueba-audit-log', JSON.stringify([entry,
    ...current]))` (prepend, más reciente primero).
  - `getAuditLog()`: lee y parsea, con `try/catch` que devuelve `[]` ante JSON corrupto.

- **`useUmbrales.ts` / `useAcciones.ts` / `useReentrenamiento.ts`** — mismo patrón en los
  tres, calcado del `onSuccess` de mutación ya existente:
  ```ts
  onSuccess: (data) => {
    const previous = queryClient.getQueryData(['umbrales']) // antes de pisar la caché
    queryClient.setQueryData(['umbrales'], data)
    recordAuditEntry('umbrales', previous, data)
  }
  ```
  El orden importa: `getQueryData` se llama **antes** de `setQueryData` para capturar el
  valor previo; si se invirtiera, `previous` y `data` serían idénticos.

- **`src/pages/AuditoriaPage.tsx` (nuevo)**, ruta `/auditoria`:
  - Lee el log una sola vez al montar (`useState(getAuditLog)`), sin polling — no hay nada
    en red que consultar, la fuente es local.
  - `fieldDiff(before, after)`: diff genérico campo a campo. Si `before`/`after` no son
    ambos objetos (no debería pasar con los tres schemas actuales, pero cubre el caso), cae
    a un diff de "(valor)" completo. Si son objetos, arma la unión de claves de ambos y lista
    solo las que cambiaron, comparando por `JSON.stringify` (suficiente para los objetos
    planos de `UmbralesConfig`/`AccionesConfig`/`ReentrenamientoConfig`, no se justifica una
    librería de diff para esto).
  - Cada entrada se renderiza como una tarjeta: nombre del formulario, timestamp legible +
    actor, y la lista de campos cambiados en formato `campo: antes → después`.
  - Mensaje "Sin cambios registrados en esta sesión." si el log está vacío.
  - Comentario explícito en el JSX: registro local de sessionStorage, no persiste entre
    navegadores/dispositivos, la versión real necesita `POST /config/auditoria` + Postgres.

- **`App.tsx`** — ruta `/auditoria` nueva y link en el `Navbar` (ícono `ClipboardList` de
  `lucide-react`, ya en dependencias).

### Decisión de diseño: página separada, no sección dentro de `/umbrales`

`ThresholdsConfigPage.tsx` ya agrupa tres secciones (umbrales, acciones, reentrenamiento) y
está señalada en `arquitectura_frontend.md` §8 (observación 22) como una página con triajes
de carga/error ya inconsistentes entre sí. Agregar una cuarta sección de auditoría la habría
sobrecargado más. Se optó por una página nueva porque:

- Sigue el patrón ya establecido del proyecto de una ruta por propósito (`/`, `/historial`,
  `/salud` son todas de un solo tema).
- Desacopla la vista de auditoría del flujo de guardado: se puede revisar el historial sin
  pasar primero por el gate de key de `/umbrales` — coherente con que la auditoría es, en
  espíritu, de solo lectura.

### Archivos tocados

| Archivo | Cambio |
|---|---|
| `frontend/src/lib/auditLog.ts` | **nuevo** — registro en `sessionStorage`, hash de actor, seam de reemplazo por backend |
| `frontend/src/pages/AuditoriaPage.tsx` | **nuevo** — listado de auditoría, diff campo a campo |
| `frontend/src/hooks/useUmbrales.ts` | `onSuccess` captura `previous` y llama `recordAuditEntry` |
| `frontend/src/hooks/useAcciones.ts` | ídem, calco exacto |
| `frontend/src/hooks/useReentrenamiento.ts` | ídem, calco exacto |
| `frontend/src/App.tsx` | ruta `/auditoria` + link en Navbar |

---

## 3. Vista de gestión de alertas

### Problema

El hallazgo #14 de `arquitectura_frontend.md` señala que `README.md` describe el frontend
como dashboard de "Risk Visualization **and alert management**", pero no existe ninguna UI de
alertas: ni acuse, ni asignación, ni cierre. Lo único accionable en el dashboard eran los
formularios de configuración.

### Diseño

- **`src/lib/alertAck.ts` (nuevo)**:
  - `isAcknowledged(uid)` / `acknowledge(uid)` sobre un set de uids serializado en
    `sessionStorage['ueba-alert-ack']`.
  - `readAcked()` (privada) parsea el array guardado a un `Set<string>`, con `try/catch`
    que devuelve `Set` vacío ante JSON corrupto o clave ausente.

- **`src/pages/AlertsPage.tsx` (nuevo)**, ruta `/alertas`:
  - Reutiliza `useUsersList({ limit: 100, offset: 0 })` — el mismo hook que
    `UsersListPage.tsx`, sin pedir nada nuevo a la API. **No hay endpoint de alertas**: se
    derivan client-side.
  - `alertas = useMemo(...)`: filtra `data.items` a `nivel_sugerido` en
    `['alto', 'critico']` y ordena crítico primero (mismo criterio de peso que
    `UsersListPage.tsx`, pero acotado a los dos niveles relevantes acá).
  - Tabla con columnas UID (link a `/usuarios/:uid`, ruta ya existente), `RiskBadge`,
    última actividad, y una columna "Estado" con botón "Reconocer" o texto "Reconocida".
  - Reconocer: llama `acknowledge(uid)` (persiste en `sessionStorage`) y fuerza un
    re-render local con `forceUpdate((v) => v + 1)` — necesario porque mutar
    `sessionStorage` no dispara por sí solo un re-render de React; es el patrón mínimo de
    "forzar actualización" sin duplicar el set de uids reconocidos en estado de React.
  - Filas sin reconocer llevan una barra de acento roja a la izquierda (mismo patrón visual
    que `ROW_ACCENT` en `UsersListPage.tsx` para `crítico`/`alto`), marcando visualmente
    "nueva".
  - Reusa `LoadingState`/`ErrorState` con el mismo triaje `isPending`/`isError` que el resto
    de las páginas (`arquitectura_frontend.md` §7).
  - Comentario explícito en el JSX: alertas derivadas del snapshot vivo de Redis, sin
    historial persistente ni notificaciones push — eso requeriría backend.

- **`App.tsx`** — ruta `/alertas` y link en el `Navbar` (ícono `Bell` de `lucide-react`).

### Decisiones de diseño

- **Sin estado global ni duplicación de datos**: las alertas no son una entidad nueva, son
  una vista filtrada de `GET /usuarios`, que ya trae `nivel_sugerido`, `cobertura` y
  `ultima_actividad` por uid. No se creó un tipo `Alerta` nuevo en `types/`; se reutiliza
  `UsuarioResumen` tal cual.
- **`forceUpdate` en vez de estado derivado**: se evaluó guardar el set de uids reconocidos
  en `useState` (leído una vez al montar) en vez de leer `sessionStorage` en cada render vía
  `isAcknowledged()`. Se prefirió la segunda opción porque es más simple y evita mantener dos
  fuentes de verdad (el estado de React y el storage) sincronizadas; el costo es el
  `forceUpdate` explícito, aceptable para una tabla de a lo sumo un centenar de filas.
- **Estilo consultado con la skill `ui-styling`** antes de escribir la página nueva, para
  confirmar que no correspondía instalar `shadcn/ui` (el proyecto no lo tiene y agregarlo
  hubiera sido una dependencia nueva no autorizada) y que el camino correcto era replicar
  al detalle las clases Tailwind ya usadas en `UsersListPage.tsx`/`RiskBadge.tsx`
  (`bg-surface`, `border-border`, tokens `risk-*`, estados de foco/hover consistentes con
  `ThemeToggle.tsx`).

### Archivos tocados

| Archivo | Cambio |
|---|---|
| `frontend/src/lib/alertAck.ts` | **nuevo** — acuse por uid en `sessionStorage` |
| `frontend/src/pages/AlertsPage.tsx` | **nuevo** — vista de alertas derivadas de `useUsersList` |
| `frontend/src/App.tsx` | ruta `/alertas` + link en Navbar |

---

## Resumen de archivos por tarea

| Tarea | Nuevos | Editados |
|---|---|---|
| 1 — Key fuera del bundle | `lib/dashboardAuth.ts`, `components/AdminKeyForm.tsx` | `api/client.ts`, `pages/ThresholdsConfigPage.tsx`, `.env.example` |
| 2 — Auditoría | `lib/auditLog.ts`, `pages/AuditoriaPage.tsx` | `hooks/useUmbrales.ts`, `hooks/useAcciones.ts`, `hooks/useReentrenamiento.ts`, `App.tsx` |
| 3 — Alertas | `lib/alertAck.ts`, `pages/AlertsPage.tsx` | `App.tsx` |

`App.tsx` aparece en Tarea 2 y 3 porque ambas agregan ruta + link de Navbar; los cambios no
se solapan (son ediciones independientes acumuladas sobre el mismo archivo).

**No se tocó**: `api/`, `agent/`, `ml_core/`, ningún componente/hook fuera de los listados
arriba, ni se agregó ninguna dependencia a `package.json`.

---

## Verificación realizada

- `npm run build` (`tsc -b && vite build`) corrido **después de cada una de las tres
  tareas**, sin errores de tipos en ningún caso.
- `npm run lint` (`oxlint`) corrido al cierre de la Tarea 3, sin hallazgos.
- No se corrió `scripts/run_regression_test.py`: ningún cambio tocó scoring, decay, ni
  ningún artefacto de modelo — no aplica.
- **Pendiente de verificación manual** (no ejecutado en esta sesión, requiere API + Redis
  levantados): entrar a `/umbrales` sin key → ver el formulario; guardar con key inválida →
  confirmar que vuelve a pedir key con "Clave inválida."; guardar con key válida → confirmar
  que aparece la entrada correspondiente en `/auditoria` con el diff correcto; entrar a
  `/alertas` con usuarios reales en `alto`/`critico` (por ejemplo vía
  `scripts/simulator.py` o `scripts/demo_exfil.py`) → reconocer una alerta → recargar la
  página dentro de la misma sesión de navegador y confirmar que sigue marcada como
  reconocida.

---

## Limitaciones conocidas y trabajo futuro (documentadas también inline en el código)

- **Tarea 1**: sigue siendo una sola key compartida del tier dashboard, no autenticación por
  usuario. El fix completo del hallazgo #12 — que las rutas de escritura exijan tier admin en
  vez de dashboard — requiere un cambio en `api/app/scoring/auth.py`, no incluido acá.
- **Tarea 2**: el registro de auditoría es local a la pestaña/sesión del navegador. No
  persiste entre dispositivos ni sobrevive a cerrar el navegador. La versión real necesita un
  endpoint (`POST /config/auditoria` o similar) para persistir en Postgres; el código deja un
  único punto de reemplazo (`persistEntry()` en `lib/auditLog.ts`) para ese día.
- **Tarea 3**: las alertas son derivadas del snapshot vivo de `GET /usuarios` (Redis), no un
  sistema de alertas real: no hay historial persistente de alertas pasadas, ni
  notificaciones push, ni asignación/cierre formal. El acuse ("reconocer") es client-side y
  por sesión de navegador. Ambas limitaciones requerirían backend nuevo.
