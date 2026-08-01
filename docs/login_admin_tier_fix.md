# Fix hallazgo #7 + login usuario/contraseña — resumen de sesión

Fecha: 2026-08-01. Rama: `feature/data-preprocessing`.

## Motivación

`docs/arquitectura/arquitectura_api.md` (§8, hallazgo #7) tenía identificado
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

## Restricciones respetadas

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

## Investigación previa (2 agentes Explore + 1 agente Plan, en paralelo)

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

## Cambios — backend (`api/`)

### `api/app/scoring/auth.py`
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

### `api/app/scoring/schemas.py`
- Nuevos modelos al final del archivo:
  ```python
  class LoginIn(BaseModel):
      username: str
      password: str

  class LoginOut(BaseModel):
      role: str
      api_key: str | None
  ```

### `api/app/scoring/routes.py`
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

### `.env.example` (raíz)
- Nuevo bloque después de `SCORING_ADMIN_KEY=`:
  ```
  # ========== Login del dashboard (POST /auth/login) ==========
  ADMIN_PASSWORD=admin
  OPERADOR_PASSWORD=operador
  ```
  (con el comentario completo explicando que es tabla hardcodeada dev/demo,
  ver archivo real para el texto exacto).

## Cambios — frontend (`frontend/`)

### `frontend/src/api/client.ts`
- Nuevo `post<T>(path, schema, body)`: mismo `request()` interno que `get`/`put`,
  método `POST`, **sin** header `X-API-Key` (login es previo a tener key).

### `frontend/src/types/schemas.ts` / `frontend/src/types/index.ts`
- `LoginOutSchema = z.object({ role: z.enum(['admin', 'operador']), api_key: z.string().nullable() })`
- `export type LoginOut = z.infer<typeof LoginOutSchema>`

### `frontend/src/api/auth.ts` (nuevo)
```ts
export function login(username: string, password: string): Promise<LoginOut> {
  return post('/auth/login', LoginOutSchema, { username, password })
}
```
Sin schema de request (mismo patrón que `umbrales.ts`/`acciones.ts`: solo se
valida con zod la respuesta, no el body saliente).

### `frontend/src/hooks/useLogin.ts` (nuevo)
`useMutation` envolviendo `login()`, siguiendo el patrón 1:1 `api/*.ts` ↔
`hooks/use*.ts` ya establecido en el resto del dashboard.

### `frontend/src/lib/dashboardAuth.ts`
- Nuevo par `getDashboardRole()` / `setDashboardRole()`, segunda key de
  sessionStorage (`ueba-dashboard-role`), mismo lifecycle que la key.
- `clearDashboardKey()` ahora también limpia el rol.
- `getDashboardKey()` / `setDashboardKey()` sin cambios de firma.
- JSDoc del módulo actualizado (ya no dice "requiere un cambio en auth.py
  fuera de este alcance" — ese cambio se hizo en esta misma sesión).

### `frontend/src/components/AdminKeyForm.tsx` (reescrito)
- Ya no importa ni llama `setDashboardKey` — el form quedó "dumb": solo junta
  credenciales y se las pasa al padre.
- Prop `onSubmit: () => void` → `onSubmit: (username: string, password: string) => void`.
- Nueva prop opcional `pending?: boolean` (deshabilita el submit y cambia el
  label del botón a "Ingresando..." mientras el login está en vuelo).
- Un input de key crudo → dos inputs (usuario texto, contraseña `type=password`).
- Mensaje de error: `"Clave inválida."` → `"Usuario o contraseña inválidos."`

### `frontend/src/pages/ThresholdsConfigPage.tsx`
- Nuevos imports: `useLogin`, `setDashboardKey`, `setDashboardRole`.
- Nueva función `handleLogin(username, password)`, separada de
  `guardedSave()`: llama `loginMutation.mutateAsync`, en éxito guarda key
  (si no es `null`) y rol, desbloquea; en 401 marca `keyInvalid`.
- `<AdminKeyForm invalid={keyInvalid} onSubmit={...} />` →
  `<AdminKeyForm invalid={keyInvalid} pending={loginMutation.isPending} onSubmit={handleLogin} />`.
- `guardedSave()`, el gate `if (!unlocked)`, y el resto del componente:
  sin cambios.

## Archivos tocados (resumen)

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

## Verificación realizada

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

## Pendiente de verificación manual

Verificado en sesión posterior — ver
[`verificacion_login_y_fix_403_readonly.md`](verificacion_login_y_fix_403_readonly.md).
Esa sesión también encontró y corrigió el bug que quedaba abierto acá: el
frontend trataba 401 y 403 igual en `guardedSave()`, expulsando al `operador`
al login con un mensaje de credenciales inválidas en vez de mostrarle que su
rol no tiene permiso de escritura.

## Plan original

El plan completo (con el detalle de diseño discutido y aprobado antes de
implementar) quedó guardado en
`C:\Users\FEDE\.claude\plans\estoy-trabajando-en-un-smooth-sedgewick.md`.
