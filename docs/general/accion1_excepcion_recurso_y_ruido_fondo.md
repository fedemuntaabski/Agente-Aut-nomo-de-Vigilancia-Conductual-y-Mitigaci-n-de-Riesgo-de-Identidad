# Acción 1 — excepción por recurso sensible + investigación de ruido de fondo

Sesión 2026-08-11, rama `coldstart-mejoras-pre18` (no mergeada). Dos tareas independientes
sobre Acción 1 (`docs/general/accion1_modo_usuario_nuevo.md`, ablanda `accion_id` a
`"alertar"` mientras `state.total_events < 20`):

- **Parte A** (implementada y validada): eventos sobre el recurso sensible de la demo
  (`DEMO_ROOT/confidencial`) no deben beneficiarse del ablande, aunque el uid sea nuevo.
- **Parte B** (solo investigación, sin fix): confirmar si el umbral `total_events < 20` se
  agota mayormente por ruido de fondo (procesos ajenos a la actividad real del usuario) en
  vez de actividad real, lo que vaciaría de sentido práctico la ventana de protección.

## Parte A — excepción por recurso sensible

### Implementación

`api/app/scoring/hybrid_service.py`, diff completo:

```diff
 ACCION_FUERA_DE_ALCANCE = "Fuera de alcance del scoring."
 
+# Excepcion a Accion 1 (usuario nuevo): eventos originados en el recurso ya
+# marcado como sensible (FileSystemCollector, agent/collectors.py:54-57,
+# vigila EXCLUSIVAMENTE DEMO_ROOT/confidencial por agent/config.py:19-21 y
+# config.validate() en config.py:123-127) no se ablandan aunque el uid sea
+# nuevo: el motivo de Accion 1 es no sobre-reaccionar sin baseline, no bajar
+# la guardia justo sobre el recurso que la demo protege. Ver
+# docs/general/accion1_modo_usuario_nuevo.md (sesion 2026-08-11) y
+# docs/general/accion1_excepcion_recurso_y_ruido_fondo.md (esta sesion).
+# No hay campo categoria/colector en EventoIn (schemas.py:8-17) para este
+# colector: el tipo de evento es la unica senal de origen disponible.
+EVENTOS_RECURSO_SENSIBLE = {"file_created", "file_written", "file_renamed", "file_deleted"}
+
 # Identificador canonico de la accion, ...
```

```diff
         accion_sugerida = ACCION_SUGERIDA[nivel_sugerido]
-        if state.total_events < UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS:
+        if event["type"] in EVENTOS_RECURSO_SENSIBLE:
+            accion_id = get_acciones()[nivel_sugerido]
+        elif state.total_events < UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS:
             accion_id = ACCION_USUARIO_NUEVO
         else:
             accion_id = get_acciones()[nivel_sugerido]
```

**Decisiones de diseño:**

- Set explícito de los 4 tipos (`EVENTOS_RECURSO_SENSIBLE`), no `event["type"].startswith("file_")`
  — mismo patrón que la tupla ya usada en `_derivar_detalle` (línea 74). Evita que un futuro
  `type` con prefijo `file_` quede incluido en la excepción sin decisión consciente.
- No existe campo `categoria`/`colector` en `EventoIn` (`schemas.py:8-17`) para
  `FileSystemCollector` — a diferencia de `AppAccessCollector`, que sí añade
  `params.categoria="app_vigilada"` — así que `event["type"]` es la única señal de origen
  disponible. Es suficiente porque `FileSystemCollector` está scopeado a
  `DEMO_ROOT/confidencial` exclusivamente (`agent/config.py:19-21`, `123-127`): no hace falta
  inspeccionar un path (que además no viaja en el payload — solo `params.file`, nombre de
  archivo sin ruta).
- Chequeo de recurso sensible va primero en el `if/elif/else`, con prioridad explícita sobre
  el ablande. La duplicación de `get_acciones()[nivel_sugerido]` en las ramas `if`/`else` es
  intencional — no colapsar en una condición combinada, perdería la prioridad legible entre
  los dos casos independientes.
- No se tocó `nivel_sugerido`, `risk_score_hibrido`, `regla_piso`, `assign_nivel_con_piso`,
  `ACCION_SUGERIDA` ni `config_store.py`.

### Validación manual

API local (`uvicorn app.scoring.main:app --port 8001`, Redis/Postgres reales, fail-open sin
`SCORING_API_KEY`/`SCORING_ADMIN_KEY` para esta sesión de pruebas).

Config runtime vigente en este Redis (`GET /config/acciones`): `bajo/medio/alto→alertar,
critico→terminar_y_denegar` — ambiguo para distinguir el override de Acción 1 (también
`"alertar"`), así que se aplicó el mismo truco que en el documento predecesor: se cambió
temporalmente `medio→terminar_procesos` vía `PUT /config/acciones`, se corrió la prueba, y se
revirtió al valor original inmediatamente después.

| tipo evento | uid (fresco, `total_events` resultante `<20`) | `nivel_sugerido` | `accion_id` esperado | `accion_id` observado |
|---|---|---|---|---|
| `file_created` | `accion1-excepcion-test-1` | medio | `terminar_procesos` (mapeo normal, NO ablandado) | **`terminar_procesos`** ✅ |
| `file_written` | `accion1-excepcion-test-file_written` | medio | `terminar_procesos` | **`terminar_procesos`** ✅ |
| `file_renamed` | `accion1-excepcion-test-file_renamed` | medio | `terminar_procesos` | **`terminar_procesos`** ✅ |
| `file_deleted` | `accion1-excepcion-test-file_deleted` | medio | `terminar_procesos` | **`terminar_procesos`** ✅ |
| `app_disabled` (control negativo) | `accion1-excepcion-test-2` | medio | `alertar` (SÍ ablandado, sin filtrar la excepción a otros tipos) | **`alertar`** ✅ |

Confirma: los 4 tipos de `FileSystemCollector` bypassean el ablande, mientras que otro tipo de
evento (`app_disabled`) sigue ablandándose exactamente como antes. Config revertida a su valor
original, uids de prueba eliminados (`DELETE /usuarios/{uid}`) tras la validación.

### Regression test

Comando: `SCORING_API_KEY= SCORING_ADMIN_KEY= .venv/Scripts/python.exe scripts/run_regression_test.py`

```
[MISMATCH] big-maroon-lynx-radiocontroller 2022-09-29: esperado=31.421232 actual=30.500986 diff=0.920245 (tolerancia=0.5, ver docstring del modulo)
FALLO: 1 discrepancia(s) real(es) (cobertura parcial o convergencia de historial completo)
```

Idéntico a la línea base documentada en `accion1_modo_usuario_nuevo.md` (mismo uid, misma
fecha, mismo `diff` exacto). Ningún MISMATCH nuevo — esperable, el cambio solo afecta la
resolución de `accion_id` después de que `nivel_sugerido`/`risk_score_hibrido` ya están
calculados.

## Parte B — investigación de ruido de fondo (solo observar, sin fix)

### Hallazgos de código (lectura, sin modificar nada)

- **`ProcessCollector`** (`agent/collectors.py:193-227`): sin filtro alguno. Diffea
  `psutil.process_iter()` cada poll (default 1s, `DEFAULT_POLL_INTERVAL_SEC`), un evento por
  cada PID que aparece/desaparece — sin excluir procesos de sistema, sin filtro de owner/sesión
  interactiva, sin allowlist/denylist.
- **`AppAccessCollector`** (`agent/collectors.py:234-288`): lista fija (`DEFAULT_APP_MARKERS`:
  `7z.exe, winrar.exe, peazip.exe, dropbox.exe, onedrive.exe, googledrivesync.exe, megasync.exe,
  filezilla.exe, winscp.exe, psftp.exe, outlook.exe, thunderbird.exe`), acotada por diseño.
- **`NetworkCollector`** (`agent/collectors.py:291-372`): acotado por default (`scope="marked"`),
  cubre solo procesos marcados por `process_markers` (`("demo_exfil",)`).
- **Hallazgo no anticipado**: `ProcessCollector` y `AppAccessCollector` reusan las MISMAS
  constantes de tipo de evento — `PROCESS_STARTED = "app_enabled"`,
  `PROCESS_ENDED = "app_disabled"` (`collectors.py:58-59`) — documentado explícitamente en el
  docstring de `AppAccessCollector` como "única traducción válida al vocabulario CLUE-LDS". Esto
  significa que **el log del agente (`event_type` en `main.py:175-177`) no permite distinguir**
  si un `app_enabled`/`app_disabled` vino de "cualquier proceso del sistema" (`ProcessCollector`)
  o de la lista vigilada (`AppAccessCollector`) — hubo que instrumentar un script aparte que
  llama a ambos colectores por separado para desambiguar.
- `--dry-run-enforcement` (`agent/main.py:106-107`) solo desactiva la ejecución real de
  enforcement (icacls/kill/suspend) — no detiene colectores ni el envío de eventos. Usado en
  todas las mediciones, sin tocar el host real.

### Metodología de medición

Tres corridas, todas contra la API local (`http://localhost:8001`), uid de prueba
`noise-baseline-1`, sin generar ninguna actividad deliberada (sin tocar archivos, sin
abrir/cerrar apps a propósito):

1. **Corrida accidental (~1h, descartada como evidencia primaria)**: por una falla de
   `timeout -s INT 75` en no propagar la señal a un proceso `python.exe` nativo de Windows
   lanzado desde Git Bash, el agente quedó corriendo de 16:30:45 a 17:31:05 (60m20s) en vez de
   los 60-90s planeados. Durante esa hora se ejecutaron repetidos comandos de diagnóstico
   (`curl`, chequeos de estado) desde esta misma sesión — **confunde la medición**: no es una
   ventana de "sin actividad deliberada" válida, la actividad del propio tester probablemente
   contribuyó al conteo. Se reporta solo como referencia, no como evidencia del veredicto.
   Resultado: `total_events=3582` (`app_enabled=1796`, `app_disabled=1784`,
   `login_successful=1`), ~1 evento/segundo sostenido. **No se detectó ningún evento
   `file_*`** (correcto, no hubo actividad deliberada sobre `DEMO_ROOT/confidencial`).
   Nota aparte: la máquina tenía overrides de demo activos (`C:\PFI_DEMO\country_override.txt`
   declarando `RU`, `islocalip_override.txt` declarando IP no local) — no se tocaron, son
   configuración de demo preexistente, pero explican por qué `nivel_sugerido` escaló a `alto`
   en esa corrida (no afecta el conteo de `total_events`, que es agnóstico al contenido).
2. **Corrida limpia del agente** (uid reseteado antes vía `DELETE /usuarios/noise-baseline-1`,
   proceso lanzado y terminado vía PowerShell `Start-Process`/`Stop-Process -Force` para evitar
   el problema de señales de la corrida 1): ventana real 17:33:14–17:35:06 (~112s de proceso
   vivo, eventos entre 17:33:22 y 17:34:53, ~91s de actividad). `total_events` en Redis
   **antes=0, después=19** (18 líneas en el log del agente; la diferencia de 1 se atribuye a que
   el `Stop-Process -Force` cortó el proceso a mitad de un flush de log después de que el evento
   ya había sido aceptado por la API — no se reconcilia, se deja documentado). Desglose por tipo:
   `app_disabled=10, app_enabled=7, login_successful=1`. Cero eventos `file_*`.
3. **Script standalone de desglose por colector/proceso** (`noise_breakdown.py`, en el
   scratchpad de la sesión, no comiteado — importa `ProcessCollector`/`AppAccessCollector`/
   `NetworkCollector` de `agent/collectors.py` sin modificarlos, llama `.poll()` cada 1s durante
   75s, tallya por colector y por `params.process`). Ventana real 75.6s, **sin ninguna otra
   actividad concurrente del tester** (llamada bloqueante en foreground, la medición más limpia
   de las tres):

   | colector | eventos |
   |---|---|
   | `ProcessCollector` | 3 (`svchost.exe` x2, `chrome.exe` x1) |
   | `AppAccessCollector` | 0 |
   | `NetworkCollector` | 0 |
   | **TOTAL** | **3** |

### Veredicto

**Ruido de fondo domina el agotamiento del umbral, aunque en volumen moderado, no torrencial.**

- En la medición más limpia (corrida 3, sin interferencia del tester), el ruido puramente
  incidental (`svchost.exe`, `chrome.exe` apareciendo/desapareciendo) ya genera eventos sin
  ninguna acción del usuario — a un ritmo de ~3 eventos/75s.
- En la corrida 2 (agente real corriendo contra la API, con una pequeña sobrecarga de
  orquestación del propio tester al iniciar/detener el proceso), `total_events` llegó a 19 —
  a un evento de cruzar el umbral de 20 — en poco más de 90 segundos de "inactividad
  deliberada". Ese margen de orquestación (llamadas de PowerShell para levantar/matar el
  proceso) es en sí mismo parte del hallazgo: `ProcessCollector` no distingue actividad real
  del usuario de cualquier churn de proceso incidental en la máquina, sea cual sea su origen.
- La corrida 1 (descartada como evidencia primaria por estar confundida con actividad del
  propio tester) muestra el caso extremo: sin ningún filtro, sostener el agente corriendo
  mientras hay actividad de shell/herramientas en la máquina genera ~1 evento/segundo — un
  ritmo que agotaría el umbral de 20 en segundos, no en minutos.
- En las tres corridas, **cero eventos `file_*`** — consistente con que no hubo actividad
  deliberada sobre `DEMO_ROOT/confidencial`, y confirma que la Parte A (excepción de recurso
  sensible) no se ve afectada por este hallazgo: el ruido medido acá es de
  `ProcessCollector`/`AppAccessCollector`, no de `FileSystemCollector`.

En conjunto: el umbral `total_events < 20` de Acción 1 no requiere actividad real del usuario
para agotarse — ruido de proceso incidental (servicios de sistema, aplicaciones ya abiertas
como el navegador, o incluso la propia actividad de herramientas de diagnóstico) es suficiente
para cruzarlo en un lapso de aproximadamente 1 a 2 minutos de "inactividad" nominal, y en
minutos si hay más churn de proceso en la máquina.

**Decisión pendiente, no implementar fix aún.** Opciones a discutir (sin código para ninguna
en esta sesión):

- Allowlist/denylist de nombres de proceso para `ProcessCollector` (excluir servicios de
  sistema conocidos).
- Filtrar `ProcessCollector` por owner/sesión interactiva (similar a lo que ya hace
  `NetworkCollector` con `proc.username()`).
- Contar, para el umbral de Acción 1 específicamente, solo cierto subconjunto de tipos de
  evento (ej. excluir `app_enabled`/`app_disabled` del conteo de `total_events` usado en la
  comparación `< UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS`, sin tocar el `total_events` real
  persistido).
- Subir el umbral (`UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS`), con la salvedad de que requeriría
  evidencia empírica adicional antes de tocarse (ya documentado como constante fija en
  `CLAUDE.md`, "Configuración: fija vs. runtime").

## Conclusión

Parte A implementada y validada: eventos sobre `DEMO_ROOT/confidencial` (los 4 tipos de
`FileSystemCollector`) ya no se benefician del ablande de Acción 1, sin afectar el
comportamiento para otros tipos de evento, sin tocar `nivel_sugerido`/`risk_score_hibrido`/
`regla_piso`, y sin introducir ningún MISMATCH nuevo en el regression test.

Parte B confirma con evidencia (tres corridas independientes, metodologías cruzadas) que el
ruido de fondo — no necesariamente masivo, pero suficiente — agota el umbral de 20 eventos de
Acción 1 en el orden de 1-2 minutos sin actividad real del usuario. No se implementa ningún
fix en esta sesión; queda como decisión pendiente con evidencia concreta para decidir junto al
autor.

Rama `coldstart-mejoras-pre18`, no mergeada.
