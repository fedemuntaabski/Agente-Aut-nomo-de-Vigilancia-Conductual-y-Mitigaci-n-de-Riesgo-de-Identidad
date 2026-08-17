# Manual final de grabación — 6 escenas (documento único)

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

## 1. Preflight común (una sola vez, antes de la primera escena del día)

**API real:**
```powershell
cd api
../.venv/Scripts/python.exe -m uvicorn app.scoring.main:app --port 8001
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
`{"bajo":"alertar","medio":"alertar","alto":"terminar_procesos","critico":"terminar_y_denegar"}`.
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
.venv/Scripts/python.exe -m agent.main --revert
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

Polling: **7 segundos** (`POLL_INTERVAL_MS`, `frontend/src/lib/queryConfig.ts:1`),
igual en los 3 hooks de la página.

**Lo que el dashboard NO muestra**: desglose IsolationForest vs. LSTM (cero
referencias en todo `frontend/src`) — solo el score ya fusionado. Tampoco
hay un badge dedicado de `accion_sugerida`; es texto plano dentro de la
explicación.

**Advertencia de timing, crítica para Escenas 2 y 4**: el poll del
dashboard (7s) es 5-17x más lento que los hilos de sondeo internos de los
propios scripts (0.4-1.5s), que YA tienen dificultad para capturar la
ventana transitoria de nivel `alto`. El dashboard tiene **todavía menos**
probabilidad de mostrar `alto` en pantalla en el instante exacto, aunque el
terminal lo haya anunciado. Para esas dos escenas, tratar el terminal como
fuente primaria de verdad para el instante de `alto`, y el dashboard como
confirmación de que el score/nivel general se está moviendo — no como
garantía de capturar el frame exacto.

**Pendiente, no confirmado en esta sesión** (no hay herramienta de
automatización de navegador disponible — ver `sesiones_30.md`): correr un
ensayo propio y confirmar en vivo que el dashboard efectivamente refleja,
dentro de la ventana de poll de 7s, (a) el evento recién llegado en la
tabla, (b) el score subiendo en `RiskTimeline`, (c) el cambio de
`RiskBadge`, (d) el texto de explicación actualizado — antes de dar la toma
final por buena.

Deep-links: Escenas 1-5 → `http://localhost:5173/usuarios/{uid}`;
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
.venv/Scripts/python.exe -m agent.main --uid usuario-normal-demo --watch-dir C:/PFI_DEMO/normal --country AR --hora-simulada 11 --dry-run-enforcement --api-url http://127.0.0.1:8001
```

**Terminal 2 (script):**
```powershell
.venv/Scripts/python.exe scripts/caso_bajo_riesgo.py --api-url http://127.0.0.1:8001
```

**Explorer**: el script abre solo una ventana del Explorador de Windows en
`C:/PFI_DEMO/normal` al arrancar (`--no-abrir-explorer` para desactivar). La
carpeta refleja los archivos creados/modificados en vivo — NTFS local
refresca sin F5, confirmar en la corrida real. Acomodar la ventana una vez en
el ensayo (Explorer persiste posición/tamaño por carpeta entre corridas).

**Dashboard**: `http://localhost:5173/usuarios/usuario-normal-demo` — mirar
`RiskBadge` (debe quedarse en verde/bajo, a lo sumo pasar por medio) y la
tabla de eventos llenándose con `file_created`/`app_enabled`/`app_disabled`
espaciados, sin ráfaga.

**Resultado esperado**: niveles `bajo`/`medio` únicamente, `accion_id=alertar`
siempre, nunca `alto`/`crítico` — el propio script se autoevalúa y devuelve
exit 1 si llega a cruzar (evidencia real, sesión 29: `niveles alcanzados:
['bajo', 'medio']`, score final 36.77/bajo, 62 eventos reales).

**Limpieza**: esta escena nunca activa VPN — no requiere revert. Reset de
uid opcional si se va a repetir la toma.

---

## Escena 2 — Exfiltración

**Objetivo**: mostrar `terminar_procesos` disparado orgánicamente al llegar a `alto`.

**Preflight**:
```powershell
curl.exe -X POST -H "X-API-Key: TU_SCORING_ADMIN_KEY" http://127.0.0.1:8001/usuarios/demo-pfi/reset
```

**Terminal 1 (agente):**
```powershell
.venv/Scripts/python.exe -m agent.main --uid demo-pfi --country AR --hora-simulada 11 --dry-run-enforcement --api-url http://127.0.0.1:8001
```

**Terminal 2 (script):**
```powershell
.venv/Scripts/python.exe scripts/demo_exfil.py --ciclos 10 --pausa 1.2 --vpn RU --vpn-desde-ciclo 1 --uid demo-pfi --api-url http://127.0.0.1:8001 --no-notify
```

**Explorer**: el script abre solo una ventana del Explorador de Windows en
`C:/PFI_DEMO/confidencial` al arrancar (`--no-abrir-explorer` para
desactivar) — muestra en vivo el create/modify/rename/delete de la ráfaga.

**Dashboard**: `http://localhost:5173/usuarios/demo-pfi` — mirar tabla de
eventos llenándose con la ráfaga create/modify/rename/delete, `RiskBadge`
subiendo, y `RiskTimeline` trepando. Ver advertencia de timing arriba: el
dashboard puede no capturar el frame exacto de `alto`.

**Resultado esperado — ⚠️ ventana transitoria**: `alto` → `terminar_procesos`
orgánico (confirmado sesiones 25/29, log real: `score=88.30 nivel=alto
cobertura=completa accion_id=terminar_procesos isLocalIP=False`,
`ENFORCEMENT (terminar_procesos): [dry-run] terminar bash.exe...`). El
propio script tiene un hilo de sondeo (~1.5s) que imprime un banner
`*** NIVEL ALTO ALCANZADO ***` apenas cruza — **cortar la grabación ahí**
si el objetivo es mostrar específicamente `terminar_procesos` en `alto`, no
`crítico` (sigue subiendo y dispara `terminar_y_denegar` si no se corta).

**Limpieza**:
```powershell
.venv/Scripts/python.exe -m agent.main --revert
```

---

## Escena 3 — App fuera del inventario vigilado

**Objetivo**: mostrar que acceder a una app no cubierta por el inventario de
archivos igual sube el riesgo (vector distinto de exfiltración de archivos).

**Preflight**:
```powershell
curl.exe -X POST -H "X-API-Key: <SCORING_ADMIN_KEY>" http://127.0.0.1:8001/usuarios/demo-canal-no-monitoreado/reset
```

**Terminal 1 (agente):**
```powershell
.venv/Scripts/python.exe -m agent.main --uid demo-canal-no-monitoreado --app-marker notepad.exe --dry-run-enforcement --api-url http://127.0.0.1:8001
```

**Terminal 2 (script):**
```powershell
.venv/Scripts/python.exe scripts/caso_app_no_monitoreada.py --api-url http://127.0.0.1:8001
```
El script abre y cierra Notepad **solo**, visible en primer plano, en un
hilo aparte en paralelo al monitoreo (`--ciclos-app`, default 8;
`--pausa-app`, default 4.0s por mitad de ciclo — ~8s/ciclo, pensado para que
se note en cámara). Ya no hace falta operarlo a mano. Si se pasa un
`--app-marker` distinto de `notepad.exe`, la automatización se desactiva
sola y vuelve al flujo manual (abrir/cerrar a mano) — la resolución de PID
real solo está validada para Notepad (ver gotcha de Windows 11 abajo).

**Dashboard**: `http://localhost:5173/usuarios/demo-canal-no-monitoreado` —
mirar `RiskBadge` subiendo hacia medio, tabla con pares
`app_enabled`/`app_disabled`.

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
.venv/Scripts/python.exe -m agent.main --uid catalogo-acciones-demo --watch-dir C:/PFI_DEMO/confidencial --hora-simulada 11 --dry-run-enforcement --api-url http://127.0.0.1:8001
```

**Terminal 2 (script — resetea el uid solo, reconfigura acciones en cada pasada):**
```powershell
.venv/Scripts/python.exe scripts/catalogo_acciones.py --api-url http://127.0.0.1:8001 --no-notify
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
lectura intermedia en la banda 70-90. Las 2 acciones de `alto` sí se
demuestran, de forma confiable, en la **Escena 2**, que tiene su propio
mecanismo dedicado para cazar esa ventana en vivo (`_vigilar_nivel_alto`).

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
curl.exe -X POST -H "X-API-Key: <SCORING_ADMIN_KEY>" http://127.0.0.1:8001/usuarios/demo-conexion-red/reset
```

**Terminal 1 (agente):**
```powershell
.venv/Scripts/python.exe -m agent.main --uid demo-conexion-red --process-marker caso_conexion_red.py --dry-run-enforcement --api-url http://127.0.0.1:8001
```

**Terminal 2 (script, default — sin VPN, recomendado para grabar):**
```powershell
.venv/Scripts/python.exe scripts/caso_conexion_red.py --api-url http://127.0.0.1:8001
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
.venv/Scripts/python.exe scripts/caso_conexion_red.py --vpn RU --vpn-desde-ciclo 13 --objetivo-nivel alto --api-url http://127.0.0.1:8001
```
Bloqueada repetidamente por herramienta automatizada (`marcador_en_uso()`
detecta el propio wrapper de lanzamiento del entorno de sesiones 26/28/29,
no un bug real de scoring). Correrla una vez en terminal propia del autor,
sin lanzador intermedio, antes de asumir que sirve para grabar.

**Limpieza (solo si se usó `--vpn`):**
```powershell
.venv/Scripts/python.exe -m agent.main --revert
```

---

## Escena 6 — Umbrales configurables (sin agente)

**Objetivo**: mostrar `PUT /config/umbrales` aplicando en caliente (RF-16),
rechazando un `PUT` inválido (RF-15), y confirmar que es un namespace
separado de `/config/acciones`.

**Comando único** (no requiere agente ni uid):
```powershell
.venv/Scripts/python.exe scripts/demo_umbrales_config.py --api-url http://127.0.0.1:8001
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

## Cierre de sesión de grabación

Reset final de los 5 uids usados (`usuario-normal-demo`, `demo-pfi`,
`demo-canal-no-monitoreado`, `catalogo-acciones-demo`, `demo-conexion-red`)
y confirmar que no quedaron overrides de país/IP activos:
```powershell
dir C:\PFI_DEMO\country_override.txt C:\PFI_DEMO\islocalip_override.txt 2>nul
```
Si el comando no muestra nada, está limpio. Si muestra algo,
`python -m agent.main --revert` una vez más.
