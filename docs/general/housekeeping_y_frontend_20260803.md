# Housekeeping y frontend — 2026-08-03

Continuación de [ensayo_e2e_20260803.md](ensayo_e2e_20260803.md) y
[ensayo_ratelimit_20260803.md](ensayo_ratelimit_20260803.md). Tres tareas: (1) subir
default `max_events_per_minute`, (2) limpiar `api/.env` duplicado, (3) ensayo rápido
de frontend contra corrida real.

**Regla fija**: toda corrida de `agent.main` en Parte 3 lleva `--dry-run-enforcement`.
Sin enforcement real hoy.

## Resumen ejecutivo

**Parte 1 — default `max_events_per_minute`**: hecho. 40 → 180 en
`agent/config.py` (`DEFAULT_MAX_EVENTS_PER_MINUTE`), con comentario referenciando
`docs/general/ensayo_ratelimit_20260803.md`. Flag `--max-events-per-minute` sigue
overrideando. Sintaxis verificada. Confirmado en Parte 3: con el nuevo default y
**sin** pasar el flag, `demo_exfil.py --ciclos 14` no disparó ni un `Tope de...`
(0 ocurrencias) — el objetivo de la Parte 1 quedó validado end-to-end, no solo en
teoría.

**Parte 2 — `api/.env` duplicado**: hecho. Confirmado que estaba ignorado por git
(nunca trackeado, no es hallazgo de seguridad de git). Renombrado a
`api/.env.example` con placeholders en vez de los valores de test originales.
`api/.env` ya no existe — el archivo, sin querer, elimina también el riesgo de
shadowing para cualquier corrida futura de la API desde `api/`. No agregado ni
commiteado: queda pendiente que el autor decida si lo trackea.

**Parte 3 — ensayo de frontend**: hecho, con una limitación. `frontend/.env`
completado con `VITE_SCORING_ADMIN_KEY=ASD`. API, agente (dry-run) y
`demo_exfil.py` corridos end-to-end contra un `demo-pfi` real. Todos los checks
pedidos confirmados vía API directa (`GET /usuarios`, `GET
/usuarios/demo-pfi/score`): `demo-pfi` aparece sin claves fantasma,
`nivel_sugerido=alto`, `accion_sugerida` con el texto esperado, `explicacion`
poblada con `n_distinct_countries` como feature de mayor z-score (país simulado
activo en el momento de la consulta). **Pendiente**: no se pudo verificar
`/alertas` por navegador — sin esa herramienta en este entorno, igual que en
sesiones anteriores.

**Hallazgos colaterales, no perseguidos hoy**:
- El agente corrió duplicado sin que se lo invocara dos veces a propósito (dos
  PIDs con el mismo comando, mismo `--log-file`) — causa raíz no identificada,
  candidato a revisar en otra sesión.
- `accion_id` viene `null` en `GET /usuarios/{uid}/score` pese a que el agente sí
  recibe `accion_id=terminar_procesos` en su propio flujo — posible diferencia de
  contrato entre ambos puntos de lectura, no investigado.
- Un primer intento de levantar el frontend falló por un problema de la propia
  shell de esta sesión (no del proyecto) y dejó un proceso huérfano; ya limpiado,
  mencionado por trazabilidad.

Todo lo pedido en las 3 partes quedó hecho y documentado; lo único no completado
fue el paso opcional de captura por navegador de `/alertas`, reemplazado según lo
indicado por verificación directa contra la API.

## Parte 1 — default `max_events_per_minute`

`agent/config.py`, constante `DEFAULT_MAX_EVENTS_PER_MINUTE`, consumida por `AgentConfig.max_events_per_minute`
(`agent/config.py:83`) y por `--max-events-per-minute` en `agent/main.py:80-81`
(`default=defaults.max_events_per_minute`).

Cambiado 40 → **180**. Razón (ya evaluada en `ensayo_ratelimit_20260803.md`, no
reabierta acá): 4.5x el default viejo, margen holgado sobre el volumen real que
generó `demo_exfil.py` en esos ensayos (<300/min, 0 descartes con tope en 300), sin
llegar al valor "sin límite real" usado como control del experimento. No se
encontró en el código ninguna razón para preferir otro número (el debouncer no
depende de este valor para otra cosa que el tope global). Se aplicó 180 según lo
indicado.

Comentario agregado en `agent/config.py` arriba de la constante, con referencia a
`docs/general/ensayo_ratelimit_20260803.md`.

Verificación de sintaxis: `python -c "import ast; ast.parse(...)"` sobre
`agent/config.py` y `agent/main.py` → OK.

El flag `--max-events-per-minute` sigue funcionando como override (usa
`defaults.max_events_per_minute` como `default=` de argparse, no está hardcodeado).
No se corrió el agente todavía — eso es Parte 3.

## Parte 2 — `api/.env` duplicado

`git status api/.env` → nada (working tree clean, no aparecía como cambio).
`git check-ignore -v api/.env` → `.gitignore:67:.env  api/.env`. Confirmado:
**ignorado**, nunca estuvo trackeado. No es hallazgo de seguridad de git, es
exactamente el diagnóstico ya hecho en sesiones anteriores (el archivo pisaba al
`.env` de raíz por cercanía de directorio para python-dotenv).

Contenido original (valores de test, no reales, pero tratados igual por las dudas):
`SCORING_FAKE_REDIS=1`, `SCORING_API_KEY` (comentada, `test-dashboard-key`),
`SCORING_ADMIN_KEY=test-admin-key`, `ADMIN_PASSWORD=admin`,
`OPERADOR_PASSWORD=operador`.

Acción: renombrado a `api/.env.example`, valores reemplazados por placeholders
(`TU_KEY_ACA` / `TU_ADMIN_KEY_ACA` / `TU_PASSWORD_ACA`). `api/.env` ya no existe —
esto también resuelve de raíz el shadowing para Parte 3 (no hay archivo que pise el
`.env` de raíz). `git status` confirma `api/.env.example` como **untracked**, no
ignorado por `.gitignore` (el patrón `.env` no matchea `.env.example`). No
agregado ni commiteado — queda para que decida el autor si lo trackea como
plantilla.

## Parte 3 — ensayo frontend

Housekeeping previo: puerto 8001 libre, sin procesos `uvicorn`/`python`/`node`
corriendo, `C:/PFI_DEMO/confidencial` vacía, `country_override.txt` no existe.
Entorno limpio para arrancar.

`frontend/.env` ya existía con `VITE_API_URL=http://127.0.0.1:8001` correcto, pero
sin `VITE_SCORING_ADMIN_KEY` (confirmado el nombre exacto de la var contra
`dashboardAuth.ts` y `ThresholdsConfigPage.tsx` antes de tocarlo). Agregada línea
`VITE_SCORING_ADMIN_KEY=ASD`.

API: `SCORING_FAKE_REDIS=1 SCORING_API_KEY=ASD SCORING_ADMIN_KEY=ASD`, puerto 8001,
desde `api/` con `../.venv/Scripts/python.exe -m uvicorn app.scoring.main:app --port
8001`. Log `docs/logs/frontend_check_api.log`. Arrancó OK (`Application startup
complete`, `GET /docs` → 200). Nota: cada línea del log de arranque aparece
duplicada (dos timestamps distintos para el mismo evento, ver también en el log del
agente) — no investigado a fondo hoy, parece config de logging con handler
duplicado; no bloqueó el ensayo.

Frontend: `npm run dev` desde `frontend/`. Primer intento de lanzamiento falló
silenciosamente por un problema de `cd`+background en la shell (exit 1, sin log
creado) — pero dejó un proceso `vite.js` huérfano corriendo igual, agarrado al
puerto 5173 (PID 7828, confirmado después vía `wmic process ... get
CommandLine,ProcessId`: era `vite.js` de este mismo `frontend/`, no un proceso
ajeno). El segundo intento (en subshell) sí compiló bien pero, al encontrar 5173
ocupado por ese huérfano propio, cayó a 5174
(`docs/logs/frontend_check_frontend.log`). Corregido en el cierre: ambos procesos
(PID 7828 y el `npm-cli.js` PID 12932 del segundo intento) identificados y
terminados.

Agente: `.venv/Scripts/python.exe -m agent.main --uid demo-pfi --country AR
--api-key ASD --dry-run-enforcement --log-file docs/logs/frontend_check_agent.log`,
**sin** `--max-events-per-minute` explícito. `dry_run=True` confirmado en el log.

`demo_exfil.py --ciclos 14 --pausa 1.2 --vpn RU --vpn-desde-ciclo 7` →
`docs/logs/frontend_check_demo_exfil.log`, exit 0, `"exfiltracion completada (el
agente no intervino)"` (esperado, dry-run).

**Verificación del default 180 sin flag explícito**: `grep -c "Tope de"
docs/logs/frontend_check_agent.log` → **0** ocurrencias. Confirma que 180 alcanza
para este volumen sin necesidad de pasar el flag a mano — objetivo cumplido.
Distribución de niveles en el log: 101 líneas `nivel=alto`, 35 `nivel=medio` (conteo
afectado por la duplicación de líneas mencionada arriba, pero la proporción y el
máximo alcanzado son la señal relevante, no el conteo exacto).

**Sin herramienta de navegador disponible en este entorno** — igual que en sesiones
anteriores, documentado como limitación. Verificación por API directa en su lugar:

`GET /usuarios` (con header `X-API-Key: ASD`):
```json
{"items":[{"uid":"demo-pfi","risk_score_hibrido":89.91177291707734,"nivel_sugerido":"alto","cobertura":"completa","ultima_actividad":"2026-08-03T18:19:50+00:00"}],"total":1,"limit":50,"offset":0}
```
`demo-pfi` aparece, `total=1` — **sin** claves fantasma tipo `config:umbrales` en
la lista. Chequeo de regresión OK.

`GET /usuarios/demo-pfi/score` (JSON completo):
```json
{"uid":"demo-pfi","risk_score_hibrido":89.91177291707734,"nivel_sugerido":"alto","cobertura":"completa","accion_sugerida":"Alertar a equipo de seguridad. Revision manual.","accion_id":null,"explicacion":[{"feature":"n_distinct_countries","z_score":10.29,"direccion":"por_encima"},{"feature":"avg_hour","z_score":2.1,"direccion":"por_encima"},{"feature":"n_distinct_types","z_score":1.55,"direccion":"por_encima"}]}
```

Confirmado punto por punto:
- `nivel_sugerido` = `"alto"` ✓
- `accion_sugerida` = `"Alertar a equipo de seguridad. Revision manual."` — texto
  esperado para `alto`. Nota: `accion_id` viene `null` en esta respuesta (distinto
  de `accion_id=terminar_procesos` que sí aparece en el log del agente para el
  evento `login_successful`) — no investigado, posible diferencia entre el campo
  de este endpoint y el que usa el agente para decidir enforcement; anotado como
  curiosidad, no bloqueante para este ensayo.
- `explicacion` viene poblado, 3 features con z-score.
- `country_override.txt` estaba activo (RU desde ciclo 7) al momento de la
  consulta, y **`n_distinct_countries` sí aparece** entre las features de
  `explicacion` — de hecho es la de mayor z-score (10.29).

No se pudo entrar por navegador a `/alertas` — sin captura, por la limitación de
entorno documentada arriba.

## Cierre

Procesos terminados (`taskkill //F`) y verificados:
- API (`uvicorn`, PID 10416): detenida. Puerto 8001 sin `LISTENING` (solo
  `TIME_WAIT` residual, normal tras cierre).
- Agente (`agent.main`): **dos procesos** encontrados corriendo (PID 13476 —
  `.venv` — y PID 14300 — `C:\Python312\python.exe` —, ambos con el mismo
  comando). Esto explica la duplicación de líneas observada en el log del agente
  (y probablemente también en el de la API, por el mismo patrón): dos procesos
  del mismo agente escribiendo al mismo `--log-file` en paralelo. No investigada
  la causa raíz de por qué se lanzaron dos (no se invocó dos veces
  intencionalmente) — anotado como hallazgo para revisar en otra sesión, no
  bloqueante hoy. Ambos terminados.
- Frontend (`vite`/`npm`): PID 7828 (huérfano del intento fallido) y PID 12932
  (`npm-cli.js` del intento bueno) terminados. Puerto 5173 sin `LISTENING`.
- `tasklist | grep node.exe|python.exe` final: sin resultados. Nada corriendo.

Ningún log de `docs/logs/` fue borrado.
