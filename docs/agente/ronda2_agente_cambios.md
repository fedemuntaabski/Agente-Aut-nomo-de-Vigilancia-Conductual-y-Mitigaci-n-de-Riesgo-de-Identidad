# Ronda 2 — agent/: cierre de huecos de la Descripción del PFI

Registro de lo realizado en esta ronda de trabajo. A diferencia de los `arquitectura_*.md`
(snapshot del estado actual del código), este documento es un changelog: qué se hizo, por
qué, cómo se verificó, y qué queda abierto. No se actualiza para reflejar refactors
posteriores — para el estado actual del código, ver `arquitectura_agent.md`,
`arquitectura_api.md` y `arquitectura_frontend.md`.

> **Nota de actualización.** La ruta de artefactos que se menciona en "Fase 0" más abajo
> (`models/score_hibrido/isolation_forest.joblib`, `models/score_hibrido/lstm_threshold.pkl`)
> quedó desactualizada: hoy esos binarios viven en `scripts/models/` (la ejecución real
> descripta en el propio texto ya los generó ahí). El resto de este changelog se deja tal
> cual quedó escrito, como registro histórico. Ver
> [arquitectura_models.md](../models/arquitectura_models.md) para la ubicación y el desglose vigente
> de cada artefacto.

## Contexto

Ronda 1 ya había logrado: agente ejecuta `accion_id` de la API (no recalcula local),
`NetworkCollector` + `watch_dirs` configurables, logging rotado a archivo. Esta ronda
cierra 3 huecos reales contra la Descripción formal del PFI:

1. *"los administradores pueden ajustar los umbrales de confianza y definir qué acciones
   se ejecutan en cada caso"* — el mapeo nivel→`accion_id` estaba hardcodeado en
   `api/app/scoring/hybrid_service.py` (`ACCION_ID`), sin persistencia ni endpoint.
2. *"intentos de acceso a... recursos de red"* — `NetworkCollector` solo miraba
   conexiones de procesos ya marcados por `process_markers`, dependía de que la señal de
   proceso ya hubiera marcado sospechoso.
3. *"procesos ejecutados... aplicaciones"* — no había señal que distinguiera procesos
   asociados a herramientas típicas de exfiltración (compresores, sync a la nube, FTP,
   email).

Reglas fijas para toda la ronda: no tocar X-API-Key/TLS/IAM; no romper el guion de demo
(46 eventos, primer 'alto' #28, primer 'critico' #41); mostrar diff de `api/`/`frontend/`
antes de aplicar.

## Fase 0 — Prerrequisito de verificación

`scripts/ensayo_demo_pep.py` no arrancaba: faltaban en disco
`models/score_hibrido/isolation_forest.joblib` y `models/score_hibrido/lstm_threshold.pkl`.

- Los insumos intermedios ya existían (`data/feature/isoforest_features.parquet`,
  `data/feature/lstm_sequences.npy`), no hizo falta correr Fase1-3.
- `jupyter nbconvert --to notebook --execute --inplace scripts/Fase4_forest.ipynb` generó
  `scripts/models/isolation_forest.joblib` sin problemas.
- `scripts/Fase5_autoencoders.ipynb` dio timeout de celda a los 1800s (entrenamiento de
  60 épocas); se reejecutó con `--ExecutePreprocessor.timeout=-1` (sin límite), esa
  segunda corrida sí generó `scripts/models/lstm_threshold.pkl`.
- Baseline confirmado: `primer 'alto': evento #28`, `primer 'critico': evento #41`,
  `eventos totales: 46`. Ese baseline se repitió sin cambios después de cada tarea.
- Nota: `scripts/Fase4_forest.ipynb` quedó con diff (outputs/execution counts
  reejecutados) — ya estaba modificado antes de empezar esta sesión (no es un archivo
  que haya tocado a propósito, es efecto colateral de correrlo).

## Tarea 1 — Mapeo nivel→accion_id configurable

### api/

- **`config_store.py`**: `ACCIONES_REDIS_KEY`, `ACCIONES_VALIDAS` (los 4 valores
  conocidos: `alertar`/`terminar_procesos`/`denegar_carpeta`/`terminar_y_denegar`),
  `ACCIONES_DEFAULT` (el valor que antes vivía hardcodeado en `hybrid_service.py`),
  `get_acciones()`/`set_acciones()`/`_validate_acciones()` — mismo patrón exacto que
  `get_umbrales`/`set_umbrales` (persistido en Redis, fallback a default de módulo,
  validación antes de persistir).
- **`hybrid_service.py`**: se borró el dict `ACCION_ID` hardcodeado; `_mutate` ahora llama
  `get_acciones()[nivel_sugerido]` en cada evento.
- **`schemas.py`**: nuevo `AccionesConfig` (4 campos `str`, uno por nivel, sin validators
  propios — la validación real vive en `config_store._validate_acciones`, mismo patrón
  que `UmbralesConfig`).
- **`routes.py`**: `GET`/`PUT /config/acciones`, calco exacto de `/config/umbrales`,
  mismo tier de auth (`require_api_key`).

### agent/ — sin cambios de código

`Enforcer.apply()` ya ejecutaba `accion_id` tal cual llegaba de la API — no necesitó
tocarse. Verificado con un script ad-hoc contra `TestClient`: mismo nivel (`medio`),
`accion_id` cambió de `alertar` a `denegar_carpeta` después de `PUT /config/acciones`,
sin tocar el agente. Confirma que un cambio de mapeo del lado API se refleja solo.

Importante para quien retome esto: `scripts/ensayo_demo_pep.py` **no sirve** para
verificar este camino — su columna "acción del PEP" usa el fallback local
(`_alcanza`/`NIVEL_TERMINAR_PROCESO`/`NIVEL_DENEGAR_CARPETA`), nunca lee el `accion_id`
real de la respuesta HTTP.

### frontend/

Calco exacto del patrón `umbrales`/`ThresholdsForm`, sin lógica de contigüidad:
`types/schemas.ts` (`ACCION_ID_VALUES`, `AccionesConfigSchema`), `types/index.ts`
(`AccionesConfig`), `api/acciones.ts`, `hooks/useAcciones.ts`, `components/AccionesForm.tsx`
(4 `<select>`, uno por nivel), montado como tercera sección en `ThresholdsConfigPage.tsx`.
`tsc -b` y `oxlint` sobre los archivos nuevos/modificados: limpio.

### Nota de seguridad (no es un cambio de esta ronda, es una consecuencia)

`PUT /config/acciones` usa el mismo tier `require_api_key` que ya protegía (de forma
insuficiente, por diseño conocido) `/config/umbrales` — esa key la hornea Vite en el
bundle del frontend, no es secreto real. Antes, alguien con acceso a devtools podía
correr los umbrales; ahora, además, puede remapear directamente `critico` → `alertar`,
es decir desactivar el enforcement sin tocar los umbrales. `PUT /config/acciones`
**agrava** una superficie de escalación ya documentada, no introduce una nueva. No se
tocó nada de auth/IAM por regla explícita de esta ronda — queda igual de expuesto que
`/config/umbrales` ya estaba.

## Tarea 2 — NetworkCollector con scope ampliado

`agent/collectors.py`: `NetworkCollector` ahora acepta `scope="marked"` (default,
comportamiento original) o `scope="all"` (recorre conexiones de cualquier proceso del
usuario actual, no solo los marcados). De paso se corrigió que `_matched_pids()` no
excluía el PID propio (sí lo hacía `Enforcer._terminate_marked_processes`, pero
`NetworkCollector` no) — se agregó la exclusión para las dos ramas.

Límite de volumen: no se agregó mecanismo nuevo. El `Debouncer` ya envuelve todas las
señales de todos los colectores en el loop principal, con dedup por `dedup_key` y tope
global `max_events_per_minute` (default 40). Se expuso `--max-events-per-minute` como
flag de CLI (antes solo alcanzable construyendo `AgentConfig` a mano) para que
`--network-scope=all` en un entorno real pueda subir el tope sin editar código.

`agent/config.py`: `AgentConfig.network_scope`, validado en `validate()`.
`agent/main.py`: flags `--network-scope {marked,all}` y `--max-events-per-minute`.

Verificado: smoke test instanciando `NetworkCollector(scope="all")` y confirmando
exclusión de PID propio; `ensayo_demo_pep.py` sin cambios con el default.

**No verificado en este entorno**: no se corrió `--network-scope=all` contra una máquina
real con tráfico de red variado para observar volumen real — solo lectura de código e
instanciación aislada.

## Tarea 3 — AppAccessCollector

`agent/collectors.py`: nueva clase `AppAccessCollector`, calco estructural de
`ProcessCollector` pero con lista propia (`app_markers`, separada de `process_markers`)
y match **exacto** (no substring) contra el nombre de ejecutable de `psutil`.

`agent/config.py`: `DEFAULT_APP_MARKERS` (compresores: `7z.exe`/`winrar.exe`/`peazip.exe`;
sync a la nube: `dropbox.exe`/`onedrive.exe`/`googledrivesync.exe`/`megasync.exe`;
FTP/SFTP: `filezilla.exe`/`winscp.exe`/`psftp.exe`; email: `outlook.exe`/`thunderbird.exe`),
`AgentConfig.app_markers`.

`agent/main.py`: flag `--app-marker` (repetible), `AppAccessCollector` sumado a `sources`
en `run()`.

Reusa `app_enabled`/`app_disabled` (no un `type` nuevo) porque es la única traducción
válida al vocabulario CLUE-LDS de 44 tipos — un `type` fuera de ese vocabulario queda sin
codificar y el motor lo descarta, volviendo la señal inútil para el scoring.

**Limitación conocida, aceptada, no resuelta**: `AppAccessCollector` es señal *adicional*
a `ProcessCollector`, no lo reemplaza. Un ejecutable de la allowlist genera dos eventos
(`app_enabled`/`app_disabled`, uno por cada colector, `dedup_key` distinto) para la misma
apertura de proceso real — infla el conteo de esos tipos en el agregado diario que
alimenta al LSTM. Se aceptó en vez de acoplar `AppAccessCollector` a `ProcessCollector`
para deduplicar entre ellos (hubiera significado que `ProcessCollector` conozca la lista
de `AppAccessCollector`, rompiendo la separación que pide el punto 1 de la tarea).

**Hueco que queda abierto, no cubierto en esta ronda**: "intentos de acceso a sistemas"
en el sentido de autenticación contra otros hosts/recursos corporativos. Requeriría
integrarse con logs de autenticación (Windows Security Event Log, IAM) — fuera de
alcance por regla explícita de la ronda (no tocar IAM).

Verificado: smoke test con `--app-marker test.exe`, `AppAccessCollector` instanciado y
snapshot correcto; `ensayo_demo_pep.py` sin cambios (ningún marcador de demo está en
`DEFAULT_APP_MARKERS`).

## Tarea 4 (stretch) — Tarea programada de Windows

`scripts/install_agent_task.ps1` / `scripts/uninstall_agent_task.ps1`: registran/dan de
baja al agente como Tarea Programada de Windows (`schtasks`, `/sc onlogon`, `pythonw.exe`
sin consola).

**Bug real encontrado y corregido durante la verificación**: pasar el comando armado
(`cmd /c "cd /d ... && pythonw ..."`) directo al argumento `/tr` de `schtasks` rompía el
parseo (`Error: Argumento u opción no válido - "&&"`) por el quoting anidado al pasar por
PowerShell → `schtasks.exe` nativo. Se resolvió generando un wrapper `.cmd` en disco
(`scripts/run_agent_task.cmd`, regenerado en cada `install`) y apuntando `/tr` a su ruta
simple, sin comandos compuestos anidados.

**No se pudo verificar la creación real de la tarea en este entorno**: `schtasks /create`
devuelve "Acceso denegado" en la cuenta local (`fede-pc\fede`) incluso con el comando
`schtasks` más mínimo posible (`schtasks /create /tn X /tr cmd.exe /sc onlogon /f`, sin
ningún argumento de mi script) — confirma que es una restricción real de la
cuenta/máquina, no un bug del script. No se intentó elevar privilegios ni tocar políticas
locales. Pendiente: correr `scripts/install_agent_task.ps1` en una sesión con permisos y
confirmar con `schtasks /query /tn PFI-AgentePEP`.

`README.md`: nueva subsección "Arranque en segundo plano" con comando de
instalación/desinstalación y limitaciones explícitas (sesión del usuario, no servicio de
sistema, sin hardening anti-tamper — no es equivalente a un EDR real).

## Verificación de la demo (después de cada tarea)

`python scripts/ensayo_demo_pep.py`: `primer 'alto': evento #28`, `primer 'critico':
evento #41`, `eventos totales: 46` — sin cambios en ninguna de las 4 tareas.

`scripts/run_regression_test.py` falla por un CSV de reportes preexistente
(`reports/score_hibrido/ejemplos_decaimiento.csv`, ausente) — no relacionado con ningún
cambio de esta ronda, no se investigó más por estar fuera de alcance.

## Estado de la Descripción del PFI después de esta ronda

| Punto de la Descripción | Estado |
|---|---|
| "administradores pueden ajustar los umbrales de confianza" | Ya cubierto desde ronda anterior (`PUT /config/umbrales`). |
| "definir qué acciones se ejecutan en cada caso" | **Cerrado esta ronda** (`PUT /config/acciones`). |
| "procesos ejecutados" | Ya cubierto (`ProcessCollector`); reforzado esta ronda con `AppAccessCollector` para el subconjunto de apps de exfiltración. |
| "intentos de acceso a... recursos de red" | **Cerrado esta ronda** como sensor independiente (`--network-scope=all`); default sigue siendo el modo acotado. |
| "intentos de acceso a... aplicaciones" | **Cerrado esta ronda** de forma acotada (`AppAccessCollector`, allowlist de vigilancia). |
| "intentos de acceso a sistemas" (autenticación) | **Sigue sin cubrirse.** Requiere IAM/Windows Security Event Log, fuera de alcance. Candidato para una tercera ronda si se decide entrar a integración con IAM. |
| "se ejecuta en segundo plano" | Cubierto de forma acotada (Tarea Programada, no servicio de Windows) — **no verificado en este entorno** por permisos de la cuenta local. |
