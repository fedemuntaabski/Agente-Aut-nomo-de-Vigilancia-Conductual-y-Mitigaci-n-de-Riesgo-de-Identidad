# Manual final de grabación — 6 escenas (documento único)

> **2026-10-14**: se agregó la **Escena 7 (integración con el IAM / Keycloak)**,
> ensayada de punta a punta. El nombre del archivo se mantiene por las
> referencias existentes.

Fecha: 2026-08-16 (sesión 30). Reemplaza y consolida
`docs/general/hoja_comandos_demo_grabada.md` (queda como historial, con
banner de superación al principio — no se borró). Fuente de verdad para
cada comando/resultado: sesiones 20-29, todas corridas reales contra Redis
real (`SCORING_FAKE_REDIS=0`), citadas donde corresponde.

Este documento es exclusivamente operativo (comandos + qué esperar). No se
tocó `hybrid_service.py`, ninguna constante de negocio (`w_iso`,
`vida_media_dias`, umbrales, regla de piso, `ACCIONES_DEFAULT`), ni
`agent/`/`api/` salvo lectura, al escribirlo.

---

> **Ajuste 2026-10-26 (corrida contra AWS y local, mismo resultado):** con los modelos actuales el score sube con el volumen de eventos del día, y la `regla_piso` fija `alto` si un modelo marca anomalía. Por eso los defaults bajaron a `--ciclos 3` (escena 1, max ~60 `medio`) y `--ciclos 5` (escena 5, max ~69 `medio`, margen corto), y los agentes de las escenas 3 y 5 llevan `--hora-simulada 11`. Con los defaults anteriores (8 y 25 ciclos) las escenas 1, 3 y 5 llegaban a `alto`. Los scores de esta escena también dependen de lo que haga la PC mientras corre: no usarla durante la toma.

## 0. Advertencia de concurrencia — leer antes de todo

- `/config/acciones` y `/config/notificaciones` son namespaces **globales**
  en Redis (`scoring:config:acciones`, `scoring:config:notificaciones`, sin
  `{uid}`) — no por-uid. **Nunca correr dos scripts que toquen esa config al
  mismo tiempo**, ni siquiera en ensayo/preparación. Hallazgo real de sesión
  29: `demo_exfil.py --no-notify` y `catalogo_acciones.py --no-notify`
  corriendo en paralelo sin coordinación hicieron que uno leyera el
  "original" ya contaminado por el otro, y lo restauró mal — se corrigió a
  mano. Un `try/finally` por script no protege contra otro proceso
  leyendo/escribiendo al mismo tiempo.
- Confirmar, antes de grabar, que **ninguna otra sesión** (Claude Code,
  terminal, proceso propio) esté corriendo contra la misma API/Redis real.
  **Un puerto distinto no aísla los datos** — solo aísla el punto de acceso
  HTTP; el Redis/Postgres de atrás siguen siendo los mismos (confirmado en
  sesión 29: una instancia en `:8002` seguía pegando contra el mismo Redis
  que otra sesión ya tenía abierta en `:8001`).
- Reset de uid (`POST /usuarios/{uid}/reset`) sí está namespaced
  (`scoring:{uid}`) — sin riesgo de colisión entre escenas corridas en
  momentos distintos.

## 0bis. Ver y matar procesos huérfanos (agente/API/dashboard)

Confirmado en sesión 37 y de nuevo en una corrida real posterior: un agente
o API de una sesión anterior que quedó vivo sin querer bloquea el
`marcador_en_uso()` de `caso_conexion_red.py` (y contamina scoring si son 2
APIs pegándole al mismo Redis — ver sección 0). Antes de arrancar cualquier
escena, verificar que no haya sobrantes.

**Ver qué hay corriendo (agente + API, ambas usan `python.exe`):**
```powershell
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Select-Object ProcessId, CommandLine | Format-List
```
Revisar la lista: no debe haber más de **una** API (`uvicorn app.scoring.main:app`)
ni más de **un** agente por marcador (`--process-marker ...`) activos a la vez.
Cualquier PID de más (de una sesión/terminal previa) es huérfano — matarlo:
```powershell
Stop-Process -Id <PID> -Force
```
Para matar varios de una: `Stop-Process -Id <PID1>,<PID2> -Force`.

**Ver dashboard (Vite/npm, proceso `node.exe`):**
```powershell
Get-CimInstance Win32_Process -Filter "Name='node.exe'" | Select-Object ProcessId, CommandLine | Format-List
```
`npm run dev` y el `vite.js` hijo son 2 PIDs normales para 1 dashboard — no
matar salvo que sobre un segundo dashboard corriendo en otro puerto.
Mismo comando `Stop-Process -Id <PID> -Force` para tirarlo abajo.

**Atajo (matar todo python.exe de golpe, solo si se confirmó que no hay
nada legítimo corriendo que se quiera conservar):**
```powershell
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
```

## 1. Preflight común (una sola vez, antes de la primera escena del día)

**API real:**
```powershell
cd api
.\.venv\Scripts\python.exe -m uvicorn app.scoring.main:app --port 8001
```
Esperar ~25-30s (carga TensorFlow/LSTM). Confirmar antes de seguir:
```powershell
curl.exe http://127.0.0.1:8001/health
```
Esperado: `"redis_ok":true,"redis_modo":"real","postgres_ok":true,"artefactos_cargados":true`.
Si `redis_modo` no es `"real"`, no seguir — revisar `.env`/`api/.env`
(`SCORING_FAKE_REDIS`) antes de grabar nada.

**Mapeo de acciones sin desvío:**
```powershell
curl.exe -H "X-API-Key: TU_SCORING_ADMIN_KEY" http://127.0.0.1:8001/config/acciones
```
Esperado (`ACCIONES_DEFAULT`, `api/app/scoring/config_store.py:83-88`):
`{"bajo":"alertar","medio":"alertar","alto":"alertar","critico":"terminar_y_denegar"}`
(sesión 2026-09-01: política vigente, no un desvío; el default de código coincide).
Si difiere, `PUT` de vuelta al valor de arriba (mismo procedimiento que
cerró el bloqueante de `sesiones_25.md`) y reconfirmar con un segundo `GET`
antes de seguir.

**Frontend + login:**
```powershell
cd frontend
npm run dev
```
Abrir `http://localhost:5173` e iniciar sesión con rol de dashboard **antes**
de que cualquier script intente abrir un deep-link — la ruta de detalle de
usuario está detrás de `ProtectedShell` (`frontend/src/App.tsx`); sin sesión
activa, el deep-link cae en `/login` en vez de la pantalla del usuario.

**Overrides colgados de una corrida anterior:**
```powershell
dir C:\PFI_DEMO\country_override.txt C:\PFI_DEMO\islocalip_override.txt 2>nul
```
Si existe alguno, limpiar antes de arrancar:
```powershell
.\.venv\Scripts\python.exe -m agent.main --revert
```
(revierte también la ACL de la carpeta protegida y reanuda procesos
suspendidos — `agent/main.py:243-253`).

## 2. Qué expone realmente el dashboard (leer antes de decidir dónde apuntar la cámara)

Confirmado por lectura de código (`frontend/src/pages/UserDetailPage.tsx` y
componentes hijos), sesión 30:

| Widget | Qué muestra | Fuente |
|---|---|---|
| `UserScoreCard` | `risk_score_hibrido` (número), `RiskBadge` (nivel bajo/medio/alto/crítico, coloreado), `CoverageBadge` (cobertura), texto "Por qué: {feature} por encima/debajo de lo habitual (z={z_score})" — lista plana, sin gráfico | `GET /usuarios/{uid}/score` |
| `RiskTimeline` | gráfico de línea (Recharts) de `risk_score_hibrido` vs. fecha, eje Y fijo 0-100; el punto de hoy está marcado como provisional | `GET /usuarios/{uid}/historial` |
| Tabla de eventos recientes | hasta 20 filas: `timestamp`, `tipo`, `risk_score_hibrido`, `nivel_sugerido` (badge), `accion_id`, `detalle` | `GET /usuarios/{uid}/eventos-recientes` |
| `UserScoreCard`, solo con IAM (Escena 7) | debajo del uid: rol · departamento leídos del IAM; badge con llave **"IAM: {nivel}"** (+ "· sesiones cerradas" en crítico) = último nivel que la API escribió en Keycloak. Sin IAM configurado no aparece | `GET /usuarios/{uid}/score` (`role`, `department`, `iam_nivel`, `iam_sesiones_revocadas`) |

Polling: **2 segundos** (`POLL_INTERVAL_MS`, `frontend/src/lib/queryConfig.ts:1`,
bajado de 7s en sesión 34), igual en los 6 hooks que lo usan
(`staleTime`==`refetchInterval` por diseño, ver `sesiones_34.md`).

**Lo que el dashboard NO muestra**: desglose IsolationForest vs. LSTM (cero
referencias en todo `frontend/src`) — solo el score ya fusionado. Tampoco
hay un badge dedicado de `accion_sugerida`; es texto plano dentro de la
explicación.

**Advertencia de timing, crítica para Escena 2** (sesión 34, mejorada pero
no eliminada): con `POLL_INTERVAL_MS=2s`, el poll del dashboard pasa de
5-17x más lento que los hilos de sondeo internos de los scripts (0.4-1.5s)
a solo ~1.3-5x más lento — para Escena 2, donde `alto` ahora se sostiene
≥60s (`--vpn-desde-ciclo 4`, ver más abajo), 2s alcanza sobrado para
capturarlo en pantalla. Para transiciones más cortas que 2s (cualquier
escena que dependa de una ventana de nivel puramente transitoria) el
dashboard sigue pudiendo perderse el frame exacto — tratar el terminal como
fuente primaria de verdad en esos casos, el dashboard como confirmación de
que el score se está moviendo.

**Confirmado en sesión 34** (parcial): `npm run build` compila limpio con
el nuevo valor, y los 6 hooks quedan acoplados al mismo `POLL_INTERVAL_MS`
sin necesitar tocar nada más. **Sigue pendiente, no confirmado**: no hay
herramienta de automatización de navegador disponible en este entorno (ver
`sesiones_30.md`) — nadie corrió el dashboard en un browser real todavía
para confirmar visualmente que (a) el evento recién llegado aparece en la
tabla, (b) el score sube en `RiskTimeline`, (c) el `RiskBadge` cambia, (d)
el texto de explicación se actualiza, dentro de la nueva ventana de poll de
2s. Queda para quien tenga acceso a un browser real antes de dar la toma
final por buena.

Deep-links: Escenas 1-5 y 7 → `http://localhost:5173/usuarios/{uid}`;
Escena 6 → `http://localhost:5173/umbrales`.

---

## Escena 1 — Caso bueno / bajo riesgo

**Objetivo**: mostrar que actividad cotidiana normal nunca dispara `alto`/`crítico`.

**Preflight**:
```powershell
curl.exe -X POST -H "X-API-Key: TU_SCORING_ADMIN_KEY" http://127.0.0.1:8001/usuarios/usuario-normal-demo/reset
```

**Terminal 1 (agente):**
```powershell
.\.venv\Scripts\python.exe -m agent.main --uid usuario-normal-demo --watch-dir C:/PFI_DEMO/normal --country AR --hora-simulada 11 --dry-run-enforcement --api-url http://127.0.0.1:8001
```

**Terminal 2 (script):**
```powershell
.\.venv\Scripts\python.exe -m scripts.caso_bajo_riesgo --api-url http://127.0.0.1:8001
```

**Explorer**: el script abre solo una ventana del Explorador de Windows en
`C:/PFI_DEMO/normal` al arrancar (`--no-abrir-explorer` para desactivar). La
carpeta refleja los archivos creados/modificados en vivo — NTFS local
refresca sin F5, confirmar en la corrida real. Acomodar la ventana una vez en
el ensayo (Explorer persiste posición/tamaño por carpeta entre corridas); el
orden de columna (ej. "Fecha de modificación" descendente) también se
persiste por carpeta con un solo clic en el header — no hay forma de forzarlo
por línea de comandos, fijarlo una vez en el ensayo (sesión 32).

**Visibilidad sin depender de la columna de fecha** (sesión 32): cada archivo
se llama `nota_<run_id>_NN.txt` (run-id = hora real de arranque del script,
`HHMMSS`) — nunca se recicla el nombre entre tomas repetidas en la misma
`--hora-simulada`. El contenido también cambia por operación (contador +
hora real de escritura), visible con solo abrir el archivo o el panel de
vista previa del Explorer, sin mirar ninguna columna.

**Dashboard**: `http://localhost:5173/usuarios/usuario-normal-demo` — mirar
`RiskBadge` (debe quedarse en verde/bajo, a lo sumo pasar por medio) y la
tabla de eventos llenándose con "Creó un archivo"/"Abrió una aplicación"/"Cerró una
aplicación" (`file_created`/`app_enabled`/`app_disabled`, el id queda en el tooltip
desde 2026-10-14) espaciados, sin ráfaga.

**Resultado esperado**: niveles `bajo`/`medio` únicamente, `accion_id=alertar`
siempre, nunca `alto`/`crítico` — el propio script se autoevalúa y devuelve
exit 1 si llega a cruzar (evidencia real, sesión 29: `niveles alcanzados:
['bajo', 'medio']`, score final 36.77/bajo, 62 eventos reales).

**Limpieza**: esta escena nunca activa VPN — no requiere revert. Reset de
uid opcional si se va a repetir la toma. La carpeta `C:/PFI_DEMO/normal`
acumula un set de archivos por corrida (nada los borra solo) — limpieza
manual periódica esperada durante un período de grabación con varias tomas.

---

## Escena 2 — Exfiltración

**Objetivo**: mostrar la ráfaga de exfiltración subiendo el nivel hasta `alto` (acción `alertar`) y, al llegar a `crítico`, el enforcement `terminar_y_denegar`. Con el mapeo vigente `alto` solo alerta; el corte de procesos y la denegación de carpeta ocurren en `crítico`.

**Preflight**:
```powershell
curl.exe -X POST -H "X-API-Key: TU_SCORING_ADMIN_KEY" http://127.0.0.1:8001/usuarios/demo-pfi/reset
```

**Terminal 1 (agente):**
```powershell
.\.venv\Scripts\python.exe -m agent.main --uid demo-pfi --country AR --hora-simulada 11 --dry-run-enforcement --api-url http://127.0.0.1:8001
```

**Terminal 2 (script):**
```powershell
.\.venv\Scripts\python.exe scripts/demo_exfil.py --ciclos 10 --pausa 1.2 --vpn RU --vpn-desde-ciclo 4 --uid demo-pfi --api-url http://127.0.0.1:8001 --no-notify
```
Para llegar a `crítico` usar `--ciclos 14` (comando validado en la Escena 7: `alto` ~76 → `crítico` ~93 → `alto`). Con `--ciclos 10` la corrida se queda en `alto` y solo se ve `alertar`.

**Explorer**: el script abre solo una ventana del Explorador de Windows en
`C:/PFI_DEMO/confidencial` al arrancar (`--no-abrir-explorer` para
desactivar) — muestra en vivo el create/modify/rename/delete de la ráfaga.

**Dashboard**: `http://localhost:5173/usuarios/demo-pfi` — mirar tabla de
eventos llenándose con la ráfaga create/modify/rename/delete, `RiskBadge`
subiendo, y `RiskTimeline` trepando. Ver advertencia de timing arriba: el
dashboard puede no capturar el frame exacto de `alto`.

**Resultado esperado — progresión gradual** (sesión 32, reemplaza el
comando con `--vpn-desde-ciclo 1` usado hasta sesión 29): `bajo` breve al
arrancar → alternancia breve `bajo`/`medio` durante los primeros ~3 ciclos
(antes de que el VPN se active recién en el ciclo 4) → `alto` sostenido
desde ahí en adelante, **sin saltar a `crítico`** dentro de los 10 ciclos
(evidencia real sesión 32: 3 variantes corridas contra agente/API reales,
`--vpn-desde-ciclo 4` se asienta en `alto` ~88 y se mantiene estable varias
lecturas seguidas — a diferencia de `--vpn-desde-ciclo 1`, que sobrepasa
directo a `crítico` en el primer evento tras activar el VPN y recién después
decae a `alto`). Con el mapeo vigente, `alto` dispara `alertar`
(la acción `terminar_procesos` ya no está mapeada a ningún nivel; el corte
llega con `terminar_y_denegar` en `crítico`, ver `--ciclos 14`). El
hilo de sondeo (~1.5s) sigue imprimiendo el banner
`*** NIVEL ALTO ALCANZADO ***` como referencia, pero con este comando ya no
hace falta cortar la grabación ahí para evitar `crítico` — se puede dejar
correr el resto de los ciclos mostrando `alto` sostenido. Si se quiere
mostrar `crítico` además, usar `--ciclos 14` (validado en la Escena 7, 2026-10-14).

**Limpieza**:
```powershell
.\.venv\Scripts\python.exe -m agent.main --revert
```

---

## Escena 3 — App fuera del inventario vigilado

**Objetivo**: mostrar que acceder a una app no cubierta por el inventario de
archivos igual sube el riesgo (vector distinto de exfiltración de archivos).

**Preflight**:
```powershell
curl.exe -X POST -H "X-API-Key: TU_SCORING_ADMIN_KEY" http://127.0.0.1:8001/usuarios/demo-canal-no-monitoreado/reset
```

**Terminal 1 (agente):**
```powershell
.\.venv\Scripts\python.exe -m agent.main --uid demo-canal-no-monitoreado --app-marker notepad.exe --country AR --hora-simulada 11 --dry-run-enforcement --api-url http://127.0.0.1:8001
```

**Terminal 2 (script):**
```powershell
.\.venv\Scripts\python.exe scripts/caso_app_no_monitoreada.py --api-url http://127.0.0.1:8001
```
El script abre y cierra Notepad **solo**, visible en primer plano, en un
hilo aparte en paralelo al monitoreo (`--ciclos-app`, default 8;
`--pausa-app`, default 4.0s por mitad de ciclo — ~8s/ciclo, pensado para que
se note en cámara). Ya no hace falta operarlo a mano. Si se pasa un
`--app-marker` distinto de `notepad.exe`, la automatización se desactiva
sola y vuelve al flujo manual (abrir/cerrar a mano) — la resolución de PID
real solo está validada para Notepad (ver gotcha de Windows 11 abajo).

**Dashboard**: `http://localhost:5173/usuarios/demo-canal-no-monitoreado` —
mirar `RiskBadge` subiendo hacia medio, tabla con pares "Abrió una aplicación"/"Cerró
una aplicación" (`app_enabled`/`app_disabled`).

**Resultado esperado**: `medio` → `accion_id=alertar` (confirmado sesiones
20/22/23, ej. score final 40.57/medio tras ~55 ciclos de apertura/cierre).
`notepad.exe` es el marcador estable elegido — `outlook.exe` fue descartado
por comportamiento espontáneo de terceros (ver `sesiones_22.md`).

**Gotcha Windows 11** (`sesiones_20.md`): Notepad moderno es una app
empaquetada — el `Popen` inicial lanza un stub que termina casi de
inmediato; el proceso real vive en otro PID. El script resuelve el PID real
por polling de `psutil` antes de cerrar — nunca usa `taskkill /IM
notepad.exe` (mataría cualquier Notepad ajeno del operador).

**Limpieza**: sin overrides de VPN en esta escena.

---

## Escena 4 — Catálogo de acciones (4/6 confiables, no 6/6)

**Objetivo**: recorrer el catálogo completo de 6 acciones de enforcement
reconfigurando `/config/acciones` en 2 pasadas.

**Terminal 1 (agente — UNA sola vez para las 2 pasadas):**
```powershell
.\.venv\Scripts\python.exe -m agent.main --uid catalogo-acciones-demo --watch-dir C:/PFI_DEMO/confidencial --hora-simulada 11 --dry-run-enforcement --api-url http://127.0.0.1:8001
```

**Terminal 2 (script — resetea el uid solo, reconfigura acciones en cada pasada):**
```powershell
.\.venv\Scripts\python.exe scripts/catalogo_acciones.py --api-url http://127.0.0.1:8001 --no-notify
```
`--dry-run-enforcement` en Terminal 1 es **requisito funcional, no
opcional**: un `denegar_carpeta` real en la pasada 1 bloquearía la carpeta
antes de que la pasada 2 pueda seguir escribiendo ahí.

**Dashboard**: `http://localhost:5173/usuarios/catalogo-acciones-demo` —
mirar `RiskBadge` recorriendo bajo→medio→crítico en cada pasada, y el texto
de `accion_sugerida` cambiando según el mapeo vigente en ese momento.

**Resultado esperado**: `crítico` en ambas pasadas (confirmado sesión 29,
scores ~96-98). Tabla final con **4/6 acciones**: `alertar` (bajo),
`suspender_proceso`/`notificar_admin` (medio, una por pasada),
`denegar_carpeta` (crítico). El script imprime `AVISO: no se disparo(n)
[...]` con lo que falta — no lo oculta.

**⚠️ Limitación real, no ocultar en la grabación**: `terminar_procesos`
(pasada 1) y `terminar_y_denegar` (pasada 2), ambas mapeadas a `alto`, **no
se observan de forma confiable dentro de esta escena**. Confirmado con 4
iteraciones reales distintas en sesión 29: en esta calibración del modelo,
el nivel `alto` es una **ventana transitoria**, no un plateau estable — el
score salta directo de `medio` a `crítico` en un único evento observado, sin
lectura intermedia en la banda 70-90. Con el mapeo vigente, el corte de procesos y la
denegación de carpeta se ven orgánicamente en `crítico` en la **Escena 2**
(`--ciclos 14`).

**Limpieza**: automática — el script restaura `/config/acciones` y
`notif_niveles` originales en `finally`, incluso si se interrumpe a mitad de
camino. Si se corta a mano (Ctrl+C), confirmar con `GET /config/acciones`
después y restaurar manual si quedó desviado.

---

## Escena 5 — Conexión de red saliente

**Objetivo**: mostrar una conexión de red real capturada por `NetworkCollector`
(único colector no ejercitado por las otras escenas).

**Preflight**:
```powershell
curl.exe -X POST -H "X-API-Key: TU_SCORING_ADMIN_KEY" http://127.0.0.1:8001/usuarios/demo-conexion-red/reset
```

**Terminal 1 (agente):**
```powershell
.\.venv\Scripts\python.exe -m agent.main --uid demo-conexion-red --process-marker caso_conexion_red.py --country AR --hora-simulada 11 --dry-run-enforcement --api-url http://127.0.0.1:8001
```

**Terminal 2 (script, default — sin VPN, recomendado para grabar):**
```powershell
.\.venv\Scripts\python.exe scripts/caso_conexion_red.py --api-url http://127.0.0.1:8001
```

**Dashboard**: `http://localhost:5173/usuarios/demo-conexion-red` — mirar
tabla llenándose con eventos `public_share_accessed`, `RiskBadge` subiendo
hacia medio. La propia terminal muestra una barra de progreso en vivo
(`[■■■□□] conexion ACTIVA...`) marcando exactamente la ventana en la que el
colector puede ver la conexión — punto útil para sincronizar con lo que
aparece en el dashboard.

**Resultado esperado**: `medio`, score ~66.85, `accion_id=alertar`
(confirmado limpio, `sesiones_26.md`, Corrida 1 — 34 eventos reales
`public_share_accessed` para 25 ciclos).

**Variante `--vpn` (para `alto`) — no confirmada limpia, no usar como
default**:
```powershell
.\.venv\Scripts\python.exe scripts/caso_conexion_red.py --vpn RU --vpn-desde-ciclo 13 --objetivo-nivel alto --api-url http://127.0.0.1:8001
```
Bloqueada repetidamente por herramienta automatizada (`marcador_en_uso()`
detecta el propio wrapper de lanzamiento del entorno de sesiones 26/28/29,
no un bug real de scoring). Correrla una vez en terminal propia del autor,
sin lanzador intermedio, antes de asumir que sirve para grabar.

**Limpieza (solo si se usó `--vpn`):**
```powershell
.\.venv\Scripts\python.exe -m agent.main --revert
```

---

## Escena 6 — Umbrales configurables (sin agente)

**Objetivo**: mostrar `PUT /config/umbrales` aplicando en caliente (RF-16),
rechazando un `PUT` inválido (RF-15), y confirmar que es un namespace
separado de `/config/acciones`.

**Comando único** (no requiere agente ni uid):
```powershell
.\.venv\Scripts\python.exe scripts/demo_umbrales_config.py --api-url http://127.0.0.1:8001
```

**Dashboard**: `http://localhost:5173/umbrales` (no `/usuarios/:uid`). Esta
página no tiene polling propio — el script pausa dos veces con `input()`
pidiendo click en la ventana del navegador para disparar
`refetchOnWindowFocus`. **El navegador debe estar en una ventana separada de
la terminal** para que el evento de foco dispare.

**Resultado esperado** (confirmado sesión 27, valores exactos):
```
umbrales originales: bajo=[0.0,40.0] medio=[40.0,70.0] alto=[70.0,90.0] critico=[90.0,100.0001]
PUT válido -> 200, GET posterior coincide sin restart (RF-16 OK)
PUT inválido (medio/alto solapados) -> 400, detail: "los rangos deben ser
  contiguos, sin huecos ni solapes (75.0 != 70.0)" (RF-15 OK)
umbrales restaurados y confirmados con GET final
/config/acciones sin cambios -> namespace separado confirmado
```

**Limpieza**: automática (`try/finally` restaura los umbrales originales
incluso si algún paso falla).

---

## Escena 7 — Integración con el IAM (Keycloak)

**Objetivo**: mostrar que el UEBA es un complemento del IAM, en los dos
sentidos. (1) IAM → UEBA: el dashboard muestra rol y departamento que vienen
de Keycloak. (2) UEBA → IAM: el riesgo calculado vuelve a Keycloak y Keycloak
actúa con sus propias políticas: en `alto` exige OTP en el próximo login, en
`critico` además cierra las sesiones abiertas del usuario.

**Ensayada de punta a punta el 2026-10-14** (Keycloak 26.8.1 local, agente real,
`demo_exfil.py`, dashboard y consola de Keycloak en navegador). Trayectoria
observada con el comando de abajo; en cada paso el nivel en la API coincidió
con el atributo en Keycloak:

```
15:37:02  bajo                      sesiones Keycloak = 1
15:37:08  medio
15:37:13  alto     (score 76.5)     sesiones = 1   <- se sostiene ~17 s
15:37:30  critico  (score 92.8)     sesiones = 0   <- Keycloak cerró la sesión
15:38:00  alto     (vuelve a bajar; la sesión ya está cerrada)
```

### Preparación (una vez por día, antes de la primera toma)

1. **Keycloak arriba** con el realm importado (detalle en
   `iam_keycloak/README.md`):
   ```powershell
   $env:KC_BOOTSTRAP_ADMIN_USERNAME="admin"; $env:KC_BOOTSTRAP_ADMIN_PASSWORD="<elegir>"
   C:\keycloak-26.8.1\bin\kc.bat start-dev --import-realm
   ```
   Esperar `Listening on: http://localhost:8080` (~15 s). Pantallas de login
   en español.
2. **`.env` de la raíz** (no `api/.env`) con:
   ```
   IAM_PROVIDER=keycloak
   KEYCLOAK_BASE_URL=http://127.0.0.1:8080
   KEYCLOAK_REALM=ueba-demo
   KEYCLOAK_CLIENT_ID=scoring-api
   KEYCLOAK_CLIENT_SECRET=ueba-demo-secret-solo-local
   ```
   y **reiniciar la API** (sección 1): `IAM_PROVIDER` se lee al arrancar.
   Después del primer evento de la escena, comprobar que lee Keycloak:
   ```powershell
   curl.exe -H "X-API-Key: TU_SCORING_ADMIN_KEY" http://127.0.0.1:8001/usuarios/demo-pfi/score
   ```
   Esperado: `"role":"Analista","department":"Seguridad"`. Si salen `null`, la
   API no está leyendo el `.env` correcto o Keycloak no responde.
3. **Ventanas**: dos ventanas de navegador lado a lado. Izquierda, dashboard
   (`http://localhost:5173/usuarios/demo-pfi`); derecha, consola de cuenta de
   Keycloak (`http://127.0.0.1:8080/realms/ueba-demo/account`). Para mostrar
   también el lado admin, una pestaña con
   `http://127.0.0.1:8080/admin/master/console/#/ueba-demo/users` (usuario
   `demo-pfi` → pestaña *Atributos*).
4. **Celular con Google/Microsoft Authenticator** a mano para el final (el QR
   que pide Keycloak es real).

### Preflight de cada toma

```powershell
curl.exe -X POST -H "X-API-Key: TU_SCORING_ADMIN_KEY" http://127.0.0.1:8001/usuarios/demo-pfi/reset
.\.venv\Scripts\python.exe scripts/reset_iam_demo.py --uid demo-pfi
```
El reset de la API **no toca Keycloak**: `reset_iam_demo.py` borra
`ueba_risk_level`, el OTP enrolado en la toma anterior y las sesiones, para
que cada toma arranque igual. Esperado:
`demo-pfi: ueba_risk_level borrado, N OTP borrado(s), sesiones cerradas`.

### Guion

**Paso 1 — Usuario normal con sesión abierta.** En la ventana de Keycloak,
login `demo-pfi` / `Demo-1234`. Entra **sin OTP**. Mostrar en *Información
personal*: Rol `Analista`, Departamento `Seguridad`, Nivel de riesgo UEBA
vacío. Narración: "el IAM conoce al usuario; el usuario no puede editar ni su
rol ni su nivel de riesgo" (campos en gris; el servidor rechaza la edición).

**Paso 2 — Terminal 1 (agente):**
```powershell
.\.venv\Scripts\python.exe -m agent.main --uid demo-pfi --country AR --hora-simulada 11 --dry-run-enforcement --api-url http://127.0.0.1:8001 --allow-admin-key
```
(`--allow-admin-key` = demo local con la API en loopback; con una key
individual en `SCORING_AGENT_KEY` se omite). En el dashboard aparece
`demo-pfi` con **"Analista · Seguridad"** debajo del uid: eso viene de
Keycloak.

**Paso 3 — Terminal 2 (ataque):**
```powershell
.\.venv\Scripts\python.exe scripts/demo_exfil.py --ciclos 14 --pausa 1.2 --vpn RU --vpn-desde-ciclo 4 --uid demo-pfi --api-url http://127.0.0.1:8001 --no-notify --no-abrir-navegador
```
(14 ciclos, no 10 como en la Escena 2: hacen falta para pasar de `alto` a
`critico`). En el dashboard, mirar el badge con llave al lado del nivel:
**"IAM: Medio" → "IAM: Alto" → "IAM: Crítico · sesiones cerradas"**, del
mismo color que el badge de nivel.

**Paso 4 — Mientras está en `alto` (~17 s de ventana):** opcional, en la
pestaña admin de Keycloak refrescar los atributos de `demo-pfi`:
`ueba_risk_level = alto`. Narración: "el UEBA no bloquea a nadie por su
cuenta: le pasa la señal al IAM, y el IAM aplica su política".

**Paso 5 — Al llegar a `critico`:** en la ventana de Keycloak apretar **F5**.
La sesión ya no existe y vuelve a la pantalla de login. Sin F5, la consola de
cuenta puede seguir mostrando la página vieja hasta su próxima llamada; la
sesión del lado servidor ya está cerrada.

**Paso 6 — Re-login:** `demo-pfi` / `Demo-1234`. Ahora Keycloak **exige
configurar el autenticador** (QR). Escanear con el celular y cargar el código
para entrar. Narración: "con riesgo alto o crítico, el IAM pide un segundo
factor; con riesgo bajo no molesta al usuario".

**Contraprueba (opcional, 20 s):** en una ventana privada, login
`analista-1` / `Demo-1234`: entra directo, sin OTP (ese usuario no tiene
riesgo).

### Qué decir si preguntan

- La API sigue siendo la única que decide (PDP). Keycloak es un segundo punto
  de aplicación (PEP), de identidad, además del agente en el host.
- No hay código propio dentro de Keycloak: la regla "OTP si
  `ueba_risk_level` es alto/crítico" es configuración estándar del flujo de
  login (*Condition - user attribute* + *OTP Form*).
- Si Keycloak se cae, el scoring sigue igual; la sincronización se reintenta
  en el próximo evento.
- Evolución estándar: OpenID Shared Signals Framework / CAEP en vez de la
  Admin API de Keycloak.

### Limitaciones a no ocultar

- `alto` no corta la sesión en curso: solo exige OTP en el **próximo** login.
- El nivel puede volver de `critico` a `alto` (pasó en el ensayo): la sesión
  ya cerrada no se reabre y el OTP se sigue exigiendo.
- El uid del agente tiene que ser igual al username de Keycloak.
- El agente también reporta los procesos que abra quien opera la máquina
  (terminales, `git.exe`, etc.): durante la toma no usar la PC para otra
  cosa, o el score se mueve por eso.

**Limpieza**:
```powershell
.\.venv\Scripts\python.exe -m agent.main --revert
.\.venv\Scripts\python.exe scripts/reset_iam_demo.py --uid demo-pfi
```
Si no se va a seguir usando Keycloak, sacar `IAM_PROVIDER=keycloak` del `.env`
(o dejarlo en `none`) y reiniciar la API: las Escenas 1-6 no lo necesitan.

---

### Escena 7 en AWS (Keycloak en la EC2, `https://3-147-149-208.sslip.io`)

Misma historia, otro entorno. Probado el 2026-10-15: Keycloak, Caddy y la API responden; **la toma completa con celular está pendiente**.

1. `infra\deploy\prender.ps1` (y `apagar.ps1` al terminar). **No tener la API local corriendo** (mismo Redis).
2. Credenciales de la demo: en la EC2 (`terraform output comando_sesion` → `sudo cat /etc/scoring/keycloak.env`): `KC_DEMO_PASSWORD` es la password de `demo-pfi`/`analista-1` (en AWS **no** es `Demo-1234`).
3. Key individual del agente (no se puede usar `--allow-admin-key` fuera de loopback): `.\.venv\Scripts\python.exe scripts/manage_agent_key.py alta --agent-id <host>-demo-pfi --uid demo-pfi` (con `REDIS_URL` de Upstash en el `.env`), y exportarla como `SCORING_AGENT_KEY`.
4. Dashboard: `https://3-147-149-208.sslip.io` (login admin). Consola de cuenta: `https://3-147-149-208.sslip.io/auth/realms/ueba-demo/account`. La consola admin de Keycloak no se publica: port-forward `aws ssm start-session --document-name AWS-StartPortForwardingSession --parameters portNumber=8080,localPortNumber=8080 --target <instancia>` y `http://127.0.0.1:8080/auth/admin/`.
5. Preflight de cada toma: `POST /usuarios/demo-pfi/reset` contra `https://3-147-149-208.sslip.io/api` y `scripts/reset_iam_demo.py --uid demo-pfi --base-url http://127.0.0.1:8080/auth` (con el port-forward abierto y `KEYCLOAK_CLIENT_SECRET` = el de `keycloak.env`).
6. Agente: `python -m agent.main --uid demo-pfi --country AR --hora-simulada 11 --dry-run-enforcement --api-url https://3-147-149-208.sslip.io/api`; ataque: `scripts/demo_exfil.py ... --api-url https://3-147-149-208.sslip.io/api`.
7. **Celular**: el paso 6 pide enrolar OTP; en la consola de cuenta del navegador aparece el QR, se escanea con Google/Microsoft Authenticator (el celular no necesita conectarse a nada) y se escribe el código de 6 dígitos. Alternativa sin celular: `pyotp` con el secreto en texto bajo el QR. Cada reset borra el OTP: en la app, borrar la entrada vieja.
8. Administración de IAM en vivo: en `/umbrales` → "Proveedores de identidad (IAM)": ver el proveedor, **Probar conexión**, agregar/ordenar otro. El secreto va por variable de entorno del servidor, no por el dashboard.

---

## Cierre de sesión de grabación

Reset final de los 5 uids usados (`usuario-normal-demo`, `demo-pfi`,
`demo-canal-no-monitoreado`, `catalogo-acciones-demo`, `demo-conexion-red`),
`scripts/reset_iam_demo.py --uid demo-pfi` si se grabó la Escena 7,
y confirmar que no quedaron overrides de país/IP activos:
```powershell
dir C:\PFI_DEMO\country_override.txt C:\PFI_DEMO\islocalip_override.txt 2>nul
```
Si el comando no muestra nada, está limpio. Si muestra algo,
`python -m agent.main --revert` una vez más.
