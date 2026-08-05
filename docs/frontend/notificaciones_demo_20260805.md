# Capa visual de notificaciones para la demo (frontend) — 2026-08-05

## 1. Qué problema resuelve

El dashboard refresca por polling silencioso cada 7s. Durante la demo en vivo, si un uid escala
a `alto`/`critico` mientras el jurado mira la pantalla, la fila cambia sin ninguna señal y el
evento pasa desapercibido.

Esta capa agrega **feedback perceptual** sobre datos que la API ya devuelve hoy:

1. **Toast** dentro de la página (librería `sonner`).
2. **Notificación de escritorio** (Notification API nativa del navegador, sin dependencia).
3. **Pulso de color** en la fila que se actualizó.
4. **Panel de actividad reciente** sobre las tablas de Usuarios y Alertas.

## 2. Invariantes respetadas

- **Cero cambios en `agent/`, `api/` o `scripts/`.** Nada de scoring, decay, umbrales ni
  enforcement se toca: el frontend sigue sin lógica de negocio (invariante de `CLAUDE.md`).
- **Cero llamadas nuevas a la API y cero cambio del intervalo de polling.** El detector no hace
  fetch: se suscribe *pasivamente* al `QueryCache` de React Query
  (`queryClient.getQueryCache().subscribe`) y observa lo que las páginas que ya pollean
  `/usuarios` traen cada `POLL_INTERVAL_MS` (7000). Nunca crea un observer, así que nunca
  dispara una request.
- **Los hooks existentes no se modificaron.** `useUsersList`, `useUserScore`, `useUmbrales`,
  `useAcciones`, `useReentrenamiento` y `lib/queryConfig.ts` quedaron intactos: la capa solo lee
  del cache.
- **Todo degrada en silencio.** Sin permiso de notificaciones, sin soporte del navegador, o si
  el diff falla, el dashboard funciona exactamente igual que antes (el handler entero está en
  `try/catch`).

### Consecuencia esperada del diseño

Como no se agrega polling, los avisos suenan **mientras esté abierta la pestaña Usuarios o
Alertas** — las únicas que consultan `/usuarios`. En Umbrales, Auditoría y Estado del sistema no
suena nada. Fue una decisión consciente: la alternativa (un watcher global) habría agregado un
`GET /usuarios` cada 7s en 4 páginas que hoy no lo hacen.

## 3. Precisión de dominio: "acción de enforcement", no "acción ejecutada"

`GET /usuarios` devuelve `accion_sugerida`, o sea **la acción que la API decidió** para ese
nivel de riesgo. El dashboard **no recibe confirmación** de que el agente la haya ejecutado en el
host (no existe hoy un canal de resultado de enforcement API→frontend).

Por eso el texto del aviso fuerte dice:

```
⚠ Acción de enforcement: terminar_y_denegar sobre <uid>
```

y **no** "Acción ejecutada". Si al presentar se afirma que el toast prueba la ejecución, eso es
incorrecto: la prueba de ejecución está del lado del agente (log del PEP), no del dashboard.

## 4. Dependencia nueva

Una sola, en `frontend/package.json`:

```json
"sonner": "^2.0.7"
```

Instalada con `npm install sonner`. Sin cambios en el resto de las dependencias. Nada más se
agregó: la notificación de escritorio usa `window.Notification`, que es API del navegador.

## 5. Archivos

### Nuevos

| Archivo | Rol |
|---|---|
| `frontend/src/lib/demoNotifications.ts` | **Flags y constantes.** Único lugar para apagar piezas (ver §7) |
| `frontend/src/lib/riskDiff.ts` | Diff puro entre dos fotos del listado + texto del evento. Sin React |
| `frontend/src/lib/desktopNotify.ts` | Wrapper de la Notification API: soporte, permiso, `notificar()` |
| `frontend/src/lib/demoEventsContext.ts` | Contexto (default vacío, para que los consumidores no rompan si se saca el provider) |
| `frontend/src/hooks/useDemoEvents.ts` | `useDemoEvents()` y `useRowPulse()` |
| `frontend/src/components/DemoNotificationsProvider.tsx` | Suscripción al `QueryCache`, emisión de toasts/notificaciones, control del pulso |
| `frontend/src/components/DemoToast.tsx` | Contenido visual del toast (estilado a mano con los tokens de `index.css`) |
| `frontend/src/components/NotificationPermissionButton.tsx` | Botón de permiso en la navbar |
| `frontend/src/components/RecentActivityPanel.tsx` | Panel de actividad reciente |

### Modificados

| Archivo | Cambio |
|---|---|
| `frontend/src/App.tsx` | Envuelve el árbol en `<DemoNotificationsProvider>`, monta `<Toaster />` una sola vez, agrega el botón de permiso al lado de `<ThemeToggle />` |
| `frontend/src/index.css` | Keyframes `demo-pulso` + 3 variantes de severidad, al final del archivo |
| `frontend/src/pages/UsersListPage.tsx` | `useRowPulse()`, clase concatenada al `<tr>`, `<RecentActivityPanel />` sobre la tabla |
| `frontend/src/pages/AlertsPage.tsx` | Idem |
| `frontend/package.json` + `package-lock.json` | `sonner` |

En las dos tablas, el cambio en la fila es **concatenar** una clase al `className` que ya tenía —
no se tocó la estructura, ni el contenido, ni el `key`, ni el acento `border-l-2` por nivel.

## 6. Reglas de disparo

Comparando cada payload de `['usuarios']` contra el anterior (`lib/riskDiff.ts`):

| Situación | ¿Avisa? |
|---|---|
| Primer payload de la sesión | **No.** Solo siembra la baseline — la carga inicial nunca toastea |
| uid nuevo (no estaba antes) | Sí, si su nivel es `medio`/`alto`/`critico` |
| Cambia `nivel_sugerido` | Sí, siempre (incluida la baja de nivel) |
| Mismo nivel, `\|Δ risk_score_hibrido\| >= 5` | Sí, solo si el nivel actual es `medio`/`alto`/`critico` |
| Usuario en `bajo` moviéndose dentro de `bajo` | No (ruido) |

**Variante fuerte** (color de alerta, ~7.5s, `requireInteraction` en la notificación de
escritorio) cuando `accion_sugerida` es `terminar_procesos` o `terminar_y_denegar`.

**Anti-ráfaga**: máximo 4 toasts visibles a la vez (`visibleToasts`) y máximo 4 emitidos por
ciclo de polling; el excedente se resume en un toast `+N cambios más`. Los eventos se ordenan por
severidad antes de recortar, así que si hay ráfaga sobrevive lo importante.

## 7. Cómo apagar cada pieza rápido en la demo

Todo vive en **`frontend/src/lib/demoNotifications.ts`**. Poner el flag en `false` y recargar
(en `npm run dev` el hot-reload lo toma solo):

| Flag | Qué apaga | Qué se ve si se apaga |
|---|---|---|
| `DEMO_TOASTS_ENABLED` | Toasts de sonner | El `<Toaster />` no se monta. Las notificaciones de escritorio y el pulso siguen |
| `DEMO_DESKTOP_NOTIFICATIONS_ENABLED` | Notificaciones de escritorio | `notificar()` es no-op y el botón de la navbar desaparece. Los toasts siguen |
| `DEMO_ROW_PULSE_ENABLED` | Pulso de fila | `useRowPulse()` devuelve `''`, la fila queda exactamente como antes |
| `DEMO_ACTIVITY_PANEL_ENABLED` | Panel de actividad reciente | El panel devuelve `null`, la tabla sube a su lugar de siempre |

**Apagado total de la capa**: poner los 4 flags en `false`. El provider sigue montado pero no
emite nada. Para sacarla del árbol por completo, quitar `<DemoNotificationsProvider>` y
`<Toaster />` de `App.tsx` — los consumidores (`useRowPulse`, `RecentActivityPanel`) siguen
compilando y andando gracias al valor default del contexto.

Otros parámetros ajustables en el mismo archivo: `SCORE_DELTA_MIN` (5), `TOAST_MS` (4500),
`TOAST_ENFORCEMENT_MS` (7500), `MAX_VISIBLE_TOASTS` (4), `MAX_TOASTS_POR_TICK` (4), `PULSE_MS`
(1800, debe coincidir con la duración de la animación en `index.css`), `MAX_EVENTOS_RECIENTES`
(10), `ACCIONES_FUERTES`.

## 8. Detalles de implementación que conviene no romper

- **El pulso anima solo `background-color`.** Un `<tr>` es `display: table-row` dentro de una
  tabla con `border-collapse`: `transform` le rompe el layout a la tabla y `box-shadow` no pinta
  de forma confiable. La animación arranca en `--surface`, tinta con `color-mix` según severidad
  y **vuelve exactamente a `--surface`**, así que al terminar la fila queda idéntica.
- El bloque `@media (prefers-reduced-motion: reduce)` que ya existía en `index.css` neutraliza el
  pulso automáticamente, sin código extra.
- **El proyecto no usa shadcn/ui** (no hay `components.json`, `components/ui/` ni `cn()`), así que
  sonner **no** se integra solo con el tema: `DemoToast.tsx` está estilado a mano con las mismas
  clases de token que usa `RiskBadge` (`bg-risk-critical-bg`, etc.), lo que da dark/light gratis.
- El `<Toaster />` usa `offset="72px"` para no taparse con la navbar `sticky z-10`.
- `useRowPulse()` devuelve una **función**, no un booleano: se llama una vez por página y la
  función se usa dentro del `.map()` de las filas. Llamar un hook dentro del `.map()` violaría las
  reglas de hooks.
- El snapshot previo se guarda **por `queryHash`**, así que si en el futuro conviven varias
  paginaciones de `['usuarios']`, cada una se compara contra su propia foto.

## 9. Verificación hecha

- `npm run build` (`tsc -b && vite build`) → **compila sin errores**.
- `npm run lint` (oxlint) → **sin warnings**.
- Clases nuevas confirmadas en el CSS emitido (`demo-pulso-critico`, `width:22rem`,
  `max-width:90vw`, `bg-risk-critical-bg`).
- El warning de chunk >500 kB del build es **previo a este cambio** (lo genera `recharts`); esta
  capa suma ~1.3 kB al bundle.

Pendiente de verificación manual con la API corriendo (requiere el entorno de demo):

1. Abrir Usuarios: en la carga inicial **no debe salir ningún toast**.
2. Correr `scripts/demo_exfil.py` → en ≤7s deben salir toast + pulso; si la acción es
   `terminar_procesos`/`terminar_y_denegar`, la variante fuerte.
3. DevTools → Network: `GET /usuarios` sigue en 1 cada 7s; en Umbrales/Auditoría/Salud,
   **cero** requests a `/usuarios`.
4. Denegar el permiso de notificaciones a propósito → los toasts siguen, sin errores en consola.

## 10. Antes de la demo

En el navegador **exacto** que se vaya a usar en la presentación:

1. Click en el botón de campana de la navbar → **Permitir**.
2. Forzar un evento y confirmar que el banner aparece en el Centro de actividades de Windows.
3. Verificar que Windows **no** esté en *Asistente de concentración / No molestar*: silencia las
   notificaciones del navegador sin dar ningún error.

El permiso es por origen (`http://localhost:5173` no es lo mismo que `http://127.0.0.1:5173`), así
que hay que darlo en la URL exacta que se va a proyectar.
