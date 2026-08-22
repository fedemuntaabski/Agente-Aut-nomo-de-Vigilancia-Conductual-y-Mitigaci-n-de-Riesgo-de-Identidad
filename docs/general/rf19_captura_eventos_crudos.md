# RF-19 — Captura de eventos crudos (`eventos_crudos`)

Resumen de la implementación. Cubre EXCLUSIVAMENTE la pieza de captura de
RF-19 (recopilar eventos crudos para reentrenamiento). NO incluye: adapter
hacia Fase1-6, scheduler, hot-swap de `artifacts.py`, anonimización de
`uid`, ni retención/poda — todo eso queda fuera de esta entrega, decisión
consciente (ver `docs/general/diagnostico_rf19_20_21_reentrenamiento_
automatico.md`, que no se repite acá).

## Qué se hizo

Cada evento recibido en `POST /eventos` se persiste tal cual llegó (payload
crudo, `EventoIn.model_dump()`, sin transformar a features) en una tabla
Postgres nueva, `eventos_crudos`, append-only. Pensada para que un futuro
pipeline de reentrenamiento (`Fase2_limpieza`) la consuma igual que hoy
consume `data/clue.json` — esa conexión (el adapter) NO se construyó en esta
sesión.

## Dónde se enganchó la escritura

`hybrid_service.process_event()`, inmediatamente después de
`push_recent_event()` y **después** de que `update_state(uid, _mutate)`
retorna — nunca dentro del closure `_mutate` (que corre en el loop de
reintento WATCH/MULTI/EXEC de Redis, no debe hacer I/O externo). A diferencia
de `write_closed_day`/`write_drift_alerts` (condicionales, raras: solo en
cierre de día o rotación de ancla de drift), esta escritura es
**incondicional**: corre en el 100% de los eventos.

`ts`/`tipo_evento`/`payload` reusan variables ya calculadas al principio de
`process_event` (`event_time`, `event["type"]`, `event`) — no se agregó
ningún parseo nuevo.

## Archivos tocados

- `api/app/scoring/sql/005_create_eventos_crudos.sql` (**nuevo**, no
  ejecutado contra Supabase todavía) — tabla `eventos_crudos`: `uid`, `ts`,
  `tipo_evento`, `payload` (JSONB), `created_at`. Append-only, RLS
  habilitado sin políticas, mismo patrón que 001-004.
- `api/app/scoring/history_store.py` — `write_evento_crudo(uid, ts,
  tipo_evento, payload)`: mismo patrón best-effort try/except-log-swallow
  que el resto del módulo. Sin función `list_...` — no se pidió lectura en
  esta entrega.
- `api/app/scoring/hybrid_service.py` — llamada incondicional a
  `write_evento_crudo()` en `process_event`, fuera de `_mutate`.
- `CLAUDE.md` — bullet de "Restricciones y limitaciones conocidas" (CU-03)
  narrowed: RF-19 ya no está 100% fuera de alcance, solo su pieza de captura
  se implementó; RF-20/RF-21 siguen completamente afuera. Entrada de
  glosario nueva `eventos_crudos`. Diagrama de "Flujo de un evento"
  actualizado para reflejar la escritura incondicional a Postgres.

## Decisiones tomadas durante la implementación

- **Síncrono e inline, sin `BackgroundTasks`**: aunque esta escritura corre
  en el 100% de los eventos (a diferencia de las otras dos escrituras
  Postgres del mismo endpoint), se decidió mantener el mismo patrón
  síncrono ya establecido en `history_store.py`. FastAPI ya corre los
  handlers `def` síncronos en threadpool, así que el event loop no se
  bloquea — pero el round-trip a Supabase (decenas a cientos de ms) sí se
  suma a la latencia de cada respuesta, y cada llamada consume una de las
  5 conexiones pooleadas (`pool_size=2, max_overflow=3`), algo que antes
  solo pasaba en eventos raros (cierre de día, rotación de drift). Se
  evaluó `BackgroundTasks` de FastAPI y se descartó: sin precedente en el
  repo (grep confirma cero usos), requeriría cambiar la firma de
  `process_event()` para su único caller, no reduce la presión sobre el
  pool (la conexión se sigue consumiendo, solo que después de responder), y
  no hay evidencia de que la latencia agregada sea un problema real a
  escala de demo PFI (un agente = un uid, sin carga concurrente real). Se
  documenta como decisión consciente, no como omisión.
- **`uid` crudo, sin anonimizar**: decisión ya tomada por el autor antes de
  esta sesión, no abierta a debate acá. Difiere de la redacción original de
  RF-19 ("eventos anonimizados") — se documenta la discrepancia, no se
  resuelve.
- **`payload` = evento crudo, no features transformadas**: para que
  `Fase2_limpieza` (que hoy parte de `clue.json`, formato crudo) pueda
  consumir esta tabla con el mismo criterio el día que se construya el
  adapter — esa pieza queda fuera de esta sesión.
- **Sin endpoint de lectura**: no se pidió un `GET /config/eventos-crudos`
  ni similar en esta entrega — solo la captura.

## Retención — deuda conocida, deliberadamente diferida

No hay TTL ni job de poda para `eventos_crudos`. A diferencia de
`scoring:{uid}:eventos` (que ya tiene LTRIM incorporado), esta tabla crece
sin límite. El diagnóstico previo (`diagnostico_rf19_20_21_reentrenamiento_
automatico.md`) ya estimaba un volumen especulativo de 10³-10⁴ eventos/uid
cada 30 días, sin telemetría real — retención queda pendiente de diseño
explícito antes de considerar esta tabla production-ready. No se diseña a
ciegas sin datos reales de volumen.

## Pendiente antes de considerar esto terminado

1. Ejecutar `005_create_eventos_crudos.sql` contra Supabase (manual, mismo
   criterio que 001-004).
2. Correr `scripts/run_regression_test.py` para confirmar cero
   discrepancias (el cambio no toca `risk_score_iso`, `lstm_risk_user`,
   `combine_weighted_average` ni `assign_nivel_con_piso`, solo agrega un
   side-effect de persistencia).
3. E2E manual: un evento real vía `POST /eventos`, confirmar la fila en
   `eventos_crudos` (uid/ts/tipo_evento/payload correctos) y que
   `POST /eventos` sigue respondiendo con Postgres caído (test de
   best-effort).
4. Diseñar retención (fuera de esta sesión, deuda documentada arriba).
5. Diseñar el resto de RF-19 (adapter hacia Fase1-6, anonimización) +
   RF-20/RF-21 — fuera de esta sesión, ver `diagnostico_rf19_20_21_
   reentrenamiento_automatico.md`.
