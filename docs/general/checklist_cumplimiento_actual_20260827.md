# Checklist de cumplimiento — re-verificación completa, 2026-08-27

> Auditoría de solo lectura. Rama `analysis/checklist-cumplimiento-actual`, creada desde
> `fix/entorno-python` HEAD `b041662` — ese es el commit auditado. Ningún archivo de código fue
> tocado; ninguna consulta muta Redis/Postgres. Cada cita fue releída contra el archivo real en
> disco en esta sesión (no copiada sin confirmar de auditorías previas).
>
> Fuentes: `docs/general/requerimientos_funcionales_50porciento.md` (texto RF/RNF/HU/CU, fuente de
> verdad), `docs/general/checklist_cumplimiento_50.md` (auditoría 2026-08-09/12, solo CU-01/CU-02),
> `docs/general/diagnostico_estado_real_20260825.md` (auditoría completa 27 RF, hace 2 días).
>
> **Aclaración de alcance del working tree auditado**: existen ramas sin mergear a `b041662` con
> trabajo relevante a esta checklist — `feature/piso-ancla-y-xai` (fix `ANCLA_PISO_MINIMO`, toca
> `hybrid_service.py`/`routes.py`/`schemas.py`) y las ramas de análisis derivadas
> `analysis/gap-5a-dia-intermedio` y `analysis/rms-personal-risk`. Ninguna de las tres está incluida
> en el código auditado abajo — se documentan aparte en la sección "Trabajo no mergeado relevante".
> No cuentan como Implementado.

## CU-01 — Detección de desviación conductual y aislamiento automático (RF-01 a RF-11)

| ID | Estado | Evidencia archivo:línea | Nota |
|---|---|---|---|
| RF-01 | Implementado | `agent/collectors.py:410-421` `EventFactory.build()`; `:503-524` `detect_real_is_local_ip()` | Evento manda `{"file"/"process": nombre}`, no ruta completa. Heurística RFC1918 para "red corporativa". |
| RF-02 | **Parcial** | `agent/config.py:48` `DEFAULT_API_URL="http://localhost:8001"` (HTTP plano); `agent/api_client.py:32-33` (`X-API-Key` opcional, fail-open) | **Gap:** sin TLS entre agente y API — decisión de alcance ya documentada en `CLAUDE.md`, no un hallazgo nuevo. Cerrarlo requiere mTLS o TLS+API-key obligatoria, fuera de la filosofía actual de "no sobre-invertir sin decisión consciente". |
| RF-03 | Implementado | `agent/main.py:168-172` (`except requests.RequestException`); loop `run()` `:225-235` | Evento fallido se descarta sin reintento; el sondeo continúa. |
| RF-04 | Implementado | `redis_state.py:394-429` `update_state()` (WATCH/MULTI/EXEC, `max_retries=20`); `UserScoringState` ahora incluye `personal_baseline` (`redis_state.py:168-197`) | El merge de `personal_baseline` amplía lo que se recupera por evento (16 medias Welford además de iso_day/lstm/hybrid_anchor), sin cambiar el veredicto. |
| RF-05 | Implementado | `hybrid_service.py:139-344` `process_event()`; `isoforest_service.py:76-89`; combinación en `hybrid_service.py:265-269` vía `combine_weighted_average()` | Sin cambios en la mecánica de combinación IsoForest+LSTM. |
| RF-06 | Implementado | `scripts/_score_common.py:55-75` `apply_temporal_decay()`, invocado desde `hybrid_service.py:94-102` `_fold_in_closed_day()` | El decaimiento opera solo sobre el cierre de día; no se confunde con `check_and_rotate_anchor` (drift), que es un mecanismo distinto. |
| RF-07 | Implementado | `hybrid_service.py:283-286` `assign_nivel_con_piso()`; `scripts/_score_common.py:85-101` | El score de entrada ahora pasa por `blend_con_personal()` (`hybrid_service.py:241,266`) antes de llegar acá, pero la función de piso/umbral en sí es idéntica. |
| RF-08 | Implementado, con excepción cold-start | `hybrid_service.py:288-293` (ablanda `accion_id` a `"alertar"` si `total_events<20` y evento fuera de `EVENTOS_RECURSO_SENSIBLE`); catálogo `config_store.py:87-94` | Sin cambio de comportamiento; ver también RF-25 (misma excepción, óptica CU-04). |
| RF-09 | Implementado | `redis_state.py:341-361` `push_recent_event()` (LPUSH+LTRIM); `history_store.py:370-391` `write_evento_crudo()` (mirror incondicional en Postgres) | Sin cambios. |
| RF-10 | Implementado | `agent/enforcement.py:123-156` `Enforcer.apply()`/`_apply_accion()`; `agent/main.py:188` | Ejecución local, sin re-auth, sin dependencia externa. |
| RF-11 | Implementado | `agent/api_client.py:79-87` `confirmar_accion()`; `agent/main.py:153-161` | Sigue sin distinguir idempotencia de fallo real — limitación documentada en el propio código. |

## CU-02 — Ajuste de umbrales y políticas desde el dashboard (RF-12 a RF-17)

| ID | Estado | Evidencia archivo:línea | Nota |
|---|---|---|---|
| RF-12 | Implementado | `frontend/src/pages/UsersListPage.tsx:29-127` (listado + filtro por `nivel_sugerido`) | Sin dimensión "rol" — fuera de alcance por el propio documento fuente. |
| RF-13 | **Parcial** | `frontend/src/components/AccionesForm.tsx:52-68` (select fijo por cada uno de los 4 niveles, sin alta de regla); `frontend/src/types/schemas.ts:83-112`; backend `config_store.py:65-94` `_validate_umbrales()`/`_validate_acciones()` (ambas exigen exactamente `{"bajo","medio","alto","critico"}`) | **Gap:** conjunto de reglas cerrado en 4 niveles fijos, tanto en frontend como en backend (`ValueError` si el set de keys no coincide exacto). Cerrarlo requiere rediseñar el esquema de política (lista de reglas arbitraria en vez de dict de 4 keys fijas) en `config_store.py`, `schemas.ts` y los forms — cambio de esquema, no solo de UI. |
| RF-14 | Implementado | `frontend/src/api/umbrales.ts:5-11` → `PUT /config/umbrales`; `routes.py:271-278` (`require_admin_key`) | Sin cambios. |
| RF-15 | Implementado | `config_store.py:65-83` `_validate_umbrales()`; `:117-124` `_validate_acciones()` | Líneas corridas vs. checklist previo por crecimiento del archivo, misma lógica. |
| RF-16 | Implementado | `config_store.py:54-57` `get_umbrales()`, `:108-109` `get_acciones()` — leen Redis en cada invocación, sin caché | Sin cambios. |
| RF-17 | Implementado | `AuditoriaPage.tsx:58-97`; `useUmbrales.ts:12-19` `recordAuditEntry()`; `history_store.py:148-197` | El `POST /config/auditoria` sigue dependiendo de que el frontend lo dispare tras cada guardado — no es atómico del lado API, matiz ya conocido. |

## CU-03 — Reentrenamiento periódico del modelo (RF-18 a RF-22)

| ID | Estado | Evidencia archivo:línea | Nota |
|---|---|---|---|
| RF-18 | Implementado | `schemas.py:163-179` `ReentrenamientoConfig.ventana_horaria`; `config_store.py:127,154-171`; `routes.py:294-320` | — |
| RF-19 | Implementado (sin anonimizar `uid`, decisión consciente) | `sql/005_create_eventos_crudos.sql`; `history_store.py:370-391` `write_evento_crudo()`; `hybrid_service.py:330` (llamada incondicional, fuera de `_mutate`); `scripts/export_clue_combinado.py` | — |
| RF-20 | Implementado | `reentrenamiento_scheduler.py`: `debe_reentrenar` (73-84), `ejecutar_pipeline_reentrenamiento` (112-136, `asyncio.create_subprocess_exec`), `_tick` (139-187), `loop_reentrenamiento_periodico` (190-203, cada 300s); wiring `main.py:86` (`asyncio.create_task` en `lifespan`) | — |
| RF-21 | Implementado (mecanismo completo, verificado con datos reales para "empata→promueve"/"empeora→rechaza") | `metricas_service.py`: `calcular_metrica_iso/lstm` (44-57), `bootstrap_metricas_vigentes` (63-90), `comparar_y_promover` (93-168, `PRECISION_COMPARACION_DECIMALES=6`); `artifacts.py:111-136` (`load_artifacts` vs `reload_artifacts`); `sql/006_create_metricas_modelo.sql` | **Gap:** el pipeline nunca corrió de punta a punta con un modelo genuinamente nuevo/mejor. Las dos corridas reales en Postgres (id=6 automática con datos mínimos; comparación del 08-23, `metricas_modelo` ids 19/20) terminaron ambas `es_vigente=False`. La rama de hot-swap real (`reload_artifacts()` + nueva fila `es_vigente=True`) está implementada pero nunca fue disparada por una promoción exitosa. Cerrarlo requiere correr Fase1-6 sobre datos que produzcan un modelo mejor y dejar que el ciclo automático lo promueva solo. |
| RF-22 | Implementado (manual + automático) | `routes.py:323-350`; `history_store.py:200-243` (`write_reentrenamiento_log`), `246-265` (`update_variacion_metrica`), `325-345` (`list_reentrenamiento_log`); `sql/003_create_historial_reentrenamientos.sql` | Matiz heredado del 08-25, no re-verificado contra Postgres en vivo en esta sesión: fila id=6 (automática, `cantidad_eventos=1`, métrica sin actualizar) vs. id=14 (manual, `cantidad_eventos` no creíble, métrica real transcripta). Sigue siendo el estado más reciente conocido. |

**Hallazgo cosmético nuevo (no funcional):** comentarios en `schemas.py:168` y `config_store.py:21` todavía dicen "RF-21, sin implementar" — texto obsoleto, contradice `metricas_service.py` que sí lo implementa. Vale la pena corregir el comentario para no confundir a un futuro lector.

## CU-04 — Alta de usuario nuevo y cold-start (RF-23 a RF-27)

| ID | Estado | Evidencia archivo:línea | Nota |
|---|---|---|---|
| RF-23 | Implementado | Agente reporta eventos desde el arranque | — |
| RF-24 | **Parcial** | `redis_state.py:225-236` `UserScoringState.en_aprendizaje(umbral, es_evento_sensible)`; `hybrid_service.py:56` `UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS = 20` | **Gap:** umbral fijo en código Python (comentario explícito en `hybrid_service.py:53-55` reconociendo que no es runtime-configurable), no expuesto vía `PUT /config/...`. Cerrarlo requiere evidencia empírica que justifique un valor distinto de 20 antes de volverlo editable (misma vara que el resto de constantes de negocio del proyecto). |
| RF-25 | **Parcial** | `hybrid_service.py:288-293` (ablanda solo `accion_id`, no si el evento es de `EVENTOS_RECURSO_SENSIBLE`); `nivel_sugerido` se calcula antes e independiente vía `assign_nivel_con_piso()` (283-286) | **Gap:** la política permisiva de RF-25 solo ablanda la acción de enforcement, no el nivel de riesgo mostrado — un usuario en aprendizaje puede seguir viendo `nivel_sugerido="critico"` en el dashboard aunque la acción ejecutada sea solo "alertar". Además no es runtime-configurable (misma limitación que RF-24). |
| RF-26 | Implementado | `schemas.py:75,77,87,89`; `routes.py:139-144` (`GET /score`), `:254-259` (`GET /usuarios`); `LearningProgressBadge.tsx` + call sites (`UserScoreCard.tsx:14,55`, `UserDetailPage.tsx:85,87`, `UsersListPage.tsx:110`) | Componentes leen el flag tal cual, no lo recalculan — patrón deliberado. |
| RF-27 | Implementado | `en_aprendizaje()` reevaluado en cada request (`hybrid_service.py:310-312` en `POST /eventos`; `routes.py:139-142`/`254-257` en lecturas `GET`) contra `total_events` actualizado, sin job/trigger separado | — |

**Adyacente, confirmado pero fuera del veredicto RF-23-27:** `personal_baseline_service.py` y `drift_service.py` están importados y wireados en `hybrid_service.py:30,35,241,262,266` — alimentan el blend de riesgo personal (Fase 2a/2b), relacionado con pero distinto del flag `en_aprendizaje`.

## Trabajo no mergeado relevante (no cuenta como Implementado hoy)

**`feature/piso-ancla-y-xai`** (commit `d032923`, 2026-08-26) — agrega `ANCLA_PISO_MINIMO=70.0` y lo aplica en `hybrid_service.py:302` (en esa rama): `state.last_day_score = max(risk_score_hibrido_dia, ANCLA_PISO_MINIMO)` cuando la regla de piso dispara y hay cobertura completa, para que una anomalía puntual no se diluya en el decaimiento del día siguiente. También agrega `personal_baseline_n_iso/_lstm` a la respuesta de la API como métrica de auditoría de `w_personal`. Toca directamente `regla_piso` (RF-07) y es adyacente a RF-25/CU-04 porque interactúa con el mismo `process_event` que decide `accion_id` durante el aprendizaje. **Gap ya diagnosticado y no cerrado por esta rama**: según `test_5a_evidencia_piso_ancla_20260826.md`, el fix solo protege cuando el piso dispara en el **último** evento del día — no cubre "anomalía intermedia + evento normal posterior cierra el día". `gap_5a_dia_intermedio_20260826.md` intentó cuantificar qué fracción de casos cae en ese hueco (estimación analítica previa: 41-43%) con un replay evento-a-evento sobre 8.49M filas, pero la medición se interrumpió por costo de cómputo (30-90+ min estimados, sin batchear LSTM) sin cifra final.

**`analysis/rms-personal-risk`** (2026-08-26, `docs/general/diagnostico_rms_personal_risk.md`) — diagnóstico puro, sin cambios de código. `_rms_percentile` (`personal_baseline_service.py:64-73`) tiene sesgo estructural hacia arriba (RMS de z-scores es siempre ≥0, el mapeo de dos colas asume simetría). Hallazgo relevante para RF-24/25: el sesgo está concentrado en usuarios **inmaduros** (mediana de percentil personal 79-80/100 con 3-5 días de historial, vs. ~51 con 100+ días) — justo el rango que RF-24 marca "en aprendizaje". Ninguna alternativa evaluada (subtract_onetail, chi² k_eff, percentil empírico, ponderación por confiabilidad) fue aplicada; sin fix en producción.

## Resumen — 4 CU

| CU | Implementado | Parcial | No implementado | No verificable | Veredicto |
|---|---|---|---|---|---|
| CU-01 (RF-01-11) | 10 | 1 (RF-02) | 0 | 0 | Parcial, arrastrado de RF-02 (sin TLS, alcance aceptado) |
| CU-02 (RF-12-17) | 5 | 1 (RF-13) | 0 | 0 | Parcial, arrastrado de RF-13 (sin alta de reglas nuevas) |
| CU-03 (RF-18-22) | 5 | 0 | 0 | 0 | Implementado — único pendiente es de *resultado* (RF-21: promoción real aún no ejercitada), no de mecanismo |
| CU-04 (RF-23-27) | 3 | 2 (RF-24, RF-25) | 0 | 0 | Parcial — umbral/política de aprendizaje no runtime-configurable |

RNF en alcance (10, transversales a CU-01/CU-02 pero no atados a un único CU): Implementado 7
(RNF-05,07,08,09,10,11,12) · Parcial 2 (RNF-02, RNF-06) · No verificable 1 (RNF-01).

**Total (27 RF + 10 RNF = 37 ítems):** Implementado 30 · Parcial 6 · No implementado 0 · No verificable 1.

**Ningún veredicto cambió respecto al diagnóstico del 2026-08-25** — confirmado explícitamente por
los tres agentes, no asumido. Los únicos deltas son de forma: números de línea corridos por
crecimiento de archivos, un conteo de tests corregido (8, no 12, en `test_enforcement_revert.py`),
y dos comentarios obsoletos ("RF-21 sin implementar") detectados en `schemas.py`/`config_store.py`.

## Lista priorizada — qué falta para "CU-03 y CU-04 completos" (entrega final, sin deadline de 50%)

Ordenado de lo que ya tiene diagnóstico/mecanismo hecho y solo falta ejecutar o decidir, a lo que
requiere diseño nuevo:

1. **Ejercitar una promoción real de RF-21.** Correr Fase1-6 sobre datos que produzcan un modelo
   genuinamente mejor (ej. `clue_combinado.json` con más eventos reales acumulados vía RF-19) y dejar
   que `comparar_y_promover()` haga el hot-swap solo. El mecanismo ya está probado en los otros dos
   caminos (empata, empeora) — falta el tercero. Requiere confirmación del autor antes de correr
   contra `scripts/models/*` reales (según `CLAUDE.md`, sección "Cuándo pedir confirmación").
2. **Mergear `feature/piso-ancla-y-xai`** (o decidir explícitamente no hacerlo) — es el trabajo más
   avanzado y ya evaluado de los tres pendientes no mergeados, con tests propios
   (`test_5a_evidencia_piso_ancla_20260826.md`).
3. **Terminar la medición de `gap_5a_dia_intermedio`** en background/no interactivo, aplicando las
   optimizaciones ya identificadas (batchear inferencia LSTM, vectorizar el lado ISO) — es el único
   paso que falta para saber si el gap del punto 2 es mayoritario o marginal antes de decidir si vale
   la pena una fix más completa.
4. **Corregir los dos comentarios obsoletos** ("RF-21, sin implementar") en `schemas.py:168` y
   `config_store.py:21` — trivial, cero riesgo, evita confundir a quien lea el código después.
5. **Decidir si vale la pena aplicar algún fix del sesgo RMS** (`analysis/rms-personal-risk`) antes de
   la entrega final — el propio diagnóstico concluye que ninguna alternativa evaluada tiene evidencia
   suficiente todavía; requeriría una sesión de evaluación empírica adicional (ej. probar
   por-bucket-de-madurez) antes de elegir una.
6. **RF-24/RF-25 runtime-configurable** (umbral de aprendizaje y política permisiva vía dashboard) —
   requiere primero la evidencia empírica que el proyecto exige para exponer una constante de negocio
   como editable (misma vara que `w_iso`/`vida_media_dias`), es decir, un sweep o análisis de
   sensibilidad sobre `UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS` antes de construir el `PUT /config/...`.
   Es el ítem con más trabajo de diseño nuevo de toda la lista.
7. **RF-13 (CU-02, alta de reglas nuevas)** y **RF-02 (CU-01, TLS)** siguen fuera de esta lista de
   prioridad porque son gaps de CU-01/CU-02, ya aceptados como decisión de alcance de larga data —
   se mencionan acá solo para no perderlos de vista si la entrega final decide revisar también esos
   dos casos de uso.
