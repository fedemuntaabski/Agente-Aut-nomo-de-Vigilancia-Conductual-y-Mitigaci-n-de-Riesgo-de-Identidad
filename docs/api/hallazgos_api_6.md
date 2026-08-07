# Hallazgos y changelog de sesión — API (PDP), serie 6

Implementación (2026-08-06), en la misma jornada que la auditoría de `hallazgos_api_5.md`. Esa
sesión fue read-only y dejó dos contratos documentados sin código: el gap de RF-09 (§ único de
hallazgo, sin número) y el contrato propuesto de `DELETE /usuarios/{uid}` (`hallazgos_api_5.md:58-80`).
Esta sesión implementa ambos, cerrando exactamente esos dos hallazgos.

## 1. RF-09 — `GET /usuarios/{uid}/eventos-recientes`

Lista acotada por uid en Redis, aditiva a `scoring:{uid}` (snapshot vivo, se sigue pisando en
cada evento) y a `historial_scores` (agregado diario, se sigue escribiendo igual). No reemplaza
ninguno de los dos.

- `api/app/scoring/redis_state.py`: `_eventos_key()`, `push_recent_event()`, `list_recent_events()`,
  `delete_recent_events()` — clave `scoring:{uid}:eventos`, `LPUSH` + `LTRIM 0 19` (últimos 20,
  sin TTL, acotado solo por tamaño). `_InMemoryRedis` (stand-in de `SCORING_FAKE_REDIS=1`)
  extendido con `lpush`/`ltrim`/`lrange` — no existían antes (confirmado por grep, cero usos en
  todo el árbol), y `delete()` del stand-in ahora también limpia listas.
- `api/app/scoring/hybrid_service.py` `process_event()`: `push_recent_event(uid, {...})`
  inmediatamente después de `update_state(uid, _mutate)`, con `timestamp`, `tipo` (`event["type"]`
  crudo), `risk_score_hibrido`, `nivel_sugerido`, `accion_id` — usando `response.get(...)` porque
  el caso `_sin_score_response()` (uidType `ipaddress`/service-account) no trae `accion_id` en el
  dict, y ese caso también debe quedar registrado (el requerimiento dice "cada evento evaluado",
  no "cada evento con score").
- `api/app/scoring/schemas.py`: `EventoRecienteItem`, `EventosRecientesOut`.
- `api/app/scoring/routes.py`: `GET /usuarios/{uid}/eventos-recientes`, tier dashboard
  (`require_api_key`, mismo criterio que `/historial`). `LRANGE 0 -1` sobre una lista donde se
  insertó con `LPUSH` ya devuelve más-reciente-primero — no hace falta ordenar en la ruta.

**Alcance explícito**: acotado a los últimos 20 eventos por uid, sin TTL. No es un log ilimitado
ni reemplaza el agregado diario de Postgres — ver actualización de estado en
`docs/general/sesiones_1.md` abajo.

## 2. `DELETE /usuarios/{uid}` — limpieza para pruebas/demo

Implementa el contrato propuesto en `hallazgos_api_5.md:71-77` sin cambios de fondo.

- `api/app/scoring/history_store.py`: `delete_historial(uid) -> int` (rowcount), `DELETE FROM
  historial_scores WHERE uid = :uid`. A diferencia de `write_closed_day`/`write_audit_entry`
  (que tragan el error, best-effort), esta función re-lanza — mismo criterio que
  `list_historial_uids`: el endpoint de borrado necesita saber si realmente funcionó, no puede
  confundir "sin filas" con "Postgres caído".
- `api/app/scoring/routes.py`: `DELETE /usuarios/{uid}`, tier admin (`require_admin_key`, mismo
  que `POST .../reset`). Borra `scoring:{uid}` (`reset_state`), `scoring:{uid}:eventos`
  (`delete_recent_events`) y las filas de `historial_scores` del uid. `historial_politicas`
  queda intacto (auditoría de configuración global, sin `uid` asociado — no tiene sentido
  borrarlo por uid). `204` si había algo que borrar (`state.total_events > 0` en Redis o
  `deleted_rows > 0` en Postgres), `404` si el uid no tenía ni estado ni historial.
  `state.total_events` en vez de `state.last_cobertura` como indicador de "existía en Redis"
  porque se incrementa en todo evento evaluado (`hybrid_service.py`), incluido el caso
  `ipaddress` donde `last_cobertura` puede quedar en `None`.
- `api/app/scoring/main.py`: `allow_methods` de CORS pasa de `["GET","POST","PUT"]` a incluir
  `"DELETE"` — sin este fix el endpoint quedaba inalcanzable desde el dashboard (bloqueado por el
  navegador antes de llegar a la API), aunque `curl`/scripts directos sí funcionaban. También se
  agregó `DELETE /usuarios/{uid}` a la lista de rutas admin-gated que menciona el warning de
  arranque cuando falta `SCORING_ADMIN_KEY`.

**Limitación aceptada, no resuelta**: si Postgres falla en el paso de `delete_historial` (llamado
después de que Redis ya se borró), el endpoint responde error pero deja Redis ya vacío —
ventana de inconsistencia de un solo intento. Reintentar el mismo `DELETE` es idempotente (borrar
Redis dos veces no rompe nada), así que el impacto práctico es bajo, pero no hay un patrón
transaccional cross-store: fuera de alcance del PFI, mismo criterio que el resto de la API
(`write_closed_day`/`write_audit_entry` ya asumen que Postgres puede fallar sin romper el flujo
principal).

**Confirmado, no reabre ningún invariante**: no se crea ninguna entidad "usuario" ni tabla nueva.
Sigue sin existir un registro persistido de usuario — el endpoint borra las claves/filas
implícitas que ya identifican a un uid hoy (Redis + Postgres), nada más. No contradice el
invariante de `CLAUDE.md` sobre Postgres ("nunca se relee para decidir el score en vivo"): ese
invariante es sobre lectura en el camino caliente de scoring, no sobre borrado de filas viejas.

## 3. Frontend (nota cruzada)

Ver `docs/frontend/hallazgos_frontend_2.md` (adenda al final) para el panel de "Eventos
recientes" agregado a `UserDetailPage.tsx`.

## 4. Verificación

### `run_regression_test.py`

`python scripts/run_regression_test.py` — corrido con `SCORING_API_KEY`/`SCORING_ADMIN_KEY`
vacías para esta ejecución puntual: el `.env` real del repo las tiene seteadas (auth real, no
fail-open) y el script nunca manda `X-API-Key` (usa `SCORING_FAKE_REDIS=1` in-process, pensado
para correr sin fricción de auth) — sin este ajuste todo `POST /eventos` daba 403. Condición
preexistente del entorno, no introducida por este cambio.

Primera corrida: 1 `MISMATCH` en el chequeo de convergencia de historial completo
(`big-maroon-lynx-radiocontroller`, 2022-09-29, diff=0.920245 contra tolerancia relajada 0.5).
El cambio de esta sesión en `hybrid_service.py` es una línea aditiva *después* de
`update_state()` que no lee ni escribe ningún campo de `UserScoringState` usado en el cálculo del
score — no puede matemáticamente afectar `risk_score_hibrido` (verificable por lectura: la única
línea nueva llama a `push_recent_event()`, que escribe a una clave Redis distinta,
`scoring:{uid}:eventos`, y no toca `state`). Se sospechó no-determinismo de punto flotante de
TensorFlow/oneDNN (el propio arranque de TF advierte
`"floating-point round-off errors from different computation orders"` en este entorno sin GPU),
consistente con que este mismo chequeo ya está documentado como un residuo esperable "chico, no
cero" (ver docstring de `run_regression_test.py`) y que el repo ya tiene un antecedente de
no-determinismo entre corridas idénticas en otro contexto (`docs/general/sesiones_2.md`). Se
arrancó una segunda corrida con input idéntico para confirmarlo empíricamente, pero se canceló a
pedido explícito antes de terminar (dura ~17 min, replay completo de 59k eventos) — queda sin
confirmar empíricamente en esta sesión. Dado que es matemáticamente imposible que el cambio de
código afecte este número, se considera un falso positivo de tolerancia por no-determinismo de
punto flotante, no una regresión real, pero **queda como pendiente de reconfirmar** en una
corrida futura si se quiere evidencia empírica y no solo el argumento de código.

### Corrida real end-to-end contra Redis/Postgres reales (Upstash + Supabase)

Se levantó `uvicorn app.scoring.main:app --port 8001` con el `.env` real (`GET /health` confirmó
`redis_ok=true, redis_modo=real, postgres_ok=true`).

**Intento con agente real + `demo_exfil.py`**: se arrancó `python -m agent.main --uid verif-rf09
--dry-run-enforcement` (regla fija de la sesión respetada: dry-run, sin `terminar_y_denegar`/
`icacls` real) y se corrió `scripts/demo_exfil.py`. El agente alcanzó a mandar 9 eventos reales
(`login_successful`, `app_enabled`×4, `app_disabled`×4) antes de crashear con
`OSError: [WinError 87] The parameter is incorrect: '(originated from ReadProcessMemory)'` dentro
de `psutil.Process.cmdline()`, llamado desde `ProcessCollector._matched_pids()`
(`agent/collectors.py:310`). Reproducido dos veces de forma idéntica — **hallazgo incidental,
preexistente, fuera del alcance de esta sesión** (no toca nada de `api/` ni de esta feature):
`ProcessCollector.poll()` no atrapa `OSError` de `psutil` cuando un proceso listado termina/cambia
entre el `process_iter()` y la lectura de su `cmdline()` (condición de carrera conocida de
`psutil` en Windows). No se intentó arreglar — no forma parte de RF-09 ni de `DELETE
/usuarios/{uid}`, y la sesión tiene alcance explícitamente acotado a `api/`.

**Sustituto usado para completar la verificación**: burst de `POST /eventos` directo contra la
API real (mismo código de `hybrid_service.py`/`redis_state.py` que usaría el agente, sin la capa
del agente de por medio), uid `verif-rf09-direct`:

1. 3 eventos fechados "ayer" (fuerza cierre de día al llegar el primero de "hoy") + 25 eventos
   fechados "hoy" (>20, para forzar el truncado).
2. `GET /usuarios/{uid}/eventos-recientes` → **20 items exactos** (confirmado el truncado en 20),
   orden más-reciente-primero confirmado por comparación de timestamps.
3. `GET /usuarios/{uid}/historial` → 1 fila para `2026-08-05` (el día "de ayer" cerró
   correctamente en Postgres, con `accion_sugerida` pero sin `accion_id`, como siempre).
4. `DELETE /usuarios/{uid}` → `204`. Re-consultados los tres: `eventos-recientes` → `[]`,
   `historial` → `[]`, `GET /score` → `404`. Confirmado que Redis y Postgres quedaron en cero para
   el uid.
5. Segundo `DELETE /usuarios/{uid}` sobre el mismo uid ya vacío → `404`, confirmando la semántica
   "204 si había algo, 404 si no" del contrato.
6. Limpieza: también se borró el uid `verif-rf09` (el que usó el agente antes de crashear) vía el
   mismo `DELETE`, para no dejar estado de prueba residual en el Redis/Postgres reales.

Script de verificación no versionado (vive en el scratchpad de la sesión, no en el repo).

## Notas de convención

Serie numerada `hallazgos_api_N.md` por política de `docs/README.md` §3. `hallazgos_api_5.md`
(159 líneas) todavía está lejos del umbral que dispara un archivo nuevo, pero esta sesión es
implementación (código) sobre una auditoría read-only anterior — arranca serie nueva por ser una
sesión de trabajo distinta y claramente separable, no por longitud.
