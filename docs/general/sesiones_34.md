# Sesión 34 — Poll del dashboard más rápido + intento (fallido) de "alto" visible en Escena 4

Fecha: 2026-08-17. Continúa `sesiones_32.md`/`sesiones_33.md`. Dos pedidos:
(1) bajar `POLL_INTERVAL_MS` del dashboard, hoy 7s, y confirmar que sigue
andando bien; (2) investigar por qué Escena 4 (`catalogo_acciones.py`) nunca
muestra `alto` (salta `medio`→`crítico` directo) pese a que Escena 2
(`demo_exfil.py --vpn-desde-ciclo 4`) sí lo logra desde sesión 32, y
adaptarla si la causa es portable.

## 1. Poll del dashboard — hecho, parcialmente confirmado

`frontend/src/lib/queryConfig.ts:1`: `POLL_INTERVAL_MS` 7000 → **2000**.
Única constante; los 6 hooks que la consumen (`useUsuariosHistorial`,
`useUsersList`, `useHealth`, `useUserHistorial`, `useUserEventosRecientes`,
`useUserScore`) la usan igual para `refetchInterval` **y** `staleTime` (a
propósito, mismo valor — evita refetch extra en focus/mount entre polls),
así que bajarla los baja a ambos en conjunto sin tocar nada más. No hay
`defaultOptions` global en `QueryClient` (`frontend/src/App.tsx:19`) que
interfiera.

**Confirmado**: `npm run build` (`tsc -b && vite build`) compila limpio con
el nuevo valor, sin errores de tipo ni de build.

**No confirmado** (mismo motivo que sesión 30 — sin herramienta de
automatización de navegador en este entorno): nadie corrió el dashboard en
un browser real para verificar visualmente que la tabla de eventos,
`RiskTimeline`, `RiskBadge` y el texto de explicación efectivamente
refrescan cada ~2s sin parpadeo ni errores de red. Queda pendiente para
quien tenga acceso a un browser real. Este punto se documentó también en
`manual_grabacion_6_escenas.md`.

## 2. Escena 4 — causa raíz identificada, fix probado, no funcionó

### Causa raíz (confirmada por lectura de código)

`catalogo_acciones.py:225-239` (antes de este cambio): el ciclo de
transición (`indice == vpn_desde_ciclo`, default 4) escribía un solo
archivo liviano (`dump_{indice:02d}_transicion.dat`) en vez del burst
completo `demo_exfil.ciclo_exfiltracion` que corre en todos los demás
ciclos — bajo una hipótesis de sesión 29 ("combinar VPN + burst completo
compone demasiadas señales juntas"). Sesión 32 contradice esa hipótesis
para `demo_exfil.py`/uid `demo-pfi`: ahí, lo que evita saltar directo a
`crítico` es **demorar la activación del país** (`vpn_desde_ciclo=4`, no
1), no aligerar el ciclo de transición — con la activación demorada,
`demo_exfil.py` sostiene `alto` ≥60s incluso corriendo el burst completo en
el mismo ciclo que activa el país. Esa corrección nunca se había portado a
`catalogo_acciones.py`.

### Cambio aplicado

`scripts/catalogo_acciones.py`, dentro de `correr_pasada()`: el ciclo de
transición ahora corre `demo_exfil.ciclo_exfiltracion(carpeta, indice,
pausa)` igual que cualquier otro ciclo, en vez de escribir el archivo
liviano. Simplificado el `if`/`else` (ambas ramas hacían lo mismo).
Docstring del módulo y comentario inline actualizados con el resultado real
de esta sesión (ver abajo) — no se dejó una afirmación optimista sin
probar.

### Validación en vivo — 2 corridas reales, resultado negativo reproducible

Agente real (`agent.main --uid catalogo-acciones-demo --watch-dir
C:/PFI_DEMO/confidencial --hora-simulada 11 --dry-run-enforcement`) + API
local real (`http://127.0.0.1:8001`, Redis real, Postgres real) + script
modificado, 2 corridas completas (ambas pasadas):

| Corrida | Pasada | Última lectura antes de VPN (ciclo 3) | Ciclo 4 (VPN + burst completo) | ¿Se vio `alto`? |
|---|---|---|---|---|
| 1 | 1/2 | `medio` (score 40.72) | `crítico` (score 97.76) | No |
| 1 | 2/2 | `bajo` (score 22.47) | `crítico` (score 96.12) | No |
| 2 | 1/2 | `medio` (score 48.20) | `crítico` (score 97.45) | No |
| 2 | 2/2 | `medio` (score 43.90) | `crítico` (score 98.10) | No |

En las 4 pasadas (2 corridas × 2 pasadas) el nivel saltó directo de
`bajo`/`medio` a `crítico` en el mismo ciclo que activa el país — el hilo de
sondeo interno corre cada 0.4s (más rápido que el 1.5s de
`_vigilar_nivel_alto` de `demo_exfil.py`) y aun así no capturó ninguna
lectura intermedia en `alto`. Resultado idéntico al mecanismo viejo
(liviano) que se buscaba reemplazar — **el fix no cambió el resultado
observable**. Ambas corridas terminaron con exit code 1 (`AVISO: no se
disparo(n) ['terminar_procesos', 'terminar_y_denegar']`) — sigue **4/6**, no
6/6.

### Por qué el mismo mecanismo funciona para `demo-pfi` (sesión 32) y no para `catalogo-acciones-demo` (sesión 34) — sin resolver

Se descartaron por lectura de código (idénticos entre ambos scripts, no son
la variable):

- `demo_exfil.ciclo_exfiltracion` es la misma función, importada y llamada
  igual en ambos scripts (incluye `_lanzar_auxiliar()`, el par
  `app_enabled`/`app_disabled` necesario para escalar).
- `DEFAULT_COUNTRY = "AR"` (`agent/config.py:26`) — igual con o sin
  `--country AR` explícito en el comando del agente; el comando sugerido
  por `catalogo_acciones.py` no lo pasa explícito pero resuelve al mismo
  valor.
- `--pausa` (1.2), `--vpn-pais` (RU), `--vpn-desde-ciclo` (4): mismos
  valores en ambas pruebas.
- `cobertura` del score: se consultó en vivo tras las corridas —
  `catalogo-acciones-demo` y `demo-pfi` reportaron `"completa"` por igual
  (`GET /usuarios/{uid}/score`), así que no es una diferencia de
  clasificación binaria de cobertura.

**Candidato no descartado, no probado por falta de tiempo**: durante las 2
corridas de esta sesión había un **segundo agente real corriendo en
paralelo** sobre la misma carpeta vigilada (`agent.main --uid demo-pfi`,
proceso preexistente que se dejó correr a pedido explícito, ver sección
"Nota operativa" abajo) — ambos agentes (`demo-pfi` y
`catalogo-acciones-demo`) sondeaban `C:/PFI_DEMO/confidencial` al mismo
tiempo. Sesión 32 corrió su prueba con un único agente activo. No se aisló
esta variable (rerun con un solo agente activo) por prioridad de tiempo —
queda como el experimento más prometedor para una próxima sesión, no como
conclusión.

### Nota operativa — contaminación cruzada de `demo-pfi`

Al haber dos agentes reales vigilando la misma carpeta, el propio
`demo-pfi` (uid ajeno a esta escena) captó los eventos de
`catalogo_acciones.py` y escaló también a `crítico` como efecto colateral
no buscado. Se detectó por `GET /usuarios/demo-pfi/score` y se corrigió con
`POST /usuarios/demo-pfi/reset` (mismo endpoint que usan los propios
scripts de demo, resetea solo el estado vivo en Redis — no toca historial
cerrado en Postgres). `catalogo-acciones-demo` también se reseteó al
terminar. El agente adicional que se levantó para esta sesión
(`--uid catalogo-acciones-demo`) se detuvo al finalizar; los 4 procesos
duplicados preexistentes (`demo-pfi` agent ×2, uvicorn ×2) se dejaron sin
tocar, tal como se pidió.

### Conclusión honesta

El cambio de código es correcto y más simple (unifica con el mecanismo ya
validado de `demo_exfil.py`, elimina una rama redundante), pero **no
resuelve el problema**: Escena 4 sigue en 4/6, `alto` sigue sin observarse
de forma confiable con `catalogo-acciones-demo`. No se revirtió el cambio
— es una mejora neta aunque no alcance el objetivo (mecanismo más simple,
sin regresión: mismo resultado que el código viejo, no peor). El manual y
el docstring del script ya reflejan 4/6, sin necesidad de actualizarlos por
este cambio.

## Archivos modificados

- `frontend/src/lib/queryConfig.ts` (`POLL_INTERVAL_MS` 7000→2000)
- `scripts/catalogo_acciones.py` (ciclo de transición: burst completo en
  vez de evento liviano; docstring y comentario actualizados con el
  resultado real de esta sesión)
- `docs/general/manual_grabacion_6_escenas.md` (sección de polling
  actualizada: nuevo valor, ratio recalculado, estado de confirmación)
- `docs/general/sesiones_34.md` (este documento)

## Verificación corrida

Poll del dashboard: `npm run build` limpio; verificación visual en browser
real pendiente (sin herramienta disponible). Escena 4: 2 corridas completas
(4 pasadas) contra agente PEP real + API local real (Redis/Postgres
reales), secuencias de nivel registradas tal cual salieron del log del
script, sin forzar ni maquillar el resultado negativo. No se corrió
`scripts/run_regression_test.py` — ningún cambio de esta sesión tocó
`hybrid_service.py` ni ninguna constante de negocio, solo orquestación de
scripts de demo y una constante de frontend.
