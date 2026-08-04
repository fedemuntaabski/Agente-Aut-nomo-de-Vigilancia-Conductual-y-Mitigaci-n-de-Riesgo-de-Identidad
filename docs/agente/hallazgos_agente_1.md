# Hallazgos y changelog de sesión — agente (PEP), serie 1

Historial de hallazgos y cambios puntuales sobre `agent/` que no forman parte del relevamiento de arquitectura vigente (`arquitectura_agent.md`) ni de los changelogs de ronda (`ronda1_agente_cambios.md`, `ronda2_agente_cambios.md`). Consolidado desde `docs/general/` en la reorganización de 2026-08-04 — contenido íntegro, no resumido; ver `docs/general/sesiones_1.md` para el mapa completo viejo→nuevo de esa reorganización.

## 1. Agente exigía crear `C:/PFI_DEMO` a mano (2026-08-03)

**Resuelto** (opción elegida: auto-crear vía flag opt-in, no por defecto):
- Nueva env var `AGENT_AUTO_CREATE_DEMO_DIR=1`: si está seteada, `AgentConfig.validate()` crea `watch_dir`/`protected_path` con `mkdir(parents=True)` — pero solo después de pasar el chequeo de blast radius existente (deben resolver dentro de `DEMO_ROOT`), sin relajar esa guarda.
- Sin la env var, comportamiento sin cambios: aborta, pero ahora el mensaje de error incluye el comando `mkdir` exacto a correr.
- Documentado en README, sección "Variables de entorno > Agente".

## 2. isLocalIP real (RF-01, CU-01) — 2026-08-03

### Qué estaba mal

`EventFactory.build()` en `agent/collectors.py:377` emitía `"isLocalIP": True` como literal fijo, sin ningún cálculo — señalado en la auditoría de requerimientos (ver `docs/general/sesiones_1.md`, hallazgo RF-01).

### Diseño elegido: detección real + override dedicado para demo

Se combinaron las dos opciones evaluadas, no una sola:

- **Detección real por defecto** (`detect_real_is_local_ip` en `agent/collectors.py`): enumera las interfaces de red locales vía `psutil.net_if_addrs()` (ya era dependencia del proyecto) y devuelve `True` si alguna dirección IPv4 cae dentro de los rangos RFC1918 (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`), vía el módulo estándar `ipaddress` (sin dependencia nueva). Fail-open a `True` si no hay ninguna interfaz o hay un error, mismo criterio que el resto del agente.
- **Override dedicado para demo** (`resolve_is_local_ip` / `is_local_ip_provider`, mismo archivo): archivo `islocalip_override.txt` en `C:/PFI_DEMO/`, mismo patrón 1:1 que `country_override.txt`/`resolve_country` ya existente. Sin override, cae al valor real calculado.

**Por qué la combinación y no una sola opción**: una detección real pura casi siempre da `True` en la práctica — una red hogareña también usa rangos privados — así que sola no hubiera mostrado variación real en la demo. Un override puro (sin ningún cálculo detrás) no cumple con el requisito explícito de que el campo refleje un valor real. La combinación da un default genuinamente calculado *y* la misma palanca de control reproducible que ya existe para país.

No existe en el repo ningún concepto de "rango de red corporativa" propio — se confirmó por grep en `agent/`, `api/`, `scripts/` antes de implementar. Se usaron los tres rangos RFC1918 citados en el pedido como criterio de "red local".

### Cambios (código)

- `agent/collectors.py`: `detect_real_is_local_ip()`, `resolve_is_local_ip()`, `is_local_ip_provider()` (junto a `resolve_country`/`country_provider`); `EventFactory.__init__`/`.build()` ahora usan el provider en vez del literal.
- `agent/config.py`: `ISLOCALIP_OVERRIDE_FILE` (constante) y `is_local_ip_override_file` (campo de `AgentConfig`).
- `agent/main.py`: wireado en `run()` al construir `EventFactory`; `--revert` ahora también limpia `islocalip_override.txt`; el log INFO por evento (`handle_signal`) agrega `isLocalIP=%s` para poder verificar el valor por evento sin loguear el payload completo.
- `scripts/demo_exfil.py`: cuando se activa `--vpn` en el ciclo indicado, además de escribir el país simulado, ahora también escribe `"false"` en `islocalip_override.txt` — narrativa: salir por VPN implica salir de la red corporativa. No se agregó flag CLI nuevo, reutiliza el mismo trigger de ciclo.
- `scripts/ensayo_demo_pep.py:141` (hallazgo secundario de la misma auditoría, mismo patrón hardcodeado): se ajustó con el mismo criterio narrativo — `isLocalIP` sigue a la variable `local`, que pasa a `False` cuando se activa el marcador `__vpn__` del guion.

### Verificación end-to-end

Housekeeping antes de arrancar: puerto 8001 libre, `C:/PFI_DEMO/confidencial` vacía, sin `country_override.txt` ni `islocalip_override.txt` previos.

Corrido en 3 procesos separados: API en :8001, `python -m agent.main --uid demo-pfi --country AR --api-key ASD --dry-run-enforcement --log-file docs/logs/agent_islocalip_fix_dryrun.log`, `python scripts/demo_exfil.py --ciclos 14 --pausa 1.2 --vpn RU --vpn-desde-ciclo 7`.

Resultado (`docs/logs/agent_islocalip_fix_dryrun.log`):

```
2026-08-03 23:24:42,856 - INFO - login_successful -> score=88.06... nivel=alto cobertura=parcial accion_id=terminar_procesos isLocalIP=True
...
2026-08-03 23:25:38,879 - INFO - file_created -> score=70.73... nivel=alto cobertura=completa accion_id=terminar_procesos isLocalIP=False
```

- **Distribución de valores**: 60 eventos con `isLocalIP=True` (ciclos 1-6, antes del VPN), 72 eventos con `isLocalIP=False` (ciclos 7-14, desde que se activa el VPN) — ambos valores presentes, como pedía la verificación.
- **`nivel_sugerido`/`accion_id` sin cambio de comportamiento**: la escalada a `nivel=critico` / `accion_id=terminar_y_denegar` ya ocurre a las 23:25:10, *antes* de que se active el VPN (23:25:38) — con `isLocalIP=True` todavía. Confirma que la dinámica de score sigue guiada por el patrón de eventos, no por `isLocalIP` (que de hecho no tiene ningún consumidor en `api/app/scoring/` — se aceptaba en `EventoIn` pero ningún módulo de scoring lo leía, confirmado por grep antes y después del fix).
- Niveles observados en la corrida completa: 68 `alto`, 53 `critico`, 11 `medio`.
- `demo_exfil.py` terminó con exit 0 ("el agente no intervino", esperado en dry-run).
- `--revert` limpió ambos archivos de override (`country_override.txt` e `islocalip_override.txt`) y restauró el ACL. `C:/PFI_DEMO/confidencial` quedó vacía al cierre.

## 3. Default de `max_events_per_minute` subido 40 → 180 (2026-08-03)

Contexto completo del ensayo que motivó el cambio (no-determinismo entre corridas causado por el `Debouncer` descartando eventos distinto según timing) en `docs/general/sesiones_2.md`.

`agent/config.py`, constante `DEFAULT_MAX_EVENTS_PER_MINUTE`, consumida por `AgentConfig.max_events_per_minute` (`agent/config.py:83`) y por `--max-events-per-minute` en `agent/main.py:80-81` (`default=defaults.max_events_per_minute`).

Cambiado 40 → **180**. Razón: 4.5x el default viejo, margen holgado sobre el volumen real que generó `demo_exfil.py` en los ensayos previos (<300/min, 0 descartes con tope en 300), sin llegar al valor "sin límite real" usado como control del experimento. No se encontró en el código ninguna razón para preferir otro número (el debouncer no depende de este valor para otra cosa que el tope global).

Comentario agregado en `agent/config.py` arriba de la constante, con referencia al ensayo de rate-limit.

Verificación de sintaxis: `python -c "import ast; ast.parse(...)"` sobre `agent/config.py` y `agent/main.py` → OK. El flag `--max-events-per-minute` sigue funcionando como override.

**Confirmado end-to-end en sesión posterior**: con el nuevo default y **sin** pasar el flag, `demo_exfil.py --ciclos 14` no disparó ni un `Tope de...` (0 ocurrencias) — el objetivo quedó validado, no solo en teoría.

## 4. RF-11 — lado agente (confirmación de ejecución a la API) — 2026-08-03

Contexto completo del RF-11 (contrato del endpoint, decisiones de diseño) en `docs/api/hallazgos_api_1.md` — esta entrada cubre específicamente el lado del agente que llama al endpoint.

- `agent/enforcement.py`: `Enforcer.dry_run` pasó a ser property de solo lectura (antes era `_dry_run` privado).
- `agent/api_client.py`: `ScoringClient.confirmar_accion(uid, accion_id, estado, detalle, timestamp)`.
- `agent/main.py`: `_estado_confirmacion()`, `_confirmar_accion()`, y en `handle_signal()` — tras aplicar el enforcement, si `not enforcer.dry_run and accion_id in ACCIONES_CONFIRMABLES`, llama a `_confirmar_accion`.

**Estado `ejecutado` vs `fallido` — limitación conocida**: `Enforcer.apply()` devuelve una lista vacía tanto si la acción falló de verdad (ej. `icacls` tiró error) como si ya estaba aplicada de antes (idempotencia, ej. la carpeta ya estaba denegada). El agente no distingue ambos casos hoy, así que reporta `fallido` para los dos (`agent/main.py:136-140`, `_estado_confirmacion()`). Documentado como limitación aceptada para el alcance del PFI, no un bug — separar ambos casos requeriría que `Enforcer` devuelva algo más rico que `list[str]`, cambio de superficie mayor no pedido.

Validación inicial (2026-08-03), sin ejecutar enforcement real: script mockeado (`unittest.mock`, corrido una vez y descartado) que reemplaza `Enforcer`/`ScoringClient` por `MagicMock`. 14 checks pasaron, incluido el caso "modo real + `accion_id` concreta pero `Enforcer.apply()` devuelve `[]` → llama con `estado=fallido`". No fue posible validar el flujo end-to-end real con un `terminar_procesos`/`icacls` real ejecutándose esa sesión — quedó explícitamente para una sesión futura con autorización de cruzar ese límite.

## 5. Validación end-to-end con enforcement REAL (2026-08-04, primera vez en el proyecto)

Continuación directa del punto 4 — sesión con autorización explícita para correr el agente SIN `--dry-run-enforcement` (única vez en el proyecto hasta la fecha). Ver `docs/general/sesiones_3.md` para el detalle completo de esta sesión (Parte A del plan de pre-entrega del 50%).

Resumen de lo confirmado con ejecución real:

- El score saltó directo de `medio` a `critico` (98.35) sin pasar por `alto` como paso intermedio observable.
- `Enforcer` ejecutó `terminar_y_denegar` de verdad: terminó el proceso `demo_exfil.py` real (marcador `demo_exfil` en cmdline — nota operativa: el marcador matchea por substring de cmdline, así que también coincide con cualquier proceso wrapper cuya línea de comandos contenga literalmente "demo_exfil", no solo el intérprete Python final) y denegó `C:\PFI_DEMO\confidencial` vía `icacls` real (ACE `FEDE-PC\FEDE:(N)` confirmado con `icacls` antes de revertir).
- El agente llamó `POST /usuarios/demo-pfi/confirmar-accion` (RF-11) con el resultado real, sin errores — `estado=ejecutado` (el caso `actions=[]` de la limitación del punto 4 no se dio en esta corrida particular, porque el enforcement fue aplicado desde cero, no repetido sobre un estado ya denegado).
- **Hallazgo nuevo, real, no documentado antes**: la denegación de carpeta alcanza también al propio agente — pierde acceso a su propia carpeta vigilada hasta el `--revert` (`ERROR - Sin acceso a C:\PFI_DEMO\confidencial: la denegacion del enforcement alcanza tambien al agente`). Comportamiento esperado por diseño (la ACL se aplica a nivel de usuario del SO, no solo al proceso atacante), pero es la primera vez que se observa en ejecución real — con dry-run nunca se manifiesta porque no se llega a aplicar el `icacls` real.
- `python -m agent.main --revert` restauró el ACL exacto de baseline, confirmado con `icacls` antes/después.

Este mismo comportamiento (salto directo a `critico` cruzando el límite duro sin aviso previo) ya se había observado una vez antes, sin autorización explícita para esa acción puntual, en el ensayo E2E del 2026-08-03 — ver `docs/general/sesiones_2.md`, incidente documentado y resuelto en su momento con `--revert` autorizado ad hoc. La corrida de 2026-08-04 es la primera vez que ese mismo comportamiento se ejercita con autorización previa y explícita para todo el alcance de la acción.
