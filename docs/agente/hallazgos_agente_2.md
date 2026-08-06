# Hallazgos y changelog de sesión — agente (PEP), serie 2

Auditoría de estado real (2026-08-06), read-only, para la entrega del 50% (18/08). No se tocó
ningún archivo de código. Objetivo: responder con precisión operativa cómo se arranca y opera
`agent/` hoy, verificado línea por línea contra el código actual — no contra sesiones anteriores.
`arquitectura_agent.md` y `review_funcionamiento_agente.md` se trataron como pista a verificar, no
como fuente de verdad; donde algo documentado ahí no coincidía con el código de hoy, se marca
`⚠ DISCREPANCIA` más abajo.

## 1. Cómo se arranca hoy en la práctica

```
python -m agent.main --uid demo-pfi --country AR --hora-simulada 11
```

Correr **desde la raíz del repo**, no desde `agent/`. Motivo: `python -m agent.main` es una
invocación de módulo que requiere que `agent/` sea importable como paquete top-level
(`agent/__init__.py` existe solo para eso), lo que exige cwd = raíz del repo (padre de `agent/`).
No hay ningún `os.getcwd()` en todo el paquete (`agent/config.py`, `agent/main.py`,
`agent/collectors.py`, `agent/enforcement.py`, `agent/api_client.py`) — ninguna ruta se resuelve
relativa al directorio desde donde se lanza el proceso; todas las rutas de demo son absolutas
(`DEMO_ROOT = Path("C:/PFI_DEMO")`, `agent/config.py:19`).

Ejemplos de uso reales, tal como están documentados en el propio docstring del módulo
(`agent/main.py:12-16`):

```
python -m agent.main --uid demo-pfi --country AR
python -m agent.main --uid demo-pfi --hora-simulada 11   # demo con hora declarada
python -m agent.main --dry-run-enforcement                # ensayo, no toca la maquina
python -m agent.main --revert                             # restaura la ACL y sale
```

## 2. Argumentos de línea de comandos (leídos del parser real, `agent/main.py:67-105`)

| Flag | Tipo | Default | Uso |
|---|---|---|---|
| `--uid` | str | `f"{platform.node()}-{getpass.getuser()}"` (`agent/config.py:67-68`) | identidad vigilada, clave de estado del motor |
| `--country` | str | `"AR"` | código de país declarado |
| `--api-url` | str | `"http://localhost:8001"` | base URL de la API |
| `--api-key` | str\|None | `os.getenv("SCORING_ADMIN_KEY")`, resuelto **al construir el parser** | header `X-API-Key` |
| `--watch-dir` (repetible) | `Path` | `AGENT_WATCH_DIRS` (pathsep) o `C:/PFI_DEMO/confidencial` | carpetas vigiladas |
| `--protected-path` | `Path` | `C:/PFI_DEMO/confidencial` | carpeta sobre la que actúa `denegar_carpeta` |
| `--process-marker` (repetible) | str | `("demo_exfil",)` | substring de cmdline para terminar/mirar en red |
| `--app-marker` (repetible) | str | 12 ejecutables (7z, winrar, peazip, dropbox, onedrive, googledrivesync, megasync, filezilla, winscp, psftp, outlook, thunderbird) | allowlist de vigilancia de exfiltración |
| `--network-scope` | `marked`\|`all` | `"marked"` | alcance del `NetworkCollector` |
| `--max-events-per-minute` | int | `180` | tope global del `Debouncer` |
| `--poll-interval` | float | `1.0` | segundos entre sondeos |
| `--hora-simulada` | int\|None | `None` (hora real) | **solo demo** — sella eventos con hora ART fija |
| `--dry-run-enforcement` | store_true | `False` | loguea acciones sin ejecutarlas |
| `--revert` | store_true | `False` | restaura ACL y limpia overrides, termina sin arrancar el loop |
| `--log-file` | `Path`\|None | `os.getenv("AGENT_LOG_FILE")` | log rotado adicional (5×1MB) |

**Cómo se indica el uid a monitorear**: `--uid`, sin default de demo — si no se pasa, cae al
hostname-usuario real de la máquina que corre el agente, no a un uid de prueba.

**Modo demo**: no existe un flag `--demo` dedicado ni subcomando "demo". Lo más cercano es la
combinación `--hora-simulada` (sella timestamps con hora argentina fija en vez de la hora real de
la máquina, `agent/collectors.py` vía `time_provider`) + los overrides de archivo
(`country_override.txt`, `islocalip_override.txt`) que escribe `scripts/demo_exfil.py --vpn`, no el
agente. `--dry-run-enforcement` tampoco es "modo demo": es un modo de ensayo que corre el loop real
contra la API real, solo sin tocar procesos/ACL.

**Comando de revert**: `--revert` es un flag booleano, no un subcomando (`agent/main.py:100-101,
234-242`). Corta el flujo de `main()` **antes** de `run()` — nunca llega a `cfg.validate()`, deliberado
para que funcione aunque la carpeta protegida ya esté denegada. Acciones que ejecuta, en orden:
1. `build_enforcer(cfg).revert()` → `icacls <protected_path> /remove:d <DOMAIN\user> /T /C`
   (`agent/enforcement.py:151-171`); si tiene éxito, borra `acl_backup.txt`.
2. Borra `country_override.txt` (`cfg.country_override_file.unlink(missing_ok=True)`,
   `agent/main.py:236`) — incondicional, incluso si el archivo no existía.
3. Borra `islocalip_override.txt` de la misma forma (`agent/main.py:238`).
4. Retorna 0 **siempre**, incluso si el `icacls /remove:d` interno falló — el código de salida no
   es señal confiable de éxito, solo el log lo es (ya señalado en
   `review_funcionamiento_agente.md` §10.1, sigue vigente).

## 3. Variables de entorno

| Variable | file:línea | Obligatoria? |
|---|---|---|
| `.env` de la raíz del repo | `agent/config.py:15,17` (`from dotenv import load_dotenv; load_dotenv()`) | Autocargado, ver discrepancia abajo |
| `SCORING_ADMIN_KEY` | `agent/config.py:86` | No — sin ella, `--api-key` queda `None` y las requests salen sin header `X-API-Key`; si la API tiene `SCORING_ADMIN_KEY` configurada del lado servidor, `POST /eventos` devolverá 401/403 |
| `AGENT_WATCH_DIRS` | `agent/config.py:75-78` | No — default a la carpeta de demo |
| `AGENT_LOG_FILE` | `agent/main.py:102` | No — sin ella, solo stdout |
| `AGENT_AUTO_CREATE_DEMO_DIR` | `agent/config.py:106-108` | No — sin ella (o distinta de `"1"`), `validate()` aborta si `watch_dir`/`protected_path` no existen, en vez de crearlos |
| `USERDOMAIN` | `agent/enforcement.py:81` | No — sin ella, usa el usuario pelado como principal de `icacls` en vez de `DOMAIN\user` |

**Ninguna es estrictamente obligatoria para que el proceso arranque** — todas tienen default o son
opcionales. La única forma de que falte algo bloqueante es indirecta: si la API exige
`SCORING_ADMIN_KEY` y el agente no la tiene, los eventos se rechazan (401/403), pero el proceso del
agente sigue corriendo.

**Origen del `.env`**: `load_dotenv()` en `agent/config.py:17` se llama sin argumento de path.
`python-dotenv` resuelve el archivo caminando hacia arriba desde el directorio del **archivo que
llama** (`agent/config.py`), no desde el cwd del proceso (`usecwd=False` es el comportamiento
default de la librería) — por eso el `.env` de la raíz del repo se carga automáticamente sin
importar desde qué directorio se lance `python -m agent.main`. Confirmado: existe un único `.env`
en la raíz del repo, no hay `agent/.env` propio.

> ⚠ DISCREPANCIA — `arquitectura_agent.md` (líneas 203-204) afirma explícitamente:
> *"No hay carga de `.env` (no depende de `python-dotenv`): las variables deben estar ya en el
> entorno del proceso."* Esto **ya no es cierto**. `agent/config.py:15` importa
> `from dotenv import load_dotenv` y la línea 17 la ejecuta incondicionalmente a nivel de módulo.
> `agent/requirements.txt` confirma la dependencia: tiene **3** líneas hoy
> (`requests>=2.32`, `psutil>=7.0`, `python-dotenv>=1.0`), no 2 como afirma la misma sección de
> `arquitectura_agent.md` ("Dos dependencias: `requests>=2.32`, `psutil>=7.0`") y como repite
> `review_funcionamiento_agente.md` §2 ("`requirements.txt` | 2 | `requests>=2.32`, `psutil>=7.0` —
> sin pins superiores, sin deps de test"). El código cambió después de que se escribieran esos dos
> documentos; ninguno de los dos quedó actualizado.

## 4. Qué hace en modo normal

Loop principal (`agent/main.py:180-215`), un solo hilo, secuencial:

```python
while True:
    for source in sources:            # FileSystemCollector(s) + ProcessCollector + AppAccessCollector + NetworkCollector
        for signal in source.poll():
            if debouncer.allow(signal):
                handle_signal(signal, factory, client, enforcer)
    time.sleep(cfg.poll_interval_sec)  # default 1.0s
```

- **Frecuencia de colección**: cada `poll_interval_sec` (default 1.0s, flag `--poll-interval`).
  Debounce de 2.0s + tope global de 180 eventos/minuto (`agent/config.py:51,57` — subido de 40 a
  180 el 2026-08-03, ver `hallazgos_agente_1.md` §3, por no-determinismo de descartes según timing).
- **Qué manda a la API**: `POST {api_url}/eventos` (`agent/api_client.py:36-40`), payload construido
  por `EventFactory.build()` (`agent/collectors.py:371-382`):
  ```python
  {"id": ..., "time": "...Z", "uid": cfg.uid, "uidType": "name", "type": <tipo CLUE-LDS>,
   "params": {...}, "location": {"countryCode": ...}, "role": None, "isLocalIP": ...}
  ```
  Header `X-API-Key` solo si `api_key` es truthy (`agent/api_client.py:24-25`). Timeout 30s.
- **Cómo recibe la acción sugerida**: `verdict = client.post_event(event)`;
  `nivel = verdict.get("nivel_sugerido")`, `accion_id = verdict.get("accion_id")`
  (`agent/main.py:164-165`). Si ambos vienen `None` (API vieja/degradada o `uidType` no soportado),
  no ejecuta nada — fail-safe, no un default agresivo (`agent/main.py:170-171`).
- **Cómo la ejecuta (enforcement real)**: `enforcer.apply(nivel, accion_id)`
  (`agent/main.py:172`) → `agent/enforcement.py:101-134`:
  - `accion_id="terminar_procesos"` → `_do_terminate()`: barre `psutil.process_iter`, filtra PID
    propio + otros usuarios, mata por match de marcador en cmdline (`terminate()` →
    `wait(timeout=3)` → `kill()` de fallback).
  - `accion_id="denegar_carpeta"` → `_do_deny()`: backup de ACL (`icacls /save`) si no existe ya,
    luego `icacls <protected_path> /deny "<DOMAIN\user>:(OI)(CI)F" /T /C`.
  - `accion_id="terminar_y_denegar"` → ambas, acumulativo.
  - `accion_id="alertar"` o valor desconocido → no-op (fail-safe).
  - Tras aplicar, si `not dry_run and accion_id in ACCIONES_CONFIRMABLES` (todo menos `alertar`),
    reporta el resultado real a `POST /usuarios/{uid}/confirmar-accion` (RF-11,
    `agent/main.py:176-177`) — la API solo registra el reporte, no valida contra el `accion_id`
    original.

## 5. Estado de icacls/reversión — cómo confirmar que no quedó enforcement a mitad de camino

**No existe ningún comando de auditoría/listado de ACLs en el repo.** Se confirmó por grep de
`icacls` en todo `agent/` y `scripts/`: las únicas 3 invocaciones son `/save`, `/deny` y
`/remove:d` (tabla en §4), todas dentro de `agent/enforcement.py`. No hay wrapper que corra un
`icacls <path>` de solo lectura para listar ACEs. El propio docstring de `enforcement.py:31-37`
da el procedimiento manual de emergencia, no automatizado:

```
icacls "C:\PFI_DEMO" /restore "C:\PFI_DEMO\acl_backup.txt"
```

**Verificación manual real, dos señales independientes**:
1. Correr `icacls C:\PFI_DEMO\confidencial` (o el `--protected-path` configurado) a mano y buscar
   una entrada `deny` con `(OI)(CI)F` para el usuario actual — su presencia significa enforcement
   activo.
2. Chequear si `C:\PFI_DEMO\acl_backup.txt` sigue existiendo — se crea en la primera denegación
   (`_backup_acl`, `agent/enforcement.py:257-268`) y se borra solo tras un `revert()` exitoso
   (`_descartar_backup_acl`, `agent/enforcement.py:270-287`). Si el archivo está presente después de
   una sesión, es indicio de que el deny se aplicó y **nunca se revirtió con éxito** — correr
   `python -m agent.main --revert` de nuevo, y si vuelve a fallar, usar el `/restore` manual de
   arriba.

En memoria del propio proceso (no sobrevive un reinicio del agente): `Enforcer._path_denied` y
`Enforcer._deny_abandonado` (`agent/enforcement.py:98-99`). `_deny_abandonado` nunca se resetea
solo — tras un fallo de `icacls /deny`, la denegación queda desactivada hasta reiniciar el agente,
sin importar cuántos eventos `critico`/`terminar_y_denegar` lleguen después (ya documentado en
`review_funcionamiento_agente.md` §10.1 punto 12, sigue vigente).

## Notas de convención de este documento

Sigue la política declarada en `docs/README.md` §3 (series numeradas `hallazgos_<subsistema>_N.md`,
arrancar número nuevo cuando el anterior se acerca a quedar largo). `hallazgos_agente_1.md` (95
líneas) todavía tenía espacio, pero este documento cubre un tema distinto (auditoría operativa
completa de arranque/CLI/env, no un changelog de fixes puntuales) — se prefirió un archivo nuevo en
vez de mezclar ambos propósitos en el mismo archivo.
