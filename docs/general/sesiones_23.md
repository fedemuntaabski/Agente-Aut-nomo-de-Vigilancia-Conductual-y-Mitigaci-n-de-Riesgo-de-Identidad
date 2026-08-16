# Sesión 23 — Vuelta a `notepad.exe`, reencuadre narrativo y fix de polling en `caso_app_no_monitoreada.py`

Fecha: 2026-08-16

## Pedido

Tres ajustes de código a `scripts/caso_app_no_monitoreada.py`, en base a lo que dejó
`sesiones_22.md` (validación con `outlook.exe` real, descartada para la grabación final
por comportamiento de proceso impredecible), más una validación end-to-end que confirme
que los cambios funcionan.

## 1. Marcador default → `notepad.exe`

`APP_MARKER_DEFAULT` vuelve a `notepad.exe` (línea 79), validado como estable en
`sesiones_20.md`. `--app-marker` sigue existiendo como override.

**Hallazgo no pedido explícitamente pero necesario para que el punto 1 funcione**:
`agent/config.py:32-37` define `DEFAULT_APP_MARKERS` como una allowlist de apps de
exfiltración (`7z.exe`, `winrar.exe`, `dropbox.exe`, `outlook.exe`, etc.) — `notepad.exe`
nunca estuvo ahí. Con `outlook.exe` como default viejo, el script podía omitir
`--app-marker` en el comando sugerido para el agente porque coincidía con el default real
del agente. Con `notepad.exe` eso ya no es así: si el comando impreso no llevaba
`--app-marker notepad.exe` explícito, el agente jamás iba a generar `app_enabled`/
`app_disabled` para Notepad y la escena hubiera quedado muda. Se corrigió la lógica
condicional en `main()` para imprimir siempre `--app-marker {marker}` explícito (líneas
280-287), igual que se hizo a mano en `sesiones_20.md`. Se corrigieron también dos
ejemplos de comando en el docstring que tenían el mismo problema (línea 32, uso típico).

## 2. Reencuadre narrativo

Docstring y prints dejan de asumir un cliente de correo. Título del docstring, párrafo
explicativo, comentario de cámara, header de `preflight()`, header de `monitorear()` y
`description` del parser pasan de "acceso a un canal de comunicación no monitoreado" a
"acceso a una aplicación fuera del inventario de recursos vigilados por archivo" (o
variantes cortas de esa idea para los headers de consola). Se agregó una nota en el
docstring apuntando a `sesiones_22.md` como precedente de por qué no usar un marcador
tipo cliente de correo real como default. No se tocaron `UID_DEFAULT`
(`demo-canal-no-monitoreado`) ni el nombre del archivo — el pedido fue sobre
prints/docstring, no sobre identificadores.

## 3. Fix del bug de polling (hallazgo #4 de sesiones_22)

En `monitorear()`, la condición de corte comparaba solo la lectura *actual* contra el
objetivo. Se agregó `max_nivel_orden`/`max_nivel_nombre`, actualizados en cada lectura
exitosa de score, y la condición de corte pasó a ser "máximo visto hasta ahora >=
objetivo" en vez de solo la última lectura — cubre el caso de una lectura intermedia que
alcanzó el nivel objetivo pero ya decayó para la siguiente consulta. El mensaje de corte
distingue si fue la lectura actual o el máximo histórico el que cruzó el objetivo. El
timeout (ya existía, no era un cuelgue silencioso) ahora reporta el máximo nivel
observado durante todo el run y sugiere bajar `--poll-interval` si las transiciones van
más rápido que el intervalo configurado. El reporte final también muestra el nivel
máximo observado junto al nivel/score finales.

No se cambiaron los defaults de `--poll-interval` (2.0s) ni `--timeout` (180s).

## 4. Validación end-to-end

Setup real, mismo protocolo que `sesiones_20.md`:

- API: `.venv/Scripts/python.exe -m uvicorn app.scoring.main:app --port 8001` desde
  `api/`, `.env` del repo (`SCORING_FAKE_REDIS=0`). `/health` →
  `redis_ok=true, redis_modo=real, postgres_ok=true`.
- Reset limpio de `demo-canal-no-monitoreado` vía `POST /usuarios/{uid}/reset` con
  `SCORING_ADMIN_KEY`.
- Agente real: `python -m agent.main --uid demo-canal-no-monitoreado --app-marker
  notepad.exe --dry-run-enforcement` — confirmado detectando `app_enabled`/
  `app_disabled` desde el primer ciclo (log del agente muestra la secuencia esperada,
  score subiendo de forma incremental, sin ninguno de los síntomas de Outlook:
  sin ráfaga de cold-start, sin flapping post-cierre).
- Script: `python scripts/caso_app_no_monitoreada.py --no-reset` (reset ya hecho a
  mano para poder correr el script sin bloquear en el prompt interactivo).
- Ciclos de apertura/cierre reales de `notepad.exe` (automatizados vía
  `Start-Process`/`Stop-Process` para esta validación, mismo efecto que abrir/cerrar a
  mano): ~55 ciclos en total, en lotes, mientras el script monitoreaba en paralelo.

### Resultado

| Momento | score | nivel |
|---|---|---|
| cold-start (`login_successful`) | 31.34 | bajo |
| tras ~8 ciclos | 22.66 | bajo |
| tras ~23 ciclos | 36.71 | bajo |
| tras ~43 ciclos | 39.17 | bajo |
| corte del script | 40.57 | **medio** |
| lectura inmediatamente posterior | 41.52 | medio |

El script cortó solo, en la rama de "lectura actual alcanzó el objetivo" (no necesitó la
rama de máximo histórico — en esta corrida el poll sí capturó el cruce en vivo).
Reporte final:

```
nivel_sugerido:   medio
risk_score_hibrido: 40.568710455664814
accion_id:        alertar
accion_sugerida:  Registrar para revision periodica. Sin alerta activa.
cobertura:        completa
nivel maximo observado (todo el monitoreo): medio
tiempo transcurrido: 108.1s
```

`accion_id=alertar` en todo momento, consistente con `sesiones_20.md`/`sesiones_22.md`
(mapeo vigente `alto→alertar` sigue activo, ver memoria `accion-alto-override-activo`).

### Respuesta directa a los 4 puntos del pedido

1. **Marcador default vuelto a `notepad.exe`**: sí, y con el fix del comando impreso del
   agente (sin el cual la escena hubiera quedado muda con el nuevo default).
2. **Reencuadre narrativo aplicado**: sí, sin comprometerse a semántica de email en
   ningún print/docstring restante.
3. **Fix del bug de polling aplicado**: sí — corte por máximo histórico en vez de solo
   última lectura, timeout con contexto explícito, sin cambios a los defaults de
   `--poll-interval`/`--timeout`.
4. **Validación end-to-end**: sí — 108.1s hasta "medio" con el script corriendo en
   paralelo a los ciclos reales de Notepad, sin cuelgues, sin comportamiento inesperado.
   Bajo esta corrida puntual (55 ciclos automatizados en ráfagas rápidas en vez de 15
   ciclos espaciados manualmente como en sesiones_20), el tiempo real hasta "medio" cayó
   dentro de la ventana de ~1-2 minutos que pide el guion, aunque con más ciclos que el
   rango "3-5" mencionado en el pedido — la cantidad de ciclos necesaria depende del
   ritmo de apertura/cierre, no solo del conteo; un operador real cadenciando 3-5 ciclos
   más lentos y deliberados en cámara (como hizo sesiones_20 con Notepad) es una
   expectativa razonable de seguir sosteniendo, pero no fue lo que se reprodujo
   exactamente acá (esta corrida priorizó velocidad para validar el fix, no imitar el
   ritmo de cámara).

## Limpieza

Proceso del agente y de la API (levantados solo para esta validación) fueron detenidos
al terminar. No quedaron procesos de fondo corriendo.

## Cambios NO aplicados

No se tocó `hybrid_service.py` ni ninguna constante de negocio (`w_iso`,
`vida_media_dias`, umbrales, `regla_piso`). No se renombró `UID_DEFAULT` ni el archivo.
No se cambiaron los defaults de `--poll-interval`/`--timeout`.
