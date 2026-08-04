# RF-11, `accion_id` null y alcance de `/alertas` — 2026-08-03

Continuación de sesiones previas (`docs/general/ensayo_e2e_20260803.md`,
`docs/general/ensayo_ratelimit_20260803.md`, `docs/general/housekeeping_y_frontend_20260803.md`).
Tres tareas puntuales, independientes entre sí. **Regla fija de toda la sesión**:
todo `agent.main` corrió con `--dry-run-enforcement`; no se ejecutó
`terminar_procesos` ni `terminar_y_denegar` reales en ningún momento. No se tocó
`PUT /config/acciones` (CU-02, fuera de alcance).

## Resumen ejecutivo

1. **`accion_id` null — bug real, encontrado y corregido.** `GET /usuarios/{uid}/score`
   nunca leía `accion_id` porque nunca se persistía en el estado de Redis
   (`UserScoringState` no tenía ese campo). Fix acotado en 3 archivos. Confirmado
   con corrida real de `demo_exfil.py`: `accion_id` ya no viene `null`.
2. **RF-11 implementado.** Nuevo endpoint `POST /usuarios/{uid}/confirmar-accion`
   + el agente lo llama tras ejecutar una mitigación concreta, solo en modo real
   (nunca en dry-run). Validado con mocks (sin ejecutar `terminar_procesos`/
   `icacls` reales, respetando la regla fija de la sesión).
3. **`/alertas` es 100% derivado y transitorio**, no histórico. Se arma en el
   cliente a partir de `GET /usuarios` (poll cada 7s), filtrando
   `nivel_sugerido in (alto, critico)`. El estado "reconocida" vive en
   `sessionStorage` del navegador — se pierde al cerrar la pestaña. No se pudo
   verificar visualmente (sin herramienta de navegador disponible en esta
   sesión); resuelto por lectura de código, alcanza según lo pedido.

Housekeeping: se encontró y limpió un residuo real (`country_override.txt` en
`C:/PFI_DEMO`, con `RU`) que el chequeo inicial no detectó por mirar la ruta
equivocada — ver detalle abajo. Todo quedó limpio al cierre.

---

## Parte 1 — `accion_id` null

### Diagnóstico

- `POST /eventos` (`api/app/scoring/routes.py:47-51`) delega en
  `process_event()` (`api/app/scoring/hybrid_service.py:67-165`), que calcula
  `accion_id = get_acciones()[nivel_sugerido]` (línea 143) y lo devuelve en el
  dict de respuesta (línea 157). Ese camino **sí** trae `accion_id` — es el que
  usa el agente en `agent/api_client.py:post_event`, y por eso el log del agente
  siempre mostró `accion_id=terminar_procesos` correctamente.
- `GET /usuarios/{uid}/score` (`routes.py:54-72`) es un camino de código
  **distinto**: no vuelve a calcular nada, arma la respuesta leyendo
  `UserScoringState` desde Redis (`redis_state.py`). El dataclass
  `UserScoringState` tenía `last_accion_sugerida` (el texto libre) pero
  **no tenía ningún campo para `accion_id`** — nunca se persistía. El propio
  `_mutate()` en `hybrid_service.py` seteaba `state.last_accion_sugerida` pero
  jamás `state.last_accion_id` (porque no existía). `get_score()` en
  `routes.py` tampoco pasaba `accion_id=` al construir el `EventoScoreOut`, así
  que caía al default `None` del schema.
- Conclusión: **no son dos contratos distintos a propósito**, es un campo que
  se calculaba pero nunca se persistía ni se leía de vuelta — bug puntual, no
  decisión de diseño.

### Fix aplicado (acotado, 3 archivos)

- `api/app/scoring/redis_state.py`: agregado `last_accion_id: str | None = None`
  a `UserScoringState`, más su lectura en `_deserialize()`.
- `api/app/scoring/hybrid_service.py`: `state.last_accion_id = accion_id` junto
  al `state.last_accion_sugerida` ya existente.
- `api/app/scoring/routes.py`: `get_score()` ahora pasa
  `accion_id=state.last_accion_id` al `EventoScoreOut`.

### Hallazgo colateral (no corregido, mismo patrón)

`GET /usuarios/{uid}/historial` (`routes.py:81-97`) y `HistorialScoreItem`
tienen el mismo problema estructural: solo exponen `accion_sugerida` (texto),
no `accion_id`. No se tocó — el pedido era puntualmente sobre
`GET /usuarios/{uid}/score`, y extender el fix a historial implica decidir si
también hay que persistirlo en Postgres (`history_store.write_closed_day`),
que es un cambio de superficie mayor. Queda para que decida el autor.

### Validación con corrida real

Con la API arrancada (`SCORING_FAKE_REDIS=1`, ver Housekeeping) y el fix ya
aplicado:

- Agente dry-run: `python -m agent.main --uid demo-pfi --country AR --api-key ASD --dry-run-enforcement --log-file docs/logs/agent_rf_parte1.log`
- `python scripts/demo_exfil.py --ciclos 14 --pausa 1.2 --vpn RU --vpn-desde-ciclo 7`

Resultado tras la corrida completa:

```json
{"uid":"demo-pfi","risk_score_hibrido":88.42,"nivel_sugerido":"alto",
 "cobertura":"completa","accion_sugerida":"Alertar a equipo de seguridad. Revision manual.",
 "accion_id":"terminar_procesos", ...}
```

`accion_id` ya no es `null`, coincide con lo que el propio log del agente venía
mostrando todo el tiempo (`accion_id=terminar_procesos`). Logs:
`docs/logs/api_rf_parte1(.log/_err.log)`, `docs/logs/agent_rf_parte1.log`,
`docs/logs/demo_exfil_rf_parte1(.log/_err.log)`.

---

## Parte 2 — RF-11 (confirmación de ejecución del agente a la API)

### Relevamiento

- El agente recibe el veredicto en la respuesta de `POST /eventos`
  (`agent/api_client.py:post_event`), y ejecuta la mitigación en
  `agent/enforcement.py` (`Enforcer.apply`), disparado desde
  `agent/main.py:handle_signal`.
- No existía ningún endpoint de confirmación, ni siquiera sin usar. Hubo que
  crear uno.

### Contrato (decisión chica, no bloqueante — se avanzó y se documenta el porqué)

```
POST /usuarios/{uid}/confirmar-accion   (require_admin_key, mismo tier que POST /eventos
                                          — el agente ya autentica con esa key)

Body:
  accion_id: str            # la que el agente efectivamente intentó ejecutar
  estado: str                # "ejecutado" | "fallido"
  detalle: list[str] = []    # descripciones que ya devuelve Enforcer.apply()
  timestamp: str             # ISO8601, reloj del agente

Response: { uid, accion_id, estado, registrado: bool }
```

Se persiste en `UserScoringState` (Redis, vía `update_state`, igual que el
resto del estado vivo): `last_confirmacion_accion_id`,
`last_confirmacion_estado`, `last_confirmacion_timestamp`,
`last_confirmacion_detalle`. **No se expuso** todavía en `GET /usuarios/{uid}/score`
ni en el dashboard — no fue pedido, y el frontend no debe ganar lógica nueva sin
que la API la exponga primero de forma deliberada. Queda como extensión natural
si en el futuro se quiere mostrar en el panel de un usuario.

`alertar` no genera confirmación (no hay ejecución real que confirmar). Solo
`terminar_procesos`, `denegar_carpeta` y `terminar_y_denegar` la disparan.

**Estado `ejecutado` vs `fallido` — limitación conocida**: `Enforcer.apply()`
devuelve una lista vacía tanto si la acción falló de verdad (ej. `icacls`
tiró error) como si ya estaba aplicada de antes (idempotencia, ej. la carpeta
ya estaba denegada). El agente no distingue ambos casos hoy, así que reporta
`fallido` para los dos. Documentado como limitación aceptada para el alcance
del PFI, no un bug — separar ambos casos requeriría que `Enforcer` devuelva
algo más rico que `list[str]`, cambio de superficie mayor no pedido acá.

### Implementación

- `api/app/scoring/schemas.py`: `ConfirmarAccionIn`, `ConfirmarAccionOut`.
- `api/app/scoring/redis_state.py`: 4 campos nuevos en `UserScoringState` +
  lectura en `_deserialize`.
- `api/app/scoring/routes.py`: endpoint nuevo, mutación atómica vía
  `update_state`.
- `agent/enforcement.py`: `Enforcer.dry_run` como property de solo lectura
  (antes era `_dry_run` privado).
- `agent/api_client.py`: `ScoringClient.confirmar_accion(uid, accion_id, estado, detalle, timestamp)`.
- `agent/main.py`: `_estado_confirmacion()`, `_confirmar_accion()`, y en
  `handle_signal()` — tras aplicar el enforcement, si `not enforcer.dry_run and
  accion_id in ACCIONES_CONFIRMABLES`, llama a `_confirmar_accion`.

### Validación (sin ejecutar enforcement real)

Dos pruebas, ninguna tocó `psutil`/`icacls`/procesos reales:

1. **Endpoint en vivo**: con la API real corriendo (`SCORING_FAKE_REDIS=1`), se
   llamó `POST /usuarios/demo-pfi/confirmar-accion` directo por HTTP — `200 OK`,
   `{"registrado": true}`. Sin `X-API-Key` con `SCORING_ADMIN_KEY` seteada:
   `403` (confirma que el gate de auth aplica igual que en `POST /eventos`).
2. **Lógica del agente**: script mockeado (`unittest.mock`, corrido una vez
   contra el venv del proyecto y descartado — no hay convención de pytest en
   el repo, ver `CLAUDE.md`) que reemplaza `Enforcer` y `ScoringClient` por
   `MagicMock`. Verificó, sin ejecutar ningún subprocess/psutil/icacls real:
   - dry-run nunca llama a `confirmar_accion`, aunque `accion_id` sea concreta.
   - modo real + `accion_id` concreta con acciones aplicadas → llama con
     `estado=ejecutado`.
   - modo real + `accion_id='alertar'` → nunca llama (nada que confirmar).
   - modo real + `accion_id` concreta pero `Enforcer.apply()` devuelve `[]` →
     llama con `estado=fallido`.
   - `uid`, `accion_id`, `detalle` y formato ISO8601 del `timestamp` correctos.

   Los 14 checks pasaron. No fue posible (ni se intentó) validar el flujo
   end-to-end real con un `terminar_procesos` real ejecutándose, porque la
   regla fija de la sesión lo prohíbe explícitamente — queda para una sesión
   futura que sí tenga autorización de cruzar ese límite.

---

## Parte 3 — Qué muestra `/alertas`

Código: `frontend/src/pages/AlertsPage.tsx` +
`frontend/src/hooks/useUsersList.ts` + `frontend/src/lib/alertAck.ts`.

**Es transitorio, no histórico.** No hay ningún `GET /alertas` ni tabla de
alertas en la API — no existe ese endpoint. La página arma la lista en el
cliente a partir de `GET /usuarios` (mismo endpoint que la vista de usuarios),
vía `useUsersList` con `refetchInterval: POLL_INTERVAL_MS` (`= 7000`, poll cada
7s, mismo intervalo documentado en `CLAUDE.md`).

**Filtro**: `ALERT_NIVELES = ['alto', 'critico']` — de todos los usuarios que
devuelve `GET /usuarios` (paginado, `limit=100`), se filtran los que tienen
`nivel_sugerido` en ese conjunto, y se ordenan con `critico` primero
(`NIVEL_PESO`). No hay filtro por fecha; es literalmente "usuarios con nivel
alto/crítico en este momento, según el último estado vivo en Redis".

**Nada persiste entre reinicios.** Si la API se reinicia (o el usuario cierra
sesión, o pasa el tiempo), el nivel de un uid puede volver a `bajo`/`medio` (por
decay o por reset) y desaparece de la lista sin dejar rastro — no hay historial
de "esto fue una alerta en tal momento". El botón "Reconocer" tampoco escribe
nada en el backend: usa `sessionStorage` (`ueba-alert-ack` como key) en el
propio navegador, así que "reconocida" se pierde al cerrar la pestaña o el
navegador, y es local a esa sesión de navegador — no se comparte entre
pestañas ni sobrevive un refresh completo de `sessionStorage` (aunque sí
sobrevive un simple recargar de página, porque `sessionStorage` persiste
mientras la pestaña siga abierta).

**No se pudo verificar visualmente** — no hay herramienta de navegador
disponible en esta sesión (confirmado antes de intentar cualquier alternativa
rara). Según lo pedido, la respuesta de código alcanza para esta sesión.

---

## Housekeeping

### Inicio

- Puerto 8001: libre.
- Procesos `python`/`node`/`uvicorn` residuales: ninguno.
- `C:/PFI_DEMO/confidencial`: existía, vacía.
- `country_override.txt`: **el primer chequeo dio falso negativo** — se buscó
  en el repo (`G:\PFI\...\country_override.txt`) en vez de en `C:/PFI_DEMO/`,
  que es donde realmente vive (`agent/config.py` define
  `country_override_file` ahí). Al revisar la ruta correcta apareció un
  residuo real: `C:/PFI_DEMO/country_override.txt` con contenido `RU`,
  remanente de una sesión anterior. Sin `acl_backup.txt` y con la ACL de
  `confidencial` limpia (verificado con `icacls`) — el residuo era solo el
  archivo de país simulado, no una denegación activa. Se borró manualmente
  (`rm`, no `agent.main --revert`, para no correr ningún `icacls` real ni
  aunque fuera no-op, en línea con la regla fija de la sesión) antes de
  arrancar.

### Durante la sesión

- `demo_exfil.py --vpn RU` (Parte 1) volvió a generar su propio
  `country_override.txt` con `RU` — comportamiento esperado del script, no un
  residuo. Se borró al cierre.
- La corrida de Parte 1 llegó a `nivel=alto` (no a `critico`), así que
  `denegar_carpeta` nunca se disparó — no se generó `acl_backup.txt` ni
  denegación real en ningún momento de la sesión.

### Cierre

- API (`uvicorn`, dos instancias sucesivas: pid 1668 para Parte 1, reiniciada
  a pid 11176 para cargar el endpoint de RF-11) y agente dry-run (pid 13244):
  **ambos detenidos**.
- Puerto 8001: sin listener (solo conexiones `TIME_WAIT` residuales de
  sockets ya cerrados, no un proceso vivo).
- `C:/PFI_DEMO/confidencial`: vacía.
- `country_override.txt`: no existe.
- `acl_backup.txt`: nunca se creó en esta sesión.
- Ningún proceso `python`/`node` quedó corriendo al finalizar.

### Logs generados (no borrados, quedan como evidencia)

- `docs/logs/api_rf_parte1.log` / `_err.log` — API, Parte 1
- `docs/logs/agent_rf_parte1.log` — agente dry-run, Parte 1
- `docs/logs/demo_exfil_rf_parte1.log` / `_err.log` — generador, Parte 1
- `docs/logs/api_rf_parte2.log` / `_err.log` — API reiniciada para validar RF-11

## Archivos modificados

- `api/app/scoring/schemas.py`
- `api/app/scoring/redis_state.py`
- `api/app/scoring/hybrid_service.py`
- `api/app/scoring/routes.py`
- `agent/enforcement.py`
- `agent/api_client.py`
- `agent/main.py`

Sin `git add`/`git commit` — no se pidió explícitamente.
