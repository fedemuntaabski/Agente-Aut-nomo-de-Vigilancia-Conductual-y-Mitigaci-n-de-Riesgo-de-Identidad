# Resumen: rediseño visual del dashboard (frontend/)

Cambio 100% de presentación. Ningún `useState`/`useQuery`/hook, llamada a API, validación,
ruta o comportamiento de auth fue tocado. Verificado con `npx tsc -b --noEmit` (0 errores) y
`npx oxlint` (0 warnings) tras cada tanda de cambios. Dev server levantado (`npm run dev`,
`http://localhost:5173`) para que lo revises vos en el navegador — no había `chromium-cli` ni
`playwright` instalados en este entorno para tomar screenshots automáticos, así que la
verificación visual final queda pendiente de tu revisión manual (dark y light, toggle en la
navbar).

## 1. Tokens de diseño — `frontend/src/index.css`

- `--brand`/`--brand-hover`: de azul Tailwind default (`#3b82f6`/`#60a5fa` dark,
  `#2563eb`/`#1d4ed8` light) a azul-navy más profundo (`#3760d6`/`#5478e0` dark,
  `#2648b8`/`#1e3a8a` light).
- Nuevo `--accent`/`--accent-hover` (ámbar, `#d97706`/`#f59e0b` dark, `#b45309`/`#92400e`
  light) — token disponible, uso puntual (no forzado en todos lados).
- Nueva escala de sombra `--shadow-sm`/`--shadow-md`, mapeada a utilidades Tailwind
  `shadow-card-sm`/`shadow-card-md` (prefijadas para no chocar con las `shadow-sm`/`shadow-md`
  nativas de Tailwind).
- Nuevas clases `.page-title` y `.section-title` para unificar la jerarquía tipográfica que
  antes era ad hoc por instancia.
- Semántica de riesgo/cobertura (verde/ámbar/naranja/rojo) intacta. Fuentes (Inter +
  JetBrains Mono) y radius (`rounded-md`) sin cambios.

## 2. Componentes nuevos — `frontend/src/components/`

| Componente | Reemplaza | Usado en |
|---|---|---|
| `Card.tsx` | wrapper `rounded-md border border-border bg-surface p-4` duplicado | UserScoreCard, UserDetailPage (2), ThresholdsConfigPage (3), AuditoriaPage/EntryRow |
| `TableShell.tsx` | wrapper `overflow-x-auto rounded-md border` duplicado | UsersListPage, AlertsPage, HistorialUsuariosPage, UserDetailPage |
| `FormStatusMessage.tsx` | bloque éxito/error duplicado en los 4 forms de config | ThresholdsForm, AccionesForm, NotificacionesForm, RetrainingPeriodForm |
| `StatusPill.tsx` | pills OK/FALLA ad hoc | SystemHealthPage, HealthArtifactList |
| `EmptyRow.tsx` | fila de tabla vacía (antes texto plano) | UsersListPage, AlertsPage, HistorialUsuariosPage, UserDetailPage |

`Card` evita a propósito mezclar dos clases `p-*` en el mismo elemento (si el caller pasa
`className="p-3"`, el `p-4` default se omite en vez de concatenarse) — con Tailwind, dos
utilidades de padding en el mismo string quedan a merced del orden de generación del CSS, no
del orden del string, así que la resolución "manual" evita ese riesgo.

## 3. Por página/componente

- **App.tsx**: navbar con `shadow-card-sm`, wordmark `tracking-tight`, `main` con más aire
  (`py-6` → `py-8`).
- **LoginPage/AdminKeyForm**: el fondo de la página pasa de `bg-surface` a `bg-bg` para que la
  card del form se lea como card elevada de verdad (antes card y fondo eran el mismo color).
  Card con `shadow-card-md`, más padding (`p-4`→`p-6`), inputs con más aire (`py-1.5`→`py-2`).
- **UsersListPage / AlertsPage / HistorialUsuariosPage**: adoptan `TableShell` + `EmptyRow`
  (con ícono: `Users`, `ShieldCheck` para "sin alertas" — estado bueno, no de warning —,
  `History`); `thead` pasa a `bg-surface-hover` para diferenciarse de las filas; título con
  `.page-title`; botón "Reconocer" (AlertsPage) con hover tintado de brand.
- **UserDetailPage**: título con `.page-title`; las 2 secciones (histórico, eventos recientes)
  migran a `Card` + `.section-title` con ícono (`History`, `Activity`); tabla de eventos con
  `TableShell`/`EmptyRow`.
- **UserScoreCard**: migra a `Card`; se agrega eyebrow label "RISK SCORE" arriba del número
  grande; número pasa a `text-5xl` en viewports ≥sm (antes fijo en `text-4xl`).
- **RiskBadge/CoverageBadge**: padding `px-2`→`px-2.5`; `critico` suma un `ring-1
  ring-risk-critical-border/50` (reusa el mismo patrón que ya usaba `DemoToast` para
  enforcement, no es un patrón nuevo).
- **RiskTimeline**: `strokeWidth` 2→2.5, agrega `activeDot={{r:5}}`. Ya leía los tokens CSS en
  vivo, así que el nuevo azul se aplica solo, sin más cambios.
- **ThresholdsConfigPage**: las 3 secciones manuales (Acción por nivel, Periodicidad,
  Notificaciones) migran a `Card` + `.section-title`; `ThresholdsForm` queda sin Card propia
  (ya es una lista de mini-cards vía `ThresholdRangeEditor`, envolverla hubiera anidado cards).
- **4 forms de config**: mensajes de éxito/error migran a `FormStatusMessage`; inputs/selects
  pasan de `py-1` a `py-1.5` (unificando con el padding que `ThresholdRangeEditor` ya usaba);
  filas de email en `NotificacionesForm` con hover y fuente mono.
- **AuditoriaPage/EntryRow**: `EntryRow` migra a `Card className="p-3"`; título con
  `.page-title`; estado vacío con ícono `ClipboardList` en vez de texto plano.
- **SystemHealthPage**: el badge de estado top-level usa `StatusPill`; los 3 indicadores
  sueltos (artefactos/redis/postgres) pasan de `<span>` en fila a una grilla de 3 mini-cards
  (`Card` + `StatusPill`), cada una con label arriba — mismo dato, misma lógica condicional,
  contenedor distinto.
- **HealthArtifactList**: filas con `StatusPill` en vez de `<span>` a medida; lista con
  `shadow-card-sm`.
- **LoadingState**: más padding vertical (`py-8`→`py-16`), mismo spinner.
- **ErrorState**: `shadow-card-sm`; "Reintentar" pasa de link subrayado a botón con borde.

## 4. Cleanup

- Borrado `frontend/public/icons.svg` — confirmado sin referencias en `src/` ni `index.html`.

## Cómo revisarlo

Dev server corriendo en `http://localhost:5173` (background, ya no hace falta levantarlo de
nuevo). Rutas a mirar en dark y light (toggle en la navbar): `/login`, `/`, `/usuarios/:uid`,
`/historial`, `/alertas`, `/umbrales` (las 4 sub-forms, guardar uno para ver el estado de
éxito), `/auditoria`, `/salud`. Puntos a confirmar: azul nuevo en botones/nav activo/foco,
sombra visible en cards, banda de encabezado de tabla distinta de las filas, badges con el
`ring` en `critico`, grilla de 3 mini-cards en `/salud`.

## Ronda 2 — ajustes puntuales (2026-08-11)

Cambio 100% de presentación, mismas garantías que ronda 1: ningún `useState`/`useQuery`/hook,
llamada a API, validación, ruta o comportamiento de auth fue tocado (el único estado que
cambia es `notifNiveles` en `NotificacionesForm`, y solo la interacción para actualizarlo, no
su shape ni el payload del PUT). Verificado con `npx tsc -b --noEmit` (0 errores) y
`npx oxlint` (0 warnings). Motivo: revisión manual de ronda 1 en navegador encontró 3 puntos
que no se sentían "profesionales/empresariales" (SOC/Zero Trust) todavía.

### Componente nuevo

| Componente | Uso |
|---|---|
| `PageHeader.tsx` | Header de página unificado (ícono + título + descripción), usado en `ThresholdsConfigPage` y `UsersListPage`. `title` acepta `ReactNode` para poder embeber el contador mono de usuarios. |

### Por página/componente

- **`ThresholdsConfigPage`**: rediseño de layout completo. Antes: Sección 1 (Umbrales)
  suelta sin `Card` mientras las otras 3 sí la usaban (inconsistencia); 4 headers de sección
  idénticos sin jerarquía. Ahora: `PageHeader` arriba con ícono `SlidersHorizontal` y
  descripción de la pantalla; las 4 secciones unificadas dentro de `Card`, cada una con un
  `SectionHeader` local (ícono + título + descripción corta — `Workflow` para Acciones,
  `RotateCcw` para Periodicidad, `Bell` para Notificaciones); Acciones y Periodicidad pasan a
  una grilla `lg:grid-cols-2` (dos secciones más chicas lado a lado en desktop, apiladas en
  mobile) mientras Umbrales y Notificaciones quedan a ancho completo.
- **`ThresholdRangeEditor`** (cambio acoplado a lo anterior): las 4 filas bajo/medio/alto/
  crítico tenían borde completo propio (`border border-border bg-surface`); al envolver la
  Sección 1 en `Card` (que ya trae borde) esto generaba doble caja. Se cambió a
  `bg-bg` sin borde, dejando solo el acento de color izquierdo — efecto "panel inset" dentro
  de la Card, mismo recurso que ya usaba `LoginPage` en ronda 1 para diferenciar capas.
- **`NotificacionesForm`**: los 4 checkboxes nativos sin estilo para `notif_niveles`
  (bajo/medio/alto/crítico, todos visualmente idénticos) pasan a un grupo de 4 chips toggle
  (`role="checkbox"` + `aria-checked`, foco vía `:focus-visible` global, `disabled={readOnly}`
  intacto). Cada chip usa el color semántico `risk-{nivel}-*` y el mismo ícono que `RiskBadge`
  para ese nivel (`ShieldCheck`/`ShieldAlert`/`AlertTriangle`/`AlertOctagon`) cuando está
  seleccionado; no seleccionado queda en estilo neutro `border-border`/`text-secondary`. El
  estado (`Record<Nivel, boolean>`) y el payload de `PUT /config/notificaciones` no cambiaron
  — solo el control de interacción, de `<input type="checkbox">` a `<button>` con toggle
  explícito.
- **`UsersListPage`**: `PageHeader` (ícono `Users`) reemplaza el `<h1>` suelto; se agrega una
  fila de toolbar con contador "N de total usuarios" y el filtro de nivel envuelto en un
  control con ícono `Filter` y borde (antes era un `<select>` suelto); `thead` pasa a
  mayúsculas/`tracking-wide`/`font-semibold`; celdas con más aire (`px-3 py-2` →
  `px-4 py-2.5`). **No se tocaron** `TableShell`/`EmptyRow` (evita efecto colateral en
  `AlertsPage`/`HistorialUsuariosPage`, que los comparten y no fueron parte de este pedido) ni
  `ROW_ACCENT`/`rowPulse` (la animación `.demo-pulso*` empieza y termina exactamente en
  `var(--surface)`; agregarle un fondo tintado de base a las filas críticas hubiera roto ese
  contrato visual de la demo).

### Cómo revisarlo

Rutas de esta ronda, dark y light: `/umbrales` (las 4 secciones ahora en Card, grilla 2
columnas Acciones/Periodicidad en desktop y apilada en mobile, Sección 1 sin doble borde,
guardar cada sub-form) y `/` (header nuevo, contador, filtro con ícono, thead en mayúsculas).
En Notificaciones: click en cada chip para confirmar multi-selección independiente, `Tab` +
`Enter`/`Espacio` desde teclado, foco visible, y confirmar en la pestaña Network que el PUT
sigue mandando `{ emails_admin, notif_niveles }` sin cambios de forma. Confirmar que
`/alertas` y `/historial` (comparten `TableShell`/`EmptyRow`, no tocados en esta ronda) se ven
exactamente igual que antes.

## Ronda 3 — ajuste puntual de layout en `/umbrales` (2026-08-11)

Cambio 100% CSS/layout, cero lógica/estado/validación/payload tocado. Verificado con
`npx tsc -b --noEmit` (0 errores) y `npx oxlint` (0 warnings).

**Problema:** dentro de la grilla `lg:grid-cols-2` de Acciones/Periodicidad (agregada en
ronda 2), la Card de "Periodicidad de reentrenamiento" tiene mucho menos contenido que la de
Acciones pero ocupaba el mismo ancho de columna — el formulario (un solo input) quedaba
pegado a la izquierda con un bloque de aire vacío a la derecha, desproporcionado.

**Fix:**
- `RetrainingPeriodForm.tsx`: el `<form>` raíz pasa de `space-y-3` a
  `mx-auto flex max-w-xs flex-col items-center gap-3 text-center`. El formulario (label+input,
  mensaje de estado, botón) ahora se comporta como columna centrada de ancho máximo `max-w-xs`
  (20rem) en vez de ocupar el 100% del ancho de la Card con contenido alineado a la izquierda
  — la Card sigue teniendo el mismo ancho de columna que Acciones (no se tocó el grid), solo
  cambió cómo se distribuye su contenido interno.
- `ThresholdsConfigPage.tsx`: el párrafo de nota (`reentrenamiento.data.nota`) debajo del form
  pasa a `mx-auto mt-3 max-w-xs text-center text-xs text-text-muted` para quedar centrado y
  con el mismo ancho máximo que el form de arriba, en vez de estirarse a la izquierda a todo
  el ancho de la Card.

Resultado: la Card de Periodicidad se lee como un widget de configuración compacto y
centrado (patrón común en dashboards enterprise para settings de un solo campo), en vez de un
formulario "flotando" a la izquierda con espacio vacío no intencional al lado. La Card de
Acciones no se tocó — sigue usando el ancho completo con sus filas nivel+select.

**Cómo revisarlo:** `/umbrales`, sección "Periodicidad de reentrenamiento" en dark y light,
en la grilla de 2 columnas (desktop) y apilada (mobile) — confirmar que el input+botón+nota
quedan centrados y compactos, y que la Card de Acciones al lado no cambió.

## Ronda 4 — altura de card + contenido "stat" en Periodicidad (2026-08-11)

Cambio 100% presentación, cero lógica/estado/validación/payload tocado. Verificado con
`npx tsc -b --noEmit` (0 errores) y `npx oxlint` (0 warnings), y confirmado visualmente en
navegador (Playwright, instalado temporalmente vía `npm install playwright --no-save` — no
tocó `package.json`/`package-lock.json`, y se desinstaló al terminar; capturas tomadas contra
el dev server real en `http://localhost:5173` con la API en `:8001` sirviendo datos reales).

**Problema (screenshot del usuario):** en la grilla `lg:grid-cols-2` de Acciones/Periodicidad
(ronda 2/3), CSS Grid estira ambas Cards a la misma altura por default (`align-items: stretch`).
Acciones tiene 4 filas + botón; Periodicidad tenía solo 1 input — quedaba con mucho aire
vacío arriba/abajo del contenido real, desbalanceada frente a la de al lado.

**Fix 1 — altura de la Card:**
- `ThresholdsConfigPage.tsx`: el contenedor de la grilla pasa de
  `grid grid-cols-1 gap-6 lg:grid-cols-2` a `grid grid-cols-1 items-start gap-6 lg:grid-cols-2`.
  Cada Card ahora se dimensiona según su propio contenido en vez de la altura de la columna
  vecina. No afecta a Acciones (queda igual, con más contenido que antes de sobra para no
  verse afectada por el cambio).

**Fix 2 — contenido "stat" en Periodicidad:**
- `RetrainingPeriodForm.tsx`: reestructurado. Antes: un solo input chico con label inline.
  Ahora, arriba, un bloque "stat" (mismo tratamiento visual que `UserScoreCard` usa para el
  risk score): eyebrow `text-xs uppercase tracking-wide text-text-muted` ("Periodicidad
  actual") + número grande `font-mono text-4xl/5xl font-semibold text-brand` + unidad "días"
  al lado en texto secundario más chico. Debajo, separado por `border-t border-border`, el
  formulario de edición (input + botón "Guardar periodicidad") queda como acción secundaria,
  más chica — mismo campo/estado/validación/payload que antes, solo el layout cambió. El
  número grande muestra `initial` (último valor confirmado por el servidor); el input debajo
  sigue siendo el draft editable (`periodoDias`, estado sin cambios).

Resultado: la Card de Periodicidad ahora es más baja que la de Acciones (altura propia, no
estirada) y se lee como un widget completo (dato destacado + acción de editarlo) en vez de un
formulario semivacío. Verificado con captura real en `/umbrales`, dark, viewport 1280×900:
Acciones y Periodicidad quedan lado a lado con alturas independientes, "31 días" se lee como
número destacado en azul brand, separador visible antes del form de edición.

**Cómo revisarlo:** `/umbrales`, grilla Acciones/Periodicidad en dark y light — confirmar que
la Card de Periodicidad ya no se estira a la altura de Acciones, que el número grande
("Periodicidad actual" + días) se ve correctamente, y que guardar un nuevo valor sigue
funcionando igual que antes (mismo mensaje de éxito/error vía `FormStatusMessage`).
