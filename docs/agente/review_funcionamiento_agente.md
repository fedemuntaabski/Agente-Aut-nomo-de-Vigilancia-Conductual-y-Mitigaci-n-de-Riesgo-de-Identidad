# Auditoría técnica independiente — `agent/` (estado actual del código)

Relevamiento propio, hecho leyendo `agent/*.py` línea por línea (no una paráfrasis de
`arquitectura_agent.md`). Cada afirmación cita `archivo:línea`. Donde no se pudo verificar
sin correr en Windows con privilegios, se marca explícitamente como **no verificado en
este entorno**.

Alcance leído en su totalidad: `agent/__init__.py` (2 líneas), `agent/config.py` (135),
`agent/collectors.py` (450), `agent/api_client.py` (46), `agent/enforcement.py` (283),
`agent/main.py` (216), `agent/requirements.txt` (2). No existe `agent/tests/` ni ningún
`tests/` en el repo que ejercite este módulo — confirmado por búsqueda en todo el
repositorio; el único test automatizado del proyecto (`scripts/run_regression_test.py`)
compara scoring offline vs. online, no toca `agent/`. **`agent/` no tiene cobertura de
tests.**

## 1. Propósito y responsabilidad

Confirmado contra el código, no contra el doc viejo:

- Es el Policy Enforcement Point: recolecta señales del host, las manda a la API, ejecuta
  localmente el veredicto (`agent/main.py:1-5`).
- **No calcula riesgo**: `handle_signal` sólo lee `nivel_sugerido`/`accion_id`/
  `risk_score_hibrido`/`cobertura` de la respuesta HTTP, nunca los deriva (`main.py:135-139`).
- **No elige el objetivo concreto más allá de su propia allowlist local**: la API decide la
  *clase* de acción (`accion_id`); qué proceso matar o qué carpeta denegar sale siempre de
  `EnforcementPolicy` construida localmente desde `AgentConfig` (`enforcement.py:19-23`,
  `enforcement.py:68-71`).
- **No persiste eventos**: no hay ninguna escritura a disco/DB de los eventos enviados; el
  único estado en disco relacionado es `country_override.txt` (simulación de país, no un
  evento) y `acl_backup.txt` (backup de ACL, no un evento).
- **No expone API propia**: `agent/` no define ningún servidor HTTP; sólo hace de cliente
  (`agent/api_client.py`).
- **Falla abierto, no cerrado**: si la API no responde, `handle_signal` loguea el error y
  retorna sin aplicar ninguna acción (`main.py:130-133`) — una caída sostenida de la API
  significa cero enforcement, no un "deny-by-default".

## 2. Inventario de archivos

| Archivo | Líneas | Qué hace |
|---|---|---|
| `agent/__init__.py` | 2 | Sólo docstring de módulo, sin exports (`__init__.py:1`) |
| `agent/config.py` | 135 | `AgentConfig` (dataclass frozen) + `validate()` + defaults/constantes (`DEMO_ROOT`, allowlists) |
| `agent/collectors.py` | 450 | 4 colectores (`FileSystemCollector`, `ProcessCollector`, `AppAccessCollector`, `NetworkCollector`), `Debouncer`, `EventFactory`, simulación de hora/país |
| `agent/api_client.py` | 46 | `ScoringClient`: `POST /eventos` y `POST /usuarios/{uid}/reset` |
| `agent/enforcement.py` | 283 | `Enforcer`/`EnforcementPolicy`: terminar procesos, denegar/revertir ACL vía `icacls` |
| `agent/main.py` | 216 | CLI, loop principal, `--revert`, logging |
| `agent/requirements.txt` | 2 | `requests>=2.32`, `psutil>=7.0` — sin pins superiores, sin deps de test |

## 3. Flujo de ejecución completo

### Modo normal (`python -m agent.main`)

1. `main()` parsea args (`build_parser()`, `main.py:56-94`), configura logging
   (`_configure_logging`, `main.py:184-192`: siempre `StreamHandler`, más
   `RotatingFileHandler` de 5×1MB si se pasa `--log-file`/`AGENT_LOG_FILE`), construye
   `AgentConfig` vía `config_from_args()` (`main.py:97-113`).
2. Como `--revert` no está seteado, entra a `run(cfg)` dentro de `try/except ValueError`
   (`main.py:208-212`) — esa excepción sólo puede venir de `cfg.validate()`.
3. `run()` (`main.py:147-181`):
   - `cfg.validate()` (línea 148) — única llamada de validación en todo el runtime.
   - Construye `sources`: un `FileSystemCollector` por `watch_dir`, un `ProcessCollector()`,
     un `AppAccessCollector(cfg.app_markers)`, un `NetworkCollector(cfg.process_markers,
     scope=cfg.network_scope)` (líneas 149-154).
   - Construye `Debouncer(cfg.debounce_sec, cfg.max_events_per_minute)` (línea 155) — este
     es el punto donde el `debounce_sec` sin flag de CLI (ver §7) entra en juego.
   - Construye `EventFactory` con `country_provider`/`time_provider` (líneas 156-158) y el
     `Enforcer` vía `build_enforcer(cfg)` (línea 159, ver `main.py:116-122`).
   - Envía un evento sintético de arranque (`SESSION_STARTED`/`login_successful`,
     `dedup_key="session:start"`) antes del loop (líneas 169-170).
   - **Loop principal** (líneas 171-176): `while True`, secuencial: por cada `source`, por
     cada señal de `source.poll()`, si `debouncer.allow(signal)` entonces
     `handle_signal(...)`; al final de cada vuelta, `time.sleep(cfg.poll_interval_sec)`.
     Un solo hilo — una llamada HTTP lenta (hasta 30s, ver §5) bloquea la detección de
     todas las demás señales hasta que vuelve.
   - Sólo `KeyboardInterrupt` se atrapa (líneas 177-180): loguea y manda un evento de cierre
     sintético (`SESSION_ENDED`/`logout_occured`) antes de retornar 0. No hay manejador de
     señales del SO (`signal.signal(SIGTERM,...)` no existe en el módulo) — un
     `taskkill`/paro de servicio no dispara el evento de cierre ni ninguna limpieza.

`handle_signal()` (`main.py:125-144`): construye el evento (`factory.build(signal)`), hace
`client.post_event(event)` dentro de `try/except requests.RequestException` (líneas
129-133) — este except cubre conexión caída, timeout, y también 4xx/5xx porque
`post_event` llama `raise_for_status()` (`api_client.py:39`) y `HTTPError` es subclase de
`RequestException`. Si falla: loguea y **retorna sin hacer nada más para esa señal** — no
hay reintento, cola, ni backoff (explícitamente fuera de alcance, `main.py:20`). Si la
llamada tiene éxito: lee `nivel_sugerido`/`accion_id` (líneas 135-136), loguea un resumen
con `risk_score_hibrido`/`cobertura` (líneas 137-139), y si `nivel` o `accion_id` vienen,
llama `enforcer.apply(nivel, accion_id)` y loguea cada acción resultante en `WARNING`
(líneas 141-144). Si la respuesta no trae ninguno de los dos campos, no hace nada
(fail-safe).

### `--dry-run-enforcement`

No cambia el flujo de `main()`/`run()` — sólo pasa `dry_run=True` al `Enforcer`
(`build_enforcer`, `main.py:116-122`, seteado desde `cfg.dry_run_enforcement`). Todo el
resto (colectores, envío de eventos, recepción de veredicto) corre igual; lo único que
cambia es que `_do_terminate`/`_deny_path`/`revert()` loguean "[dry-run] ..." y devuelven
strings marcados en vez de tocar procesos/ACL reales (`enforcement.py:208-211, 234-237,
151-155`).

### `--revert`

Rama separada en `main()` (`main.py:200-206`), **antes** de cualquier llamada a
`cfg.validate()` — el revert corre con la config sin validar:

1. `build_enforcer(cfg).revert()` — dentro de `Enforcer.revert()` (`enforcement.py:147-167`):
   si `protected_path` no existe, retorna `[]` sin error (línea 148-149); si no,
   corre `icacls {path} /remove:d {principal} /T /C` (línea 157); si `icacls` falla
   (`CalledProcessError`/`TimeoutExpired`/`OSError`, línea 158), loguea error y retorna
   `[]`; si tiene éxito, descarta el backup de ACL (`_descartar_backup_acl`, línea 165-166).
2. `cfg.country_override_file.unlink(missing_ok=True)` (línea 202) — se ejecuta
   **siempre**, exista o no el archivo, y siempre agrega el mensaje "pais simulado
   limpiado" al log (línea 203), incluso si no había nada que limpiar.
3. Retorna 0 **incondicionalmente** (línea 206) — si el `icacls /remove:d` interno falló,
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
| arranque/parada del agente | `login_successful`/`logout_occured` | evento sintético en `main.py:169-170,179-180` |

Las **lecturas** de archivo no generan señal (Windows no las notifica sin filter driver,
`collectors.py:33-34`). Los tres colectores de sondeo (no `ProcessCollector` que no
declara esto explícitamente pero también sondea) comparan snapshots consecutivos, no usan
notificaciones del SO (`collectors.py:27-31`).

- **`FileSystemCollector`** (`collectors.py:109-188`): snapshot inicial sin guarda en el
  constructor (`__init__`, línea 120 → `_snapshot()` línea 122, que hace `os.scandir`
  directo sin try/except alrededor del propio `scandir`; sólo el `entry.stat()`
  por-archivo está protegido con `except OSError`, líneas 127-131). Si el directorio no
  existe al construir el colector, esto levanta sin atrapar — aunque en la práctica
  `cfg.validate()` ya debería garantizar que el directorio existe antes de que
  `run()` construya el colector (`main.py:150` corre después de `cfg.validate()` en
  línea 148). `poll()` (líneas 143-172) atrapa `PermissionError` específicamente (línea
  146, comentado como el estado esperado tras el propio enforcement del agente — deniega
  al mismo principal que lo corre) y `OSError` más genérico (línea 153), ambos retornan
  `[]`; usa `_reportar_inaccesible` para loguear la pérdida de acceso una sola vez, no en
  cada ciclo (líneas 135-141, 157-159). Infiere renombres emparejando altas/bajas del
  mismo tamaño en el mismo ciclo (`_pair_renames`, líneas 174-188); sin match de tamaño,
  se reporta como alta+baja separadas.
- **`ProcessCollector`** (`collectors.py:191-218`): snapshot vía
  `psutil.process_iter(["pid","name"])`, `except psutil.Error` por proceso (línea 203).
  A diferencia de `FileSystemCollector`, **`poll()` no tiene guarda propia** (líneas
  207-218) — sólo `_snapshot()` está protegido.
- **`AppAccessCollector`** (`collectors.py:225-275`): vigila una allowlist separada
  (`app_markers`, default 11 ejecutables en `config.py:27-32`: `7z.exe`, `winrar.exe`,
  `peazip.exe`, `dropbox.exe`, `onedrive.exe`, `googledrivesync.exe`, `megasync.exe`,
  `filezilla.exe`, `winscp.exe`, `psftp.exe`, `outlook.exe`, `thunderbird.exe`),
  explícitamente distinta de `process_markers` (que identifica al proceso de demo a
  terminar). Reusa `PROCESS_STARTED`/`PROCESS_ENDED` porque no hay tipo CLUE-LDS dedicado
  (líneas 231-234) y agrega `"categoria":"app_vigilada"`. **Doble conteo documentado**: si
  un ejecutable está en ambas listas, `ProcessCollector` y `AppAccessCollector` emiten dos
  eventos (`dedup_key` distinto: `app_access:start:{pid}` vs. `start:{pid}`) para una sola
  apertura real de proceso — aceptado como límite conocido en el propio docstring (líneas
  236-241; el comentario cita `docs/arquitectura/arquitectura_agent.md`, ruta que quedó
  desactualizada por la reorganización de este mismo trabajo, ver §11). No cubre
  autenticación contra otros hosts/recursos (Security Event Log, IAM) — fuera de alcance
  (líneas 242-246).
- **`NetworkCollector`** (`collectors.py:278-350`): dos modos —
  `NETWORK_SCOPE_MARKED` (default, `config.py:50`): sólo mira conexiones de procesos que
  matchean `process_markers` en su cmdline (líneas 279-286, 315-320) — **no es un sensor
  de red independiente**, depende de que la señal de proceso ya haya marcado sospechoso
  (documentado en el propio docstring, líneas 281-286). `NETWORK_SCOPE_ALL`: todas las
  conexiones del usuario actual (líneas 287-296), requiere privilegios elevados para ver
  procesos de otros dueños en Windows — cubierto por el `except AccessDenied` ya existente
  (líneas 289-296, 332). En ambos modos excluye el PID propio (línea 310) y otros usuarios
  (líneas 312-313). `_snapshot()` atrapa `psutil.NoSuchProcess`/`AccessDenied` por proceso
  (línea 332); `poll()` atrapa `psutil.Error` a nivel superior y retorna `[]` en fallo
  total (líneas 338-341).

## 5. Contrato con la API

`ScoringClient` (`api_client.py:13-46`): `POST /eventos` (única llamada usada en el loop
principal, vía `handle_signal`) y `POST /usuarios/{uid}/reset` (**definida pero nunca
llamada desde `agent/`** — dead code desde la perspectiva de este módulo, presumiblemente
usada por `scripts/simulator.py` u otra herramienta, no verificado acá por estar fuera de
alcance). Headers: `X-API-Key` sólo si `api_key` es verdadero (`__post_init__`, líneas
22-25) — sin esa key, sin autenticación en absoluto (fail-open, coherente con lo
documentado en `CLAUDE.md`). Timeout 30s por request (`timeout_sec: float = 30.0`, línea
19). Payload exacto (`EventFactory.build`, `collectors.py:367-378`):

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
`docs/general/fix_isLocalIP_y_versionado_politicas_20260803.md`): se calcula por
detección real de rangos RFC1918 sobre las interfaces de red (`detect_real_is_local_ip`,
`collectors.py:464`), con override de demo opcional vía archivo
(`resolve_is_local_ip`/`is_local_ip_provider`, `collectors.py:488,507`) — mismo patrón que
`resolve_country`. Comentario explícito en el código (línea 356): el motor sólo consume
`uid`, `uidType`, `time`, `type` y `location.countryCode`; el resto (`id`, `params`,
`role`, `isLocalIP`) se completa para cumplir el contrato Pydantic de `EventoIn`, pero eso
ya no implica que `isLocalIP` sea un valor sin sentido — ahora refleja una detección real,
solo que el scoring no lo consume (verificado por grep antes y después del fix, sin
consumidores en `api/app/scoring/`). De la respuesta se leen `nivel_sugerido`, `accion_id`, y (sólo para logging, no para
decisión) `risk_score_hibrido`/`cobertura` (`main.py:135-139`); cualquier otro campo de la
respuesta se ignora.

Error de red/HTTP: `except requests.RequestException` (`main.py:131`) cubre conexión
caída, timeout y 4xx/5xx (`raise_for_status()` en `api_client.py:39` levanta `HTTPError`,
subclase de `RequestException`) de forma uniforme — el agente no distingue "API caída" de
"API rechazó el evento con 4xx"; en ambos casos, el evento se descarta sin reintento.

## 6. Contrato con el filesystem

| Ruta | Uso |
|---|---|
| `DEMO_ROOT = C:/PFI_DEMO` (`config.py:15`) | raíz de blast-radius; todo enforcement de carpeta debe resolver dentro de acá |
| `protected_path` (default `DEMO_ROOT/confidencial`, `config.py:16-17`) | carpeta sobre la que actúa `denegar_carpeta`; leída/escrita por `icacls` |
| `watch_dirs` (default: la misma carpeta) | leída por `FileSystemCollector` en cada ciclo |
| `acl_backup_path` (default `DEMO_ROOT/acl_backup.txt`, `config.py:18`) | escrita por `icacls /save` antes del primer deny (`enforcement.py:253-264`), leída implícitamente por su sola existencia, borrada tras un revert exitoso (`enforcement.py:266-283`) |
| `country_override_file` (default `DEMO_ROOT/country_override.txt`, `config.py:37`) | leída en cada ciclo por `resolve_country` (`collectors.py:415-426`); borrada incondicionalmente por `--revert` (`main.py:202`) |
| `--log-file`/`AGENT_LOG_FILE` | escrita con rotación 5×1MB si se configura (`main.py:190-191`) |

## 7. Superficie de configuración — CLI, env, y campos sin flag

### Flags de CLI (`build_parser()`, `main.py:56-94`)

| Flag | Default | Origen del default |
|---|---|---|
| `--uid` | `AgentConfig().uid` | `platform.node()-getpass.getuser()` (`config.py:53-54,69`) |
| `--country` | `"AR"` | `config.py:21,70` |
| `--api-url` | `"http://localhost:8001"` | `config.py:20,71` |
| `--api-key` | `env SCORING_ADMIN_KEY` | `config.py:72` |
| `--watch-dir` (repetible) | `AGENT_WATCH_DIRS` (pathsep) o carpeta única | `config.py:57-64,74` |
| `--protected-path` | `DEMO_ROOT/confidencial` | `config.py:17,75` |
| `--process-marker` (repetible) | `("demo_exfil",)` | `config.py:22,77` |
| `--app-marker` (repetible) | 11 ejecutables | `config.py:27-32,78` |
| `--network-scope` (`marked`/`all`) | `"marked"` | `config.py:50,84` |
| `--max-events-per-minute` | `40` | `config.py:43,83` |
| `--poll-interval` | `1.0` | `config.py:41,81` |
| `--hora-simulada` | `None` | `config.py:87` |
| `--dry-run-enforcement` | `False` | `config.py:85` |
| `--revert` | (sin default, store_true) | — |
| `--log-file` | `env AGENT_LOG_FILE` | `main.py:91-93` |

### Campos de `AgentConfig` SIN flag de CLI

| Campo | Default | Cómo se alcanza |
|---|---|---|
| `acl_backup_path` | `DEMO_ROOT/acl_backup.txt` | sólo construyendo `AgentConfig(...)` a mano |
| `debounce_sec` | `2.0` | ídem |
| `country_override_file` | `DEMO_ROOT/country_override.txt` | ídem |
| `auto_create_dirs` | `False` | sólo vía `env AGENT_AUTO_CREATE_DEMO_DIR=1` |

`config_from_args()` (`main.py:97-113`) construye `AgentConfig` explícitamente sin pasar
estos 4 campos — aunque el dataclass los acepta como argumentos del constructor,
**cualquier invocación por CLI los deja siempre en su default compilado**. En particular
`debounce_sec` es una perilla de comportamiento no trivial (ventana de dedup del
`Debouncer`, consumida en `main.py:155`) que hoy sólo se puede tocar editando
`config.py` o instanciando `AgentConfig` desde código.

## 8. Configuración en caliente vs. que requiere reinicio

- **En caliente (vive del lado de la API/Redis)**: el mapeo `nivel_sugerido`→`accion_id`
  — el agente no lo conoce, sólo ejecuta el `accion_id` que la respuesta trae en cada
  request (`main.py:135-136`, `enforcement.py:101-110`); cambiarlo desde el dashboard
  (`PUT /config/*`) cambia el comportamiento del agente en el próximo evento, sin
  reiniciarlo (confirmado por el propio docstring de `main.py:7-10`).
- **Requiere reiniciar el agente**: todo lo que vive en `AgentConfig`, fijado una sola vez
  al arrancar el proceso (`config_from_args()` en `main.py:198`, nunca releído durante el
  loop) — `uid`, `watch_dirs`, `protected_path`, `process_markers`, `app_markers`,
  `network_scope`, `poll_interval_sec`, `debounce_sec`, `max_events_per_minute`,
  `dry_run_enforcement`, `hora_simulada`, `api_url`, `api_key`.

## 9. Manejo de errores y modos degradados

| Falla | Dónde | Qué hace el agente |
|---|---|---|
| API caída / timeout / 4xx / 5xx | `main.py:131` `except requests.RequestException` | loguea error, descarta el evento, **sin reintento/backoff/cola** |
| Carpeta vigilada sin acceso (post-enforcement) | `collectors.py:146` `except PermissionError` | loguea una vez (no por ciclo), retorna `[]`, sigue sondeando |
| Carpeta vigilada inaccesible por otra razón | `collectors.py:153` `except OSError` | ídem, loguea una vez |
| Proceso desaparece durante snapshot | `collectors.py:203,260` `except psutil.Error` | se salta esa entrada, sin abortar el snapshot |
| Proceso desaparece durante barrido de terminación | `enforcement.py:220-223` `except (psutil.NoSuchProcess, psutil.AccessDenied)` / `except psutil.Error` | loguea a debug/error, sigue con el resto del barrido |
| `icacls /deny` falla | `enforcement.py:245` | loguea error, **no reintenta**; `_deny_abandonado=True` hasta reiniciar el agente (`enforcement.py:142-145`) |
| `icacls /save` (backup) falla | `enforcement.py:260` | loguea error; **la denegación NO se aplica** si no hay backup (`enforcement.py:239-241`) |
| `icacls /remove:d` (revert) falla | `enforcement.py:158` | loguea error, retorna `[]`; `main()` retorna 0 igual (ver §3) |
| Archivo de país override desaparece | `collectors.py:421` `except FileNotFoundError` | usa el país configurado, sin loguear como error |
| Archivo de país override ilegible por otra razón | `collectors.py:423` `except OSError` | loguea error, usa el país configurado |
| `Ctrl+C` | `main.py:177` `except KeyboardInterrupt` | envía evento de cierre sintético, retorna 0 |
| Config inválida (`uid` vacío, hora fuera de rango, `network_scope` inválido, `protected_path` fuera de `DEMO_ROOT`, carpetas inexistentes) | `main.py:210` `except ValueError` | loguea, retorna 1 — **sólo en el modo normal**, `--revert` no pasa por `cfg.validate()` |

**Cero `except Exception` y cero `except:` desnudo en todo `agent/`** — cada catch está
tipado a la excepción concreta que la llamada puede levantar (verificado por lectura
completa de los 5 módulos; lista arriba no repite los ~21 catches uno por uno pero cubre
cada categoría de falla).

## 10. Inconsistencias y comportamiento sorprendente encontrado leyendo el código

1. **`--revert` siempre retorna código de salida 0**, incluso si `icacls /remove:d` falló
   internamente (`main.py:206`, `enforcement.py:158-161`). Un script que dependa del exit
   code para saber si el revert funcionó no puede distinguirlo — sólo el log lo muestra.
2. **Sin manejo de terminación a nivel de SO más allá de `Ctrl+C`** (`main.py:177-180`).
   `taskkill`, paro de servicio, o cualquier señal de terminación que no pase por
   `KeyboardInterrupt` se salta el evento `SESSION_ENDED` y cualquier limpieza — coherente
   con el ítem "fuera de alcance" del propio docstring (`main.py:24`), pero vale
   remarcarlo con precisión.
3. **Doble emisión de eventos** cuando un ejecutable está en `app_markers` y también
   dispara `ProcessCollector` (`collectors.py:236-241`) — documentado como aceptado, pero
   consume dos cupos del tope de 40 eventos/minuto del `Debouncer` por una sola apertura
   real de proceso.
4. **`NetworkCollector` en modo `marked` (el default) no es un sensor de red
   independiente** — sólo mira conexiones de procesos ya marcados por `process_markers`
   (`collectors.py:279-286,315-320`). Tráfico saliente de un proceso no marcado no genera
   ninguna señal de red salvo que se pase `--network-scope all` explícitamente.
5. **Loop de sondeo único-hilo y síncrono** (`main.py:171-176`): una llamada HTTP lenta
   (hasta 30s de timeout, `api_client.py:19`) bloquea la detección de cualquier otra
   señal hasta que retorna.
6. **Ganchos de simulación (demo-only) viven directo en el código de producción**:
   `hora_simulada` y `country_override_file` no están detrás de ningún flag de build o
   entorno separado — sólo su propio default "apagado" (`config.py:34-37,87`,
   `collectors.py:415-418`). Un despliegue real que reuse este código tal cual arrastra
   estos mecanismos.
7. **`reset_uid()` (`api_client.py:42-46`) es dead code desde la perspectiva de
   `agent/`** — nunca se llama desde `main.py` ni desde ningún otro módulo de `agent/`.
8. **Referencia cruzada imprecisa en `enforcement.py:6`**: el docstring dice que
   `ACCION_ID` vive en `api/app/scoring/hybrid_service.py`; verificado contra el código de
   `api/`, los valores canónicos (`"alertar"`, `"terminar_procesos"`, `"denegar_carpeta"`,
   `"terminar_y_denegar"`) en realidad están en `api/app/scoring/config_store.py:62`
   (`ACCIONES_VALIDAS`), no en `hybrid_service.py`. Los cuatro strings sí coinciden
   exactamente con `enforcement.py:59-62` — la referencia al archivo equivocado es el
   único error, no el contenido.
9. **Introducido por la reorganización de `docs/` de este mismo trabajo**: los comentarios
   en `collectors.py:240` y `enforcement.py:5` citan la ruta
   `docs/arquitectura/arquitectura_agent.md`, que ya no existe — el archivo se movió a
   `docs/agente/arquitectura_agent.md` en el Frente 1 de esta sesión. Los comentarios de
   código no se tocaron (fuera de alcance de Frente 1, que sólo mueve `.md`), así que
   quedan como referencia stale a corregir en una futura pasada sobre `agent/`.

## 11. Diferencias contra `arquitectura_agent.md` / `ronda1`/`ronda2`

- Lo que sigue vigente: la arquitectura general descripta (colectores por sondeo, mapeo
  CLUE-LDS, separación `accion_id` vs. `nivel_sugerido` con fallback, restricciones de
  seguridad del `Enforcer`, blast-radius por `DEMO_ROOT`) coincide con el código actual en
  todos los puntos verificados arriba.
- Lo que quedó desactualizado: las rutas citadas dentro de `collectors.py:240` y
  `enforcement.py:5` hacia `docs/arquitectura/arquitectura_agent.md` (ver hallazgo 9
  arriba) y la cita a `hybrid_service.py` en `enforcement.py:6` en vez de
  `config_store.py` (hallazgo 8) — ambas son imprecisiones de comentario, no de
  comportamiento.
- No verificado en este entorno: comportamiento real de `icacls /deny`/`icacls
  /remove:d`/`icacls /save` sobre una ACL de Windows real (requiere Windows + permisos de
  administrador); visibilidad de procesos de otros usuarios bajo `--network-scope all`
  (requiere privilegios elevados en Windows); comportamiento de `schtasks` para
  `install_agent_task.ps1`/`uninstall_agent_task.ps1` (mencionado en
  `arquitectura_agent.md`, no forma parte de los archivos leídos para este documento).
  Todo lo anterior es lectura estática de código, no ejecución.

## Changelog

**2026-08-03** — Corregido el ejemplo de payload y su comentario: `isLocalIP` ya no es
`True` fijo "solo para cumplir el contrato Pydantic" (desactualizado tras
`docs/general/fix_isLocalIP_y_versionado_politicas_20260803.md`); ahora se calcula por
detección real + override de demo, aunque sigue sin consumidor en `api/app/scoring/`.
