# Sesión 28 — Impacto visual de las 6 escenas grabadas + hallazgo crítico de notificaciones

Fecha: 2026-08-16. Punto de partida: `hoja_comandos_demo_grabada.md` (sesión anterior,
mismo día) ya tenía las 6 escenas confirmadas contra API/Redis reales, pero pensadas
para leerse en consola, no para grabarse en cámara — poca narración, sin sincronía con
el navegador, un bug de bookkeeping que ocultaba 2 de las 6 acciones que la Escena 4
existe para mostrar, y una escena (conexión de red) sin ningún elemento visual propio.
No se tocó `hybrid_service.py` ni ninguna constante de negocio (`w_iso`, `vida_media_dias`,
umbrales, regla de piso), ni `agent/`, ni `api/` (salvo lectura), ni el código del
`frontend/`.

## Objetivo

Por cada una de las 6 escenas: identificar qué pasos son eventos simulados (POST directo
a la API) vs. acción real capturada por el agente, convertir a real lo que se pudiera sin
alterar el resultado del scoring, agregar narración en vivo uniforme, y resolver 3 casos
puntuales sin analogía visual obvia (conexión de red por loopback, umbrales en el
dashboard, bug de la tabla de Escena 4).

## Diagnóstico: qué era simulado vs. real, por escena

| Escena | Script | Simulado vs. real | Decisión |
|---|---|---|---|
| 1 | `caso_bajo_riesgo.py` | 100% `POST /eventos` directo, sin agente | Se mantiene simulada |
| 2 | `demo_exfil.py` | Ya 100% real (archivo/proceso real, agente real) | Sin cambios de fondo |
| 3 | `caso_app_no_monitoreada.py` | Ya 100% real (Notepad real, agente real) | Sin cambios de fondo |
| 4 | `catalogo_acciones.py` | 100% `POST /eventos` directo, sin agente | Se mantiene simulada |
| 5 | `caso_conexion_red.py` | Ya 100% real (socket loopback real, agente real) | Sin cambios de fondo |
| 6 | `demo_umbrales_config.py` | No manda eventos, ya es 100% real (`PUT` real) | Nada que convertir |

**Por qué Escenas 1 y 4 se mantienen simuladas (decisión explícita, no olvido):** la
Escena 1 necesita conteo/timing exacto de eventos para demostrar que el score se queda
estable en bajo/medio, y la Escena 4 necesita recorrer 2 pasadas de 6 acciones con
transiciones de nivel predecibles reconfigurando `/config/acciones` antes de cada una.
El polling no determinista del agente real (1s) arriesgaba romper exactamente lo que
cada una necesita demostrar. Se compensó con narración/banners en vez de acción real.

## Cambios implementados

### 1. `scripts/demo_narracion.py` (nuevo)

Helper de presentación puro, sin lógica de negocio, importado por las 6 escenas:
- `banner_escena(n_escena, paso, texto)` — banner uniforme `"ESCENA n/6 - Paso m: texto"`.
- `abrir_dashboard(url, no_abrir=False)` — `webbrowser.open` envuelto en `try/except`
  (nunca rompe la escena si no hay navegador disponible).
- `agregar_flags_navegador(parser)` — agrega `--dashboard-url` (default
  `http://localhost:5173`) y `--no-abrir-navegador` a cualquier parser.

### 2. Deep-link automático al dashboard (las 6 escenas)

El frontend usa ruta por path param (`/usuarios/:uid`, `frontend/src/App.tsx:97`), sin
`?uid=` — no hizo falta tocar código del frontend. Cada escena abre el navegador al
arrancar: Escenas 1/2/3/4/5 en `{dashboard-url}/usuarios/{uid}`, Escena 6 en
`{dashboard-url}/umbrales` (no tiene uid).

### 3. Banners de narración en las 6 escenas

Insertados en los puntos de transición ya existentes de cada script (preflight, arranque
de monitoreo, cada ciclo relevante, reporte final), numerados 1–6 en el mismo orden que
la hoja de comandos.

### 4. Escena 2 (`demo_exfil.py`) — banner de nivel alto + `--uid`/`--api-url` nuevos

El script nunca hablaba con la API. Se agregó un hilo de fondo (solo lectura, `GET
/usuarios/{uid}/score` cada ~1.5s) que imprime, apenas el nivel cruza a `alto` por
primera vez:

```
*** NIVEL ALTO ALCANZADO -- cortar grabacion aca si el objetivo es mostrar
terminar_procesos. Sigue subiendo a critico si no se corta la grabacion. ***
```

No interviene en los ciclos de archivos ni los frena — el script sigue igual que antes.

### 5. Escena 5 (`caso_conexion_red.py`) — barra de progreso en vivo

Elegida sobre otras opciones porque una conexión loopback no deja ningún rastro visible
en el SO por sí sola. Redibuja una línea (`\r`, cada ~0.2s) durante el `dwell` de cada
ciclo:

```
[■■■■■■□□□□] conexion ACTIVA  ciclo 07/25  puerto=51007  0.9/1.5s
```

Sin dependencias nuevas (`sys.stdout.write`/`flush`, ya disponible), marca exactamente
la ventana en la que `NetworkCollector` puede ver la conexión.

### 6. Escena 6 (`demo_umbrales_config.py`) — sincronía con `/umbrales` sin tocar frontend

Abre `/umbrales` al arrancar y pausa con `input()` después del `PUT` válido y después de
la restauración final, pidiendo hacer click en la ventana del navegador — dispara el
`refetchOnWindowFocus` default de TanStack Query (`ThresholdsConfigPage.tsx`, sin
polling propio) y refleja el cambio sin recargar. Requiere que el navegador esté en una
ventana separada de la terminal para que el evento de foco dispare.

### 7. Escena 4 (`catalogo_acciones.py`) — bug de bookkeeping arreglado + `--no-notify`

**Bug** (`scripts/catalogo_acciones.py:130`, antes del fix): `accion_por_nivel` guardaba
solo el primer `accion_id` visto por nivel dentro de la pasada. La API fuerza
`accion_id="alertar"` para eventos no-archivo mientras `state.total_events < 45`
(`api/app/scoring/hybrid_service.py:183-188`, regla de "usuario nuevo"), y el primer
evento en un nivel casi siempre cae en esa ventana — el dict quedaba congelado ahí
aunque eventos posteriores en la misma pasada sí recibían el `accion_id` real
(`suspender_proceso`/`notificar_admin`, confirmado por el log de la API). Fix: se
sobreescribe con el **último** valor visto por nivel, no el primero. Confirmado
corriendo el script: tabla final pasó de **4/6** (`AVISO: no se disparo(n)
['suspender_proceso', 'notificar_admin']`) a **6/6 acciones**.

**`--no-notify`** (modo adicional, default intacto): antes de correr, si algún nivel de
`notif_niveles` está en `True`, imprime una advertencia explícita con los niveles y los
`emails_admin` destino. Con la flag, en vez de tocar solo `medio` (ver hallazgo abajo),
apaga los 4 niveles antes de correr y restaura el original en el mismo `finally` que ya
restaura `/config/acciones`.

## ⚠️ Hallazgo crítico (no introducido por este cambio), encontrado depurando `--no-notify`

Al verificar que `--no-notify` realmente evitaba el email real, se descubrieron dos
problemas de entorno/configuración preexistentes:

1. **`SCORING_FAKE_REDIS` está fijado en `'0'`** en este entorno, vía `.env`, que se
   carga (a través de `agent.config`) **antes** de que `caso_bajo_riesgo.py` y
   `catalogo_acciones.py` ejecuten su propio `os.environ.setdefault("SCORING_FAKE_REDIS",
   "1")` — `setdefault` no pisa un valor ya presente. Confirmado con
   `fake_redis_activo() -> False`. Esto significa que el modo **default** (sin `--real`)
   de esos 2 scripts, documentado como "no toca infraestructura", **en este entorno pega
   contra Redis real** igual que `--real`. No se tocó `.env` — queda como decisión del
   autor (podría ser intencional de este entorno de sesión).

2. **`notif_niveles` en Redis real tiene `alto=True`** además de `medio=True` (default
   documentado: solo `medio=True`). Sin rastro de cuándo se activó — no es el mismo
   override de `/config/acciones` ya resuelto en `sesiones_25.md` (namespace distinto,
   confirmado sin desvío). Confirmado en vivo:
   `GET /config/notificaciones -> notif_niveles={'bajo': False, 'medio': True, 'alto':
   True, 'critico': False}`. **Relevante para la Escena 2**: escala a propósito hasta
   `alto` para mostrar `terminar_procesos`, así que con esta config **también dispara un
   email real**, riesgo no documentado hasta ahora. No se revirtió — requiere decisión
   del autor (`PUT /config/notificaciones` con `notif_niveles.alto=false` si se quiere
   volver al default documentado).

3. **Efecto lateral de esta sesión**: antes de descubrir los puntos 1 y 2, se corrió
   `catalogo_acciones.py` dos veces en modo "default" (sin saber que pegaba contra Redis
   real) para validar el bug fix → se enviaron **4 emails reales** a
   `fedemunta@gmail.com`/`ssantiagomociulsky@gmail.com`. En cuanto se detectó, el resto
   de la depuración se hizo con `notificar_admin_si_corresponde` mockeada (0 envíos
   reales más), hasta confirmar que el `--no-notify` corregido deja
   `get_notif_niveles()` en `{False, False, False, False}` durante toda la corrida
   (verificado con un spy sobre la función, 92 llamadas observadas, todas en `False`).

**Recomendación antes de grabar**: correr `GET /config/notificaciones` contra la API
real y decidir si restaurar `notif_niveles.alto=false`; tener presente el punto 1 si se
corre alguno de los 2 scripts sin `--real` esperando que no toque infraestructura real.

## Verificación realizada

- `python -m py_compile` sobre los 7 archivos: OK.
- `--help` de los 6 scripts: los flags nuevos registran sin error de sintaxis.
- `caso_bajo_riesgo.py` sin flags nuevos (default, fake-redis nominal): banners
  aparecen, comportamiento idéntico al ya confirmado, exit 0.
- `catalogo_acciones.py` (default): confirmado 6/6 acciones en la tabla (bug arreglado).
- `catalogo_acciones.py --no-notify`: confirmado con spy + mock que `get_notif_niveles()`
  se mantiene en `{False, False, False, False}` durante toda la corrida (0 llamadas
  reales a `notificar_admin_si_corresponde`), y que `/config/acciones` y
  `/config/notificaciones` quedan restaurados a su valor original al terminar.
- **No se corrieron end-to-end** las Escenas 2/3/5/6 completas (necesitan agente real y,
  por el hallazgo #2, podrían disparar más emails reales al llegar a nivel `alto`) —
  quedan para que el autor las corra con `--no-notify`/la config que decida.

## Archivos tocados

- `scripts/demo_narracion.py` (nuevo)
- `scripts/caso_bajo_riesgo.py`
- `scripts/demo_exfil.py`
- `scripts/caso_app_no_monitoreada.py`
- `scripts/catalogo_acciones.py`
- `scripts/caso_conexion_red.py`
- `scripts/demo_umbrales_config.py`
- `docs/general/hoja_comandos_demo_grabada.md` (sección nueva con comandos finales y el
  hallazgo crítico)

Sin cambios en `agent/`, `api/` (solo lectura), ni en código de `frontend/`.

## Estado

Las 6 escenas tienen narración uniforme, deep-link al dashboard, y los 3 casos
particulares resueltos. El bug de Escena 4 está arreglado y confirmado. Pendiente de
decisión del autor antes de grabar: qué hacer con `notif_niveles.alto=true` (hallazgo
crítico #2) y si `SCORING_FAKE_REDIS='0'` en este entorno es intencional (hallazgo #1).
No apta para grabación en cámara sin que el autor revise esos dos puntos primero.
