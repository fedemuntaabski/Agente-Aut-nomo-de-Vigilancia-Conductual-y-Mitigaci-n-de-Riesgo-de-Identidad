# Sesión 22 — validación end-to-end con marcador real `outlook.exe`

Fecha: 2026-08-16

## Objetivo

Repetir el escenario de `scripts/caso_app_no_monitoreada.py` usado en sesiones_20.md, pero con `outlook.exe` real en vez del stand-in `notepad.exe`, para confirmar si el guion de demo (3-5 ciclos, ~1-2 min) sigue siendo realista.

**Conclusión corta: no. Outlook real se comporta de forma sustancialmente distinta a Notepad — no por diseño del score, sino por el ciclo de vida del proceso en sí. Recomendación al final.**

## Setup

- API: `uvicorn app.scoring.main:app --port 8001`, `.env` repo-root, `SCORING_FAKE_REDIS=0` confirmado, `/health` → `redis_modo=real`, `redis_ok=true`, artefactos cargados.
- Agente real: `python -m agent.main --uid demo-canal-no-monitoreado --dry-run-enforcement` (marcador `outlook.exe` es default, no se pasó explícito).
- Script de caso: `python scripts/caso_app_no_monitoreada.py` (defaults: uid, marcador, `--objetivo-nivel medio`, `--poll-interval 2`).
- Preflight: `outlook.exe` instalado (`C:\Program Files\Microsoft Office\root\Office16\OUTLOOK.EXE`), confirmado no corriendo antes de arrancar. Preflight del script pasó sin frenar.

## Hallazgo #1 — primer arranque de Outlook en esta máquina era un "cold start" de perfil, no un open/close limpio

El primer `Start-Process outlook.exe` disparó creación de perfil nuevo (`smociulsky@gmail.com.ost` — "Newly created store" en el visor de eventos), rebuild de catálogo/índice y creación de carpeta de calendario. Esto generó una ráfaga de **11 eventos `app_enabled`/`app_disabled` en ~8 segundos** (el proceso apareció/desapareció repetidamente mientras terminaba el setup), no un ciclo único de apertura/cierre como con Notepad.

Esto invalida usar el trial 1 como comparación directa contra Notepad — el costo de indexado/creación de perfil es un evento de una sola vez, no representativo de aperturas repetidas en estado estable.

## Hallazgo #2 — el score de arranque (`login_successful`) ya está cerca o dentro de "medio" antes de tocar Outlook

En **dos corridas independientes**, con el uid completamente purgado (Redis + Postgres vía `DELETE /usuarios/{uid}`, no solo `/reset`):

| Trial | Reset usado | `login_successful` (cold start) |
|---|---|---|
| 1 | `/reset` (solo Redis) | score=59.75, nivel=**medio** |
| 2 | `DELETE` completo (Redis+Postgres) | score=57.89, nivel=**medio** |

En sesiones_20.md (Notepad), el cold start dio score=23/bajo. Acá, con purga total confirmada en ambos trials, el evento de login por sí solo ya aterriza en "medio" — **antes de que Outlook exista como proceso**. No es contaminación de estado previo (se descartó con el `DELETE` completo); es una diferencia de score en el evento `login_successful` mismo entre corridas (probablemente sensible a hora/features del evento, no a la app monitoreada). Esto significa que el objetivo `--objetivo-nivel medio` puede alcanzarse casi de inmediato independientemente de qué haga Outlook, lo cual invalida usar "tiempo hasta medio" como métrica comparable a la corrida de Notepad.

## Hallazgo #3 — Outlook flapea solo, sin acción manual, minutos después de cerrado

Después del primer lanzamiento (que ya había terminado — `Get-Process` confirmó cero procesos `OUTLOOK.EXE`), sin que se ejecutara ninguna acción manual nueva, el agente siguió reportando `app_enabled`/`app_disabled` de forma esporádica durante los siguientes ~50 segundos (11:36:51, 11:36:53, 11:37:06, 11:37:17). El visor de eventos de Windows (`Application`, proveedor `Outlook`) no registró actividad nueva en esa ventana — o sea, algo con nombre de proceso `outlook.exe` aparece/desaparece brevemente sin llegar a inicializar la app completa (probablemente comportamiento de relanzamiento de Click-to-Run tras la creación de perfil, no confirmado en profundidad — no se debuggeó el lado del SO, fuera de alcance).

Esto es ruido de proceso que Notepad, al ser una app liviana sin reinicios propios, nunca generó.

## Hallazgo #4 — el poll del script puede directamente no ver el "medio"

En el trial 2, el log crudo del agente muestra nivel=`medio` sostenido en 6 lecturas consecutivas (score 40.58→44.99, entre 11:36:30.975 y 11:36:35.344). Pero la primera lectura que el script de caso reportó (t=0.0s) ya mostraba `score=39.20853041918121, nivel=bajo` — **el poll llegó tarde y se perdió por completo la ventana de "medio"**, quedando el run esperando indefinidamente (seguía corriendo a los 87s, se cortó manualmente a los ~600s de timeout sin volver a cruzar el umbral en ese lapso). Con Notepad, el operador pausaba manualmente entre ciclos, dando tiempo a que el poll de 2s capturara cada nivel. Con Outlook, las transiciones de proceso van más rápido que el intervalo de poll, por lo que el script puede "saltarse" el nivel objetivo sin que el operador lo perciba.

## Resumen de accion_id

En todas las lecturas de ambos trials, `accion_id=alertar` sin excepción — consistente con Notepad (config actual mapea alto→alertar también, ver `accion-alto-override-activo` en memoria).

## Procesos adicionales observados

- `SearchIndexer` activo durante y después de la creación de perfil (indexado real del `.ost` nuevo) — confirmado corriendo, pero no coincide con el marcador `outlook.exe`, así que no generó eventos propios en el agente. Sí compite por CPU/disco durante la ventana de prueba.
- `OfficeClickToRun` presente en todo momento (normal, no es indicador de actividad puntual).
- No se identificaron addins ni procesos secundarios con nombre parecido a `outlook.exe` que hayan colado eventos falsos en el marcador mismo.

## Respuesta directa a las preguntas del pedido

1. ¿Llegó a "medio" en tiempo similar a Notepad? **No** — llegó en segundos (8.4s trial 1, cruce transitorio ~2s en trial 2) contra ~7 minutos/~15 ciclos de Notepad. Pero el motivo dominante no es que Outlook sea "más pesado" en el sentido esperado por el usuario (más lento) — es lo opuesto: el cold-start ya arranca cerca de "medio" y el primer lanzamiento de Outlook genera una ráfaga de eventos en segundos, no un ciclo administrado.
2. ¿Procesos adicionales de sync/indexado? **Sí**, `SearchIndexer` real, pero no contamina el marcador (nombre de proceso distinto).
3. ¿`accion_id` estable en "alertar"? **Sí**, 100% de las lecturas.
4. ¿Algo inesperado / distinto? **Sí, tres cosas nuevas que Notepad no mostró**: (a) costo de primer-arranque de perfil confundido con comportamiento normal, (b) cold-start ya cerca de "medio" por sí solo, (c) flapping espontáneo del proceso Outlook minutos después de "cerrado", sin acción del operador, y sin logs de aplicación que lo expliquen — no debuggeado a fondo (fuera de este pedido).

## Recomendación (sin aplicar cambios)

El guion actual (3-5 ciclos, ~1-2 min) **no es realista para Outlook real tal como está**, pero no porque haga falta más tiempo — al revés: con Outlook, el nivel objetivo puede alcanzarse (o perderse por poll) en segundos, de forma no controlable por ciclos manuales limpios como con Notepad. Antes de decidir un ajuste de parámetros, valdría la pena que el autor evalúe:

- Repetir el primer-arranque de perfil en una sesión aparte, ya "tibia" (perfil ya creado, sin necesidad de reindexar), para ver si el flapping desaparece con Outlook verdaderamente estable — esta corrida no llegó a probar ese escenario limpio porque el flapping post-cierre siguió apareciendo.
- Achicar `--poll-interval` si se insiste en usar `outlook.exe` como marcador, para no perderse transiciones rápidas de nivel.
- Evaluar si mantener `notepad.exe` como stand-in permanente de demo es preferible a `outlook.exe`, dado que el comportamiento de proceso de Outlook (multi-proceso, relanzamientos Click-to-Run) lo hace mucho menos predecible para un guion reproducible.

No se tocó `hybrid_service.py`, ninguna constante de negocio, ni `--objetivo-nivel`/otros parámetros del script.
