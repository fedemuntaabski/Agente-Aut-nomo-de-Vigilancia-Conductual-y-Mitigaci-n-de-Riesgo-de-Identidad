# Hallazgos — API (PDP), serie 7 (auditoría read-only)

Sesión 100% read-only (2026-08-24), sin ningún cambio de código. Alcance: `api/` en vivo (el
PDP), no los notebooks `Fase1`-`Fase6` (auditados aparte). Ejecutada en rama
`feature/auditoria-api`, sin commit.

Antes de auditar se leyó `CLAUDE.md` completo y los 11 documentos previos de `docs/api/`
(`arquitectura_api.md`, `hallazgos_api_1.md`..`_6.md`, `salud_diagnostico_20260803.md`,
`review_funcionamiento_api.md`, `xai_y_reentrenamiento.md`, `dependencias_upstash_supabase.md`)
para no re-señalar como hallazgo nada que ya sea decisión de diseño consciente o hallazgo ya
documentado. Esa lectura previa se resume al final (§4) para trazabilidad; el detalle completo
de qué estaba ya fixed/aceptado/abierto en las 6 series anteriores no se repite acá.

Cobertura de código de esta sesión: `hybrid_service.py`, `isoforest_service.py`,
`lstm_service.py`, `drift_service.py`, `personal_baseline_service.py`, `artifacts.py`,
`metricas_service.py`, `reentrenamiento_scheduler.py`, `features.py`, `coverage.py`,
`explainability.py`, `redis_state.py`, `main.py`, `routes.py`, `auth.py`, `config_store.py`,
`history_store.py`, `schemas.py`, `notifications.py`, `sql/001`-`006`,
`api/tests/test_drift_service.py`, `requirements.txt`, `.env.example`. No cubierto en esta
pasada: `scripts/_score_common.py`/`_audit_common.py` — contienen `combine_weighted_average`,
`apply_temporal_decay`, `assign_nivel_con_piso`, `to_risk_percentile`, usados por casi todo lo
auditado, pero viven fuera de `api/` y no se leyeron en esta sesión.

## 1. Hallazgos nuevos

### Alto

**1.1 — Cierre de día sin chequeo de monotonicidad, corrompe `hybrid_anchor` en silencio**

`api/app/scoring/hybrid_service.py:161-186`. La condición de cierre es
`state.iso_day.date is not None and state.iso_day.date != event_date and state.last_day_score is
not None` — nunca verifica `event_date > state.iso_day.date`, solo que cambió. `_fold_in_closed_day`/
`update_daily_aggregate` tratan cualquier cambio de fecha como "el día que venía acumulando cerró,
arranco uno nuevo en `event_date`", sea el nuevo evento posterior (caso normal) o anterior
(backdated/fuera de orden).

Escenario concreto: uid está acumulando día D+1 (ya transicionó bien desde D). Llega un evento
tardío con timestamp de D (agente que reenvía un evento en cola tras un blip de red o un
reinicio de proceso, corrección de reloj, cualquier reordenamiento entre captura y `POST
/eventos`). El código: (1) ve que `state.iso_day.date` (D+1) `!=` `event_date` (D) y cierra
**D+1** con el score parcial que tenía acumulado hasta ese momento — no el score final del día;
(2) escribe una fila `closed_day` para D+1 en Postgres con ese score prematuro; (3) resetea
`state.iso_day` a un acumulador nuevo fechado en D, yendo hacia atrás y descartando el agregado
en curso de D+1; (4) pisa `state.continuity` con el timestamp del evento backdated, así que el
siguiente evento de D+1 que llegue en orden correcto calcula `time_delta_sec`/`country_changed`/
`type_changed` (features LSTM) contra un "último evento" cronológicamente posterior — delta
negativo o sin sentido — y vuelve a disparar la misma lógica de cierre erróneo, oscilando/
corrompiendo el anchor cada vez más con cada reordenamiento adicional.

`CLAUDE.md` no documenta esto como aceptado — el único supuesto relacionado es el de
diferencia de reloj mínima entre agente y API (magnitud de drift, no defensa contra llegada no
monotónica de eventos por uid). Como `hybrid_anchor` es estado persistido en Redis (fuente de
verdad operativa), la corrupción es durable hasta que un ciclo completo de día lo pise
naturalmente, y la fila espuria en `historial_scores` (append-only) queda para siempre.

Severidad: alta — corrupción silenciosa del anchor que decide `nivel_sugerido`, sin alerta.

**1.2 — Llamadas Redis/notificación sin protección después de `update_state()`, doble
confirmación**

Hallado independientemente por los dos agentes de auditoría de código (pipeline de scoring y
superficie de API), señal fuerte de que es real.

`api/app/scoring/hybrid_service.py:288-309` — después de `update_state(uid, _mutate)` (protegido
con WATCH/MULTI/EXEC + reintentos), corre sin try/except: `push_recent_event(uid, {...})`
(`redis_state.py:341-361`, LPUSH+LTRIM) y, más abajo, `get_notif_niveles().get(...)` seguido de
`notificar_admin_si_corresponde(...)`. Dentro de `notifications.py:280-289`,
`get_emails_admin()` y `notif_cooldown_activo()` (lectura Redis) corren **antes** de que empiece
el `try` propio de esa función (línea 290) — cualquier excepción ahí tampoco queda contenida.
Todas las escrituras a Postgres en esta misma cola (`write_evento_crudo`, `write_closed_day`,
`write_drift_alerts`) sí son best-effort confirmado (tragan cualquier excepción, solo loguean) —
la asimetría es específicamente con las llamadas Redis.

Escenario concreto: `update_state()` corre bien — score, `nivel_sugerido`, `accion_id` quedan
correctamente calculados y persistidos en `scoring:{uid}`. Un blip transitorio de Redis (mismo
tipo de latencia contra Upstash que ya motivó subir `max_retries` a 20 en `redis_state.py`)
golpea justo `push_recent_event` o `notif_cooldown_activo`. Dos desenlaces, ambos malos: si la
excepción no es `ValueError`/`KeyError`, `routes.py:post_evento` no la atrapa → 500 sin manejar,
aunque la decisión ya esté tomada y guardada. Si por casualidad cae en `ValueError`/`KeyError`
(ej. algo en `_derivar_detalle(event)`, que también corre en esta cola fuera de `_mutate` e
indexa `event["type"]` directo), la respuesta es 400 "Evento invalido" — engañosa, porque el
evento sí fue válido y sí fue scoreado. Un agente que trata 400 como "no procesado, no
reintentar" pierde el `accion_id` ya decidido sin enterarse; uno que reintenta duplica el evento
(`total_events`, buffer LSTM, Welford de `personal_baseline` — todo se actualiza dos veces),
porque `_mutate` ya corrió una vez con éxito antes de que fallara la cola posterior.

Severidad: alta — afecta directamente la confiabilidad/idempotencia de `POST /eventos` y puede
hacer perder en silencio la acción de enforcement ya decidida, que es la salida
security-relevante de todo el pipeline.

### Medio

**1.3 — Race de lectura-modificación-escritura sin locking en `config_store.py`**

`api/app/scoring/config_store.py:125-176` (`_get_reentrenamiento_dict`,
`set_periodo_reentrenamiento`, `set_ventana_horaria`, `set_reentrenamiento_automatico`), llamado
desde `routes.py:303-319` (`PUT /config/reentrenamiento`). Cada setter hace GET plano, muta un
campo del dict en Python, y SET plano de vuelta — sin WATCH/MULTI/EXEC ni ningún chequeo de
concurrencia optimista, a diferencia de `redis_state.update_state()` que sí lo implementa
explícitamente para el mismo problema. El docstring del módulo y `CLAUDE.md` (glosario de
`ventana_horaria`/`reentrenamiento_automatico`) afirman que el patrón lectura-modificación-
escritura existe "para que ninguno pise a otro" — cierto solo para dos escrituras *secuenciales*
del mismo request, no entre requests concurrentes.

Escenario: dos `PUT /config/reentrenamiento` concurrentes (dos pestañas admin, o admin + script)
con distintos payloads pueden interlazarse entre el GET de uno y el SET de otro, produciendo una
config híbrida que nadie envió — ej. `reentrenamiento_automatico=true` con un `periodo_dias`
viejo, que termina gobernando el pipeline real de RF-20 (spawnea subprocesos de SO, puede
disparar el hot-swap de RF-21) de forma no intencional. Falla silenciosa, sin 409, sin aviso a
ninguno de los dos clientes.

Severidad: media — requiere dos escritores admin concurrentes (poco probable en demo), pero el
efecto (config que dispara side-effects reales) no es trivial.

**1.4 — `_validate_umbrales` no rechaza NaN/Infinity**

`api/app/scoring/config_store.py:64-78`; `schemas.py:143-150` (`UmbralesConfig`, `tuple[float,
float]`). Pydantic acepta `NaN`/`Infinity`/`-Infinity` al parsear JSON (comportamiento no
estándar pero soportado por `json.loads`). El validador solo chequea `low >= high` y cobertura
de rango con comparaciones float ordinarias — cualquier comparación con `NaN` da `False` siempre,
así que ciertas combinaciones pueden colarse (ej. `critico=[90.0, Infinity]` pasa el chequeo
`< 100.0` porque `Infinity < 100.0` es `False`). No hay `math.isfinite()` en ningún lado del
validador.

Escenario: admin (o script/bug de frontend que serializa una `Infinity` de una división por cero
antes de tiempo) manda un umbral no finito vía `PUT /config/umbrales` con admin key. Se persiste
en `scoring:config:umbrales` y lo lee cada `POST /eventos` subsiguiente vía
`assign_nivel_con_piso(risk_score_hibrido, ..., thresholds=umbrales, ...)` — función fuera del
alcance de esta auditoría (vive en `scripts/_score_common.py`), así que el comportamiento exacto
ante un umbral no finito no se trazó de punta a punta, pero cualquier chequeo de pertenencia a
rango contra un boundary `NaN` no se comporta como se espera.

Severidad: media — requiere admin key, pero el radio de impacto (`nivel_sugerido`/`accion_id` de
todo evento subsiguiente) es grande para lo poco que hace falta para dispararlo.

**1.5 — `GET /usuarios/{uid}/historial` sin `postgres_ok`, degrada en silencio**

`api/app/scoring/routes.py:210-226`; `schemas.py:117-120` (`HistorialScoresOut` — solo `uid`,
`items`, sin `postgres_ok`), a diferencia de `UsuariosHistorialOut`, `ReentrenamientoLogListOut`,
`DriftAlertListOut`, `AuditoriaListOut`, que sí lo tienen. `history_store.get_historial()`
(`history_store.py:115-145`) envuelve toda la query en `try/except Exception` y devuelve `[]`
ante cualquier falla (conexión, `desde`/`hasta` malformado que rompe un cast de Postgres, tabla
inexistente) sin re-lanzar — a diferencia de `list_historial_uids`/`list_audit_entries`/
`delete_historial`/`list_reentrenamiento_log`/`list_drift_alerts`, que sí re-lanzan justamente
para que sus rutas puedan reportar `postgres_ok=false`. Como esta ruta llama a `get_historial()`
directo (no vía `_con_fallback_postgres`) y el schema no tiene el campo, no hay forma de
distinguir "Postgres caído" de "uid genuinamente sin historial" — ambos devuelven `200` con
`items: []`. El mismo problema hace que un `desde`/`hasta` malformado (sin validación de formato
en la ruta, a diferencia de `EventoIn.time`) degrade a lista vacía en vez de un 400.

Severidad: media — gap de observabilidad para un dashboard de seguridad: un analista puede leer
"sin historial" cuando en realidad Postgres está caído.

**1.6 — `historial_scores` (`sql/001`) sin `ENABLE ROW LEVEL SECURITY`**

`api/app/scoring/sql/001_create_historial_scores.sql` no tiene el statement RLS que sí tienen
`002`-`006` (cada una termina con `ALTER TABLE ... ENABLE ROW LEVEL SECURITY`, mismo comentario
explicando que es defensa en profundidad contra el rol anon/authenticated de Supabase, dado que
la API conecta con el rol `postgres`). `historial_scores` es probablemente la tabla más sensible
de las seis (es la que alimenta los gráficos de historial del dashboard, score/nivel/acción por
uid en el tiempo) y quedó afuera de esa protección sin comentario que lo explique como decisión
consciente — a diferencia de todo lo demás en este repo, donde las simplificaciones deliberadas
se documentan explícitamente.

Escenario: si alguna vez se usa una key anon/publishable de Supabase para este proyecto en
cualquier lado (frontend, otra herramienta interna, key filtrada), `historial_scores` quedaría
legible/escribible por ese rol por default de grants de Postgres/Supabase, mientras las otras
cinco tablas lo negarían correctamente. No se verificó en esta sesión si efectivamente existe una
key anon en uso en algún lado del proyecto.

Severidad: media (condicional a que exista uso de key anon en algún punto) / informacional si se
confirma que nunca se emite.

**1.7 — Procesos huérfanos posibles en Windows si la API se reinicia a mitad de un
reentrenamiento**

`api/app/scoring/reentrenamiento_scheduler.py:112-136` (`ejecutar_pipeline_reentrenamiento`);
`main.py:86-92` (lifespan cancela la task del scheduler al apagar). `proc.kill()` mata solo el
proceso hijo inmediato (`jupyter nbconvert`). Ese comando spawnea su propio subproceso kernel
(`ipykernel`, que carga TensorFlow — exactamente la razón por la que este pipeline corre
fuera de proceso). En Windows, `Popen.kill()`/`TerminateProcess` no propaga a los nietos salvo
que se use un Job Object con `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`, que no está configurado acá.

Escenario: `reentrenamiento_automatico=True`, un pipeline Fase1-6 real está corriendo (path que
`CLAUDE.md` marca explícitamente como "todavía sin ejercitarse"), y la API se reinicia/detiene
(uvicorn `--reload`, Ctrl+C, restart de contenedor) mientras un notebook está ejecutando. El
`finally: task.cancel(); await task` del lifespan dispara la rama `CancelledError`: mata el
`jupyter nbconvert` de nivel superior, pero su hijo ipykernel/TensorFlow puede quedar corriendo
huérfano, reteniendo CPU/memoria indefinidamente y potencialmente escribiendo a
`scripts/models/*` en simultáneo con una corrida posterior manual o automática.

Severidad: media-alta — plausible en la misma máquina Windows de desarrollo/demo bajo
exactamente las condiciones que esta feature está pensada para soportar.

**1.8 — I/O síncrono bloqueante dentro de la task async del scheduler, sin executor**

`api/app/scoring/artifacts.py:64-135` (`_build_artifacts`/`reload_artifacts`) hace
`joblib.load`/`pickle.load` ×4 / carga de modelo Keras de forma síncrona; `metricas_service.py:
44-57` hace `pd.read_parquet` síncrono. Ambos se llaman directo (sin `asyncio.to_thread`/
`run_in_executor`) desde `comparar_y_promover()`, `await`eada desde `_tick()`
(`reentrenamiento_scheduler.py:179-187`), que corre como `asyncio.Task` en el mismo event loop
que Uvicorn usa para aceptar conexiones.

Escenario: un reentrenamiento automático exitoso dispara `comparar_y_promover()` → rama de
promoción → `reload_artifacts()`. Mientras se deserializa el modelo Keras desde disco (no
trivial, fácilmente 1+ segundo o más), el thread del event loop queda bloqueado — ninguna
conexión nueva se acepta/despacha durante ese lapso, no solo un delay en background sino un
freeze real de tráfico en vivo. Justo el path caliente de la demo de RF-21.

Severidad: media — duración acotada, baja probabilidad de coincidir con una ventana de demo, pero
gap arquitectónico real no discutido en la sección de RF-21 de `CLAUDE.md` (que sí es muy
detallada en otros aspectos de esta misma feature).

**1.9 — Hot-swap no atómico respecto al bookkeeping de Postgres**

`api/app/scoring/metricas_service.py:151-157`. `reload_artifacts()` corre primero; si tiene
éxito, siguen `marcar_metrica_no_vigente`/`write_metrica_modelo` (best-effort confirmado, tragan
cualquier excepción). Si Postgres está caído justo entre el swap en memoria y esas dos
escrituras, el modelo vivo ya cambió pero `metricas_modelo` sigue mostrando el modelo anterior
como vigente — sin mecanismo de reconciliación. Además `update_variacion_metrica` (llamada
después desde el scheduler) también es best-effort, así que la fila de
`historial_reentrenamientos` de ese ciclo queda con el placeholder genérico aunque el hot-swap sí
haya ocurrido — gap en el registro de auditoría justo para el evento que ese registro existe para
capturar.

Severidad: media — ventana angosta (Postgres tiene que fallar justo entre el swap exitoso y el
bookkeeping), pero la consecuencia (baseline de selección de modelo obsoleto, sin
autocorrección, audit trail engañoso) no es trivial y no está discutida en `CLAUDE.md` (que sí
cubre atomicidad del reference-swap, pero no atomicidad de las escrituras a Postgres relativas a
ese swap).

### Bajo

**1.10** — Canal lateral de timing por enumeración de usuario en `authenticate()`
(`auth.py:79-107`): para username desconocido devuelve `None` sin llamar
`hmac.compare_digest`; para username válido siempre lo llama, sea la password correcta o no.
Diferencia de timing observable entre "usuario desconocido" y "usuario válido, password
incorrecta". Impacto bajo (solo 2 usuarios hardcodeados, ya públicos por el propio código).

**1.11** — `ConfirmarAccionIn.accion_id`/`.estado` (`schemas.py:287-297`) aceptan texto libre sin
validar contra `ACCIONES_VALIDAS` ni contra los dos valores documentados de `estado`
(`'ejecutado'|'fallido'`). Gap de calidad de dato/fidelidad de auditoría, no bypass de seguridad
(la ruta ya exige admin key).

**1.12** — `_dentro_de_ventana` (`reentrenamiento_scheduler.py:39-49`) degenera a un instante
único cuando `ventana_horaria` tiene inicio==fin (ej. `"10:00-10:00"`) — en la práctica
equivale a "nunca", sin validación ni aviso al admin que la configura así.

**1.13** — `assert` usado para invariante de forma en el path de inferencia LSTM
(`lstm_service.py:51-53`): se elimina bajo `python -O`. Hoy no se encontró path alcanzable que lo
dispare (todos los productores de `buffer` garantizan la forma esperada), pero es frágil ante un
futuro cambio de `LSTM_SEQUENCE_FEATURES` sin actualizar el único call site.

**1.14** — `update_state()` puede levantar `RuntimeError` tras 20 reintentos por contención
sostenida sobre el mismo uid (`redis_state.py:394-429`) — no capturado por
`routes.py:post_evento` (solo atrapa `ValueError`/`KeyError`), surge como 500 sin manejar. Bajo
riesgo dado el supuesto de `CLAUDE.md` de un agente por uid.

**1.15** — `api/app/main.py` ya no existe en el árbol (confirmado — `git log` muestra que existió
y fue removido en una reestructuración posterior), pero tanto `CLAUDE.md` como el docstring de
`api/app/scoring/main.py:3-4` todavía lo mencionan como "el archivo falso a no confundir".
Deriva de documentación, no bug de código.

## 2. Reconfirmado, ya conocido — no es hallazgo nuevo

Verificado de pasada, sin gastar tiempo adicional, porque ya estaba señalado en rondas
anteriores (`arquitectura_api.md` §8, `review_funcionamiento_api.md` §9):

- `SERVICE_ACCOUNT_VOLUME_THRESHOLD = 500_000` sigue duplicado en `hybrid_service.py:37` y
  `coverage.py:19` — mismo valor hoy, riesgo de desincronización a futuro si se ajusta uno sin
  el otro.
- `requirements.txt` sigue sin pinnear las deps de ML (`tensorflow`, `pandas`, `numpy`, `scipy`,
  `joblib`, `requests`) y sigue cargando `python-jose`, `aioredis`, `cryptography` sin ningún
  import en todo `api/` (confirmado por grep). Dato nuevo de esta sesión: `python-jose` tuvo CVEs
  históricos de algorithm-confusion (ej. CVE-2024-33663) — hoy inerte por no importarse, pero
  superficie de supply-chain evitable.

## 3. Verificado como correcto — no es hallazgo

Confirmado por lectura de código, no asumido:

- `regla_piso` sigue leyendo únicamente los booleans poblacionales pre-blend
  (`iso_result.is_anomaly`, `is_anomaly_lstm_user`), nunca los valores ajustados por
  `blend_con_personal()` — coincide exactamente con lo que dice el glosario de `CLAUDE.md`.
- `z_personal` (ambos lados) se calcula antes de que `update_personal_baseline()` mute el
  estado — sin auto-inclusión del evento en su propia referencia.
- `check_and_rotate_anchor()` (drift) corre después de mutar el baseline y sus resultados nunca
  alimentan `risk_score_hibrido_dia`/`nivel_sugerido`/`accion_id` — solo se usan para
  `write_drift_alerts()`.
- No se encontró SQL injection en ningún query de `history_store.py` — todo bind params vía
  SQLAlchemy `text()`, ni una sola concatenación de valor de usuario en el string de la query.
- Los 21 endpoints de `routes.py` tienen el tier de auth correcto (`require_api_key`/
  `require_admin_key`/ninguno) verificado uno por uno contra lo que exige cada operación.
  `hmac.compare_digest` se usa consistentemente para la comparación de keys (no `==` naive).
- `.env.example` confirmado sin secretos reales, solo placeholders.
- WATCH/MULTI/EXEC de `redis_state.update_state()` es un locking optimista correcto; `_mutate`
  está genuinamente libre de I/O externo, así que es seguro re-ejecutarlo en cada reintento.
- `reload_artifacts()` no tiene torn reads: cada request captura `artifacts = get_artifacts()`
  una sola vez al principio, así que un hot-swap concurrente a mitad de un request no puede
  mezclar modelo viejo/nuevo dentro de esa misma request.
- CORS no combina `allow_credentials=True` con headers wildcard — la key viaja por header
  custom, no por cookie, así que no es una vulnerabilidad de CORS credenciada.
- No hay stack traces filtrados al cliente: sin exception handlers custom ni `debug=True`, los
  500 no manejados devuelven el genérico de Starlette, traceback completo solo va a logs de
  servidor.

## 4. Resumen de qué ya estaba señalado en series 1-6 (no repetido acá en detalle)

La lista completa de hallazgos previos —fixed, deliberado-aceptado, o todavía abierto— vive en
`hallazgos_api_1.md`..`_6.md`, `arquitectura_api.md` §8 y `review_funcionamiento_api.md` §9. Los
puntos más relevantes para esta sesión, ya conocidos y fuera de foco:

- Auth fail-open (ambos tiers) sin `SCORING_API_KEY`/`SCORING_ADMIN_KEY` — deliberado, logueado
  al arranque.
- Override runtime en Redis de `/config/acciones` sin revertir — ya sabido, pendiente de
  decisión del autor, no del código.
- `GET /usuarios/{uid}/historial` sin `accion_id` en cada item (distinto del hallazgo 1.5 de
  esta sesión, que es sobre `postgres_ok`, no sobre `accion_id`).
- Doble `scaler_isoforest.transform()` por evento — redundancia de performance, no fixeada.
- Sin exception handler global — Redis/Postgres caído puede surgir como 500 crudo en varias
  rutas.
- `save_state()` en `redis_state.py` — dead code, nunca llamado.
- Sin TTL en ninguna key de Redis.
- Módulos `api/app/security/*` y `api/security/crypto.py` — código muerto confirmado, sin
  ningún import en el árbol; README sobre-afirma protecciones HMAC/anonimización que no están
  activas.
- Docker compose con env vars faltantes/erróneas para la API activa — no verificado corriendo el
  contenedor.
