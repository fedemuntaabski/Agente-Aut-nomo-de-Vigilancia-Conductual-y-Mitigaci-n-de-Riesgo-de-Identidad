# Auditoría de cobertura de Requerimientos Funcionales y No Funcionales — PFI

Fecha: 2026-08-03
Metodología: revisión estática de código real en `agent/` (PEP), `api/` (PDP) y `frontend/` (dashboard). No se ejecutó ni modificó nada del sistema. Evidencia citada como archivo:línea/función; donde no se encontró evidencia se indica explícitamente qué se buscó.

## 1. Resumen ejecutivo

**RF (27 requerimientos)**: Implementado 15 · Parcial 8 · No implementado 4 · No verificable 0

**RNF (10 requerimientos, excluidos RNF-03 y RNF-04)**: Implementado 7 · Parcial 1 · No implementado 1 · No verificable 1

> RNF-03, RNF-04 y cualquier aspecto de autenticación/login/gating de acceso quedaron fuera de alcance de esta auditoría a pedido explícito del autor. No fueron evaluados.

Desglose por módulo (RF):

| Módulo | Implementado | Parcial | No implementado |
|---|---|---|---|
| 1. Captura/envío (Agente) | 2 (RF-01, RF-03) | 1 (RF-02) | 0 |
| 2. Score dinámico (API) | 6 (RF-04–08... RF-09 aparte) | 1 (RF-09) | 0 |
| 3. Mitigación (Agente) | 2 (RF-10, RF-11) | 0 | 0 |
| 4. Umbrales/políticas (Dashboard+API) | 3 (RF-14–16) | 3 (RF-12, RF-13, RF-17) | 0 |
| 5. Reentrenamiento (API+Dashboard) | 0 | 1 (RF-18) | 4 (RF-19–22) |
| 6. Cold-start (Agente+API+Dashboard) | 3 (RF-23, RF-24, RF-27) | 2 (RF-25, RF-26) | 0 |

## 2. Tabla de Requerimientos Funcionales

### Módulo 1 · Recolección y envío de eventos (Agente)

| ID | Estado | Evidencia | Comentario |
|---|---|---|---|
| RF-01 | **Implementado** | `agent/collectors.py` `FileSystemCollector.poll()` (143-172), `ProcessCollector.poll()` (207-218), `AppAccessCollector.poll()` (264-275), `NetworkCollector` (299-350), `EventFactory.build()` (367-378); `detect_real_is_local_ip()` (464), `resolve_is_local_ip()` (488), `is_local_ip_provider()` (507); `docs/general/fix_isLocalIP_y_versionado_politicas_20260803.md` | Captura procesos/filesystem/apps/red con hora (`time_provider`, UTC) — OK. `isLocalIP` ya **no** es literal fijo: se calcula por detección real de rangos RFC1918 (`psutil.net_if_addrs()`), con override de demo opcional (`islocalip_override.txt`, mismo patrón que `resolve_country`). Verificado end-to-end (60 eventos `True` / 72 eventos `False` en una corrida con activación de VPN a mitad de ciclo). Nota: el campo sigue sin consumidor en `api/app/scoring/` — eso ya era así antes del fix y es una decisión de diseño documentada, no una regresión ni parte de este gap. |
| RF-02 | **Parcial** | `agent/api_client.py` `ScoringClient.post_event()` (36-40); `agent/main.py` `handle_signal()` (154-177), docstring línea 20 declara explícitamente fuera de alcance "cola persistente, reintentos con backoff" | Envío evento-por-evento sin cola local — confirmado, cumple "sin acumular". "Canal seguro": HTTP simple vía `requests.Session` + header `X-API-Key`, sin TLS forzado en código (depende de cómo se despliegue `api_url`). "Baja latencia": no hay medición ni garantía en código. |
| RF-03 | **Implementado** | `agent/main.py` `handle_signal()` (158-162): `except requests.RequestException as exc: logger.error(...); return` | Fallo de red solo se loguea, se descarta el evento (sin reintento), el loop principal en `run()` continúa normalmente. |

### Módulo 2 · Cálculo de score dinámico (API/PDP)

| ID | Estado | Evidencia | Comentario |
|---|---|---|---|
| RF-04 | **Implementado** | `api/app/scoring/redis_state.py` `update_state()` (222-248): `pipe.get(key)` sobre `scoring:{uid}` con WATCH/MULTI/EXEC antes de mutar | Recupera estado/línea base antes de calcular. Postgres nunca se relee para esto (`history_store.py:2-5`). |
| RF-05 | **Implementado** | `api/app/scoring/hybrid_service.py` `process_event()` (120-128); `isoforest_service.py` `score_isoforest()` (76-89); `lstm_service.py` `compute_lstm_user_risk()` (69-79) | Score híbrido real: IsolationForest + LSTM autoencoder combinados por `combine_weighted_average` (`scripts/_score_common.py:41-42`). |
| RF-06 | **Implementado** | `scripts/_score_common.py` `apply_temporal_decay()` (55-75); invocado desde `hybrid_service.py` `_fold_in_closed_day()` (46-54) y en `process_event()` (132-134) | Decay exponencial con `vida_media_dias` del config fijo. |
| RF-07 | **Implementado** | `hybrid_service.py` (137-141): `assign_nivel_con_piso(...)`; lógica en `scripts/_score_common.py` (78-101) | Compara score vs umbrales configurados; aplica `regla_piso` (nivel no baja de `nivel_minimo` si algún modelo marca anomalía independiente). |
| RF-08 | **Implementado** | `hybrid_service.py` (142-143, 151-160): `accion_id = get_acciones()[nivel_sugerido]`; schema `api/app/scoring/schemas.py` `EventoScoreOut` (27-34); endpoint `POST /eventos` (`routes.py:49-53`) | Respuesta incluye `nivel_sugerido`/`accion_id`/`accion_sugerida` en cada evaluación. |
| RF-09 | **Parcial** | `redis_state.save_state`/`update_state` (214-248) escribe `scoring:{uid}` con último estado; `history_store.py` `write_closed_day()` (41-76) inserta en `historial_scores` (Postgres) solo al cerrar día calendario | Se persiste el **estado más reciente** por usuario (Redis) y el **agregado diario** (Postgres) — no un log evento-por-evento con su score individual. Es decisión de diseño documentada en CLAUDE.md ("Redis sin persistir eventos crudos, solo estado agregado"), no un bug, pero el requerimiento tal como está escrito ("cada evento evaluado") no se cumple literalmente. |

### Módulo 3 · Ejecución de mitigación (Agente)

| ID | Estado | Evidencia | Comentario |
|---|---|---|---|
| RF-10 | **Implementado** | `agent/enforcement.py` `Enforcer._terminate_marked_processes()` (195-229), `_deny_path()` (231-255) vía `icacls`, dispatcher `_apply_accion()` (105-134) | Ejecución 100% local (subprocess `icacls`, `psutil`), sin paso de reautenticación del usuario, sin dependencia de sistema externo en el momento de ejecutar (solo depende del veredicto ya recibido de la API). |
| RF-11 | **Implementado** | `agent/api_client.py` `confirmar_accion()` (48-57) → `POST /usuarios/{uid}/confirmar-accion`; disparo en `agent/main.py` `_confirmar_accion()` (143-151), `_estado_confirmacion()` (136-140) | Reporta `"ejecutado"`/`"fallido"` según si `actions` quedó vacía. Limitación documentada en el propio código: no distingue "ya estaba aplicado" de fallo real. |

### Módulo 4 · Configuración de umbrales y políticas (Dashboard + API)

| ID | Estado | Evidencia | Comentario |
|---|---|---|---|
| RF-12 | **Parcial** | `frontend/src/pages/UsersListPage.tsx` (59-100); polling `frontend/src/hooks/useUsersList.ts:9` + `queryConfig.ts:1` (`POLL_INTERVAL_MS = 7000`); filtro por nivel (`UsersListPage.tsx:20,23,45-56`) | Listado en tiempo real (poll 7s) — OK. Filtro **solo por nivel de riesgo**; no existe campo rol/departamento/criticidad en `UsuarioResumenSchema` (`types/schemas.ts:21-28`) ni en `api/usuarios.ts` (solo acepta `limit/offset`). |
| RF-13 | **Parcial** | `frontend/src/components/ThresholdsForm.tsx`, `ThresholdRangeEditor.tsx`, `AccionesForm.tsx`, montados en `ThresholdsConfigPage.tsx` | Permite editar umbrales y mapeo nivel→acción. No existe el concepto "rol" en ninguna política del sistema — es score→acción, no score+rol→acción como pide el requerimiento. |
| RF-14 | **Implementado** | `frontend/src/api/umbrales.ts:9-11` (`PUT /config/umbrales`), `acciones.ts:9-11` (`PUT /config/acciones`) | Endpoints dedicados de configuración, consumidos por el dashboard. |
| RF-15 | **Implementado** | `api/app/scoring/config_store.py` `_validate_umbrales()` (44-58), `_validate_acciones()` (81-88) | Valida 4 niveles exactos, "bajo" desde 0.0, sin huecos/solapes, "critico" hasta ≥100.0; acciones dentro de `ACCIONES_VALIDAS`. Error → HTTP 400. |
| RF-16 | **Implementado** | `config_store.py` `get_umbrales`/`get_acciones` (33-36, 71-73) leídos de Redis en cada invocación; `hybrid_service.py` llama `get_umbrales(artifacts)`/`get_acciones()` en cada evento (137, 143) | Sin caché en memoria al boot para estos parámetros — se aplica sin reiniciar. (Nota: `w_iso`/`vida_media_dias`/`regla_piso` sí requieren reinicio, pero esos son parámetros fijos de negocio, no "política" en el sentido de este RF.) |
| RF-17 | **Parcial** | Migración `002_create_historial_politicas.sql`; `history_store.write_audit_entry`/`list_audit_entries`; endpoints `POST/GET /config/auditoria`; frontend `frontend/src/lib/auditLog.ts`/`AuditoriaPage.tsx` migrado de `sessionStorage` a la API; `docs/general/fix_isLocalIP_y_versionado_politicas_20260803.md` (Parte 2); `docs/api/dependencias_upstash_supabase.md` (verificación 2026-08-04) | Código completo: versionado persistido vía Postgres reemplazó el diff efímero en `sessionStorage`. Verificación end-to-end sigue **bloqueada**, causa real re-diagnosticada el 2026-08-04: `.env` tenía `SUPABASE_DB_URL` duplicada (valor real en una línea, placeholder en otra más abajo) y `python-dotenv` resolvía la duplicada como valor final — ese bug de `.env` ya está corregido. Con el valor real activo, la conexión a `db.kfpmfvrfggaqeeiyujnt.supabase.co:5432` resuelve DNS correctamente (host real, proyecto Supabase activo) pero el connect **timeoutea**: el endpoint de conexión directa de Supabase es IPv6-only y esta red de desarrollo no tiene ruta IPv6 saliente (confirmado también contra `2606:4700:4700::1111`; Windows solo expone IPv6 link-local en los adaptadores reales). Es un bloqueo de red del entorno de desarrollo, no un `.env` mal completado ni un proyecto pausado/credenciales rotadas. Fix estándar (no aplicado, requiere decisión): usar el Session/Transaction Pooler de Supabase (IPv4, `aws-0-<region>.pooler.supabase.com`) en vez de la conexión directa. La API sigue degradando de forma controlada (`POST /config/auditoria` → 200 best-effort, error de Postgres logueado y tragado; `GET /config/auditoria` → 200 `{"items":[],"postgres_ok":false}`), pero el round-trip real de escritura/lectura contra Postgres sigue sin confirmarse. |

### Módulo 5 · Reentrenamiento periódico del modelo (API + Dashboard)

| ID | Estado | Evidencia | Comentario |
|---|---|---|---|
| RF-18 | **Parcial** | `frontend/src/components/RetrainingPeriodForm.tsx` (39-50); `PUT /config/reentrenamiento` (`api/reentrenamiento.ts:9-11`); `config_store._validate_periodo_reentrenamiento` (98-108) | Periodicidad configurable (`periodo_dias`, 1-365) — OK. Ventana horaria de bajo impacto: no existe ningún campo ni UI (buscado "ventana"/"window"/"schedule"/"cron" en `frontend/src` sin resultado real). |
| RF-19 | **No implementado** | `docs/api/xai_y_reentrenamiento.md:100-117` confirma explícitamente: "No hay `train.py`, ni flag `--train`... No hay endpoint de reentrenamiento, ni scheduler, ni background task... porque no existe pipeline que invocar" | No hay recolección de eventos acumulados ni disparador (automático o manual) real. |
| RF-20 | **No implementado** | Mismo hallazgo que RF-19 | No hay proceso de reentrenamiento, por lo tanto no hay aislamiento que evaluar. |
| RF-21 | **No implementado** | Mismo hallazgo que RF-19 | No hay validación de métricas nuevo-vs-vigente porque no hay pipeline que produzca un modelo nuevo desde la API. |
| RF-22 | **No implementado** | Buscado en `api/`: tabla/endpoint de log de reentrenamiento ("eventos usados", "variación de métricas") — sin resultado, consecuencia directa de RF-19-21 | Único artefacto persistido es la preferencia de periodicidad (`PUT/GET /config/reentrenamiento`), que no ejecuta nada — documentado explícitamente en `schemas.py:100-103` campo `nota` y docstring de `config_store.py:10-15`. |
| — | — | Entrenamiento real: `scripts/Fase4_forest.ipynb`, `scripts/Fase5_autoencoders.ipynb` | Manual, fuera de la API, consistente con CLAUDE.md ("Todo reentrenamiento es manual"). |

### Módulo 6 · Alta de usuario nuevo y cold-start (Agente + API + Dashboard)

| ID | Estado | Evidencia | Comentario |
|---|---|---|---|
| RF-23 | **Implementado** | `agent/main.py` (202-203): `handle_signal(Signal(collectors.SESSION_STARTED, ...))` enviado antes del loop de sondeo | Reporta desde el arranque, sin período de espera previo; colectores inicializan snapshots desde su `__init__`. |
| RF-24 | **Implementado** | `api/app/scoring/coverage.py` `determine_coverage()` (26-33): `"sin_score"` / `"parcial"` / `"completa"` según `total_events`/`lstm_chunks_completed` | Equivalente funcional a "período de aprendizaje" — el código no usa ese término literal, usa "cobertura", pero la semántica (línea base insuficiente) se cumple. |
| RF-25 | **Parcial** | `hybrid_service.py` (118-128): mientras `coverage != COBERTURA_COMPLETA`, el score usa solo IsoForest (`risk_score_hibrido_dia = iso_result.risk_score_iso`), sin LSTM | Hay un efecto indirecto (menos señal, solo IsoForest) pero **no** hay una política de umbrales distinta ni "más permisiva" explícita — `assign_nivel_con_piso` (líneas 137-141) aplica los mismos `umbrales`/`regla_piso` sin distinguir cobertura, y no es configurable de forma independiente. |
| RF-26 | **Parcial** | `frontend/src/components/CoverageBadge.tsx` (3-13): badge `completa`/`parcial`/`sin_score` | Hay vista diferenciada visual (badge de cobertura) pero no un indicador de progreso cuantitativo (ej. "32/50 eventos" hacia completar el chunk LSTM). Buscado "cold-start"/"aprendizaje"/"onboarding"/"progreso" en `frontend/src` sin resultado adicional. |
| RF-27 | **Implementado** | `lstm_service.py` (38-48): transición a `"completa"` cuando `chunks_completed >= 1` (50 eventos) | Automática, sin acción manual. |

## 3. Tabla de Requerimientos No Funcionales

| ID | Estado | Evidencia | Comentario |
|---|---|---|---|
| RNF-01 (Rendimiento) | **No verificable por revisión estática** | — | Requiere benchmark real de latencia del cálculo de score bajo carga; no derivable de lectura de código. |
| RNF-02 (Rendimiento) | **Parcial** | `agent/config.py:41` `DEFAULT_POLL_INTERVAL_SEC = 1.0`; `--poll-interval` CLI (`agent/main.py:93-94`); `time.sleep(cfg.poll_interval_sec)` (`main.py:209`) | Frecuencia configurable — confirmado. "Sin consumo perceptible de CPU/memoria" no está medido en código (no hay `cpu_percent`/`memory_info` ni tests de carga) — esa mitad es no verificable por revisión estática. |
| RNF-05 (Confiabilidad) | **Implementado** | Mismo mecanismo que RF-03 (`agent/main.py` `handle_signal()` 158-162) | Falla transitoria de red no interrumpe el loop de monitoreo. |
| RNF-06 (Confiabilidad) | **Implementado** | `agent/main.py:100,233-234` (`--revert`) → `Enforcer.revert()` (`agent/enforcement.py:151-171`, `icacls /remove:d`) | Procedimiento definido para restaurar la ACL, no deja el equipo restringido de forma permanente. Es manual, vía CLI local en el host (no vía dashboard/API) — consistente con la arquitectura PEP/PDP: la API nunca ejecuta acciones sobre el host. |
| RNF-07 (Escalabilidad) | **Implementado** | `redis_state.py:165-166` `_redis_key(uid) -> f"scoring:{uid}"`; `update_state()` (222-248) con WATCH/MULTI/EXEC y reintento ante `WatchError` | Estado y línea base independientes por usuario, keys scopeadas por uid, soporta concurrencia. |
| RNF-08 (Mantenibilidad) | **Implementado** | Mismo hallazgo que RF-16 | Umbrales, mapeo de acción y periodicidad de reentrenamiento editables desde el dashboard sin reiniciar/redesplegar. |
| RNF-09 (Usabilidad) | **Implementado** | `frontend/src/components/RiskBadge.tsx` (5-24): color + ícono lucide-react por nivel (`ShieldCheck`/`ShieldAlert`/`AlertTriangle`/`AlertOctagon`) | Usado en `UsersListPage.tsx` y `UserScoreCard.tsx`. |
| RNF-10 (Disponibilidad) | **No implementado** | Consecuencia directa de RF-19/RF-20 | No aplica aislamiento de proceso porque no existe pipeline de reentrenamiento que ejecutar. |
| RNF-11 (Explicabilidad) | **Implementado** | `api/app/scoring/explainability.py` `explicar_features()` (35-52): z-score sobre `scaler_isoforest`, hasta 3 features con `abs(z) >= 1.0`; expuesto en `EventoScoreOut.explicacion`; renderizado en `frontend/src/components/UserScoreCard.tsx` (14-21, 46-50) | Justificación legible (no solo el número), presente en API y dashboard. Es texto por z-score, no un gráfico de contribución tipo SHAP — cumple la letra del requerimiento (factores que motivaron la decisión). |
| RNF-12 (Portabilidad) | **Implementado** | `agent/enforcement.py` uso de `icacls`, `USERDOMAIN` (80-83); `agent/config.py:15` `DEMO_ROOT = Path("C:/PFI_DEMO")`; `scripts/install_agent_task.ps1` (`schtasks`) | Compatible con Windows — confirmado. (El requerimiento solo pide compatibilidad Windows, no multiplataforma; no se evalúa aquí si además corre en otros SO, que está fuera de alcance del PFI.) |

## 4. Gaps para la defensa

El sistema cubre sólidamente el núcleo del flujo UEBA: captura de eventos, cálculo de score híbrido con decay y regla de piso, decisión de nivel/acción, ejecución local de mitigación con confirmación de vuelta, configuración runtime de umbrales y acciones con validación real, cold-start con clasificación de cobertura y transición automática, y explicabilidad por z-score visible en API y dashboard. Esa es la columna vertebral y está implementada de punta a punta en las tres capas.

Los gaps más relevantes para anticipar frente a un evaluador son, en orden de peso: el módulo de reentrenamiento (RF-19 a RF-22, y por consecuencia RNF-10) no tiene ningún pipeline invocable desde la API — solo existe la persistencia de una preferencia de periodicidad que no dispara nada; el reentrenamiento real es manual vía notebooks fuera del sistema en producción, lo cual es consistente con lo que ya documenta CLAUDE.md ("todo reentrenamiento es manual") pero deja ese módulo completo sin cobertura funcional real más allá de la configuración. El versionado de políticas (RF-17) tiene el código completo (persistencia en Postgres, endpoints, frontend conectado) pero su verificación end-to-end quedó bloqueada por un `SUPABASE_DB_URL` sin completar — no es un gap de diseño, es una verificación pendiente (ver `docs/general/fix_isLocalIP_y_versionado_politicas_20260803.md`, Parte 2). La dimensión "rol" mencionada en RF-12 y RF-13 no existe en ningún punto del sistema: el filtrado y las políticas son exclusivamente por nivel de riesgo, no hay rol/departamento/criticidad como atributo de usuario. En cold-start, RF-25 no aplica una política distinta y configurable durante el período de aprendizaje — solo cambia qué modelo contribuye al score (se pierde el LSTM), pero los umbrales de decisión son los mismos; y RF-26 muestra el estado de cobertura pero no un indicador de progreso cuantitativo. RF-01 (`isLocalIP` hardcodeado) fue resuelto el 2026-08-03 — ver changelog al pie.

Ningún gap encontrado corresponde a una discrepancia entre lo documentado en CLAUDE.md y el código: los recortes de alcance (reentrenamiento manual, Redis sin eventos crudos, agente Windows-only) están documentados como decisiones deliberadas. El gap real más grande frente a la lista de requerimientos sigue siendo el módulo de reentrenamiento automático completo — no tiene código parcial que sugiera desarrollo interrumpido, simplemente no fue construido. El versionado de políticas y la dimensión de rol en la configuración son gaps menores: el primero ya tiene código completo pendiente solo de verificación, el segundo no fue construido.

## Changelog

**2026-08-03** — Actualización tras `docs/general/fix_isLocalIP_y_versionado_politicas_20260803.md`:
- RF-01: `Parcial` → `Implementado`. `isLocalIP` dejó de ser literal fijo, ahora se calcula por detección real de red + override de demo, verificado end-to-end.
- RF-17: `No implementado` → `Parcial`. Código de versionado de políticas quedó completo (migración, endpoints, frontend), pero la verificación end-to-end contra Postgres real quedó bloqueada por `SUPABASE_DB_URL` sin completar — no es un gap de diseño.
- Resumen ejecutivo RF recalculado: Implementado 14→15, Parcial 8 (sin cambio neto: sale RF-01, entra RF-17), No implementado 5→4.
- Tabla de desglose por módulo (Módulo 1 y Módulo 4) actualizada para reflejar los dos cambios de estado; se eliminó la nota al pie sobre doble conteo de RF-17 (ya no aplica).
- Sección "Gaps para la defensa" reescrita para no describir como pendientes dos brechas ya resueltas o reclasificadas.

**2026-08-04** — Re-diagnóstico de RF-17 (ver `docs/api/dependencias_upstash_supabase.md` y `docs/general/cierre_sesion_docs_20260804.md`):
- Estado RF-17 se mantiene **Parcial** (sin cambio), pero la causa raíz documentada arriba ("`SUPABASE_DB_URL` sin completar") era imprecisa: era un bug de clave duplicada en `.env` (ya corregido) combinado con falta de ruta IPv6 en la red de desarrollo hacia el endpoint de conexión directa de Supabase (IPv6-only). Verificado con conexión real, no por lectura de código.
- No se tocó código de negocio ni el contrato del evento. `.env` (gitignoreado) fue el único archivo de configuración modificado.
