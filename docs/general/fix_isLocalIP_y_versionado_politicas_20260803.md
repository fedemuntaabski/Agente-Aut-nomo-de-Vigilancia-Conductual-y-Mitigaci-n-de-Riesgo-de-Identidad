# Fix isLocalIP (RF-01) + versionado de políticas (RF-17) — 2026-08-03

## Resumen ejecutivo

| Parte | Prioridad | Estado |
|---|---|---|
| **Parte 1 — isLocalIP real (CU-01)** | **Prioritaria (demo)** | **Hecho y verificado end-to-end** |
| Parte 2 — versionado de políticas (RF-17, CU-02) | Opcional | Implementado; verificación end-to-end **bloqueada** por un problema de configuración externo a este fix (documentado abajo, no simulado con mock) |

La Parte 1 es la que se muestra en la demo y es la que importa para hoy: `isLocalIP`
dejó de estar hardcodeado, ahora se calcula de verdad, y el ensayo completo
(`demo_exfil.py --ciclos 14 --vpn RU --vpn-desde-ciclo 7`) muestra ambos valores
en el log del agente sin alterar `nivel_sugerido`/`accion_id`.

La Parte 2 se hizo porque el análisis de alcance dio chico y aislado de CU-01
(cero cambios a scoring/agente/enforcement), pero no se pudo confirmar el
round-trip contra Postgres real: `SUPABASE_DB_URL` en `.env` tiene un placeholder
sin completar (`db.PROJECT_REF.supabase.co`), no una URL real. Se verificó en
cambio que el sistema se degrada con gracia (no rompe nada existente).

---

## Parte 1 — isLocalIP real (RF-01, CU-01)

### Qué estaba mal

`EventFactory.build()` en `agent/collectors.py:377` emitía `"isLocalIP": True`
como literal fijo, sin ningún cálculo — señalado en la auditoría
(`docs/general/auditoria_requerimientos_20260803.md`, hallazgo RF-01).

### Diseño elegido: detección real + override dedicado para demo

Se combinaron las dos opciones evaluadas, no una sola:

- **Detección real por defecto** (`detect_real_is_local_ip` en `agent/collectors.py`):
  enumera las interfaces de red locales vía `psutil.net_if_addrs()` (ya era
  dependencia del proyecto) y devuelve `True` si alguna dirección IPv4 cae dentro
  de los rangos RFC1918 (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`), vía el
  módulo estándar `ipaddress` (sin dependencia nueva). Fail-open a `True` si no
  hay ninguna interfaz o hay un error, mismo criterio que el resto del agente.
- **Override dedicado para demo** (`resolve_is_local_ip` / `is_local_ip_provider`,
  mismo archivo): archivo `islocalip_override.txt` en `C:/PFI_DEMO/`, mismo patrón
  1:1 que `country_override.txt`/`resolve_country` ya existente. Sin override,
  cae al valor real calculado.

**Por qué la combinación y no una sola opción**: una detección real pura casi
siempre da `True` en la práctica — una red hogareña también usa rangos
privados — así que sola no hubiera mostrado variación real en la demo. Un
override puro (sin ningún cálculo detrás) no cumple con el requisito explícito
de que el campo refleje un valor real. La combinación da un default
genuinamente calculado *y* la misma palanca de control reproducible que ya
existe para país.

No existe en el repo ningún concepto de "rango de red corporativa" propio —
se confirmó por grep en `agent/`, `api/`, `scripts/` antes de implementar. Se
usaron los tres rangos RFC1918 citados en el pedido como criterio de "red local".

### Cambios (código)

- `agent/collectors.py`: `detect_real_is_local_ip()`, `resolve_is_local_ip()`,
  `is_local_ip_provider()` (junto a `resolve_country`/`country_provider`);
  `EventFactory.__init__`/`.build()` ahora usan el provider en vez del literal.
- `agent/config.py`: `ISLOCALIP_OVERRIDE_FILE` (constante) y
  `is_local_ip_override_file` (campo de `AgentConfig`).
- `agent/main.py`: wireado en `run()` al construir `EventFactory`; `--revert`
  ahora también limpia `islocalip_override.txt`; el log INFO por evento
  (`handle_signal`) agrega `isLocalIP=%s` para poder verificar el valor por
  evento sin loguear el payload completo.
- `scripts/demo_exfil.py`: cuando se activa `--vpn` en el ciclo indicado,
  además de escribir el país simulado, ahora también escribe `"false"` en
  `islocalip_override.txt` — narrativa: salir por VPN implica salir de la red
  corporativa. No se agregó flag CLI nuevo, reutiliza el mismo trigger de ciclo.
- `scripts/ensayo_demo_pep.py:141` (hallazgo secundario de la misma auditoría,
  mismo patrón hardcodeado): se ajustó con el mismo criterio narrativo —
  `isLocalIP` sigue a la variable `local`, que pasa a `False` cuando se activa
  el marcador `__vpn__` del guion.

### Verificación end-to-end

Housekeeping antes de arrancar: puerto 8001 libre, `C:/PFI_DEMO/confidencial`
vacía, sin `country_override.txt` ni `islocalip_override.txt` previos.

**Corrección al comando pedido**: `--dry-run-enforcement` es un flag de
`agent/main.py`, no de `demo_exfil.py` — corrido tal cual como se pidió,
`argparse` lo hubiera rechazado (`unrecognized arguments`). Se corrió en 3
procesos separados, como ya documenta `docs/general/ensayo_e2e_20260803.md`:

1. API en :8001 (`SCORING_FAKE_REDIS=1`, `SCORING_API_KEY`/`SCORING_ADMIN_KEY=ASD`).
2. `python -m agent.main --uid demo-pfi --country AR --api-key ASD --dry-run-enforcement --log-file docs/logs/agent_islocalip_fix_dryrun.log`
3. `python scripts/demo_exfil.py --ciclos 14 --pausa 1.2 --vpn RU --vpn-desde-ciclo 7`

Resultado (`docs/logs/agent_islocalip_fix_dryrun.log`):

```
2026-08-03 23:24:42,856 - INFO - login_successful -> score=88.06... nivel=alto cobertura=parcial accion_id=terminar_procesos isLocalIP=True
...
2026-08-03 23:25:38,879 - INFO - file_created -> score=70.73... nivel=alto cobertura=completa accion_id=terminar_procesos isLocalIP=False
```

- **Distribución de valores**: 60 eventos con `isLocalIP=True` (ciclos 1-6,
  antes del VPN), 72 eventos con `isLocalIP=False` (ciclos 7-14, desde que se
  activa el VPN) — ambos valores presentes, como pedía la verificación.
- **`nivel_sugerido`/`accion_id` sin cambio de comportamiento**: la escalada a
  `nivel=critico` / `accion_id=terminar_y_denegar` ya ocurre a las 23:25:10,
  *antes* de que se active el VPN (23:25:38) — con `isLocalIP=True` todavía.
  Confirma que la dinámica de score sigue guiada por el patrón de eventos, no
  por `isLocalIP` (que de hecho no tiene ningún consumidor en
  `api/app/scoring/` — se aceptaba en `EventoIn` pero ningún módulo de scoring
  lo leía, confirmado por grep antes y después del fix).
- Niveles observados en la corrida completa: 68 `alto`, 53 `critico`, 11 `medio`.
- `demo_exfil.py` terminó con exit 0 ("el agente no intervino", esperado en
  dry-run).
- `--revert` limpió ambos archivos de override (`country_override.txt` e
  `islocalip_override.txt`) y restauró el ACL. `C:/PFI_DEMO/confidencial`
  quedó vacía al cierre.

---

## Parte 2 — Versionado de políticas (RF-17, CU-02, opcional)

### Alcance implementado

Sin tocar los handlers `PUT /config/umbrales` / `PUT /config/acciones` /
`PUT /config/reentrenamiento` existentes (`api/app/scoring/routes.py`) ni
`config_store.py`: la auditoría se implementó como endpoints **separados**
que el frontend llama en el `onSuccess` de la mutación existente, que ya
tiene `before`/`after` disponibles vía React Query. Cero cambios a
`hybrid_service.py`, cero cambios a `agent/`.

- `api/app/scoring/sql/002_create_historial_politicas.sql` (nuevo, mismo
  estilo manual que `001_create_historial_scores.sql`, sin Alembic): tabla
  `historial_politicas` (`form`, `actor`, `before_json`, `after_json`,
  `created_at`).
- `api/app/scoring/history_store.py`: `write_audit_entry()` (best-effort,
  traga el error igual que `write_closed_day`) y `list_audit_entries()`
  (re-lanza igual que `list_historial_uids`, para que la ruta decida el
  `postgres_ok`).
- `api/app/scoring/schemas.py`: `AuditoriaEntryIn`/`AuditoriaEntryOut`/`AuditoriaListOut`.
- `api/app/scoring/routes.py`: `POST /config/auditoria` (`require_admin_key`,
  mismo tier que los `PUT` que audita) y `GET /config/auditoria`
  (`require_api_key`, degrada a `postgres_ok=False` + lista vacía en vez de 500).
- `frontend/src/lib/auditLog.ts`: `persistEntry` ya no escribe a
  `sessionStorage`, llama a `POST /config/auditoria` (best-effort, con
  `.catch` para no bloquear el flujo si falla). Los 3 call-sites de
  `recordAuditEntry` (en `useUmbrales.ts`/`useAcciones.ts`/`useReentrenamiento.ts`)
  no cambiaron — exactamente lo que anticipaba el comentario original del archivo.
- `frontend/src/pages/AuditoriaPage.tsx`: pasó de `useState(getAuditLog)` local
  a `useQuery` contra `GET /config/auditoria`, con el mismo patrón
  `LoadingState`/`ErrorState` que ya usa `HistorialUsuariosPage.tsx` para el
  caso `postgres_ok: false`.
- `frontend/src/api/client.ts`: nueva función `postWithKey` (POST + `X-API-Key`
  del tier dashboard), análoga a `put`, para el nuevo endpoint.
- Nota "quién cambió": no hay identidad real de usuario en la API (solo
  `X-API-Key` de dos niveles). `actor` se acepta como string opcional,
  client-supplied, mismo criterio no-verificado que ya usaba el hash de key en
  `auditLog.ts`. No se fuerza a resolver identidad real (fuera de alcance).

`tsc --noEmit` y `npm run lint` (oxlint) pasan limpios sobre los archivos
tocados.

### Verificación — bloqueo documentado, no simulado

`GET /health` reporta `postgres_configurado:true` / `postgres_ok:false` en
este entorno, igual que documentó `docs/api/salud_diagnostico_20260803.md`.
Se investigó el motivo puntual (sin ir más allá de lo necesario para saber si
bloqueaba esta verificación): conectando directo con `get_engine()` desde
Python, el error es

```
psycopg2.OperationalError: could not translate host name "db.PROJECT_REF.supabase.co" to address
```

Es decir, `SUPABASE_DB_URL` en el `.env` de la raíz tiene un **placeholder sin
completar** (`PROJECT_REF` literal), no una URL de un proyecto Supabase real.
No se tocó ni se completó esa variable — requiere el project ref y las
credenciales reales de Supabase del autor, que no están disponibles en esta
sesión. Como consecuencia:

- No se pudo aplicar `002_create_historial_politicas.sql` contra una base real.
- No se pudo verificar que una entrada de auditoría efectivamente persista y
  se relea desde `historial_politicas`.

Lo que sí se verificó, con la API corriendo en local (`SCORING_FAKE_REDIS=1`):

```
POST /config/auditoria  -> 200 (best-effort: el error de Postgres se loguea y
                            se traga, la respuesta al cliente no lo refleja)
GET  /config/auditoria  -> 200 {"items":[],"postgres_ok":false}
PUT  /config/umbrales   -> 200 (sin cambios de comportamiento respecto de antes
                            de agregar la auditoría)
```

Esto confirma lo que importaba para no arriesgar nada de CU-01: el intento de
auditoría fallido no rompe ni degrada el flujo de configuración existente.
**Pendiente para una futura sesión, una vez resuelto `SUPABASE_DB_URL`**:
aplicar la migración y confirmar el round-trip real de escritura/lectura.

### Fuera de alcance (nota de esfuerzo, sin implementar)

RF-12/RF-13, dimensión "rol" (nuevo atributo de usuario, filtros, política
score+rol): no entra en "opcional si sobra tiempo" de esta sesión — requiere
un atributo nuevo de usuario, cambios de filtrado en el dashboard y una
decisión de diseño sobre cómo interactúa `rol` con el score híbrido existente.
Estimado preliminar: comparable en tamaño a esta Parte 2 completa (schema +
endpoints + frontend), más el trabajo de diseño de la política score+rol en sí,
que no tiene precedente en el código actual. Se deja sin implementar.

---

## Housekeeping de cierre

- Todos los procesos (API, agente, `demo_exfil.py`) fueron detenidos.
- `C:/PFI_DEMO/confidencial` vacía; sin `country_override.txt` ni
  `islocalip_override.txt` residuales.
- Logs de esta sesión en `docs/logs/`: `agent_islocalip_fix_dryrun.log`,
  `demo_exfil_islocalip_fix.log`, `api_islocalip_fix.log`. No se borró ningún
  log preexistente.
- No se hizo `git add`/`commit`.
