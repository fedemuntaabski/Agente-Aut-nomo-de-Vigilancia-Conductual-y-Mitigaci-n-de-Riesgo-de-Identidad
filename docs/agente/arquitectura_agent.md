# Arquitectura actual — `agent/`

Relevamiento del código tal como está hoy. No describe intención ni diseño original.
Documento de análisis, no documentación oficial del proyecto. Para el historial de qué
cambió en cada ronda de trabajo y por qué, ver documentación de trabajo previa (no incluida)
y documentación de trabajo previa (no incluida) (este archivo no se actualiza con
ese detalle, solo con el estado resultante).

**Precondición (mitigada):** `C:/PFI_DEMO` sigue sin existir por defecto en un clon limpio, y
`AgentConfig.validate()` sigue abortando el arranque si no está — se mantiene ese
comportamiento a propósito. Ahora existe una vía opcional: con
`AGENT_AUTO_CREATE_DEMO_DIR=1`, `validate()` crea `watch_dir`/`protected_path` automáticamente
(solo si resuelven dentro de `DEMO_ROOT`, misma guarda de blast radius). Sin la env var, el
mensaje de error incluye el comando `mkdir` exacto.

**Nota de seguridad — comportamiento por default:** `--dry-run-enforcement` es
`action="store_true"` con default `False` (`agent/main.py:106-107`). Es decir: correr el
agente **sin** ese flag ejecuta enforcement real sobre la máquina — terminar procesos,
suspenderlos, y denegar la carpeta protegida vía `icacls` — apenas la API devuelva un
`accion_id`/`nivel_sugerido` que lo justifique. El único límite de alcance es
`DEMO_ROOT = C:/PFI_DEMO` (`agent/config.py:19`, validado en `AgentConfig.validate()`,
`config.py:123-127`): el enforcement no puede tocar nada fuera de esa raíz. Ver §3.3 para el
detalle de qué cambia con el flag activo.

---

## 1. Propósito y responsabilidad

`agent/` es el **Policy Enforcement Point (PEP)**: corre en el endpoint Windows,
observa señales locales (archivos de carpetas vigiladas, procesos del sistema,
aplicaciones de una allowlist de vigilancia asociadas a exfiltración y conexiones de
red salientes — de los procesos marcados por default, o de todos los procesos del
usuario con `--network-scope=all`), las traduce al vocabulario de eventos CLUE-LDS,
las envía por HTTP al PDP (`POST /eventos`) y ejecuta acciones de mitigación reales
sobre la máquina según la respuesta.

La mitigación la decide la API: la respuesta trae `accion_id`
(`alertar`/`terminar_procesos`/`denegar_carpeta`/`terminar_y_denegar`/`suspender_proceso`/
`notificar_admin` — catálogo de 6, `enforcement.py:8-13`), calculado a partir de un mapeo
nivel→acción **configurable** vía `PUT /config/acciones` (`config_store.get_acciones`/
`set_acciones`, default en `ACCIONES_DEFAULT`; ver `arquitectura_api.md`), que el agente
ejecuta directamente sin conocer el mapeo. `suspender_proceso` (pausa reversible) y
`notificar_admin` (resuelto enteramente del lado de la API, no-op para el agente) se
agregaron en la sesión documentada en documentación de trabajo previa (no incluida). Si la respuesta no
trae `accion_id` (API vieja o degradada), el agente cae a un fallback local
(`_apply_nivel`, `enforcement.py:123-129`) que replica el mapeo *default* a partir de
`nivel_sugerido` — ese fallback no ve cambios hechos vía `PUT /config/acciones`, solo
aplica cuando no hay `accion_id` en la respuesta, y **solo conoce dos de las seis
acciones** (`terminar_procesos`/`denegar_carpeta`, más su combinación): nunca produce
`suspender_proceso` ni `notificar_admin`, que sólo son alcanzables cuando la API manda
`accion_id` explícito.

**Qué NO hace (límites explícitos frente a las otras carpetas):**

- **No calcula score.** No conoce IsoForest, LSTM, decaimiento ni umbrales. Solo lee
  `nivel_sugerido`/`accion_id` del JSON de respuesta (`main.py:173-174`). Toda la
  lógica de scoring vive en la API.
- **No decide QUÉ proceso terminar/suspender ni QUÉ carpeta denegar.** La API indica la
  clase de acción (`accion_id`); el objetivo concreto sale de la allowlist/policy local
  (`process_markers`, `protected_path`). Restricción de seguridad declarada en el
  docstring de `enforcement.py:19-31` (punto 1, líneas 21-25).
- **No persiste eventos.** Sin cola, sin buffer, sin base local. Un evento que falla al
  enviarse se pierde (`main.py:167-171`). Declarado fuera de alcance en `main.py:20`.
- **No genera actividad.** El escenario de riesgo lo produce `scripts/demo_exfil.py`;
  el agente solo lo observa.
- **No expone UI ni API.** No hay servidor, no hay endpoints; solo cliente HTTP saliente.
- **No lee ni interpreta Postgres ni Redis.** No los conoce.

---

## 2. Inventario de archivos

| Archivo | Qué hace |
|---|---|
| `agent/__init__.py` | Solo docstring. Marca el paquete para que funcione `python -m agent.main`. Sin exports ni efectos. |
| `agent/config.py` (152 líneas) | Dataclass congelada `AgentConfig` (`watch_dirs` es tupla, no una sola carpeta) + constantes del entorno de demo (`DEMO_ROOT`, rutas por defecto) + `validate()` con las guardas de blast radius. Carga `.env` vía `load_dotenv()` al importar el módulo (`config.py:15-17`, ver §4). |
| `agent/collectors.py` (545 líneas) | Tabla de traducción SO→CLUE-LDS, `Signal`, `Debouncer`, `FileSystemCollector`, `ProcessCollector`, `AppAccessCollector` (allowlist de vigilancia de apps de exfiltración), `NetworkCollector` (`scope="marked"`/`"all"`), `EventFactory`, y los proveedores declarados de hora (`time_provider`), país (`country_provider`) e IP local (`is_local_ip_provider`/`detect_real_is_local_ip`). |
| `agent/api_client.py` (57 líneas) | `ScoringClient`: envoltorio fino de `requests.Session` con header `X-API-Key`, context manager, `post_event()`, `reset_uid()` y `confirmar_accion()` (RF-11). Compartido con `scripts/simulator.py`. |
| `agent/enforcement.py` (429 líneas) | `EnforcementPolicy` + `Enforcer`: termina procesos de la allowlist, los suspende/reanuda de forma reversible (`suspender_proceso`), deniega la carpeta protegida vía `icacls`, backup y reversión de ACL. |
| `agent/main.py` (263 líneas) | Punto de entrada: argparse, cableado de componentes, loop de sondeo, confirmación de acciones a la API (RF-11), modo `--revert`. |
| `agent/requirements.txt` (3 líneas) | Tres dependencias: `requests>=2.32`, `psutil>=7.0`, `python-dotenv>=1.0`. |

Excluidos: `agent/__pycache__/`.

---

## 3. Flujo de ejecución principal

### 3.1 Modo normal — `python -m agent.main --uid demo-pfi --country AR`

`main()` (`main.py:238`):

1. `build_parser().parse_args(argv)` — `main.py:239`. `build_parser()` instancia un
   `AgentConfig()` en `main.py:76` solo para tomar defaults, por lo que
   `SCORING_ADMIN_KEY` se resuelve **en tiempo de parseo**.
2. `_configure_logging(args.log_file)` — `main.py:240`. Se parsean los args **antes**
   de configurar logging para poder leer `--log-file`/`AGENT_LOG_FILE`: siempre agrega un
   `StreamHandler` a stdout y, si hay `log_file`, suma un `RotatingFileHandler` (5 x 1 MB)
   — nunca reemplaza el stream, solo lo amplía (`main.py:227-235`).
3. `config_from_args(args)` — `main.py:241`. Propaga 13 de los 19 campos de
   `AgentConfig`; los 6 restantes (`acl_backup_path`, `suspended_state_path`,
   `country_override_file`, `is_local_ip_override_file`, `debounce_sec`,
   `auto_create_dirs`) quedan siempre en su default (ver §6).
4. Si `args.revert`: rama separada, ver §3.2 — **no** pasa por `run()`.
5. Si no: `run(cfg)` dentro de `try/except ValueError` (`main.py:255-259`): una
   configuración inválida se loguea como `"Configuracion invalida: %s"` y retorna 1.

`run()` (`main.py:189`), en orden estricto:

1. `cfg.validate()` — `main.py:190`. Guardas de blast radius y de existencia de
   **todas** las carpetas en `cfg.watch_dirs`, no solo una (`config.py:112-152`).
2. `sources` — `main.py:191-196`: un `FileSystemCollector` por cada entrada de
   `cfg.watch_dirs` (por defecto una sola, la de demo), más `ProcessCollector()`,
   `AppAccessCollector(cfg.app_markers)` y `NetworkCollector(cfg.process_markers,
   scope=cfg.network_scope)`. **Los cuatro tipos de colector toman un snapshot base
   inmediatamente** (`collectors.py:120-122`, `collectors.py:197`, `collectors.py:260`,
   `collectors.py:317`): archivos, procesos y conexiones de red preexistentes nunca
   generan señal. El orden de `sources` fija que los colectores de archivos sondean
   primero, luego procesos, luego apps vigiladas, luego red.
3. `Debouncer(cfg.debounce_sec, cfg.max_events_per_minute)` — `main.py:197`.
4. `EventFactory(uid, country_provider(...), time_provider(...),
   is_local_ip_provider(...))` — `main.py:198-201`. `time_provider` calcula el desfase
   horario **una sola vez, acá** (`collectors.py:434-435`); `is_local_ip_provider` no
   precalcula nada (evalúa `detect_real_is_local_ip()` o el override en cada llamada,
   `collectors.py:508-524`).
5. `build_enforcer(cfg)` — `main.py:202`; construye `EnforcementPolicy` con
   `suspended_state_path` incluido (`main.py:136-141`).
6. Log de arranque (`main.py:204-205`) + `WARNING` extra si `--hora-simulada` está
   seteada (`main.py:206-208`).
7. `with ScoringClient(cfg.api_url, cfg.api_key) as client:` — `main.py:210`.
8. Envío de la señal de arranque `SESSION_STARTED = "login_successful"`
   (`main.py:212-213`). **Va directo a `handle_signal`, sin pasar por el debouncer.**
9. Loop infinito (`main.py:214-219`):

   ```
   while True:
       for source in sources:
           for signal in source.poll():
               if debouncer.allow(signal):
                   handle_signal(signal, factory, client, enforcer)
       time.sleep(cfg.poll_interval_sec)
   ```

10. `KeyboardInterrupt` (`main.py:220-223`): loguea la detención y envía
    `SESSION_ENDED = "logout_occured"`; el `with` cierra la sesión HTTP; retorna 0.

`handle_signal()` (`main.py:163-186`), por cada señal admitida:

```
event     = factory.build(signal)            # payload EventoIn completo
verdict   = client.post_event(event)         # POST /eventos, raise_for_status
nivel     = verdict.get("nivel_sugerido")
accion_id = verdict.get("accion_id")
logger.info(score / nivel / cobertura / accion_id / isLocalIP)
actions   = enforcer.apply(nivel, accion_id)
for action in actions:
    logger.warning("ENFORCEMENT (%s): %s", accion_id or nivel, action)
if not enforcer.dry_run and accion_id in ACCIONES_CONFIRMABLES:
    _confirmar_accion(client, event["uid"], accion_id, actions)   # POST .../confirmar-accion
```

Antes de aplicar cualquier acción, hay una guarda no listada en el pseudocódigo de
arriba: `if nivel is None and accion_id is None: return` (`main.py:179-180`). Si el PDP
responde 200 con un JSON sin `nivel_sugerido` ni `accion_id` (caso `uidType ==
"ipaddress"` o volumen de service account, ver `arquitectura_api.md`), el agente
**no ejecuta ningún enforcement** — comportamiento fail-safe, no un bug.

`ACCIONES_CONFIRMABLES = (terminar_procesos, denegar_carpeta, terminar_y_denegar,
suspender_proceso)` (`main.py:65-70`, comentario en `main.py:61-64`): excluye `alertar`
(no ejecuta nada localmente) y `notificar_admin` (se resuelve enteramente del lado de la
API — confirmado por `_apply_accion` más abajo, no-op también para el agente). El POST a
`confirmar-accion` **nunca** se dispara en `--dry-run-enforcement`: no hubo ejecución real
que confirmar.

`Enforcer.apply(nivel, accion_id)` (`enforcement.py:112-121`):

- Si la respuesta trae `accion_id`, lo ejecuta directo vía `_apply_accion()`
  (`enforcement.py:131-145`): `alertar` → nada; `terminar_procesos` → `_do_terminate()`;
  `denegar_carpeta` → `_do_deny()`; `terminar_y_denegar` → ambas, acumulativo;
  `suspender_proceso` → `_do_suspend()` (pausa reversible, ver más abajo);
  `notificar_admin` → nada (no-op del lado del agente, la API resuelve el envío del
  email). Un string no reconocido → `WARNING` y no ejecuta nada (fail-safe, nunca un
  default agresivo).
- Si no trae `accion_id` (API vieja o degradada), cae a `_apply_nivel()`
  (`enforcement.py:123-129`), que replica el mapeo *default* por `nivel_sugerido` con
  `_alcanza()`/`NIVEL_ORDEN` (`nivel >= "alto"` → terminar; `nivel >= "critico"` →
  además denegar). Se loguea un `WARNING` de fallback cada vez que se usa esta vía. Este
  fallback **no tiene equivalente** para `suspender_proceso`/`notificar_admin`: son solo
  alcanzables vía `accion_id` explícito.
- `_do_deny()` (`enforcement.py:153-163`) conserva el guard de idempotencia
  (`_deny_vigente()`/`_deny_abandonado`) para ambas vías, sin duplicar esa lógica entre
  `_apply_accion` y `_apply_nivel`.

**`suspender_proceso`** — `_do_suspend()` → `_suspend_marked_processes()`
(`enforcement.py:150-151`, `252-305`): mismo filtro de PIDs que `_terminate_marked_processes`
(propio PID excluido, mismo usuario, marcador de `process_markers` en el cmdline), pero
llama `proc.suspend()` (psutil) en vez de `terminate()`/`kill()`. Salta procesos ya en
`psutil.STATUS_STOPPED` para no duplicar su entrada de estado (`enforcement.py:280-281`).
Cada suspensión nueva se persiste en disco — `{"exe": ..., "suspendido_en": ISO8601}` —
en `cfg.suspended_state_path` (default `DEMO_ROOT/suspended_procesos.json`,
`config.py:23`) vía `_load_suspended_state`/`_save_suspended_state`
(`enforcement.py:307-323`, JSON plano, `json.loads`/`json.dumps`). La persistencia en
disco (no solo en memoria) es deliberada: un PID puede reasignarse entre una invocación
del agente y la siguiente, así que el estado se matchea por **ejecutable**, no por PID.
La reversión ocurre en `resume_suspended_processes()` (`enforcement.py:325-371`), que
**solo se invoca desde `--revert`** (`main.py:246`, ver §3.2) — no hay un flag dedicado
de "solo reanudar sin revertir ACL"; matchea procesos vivos en estado `STOPPED` contra el
`exe` guardado y llama `proc.resume()`, sin reverificar el marcador de política (límite
aceptado, documentado en el propio docstring de `resume_suspended_processes`). Las
entradas que no logran resumirse (proceso ya no existe con ese estado) quedan en el
archivo para el próximo intento.

La señal de arranque `login_successful` (paso 8 de arriba) se envía **dentro** del mismo
`try` que captura `KeyboardInterrupt` (`main.py:211-223`): un Ctrl+C durante ese primer
POST cae igual al bloque de `except` y dispara el envío de `logout_occured`, aunque la
sesión nunca haya llegado a completar su primer evento.

### 3.2 Modo `--revert` — `python -m agent.main --revert`

`main.py:243-253`, dentro de `main()`. Corta **antes** de `run()` y por lo tanto **antes
de `cfg.validate()`**: deliberado, para que funcione con la carpeta ya denegada.

1. `build_enforcer(cfg).revert()` (`main.py:244-245`; `Enforcer.revert()`,
   `enforcement.py:165-185`): si `protected_path` **no existe**, retorna `[]` de
   inmediato (`enforcement.py:166-167`), **antes** de tocar `icacls` y antes de
   `_descartar_backup_acl()` — con la carpeta borrada, este paso no hace nada, ni bien ni
   mal. Si existe y hay `acl_backup.txt`, restaura la ACL previa con
   `icacls <padre de protected_path> /restore <acl_backup.txt> /C` (`/save` guarda los
   nombres relativos al padre) — las denegaciones previas al agente vuelven tal cual — y
   solo si el restore salió bien borra el backup (`_descartar_backup_acl`). Si no hay
   backup o el `/restore` falla (excepción o archivos fallidos), usa el respaldo
   `icacls <protected_path> /remove:d <DOMAIN\user> /T /C` (quita **todas** las
   denegaciones del usuario en el árbol), lo loguea, lo marca en
   `RevertOutcome.respaldo_remove_d` y conserva el backup. Ver `Enforcer.revert()`.
2. `enforcer.resume_suspended_processes()` — `main.py:246`. Reanuda, en esta invocación
   **nueva** del agente, cualquier proceso que siga en `STATUS_STOPPED` y matchee
   `suspended_procesos.json` (ver §3.1, mecanismo de `suspender_proceso`). Es el único
   punto de entrada de esta función: no hay flag para reanudar sin también intentar
   revertir la ACL.
3. `cfg.country_override_file.unlink(missing_ok=True)` — `main.py:247`. Sin `try`: un
   `OSError` distinto de "no existe" (archivo bloqueado, sin permisos) escapa como
   traceback no capturado. Append incondicional del texto `"pais simulado limpiado
   (...)"` — `main.py:248`.
4. `cfg.is_local_ip_override_file.unlink(missing_ok=True)` — `main.py:249`. Mismo patrón
   que el país: sin `try`, y append incondicional de `"isLocalIP simulado limpiado
   (...)"` — `main.py:250`.
5. Loguea cada acción y retorna `0 if ok else 1`: sale con 1 si `revert()` o
   `resume_suspended_processes()` devuelven `RevertOutcome.ok=False` (incluye icacls que
   sale con 0 pero informa archivos fallidos con `/C`) o si falla la limpieza de overrides.

Combinando 1 y 3-4: si `protected_path` no existe, `--revert` no toca ninguna ACL pero
**igual** reporta `"pais simulado limpiado"` e `"isLocalIP simulado limpiado"` (ambos
mensajes, incondicionalmente) y sale con código 0, dando la impresión de una limpieza
completa que no necesariamente ocurrió.

### 3.3 Modo `--dry-run-enforcement`

**Default `False`** (`main.py:106-107`): sin este flag, el agente ejecuta enforcement
real (ver nota de seguridad al inicio del documento). Con el flag, no es un flujo
separado: es el mismo loop de §3.1 con `Enforcer(dry_run=True)` (`build_enforcer`,
`main.py:135-142`, seteado desde `cfg.dry_run_enforcement`). Todo el resto (colectores,
envío de eventos, recepción de veredicto) corre igual; lo único que cambia es que las
rutas que tocarían la máquina loguean `"[dry-run] ..."` y devuelven un string marcado en
vez de ejecutar:

- `_terminate_marked_processes` (`enforcement.py:233-236`): loguea y agrega
  `"[dry-run] terminar {label}"`, sin llamar `terminate()`.
- `_suspend_marked_processes` (`enforcement.py:275-278`): mismo patrón para
  `suspender_proceso`; además, en dry-run **no** se escribe `suspended_procesos.json`
  (la escritura sólo ocurre para entradas realmente suspendidas).
- `_deny_path` (`enforcement.py:380-383`): loguea y marca `_path_denied = True` sin
  correr `icacls`.
- `_deny_vigente` devuelve `True` sin consultar la máquina en dry-run
  (`enforcement.py:195-196`).
- `revert()`: loguea `"[dry-run] ..."` (restore desde backup o respaldo `/remove:d`,
  según exista el backup) sin correr `icacls`.
- `resume_suspended_processes()` (`enforcement.py:352-354`, `369`): loguea
  `"[dry-run] reanudaria..."` y **no** persiste el archivo de estado actualizado.

Aplica igual con `accion_id` como con el fallback por nivel: `_do_terminate`/`_do_deny`/
`_do_suspend` llaman a los mismos métodos, dry-run no distingue la vía. El POST a
`confirmar-accion` (RF-11, ver §3.1) tampoco se dispara en este modo.

---

## 4. Dependencias externas

### Librerías

`requests>=2.32`, `psutil>=7.0`, `python-dotenv>=1.0` (`agent/requirements.txt`). Todo
lo demás es stdlib: `argparse`, `logging` (+ `logging.handlers.RotatingFileHandler`),
`sys`, `time`, `pathlib`, `itertools`, `os`, `datetime`, `dataclasses`, `typing`,
`getpass`, `platform`, `subprocess`, `json`, `socket`, `ipaddress`.

**Sí hay carga de `.env`**: `agent/config.py:15,17` importa `load_dotenv` y lo llama sin
argumentos (`load_dotenv()`) al importar el módulo — busca `.env` hacia arriba desde el
directorio de trabajo actual. A diferencia del bug corregido en
`api/app/scoring/main.py` el 2026-08-07 (ver documentación de trabajo previa (no incluida), no repetido
acá), esto no es explotable de la misma forma: el agente siempre se invoca como
`python -m agent.main ...` desde la **raíz del repo** (ver `README.md`/`DEMO.md`), así
que `cwd` ya es la raíz cuando `load_dotenv()` corre, y la búsqueda hacia arriba encuentra
directamente el `.env` real de la raíz sin nunca llegar a leer `api/.env` ni ningún otro
`.env` de subcarpeta. El default de `api_key` (`os.getenv("SCORING_ADMIN_KEY")`,
`config.py:87`) depende de que esa carga haya funcionado.

### HTTP — comunicación con `api/`

Base por defecto `http://localhost:8001` (`config.py:20`).

| Llamada | Definida en | Usada por |
|---|---|---|
| `POST {api_url}/eventos` | `api_client.py:36-40` | El único canal del agente hacia el PDP. |
| `POST {api_url}/usuarios/{uid}/reset` | `api_client.py:42-46` | **Ningún llamador en el repo** (ver §8). |
| `POST {api_url}/usuarios/{uid}/confirmar-accion` | `api_client.py:48-57`, `ScoringClient.confirmar_accion()` | RF-11 — `agent/main.py:145-160` (`_estado_confirmacion`/`_confirmar_accion`), invocado desde `handle_signal` (`main.py:185-186`) solo si `not enforcer.dry_run and accion_id in ACCIONES_CONFIRMABLES` (`main.py:65-70`, excluye `alertar` y `notificar_admin`; incluye `terminar_procesos`/`denegar_carpeta`/`terminar_y_denegar`/`suspender_proceso`). Reporta al PDP si la mitigación decidida por la API se ejecutó (o falló) realmente en el host; la API solo registra el reporte, no valida contra el `accion_id` original (`api/app/scoring/routes.py:102-112`). |

Header `X-API-Key` seteado en `__post_init__` solo si `api_key` es truthy
(`api_client.py:24-25`). Timeout 30 s. `raise_for_status()` en ambos métodos.

Payload construido en `EventFactory.build` (`collectors.py:391-402`):
`id`, `time`, `uid`, `uidType="name"`, `type`, `params`, `location.countryCode`,
`role=None`, `isLocalIP=<detect_real_is_local_ip()/override>`. `isLocalIP` ya no es
literal fijo (fix): se
calcula por detección real de rangos RFC1918 vía `psutil.net_if_addrs()`
(`detect_real_is_local_ip`, `collectors.py:484`), con override de demo opcional
(`resolve_is_local_ip`/`is_local_ip_provider`, `collectors.py:508,527`), mismo patrón
que `resolve_country`/`country_provider`. Del veredicto se consumen `nivel_sugerido`,
`accion_id`, `risk_score_hibrido` y `cobertura`; `accion_sugerida` (texto libre para
UI) se ignora — el agente ejecuta acciones a partir de `accion_id`, no del texto.

`NIVEL_ORDEN` en `enforcement.py:56` sigue existiendo solo para el fallback local. El
mapeo nivel→acción primario ya NO está duplicado en el agente: vive únicamente del lado
de la API, configurable vía `PUT /config/acciones` (`config_store.get_acciones`/
`set_acciones`, default `ACCIONES_DEFAULT` en `api/app/scoring/config_store.py:109-114`,
seis valores posibles en `ACCIONES_VALIDAS` — `api/app/scoring/config_store.py:101-108` —
de los cuales el default solo usa `alertar`/`terminar_procesos`/`terminar_y_denegar`;
el mapeo **vigente hoy** en Redis, override post-50%, es distinto — `alto` pasó a
`alertar`, ver documentación de trabajo previa (no incluida)). `ACCION_ALERTAR`/`ACCION_TERMINAR_PROCESOS`/
`ACCION_DENEGAR_CARPETA`/`ACCION_TERMINAR_Y_DENEGAR`/`ACCION_SUSPENDER_PROCESO`/
`ACCION_NOTIFICAR_ADMIN` (`enforcement.py:63-68`) son las 6 etiquetas válidas de
despacho (`Enforcer._apply_accion`), no una copia del mapeo. Lo que sigue siendo una
copia local — ahora explícitamente fallback, no camino primario — es `_apply_nivel`
(`enforcement.py:123-129`), que reconstruye **solo la parte del mapeo *default* que
existía antes de `suspender_proceso`/`notificar_admin`** a partir de `nivel_sugerido`
cuando la API no manda `accion_id`; no ve cambios hechos vía `PUT /config/acciones` (ver
§8, punto 14).

### Filesystem — comunicación con `scripts/`

`watch_dirs` es ahora una tupla (default: una sola carpeta, igual que antes; se puede
sumar más con `--watch-dir` repetido o `AGENT_WATCH_DIRS`). La tabla usa el default de
demo; con más carpetas configuradas, cada fila de `FileSystemCollector` se repite una
vez por carpeta.

| Ruta | Operación | Dónde |
|---|---|---|
| `C:/PFI_DEMO/confidencial` | `os.scandir` (lectura) en cada sondeo | `collectors.py:126` |
| `C:/PFI_DEMO/country_override.txt` | `read_text` **en cada evento** | `collectors.py:444` |
| `C:/PFI_DEMO/country_override.txt` | `unlink(missing_ok=True)` | `main.py:247` (solo `--revert`) |
| `C:/PFI_DEMO/islocalip_override.txt` | `read_text` **en cada evento** | `collectors.py:513` |
| `C:/PFI_DEMO/islocalip_override.txt` | `unlink(missing_ok=True)` | `main.py:249` (solo `--revert`) |
| `C:/PFI_DEMO/acl_backup.txt` | escrito por `icacls /save`; `mkdir(parents=True)` del padre | `enforcement.py:404-405` |
| `C:/PFI_DEMO/acl_backup.txt` | `.exists()` / `.unlink()` | `enforcement.py:401`, `enforcement.py:422,425` |
| `C:/PFI_DEMO/confidencial` | `os.scandir` como sonda de denegación | `enforcement.py:198` |
| `C:/PFI_DEMO/suspended_procesos.json` | leído/escrito (JSON plano) por `_load_suspended_state`/`_save_suspended_state` | `enforcement.py:307-323` |

`country_override.txt` e `islocalip_override.txt` son los **canales de comunicación
agente↔scripts**: ambos los escribe `scripts/demo_exfil.py --vpn` (a la vez, al llegar al
ciclo `--vpn-desde-ciclo`), ambos los lee el agente en cada evento, ambos los borra
`--revert`. `suspended_procesos.json` en cambio es interno del agente (lo escribe y lee
solo `Enforcer`, ningún script externo lo toca).

### Windows `icacls`

Envoltorio único `_run_icacls` (`enforcement.py:93-95`):
`subprocess.run(["icacls", *args], check=True, capture_output=True, text=True, timeout=30)`.

`_run_icacls` devuelve además la cantidad de archivos fallidos del resumen ("Failed
processing N files" / "error al procesar N archivos"): con `/C` icacls puede salir con 0
aunque falle en algunos archivos, y N > 0 cuenta como fallo.

1. Backup — `icacls <path> /save <acl_backup.txt> /T /C`. Si informa archivos fallidos,
   se borra el backup parcial y **no** se deniega (fail-closed).
2. Denegación — `icacls <path> /deny "<DOMAIN\user>:(OI)(CI)F" /T /C`
3. Reversión — `icacls <padre de path> /restore <acl_backup.txt> /C`; respaldo
   `icacls <path> /remove:d <DOMAIN\user> /T /C` solo si no hay backup o el restore falla
   (ver `Enforcer.revert()`).

`suspender_proceso`/`resume_suspended_processes`
no usan `icacls` en absoluto — pausan/reanudan procesos vía `psutil` (`proc.suspend()`/
`proc.resume()`), no tocan permisos de archivos.

### Red

`NetworkCollector` detecta conexiones ESTABLISHED con `raddr`, en dos modos según
`scope` (`--network-scope`, default `"marked"`):

- `"marked"` (default, comportamiento original): solo procesos que matchean
  `process_markers` — **no** barre todas las conexiones del sistema (menos ruido, pero
  la señal de red depende de que la señal de proceso ya haya marcado sospechoso).
- `"all"`: conexiones de **cualquier** proceso del usuario actual (excluye PID propio y
  procesos de otros usuarios) — sensor de red independiente de `process_markers`, a
  costa de más volumen. El tope global `max_events_per_minute` del `Debouncer`
  (`--max-events-per-minute`, default 180 — ver §6) absorbe el peor caso; no hay
  mecanismo de límite nuevo por colector.

Snapshot base en `__init__` (mismo contrato que los demás colectores: sin señal
retroactiva de conexiones ya abiertas al arrancar).

| Llamada | Dónde |
|---|---|
| `psutil.process_iter()` **sin `attrs=[...]`** — localizar PIDs (marcados o todos según `scope`), atributos leídos a mano (`pid`, `username()`, `cmdline()`) dentro del `try` | `collectors.py:328-344` (`NetworkCollector._matched_pids`) |
| `psutil.Process(pid).net_connections(kind="inet")` — conexiones del PID | `collectors.py:346-356` (`NetworkCollector._snapshot`) |

**Nota de corrección:** `process_iter(attrs=[...])` fue reemplazado por iteración sin
`attrs` en todos los sitios que barren procesos (`ProcessCollector`, `AppAccessCollector`,
`NetworkCollector._matched_pids`, `Enforcer._terminate_marked_processes`,
`Enforcer._suspend_marked_processes`) — pasar `attrs` hace que `psutil` llame
`proc.as_dict(attrs, ...)` **antes** de yieldear cada proceso, fuera de cualquier `try`
propio, así que un `OSError` crudo (`WinError 87` de Windows, disparado por
`cmdline()`/`ReadProcessMemory` sobre un proceso que cambia de estado a mitad de lectura)
escapaba sin capturar. El fix — y el detalle completo del crash — está documentado en
documentación de trabajo previa (no incluida) (no repetido acá); esta sección solo refleja el
comportamiento resultante.

Traduce a `type=public_share_accessed` (ver tabla de traducción SO→CLUE-LDS al inicio
del archivo) con `dedup_key=f"net:{pid}:{ip}:{port}"`.

### Procesos

`psutil.process_iter()` (sin `attrs`, ver nota arriba) en `collectors.py`
(`ProcessCollector._snapshot`, `collectors.py:199-214`; `AppAccessCollector._snapshot`,
`collectors.py:262-275`; `NetworkCollector._matched_pids`, `collectors.py:319-344`) y en
`enforcement.py:221` / `enforcement.py:263` (barridos de terminación y de suspensión,
cada uno lee `pid`, `username()`, `cmdline()`/`name()`/`exe()` a mano dentro del `try`).
Terminación en `enforcement.py:238-242`: `terminate()` → `wait(timeout=3)` →
`kill()`. Suspensión en `enforcement.py:288`: `proc.suspend()` directo, sin timeout ni
escalamiento (no hay equivalente a `kill()` para una suspensión).

Filtros de seguridad de ambos barridos — terminación (`enforcement.py:221-230`) y
suspensión (`enforcement.py:264-272`, mismo patrón) —: excluyen el PID propio, excluyen
procesos de otros usuarios, y matchean por **marcador en la línea de comandos**, nunca
por nombre de intérprete. `NetworkCollector._matched_pids()` replica el mismo filtro por
usuario + marcador (con `scope="marked"`) y también excluye el PID propio.

`AppAccessCollector` filtra por **nombre exacto** de ejecutable
(`psutil` `name`, no cmdline) contra una allowlist de vigilancia separada de
`process_markers` (`--app-marker`, default `DEFAULT_APP_MARKERS` en `config.py`:
compresores, clientes de sync a la nube, FTP/SFTP, clientes de email). Emite
`app_enabled`/`app_disabled` igual que `ProcessCollector`, con `dedup_key` propio
(`app_access:start:{pid}`/`app_access:end:{pid}`) — señal **adicional**, no reemplaza a
`ProcessCollector`: un ejecutable de la allowlist genera dos eventos (uno por cada
colector) para la misma apertura de proceso real. Limitación conocida, documentada en el
docstring de la clase.

### Variables de entorno

Cinco en todo el paquete (más lo que `load_dotenv()` cargue desde `.env`, ver §4):

- `SCORING_ADMIN_KEY` — `config.py:87`, viaja como `X-API-Key`.
- `USERDOMAIN` — `enforcement.py:88`, arma el principal `DOMAIN\user`; si no está, usa
  el usuario pelado.
- `AGENT_WATCH_DIRS` — `config.py:76`, carpetas vigiladas separadas por `os.pathsep`;
  sin ella, default de demo. Puede pisarse con `--watch-dir` repetido.
- `AGENT_LOG_FILE` — `main.py:110`, ruta de log rotado opcional; sin ella, solo stdout.
- `AGENT_AUTO_CREATE_DEMO_DIR` — `config.py:109`, sin cambios de comportamiento.

---

## 5. Estado y persistencia

### En memoria del proceso (se pierde al salir)

| Estado | Ubicación | Vida |
|---|---|---|
| `Debouncer._last_seen: dict[str, float]` | `collectors.py:85` | Toda la corrida. **Sin poda.** |
| `Debouncer._recent: list[float]` | `collectors.py:86` | Ventana de 60 s. El filtrado (`collectors.py:94`) ocurre **después** del `return False` por debounce: si una señal se colapsa por dedup, `_recent` no se poda en esa llamada. Solo se filtra cuando la señal supera el debounce. |
| `FileSystemCollector._known` + `._inaccesible` | `collectors.py:120-122` | Toda la corrida, **por instancia**: cada carpeta de `watch_dirs` tiene su propio `FileSystemCollector` con su propio estado. |
| `ProcessCollector._known: dict[int, str]` | `collectors.py:196-197` | Toda la corrida. |
| `AppAccessCollector._known: dict[int, str]` | `collectors.py:259-260` | Toda la corrida. Solo PIDs que matchean `app_markers`. |
| `NetworkCollector._known: set[tuple[int, str, int]]` | `collectors.py:317` | Toda la corrida. Snapshot de `(pid, ip_remota, puerto_remoto)`. |
| `EventFactory._ids` | `collectors.py:389` | Contador sembrado con `int(time.time())`. |
| Desfase horario de `time_provider` | `collectors.py:434` | Calculado una vez al arrancar. |
| `ultimo` país de `country_provider` | `collectors.py:460` | Toda la corrida; solo sirve para no repetir el warning. |
| `ultimo` valor de `is_local_ip_provider` | `collectors.py:531` | Toda la corrida; mismo propósito, para `isLocalIP`. |
| `Enforcer._path_denied`, `._deny_abandonado` | `enforcement.py:105-106` | Toda la corrida. `_deny_abandonado` no se resetea nunca. |
| `requests.Session` | `api_client.py:20` | Vive dentro del `with` de `main.py:210`. |

### En disco (sobrevive al proceso, cruza procesos)

| Recurso | Quién lo crea | Quién lo borra | Vida |
|---|---|---|---|
| `C:/PFI_DEMO/acl_backup.txt` | `_backup_acl` en la primera denegación (`enforcement.py:405`) | `revert()`, solo tras un `/restore` exitoso (ver `Enforcer.revert()`) | Mientras la denegación siga aplicada. Si el restore falla (aunque el respaldo `/remove:d` funcione), queda intacto a propósito. |
| `C:/PFI_DEMO/country_override.txt` | `scripts/demo_exfil.py --vpn` | Solo `agent.main --revert` (`main.py:247`) | **Permanente hasta el revert.** Sobrevive reinicios del agente. |
| `C:/PFI_DEMO/islocalip_override.txt` | `scripts/demo_exfil.py --vpn` (junto con el override de país) | Solo `agent.main --revert` (`main.py:249`) | Igual que el país: permanente hasta el revert. |
| `C:/PFI_DEMO/suspended_procesos.json` | `_save_suspended_state` en la primera suspensión (`enforcement.py:317-323`) | Nunca se borra el archivo entero; las entradas resueltas se quitan al reanudar (`_save_suspended_state` en `resume_suspended_processes`, `enforcement.py:369-370`) | Entradas pendientes sobreviven reinicios del agente — es justamente lo que permite que `--revert` reanude procesos suspendidos por una invocación anterior. |
| La entrada ACL de denegación | `icacls /deny` (`enforcement.py:390`) | `icacls <padre> /restore acl_backup.txt` (respaldo `/remove:d`, ver `Enforcer.revert()`) | Estado durable del SO. Es la razón por la que `_deny_vigente()` sondea la máquina en vez de confiar en `_path_denied` (`enforcement.py:187-207`). |

**No hay cola persistente, base local ni buffer de eventos de red/scoring.** Lo que no se
envía a la API, se pierde. `suspended_procesos.json` es la única excepción: es estado de
*enforcement* del propio agente, no un evento.

---

## 6. Puntos de configuración

### Flags de CLI (`build_parser()`, `main.py:75-113`)

| Flag | Tipo | Default | Origen del default | Uso |
|---|---|---|---|---|
| `--uid` | str | `f"{platform.node()}-{getpass.getuser()}"` | `config.py:68-69,84` | normal |
| `--country` | str | `"AR"` | `config.py:26,85` | normal |
| `--api-url` | str | `"http://localhost:8001"` | `config.py:25,86` | normal |
| `--api-key` | str\|None | `os.getenv("SCORING_ADMIN_KEY")` | `config.py:87` | normal |
| `--watch-dir` (repetible) | `Path` | `(C:/PFI_DEMO/confidencial,)` o `AGENT_WATCH_DIRS` | `config.py:72-79,89` | normal (valor de demo) |
| `--protected-path` | `Path` | `C:/PFI_DEMO/confidencial` | `config.py:21,90` | normal (valor de demo) |
| `--process-marker` (repetible) | str | `("demo_exfil",)` | `config.py:27,93` | normal (valor de demo) |
| `--app-marker` (repetible) | str | `DEFAULT_APP_MARKERS`, 12 ejecutables (compresores, sync nube, FTP/SFTP, email) | `config.py:32-37,94` | normal (allowlist de vigilancia) |
| `--network-scope` | `"marked"`\|`"all"` | `"marked"` | `config.py:65,101` | normal (valor de demo) |
| `--max-events-per-minute` | int | `180` | `config.py:58,100` | normal |
| `--poll-interval` | float | `1.0` | `config.py:51,98` | normal |
| `--hora-simulada` | int\|None | `None` (reloj real) | `config.py:104` | **solo demo** |
| `--dry-run-enforcement` | store_true | `False` | `config.py:102` | ensayo — **ver nota de seguridad al inicio del documento** |
| `--revert` | store_true | `False` | — | limpieza post-demo |
| `--log-file` | `Path`\|None | `os.getenv("AGENT_LOG_FILE")` | `main.py:110` | opcional, logging a archivo rotado |

`DEFAULT_MAX_EVENTS_PER_MINUTE` pasó de `40` a `180` (`config.py:53-58`, ver comentario en
la constante): el default viejo causaba descartes no determinísticos de eventos durante
`demo_exfil.py`; detalle en documentación de trabajo previa (no incluida) (no repetido acá).

### Configurables sin flag de CLI

Solo alcanzables construyendo `AgentConfig` a mano; `config_from_args` (`main.py:116-132`)
no los propaga:

| Campo | Default | Definido en |
|---|---|---|
| `acl_backup_path` | `C:/PFI_DEMO/acl_backup.txt` | `config.py:22,91` |
| `suspended_state_path` | `C:/PFI_DEMO/suspended_procesos.json` | `config.py:23,92` |
| `country_override_file` | `C:/PFI_DEMO/country_override.txt` | `config.py:42,95` |
| `is_local_ip_override_file` | `C:/PFI_DEMO/islocalip_override.txt` | `config.py:47,96` |
| `debounce_sec` | `2.0` | `config.py:52,99` |
| `auto_create_dirs` | `False` | sólo vía `env AGENT_AUTO_CREATE_DEMO_DIR=1` (`config.py:108-110`), no hay flag de CLI |

### Variables de entorno

`SCORING_ADMIN_KEY` (`config.py:87`), `USERDOMAIN` (`enforcement.py:88`),
`AGENT_WATCH_DIRS` (`config.py:76`), `AGENT_LOG_FILE` (`main.py:110`),
`AGENT_AUTO_CREATE_DEMO_DIR` (`config.py:109`).

### Configuración en caliente

El agente **no tiene** configuración en caliente propia. Lo que sí cambia su
comportamiento sin reiniciarlo son los **umbrales y el mapeo nivel→acción del PDP**:
como el disparo se decide por `accion_id`/`nivel_sugerido` y no por un score numérico
(`main.py:7-10`, `main.py:173-174`), un `PUT /config/umbrales` cambia qué eventos cruzan
`alto`/`critico`, y un `PUT /config/acciones` (`config_store.get_acciones`/`set_acciones`)
cambia directamente qué `accion_id` calcula la API para cada nivel (incluido, ahora,
`suspender_proceso`/`notificar_admin`). El agente no se entera del cambio ni lo puede
leer, pero como ya ejecuta el `accion_id` tal cual llega en la respuesta
(`enforcement.py:112-121`), el cambio de política se refleja en el próximo evento sin
tocar ni redeployar el agente (ver §8, punto 14).

Los pasos de demo asociados a `--hora-simulada`, al `country_override.txt` y al orden
obligatorio de reversión están en [DEMO.md](../../DEMO.md); no se reproducen acá.

### Constantes fijas del enforcement

`NIVEL_TERMINAR_PROCESO = "alto"` (`enforcement.py:57`),
`NIVEL_DENEGAR_CARPETA = "critico"` (`enforcement.py:58`) — usadas solo por el fallback
`_apply_nivel`, no por el camino primario de `accion_id`.
`ACCION_ALERTAR`/`ACCION_TERMINAR_PROCESOS`/`ACCION_DENEGAR_CARPETA`/
`ACCION_TERMINAR_Y_DENEGAR`/`ACCION_SUSPENDER_PROCESO`/`ACCION_NOTIFICAR_ADMIN`
(`enforcement.py:63-68`), `ACCIONES_CONFIRMABLES` (4 de las 6, `main.py:65-70`),
`_ICACLS_TIMEOUT_SEC = 30` (`enforcement.py:70`),
`ART_UTC_OFFSET_HORAS = 3` (`collectors.py:405`). Ninguna es configurable en caliente —
el mapeo nivel→acción *sí* lo es, del lado de la API (ver arriba).

---

## 7. Manejo de errores y modos degradados

**No hay ningún `except:` desnudo ni `except Exception:` en todo el paquete.** Cada
handler captura una clase nombrada. No hay marcadores `TODO`/`FIXME`/`HACK`.

| Fallo | Comportamiento |
|---|---|
| API caída, 4xx, 5xx o JSON inválido | `handle_signal` captura `requests.RequestException` (`main.py:169-171`), loguea ERROR y retorna: **el evento se descarta en silencio y el loop sigue**. `HTTPError` y `JSONDecodeError` heredan de `RequestException`, así que quedan cubiertos. Sin reintentos ni backoff — declarado fuera de alcance en `main.py:20`. |
| API key incorrecta o ausente (403) | Mismo camino: un ERROR **por evento, indefinidamente**. No hay fail-fast. |
| Carpeta vigilada sin acceso durante el sondeo | `PermissionError` → `_reportar_inaccesible` loguea **una sola vez** con mensaje específico (esperado tras el enforcement) y devuelve `[]` (`collectors.py:148-153`). La recuperación también se loguea una vez (`collectors.py:159-161`). Solo afecta al `FileSystemCollector` de la carpeta denegada; con más de una en `watch_dirs`, las demás siguen sondeando normalmente. |
| Otro `OSError` sobre la carpeta vigilada | Mismo patrón de un solo reporte (`collectors.py:155-156`). |
| Carpeta vigilada inexistente al arrancar (cualquiera de `watch_dirs`) | `validate()` lanza `ValueError` (`config.py:137-143`) → `main.py:255-259` loguea y retorna 1. |
| `watch_dirs` vacío | `ValueError` explícito (`config.py:129-130`) — no arranca sin al menos una carpeta. |
| `protected_path` fuera de `DEMO_ROOT` | `ValueError` (`config.py:123-127`). Guarda central de blast radius. |
| Carpeta protegida inexistente al arrancar | `ValueError` (`config.py:147-152`). Se verifica al arrancar y no al aplicar, con la razón explicada en `config.py:144-146`. |
| `stat()` de un archivo falla durante el snapshot | `OSError` → `logger.debug` + se saltea (`collectors.py:129-133`). Silencioso a nivel INFO. |
| `icacls /save` falla o informa archivos fallidos | `_backup_acl` devuelve `False` (y borra el backup parcial) → `_deny_path` se niega a denegar. **Fail-closed.** |
| `icacls /deny` falla | Se loguea, devuelve `False`; `_do_deny()` marca `_deny_abandonado = True` y **no reintenta hasta reiniciar el agente** (`enforcement.py:158-162`). Aplica igual vía `accion_id` o vía el fallback por nivel: ambos pasan por `_do_deny()`. |
| `icacls /restore` falla o informa archivos fallidos | Se loguea y se usa el respaldo `/remove:d` (`RevertOutcome.respaldo_remove_d=True`); `acl_backup.txt` se conserva. |
| `icacls /remove:d` (respaldo) falla o informa archivos fallidos | `RevertOutcome.ok=False` con `detalle`, `--revert` sale con 1; el backup (si existía) se conserva. Ver `Enforcer.revert()`. |
| `icacls` se cuelga | `timeout=30` → `TimeoutExpired`, capturado en los tres call sites. |
| Borrado del backup falla | Se loguea, devuelve `False` (`enforcement.py:426-428`). |
| Proceso desaparecido o sin permisos durante terminación/suspensión | `psutil.NoSuchProcess`/`AccessDenied`/`ZombieProcess`/`OSError` → `logger.debug` (`enforcement.py:245-246`, `295-296`); otro `psutil.Error` → `logger.error` (`enforcement.py:247-248`, `297-298`). El barrido continúa. |
| Proceso desaparece durante `resume_suspended_processes` | `psutil.NoSuchProcess` → se ignora y sigue con el siguiente PID; otro `psutil.Error` → `logger.error` (`enforcement.py:361-364`); la entrada queda pendiente para el próximo `--revert`. |
| `suspended_procesos.json` ilegible o corrupto | `_load_suspended_state` captura `(OSError, ValueError)`, loguea error y devuelve `[]` (`enforcement.py:311-315`) — se pierde el registro de esas suspensiones, quedan sin forma automática de reanudarse. |
| Fallo de `psutil` en `NetworkCollector` (p. ej. `net_connections` sin privilegios) | `poll()` captura `psutil.Error`/`OSError`, loguea ERROR y devuelve `[]`; el loop principal sigue con los demás colectores (`collectors.py:360-363`). Por-PID, `NoSuchProcess`/`AccessDenied`/`ZombieProcess`/`OSError` se ignoran en `_snapshot()` (`collectors.py:353-355`). |
| `accion_id` desconocida (valor no contemplado) | `_apply_accion` loguea WARNING y no ejecuta nada — fail-safe, nunca un default agresivo (`enforcement.py:144-145`). |
| `country_override.txt` ausente | `FileNotFoundError` → cae al país configurado (`collectors.py:445-446`). Otro `OSError` → loguea y cae al configurado (`collectors.py:447-449`). |
| `islocalip_override.txt` ausente o ilegible | Mismo patrón: `FileNotFoundError` cae a `detect_real_is_local_ip()` (`collectors.py:515-516`); otro `OSError` loguea y cae igual (`collectors.py:517-519`). |
| Ctrl+C | Salida ordenada: envía `logout_occured` antes de terminar (`main.py:220-223`). |

### Rutas sin guarda (producirían traceback no capturado)

- `FileSystemCollector.__init__` llama a `_snapshot()` sin `try` (`collectors.py:122`),
  una vez por cada entrada de `watch_dirs`. Normalmente `validate()` lo previene, pero
  una carrera TOCTOU entre `main.py:190` y `main.py:192` haría crashear el arranque.
- `ProcessCollector.poll()` (`collectors.py:216-227`) no tiene guarda externa: una falla
  de `psutil` a nivel de `process_iter` (no por proceso) escapa. `NetworkCollector.poll()`
  sí tiene guarda (ver tabla arriba), a propósito porque `net_connections()` es más
  proclive a `AccessDenied` en Windows que el snapshot de PIDs.
- `factory.build()` se ejecuta fuera del `try` de `handle_signal` (`main.py:166`).
- `enforcer.apply()` se ejecuta fuera de todo `try` (`main.py:181`).
- `FileSystemCollector._pair_renames` (`collectors.py:176-190`) **muta** las listas
  `added`/`removed` que recibe por parámetro (declarado en su propio docstring) y compara
  tamaños contra `self._known[old]`, es decir contra el snapshot del ciclo **anterior**:
  el emparejamiento de renombres solo puede ocurrir dentro de la ventana de un ciclo.

### Degradación funcional durante el enforcement

Con `watch_dirs == (protected_path,)` (default: una sola carpeta, la misma que se
protege), al aplicar la denegación el agente **pierde visibilidad sobre esa carpeta
vigilada**: `_snapshot()` empieza a lanzar `PermissionError` y ese `FileSystemCollector`
deja de emitir señales de archivo hasta que se revierta. Está previsto y el mensaje de
`collectors.py:151-153` lo dice explícitamente. Si se configuran más carpetas vigiladas
con `--watch-dir`/`AGENT_WATCH_DIRS`, solo la que coincide con `protected_path` queda
ciega; las demás no se ven afectadas. `suspender_proceso` no tiene un efecto de
degradación equivalente: pausar un proceso no afecta la visibilidad de ningún colector.

---

## 8. Observaciones e inconsistencias detectadas

Sin corregir. Ubicación exacta en cada punto.

1. **Código muerto: `ScoringClient.reset_uid()`** — `api_client.py:42-46`. Definido y
   documentado, **cero llamadores en el repositorio**. El reset se hace por `curl` según
   README/DEMO.

2. **`--revert` borra `country_override.txt` e `islocalip_override.txt` incluso en
   dry-run** — `main.py:247,249` llama `unlink(missing_ok=True)` de forma incondicional
   para ambos archivos, mientras que `Enforcer.revert()`/`resume_suspended_processes()`
   sí respetan el dry-run (`enforcement.py:169-173`, `352-354,369`). Contradice el
   docstring `python -m agent.main --dry-run-enforcement  # ensayo, no toca la maquina`
   (`main.py:15`) y el help del flag (`main.py:106-107`).

3. **Log que afirma trabajo no realizado** — `main.py:248,250` agrega
   `"pais simulado limpiado (...)"` e `"isLocalIP simulado limpiado (...)"` a la lista de
   acciones aunque los archivos nunca hayan existido. El `--revert` siempre reporta ambas
   limpiezas.

4. **Referencia de línea desactualizada en la documentación** — `DEMO.md:251` cita
   `agent/enforcement.py:111` como ubicación del fix de `_deny_vigente`. `_deny_vigente`
   está hoy en `enforcement.py:187-207` — la referencia de `DEMO.md` ya estaba
   desactualizada antes de este trabajo y sigue sin corregirse (fuera de alcance de esta
   pasada, que no toca `DEMO.md`).

5. **Acoplamiento por nombre de archivo** — el default de `process_markers`
   (`DEFAULT_PROCESS_MARKERS = ("demo_exfil",)`, `config.py:27`) sigue siendo un match de
   substring contra el nombre del archivo `scripts/demo_exfil.py`. Ya no es una constante
   fija sin escape: ahora es configurable vía `--process-marker`/`AgentConfig.process_markers`
   (§6), pero **el default de demo sigue acoplado por nombre** y renombrar el script sin
   pasar `--process-marker` rompe en silencio el momento más visible de la demo — y ahora
   también la detección de red, la terminación y la suspensión, que comparten el mismo
   marcador. Advertido en el docstring de `demo_exfil.py:8-9`.

6. **Import de un símbolo privado a través de un límite de módulo** —
   `scripts/ensayo_demo_pep.py:52` importa `_alcanza` desde `agent.enforcement`. Se
   mantiene intacto a propósito para no romper el guion de demo.

7. **`Debouncer._last_seen` crece sin límite** — `collectors.py:85`, `collectors.py:100`.
   Nunca se poda. Las claves de proceso (`start:{pid}` / `end:{pid}`) son distintas por
   PID, así que la memoria crece linealmente con la rotación de procesos de la máquina.
   Con `NetworkCollector` sumando claves `net:{pid}:{ip}:{port}` (una por combinación
   nueva), la superficie de crecimiento es mayor que antes. `_recent` sí se filtra a 60 s
   (`collectors.py:94`).

8. **IDs de evento colisionables** — `EventFactory._ids = itertools.count(int(time.time()))`
   (`collectors.py:389`). Dos agentes arrancados en el mismo segundo, o un reinicio dentro
   del mismo segundo, emiten `id` repetidos.

9. **Uso inconsistente de context manager sobre `os.scandir`** — sin `with` en
   `collectors.py:126` (ruta que corre cada segundo, por cada carpeta de `watch_dirs`) y
   con `with` en `enforcement.py:198`.

10. **`watch_dirs[0]` y `protected_path` comparten default** — `config.py:20-21`, ambos
    `C:/PFI_DEMO/confidencial`. Consecuencia: el enforcement ciega al `FileSystemCollector`
    de esa carpeta (ver §7); con `watch_dirs` ahora siendo una tupla, sumar más carpetas
    con `--watch-dir` no cambia esta propiedad, solo agrega colectores que no se ven
    afectados. Es deliberado y está documentado en `DEMO.md:280-293`, pero es una
    propiedad del entorno de PoC, no del diseño general.

11. **`--api-key` se resuelve al construir el parser** — `main.py:76` instancia
    `AgentConfig()` dentro de `build_parser()`, por lo que `SCORING_ADMIN_KEY` (y, vía
    `load_dotenv()` en `config.py:17`, cualquier valor cargado de `.env`) se lee ahí.
    Setear la variable después del import no tiene efecto. Sin impacto práctico en el uso
    actual (`python -m agent.main` siempre importa `config.py` antes de leer nada).

12. **`_deny_abandonado` no se resetea nunca** — `enforcement.py:106`, `enforcement.py:160`.
    Tras un fallo de `icacls /deny`, la denegación queda desactivada hasta reiniciar el
    agente, sin importar cuántos eventos `critico`/`terminar_y_denegar` lleguen después.
    Es intencional (comentario en `enforcement.py:158-159`), pero no hay forma de
    rearmarlo en caliente. Aplica igual por las dos vías (`accion_id` o fallback por
    nivel), porque ambas pasan por el mismo `_do_deny()`. **No hay un mecanismo
    equivalente para `suspender_proceso`**: cada evento con esa acción vuelve a barrer y
    suspender los procesos que matcheen, sin "abandonar" tras un fallo puntual — la única
    protección de reintento allí es el propio filtro de `STATUS_STOPPED`
    (`enforcement.py:280-281`) para no reprocesar lo ya suspendido.

13. **El mapeo nivel→acción primario ya no está duplicado en el agente** — vive
    únicamente del lado de la API (`config_store.get_acciones`/`set_acciones`), y el
    agente solo despacha sobre el string `accion_id` recibido, no lo replica. Lo que
    **sí** sigue siendo una copia local es `_apply_nivel` (`enforcement.py:123-129`), el
    fallback para cuando la API no manda `accion_id`: reconstruye **sólo la parte del**
    mapeo *default* que existía antes de `suspender_proceso`/`notificar_admin`
    (`ACCIONES_DEFAULT` en `config_store.py:109-114`), no el mapeo configurado en caliente
    y no las dos acciones nuevas. Si un administrador cambia `PUT /config/acciones` y la
    API luego degrada (deja de mandar `accion_id`), el agente cae al mapeo default de
    2 acciones, no al último configurado ni a `suspender_proceso`/`notificar_admin`. Esto
    incluye el mapeo vigente hoy en Redis (post-50%, `alto→alertar`): el fallback local
    (`NIVEL_TERMINAR_PROCESO = "alto"`, `enforcement.py:64`) sigue apuntando al `alto→
    terminar_procesos` viejo, no al override actual — riesgo conocido, aceptado, no
    corregido en esta entrega.

14. **`accion_id` es editable desde el dashboard** — `GET`/`PUT /config/acciones` (mismo
    patrón y tier de auth que `PUT /config/umbrales`, ver `arquitectura_api.md`),
    persistido en Redis, validado contra los 6 `accion_id` conocidos
    (`ACCIONES_VALIDAS`, `config_store.py:70-77`). Cierra el punto de la Descripción del
    PFI: "los administradores pueden definir qué acciones se ejecutan en cada caso".

15. **`docstring` de `enforcement.py:33-36` documenta un fallback que ningún código
    ejecuta** — `icacls /restore` es un procedimiento manual, no una ruta de
    recuperación automática. Sigue sin aplicar a `suspender_proceso`: no hay ACL
    involucrada en esa acción.

16. **(Resuelto)** El servicio containerizado no era alcanzable en ningún puerto:
    `config.py:20` usa `http://localhost:8001`, que coincide con el `--port 8001` de
    `Dockerfile.api:10`, pero `docker-compose.yml` mapeaba `"8000:8000"`. Corregido: el
    compose ahora mapea `"8001:8001"`. Detallado en [arquitectura_api.md](../api/arquitectura_api.md).

17. **Hueco abierto: "acceso a sistemas" en el sentido de autenticación no está
    cubierto** — ni `AppAccessCollector` ni `NetworkCollector(scope="all")` cubren
    intentos de autenticación contra otros hosts/recursos corporativos. Requeriría
    integrarse con logs de autenticación (Windows Security Event Log, IAM), fuera de
    alcance por regla explícita (no tocar IAM). Documentado también en el docstring de
    `AppAccessCollector` (`agent/collectors.py`).

18. **`AppAccessCollector` duplica eventos con `ProcessCollector`** para los ejecutables
    de su allowlist — señal *adicional*, no reemplaza a `ProcessCollector`: un ejecutable
    que matchea `app_markers` genera dos eventos `app_enabled`/`app_disabled` (uno por
    colector, `dedup_key` distinto) para la misma apertura de proceso real. Trade-off
    aceptado en vez de acoplar los dos colectores (ver docstring de la clase).

19. **`scripts/install_agent_task.ps1`/`uninstall_agent_task.ps1` sin verificar en el
    entorno de desarrollo** — `schtasks /create` devuelve "Acceso denegado" en la cuenta
    local incluso sin argumentos del script, restricción de la máquina, no bug del
    código. Detalle de la verificación en
    documentación de trabajo previa (no incluida).

20. **Archivos eliminados, ya commiteados (no pendientes)** — `agent/ingestor.py`
    (generador `ijson` del ingestor batch anterior) y `docker_config/Dockerfile.agent`
    están borrados y el borrado está **commiteado**: `git ls-files` no lista ninguno de
    los dos y el working tree está limpio. `docker_config/docker-compose.yml:19-21` deja
    un comentario explicando por qué el agente no se containeriza, y
    `agent/requirements.txt` fue reescrito acorde (`ijson`/`httpx`/`pydantic` →
    `requests`/`psutil`, con `python-dotenv` sumado después, ver §4). Un grep por los
    strings literales `"ingestor"` y `"Dockerfile.agent"` **sí** da coincidencias hoy
    fuera de `.git` — en `docs/api/arquitectura_api.md` y en
    `legacy/app/routes/ingestion.py:7` (comentario `# Ingest logs from agent`) — pero
    ningún código activo depende de los archivos borrados.

21. **Referencia cruzada imprecisa en el docstring de `enforcement.py:6`** — dice que
    `ACCION_ID` vive en `api/app/scoring/hybrid_service.py`; los valores canónicos
    (los 6 `accion_id`) en realidad están en `api/app/scoring/config_store.py:70-77`
    (`ACCIONES_VALIDAS`). Los strings sí coinciden con `enforcement.py:63-68` — el único
    error es el nombre del archivo citado, no el contenido.

## Changelog

**2026-08-03** — Corregida sección "HTTP — comunicación con `api/`": el payload ya no
describe `isLocalIP=True` como literal fijo (desactualizado tras el fix documentado en
documentación de trabajo previa (no incluida)); ahora referencia
`detect_real_is_local_ip`/`resolve_is_local_ip`/`is_local_ip_provider`.

**2026-08-04** — Agregada fila faltante a la tabla HTTP (§"HTTP — comunicación con `api/`"):
`POST {api_url}/usuarios/{uid}/confirmar-accion` (RF-11) no estaba documentada pese a tener
llamador real en `agent/main.py:136-151,176-177`. No se tocó código, solo el doc quedó
desactualizado respecto al fix documentado en documentación de trabajo previa (no incluida)

**2026-08-08** — Repasado línea por línea contra `agent/*.py` tal como está hoy (el código
creció bastante desde la última pasada: `main.py` 216→263 líneas, `enforcement.py`
283→429, `collectors.py` 450→545, `config.py` 135→152). Cambios de fondo, no solo
renumeración: (1) documentado el catálogo completo de 6 `accion_id` (se sumaron
`suspender_proceso`/`notificar_admin`, sesión en documentación de trabajo previa (no incluida)), con
mecanismo completo de `suspender_proceso`/`resume_suspended_processes` y persistencia en
`suspended_procesos.json` — no estaba documentado en absoluto; (2) agregada nota de
seguridad al inicio del documento: `--dry-run-enforcement` es `False` por default, correr
sin el flag ejecuta enforcement real; (3) corregida la sección "Librerías": el agente
**sí** carga `.env` vía `load_dotenv()` (`config.py:15-17`), afirmación anterior
("no depende de python-dotenv") estaba desactualizada; explicado por qué esto no es
explotable como el bug de `api/app/scoring/main.py` corregido el 2026-08-07 (cita a
documentación de trabajo previa (no incluida), sin repetir contenido); (4) corregida la descripción de
`psutil.process_iter` en varios colectores y en `Enforcer`: ya no usa `attrs=[...]`
 (fix documentado en , WinError 87); (5) documentado
que `--revert` ahora también reanuda procesos suspendidos y limpia
`islocalip_override.txt` (antes solo se documentaba el país); (6) agregado el paso de
confirmación a la API (RF-11) al pseudocódigo de `handle_signal`, que antes lo omitía;
(7) actualizadas ~90 citas `archivo:línea` que habían quedado desactualizadas por el
crecimiento del código. No se tocó código en esta pasada.
