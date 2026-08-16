# Diagnóstico de viabilidad: escenas adicionales para demo grabada (50%)

Fecha: 2026-08-16. Research read-only, sin cambios de código. Objetivo: evaluar dos ideas de escena que no dependan de crear/eliminar archivos en `DEMO_ROOT/confidencial`, complementarias a las ya cubiertas (`scripts/caso_bajo_riesgo.py` y `scripts/demo_exfil.py`).

---

## Idea 1 — Comportamiento de proceso anómalo vía ProcessCollector

**Veredicto: no viable tal cual (ráfaga genérica) / viable con ajustes menores si se usa un patrón controlado.**

### Qué dispara el evento y qué manda

`ProcessCollector` (`agent/collectors.py:193-227`) compara snapshots consecutivos de `psutil.process_iter()` (poll cada 1.0 s, `DEFAULT_POLL_INTERVAL_SEC`, `agent/config.py:51`), sin ningún filtro:

```python
def poll(self) -> list[Signal]:
    current = self._snapshot()
    signals = [
        Signal(PROCESS_STARTED, {"process": name}, f"start:{pid}")
        for pid, name in current.items() if pid not in self._known
    ]
    signals += [
        Signal(PROCESS_ENDED, {"process": name}, f"end:{pid}")
        for pid, name in self._known.items() if pid not in current
    ]
    self._known = current
    return signals
```

`PROCESS_STARTED = "app_enabled"`, `PROCESS_ENDED = "app_disabled"` (mismo vocabulario que `AppAccessCollector`, idea 2 — el `event_type` solo no distingue origen). Payload: `{id, time, uid, uidType, type, params:{"process": nombre}, location, role, isLocalIP}` — sin PID ni cmdline ni ruta.

### Hallazgo ya documentado: sin filtro de ruido de fondo

`docs/general/accion1_excepcion_recurso_y_ruido_fondo.md:108-111`:

> "`ProcessCollector` (`agent/collectors.py:193-227`): sin filtro alguno. Diffea `psutil.process_iter()` cada poll (default 1s), un evento por cada PID que aparece/desaparece — sin excluir procesos de sistema, sin filtro de owner/sesión interactiva, sin allowlist/denylist."

Veredicto medido en ese documento (línea 173): "Ruido de fondo domina el agotamiento del umbral, aunque en volumen moderado, no torrencial." Evidencia empírica: corrida de 75.6 s sin actividad del tester generó 3 eventos de `ProcessCollector` (`svchost.exe` x2, `chrome.exe` x1) contra 0 de `AppAccessCollector`/`NetworkCollector`. Conclusión (línea 221-225): el ruido de fondo agota el umbral de 20 eventos de "usuario nuevo" en 1-2 minutos **sin actividad real del usuario**.

### Efecto en el score

- **IsoForest recalcula en cada evento**, no en cierre de día (`isoforest_service.py:1-8`, "Decisión B"; `hybrid_service.py:8-11`) — un evento de proceso mueve `risk_score_iso` en el mismo request. Afecta `n_events`, `n_distinct_types`, `type_entropy`, `avg_hour`/`off_hours_ratio` (columnas de `ISOFOREST_FEATURE_COLS`, `features.py:25-28`). **No** afecta `n_file_events` ni `n_login_events` (`app_enabled`/`app_disabled` no están en `FILE_EVENT_TYPES`/`LOGIN_EVENT_TYPES`, `features.py:15-16`).
- **LSTM necesita cerrar un chunk de exactamente 50 eventos sin solape** antes de aportar al score híbrido (`lstm_service.py:19,29-48`; `coverage.py:26-33` — cobertura queda "parcial" hasta el primer chunk completo). Con el tope vigente de `DEFAULT_MAX_EVENTS_PER_MINUTE = 180` (`agent/config.py:58`), 50 eventos de PIDs distintos podrían completar un chunk en ~17 s — cabe en el tiempo de una demo de 2-5 min.
- El propio `Debouncer` fue diseñado para evitar justamente esto: "Sin el tope de caudal, una ráfaga de actividad podría superar los 50 eventos... y volver el score de la demostración impredecible" (`agent/collectors.py:74-80`). Con el tope actual (180/min, subido desde 40/min el 2026-08-03) ese riesgo de impredecibilidad sigue latente, solo que más lento.

### Por qué no es limpio para la demo

El punto crítico no es técnico sino narrativo: como `ProcessCollector` no distingue actividad deliberada de churn incidental del SO, **una escena armada de "ráfaga de procesos" es indistinguible de ruido de fondo normal** — ya hay evidencia empírica de que ese ruido por sí solo empuja el score sin ninguna acción del demostrador. Un evaluador que conozca este hallazgo (documentado en el propio repo) puede cuestionar si el efecto mostrado es la escena o es simplemente ruido de la máquina.

Tampoco existe ningún test o notebook (`scripts/run_regression_test.py` incluido) que mida cuantitativamente el efecto de una ráfaga sobre `risk_score_hibrido` — no hay garantía de reproducibilidad toma a toma.

### Si se quisiera igual

Usar un patrón de proceso auxiliar distintivo (el mismo que ya usa `demo_exfil.py::_lanzar_auxiliar`, un subproceso Python efímero) en vez de depender de churn real del SO, para tener control y reproducibilidad. Esto sería instrumentación de script de demo — no toca `hybrid_service.py` ni constantes de negocio, bajo riesgo — pero el problema narrativo (no se distingue de ruido) no se resuelve con esto, solo se hace reproducible.

---

## Idea 2 — Evento vía AppAccessCollector (app_enabled/app_disabled)

**Veredicto: viable con ajustes menores.**

### Qué dispara el evento concretamente

`AppAccessCollector` (`agent/collectors.py:234-288`) es polling por snapshot de PIDs igual que `ProcessCollector`, pero **filtrado a una allowlist de nombres de ejecutable** (`app_markers`):

```python
def _snapshot(self) -> dict[int, str]:
    snapshot: dict[int, str] = {}
    for proc in psutil.process_iter():
        try:
            name = proc.name() or ""
            if name.lower() in self._markers:
                snapshot[proc.pid] = name
        except (psutil.Error, OSError):
            ...
    return snapshot
```

Un PID nuevo cuyo nombre está en la allowlist → `app_enabled`; que desaparezca del snapshot siguiente → `app_disabled`. No depende de servicios de Windows, registro ni hash — solo nombre de proceso.

Payload (`EventFactory.build()`, `agent/collectors.py:391-402`): incluye `params: {"process": "<nombre.exe>", "categoria": "app_vigilada"}`. Nota: `categoria` es puramente informativo — no existe campo `categoria`/colector en `EventoIn` (`schemas.py:8-17`) que la API use para tratamiento diferenciado (confirmado en `hybrid_service.py:56-57`).

### Lista de apps vigiladas y control en vivo

`DEFAULT_APP_MARKERS` (`agent/config.py:32-37`):

```python
DEFAULT_APP_MARKERS = (
    "7z.exe", "winrar.exe", "peazip.exe",
    "dropbox.exe", "onedrive.exe", "googledrivesync.exe", "megasync.exe",
    "filezilla.exe", "winscp.exe", "psftp.exe",
    "outlook.exe", "thunderbird.exe",
)
```

Overrideable en runtime vía `--app-marker` (repetible; `agent/main.py:93-95,126`) — no hay env var ni archivo de config dedicado (a diferencia de `AGENT_WATCH_DIRS`). **Control en demo: simple y reproducible** — basta con abrir/cerrar cualquier ejecutable de la lista mientras el agente corre; el polling de 1 s lo detecta en el ciclo siguiente. Si la máquina de grabación no tiene ninguna de esas apps instalada, usar `--app-marker <exe presente>`.

### Procesamiento en la API — sin regla especial

`app_enabled`/`app_disabled` pasan por el pipeline general (`hybrid_service.py::process_event`, líneas 107-227), igual que cualquier tipo del vocabulario CLUE-LDS:

- LSTM: codificados vía `type_encoding` genérico (`features.py:91`), sin tratamiento especial.
- IsoForest: no están en `FILE_EVENT_TYPES` ni `LOGIN_EVENT_TYPES` — solo suman a `n_events`, `n_distinct_types`/`type_entropy`.
- No están en `EVENTOS_RECURSO_SENSIBLE` (`hybrid_service.py:58`, solo eventos de archivo). Consecuencia concreta (líneas 183-188): si el evento cae dentro de los primeros 20 eventos totales del uid, la acción queda forzada a `ACCION_USUARIO_NUEVO = "alertar"` sin importar el nivel calculado — a diferencia de eventos sobre recurso sensible, que están explícitamente exentos de ese ablandamiento.
- `regla_piso` (genérica, no específica de este colector): si IsoForest o LSTM marcan anomalía, el nivel se pisa a mínimo "alto" sin importar el score numérico. Hay evidencia real de esto exacto ya ocurrido: fila `app_disabled score=26.46 nivel=Alto` documentada en `docs/general/diagnostico_score_alto_visual.md:10,76-89`.

### Mapeo nivel → acción vigente (verificar antes de grabar)

Default de código (`config_store.py:83-88`):

```python
ACCIONES_DEFAULT = {
    "bajo": "alertar",
    "medio": "alertar",
    "alto": "terminar_procesos",
    "critico": "terminar_y_denegar",
}
```

Overrideable en runtime vía `PUT /config/acciones` → Redis `scoring:config:acciones`. **Hay evidencia de un override activo (`alto→alertar`) confirmado en vivo el 2026-08-11** contra Redis real (`docs/general/diagnostico_score_alto_visual.md:109-130`), con el caso documentado siendo justamente un `app_disabled` que llegó a nivel "Alto" por `regla_piso` y mostró acción `"alertar"` en vez de `"terminar_procesos"`. **Ese estado no está reconfirmado desde entonces** (`docs/general/sesiones_19.md:89-95`: "sin confirmar — verificar antes del 18/08"). Hay evidencia intermedia de que en algún punto se restauró el default (`sesiones_8.md:52`, `sesiones_9.md:14`, 2026-08-07). Conclusión: **correr `GET /config/acciones` contra el Redis real antes de grabar** para saber qué acción se va a mostrar.

### Caveat de enforcement — importante para el guion

Aunque `accion_id` resultara `terminar_procesos`, el agente solo termina procesos cuyo cmdline matchea `process_markers` (default `("demo_exfil",)`, `agent/config.py:27`; ejecución en `agent/enforcement.py:147-148,209-231`) — **no** los procesos de `app_markers`. Es decir: abrir `winrar.exe`/`filezilla.exe` sube nivel/score, pero el enforcement de "terminar procesos" no los mata a ellos. La escena no debe prometer un kill visible de la app — mostrar en cambio la subida de nivel/score y la acción que efectivamente dispare según el mapeo vigente (`alertar` o `notificar_admin`, no `terminar_procesos` en la práctica).

### Precedente en scripts existentes

Ningún script de `scripts/` usa `--app-marker` ni ejercita `DEFAULT_APP_MARKERS` hoy. `demo_exfil.py` genera su par `app_enabled`/`app_disabled` vía `ProcessCollector` genérico (subproceso Python auxiliar, no en la allowlist) — comentario explícito en el script: "sin este par de señales el agregado diario se queda en 6 tipos distintos y el escenario no llega al nivel 'alto'". El patrón de `AppAccessCollector` con una app real de la lista de exfiltración está implementado y no probado en ningún script de demo/ensayo — sería una escena genuinamente nueva, no una repetición de lo ya cubierto.

### Ajustes menores requeridos (bajo riesgo — cero cambio a scoring/constantes)

1. Confirmar qué ejecutable de `DEFAULT_APP_MARKERS` está instalado en la máquina de grabación, o usar `--app-marker <exe presente>`.
2. `GET /config/acciones` contra Redis real antes de grabar, para saber si la acción mostrada será `alertar` o `terminar_procesos`.
3. Ajustar el guion para no prometer un kill visible de la app — mostrar subida de nivel/score + acción real disparada.

Todos son de procedimiento/CLI/verificación de config runtime — no tocan `hybrid_service.py`, `w_iso`, `vida_media_dias`, umbrales ni `regla_piso`.

---

## Resumen

| Idea | Veredicto | Cambio de código necesario |
|---|---|---|
| 1. Ráfaga de procesos (`ProcessCollector`) | No viable tal cual — indistinguible de ruido de fondo ya documentado, sin evidencia de reproducibilidad | Ninguno estrictamente necesario; si se insiste, usar patrón de subproceso auxiliar distintivo (instrumentación de script, bajo riesgo, no resuelve el problema narrativo) |
| 2. `AppAccessCollector` (app_enabled/disabled) | Viable con ajustes menores | Ninguno — solo verificación de config runtime (`GET /config/acciones`) y flag `--app-marker` si hace falta |

Recomendación: priorizar idea 2 para la escena adicional. Idea 1 queda como opción débil salvo que se acepte el patrón de proceso auxiliar controlado y se documente explícitamente esa limitación narrativa en el guion de la demo.
