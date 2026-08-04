# Arquitectura actual — `agent/`

Relevamiento del código tal como está hoy. No describe intención ni diseño original.
Documento de análisis, no documentación oficial del proyecto. Para el historial de qué
cambió en cada ronda de trabajo y por qué, ver [ronda1_agente_cambios.md](ronda1_agente_cambios.md)
y [ronda2_agente_cambios.md](ronda2_agente_cambios.md) (este archivo no se actualiza con
ese detalle, solo con el estado resultante).

**Precondición (mitigada):** `C:/PFI_DEMO` sigue sin existir por defecto en un clon limpio, y
`AgentConfig.validate()` sigue abortando el arranque si no está — se mantiene ese
comportamiento a propósito. Ahora existe una vía opcional: con
`AGENT_AUTO_CREATE_DEMO_DIR=1`, `validate()` crea `watch_dir`/`protected_path` automáticamente
(solo si resuelven dentro de `DEMO_ROOT`, misma guarda de blast radius). Sin la env var, el
mensaje de error incluye el comando `mkdir` exacto.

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
(`alertar`/`terminar_procesos`/`denegar_carpeta`/`terminar_y_denegar`), calculado a
partir de un mapeo nivel→acción **configurable** vía `PUT /config/acciones`
(`config_store.get_acciones`/`set_acciones`, default en `ACCIONES_DEFAULT`; ver
`arquitectura_api.md`), que el agente ejecuta directamente sin conocer el mapeo. Si la
respuesta no trae `accion_id` (API vieja o degradada), el agente cae a un fallback
local que replica el mapeo *default* a partir de `nivel_sugerido`
(`enforcement.py:1-15`) — ese fallback no ve cambios hechos vía `PUT /config/acciones`,
solo aplica cuando no hay `accion_id` en la respuesta.

**Qué NO hace (límites explícitos frente a las otras carpetas):**

- **No calcula score.** No conoce IsoForest, LSTM, decaimiento ni umbrales. Solo lee
  `nivel_sugerido`/`accion_id` del JSON de respuesta (`main.py:123-124`). Toda la
  lógica de scoring vive en la API.
- **No decide QUÉ proceso terminar ni QUÉ carpeta denegar.** La API indica la clase de
  acción (`accion_id`); el objetivo concreto sale de la allowlist/policy local
  (`process_markers`, `protected_path`). Restricción de seguridad declarada en el
  docstring de `enforcement.py:19-23`.
- **No persiste eventos.** Sin cola, sin buffer, sin base local. Un evento que falla al
  enviarse se pierde (`main.py:105-107`). Declarado fuera de alcance en `main.py:19`.
- **No genera actividad.** El escenario de riesgo lo produce `scripts/demo_exfil.py`;
  el agente solo lo observa.
- **No expone UI ni API.** No hay servidor, no hay endpoints; solo cliente HTTP saliente.
- **No lee ni interpreta Postgres ni Redis.** No los conoce.

---

## 2. Inventario de archivos

| Archivo | Qué hace |
|---|---|
| `agent/__init__.py` | Solo docstring. Marca el paquete para que funcione `python -m agent.main`. Sin exports ni efectos. |
| `agent/config.py` | Dataclass congelada `AgentConfig` (`watch_dirs` es tupla, no una sola carpeta) + constantes del entorno de demo (`DEMO_ROOT`, rutas por defecto) + `validate()` con las guardas de blast radius. |
| `agent/collectors.py` | Tabla de traducción SO→CLUE-LDS, `Signal`, `Debouncer`, `FileSystemCollector`, `ProcessCollector`, `AppAccessCollector` (allowlist de vigilancia de apps de exfiltración), `NetworkCollector` (`scope="marked"`/`"all"`), `EventFactory`, y los proveedores declarados de hora (`time_provider`) y país (`country_provider`). |
| `agent/api_client.py` | `ScoringClient`: envoltorio fino de `requests.Session` con header `X-API-Key`, context manager, `post_event()` y `reset_uid()`. Compartido con `scripts/simulator.py`. |
| `agent/enforcement.py` | `EnforcementPolicy` + `Enforcer`: termina procesos de la allowlist, deniega la carpeta protegida vía `icacls`, backup y reversión de ACL. |
| `agent/main.py` | Punto de entrada: argparse, cableado de componentes, loop de sondeo, modo `--revert`. |
| `agent/requirements.txt` | Dos dependencias: `requests>=2.32`, `psutil>=7.0`. |

Excluidos: `agent/__pycache__/`.

---

## 3. Flujo de ejecución principal

### 3.1 Modo normal — `python -m agent.main --uid demo-pfi --country AR`

`main()` (`main.py:182`):

1. `build_parser().parse_args(argv)` — `main.py:183`. `build_parser()` instancia un
   `AgentConfig()` en `main.py:56` solo para tomar defaults, por lo que
   `SCORING_ADMIN_KEY` se resuelve **en tiempo de parseo**.
2. `_configure_logging(args.log_file)` — `main.py:184`. Se parsean los args **antes**
   de configurar logging (a diferencia de antes) para poder leer `--log-file`/
   `AGENT_LOG_FILE`: siempre agrega un `StreamHandler` a stdout y, si hay `log_file`,
   suma un `RotatingFileHandler` (5 x 1 MB) — nunca reemplaza el stream, solo lo amplía
   (`main.py:171-179`).
3. `config_from_args(args)` — `main.py:185`. Propaga 10 de los 15 campos de
   `AgentConfig`; los 5 restantes quedan siempre en su default (ver §6).
4. `run(cfg)` dentro de `try/except ValueError` (`main.py:195-199`): una configuración
   inválida se loguea como `"Configuracion invalida: %s"` y retorna 1.

`run()` (`main.py:135`), en orden estricto:

1. `cfg.validate()` — `main.py:136`. Guardas de blast radius y de existencia de
   **todas** las carpetas en `cfg.watch_dirs`, no solo una (`config.py:76-111`).
2. `sources` — `main.py:137-141`: un `FileSystemCollector` por cada entrada de
   `cfg.watch_dirs` (por defecto una sola, la de demo), más `ProcessCollector()` y
   `NetworkCollector(cfg.process_markers)`. **Los tres tipos de colector toman un
   snapshot base inmediatamente** (`collectors.py:117-120`, `collectors.py:195`,
   `collectors.py:234-236`): archivos, procesos y conexiones de red preexistentes nunca
   generan señal. El orden de `sources` fija que los colectores de archivos sondean
   primero, luego procesos, luego red.
3. `Debouncer(cfg.debounce_sec, cfg.max_events_per_minute)` — `main.py:142`.
4. `EventFactory(uid, country_provider(...), time_provider(...))` — `main.py:143-145`.
   `time_provider` calcula el desfase horario **una sola vez, acá** (`collectors.py:279-281`).
5. `build_enforcer(cfg)` — `main.py:146`.
6. Log de arranque (`main.py:148-149`) + `WARNING` extra si `--hora-simulada` está seteada
   (`main.py:150-152`).
7. `with ScoringClient(cfg.api_url, cfg.api_key) as client:` — `main.py:154`.
8. Envío de la señal de arranque `SESSION_STARTED = "login_successful"`
   (`main.py:156-157`). **Va directo a `handle_signal`, sin pasar por el debouncer.**
9. Loop infinito (`main.py:158-163`):

   ```
   while True:
       for source in sources:
           for signal in source.poll():
               if debouncer.allow(signal):
                   handle_signal(signal, factory, client, enforcer)
       time.sleep(cfg.poll_interval_sec)
   ```

10. `KeyboardInterrupt` (`main.py:164-167`): loguea la detención y envía
    `SESSION_ENDED = "logout_occured"`; el `with` cierra la sesión HTTP; retorna 0.

`handle_signal()` (`main.py:113-132`), por cada señal admitida:

```
event     = factory.build(signal)            # payload EventoIn completo
verdict   = client.post_event(event)         # POST /eventos, raise_for_status
nivel     = verdict.get("nivel_sugerido")
accion_id = verdict.get("accion_id")
logger.info(score / nivel / cobertura / accion_id)
for action in enforcer.apply(nivel, accion_id):
    logger.warning("ENFORCEMENT (%s): %s", accion_id or nivel, action)
```

Antes de aplicar cualquier acción, hay una guarda no listada en el pseudocódigo de
arriba: `if nivel is None and accion_id is None: return` (`main.py:129-130`). Si el PDP
responde 200 con un JSON sin `nivel_sugerido` ni `accion_id` (caso `uidType ==
"ipaddress"` o volumen de service account, ver `arquitectura_api.md`), el agente
**no ejecuta ningún enforcement** — comportamiento fail-safe, no un bug.

`Enforcer.apply(nivel, accion_id)` (`enforcement.py:101-110`):

- Si la respuesta trae `accion_id`, lo ejecuta directo vía `_apply_accion()`
  (`enforcement.py:120-130`): `alertar` → nada; `terminar_procesos` →
  `_do_terminate()`; `denegar_carpeta` → `_do_deny()`; `terminar_y_denegar` → ambas,
  acumulativo (igual que el `critico` de antes). Un string no reconocido → `WARNING` y
  no ejecuta nada (fail-safe, nunca un default agresivo).
- Si no trae `accion_id` (API vieja o degradada), cae a `_apply_nivel()`
  (`enforcement.py:112-118`), que replica el mapeo anterior por `nivel_sugerido` con
  `_alcanza()`/`NIVEL_ORDEN` (`nivel >= "alto"` → terminar; `nivel >= "critico"` →
  además denegar). Se loguea un `WARNING` de fallback cada vez que se usa esta vía.
- `_do_deny()` (`enforcement.py:135-144`) conserva el guard de idempotencia
  (`_deny_vigente()`/`_deny_abandonado`) para ambas vías, sin duplicar esa lógica entre
  `_apply_accion` y `_apply_nivel`.

La señal de arranque `login_successful` (paso 8 de arriba) se envía **dentro** del mismo
`try` que captura `KeyboardInterrupt` (`main.py:155-167`): un Ctrl+C durante ese primer
POST cae igual al bloque de `except` y dispara el envío de `logout_occured`, aunque la
sesión nunca haya llegado a completar su primer evento.

### 3.2 Modo `--revert` — `python -m agent.main --revert`

`main.py:187-193`. Corta **antes** de `run()` y por lo tanto **antes de `cfg.validate()`**:
deliberado, para que funcione con la carpeta ya denegada.

1. `build_enforcer(cfg).revert()` (`enforcement.py:147-167`): si `protected_path` **no
   existe**, retorna `[]` de inmediato (`enforcement.py:148-149`), **antes** de tocar
   `icacls` y antes de `_descartar_backup_acl()` — con la carpeta borrada, este paso no
   hace nada, ni bien ni mal. Si existe, corre
   `icacls <protected_path> /remove:d <DOMAIN\user> /T /C`; si tiene éxito, borra
   `acl_backup.txt` (`_descartar_backup_acl`, `enforcement.py:266-284`).
2. `cfg.country_override_file.unlink(missing_ok=True)` — `main.py:189`. Sin `try`: un
   `OSError` distinto de "no existe" (archivo bloqueado, sin permisos) escapa como
   traceback no capturado.
3. Append incondicional del texto `"pais simulado limpiado (...)"` — `main.py:190`.
4. Loguea cada acción y retorna 0.

Combinando 1 y 3: si `protected_path` no existe, `--revert` no toca ninguna ACL pero
**igual** reporta `"pais simulado limpiado"` y sale con código 0, dando la impresión de
una limpieza completa que no ocurrió.

### 3.3 Modo `--dry-run-enforcement`

No es un flujo separado: es el mismo loop de §3.1 con `Enforcer(dry_run=True)`.
`_terminate_marked_processes` (`enforcement.py:208-211`) y `_deny_path`
(`enforcement.py:234-237`) loguean y devuelven la acción sin ejecutarla;
`_deny_vigente` devuelve `True` sin consultar la máquina (`enforcement.py:177-178`).
Aplica igual con `accion_id` como con el fallback por nivel: `_do_terminate`/`_do_deny`
llaman a los mismos métodos, dry-run no distingue la vía.

---

## 4. Dependencias externas

### Librerías

`requests>=2.32`, `psutil>=7.0` (`agent/requirements.txt`). Todo lo demás es stdlib:
`argparse`, `logging`, `sys`, `time`, `pathlib`, `itertools`, `os`, `datetime`,
`dataclasses`, `typing`, `getpass`, `platform`, `subprocess`.

No hay carga de `.env` (no depende de `python-dotenv`): las variables deben estar ya en
el entorno del proceso.

### HTTP — comunicación con `api/`

Base por defecto `http://localhost:8001` (`config.py:20`).

| Llamada | Definida en | Usada por |
|---|---|---|
| `POST {api_url}/eventos` | `api_client.py:36-40` | El único canal del agente hacia el PDP. |
| `POST {api_url}/usuarios/{uid}/reset` | `api_client.py:42-46` | **Ningún llamador en el repo** (ver §8). |
| `POST {api_url}/usuarios/{uid}/confirmar-accion` | `api_client.py:48-57`, `ScoringClient.confirmar_accion()` | RF-11 — `agent/main.py:136-151` (`_estado_confirmacion`/`_confirmar_accion`), invocado desde el loop principal (`main.py:176-177`) solo si `not enforcer.dry_run and accion_id in ACCIONES_CONFIRMABLES` (`main.py:60-62`, excluye `alertar`). Reporta al PDP si la mitigación decidida por la API se ejecutó (o falló) realmente en el host; la API solo registra el reporte, no valida contra el `accion_id` original (`api/app/scoring/routes.py:87-108`). |

Header `X-API-Key` seteado en `__post_init__` solo si `api_key` es truthy
(`api_client.py:24-25`). Timeout 30 s. `raise_for_status()` en ambos métodos.

Payload construido en `EventFactory.build` (`collectors.py:295-306`):
`id`, `time`, `uid`, `uidType="name"`, `type`, `params`, `location.countryCode`,
`role=None`, `isLocalIP=<detect_real_is_local_ip()/override>`. `isLocalIP` ya no es
literal fijo (fix `docs/general/fix_isLocalIP_y_versionado_politicas_20260803.md`): se
calcula por detección real de rangos RFC1918 vía `psutil.net_if_addrs()`
(`detect_real_is_local_ip`, `collectors.py:464`), con override de demo opcional
(`resolve_is_local_ip`/`is_local_ip_provider`, `collectors.py:488,507`), mismo patrón
que `resolve_country`/`country_provider`. Del veredicto se consumen `nivel_sugerido`,
`accion_id`, `risk_score_hibrido` y `cobertura`; `accion_sugerida` (texto libre para
UI) se ignora — el agente ejecuta acciones a partir de `accion_id`, no del texto.

`NIVEL_ORDEN` en `enforcement.py:52` sigue existiendo solo para el fallback local. El
mapeo nivel→acción primario ya NO está duplicado en el agente: vive únicamente del lado
de la API, configurable vía `PUT /config/acciones` (`config_store.get_acciones`/
`set_acciones`, default `ACCIONES_DEFAULT`). `ACCION_ALERTAR`/`ACCION_TERMINAR_PROCESOS`/
`ACCION_DENEGAR_CARPETA`/`ACCION_TERMINAR_Y_DENEGAR` (`enforcement.py:59-62`) son solo
las 4 etiquetas válidas de despacho (`Enforcer._apply_accion`), no una copia del mapeo.
Lo que sigue siendo una copia local — ahora explícitamente fallback, no camino primario
— es `_apply_nivel` (`enforcement.py:112-118`), que reconstruye el mapeo *default* a
partir de `nivel_sugerido` cuando la API no manda `accion_id`; no ve cambios hechos vía
`PUT /config/acciones` (ver §8, punto 14).

### Filesystem — comunicación con `scripts/`

`watch_dirs` es ahora una tupla (default: una sola carpeta, igual que antes; se puede
sumar más con `--watch-dir` repetido o `AGENT_WATCH_DIRS`). La tabla usa el default de
demo; con más carpetas configuradas, cada fila de `FileSystemCollector` se repite una
vez por carpeta.

| Ruta | Operación | Dónde |
|---|---|---|
| `C:/PFI_DEMO/confidencial` | `os.scandir` (lectura) en cada sondeo | `collectors.py:124` |
| `C:/PFI_DEMO/country_override.txt` | `read_text` **en cada evento** | `collectors.py:349` |
| `C:/PFI_DEMO/country_override.txt` | `unlink(missing_ok=True)` | `main.py:189` (solo `--revert`) |
| `C:/PFI_DEMO/acl_backup.txt` | escrito por `icacls /save`; `mkdir(parents=True)` del padre | `enforcement.py:258-259` |
| `C:/PFI_DEMO/acl_backup.txt` | `.exists()` / `.unlink()` | `enforcement.py:255`, `enforcement.py:279` |
| `C:/PFI_DEMO/confidencial` | `os.scandir` como sonda de denegación | `enforcement.py:180` |

`country_override.txt` es el **único canal de comunicación agente↔scripts**: lo escribe
`scripts/demo_exfil.py --vpn`, lo lee el agente, lo borra `--revert`.

### Windows `icacls`

Envoltorio único `_run_icacls` (`enforcement.py:86-88`):
`subprocess.run(["icacls", *args], check=True, capture_output=True, text=True, timeout=30)`.

1. Backup — `enforcement.py:259`: `icacls <path> /save <acl_backup.txt> /T /C`
2. Denegación — `enforcement.py:244`: `icacls <path> /deny "<DOMAIN\user>:(OI)(CI)F" /T /C`
3. Reversión — `enforcement.py:157`: `icacls <path> /remove:d <DOMAIN\user> /T /C`

El fallback `icacls /restore` está documentado en `enforcement.py:34` pero **ningún
código lo ejecuta**: es un procedimiento manual.

### Red

`NetworkCollector` detecta conexiones ESTABLISHED con `raddr`, en dos modos según
`scope` (`--network-scope`, default `"marked"`):

- `"marked"` (default, comportamiento original): solo procesos que matchean
  `process_markers` — **no** barre todas las conexiones del sistema (menos ruido, pero
  la señal de red depende de que la señal de proceso ya haya marcado sospechoso).
- `"all"`: conexiones de **cualquier** proceso del usuario actual (excluye PID propio y
  procesos de otros usuarios) — sensor de red independiente de `process_markers`, a
  costa de más volumen. El tope global `max_events_per_minute` del `Debouncer`
  (`--max-events-per-minute`, default 40) absorbe el peor caso; no hay mecanismo de
  límite nuevo por colector.

Snapshot base en `__init__` (mismo contrato que los demás colectores: sin señal
retroactiva de conexiones ya abiertas al arrancar).

| Llamada | Dónde |
|---|---|
| `psutil.process_iter(["pid", "cmdline", "username"])` — localizar PIDs (marcados o todos según `scope`) | `collectors.py` (`NetworkCollector._matched_pids`) |
| `psutil.Process(pid).net_connections(kind="inet")` — conexiones del PID | `collectors.py` (`NetworkCollector._snapshot`) |

Traduce a `type=public_share_accessed` (ver tabla de traducción SO→CLUE-LDS al inicio
del archivo) con `dedup_key=f"net:{pid}:{ip}:{port}"`.

### Procesos

`psutil.process_iter` en `collectors.py` (`ProcessCollector._snapshot`, `AppAccessCollector._snapshot`,
`NetworkCollector._matched_pids`, ver arriba) y `enforcement.py:196` (barrido de
terminación, con `pid`, `name`, `cmdline`, `username`). Terminación en
`enforcement.py:213-217`: `terminate()` → `wait(timeout=3)` → `kill()`.

Filtros de seguridad del barrido de terminación (`enforcement.py:198-205`): excluye el
PID propio, excluye procesos de otros usuarios, y matchea por **marcador en la línea de
comandos**, nunca por nombre de intérprete. `NetworkCollector._matched_pids()` replica
el mismo filtro por usuario + marcador (con `scope="marked"`) y ahora también excluye el
PID propio.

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

Cuatro en todo el paquete:

- `SCORING_ADMIN_KEY` — `config.py:55`, viaja como `X-API-Key`.
- `USERDOMAIN` — `enforcement.py:81`, arma el principal `DOMAIN\user`; si no está, usa
  el usuario pelado.
- `AGENT_WATCH_DIRS` — `config.py:44`, carpetas vigiladas separadas por `os.pathsep`;
  sin ella, default de demo. Puede pisarse con `--watch-dir` repetido.
- `AGENT_LOG_FILE` — `main.py:82`, ruta de log rotado opcional; sin ella, solo stdout.
- `AGENT_AUTO_CREATE_DEMO_DIR` — ya existía (`config.py:73`), sin cambios.

---

## 5. Estado y persistencia

### En memoria del proceso (se pierde al salir)

| Estado | Ubicación | Vida |
|---|---|---|
| `Debouncer._last_seen: dict[str, float]` | `collectors.py:83` | Toda la corrida. **Sin poda.** |
| `Debouncer._recent: list[float]` | `collectors.py:84` | Ventana de 60 s. El filtrado (`collectors.py:92`) ocurre **después** del `return False` por debounce: si una señal se colapsa por dedup, `_recent` no se poda en esa llamada. Solo se filtra cuando la señal supera el debounce. |
| `FileSystemCollector._known` + `._inaccesible` | `collectors.py:118-120` | Toda la corrida, **por instancia**: cada carpeta de `watch_dirs` tiene su propio `FileSystemCollector` con su propio estado. |
| `ProcessCollector._known: dict[int, str]` | `collectors.py:195` | Toda la corrida. |
| `AppAccessCollector._known: dict[int, str]` | `collectors.py` | Toda la corrida. Solo PIDs que matchean `app_markers`. |
| `NetworkCollector._known: set[tuple[int, str, int]]` | `collectors.py:237` | Toda la corrida. Snapshot de `(pid, ip_remota, puerto_remoto)`. |
| `EventFactory._ids` | `collectors.py:293` | Contador sembrado con `int(time.time())`. |
| Desfase horario de `time_provider` | `collectors.py:339` | Calculado una vez al arrancar. |
| `ultimo` país de `country_provider` | `collectors.py:364` | Toda la corrida; solo sirve para no repetir el warning. |
| `Enforcer._path_denied`, `._deny_abandonado` | `enforcement.py:98-99` | Toda la corrida. `_deny_abandonado` no se resetea nunca. |
| `requests.Session` | `api_client.py:20` | Vive dentro del `with` de `main.py:154`. |

### En disco (sobrevive al proceso, cruza procesos)

| Recurso | Quién lo crea | Quién lo borra | Vida |
|---|---|---|---|
| `C:/PFI_DEMO/acl_backup.txt` | `_backup_acl` en la primera denegación (`enforcement.py:259`) | `revert()` exitoso (`enforcement.py:165`) | Mientras la denegación siga aplicada. Si la reversión falla, queda intacto a propósito. |
| `C:/PFI_DEMO/country_override.txt` | `scripts/demo_exfil.py --vpn` | Solo `agent.main --revert` (`main.py:189`) | **Permanente hasta el revert.** Sobrevive reinicios del agente. |
| La entrada ACL de denegación | `icacls /deny` (`enforcement.py:244`) | `icacls /remove:d` (`enforcement.py:157`) | Estado durable del SO. Es la razón por la que `_deny_vigente()` sondea la máquina en vez de confiar en `_path_denied` (`enforcement.py:169-189`). |

**No hay cola persistente, base local ni buffer de eventos.** Lo que no se envía, se pierde.

---

## 6. Puntos de configuración

### Flags de CLI (`main.py:55-85`)

| Flag | Tipo | Default | Origen del default | Uso |
|---|---|---|---|---|
| `--uid` | str | `f"{platform.node()}-{getpass.getuser()}"` | `config.py:36-37` | normal |
| `--country` | str | `"AR"` | `config.py:21` | normal |
| `--api-url` | str | `"http://localhost:8001"` | `config.py:20` | normal |
| `--api-key` | str\|None | `os.getenv("SCORING_ADMIN_KEY")` | `config.py:55` | normal |
| `--watch-dir` (repetible) | `Path` | `(C:/PFI_DEMO/confidencial,)` o `AGENT_WATCH_DIRS` | `config.py:40-47` | normal (valor de demo) |
| `--protected-path` | `Path` | `C:/PFI_DEMO/confidencial` | `config.py:17` | normal (valor de demo) |
| `--process-marker` (repetible) | str | `("demo_exfil",)` | `config.py:22` | normal (valor de demo) |
| `--app-marker` (repetible) | str | `DEFAULT_APP_MARKERS` (compresores, sync nube, FTP/SFTP, email) | `config.py` | normal (allowlist de vigilancia) |
| `--network-scope` | `"marked"`\|`"all"` | `"marked"` | `config.py` | normal (valor de demo) |
| `--max-events-per-minute` | int | `40` | `config.py:33` | normal |
| `--poll-interval` | float | `1.0` | `config.py:31` | normal |
| `--hora-simulada` | int\|None | `None` (reloj real) | `config.py:68` | **solo demo** |
| `--dry-run-enforcement` | store_true | `False` | — | ensayo |
| `--revert` | store_true | `False` | — | limpieza post-demo |
| `--log-file` | `Path`\|None | `os.getenv("AGENT_LOG_FILE")` | `main.py:82` | opcional, logging a archivo rotado |

`--watch-dir`, `--process-marker`, `--app-marker`, `--network-scope` y
`--max-events-per-minute` **son** flags de CLI (antes solo `--watch-dir`/`--process-marker`;
`max_events_per_minute` antes solo alcanzable por código, ahora flag).

### Configurables sin flag de CLI

Solo alcanzables construyendo `AgentConfig` a mano; `config_from_args` (`main.py:88-101`)
no los propaga:

| Campo | Default | Definido en |
|---|---|---|
| `acl_backup_path` | `C:/PFI_DEMO/acl_backup.txt` | `config.py:18` |
| `country_override_file` | `C:/PFI_DEMO/country_override.txt` | `config.py:27` |
| `debounce_sec` | `2.0` | `config.py:32` |

### Variables de entorno

`SCORING_ADMIN_KEY` (`config.py:55`), `USERDOMAIN` (`enforcement.py:81`),
`AGENT_WATCH_DIRS` (`config.py:44`), `AGENT_LOG_FILE` (`main.py:82`),
`AGENT_AUTO_CREATE_DEMO_DIR` (`config.py:73`).

### Configuración en caliente

El agente **no tiene** configuración en caliente propia. Lo que sí cambia su
comportamiento sin reiniciarlo son los **umbrales y el mapeo nivel→acción del PDP**:
como el disparo se decide por `accion_id`/`nivel_sugerido` y no por un score numérico
(`main.py:7-10`, `main.py:123-124`), un `PUT /config/umbrales` cambia qué eventos cruzan
`alto`/`critico`, y un `PUT /config/acciones` (`config_store.get_acciones`/`set_acciones`)
cambia directamente qué `accion_id` calcula la API para cada nivel. El agente no se
entera del cambio ni lo puede leer, pero como ya ejecuta el `accion_id` tal cual llega en
la respuesta (`enforcement.py:101-110`), el cambio de política se refleja en el próximo
evento sin tocar ni redeployar el agente (ver §8, punto 14).

Los pasos de demo asociados a `--hora-simulada`, al `country_override.txt` y al orden
obligatorio de reversión están en [DEMO.md](../../DEMO.md); no se reproducen acá.

### Constantes fijas del enforcement

`NIVEL_TERMINAR_PROCESO = "alto"` (`enforcement.py:53`),
`NIVEL_DENEGAR_CARPETA = "critico"` (`enforcement.py:54`),
`ACCION_ALERTAR`/`ACCION_TERMINAR_PROCESOS`/`ACCION_DENEGAR_CARPETA`/
`ACCION_TERMINAR_Y_DENEGAR` (`enforcement.py:59-62`),
`_ICACLS_TIMEOUT_SEC = 30` (`enforcement.py:64`),
`ART_UTC_OFFSET_HORAS = 3` (`collectors.py:309`). Ninguna es configurable.

---

## 7. Manejo de errores y modos degradados

**No hay ningún `except:` desnudo ni `except Exception:` en todo el paquete.** Cada
handler captura una clase nombrada. No hay marcadores `TODO`/`FIXME`/`HACK`.

| Fallo | Comportamiento |
|---|---|
| API caída, 4xx, 5xx o JSON inválido | `handle_signal` captura `requests.RequestException` (`main.py:119-121`), loguea ERROR y retorna: **el evento se descarta en silencio y el loop sigue**. `HTTPError` y `JSONDecodeError` heredan de `RequestException`, así que quedan cubiertos. Sin reintentos ni backoff — declarado fuera de alcance en `main.py:18-25`. |
| API key incorrecta o ausente (403) | Mismo camino: un ERROR **por evento, indefinidamente**. No hay fail-fast. |
| Carpeta vigilada sin acceso durante el sondeo | `PermissionError` → `_reportar_inaccesible` loguea **una sola vez** con mensaje específico (esperado tras el enforcement) y devuelve `[]` (`collectors.py:146-152`). La recuperación también se loguea una vez (`collectors.py:157-159`). Solo afecta al `FileSystemCollector` de la carpeta denegada; con más de una en `watch_dirs`, las demás siguen sondeando normalmente. |
| Otro `OSError` sobre la carpeta vigilada | Mismo patrón de un solo reporte (`collectors.py:153-155`). |
| Carpeta vigilada inexistente al arrancar (cualquiera de `watch_dirs`) | `validate()` lanza `ValueError` (`config.py:96-102`) → `main.py:197-199` loguea y retorna 1. |
| `watch_dirs` vacío | `ValueError` explícito (`config.py:88-89`) — no arranca sin al menos una carpeta. |
| `protected_path` fuera de `DEMO_ROOT` | `ValueError` (`config.py:82-86`). Guarda central de blast radius. |
| Carpeta protegida inexistente al arrancar | `ValueError` (`config.py:106-111`). Se verifica al arrancar y no al aplicar, con la razón explicada en `config.py:103-105`. |
| `stat()` de un archivo falla durante el snapshot | `OSError` → `logger.debug` + se saltea (`collectors.py:127-131`). Silencioso a nivel INFO. |
| `icacls /save` falla | `_backup_acl` devuelve `False` → `_deny_path` se niega a denegar (`enforcement.py:239-241`). **Fail-closed.** |
| `icacls /deny` falla | Se loguea, devuelve `False`; `_do_deny()` marca `_deny_abandonado = True` y **no reintenta hasta reiniciar el agente** (`enforcement.py:140-144`). Aplica igual vía `accion_id` o vía el fallback por nivel: ambos pasan por `_do_deny()`. |
| `icacls /remove:d` falla | Se loguea y `revert()` retorna `[]` temprano (`enforcement.py:158-161`), preservando `acl_backup.txt` para el `/restore` manual. |
| `icacls` se cuelga | `timeout=30` → `TimeoutExpired`, capturado en los tres call sites. |
| Borrado del backup falla | Se loguea, devuelve `False` (`enforcement.py:280-282`). |
| Proceso desaparecido o sin permisos durante el barrido | `psutil.NoSuchProcess` / `AccessDenied` → `logger.debug` (`enforcement.py:220-221`); otro `psutil.Error` → `logger.error` (`enforcement.py:222-223`). El barrido continúa. |
| Fallo de `psutil` en `NetworkCollector` (p. ej. `net_connections` sin privilegios) | `poll()` captura `psutil.Error`, loguea ERROR y devuelve `[]`; el loop principal sigue con los demás colectores (`collectors.py:264-269`). Por-PID, `NoSuchProcess`/`AccessDenied` se ignoran en `_snapshot()` (`collectors.py:257-259`). |
| `accion_id` desconocida (valor no contemplado) | `_apply_accion` loguea WARNING y no ejecuta nada — fail-safe, nunca un default agresivo (`enforcement.py:129-130`). |
| `country_override.txt` ausente | `FileNotFoundError` → cae al país configurado (`collectors.py:350-351`). Otro `OSError` → loguea y cae al configurado (`collectors.py:352-354`). |
| Ctrl+C | Salida ordenada: envía `logout_occured` antes de terminar (`main.py:164-167`). |

### Rutas sin guarda (producirían traceback no capturado)

- `FileSystemCollector.__init__` llama a `_snapshot()` sin `try` (`collectors.py:120`),
  una vez por cada entrada de `watch_dirs`. Normalmente `validate()` lo previene, pero
  una carrera TOCTOU entre `main.py:136` y `main.py:138` haría crashear el arranque.
- `ProcessCollector.poll()` (`collectors.py:207`) no tiene guarda externa: una falla de
  `psutil` a nivel de `process_iter` (no por proceso) escapa. `NetworkCollector.poll()`
  sí tiene guarda (ver tabla arriba), a propósito porque `net_connections()` es más
  proclive a `AccessDenied` en Windows que el snapshot de PIDs.
- `factory.build()` se ejecuta fuera del `try` de `handle_signal` (`main.py:116`).
- `enforcer.apply()` se ejecuta fuera de todo `try` (`main.py:131`).
- `FileSystemCollector._pair_renames` (`collectors.py:174-188`) **muta** las listas
  `added`/`removed` que recibe por parámetro (declarado en su propio docstring) y compara
  tamaños contra `self._known[old]`, es decir contra el snapshot del ciclo **anterior**:
  el emparejamiento de renombres solo puede ocurrir dentro de la ventana de un ciclo.

### Degradación funcional durante el enforcement

Con `watch_dirs == (protected_path,)` (default: una sola carpeta, la misma que se
protege), al aplicar la denegación el agente **pierde visibilidad sobre esa carpeta
vigilada**: `_snapshot()` empieza a lanzar `PermissionError` y ese `FileSystemCollector`
deja de emitir señales de archivo hasta que se revierta. Está previsto y el mensaje de
`collectors.py:149-151` lo dice explícitamente. Si se configuran más carpetas vigiladas
con `--watch-dir`/`AGENT_WATCH_DIRS`, solo la que coincide con `protected_path` queda
ciega; las demás no se ven afectadas.

---

## 8. Observaciones e inconsistencias detectadas

Sin corregir. Ubicación exacta en cada punto.

1. **Código muerto: `ScoringClient.reset_uid()`** — `api_client.py:42-46`. Definido y
   documentado, **cero llamadores en el repositorio**. El reset se hace por `curl` según
   README/DEMO.

2. **`--revert` borra `country_override.txt` incluso en dry-run** — `main.py:189` llama
   `unlink(missing_ok=True)` de forma incondicional, mientras que `Enforcer.revert()` sí
   respeta el dry-run (`enforcement.py:151-155`). Contradice el docstring
   `python -m agent.main --dry-run-enforcement  # ensayo, no toca la maquina`
   (`main.py:15`) y el help del flag (`main.py:78-79`).

3. **Log que afirma trabajo no realizado** — `main.py:190` agrega
   `"pais simulado limpiado (country_override.txt)"` a la lista de acciones aunque el
   archivo nunca haya existido. El `--revert` siempre reporta esa limpieza.

4. **Referencia de línea desactualizada en la documentación** — `DEMO.md:251` cita
   `agent/enforcement.py:111` como ubicación del fix de `_deny_vigente`. Con la
   reestructuración de `apply()` de esta ronda, `_deny_vigente` pasó a
   `enforcement.py:169-189` — la referencia de `DEMO.md` ya estaba desactualizada antes
   de este trabajo y ahora lo está un poco más; no se corrigió `DEMO.md` en esta pasada.

5. **Acoplamiento por nombre de archivo** — el default de `process_markers`
   (`DEFAULT_PROCESS_MARKERS = ("demo_exfil",)`, `config.py:22`) sigue siendo un match de
   substring contra el nombre del archivo `scripts/demo_exfil.py`. Ya no es una constante
   fija sin escape: ahora es configurable vía `--process-marker`/`AgentConfig.process_markers`
   (§6), pero **el default de demo sigue acoplado por nombre** y renombrar el script sin
   pasar `--process-marker` rompe en silencio el momento más visible de la demo, y ahora
   también la detección de red (`NetworkCollector` comparte el mismo marcador). Advertido
   en el docstring de `demo_exfil.py:8-9`.

6. **Import de un símbolo privado a través de un límite de módulo** —
   `scripts/ensayo_demo_pep.py:52` importa `_alcanza` desde `agent.enforcement`. Se
   mantuvo intacto a propósito (ver contexto del plan de esta ronda) para no romper el
   guion de demo.

7. **`Debouncer._last_seen` crece sin límite** — `collectors.py:83`, `collectors.py:98`.
   Nunca se poda. Las claves de proceso (`start:{pid}` / `end:{pid}`) son distintas por
   PID, así que la memoria crece linealmente con la rotación de procesos de la máquina.
   Con `NetworkCollector` sumando claves `net:{pid}:{ip}:{port}` (una por combinación
   nueva), la superficie de crecimiento es mayor que antes. `_recent` sí se filtra a 60 s
   (`collectors.py:92`).

8. **IDs de evento colisionables** — `EventFactory._ids = itertools.count(int(time.time()))`
   (`collectors.py:293`). Dos agentes arrancados en el mismo segundo, o un reinicio dentro
   del mismo segundo, emiten `id` repetidos.

9. **Uso inconsistente de context manager sobre `os.scandir`** — sin `with` en
   `collectors.py:124` (ruta que corre cada segundo, por cada carpeta de `watch_dirs`) y
   con `with` en `enforcement.py:180`.

10. **`watch_dirs[0]` y `protected_path` comparten default** — `config.py:16-17`, ambos
    `C:/PFI_DEMO/confidencial`. Consecuencia: el enforcement ciega al `FileSystemCollector`
    de esa carpeta (ver §7); con `watch_dirs` ahora siendo una tupla, sumar más carpetas
    con `--watch-dir` no cambia esta propiedad, solo agrega colectores que no se ven
    afectados. Es deliberado y está documentado en `DEMO.md:280-293`, pero es una
    propiedad del entorno de PoC, no del diseño general.

11. **`--api-key` se resuelve al construir el parser** — `main.py:56` instancia
    `AgentConfig()` dentro de `build_parser()`, por lo que `SCORING_ADMIN_KEY` se lee ahí.
    Setear la variable después del import no tiene efecto. Sin impacto práctico en el uso
    actual.

12. **`_deny_abandonado` no se resetea nunca** — `enforcement.py:99`, `enforcement.py:142`.
    Tras un fallo de `icacls /deny`, la denegación queda desactivada hasta reiniciar el
    agente, sin importar cuántos eventos `critico`/`terminar_y_denegar` lleguen después.
    Es intencional (comentario en `enforcement.py:140-141`), pero no hay forma de
    rearmarlo en caliente. Aplica igual por las dos vías (`accion_id` o fallback por
    nivel), porque ambas pasan por el mismo `_do_deny()`.

13. **El mapeo nivel→acción primario ya no está duplicado en el agente** — vive
    únicamente del lado de la API (`config_store.get_acciones`/`set_acciones`), y el
    agente solo despacha sobre el string `accion_id` recibido, no lo replica. Lo que
    **sí** sigue siendo una copia local es `_apply_nivel` (`enforcement.py:112-118`), el
    fallback para cuando la API no manda `accion_id`: reconstruye el mapeo *default*
    (`ACCIONES_DEFAULT` en `config_store.py`), no el mapeo configurado en caliente. Si un
    administrador cambia `PUT /config/acciones` y la API luego degrada (deja de mandar
    `accion_id`), el agente cae al mapeo default, no al último configurado.

14. **`accion_id` es editable desde el dashboard** — `GET`/`PUT /config/acciones` (mismo
    patrón y tier de auth que `PUT /config/umbrales`, ver `arquitectura_api.md`),
    persistido en Redis, validado contra los 4 `accion_id` conocidos. Cierra el punto de
    la Descripción del PFI: "los administradores pueden definir qué acciones se ejecutan
    en cada caso".

15. **`docstring` de `enforcement.py:31-34` documenta un fallback que ningún código
    ejecuta** — `icacls /restore` es un procedimiento manual, no una ruta de
    recuperación automática.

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
    [ronda2_agente_cambios.md](ronda2_agente_cambios.md).

20. **Archivos eliminados, ya commiteados (no pendientes)** — `agent/ingestor.py`
    (generador `ijson` del ingestor batch anterior) y `docker_config/Dockerfile.agent`
    están borrados y el borrado está **commiteado**: `git ls-files` no lista ninguno de
    los dos y el working tree está limpio. `docker_config/docker-compose.yml:19-21` deja
    un comentario explicando por qué el agente no se containeriza, y
    `agent/requirements.txt` fue reescrito acorde (`ijson`/`httpx`/`pydantic` →
    `requests`/`psutil`). Un grep por los strings literales `"ingestor"` y
    `"Dockerfile.agent"` **sí** da coincidencias hoy fuera de `.git` — en
    `docs/api/arquitectura_api.md` y en
    `legacy/app/routes/ingestion.py:7` (comentario `# Ingest logs from agent`) — pero
    ningún código activo depende de los archivos borrados.

## Changelog

**2026-08-03** — Corregida sección "HTTP — comunicación con `api/`": el payload ya no
describe `isLocalIP=True` como literal fijo (desactualizado tras
`docs/general/fix_isLocalIP_y_versionado_politicas_20260803.md`); ahora referencia
`detect_real_is_local_ip`/`resolve_is_local_ip`/`is_local_ip_provider`.

**2026-08-04** — Agregada fila faltante a la tabla HTTP (§"HTTP — comunicación con `api/`"):
`POST {api_url}/usuarios/{uid}/confirmar-accion` (RF-11) no estaba documentada pese a tener
llamador real en `agent/main.py:136-151,176-177`. No se tocó código, solo el doc quedó
desactualizado respecto al fix de `docs/general/rf11_accionid_alertas_20260803.md`.
