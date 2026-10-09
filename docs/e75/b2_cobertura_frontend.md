# B2 — Cobertura de tests del frontend (E75)

Fecha de medición: 2026-10-08. Rama `test/cobertura-b1`. Herramientas: `vitest` 5.0.3, `@vitest/coverage-v8` 5.0.3, `jsdom` 30.1.2, Node 24.18.0 (Windows 11). Métrica: cobertura de **líneas** (proveedor v8).

## Resultado

| Alcance | Líneas | Sentencias | Ramas | Funciones |
|---|---|---|---|---|
| `src/lib/**` + `src/api/**` | **98,8 %** (164 / 166) | 97,9 % (188 / 192) | 99,1 % (108 / 109) | 98,4 % (63 / 64) |

Tests: 0 → 92 (92 passed, 0 failed, 0 skipped), en 7 archivos. Supera el 85 % pedido; el umbral queda fijado en la configuración y en CI.

A diferencia de B1, la cifra no depende del entorno: no hay artefactos, red ni SO de por medio (fetch simulado, `sessionStorage` de jsdom), así que la medición local es la misma que corre en CI.

## Configuración

- **devDependencies** nuevas: `vitest`, `@vitest/coverage-v8`, `jsdom`. No se agregó `@testing-library/react`: ningún archivo del alcance renderiza componentes.
- **Scripts** en `frontend/package.json`: `"test": "vitest run"` y `"test:coverage": "vitest run --coverage"`.
- **`frontend/vitest.config.ts`**, separado de `vite.config.ts`. Ningún tsconfig lo incluye, así que `tsc -b` y el build no cambian. Sin plugins (los tests son `.ts`, sin JSX).
  - `environment: 'jsdom'`: `sessionStorage` y `window` para `dashboardAuth`, `alertAck` y `desktopNotify`.
  - `envDir: false` y `test.env = { VITE_API_URL: 'http://api.test/', VITE_SCORING_ADMIN_KEY: '' }`. El `frontend/.env` local trae una `VITE_SCORING_ADMIN_KEY` real; sin este aislamiento, los tests de "sin credencial" darían distinto en local (con `.env`) y en CI (sin él). Verificado: la suite pasa con `frontend/.env` presente. La URL lleva barra final a propósito, para probar que `client.ts` la recorta.
  - `restoreMocks`, `unstubGlobals`, `unstubEnvs`: cada test parte sin los `fetch`/`Notification`/env simulados del anterior.
  - `coverage`: proveedor `v8`, `include: ['src/lib/**', 'src/api/**']`, reportes `text`, `json-summary` y `html` (en `frontend/coverage/`, ignorado por git), `thresholds: { lines: 85 }`.
- Los tests están junto al código (`src/**/*.test.ts`) e importan `describe`/`it`/`expect`/`vi` explícitamente (sin globals). Quedan dentro de `tsconfig.app.json`, así que `npm run build` también los tipa; vitest los excluye de la cobertura.
- **Sin cambios a código de producción.** Lo que no se exporta (`esRelevante` en `riskDiff.ts`; `request` y `detailToMessage` en `client.ts`) se cubre a través de las funciones públicas que lo usan.

## Alcance y exclusiones

Incluido: `src/lib/**` (10 archivos: lógica pura sin React salvo un `createContext`) y `src/api/**` (15 archivos: cliente HTTP y un wrapper por recurso).

| Excluido | Motivo |
|---|---|
| `src/components/`, `src/pages/` | Presentación. Testearlos pide render del DOM (`@testing-library/react`) y simular React Query; no contienen lógica de negocio (regla del proyecto: el frontend solo muestra lo que expone la API). Se validan manualmente contra la API. |
| `src/hooks/` | Envoltorios de React Query sobre `src/api`; la lógica que llaman (orden de niveles, diff de usuarios, cliente) ya se mide en `lib`/`api`. |
| `src/App.tsx`, `src/main.tsx` | Arranque y ruteo. |
| `src/index.css` y estilos | Sin lógica. |
| `src/types/**` | Tipos y esquemas declarativos. `schemas.ts` sí tiene tests (punto e) y da **100 %** de líneas (58 / 58) medido aparte, pero no entra en la cifra del alcance declarado. |
| Tests end-to-end con navegador | Fuera de alcance (sin Playwright/Cypress). |

## Tests agregados

| Archivo | Tests | Verifica |
|---|---|---|
| `src/lib/nivelDisplay.test.ts` (a) | 15 | Con 3, 4, 5 y 6 niveles de nombres arbitrarios: color (`nivelStyle`, `nivelAccentClassName`, `nivelTextClassName`) e ícono por **posición ordinal**, un ícono distinto por nivel; acento de fila solo en los 2 niveles más severos; `nivelPeso` ordena del más severo al menos severo con `null`/desconocido al final. Estilo neutro para `null`, nivel desconocido y un 7.º nivel. `nivelLabel`: overrides de los 4 default, capitalización, `null` → "Sin datos". |
| `src/lib/riskDiff.test.ts` (b) | 9 | `diffUsuarios`: snapshot previo vacío no avisa; uid nuevo avisa solo fuera del primer nivel; cambio de nivel avisa siempre (subida y baja al primero); mismo nivel avisa con Δ score ≥ `SCORE_DELTA_MIN` (borde incluido) salvo en el primer nivel o con score previo `null`; criterio **posicional** con 6 niveles custom (un nombre fuera del orden no es relevante); orden enforcement primero y luego severidad. `snapshotDe`, `esAccionFuerte` y los textos del aviso (`tituloEvento`, `cuerpoEvento`, `textoScore`). |
| `src/lib/dashboardAuth.test.ts` (c) | 5 | Sin credencial: key y rol `undefined`, `hasDashboardRole()` falso (y de paso confirma el aislamiento de `.env`). Guardado y lectura en `sessionStorage` con las claves reales. Logout borra key y rol. Valor vacío = sin credencial. Fallback a `VITE_SCORING_ADMIN_KEY` y precedencia de la key del login sobre él. |
| `src/lib/misc.test.ts` | 11 | Resto de `lib`: `alertAck` (acumulado sin duplicados, JSON corrupto → vacío), `formatFecha`/`formatFechaHora` (vacío, inválido, válido, sin correr el día por zona horaria), `featureLabel`, `desktopNotify` con `Notification` simulado (sin soporte, concedido con `tag`/`requireInteraction`, denegado, constructor que tira, `requestPermission` que tira, lectura de `permission` que tira). |
| `src/api/client.test.ts` (d) | 13 | `fetch` simulado. Armado: URL base sin barra final, `Content-Type` siempre, `X-API-Key` solo si hay key en `get`/`put`/`postWithKey`/`del`, `post` (login) nunca la manda aunque exista, método y body JSON, `del` con 204 sin body. Errores: 401 y 403 con `detail` string → `ApiError` con `status` y el mensaje del backend; 422 con `detail` lista → mensajes unidos con `"; "` (ignora entradas sin `msg`); lista sin ningún `msg` y body no JSON → `statusText`; `del` con error; 200 que no cumple el esquema → `ZodError`. |
| `src/api/endpoints.test.ts` (d) | 21 | Cada wrapper de `src/api` (20 + `deleteUsuario`): método, path (uid con `/`, espacio y acento escapado por `encodeURIComponent`, query de paginación) y body enviado, contra una respuesta válida mínima del endpoint. |
| `src/types/schemas.test.ts` (e) | 18 | Aceptan respuestas válidas (`UsuariosListOut`, `EventoScoreOut` sin score, `HealthStatus` degradado, `LoginOut`, `UmbralesConfig`, `AccionesConfig`). Rechazan inválidas: campo requerido faltante, tipo erróneo, `cobertura`/`direccion`/rol fuera del enum, 2 y 7 niveles, rango que no es tupla, acción fuera del catálogo. Reglas de umbrales del cliente: orden derivado por límite inferior; inicio ≠ 0, rango invertido, hueco y techo < 100 detectados. |
| **Total** | **92** | |

## Cobertura por archivo

| Archivo | Líneas | % |
|---|---|---|
| `api/client.ts` | 25 / 25 | 100 % |
| `api/usuarios.ts` | 3 / 3 | 100 % |
| `api/acciones.ts`, `aprendizaje.ts`, `notificaciones.ts`, `reentrenamiento.ts`, `reentrenamientoLog.ts`, `umbrales.ts` | 2 / 2 c/u | 100 % |
| `api/auditoria.ts`, `auth.ts`, `eventosRecientes.ts`, `health.ts`, `historial.ts`, `scoring.ts`, `usuariosHistorial.ts` | 1 / 1 c/u | 100 % |
| `lib/riskDiff.ts` | 39 / 39 | 100 % |
| `lib/nivelDisplay.ts` | 24 / 24 | 100 % |
| `lib/desktopNotify.ts` | 15 / 15 | 100 % (ramas 91,7 %) |
| `lib/demoNotifications.ts` | 12 / 12 | 100 % |
| `lib/dashboardAuth.ts` | 10 / 10 | 100 % |
| `lib/alertAck.ts` | 9 / 9 | 100 % |
| `lib/formatFecha.ts` | 5 / 5 | 100 % |
| `lib/featureLabels.ts` | 3 / 3 | 100 % |
| `lib/demoEventsContext.ts` | 0 / 1 | 0 % |
| `lib/queryConfig.ts` | 0 / 1 | 0 % |
| **Total** | **164 / 166** | **98,8 %** |

Las dos líneas sin cubrir son constantes que ningún test importa (`createContext` con el valor por defecto y `POLL_INTERVAL_MS = 2000`); no tienen lógica. La rama sin cubrir de `desktopNotify.ts` (línea 51) es el corte por `DEMO_DESKTOP_NOTIFICATIONS_ENABLED = false`: el flag es una constante `true` y solo se alcanza editándola.

## Resumen consolidado de cobertura (B1 + B2)

| Componente | Alcance medido | Tests | % líneas | Condición de medición |
|---|---|---|---|---|
| API | `api/app/scoring` | 350 | **95,8 %** | Local, Windows, con artefactos de modelo (350 passed). |
| API | `api/app/scoring` | 341 | 87,3 % | Comando del CI, sin artefactos: 4 archivos ignorados, 325 passed + 16 skipped. Umbral CI 85 %. |
| Agente | `agent` (sin `main.py` ni `tests/`) | 153 | **95,0 %** | Local, Windows, suite completa (153 passed). |
| Agente | `agent` | 6 archivos | 82,8 % | Los 6 archivos sin dependencia del SO que corren en CI; medido en Windows, sin umbral (informativo). |
| Frontend | `frontend/src/lib`, `frontend/src/api` | 92 | **98,8 %** | Local = CI: jsdom, `fetch` y `Notification` simulados, `.env` aislado. Umbral CI 85 %. |
| **Backend total** | API + agente | 503 | 95,6 % / 86,0 % | Local con artefactos / condición CI (de B1). |

Detalle de API y agente: `docs/e75/b1_cobertura_backend.md`. El frontend se mide con otra herramienta (v8 vía vitest, no `coverage.py`), por eso no se suma en un único porcentaje con el backend.

## CI

`.github/workflows/ci.yml`, job `frontend`: nuevo paso `npm run test:coverage` entre `lint` y `build`. El umbral de 85 % de líneas está en `frontend/vitest.config.ts`, así que el paso falla si la cobertura baja. **No se verificó en GitHub** (sin push en esta sesión); `lint`, `test:coverage` y `build` pasan en local con Node 24.

## Reproducir

Desde `frontend/` (PowerShell o bash):

```bash
npm ci
npm test                 # solo tests
npm run test:coverage    # tests + cobertura (texto, coverage/coverage-summary.json, coverage/index.html)
npm run lint
npm run build            # tsc -b tambien tipa los *.test.ts
```

Cobertura informativa de los esquemas Zod (fuera del alcance declarado):

```bash
npx vitest run --coverage --coverage.include=src/types/schemas.ts --coverage.thresholds.lines=0
```
