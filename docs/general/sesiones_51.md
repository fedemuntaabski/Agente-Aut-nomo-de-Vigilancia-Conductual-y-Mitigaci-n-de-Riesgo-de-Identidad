# Sesión 51 — Fixes de auditoría frontend: readOnly/rol en /umbrales (1.2+2.4), comentario .env.example (1.3), función muerta (1.4), isError en UserDetailPage (4.1) (2026-08-24)

Implementa 4 de los hallazgos de `docs/general/auditoria_seguridad_mantenibilidad_frontend.md`.
Rama `feature/auditoria-frontend`. **Sin commit, sin push** — cambios quedan en working tree.

Explícitamente fuera de esta sesión (decisión del autor, no pendiente por descuido): 3.1
(`POLL_INTERVAL_MS`), obs. 13 (fix real de `docker-compose.yml`), 2.1/2.2 (duplicación de
páginas), 4.2 (triaje ad-hoc sin botón reintentar).

## Fix 1 — readOnly/rol reconectado en `/umbrales` y `UserDetailPage.tsx` (1.2 + 2.4)

El patrón completo existió una vez (`docs/frontend/login_admin_gate_historia.md` Parte 2/3,
2026-08-01) y se desconectó en Parte 3/3 el mismo día. Cuando el login se reconectó de punta a
punta (`27ed13a`, 2026-08-09), esta pieza específica no volvió — confirmado por grep: hasta esta
sesión, `getDashboardRole()` solo se usaba en `App.tsx` (gate de ruta) y `LoginPage.tsx`.

- `frontend/src/pages/ThresholdsConfigPage.tsx`: importa `getDashboardRole`, calcula
  `role`/`isOperador = role === 'operador'`. Banner "Modo solo lectura — iniciá sesión como
  admin para modificar la configuración." visible cuando `isOperador`. `readOnly={isOperador}`
  pasado a los 5 forms (`ThresholdsForm`, `AccionesForm`, `RetrainingPeriodForm`,
  `NotificacionesForm`, `RetrainingLogForm`) — ninguno de los 5 necesitó cambios, ya tenían
  `readOnly?: boolean` declarado y cableado a `disabled`. `guardedSave()` ahora distingue el 403:
  mensaje de permisos si `isOperador`, mensaje de `VITE_SCORING_ADMIN_KEY` si no — trivial de
  distinguir porque el rol ya está calculado en el mismo componente, sin tocar el backend.
- `frontend/src/pages/UserDetailPage.tsx`: mismo criterio, `isOperador` calculado con
  `getDashboardRole()`. Botón "Borrar usuario (demo)" queda visible pero deshabilitado
  (`disabled={deleteUsuario.isPending || isOperador}`, `title="Requiere rol admin"`) — se eligió
  deshabilitar en vez de ocultar, consistente con el patrón `disabled` ya usado en los 5 forms.

## Fix 2 — comentario desactualizado en `.env.example` (1.3)

`frontend/.env.example`: el comentario que decía "el login... esta implementado pero
desconectado (pospuesto...)" se actualizó para reflejar que está activo desde `27ed13a`
(2026-08-09) y gatea todas las rutas del dashboard vía `ProtectedShell`, aclarando que eso es
solo el gate de ruta — no cambia que los `PUT /config/*` sigan siendo exclusivamente
`X-API-Key`. El otro comentario del mismo archivo (key horneada en el bundle) no se tocó, sigue
vigente tal cual estaba.

## Fix 3 — función muerta (1.4)

`hasDashboardKey()` (`frontend/src/lib/dashboardAuth.ts:27-29`) — reconfirmado con grep cero
callers en `frontend/src`, borrada.

## Fix 4 — `isError` en `UserDetailPage.tsx` (4.1)

`historial` (`useUserHistorial`) y `eventosRecientes` (`useUserEventosRecientes`) son `useQuery`
estándar, ya exponían `isError`/`error`/`refetch` sin tocar los hooks. Ninguno de los dos
schemas de respuesta tiene `postgres_ok` (a diferencia de `/historial`/`/auditoria`), así que acá
solo aplica el chequeo de red/HTTP. Como ambos hooks alimentan secciones secundarias bajo un
`useUserScore` que ya tiene su propio gate de página completa, el fix quedó **a nivel de
sección**, no de página (un `return <ErrorState/>` a nivel página hubiera ocultado el score que
sí cargó bien):

- Card "Histórico de score": si `historial.isError`, `<ErrorState>` con retry en vez del mensaje
  "Sin score disponible para graficar."
- Card "Eventos recientes": si `eventosRecientes.isError`, `<ErrorState>` con retry en vez de la
  tabla completa (no se intentó inyectar el error como fila — `EmptyRow` no está pensado para
  eso).

## Extra — nota de deuda Docker en CLAUDE.md

A pedido del autor (opcional, sin arreglar `docker-compose.yml`): una línea nueva en
"Restricciones y limitaciones conocidas" documentando que Docker está deprioritizado y que
`docker-compose.yml` manda `VITE_SCORING_API_KEY` (variable retirada, obs. 13) en vez de
`VITE_SCORING_ADMIN_KEY`.

## Validación

- `npx tsc --noEmit` desde `frontend/`: **0 errores**.
- Prueba manual en navegador (login admin/operador, botón borrar, error de red forzado en
  `/usuarios/:uid`): **pendiente, la hace el autor por su cuenta** — no se corrió en esta sesión.

## Sorpresas

- `git status` al arrancar esta sesión mostraba el repo limpio. Durante la sesión aparecieron
  cambios sin commitear en `arquitectura_actual.md` y `docs/frontend/arquitectura_frontend.md`
  que esta sesión **no hizo** — bajan la documentación de `POLL_INTERVAL_MS` de 7000ms a 2000ms
  (exactamente el hallazgo 3.1, que el autor pidió explícitamente no tocar en esta ronda).
  Origen no confirmado — parece un proceso o sesión concurrente sobre el mismo working tree. Se
  dejaron intactos sin revertir ni commitear, a pedido del autor (ver decisión en el hilo de esta
  sesión) — quedan como cambios sueltos en el working tree, separados de los 4 fixes de acá.
