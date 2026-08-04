# Auditoría de archivos .env — PFI

Fecha: 2026-08-03
Alcance: inventario completo de archivos `.env`/`.env.example`/`.env.local`/variantes en todo el repo (no solo `api/`). Metodología: `Glob "**/.env*"` sobre el árbol completo (excluidos `.venv`, `node_modules`, `.git`), `git ls-files`/`git check-ignore -v` por archivo, lectura de contenido. No se ejecutó ni modificó nada del sistema.

## 1. Resultado del barrido

Se encontraron exactamente **5 archivos**, sin duplicados ni variantes adicionales (`.env.local`, `.env.production`, `.env.test`, etc. — ninguno existe):

| # | Ruta | Trackeado por git | `.gitignore` que aplica | Contenido |
|---|---|---|---|---|
| 1 | `.env` (raíz) | **No** | `.gitignore:67:.env` | Mix — ver detalle abajo |
| 2 | `.env.example` (raíz) | Sí | no ignorado | Todo placeholder, limpio |
| 3 | `api/.env.example` | Sí | no ignorado | Placeholders `TU_..._ACA`, limpio |
| 4 | `frontend/.env` | **No** | `frontend/.gitignore:14:.env` | Ver detalle abajo |
| 5 | `frontend/.env.example` | Sí | no ignorado | Placeholder vacío, limpio |

No existe `api/.env` — fue renombrado a `api/.env.example` en una sesión previa (ver §3).

## 2. Detalle por archivo

### `.env` (raíz) — untracked, gitignoreado correctamente
80 líneas. Contiene:
- `SUPABASE_URL=https://kfpmfvrfggaqeeiyujnt.supabase.co/` — identifica el proyecto Supabase real, no es secreto en sí.
- `SUPABASE_DB_URL=postgresql://postgres:***@db.kfpmfvrfggaqeeiyujnt.supabase.co:5432/postgres` — **contiene un password real embebido** en la connection string (no es un placeholder tipo `PASSWORD`/`your_x_here`). Correctamente gitignoreado, sin riesgo de leak vía git, pero es el tipo de dato que ameritaría un secret manager en un entorno real — para este PFI, con el archivo bien ignorado, no hay acción pendiente.
- `SUPABASE_ANON_KEY=your_anon_key_here` / `SUPABASE_SERVICE_KEY=your_service_role_key_here` — placeholders sin completar.
- `REDIS_URL=rediss://default:PASSWORD@ENDPOINT:6379` — placeholder sin completar.
- `UPSTASH_REDIS_REST_URL=REST_URL` / `UPSTASH_REDIS_REST_TOKEN=REST_TOKEN` — placeholders sin completar.
- `SCORING_API_KEY=ASD` / `SCORING_ADMIN_KEY=ASD` — valores triviales de test/desarrollo, no son secretos de producción, pero tampoco son placeholders con el patrón `TU_..._ACA`/`your_x_here` — quedan como observación menor de higiene, sin acción.

### `.env.example` (raíz) — tracked
84 líneas, todos los valores son placeholders explícitos (`your-project.supabase.co`, `PASSWORD@ENDPOINT`, claves vacías, un `EXAMPLE_SECRET` comentado). Sin hallazgos.

### `api/.env.example` — tracked
5 líneas, placeholders `TU_KEY_ACA` / `TU_ADMIN_KEY_ACA` / `TU_PASSWORD_ACA`. Sin hallazgos.

### `frontend/.env` — untracked, gitignoreado correctamente
8 líneas. `VITE_API_URL=http://127.0.0.1:8001` (no es secreto). `VITE_SCORING_ADMIN_KEY=ASD` — mismo valor débil de test que en el `.env` raíz. `VITE_SCORING_API_KEY=` vacío.

### `frontend/.env.example` — tracked
11 líneas, `VITE_SCORING_ADMIN_KEY=` vacío. Sin hallazgos.

## 3. Precedente: duplicado `api/.env` (ya resuelto)

Documentado en `docs/general/ensayo_e2e_20260803.md` (hallazgo original) y resuelto en `docs/general/housekeeping_y_frontend_20260803.md` (Parte 2): `api/.env` pisaba al `.env` de raíz por cercanía de directorio para `python-dotenv` cuando `uvicorn` corría parado dentro de `api/`. Confirmado que nunca estuvo trackeado (`git check-ignore -v` → `.gitignore:67:.env`), no era un hallazgo de seguridad de git. Contenía valores de test (`SCORING_FAKE_REDIS=1`, `SCORING_ADMIN_KEY=test-admin-key`, `ADMIN_PASSWORD=admin`, `OPERADOR_PASSWORD=operador`). Acción tomada: renombrado a `api/.env.example` con placeholders `TU_..._ACA`. Verificado en este barrido: **`api/.env` ya no existe**, el reemplazo (`api/.env.example`) está limpio y trackeado — el caso está cerrado, no hay shadowing pendiente.

## 4. Conclusión

No hay duplicados ni archivos que se pisen entre sí actualmente. Los dos `.gitignore` (raíz y `frontend/`) cubren correctamente los `.env` reales vía el patrón bare `.env` (matchea en cualquier subdirectorio, no solo en la raíz del patrón). No se encontró ningún caso 100% análogo al de `api/.env` que amerite renombrar/borrar — no se tocó ningún archivo en esta auditoría.

## 5. Corrección — 2026-08-04

El punto 1 de este documento (línea 25) es incompleto: `.env` (raíz) tenía la clave `SUPABASE_DB_URL` definida **dos veces** — el valor real citado arriba en la línea 5 del archivo, y un placeholder (`db.PROJECT_REF.supabase.co`) sin completar más abajo, en la línea 18, dentro de un bloque separado sobre "Supabase Direct Connect". Esta auditoría solo inspeccionó/citó la primera aparición y concluyó "sin duplicados pendientes" (§4) — no es cierto, el `grep`/lectura de esta sesión no capturó la segunda definición de la misma clave.

Impacto real: `python-dotenv` resuelve claves repetidas con "última gana", así que el código (`history_store.py`) siempre leía el placeholder de la línea 18, nunca el valor real de la línea 5 — esto es lo que generó la contradicción con `docs/general/auditoria_requerimientos_20260803.md` (que sí detectó el placeholder en producción/runtime, vía `psycopg2.OperationalError`, pero lo atribuyó a "SUPABASE_DB_URL sin completar" sin encontrar la causa exacta). Corregido en esta fecha: se comentó la línea 18 duplicada, `.env` ahora tiene un único `SUPABASE_DB_URL`. Detalle completo, incluida la verificación de conexión real posterior, en `docs/api/dependencias_upstash_supabase.md` y `docs/general/cierre_sesion_docs_20260804.md`.
