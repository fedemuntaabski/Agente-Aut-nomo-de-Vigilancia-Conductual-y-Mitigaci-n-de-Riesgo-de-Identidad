# Fix N2, 4.2 y documentación de deuda (2.1, 2.2, 3.3) — 2026-08-26

Rama `fix/frontend-n2-retry`, creada desde `fix/npm-audit-frontend`. Resuelve dos hallazgos
triviales/bajos de `docs/general/auditoria_frontend_20260826.md` (N2, 4.2) y documenta tres
ítems de deuda conocida (2.1, 2.2, 3.3) en `CLAUDE.md` sin tocar código. **No commiteado** —
cambios en working tree para revisión manual del autor.

## N2 — `accion_id` en `EventoScoreOutSchema`

`api/app/scoring/schemas.py:70` (`EventoScoreOut`) manda `accion_id: str | None = None`, pero
`frontend/src/types/schemas.ts` no lo declaraba en `EventoScoreOutSchema` — asimetría con
`EventoRecienteItemSchema`, que ya lo tenía. Agregada la línea `accion_id: z.string().nullable(),`
al schema, mismo patrón exacto que el schema hermano. Una línea, sin consumidor nuevo (nadie usa
el campo todavía del lado de `/usuarios/{uid}/score`).

## 4.2 — Retry en las 5 secciones de `/umbrales`

**Patrón encontrado, no inventado**: `frontend/src/hooks/useUserScore.ts` ya tenía el único
precedente de retry en todo `frontend/src`:

```ts
retry: (failureCount, error) => {
  if (error instanceof ApiError && error.status === 404) return false
  return failureCount < 2
},
```

`QueryClient` (`App.tsx`) no tiene `defaultOptions.retry` global — cada hook decide el suyo. Las
5 queries de `/umbrales` no tenían ninguno: al primer fallo, `isError` se disparaba de una, y 4 de
las 5 secciones ni siquiera mostraban botón de reintento (solo texto ad-hoc tipo
`{x.isError ? x.error.message : 'Cargando...'}`).

**Por qué se reusó el patrón tal cual, sin la condición 404**: la condición 404 de
`useUserScore.ts` existe porque un uid puede legítimamente no tener score todavía (404 real, no
transitorio) — no tiene sentido reintentar eso. Los endpoints de `/umbrales` (`getUmbrales`,
`getAcciones`, `getReentrenamiento`, `getReentrenamientoLog`, `getNotificaciones`) siempre
devuelven algo si la API está viva; no hay un 404 legítimo esperable ahí. Por eso el retry
aplicado es la versión simplificada: `retry: (failureCount) => failureCount < 2` (máximo 3
intentos totales, backoff exponencial default de React Query — no se tocó `retryDelay`, no hay
precedente de eso en el repo).

**Por qué no se tocó `ThresholdsConfigPage.tsx` ni los forms**: el retry de React Query es
automático y corre antes de que `isError` se vuelva `true` — no hace falta ningún componente de
"reintentando..." nuevo. Es la opción más simple que ya existía en la app, sin inventar UX nueva
para esto.

Archivos tocados (mismo cambio en los 5, solo agregar `retry` al `useQuery`):
`useUmbrales.ts`, `useAcciones.ts`, `useReentrenamiento.ts`, `useReentrenamientoLog.ts`,
`useNotificaciones.ts`.

## Documentación de deuda (2.1, 2.2, 3.3) — sin cambios de código

Agregados 2 bullets a `CLAUDE.md`, sección "Restricciones y limitaciones conocidas (deliberadas,
no bugs)": uno para la duplicación de páginas de listado + forms de `/umbrales` (2.1/2.2), otro
para el bundle de `recharts` de 764kB (3.3). Ambos referencian
`docs/general/auditoria_frontend_20260826.md` como fuente. Cero cambio de comportamiento.

## Validación

```
npx tsc -b --noEmit
```
Exit 0, sin salida.

```
npm run build
...
✓ 2543 modules transformed.
dist/assets/index-BlF9yBuC.js   788.04 kB │ gzip: 230.41 kB
✓ built in 531ms
```
Exit 0. Mismo warning preexistente de chunk >500kB (3.3, ya documentado — no nuevo).

## Smoke test manual

`npm run dev` levantó en `http://localhost:5174/` (5173 ocupado por otra instancia) sin errores
en el log del server Vite. `curl` a la raíz devolvió `HTTP 200`. Mismo alcance y misma limitación
que la sesión anterior (`fix_npm_audit_frontend_20260826.md`): sin tooling de browser en este
entorno, no se inspeccionó la consola JS real — el smoke test cubre arranque + respuesta HTTP, no
runtime en cliente. Proceso dev cerrado al terminar.

## Resumen

N2 y 4.2 resueltos con cambios mínimos, reusando el único patrón de retry ya existente en el
repo en vez de crear uno nuevo. Deuda 2.1/2.2/3.3 documentada en `CLAUDE.md` sin tocar código.
tsc y build limpios. Sin commit — a criterio del autor.
