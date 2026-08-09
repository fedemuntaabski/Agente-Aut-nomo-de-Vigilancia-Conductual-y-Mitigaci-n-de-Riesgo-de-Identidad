# Sesión 17 — Activar login admin/admin como gate del dashboard

Objetivo de la sesión: convertir el login (`AdminKeyForm.tsx`, `useLogin.ts`, `POST /auth/login`)
en un gate obligatorio del dashboard — hoy cualquiera entraba directo, sin loguearse. Credencial
única `admin`/`admin`, sin roles, sin tabla de usuarios, sin tocar `hybrid_service.py`,
`isoforest_service.py`, `lstm_service.py`, `features.py` ni el motor de scoring/enforcement.

## 1. Paso 0 — lo que había antes de tocar nada

**Backend, resultó no necesitar ningún cambio:**

- `api/app/scoring/auth.py:62-80` (`authenticate()`) ya aceptaba `admin`/`admin` por default:
  `hmac.compare_digest(password, os.getenv("ADMIN_PASSWORD", "admin"))`. `ADMIN_PASSWORD` no está
  seteada en el `.env` de raíz real del proyecto, así que el default rige.
- `api/app/scoring/main.py:25-30`: `api/.env` (que sí tiene `ADMIN_PASSWORD=TU_PASSWORD_ACA` como
  placeholder) está filtrado explícitamente a solo claves `SMTP_*`/`GEMINI_*` al cargar — no pisa
  el default del `.env` de raíz. Es el mismo fix de shadowing documentado en `sesiones_7.md`.
- `POST /auth/login` (`routes.py:380-392`) ya estaba montado y sin guard propio. Devuelve
  `{role, api_key}`, donde `api_key` es la misma `SCORING_ADMIN_KEY` estática ya configurada
  (`TU_SCORING_ADMIN_KEY` en el `.env` de raíz) — no emite un token nuevo. No hay sesión/JWT en
  ningún lado del backend, nunca existió.
- Conclusión: la "Paso 1 — credencial" del pedido original ya estaba resuelta tal cual estaba el
  código. Cero cambios de backend en esta sesión.

**Frontend, piezas construidas pero desconectadas:**

- `AdminKeyForm.tsx`: componente puro (`onSubmit(username, password)`, `invalid`, `pending`), no
  importado en ningún lado.
- `useLogin.ts` + `api/auth.ts`: mutation de TanStack Query sobre `POST /auth/login`, sin
  `onSuccess` — nadie lo llamaba.
- `lib/dashboardAuth.ts`: ya tenía `setDashboardKey`/`getDashboardKey`/`clearDashboardKey`/
  `setDashboardRole`/`getDashboardRole` sobre `sessionStorage`. Faltaba `hasDashboardRole()`.
- `App.tsx`: `BrowserRouter`/`Routes` sin ningún guard — las 7 rutas abiertas.
- Catch encontrado en el paso 0: `frontend/.env` tiene `VITE_SCORING_ADMIN_KEY=TU_SCORING_ADMIN_KEY`
  seteada (fallback de dev ya documentado en `dashboardAuth.ts:5-14`, pensado para cuando el login
  estaba desconectado). Eso hacía que `hasDashboardKey()` ya devolviera `true` sin loguearse
  nadie — gatear sobre presencia de key hubiera sido un no-op. Por eso el gate quedó sobre un flag
  de rol nuevo (`hasDashboardRole()`), independiente de la key. El fallback de key se dejó intacto
  (sigue sirviendo para que los 3 `PUT /config/*` manden `X-API-Key` aunque el login no haya
  seteado una — mismo comportamiento fail-open ya documentado, sin tocar).

## 2. Qué se cambió

- `frontend/src/lib/dashboardAuth.ts`: agregado `hasDashboardRole()` (`Boolean(getDashboardRole())`).
  Nada más tocado en el archivo.
- `frontend/src/pages/LoginPage.tsx` (nuevo): monta `AdminKeyForm` + `useLogin`. Al loguear con
  éxito, `setDashboardRole(role)` + `setDashboardKey(api_key)` (si vino no-nulo) y navega a `/`.
  Si ya hay rol de sesión al entrar a `/login`, redirige directo a `/` (evita mostrar el form de
  nuevo estando logueado).
- `frontend/src/App.tsx`:
  - Ruta nueva `/login` → `LoginPage`.
  - Las 7 rutas existentes (`UsersListPage`, `UserDetailPage`, `HistorialUsuariosPage`,
    `AlertsPage`, `ThresholdsConfigPage`, `AuditoriaPage`, `SystemHealthPage`) quedaron
    envueltas en `ProtectedShell`: sin `hasDashboardRole()`, `<Navigate to="/login" replace/>`;
    con rol, renderiza `Navbar` + el mismo `<Routes>` de siempre, mismos paths, mismos
    elements — cero cambio de comportamiento logueado.
  - Ninguna page ni su lógica interna se tocó.
- Agregado durante la verificación, a pedido del autor tras confirmar que el gate andaba: botón
  "Salir" en el `Navbar`, llama a `clearDashboardKey()` (ya limpiaba key + rol) y navega a
  `/login`. No estaba en el pedido original — el plan lo había dejado explícitamente afuera del
  alcance ("Logout — explícitamente NO se implementa esta sesión"), pero resultó trivial
  reutilizando lo que ya existía, así que se sumó en la misma sesión en vez de quedar pendiente.

## 3. Verificación en vivo — resultado real

API (`uvicorn app.scoring.main:app --port 8001`, contra `.env` de raíz real) y frontend
(`npm run dev`, puerto 5173) levantados.

- **Backend vía `curl`** (antes de tocar el navegador):
  - `POST /auth/login` con `admin`/`admin` → `200 {"role":"admin","api_key":"TU_SCORING_ADMIN_KEY"}`.
  - `POST /auth/login` con `admin`/contraseña incorrecta → `401 {"detail":"Usuario o contraseña
    inválidos"}`.
  - `GET /usuarios` sin `X-API-Key` → `401` (confirma que las keys están configuradas de verdad en
    este entorno, no fail-open).
- **`npx tsc --noEmit`**: sin errores, dos veces (antes y después de agregar el botón de logout).
- **Navegador, probado por el autor** (sin tooling de browser automation disponible en este
  entorno — el agente no tiene Playwright/Puppeteer ni nada que ejecute JS/sessionStorage, así
  que esta parte la corrió el autor directamente, no el agente):
  - Entrar a ruta protegida sin sesión → redirige a `/login`. Confirmado.
  - Login `admin`/`admin` → entra y ve el dashboard. Confirmado.
  - Login con credenciales incorrectas → rechaza con mensaje visible. Confirmado.
  - Flujo completo logueado (ver umbrales, cambiar uno, ver auditoría, ver lista de usuarios) →
    nada roto. Confirmado.
  - Recargar la página logueado → sesión persiste (comportamiento esperado de `sessionStorage`:
    sobrevive al reload, se limpia solo al cerrar la pestaña). Confirmado, no fue solo asumido.
  - Botón "Salir" → cierra sesión y vuelve a `/login`. Confirmado.

## 4. Pendiente / limitaciones conocidas

- El gate es de UX/routing en el frontend, no un mecanismo de seguridad nuevo — la autorización
  real sigue siendo el `X-API-Key` por tier del backend (`require_api_key`/`require_admin_key`),
  sin cambios. Alguien con acceso a devtools puede escribir `ueba-dashboard-role` en
  `sessionStorage` a mano y saltarse el gate de UI, pero no puede llamar a ningún endpoint
  protegido sin una key válida — eso ya estaba así antes de esta sesión y sigue igual.
  `VITE_SCORING_ADMIN_KEY` en `frontend/.env` sigue siendo un fallback de key horneado en el
  bundle (dev-only, ya documentado), no se tocó.
  - TLS/HTTPS sigue pospuesto, fuera de alcance de esta sesión (ya lo estaba).
- No se corrió `scripts/run_regression_test.py`: no se tocó `hybrid_service.py`,
  `isoforest_service.py`, `lstm_service.py` ni `features.py`, no aplica.
