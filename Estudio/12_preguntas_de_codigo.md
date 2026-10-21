# 12 · Preguntas de código para la defensa y recorrido en vivo

Base: rama `estudio/defensa-27-10` @ `8e70724`, 2026-10-21, solo lectura. Rutas desde la raíz; `scoring/` = `api/app/scoring/`. Cada `archivo:línea` fue verificado contra el código actual. Lo que es «por lectura de código» (no ejecutado ni medido) se aclara.

---

## 1. Veinticinco preguntas técnicas

**1. «Mostrame dónde se decide la acción que ejecuta el agente.»**
En la API, no en el agente. `accion_id = ACCION_USUARIO_NUEVO if atenuada else _accion_para_nivel(nivel_sugerido)` → `scoring/hybrid_service.py:403`. `_accion_para_nivel` busca el nivel en el mapeo vigente (`hybrid_service.py:109`; `get_acciones()` lee Redis, default `ACCIONES_DEFAULT` en `scoring/config_store.py:146`). El agente solo despacha lo que llega: `agent/enforcement.py:150` `_apply_accion`.

**2. «¿Qué pasa si llegan dos eventos del mismo usuario a la vez?»**
`process_event` no lee-modifica-escribe a mano: delega en `update_state` (`scoring/redis_state.py:490`), una transacción optimista `WATCH/MULTI/EXEC`. Si otro evento escribió entre el `GET` y el `SET`, salta `WatchError`, espera un backoff con jitter y reintenta hasta 20 veces desde el `GET` (`:520-521`). Por eso el closure `_mutate` (`hybrid_service.py:263` en adelante) debe ser puro respecto a I/O externo. Límite honesto: con FakeRedis nunca ocurre `WatchError` y no hay test automático de esto (RNF-14 se verificó con un ensayo manual de un solo uid, `scripts/ensayo_concurrencia_redis.py`).

**3. «¿Dónde se calcula el nivel de riesgo y qué es la regla de piso?»**
`scripts/_score_common.py:110` `assign_nivel` (umbrales 40/70/90 por defecto) y `:117` `assign_nivel_con_piso`: si el IsolationForest o el LSTM marcan anomalía, el nivel nunca baja de `alto`. Se invoca en `hybrid_service.py:396-399`. La API lo calcula; el agente nunca.

**4. «¿Cómo se combinan los dos modelos?»**
Promedio ponderado 50/50 con cobertura completa: `_score_common.py:72` `combine_weighted_average`, usado en `hybrid_service.py:380-382`; con cobertura parcial (ningún bloque de 50 eventos cerrado) solo cuenta el IsolationForest (`coverage.py:26-33`). Antes de promediar, cada lado se mezcla con la línea base personal (`blend_con_personal`, `personal_baseline_service.py:93`; peso hasta `W_PERSONAL_MAX = 0.7`, `hybrid_service.py:135`).

**5. «¿Dónde está el decaimiento temporal?»**
`scripts/_score_common.py:86` `apply_temporal_decay`: `w = 1 − 0,5^(Δdías/vida_media)` con vida media de 3 días (`config_score_hibrido.json`). En producción se aplica al cerrar el día (`hybrid_service.py:199` `_fold_in_closed_day`, llamado en `:295`); dentro del día el score es provisional y no modifica el ancla (`:390-394`). El decaimiento solo corre cuando llega un evento.

**6. «¿Qué valida la API antes de procesar un evento?»**
En orden: límite de 256 KB por `Content-Length` (`scoring/main.py:139-148`), autenticación (`require_agent_key`, `auth.py:166`), esquema Pydantic con ventana de −90 días/+5 min, `uid` sin caracteres de control ni prefijos reservados (`scoring/schemas.py:21-70`), autorización cruzada key↔`agent_id`/`uid` (`auth.py:209`, llamada en `routes.py:215`) y dedup. Límite: el 256 KB no se aplica a peticiones sin `Content-Length`; el validador no reserva `session:`/`agent_key:`/`iam_cache:` (`schemas.py:12-13`).

**7. «¿Qué impide procesar dos veces un evento reenviado?»**
`scoring/dedup_service.py`: hash SHA-256 de `uid, time, type, params, location, role, isLocalIP` (`:28,35`), clave con TTL de 6 h (2× el TTL del buffer del agente, `:26`); si ya existe, `post_evento` devuelve la respuesta guardada sin tocar Redis ni Postgres (`routes.py:218-219`). Límite: el chequeo y el guardado no son atómicos (`routes.py:215-229`), y `reset`/`DELETE` no borran la clave de dedup.

**8. «¿Cómo se autentica un agente? ¿Qué pasa con una key revocada?»**
Cada agente tiene su key; la API solo guarda su `sha256` en Redis (`scoring:agent_key:{hash}`, `auth.py:97` `_agent_key_lookup`). `require_agent_key` (`auth.py:166`) rechaza keys sin entrada o con `enabled=false` (401) y, tras validar, `autorizar_agente` (`:209`) exige que el `agent_id` y el `uid` del evento pertenezcan a esa key (403). Alta/revocación: `scripts/manage_agent_key.py` (log en `historial_agent_keys`). En modo estricto la admin key se rechaza en estos endpoints (`auth.py:180-187`). Sin keys configuradas, la API queda abierta (fail-open) y lo anuncia al arrancar (`main.py:52`).

**9. «¿Puede el agente decidir por su cuenta que algo es riesgoso?»**
No. `Enforcer.apply` (`agent/enforcement.py:140-148`): sin `accion_id` no ejecuta nada y solo loguea el nivel; ya no existe un mapeo de respaldo por nivel. Una `accion_id` desconocida también se ignora (`:163`). Prueba: `agent/tests/test_main_loop.py` y el E2E `api/tests/test_e2e_pdp_pep.py`.

**10. «Si se cae la API, ¿qué hace el agente?»**
`ScoringClient._request` reintenta timeouts, conexión y 5xx (`agent/api_client.py:101`); si agota los reintentos, `handle_signal` guarda el evento en `event_buffer.jsonl` con su timestamp real (`agent/main.py:195-226`, `agent/event_buffer.py:24`), con TTL de 3 h y tope de 20 000 (descarta el más antiguo, siempre logueado; `agent/config.py:134,139`). Reenvía oldest-first al arrancar y en cada ciclo (`flush_pending`, `event_buffer.py:72`) y corta al primer fallo. Del otro lado, el dedup evita contar dos veces.

**11. «¿Y si el problema es una credencial revocada y no una caída?»**
Circuit breaker: `ScoringClient._actualizar_breaker` (`agent/api_client.py:136`) cuenta 401/403 consecutivos; abre a 3 (`config.py:147`) y cierra al primer 2xx. Abierto, el agente no manda HTTP por cada evento: va directo al buffer (`main.py:203-207`) y sondea cada 300 s (`config.py:152`). Un 4xx definitivo (400/413/422) se descarta con warning para no bloquear la cola (`api_client.py:38`, `main.py:211-218`). Las cifras 3 y 300 s no tienen evidencia empírica propia.

**12. «¿Cómo evitan que el agente rompa el sistema operativo de verdad?»**
Todo el enforcement está acotado a `DEMO_ROOT` (`C:\PFI_DEMO` por defecto, `agent/config.py:25-44`); `validate_scope` rechaza un `protected_path` fuera de esa raíz (`config.py:224-231`). La denegación usa `icacls` con respaldo de la ACL para revertir (`enforcement.py:113` `_run_icacls`, `:439` `_deny_path`, `:465` `_backup_acl`, `:188` `revert`). Los procesos a terminar/suspender se seleccionan con un filtro (`agent/process_filter.py:32`, excluye al propio PID y a otros usuarios). Es una restricción de seguridad deliberada, no una limitación técnica.

**13. «¿Cómo explican por qué un score es alto?»**
`scoring/explainability.py:35` `explicar_features`: z-score de cada feature contra la distribución de entrenamiento, se muestran las 3 con mayor |z| y como mínimo 1σ (`:21-22`). Se calcula por evento (`hybrid_service.py:330`), se guarda en `last_explicacion` (`:418`), en cada evento reciente y en el cierre de día (`history_store.py:61`). Cubre IsolationForest; el LSTM no tiene XAI (RNF-11 Parcial). El dashboard lo muestra en «¿Por qué este nivel?» (`frontend/src/pages/UserExplanationPage.tsx`).

**14. «¿Cuándo y cómo se cierra el día? ¿Hay un scheduler?»**
No hay scheduler para el score: el cierre es **reactivo**. Al llegar un evento con fecha distinta a `iso_day.date`, `_mutate` pliega el score del día anterior sobre el ancla (`hybrid_service.py:285-299`) y, fuera del closure, `write_closed_day` escribe una fila en Postgres (`:456`, `history_store.py:61`). Un evento con fecha anterior (reenvío tardío) no cierra nada: `is_backdated` (`:285`).

**15. «¿Qué es el estado “en aprendizaje” y por qué no baja el nivel?»**
`total_events < umbral` (default 20, rango 1–1000; `config_store.py:314-337`, `redis_state.py:274`). Solo atenúa la **acción** a `alertar`, nunca el nivel, y nunca para eventos de archivo (`EVENTOS_RECURSO_SENSIBLE`, `hybrid_service.py:182`; `accion_atenuada`, `:185`). Se decidió así para no ejecutar un `terminar_y_denegar` sobre un usuario del que casi no se sabe nada, sin ocultar la alerta. El correo tampoco se atenúa.

**16. «¿Cómo se reentrena y por qué no afecta la producción?»**
`reentrenamiento_scheduler.py:316` `loop_reentrenamiento_periodico` (arrancado en el `lifespan`, `main.py:72`) chequea cada 300 s si corresponde (`debe_reentrenar`, `:222`: flag + ventana horaria + período). El pipeline corre en **subprocesos** del sistema operativo (`:264` `ejecutar_pipeline_reentrenamiento`), no en el proceso que sirve `/eventos`, con tiempo máximo de 4 h (`:39`). Límite: mismo host, ~2 h, latencia durante el reentrenamiento nunca medida (v7.6 baja RNF-10 a Parcial).

**17. «¿Qué garantiza que un modelo peor no reemplace al vigente?»**
Dos capas. (1) Antes del pipeline se respaldan los artefactos (`reentrenamiento_scheduler.py:86` `respaldar_artefactos`) y, si no hay promoción, se restauran (`:104`). (2) Gate de no inferioridad: `metricas_service.py:85` `decidir` — AUC media del híbrido en `S2_k2/5/10` y `S3` sin país ≥ vigente − 0,02, y FPR ≥ alto ≤ vigente + 0,01 (`:41-46`), sobre víctimas DEV; falla de forma segura (no promueve) si faltan los mundos del benchmark, el corte temporal no es 2021-08-02 o el puntuado falla (`:50-62`). Si pasa: `artifacts.py:124` `reload_artifacts` cambia el modelo en caliente sin reiniciar. Límite: nunca promovió un modelo genuinamente nuevo.

**18. «¿Cómo demuestran que los eventos crudos no se alteraron?»**
Trigger `BEFORE INSERT` en Postgres que encadena `row_hash = sha256(id|created_at|uid|ts|tipo|payload|prev_hash)` por uid con `pg_advisory_xact_lock` (`scoring/sql/007_add_hash_chain_eventos_crudos.sql`); `scripts/verify_hash_chain.py` recorre y recalcula la cadena y sale con código ≠ 0 ante una ruptura. Límite: **detecta, no previene** (sin trigger de UPDATE/DELETE) y no tiene test automático (RNF-09 Parcial).

**19. «¿Qué pasa si Postgres o Redis se caen?»**
Postgres: todas las escrituras de `history_store.py` tragan la excepción y cuentan el error (`write_evento_crudo`, `:403-426`; lecturas con `_con_fallback_postgres`, `routes.py:135`): `POST /eventos` sigue funcionando. Redis es la fuente de verdad: por lectura de código, una caída hace fallar `update_state` y `POST /eventos` responde 5xx, que el agente trata como transitorio y bufferiza. `GET /health/ready` devuelve 503 si faltan artefactos o Redis (`routes.py:761`); Postgres caído no lo degrada (decisión pendiente).

**20. «¿El rol o el departamento del IAM influye en el score?»**
No. `resolver_rol_departamento` se invoca después de decidir y persistir nivel y acción, en un `update_state` aparte (`hybrid_service.py:475,496`; `iam_service.py:64`). Es contexto para el analista; ningún modelo lee `role`/`department`. Cae a `(None, None)` sin levantar excepción y cachea la falla 60 s (`iam_service.py:41-42,64-84`). Límite: es una llamada síncrona dentro de `POST /eventos` (timeout 1 s).

**21. «¿Qué hace la API con el IAM en sentido inverso?»**
`sincronizar_riesgo_iam` (`iam_service.py:93`, invocado en `hybrid_service.py:485`) escribe el nivel en el IAM solo cuando cambia (`nivel != last_iam_nivel`) y revoca sesiones únicamente en `crítico` (`NIVELES_REVOCAN_SESION`, `iam_service.py:86`). La API sigue siendo el único PDP; el IAM actúa como un segundo PEP, de identidad. Validado en vivo con Keycloak; Entra solo con tests (sin tenant).

**22. «¿Cómo se protege la sesión del dashboard?»**
`POST /auth/login` (`routes.py:796`) compara contra `ADMIN_PASSWORD`/`OPERADOR_PASSWORD` (obligatorias, sin default, rechaza placeholders; `auth.py:276`) y devuelve un token opaco de 8 h (`auth.py:113` `crear_sesion`), del que en Redis solo queda el hash. `require_admin_key` acepta la key fija o un token `admin`; operador recibe 403 (`auth.py:239-254`). El token vive en `sessionStorage` (`frontend/src/lib/dashboardAuth.ts`). Límites: sin rate limit ni bloqueo de intentos, y el tier admin devuelve 403 también con token vencido.

**23. «¿Hay lógica de negocio en el frontend?»**
No hay cálculo de score, decay ni combinación. Las únicas cuentas son de presentación y están listadas en `Estudio/08_dashboard.md §6`. La más cercana a negocio es `frontend/src/lib/nivelDisplay.ts:134` `franjaDeScore` (ubica un score en la franja de umbrales solo para redactar un aviso; si difiere del nivel de la API muestra «nivel desfasado»). El flag `en_aprendizaje` y `sin_reportar` los decide la API.

**24. «¿Cómo se cambia un umbral en producción y quién deja constancia?»**
`PUT /config/umbrales` (`routes.py:446`, solo admin) valida (`config_store.py:111`: 3–6 niveles, contiguos, empiezan en 0, techo > 100), guarda en Redis y registra antes/después en `historial_politicas` con un actor derivado de la key (`routes.py:194` `_auditar`, `:151` `_actor_desde_key`, FNV-1a de 32 bits). Cambiar el **conjunto** de niveles exige mandar `acciones` y `notif_niveles` en el mismo cuerpo (todo o nada, `schemas.py:214-217`). Límite: `PUT /config/eventos`, `reset` y `DELETE` no se auditan.

**25. «¿Cuál es el contrato del evento entre agente y API y por qué es frágil?»**
`EventFactory.build` (`agent/collectors.py:484-499`) arma `{id, time, uid, uidType:"name", type, params{…, agent_id}, location{countryCode}, role:null, isLocalIP}`; la API lo recibe como `EventoIn` (`schemas.py:21-30`). Es frágil porque los modelos se entrenaron contra ese feature set exacto: los 44 tipos de CLUE-LDS; un tipo fuera de vocabulario se descarta de la secuencia LSTM (`lstm_service.py:33-48`), por lo que el agente traduce cada señal del host al tipo CLUE más cercano (`collectors.py:3-25`). Cambiarlo implica reentrenar (`CLAUDE.md`, invariantes).

---

## 2. Recorrido de 5 minutos para mostrar el código en vivo

Orden pensado para contar la historia **captura → decisión → persistencia → visualización → explicabilidad**. Cada paso: qué abrir, qué decir, cuánto tarda.

| Min | Abrir | Dónde posicionarse | Qué decir (una frase) |
|---|---|---|---|
| 0:00–0:30 | `CLAUDE.md` (sección «Arquitectura: PEP / PDP») o `Estudio/01_mapa_del_repo.md` | Tabla «Responsabilidad / Dueño» | «Dos roles: el agente captura y ejecuta, la API decide. Redis es la verdad operativa, Postgres el historial.» |
| 0:30–1:15 | `agent/collectors.py:484` `EventFactory.build` y `agent/main.py:195` `handle_signal` | El dict del evento y la llamada `client.post_event` | «El agente arma este evento, lo manda y aplica lo que la API responda. No calcula riesgo.» |
| 1:15–2:00 | `api/app/scoring/routes.py:207` `post_evento` | `autorizar_agente`, dedup, `process_event` | «Autoriza por key de agente, deduplica y delega en el motor.» |
| 2:00–3:15 | `api/app/scoring/hybrid_service.py:244` `process_event` → bajar a `:380` (combinar), `:396` (nivel con piso), `:403` (acción) | Las tres líneas, y el `update_state` de `:440` | «Aquí está todo: ISO + LSTM, mezcla con la línea base personal, decaimiento, nivel con piso, acción. Y se hace dentro de una transacción optimista de Redis.» |
| 3:15–3:45 | `api/app/scoring/redis_state.py:490` `update_state` | El `WATCH`/`MULTI`/`EXEC` y el reintento | «Si dos eventos del mismo usuario compiten, se reintenta; el estado nunca se pisa.» |
| 3:45–4:15 | `agent/enforcement.py:140` `apply` y `:150` `_apply_accion` | El `if accion_id is not None` | «El agente solo ejecuta la acción que la API indicó, dentro de `DEMO_ROOT`.» |
| 4:15–4:45 | `api/app/scoring/explainability.py:35` y `frontend/src/pages/UserExplanationPage.tsx` en el navegador | Top-3 z-scores | «Cada score trae el porqué; el dashboard solo lo muestra.» |
| 4:45–5:00 | `api/tests/test_e2e_pdp_pep.py:54` | El nombre del test y sus asserts | «Esto prueba el ciclo completo de punta a punta: 46 eventos, crítico, `terminar_y_denegar`, confirmación.» |

**Plan B si el proyector va lento** (solo 3 archivos, 2 minutos): `hybrid_service.py:244-403` → `redis_state.py:490` → `enforcement.py:140`.

**Qué NO abrir sin querer** (para no regalar preguntas): la raíz del repo (los `*_pfi75.md` y `informes_codigo_e75/`), `docker_config/docker-compose.yml`, `README.md:284-298` (Docker) y `README.md:92` (key del agente), todos con contenido desactualizado (ver `11_trazabilidad_y_discrepancias.md`, A6 y B-series).

**Si preguntan por algo que no mostraste**: tener listos `sql/007_add_hash_chain_eventos_crudos.sql` (cadena de hashes), `metricas_service.py:85` (gate de promoción), `iam_service.py:93` (UEBA→IAM) y `infra/deploy/instalar_release.sh:127-133` (rollback si `/health/ready` no responde).
