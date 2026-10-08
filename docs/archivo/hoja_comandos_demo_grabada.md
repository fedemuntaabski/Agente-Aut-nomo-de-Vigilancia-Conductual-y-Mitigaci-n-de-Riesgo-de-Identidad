# Hoja de comandos — demo grabada (6 escenas), confirmada 2026-08-16

> **Archivado 2026-08-19** — superseded por `docs/general/manual_grabacion_6_escenas.md` (marca
> ya presente más abajo desde antes; esta nota solo documenta el movimiento físico a
> `docs/archivo/`).

> ⚠️ **SUPERSEDIDO (sesión 30, 2026-08-16)**: este archivo queda como
> historial de cómo se llegó al estado actual — tiene capas contradictorias
> entre sí (secciones que dicen que Escenas 1/4 "se mantienen simuladas,
> decisión no olvido" y, más abajo, secciones posteriores que ya las muestran
> con agente real; mezcla de puertos `:8001`/`:8002`). **Para grabar, usar
> exclusivamente `docs/general/manual_grabacion_6_escenas.md`** — documento
> único, sin contradicciones, con los comandos ya consolidados. Ver
> `docs/general/sesiones_30.md` para el detalle de la consolidación.

## Actualizacion 2026-08-16 (sesion 29): las 6 escenas ahora son agente real,
## se graban como 6 videos independientes

Ver `docs/general/sesiones_29.md` para el detalle completo y la evidencia real
de esta actualizacion. Resumen de lo que cambio respecto a la version de mas
abajo (queda como historial, no se borra):

- Escena 1 (`caso_bajo_riesgo.py`) y Escena 4 (`catalogo_acciones.py`) dejaron
  de ser simuladas (`POST /eventos` directo) y pasaron a agente real, mismo
  patron de dos terminales que Escenas 2/3/5. El modo `--real`/fake-redis que
  tenian se elimino: ahora son real-only.
- `demo_exfil.py` (Escena 2) sumo `--no-notify`, mismo patron que ya tenia
  `catalogo_acciones.py`.
- Cada escena se graba como pieza independiente (comandos exactos en la
  seccion "Comandos finales por escena, para grabar cada una sola" mas abajo),
  no como un corte unico continuo.
- Limitacion real confirmada en vivo: la Escena 4 demuestra 4/6 acciones de
  forma confiable (no 6/6) -- el nivel 'alto' no aparece como lectura estable
  con esta calibracion, salta directo de 'medio' a 'critico'. Ver
  `sesiones_29.md` para el detalle y las 3 preguntas abiertas para el autor.

Todos los comandos de esta hoja fueron corridos de verdad en esta sesión contra
la API real (`.venv/Scripts/python.exe -m uvicorn app.scoring.main:app --port 8001`,
Redis/Postgres reales) — no son copiados de sesiones anteriores sin probar.

Confirmado por `scripts/*.py`: son exactamente 6 escenas, no hay una 7ª. El resto
de `scripts/*.py` son notebooks-helpers, generadores de Word, o herramientas
generales (`simulate_day_pass.py`, `simulator.py`, `ensayo_demo_pep.py`,
`run_regression_test.py`) — no escenas de esta demo.

## Cambio hecho en esta sesión: modo `--real` en 2 scripts

`scripts/caso_bajo_riesgo.py` y `scripts/catalogo_acciones.py` corrían **solo**
in-process contra fake-redis (`SCORING_FAKE_REDIS=1`, `TestClient`). No tenían
ningún modo real — no era que ya existiera y no lo conocieras.

Se agregó `--real` (+ `--api-url`) a ambos, **modo adicional** que no toca el
default:

- Sin `--real`: exactamente el mismo comportamiento de antes (`SCORING_FAKE_REDIS=1`,
  `TestClient`, sin infraestructura). `run_regression_test.py` no depende de
  ninguno de los dos scripts — no se tocó nada que pudiera romperlo. Confirmado
  corriendo ambos scripts en modo default después del cambio: comportamiento
  idéntico (mismos scores, `http://testserver` en los logs de `httpx`).
- Con `--real`: usa `requests.Session` contra la API real (mismo patrón que
  `demo_exfil.py`/`caso_app_no_monitoreada.py`/`caso_conexion_red.py`), sin
  importar `app.scoring.main`/TestClient (evita cargar tensorflow innecesariamente
  en `caso_bajo_riesgo.py`; en `catalogo_acciones.py` no se evita del todo porque
  `ensayo_demo_pep.py`, del que reusa `construir_guion`, igual importa
  `app.scoring.main` — arranque más lento pero funcionalmente correcto).
  Confirmado contra la API real: `caso_bajo_riesgo.py --real` dejó el score de
  `usuario-normal-demo` en Redis real (verificado con `GET /usuarios/.../score`);
  `catalogo_acciones.py --real` reconfiguró `/config/acciones` en vivo en las 2
  pasadas y lo restauró al original al terminar (verificado con `GET
  /config/acciones` antes/después, idéntico).

**Aviso no relacionado con el cambio, encontrado corriendo `catalogo_acciones.py`
(default y `--real`)**: cualquier corrida que pase por nivel `medio` dispara el
servicio real de notificaciones (Gemini + SMTP) y manda emails reales a
`fedemunta@gmail.com`/`ssantiagomociulsky@gmail.com` (`notif_niveles.medio=true`
por default — ver [[medio-notificar-admin-mapeo-runtime-vigente]]). Esto es
preexistente (no lo introduje yo, ya lo hace `ensayo_demo_pep.py`/`TestClient`
porque `SCORING_FAKE_REDIS` solo fakea Redis, no SMTP/Gemini) y pasó dos veces
durante la validación de esta sesión. Tenerlo presente antes de correr
`catalogo_acciones.py` repetidas veces en ensayos.

También preexistente, no introducido ni arreglado en esta sesión:
`catalogo_acciones.py` termina con `AVISO: no se disparo(n) ['suspender_proceso',
'notificar_admin']` incluso con los ciclos default — el bookkeeping propio del
script (que arma la tabla final a partir del campo `accion_id` de la respuesta
sincrónica de `/eventos`) no ve esas dos acciones aunque el log de la API confirma
que sí se disparan (`notificar_admin` se ve en el log real). Es un detalle de
presentación del script, no del scoring; no se tocó.

## Preflight común (correr antes de grabar cualquier escena)

```powershell
cd api
../.venv/Scripts/python.exe -m uvicorn app.scoring.main:app --port 8001
```

Esperar ~25-30s (carga TensorFlow/LSTM). Confirmar:

```
curl http://127.0.0.1:8001/health
```

Esperado (confirmado ahora mismo): `"redis_ok":true,"redis_modo":"real","postgres_ok":true,"artefactos_cargados":true`.

```
curl -H "X-API-Key: <SCORING_ADMIN_KEY>" http://127.0.0.1:8001/config/acciones
```

Esperado y **confirmado sin desvío ahora mismo** (2026-08-16):
`{"bajo":"alertar","medio":"alertar","alto":"terminar_procesos","critico":"terminar_y_denegar"}`
— coincide con `ACCIONES_DEFAULT`. El override que se arregló en `sesiones_25.md`
sigue arreglado, no volvió a desviarse.

---

## Escena 1 — Caso bueno / bajo riesgo (`caso_bajo_riesgo.py`)

Preflight: ninguno especial (uid propio `usuario-normal-demo`, se resetea solo).

```powershell
.venv/Scripts/python.exe scripts/caso_bajo_riesgo.py --real --api-url http://127.0.0.1:8001
```

Confirmado ahora: corrida completa, niveles `bajo`/`medio`, nunca `alto`/`critico`
(exit 0), score visible en `GET /usuarios/usuario-normal-demo/score` contra Redis
real.

---

## Escena 2 — Exfiltración (`demo_exfil.py`)

Preflight:

```powershell
curl -X POST -H "X-API-Key: <SCORING_ADMIN_KEY>" http://127.0.0.1:8001/usuarios/demo-pfi/reset
```

Terminal 1 (agente real):

```powershell
.venv/Scripts/python.exe -m agent.main --uid demo-pfi --country AR --hora-simulada 11 --dry-run-enforcement
```

Terminal 2 (script, después de que el agente ya esté sondeando):

```powershell
.venv/Scripts/python.exe scripts/demo_exfil.py --ciclos 10 --pausa 1.2 --vpn RU --vpn-desde-ciclo 1
```

Post-escena: `.venv/Scripts/python.exe -m agent.main --revert` (limpia el override
de país/IP y el ACL) + reset del uid.

### Resultado punto (a) — confirmado ahora, con evidencia de log

**`nivel=alto` dispara `accion_id=terminar_procesos` de forma orgánica**, ya sin
el override que se corrigió en `sesiones_25.md`. Log real del agente:

```
score=88.30259427849819 nivel=alto cobertura=completa accion_id=terminar_procesos isLocalIP=False
ENFORCEMENT (terminar_procesos): [dry-run] terminar bash.exe (pid=...)
```

Nota de calibración: con `--ciclos 5` (default) a hora 11, **no** se llegó a
`alto` solo con ráfagas de archivos repetidas (se estancó en `medio`, ~55-62,
asintótico — mismo patrón documentado para `caso_conexion_red.py` en
`sesiones_26.md`). Hizo falta agregar `--vpn RU` (segundo factor país) para
escalar limpio a `alto`/`terminar_procesos`. Para la grabación, si el objetivo es
mostrar específicamente `terminar_procesos` en `alto` (no `critico`), usar el
comando de arriba tal cual (`--vpn RU --vpn-desde-ciclo 1`) y cortar la grabación
apenas aparece `alto` en el dashboard, antes de que siga subiendo a `critico`.

---

## Escena 3 — App fuera del inventario vigilado (`caso_app_no_monitoreada.py`)

Preflight:

```powershell
curl -X POST -H "X-API-Key: <SCORING_ADMIN_KEY>" http://127.0.0.1:8001/usuarios/demo-canal-no-monitoreado/reset
```

Terminal 1 (agente real — marcador `notepad.exe`, confirmado estable desde
`sesiones_20.md`/`sesiones_23.md`, `outlook.exe` fue descartado):

```powershell
.venv/Scripts/python.exe -m agent.main --uid demo-canal-no-monitoreado --app-marker notepad.exe --dry-run-enforcement
```

Terminal 2:

```powershell
.venv/Scripts/python.exe scripts/caso_app_no_monitoreada.py --no-reset --api-url http://127.0.0.1:8001
```

Abrir y cerrar Notepad varias veces mientras el agente sondea (el script monitorea
y corta solo al llegar al nivel objetivo, default `medio`).

Confirmado ahora: corrida real end-to-end (preflight → agente real → monitoreo →
reporte final) funcionó correctamente. En esta corrida particular llegó a `alto`
casi de inmediato por estado residual de una corrida previa en la misma sesión
(cold-start del primer evento del día); no invalida el comando, solo indica
resetear bien el uid antes de grabar (el `curl .../reset` de arriba).

---

## Escena 4 — Catálogo de acciones (`catalogo_acciones.py`)

Preflight: ninguno especial (uid propio `catalogo-acciones-demo`, se resetea solo
en cada pasada). **No requiere agente** — solo lee `accion_id` de las respuestas
de `/eventos`.

```powershell
.venv/Scripts/python.exe scripts/catalogo_acciones.py --real --api-url http://127.0.0.1:8001
```

Confirmado ahora contra la API real: reconfigura `/config/acciones` en vivo (2
pasadas), se ve reflejado en el dashboard mientras corre, y lo restaura al
mapeo original al terminar (verificado con `GET /config/acciones` antes/después).
Ver aviso de emails reales arriba.

---

## Escena 5 — Conexión de red saliente (`caso_conexion_red.py`)

Preflight:

```powershell
curl -X POST -H "X-API-Key: <SCORING_ADMIN_KEY>" http://127.0.0.1:8001/usuarios/demo-conexion-red/reset
```

Terminal 1 (agente real):

```powershell
.venv/Scripts/python.exe -m agent.main --uid demo-conexion-red --process-marker caso_conexion_red.py --dry-run-enforcement --api-url http://127.0.0.1:8001
```

Terminal 2 (default, **sin VPN** — confirmado limpio, es el default recomendado
para grabar):

```powershell
.venv/Scripts/python.exe scripts/caso_conexion_red.py
```

Resultado esperado (confirmado en `sesiones_26.md`, Corrida 1): nivel `medio`,
score ~66.85, sin contaminación.

### Resultado punto (b) — variante `--vpn`: **no se pudo reconfirmar limpio en esta sesión**

Comando pendiente de reconfirmar (documentado, no corrido limpio hoy):

```powershell
.venv/Scripts/python.exe scripts/caso_conexion_red.py --vpn RU --vpn-desde-ciclo 13 --objetivo-nivel alto
```

Motivo, con transparencia total: el preflight propio de este script escanea
**todos los procesos del sistema** buscando su propio nombre de archivo
(`marcador_en_uso()`, para evitar colisión de `NetworkCollector`). En el entorno
sandbox donde corrí esta validación, cualquier forma de lanzar el script —
directo, en background, vía `Start-Process`, vía `subprocess.Popen` detached —
terminó teniendo, en el momento exacto del preflight, algún proceso intermedio
propio de la herramienta (wrapper de shell, launcher de venv) cuyo cmdline
contenía literalmente el texto `caso_conexion_red.py`, y el script lo interpretó
como "otro proceso ya tiene el marcador", abortando con exit 1 antes de generar
ningún evento. Confirmé con un diagnóstico dedicado (importando las funciones
reales del script) que el estado de procesos, tomado en un instante aislado, es
limpio (`marcador_en_uso() -> False`) — el choque es contra procesos transitorios
de mi propio mecanismo de lanzamiento, no contra ruido real de la máquina ni
contra un bug de scoring. **En un setup real de dos terminales (el que vas a usar
para grabar) esto no debería pasar** — la sesión de terminal del operador no
tiene ese wrapper intermedio.

No lo forcé más allá de un tiempo razonable de intento. Siguiendo lo que pediste
para este caso: **el default de esta hoja para grabar es la variante sin VPN**
(arriba, confirmada limpia). La variante `--vpn` queda documentada pero
**no garantizada** — antes de grabarla, correrla una vez de prueba en tu propia
terminal (sin el sandbox de esta sesión) para confirmarla vos; el mecanismo en sí
(combinar red + país simulado para escalar a alto/crítico) ya está validado por
analogía directa con la Escena 2 (`demo_exfil.py --vpn`, confirmado limpio en el
punto (a) de esta misma sesión, mismo mecanismo de override de país).

Post-escena (si se usó `--vpn`): `.venv/Scripts/python.exe -m agent.main --revert`.

---

## Escena 6 — Umbrales configurables (`demo_umbrales_config.py`)

Preflight: ninguno especial. **No requiere agente**, solo la API.

```powershell
.venv/Scripts/python.exe scripts/demo_umbrales_config.py --api-url http://127.0.0.1:8001
```

Confirmado ahora, salida real completa: `PUT /config/umbrales` válido aplica sin
restart (RF-16), `PUT` inválido con rangos solapados rechaza con 400 y detalle
exacto (`"los rangos deben ser contiguos, sin huecos ni solapes (75.0 != 70.0)"`,
RF-15), umbrales restaurados al original al final, y `/config/acciones` sin
cambios (namespace separado confirmado).

---

## Limpieza post-sesión (ya hecha)

Reset de `demo-pfi`, `demo-canal-no-monitoreado`, `demo-conexion-red`,
`usuario-normal-demo`, `catalogo-acciones-demo`. Sin overrides de país/IP activos
(`country_override.txt`/`islocalip_override.txt` no existen). Sin procesos de
agente colgados (solo la API real sigue corriendo en :8001).

---

## Sesión 2026-08-16 (continuación) — mejoras de presentación para grabación

Se agregó narración en vivo (`scripts/demo_narracion.py`, banners "ESCENA
N/6 - Paso M"), deep-link automático al dashboard, un indicador visual en
Escena 5, y se arregló el bug de bookkeeping de Escena 4. **No se tocó**
`hybrid_service.py` ni ninguna constante de negocio (`w_iso`,
`vida_media_dias`, umbrales, regla de piso).

### Comandos finales (con los flags nuevos)

Todos los scripts ahora aceptan `--dashboard-url` (default
`http://localhost:5173`) y `--no-abrir-navegador`. Si el frontend corre en
otro puerto, pasar `--dashboard-url` explícito.

```powershell
# Escena 1
.venv/Scripts/python.exe scripts/caso_bajo_riesgo.py --real --api-url http://127.0.0.1:8001

# Escena 2 (Terminal 1: agente real, igual que antes; Terminal 2: el script)
.venv/Scripts/python.exe scripts/demo_exfil.py --ciclos 10 --pausa 1.2 --vpn RU --vpn-desde-ciclo 1 --uid demo-pfi --api-url http://127.0.0.1:8001

# Escena 3
.venv/Scripts/python.exe scripts/caso_app_no_monitoreada.py --no-reset --api-url http://127.0.0.1:8001

# Escena 4 (agregar --no-notify para ensayar sin mandar emails reales)
.venv/Scripts/python.exe scripts/catalogo_acciones.py --real --api-url http://127.0.0.1:8001 [--no-notify]

# Escena 5
.venv/Scripts/python.exe scripts/caso_conexion_red.py

# Escena 6
.venv/Scripts/python.exe scripts/demo_umbrales_config.py --api-url http://127.0.0.1:8001
```

`demo_exfil.py` (Escena 2) ahora acepta `--uid`/`--api-url` (default
`demo-pfi`/`http://localhost:8001`): son solo para el sondeo de solo-lectura
que dispara el banner `*** NIVEL ALTO ALCANZADO ***` en el momento exacto en
que el score cruza a `alto` (no interviene en los ciclos de archivos, el
script sigue corriendo igual que antes).

### Por qué Escenas 1 y 4 se mantienen simuladas (decisión, no olvido)

Ambas necesitan control fino y determinismo (conteo/timing exacto de eventos
para Escena 1; 2 pasadas con transiciones de nivel predecibles reconfigurando
`/config/acciones` para Escena 4) que el polling no determinista del agente
real (1s) arriesgaría romper. Se compensó con banners de narración en vez de
convertirlas a agente real.

### Escena 5 — indicador visual elegido

Barra de progreso en consola (`\r`, redibujada cada ~0.2s) durante el
`dwell` de cada ciclo: `[■■■■■■□□□□] conexion ACTIVA ciclo 07/25 puerto=51007
0.9/1.5s`. Se eligió por no requerir dependencias nuevas y por marcar
exactamente la ventana en la que `NetworkCollector` puede ver la conexión.

### Escena 6 — sincronía con `/umbrales` en el navegador

El script abre `{dashboard-url}/umbrales` al arrancar y pausa con
`input()` después del `PUT` válido y después de la restauración final,
pidiendo hacer click en la ventana del navegador (dispara
`refetchOnWindowFocus` de TanStack Query, sin recargar). **Requiere que el
navegador esté en una ventana separada de la terminal** — si el navegador
está en la misma ventana (otra pestaña), el evento de foco no dispara igual.

### Escena 4 — bug de bookkeeping arreglado, confirmado

`accion_por_nivel` (scripts/catalogo_acciones.py) guardaba solo el primer
`accion_id` visto por nivel, casi siempre `"alertar"` forzado por la regla de
"usuario nuevo" (`hybrid_service.py`, `state.total_events < 45`). Ahora se
queda con el último (el estabilizado). Confirmado corriendo el script hoy:
tabla final pasó de `4/6` (con `AVISO: no se disparo(n)
['suspender_proceso', 'notificar_admin']`) a **`6/6 acciones`**.

### ⚠️ Hallazgo crítico, no introducido por este cambio, encontrado depurando `--no-notify`

**1. `SCORING_FAKE_REDIS` está fijado en `'0'` en este entorno** (vía `.env`,
carga antes de que `caso_bajo_riesgo.py`/`catalogo_acciones.py` hagan
`os.environ.setdefault("SCORING_FAKE_REDIS", "1")` — `setdefault` no pisa un
valor ya presente). Confirmado con `fake_redis_activo() -> False` en este
entorno. Esto significa que el modo **default** (sin `--real`) de esos 2
scripts, documentado como "no toca la máquina ni infraestructura", **en este
entorno pega contra Redis real igual que `--real`**. No se tocó `.env` ni se
intentó arreglar esto — queda para que el autor decida (puede ser
intencional del entorno de esta sesión).

**2. `notif_niveles` en Redis real tiene `alto=True` además de `medio=True`**
(default documentado: solo `medio=True`). No hay evidencia de cuándo ni por
qué se activó — no es el override de `/config/acciones` que ya se
había arreglado en `sesiones_25.md` (ese es un namespace distinto, confirmado
sin desvío arriba). Confirmado en vivo:
`GET /config/notificaciones -> notif_niveles={'bajo': False, 'medio': True,
'alto': True, 'critico': False}`. **Esto es relevante para grabar la
Escena 2**: como esa escena escala a propósito hasta `alto` (para mostrar
`terminar_procesos`), con esta config activa **también va a mandar un email
real** a `fedemunta@gmail.com`/`ssantiagomociulsky@gmail.com`, cosa que no
estaba documentada como riesgo de esa escena hasta ahora. No se revirtió el
valor -- requiere decisión del autor (`PUT /config/notificaciones` con
`notif_niveles.alto=false` si se quiere volver al default documentado).

**3. Efecto lateral de esta sesión de depuración**: se mandaron **4 emails
reales** a `fedemunta@gmail.com`/`ssantiagomociulsky@gmail.com` corriendo
`catalogo_acciones.py` en modo default (2 corridas, sin saber todavía que
"default" pegaba contra Redis real) antes de descubrir los puntos 1 y 2 de
arriba. A partir de ese momento se verificó todo con la función de envío
mockeada (sin más envíos reales) hasta confirmar que `--no-notify` corregido
(apaga los 4 niveles, no solo `medio` -- para ser robusto al drift del punto
2) deja `get_notif_niveles()` en `{False, False, False, False}` durante toda
la corrida.

**Recomendación antes de grabar**: correr
`GET /config/notificaciones` contra la API real y decidir si restaurar
`notif_niveles.alto=false`, y tener presente el punto 1 si se corre alguno
de los 2 scripts sin `--real` esperando que no toque infraestructura real.

---

## Comandos finales por escena, para grabar cada una sola (sesión 29, 2026-08-16)

Cada escena es un video independiente: preflight propio, reset propio, sin
depender de que otra escena haya dejado el uid o los overrides de VPN
limpios. `--no-notify` evita emails reales; sin ella, revisar primero
`GET /config/notificaciones` (`notif_niveles` puede tener `alto=true`, ver
arriba). Ver `sesiones_29.md` para la evidencia real de cada una.

### Escena 1 — Caso bueno / bajo riesgo (agente real)

```powershell
# Terminal 1
.venv/Scripts/python.exe -m agent.main --uid usuario-normal-demo --watch-dir C:/PFI_DEMO/normal --country AR --hora-simulada 11 --dry-run-enforcement

# Terminal 2
.venv/Scripts/python.exe scripts/caso_bajo_riesgo.py
```

### Escena 2 — Exfiltración (agente real, ya validada, ahora con --no-notify)

```powershell
# Terminal 1
.venv/Scripts/python.exe -m agent.main --uid demo-pfi --country AR --hora-simulada 11 --dry-run-enforcement

# Terminal 2
.venv/Scripts/python.exe scripts/demo_exfil.py --ciclos 10 --pausa 1.2 --vpn RU --vpn-desde-ciclo 1 --uid demo-pfi --no-notify
```

Post-escena: `.venv/Scripts/python.exe -m agent.main --revert` (limpia override de país/IP).

### Escena 3 — App fuera del inventario vigilado (agente real, ya validada)

```powershell
# Terminal 1
.venv/Scripts/python.exe -m agent.main --uid demo-canal-no-monitoreado --app-marker notepad.exe --dry-run-enforcement

# Terminal 2
.venv/Scripts/python.exe scripts/caso_app_no_monitoreada.py
```

### Escena 4 — Catálogo de acciones (agente real, 2 pasadas; 4/6 acciones confiables — ver limitación arriba)

```powershell
# Terminal 1 (UNA sola vez para las 2 pasadas)
.venv/Scripts/python.exe -m agent.main --uid catalogo-acciones-demo --watch-dir C:/PFI_DEMO/confidencial --hora-simulada 11 --dry-run-enforcement

# Terminal 2
.venv/Scripts/python.exe scripts/catalogo_acciones.py --no-notify
```

### Escena 5 — Conexión de red saliente (agente real, ya validada)

```powershell
# Terminal 1
.venv/Scripts/python.exe -m agent.main --uid demo-conexion-red --process-marker caso_conexion_red.py --dry-run-enforcement

# Terminal 2
.venv/Scripts/python.exe scripts/caso_conexion_red.py
```

Variante `--vpn RU --vpn-desde-ciclo 13 --objetivo-nivel alto`: documentada,
no confirmada limpia en ninguna sesión que corrió por herramienta automatizada
(sesión 26 y sesión 29, mismo síntoma: un proceso wrapper del lanzador
contamina el propio chequeo de marcador). Correrla en una terminal real
propia, sin lanzador intermedio, antes de asumir que funciona.

### Escena 6 — Umbrales configurables (sin agente, ya validada)

```powershell
.venv/Scripts/python.exe scripts/demo_umbrales_config.py
```

### Preflight común a las 6 (repetir antes de cada una si se grava en sesiones separadas)

```powershell
curl http://127.0.0.1:8001/health   # confirmar redis_modo:"real"
```

Si alguna escena necesita un uid limpio y no se corrió el reset explícito de
esa escena, resetear a mano:
`curl -X POST -H "X-API-Key: <SCORING_ADMIN_KEY>" http://127.0.0.1:8001/usuarios/<uid>/reset`
