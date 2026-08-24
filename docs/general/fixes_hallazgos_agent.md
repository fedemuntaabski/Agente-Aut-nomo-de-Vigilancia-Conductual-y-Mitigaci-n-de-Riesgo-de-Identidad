# Fixes — hallazgos de auditoría agent (RNF-06 ext., S1, S1b, S2, S3, B1, M3, B2)

Implementación de los fixes priorizados en
`docs/general/auditoria_seguridad_mantenibilidad_agent.md`, rama `feature/auditoria-agent`, sin
commit ni push (el autor revisa el diff manualmente desde VS Code). Fuera de alcance, sin tocar
por decisión explícita del autor: P1/M2 (barridos triplicados de `psutil`, filtro de proceso
triplicado) y S4 (`--api-key` por CLI).

## Qué se cambió

### `agent/enforcement.py`

- **`RevertOutcome`** (línea 82, dataclass nuevo junto a `EnforcementPolicy`): `actions: list[str]`
  + `ok: bool = True`. Único mecanismo nuevo introducido; reemplaza `list[str]` como tipo de
  retorno de `revert()` y `resume_suspended_processes()` — únicos dos callers en todo el repo son
  `main.py` (confirmado por grep), así que no rompe nada más.
- **`revert()`** (línea 187): ahora devuelve `RevertOutcome`. "Nada que hacer" (`protected_path`
  no existe) y dry-run siguen con `ok=True`; el fallo de `icacls` (bloque `except` ya existente)
  pasa de `return []` a `RevertOutcome([], ok=False)` — este es el fix núcleo de RNF-06/S1b.
- **`_save_suspended_state`** (línea 345): cambia de `-> None` a `-> bool`. `True` si el
  `write_text` corrió sin excepción, `False` si cayó en el `except OSError` (que sigue logueando
  igual que antes, sin cambios de mensaje).
- **`_suspend_marked_processes`** (línea 276): sin cambio de firma (sigue `-> list[str]`, cero
  ripple hacia `_do_suspend`/`_apply_accion`/`apply()`). Si `_save_suspended_state` devuelve
  `False` tras suspender procesos reales, agrega al mismo `list[str]` una entrada
  `"ADVERTENCIA: suspendido(s) SIN registro recuperable (...)"` (línea 329) con el detalle de qué
  ejecutables quedaron sin registro — llega a `handle_signal` (`main.py`), que ya loguea cada
  acción a `warning`.
- **`resume_suspended_processes`** (línea 355): ahora devuelve `RevertOutcome`. `ok=False` si
  algún `psutil.Error` real ocurre reanudando, o si el `_save_suspended_state(pendientes)` final
  (dentro del propio `--revert`) falla — este es el punto exacto donde Fix 2 alimenta a Fix 1.
- **B1**: nivel de log `debug`→`warning` en el bloque
  `except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess, OSError)` de
  `_terminate_marked_processes` (dentro de la función en línea 234) y `_suspend_marked_processes`
  (línea 276) — mismo mensaje, sin cambios en los colectores de solo lectura de `collectors.py`.

### `agent/main.py`

- **Bloque `--revert`** (`if args.revert:`, línea 249): usa `revert_outcome.ok` y
  `resume_outcome.ok`; envuelve los dos `unlink(missing_ok=True)` de los override files en
  try/except `OSError` (mismo patrón que ya usa `main()` para `ValueError`/
  `requests.RequestException`), marcando `ok=False` si falla la limpieza. `return 0 if ok else 1`.
- **`handle_signal`** (línea 163): tras leer `nivel`/`accion_id` del verdict (líneas 175, 178),
  valida `isinstance(..., str)` — si no lo es, loguea `warning` distinguiendo explícitamente
  "tipo inesperado" (del lado del contrato HTTP) de "accion_id desconocida" (que sigue siendo el
  log ya existente en `enforcement.py:_apply_accion` para un string reconocido pero inválido), y
  cae a `None` para que el fail-safe existente de `Enforcer.apply` se aplique sin cambios.

### `agent/config.py`

- **Fix 3 (S3)**: en `AgentConfig.validate()`, nuevo loop de contención `DEMO_ROOT` sobre
  `watch_dirs` (mismo mecanismo — `resolve()` + `not in (resolved, *resolved.parents)` — que ya
  usaba `protected_path`), insertado después del chequeo de "vacío" y **antes** del bloque
  `auto_create_dirs` que hace `mkdir`. Mensaje: `"watch_dir debe estar dentro de {DEMO_ROOT},
  recibido {resolved}"` (línea 178).
- **Fix 7 (B2)**: `DEMO_ROOT` pasa de constante directa a `_resolve_demo_root()` (línea 23),
  evaluada una sola vez al importar el módulo (antes de que se deriven
  `DEFAULT_WATCH_DIR`/`DEFAULT_PROTECTED_PATH`/etc.). Sin `AGENT_DEMO_ROOT`: comportamiento
  idéntico a hoy. Con la env var seteada y no absoluta: `ValueError` al importar el módulo (ver
  "Sorpresa" abajo). Con la env var válida: `logger.warning("DEMO_ROOT override por
  AGENT_DEMO_ROOT: ...")`, nivel WARNING explícito, imposible de no notar en el log de arranque.

## Tests nuevos — `agent/tests/` (no existía el directorio)

`agent/tests/test_enforcement_revert.py` (Fix 1, Fix 2) y `agent/tests/test_config_demo_root.py`
(Fix 3, Fix 7), mismo estilo que `api/tests/` (funciones sueltas, `assert` plano, sin clases,
`sys.path.insert` manual). Corridos con `python -m pytest agent/tests/ -v`:

```
agent/tests/test_config_demo_root.py::test_watch_dir_fuera_de_demo_root_falla_sin_crear_carpeta PASSED
agent/tests/test_config_demo_root.py::test_agent_demo_root_relativo_falla_arranque PASSED
agent/tests/test_config_demo_root.py::test_agent_demo_root_valido_loguea_warning PASSED
agent/tests/test_config_demo_root.py::test_agent_demo_root_sin_env_var_es_default PASSED
agent/tests/test_enforcement_revert.py::test_revert_falla_si_icacls_falla PASSED
agent/tests/test_enforcement_revert.py::test_revert_nada_que_hacer_no_es_fallo PASSED
agent/tests/test_enforcement_revert.py::test_save_suspended_state_devuelve_false_si_falla_escritura PASSED
agent/tests/test_enforcement_revert.py::test_resume_falla_si_save_suspended_state_falla PASSED
agent/tests/test_enforcement_revert.py::test_suspend_marca_advertencia_si_save_falla PASSED
agent/tests/test_enforcement_revert.py::test_revert_ok_pero_resume_falla_exit_code_1 PASSED
agent/tests/test_enforcement_revert.py::test_revert_falla_pero_resume_ok_exit_code_1 PASSED
agent/tests/test_enforcement_revert.py::test_revert_y_resume_ok_exit_code_0 PASSED

12 passed in 1.75s
```

Cobertura frente al mínimo pedido:
- **Fix 1**: `test_revert_ok_pero_resume_falla_exit_code_1` y
  `test_revert_falla_pero_resume_ok_exit_code_1` — exit code `1` con cualquiera de los dos
  mecanismos fallando solo, no ambos. `test_revert_y_resume_ok_exit_code_0` confirma el camino
  feliz sigue en `0`.
- **Fix 2**: `test_save_suspended_state_devuelve_false_si_falla_escritura` (unit directo) +
  `test_suspend_marca_advertencia_si_save_falla` (confirma el string de advertencia en el
  resultado agregado, con un proceso fake realmente "suspendido" vía mock de `psutil`) +
  `test_resume_falla_si_save_suspended_state_falla` (confirma que alimenta a `RevertOutcome.ok`
  durante `--revert`).
- **Fix 3**: `test_watch_dir_fuera_de_demo_root_falla_sin_crear_carpeta` — `ValueError` y la
  carpeta fuera de `DEMO_ROOT` no se crea.
- **Fix 7**: `test_agent_demo_root_relativo_falla_arranque` (falla con env var relativa) +
  `test_agent_demo_root_valido_loguea_warning` (override válido, WARNING logueado) +
  `test_agent_demo_root_sin_env_var_es_default` (sin la env var, default intacto).

## Validación

- `agent/tests/`: **12/12 passed**.
- `api/tests/test_drift_service.py` (sin dependencia de TensorFlow): **5/5 passed**, sin
  regresión — ningún fix toca `api/`.
- `api/tests/test_hybrid_service_backdated.py`: falla en collection, **pre-existente, no
  relacionado con estos fixes** — ver "Sorpresas" abajo.
- `python -m agent.main --help`: el módulo importa y el CLI arranca sin error con el
  comportamiento default (sin `AGENT_DEMO_ROOT` seteada).

## Sorpresas encontradas en el camino

1. **`api/tests/test_hybrid_service_backdated.py` no corre en este entorno, por una causa ajena a
   esta sesión**: falla en el import chain `app.scoring.artifacts` → `scripts/_audit_common.py` →
   `tensorflow.keras.models` → ... → `AttributeError: np.complex_ was removed in the NumPy 2.0
   release`. Es una incompatibilidad entre la versión de TensorFlow instalada y NumPy 2.0 en este
   venv, preexistente y completamente ajena a `agent/` — ningún fix de esta sesión toca `api/` ni
   sus dependencias. Se corrió `test_drift_service.py` (el otro archivo de `api/tests/`, sin
   dependencia de TensorFlow) como evidencia de que el entorno de test en sí funciona; sigue en
   verde. Vale que el autor lo confirme como un problema de entorno preexistente, no introducido
   acá.
2. **Fix 7 falla el arranque con un traceback no controlado, no con un `logger.error` + `return
   1` prolijo** — decisión consciente documentada ya en el plan: `DEMO_ROOT` es una constante de
   *módulo* de la que dependen otras constantes de módulo (`DEFAULT_WATCH_DIR`, etc.) evaluadas
   en el mismo `import agent.config`, antes de que `main()` tenga oportunidad de envolver nada en
   try/except. Con `AGENT_DEMO_ROOT` seteada a un valor relativo, `import agent.config` (y por lo
   tanto `import agent.main`) lanza `ValueError` sin capturar, terminando el proceso con
   traceback y el exit code default de Python (no `1` deliberado). Cumple literalmente lo pedido
   ("fallar el arranque con `ValueError`, no caer silenciosamente al default") pero de forma más
   ruidosa que el resto de los fixes. Si el autor prefiere un `return 1` prolijo acá también,
   requeriría reestructurar cómo se computan las constantes derivadas de `DEMO_ROOT` (volverlas
   funciones/properties evaluadas más tarde) — cambio de mayor alcance, no aplicado en esta
   sesión sin confirmación explícita.
3. `python -m agent.main --help` imprime varias advertencias `python-dotenv could not parse
   statement starting at line N` al arrancar — preexistente (viene de `load_dotenv()` en
   `config.py:17`, sin cambios de esta sesión) contra el `.env` real del repo, no introducido por
   estos fixes.

## No tocado (fuera de alcance de esta sesión)

- P1 (tres barridos de `psutil.process_iter()`) y M2 (filtro de proceso triplicado) — quedan para
  una sesión aparte, después de que estos fixes tengan tests (ya los tienen, pero P1/M2 no fueron
  pedidos en esta ronda).
- S4 (`--api-key` por CLI) — decisión del autor, riesgo aceptado, no es hallazgo a resolver.
