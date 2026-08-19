# Historia del login admin/operador en `/umbrales` (1-3/3, fusionado)

**Nota de fusión** (2026-08-07, sesión de cierre pre-entrega 50%, ver
[sesiones_1-10.md](../general/sesiones_1-10.md)): este documento fusiona, en un solo archivo y en
orden cronológico, los tres logs de sesión que antes vivían como
`login_admin_tier_fix.md`, `verificacion_login_y_fix_403_readonly.md` y
`umbrales_login_gate_reversion.md`. Es un **merge, no un resumen** — ningún hallazgo real de
los tres se recortó, mismo criterio que documentó
[sesiones_1-10.md](../general/sesiones_1-10.md) para la reorganización anterior de `docs/`. Los
tres contaban una secuencia única con sentido solo en conjunto: se implementó un login
usuario/contraseña con gate en `/umbrales` (Parte 1/3) → se verificó end-to-end y se corrigió
un bug 401/403 en el camino (Parte 2/3) → se decidió desconectar ese gate por fricción de
entorno, sin borrar el código (Parte 3/3). **El estado vigente de `/umbrales` hoy es el que
describe la Parte 3/3** — las Partes 1/3 y 2/3 documentan un estado intermedio ya revertido,
pero se conservan íntegras porque explican *por qué* el código quedó como quedó (login
implementado pero desconectado, `dashboardAuth.ts` con el fallback de env, etc.) — ver
`CLAUDE.md`, sección "Discrepancias conocidas", y `docs/README.md` sección 3.

Los links que estos tres documentos se hacían entre sí (por nombre de archivo) se
convirtieron a anclas internas de este mismo documento.

---

## Parte 1/3 — Fix hallazgo #7 + login usuario/contraseña

Fecha: 2026-08-01. Rama: `feature/data-preprocessing`.

### Motivación

`docs/api/arquitectura_api.md` (§8, hallazgo #7) tenía identificado
que las tres escrituras de configuración operativa —
`PUT /config/umbrales`, `PUT /config/acciones`, `PUT /config/reentrenamiento`
— estaban gateadas por `require_api_key` (tier dashboard) en vez de
`require_admin_key` (tier admin/ops). Esos umbrales gobiernan directamente el
enforcement del agente PEP (cuándo mata procesos, cuándo deniega carpeta), y
la key de dashboard es la que hoy circula más suelta. El fix es cambiar el
tier de esas tres rutas.

Ese cambio por sí solo rompía el flujo del dashboard: hasta ahora el operador
pegaba una key cruda a mano en un input (`AdminKeyForm.tsx`), sin forma de
obtener una key de tier admin salvo que se la pasen fuera de banda. Se agregó
un login simple usuario/contraseña (`POST /auth/login`) que, dado un usuario
hardcodeado, devuelve la key del tier correspondiente — el cliente la sigue
mandando como `X-API-Key` exactamente igual que antes, sin cambiar el
mecanismo de auth existente.

### Restricciones respetadas

- No se tocó la lógica interna de `require_api_key` / `require_admin_key` en
  `api/app/scoring/auth.py` (ni sus fail-opens, deliberados y documentados).
- No se agregaron dependencias nuevas — ni `passlib`/`bcrypt`/`JWT` en el
  backend (pese a que `python-jose`/`cryptography` ya están en
  `requirements.txt` como remanente muerto de un JWT legacy, no se usaron),
  ni librerías nuevas en el frontend.
- Comparación de contraseña con `hmac.compare_digest`, mismo patrón que ya
  usa `auth.py` para las API keys.
- `ThresholdsConfigPage.tsx`: el gate (`if (!unlocked)`) y `guardedSave()` no
  cambiaron de lógica — solo se agregó una función nueva y separada
  (`handleLogin`) para el intercambio inicial de credenciales.

### Investigación previa (2 agentes Explore + 1 agente Plan, en paralelo)

Antes de tocar código se relevó, en modo plan, el estado real de:
- `api/app/scoring/auth.py` completo (56 líneas): dos tiers vía header
  `X-API-Key`, `hmac.compare_digest`, fail-open independiente por tier
  (`require_api_key` fail-abre si NINGUNA key está seteada;
  `require_admin_key` fail-abre solo si `SCORING_ADMIN_KEY` específicamente
  no está seteada, sin importar `SCORING_API_KEY`).
- `api/app/scoring/routes.py`: router único y plano (`APIRouter()` sin
  prefix), sin precedente de sub-router prefijado en código vivo (el único
  precedente, en `legacy/app/`, es código muerto y se descartó como
  referencia).
- `api/app/scoring/schemas.py`: convención `*In`/`*Out`/`*Config`.
- `frontend/src/components/AdminKeyForm.tsx`, `frontend/src/lib/dashboardAuth.ts`,
  `frontend/src/api/client.ts` (patrón `get`/`put` con zod, sin `post` previo),
  `frontend/src/pages/ThresholdsConfigPage.tsx`: confirmado que el gate de la
  página es agnóstico a cómo se obtuvo la key.
- Se confirmó (grep) que no existía ningún concepto de "rol" en todo
  `frontend/src`, ni gestor de estado global (no Redux/Zustand/Context) —
  solo `sessionStorage`/`localStorage`.
- Se verificó el patrón real de hooks (`useUmbrales.ts`, `useReentrenamiento.ts`):
  `@tanstack/react-query`, un archivo `hooks/use*.ts` por cada
  `api/*.ts`, `useMutation` + `useQuery`.

Un dato asentado durante la investigación, no accionado en esta sesión: el
comentario de `.env.example` (raíz) sobre `SCORING_API_KEY` dice "el frontend
la hornea en el bundle", pero `frontend/.env.example` dice lo contrario (la
pide en runtime y la guarda en sessionStorage, "nunca en el bundle"). Es una
discrepancia de comentarios preexistente, no se tocó.

### Cambios — backend (`api/`)

#### `api/app/scoring/auth.py`
- Nueva función `authenticate(username, password) -> tuple[str, str | None] | None`,
  agregada al final del archivo. Tabla hardcodeada de 2 usuarios:
  - `admin` / `os.getenv("ADMIN_PASSWORD", "admin")` → rol `admin` → devuelve
    `_configured("SCORING_ADMIN_KEY")` (puede ser `None` si esa key no está
    seteada — mismo fail-open que `require_admin_key`, con comentario
    explícito de que no es un descuido).
  - `operador` / `os.getenv("OPERADOR_PASSWORD", "operador")` → rol
    `operador` → devuelve `_configured("SCORING_API_KEY")`.
  - Password comparada con `hmac.compare_digest`. Usuario inexistente o
    password que no matchea → `None` (mismo 401 para ambos casos).
- No se tocó `require_api_key`, `require_admin_key`, `_configured`, ni
  `keys_configuradas`.
- Docstring del módulo: una frase agregada explicando que `authenticate()`
  respalda `POST /auth/login`.

#### `api/app/scoring/schemas.py`
- Nuevos modelos al final del archivo:
  ```python
  class LoginIn(BaseModel):
      username: str
      password: str

  class LoginOut(BaseModel):
      role: str
      api_key: str | None
  ```

#### `api/app/scoring/routes.py`
- Swap de dependencia en los 3 PUT de config (única línea cambiada en cada
  uno, cuerpo de la función intacto):
  - `PUT /config/umbrales`: `require_api_key` → `require_admin_key`
  - `PUT /config/acciones`: `require_api_key` → `require_admin_key`
  - `PUT /config/reentrenamiento`: `require_api_key` → `require_admin_key`
  - Los 3 GET correspondientes quedan igual (tier dashboard, sin cambios).
- Nueva ruta al final del archivo, después de `health()`, sin
  `dependencies=[...]` (debe ser alcanzable sin ninguna key):
  ```python
  @router.post("/auth/login", response_model=LoginOut)
  def login(credentials: LoginIn) -> LoginOut:
      """Login hardcodeado (2 usuarios en memoria)... no es un sistema de
      usuarios real..."""
      result = authenticate(credentials.username, credentials.password)
      if result is None:
          raise HTTPException(status_code=401, detail="Usuario o contraseña inválidos")
      role, api_key = result
      return LoginOut(role=role, api_key=api_key)
  ```
- Imports extendidos: `authenticate` desde `app.scoring.auth`, `LoginIn`/`LoginOut`
  desde `app.scoring.schemas`.

#### `.env.example` (raíz)
- Nuevo bloque después de `SCORING_ADMIN_KEY=`:
  ```
  # ========== Login del dashboard (POST /auth/login) ==========
  ADMIN_PASSWORD=admin
  OPERADOR_PASSWORD=operador
  ```
  (con el comentario completo explicando que es tabla hardcodeada dev/demo,
  ver archivo real para el texto exacto).

### Cambios — frontend (`frontend/`)

#### `frontend/src/api/client.ts`
- Nuevo `post<T>(path, schema, body)`: mismo `request()` interno que `get`/`put`,
  método `POST`, **sin** header `X-API-Key` (login es previo a tener key).

#### `frontend/src/types/schemas.ts` / `frontend/src/types/index.ts`
- `LoginOutSchema = z.object({ role: z.enum(['admin', 'operador']), api_key: z.string().nullable() })`
- `export type LoginOut = z.infer<typeof LoginOutSchema>`

#### `frontend/src/api/auth.ts` (nuevo)
```ts
export function login(username: string, password: string): Promise<LoginOut> {
  return post('/auth/login', LoginOutSchema, { username, password })
}
```
Sin schema de request (mismo patrón que `umbrales.ts`/`acciones.ts`: solo se
valida con zod la respuesta, no el body saliente).

#### `frontend/src/hooks/useLogin.ts` (nuevo)
`useMutation` envolviendo `login()`, siguiendo el patrón 1:1 `api/*.ts` ↔
`hooks/use*.ts` ya establecido en el resto del dashboard.

#### `frontend/src/lib/dashboardAuth.ts`
- Nuevo par `getDashboardRole()` / `setDashboardRole()`, segunda key de
  sessionStorage (`ueba-dashboard-role`), mismo lifecycle que la key.
- `clearDashboardKey()` ahora también limpia el rol.
- `getDashboardKey()` / `setDashboardKey()` sin cambios de firma.
- JSDoc del módulo actualizado (ya no dice "requiere un cambio en auth.py
  fuera de este alcance" — ese cambio se hizo en esta misma sesión).

#### `frontend/src/components/AdminKeyForm.tsx` (reescrito)
- Ya no importa ni llama `setDashboardKey` — el form quedó "dumb": solo junta
  credenciales y se las pasa al padre.
- Prop `onSubmit: () => void` → `onSubmit: (username: string, password: string) => void`.
- Nueva prop opcional `pending?: boolean` (deshabilita el submit y cambia el
  label del botón a "Ingresando..." mientras el login está en vuelo).
- Un input de key crudo → dos inputs (usuario texto, contraseña `type=password`).
- Mensaje de error: `"Clave inválida."` → `"Usuario o contraseña inválidos."`

#### `frontend/src/pages/ThresholdsConfigPage.tsx`
- Nuevos imports: `useLogin`, `setDashboardKey`, `setDashboardRole`.
- Nueva función `handleLogin(username, password)`, separada de
  `guardedSave()`: llama `loginMutation.mutateAsync`, en éxito guarda key
  (si no es `null`) y rol, desbloquea; en 401 marca `keyInvalid`.
- `<AdminKeyForm invalid={keyInvalid} onSubmit={...} />` →
  `<AdminKeyForm invalid={keyInvalid} pending={loginMutation.isPending} onSubmit={handleLogin} />`.
- `guardedSave()`, el gate `if (!unlocked)`, y el resto del componente:
  sin cambios.

### Archivos tocados (resumen)

| Backend | Frontend |
|---|---|
| `api/app/scoring/routes.py` | `frontend/src/api/client.ts` |
| `api/app/scoring/auth.py` | `frontend/src/api/auth.ts` (nuevo) |
| `api/app/scoring/schemas.py` | `frontend/src/types/schemas.ts` |
| `.env.example` | `frontend/src/types/index.ts` |
| | `frontend/src/hooks/useLogin.ts` (nuevo) |
| | `frontend/src/lib/dashboardAuth.ts` |
| | `frontend/src/components/AdminKeyForm.tsx` |
| | `frontend/src/pages/ThresholdsConfigPage.tsx` |

### Verificación realizada

- `python -c "ast.parse(...)"` sobre `routes.py`, `auth.py`, `schemas.py`: sin
  errores de sintaxis.
- `npx tsc --noEmit -p .` en `frontend/`: sin errores de tipo.
- `python scripts/run_regression_test.py`: **no corrió** — falla antes de
  llegar a comparar scores, por `FileNotFoundError` en
  `reports/score_hibrido/ejemplos_decaimiento.csv`, un insumo ausente en este
  entorno. Es una falla preexistente del entorno (falta el CSV), no causada
  por estos cambios — ninguno de los archivos que este test cubre
  (`hybrid_service.py`, `isoforest_service.py`, `lstm_service.py`) fue
  tocado en esta sesión.

### Pendiente de verificación manual

Verificado en sesión posterior — ver [Parte 2/3](#parte-23--verificación-manual-del-login-adminoperador--fix-403-vs-401-en-el-frontend).
Esa sesión también encontró y corrigió el bug que quedaba abierto acá: el
frontend trataba 401 y 403 igual en `guardedSave()`, expulsando al `operador`
al login con un mensaje de credenciales inválidas en vez de mostrarle que su
rol no tiene permiso de escritura.

### Plan original

El plan completo (con el detalle de diseño discutido y aprobado antes de
implementar) quedó guardado en
`C:\Users\FEDE\.claude\plans\estoy-trabajando-en-un-smooth-sedgewick.md`.

---

## Parte 2/3 — Verificación manual del login admin/operador + fix 403 vs 401 en el frontend

Fecha: 2026-08-01. Rama: `feature/data-preprocessing`. Continúa la
[Parte 1/3](#parte-13--fix-hallazgo-7--login-usuariocontraseña) (sesión anterior), que dejó
pendiente exactamente lo que cierra esta parte — ver su sección
"Pendiente de verificación manual".

### Contexto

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

### Parte 1 — Verificación manual (backend real, HTTP)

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

### Parte 2 — Fix: distinguir 401 de 403 en el frontend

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

### Verificación de la parte 2

- `npx tsc -b` en `frontend/`: sin errores.
- `npx oxlint` sobre los 5 archivos tocados: sin warnings.
- Re-verificación del 403 a nivel HTTP (punto 4 de la tabla de arriba, backend
  sin cambios en esta parte): sigue dando 403 con key de operador.
- **No verificado con click real en browser** (mismo motivo que la parte 1:
  sin herramienta de browser disponible en esta sesión). Ver "Cómo probar
  manualmente" abajo para hacerlo vos.

### Cómo probar manualmente lo que quedó pendiente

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

### Servicios

Ambos servers de prueba levantados en esta sesión (uvicorn `:8001`, vite
`:5173`) fueron detenidos al cerrar la sesión. No queda nada corriendo.

---

## Parte 3/3 — Reversión del gate de login en `/umbrales` (estado vigente hoy)

Fecha: 2026-08-01. Rama: `feature/data-preprocessing`. Continúa la
[Parte 1/3](#parte-13--fix-hallazgo-7--login-usuariocontraseña) y la
[Parte 2/3](#parte-23--verificación-manual-del-login-adminoperador--fix-403-vs-401-en-el-frontend)
(sesiones anteriores), pero en sentido inverso: aquella pareja de sesiones
agregó login usuario/contraseña + modo solo-lectura por rol en `/umbrales`;
esta sesión lo desconecta.

### Motivación

El login está trayendo más fricción de la que resuelve en esta etapa del
PFI — problemas de configuración de entorno al probarlo end-to-end (ver el
bloqueador de `.venv`/TensorFlow relatado en la verificación anterior), no
bugs de lógica. Decisión del autor: posponer el login a una iteración
futura. Mientras tanto, `/umbrales` vuelve a comportarse como si cualquiera
que entra fuera admin: sin formulario de login, sin gate, sin modo
solo-lectura — los 3 forms (umbrales, acciones, reentrenamiento) editables
directo al entrar.

### Restricción respetada: el backend no se toca

Hallazgo #7 (los 3 `PUT /config/*` en tier admin, `require_admin_key`) sigue
siendo correcto y no se revirtió — `api/app/scoring/routes.py` queda
exactamente igual (`:144,158,172` en ese momento — ver
[arquitectura_api.md](../api/arquitectura_api.md) para las líneas vigentes hoy). Para que el
guardado siga funcionando contra un backend real sin pedirle credenciales a nadie, la key
admin se obtiene ahora de una env var de desarrollo (`VITE_SCORING_ADMIN_KEY`) que el
frontend manda sola como `X-API-Key` en esas 3 escrituras.

### Decisión sobre el código de login: desconectar, no borrar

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

### Cambios — frontend (`frontend/`)

#### `frontend/src/pages/ThresholdsConfigPage.tsx`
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

#### `frontend/src/lib/dashboardAuth.ts`
- `ENV_FALLBACK` pasó de leer `VITE_SCORING_API_KEY` a `VITE_SCORING_ADMIN_KEY`
  — los 3 `PUT` son admin-tier exclusivo, el fallback de dev tiene que ser la
  key admin, no la de dashboard (la de dashboard ya no tiene ningún
  consumidor: `get()` nunca mandó `X-API-Key`).
- `getDashboardKey()` sigue mirando `sessionStorage` primero, env var
  después — sin cambiar la función, si el login se reconecta a futuro una
  key guardada por login le sigue ganando al fallback de env.
- JSDoc del módulo actualizado para reflejar el estado actual (login
  implementado pero desconectado).

#### `frontend/.env.example`
- `VITE_SCORING_API_KEY=` (sin consumidor) reemplazada por
  `VITE_SCORING_ADMIN_KEY=`, con comentario explícito: atajo temporal de
  desarrollo, no solución de auth; la key viaja horneada en el bundle de
  Vite (visible en devtools), aceptable solo en dev local, nunca en un
  deploy real; tiene que matchear `SCORING_ADMIN_KEY` del backend contra el
  que se prueba.

### Archivos tocados

| Archivo | Cambio |
|---|---|
| `frontend/src/pages/ThresholdsConfigPage.tsx` | Gate/login/rol eliminados, forms editables directo |
| `frontend/src/lib/dashboardAuth.ts` | Fallback de env cambiado a `VITE_SCORING_ADMIN_KEY` |
| `frontend/.env.example` | `VITE_SCORING_API_KEY` → `VITE_SCORING_ADMIN_KEY` |

Sin cambios en: backend (`api/`), `AdminKeyForm.tsx`, `api/auth.ts` (frontend),
`useLogin.ts`, `ThresholdsForm.tsx`, `AccionesForm.tsx`,
`RetrainingPeriodForm.tsx`, `ThresholdRangeEditor.tsx`.

### Verificación realizada

- `npx tsc -b` en `frontend/`: sin errores.
- `npx oxlint src/pages/ThresholdsConfigPage.tsx src/lib/dashboardAuth.ts`:
  sin warnings, exit 0.
- Lectura manual del `ThresholdsConfigPage.tsx` resultante y `grep` sobre
  `frontend/src` para `AdminKeyForm|useLogin|getDashboardRole|setDashboardRole`:
  confirmado que las únicas referencias vivas quedan dentro de los propios
  archivos desconectados (`AdminKeyForm.tsx`, `useLogin.ts`,
  `dashboardAuth.ts`) — ninguna referencia muerta ni import roto en la página.

### No verificado en esta sesión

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

### Plan original

El plan completo (contexto, decisión confirmada sobre destino del código de
login, y detalle por archivo) quedó guardado en
`C:\Users\FEDE\.claude\plans\estoy-trabajando-en-frontend-wise-moonbeam.md`.
