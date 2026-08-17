# Sesión 35 — Por qué aparecen varias filas "alto"/"crítico" con terminar_procesos antes del cierre real (Escena 2)

Fecha: 2026-08-17. Pedido: el autor corrió `demo_exfil.py` (Escena 2) **a
propósito sin `--dry-run-enforcement`** (enforcement real, una sola vez) y
vio en el dashboard varias filas seguidas en nivel "alto" con
`accion_id=terminar_procesos` antes de que el proceso finalmente se
cerrara. No se tocó `hybrid_service.py` ni ninguna constante de negocio en
esta sesión.

## 1. Hallazgos por lectura de código (sin necesidad de repro)

### 1.1. No hay debounce específico para `terminar_procesos`

`_do_terminate` es un pass-through puro (`agent/enforcement.py:147-148`):
```python
def _do_terminate(self) -> list[str]:
    return self._terminate_marked_processes()
```
Contraste directo con `_do_deny` (`enforcement.py:153-163`), que sí tiene
guard (`_deny_vigente()` / `_deny_abandonado`) para no reintentar en cada
evento. `docs/agente/arquitectura_agent.md:697-701` ya documenta la misma
ausencia de guard para `suspender_proceso` — mismo hueco de diseño, ya
conocido, no nuevo.

El loop principal (`agent/main.py:214-219`) llama `enforcer.apply()` de
forma incondicional en cada señal aceptada por el `Debouncer`, que solo
dedupe por `dedup_key` de la señal origen y cap de eventos/min
(`agent/collectors.py:74-102`) — **no** rastrea "esta acción ya se
intentó". Mientras la API siga devolviendo `nivel=alto`/`critico` con
`accion_id=terminar_procesos` (o `terminar_y_denegar`) en eventos
sucesivos, el agente vuelve a barrer procesos en cada uno, sin memoria de
intentos previos.

### 1.2. Matching y terminación — mecanismo (`enforcement.py:221-244`)

Match = mismo usuario del SO + PID propio excluido + substring de
`policy.process_markers` sobre `cmdline()` unida. Luego:
```python
proc.terminate()
try:
    proc.wait(timeout=3)
except psutil.TimeoutExpired:
    proc.kill()
logger.warning("Proceso terminado por politica: %s", label)
```
Loguea éxito incondicionalmente después de ese bloque, sin re-verificar
tras `kill()`.

### 1.3. Descartado — proceso auxiliar como causa de múltiples targets

`_lanzar_auxiliar()` (`scripts/demo_exfil.py:88-95`) sí lanza un
subproceso nuevo por ciclo (`python -c "import time; time.sleep(2.5)"`),
pero su cmdline no contiene el marcador `"demo_exfil"` — el enforcement de
`terminar_procesos` nunca lo toca directamente vía `process_markers` (si
genera `app_disabled`, es por `AppAccessCollector`/`app_markers`, un
mecanismo distinto — ver 2.2).

### 1.4. Descartado — auto-match del propio agente

PID propio excluido explícitamente antes del filtro de marcador
(`enforcement.py:223-224`), documentado también en el docstring del
módulo (`enforcement.py:26-28`).

### 1.5. Hipótesis a confirmar con repro

El `except` que envuelve cada vuelta del `for proc in
psutil.process_iter()` (`enforcement.py:245-246`) cubre TODA la
iteración de ese proceso, incluida la lectura de `cmdline()`/`username()`,
y solo loguea a nivel **DEBUG**. El logger raíz del agente se configura
en INFO por defecto (`agent/main.py:235`, sin flag `--log-level`/
`--verbose`). Hipótesis: un fallo transitorio de lectura
(`AccessDenied`/`OSError`) al leer el cmdline del proceso correcto en una
vuelta puntual del barrido lo saltearía silenciosamente sin rastro visible
en el log actual, explicando reintentos fallidos previos al cierre real.

## 2. Repro — una sola corrida real (acordada explícitamente antes de correrla)

uid de prueba dedicado `demo-pfi-repro35` (no `demo-pfi`, para no pisar
datos ya usados). Logger del agente elevado a **DEBUG** sin tocar código
fuente: wrapper temporal en el scratchpad de la sesión que llama
`logging.basicConfig(level=logging.DEBUG, handlers=[...])` **antes** de
`from agent.main import main` — como `_configure_logging`
(`agent/main.py:235`) usa `logging.basicConfig()` sin `force=True`, es
no-op si el root logger ya tiene handlers, así que el nivel DEBUG puesto
antes prevalece durante toda la corrida.

Comando real (agente, enforcement real, sin `--dry-run-enforcement`):
```
.venv/Scripts/python.exe <wrapper_debug.py> <log_file> --uid demo-pfi-repro35 --country AR --hora-simulada 11 --api-url http://127.0.0.1:8001
```
Comando real (script, mismos parámetros que la Escena 2 documentada):
```
.venv/Scripts/python.exe scripts/demo_exfil.py --ciclos 15 --pausa 1.2 --vpn RU --vpn-desde-ciclo 4 --uid demo-pfi-repro35 --api-url http://127.0.0.1:8001 --no-notify --no-abrir-navegador --no-abrir-explorer
```

### 2.1. Resultado — hipótesis 1.5 NO confirmada; hipótesis 1.1 confirmada y suficiente

Para este uid (fresco, sin historial — a diferencia de `demo-pfi`,
calibrado en sesiones previas), el nivel saltó directo a `crítico` desde
el primer evento posterior a activar VPN, sin pasar por `alto` (0
coincidencias de `nivel=alto` en todo el log; discrepancia de calibración
por uid ya documentada en `sesiones_32.md`/`sesiones_34.md`, no es un
hallazgo nuevo).

Secuencia real (`agent_repro35.log`):
```
11:43:18,303 - file_created -> score=98.33 nivel=critico accion_id=terminar_y_denegar
11:43:18,326 - WARNING - Proceso terminado por politica: python.exe (pid=8504)
11:43:18,372 - WARNING - Acceso denegado a C:\PFI_DEMO\confidencial para DESKTOP-PA0IFF4\User
11:43:18,372 - WARNING - ENFORCEMENT (terminar_y_denegar): proceso terminado python.exe (pid=8504)
11:43:18,372 - WARNING - ENFORCEMENT (terminar_y_denegar): acceso denegado a C:\PFI_DEMO\confidencial
11:43:18,969 - file_deleted     -> score=98.33 nivel=critico accion_id=terminar_y_denegar
11:43:19,594 - app_disabled     -> score=98.33 nivel=critico accion_id=terminar_y_denegar
11:43:20,214 - app_disabled     -> score=98.31 nivel=critico accion_id=terminar_y_denegar
11:43:20,825 - app_disabled     -> score=98.28 nivel=critico accion_id=terminar_y_denegar
11:43:21,450 - app_disabled     -> score=98.25 nivel=critico accion_id=terminar_y_denegar
11:43:22,066 - app_disabled     -> score=98.23 nivel=critico accion_id=terminar_y_denegar
11:43:22,694 - app_disabled     -> score=98.23 nivel=critico accion_id=terminar_y_denegar
```
Sin ninguna línea `"Proceso no accesible durante el barrido"` para
`pid=8504` en ningún momento — el barrido lo encontró y terminó **en el
primer intento**, 23ms después del evento que disparó `crítico`
(`demo_exfil.py` murió en pleno `[04] copiando registros...`, exit code
15 — kill duro, confirmado por el propio stdout del script). La hipótesis
del "swallow silencioso en DEBUG" (1.5) no se manifestó en esta corrida:
no hizo falta, porque el primer intento ya tuvo éxito.

**Lo que sí quedó confirmado y es la explicación completa y suficiente**:
después del kill exitoso, **7 eventos más** (file_deleted + 6×app_disabled,
en ~4.4s) siguieron llegando — generados por `FileSystemCollector` sobre
archivos residuales del mismo burst y por `AppAccessCollector` sobre el
apagado de subprocesos auxiliares de ciclos previos — todos con
`nivel=critico`/`accion_id=terminar_y_denegar` todavía sugerido por la
API (el score decae gradualmente, no cae de golpe), y el agente
**re-intentó el barrido en cada uno** (sin debounce, hallazgo 1.1). Como
ya no había proceso que matchee, esos reintentos no generaron ninguna
línea `ENFORCEMENT` nueva (lista vacía, sin log) — pero el **dashboard sí
mostró esas 7 filas adicionales con el mismo `accion_id` sugerido**,
indistinguibles a simple vista de reintentos fallidos previos al cierre.

**Conclusión**: el patrón "varias filas alto/crítico + terminar_procesos
alrededor de un único cierre real" es producto directo de la ausencia de
debounce (1.1), sin necesidad de que el primer intento de kill haya
fallado. En esta corrida las filas repetidas ocurrieron **después** del
cierre real; en la corrida original del autor pueden haber ocurrido
**antes** (intentos fallidos, hipótesis 1.5, no descartada a nivel de
código pero no reproducida acá) — ambos son síntomas del mismo hueco de
diseño y el diagnóstico central no cambia: no hay forma de distinguir,
mirando solo el dashboard, un reintento que sí mató el proceso de uno que
no.

## 3. Efectos colaterales de la corrida real — pendientes de revertir

El kill es un `TerminateProcess` duro (vía `psutil.terminate()` en
Windows): el bloque `finally` de `demo_exfil.py:225-230` **nunca corrió**,
así que quedaron 3 cosas sin revertir tras esta corrida:

1. **`notif_niveles`** (`GET /config/notificaciones`) quedó en
   `{bajo:false, medio:false, alto:false, critico:false}` — el estado
   "MODO ENSAYO" de `--no-notify` (`demo_exfil.py:189-196`), nunca
   restaurado al valor original porque el proceso murió antes de llegar al
   `finally`. El valor original real **se perdió** (vivía en una variable
   local del proceso muerto) — no hay forma de recuperarlo exacto.
   Propuesta pendiente de confirmación del autor: restaurar al default de
   código (`api/app/scoring/config_store.py:157`,
   `NOTIF_NIVELES_DEFAULT = {bajo:False, medio:True, alto:False,
   critico:False}`), dejando explícito que es best-effort, no
   necesariamente el valor exacto previo a esta sesión.
2. **ACL denegada** sobre `C:\PFI_DEMO\confidencial` (la rama
   `terminar_y_denegar` sí llegó a aplicar `_deny_path`).
3. **Overrides de VPN activos** bajo `DEMO_ROOT`
   (`country_override.txt`/`islocalip_override.txt`, escritos por
   `demo_exfil.py:217-218` al llegar al ciclo 4).

Para 2 y 3, el camino ya documentado es `python -m agent.main --revert`.
Para 1, el `PUT /config/notificaciones` de restauración fue bloqueado por
el clasificador de permisos del entorno (correctamente: es config global
compartida que puede disparar emails reales) — **queda pendiente de
confirmación explícita del autor antes de ejecutarse**. Ninguna de las
tres cosas se revirtió todavía al cerrar esta sesión.

## 4. Recomendación para lo que sigue

No se propone fix de código en esta sesión (no se pidió, y el hallazgo
1.1 es el mismo hueco de diseño ya documentado para `suspender_proceso`
en `docs/agente/arquitectura_agent.md` — se deja como hallazgo, no como
bug a corregir sin pedido explícito).

Para cualquier ensayo posterior de cualquier escena, volver a
`--dry-run-enforcement` (ya validado y documentado en
`manual_grabacion_6_escenas.md`) salvo pedido explícito en contrario. La
decisión de si la toma final grabada usa enforcement real o dry-run queda
a confirmar por el autor con este diagnóstico en mano.

## Archivos/estado tocados en esta sesión

- Ninguna modificación de código (`agent/`, `api/`, `scripts/`): sesión
  de solo lectura + una corrida real de repro.
- `docs/general/sesiones_35.md` (este documento).
- Estado real dejado pendiente de limpieza (sección 3): `notif_niveles`
  global, ACL de `C:\PFI_DEMO\confidencial`, overrides de VPN bajo
  `DEMO_ROOT`, todos ligados al uid de prueba `demo-pfi-repro35` (no
  afecta `demo-pfi`).

## Verificación corrida

Repro contra API real (Redis real, Postgres real, `redis_modo:"real"`
confirmado antes de empezar) + agente real con enforcement real (única
corrida real de la sesión, acordada antes de ejecutarla). Log DEBUG
completo capturado y citado arriba. No se corrió
`scripts/run_regression_test.py` — ningún cambio de esta sesión tocó
`hybrid_service.py` ni ninguna constante de negocio.
