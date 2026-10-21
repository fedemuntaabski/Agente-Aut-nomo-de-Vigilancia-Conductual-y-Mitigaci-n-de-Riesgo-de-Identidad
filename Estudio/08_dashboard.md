# 08 · Dashboard (frontend)

Base: rama `estudio/defensa-27-10` @ `8e70724`. Solo lectura. Rutas relativas a la raíz; `frontend/src/...` abreviado como `src/...`. Lo que falta: «NO ENCONTRADO».

Stack: React + React Router + TanStack Query + Zod (`src/App.tsx:1-2`, `src/api/client.ts:1`), Tailwind, Recharts, `sonner` para toasts. No hay suite de tests del frontend (CLAUDE.md).

---

## 1. Las 9 pantallas

Rutas definidas en `src/App.tsx:119-123` (login) y `:100-109` (protegidas). Las 9 páginas están en `src/pages/`.

| # | Ruta | Componente | Endpoints (vía `src/api/*.ts`) | Qué muestra | Qué edita |
|---|---|---|---|---|---|
| 1 | `/login` | `LoginPage` (`pages/LoginPage.tsx`) + `AdminKeyForm` | `POST /auth/login` (`api/auth.ts:6`) | Formulario usuario/contraseña; aviso «La sesión venció» (`LoginPage.tsx:42`) | — |
| 2 | `/` | `UsersListPage` (157 líneas) | `GET /usuarios?limit&offset` (`api/usuarios.ts:7`), `GET /config/umbrales` (colores/franjas) | Tabla: UID, nivel, score, aprendizaje, acción, cobertura, última actividad; badge «Sin reportar hace N min» (`UsersListPage.tsx:137-140`); panel de actividad reciente | — |
| 3 | `/usuarios/:uid` | `UserDetailPage` (204) | `GET /usuarios/{uid}/score`, `/historial`, `/eventos-recientes` (`api/scoring.ts`, `historial.ts`, `eventosRecientes.ts`); `DELETE /usuarios/{uid}` (`api/usuarios.ts:14`) | `UserScoreCard` (score, nivel, cobertura, aprendizaje, rol/depto IAM, badge «IAM: nivel», última confirmación del agente), `RiskTimeline`, tabla de eventos | Borrar usuario (botón demo, deshabilitado para `operador`: `UserDetailPage.tsx:66-69`) |
| 4 | `/usuarios/:uid/explicacion` | `UserExplanationPage` (255) | `/score`, `/eventos-recientes`, `GET /config/umbrales` | «Por qué pasó esto» (ver §5) | — |
| 5 | `/historial` | `HistorialUsuariosPage` (62) | `GET /usuarios/historial` (`api/usuariosHistorial.ts:6`) | uids con historial cerrado en Postgres | — |
| 6 | `/alertas` | `AlertsPage` (123) | `GET /usuarios?limit=100` | Usuarios en los **2 niveles más severos** (`AlertsPage.tsx:20`, `CANTIDAD_NIVELES_ALERTA = 2`), ordenados por severidad; «reconocer» | Reconocer una alerta (solo `sessionStorage`, no toca la API: `lib/alertAck.ts`) |
| 7 | `/umbrales` | `ThresholdsConfigPage` (254) | `GET/PUT /config/umbrales`, `/acciones`, `/reentrenamiento`, `/notificaciones`, `/aprendizaje`, `/iam`; `POST /config/iam/probar`; `GET/POST /config/reentrenamiento-log` | 7 formularios: «Umbrales por nivel», «Acción por nivel», «Periodicidad de reentrenamiento», «Umbral de aprendizaje», «Notificaciones», «Proveedores de identidad (IAM)», «Log de reentrenamientos» (`ThresholdsConfigPage.tsx:99-239`) | Todo lo anterior; en solo lectura para `operador` |
| 8 | `/auditoria` | `AuditoriaPage` (162) | `GET /config/auditoria` (`api/auditoria.ts:6`) | Cambios de política (quién, cuándo, antes/después) | — |
| 9 | `/salud` | `SystemHealthPage` (55) | `GET /health` (`api/health.ts:6`) | Estado de API, Redis, artefactos de modelo (`HealthArtifactList`) | — |

La navbar tiene 6 entradas (Usuarios, Con historial, Alertas, Umbrales, Auditoría, Estado del sistema: `App.tsx:48-71`); las pantallas 3 y 4 se llegan desde la lista, y 1 es la puerta de entrada.

Nota: «reconocer» una alerta y el panel de actividad son solo UI; la propia página lo aclara («No hay historial persistente ni notificaciones push», `AlertsPage.tsx:49-52`).

---

## 2. Login, token y roles

### 2.1 Flujo
1. `LoginPage` llama a `POST /auth/login` con `{username, password}` **sin** `X-API-Key` (`api/client.ts:89-95`).
2. Respuesta validada con Zod: `{ role: 'admin'|'operador', api_key: string|null }` (`src/types/schemas.ts:272-275`).
3. Se guarda el rol y el token (`pages/LoginPage.tsx:32-35`):
```ts
setDashboardRole(data.role)
if (data.api_key) setDashboardKey(data.api_key)
navigate('/', { replace: true })
```

### 2.2 Dónde se guarda
**`sessionStorage`** (no `localStorage`), dos claves: `ueba-dashboard-key` (token) y `ueba-dashboard-role` (`src/lib/dashboardAuth.ts:2-3`, `:10-12`, `:23-29`). Muere al cerrar la pestaña. El token es opaco, vence a las 8 h y no es nunca la key fija del servidor (`dashboardAuth.ts:5-9`; servidor: `scoring:session:{sha256}`, CLAUDE.md). El bundle de AWS no lleva ninguna key: `frontend/.env.aws` solo define `VITE_API_URL=/api`.

### 2.3 Qué pasa al vencer o cerrarse la sesión
`verificarSesion` (`api/client.ts:29-34`): un **401 con token enviado** → `marcarSesionVencida()` (borra token y rol, marca un flag) y `window.location.replace('/login')`; eso recarga la app y descarta el caché de React Query. `LoginPage` consume el flag una sola vez y muestra «La sesión venció; volvé a iniciar sesión» (`dashboardAuth.ts:35-48`, `LoginPage.tsx:42`).
Logout: `POST /auth/logout`, errores ignorados, y se limpia la sesión local igual (`api/client.ts:99-106`, `App.tsx:33-38`).

### 2.4 Rutas protegidas
`ProtectedShell` redirige a `/login` si no hay rol en `sessionStorage` (`App.tsx:92-95`). Es **un gate de UI**, no seguridad: la autoridad real es el servidor, que valida el token en cada llamada (`require_api_key` / `require_admin_key`); el propio comentario lo dice (`App.tsx:89-91`). Si alguien edita `sessionStorage` para poner un rol, la API igual responde 401/403.

### 2.5 Roles en la UI
| Rol | Efecto |
|---|---|
| `admin` | Puede editar `/umbrales` y borrar usuarios |
| `operador` | `/umbrales` en solo lectura: `readOnly={isOperador}` en cada formulario y banner «Modo solo lectura» (`ThresholdsConfigPage.tsx:54`, `:89-91`, `:106`…`:223`); botón «Borrar usuario» deshabilitado con tooltip «Requiere rol admin» (`UserDetailPage.tsx:32`, `:66-69`) |

El gate de escritura es del servidor (`PUT /config/*` exige tier admin; un operador recibe 403, y el mensaje de error de guardado ya lo contempla: `ThresholdsConfigPage.tsx:69-71`). La UI solo evita mostrar controles inútiles.

---

## 3. Polling cada 2 s con TanStack Query

```ts
// src/lib/queryConfig.ts:1
export const POLL_INTERVAL_MS = 2000
```
Seis hooks usan `refetchInterval: POLL_INTERVAL_MS` y `staleTime: POLL_INTERVAL_MS`: `useUsersList`, `useUserScore`, `useUserHistorial`, `useUserEventosRecientes`, `useUsuariosHistorial`, `useHealth` (`src/hooks/*.ts:9-11`). Los hooks de configuración (`useUmbrales`, `useAcciones`, `useNotificaciones`, `useAprendizaje`, `useIam`…) **no** hacen polling; refrescan al guardar vía `useMutation` + invalidación.

Observación: el cambio de 7 s a 2 s fue a pedido del autor, sin medición de carga previa (CLAUDE.md, «Flujo de un evento»). Con N usuarios abiertos, son N×(3 a 6) requests cada 2 s contra la API, y cada uno es una lectura en Redis (más una al IAM en caché si corresponde).

## 4. Validación con Zod y paleta por nivel

### 4.1 Zod
Cada llamada pasa por `request<T>(path, schema, init)` y termina en `schema.parse(await res.json())` (`api/client.ts:36-50`). Un cambio de contrato de la API rompe en el parseo (error visible) en vez de mostrar datos corruptos. `src/types/schemas.ts` tiene 24 `z.object` (`grep -c`), entre ellos `EventoScoreOutSchema` (`:16`) y `UsuarioResumenSchema` (`:41`). Excepción: `DELETE` y `logout` no tienen cuerpo y no pasan por Zod (`client.ts:52-66`, `:99-106`). Los errores 422 de FastAPI (lista de `{msg}`) se convierten en texto legible (`client.ts:17-24`).

### 4.2 Paleta por nivel (RF-13)
Los nombres de nivel son configurables (3 a 6), así que color e ícono salen de la **posición ordinal** en la lista ordenada, no del nombre (`src/lib/nivelDisplay.ts:4-10`, `:43-62`):
| Posición | Variable CSS | Ícono |
|---|---|---|
| 0 | `--risk-low-*` | ShieldCheck |
| 1 | `--risk-medium-*` | ShieldAlert |
| 2 | `--risk-high-*` | AlertTriangle |
| 3 | `--risk-critical-*` | AlertOctagon |
| 4 | `--risk-fifth-*` | Flame |
| 5 | `--risk-sixth-*` | Skull |
El orden lo deriva `useNivelOrden` de los umbrales vigentes, ordenados por límite inferior ascendente (`src/hooks/useNivelOrden.ts`, `derivarNivelOrden` en `types/schemas.ts`), con fallback de 4 niveles mientras carga. Los colores del 5.º y 6.º están marcados como «propuestos, pendientes de aprobación visual» (`nivelDisplay.ts:41-42`).

---

## 5. Pantalla «Por qué pasó esto» (`UserExplanationPage`)

Botón de entrada: «¿Por qué este nivel?» en el detalle (`UserDetailPage.tsx:55-61`). Tres consultas: `useUserScore`, `useUserEventosRecientes`, `useUmbrales` (`UserExplanationPage.tsx:83-85`). Cada bloque:

| Bloque (título) | De dónde sale | Líneas |
|---|---|---|
| Encabezado: uid, `RiskBadge`, `CoverageBadge`, `LearningProgressBadge` | `GET /score`: `nivel_sugerido`, `cobertura`, `en_aprendizaje`, `total_events`, `umbral_aprendizaje` | `:110-117` |
| **En resumen** | `score`, `nivel_sugerido`, `regla_piso_aplicada`, `explicacion` del `/score`; las franjas salen de `/config/umbrales`; `AVISO_COBERTURA` es texto fijo | `:120-178` |
| **Cómo evolucionó el riesgo** | `GET /eventos-recientes` (últimos N evaluados, más reciente primero); `LecturaEvolucion` redacta primero/último/mayor suba/pico a partir de esos puntos; `EventRiskTimeline` los grafica con las franjas de umbrales | `:181-198`, `:41-80` |
| **Señales que se desviaron** | `explicacion` (top-3 features con `z_score` y `direccion`, ya calculadas por la API); `featureFrase` pone la frase, `intensidadDesvio`/`intensidadPct` la palabra y la barra | `:200-232` |
| **Acción** | `accion_id` (o `accion_sugerida` de respaldo), `accionTexto`; y el último resultado informado por el agente (`last_confirmacion_*`), aclarado como «no verificado por la API» | `:234-250` |

La explicación XAI cubre solo IsolationForest; el LSTM no tiene (`UserExplanationPage.tsx:18`, texto de `AVISO_COBERTURA`). Detalle importante para la defensa.

---

## 6. ¿Hay lógica de negocio en el frontend?

**Conclusión: no hay cálculo de puntaje, decay ni combinación de modelos.** Verificado con `grep` de `Math.|exp(|pow|decay|vida_media|w_iso` en `src/` (solo aparecen `Math.floor/min/abs` de presentación y el campo `w_iso_efectivo` que **llega** de la API, `types/schemas.ts:27`). El score, el nivel, la acción, el piso y las contribuciones vienen siempre de la API.

Cálculos que sí existen, todos de **presentación**, para que el jurado no los encuentre «sueltos»:

| Dónde | Qué calcula | Por qué no es negocio |
|---|---|---|
| `lib/nivelDisplay.ts:134-140` `franjaDeScore` | En qué franja de umbrales cae un score | Solo para redactar un aviso («el nivel real lo decide la API», comentario `:131-133`); si difiere del nivel de la API se muestra como «nivel desfasado» (`UserExplanationPage.tsx:93-95`). Es el único lugar donde el frontend compara score con umbrales, y no cambia ningún dato |
| `lib/featureLabels.ts:68-79` `intensidadDesvio`/`intensidadPct` | Palabra («Algo», «Bastante», «Muy», «Extremadamente») por |z| <2/<3/<5, y ancho de barra |z|/6 | Cortes de redacción, no de negocio (comentario `:64-66`); el mínimo 1 es el `Z_SCORE_MINIMO` que ya filtra la API |
| `pages/UserExplanationPage.tsx:41-80` `LecturaEvolucion` | Diferencias entre scores consecutivos, pico, mayor suba (≥5 puntos) | Redacta lo que ya trae `eventos-recientes` |
| `lib/riskDiff.ts` + `lib/demoNotifications.ts:19,37` | Qué cambios entre dos fotos del listado ameritan toast (`SCORE_DELTA_MIN = 5`, `ACCIONES_FUERTES`) | Política de avisos de la demo, sin efecto en el sistema |
| `pages/AlertsPage.tsx:20,26-34` | «Alerta» = los 2 niveles más severos de la lista ordenada | Filtro de vista (`CANTIDAD_NIVELES_ALERTA = 2`) |
| `components/LearningProgressBadge.tsx:12` | `round(total/umbral*100)` para la barra | Solo el porcentaje; el flag `en_aprendizaje` lo manda la API |
| `pages/UsersListPage.tsx:140` | `floor(segundos_sin_eventos/60)` | La decisión «sin reportar» (900 s) la toma la API |

Decisiones que sí quedan fuera del frontend: el umbral de 900 s de «sin reportar», el de aprendizaje, la regla de piso, la atenuación de acción.

Observaciones menores para ser honesto en la defensa:
- `franjaDeScore` es una réplica parcial de `assign_nivel` del lado cliente. Es informativa, pero conviene decirlo antes de que lo pregunten.
- Hay un botón «Borrar usuario (demo)» marcado «DEV/DEMO-ONLY, sacar antes de producto final» (`UserDetailPage.tsx:63-64`, `api/client.ts:52-54`).
- Toasts y notificaciones de escritorio de la demo están activos por constante (`DEMO_TOASTS_ENABLED = true`, `lib/demoNotifications.ts:10`).
- Duplicación conocida entre los 3 listados y los formularios de `/umbrales` (CLAUDE.md), sin impacto funcional.
