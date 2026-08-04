# Cierre de sesión — 2026-08-04: contradicción SUPABASE_DB_URL, dependencias, docs de arquitectura, docker-compose

Sesión de investigación y documentación pura. **Cero cambios a código funcional** de
`agent/`, `api/app/`, `frontend/src/` — CU-01 no se tocó. Único archivo de configuración
modificado: `.env` (raíz, gitignoreado). Contexto: entrega del 50% el 2026-08-18.

## 1. Contradicción SUPABASE_DB_URL — resuelta

Dos docs del 2026-08-03 se contradecían sobre si `SUPABASE_DB_URL` era un placeholder o un
valor real. Causa raíz encontrada: `.env` tenía la clave **duplicada** — valor real en la
línea 5, placeholder en la línea 18 (bloque de comentario "Direct Connect" más abajo).
`python-dotenv` resuelve claves repetidas "última gana", así que el código siempre leía el
placeholder aunque el valor real estuviera ahí mismo, más arriba en el archivo. Ninguno de
los dos docs anteriores estaba "mal" individualmente — uno miró solo la primera aparición,
el otro observó el comportamiento real de la app (el placeholder ganando) sin encontrar la
causa exacta.

**Corregido**: se comentó la línea 18 duplicada, `.env` ahora tiene un único
`SUPABASE_DB_URL`.

**Con el valor real ya activo, se probó la conexión real** (no se asumió nada por el formato
del string) instanciando `history_store.get_engine()` + `SELECT 1`, con el venv del proyecto
(`psycopg2` real). Resultado: el DNS resuelve correctamente a un host real
(`db.kfpmfvrfggaqeeiyujnt.supabase.co`, proyecto Supabase existente), pero el `connect()`
**timeoutea**. Diagnóstico: el endpoint de conexión directa de Supabase es **IPv6-only**, y
esta red de desarrollo no tiene ruta IPv6 saliente funcional — confirmado también contra un
host de control externo (Cloudflare `2606:4700:4700::1111`) y contra `Get-NetIPAddress` de
Windows, que solo muestra IPv6 link-local en los adaptadores reales.

**Conclusión**: es un bloqueo real de red/entorno de desarrollo, no un `.env` mal completado,
no un proyecto pausado, no credenciales rotadas. RF-17 (versionado de políticas) se mantiene
en estado **Parcial** — código completo, verificación end-to-end contra Postgres real sigue
sin poder confirmarse desde esta máquina. Fix estándar documentado pero no aplicado (requiere
decisión del autor): usar el Session/Transaction Pooler de Supabase (IPv4) en vez de la
conexión directa. No se pudo verificar si las tablas `historial_scores`/`historial_politicas`
ya existen en la base real — el connect nunca llega a completarse. Detalle completo en
[dependencias_upstash_supabase.md](../api/dependencias_upstash_supabase.md).

También se corrigió `auditoria_env_20260803.md`, que había concluido "sin duplicados
pendientes" — no había capturado la segunda aparición de la clave.

## 2. Docs creados/actualizados esta sesión

**Nuevo:**
- [`docs/api/dependencias_upstash_supabase.md`](../api/dependencias_upstash_supabase.md) —
  estado real de Redis (modo fake activo hoy vía `SCORING_FAKE_REDIS=1`, Upstash no
  configurado ni consumido) y Postgres (degradación silenciosa confirmada vigente, endpoints
  dependientes, verificación de conexión del punto 1).

**Actualizados quirúrgicamente** (sin reescribir, solo los puntos desactualizados):
- [`docs/agente/arquitectura_agent.md`](../agente/arquitectura_agent.md) — agregada fila
  faltante `POST /usuarios/{uid}/confirmar-accion` (RF-11) a la tabla HTTP.
- [`docs/api/arquitectura_api.md`](../api/arquitectura_api.md) — conteo de endpoints 11→17,
  agregados los flujos de `confirmar-accion` (RF-11) y `/config/auditoria` (RF-17),
  `last_accion_id` agregado a la tabla de estado (era el campo que causaba el bug histórico
  de `accion_id: null`), nota de que siguen siendo tres superficies hot-config y no cuatro.
- [`docs/frontend/arquitectura_frontend.md`](../frontend/arquitectura_frontend.md) — el más
  desactualizado de los tres: árbol de rutas 5→7 (faltaban `/alertas` y `/auditoria`
  enteras), inventario de páginas con `AlertsPage.tsx`/`AuditoriaPage.tsx`, columna "Acción"
  documentada, "dos superficies de escritura" corregido a tres (ya estaba mal antes de esta
  sesión, no contaba el mapeo nivel→acción), y corrección de un dato de Docker que estaba al
  revés (ver punto 3).
- [`docs/general/auditoria_requerimientos_20260803.md`](auditoria_requerimientos_20260803.md)
  — veredicto de RF-17 actualizado con la causa raíz real (punto 1), estado se mantiene
  Parcial.
- [`docs/general/auditoria_env_20260803.md`](auditoria_env_20260803.md) — corrección: sí
  había un duplicado, esta auditoría no lo había detectado.

Cada doc editado suma su propia entrada de changelog fechada 2026-08-04 — no se reescribió
ningún documento de cero, y no se re-verificó cada cita `archivo:línea` preexistente fuera de
lo específicamente listado arriba (ante cualquier duda, el código manda).

## 3. Docker-compose — corrida real, no solo lectura de código

Se levantó Docker Desktop (no estaba corriendo) y se corrió
`docker compose -f docker_config/docker-compose.yml up --build` real, de punta a punta.
Resultado, confirmado con logs y `docker compose ps -a`, **coincide exactamente** con lo que
tres docs previos ya predecían por lectura de código:

| Servicio | Resultado |
|---|---|
| `redis` | Arranca y responde (`PING` → `PONG`). |
| `frontend` | Arranca y sirve HTTP 200 en `:5173`. |
| `api` | **Exit code 1.** `ModuleNotFoundError: No module named '_audit_common'` — el compose solo monta `../api:/app`, sin `scripts/`, `data/`, `models/`; `artifacts.py` necesita `scripts/_audit_common.py` y nunca llega a existir en el contenedor. |
| `ml_core` | **Exit code 0** (no crashea, pero no hace nada útil): `[Errno 2] No such file or directory: '/data/processed/auth.csv'` — ese archivo no existe en ningún lado del repo, solo hay `.parquet` en `data/processed/`. |

Además se corrigió, de paso, un dato que estaba al revés en
`docs/frontend/arquitectura_frontend.md`: el compose sí reenvía `VITE_SCORING_API_KEY` al
frontend, pero es la variable **muerta** (el código real usa `VITE_SCORING_ADMIN_KEY`, que
compose no reenvía) — así que aunque `api` arrancara, los 3 `PUT /config/*` fallarían con 403
contra el stack dockerizado.

Stack bajado (`docker compose down`) al terminar la verificación — no se dejó nada corriendo.

**Veredicto de una línea: compose roto, no usar sin arreglarlo primero — solo `redis` y
`frontend` levantan hoy; `api` (el corazón del sistema) no arranca en contenedor.** No se
intentó arreglarlo en esta sesión (fuera de alcance de lo pedido). La decisión de dejar al
agente fuera de Docker sigue siendo correcta y no se reabrió ese debate — el problema está en
`api`/`ml_core`, no en esa decisión.

## 4. Qué no se tocó

Ningún archivo de `agent/`, `api/app/`, `frontend/src/`. Ningún parámetro de negocio
(`w_iso`, `vida_media_dias`, umbrales, regla de piso). No se aplicó ninguna migración SQL
contra Supabase real (decisión explícita: cambio de schema sobre base compartida real queda
para que lo decida el autor). No se cambió el connection string a un pooler de Supabase por
la misma razón.
