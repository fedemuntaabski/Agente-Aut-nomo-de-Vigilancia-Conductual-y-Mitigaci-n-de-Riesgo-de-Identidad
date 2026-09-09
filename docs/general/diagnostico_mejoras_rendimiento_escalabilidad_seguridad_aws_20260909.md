# Diagnóstico: rendimiento, escalabilidad, seguridad y preparación AWS — hallazgos nuevos

Fecha: 2026-09-09. Rama: `analysis/preguntas-migracion-aws` (confirmada como la rama vigente —
`main` está 149 commits atrás y es ancestro directo, `git merge-base --is-ancestor main HEAD`).
Sesión 100% read-only: sin cambios de código, sin commits.

## Alcance y qué NO se repite

Antes de auditar se leyó `CLAUDE.md` completo y los siguientes documentos, para no repetir nada
ya cerrado o ya aceptado como deuda consciente:

- `docs/general/auditoria_seguridad_mantenibilidad_agent.md` — sin pendientes conocidos.
- `docs/general/auditoria_seguridad_mantenibilidad_frontend.md` — deuda ya documentada en
  `CLAUDE.md` (duplicación de páginas/forms, bundle de `recharts`), decisión explícita de no
  tocar.
- `docs/api/hallazgos_api_7.md` (2026-08-24) — **anterior** a RF-19/20/21, al adapter IAM +
  Keycloak, a agent-key storage (RF 2.3 iteración 2) y al hash chain (RF 2.2). Todo ese código
  nunca fue auditado en ningún eje hasta esta sesión.
- `docs/general/diagnostico_migracion_aws_20260902.md`,
  `docs/general/diagnostico_migracion_aws_reentrenamiento_20260902.md`,
  `docs/general/implementacion_reload_artifacts_y_reentrenamiento_standalone_20260902.md`,
  `docs/general/diagnostico_rf02_tls_agente_api_20260905.md` y
  `docs/general/preguntas_abiertas_migracion_aws_20260905.md` — cubren de forma extensa:
  inventario de secrets/env vars, TLS agente↔API, CORS, auth fail-open, ruta de red
  agente↔API, colocación/latencia de servicios externos, estado de Docker, build estático del
  frontend + regla de rewrite de `BrowserRouter`, endpoints de health, y el hot-swap de
  artifacts (`reload_artifacts()`) con su gap ya documentado de multi-instancia. Nada de eso se
  repite acá.

Cobertura nueva de esta sesión (código no auditado en ninguna ronda anterior):
`api/app/scoring/auth.py` (agent-key storage), `api/app/scoring/iam_providers.py` (patrón
adaptador + Keycloak + stub Azure AD), `api/app/scoring/sql/007_add_hash_chain_eventos_crudos.sql`
+ `docs/general/hash_chain_eventos_crudos_implementacion.md`,
`docs/general/rf2_5_observabilidad_health_implementacion.md`, `sql/008`, `sql/009`, y las líneas
exactas de `hybrid_service.py`, `redis_state.py`, `history_store.py` citadas abajo.

---

## 1. Rendimiento

### 1.1 (Media) Hash chain agrega lock + SELECT a cada escritura de evento, nunca benchmarkeado en aislamiento

`api/app/scoring/sql/007_add_hash_chain_eventos_crudos.sql:80-116` — el trigger
`eventos_crudos_hash_chain()` corre `PERFORM pg_advisory_xact_lock(hashtext(NEW.uid))` seguido
de `SELECT row_hash FROM eventos_crudos WHERE uid = NEW.uid ORDER BY id DESC LIMIT 1` en el
`BEFORE INSERT` de **cada** fila. Ese `INSERT` lo dispara `write_evento_crudo()`
(`history_store.py:403`), llamado incondicionalmente en cada `POST /eventos` desde
`hybrid_service.py:421` — ya era una escritura síncrona aceptada como trade-off en `CLAUDE.md`,
pero sin este costo adicional, que no existía cuando se aceptó ese trade-off.

La documentación de implementación (`docs/general/hash_chain_eventos_crudos_implementacion.md`)
solo reporta un benchmark de **concurrencia** ("hasta 30 req/15 workers concurrentes", citado en
el comentario de cabecera del propio SQL) — no hay ninguna medición de la latencia incremental
que el lock+SELECT agrega a un `INSERT` individual, aislada del RTT de red hacia Supabase.

**Recomendación**: medir la latencia de `write_evento_crudo()` antes/después del trigger (con
Postgres local o mock, para aislar del RTT real) y documentar el número, igual que se hizo con
el resto de constantes/decisiones de esta naturaleza en `CLAUDE.md`. Costo bajo (es solo medir).

### 1.2 (Media) Pool de Postgres dimensionado para un patrón de escritura que ya cambió

`api/app/scoring/history_store.py:51-57`: `pool_size=2, max_overflow=3` (5 conexiones totales).
Este dimensionamiento es anterior a RF-19 (`write_evento_crudo` incondicional en cada evento) y
al hash chain (1.1) — cuando se fijó, Postgres solo se tocaba en escrituras raras
(`write_closed_day`/`write_drift_alerts`, cierre de día o rotación de drift). Hoy cada
`POST /eventos` real hace un round-trip Postgres obligatorio con lock por-uid, compartiendo el
mismo pool de 5 conexiones con todas las rutas de lectura del dashboard
(`GET /usuarios`, `/historial`, `/config/auditoria`, etc.).

`hallazgos_api_7.md` ya señaló `pool_size=2` como compartido/potencial cuello de botella, pero en
relación al reentrenamiento corriendo in-process (no aplica, corre en subprocess separado) — no
en relación al volumen de escritura por-evento que existe desde RF-19+hash chain.

**Recomendación**: no subir el valor sin medir — CLAUDE.md exige evidencia empírica para
parámetros de este tipo. Sí vale correr un ensayo de carga (`scripts/ensayo_concurrencia_redis.py`
es el precedente más cercano, aunque apunta a Redis) específico contra `POST /eventos` con el
hash chain activo, para confirmar si 5 conexiones alcanzan bajo el patrón de escritura actual.

### 1.3 (Media) `KeycloakIAMProvider` sin cache negativo ni circuit breaker ante fallo sostenido

`api/app/scoring/iam_providers.py:98-123` (`_get_service_token`/`_fetch_service_token`): si
Keycloak está caído o lento, cada evento individual (cuando `IAM_PROVIDER=keycloak`) reintenta
el fetch completo del token de servicio — no hay ningún cache de "esto está fallando, no
reintentar por N segundos". Cada intento paga hasta `KEYCLOAK_TIMEOUT_SEC=1.0s` antes de que
`iam_service.py` capture la excepción y degrade a `(None, None)`. A diferencia del agente, que sí
implementa un circuit breaker para sus propias llamadas salientes (RF 2.3 iteración 2,
`agent/api_client.py`), la API no tiene ningún mecanismo análogo para esta llamada saliente
propia. Bajo un outage sostenido de Keycloak, esto agrega ~1s síncrono a cada evento,
indefinidamente, en el 100% del tráfico mientras dure.

Nota de alcance: `IAM_PROVIDER` default es `"mock"` (no Keycloak) — este hallazgo solo aplica a
despliegues que explícitamente configuraron `IAM_PROVIDER=keycloak`.

**Recomendación**: cache negativo de corta duración (ej. "no reintentar fetch de token por 10s
tras un fallo") sobre el mismo mecanismo de cache Redis que ya existe (`_store_cached_token`).
Costo bajo, mismo patrón ya usado en el repo.

---

## 2. Escalabilidad (más agentes/eventos concurrentes, sin cloud todavía)

### 2.1 (Media) Mismo cuello de botella de 1.2, bajo la lente de crecimiento de agentes

Más agentes concurrentes → más eventos/segundo → más presión sobre las mismas 5 conexiones
Postgres compartidas entre escritura-por-evento (con el costo agregado de 1.1) y las lecturas
del dashboard. No es un hallazgo distinto de 1.2 — se repite acá porque el ángulo de "qué se
degrada si crece el volumen" es exactamente el que preguntó el eje 2.

### 2.2 (Baja-media) Observabilidad in-memory no escala ni siquiera a múltiples workers locales

`hybrid_service.py:53` (`_LATENCIA_SCORING_MS`, `deque(maxlen=100)`) y los contadores
`_errores_redis_total`/`_errores_postgres_total` (`redis_state.py:105`, `history_store.py:24`)
son estado de un único proceso Python, sin lock, documentado explícitamente en
`docs/general/rf2_5_observabilidad_health_implementacion.md` como "proceso único, sin
`--workers`". Eso ya estaba dicho para justificar la ausencia de lock — lo que no se había
señalado es la consecuencia directa: la forma más simple de escalar para atender más agentes
concurrentes *antes* de pensar en infraestructura cloud es subir `--workers` de uvicorn en la
misma máquina. Con más de un worker, cada uno tiene su propio deque/contador — `/health` y
`/health/metrics` dejan de representar el proceso completo, sin ningún error ni aviso.

**Recomendación**: si en algún momento se sube `--workers` sin ir a AWS, documentar
explícitamente esta limitación (mismo criterio de transparencia que el resto de `CLAUDE.md`) o
mover esos contadores a Redis, igual que ya se hizo con `notif_cooldown`/`dedup_service`.

### 2.3 Confirmación — no es hallazgo

`agent_key_configurada()` (`auth.py:61-70`, SCAN con early-exit sobre `scoring:agent_key:*`)
sigue siendo O(1) amortizado aunque crezca la cantidad de agentes provisionados, mientras exista
al menos una key habilitada temprano en el orden del SCAN — confirmado por lectura de código,
consistente con el comentario propio del archivo.

---

## 3. Seguridad (solo hallazgos no cubiertos por rondas previas)

### 3.1 (Baja-media) Vector de degradación de latencia vía IAM (ángulo de seguridad de 1.3)

Si `IAM_PROVIDER=keycloak` y un actor con posición de red puede influir en la latencia hacia
`KEYCLOAK_BASE_URL` (ej. Keycloak en una red distinta a la API, escenario que
`docs/general/diagnostico_latencia_iam_sincrono_20260901.md` ya contempla para latencia
"normal"), puede usar esa influencia para amplificar la latencia de **todo** el PDP en el camino
síncrono de `POST /eventos` — no rompe el scoring (fail-safe ya cubre esto), pero es un vector de
degradación de servicio de bajo esfuerzo mientras no exista el circuit breaker de 1.3.

### 3.2 (Baja) `KeycloakIAMProvider.resolve()` confía en `users[0]` sin validar cardinalidad

`api/app/scoring/iam_providers.py:134-155`: la query a la Admin API filtra por
`username=uid&exact=true`, pero el código nunca valida que `len(users) == 1` — si Keycloak
devolviera más de un resultado (dato duplicado o mal migrado del lado IAM), se toma
silenciosamente el primero, sin loguear la ambigüedad. Impacto bajo: `role`/`department` son
puramente informativos, confirmado en `CLAUDE.md` sin uso como feature de ningún modelo.

**Recomendación**: `if len(users) > 1: logger.warning(...)` antes de tomar `users[0]`. Costo
trivial.

---

## 4. Preparación para migración AWS (frontend + API; Redis/Postgres quedan externos)

### 4.1 (Alta) `iam_mock/` es un cuarto componente desplegable que ningún diagnóstico de migración evalúa

`iam_mock/` (servicio FastAPI standalone, puerto 8002, sin Docker) es el proveedor IAM **default**
— `IAM_PROVIDER = os.getenv("IAM_PROVIDER", "mock")` (`iam_providers.py:180`). Ninguno de los
diagnósticos de migración existentes (`diagnostico_migracion_aws_20260902.md`,
`diagnostico_migracion_aws_reentrenamiento_20260902.md`,
`preguntas_abiertas_migracion_aws_20260905.md`) menciona a `iam_mock/` como un componente que
necesita una decisión de despliegue propia — todos listan `IAM_PROVIDER`/`IAM_MOCK_URL` como
"config, no secreto" pero se detienen ahí.

Si la API se muda a AWS sin decidir explícitamente qué pasa con `iam_mock/` (migrarlo también, o
cambiar a `IAM_PROVIDER=keycloak` apuntando a un Keycloak real), cada evento intentará alcanzar
`http://localhost:8002` — un puerto que ya no tiene nada corriendo en la instancia de AWS — y
pagará el timeout completo de `IAM_TIMEOUT_SEC=1.0s` antes de degradar a `(None, None)`. El
fail-safe ya evita que esto rompa el scoring, pero agrega **1 segundo de latencia extra al 100%
del tráfico de `POST /eventos`, de forma silenciosa y permanente**, hasta que alguien note el
patrón en `/health/metrics` (que además tiene el gap de 4.2) o revise logs.

**Recomendación**: agregar esta decisión explícita a la lista de preguntas abiertas de
`preguntas_abiertas_migracion_aws_20260905.md` — es exactamente el tipo de pregunta que ese
documento ya viene juntando (Grupo B). No requiere código nuevo, solo una decisión: migrar
`iam_mock/` junto con la API, o fijar `IAM_PROVIDER=keycloak`/otro proveedor real antes del
primer deploy en AWS.

### 4.2 (Media) Observabilidad in-memory no sobrevive a más de una instancia ni a un redeploy

Mismo mecanismo que 2.2, ángulo AWS: cualquier despliegue con más de una instancia/task activa a
la vez (aun sin autoscaling — dos tasks fijas por disponibilidad simple) hace que
`/health/metrics` y los contadores `errores_redis_total`/`errores_postgres_total` reporten solo
la porción de tráfico que le tocó a esa instancia puntual, y un redeploy/restart borra todo el
historial acumulado. No cubierto por ningún diagnóstico previo — esos se enfocaron en el gap
multi-instancia ya conocido de `artifacts.py`/`reload_artifacts()` (RF-21), no en observabilidad
operativa (RF-2.5, sesión posterior).

**Recomendación**: si la arquitectura AWS elegida corre más de una instancia, documentar esta
limitación igual que ya se hizo para el hot-swap de artifacts, o migrar los contadores a Redis.
No es bloqueante para migrar — es un gap a conocer antes de confiar en esos números en producción.

### 4.3 (Media) Pool de Postgres por-instancia, sin visibilidad del límite agregado de Supabase

Mismo hallazgo que 1.2/2.1, ángulo AWS: si la arquitectura elegida corre más de una instancia de
la API (aun sin autoscaling automático), cada instancia abre su propio pool de hasta 5 conexiones
contra el mismo Supabase — 2 instancias fijas ya son hasta 10 conexiones simultáneas
potenciales, sin que ningún punto del código conozca ni límite el agregado entre instancias.

**Recomendación**: antes de decidir correr más de una instancia de la API en AWS, confirmar el
límite de conexiones concurrentes del plan de Supabase en uso — dato externo, no derivable del
código de este repo.

### 4.4 Confirmación — no es hallazgo

El lock por-uid del hash chain (`pg_advisory_xact_lock(hashtext(uid))`, `sql/007`) ya resuelve
correctamente la concurrencia entre múltiples instancias de la API escribiendo eventos del mismo
uid al mismo tiempo — el lock es a nivel de Postgres, no de proceso, así que escalar
horizontalmente la API no introduce una carrera nueva ahí. Vale constarlo como verificado, no
como riesgo pendiente.

---

## Recomendación priorizada — por dónde arrancar

1. **4.1 primero** — es el único hallazgo de severidad alta, tiene impacto en el 100% del
   tráfico si se migra sin resolverlo, y la recomendación es puramente una decisión (no código):
   agregarlo a las preguntas abiertas de migración ya existentes y resolverlo con el autor antes
   del primer deploy real en AWS.
2. **1.2 / 2.1 / 4.3 juntos** — son la misma causa raíz (pool de Postgres dimensionado para un
   patrón de escritura que ya no es el actual) vista desde rendimiento, escalabilidad local y
   migración. Conviene resolverlos en una sola sesión de medición, no por separado.
3. **1.1** — medir el costo real del trigger de hash chain antes de decidir si amerita acción;
   es la pieza de evidencia que falta para saber si 1.2 es urgente o no.
4. **1.3 / 3.1** — solo relevante si el despliegue real usa `IAM_PROVIDER=keycloak`; de lo
   contrario, queda documentado pero sin urgencia.
5. **2.2 / 4.2** — costo bajo si se decide moverlos a Redis, pero no bloqueante; documentar como
   limitación conocida es una alternativa válida de costo aún menor.
6. **3.2** — trivial, una línea de logging.
