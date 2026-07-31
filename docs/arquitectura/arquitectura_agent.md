# Arquitectura actual — `agent/`

Relevamiento del código tal como está hoy. No describe intención ni diseño original.
Documento de análisis, no documentación oficial del proyecto.

**Precondición (mitigada):** `C:/PFI_DEMO` sigue sin existir por defecto en un clon limpio, y
`AgentConfig.validate()` sigue abortando el arranque si no está — se mantiene ese
comportamiento a propósito. Ahora existe una vía opcional: con
`AGENT_AUTO_CREATE_DEMO_DIR=1`, `validate()` crea `watch_dir`/`protected_path` automáticamente
(solo si resuelven dentro de `DEMO_ROOT`, misma guarda de blast radius). Sin la env var, el
mensaje de error incluye el comando `mkdir` exacto.

---

## 1. Propósito y responsabilidad

`agent/` es el **Policy Enforcement Point (PEP)**: corre en el endpoint Windows,
observa señales locales (archivos de una carpeta vigilada y procesos del sistema),
las traduce al vocabulario de eventos CLUE-LDS, las envía por HTTP al PDP
(`POST /eventos`) y ejecuta acciones de mitigación reales sobre la máquina según el
`nivel_sugerido` que devuelve la respuesta.

**Qué NO hace (límites explícitos frente a las otras carpetas):**

- **No calcula score.** No conoce IsoForest, LSTM, decaimiento ni umbrales. Solo lee
  `nivel_sugerido` del JSON de respuesta (`main.py:109`). Toda la lógica de scoring
  vive en la API.
- **No decide qué proceso terminar.** La API nunca nombra un proceso; el objetivo sale
  de la allowlist local `process_markers`. Restricción de seguridad declarada en el
  docstring de `enforcement.py:10-13`.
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
| `agent/config.py` | Dataclass congelada `AgentConfig` + constantes del entorno de demo (`DEMO_ROOT`, rutas por defecto) + `validate()` con las guardas de blast radius. |
| `agent/collectors.py` | Tabla de traducción SO→CLUE-LDS, `Signal`, `Debouncer`, `FileSystemCollector`, `ProcessCollector`, `EventFactory`, y los proveedores declarados de hora (`time_provider`) y país (`country_provider`). |
| `agent/api_client.py` | `ScoringClient`: envoltorio fino de `requests.Session` con header `X-API-Key`, context manager, `post_event()` y `reset_uid()`. Compartido con `scripts/simulator.py`. |
| `agent/enforcement.py` | `EnforcementPolicy` + `Enforcer`: termina procesos de la allowlist, deniega la carpeta protegida vía `icacls`, backup y reversión de ACL. |
| `agent/main.py` | Punto de entrada: argparse, cableado de componentes, loop de sondeo, modo `--revert`. |
| `agent/requirements.txt` | Dos dependencias: `requests>=2.32`, `psutil>=7.0`. |

Excluidos: `agent/__pycache__/`.

---

## 3. Flujo de ejecución principal

### 3.1 Modo normal — `python -m agent.main --uid demo-pfi --country AR`

`main()` (`main.py:152`):

1. `logging.basicConfig(level=INFO)` — `main.py:153`.
2. `build_parser().parse_args(argv)` — `main.py:154`. `build_parser()` instancia un
   `AgentConfig()` en `main.py:52` solo para tomar defaults, por lo que
   `SCORING_ADMIN_KEY` se resuelve **en tiempo de parseo**.
3. `config_from_args(args)` — `main.py:155`. Propaga 9 de los 14 campos; los 5 restantes
   quedan siempre en su default (ver §6).
4. `run(cfg)` dentro de `try/except ValueError` (`main.py:165-169`): una configuración
   inválida se loguea como `"Configuracion invalida: %s"` y retorna 1.

`run()` (`main.py:120`), en orden estricto:

1. `cfg.validate()` — `main.py:121`. Cuatro guardas (`config.py:60-76`).
2. `sources = (FileSystemCollector(cfg.watch_dir), ProcessCollector())` — `main.py:122`.
   **Ambos constructores toman un snapshot base inmediatamente**
   (`collectors.py:110`, `collectors.py:185`): archivos y procesos preexistentes nunca
   generan señal. El orden de la tupla fija que el colector de archivos siempre sondea
   antes que el de procesos.
3. `Debouncer(cfg.debounce_sec, cfg.max_events_per_minute)` — `main.py:123`.
4. `EventFactory(uid, country_provider(...), time_provider(...))` — `main.py:124-126`.
   `time_provider` calcula el desfase horario **una sola vez, acá** (`collectors.py:268-270`).
5. `build_enforcer(cfg)` — `main.py:127`.
6. Log de arranque (`main.py:129-130`) + `WARNING` extra si `--hora-simulada` está seteada
   (`main.py:131-133`).
7. `with ScoringClient(cfg.api_url, cfg.api_key) as client:` — `main.py:135`.
8. Envío de la señal de arranque `SESSION_STARTED = "login_successful"`
   (`main.py:137-138`). **Va directo a `handle_signal`, sin pasar por el debouncer.**
9. Loop infinito (`main.py:139-144`):

   ```
   while True:
       for source in sources:
           for signal in source.poll():
               if debouncer.allow(signal):
                   handle_signal(signal, factory, client, enforcer)
       time.sleep(cfg.poll_interval_sec)
   ```

10. `KeyboardInterrupt` (`main.py:145-148`): loguea la detención y envía
    `SESSION_ENDED = "logout_occured"`; el `with` cierra la sesión HTTP; retorna 0.

`handle_signal()` (`main.py:99-117`), por cada señal admitida:

```
event   = factory.build(signal)            # payload EventoIn completo
verdict = client.post_event(event)         # POST /eventos, raise_for_status
nivel   = verdict.get("nivel_sugerido")
logger.info(score / nivel / cobertura)
for action in enforcer.apply(nivel): logger.warning("ENFORCEMENT (%s): %s", ...)
```

Antes de aplicar cualquier acción, hay una guarda no listada en el pseudocódigo de
arriba: `if nivel is None: return` (`main.py:114-115`). Si el PDP responde 200 con un
JSON sin `nivel_sugerido`, el agente loguea `nivel=None` y **no ejecuta ningún
enforcement** — comportamiento fail-safe, no un bug.

`Enforcer.apply(nivel)` (`enforcement.py:83-98`) es acumulativo:

- `nivel >= "alto"` → `_terminate_marked_processes()` (`enforcement.py:87-88`).
- `nivel >= "critico"` **y** no hay denegación vigente ni abandonada →
  `_deny_path()` (`enforcement.py:89-97`).

La señal de arranque `login_successful` (paso 8 de arriba) se envía **dentro** del mismo
`try` que captura `KeyboardInterrupt` (`main.py:136-148`): un Ctrl+C durante ese primer
POST cae igual al bloque de `except` y dispara el envío de `logout_occured`, aunque la
sesión nunca haya llegado a completar su primer evento.

### 3.2 Modo `--revert` — `python -m agent.main --revert`

`main.py:157-163`. Corta **antes** de `run()` y por lo tanto **antes de `cfg.validate()`**:
deliberado, para que funcione con la carpeta ya denegada.

1. `build_enforcer(cfg).revert()` (`enforcement.py:100-120`): si `protected_path` **no
   existe**, retorna `[]` de inmediato (`enforcement.py:101-102`), **antes** de tocar
   `icacls` y antes de `_descartar_backup_acl()` — con la carpeta borrada, este paso no
   hace nada, ni bien ni mal. Si existe, corre
   `icacls <protected_path> /remove:d <DOMAIN\user> /T /C`; si tiene éxito, borra
   `acl_backup.txt` (`_descartar_backup_acl`, `enforcement.py:219-236`).
2. `cfg.country_override_file.unlink(missing_ok=True)` — `main.py:159`. Sin `try`: un
   `OSError` distinto de "no existe" (archivo bloqueado, sin permisos) escapa como
   traceback no capturado.
3. Append incondicional del texto `"pais simulado limpiado (...)"` — `main.py:160`.
4. Loguea cada acción y retorna 0.

Combinando 1 y 3: si `protected_path` no existe, `--revert` no toca ninguna ACL pero
**igual** reporta `"pais simulado limpiado"` y sale con código 0, dando la impresión de
una limpieza completa que no ocurrió.

### 3.3 Modo `--dry-run-enforcement`

No es un flujo separado: es el mismo loop de §3.1 con `Enforcer(dry_run=True)`.
`_terminate_marked_processes` (`enforcement.py:161-164`) y `_deny_path`
(`enforcement.py:187-190`) loguean y devuelven la acción sin ejecutarla;
`_deny_vigente` devuelve `True` sin consultar la máquina (`enforcement.py:130-131`).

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

Header `X-API-Key` seteado en `__post_init__` solo si `api_key` es truthy
(`api_client.py:24-25`). Timeout 30 s. `raise_for_status()` en ambos métodos.

Payload construido en `EventFactory.build` (`collectors.py:225-236`):
`id`, `time`, `uid`, `uidType="name"`, `type`, `params`, `location.countryCode`,
`role=None`, `isLocalIP=True`. Del veredicto solo se consumen `nivel_sugerido`,
`risk_score_hibrido` y `cobertura`; `accion_sugerida` se ignora.

`NIVEL_ORDEN` en `enforcement.py:42` replica el orden de niveles que también existe del
lado de la API — dos definiciones independientes que deben mantenerse sincronizadas.

### Filesystem — comunicación con `scripts/`

| Ruta | Operación | Dónde |
|---|---|---|
| `C:/PFI_DEMO/confidencial` | `os.scandir` (lectura) en cada sondeo | `collectors.py:114` |
| `C:/PFI_DEMO/country_override.txt` | `read_text` **en cada evento** | `collectors.py:278` |
| `C:/PFI_DEMO/country_override.txt` | `unlink(missing_ok=True)` | `main.py:159` (solo `--revert`) |
| `C:/PFI_DEMO/acl_backup.txt` | escrito por `icacls /save`; `mkdir(parents=True)` del padre | `enforcement.py:211-212` |
| `C:/PFI_DEMO/acl_backup.txt` | `.exists()` / `.unlink()` | `enforcement.py:208`, `enforcement.py:232` |
| `C:/PFI_DEMO/confidencial` | `os.scandir` como sonda de denegación | `enforcement.py:133` |

`country_override.txt` es el **único canal de comunicación agente↔scripts**: lo escribe
`scripts/demo_exfil.py --vpn`, lo lee el agente, lo borra `--revert`.

### Windows `icacls`

Envoltorio único `_run_icacls` (`enforcement.py:68-70`):
`subprocess.run(["icacls", *args], check=True, capture_output=True, text=True, timeout=30)`.

1. Backup — `enforcement.py:212`: `icacls <path> /save <acl_backup.txt> /T /C`
2. Denegación — `enforcement.py:197`: `icacls <path> /deny "<DOMAIN\user>:(OI)(CI)F" /T /C`
3. Reversión — `enforcement.py:110`: `icacls <path> /remove:d <DOMAIN\user> /T /C`

El fallback `icacls /restore` está documentado en `enforcement.py:24` pero **ningún
código lo ejecuta**: es un procedimiento manual.

### Procesos

`psutil.process_iter` en `collectors.py:190` (snapshot de PIDs) y `enforcement.py:149`
(barrido de terminación, con `pid`, `name`, `cmdline`, `username`). Terminación en
`enforcement.py:166-170`: `terminate()` → `wait(timeout=3)` → `kill()`.

Filtros de seguridad del barrido (`enforcement.py:151-158`): excluye el PID propio,
excluye procesos de otros usuarios, y matchea por **marcador en la línea de comandos**,
nunca por nombre de intérprete.

### Variables de entorno

Solo dos en todo el paquete:

- `SCORING_ADMIN_KEY` — `config.py:45`, viaja como `X-API-Key`.
- `USERDOMAIN` — `enforcement.py:63`, arma el principal `DOMAIN\user`; si no está, usa
  el usuario pelado.

---

## 5. Estado y persistencia

### En memoria del proceso (se pierde al salir)

| Estado | Ubicación | Vida |
|---|---|---|
| `Debouncer._last_seen: dict[str, float]` | `collectors.py:73` | Toda la corrida. **Sin poda.** |
| `Debouncer._recent: list[float]` | `collectors.py:74` | Ventana de 60 s. El filtrado (`collectors.py:82`) ocurre **después** del `return False` por debounce (`collectors.py:79-80`): si una señal se colapsa por dedup, `_recent` no se poda en esa llamada. Solo se filtra cuando la señal supera el debounce. |
| `FileSystemCollector._known` + `._inaccesible` | `collectors.py:109-110` | Toda la corrida. |
| `ProcessCollector._known: dict[int, str]` | `collectors.py:185` | Toda la corrida. |
| `EventFactory._ids` | `collectors.py:223` | Contador sembrado con `int(time.time())`. |
| Desfase horario de `time_provider` | `collectors.py:269` | Calculado una vez al arrancar. |
| `ultimo` país de `country_provider` | `collectors.py:294` | Toda la corrida; solo sirve para no repetir el warning. |
| `Enforcer._path_denied`, `._deny_abandonado` | `enforcement.py:80-81` | Toda la corrida. `_deny_abandonado` no se resetea nunca. |
| `requests.Session` | `api_client.py:20` | Vive dentro del `with` de `main.py:135`. |

### En disco (sobrevive al proceso, cruza procesos)

| Recurso | Quién lo crea | Quién lo borra | Vida |
|---|---|---|---|
| `C:/PFI_DEMO/acl_backup.txt` | `_backup_acl` en la primera denegación (`enforcement.py:212`) | `revert()` exitoso (`enforcement.py:118`) | Mientras la denegación siga aplicada. Si la reversión falla, queda intacto a propósito. |
| `C:/PFI_DEMO/country_override.txt` | `scripts/demo_exfil.py --vpn` | Solo `agent.main --revert` (`main.py:159`) | **Permanente hasta el revert.** Sobrevive reinicios del agente. |
| La entrada ACL de denegación | `icacls /deny` (`enforcement.py:197`) | `icacls /remove:d` (`enforcement.py:110`) | Estado durable del SO. Es la razón por la que `_deny_vigente()` sondea la máquina en vez de confiar en `_path_denied` (`enforcement.py:122-142`). |

**No hay cola persistente, base local ni buffer de eventos.** Lo que no se envía, se pierde.

---

## 6. Puntos de configuración

### Flags de CLI (`main.py:54-72`)

| Flag | Tipo | Default | Origen del default | Uso |
|---|---|---|---|---|
| `--uid` | str | `f"{platform.node()}-{getpass.getuser()}"` | `config.py:36-37` | normal |
| `--country` | str | `"AR"` | `config.py:21` | normal |
| `--api-url` | str | `"http://localhost:8001"` | `config.py:20` | normal |
| `--api-key` | str\|None | `os.getenv("SCORING_ADMIN_KEY")` | `config.py:45` | normal |
| `--watch-dir` | `Path` | `C:/PFI_DEMO/confidencial` | `config.py:16` | normal (valor de demo) |
| `--protected-path` | `Path` | `C:/PFI_DEMO/confidencial` | `config.py:17` | normal (valor de demo) |
| `--poll-interval` | float | `1.0` | `config.py:31` | normal |
| `--hora-simulada` | int\|None | `None` (reloj real) | `config.py:58` | **solo demo** |
| `--dry-run-enforcement` | store_true | `False` | — | ensayo |
| `--revert` | store_true | `False` | — | limpieza post-demo |

### Configurables sin flag de CLI

Solo alcanzables construyendo `AgentConfig` a mano; `config_from_args` (`main.py:76-87`)
no los propaga:

| Campo | Default | Definido en |
|---|---|---|
| `acl_backup_path` | `C:/PFI_DEMO/acl_backup.txt` | `config.py:18` |
| `process_markers` | `("demo_exfil",)` | `config.py:22` |
| `country_override_file` | `C:/PFI_DEMO/country_override.txt` | `config.py:27` |
| `debounce_sec` | `2.0` | `config.py:32` |
| `max_events_per_minute` | `40` | `config.py:33` |

### Variables de entorno

`SCORING_ADMIN_KEY` (`config.py:45`), `USERDOMAIN` (`enforcement.py:63`).

### Configuración en caliente

El agente **no tiene** configuración en caliente propia. Lo que sí cambia su
comportamiento sin reiniciarlo son los **umbrales del PDP**: como el disparo se decide
por `nivel_sugerido` y no por un score numérico (`main.py:7-9`, `main.py:109`), un
`PUT /config/umbrales` desde el dashboard cambia qué eventos cruzan `alto`/`critico`.
El agente no se entera del cambio y no lo puede leer.

Los pasos de demo asociados a `--hora-simulada`, al `country_override.txt` y al orden
obligatorio de reversión están en [DEMO.md](../../DEMO.md); no se reproducen acá.

### Constantes fijas del enforcement

`NIVEL_TERMINAR_PROCESO = "alto"` (`enforcement.py:43`),
`NIVEL_DENEGAR_CARPETA = "critico"` (`enforcement.py:44`),
`_ICACLS_TIMEOUT_SEC = 30` (`enforcement.py:46`),
`ART_UTC_OFFSET_HORAS = 3` (`collectors.py:239`). Ninguna es configurable.

---

## 7. Manejo de errores y modos degradados

**No hay ningún `except:` desnudo ni `except Exception:` en todo el paquete.** Cada
handler captura una clase nombrada. No hay marcadores `TODO`/`FIXME`/`HACK`.

| Fallo | Comportamiento |
|---|---|
| API caída, 4xx, 5xx o JSON inválido | `handle_signal` captura `requests.RequestException` (`main.py:105-107`), loguea ERROR y retorna: **el evento se descarta en silencio y el loop sigue**. `HTTPError` y `JSONDecodeError` heredan de `RequestException`, así que quedan cubiertos. Sin reintentos ni backoff — declarado fuera de alcance en `main.py:19`. |
| API key incorrecta o ausente (403) | Mismo camino: un ERROR **por evento, indefinidamente**. No hay fail-fast. |
| Carpeta vigilada sin acceso durante el sondeo | `PermissionError` → `_reportar_inaccesible` loguea **una sola vez** con mensaje específico (esperado tras el enforcement) y devuelve `[]` (`collectors.py:136-142`). La recuperación también se loguea una vez (`collectors.py:147-149`). |
| Otro `OSError` sobre la carpeta vigilada | Mismo patrón de un solo reporte (`collectors.py:143-145`). |
| Carpeta vigilada inexistente al arrancar | `validate()` lanza `ValueError` (`config.py:61-62`) → `main.py:167-169` loguea y retorna 1. |
| `protected_path` fuera de `DEMO_ROOT` | `ValueError` (`config.py:67-71`). Guarda central de blast radius. |
| Carpeta protegida inexistente al arrancar | `ValueError` (`config.py:75-76`). Se verifica al arrancar y no al aplicar, con la razón explicada en `config.py:72-74`. |
| `stat()` de un archivo falla durante el snapshot | `OSError` → `logger.debug` + se saltea (`collectors.py:119-121`). Silencioso a nivel INFO. |
| `icacls /save` falla | `_backup_acl` devuelve `False` → `_deny_path` se niega a denegar (`enforcement.py:192-194`). **Fail-closed.** |
| `icacls /deny` falla | Se loguea, devuelve `False`; `apply()` marca `_deny_abandonado = True` y **no reintenta hasta reiniciar el agente** (`enforcement.py:93-97`). |
| `icacls /remove:d` falla | Se loguea y `revert()` retorna `[]` temprano (`enforcement.py:111-114`), preservando `acl_backup.txt` para el `/restore` manual. |
| `icacls` se cuelga | `timeout=30` → `TimeoutExpired`, capturado en los tres call sites. |
| Borrado del backup falla | Se loguea, devuelve `False` (`enforcement.py:233-235`). |
| Proceso desaparecido o sin permisos durante el barrido | `psutil.NoSuchProcess` / `AccessDenied` → `logger.debug` (`enforcement.py:173-174`); otro `psutil.Error` → `logger.error` (`enforcement.py:175-176`). El barrido continúa. |
| `country_override.txt` ausente | `FileNotFoundError` → cae al país configurado (`collectors.py:279-280`). Otro `OSError` → loguea y cae al configurado (`collectors.py:281-283`). |
| Ctrl+C | Salida ordenada: envía `logout_occured` antes de terminar (`main.py:145-148`). |

### Rutas sin guarda (producirían traceback no capturado)

- `FileSystemCollector.__init__` llama a `_snapshot()` sin `try` (`collectors.py:110`).
  Normalmente `validate()` lo previene, pero una carrera TOCTOU entre `main.py:121` y
  `main.py:122` haría crashear el arranque.
- `ProcessCollector.poll()` (`collectors.py:197`) no tiene guarda externa: una falla de
  `psutil` a nivel de `process_iter` (no por proceso) escapa.
- `factory.build()` se ejecuta fuera del `try` de `handle_signal` (`main.py:102`).
- `enforcer.apply()` se ejecuta fuera de todo `try` (`main.py:116`).
- `FileSystemCollector._pair_renames` (`collectors.py:164-178`) **muta** las listas
  `added`/`removed` que recibe por parámetro (declarado en su propio docstring) y compara
  tamaños contra `self._known[old]`, es decir contra el snapshot del ciclo **anterior**:
  el emparejamiento de renombres solo puede ocurrir dentro de la ventana de un ciclo.

### Degradación funcional durante el enforcement

Con `watch_dir == protected_path` (default), al aplicar la denegación en `critico` el
agente **pierde visibilidad sobre su propia carpeta vigilada**: `_snapshot()` empieza a
lanzar `PermissionError` y `FileSystemCollector` deja de emitir señales de archivo hasta
que se revierta. Está previsto y el mensaje de `collectors.py:139-141` lo dice
explícitamente.

---

## 8. Observaciones e inconsistencias detectadas

Sin corregir. Ubicación exacta en cada punto.

1. **Código muerto: `ScoringClient.reset_uid()`** — `api_client.py:42-46`. Definido y
   documentado, **cero llamadores en el repositorio**. El reset se hace por `curl` según
   README/DEMO.

2. **`--revert` borra `country_override.txt` incluso en dry-run** — `main.py:159` llama
   `unlink(missing_ok=True)` de forma incondicional, mientras que `Enforcer.revert()` sí
   respeta el dry-run (`enforcement.py:104-108`). Contradice el docstring
   `python -m agent.main --dry-run-enforcement  # ensayo, no toca la maquina`
   (`main.py:14`) y el help del flag (`main.py:70`).

3. **Log que afirma trabajo no realizado** — `main.py:160` agrega
   `"pais simulado limpiado (country_override.txt)"` a la lista de acciones aunque el
   archivo nunca haya existido. El `--revert` siempre reporta esa limpieza.

4. **Referencia de línea desactualizada en la documentación** — `DEMO.md:251` cita
   `agent/enforcement.py:111` como ubicación del fix de `_deny_vigente`. La línea 111 es
   el `except` dentro de `revert()`; `_deny_vigente` está en `enforcement.py:122-142`.

5. **Acoplamiento por nombre de archivo** — `DEFAULT_PROCESS_MARKERS = ("demo_exfil",)`
   (`config.py:22`) es un match de substring contra la línea de comandos, es decir contra
   el nombre del archivo `scripts/demo_exfil.py`. Renombrar el script rompe en silencio
   el momento más visible de la demo. Advertido en el docstring de `demo_exfil.py:8-9`.

6. **Import de un símbolo privado a través de un límite de módulo** —
   `scripts/ensayo_demo_pep.py:52` importa `_alcanza` desde `agent.enforcement`.

7. **`Debouncer._last_seen` crece sin límite** — `collectors.py:73`, `collectors.py:88`.
   Nunca se poda. Las claves de proceso (`start:{pid}` / `end:{pid}`) son distintas por
   PID, así que la memoria crece linealmente con la rotación de procesos de la máquina.
   `_recent` sí se filtra a 60 s (`collectors.py:82`).

8. **IDs de evento colisionables** — `EventFactory._ids = itertools.count(int(time.time()))`
   (`collectors.py:223`). Dos agentes arrancados en el mismo segundo, o un reinicio dentro
   del mismo segundo, emiten `id` repetidos.

9. **Uso inconsistente de context manager sobre `os.scandir`** — sin `with` en
   `collectors.py:114` (ruta que corre cada segundo) y con `with` en `enforcement.py:133`.

10. **`watch_dir` y `protected_path` comparten default** — `config.py:16-17`, ambos
    `C:/PFI_DEMO/confidencial`. Consecuencia: el enforcement ciega al propio colector
    (ver §7). Es deliberado y está documentado en `DEMO.md:280-293`, pero es una propiedad
    del entorno de PoC, no del diseño general.

11. **`--api-key` se resuelve al construir el parser** — `main.py:52` instancia
    `AgentConfig()` dentro de `build_parser()`, por lo que `SCORING_ADMIN_KEY` se lee ahí.
    Setear la variable después del import no tiene efecto. Sin impacto práctico en el uso
    actual.

12. **`_deny_abandonado` no se resetea nunca** — `enforcement.py:81`, `enforcement.py:95`.
    Tras un fallo de `icacls /deny`, la denegación queda desactivada hasta reiniciar el
    agente, sin importar cuántos eventos `critico` lleguen después. Es intencional
    (comentario en `enforcement.py:93-94`), pero no hay forma de rearmarlo en caliente.

13. **`docstring` de `enforcement.py:24` documenta un fallback que ningún código ejecuta** —
    `icacls /restore` es un procedimiento manual, no una ruta de recuperación automática.

14. **(Resuelto)** El servicio containerizado no era alcanzable en ningún puerto:
    `config.py:20` usa `http://localhost:8001`, que coincide con el `--port 8001` de
    `Dockerfile.api:10`, pero `docker-compose.yml` mapeaba `"8000:8000"`. Corregido: el
    compose ahora mapea `"8001:8001"`. Detallado en [arquitectura_api.md](arquitectura_api.md).

15. **Archivos eliminados, ya commiteados (no pendientes)** — `agent/ingestor.py`
    (generador `ijson` del ingestor batch anterior) y `docker_config/Dockerfile.agent`
    están borrados y el borrado está **commiteado**: `git ls-files` no lista ninguno de
    los dos y el working tree está limpio. `docker_config/docker-compose.yml:19-21` deja
    un comentario explicando por qué el agente no se containeriza, y
    `agent/requirements.txt` fue reescrito acorde (`ijson`/`httpx`/`pydantic` →
    `requests`/`psutil`). Un grep por los strings literales `"ingestor"` y
    `"Dockerfile.agent"` **sí** da coincidencias hoy fuera de `.git` — en
    `docs/arquitectura/arquitectura_api.md` (esta misma carpeta de docs) y en
    `legacy/app/routes/ingestion.py:7` (comentario `# Ingest logs from agent`) — pero
    ningún código activo depende de los archivos borrados.
