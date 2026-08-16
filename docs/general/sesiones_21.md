# Sesión 21 — Revisión del "fix pendiente" de curl en caso_app_no_monitoreada.py

## Pedido

Aplicar el fix puntual anotado como pendiente en `sesiones_20.md` §4: reemplazar llamadas a
`curl` (vía subprocess) en `scripts/caso_app_no_monitoreada.py` por `requests`/`httpx` directo,
para que las consultas del propio script a `GET /usuarios/{uid}/score` y
`GET /usuarios/{uid}/eventos-recientes` no generen procesos (`curl.exe`, `bash.exe`) que
`ProcessCollector` reporte como `app_enabled`/`app_disabled`, contaminando el canal de eventos
que la escena muestra en el dashboard.

## Hallazgo

`scripts/caso_app_no_monitoreada.py` ya usa `requests` directo en las tres llamadas a la API:

- `resetear_uid` → `requests.post(f"{api_url}/usuarios/{uid}/reset", ...)` (línea 116)
- `consultar_score` → `requests.get(f"{api_url}/usuarios/{uid}/score", ...)` (línea 122-124)
- `consultar_eventos_recientes` → `requests.get(f"{api_url}/usuarios/{uid}/eventos-recientes", ...)`
  (línea 132-134)

No hay `subprocess` importado ni invocado en ningún punto del archivo. Confirmado además con
`git log --follow -p -- scripts/caso_app_no_monitoreada.py | grep -i "curl\|subprocess"`: cero
matches en todo el historial del archivo — nunca tuvo `curl`/`subprocess`, desde su creación en
`sesiones_20.md`.

**Conclusión: no había código que arreglar.** El script ya cumple exactamente el comportamiento
pedido (llamadas directas, mismo manejo de errores vía `resp.raise_for_status()`, mismos
endpoints) desde el primer commit.

## Origen de la confusión

`sesiones_20.md` §4 dice, sobre la corrida de validación end-to-end:

> Efecto colateral observado [...]: el propio polling de monitoreo (llamadas `curl` repetidas) y
> los comandos de shell usados para orquestar la prueba generan procesos (`curl.exe`, `bash.exe`,
> etc.) que `ProcessCollector` también reporta [...]

Esa frase mezcla dos fuentes en una sola oración. Releyéndola con el código delante:

- **"el propio polling de monitoreo"** — es el script (`consultar_score`/
  `consultar_eventos_recientes` en loop dentro de `monitorear()`). Usa `requests`, no shellea
  nada, no genera procesos.
- **"los comandos de shell usados para orquestar la prueba"** — son comandos manuales del autor
  en otra terminal durante la corrida de validación (`curl` a mano para chequear endpoints,
  `bash` orquestando la sesión de prueba, según el flujo de dos-terminales-más-esta-consola
  descrito en el propio docstring del script). Esos sí generan `curl.exe`/`bash.exe`, pero viven
  fuera del repo — no son parte de `caso_app_no_monitoreada.py` ni de ningún otro script versionado.

El pedido de esta sesión interpretó la frase completa como "el script shellea a curl", cuando
`sesiones_20.md` ya distinguía ambas fuentes explícitamente. Confirmado con el usuario antes de
tocar nada: cerrar sin cambios de código.

## Confirmación (punto 2 del pedido original)

No se corrió una nueva sesión de agente/API: no hay cambio de comportamiento que verificar,
porque no se modificó código. La evidencia que sostiene el cierre es la de este mismo documento
(lectura completa del archivo + `git log --follow -p` sin matches de `curl`/`subprocess` en todo
el historial), no una corrida en vivo — evita ejercitar el agente/API sin necesidad real,
consistente con la restricción de no ejecutar nada con efecto real sin motivo.

## Cambios aplicados

Ninguno. `scripts/caso_app_no_monitoreada.py` queda sin modificar: mismo marcador default
(`outlook.exe`), mismo preflight, mismo `--objetivo-nivel medio`, misma ausencia de
automatización de apertura/cierre de la app, mismas tres funciones de consulta vía `requests`.

## Pendiente real (si se quiere seguir esta línea)

Si en una futura grabación se quiere eliminar por completo el ruido de `curl.exe`/`bash.exe` que
documentó `sesiones_20.md` §4, el punto de intervención no es el script sino el **procedimiento
manual de orquestación** (evitar tipear `curl` a mano en otra terminal durante la toma; usar en
su lugar herramientas que no generen un proceso nuevo por invocación, o aceptar el ruido como
conocido y filtrarlo al leer `eventos-recientes` en cámara). No se implementó nada de esto en
esta sesión — es una decisión de guion/procedimiento, no de código, y no fue lo pedido.
