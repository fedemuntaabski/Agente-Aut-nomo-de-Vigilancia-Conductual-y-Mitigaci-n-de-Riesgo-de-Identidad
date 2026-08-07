# Hallazgos y changelog de sesión — frontend, serie 2

Auditoría de estado real (2026-08-06), read-only sobre código. `arquitectura_frontend.md`,
`review_funcionamiento_frontend.md` y `notificaciones_demo_20260805.md` se trataron como pista a
verificar, no como fuente de verdad.

## Nota de convención

`docs/README.md` §3 declara la política de series numeradas `hallazgos_<subsistema>_N.md` para
todos los subsistemas, pero en la práctica **`frontend/` no la siguió desde el reorg del
2026-08-04**: los 8 documentos agregados después de esa fecha son todos nombres ad hoc
(`auth_alertas_401_20260803.md`, `columna_accion_alertas_20260803.md`,
`login_admin_tier_fix.md`, `notificaciones_demo_20260805.md`,
`umbrales_login_gate_reversion.md`, `verificacion_login_y_fix_403_readonly.md`) y
`hallazgos_frontend_1.md` se quedó en 60 líneas, nunca incrementado. Este documento sigue la
política *declarada* en `docs/README.md` (no la práctica observada) porque es la que el autor
puede consultar sin ambigüedad — se señala la discrepancia acá para que quede explícita, no se
decide unilateralmente cuál convención es la "correcta" para las próximas sesiones.

## 1. Cómo se arranca

```
cd frontend
npm run dev
```

Vite, puerto **5173** por default — `frontend/vite.config.ts` (7 líneas) solo configura los
plugins `react()` y `tailwindcss()`, sin override de `server.port` ni proxy.

`npm run build` = `tsc -b && vite build`. **Corrido en esta sesión: pasa.** Único aviso, no error:
chunk `index-*.js` de 764 kB supera el umbral de 500 kB de Vite (already noted as preexistente a la
capa de notificaciones en `notificaciones_demo_20260805.md` §9 — lo genera `recharts`, no algo
nuevo de esta sesión).

## 2. Config de API base

`VITE_API_URL` (`frontend/src/api/client.ts:4`), valor real en `frontend/.env:1` =
`http://localhost:8001`. Más `VITE_SCORING_ADMIN_KEY` (`frontend/.env:2` en este entorno), que el
cliente HTTP adjunta como header `X-API-Key` en los 3 `PUT /config/*` (tier admin) — atajo de
desarrollo documentado explícitamente como tal en `frontend/.env.example:3-10`, no una solución de
auth real (viaja horneada en el bundle, visible en devtools).

> ⚠ DISCREPANCIA — `frontend/src/vite-env.d.ts:5` sigue tipando
> `readonly VITE_SCORING_API_KEY?: string`, el nombre **viejo** de la variable. El código real que
> la consume (`frontend/src/lib/dashboardAuth.ts`, según `docs/frontend/umbrales_login_gate_reversion.md`
> §"Cambios") ya usa `VITE_SCORING_ADMIN_KEY` desde el 2026-08-01, y `.env`/`.env.example` actuales
> solo tienen `VITE_SCORING_ADMIN_KEY` — `VITE_SCORING_API_KEY` no aparece en ninguno de los dos.
> `arquitectura_frontend.md:62-63` documenta el nombre viejo también ("`vite-env.d.ts` tipa
> `VITE_API_URL` (obligatoria) y `VITE_SCORING_API_KEY` (opcional)"), consistente con el código
> desactualizado, no con un error del propio doc. Es una inconsistencia real dentro del código (el
> tipo TypeScript no refleja la variable que efectivamente se usa), no solo entre código y
> documentación — sin impacto funcional porque `import.meta.env` no se valida en runtime contra el
> tipo declarado, pero el autocompletado/tipado de VSCode para esa variable es engañoso hoy.

## 3. Mapa de páginas → endpoint de la API

| Ruta | Página | Endpoint(s) consumidos |
|---|---|---|
| `/` (Usuarios) | `UsersListPage.tsx` | `GET /usuarios?limit&offset` |
| `/usuarios/:uid` | `UserDetailPage.tsx` | `GET /usuarios/{uid}/score`, `GET /usuarios/{uid}/historial` |
| `/historial` (Con historial) | `HistorialUsuariosPage.tsx` | `GET /usuarios/historial` |
| `/alertas` (Alertas) | `AlertsPage.tsx` | **Reusa** `GET /usuarios?...` — sin endpoint propio, derivado client-side |
| `/umbrales` (Umbrales) | `ThresholdsConfigPage.tsx` | `GET+PUT /config/umbrales`, `GET+PUT /config/acciones`, `GET+PUT /config/reentrenamiento` — sin login gate (revertido 2026-08-01, ver `umbrales_login_gate_reversion.md`) |
| `/auditoria` (Auditoría) | `AuditoriaPage.tsx` | `GET+POST /config/auditoria` |
| `/salud` (Estado del sistema) | `SystemHealthPage.tsx` | `GET /health` |

Todas con polling de 7s (`POLL_INTERVAL_MS`, `frontend/src/lib/queryConfig.ts`) salvo
`/umbrales` (sin polling, solo `useMutation` que escribe en caché al guardar).

`/alertas` no tiene endpoint dedicado — es una vista derivada de `GET /usuarios` en el cliente, tal
como ya lo documentaba `hallazgos_frontend_1.md` ("alcance confirmado de `/alertas`: transitorio,
sin persistencia"). Confirmado que sigue siendo así hoy.

## 4. Capa de notificaciones (2026-08-05) — confirmada existente y funcional

Todos los archivos listados en `notificaciones_demo_20260805.md` existen realmente en el árbol,
confirmado por lectura directa:

- `frontend/src/lib/demoNotifications.ts` (flags, ver tabla abajo)
- `frontend/src/lib/desktopNotify.ts` (wrapper de `Notification` API del navegador)
- `frontend/src/lib/demoEventsContext.ts`
- `frontend/src/hooks/useDemoEvents.ts` (`useDemoEvents()`/`useRowPulse()`)
- `frontend/src/components/DemoNotificationsProvider.tsx`
- `frontend/src/components/DemoToast.tsx`
- `frontend/src/components/NotificationPermissionButton.tsx`
- `frontend/src/components/RecentActivityPanel.tsx`

Dependencia nueva confirmada en `frontend/package.json`: `"sonner": "^2.0.7"`.

### Flags de `frontend/src/lib/demoNotifications.ts` — valor actual

| Flag | Valor | Qué controla |
|---|---|---|
| `DEMO_TOASTS_ENABLED` | `true` | Monta `<Toaster />` de sonner |
| `DEMO_DESKTOP_NOTIFICATIONS_ENABLED` | `true` | Notificaciones nativas del navegador |
| `DEMO_ROW_PULSE_ENABLED` | `true` | Pulso de color en la fila actualizada |
| `DEMO_ACTIVITY_PANEL_ENABLED` | `true` | Panel de actividad reciente sobre las tablas |
| `SCORE_DELTA_MIN` | `5` | Umbral de `\|Δ risk_score_hibrido\|` para avisar sin cambio de nivel |
| `TOAST_MS` | `4500` | Duración de un toast normal |
| `TOAST_ENFORCEMENT_MS` | `7500` | Duración de la variante fuerte (enforcement) |
| `MAX_VISIBLE_TOASTS` | `4` | Tope de toasts simultáneos en pantalla |
| `MAX_TOASTS_POR_TICK` | `4` | Tope de toasts emitidos por ciclo de polling |
| `PULSE_MS` | `1800` | Duración de la animación de pulso (debe coincidir con `index.css`) |
| `MAX_EVENTOS_RECIENTES` | `10` | Tope de filas en el panel de actividad |
| `ACCIONES_FUERTES` | `['terminar_procesos', 'terminar_y_denegar']` | Qué `accion_sugerida` dispara la variante fuerte |

Todos en `true`/valores por defecto — la capa está activa completa hoy. Confirmado que es
puramente aditiva: cero llamadas nuevas a la API (se suscribe pasivamente al `QueryCache` de React
Query, no dispara fetch propio), cero cambio del intervalo de polling de 7s.

## Verificación

- `npm run build`: pasa (ver §1).
- Existencia de archivos: confirmada por lectura directa, no por grep de nombres en un doc.
- `VITE_API_URL`/`VITE_SCORING_ADMIN_KEY`: confirmados en `frontend/.env` real de este entorno.

## Adenda (2026-08-06) — panel "Eventos recientes" en `UserDetailPage.tsx`

Nota cruzada de `docs/api/hallazgos_api_6.md`: al implementar RF-09 lado API
(`GET /usuarios/{uid}/eventos-recientes`), se agregó un panel de solo lectura en
`UserDetailPage.tsx` que lo consume — tabla de timestamp/tipo/score/nivel/acción de los últimos
20 eventos del usuario. Sin polling propio: reusa `POLL_INTERVAL_MS` (7s) vía `useQuery`, mismo
patrón que `useUserHistorial`. Archivos nuevos: `api/eventosRecientes.ts`,
`hooks/useUserEventosRecientes.ts`, más `EventoRecienteItemSchema`/`EventosRecientesOutSchema` en
`types/schemas.ts`. No confundir con `RecentActivityPanel.tsx`/`MAX_EVENTOS_RECIENTES` (§ arriba)
— ese es un panel client-side transitorio en memoria (diffs de polling, sin persistencia ni
llamada propia a la API), completamente distinto de este panel nuevo que sí lee un endpoint real
respaldado por la lista acotada de Redis. Sin lógica de negocio nueva: la API ya decide qué
entra en la lista y en qué orden, el frontend solo la muestra.
