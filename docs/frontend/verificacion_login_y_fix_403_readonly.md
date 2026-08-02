# Verificación manual del login admin/operador + fix 403 vs 401 en el frontend

Fecha: 2026-08-01. Rama: `feature/data-preprocessing`. Continúa
[`login_admin_tier_fix.md`](login_admin_tier_fix.md) (sesión anterior), que dejó
pendiente exactamente lo que cierra este documento — ver su sección
"Pendiente de verificación manual".

## Contexto

La sesión anterior corrigió hallazgo #7 (los 3 `PUT /config/*` pasaron de
`require_api_key` a `require_admin_key`) y agregó `POST /auth/login`, pero eso
nunca se probó de punta a punta, y dejó un bug conocido: `guardedSave()` en
`ThresholdsConfigPage.tsx` trataba 401 y 403 igual — un `operador` con
credenciales válidas pero sin permiso de escritura era expulsado al login con
el mensaje "Usuario o contraseña inválidos.", que es incorrecto (su sesión es
válida, lo que no tiene es el rol).

Esta sesión hizo dos cosas en orden: (1) verificó manualmente el fix de la
sesión anterior contra un server real, y (2) corrigió el bug 401/403 en el
frontend, condicionado a que (1) confirmara el problema.

## Parte 1 — Verificación manual (backend real, HTTP)

Bloqueador encontrado primero: la API no levantaba. `load_artifacts()`
(`api/app/scoring/artifacts.py:61`) fallaba deserializando
`lstm_autoencoder.keras` con `TypeError: ... Unrecognized keyword arguments
passed to Embedding: {'quantization_config': None}`. Causa: se estaba
invocando con el Python global del sistema (`tensorflow==2.18.1`,
`keras==3.12.0`), no con el `.venv` del proyecto (`tensorflow==2.16.1`,
`keras==3.15.1`, la versión que matchea `scripts/requirements.txt`, con la
que se entrenó/guardó el modelo). No es un bug de código ni algo introducido
por estos cambios — es un error de invocación. Con el `.venv` correcto la API
levantó sin problema.

Con `SCORING_FAKE_REDIS=1` y keys/passwords de prueba
(`SCORING_API_KEY=test-dashboard-key`, `SCORING_ADMIN_KEY=test-admin-key`,
`ADMIN_PASSWORD=admintest`, `OPERADOR_PASSWORD=operadortest`), contra
`uvicorn app.scoring.main:app --port 8001`, vía `curl`:

| # | Prueba | Resultado |
|---|---|---|
| 1 | `POST /auth/login` admin válido | 200, `{"role":"admin","api_key":"test-admin-key"}` |
| 2 | `POST /auth/login` operador válido | 200, `{"role":"operador","api_key":"test-dashboard-key"}` |
| 3 | `POST /auth/login` password incorrecta | 401, `"Usuario o contraseña inválidos"` |
| 4 | `PUT /config/umbrales` con key operador | **403**, `"Se requiere key de administrador"` |
| 5 | `PUT /config/umbrales` con key admin | 200 |

Los 5 puntos confirman exactamente lo que hallazgo #7 debía lograr: los 3
`PUT /config/*` están en tier admin, el login devuelve rol+key correctos, y
401/403 son distinguibles por `status` — la pieza que faltaba era pura lógica
de frontend (parte 2).

Frontend (`npm run dev` + API de prueba): se levantó y sirvió sin errores de
build/tipo, pero los puntos de click real (login inválido, login operador
intentando guardar, borrar `sessionStorage` y refrescar) **no se probaron en
esta sesión** — no había herramienta de browser disponible. Se los trazó por
lectura de código en vez de ejecutarlos.

## Parte 2 — Fix: distinguir 401 de 403 en el frontend

Diseño elegido: para el 403, `guardedSave()` ya no limpia key/rol ni fuerza
relogin — re-lanza un `Error` nuevo con el mensaje de permisos, que cada
formulario (`ThresholdsForm`/`AccionesForm`/`RetrainingPeriodForm`) ya sabe
mostrar en su propio bloque de error existente (mismo mecanismo que usan hoy
para cualquier otro error de guardado, sin estado ni prop nueva para el
mensaje). Además, se agregó modo solo-lectura basado en el rol guardado
(`getDashboardRole()`), para no depender de que el operador intente guardar y
reciba el 403 — los 3 forms se deshabilitan directamente si el rol es
`operador`.

Archivos tocados:

- `frontend/src/pages/ThresholdsConfigPage.tsx` — estado `role` (leído de
  `getDashboardRole()`, actualizado en `handleLogin`), `isOperador`, aviso
  "Modo solo lectura — iniciá sesión como admin para modificar la
  configuración." arriba de los forms, prop `readOnly={isOperador}` pasada a
  los 3 forms, `guardedSave()` separa `401` (comportamiento sin cambios) de
  `403` (nuevo: no limpia, re-lanza mensaje de permisos).
- `frontend/src/components/ThresholdsForm.tsx`,
  `frontend/src/components/AccionesForm.tsx`,
  `frontend/src/components/RetrainingPeriodForm.tsx` — prop `readOnly?:
  boolean` nueva, deshabilita inputs/selects y el botón de guardar.
- `frontend/src/components/ThresholdRangeEditor.tsx` — prop `disabled?:
  boolean` nueva (independiente de `lowDisabled`, que es regla de negocio del
  nivel `bajo`), aplicada a ambos inputs (desde/hasta).
- `frontend/src/components/AdminKeyForm.tsx` — sin cambios (a propósito: su
  mensaje de credenciales inválidas sigue siendo correcto para el 401 del
  login en sí).

Sin dependencias nuevas.

## Verificación de la parte 2

- `npx tsc -b` en `frontend/`: sin errores.
- `npx oxlint` sobre los 5 archivos tocados: sin warnings.
- Re-verificación del 403 a nivel HTTP (punto 4 de la tabla de arriba, backend
  sin cambios en esta parte): sigue dando 403 con key de operador.
- **No verificado con click real en browser** (mismo motivo que la parte 1:
  sin herramienta de browser disponible en esta sesión). Ver "Cómo probar
  manualmente" abajo para hacerlo vos.

## Cómo probar manualmente lo que quedó pendiente

1. Backend, desde `api/`, con el `.venv` del proyecto (no el Python global):
   ```
   SCORING_API_KEY=<key-dashboard> SCORING_ADMIN_KEY=<key-admin> \
   ADMIN_PASSWORD=<pass-admin> OPERADOR_PASSWORD=<pass-operador> \
   SCORING_FAKE_REDIS=1 \
   ../.venv/Scripts/python.exe -m uvicorn app.scoring.main:app --port 8001
   ```
   (`SCORING_FAKE_REDIS=1` evita necesitar un Redis real; sin esa variable
   necesitás uno corriendo y apuntado por `REDIS_URL`).
2. Frontend, desde `frontend/`, con un `.env` local (gitignored) apuntando a
   ese puerto:
   ```
   VITE_API_URL=http://127.0.0.1:8001
   ```
   y `npm run dev`.
3. Entrar a `/umbrales`:
   - Sin key guardada → aparece el form de usuario/contraseña.
   - Login con el usuario/password de operador que hayas seteado →
     debería entrar directo en modo solo-lectura (los 3 forms deshabilitados,
     aviso arriba), sin necesidad de intentar guardar.
   - Login con el usuario/password de admin → forms habilitados, guarda sin
     problema.
   - Si de algún modo un `operador` dispara un save y llega un 403 real (rol
     desincronizado de la key guardada), debería ver el mensaje de permisos
     en el bloque de error del form correspondiente, sin volver al login.
   - Borrar la key de `sessionStorage` a mano (`ueba-dashboard-key` y
     `ueba-dashboard-role`) y refrescar → vuelve a pedir login.

## Servicios

Ambos servers de prueba levantados en esta sesión (uvicorn `:8001`, vite
`:5173`) fueron detenidos al cerrar la sesión. No queda nada corriendo.
