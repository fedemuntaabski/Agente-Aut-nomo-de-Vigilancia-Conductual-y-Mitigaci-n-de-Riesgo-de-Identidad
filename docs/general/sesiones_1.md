# Sesiones transversales — serie 1

Historial de sesiones que tocan más de un componente a la vez (agente + API + frontend, o auditorías repo-wide) y por eso no encajan en la serie de hallazgos de un solo componente. Consolidado en la reorganización de docs/ de 2026-08-04 — contenido íntegro de los documentos originales de `docs/general/`, no resumido. Ver `docs/README.md` para el mapa completo viejo→nuevo.

Continúa en `docs/general/sesiones_2.md` (ensayos E2E y rate-limit) y `docs/general/sesiones_3.md` (housekeeping+frontend, cierre de docs, y la sesión de pre-entrega del 50%).

## 1. Docker: puertos y `VITE_SCORING_API_KEY` (2026-08-03)

Parte de la resolución de los 5 hallazgos bloqueantes listados en `DEMO.md` en su momento.

- El mismatch de puertos (compose mapeaba `8000:8000`, uvicorn escucha en `8001`) **ya estaba resuelto** antes de ese trabajo (commit del mismo día). Los docs de arquitectura seguían describiéndolo como roto — corregidos.
- Se agregó `VITE_SCORING_API_KEY=${VITE_SCORING_API_KEY:-}` al servicio `frontend` del compose, leída del host/`.env`.
- Verificado con contenedor real: la env var llega al proceso dentro de Docker.

**Hallazgo nuevo, fuera del alcance de esos 5 puntos**: el servicio `api` del compose igual no arranca — `docker-compose.yml` solo monta `../api:/app`, sin `scripts/`, `data/` ni `models/`, así que `_audit_common` no se puede importar dentro del contenedor (`ModuleNotFoundError`). Ver `docs/scripts/hallazgos_scripts_1.md` para el resto de los pendientes de Docker. Confirmado que sigue roto en una corrida real posterior (2026-08-04, sección 4 de este documento).

**Dato que estaba al revés, corregido en sesión posterior (2026-08-04)**: el compose sí reenvía `VITE_SCORING_API_KEY` al frontend, pero es la variable **muerta** (el código real usa `VITE_SCORING_ADMIN_KEY`, que compose no reenvía) — así que aunque `api` arrancara, los 3 `PUT /config/*` fallarían con 403 contra el stack dockerizado.

## 2. Auditoría de archivos `.env` (2026-08-03, corregida 2026-08-04)

Alcance: inventario completo de archivos `.env`/`.env.example`/`.env.local`/variantes en todo el repo (no solo `api/`). Metodología: `Glob "**/.env*"` sobre el árbol completo (excluidos `.venv`, `node_modules`, `.git`), `git ls-files`/`git check-ignore -v` por archivo, lectura de contenido. No se ejecutó ni modificó nada del sistema en la auditoría original.

### Resultado del barrido

Se encontraron exactamente **5 archivos**, sin duplicados ni variantes adicionales (`.env.local`, `.env.production`, `.env.test`, etc. — ninguno existe):

| # | Ruta | Trackeado por git | `.gitignore` que aplica | Contenido |
|---|---|---|---|---|
| 1 | `.env` (raíz) | **No** | `.gitignore:67:.env` | Mix — ver detalle abajo |
| 2 | `.env.example` (raíz) | Sí | no ignorado | Todo placeholder, limpio |
| 3 | `api/.env.example` | Sí | no ignorado | Placeholders `TU_..._ACA`, limpio |
| 4 | `frontend/.env` | **No** | `frontend/.gitignore:14:.env` | Ver detalle abajo |
| 5 | `frontend/.env.example` | Sí | no ignorado | Placeholder vacío, limpio |

No existía `api/.env` — fue renombrado a `api/.env.example` en una sesión previa (ver `docs/api/hallazgos_api_1.md` §4).

### Detalle por archivo

**`.env` (raíz)** — untracked, gitignoreado correctamente. 80 líneas. Contenía: `SUPABASE_URL` (identifica el proyecto real, no es secreto en sí); `SUPABASE_DB_URL` con password real embebido (correctamente gitignoreado); `SUPABASE_ANON_KEY`/`SUPABASE_SERVICE_KEY` placeholders sin completar; `REDIS_URL` placeholder sin completar (en ese momento — ver §5 para la corrección de esta afirmación); `UPSTASH_REDIS_REST_URL`/`UPSTASH_REDIS_REST_TOKEN` placeholders sin completar; `SCORING_API_KEY`/`SCORING_ADMIN_KEY=ASD` valores triviales de test/desarrollo.

**`.env.example` (raíz)** — tracked, 84 líneas, todos los valores son placeholders explícitos. Sin hallazgos.

**`api/.env.example`** — tracked, 5 líneas, placeholders `TU_KEY_ACA`/`TU_ADMIN_KEY_ACA`/`TU_PASSWORD_ACA`. Sin hallazgos.

**`frontend/.env`** — untracked, gitignoreado correctamente. `VITE_API_URL=http://127.0.0.1:8001` (no es secreto). `VITE_SCORING_ADMIN_KEY=ASD` — mismo valor débil de test. `VITE_SCORING_API_KEY=` vacío.

**`frontend/.env.example`** — tracked, `VITE_SCORING_ADMIN_KEY=` vacío. Sin hallazgos.

### Precedente: duplicado `api/.env` (ya resuelto)

Ver `docs/api/hallazgos_api_1.md` §4 para el detalle completo — confirmado en este barrido: `api/.env` ya no existe, el reemplazo (`api/.env.example`) está limpio y trackeado.

### Conclusión original (2026-08-03)

No se encontró ningún caso 100% análogo al de `api/.env` que ameritara renombrar/borrar. **Esta conclusión resultó incompleta — ver corrección §5.**

## 3. Auditoría de cobertura de Requerimientos Funcionales y No Funcionales (2026-08-03, actualizada 2026-08-04)

Metodología: revisión estática de código real en `agent/` (PEP), `api/` (PDP) y `frontend/` (dashboard). No se ejecutó ni modificó nada del sistema. Evidencia citada como archivo:línea/función; donde no se encontró evidencia se indica explícitamente qué se buscó.

### Resumen ejecutivo (estado 2026-08-03, ver changelog al pie para cambios posteriores)

**RF (27 requerimientos)**: Implementado 16 · Parcial 7 · No implementado 4 · No verificable 0

**RNF (10 requerimientos, excluidos RNF-03 y RNF-04)**: Implementado 7 · Parcial 1 · No implementado 1 · No verificable 1

> RNF-03, RNF-04 y cualquier aspecto de autenticación/login/gating de acceso quedaron fuera de alcance de esta auditoría a pedido explícito del autor. No fueron evaluados.

Desglose por módulo (RF):

| Módulo | Implementado | Parcial | No implementado |
|---|---|---|---|
| 1. Captura/envío (Agente) | 2 (RF-01, RF-03) | 1 (RF-02) | 0 |
| 2. Score dinámico (API) | 7 (RF-04–09) | 0 | 0 |
| 3. Mitigación (Agente) | 2 (RF-10, RF-11) | 0 | 0 |
| 4. Umbrales/políticas (Dashboard+API) | 4 (RF-14–16, RF-17) | 2 (RF-12, RF-13) | 0 |
| 5. Reentrenamiento (API+Dashboard) | 0 | 1 (RF-18) | 4 (RF-19–22) |
| 6. Cold-start (Agente+API+Dashboard) | 3 (RF-23, RF-24, RF-27) | 2 (RF-25, RF-26) | 0 |

### Tabla de Requerimientos Funcionales

#### Módulo 1 · Recolección y envío de eventos (Agente)

| ID | Estado | Evidencia | Comentario |
|---|---|---|---|
| RF-01 | **Implementado** | `agent/collectors.py` `FileSystemCollector.poll()` (143-172), `ProcessCollector.poll()` (207-218), `AppAccessCollector.poll()` (264-275), `NetworkCollector` (299-350), `EventFactory.build()` (367-378); `detect_real_is_local_ip()` (464), `resolve_is_local_ip()` (488), `is_local_ip_provider()` (507); ver `docs/agente/hallazgos_agente_1.md` §2 | Captura procesos/filesystem/apps/red con hora (`time_provider`, UTC) — OK. `isLocalIP` ya **no** es literal fijo: se calcula por detección real de rangos RFC1918, con override de demo opcional, verificado end-to-end (60 eventos `True` / 72 eventos `False` en una corrida con activación de VPN a mitad de ciclo). El campo sigue sin consumidor en `api/app/scoring/` — decisión de diseño documentada, no una regresión. |
| RF-02 | **Parcial** | `agent/api_client.py` `ScoringClient.post_event()` (36-40); `agent/main.py` `handle_signal()` (154-177), docstring línea 20 declara explícitamente fuera de alcance "cola persistente, reintentos con backoff" | Envío evento-por-evento sin cola local — confirmado, cumple "sin acumular". "Canal seguro": HTTP simple vía `requests.Session` + header `X-API-Key`, sin TLS forzado en código. "Baja latencia": no hay medición ni garantía en código. |
| RF-03 | **Implementado** | `agent/main.py` `handle_signal()` (158-162): `except requests.RequestException as exc: logger.error(...); return` | Fallo de red solo se loguea, se descarta el evento (sin reintento), el loop principal en `run()` continúa normalmente. |

#### Módulo 2 · Cálculo de score dinámico (API/PDP)

| ID | Estado | Evidencia | Comentario |
|---|---|---|---|
| RF-04 | **Implementado** | `api/app/scoring/redis_state.py` `update_state()` (222-248): `pipe.get(key)` sobre `scoring:{uid}` con WATCH/MULTI/EXEC antes de mutar | Recupera estado/línea base antes de calcular. Postgres nunca se relee para esto. |
| RF-05 | **Implementado** | `hybrid_service.py` `process_event()` (120-128); `isoforest_service.py` `score_isoforest()` (76-89); `lstm_service.py` `compute_lstm_user_risk()` (69-79) | Score híbrido real: IsolationForest + LSTM autoencoder combinados por `combine_weighted_average`. |
| RF-06 | **Implementado** | `scripts/_score_common.py` `apply_temporal_decay()` (55-75); invocado desde `hybrid_service.py` | Decay exponencial con `vida_media_dias` del config fijo. |
| RF-07 | **Implementado** | `hybrid_service.py` (137-141): `assign_nivel_con_piso(...)` | Compara score vs umbrales configurados; aplica `regla_piso`. |
| RF-08 | **Implementado** | `hybrid_service.py` (142-143, 151-160); `EventoScoreOut`; `POST /eventos` | Respuesta incluye `nivel_sugerido`/`accion_id`/`accion_sugerida` en cada evaluación. |
| RF-09 | **Implementado** (acotado a los últimos 20 eventos por uid) | `redis_state.py` `push_recent_event()`/`list_recent_events()`; `hybrid_service.py` `process_event()` (llamada tras `update_state`); `GET /usuarios/{uid}/eventos-recientes` (`routes.py`); ver `docs/api/hallazgos_api_6.md` §1 | Lista `scoring:{uid}:eventos` en Redis (`LPUSH`+`LTRIM`), sin TTL, acotada solo por tamaño — **no** un log ilimitado. Aditiva: no reemplaza el snapshot vivo (`scoring:{uid}`) ni el agregado diario de Postgres (`historial_scores`), que siguen existiendo igual que antes. |

#### Módulo 3 · Ejecución de mitigación (Agente)

| ID | Estado | Evidencia | Comentario |
|---|---|---|---|
| RF-10 | **Implementado** | `agent/enforcement.py` `_terminate_marked_processes()` (195-229), `_deny_path()` (231-255) vía `icacls`, `_apply_accion()` (105-134) | Ejecución 100% local, sin reautenticación del usuario, sin dependencia de sistema externo al ejecutar. |
| RF-11 | **Implementado** | Ver `docs/api/hallazgos_api_1.md` §2 y `docs/agente/hallazgos_agente_1.md` §4-5 | Reporta `"ejecutado"`/`"fallido"` según si `actions` quedó vacía. Limitación de idempotencia documentada. |

#### Módulo 4 · Configuración de umbrales y políticas (Dashboard + API)

| ID | Estado | Evidencia | Comentario |
|---|---|---|---|
| RF-12 | **Parcial** | `UsersListPage.tsx` (59-100); `useUsersList.ts`/`queryConfig.ts` (poll 7s); filtro por nivel | Listado en tiempo real — OK. Filtro **solo por nivel de riesgo**; no existe campo rol/departamento/criticidad. |
| RF-13 | **Parcial** | `ThresholdsForm.tsx`, `ThresholdRangeEditor.tsx`, `AccionesForm.tsx` | Permite editar umbrales y mapeo nivel→acción. No existe el concepto "rol" en ninguna política — es score→acción, no score+rol→acción. |
| RF-14 | **Implementado** | `umbrales.ts:9-11` (`PUT /config/umbrales`), `acciones.ts:9-11` (`PUT /config/acciones`) | Endpoints dedicados de configuración. |
| RF-15 | **Implementado** | `config_store.py` `_validate_umbrales()` (44-58), `_validate_acciones()` (81-88) | Valida 4 niveles exactos, sin huecos/solapes; acciones dentro de `ACCIONES_VALIDAS`. Error → HTTP 400. |
| RF-16 | **Implementado** | `config_store.py` `get_umbrales`/`get_acciones` leídos de Redis en cada invocación | Sin caché en memoria al boot — se aplica sin reiniciar. |
| RF-17 | **Implementado** | Ver `docs/api/hallazgos_api_1.md` §3, `docs/api/dependencias_upstash_supabase.md` y `docs/api/hallazgos_api_4.md` §7 | Código completo: versionado persistido vía Postgres. Verificación end-to-end confirmada en sesión 2026-08-05: `historial_politicas` creada con RLS habilitado sin políticas (acceso solo vía Session Pooler como owner), `GET /config/auditoria` → `postgres_ok:true`, escritura y lectura real confirmadas. |

#### Módulo 5 · Reentrenamiento periódico del modelo (API + Dashboard)

| ID | Estado | Evidencia | Comentario |
|---|---|---|---|
| RF-18 | **Parcial** | `RetrainingPeriodForm.tsx` (39-50); `PUT /config/reentrenamiento`; `config_store._validate_periodo_reentrenamiento` (98-108) | Periodicidad configurable — OK. Ventana horaria de bajo impacto: no existe. |
| RF-19 | **No implementado** | `docs/api/xai_y_reentrenamiento.md:100-117` confirma: "No hay `train.py`... No hay endpoint de reentrenamiento, ni scheduler" | No hay recolección de eventos acumulados ni disparador real. |
| RF-20 | **No implementado** | Mismo hallazgo que RF-19 | No hay proceso de reentrenamiento, por lo tanto no hay aislamiento que evaluar. |
| RF-21 | **No implementado** | Mismo hallazgo que RF-19 | No hay validación de métricas nuevo-vs-vigente. |
| RF-22 | **No implementado** | Consecuencia directa de RF-19-21 | Único artefacto persistido es la preferencia de periodicidad, que no ejecuta nada. |
| — | — | Entrenamiento real: `scripts/Fase4_forest.ipynb`, `scripts/Fase5_autoencoders.ipynb` | Manual, fuera de la API, consistente con CLAUDE.md. |

#### Módulo 6 · Alta de usuario nuevo y cold-start (Agente + API + Dashboard)

| ID | Estado | Evidencia | Comentario |
|---|---|---|---|
| RF-23 | **Implementado** | `agent/main.py` (202-203): `handle_signal(Signal(collectors.SESSION_STARTED, ...))` | Reporta desde el arranque, sin período de espera previo. |
| RF-24 | **Implementado** | `coverage.py` `determine_coverage()` (26-33) | Equivalente funcional a "período de aprendizaje" vía "cobertura". |
| RF-25 | **Parcial** | `hybrid_service.py` (118-128): mientras `coverage != completa`, el score usa solo IsoForest | Hay efecto indirecto pero no una política de umbrales distinta configurable. |
| RF-26 | **Parcial** | `CoverageBadge.tsx` (3-13) | Badge visual pero no indicador de progreso cuantitativo. |
| RF-27 | **Implementado** | `lstm_service.py` (38-48): transición a `"completa"` cuando `chunks_completed >= 1` | Automática, sin acción manual. |

### Tabla de Requerimientos No Funcionales

| ID | Estado | Evidencia | Comentario |
|---|---|---|---|
| RNF-01 (Rendimiento) | **No verificable por revisión estática** | — | Requiere benchmark real de latencia bajo carga. |
| RNF-02 (Rendimiento) | **Parcial** | `agent/config.py:41` `DEFAULT_POLL_INTERVAL_SEC`; `--poll-interval` CLI | Frecuencia configurable. "Sin consumo perceptible de CPU/memoria" no medido. |
| RNF-05 (Confiabilidad) | **Implementado** | Mismo mecanismo que RF-03 | Falla transitoria de red no interrumpe el loop de monitoreo. |
| RNF-06 (Confiabilidad) | **Implementado** | `agent/main.py:100,233-234` (`--revert`) → `Enforcer.revert()` | Procedimiento definido para restaurar la ACL. Manual, vía CLI local en el host. |
| RNF-07 (Escalabilidad) | **Implementado** | `redis_state.py:165-166`, `update_state()` (222-248) con WATCH/MULTI/EXEC y reintento ante `WatchError` | Estado y línea base independientes por usuario. **Actualización 2026-08-04**: verificado contra Redis real (Upstash) — ver `docs/api/dependencias_upstash_supabase.md` §0; el retry funciona pero `max_retries=5` mostró margen insuficiente bajo concurrencia alta real, hallazgo documentado ahí. |
| RNF-08 (Mantenibilidad) | **Implementado** | Mismo hallazgo que RF-16 | Umbrales, mapeo de acción y periodicidad editables sin reiniciar. |
| RNF-09 (Usabilidad) | **Implementado** | `RiskBadge.tsx` (5-24): color + ícono por nivel | Usado en `UsersListPage.tsx` y `UserScoreCard.tsx`. |
| RNF-10 (Disponibilidad) | **No implementado** | Consecuencia directa de RF-19/RF-20 | No aplica aislamiento porque no existe pipeline de reentrenamiento. |
| RNF-11 (Explicabilidad) | **Implementado** | `explainability.py` `explicar_features()` (35-52): z-score, hasta 3 features | Presente en API y dashboard. Texto por z-score, no gráfico tipo SHAP — cumple la letra del requerimiento. |
| RNF-12 (Portabilidad) | **Implementado** | `icacls`, `USERDOMAIN`; `DEMO_ROOT = Path("C:/PFI_DEMO")`; `install_agent_task.ps1` | Compatible con Windows. El requerimiento solo pide Windows, no multiplataforma. |

### Gaps para la defensa

El sistema cubre sólidamente el núcleo del flujo UEBA: captura de eventos, cálculo de score híbrido con decay y regla de piso, decisión de nivel/acción, ejecución local de mitigación con confirmación de vuelta, configuración runtime de umbrales y acciones con validación real, cold-start con clasificación de cobertura y transición automática, y explicabilidad por z-score visible en API y dashboard. Esa es la columna vertebral y está implementada de punta a punta en las tres capas.

Los gaps más relevantes para anticipar frente a un evaluador, en orden de peso: el módulo de reentrenamiento (RF-19 a RF-22, y por consecuencia RNF-10) no tiene ningún pipeline invocable desde la API — solo existe la persistencia de una preferencia de periodicidad que no dispara nada; el reentrenamiento real es manual vía notebooks, consistente con CLAUDE.md. El versionado de políticas (RF-17) tiene el código completo pero su verificación end-to-end quedó bloqueada por un problema de red del entorno de desarrollo (IPv6), no un gap de diseño. La dimensión "rol" mencionada en RF-12/RF-13 no existe en ningún punto del sistema. En cold-start, RF-25 no aplica una política distinta y configurable durante el período de aprendizaje; RF-26 muestra el estado de cobertura pero no un indicador de progreso cuantitativo.

Ningún gap encontrado corresponde a una discrepancia entre lo documentado en CLAUDE.md y el código: los recortes de alcance están documentados como decisiones deliberadas. El gap real más grande sigue siendo el módulo de reentrenamiento automático completo.

### Changelog

**2026-08-03** — Actualización tras el fix de `isLocalIP`/versionado de políticas:
- RF-01: `Parcial` → `Implementado`.
- RF-17: `No implementado` → `Parcial`.
- Resumen ejecutivo RF recalculado: Implementado 14→15, Parcial 8 (sin cambio neto), No implementado 5→4.

**2026-08-04** — Re-diagnóstico de RF-17 (ver `docs/api/dependencias_upstash_supabase.md` y sección 4 de este documento):
- Estado RF-17 se mantiene **Parcial** (sin cambio), pero la causa raíz documentada arriba ("`SUPABASE_DB_URL` sin completar") era imprecisa: era un bug de clave duplicada en `.env` (ya corregido, ver sección 5) combinado con falta de ruta IPv6 en la red de desarrollo. Verificado con conexión real, no por lectura de código.
- No se tocó código de negocio ni el contrato del evento. `.env` (gitignoreado) fue el único archivo de configuración modificado.

## 4. Cierre de sesión — contradicción SUPABASE_DB_URL, dependencias, docs de arquitectura, docker-compose (2026-08-04)

Sesión de investigación y documentación pura. Cero cambios a código funcional de `agent/`, `api/app/`, `frontend/src/`. Único archivo de configuración modificado: `.env` (raíz, gitignoreado).

### Contradicción SUPABASE_DB_URL — resuelta

Dos docs del 2026-08-03 se contradecían sobre si `SUPABASE_DB_URL` era un placeholder o un valor real. Causa raíz encontrada: `.env` tenía la clave **duplicada** — valor real en la línea 5, placeholder en la línea 18 (bloque de comentario "Direct Connect" más abajo). `python-dotenv` resuelve claves repetidas "última gana", así que el código siempre leía el placeholder aunque el valor real estuviera ahí mismo, más arriba en el archivo.

**Corregido**: se comentó la línea 18 duplicada, `.env` ahora tiene un único `SUPABASE_DB_URL`.

**Con el valor real ya activo, se probó la conexión real** instanciando `history_store.get_engine()` + `SELECT 1`. Resultado: el DNS resuelve correctamente a un host real (`db.kfpmfvrfggaqeeiyujnt.supabase.co`), pero el `connect()` **timeoutea**. Diagnóstico: el endpoint de conexión directa de Supabase es **IPv6-only**, y esta red de desarrollo no tiene ruta IPv6 saliente funcional.

**Conclusión**: bloqueo real de red/entorno de desarrollo, no un `.env` mal completado, no un proyecto pausado, no credenciales rotadas. RF-17 se mantiene en estado **Parcial**. Fix estándar documentado pero no aplicado (requiere decisión del autor): usar el Session/Transaction Pooler de Supabase (IPv4) en vez de la conexión directa. No se pudo verificar si las tablas `historial_scores`/`historial_politicas` ya existen en la base real. Detalle completo en `docs/api/dependencias_upstash_supabase.md`.

### Docs actualizados esta sesión

**Nuevo**: `docs/api/dependencias_upstash_supabase.md` — estado real de Redis y Postgres.

**Actualizados quirúrgicamente**: `docs/agente/arquitectura_agent.md` (fila `confirmar-accion`), `docs/api/arquitectura_api.md` (conteo de endpoints, `last_accion_id`), `docs/frontend/arquitectura_frontend.md` (rutas `/alertas`/`/auditoria`, columna "Acción"), auditoría de requerimientos (RF-17), auditoría de `.env` (corrección del duplicado, ver sección 2 de este documento).

### Docker-compose — corrida real, no solo lectura de código

Se levantó Docker Desktop y se corrió `docker compose -f docker_config/docker-compose.yml up --build` real, de punta a punta. Resultado, confirmado con logs y `docker compose ps -a`, coincide exactamente con lo que docs previos ya predecían por lectura de código:

| Servicio | Resultado |
|---|---|
| `redis` | Arranca y responde (`PING` → `PONG`). |
| `frontend` | Arranca y sirve HTTP 200 en `:5173`. |
| `api` | **Exit code 1.** `ModuleNotFoundError: No module named '_audit_common'`. |
| `ml_core` | Exit code 0 (no crashea, pero no hace nada útil): falta `/data/processed/auth.csv`. |

Stack bajado (`docker compose down`) al terminar la verificación — no se dejó nada corriendo.

**Veredicto: compose roto, no usar sin arreglarlo primero — solo `redis` y `frontend` levantan; `api` no arranca en contenedor.** No se intentó arreglar (fuera de alcance).

### Qué no se tocó

Ningún archivo de `agent/`, `api/app/`, `frontend/src/`. Ningún parámetro de negocio. No se aplicó ninguna migración SQL contra Supabase real. No se cambió el connection string a un pooler de Supabase.

## 5. Corrección de la auditoría de `.env` — 2026-08-04

El punto 2 de este documento (auditoría original) era incompleto: `.env` (raíz) tenía la clave `SUPABASE_DB_URL` definida **dos veces** — el valor real, y un placeholder (`db.PROJECT_REF.supabase.co`) sin completar más abajo, en un bloque separado sobre "Supabase Direct Connect". La auditoría original solo inspeccionó/citó la primera aparición y concluyó "sin duplicados pendientes" — no era cierto.

Impacto real: `python-dotenv` resuelve claves repetidas con "última gana", así que el código (`history_store.py`) siempre leía el placeholder, nunca el valor real — esto es lo que generó la contradicción con la auditoría de requerimientos (que sí detectó el placeholder en producción/runtime, vía `psycopg2.OperationalError`, pero lo atribuyó a "SUPABASE_DB_URL sin completar" sin encontrar la causa exacta). Corregido en esta fecha: se comentó la línea 18 duplicada. Detalle completo, incluida la verificación de conexión real posterior, en `docs/api/dependencias_upstash_supabase.md` y sección 4 de este documento.

## 6. Hallazgos de hardcodeo tipo isLocalIP — barrido rápido (2026-08-03)

Alcance: barrido rápido, **no exhaustivo**, sobre `agent/`, `api/app/scoring/` y `frontend/src/`, buscando valores hardcodeados sospechosos que se hagan pasar por datos reales — la misma clase de defecto que tenía `isLocalIP` antes de su fix (ver `docs/agente/hallazgos_agente_1.md` §2). Ningún ítem de esta lista fue corregido — es un insumo para que el autor decida qué vale la pena tocar.

Resultado general: cero marcadores `TODO`/`FIXME`/`HACK`/`XXX` en los tres árboles.

**1. `resolve_country`/`country_provider`** — función gemela de `isLocalIP`, no auditada por el fix. `agent/collectors.py:419,433`. Comparte el mismo patrón de override-file y la misma estructura que `resolve_is_local_ip`/`is_local_ip_provider` — vale re-auditar si tiene la misma clase de defecto potencial.

**2. `fake_redis_activo`** — seam de test intencional, pero riesgo de quedar activo sin querer. `api/app/scoring/redis_state.py:85,88`; usado en `main.py:24,35-36` y `routes.py:31,277`. No es hardcodeo silencioso — gateado por env var y logueado con warning. Se listó porque en ese momento todos los ensayos habían corrido con `SCORING_FAKE_REDIS=1` — el camino con Redis real estaba sub-testeado. **Actualización 2026-08-04**: ya no está sub-testeado, ver `docs/api/dependencias_upstash_supabase.md`.

**3. Defaults de configuración vía `os.getenv(..., default)`** — `agent/config.py:20` (`DEFAULT_API_URL`), `api/app/scoring/main.py:78` (`SCORING_CORS_ORIGINS`), `redis_state.py:19` (`REDIS_URL`). Ninguno es hardcodeo ciego — los tres son defaults overrideables. Prioridad baja.

**4. Campo `isLocalIP` en el contrato** — gap estructural ya conocido, no nuevo. `EventoIn` sigue aceptando `role`/`isLocalIP` sin que ningún módulo de `api/app/scoring/` los lea. No es un hardcodeo, es un campo del contrato sin consumidor.

**5. `frontend/src/lib/auditLog.ts`** — verificado, sin hallazgos nuevos. `recordAuditEntry` llama `postAuditoria()` (API real), best-effort con `.catch`, sin fallback a `sessionStorage`.

**Fuera de alcance de este barrido**: `legacy/app/` (código muerto confirmado, no auditado). Se detectó de paso un `TODO` con stub en `legacy/app/routes/ingestion.py` — mencionado solo como nota, no accionable.
