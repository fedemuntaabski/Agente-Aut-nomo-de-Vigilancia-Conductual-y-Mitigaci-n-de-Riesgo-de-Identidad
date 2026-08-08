# Auditoría técnica independiente — `agent/` (estado actual del código)

Relevamiento propio, hecho leyendo `agent/*.py` línea por línea (no una paráfrasis de
`arquitectura_agent.md`). Cada afirmación cita `archivo:línea`. Donde no se pudo verificar
sin correr en Windows con privilegios, se marca explícitamente como **no verificado en
este entorno**.

Alcance leído en su totalidad: `agent/__init__.py` (1 línea), `agent/config.py` (152),
`agent/collectors.py` (545), `agent/api_client.py` (57), `agent/enforcement.py` (429),
`agent/main.py` (263), `agent/requirements.txt` (3). No existe `agent/tests/` ni ningún
`tests/` en el repo que ejercite este módulo — confirmado por búsqueda en todo el
repositorio; el único test automatizado del proyecto (`scripts/run_regression_test.py`)
compara scoring offline vs. online, no toca `agent/`. **`agent/` no tiene cobertura de
tests.**

**Nota de seguridad, verificada al releer el código:** `--dry-run-enforcement`
(`main.py:106-107`) es `action="store_true"` con default `False`. Correr el agente sin
ese flag ejecuta enforcement real sobre el host — terminar procesos, suspenderlos, o
denegar la carpeta protegida vía `icacls` — apenas la API devuelva un veredicto que lo
justifique; el único límite es que todo el enforcement de carpeta resuelve dentro de
`DEMO_ROOT = C:/PFI_DEMO` (`config.py:19`, validado en `AgentConfig.validate()`).

## 1. Propósito y responsabilidad

Confirmado contra el código, no contra el doc viejo:

- Es el Policy Enforcement Point: recolecta señales del host, las manda a la API, ejecuta
  localmente el veredicto (`agent/main.py:1-5`).
- **No calcula riesgo**: `handle_signal` sólo lee `nivel_sugerido`/`accion_id`/
  `risk_score_hibrido`/`cobertura` de la respuesta HTTP, nunca los deriva (`main.py:173-177`).
- **No elige el objetivo concreto más allá de su propia allowlist local**: la API decide la
  *clase* de acción (`accion_id`, 6 valores posibles hoy — ver §5); qué proceso
  matar/suspender o qué carpeta denegar sale siempre de `EnforcementPolicy` construida
  localmente desde `AgentConfig` (`enforcement.py:19-31`, `enforcement.py:73-78`).
- **No persiste eventos**: no hay ninguna escritura a disco/DB de los eventos enviados; el
  estado en disco relacionado es `country_override.txt`/`islocalip_override.txt`
  (simulación de demo, no eventos), `acl_backup.txt` (backup de ACL) y
  `suspended_procesos.json` (registro de PIDs pausados por `suspender_proceso`, ver §4) —
  ninguno de los tres es un evento enviado a la API.
- **No expone API propia**: `agent/` no define ningún servidor HTTP; sólo hace de cliente
  (`agent/api_client.py`).
- **Falla abierto, no cerrado**: si la API no responde, `handle_signal` loguea el error y
  retorna sin aplicar ninguna acción (`main.py:169-171`) — una caída sostenida de la API
  significa cero enforcement, no un "deny-by-default".

## 2. Inventario de archivos

| Archivo | Líneas | Qué hace |
|---|---|---|
| `agent/__init__.py` | 1 | Sólo docstring de módulo, sin exports (`__init__.py:1`) |
| `agent/config.py` | 152 | `AgentConfig` (dataclass frozen) + `validate()` + defaults/constantes (`DEMO_ROOT`, allowlists) + `load_dotenv()` al importar (`config.py:15-17`, ver §7) |
| `agent/collectors.py` | 545 | 4 colectores (`FileSystemCollector`, `ProcessCollector`, `AppAccessCollector`, `NetworkCollector`), `Debouncer`, `EventFactory`, simulación de hora/país/IP local |
| `agent/api_client.py` | 57 | `ScoringClient`: `POST /eventos`, `POST /usuarios/{uid}/reset` y `POST /usuarios/{uid}/confirmar-accion` (RF-11, `confirmar_accion()`, líneas 48-57) |
| `agent/enforcement.py` | 429 | `Enforcer`/`EnforcementPolicy`: terminar/suspender-reanudar procesos, denegar/revertir ACL vía `icacls` |
| `agent/main.py` | 263 | CLI, loop principal, confirmación de acciones a la API (RF-11), `--revert`, logging |
| `agent/requirements.txt` | 3 | `requests>=2.32`, `psutil>=7.0`, `python-dotenv>=1.0` — sin pins superiores, sin deps de test |

## 3. Flujo de ejecución completo

### Modo normal (`python -m agent.main`)

1. `main()` parsea args (`build_parser()`, `main.py:75-113`), configura logging
   (`_configure_logging`, `main.py:227-235`: siempre `StreamHandler`, más
   `RotatingFileHandler` de 5×1MB si se pasa `--log-file`/`AGENT_LOG_FILE`), construye
   `AgentConfig` vía `config_from_args()` (`main.py:116-132`).
2. Como `--revert` no está seteado, entra a `run(cfg)` dentro de `try/except ValueError`
   (`main.py:255-259`) — esa excepción sólo puede venir de `cfg.validate()`.
3. `run()` (`main.py:189-224`):
   - `cfg.validate()` (línea 190) — única llamada de validación en todo el runtime.
   - Construye `sources`: un `FileSystemCollector` por `watch_dir`, un `ProcessCollector()`,
     un `AppAccessCollector(cfg.app_markers)`, un `NetworkCollector(cfg.process_markers,
     scope=cfg.network_scope)` (líneas 191-196).
   - Construye `Debouncer(cfg.debounce_sec, cfg.max_events_per_minute)` (línea 197) — este
     es el punto donde el `debounce_sec` sin flag de CLI (ver §7) entra en juego.
   - Construye `EventFactory` con `country_provider`/`time_provider`/`is_local_ip_provider`
     (líneas 198-201) y el `Enforcer` vía `build_enforcer(cfg)` (línea 202, ver
     `main.py:135-142`).
   - Envía un evento sintético de arranque (`SESSION_STARTED`/`login_successful`,
     `dedup_key="session:start"`) antes del loop (líneas 212-213).
   - **Loop principal** (líneas 214-219): `while True`, secuencial: por cada `source`, por
     cada señal de `source.poll()`, si `debouncer.allow(signal)` entonces
     `handle_signal(...)`; al final de cada vuelta, `time.sleep(cfg.poll_interval_sec)`.
     Un solo hilo — una llamada HTTP lenta (hasta 30s, ver §5) bloquea la detección de
     todas las demás señales hasta que vuelve.
   - Sólo `KeyboardInterrupt` se atrapa (líneas 220-223): loguea y manda un evento de cierre
     sintético (`SESSION_ENDED`/`logout_occured`) antes de retornar 0. No hay manejador de
     señales del SO (`signal.signal(SIGTERM,...)` no existe en el módulo) — un
     `taskkill`/paro de servicio no dispara el evento de cierre ni ninguna limpieza.

`handle_signal()` (`main.py:163-186`): construye el evento (`factory.build(signal)`), hace
`client.post_event(event)` dentro de `try/except requests.RequestException` (líneas
167-171) — este except cubre conexión caída, timeout, y también 4xx/5xx porque
`post_event` llama `raise_for_status()` (`api_client.py:39`) y `HTTPError` es subclase de
`RequestException`. Si falla: loguea y **retorna sin hacer nada más para esa señal** — no
hay reintento, cola, ni backoff (explícitamente fuera de alcance, `main.py:20`). Si la
llamada tiene éxito: lee `nivel_sugerido`/`accion_id` (líneas 173-174), loguea un resumen
con `risk_score_hibrido`/`cobertura`/`isLocalIP` (líneas 175-177), y si `nivel` o
`accion_id` vienen, llama `enforcer.apply(nivel, accion_id)` y loguea cada acción
resultante en `WARNING` (líneas 181-183). Si la respuesta no trae ninguno de los dos
campos, no hace nada (fail-safe, guarda en línea 179-180). **Después** de aplicar la
acción, si no es dry-run y `accion_id` está en `ACCIONES_CONFIRMABLES`
(`main.py:65-70` — 4 de los 6 `accion_id`, ver §5), reporta el resultado a la API con
`POST .../confirmar-accion` (`_confirmar_accion`, líneas 185-186) — paso RF-11 que la
versión anterior de este documento no cubría.

### `--dry-run-enforcement`

**Default `False`** (`main.py:106-107`): sin este flag el agente ejecuta enforcement real
(ver nota de seguridad al inicio del documento). Con el flag, no cambia el flujo de
`main()`/`run()` — sólo pasa `dry_run=True` al `Enforcer` (`build_enforcer`,
`main.py:135-142`, seteado desde `cfg.dry_run_enforcement`). Todo el resto (colectores,
envío de eventos, recepción de veredicto) corre igual; lo único que cambia es que
`_do_terminate`/`_do_suspend`/`_deny_path`/`revert()`/`resume_suspended_processes()`
loguean "[dry-run] ..." y devuelven strings marcados en vez de tocar procesos/ACL reales
(`enforcement.py:233-236`, `275-278`, `380-383`, `169-173`, `352-354`). En dry-run tampoco
se dispara el `POST .../confirmar-accion` (guard en `main.py:185`), ni se persiste
`suspended_procesos.json` (`enforcement.py:369`, escritura condicionada a
`not self._dry_run`).

### `--revert`

Rama separada en `main()` (`main.py:243-253`), **antes** de cualquier llamada a
`cfg.validate()` — el revert corre con la config sin validar:

1. `build_enforcer(cfg).revert()` — dentro de `Enforcer.revert()` (`enforcement.py:165-185`):
   si `protected_path` no existe, retorna `[]` sin error (línea 166-167); si no,
   corre `icacls {path} /remove:d {principal} /T /C` (línea 175); si `icacls` falla
   (`CalledProcessError`/`TimeoutExpired`/`OSError`, línea 176), loguea error y retorna
   `[]`; si tiene éxito, descarta el backup de ACL (`_descartar_backup_acl`, línea 183-184).
2. `enforcer.resume_suspended_processes()` (`main.py:246`) — **no documentado en la
   versión anterior de este archivo**: reanuda, en esta invocación nueva del proceso,
   cualquier PID vivo en `psutil.STATUS_STOPPED` que matchee el ejecutable registrado en
   `suspended_procesos.json` (`enforcement.py:325-371`); ver §4 para el mecanismo completo
   de `suspender_proceso`.
3. `cfg.country_override_file.unlink(missing_ok=True)` (línea 247) — se ejecuta
   **siempre**, exista o no el archivo, y siempre agrega el mensaje "pais simulado
   limpiado" al log (línea 248), incluso si no había nada que limpiar.
4. `cfg.is_local_ip_override_file.unlink(missing_ok=True)` (línea 249) — **tampoco
   documentado antes**: mismo patrón incondicional que el país, mensaje "isLocalIP
   simulado limpiado" (línea 250).
5. Retorna 0 **incondicionalmente** (línea 253) — si el `icacls /remove:d` interno falló,
   `main()` no lo distingue de un revert exitoso o de "no había nada que revertir": el
   código de salida no es una señal confiable de éxito, sólo el log lo es.

## 4. Colectores

Vocabulario: el modelo se entrena sobre CLUE-LDS (44 tipos, sin un tipo nativo de "proceso
ejecutado"), así que cada señal de SO se traduce al tipo más cercano
(`collectors.py:10-18`):

| Señal OS | Tipo CLUE-LDS | Colector |
|---|---|---|
| archivo creado | `file_created` | `FileSystemCollector` |
| archivo modificado | `file_written` | `FileSystemCollector` |
| archivo renombrado | `file_renamed` | `FileSystemCollector` |
| archivo borrado | `file_deleted` | `FileSystemCollector` |
| proceso iniciado/terminado | `app_enabled`/`app_disabled` | `ProcessCollector`, `AppAccessCollector` (reusa el mismo tipo) |
| conexión de red saliente | `public_share_accessed` (mapeo más forzado de los nueve, `collectors.py:20-25`) | `NetworkCollector` |
| arranque/parada del agente | `login_successful`/`logout_occured` | evento sintético en `main.py:212-213` (arranque, antes del loop) y `main.py:221-223` (parada, en el `except KeyboardInterrupt`) |

Las **lecturas** de archivo no generan señal (Windows no las notifica sin filter driver,
`collectors.py:33-34`). Los cuatro colectores de sondeo (incluido `ProcessCollector`, que
no lo declara explícitamente pero también sondea) comparan snapshots consecutivos, no usan
notificaciones del SO (`collectors.py:27-31`).

**Corrección respecto a versiones previas de esta auditoría**: ninguno de los cuatro
colectores llama `psutil.process_iter(attrs=[...])`. Ese patrón (usado antes en
`ProcessCollector`, `AppAccessCollector` y `NetworkCollector._matched_pids`, y también en
`Enforcer._terminate_marked_processes`) se eliminó: pasar `attrs` hace que `psutil` llame
`proc.as_dict(attrs, ...)` **antes** del `yield` de cada proceso, fuera de cualquier `try`
del código llamador, y eso dejaba escapar un `OSError` crudo (`WinError 87` de Windows,
vía `cmdline()`/`ReadProcessMemory` sobre un proceso que cambia de estado a mitad de
lectura). El fix — iterar `psutil.process_iter()` sin `attrs` y leer cada atributo a mano,
ya protegido — está documentado en `docs/agente/hallazgos_agente_3.md` (no repetido acá,
esta sección solo confirma el estado resultante contra el código de hoy).

- **`FileSystemCollector`** (`collectors.py:111-190`): snapshot inicial sin guarda en el
  constructor (`__init__`, línea 122 → `_snapshot()` línea 124, que hace `os.scandir`
  directo sin try/except alrededor del propio `scandir`; sólo el `entry.stat()`
  por-archivo está protegido con `except OSError`, líneas 129-133). Si el directorio no
  existe al construir el colector, esto levanta sin atrapar — aunque en la práctica
  `cfg.validate()` ya debería garantizar que el directorio existe antes de que
  `run()` construya el colector (`main.py:192` corre después de `cfg.validate()` en
  línea 190). `poll()` (líneas 145-174) atrapa `PermissionError` específicamente (línea
  148, comentado como el estado esperado tras el propio enforcement del agente — deniega
  al mismo principal que lo corre) y `OSError` más genérico (línea 155), ambos retornan
  `[]`; usa `_reportar_inaccesible` para loguear la pérdida de acceso una sola vez, no en
  cada ciclo (líneas 137-143, 159-161). Infiere renombres emparejando altas/bajas del
  mismo tamaño en el mismo ciclo (`_pair_renames`, líneas 176-190); sin match de tamaño,
  se reporta como alta+baja separadas.
- **`ProcessCollector`** (`collectors.py:193-227`): snapshot vía `psutil.process_iter()`
  **sin `attrs`** (ver nota de corrección arriba), lee `proc.pid`/`proc.name()` a mano
  dentro de un `try` por proceso, `except (psutil.Error, OSError)` (líneas 208-213). A
  diferencia de `FileSystemCollector`, **`poll()` no tiene guarda propia** (líneas
  216-227) — sólo `_snapshot()` está protegido.
- **`AppAccessCollector`** (`collectors.py:234-288`): vigila una allowlist separada
  (`app_markers`, default **12** ejecutables en `config.py:32-37`: `7z.exe`, `winrar.exe`,
  `peazip.exe`, `dropbox.exe`, `onedrive.exe`, `googledrivesync.exe`, `megasync.exe`,
  `filezilla.exe`, `winscp.exe`, `psftp.exe`, `outlook.exe`, `thunderbird.exe`),
  explícitamente distinta de `process_markers` (que identifica al proceso de demo a
  terminar). Reusa `PROCESS_STARTED`/`PROCESS_ENDED` porque no hay tipo CLUE-LDS dedicado
  (líneas 240-241) y agrega `"categoria":"app_vigilada"`. **Doble conteo documentado**: si
  un ejecutable está en ambas listas, `ProcessCollector` y `AppAccessCollector` emiten dos
  eventos (`dedup_key` distinto: `app_access:start:{pid}` vs. `start:{pid}`) para una sola
  apertura real de proceso — aceptado como límite conocido en el propio docstring (líneas
  245-250; el comentario cita `docs/agente/arquitectura_agent.md`, ruta **ya correcta**
  hoy — la referencia stale a `docs/arquitectura/...` que señalaba una versión anterior de
  este documento ya no existe en el código, ver §10). No cubre autenticación contra otros
  hosts/recursos (Security Event Log, IAM) — fuera de alcance (líneas 252-255).
- **`NetworkCollector`** (`collectors.py:291-372`): dos modos —
  `NETWORK_SCOPE_MARKED` (default, `config.py:65`): sólo mira conexiones de procesos que
  matchean `process_markers` en su cmdline (líneas 294-299, 335-340) — **no es un sensor
  de red independiente**, depende de que la señal de proceso ya haya marcado sospechoso
  (documentado en el propio docstring, líneas 294-299). `NETWORK_SCOPE_ALL`: todas las
  conexiones del usuario actual (líneas 301-309), requiere privilegios elevados para ver
  procesos de otros dueños en Windows — cubierto por el `except (psutil.Error, OSError)`
  ya existente (líneas 328-343). En ambos modos excluye el PID propio (línea 330) y otros
  usuarios (líneas 332-333). `_snapshot()` atrapa
  `psutil.NoSuchProcess`/`AccessDenied`/`ZombieProcess`/`OSError` por proceso (línea 353);
  `poll()` atrapa `(psutil.Error, OSError)` a nivel superior y retorna `[]` en fallo total
  (líneas 360-363).

## 5. Contrato con la API

`ScoringClient` (`api_client.py:13-57`): `POST /eventos` (única llamada usada en el loop
principal, vía `handle_signal`), `POST /usuarios/{uid}/reset` (**definida pero nunca
llamada desde `agent/`** — dead code desde la perspectiva de este módulo, presumiblemente
usada por `scripts/simulator.py` u otra herramienta, no verificado acá por estar fuera de
alcance) y `POST /usuarios/{uid}/confirmar-accion` (`confirmar_accion()`, líneas 48-57 —
RF-11, ver más abajo). Headers: `X-API-Key` sólo si `api_key` es verdadero
(`__post_init__`, líneas 22-25) — sin esa key, sin autenticación en absoluto (fail-open,
coherente con lo documentado en `CLAUDE.md`). Timeout 30s por request
(`timeout_sec: float = 30.0`, línea 19). Payload exacto (`EventFactory.build`,
`collectors.py:391-402`):

```python
{
    "id": <contador incremental sembrado con int(time.time())>,
    "time": "<ISO 8601 'Z', vía time_provider>",
    "uid": "<cfg.uid>",
    "uidType": "name",
    "type": "<tipo CLUE-LDS de la señal>",
    "params": {...},
    "location": {"countryCode": "<país declarado o override>"},
    "role": None,
    "isLocalIP": <detect_real_is_local_ip() o override de demo>,
}
```

`isLocalIP` ya no es un literal fijo (fix documentado en
`docs/agente/hallazgos_agente_1.md` §2): se calcula por
detección real de rangos RFC1918 sobre las interfaces de red (`detect_real_is_local_ip`,
`collectors.py:484`), con override de demo opcional vía archivo
(`resolve_is_local_ip`/`is_local_ip_provider`, `collectors.py:508,527`) — mismo patrón que
`resolve_country`. Comentario explícito en el código (línea 380): el motor sólo consume
`uid`, `uidType`, `time`, `type` y `location.countryCode`; el resto (`id`, `params`,
`role`, `isLocalIP`) se completa para cumplir el contrato Pydantic de `EventoIn`, pero eso
ya no implica que `isLocalIP` sea un valor sin sentido — ahora refleja una detección real,
solo que el scoring no lo consume (verificado por grep antes y después del fix, sin
consumidores en `api/app/scoring/`). De la respuesta se leen `nivel_sugerido`, `accion_id`, y (sólo para logging, no para
decisión) `risk_score_hibrido`/`cobertura` (`main.py:173-177`); cualquier otro campo de la
respuesta se ignora.

Error de red/HTTP: `except requests.RequestException` (`main.py:169`) cubre conexión
caída, timeout y 4xx/5xx (`raise_for_status()` en `api_client.py:39` levanta `HTTPError`,
subclase de `RequestException`) de forma uniforme — el agente no distingue "API caída" de
"API rechazó el evento con 4xx"; en ambos casos, el evento se descarta sin reintento.

### `accion_id`: catálogo, despacho y confirmación (RF-11)

Seis valores válidos hoy (`api/app/scoring/config_store.py:70-77`, `ACCIONES_VALIDAS`;
espejados como constantes locales en `enforcement.py:63-68`): `alertar`,
`terminar_procesos`, `denegar_carpeta`, `terminar_y_denegar`, `suspender_proceso`,
`notificar_admin`. Los dos últimos se agregaron en la sesión documentada en
`docs/general/sesiones_5.md` (no repetida acá). `Enforcer._apply_accion`
(`enforcement.py:131-145`) despacha los seis:

- `alertar` → `[]` (nada que ejecutar; el log del veredicto ya alerta).
- `terminar_procesos` → `_do_terminate()` → `_terminate_marked_processes()`
  (`enforcement.py:209-250`): filtra por PID propio excluido, mismo usuario, marcador de
  `process_markers` en el cmdline; `terminate()` → `wait(timeout=3)` → `kill()`
  (líneas 238-242).
- `denegar_carpeta` → `_do_deny()` → `icacls /deny` (ver §6/§9), con guard de
  idempotencia (`_deny_vigente()`).
- `terminar_y_denegar` → ambas, acumulativo.
- `suspender_proceso` → `_do_suspend()` → `_suspend_marked_processes()`
  (`enforcement.py:252-305`): mismo filtro de PIDs que la terminación, pero
  `proc.suspend()` en vez de `terminate()`/`kill()`, sin escalamiento. Salta PIDs ya en
  `psutil.STATUS_STOPPED` (líneas 280-281). Cada suspensión nueva se persiste en
  `cfg.suspended_state_path` (default `DEMO_ROOT/suspended_procesos.json`, `config.py:23`)
  como `{"exe": ..., "suspendido_en": ISO8601}` (`_save_suspended_state`,
  `enforcement.py:317-323`) — persistencia en disco, no solo en memoria, porque la
  reversión (`resume_suspended_processes()`, líneas 325-371) corre en una invocación
  **nueva** del proceso vía `--revert` (ver §3) y matchea por ejecutable, no por PID (un
  PID puede reasignarse entre medio). No hay un flag separado para "solo reanudar sin
  revertir ACL" — ambas cosas ocurren juntas en `--revert`.
- `notificar_admin` → `[]`: no-op también del lado del agente (confirmado leyendo
  `enforcement.py:142-143`), coherente con `CLAUDE.md` ("se resuelve entero del lado de la
  API"). El agente no sabe ni necesita saber si el email se envió.

`ACCIONES_CONFIRMABLES` (`main.py:65-70`, comentario en `main.py:61-64`) = 4 de los 6:
`terminar_procesos`, `denegar_carpeta`, `terminar_y_denegar`, `suspender_proceso`.
Excluye `alertar` y `notificar_admin` — ambos no ejecutan nada localmente que valga
confirmar. Cuando `accion_id` está en ese set y `not enforcer.dry_run`, `handle_signal`
llama `_confirmar_accion()` (`main.py:152-160,185-186`), que hace
`client.confirmar_accion(uid, accion_id, estado, detalle, timestamp)`
(`api_client.py:48-57`) con `estado = "ejecutado" if actions else "fallido"`
(`_estado_confirmacion`, `main.py:145-149` — aproximación declarada en su propio
docstring: no distingue "ya estaba aplicado" de "falló de verdad"). Del lado de la API,
`POST .../confirmar-accion` (`api/app/scoring/routes.py:102-112`) solo registra el
reporte, no lo valida contra el `accion_id` que la API había sugerido.

## 6. Contrato con el filesystem

| Ruta | Uso |
|---|---|
| `DEMO_ROOT = C:/PFI_DEMO` (`config.py:19`) | raíz de blast-radius; todo enforcement de carpeta debe resolver dentro de acá |
| `protected_path` (default `DEMO_ROOT/confidencial`, `config.py:20-21`) | carpeta sobre la que actúa `denegar_carpeta`; leída/escrita por `icacls` |
| `watch_dirs` (default: la misma carpeta) | leída por `FileSystemCollector` en cada ciclo |
| `acl_backup_path` (default `DEMO_ROOT/acl_backup.txt`, `config.py:22`) | escrita por `icacls /save` antes del primer deny (`enforcement.py:399-410`), leída implícitamente por su sola existencia, borrada tras un revert exitoso (`enforcement.py:412-429`) |
| `suspended_state_path` (default `DEMO_ROOT/suspended_procesos.json`, `config.py:23`) | JSON plano leído/escrito por `_load_suspended_state`/`_save_suspended_state` (`enforcement.py:307-323`); usado por `suspender_proceso`/`resume_suspended_processes` (ver §5) |
| `country_override_file` (default `DEMO_ROOT/country_override.txt`, `config.py:42`) | leída en cada ciclo por `resolve_country` (`collectors.py:439-450`); borrada incondicionalmente por `--revert` (`main.py:247`) |
| `is_local_ip_override_file` (default `DEMO_ROOT/islocalip_override.txt`, `config.py:47`) | leída en cada ciclo por `resolve_is_local_ip` (`collectors.py:508-524`); borrada incondicionalmente por `--revert` (`main.py:249`) — **no documentado en versiones previas de esta auditoría** |
| `--log-file`/`AGENT_LOG_FILE` | escrita con rotación 5×1MB si se configura (`main.py:232-235`) |

`scripts/demo_exfil.py --vpn` escribe **ambos** archivos de override a la vez (país e
isLocalIP), no solo el de país — verificado en `scripts/demo_exfil.py:110-111`.

## 7. Superficie de configuración — CLI, env, y campos sin flag

### Carga de `.env`

`agent/config.py:15,17` importa `load_dotenv` de `python-dotenv` (agregado a
`agent/requirements.txt`) y lo llama sin argumentos al importar el módulo — busca `.env`
hacia arriba desde el directorio de trabajo actual. Verificado que esto **no** es
explotable de la misma forma que el bug corregido el 2026-08-07 en
`api/app/scoring/main.py` (`docs/general/sesiones_8.md`, no repetido acá): el agente
siempre se invoca como `python -m agent.main ...` desde la raíz del repo, así que `cwd`
ya es la raíz cuando `load_dotenv()` corre y encuentra directamente el `.env` real, sin
posibilidad de terminar leyendo `api/.env` u otro `.env` de subcarpeta. El default de
`--api-key` (`os.getenv("SCORING_ADMIN_KEY")`, `config.py:87`) depende de que esta carga
haya funcionado.

### Flags de CLI (`build_parser()`, `main.py:75-113`)

| Flag | Default | Origen del default |
|---|---|---|
| `--uid` | `AgentConfig().uid` | `platform.node()-getpass.getuser()` (`config.py:68-69,84`) |
| `--country` | `"AR"` | `config.py:26,85` |
| `--api-url` | `"http://localhost:8001"` | `config.py:25,86` |
| `--api-key` | `env SCORING_ADMIN_KEY` | `config.py:87` |
| `--watch-dir` (repetible) | `AGENT_WATCH_DIRS` (pathsep) o carpeta única | `config.py:72-79,89` |
| `--protected-path` | `DEMO_ROOT/confidencial` | `config.py:21,90` |
| `--process-marker` (repetible) | `("demo_exfil",)` | `config.py:27,93` |
| `--app-marker` (repetible) | 12 ejecutables | `config.py:32-37,94` |
| `--network-scope` (`marked`/`all`) | `"marked"` | `config.py:65,101` |
| `--max-events-per-minute` | `180` | `config.py:58,100` (subido desde 40 — ver nota abajo) |
| `--poll-interval` | `1.0` | `config.py:51,98` |
| `--hora-simulada` | `None` | `config.py:104` |
| `--dry-run-enforcement` | `False` | `config.py:102`, argparse en `main.py:106-107` — **default real-enforcement, ver nota de seguridad al inicio del documento** |
| `--revert` | (sin default, store_true) | — |
| `--log-file` | `env AGENT_LOG_FILE` | `main.py:110-112` |

`DEFAULT_MAX_EVENTS_PER_MINUTE` subió de `40` a `180` (`config.py:53-58`): el valor viejo
causaba descartes no determinísticos de eventos durante corridas de `demo_exfil.py`
(detalle en `docs/general/sesiones_2.md`, no repetido acá).

### Campos de `AgentConfig` SIN flag de CLI

| Campo | Default | Cómo se alcanza |
|---|---|---|
| `acl_backup_path` | `DEMO_ROOT/acl_backup.txt` | sólo construyendo `AgentConfig(...)` a mano |
| `suspended_state_path` | `DEMO_ROOT/suspended_procesos.json` | ídem — **no existía en versiones previas de esta auditoría** |
| `debounce_sec` | `2.0` | ídem |
| `country_override_file` | `DEMO_ROOT/country_override.txt` | ídem |
| `is_local_ip_override_file` | `DEMO_ROOT/islocalip_override.txt` | ídem — **no existía en versiones previas de esta auditoría** |
| `auto_create_dirs` | `False` | sólo vía `env AGENT_AUTO_CREATE_DEMO_DIR=1` |

`config_from_args()` (`main.py:116-132`) construye `AgentConfig` explícitamente sin pasar
estos 6 campos (antes 4) — aunque el dataclass los acepta como argumentos del constructor,
**cualquier invocación por CLI los deja siempre en su default compilado**. En particular
`debounce_sec` es una perilla de comportamiento no trivial (ventana de dedup del
`Debouncer`, consumida en `main.py:197`) que hoy sólo se puede tocar editando
`config.py` o instanciando `AgentConfig` desde código.

## 8. Configuración en caliente vs. que requiere reinicio

- **En caliente (vive del lado de la API/Redis)**: el mapeo `nivel_sugerido`→`accion_id`
  — el agente no lo conoce, sólo ejecuta el `accion_id` que la respuesta trae en cada
  request (`main.py:173-174`, `enforcement.py:112-121`); cambiarlo desde el dashboard
  (`PUT /config/*`) cambia el comportamiento del agente en el próximo evento, sin
  reiniciarlo (confirmado por el propio docstring de `main.py:7-10`). Esto incluye, desde
  la sesión de `docs/general/sesiones_5.md`, poder mapear un nivel a `suspender_proceso` o
  `notificar_admin` sin tocar el agente.
- **Requiere reiniciar el agente**: todo lo que vive en `AgentConfig`, fijado una sola vez
  al arrancar el proceso (`config_from_args()` en `main.py:241`, nunca releído durante el
  loop) — `uid`, `watch_dirs`, `protected_path`, `process_markers`, `app_markers`,
  `network_scope`, `poll_interval_sec`, `debounce_sec`, `max_events_per_minute`,
  `dry_run_enforcement`, `hora_simulada`, `api_url`, `api_key`, y los campos sin flag de
  CLI de la tabla anterior.

## 9. Manejo de errores y modos degradados

| Falla | Dónde | Qué hace el agente |
|---|---|---|
| API caída / timeout / 4xx / 5xx | `main.py:169` `except requests.RequestException` | loguea error, descarta el evento, **sin reintento/backoff/cola** |
| Carpeta vigilada sin acceso (post-enforcement) | `collectors.py:148` `except PermissionError` | loguea una vez (no por ciclo), retorna `[]`, sigue sondeando |
| Carpeta vigilada inaccesible por otra razón | `collectors.py:155` `except OSError` | ídem, loguea una vez |
| Proceso desaparece durante snapshot | `collectors.py:211,272` `except (psutil.Error, OSError)` | se salta esa entrada, sin abortar el snapshot |
| Proceso desaparece durante barrido de terminación/suspensión | `enforcement.py:245-248` / `295-298` `except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess, OSError)` / `except psutil.Error` | loguea a debug/error, sigue con el resto del barrido |
| Proceso desaparece durante `resume_suspended_processes` | `enforcement.py:361-364` `except psutil.NoSuchProcess` (se ignora) / `except psutil.Error` (loguea) | la entrada queda pendiente en el archivo de estado para el próximo intento |
| `suspended_procesos.json` ilegible/corrupto | `enforcement.py:311-315` `except (OSError, ValueError)` | loguea error, devuelve `[]` — se pierde el registro de esas suspensiones |
| `icacls /deny` falla | `enforcement.py:391-393` | loguea error, **no reintenta**; `_deny_abandonado=True` hasta reiniciar el agente (`enforcement.py:158-162`) |
| `icacls /save` (backup) falla | `enforcement.py:406-408` | loguea error; **la denegación NO se aplica** si no hay backup (`enforcement.py:385-387`) |
| `icacls /remove:d` (revert) falla | `enforcement.py:176-178` | loguea error, retorna `[]`; `main()` retorna 0 igual (ver §3) |
| Archivo de país override desaparece | `collectors.py:445` `except FileNotFoundError` | usa el país configurado, sin loguear como error |
| Archivo de país override ilegible por otra razón | `collectors.py:447` `except OSError` | loguea error, usa el país configurado |
| Archivo de isLocalIP override desaparece/ilegible | `collectors.py:515,517` mismo patrón que el país | cae a `detect_real_is_local_ip()` |
| `Ctrl+C` | `main.py:220` `except KeyboardInterrupt` | envía evento de cierre sintético, retorna 0 |
| Config inválida (`uid` vacío, hora fuera de rango, `network_scope` inválido, `protected_path` fuera de `DEMO_ROOT`, carpetas inexistentes) | `main.py:257` `except ValueError` | loguea, retorna 1 — **sólo en el modo normal**, `--revert` no pasa por `cfg.validate()` |

**Cero `except Exception` y cero `except:` desnudo en todo `agent/`** — cada catch está
tipado a la excepción concreta que la llamada puede levantar (verificado por lectura
completa de los 6 módulos; lista arriba no repite cada catch uno por uno pero cubre cada
categoría de falla, incluidas las agregadas por `suspender_proceso`).

## 10. Inconsistencias y comportamiento sorprendente encontrado leyendo el código

1. **`--revert` siempre retorna código de salida 0**, incluso si `icacls /remove:d` falló
   internamente (`main.py:253`, `enforcement.py:176-179`). Un script que dependa del exit
   code para saber si el revert funcionó no puede distinguirlo — sólo el log lo muestra.
   Mismo problema aplica a `resume_suspended_processes()`: si una entrada queda pendiente
   (proceso ya no encontrado en `STATUS_STOPPED`), el revert igual retorna 0.
2. **Sin manejo de terminación a nivel de SO más allá de `Ctrl+C`** (`main.py:220-223`).
   `taskkill`, paro de servicio, o cualquier señal de terminación que no pase por
   `KeyboardInterrupt` se salta el evento `SESSION_ENDED` y cualquier limpieza — coherente
   con el ítem "fuera de alcance" del propio docstring (`main.py:24`), pero vale
   remarcarlo con precisión.
3. **Doble emisión de eventos** cuando un ejecutable está en `app_markers` y también
   dispara `ProcessCollector` (`collectors.py:245-250`) — documentado como aceptado, pero
   consume dos cupos del tope de 180 eventos/minuto del `Debouncer` (subido desde 40, ver
   §7) por una sola apertura real de proceso.
4. **`NetworkCollector` en modo `marked` (el default) no es un sensor de red
   independiente** — sólo mira conexiones de procesos ya marcados por `process_markers`
   (`collectors.py:294-299,335-340`). Tráfico saliente de un proceso no marcado no genera
   ninguna señal de red salvo que se pase `--network-scope all` explícitamente.
5. **Loop de sondeo único-hilo y síncrono** (`main.py:214-219`): una llamada HTTP lenta
   (hasta 30s de timeout, `api_client.py:19`) bloquea la detección de cualquier otra
   señal hasta que retorna.
6. **Ganchos de simulación (demo-only) viven directo en el código de producción**:
   `hora_simulada`, `country_override_file` e `is_local_ip_override_file` no están detrás
   de ningún flag de build o entorno separado — sólo su propio default "apagado"
   (`config.py:42-47,104`, `collectors.py:439-442`). Un despliegue real que reuse este
   código tal cual arrastra estos mecanismos.
7. **`reset_uid()` (`api_client.py:42-46`) es dead code desde la perspectiva de
   `agent/`** — nunca se llama desde `main.py` ni desde ningún otro módulo de `agent/`.
8. **Referencia cruzada imprecisa en `enforcement.py:6`**: el docstring dice que
   `ACCION_ID` vive en `api/app/scoring/hybrid_service.py`; verificado contra el código de
   `api/`, los valores canónicos (los 6 `accion_id`) en realidad están en
   `api/app/scoring/config_store.py:70-77` (`ACCIONES_VALIDAS`), no en `hybrid_service.py`.
   Los strings sí coinciden exactamente con `enforcement.py:63-68` — la referencia al
   archivo equivocado es el único error, no el contenido. **Sigue presente**, releído
   contra el código de hoy.
9. **(Resuelto — corrección respecto a versiones previas de esta auditoría)** Esta
   auditoría señalaba antes que los comentarios en `collectors.py:240` y `enforcement.py:5`
   citaban la ruta stale `docs/arquitectura/arquitectura_agent.md`. Releído hoy: ambos
   comentarios (`collectors.py:249`, `enforcement.py:5`) ya citan
   `docs/agente/arquitectura_agent.md`, la ruta correcta — el hallazgo ya no aplica. Se
   deja el número de punto como registro de que se verificó y quedó resuelto, no como
   pendiente.

10. **`suspender_proceso` no tiene mecanismo de "abandono" tras un fallo puntual** —
    a diferencia de `_deny_abandonado` (punto 1 de `arquitectura_agent.md` §8, punto 12),
    no hay un flag equivalente para la suspensión: cada evento con `accion_id` =
    `suspender_proceso` vuelve a barrer y a intentar suspender los procesos que matcheen
    `process_markers`. La única protección contra reprocesar lo ya suspendido es el
    filtro `proc.status() == psutil.STATUS_STOPPED` (`enforcement.py:280-281`), que salta
    la entrada sin generar una acción nueva — no es un mecanismo de "desistir tras
    fallo", es un chequeo de estado en cada pasada.

## 11. Diferencias contra `arquitectura_agent.md` / `ronda1`/`ronda2`

- Lo que sigue vigente: la arquitectura general descripta (colectores por sondeo, mapeo
  CLUE-LDS, separación `accion_id` vs. `nivel_sugerido` con fallback, restricciones de
  seguridad del `Enforcer`, blast-radius por `DEMO_ROOT`) coincide con el código actual en
  todos los puntos verificados arriba. El catálogo de `accion_id` (6 valores, con
  `suspender_proceso`/`notificar_admin` agregados) y el mecanismo de suspensión reversible
  también coinciden entre ambos documentos tras esta pasada.
- Lo que quedó desactualizado (y sigue así): la cita a `hybrid_service.py` en
  `enforcement.py:6` en vez de `config_store.py` (hallazgo 8) — imprecisión de comentario,
  no de comportamiento. La referencia a `docs/arquitectura/...` (hallazgo 9) ya se
  corrigió en el código, a diferencia de lo que señalaba una versión previa de este
  documento.
- No verificado en este entorno: comportamiento real de `icacls /deny`/`icacls
  /remove:d`/`icacls /save` sobre una ACL de Windows real (requiere Windows + permisos de
  administrador); `proc.suspend()`/`proc.resume()` reales sobre procesos de Windows;
  visibilidad de procesos de otros usuarios bajo `--network-scope all` (requiere
  privilegios elevados en Windows); comportamiento de `schtasks` para
  `install_agent_task.ps1`/`uninstall_agent_task.ps1` (mencionado en
  `arquitectura_agent.md`, no forma parte de los archivos leídos para este documento).
  Todo lo anterior es lectura estática de código, no ejecución.

## Changelog

**2026-08-03** — Corregido el ejemplo de payload y su comentario: `isLocalIP` ya no es
`True` fijo "solo para cumplir el contrato Pydantic" (desactualizado tras el fix
documentado en `docs/agente/hallazgos_agente_1.md` §2); ahora se calcula por
detección real + override de demo, aunque sigue sin consumidor en `api/app/scoring/`.

**2026-08-08** — Releído `agent/*.py` línea por línea contra el código de hoy (creció
bastante desde la última pasada: `main.py` 216→263 líneas, `enforcement.py` 283→429,
`collectors.py` 450→545, `config.py` 135→152). Cambios de fondo, no solo renumeración:
(1) documentado el catálogo completo de 6 `accion_id` — se agregaron `suspender_proceso`/
`notificar_admin` (sesión en `docs/general/sesiones_5.md`) — con el mecanismo de
suspensión/reanudación reversible de procesos y su persistencia en
`suspended_procesos.json`, que esta auditoría no cubría en absoluto; (2) agregada nota de
seguridad al inicio: `--dry-run-enforcement` es `False` por default, sin el flag el
enforcement es real; (3) corregida la afirmación implícita de que el agente no carga
`.env` — sí lo hace (`python-dotenv`, `config.py:15-17`), explicado por qué no es
explotable como el bug corregido el 2026-08-07 en `api/app/scoring/main.py`
(`docs/general/sesiones_8.md`, sin repetir contenido); (4) corregida la cita de
`psutil.process_iter(["pid","name"])`/`(["pid","cmdline","username"])` en varios
colectores y en `Enforcer` — el código ya no usa `attrs=[...]` (fix por `WinError 87`,
`docs/agente/hallazgos_agente_3.md`); (5) corregido el conteo de `app_markers` (11→12
ejecutables); (6) marcado como resuelto el hallazgo 9 (ruta stale
`docs/arquitectura/...`), que ya no aparece en el código; (7) documentado que `--revert`
también reanuda procesos suspendidos y limpia `islocalip_override.txt`, no solo el país;
(8) agregado el paso de confirmación a la API (RF-11) al flujo de `handle_signal`, que
antes no se mencionaba en esta auditoría. No se tocó código en esta pasada.
