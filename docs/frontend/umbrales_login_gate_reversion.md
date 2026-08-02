# Reversión del gate de login en `/umbrales` — resumen de sesión

Fecha: 2026-08-01. Rama: `feature/data-preprocessing`. Continúa
[`login_admin_tier_fix.md`](login_admin_tier_fix.md) y
[`verificacion_login_y_fix_403_readonly.md`](verificacion_login_y_fix_403_readonly.md)
(sesiones anteriores), pero en sentido inverso: aquella pareja de sesiones
agregó login usuario/contraseña + modo solo-lectura por rol en `/umbrales`;
esta sesión lo desconecta.

## Motivación

El login está trayendo más fricción de la que resuelve en esta etapa del
PFI — problemas de configuración de entorno al probarlo end-to-end (ver el
bloqueador de `.venv`/TensorFlow relatado en la verificación anterior), no
bugs de lógica. Decisión del autor: posponer el login a una iteración
futura. Mientras tanto, `/umbrales` vuelve a comportarse como si cualquiera
que entra fuera admin: sin formulario de login, sin gate, sin modo
solo-lectura — los 3 forms (umbrales, acciones, reentrenamiento) editables
directo al entrar.

## Restricción respetada: el backend no se toca

Hallazgo #7 (los 3 `PUT /config/*` en tier admin, `require_admin_key`) sigue
siendo correcto y no se revirtió — `api/app/scoring/routes.py` queda
exactamente igual (`:144,158,172`). Para que el guardado siga funcionando
contra un backend real sin pedirle credenciales a nadie, la key admin se
obtiene ahora de una env var de desarrollo (`VITE_SCORING_ADMIN_KEY`) que el
frontend manda sola como `X-API-Key` en esas 3 escrituras.

## Decisión sobre el código de login: desconectar, no borrar

Confirmado con el autor antes de tocar código: el login está pospuesto, no
descartado. Se deja **intacto pero desconectado** de la página — nada se
borró:

- `frontend/src/components/AdminKeyForm.tsx` — sigue ahí, funcional, sin
  importar desde ningún lado.
- `frontend/src/api/auth.ts`, `frontend/src/hooks/useLogin.ts` — ídem.
- `frontend/src/lib/dashboardAuth.ts`: `getDashboardRole`/`setDashboardRole`
  quedan sin uso pero sin tocar.
- Backend: `POST /auth/login`, `authenticate()` en `auth.py`, `LoginIn`/
  `LoginOut` en `schemas.py` — sin cambios, endpoint sigue vivo y responde
  igual que antes (solo que el frontend ya no lo llama).

Reconectar en el futuro es extender (volver a importar y usar lo que ya
existe), no reescribir — filosofía de ingeniería del proyecto (CLAUDE.md
punto 9).

## Cambios — frontend (`frontend/`)

### `frontend/src/pages/ThresholdsConfigPage.tsx`
- Eliminados: import y uso de `AdminKeyForm`, `useLogin`; imports de
  `getDashboardRole`, `setDashboardRole`, `hasDashboardKey`, `setDashboardKey`,
  `clearDashboardKey` desde `dashboardAuth` (la página ya no toca key/rol
  directamente — `put()` en `client.ts` la resuelve sola vía
  `getDashboardKey()`).
- Eliminados: estado `unlocked`, `keyInvalid`, `role`, derivado `isOperador`,
  función `handleLogin`.
- Eliminado el `if (!unlocked) return <AdminKeyForm .../>` — la página entra
  directo a `isPending`/`isError`/forms.
- Eliminados el banner "Modo solo lectura..." y las props `readOnly={isOperador}`
  pasadas a `ThresholdsForm`, `AccionesForm`, `RetrainingPeriodForm` (sin la
  prop, quedan editables por defecto).
- `guardedSave` simplificado: sin sesión/gate que limpiar, se eliminó la rama
  `status === 401` (nunca la devuelve `require_admin_key` — solo 403 o pasa
  fail-open). La rama `status === 403` se mantiene pero cambia el mensaje: de
  "tu rol no alcanza, iniciá sesión como admin" a uno accionable para dev
  ("Falta configurar VITE_SCORING_ADMIN_KEY en frontend/.env, o no coincide
  con SCORING_ADMIN_KEY del backend").
- `ThresholdsForm`, `AccionesForm`, `RetrainingPeriodForm`,
  `ThresholdRangeEditor`: **sin cambios** — su prop `readOnly`/`disabled` es
  genérica y reutilizable, se queda ahí sin uso actual, no se eliminó de esos
  componentes.

### `frontend/src/lib/dashboardAuth.ts`
- `ENV_FALLBACK` pasó de leer `VITE_SCORING_API_KEY` a `VITE_SCORING_ADMIN_KEY`
  — los 3 `PUT` son admin-tier exclusivo, el fallback de dev tiene que ser la
  key admin, no la de dashboard (la de dashboard ya no tiene ningún
  consumidor: `get()` nunca mandó `X-API-Key`).
- `getDashboardKey()` sigue mirando `sessionStorage` primero, env var
  después — sin cambiar la función, si el login se reconecta a futuro una
  key guardada por login le sigue ganando al fallback de env.
- JSDoc del módulo actualizado para reflejar el estado actual (login
  implementado pero desconectado).

### `frontend/.env.example`
- `VITE_SCORING_API_KEY=` (sin consumidor) reemplazada por
  `VITE_SCORING_ADMIN_KEY=`, con comentario explícito: atajo temporal de
  desarrollo, no solución de auth; la key viaja horneada en el bundle de
  Vite (visible en devtools), aceptable solo en dev local, nunca en un
  deploy real; tiene que matchear `SCORING_ADMIN_KEY` del backend contra el
  que se prueba.

## Archivos tocados

| Archivo | Cambio |
|---|---|
| `frontend/src/pages/ThresholdsConfigPage.tsx` | Gate/login/rol eliminados, forms editables directo |
| `frontend/src/lib/dashboardAuth.ts` | Fallback de env cambiado a `VITE_SCORING_ADMIN_KEY` |
| `frontend/.env.example` | `VITE_SCORING_API_KEY` → `VITE_SCORING_ADMIN_KEY` |

Sin cambios en: backend (`api/`), `AdminKeyForm.tsx`, `api/auth.ts` (frontend),
`useLogin.ts`, `ThresholdsForm.tsx`, `AccionesForm.tsx`,
`RetrainingPeriodForm.tsx`, `ThresholdRangeEditor.tsx`.

## Verificación realizada

- `npx tsc -b` en `frontend/`: sin errores.
- `npx oxlint src/pages/ThresholdsConfigPage.tsx src/lib/dashboardAuth.ts`:
  sin warnings, exit 0.
- Lectura manual del `ThresholdsConfigPage.tsx` resultante y `grep` sobre
  `frontend/src` para `AdminKeyForm|useLogin|getDashboardRole|setDashboardRole`:
  confirmado que las únicas referencias vivas quedan dentro de los propios
  archivos desconectados (`AdminKeyForm.tsx`, `useLogin.ts`,
  `dashboardAuth.ts`) — ninguna referencia muerta ni import roto en la página.

## No verificado en esta sesión

Sin servidor disponible para click-test real (mismo límite que las 2
sesiones anteriores). Cómo probarlo manualmente:

1. Backend, desde `api/`, con el `.venv` del proyecto:
   ```
   SCORING_API_KEY=<key-dashboard> SCORING_ADMIN_KEY=<key-admin> \
   SCORING_FAKE_REDIS=1 \
   ../.venv/Scripts/python.exe -m uvicorn app.scoring.main:app --port 8001
   ```
2. Frontend, desde `frontend/`, con un `.env` local (gitignored):
   ```
   VITE_API_URL=http://127.0.0.1:8001
   VITE_SCORING_ADMIN_KEY=<key-admin>   # mismo valor que SCORING_ADMIN_KEY arriba
   ```
   y `npm run dev`.
3. Entrar a `/umbrales`: debería cargar directo, sin ningún formulario de
   login, los 3 forms habilitados desde el primer render. Guardar cada uno
   de los 3 (umbrales, acciones, reentrenamiento) debería devolver 200 sin
   pedir nada más.
4. Para confirmar el mensaje de error de dev: vaciar o desincronizar
   `VITE_SCORING_ADMIN_KEY` del `.env` de frontend respecto al
   `SCORING_ADMIN_KEY` del backend, reiniciar `npm run dev`, intentar
   guardar cualquiera de los 3 forms → debería mostrar el mensaje "Falta
   configurar VITE_SCORING_ADMIN_KEY..." en el bloque de error del form,
   sin romper la página.

## Plan original

El plan completo (contexto, decisión confirmada sobre destino del código de
login, y detalle por archivo) quedó guardado en
`C:\Users\FEDE\.claude\plans\estoy-trabajando-en-frontend-wise-moonbeam.md`.
