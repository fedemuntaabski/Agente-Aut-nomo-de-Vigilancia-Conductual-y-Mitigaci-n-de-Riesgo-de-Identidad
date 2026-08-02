# Ronda 1 — agent/: cierre de huecos de la Descripción del PFI

Registro de lo realizado en esta ronda de trabajo. A diferencia de los `arquitectura_*.md`
(snapshot del estado actual del código), este documento es un changelog: qué se hizo, por
qué, cómo se verificó, y qué quedó abierto. No se actualiza para reflejar refactors
posteriores (ver [ronda2_agente_cambios.md](ronda2_agente_cambios.md) para lo que se hizo
encima de esta ronda) — para el estado actual del código, ver `arquitectura_agent.md`.

## Contexto

Alcance acotado a `agent/`. Fuera de alcance por decisión explícita: comunicación
"segura" agente↔API (`X-API-Key`/TLS), integración con IAM, y todo `api/app/security/`.
Tres brechas entre `agent/` y la Descripción formal del PFI, en orden de prioridad
(barata y visible → más trabajo):

1. El agente ignoraba `accion_sugerida` y recalculaba la acción con una tabla local
   (`NIVEL_ORDEN` en `agent/enforcement.py`) — contradice "la API define la acción a
   tomar" / "indicando la acción a ejecutar".
2. El agente solo observaba una carpeta fija y procesos por snapshot de PIDs — la
   Descripción promete "procesos ejecutados e intentos de acceso a sistemas,
   aplicaciones o recursos de red"; no había ningún colector de red.
3. "Programa liviano que se ejecuta en segundo plano" — era un script en primer plano
   sin logging persistente.

Regla fija para toda la ronda: no romper el guion de demo (`scripts/demo_exfil.py` +
`scripts/ensayo_demo_pep.py`, 46 eventos, primer 'alto' #28, primer 'critico' #41);
mostrar el diff mínimo antes de tocar algo fuera de `agent/`.

## Hallazgos de research que corrigieron la premisa original

- `accion_sugerida` (`api/app/scoring/hybrid_service.py`) era un lookup 1:1
  `ACCION_SUGERIDA[nivel_sugerido]`: 5 frases fijas en español, sin `Enum`/`Literal` en
  el schema Pydantic, renderizadas tal cual en `frontend/UserScoreCard.tsx`. Texto
  pensado para mostrarse en UI, no apto para parsear en código.
- El docstring de `enforcement.py` no decía "el agente no decide qué acción tomar" —
  decía lo contrario: "La API nunca indica QUÉ proceso terminar: sólo devuelve un nivel
  de riesgo. El objetivo lo elige el agente desde su allowlist local." Esa invariante de
  seguridad se mantuvo intacta durante toda la ronda.
- `scripts/ensayo_demo_pep.py` **no tiene** flag `--dry-run-enforcement` (ese flag es de
  `agent/main.py`). El script arma un guion fijo de 46 eventos y los manda directo al
  motor de scoring in-process vía `TestClient`, **sin pasar por los colectores del
  agente** (importa `_alcanza`/`NIVEL_TERMINAR_PROCESO`/`NIVEL_DENEGAR_CARPETA` directo
  para simular qué haría el PEP). Consecuencia importante: los colectores nuevos de la
  Tarea 2 no podían afectar ese script bajo ninguna circunstancia.
- El vocabulario CLUE-LDS (`data/feature/type_encoding.pkl`, 44 tipos) es de
  colaboración de archivos (Nextcloud/ownCloud), no de telemetría de red — no existe un
  tipo nativo de "conexión saliente" para el colector de red nuevo.

## Tarea 1 — El agente ejecuta `accion_id`, no recalcula con `NIVEL_ORDEN`

### api/ — único punto que tocó algo fuera de `agent/`, acordado antes de aplicarse

- **`hybrid_service.py`**: dict nuevo `ACCION_ID` (aditivo, junto al `ACCION_SUGERIDA`
  existente que no se tocó), 4 valores canónicos elegidos para coincidir exactamente con
  el comportamiento ya existente del `Enforcer` (así el cambio no altera qué hace el PEP,
  solo quién lo decide):
  ```python
  ACCION_ID = {
      "bajo": "alertar",
      "medio": "alertar",
      "alto": "terminar_procesos",
      "critico": "terminar_y_denegar",
  }
  ```
  `accion_id = ACCION_ID[nivel_sugerido]` calculado junto a `accion_sugerida` y agregado
  al dict de respuesta. `_sin_score_response` (caso `uidType == "ipaddress"` o volumen de
  service account) no agrega `accion_id` — queda `None`, consistente con que no hay PEP
  aplicable. Diff: +9 líneas.
- **`schemas.py`**: `EventoScoreOut.accion_id: str | None = None` (default `None` para no
  romper otros consumidores del schema). Diff: +1 línea. No se tocó `HistorialScoreItem`
  (el agente no consume el historial).

Alternativa descartada: que el agente parseara directamente las 5 frases en español de
`ACCION_SUGERIDA`. Cero cambios en `api/`, pero frágil — un cambio de redacción futuro en
`hybrid_service.py` rompería el parseo en silencio, y a nivel `critico` dejaría de
denegar la carpeta sin ningún error visible.

### agent/

- **`enforcement.py`**: `Enforcer.apply(nivel, accion_id)` — si `accion_id` viene en la
  respuesta, lo ejecuta directo vía `_apply_accion()` (`alertar`→nada,
  `terminar_procesos`→`_do_terminate()`, `denegar_carpeta`→`_do_deny()`,
  `terminar_y_denegar`→ambas, acumulativo). Si no viene (API vieja o degradada), cae a
  `_apply_nivel()`, que conserva `NIVEL_ORDEN`/`_alcanza()` intactos como fallback de
  compatibilidad — `scripts/ensayo_demo_pep.py` los importa directo y no debía romperse.
  `_do_terminate()`/`_do_deny()` extraídos como métodos compartidos para no duplicar el
  guard de idempotencia (`_deny_vigente()`/`_deny_abandonado`) entre las dos vías. Un
  `accion_id` no reconocido → `WARNING`, no ejecuta nada (fail-safe, nunca un default
  agresivo). Docstring del módulo actualizado para reflejar el nuevo reparto: la API
  decide la *clase* de acción, el agente sigue resolviendo el objetivo concreto
  (proceso/carpeta) desde su allowlist local — la restricción de seguridad original no
  cambió, solo se aclaró.
- **`main.py`**: `handle_signal()` lee también `accion_id = verdict.get("accion_id")`, lo
  loguea junto al resto del veredicto, y cambia la guarda de salida temprana a
  `if nivel is None and accion_id is None: return` (cubre el caso "fuera de alcance" sin
  cambiar su comportamiento).

Verificado: smoke test manual instanciando `Enforcer` con `dry_run=True` confirmando las
5 ramas (`alertar`, `terminar_procesos`, fallback sin `accion_id`, `accion_id`
desconocida, ninguno de los dos). `py_compile` de los 6 archivos tocados, limpio.

## Tarea 2 — Ampliar qué observa el agente

No se tocó la carpeta ni los marcadores existentes que usa `demo_exfil.py` — se sumó, no
se reemplazó.

- **Carpetas vigiladas configurables**: `AgentConfig.watch_dir: Path` → `watch_dirs:
  tuple[Path, ...]`, default `default_watch_dirs()` (lee `AGENT_WATCH_DIRS` separado por
  `os.pathsep`, o la única carpeta de demo si no está seteada — mismo patrón que
  `api_key`/`auto_create_dirs`). `--watch-dir` como flag repetible (`action="append"`) en
  `main.py`. `validate()` valida existencia de **todas** las carpetas. `FileSystemCollector`
  no cambió su lógica interna: `run()` instancia una por cada entrada de `watch_dirs`, sin
  duplicar la lógica de snapshot/`_known`/`_inaccesible` dentro de la clase.
- **`NetworkCollector` nuevo**: conexiones salientes ESTABLISHED, acotado a los procesos
  que matchean `process_markers` (el mismo marcador que ya usa el enforcement) en vez de
  `psutil.net_connections()` global. Decisión y motivo: el alcance global es ruidoso
  (procesos ajenos al escenario) y en Windows es parcialmente inaccesible sin privilegios
  sobre procesos de otros usuarios; acotar a los procesos ya marcados liga la señal de
  red al mismo mecanismo de allowlist que el enforcement, sin inventar heurísticas de
  comportamiento nuevas. `type` elegido: `public_share_accessed` (índice 23 del
  vocabulario de 44 tipos) — el más cercano semánticamente a "acceso a un recurso
  externo/compartido"; documentado como decisión de diseño, no un tipo "correcto" oculto.
  Mismo contrato que los demás colectores: snapshot base en `__init__` (sin señal
  retroactiva), `poll()` con `try/except psutil.Error` para no crashear el loop principal.
- **`--process-marker`**: ya era un campo de `AgentConfig.process_markers`
  (no estaba hardcodeado dentro de `EnforcementPolicy`, solo faltaba flag de CLI). Se
  expuso como `--process-marker` repetible y se pasó al `NetworkCollector` para que
  comparta la lista con `EnforcementPolicy` en vez de definirla dos veces.
- `agent/requirements.txt` sin cambios — `psutil>=7.0` ya cubre `Process.net_connections()`.

Verificado: smoke test de `build_parser()`/`config_from_args()` con `--watch-dir`/
`--process-marker` repetidos y sin flags (default correcto en ambos casos);
`NetworkCollector` instanciado y `poll()` corrido en vivo sin errores.

## Tarea 3 (stretch) — Logging a archivo rotado

No se implementó instalador de servicio de Windows (`sc.exe`/NSSM) — riesgo alto para el
tiempo disponible, quedó fuera a propósito.

- `agent/main.py`: `--log-file`/env `AGENT_LOG_FILE` → `_configure_logging()` agrega un
  `logging.handlers.RotatingFileHandler` (5 x 1 MB) junto al `StreamHandler` a stdout
  existente, nunca en su reemplazo. Los args se parsean **antes** de configurar logging
  (cambio de orden respecto de antes) para poder leer el flag.
- `README.md`: la limitación ya documentada ("no está pensado como servicio de Windows ni
  con arranque automático") se mantuvo, sumando que el logging rotado es solo
  persistencia de logs, no un servicio con arranque automático ni supervisión de caídas.

Verificado: smoke test escribiendo con `--log-file` a un archivo temporal, confirmando
que stdout y archivo reciben el mismo log simultáneamente.

## Verificación de la demo

**No se pudo correr** `python scripts/ensayo_demo_pep.py` en este entorno:
`scripts/models/isolation_forest.joblib` y el resto de los binarios de Fase 4/5 no
estaban en disco (no versionados, se generan corriendo los notebooks manualmente) — el
entorno de esta sesión no los tenía.

Verificación alternativa hecha: lectura completa de `hybrid_service.py` confirmando que
el cambio de Tarea 1 es puramente aditivo sobre el cálculo de `nivel_sugerido`/
`risk_score_hibrido` (no lo toca), y que `ensayo_demo_pep.py` bypasea los colectores del
agente por completo (arma el guion a mano), por lo que la Tarea 2 no podía afectarlo bajo
ninguna circunstancia. Quedó pendiente que se corriera el script con el entorno completo
para confirmar los hitos con el modelo real — se resolvió en la sesión siguiente (ver
[ronda2_agente_cambios.md](ronda2_agente_cambios.md), "Fase 0", que generó los artefactos
faltantes y confirmó el baseline: primer 'alto' #28, primer 'critico' #41, 46 eventos).

## Estado de la Descripción del PFI al cierre de esta ronda

| Punto de la Descripción | Estado |
|---|---|
| "la API define la acción a tomar" / "indicando la acción a ejecutar" | **Cerrado esta ronda**: el agente ejecuta `accion_id`, ya no recalcula con `NIVEL_ORDEN` local (ese mapeo seguía viviendo hardcodeado del lado API, ver ronda 2 para hacerlo configurable). |
| "procesos ejecutados" | Ya cubierto de antes (`ProcessCollector`), sin cambios esta ronda. |
| "intentos de acceso a... recursos de red" | **Cerrado de forma acotada esta ronda**: `NetworkCollector`, alcance limitado a procesos marcados (ver ronda 2 para el modo `scope="all"`). |
| "intentos de acceso a... aplicaciones" | **Sin cubrir todavía** — no había allowlist de aplicaciones de exfiltración (ver ronda 2, `AppAccessCollector`). |
| "programa liviano que se ejecuta en segundo plano" | **Parcial**: logging rotado agregado; sigue siendo primer plano (ver ronda 2, tarea programada de Windows). |
| "los administradores pueden definir qué acciones se ejecutan en cada caso" | **Sin cubrir** — `ACCION_ID` seguía hardcodeado en `hybrid_service.py`, no editable desde el dashboard (ver ronda 2, `PUT /config/acciones`). |
| Transporte seguro agente↔API (TLS/mTLS) | Fuera de alcance, excluido a propósito. |
| Integración IAM tradicional | Fuera de alcance, excluido a propósito. |
