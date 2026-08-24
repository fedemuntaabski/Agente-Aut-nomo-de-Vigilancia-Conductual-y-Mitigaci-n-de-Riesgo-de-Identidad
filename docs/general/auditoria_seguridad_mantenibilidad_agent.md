# Auditoría — Agent (PEP), read-only

Sesión 100% read-only (2026-08-24), sin ningún cambio de código. Alcance: `agent/` en vivo (el
PEP local, corre nativo en Windows con privilegios sobre el SO), no los notebooks `Fase1`-`Fase6`
ni `api/` (auditados aparte, ver `docs/api/hallazgos_api_1.md`..`_7.md`). Ejecutada en rama
`feature/auditoria-agent`, sin commit.

Antes de auditar se leyó `CLAUDE.md` completo y la documentación previa de `agent/`:
`docs/agente/arquitectura_agent.md`, `docs/agente/review_funcionamiento_agente.md`,
`docs/agente/hallazgos_agente_1.md`..`_3.md`, `docs/agente/ronda1_agente_cambios.md`,
`ronda2_agente_cambios.md`, y grep repo-wide de RNF-06/`--revert`/`icacls`/`DEMO_ROOT` en
`docs/general/`. Esas dos fuentes (`arquitectura_agent.md` y `review_funcionamiento_agente.md`,
"misma vigencia" según `docs/README.md`) ya cubren ~30 observaciones sobre `agent/`; esta sesión
no las repite en detalle — se resumen en §1 para trazabilidad, y el foco real está en §2:
hallazgos que esos documentos no cubrieron.

Cobertura de código de esta sesión: `agent/main.py`, `agent/enforcement.py`,
`agent/collectors.py`, `agent/config.py`, `agent/api_client.py` (los 5 únicos módulos de
`agent/`, leídos completos). Sin tests: `agent/` no tiene ningún `test_*.py` en el repo, y
`agent/requirements.txt` no depende de pytest.

## 1. Hallazgos ya conocidos, confirmados de pasada — no son hallazgos nuevos

- **RNF-06 — `--revert` retorna exit code 0 aunque la reversión falle** (`main.py:243-253`).
  Tracked en `docs/agente/hallazgos_agente_2.md:151-178`,
  `docs/general/verificacion_requerimientos_50.md:38`,
  `docs/general/checklist_cumplimiento_50.md:87`, `docs/general/auditoria_codigo_pre50.md:284-406`,
  `docs/general/puntos_criticos_demo.md:15-19`. Confirmado en el código actual, mismas líneas.
  Ver §2.1 (S1) para dos extensiones de este mismo bug que esos documentos no señalan.
- **`watch_dirs` sin guardia `DEMO_ROOT`**, a diferencia de `protected_path` — Categoría B en
  `docs/general/auditoria_codigo_pre50.md:296-298`. Confirmado que sigue así
  (`config.py:155-161` solo valida `is_dir()`; el chequeo de contención en `DEMO_ROOT`,
  `config.py:141-145`, corre únicamente sobre `protected_path`). Ver §2.1 (S3) para una precisión
  nueva sobre `auto_create_dirs`.
- **Cero tests** para `agent/` — confirmado por `review_funcionamiento_agente.md`. Reconfirmado
  en esta sesión (§2.2, M1).
- **Canal agente→API sin verificación criptográfica** (sin HMAC, sin mTLS, HTTP plano por
  default) — documentado como gap arquitectónico aceptado en los propios docstrings
  (`enforcement.py:19-31`, `main.py:18-25`). Se incluye consolidado en §2.1 (S5), no como
  hallazgo nuevo.
- **Demo hooks viven en código de producción** (`hora_simulada`, override files de país/IP) —
  señalado en `review_funcionamiento_agente.md` punto 6. Ver §2.1 (S6) para el ángulo de
  seguridad puntual sobre los override files que ese documento no desarrolla.
- Denylist de ruido de procesos (`DEFAULT_PROCESS_NOISE_DENYLIST`), doble evento de
  `AppAccessCollector`/`ProcessCollector`, `Debouncer._last_seen` sin eviction, colisión
  potencial de IDs de evento (`itertools.count(int(time.time()))`) — todos documentados en
  `docs/agente/arquitectura_agent.md` §8 y `CLAUDE.md`, confirmados sin cambios, no repetidos acá.

## 2. Hallazgos nuevos

### 2.1 Seguridad

**S1 (Alto, costo bajo) — Bookkeeping silencioso tras una acción real ya ejecutada; misma
familia causal que RNF-06, dos instancias adicionales**

a) `Enforcer._save_suspended_state` (`enforcement.py:328-334`):
```python
def _save_suspended_state(self, entradas: list[dict]) -> None:
    path = self._policy.suspended_state_path
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(entradas), encoding="utf-8")
    except OSError as exc:
        logger.error("No se pudo guardar el estado de procesos suspendidos %s: %s", path, exc)
```
Se llama desde `_suspend_marked_processes` (`enforcement.py:311-314`) **después** de que
`proc.suspend()` ya corrió realmente sobre el SO (línea 299). Si el `write_text` falla (disco
lleno, permiso denegado, `DEMO_ROOT` bloqueado por otra denegación de ACL vigente), la excepción
se traga en un log y no se propaga de ninguna forma — ni excepción, ni valor de retorno. El
proceso queda suspendido en el SO **sin ningún registro en disco**. Un `--revert` posterior llama
`resume_suspended_processes()`, que lee ese mismo archivo (`_load_suspended_state`,
`enforcement.py:318-326`) y no encuentra la entrada — el proceso queda suspendido
indefinidamente, sin ningún camino de código que pueda recuperarlo salvo intervención manual.
Relacionado con RNF-06: mismo patrón de raíz ("la acción en el SO ya ocurrió, pero el registro
que la haría reversible puede perderse en silencio"), instancia distinta del mismo defecto de
diseño en el manejo de errores.

b) `main.py:243-253` (bloque `--revert`) no solo descarta el resultado de `enforcer.revert()`
(el bug ya conocido) — también descarta el de `enforcer.resume_suspended_processes()` de la
misma manera:
```python
if args.revert:
    enforcer = build_enforcer(cfg)
    actions = enforcer.revert()
    actions += enforcer.resume_suspended_processes()
    ...
    for action in actions:
        logger.info("%s", action)
    return 0
```
`resume_suspended_processes()` puede devolver una lista vacía tanto si no había nada que
resumir como si falló en resumir algo que sí estaba pendiente (ver `enforcement.py:372-375`:
errores por-proceso solo se loguean, no afectan el resultado agregado). El CLI nunca distingue
ninguno de los dos casos de "revert falló" — ni el de la carpeta, ni el de los procesos
suspendidos — de "no había nada que hacer". Extiende el alcance del fix de RNF-06: corregirlo
solo para `revert()` dejaría la misma clase de bug en la línea siguiente.

**S2 (Bajo, costo bajo) — Respuesta de la API consumida sin validación de esquema/tipo**

`api_client.py:67-71` (`post_event`) devuelve `resp.json()` sin ningún chequeo de tipo o schema.
`main.py:168,173-174`:
```python
verdict = client.post_event(event)
...
nivel = verdict.get("nivel_sugerido")
accion_id = verdict.get("accion_id")
```
Si la API (o algo que la suplantara en el mismo host/red) devolviera `accion_id` como un
entero, lista u objeto en vez de string, no hay ningún `isinstance`/validación antes de que ese
valor llegue a `Enforcer._apply_accion` (`enforcement.py:144-158`), donde se compara con
`==` contra las seis constantes string conocidas. En la práctica es fail-safe (cualquier tipo no
coincidente cae al branch `else` — "accion_id desconocida, no se ejecuta nada",
`enforcement.py:157-158`), pero es ausencia real de validación formal en el único límite de
confianza real del proceso (la respuesta HTTP es la única entrada externa que el agente
consume). No compromete la ejecución de acciones concretas — ver S5 sobre por qué ese es el
control real — pero vale cerrarlo por higiene del contrato.

**S3 (Bajo, costo bajo) — Precisión sobre `watch_dirs` sin guardia `DEMO_ROOT`: interacción con
`auto_create_dirs`**

Ya señalado como Categoría B/backlog (ver §1). Precisión de esta sesión: `AgentConfig.validate()`
(`config.py:150-153`) crea los `watch_dirs` con `mkdir(parents=True, exist_ok=True)` cuando
`auto_create_dirs=True` (`AGENT_AUTO_CREATE_DEMO_DIR=1`) **antes** de que exista ningún chequeo
de contención en `DEMO_ROOT` sobre esos paths — el único chequeo de `DEMO_ROOT`
(`config.py:141-145`) corre sobre `protected_path`, nunca sobre `watch_dirs`. Con esa env var
activa, `--watch-dir` apuntando fuera de `DEMO_ROOT` hace que el agente cree carpetas
arbitrarias fuera de la zona de riesgo aceptada. Impacto acotado: `FileSystemCollector` solo lee
metadata de esas carpetas, nunca ejecuta ninguna acción de enforcement sobre `watch_dirs` — el
blast radius real (kill/suspend/deny) sigue limitado a `protected_path` y a los procesos
marcados, no a `watch_dirs`.

**S4 (Bajo, costo bajo) — `api_key` pasable por flag de línea de comandos**

`main.py:83-84` (`--api-key`) permite pasar la clave por argumento CLI, además de env/`.env`.
Nunca se loguea (confirmado — ni `api_key` ni `X-API-Key` aparecen en ningún `logger.*` de
`agent/`), pero un valor pasado así queda visible en el listado de procesos del SO
(`tasklist`/Process Explorer/`wmic process`) mientras el proceso corre, y en el historial de
shell si se invoca manualmente. Superficie de exposición evitable, no explotada activamente por
el código.

**S5 (Confirmación, sin severidad nueva) — Canal agente↔API**

Confirmado: `ScoringClient.__post_init__` (`api_client.py:30-33`) solo agrega un header estático
`X-API-Key` si `api_key` es truthy — sin key configurada, no hay auth en absoluto. `api_url`
default es `http://localhost:8001` (`config.py:25`), HTTP plano, sin ningún `verify=`/TLS/cert en
todo `api_client.py`. Sin HMAC ni firma de respuesta. Este es exactamente el gap que
`enforcement.py:19-31` documenta como aceptado, con la mitigación real explícita en el propio
código: la API nunca envía un target concreto (PID, nombre de proceso, ruta), solo la *clase* de
acción (`accion_id`); el target real siempre sale de `EnforcementPolicy` (config local del
agente, nunca de la respuesta HTTP) — confirmado leyendo `_terminate_marked_processes` y
`_deny_path`, ninguno de los dos lee nada de `verdict` más allá de `accion_id`/`nivel`. Un
atacante que suplantara la API con éxito solo podría elegir *cuál* de las seis acciones ya
configuradas disparar, no *sobre qué* target — no hay RCE de target arbitrario por esta vía.

**S6 (Bajo, confirmación con precisión nueva) — Override files de demo sin autenticación**

`COUNTRY_OVERRIDE_FILE`/`ISLOCALIP_OVERRIDE_FILE` (`config.py:57,62`, bajo `DEMO_ROOT`), leídos
en texto plano en cada ciclo de poll (`resolve_country`, `collectors.py:470-481`;
`resolve_is_local_ip`, `collectors.py:539-556`), sin ningún control de acceso propio más allá de
los permisos de filesystem de `DEMO_ROOT`. Ya documentado como "demo hook" en
`review_funcionamiento_agente.md` punto 6; la precisión de seguridad puntual: cualquier proceso
o usuario local con permiso de escritura sobre `DEMO_ROOT` puede spoofear el país/red que el
agente reporta al PDP (`isLocalIP`/`location.countryCode`), features que alimentan directamente
el scoring. Severidad baja: requiere acceso local ya dentro de la máquina que corre el agente
(mismo principal que ya tiene control total sobre el proceso), y `DEMO_ROOT` es, por diseño, zona
de riesgo aceptada para este PoC.

### 2.2 Mantenibilidad

**M1 (Alto, costo alto) — Cero cobertura de test, con foco en las funciones más sensibles**

Reconfirmado (ver §1): ninguna de `_terminate_marked_processes`, `_deny_path`, `revert()`,
`_save_suspended_state`, `resume_suspended_processes` — es decir, exactamente las funciones que
ejecutan o revierten acciones irreversibles/con estado persistido — tiene un solo test, mock o
fixture en todo el repo. `scripts/run_regression_test.py` (el único test automatizado del
proyecto, por `CLAUDE.md`) cubre scoring offline-vs-online, no `agent/`. El bug de S1 (bookkeeping
de `_save_suspended_state`) y el de RNF-06 son exactamente el tipo de regresión que un test con
`subprocess.run`/`psutil` mockeados detectaría de forma determinística, sin depender de correr
manualmente sobre un `DEMO_ROOT` real.

**M2 (Medio, costo medio) — Lógica de selección de proceso triplicada**

El mismo bloque de filtro (excluir PID propio, exigir mismo usuario de SO, exigir marcador de
`process_markers` en el cmdline) aparece casi verbatim en tres lugares:
- `Enforcer._terminate_marked_processes` (`enforcement.py:234-242`)
- `Enforcer._suspend_marked_processes` (`enforcement.py:275-283`)
- `NetworkCollector._matched_pids` (`collectors.py:360-371`, con la variante de `scope`)

Cambiar el criterio de matching (normalizar mayúsculas de otra forma, agregar un cuarto filtro,
corregir un bug de comparación) exige tocar los tres sitios de forma sincronizada, sin ningún
mecanismo que fuerce esa sincronización.

**M3 (Medio, costo bajo) — Bloque `--revert` es el único camino de `main.py` sin manejo de
errores consistente con el resto del archivo**

`main.py:243-253` mezcla decisión de negocio (qué reportar) con I/O directo
(`cfg.country_override_file.unlink(missing_ok=True)`) sin ningún try/except propio, a diferencia
del resto de `main()` (que sí distingue `ValueError` de `cfg.validate()`, línea 257, y
`requests.RequestException` en `handle_signal`/`_confirmar_accion`, líneas 169 y 159). Si
`unlink()` lanza algo distinto de `FileNotFoundError` (que `missing_ok=True` sí cubre) — por
ejemplo `PermissionError` si el archivo está bloqueado por otro proceso — la excepción no
controlada escala como traceback no manejado, con un exit code accidental de Python en vez de un
`return 1` deliberado. El resultado es doblemente inconsistente: en el camino normal `--revert`
miente con exit 0 (RNF-06); en este camino de excepción, sale con un código no controlado por
traceback. Ninguno de los dos refleja "revert falló" de forma intencional. Directamente
relacionado con RNF-06: mismo bloque de código.

### 2.3 Performance / Eficiencia

**P1 (Medio, costo medio) — Tres barridos completos de `psutil.process_iter()` por ciclo de
polling**

`ProcessCollector._snapshot` (`collectors.py:229-246`, loop en línea 237),
`AppAccessCollector._snapshot` (`collectors.py:294-307`, loop en línea 299) y
`NetworkCollector._matched_pids` (`collectors.py:351-375`, loop en línea 360) recorren cada uno,
por separado, la tabla completa de procesos del sistema en cada ciclo del loop de `run()`
(`main.py:214-219`), que por default corre cada `DEFAULT_POLL_INTERVAL_SEC = 1.0` segundo
(`config.py:66`). Ningún snapshot se comparte entre los tres colectores. En una máquina con
varios cientos de procesos activos, eso es aproximadamente 3x el costo de un solo barrido de
tabla de procesos, repetido indefinidamente cada segundo mientras el agente corre — no medido en
este análisis (RNF-02 sigue "sin medir CPU/mem" per `CLAUDE.md`), pero el patrón de código es
evidente y no señalado en `review_funcionamiento_agente.md` (que solo marcó el bloqueo síncrono
por HTTP como issue de performance).

**P2 (Bajo, costo bajo) — `net_connections()` por PID marcado en cada ciclo**

`NetworkCollector._snapshot` (`collectors.py:377-387`) abre `psutil.Process(pid).net_connections(
kind="inet")` (línea 381) para cada PID que devolvió `_matched_pids()`, en cada ciclo. Con
`network_scope="all"` (`NETWORK_SCOPE_ALL`), esto puede ser una llamada por cada proceso del
usuario actual, cada segundo — costo adicional sobre el ya señalado en P1, específico del modo
`"all"` (el modo default `"marked"` acota esto a los pocos procesos que matchean
`process_markers`, normalmente 0 o 1).

### 2.4 Buenas prácticas / código limpio

**B1 (Medio, costo bajo) — Nivel de log `debug` para fallos de permiso durante acciones de
enforcement, no solo durante snapshots de lectura**

El mismo bloque de excepciones se repite en `_terminate_marked_processes`
(`enforcement.py:257-260`) y `_suspend_marked_processes` (`enforcement.py:306-309`):
```python
except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess, OSError) as exc:
    logger.debug("Proceso no accesible durante el barrido: %s", exc)
except psutil.Error as exc:
    logger.error("Fallo al terminar un proceso marcado: %s", exc)
```
El mensaje ("durante el barrido") y el nivel `debug` tienen sentido para los colectores de solo
lectura (`ProcessCollector`/`AppAccessCollector`/`NetworkCollector`, donde el mismo patrón
también aparece y es razonable — un proceso que desaparece a mitad de un snapshot no es
noticia). Pero acá el `try` también envuelve `proc.terminate()`/`proc.wait()`/`proc.kill()`
(enforcement, líneas 250-254) y `proc.suspend()` (línea 299): un `AccessDenied` real al intentar
terminar o suspender un proceso *marcado como objetivo de la política* — es decir, la acción de
enforcement en sí fallando por permisos — queda al mismo nivel `debug` que un proceso que
simplemente desapareció durante un barrido de lectura. Un operador con logging en `INFO` (el
nivel configurado por default en `_configure_logging`, `main.py:235`) no ve ningún rastro de que
un intento de terminar/suspender un proceso marcado falló por permisos; solo ve que
`terminated`/`suspended` no incluye esa entrada, sin explicación.

**B2 (Informacional, sin acción recomendada) — `DEMO_ROOT` hardcoded sin override**

`config.py:19`, `DEMO_ROOT = Path("C:/PFI_DEMO")`, constante de módulo sin lectura de env var ni
flag CLI — a diferencia de casi todos los demás valores de `AgentConfig`, que sí son
override-ables. Podría ser deliberado (mantener la única raíz de blast-radius como una constante
no configurable en runtime evita que un typo en una env var relaje la guarda de seguridad — la
misma razón de diseño que ya motiva el propio `DEMO_ROOT` según el docstring del módulo,
`config.py:1-6`). Se deja como observación para que el autor confirme si es intencional, no como
recomendación de cambio.

## 3. Verificado como correcto — no es hallazgo

Confirmado por lectura de código, no asumido:

- `_deny_path`/`_backup_acl`/`revert()` (`enforcement.py:384-421`, `178-198`) manejan
  correctamente el fallo de `icacls`: capturan `CalledProcessError`/`TimeoutExpired`/`OSError`,
  loguean, y devuelven `False`/`[]` de forma consistente — el bug de RNF-06 está localizado
  enteramente en que `main.py` descarta esos valores de retorno ya correctos (ver §2.1 S1b), no
  en un defecto de `enforcement.py` mismo.
- El target de cada acción (proceso a terminar/suspender, carpeta a denegar) nunca sale de la
  respuesta de la API — siempre de `EnforcementPolicy`, construida desde `AgentConfig` local
  (ver §2.1 S5). Confirmado leyendo los cuatro métodos `_do_*`.
- `protected_path` es un campo de un dataclass `frozen=True` (`config.py:97`) validado una sola
  vez al arrancar (`AgentConfig.validate()`) — no puede mutarse después, así que el chequeo
  único de contención en `DEMO_ROOT` es sólido en la práctica, aunque no haya una segunda
  verificación en el sitio de la llamada a `icacls`.
- `api_key` nunca se loguea en ningún punto de `agent/` (confirmado por lectura completa de
  `main.py`/`api_client.py`/`enforcement.py`/`collectors.py`/`config.py`).
- `_deny_vigente()`/`_deny_abandonado` (`enforcement.py:166-176, 200-220`) evitan correctamente
  reintentos infinitos de `icacls /deny` tras un primer fallo, y evitan reaplicar la denegación
  si ya está vigente en el SO — lógica de idempotencia sólida, ya documentada como intencional.
- `ScoringClient._request` (`api_client.py:44-65`) reintenta con backoff exponencial + jitter
  solo `ConnectionError`, no timeouts ni errores HTTP — comportamiento correcto y deliberado
  (un timeout o 4xx/5xx no son transitorios de la misma forma que una conexión rechazada).

## 4. Recomendación priorizada

1. **Extender el fix de RNF-06** (ya en backlog) para cubrir ambas instancias del mismo bloque:
   `main.py:243-253` debe inspeccionar el resultado de `enforcer.revert()` **y** de
   `enforcer.resume_suspended_processes()`, y devolver `1` si cualquiera de los dos indica fallo
   real (no solo "nada que hacer"). Costo bajo, cierra S1b + RNF-06 en un solo cambio.
2. **`_save_suspended_state` debe propagar el fallo de escritura** (S1) — hoy es el único punto
   donde una acción irreversible-por-bookkeeping (`proc.suspend()` ya ejecutado) puede perderse
   sin ningún rastro recuperable. Costo bajo, severidad alta.
3. **Guardia `DEMO_ROOT` simétrica para `watch_dirs`** (S3, ya en backlog Categoría B) —
   consistente con el chequeo que ya existe para `protected_path`. Costo bajo.
4. **Reducir los tres barridos redundantes de `psutil.process_iter()` por ciclo** (P1) a un
   snapshot compartido inyectado a los tres colectores. Costo medio, pero es la mejora de
   performance con mayor impacto medible identificada en esta sesión.
5. **Subir el nivel de log de `AccessDenied` a `warning`/`error` específicamente en
   `_terminate_marked_processes`/`_suspend_marked_processes`** (B1), dejando `debug` solo en los
   colectores de lectura. Costo bajo.
6. **Validación mínima de tipo en `verdict`** (S2) antes de leer `accion_id`/`nivel_sugerido` —
   defensa en profundidad de bajo costo, aunque el fail-safe actual ya cubre el caso.
7. **Extraer el filtro de selección de proceso a un helper compartido** (M2) — mantenibilidad,
   sin urgencia funcional.
8. **Cobertura de test para `enforcement.py`** (M1) — el ítem de mayor costo, pero el que más
   valor a largo plazo tiene dado que es el módulo con privilegios reales sobre el SO y cero
   cobertura hoy.
9. Sin acción recomendada, solo a confirmar con el autor si son intencionales: `api_key` vía
   `--api-key` (S4) y `DEMO_ROOT` no override-able (B2).
