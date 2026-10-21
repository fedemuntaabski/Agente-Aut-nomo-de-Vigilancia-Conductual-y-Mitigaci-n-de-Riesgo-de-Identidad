# 02 · Agente PEP (`agent/`)

Base: rama `estudio/defensa-27-10` @ `8e70724`, solo lectura, generado el 2026-10-21. Convención: `archivo:línea` relativo a la raíz del repo; los archivos de `agent/` se abrevian sin el prefijo (`main.py` = `agent/main.py`). Lo que no existe se marca «NO ENCONTRADO».

El agente es el **Policy Enforcement Point**: captura señales del host por sondeo, las traduce al vocabulario CLUE-LDS, las manda a la API y ejecuta localmente la *clase* de acción que la API decide. Nunca calcula el score (`main.py:1-9`, `enforcement.py:1-17`).

Archivos del paquete: `main.py` (363 líneas), `config.py` (297), `collectors.py` (649), `enforcement.py` (502), `api_client.py` (179), `event_buffer.py` (138), `process_filter.py` (42).

---

## 1. Arranque

### 1.1 Camino de ejecución

`python -m agent.main` → `main()` (`main.py:323`):

1. `build_parser().parse_args()` (`main.py:81`, `:324`): los defaults salen de `AgentConfig()` (`main.py:82`).
2. `_configure_logging` (`main.py:312-320`): siempre stdout; con `--log-file` o env `AGENT_LOG_FILE` suma `RotatingFileHandler` de 1 MB × 5 backups.
3. `config_from_args` (`main.py:133-153`) arma el `AgentConfig` inmutable (`@dataclass(frozen=True)`, `config.py:183`).
4. Si `--revert` → rama de reversión y sale (`main.py:328-353`).
5. Si no → `run(cfg)` (`main.py:355-359`); un `ValueError` de validación se loguea como «Configuracion invalida» y devuelve exit 1 (`main.py:357-359`).

`run()` (`main.py:250-309`): `cfg.validate()` → un solo `psutil.process_iter()` inicial compartido por los 3 colectores de procesos (`main.py:256`) → instancia los colectores, `Debouncer`, `EventFactory`, `Enforcer` (`main.py:252-271`) → `with ScoringClient(...)` → `flush_pending` inicial → envía `login_successful` (`main.py:282-284`) → loop.

### 1.2 Configuración (`AgentConfig`)

- Origen de valores: constantes del módulo + variables de entorno + flags. `load_dotenv()` carga `.env` al importar (`config.py:20`).
- `DEMO_ROOT` por defecto `C:/PFI_DEMO`; override `AGENT_DEMO_ROOT` (debe ser absoluto) (`config.py:25-44`). Todo lo demás cuelga de ahí: `confidencial` vigilada y protegida, `acl_backup.txt`, `suspended_procesos.json`, `event_buffer.jsonl` (`config.py:45-49`).
- `watch_dirs` salen de `AGENT_WATCH_DIRS` (separadas por `os.pathsep`) o `DEMO_ROOT/confidencial` (`config.py:173-180`).
- `api_key` default = env `SCORING_AGENT_KEY`, **sin** fallback a la admin key (`config.py:57`, `:189-191`).
- `validate()` (`config.py:251-297`): `uid` no vacío, `hora_simulada` en 0..23, `network_scope` válido, `protected_path` y cada `watch_dir` **dentro de DEMO_ROOT** (`validate_scope` `:224-231` y `:267-273`), carpetas existentes (o creadas si `AGENT_AUTO_CREATE_DEMO_DIR=1`, `:275-278`), y `validate_api()` (`:233-249`).
- `validate_api()`: exige `https://` fuera de loopback, rechaza `--allow-admin-key` si la URL no es loopback, y sin `SCORING_AGENT_KEY` ni `--allow-admin-key` aborta con instrucciones de `manage_agent_key.py` (`config.py:233-249`).

### 1.3 Señales y fin del proceso

- No hay `signal.signal(...)`: NO ENCONTRADO. El único cierre ordenado es `KeyboardInterrupt` (Ctrl+C) (`main.py:305-308`), que envía `logout_occured` antes de salir.
- Un SIGTERM / cierre de ventana / `taskkill` termina el proceso sin enviar `logout_occured`. El propio docstring lo admite: «el usuario puede terminar el agente» (`main.py:28`).

### 1.4 Loop principal (`main.py:285-304`)

```python
while True:
    now = time.time()
    if not client.breaker_open or (now - last_flush_attempt) >= cfg.breaker_poll_interval_sec:
        flush_pending(cfg.event_buffer_path, client, cfg.buffer_ttl_hours)
        last_flush_attempt = now
    for source in fs_sources:                       # 1 FileSystemCollector por carpeta
        for signal in source.poll():
            if debouncer.allow(signal):
                handle_signal(signal, factory, client, enforcer, cfg)
    procesos = list(psutil.process_iter())          # 1 snapshot por ciclo
    for collector in proc_collectors:               # Process, AppAccess, Network
        for signal in collector.poll(procesos):
            if debouncer.allow(signal):
                handle_signal(signal, factory, client, enforcer, cfg)
    time.sleep(cfg.poll_interval_sec)
```

Orden por ciclo: reenviar buffer → archivos → procesos/apps/red → `sleep`.

### 1.5 Flags de línea de comandos (`main.py:81-130`)

| Flag | Default | Qué hace |
|---|---|---|
| `--uid` | `host-usuario` (`config.py:162-163`) | Identidad **vigilada**; es la clave de estado del motor |
| `--agent-id` | `host-usuario` (`config.py:166-170`) | Identidad del **proceso agente**, viaja en `params.agent_id` |
| `--country` | `AR` (`config.py:55`) | País declarado en `location.countryCode` |
| `--api-url` | `http://127.0.0.1:8001` (`config.py:54`) | Base URL de la API |
| `--api-key` | env `SCORING_AGENT_KEY` | Valor de `X-API-Key` |
| `--allow-admin-key` | off | Demo local: usa `SCORING_ADMIN_KEY` si la API es loopback (`main.py:140`, `config.py:238-242`) |
| `--watch-dir` (repetible) | `DEMO_ROOT/confidencial` | Carpetas a vigilar |
| `--protected-path` | `DEMO_ROOT/confidencial` | Carpeta sobre la que se aplica `icacls /deny` |
| `--process-marker` (repetible) | `demo_exfil` (`config.py:56`) | Substring de cmdline que identifica procesos «marcados» |
| `--app-marker` (repetible) | 12 ejecutables (`config.py:62-67`) | Allowlist de vigilancia de `AppAccessCollector` |
| `--network-scope` | `marked` | `marked` o `all` (`main.py:107`) |
| `--max-events-per-minute` | 180 (`config.py:128`) | Tope global del debouncer |
| `--poll-interval` | 1.0 s (`config.py:121`) | Pausa entre ciclos |
| `--breaker-threshold` | 3 (`config.py:147`) | 401/403 consecutivos para abrir el breaker |
| `--breaker-poll-interval` | 300 s (`config.py:152`) | Sondeo de `flush_pending` con breaker abierto |
| `--hora-simulada` | `None` | Hora ART (0-23) con la que se sellan los eventos (`collectors.py:518-540`) |
| `--dry-run-enforcement` | off | Ver 1.6 |
| `--revert` | off | Ver 1.7 |
| `--log-file` | env `AGENT_LOG_FILE` | Log adicional con rotación |

El debounce de 2 s (`DEFAULT_DEBOUNCE_SEC`, `config.py:122`) y el buffer (TTL 3 h, 20.000 eventos) **no** tienen flag: se cambian por código.

### 1.6 `--dry-run-enforcement`

- Entra como `dry_run_enforcement` a `AgentConfig` (`main.py:151`) y de ahí a `Enforcer(policy, dry_run=...)` (`main.py:163`).
- En `terminate`, `suspend`, `deny` y `revert` solo loguea `[dry-run] ...` y devuelve esa línea como «acción» (`enforcement.py:289-292`, `:328-331`, `:446-449`, `:197-201`); no ejecuta `icacls` ni toca procesos.
- **No confirma a la API**: `if not enforcer.dry_run and accion_id in ACCIONES_CONFIRMABLES` (`main.py:246`).
- Sí envía los eventos a la API y recibe veredictos reales; solo se apaga la ejecución local.

### 1.7 `--revert` (`main.py:328-353`)

1. `cfg.validate_scope()` — la carpeta protegida debe estar dentro de DEMO_ROOT; si no, exit 1.
2. `Enforcer.revert()`: restaura la ACL desde el backup con `icacls <padre> /restore <backup> /C`; si no hay backup o falla, cae a `icacls <carpeta> /remove:d <usuario> /T /C` (`enforcement.py:188-238`).
3. `resume_suspended_processes()`: reanuda procesos suspendidos registrados en `suspended_procesos.json` (`enforcement.py:388-437`).
4. Agrega un aviso fijo: los procesos terminados no son reversibles (`main.py:340-341`).
5. Borra `country_override.txt` e `islocalip_override.txt` (`main.py:344-347`).
6. Exit 0 si todo OK, 1 si algo falló (`main.py:353`).

No necesita API ni key: corre aislado, en otro proceso (`enforcement.py:243-245`).

---

## 2. Los cuatro colectores

Todos son **por sondeo**: guardan el snapshot anterior (`_known`) y, en cada `poll()`, calculan el snapshot actual y emiten señales por la diferencia. No usan notificaciones del SO (`collectors.py:27-31`). Intervalo: el `time.sleep(poll_interval_sec)` del loop, 1,0 s por defecto (`config.py:121`, `main.py:304`). Es una pausa **después** de procesar, no un período exacto: el ciclo real dura 1 s + el costo de snapshot + HTTP de cada evento.

### 2.1 Archivos — `FileSystemCollector` (`collectors.py:117-208`)

- **Snapshot**: `os.scandir(watch_dir)`, solo entradas con `entry.is_file()`; guarda `(size, mtime_ns)` por nombre (`collectors.py:142-153`). **Solo primer nivel**: no hay recursión y las subcarpetas se descartan (`:144-146`).
- **Diff** (`:181-189`): `added` = nombres nuevos → `file_created`; `removed` → `file_deleted`; mismo nombre con `(size, mtime_ns)` distinto → `file_written`.
- **Renombre** (`:194-208`): se infiere si en el mismo ciclo desaparece un archivo y aparece otro **con el mismo tamaño**; el primero que matchea en `removed` gana. Si no, quedan alta + baja.
- **Carpeta denegada**: tras el `icacls /deny` el propio agente pierde acceso; `PermissionError` se reporta una vez, `poll()` devuelve `[]` hasta recuperar acceso (`:163-179`). También se maneja al arrancar (`:128-140`).
- Una instancia por carpeta vigilada (`main.py:252`).

### 2.2 Procesos — `ProcessCollector` (`collectors.py:211-330`)

- **Snapshot**: `{pid: nombre}` de todos los procesos visibles, menos la **denylist** de ruido de sistema: `svchost.exe`, `explorer.exe`, `dllhost.exe`, `runtimebroker.exe`, `searchindexer.exe`, `searchapp.exe`, `conhost.exe`, `dwm.exe`, `taskhostw.exe`, `wmiprvse.exe`, `backgroundtaskhost.exe`, `sihost.exe`, `ctfmon.exe`, `textinputhost.exe` (`config.py:76-81`, filtro en `collectors.py:277-280`).
- **Diff por PID** (`:286-300`): PID nuevo → `app_enabled`; PID que desaparece → `app_disabled`. `dedup_key` = `start:{pid}` / `end:{pid}`.
- Lee atributos a mano (sin `attrs=[...]`) para atrapar `OSError` de Windows (WinError 87) dentro del `try` (`:266-284`).
- **Agrupación de navegadores (coalescencia)**: nombres de `DEFAULT_PROCESS_COALESCE_LIST` = `chrome.exe`, `brave.exe`, `firefox.exe`, `msedge.exe`, `opera.exe`, `vivaldi.exe` (`config.py:104-107`). Para esos nombres **no** se emite por PID: se emite una señal `app_enabled` en la transición «no corría → corre» y una `app_disabled` en «dejó de correr» (`collectors.py:302-330`), con `dedup_key` `proc_group:start|end:{nombre}`.
  - Histéresis: hay que ver la cuenta en 0 durante `COALESCE_ZERO_POLLS = 2` polls seguidos antes de emitir `app_disabled` (`:248`, `:322-325`), para no fabricar un par por un `psutil.Error` tragado.
  - La denylist gana si un nombre está en ambas listas (`config.py:89-90`).
  - `python.exe` no va en la lista a propósito (`config.py:99-103`).
  - Limitaciones declaradas: navegador ya abierto al arrancar el agente no genera `app_enabled` (su cierre sí); navegador con proceso de fondo persistente nunca baja a 0 y queda mudo (`collectors.py:230-239`).

### 2.3 Aplicaciones sensibles — `AppAccessCollector` (`collectors.py:333-387`)

- Allowlist de **vigilancia**, no de bloqueo (`:334-337`). Lista por defecto (12) (`config.py:62-67`):
  `7z.exe`, `winrar.exe`, `peazip.exe`, `dropbox.exe`, `onedrive.exe`, `googledrivesync.exe`, `megasync.exe`, `filezilla.exe`, `winscp.exe`, `psftp.exe`, `outlook.exe`, `thunderbird.exe`.
- Compara por nombre (case-insensitive) y emite `app_enabled`/`app_disabled` con `params.categoria = "app_vigilada"` y `dedup_key` `app_access:start|end:{pid}` (`:376-387`).
- **Mantiene fidelidad per-PID**: no recibe `coalesce_names` (`main.py:258-263`).
- Es una señal **adicional**, no reemplaza a `ProcessCollector`: si un `.exe` de la lista corre, se mandan **dos** eventos por la misma apertura (dedup_key distinto) — limitación aceptada (`collectors.py:344-349`).

### 2.4 Red — `NetworkCollector` (`collectors.py:390-464`)

- **Snapshot**: conjunto de `(pid, ip_remota, puerto_remoto)` de conexiones `ESTABLISHED` con `raddr`, vía `psutil.Process(pid).net_connections(kind="inet")` (`:438-448`).
- **Qué procesos se miran** (`process_filter.py:28-42`, usado en `collectors.py:430`): nunca el PID propio, solo procesos del **mismo usuario de SO**; con `scope="marked"` (default, `config.py:157-159`) además exige que la cmdline contenga algún `process_marker` (default `demo_exfil`, `config.py:56`); con `scope="all"` pasa cualquier proceso del usuario.
- **Diff** (`:450-464`): conexiones nuevas (`current - known`) → `public_share_accessed` con `pid`, `ip_remota`, `puerto_remoto`. **Solo detecta conexiones nuevas**; el cierre de una conexión no emite nada.
- En Windows algunos procesos ajenos dan `AccessDenied` y se saltean (`:445-447`).

### 2.5 Qué se pierde por diseño

| Qué | Por qué | Dónde |
|---|---|---|
| Operación que ocurre y se deshace entre dos polls | Sondeo, no eventos del SO | `collectors.py:27-31` |
| Lecturas de archivo | Windows no las notifica sin driver de filtro | `collectors.py:33-34` |
| Archivos en subcarpetas | `scandir` sin recursión | `collectors.py:144-146` |
| Renombre con cambio de tamaño | Solo se empareja por tamaño igual | `collectors.py:200-202` |
| Edición que no cambia ni tamaño ni mtime | El estado es `(size, mtime_ns)` | `collectors.py:152`, `:183-184` |
| Cierre de conexiones de red | Solo se emiten las nuevas | `collectors.py:457` |
| Churn de renderers de navegador | Coalescencia deliberada | `collectors.py:302-330` |
| Navegador ya abierto al arrancar | No hay transición observable | `collectors.py:230-235` |
| Procesos de sistema de la denylist | Ruido filtrado | `config.py:76-81` |
| Conexiones de procesos ajenos o no marcados (`scope=marked`) | Alcance acotado | `collectors.py:393-399` |
| Eventos sobre el tope de 180/min | Descarte del debouncer | `collectors.py:101-104` |

---

## 3. Debouncer y EventFactory

### 3.1 Debouncer (`collectors.py:80-108`)

- Ventana de **2 s por `dedup_key`** (`DEFAULT_DEBOUNCE_SEC`, `config.py:122`): una señal con la misma clave que otra vista hace menos de 2 s se descarta (`collectors.py:96-98`).
- Tope **global de 180 eventos/min** (`config.py:128`): ventana deslizante de 60 s; al llegar al tope descarta y loguea warning (`:100-104`). Existe para que una ráfaga no supere los 50 eventos del chunk LSTM en segundos (`:83-85`).
- El comentario de `config.py:123-127` documenta por qué se subió de 40 a 180.

### 3.2 Campos del evento (`EventFactory.build`, `collectors.py:484-498`)

| Campo | Valor | Línea |
|---|---|---|
| `id` | `itertools.count(int(time.time()))` | `collectors.py:482`, `:486` |
| `time` | `%Y-%m-%dT%H:%M:%SZ` desde el reloj real UTC, o simulado con `--hora-simulada` | `:487`, `:518-540` |
| `uid` | `--uid` | `:488` |
| `uidType` | `"name"` fijo (con `ipaddress` el motor descarta el evento) | `:489` |
| `type` | tipo CLUE-LDS de la señal | `:490` |
| `params` | `signal.params` + `agent_id` | `:494` |
| `location.countryCode` | país configurado u override `country_override.txt` | `:495`, `:543-554` |
| `role` | `None` fijo | `:496` |
| `isLocalIP` | override `islocalip_override.txt` o cálculo real (RFC1918) | `:497`, `:588-628` |

`isLocalIP` real: `True` si alguna interfaz IPv4 no-loopback cae en 10/8, 172.16/12 o 192.168/16; fail-open `True` si no se pueden enumerar interfaces (`collectors.py:581-609`). El `params` por tipo: archivos `{"file"}` (+`anterior` en renombre), procesos `{"process"}`, apps `{"process","categoria"}`, red `{"pid","ip_remota","puerto_remoto"}`, sesión `{}`.

### 3.3 Tabla señal → tipo CLUE-LDS → dónde

| Señal del host | `type` | Constante | Se emite en |
|---|---|---|---|
| Archivo creado | `file_created` | `collectors.py:60` | `collectors.py:187` |
| Archivo modificado | `file_written` | `collectors.py:61` | `collectors.py:189` |
| Archivo renombrado | `file_renamed` | `collectors.py:62` | `collectors.py:206` |
| Archivo borrado | `file_deleted` | `collectors.py:63` | `collectors.py:188` |
| Proceso iniciado | `app_enabled` | `collectors.py:64` | `collectors.py:289` (per-PID), `:316` (navegador agrupado) |
| Proceso terminado | `app_disabled` | `collectors.py:65` | `collectors.py:294`, `:328` |
| App vigilada iniciada / cerrada | `app_enabled` / `app_disabled` + `categoria` | `collectors.py:64-65` | `collectors.py:379`, `:383` |
| Conexión saliente nueva | `public_share_accessed` | `collectors.py:66` | `collectors.py:460` |
| Arranque del agente | `login_successful` | `collectors.py:67` | `main.py:283` |
| Parada del agente (Ctrl+C) | `logout_occured` | `collectors.py:68` | `main.py:307` |

Por qué esta traducción: el modelo se entrenó con el vocabulario de 44 tipos de CLUE-LDS (`data/feature/type_encoding.pkl`), que no incluye «proceso ejecutado» ni «conexión de red»; un `type` fuera de vocabulario se descarta de la secuencia LSTM (`collectors.py:3-8`). La fila de red es la más aproximada: `public_share_accessed` se eligió por cercanía semántica y se documenta como decisión de diseño, no como tipo «correcto» (`collectors.py:20-25`).

---

## 4. `ScoringClient` (`api_client.py`)

### 4.1 Envío y autenticación

- `requests.Session` reutilizable; `X-API-Key` se fija una vez como header de sesión (`api_client.py:84`, `:89-90`). Timeout por request: 30 s (`:75`).
- Tres llamadas públicas: `post_event` → `POST /eventos` (`:159-163`), `confirmar_accion` → `POST /usuarios/{uid}/confirmar-accion` (`:171-179`), `reset_uid` → `POST /usuarios/{uid}/reset` (`:165-169`). Esta última no la invoca ningún camino del agente (solo tests).
- **HTTPS fuera de loopback**: `exigir_https_fuera_de_loopback` (`:58-66`) lanza `ValueError` si el esquema no es `https` y el host no está en `{127.0.0.1, ::1, localhost}` (`:51`). Se aplica **dos veces**: en `ScoringClient.__post_init__` (`:87`) y en `AgentConfig.validate_api` (`config.py:236`).
- **Verificación de certificado**: el código no pasa `verify=` en ninguna llamada (grep de `verify` en `agent/*.py` = 0 resultados), así que rige el default de `requests`: verificación TLS activa contra el almacén de CAs. No hay pinning ni mTLS (`main.py:25` lo lista como fuera de alcance).

### 4.2 Reintentos (`_request`, `api_client.py:101-119`)

- `connect_retry_attempts = 2` → hasta **3 intentos totales** (1 + 2 reintentos) (`:76`, `:106`).
- Reintenta `ConnectionError`, `Timeout` y respuesta **5xx**; **nunca** 4xx (`:110-117`).
- Espera `0,25 × 2^(intento-1)` s + jitter uniforme 0-0,05 s (`:77`, `:122-124`): ≈ 0,25 s y ≈ 0,5 s.
- Al agotar los intentos: la excepción de transporte se propaga; una respuesta 5xx final se devuelve y `raise_for_status()` la convierte en `HTTPError` (`:115`, `:162`).

### 4.3 Circuit breaker (`_actualizar_breaker`, `api_client.py:136-157`)

- Es el único punto por el que pasan las tres llamadas (`:137-140`).
- Cualquier 2xx: resetea el contador y cierra el breaker (`:141-148`).
- 401/403 (`AUTH_STATUS_CODES`, `:23`): suma al contador; a `breaker_threshold = 3` pone `breaker_open = True` y loguea ERROR (`:149-157`).
- El contador **solo se resetea con un 2xx**: un 5xx o un timeout en el medio no lo reinician.

### 4.4 Buffer local (`event_buffer.py`)

- Archivo `DEMO_ROOT/event_buffer.jsonl`; una línea `{"buffered_at": time.time(), "event": {...}}`. Se usa el reloj real y no `event["time"]` para que `--hora-simulada` no rompa el TTL (`event_buffer.py:1-8`, `:42`).
- **Tope 20.000 eventos** (`config.py:139`): al llegar se descartan los **más antiguos** y se conserva el nuevo, con warning (`event_buffer.py:29-39`).
- **TTL 3 h** (`config.py:134`): se evalúa en `flush_pending` al reenviar; un evento más viejo se descarta con warning (`event_buffer.py:98-105`).
- `flush_pending` ordena por `buffered_at` (más viejo primero) (`:62`), reenvía uno por uno y **corta al primer fallo** (`stop_sending`, `:91-129`). Excepción: un 4xx definitivo se descarta y el flush sigue (`:110-118`).
- Si no puede escribir en disco, se pierde ese evento pero el loop sigue (`:45-48`).
- Duplicados por reenvío tras fallo al reescribir el archivo: los absorbe el dedup server-side de 6 h (`:136-138`).

### 4.5 Paso a paso por escenario (`handle_signal`, `main.py:195-226`)

**API caída** (conexión rechazada / timeout):
1. `post_event` → `_request` hace 3 intentos con espera ≈0,25 s y ≈0,5 s (`api_client.py:106-114`).
2. El tercer fallo propaga `ConnectionError`/`Timeout`, que es `RequestException`.
3. `handle_signal` lo captura: no es 4xx definitivo ni de auth → log `No se pudo enviar el evento` (`main.py:224`) y `append_event` al buffer (`:225`).
4. En cada ciclo, `flush_pending` intenta el evento más viejo; falla y corta (`event_buffer.py:126-129`). No se tocan los contadores del breaker.
5. Cuando la API vuelve, el flush reenvía de más viejo a más nuevo antes de procesar señales nuevas. Con la API caída, cada evento nuevo paga hasta 3 intentos (el costo real depende de si es conexión rechazada, rápida, o timeout de 30 s).

**5xx** (la API responde pero falla):
1. Se reintenta igual que una caída, hasta 3 intentos (`api_client.py:115-117`).
2. Tras el último 5xx, `_actualizar_breaker` no hace nada (ni 2xx ni 401/403) (`:141-157`) y `raise_for_status()` lanza `HTTPError` (`:162`).
3. `es_rechazo_definitivo` es falso (solo 4xx) y `es_error_auth` es falso → mismo camino que API caída: buffer (`main.py:217-226`).

**401/403** (key revocada o inválida):
1. Un solo intento, sin reintento (4xx no reintenta) (`api_client.py:115`).
2. `_actualizar_breaker` suma 1 (`:149-150`); `raise_for_status()` lanza `HTTPError`.
3. `es_error_auth` → log `credencial revocada o invalida` (`main.py:217-222`) y el evento va al buffer (`:225`), no se descarta.
4. Al 3.er consecutivo el breaker abre (`api_client.py:151-157`).
5. Con el breaker abierto, `handle_signal` ya no hace HTTP: cada evento va directo al buffer (`main.py:203-207`) y el loop llama `flush_pending` solo cada 300 s (`main.py:292-294`), no cada ciclo.
6. El primer 2xx (por el flush o por cualquier llamada) cierra el breaker (`api_client.py:141-148`). El agente nunca termina ni deja de vigilar localmente.

Otros 4xx (400/413/422, no 408/429): el evento se descarta con warning y no se bufferiza (`main.py:211-216`, `api_client.py:38-48`). 408 y 429 se tratan como transitorios (buffer).

---

## 5. `Enforcer` (`enforcement.py`)

### 5.1 Principio

La API solo manda la **clase** (`accion_id`); el agente elige el objetivo desde su política local: marcadores de proceso y `protected_path` de `AgentConfig` (`enforcement.py:19-32`). `deny` solo actúa dentro de DEMO_ROOT, validado al arrancar (`config.py:224-231`). El match de procesos es por marcador en cmdline, nunca por nombre de intérprete, y excluye el PID propio y procesos de otros usuarios (`process_filter.py:28-42`).

### 5.2 Catálogo (`_apply_accion`, `enforcement.py:150-164`)

| `accion_id` | Qué hace | Dónde |
|---|---|---|
| `alertar` | Nada local (el log del veredicto ya alerta) | `:151-152` |
| `terminar_procesos` | Termina los procesos marcados | `:153-154`, `:270-308` |
| `denegar_carpeta` | `icacls /deny` sobre la carpeta protegida | `:155-156`, `:439-463` |
| `terminar_y_denegar` | Ambas, en ese orden (terminar y luego denegar) | `:157-158` |
| `suspender_proceso` | Pausa (no mata) los procesos marcados; reversible | `:159-160`, `:310-366` |
| `notificar_admin` | Nada local: el mail lo resuelve la API | `:161-162` |
| otro valor | `logger.warning("accion_id desconocida...")` y devuelve `[]` | `:163-164` |

Sin `accion_id` (o `None`): no ejecuta nada; si hay `nivel`, loguea que falta la acción (`:140-148`). No existe mapeo de respaldo por nivel.

### 5.3 Terminar procesos (`:270-308`)

- Recorre `psutil.process_iter()`; para cada proceso que cumple `matches_process_filter` (mismo usuario, no el propio PID, marker en cmdline): `proc.terminate()`, `proc.wait(timeout=3)`, y si expira `proc.kill()` (`:294-298`).
- `NoSuchProcess` (ya no existe) no cuenta como fallo; `AccessDenied`/`OSError` con proceso ya identificado sí (`:262-268`).
- Resultado: `proceso terminado <nombre> (pid=N) - no reversible` (`:300`).

### 5.4 Denegar carpeta (`:439-483`)

Comandos exactos (`icacls` se invoca con `subprocess.run([...], check=True, capture_output=True, text=True, timeout=30)`, `:113-120`, `:76`):

```text
# 1) Backup de ACL, solo si no existe ya (:465-483)
icacls <protected_path> /save <DEMO_ROOT>\acl_backup.txt /T /C
# 2) Denegación al usuario actual (:456)
icacls <protected_path> /deny "<DOMINIO>\<usuario>:(OI)(CI)F" /T /C
```

- El principal sale de `USERDOMAIN` + `getpass.getuser()` (`:100-103`).
- Si el backup falla o queda incompleto (el resumen de icacls reporta archivos fallidos, regex `:109`), se borra el backup y **no se aplica la denegación** (`:451-453`, `:475-481`).
- Idempotente: `_deny_vigente` comprueba con un `scandir` si la denegación sigue activa (`PermissionError` = sí) y no reaplica (`:240-260`).
- Si `icacls /deny` falla, se registra el fallo y se **desiste** hasta reiniciar el agente: un fallo de icacls se repetiría igual en cada evento (`:172-186`).

### 5.5 Suspender (`:310-366`) y reanudar (`:388-437`)

- Mismo filtro de PIDs. Salta los ya `STOPPED`; guarda `{"exe", "suspendido_en"}` en `suspended_procesos.json` y llama `proc.suspend()` (`:333-346`, `:355-364`).
- Si no puede guardar el estado, registra un fallo «SIN registro recuperable… requiere intervencion manual» (`:358-364`).
- Reanudar (`--revert`): busca procesos `STOPPED` cuyo `exe` coincida con lo registrado y hace `proc.resume()`; reescribe el JSON con los pendientes (`:394-437`). No re-verifica el marcador: límite aceptado (`:390-393`).

### 5.6 Reversión de ACL (`revert`, `:188-238`)

```text
# Camino normal: backup existe (:208)
icacls <padre_de_protected_path> /restore <acl_backup.txt> /C
# Respaldo: sin backup o restore fallido (:226)
icacls <protected_path> /remove:d <DOMINIO>\<usuario> /T /C
```

- `/save` guardó nombres relativos al padre, por eso `/restore` recibe el **padre** (`:33-36`, `:206-208`).
- Tras un `/restore` exitoso se borra el backup para que la próxima denegación regrabe la línea de base real (`:216-217`, `:485-502`).
- `/remove:d` quita **todas** las denegaciones del usuario en el árbol, incluso las previas al agente; se loguea el motivo y `RevertOutcome.respaldo_remove_d = True` (`:221-238`, `:87-97`).
- Si `icacls` sale con 0 pero el resumen indica archivos no procesados, cuenta como fallo (`:113-120`, `:211-219`).

### 5.7 Sin privilegios de admin

- No hay ninguna comprobación explícita de elevación en el código (grep de `IsUserAnAdmin|elevad|administrador|privileg` en `agent/*.py` solo da un comentario en `collectors.py:405`): **NO ENCONTRADO** chequeo previo.
- El diseño opera sobre una carpeta propia del usuario y le niega acceso a **sí mismo**; `icacls /deny` sobre una carpeta que el usuario controla no pide elevación, y por eso el propio agente pierde acceso a la carpeta (`collectors.py:163-171`).
- Si `icacls` falla (por permisos u otra causa) el efecto es: `CalledProcessError`/`OSError` → log + `ultimos_fallos` + desistimiento (`enforcement.py:455-459`, `:178-186`). La confirmación sale `fallido` (o `parcial` si algo sí se aplicó) (`main.py:166-172`).
- Terminar o suspender procesos de **otro** usuario no se intenta (filtro por usuario); un `AccessDenied` sobre uno propio queda como fallo (`enforcement.py:301-303`).

### 5.8 Confirmación a la API

- `ACCIONES_CONFIRMABLES` = `terminar_procesos`, `denegar_carpeta`, `terminar_y_denegar`, `suspender_proceso` (`main.py:71-76`). `alertar` y `notificar_admin` no se confirman.
- Después de aplicar, `_confirmar_accion` manda `POST /usuarios/{uid}/confirmar-accion` con `{accion_id, estado, detalle[], timestamp UTC}` (`main.py:175-193`, `api_client.py:176`). Nunca en dry-run (`main.py:246`).
- `estado` (`main.py:166-172`): `ejecutado` (hubo acciones, sin fallos), `sin_cambios` (nada que hacer), `fallido` (fallos y nada aplicado), `parcial` (ambas cosas).
- Si la confirmación falla, solo se loguea; **no hay reintento ni buffer** para confirmaciones (`main.py:184-192`).

---

## 6. Qué datos NO recolecta

El agente reporta **metadatos de comportamiento**, no contenido.

| Dato | ¿Se recolecta? | Evidencia |
|---|---|---|
| Contenido de archivos | No. Solo nombre, tamaño y mtime | `collectors.py:144-152`; las lecturas ni siquiera generan señal (`:33-34`) |
| Nombres de archivo | Sí, solo el nombre base, primer nivel | `collectors.py:187` (`{"file": name}`) |
| Pantallas / capturas | No: NO ENCONTRADO | grep `screenshot|clipboard|keylog|read_bytes` en `agent/*.py` = 0 |
| Pulsaciones de teclado | No: NO ENCONTRADO | ídem; no hay hooks de teclado |
| Portapapeles | No: NO ENCONTRADO | ídem |
| Línea de comandos de procesos | Se lee **solo** para comparar contra marcadores; no viaja | `process_filter.py:40-41`; `params` solo lleva `process` (`collectors.py:289`) |
| Procesos | Solo el nombre del ejecutable | `collectors.py:277`, `:289` |
| Red | IP remota, puerto, PID; nunca tráfico ni payload | `collectors.py:444`, `:461` |
| Geografía | País **declarado** por config/override, no geolocalizado | `collectors.py:543-554` |
| `role` | Siempre `None` desde el agente | `collectors.py:496` |

Archivos que el agente lee/escribe en el host: overrides de demo `country_override.txt` e `islocalip_override.txt` (solo lectura, `collectors.py:548`, `:618`), `acl_backup.txt`, `suspended_procesos.json` y `event_buffer.jsonl` bajo DEMO_ROOT (`config.py:45-49`).

---

## 7. Verificación contra E90

El documento E90 **no está en el repo** (búsqueda de `E90` en `docs/`, `informes_codigo_e75/`, `Estudio/` y `*.md` de la raíz: sin coincidencia). Se verifica cada cifra contra el código.

| Cifra E90 | Veredicto | Valor real y ruta |
|---|---|---|
| Buffer: vigencia 3 h | **Coincide** | `DEFAULT_BUFFER_TTL_HOURS = 3.0` (`config.py:134`); se aplica al reenviar (`event_buffer.py:98-105`) |
| Buffer: tope 20.000 eventos | **Coincide** | `DEFAULT_BUFFER_MAX_EVENTS = 20000` (`config.py:139`); descarta los más antiguos (`event_buffer.py:32-39`) |
| Buffer: reenvío del más viejo al más nuevo | **Coincide** | Orden por `buffered_at` (`event_buffer.py:62`), corta al primer fallo (`:91-129`) |
| Fallas transitorias: hasta 2 reintentos con espera creciente | **Coincide** | `connect_retry_attempts = 2` (`api_client.py:76`), backoff `0,25·2^(n-1)` + jitter ≤ 0,05 s (`:121-124`): ≈0,25 s y ≈0,5 s. Reintenta conexión, timeout y 5xx (`:110-117`) |
| Breaker: abre tras 3 rechazos de autenticación consecutivos | **Coincide** | `DEFAULT_BREAKER_THRESHOLD = 3` (`config.py:147`); abre en `api_client.py:151-152`. Cuenta 401 **y** 403; solo un 2xx resetea el contador (`:141-148`) |
| Breaker: reintento cada 5 minutos | **Coincide** | `DEFAULT_BREAKER_POLL_INTERVAL_SEC = 300.0` (`config.py:152`); uso en `main.py:292-294` |
| Captura por sondeo de 1 s | **Coincide, con matiz** | `DEFAULT_POLL_INTERVAL_SEC = 1.0` (`config.py:121`) es la pausa tras cada ciclo (`main.py:304`), no un período exacto; configurable con `--poll-interval` |
| Archivos: solo primer nivel | **Coincide** | `os.scandir` + `entry.is_file()`, sin recursión (`collectors.py:144-146`) |
| Red: por defecto solo procesos marcados, con opción para todos | **Coincide** | `DEFAULT_NETWORK_SCOPE = marked` (`config.py:159`), `--network-scope all` (`main.py:107`). Matiz: «marcado» = cmdline que contiene `demo_exfil` (`config.py:56`, `process_filter.py:40-41`) |
| Dependencias: solo psutil, requests y python-dotenv | **Coincide** | `agent/requirements.txt:1-3` (`requests>=2.32`, `psutil>=7.0`, `python-dotenv>=1.0`); el resto de imports del agente es biblioteca estándar. Los tests usan pytest, que no está en ese archivo |
| Agrupar navegadores reduce ~80 % los eventos de procesos | **Difiere** | El 80 % es solo sobre la clase navegador (10 → 2 eventos). La reducción **global** medida fue **16,3 %** (49 → 41 eventos), y 40 % si se descuenta la contaminación de la sesión de medición (20 → 12). Una sola máquina, una sola corrida de 420 s (`docs/general/fix_ruido_navegador_coalescencia_20260910.md:222-250`) |

Recomendación de redacción para E90: «reduce ~80 % los eventos de procesos de navegador (10 → 2 en una medición de 7 min); el total de eventos de procesos bajó 16 % en esa misma corrida».

---

## 8. Diagramas

### 8.1 Clases

```mermaid
classDiagram
    class AgentConfig {
        <<frozen dataclass>>
        uid
        agent_id
        api_url
        api_key
        watch_dirs
        protected_path
        process_markers
        app_markers
        network_scope
        poll_interval_sec
        buffer_ttl_hours
        buffer_max_events
        breaker_threshold
        dry_run_enforcement
        validate()
        validate_scope()
        validate_api()
    }
    class Signal {
        <<frozen dataclass>>
        event_type
        params
        dedup_key
    }
    class Debouncer {
        allow(signal) bool
    }
    class FileSystemCollector {
        poll() list~Signal~
    }
    class ProcessCollector {
        poll(procesos) list~Signal~
    }
    class AppAccessCollector {
        poll(procesos) list~Signal~
    }
    class NetworkCollector {
        poll(procesos) list~Signal~
    }
    class EventFactory {
        build(signal) dict
    }
    class ScoringClient {
        breaker_open
        post_event(event) dict
        confirmar_accion(...) dict
        reset_uid(uid) dict
        _request()
        _actualizar_breaker()
    }
    class EventBuffer {
        <<funciones>>
        append_event(path, event, max)
        flush_pending(path, client, ttl)
    }
    class Enforcer {
        dry_run
        ultimos_fallos
        apply(nivel, accion_id) list
        revert() RevertOutcome
        resume_suspended_processes() RevertOutcome
    }
    class EnforcementPolicy {
        <<frozen dataclass>>
        process_markers
        protected_path
        acl_backup_path
        suspended_state_path
    }
    class RevertOutcome {
        actions
        ok
        respaldo_remove_d
        detalle
    }
    class ProcessFilter {
        <<funcion>>
        matches_process_filter()
    }

    AgentConfig ..> EnforcementPolicy : build_enforcer
    Enforcer --> EnforcementPolicy
    Enforcer ..> RevertOutcome
    Enforcer ..> ProcessFilter
    NetworkCollector ..> ProcessFilter
    FileSystemCollector ..> Signal
    ProcessCollector ..> Signal
    AppAccessCollector ..> Signal
    NetworkCollector ..> Signal
    Debouncer ..> Signal
    EventFactory ..> Signal
    EventBuffer ..> ScoringClient
    main --> AgentConfig
    main --> Debouncer
    main --> EventFactory
    main --> ScoringClient
    main --> Enforcer
    main --> EventBuffer
```

### 8.2 Secuencia de un evento con `terminar_y_denegar`

```mermaid
sequenceDiagram
    autonumber
    participant Host as Host (Windows)
    participant Col as Colector
    participant Deb as Debouncer
    participant Main as main.handle_signal
    participant Fac as EventFactory
    participant Cli as ScoringClient
    participant API as API (PDP)
    participant Enf as Enforcer
    participant Ica as icacls

    Host->>Col: cambio observado (poll cada ~1 s)
    Col-->>Main: Signal(event_type, params, dedup_key)
    Main->>Deb: allow(signal)
    Deb-->>Main: True (fuera de ventana 2 s y bajo 180/min)
    Main->>Fac: build(signal)
    Fac-->>Main: evento (uid, type, params+agent_id, countryCode, isLocalIP)
    Main->>Cli: post_event(evento)
    Cli->>API: POST /eventos (X-API-Key)
    API-->>Cli: 200 {nivel_sugerido: critico, accion_id: terminar_y_denegar}
    Cli-->>Main: veredicto
    Main->>Enf: apply(nivel, "terminar_y_denegar")
    Enf->>Host: terminate() + wait(3 s) [+ kill] a procesos marcados
    Enf->>Ica: icacls protegida /save acl_backup.txt /T /C
    Ica-->>Enf: OK (0 archivos fallidos)
    Enf->>Ica: icacls protegida /deny "DOM\usuario:(OI)(CI)F" /T /C
    Ica-->>Enf: OK
    Enf-->>Main: acciones [proceso terminado ..., acceso denegado ...]
    Main->>Cli: confirmar_accion(uid, accion_id, estado, detalle, timestamp)
    Cli->>API: POST /usuarios/{uid}/confirmar-accion
    API-->>Cli: 200
```

Rutas: `handle_signal` `main.py:195-248`; `apply` `enforcement.py:140-158`; `_do_terminate` `:166`; `_do_deny` `:172-186`; `_backup_acl` `:465`; `_deny_path` `:439-463`; confirmación `main.py:175-193`.

---

## 9. Ocho preguntas probables del jurado

**1. ¿Por qué sondeo y no eventos del sistema operativo (ETW, `ReadDirectoryChangesW`)?**
Simplicidad y cero dependencias nativas: solo `psutil` y la biblioteca estándar. Es una decisión de alcance explícita: un agente productivo usaría notificaciones del SO (`collectors.py:27-31`). Costo asumido: se pierden operaciones que ocurren y se deshacen entre dos polls, y las lecturas de archivo no generan señal (`collectors.py:33-34`). Por eso `--poll-interval` debe ser menor que la pausa entre operaciones de la demo (`config.py:119-121`).

**2. ¿Qué pasa si la API se cae o le revocan la key al agente? ¿Pierde eventos?**
No los pierde mientras el disco ande: tras 3 intentos con backoff (≈0,25 s y ≈0,5 s) el evento va a `event_buffer.jsonl`, con TTL de 3 h y tope de 20.000 (`api_client.py:106-124`, `event_buffer.py:24-48`). Se reenvía del más viejo al más nuevo al volver la API. Si es una key revocada (3 × 401/403), abre el circuit breaker: deja de pegarle a la API cada segundo y sondea cada 5 min (`api_client.py:149-157`, `main.py:292-294`). Límite honesto: pasadas 3 h los eventos se descartan con log, y un 4xx definitivo (400/413/422) se descarta sin reintentar (`main.py:211-216`).

**3. ¿Puede el agente borrar o bloquear cualquier carpeta del sistema?**
No. `protected_path` y cada `watch_dir` deben resolver dentro de `DEMO_ROOT` (`C:/PFI_DEMO` por defecto) y se valida al arrancar y en `--revert` (`config.py:224-231`, `:267-273`). La API tampoco elige la carpeta: solo manda `accion_id`; el objetivo viene de la política local (`enforcement.py:19-32`). `AGENT_DEMO_ROOT` puede moverlo pero exige ruta absoluta y deja un warning (`config.py:25-41`).

**4. Si alguien suplanta a la API, ¿puede hacer que el agente ejecute cosas arbitrarias?**
Solo dentro del catálogo cerrado de 6 acciones y sobre el objetivo fijado localmente; un `accion_id` desconocido no ejecuta nada (`enforcement.py:150-164`). Fuera de loopback el agente exige `https://` y verifica el certificado con el default de `requests` (`api_client.py:58-66`). Límite honesto: no hay mTLS ni firma de la respuesta del PDP (`main.py:25-26`); el peor caso de un impostor con certificado válido sigue acotado a terminar procesos marcados y denegar la carpeta de demo.

**5. ¿Qué datos del usuario recolecta el agente? ¿Es vigilancia invasiva?**
Metadatos de comportamiento: nombre de archivo, nombre de proceso, IP y puerto remotos, país declarado. No lee contenido de archivos, ni pantalla, ni teclado, ni portapapeles (grep sin resultados en `agent/*.py`); la cmdline se usa solo para comparar contra marcadores y no viaja (`process_filter.py:40-41`). Aun así el `uid` se guarda sin anonimizar en la API, una decisión consciente del proyecto (ver `CLAUDE.md`, RF-19).

**6. ¿Cómo se revierte el bloqueo y qué pasa si la reversión falla?**
`python -m agent.main --revert`: `icacls <padre> /restore acl_backup.txt /C` devuelve la ACL previa exacta (`enforcement.py:206-218`). Si no hay backup o el restore falla, usa `icacls <carpeta> /remove:d <usuario> /T /C`, que quita **todas** las denegaciones del usuario (también las previas al agente); queda logueado y marcado en `RevertOutcome` (`:221-238`). Los procesos terminados **no** se pueden revertir; el agente lo avisa (`main.py:340-341`). Los suspendidos sí se reanudan (`enforcement.py:388-437`).

**7. ¿Por qué un archivo creado se manda como `file_created` pero una conexión de red como `public_share_accessed`?**
Los modelos se entrenaron con CLUE-LDS (44 tipos de colaboración de archivos). Un tipo fuera de vocabulario se descarta de la secuencia LSTM, así que cada señal del host se traduce al tipo más cercano (`collectors.py:3-18`). No existe un tipo de «conexión de red»; `public_share_accessed` es la aproximación semántica más cercana y está documentada como la menos fiel de las nueve (`collectors.py:20-25`). Es una brecha de dominio conocida: ninguna métrica del benchmark se transfiere sin más al agente (`CLAUDE.md`).

**8. El usuario es administrador de su máquina: ¿no puede simplemente matar el agente?**
Sí. El propio código lo declara fuera de alcance: «hardening anti-tamper: el usuario puede terminar el agente» (`main.py:28`); tampoco corre como servicio, solo como tarea programada (`main.py:23-24`). El agente no tiene heartbeat; la API lo mitiga solo parcialmente marcando «sin reportar» tras 900 s sin eventos, sin distinguir agente caído de usuario inactivo (`CLAUDE.md`, sección «Sin reportar»). Un cierre por `taskkill`/SIGTERM además ni siquiera envía `logout_occured` (solo Ctrl+C, `main.py:305-308`).

---

## Discrepancias y notas

- **Cifra de navegadores**: ~80 % es solo la clase navegador; el global medido fue 16,3 % (ver §7).
- **E90 no está en el repo**: la verificación se hizo contra las cifras provistas.
- **Índice**: `00_indice.md` reservaba 02 para la API y 03 para el agente; se invirtió para respetar el nombre pedido (`02_agente_pep.md`).
- **Referencia vieja en un docstring**: `collectors.py:219` cita `AppAccessCollector` en «agent/collectors.py:255-296», pero hoy está en `:333-387`.
- **Sin manejo de SIGTERM**: solo Ctrl+C envía `logout_occured` (§1.3).
- **Sin chequeo de admin**: NO ENCONTRADO; el comportamiento sin privilegios es el descrito en §5.7.
- **Confirmaciones sin reintento**: una confirmación fallida solo se loguea (`main.py:184-192`).
- `reset_uid` existe en `ScoringClient` pero ningún camino del agente lo llama.
