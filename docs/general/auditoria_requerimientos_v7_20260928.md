# Auditoría bidireccional — Requerimientos v7 ↔ código (2026-09-28)

> **Nota 2026-10-03**: auditoría del 2026-09-28, conservada como estaba salvo por esta nota y las filas RF-28/RF-29 de la matriz. Desde entonces el stub de Azure AD se eliminó (`IAM_PROVIDER` acepta `mock`, `keycloak`, `none`; default `none`) y las fallas del IAM **sí** se cachean (60 s, `IAM_FAIL_CACHE_TTL`). Por eso la corrida de regresión descrita en §8 con `IAM_PROVIDER=azure_ad` hoy se haría con `IAM_PROVIDER=none` (el default). Las demás líneas de código citadas en este documento no se re-verificaron.

> **Tipo**: auditoría de solo lectura. Cero cambios de código, config, migraciones o datos.
> **Rama**: `analysis/auditoria-requerimientos-v7`, creada desde `analysis/preguntas-migracion-aws`
> (HEAD `556c6b8`). Sin commit ni push.
> **Documento auditado**: `docs/requerimientos/Requerimientos_CasosDeUso_HistoriasUsuario_v7.docx`,
> convertido a texto con la stdlib (`zipfile` + `xml.etree`) en el scratchpad de la sesión, no en el repo.
> **Nada con efecto real**: no se levantó la API real, ni el agente, ni se tocaron Redis/Supabase,
> SMTP o Gemini. pytest y el test de regresión corrieron in-process con `SUPABASE_DB_URL=`,
> `SMTP_*=`, `GEMINI_API_KEY=`, `SCORING_*_KEY=`, `SCORING_FAKE_REDIS=1` y `AGENT_DEMO_ROOT` apuntando
> a una carpeta del scratchpad. `load_dotenv` no pisa una variable ya seteada aunque esté vacía, y
> `main.py:33-35` solo copia `SMTP_*`/`GEMINI_*` de `api/.env` si la clave no está en `os.environ`.
>
> Convención de veredictos: **Implementado** / **Parcial** / **No implementado** / **No encontrado** /
> **Requiere verificación en vivo** (RVV). Para RNF también se usa **No verificable**, la misma
> convención de la v7.

---

## 1. Resumen ejecutivo

### Totales

| | Implementado | Parcial | No implementado | No verificable | Total |
|---|---|---|---|---|---|
| **RF, según v7** | 28 | 2 | 0 | — | 30 |
| **RF, según esta auditoría** | 21 | 9 | 0 | — | 30 |
| **RNF, según v7** | 7 | 4 | 1 | 1 | 13 |
| **RNF, según esta auditoría** | 4 | 7 | 1 | 1 | 13 |

Además, 2 RF tienen una parte que solo se puede confirmar en vivo: RF-10 (la confirmación del agente
contra el tier admin) y RF-28 (Keycloak). Se cuentan dentro de su veredicto principal (Parcial e
Implementado, respectivamente).

Los 7 RF que pasan de Implementado a Parcial (RF-01, 09, 10, 13, 15, 17, 30) casi nunca tienen el
mecanismo ausente. Lo que pasa es que **la v7 promete algo más fuerte que lo que hace el código**
(explicación "de cada evento", confirmación consultable, auditoría "versionada", niveles definibles
desde el dashboard, contexto IAM "asociado al evento").

### Las 5 discrepancias más graves

1. **RF-06 / HU-02, la condición de la regla de piso está invertida en el documento.** La v7 dice
   "cuando **ambos** modelos corroboran la anomalía". El código aplica el piso cuando **cualquiera**
   de los dos marca anomalía: `scripts/_score_common.py:97` `if not (is_anomaly_iso or is_anomaly_lstm_user)`.
   El propio `models/score_hibrido/config_score_hibrido.json` (`regla_piso.condicion`) dice
   "is_anomaly_iso … **OR** is_anomaly_lstm_user", y el glosario del repo dice "cualquiera de los dos".
   Es un cambio de semántica en una regla central de decisión: el documento está mal.
2. **RF-13 / HU-06, `PUT /config/umbrales` no revalida `acciones` ni `notif_niveles` (código
   incompleto).** `set_umbrales` (`config_store.py:70-73`) solo valida rangos y `regla_piso.nivel_minimo`.
   Si se agrega o renombra un nivel vía `PUT /config/umbrales`, `acciones` queda con las keys
   viejas. El primer evento que caiga en el nivel nuevo explota en `get_acciones()[nivel_sugerido]`
   (`hybrid_service.py:365/369`, `KeyError`), `post_evento` lo transforma en **HTTP 400 "Evento invalido"**
   (`routes.py:144-145`) y el estado de ese evento no se persiste. Del lado agente, ese 400 termina
   en el buffer (ver punto 5). El orden de validación que describe CU-02 paso 4 ("acciones y regla de
   piso consistentes con los niveles") se cumple solo cuando se edita `acciones`, no cuando se editan
   los umbrales. Confirmado por lectura de código; no se ejercitó.
3. **RF-21 / HU-09 / CU-03, "se conserva el vigente" solo vale en memoria, y el flujo 3a no es el que
   dice el documento.**
   (a) El pipeline corre los notebooks con `nbconvert --execute --inplace` (`reentrenamiento_scheduler.py:96-107`),
   y Fase4/Fase5 escriben `models/isolation_forest.joblib`, `lstm_autoencoder.keras`, etc. **antes**
   de que `comparar_y_promover` decida (`metricas_service.py:93-168`). Si el modelo nuevo se rechaza,
   no hay hot-swap en memoria, pero los artefactos en disco **ya son los rechazados**: el próximo
   reinicio de la API (`load_artifacts`) carga justamente el modelo que se rechazó.
   (b) CU-03 3a dice "no se escribe ningún registro parcial y el planificador reintenta en el ciclo
   siguiente". El código, ante un fallo del pipeline, **sí escribe** una fila en `historial_reentrenamientos`
   (`reentrenamiento_scheduler.py:160-170`, se inserta con `exito=False`). Como esa fila pasa a ser la
   "última", `_periodo_vencido` no vuelve a disparar hasta que pasen `periodo_dias` completos: **no
   reintenta en el ciclo siguiente**. Solo una cancelación (`CancelledError`) no deja fila.
4. **RF-09 / HU-05, "cada evento evaluado queda registrado con su score, nivel, acción y explicación
   en Redis y en Postgres" no es lo que hace el código.** Redis guarda un snapshot `last_*` (se pisa
   en cada evento) y una lista acotada de eventos recientes **sin explicación** (`hybrid_service.py:411-418`,
   `EventoRecienteItem` en `schemas.py:156-169`). Postgres guarda `eventos_crudos` (payload crudo,
   **sin** score, nivel ni acción) y **una fila por día cerrado** en `historial_scores`, con la
   explicación del último evento del día (`hybrid_service.py:261-270`). HU-05 c2 ("veo sus eventos
   recientes con la explicación de cada score") no se cumple: la explicación solo se ve para el score
   vigente (`GET /usuarios/{uid}/score`) y por día en el historial.
5. **RNF-05 / CU-01 2a, "el agente no debe perder eventos" es falso tal como está escrito, y hay un
   bloqueo de cabeza de cola real.** (a) El buffer descarta eventos por TTL de 3 h y por tope de 20000
   (`agent/event_buffer.py:24-34, 86-93`), y el `Debouncer` descarta por encima de 180 eventos/min
   (`agent/config.py:126`). Todo está logueado, pero el requisito dice "no perder". (b) **Bug**:
   `handle_signal` bufferiza ante *cualquier* `RequestException`, 4xx incluidos (`agent/main.py:191-201`,
   `raise_for_status` en `agent/api_client.py:124`). `flush_pending` corta en el primer reenvío fallido
   (`event_buffer.py:95-107`). Entonces un evento que la API rechaza de forma determinística (422 de
   validación, por ejemplo por la ventana temporal de `schemas.py:41-46`, o el 400 del punto 2) queda
   primero en la cola y **bloquea el flush de todo lo demás** hasta que vence su TTL. Mientras tanto,
   los eventos que quedaron detrás también envejecen y pueden vencer.

Otras discrepancias relevantes que quedaron fuera del top 5: la ventana horaria de RF-18 **no es
informativa** (el scheduler la respeta); RF-10, la confirmación del agente, pega contra el tier admin
con la key de agente; el correo de notificación **manda uid, eventos y explicación a Gemini** (un
tercero), algo que ningún RNF de privacidad menciona; y la v7 **renumera** RF-03 a RF-17 respecto del
documento de requerimientos del repo, así que todas las auditorías previas citan números distintos
(ver §7).

---

## 2. Requerimientos funcionales (doc → código)

Tipos de discrepancia: **DD** = doc desactualizado/incompleto · **CI** = código incompleto ·
**RI** = redacción v7 incorrecta · **—** = sin discrepancia.

| ID | Estado v7 | Veredicto | Evidencia | Tipo | Texto propuesto para el doc (si aplica) |
|---|---|---|---|---|---|
| RF-01 | Implementado | **Parcial** | `agent/collectors.py:117-208` (FS: alta/baja/modificación/renombre, solo dentro de `watch_dirs`, default `DEMO_ROOT/confidencial`, `agent/config.py:43`); `:211-331` (procesos → `app_enabled`/`app_disabled`); `:333-388` (apps de exfiltración); `:390-464` (red: conexiones ESTABLISHED, por defecto **solo de procesos marcados**, `NETWORK_SCOPE_MARKED`); `:33-34` "Las lecturas de archivo no generan señal". Segundo plano: `scripts/install_agent_task.ps1` (tarea programada con `pythonw`). | RI | "…procesos iniciados/finalizados, **creación, modificación, renombre y borrado** de archivos en las carpetas vigiladas (las lecturas no se capturan), aplicaciones de una lista vigilada y conexiones de red salientes de los procesos vigilados (o de todos los del usuario con `--network-scope all`)." |
| RF-02 | Parcial — sin TLS | **Parcial** (coincide) | Key por agente: `auth.py:100-126` (`require_agent_key`, hash SHA-256 contra `scoring:agent_key:*`), `scripts/manage_agent_key.py:129-134`; buffer: `agent/event_buffer.py`; HTTP plano: `agent/config.py:52` `http://127.0.0.1:8001`. | — | Agregar que la auth es fail-open si no hay admin key ni agent keys provisionadas (`auth.py:115-125`). |
| RF-03 | Implementado | **Implementado** | `hybrid_service.py:341-349` (completa: `combine_weighted_average(..., w_iso)`, `w_iso=0.5` en `config_score_hibrido.json`; parcial: solo ISO); `coverage.py:26-33`; **blend con baseline personal** en ambas ramas: `hybrid_service.py:315-342`, `W_PERSONAL_MAX=0.7` (`:108`), `_peso_personal` (`:111-112`). Cobertura `sin_score` para `uidType=ipaddress` o más de 500 000 eventos: `hybrid_service.py:233-236`. | DD | Agregar: "Antes de combinar, cada componente se mezcla con un riesgo relativo al **baseline personal** del usuario (peso creciente hasta 0,7 según `total_events/umbral_aprendizaje`). Los uid de tipo IP o de volumen de cuenta de servicio quedan `sin_score`." Esto conecta con el objetivo del PFI de medir la "desviación respecto a la conducta habitual de cada usuario". |
| RF-04 | Implementado | **Implementado** | Continuidad: `redis_state.py:408` `load_state` / `:477` `update_state` (WATCH/MULTI/EXEC); decaimiento: `hybrid_service.py:166-174` `_fold_in_closed_day` → `_score_common.apply_temporal_decay`, `vida_media_dias=3.0`. | — | Opcional: "decaimiento exponencial con vida media de 3 días, aplicado al cierre de cada día calendario". |
| RF-05 | Implementado | **Implementado** | `config_score_hibrido.json` `umbrales` (bajo [0,40), medio [40,70), alto [70,90), critico [90,100.0001)); `config_store.py:64-67`. | — | — |
| RF-06 | Implementado | **Implementado** (con otra condición) | `_score_common.py:85-105` (`if not (is_anomaly_iso or is_anomaly_lstm_user)`); `hybrid_service.py:359-362`; `nivel_minimo="alto"` fijo en el JSON. `feature/piso-ancla-y-xai` **no está mergeada** (`git merge-base --is-ancestor` → no; en HEAD no hay ningún `ANCLA_PISO`). | RI | "…eleve el nivel a **alto como mínimo** cuando **cualquiera** de los dos modelos marca anomalía de forma independiente (IsoForest sobre el agregado diario, o LSTM por encima del percentil 95 con cobertura completa)." |
| RF-07 | Implementado | **Implementado** | `hybrid_service.py:364-369, 397` (`accion_id` en la respuesta); `schemas.py:84`. | — | — |
| RF-08 | Implementado | **Implementado** | `config_store.py:114-121` `ACCIONES_VALIDAS` = los 6 ids exactos; `agent/enforcement.py:147-161`. `notificar_admin` es **no-op** en el agente (`:158-159`) y **tampoco dispara el correo**: el correo depende de `notif_niveles`, sin importar el `accion_id` (`hybrid_service.py:426`, `schemas.py:249-254`). | DD | "notificar_admin: reservado, sin efecto de enforcement ni de notificación; el correo lo gobierna la configuración de niveles que notifican (RF-15)." |
| RF-09 | Implementado | **Parcial** | Redis: snapshot `last_*` (`hybrid_service.py:382-388`) + lista acotada sin explicación (`:411-418`, límite configurable 1–200, `config_store.py:261-284`). Postgres: `eventos_crudos` sin score (`history_store.py:403-425`); `historial_scores` una fila por día cerrado con explicación y motivo (`hybrid_service.py:261-270, 422-423`; test `api/tests/test_historial_scores_explicacion.py`). | RI | "El estado vigente del usuario (score, nivel, acción, explicación) se mantiene en Redis junto con una lista acotada de eventos recientes (score, nivel, acción). Cada evento crudo se persiste en Postgres, y al cierre de cada día se persiste el score diario con su nivel, acción, explicación y motivo." |
| RF-10 | Implementado | **Parcial** + **RVV** | Ejecución local: `agent/main.py:217`, `enforcement.py:147-161`; confirmación solo para 4 acciones (`main.py:67-72, 221-222`), `estado="fallido"` si no hubo acciones (`:158-162`). `POST /usuarios/{uid}/confirmar-accion` exige **`require_admin_key`** (`routes.py:205-208`), pero el agente manda su key de agente (`api_client.py:52`), así que con auth real configurada devuelve 403 (caveat ya anotado en CLAUDE.md). Lo confirmado se guarda en Redis `last_confirmacion_*` (`routes.py:216-221`) y **no lo expone ningún endpoint ni ninguna vista**. | CI | Mantener el texto y declarar la limitación: "Parcial: la confirmación se registra solo si el agente autentica con la key de administrador; no es consultable desde el dashboard." |
| RF-11 | Implementado (terminar no reversible) | **Implementado** | `agent/main.py:303-319` (`--revert`: `icacls /remove:d` + reanudar suspendidos + limpiar overrides); `enforcement.py:181-204, 339-388`. **El bug del exit 0 está corregido**: devuelve 1 si revert o resume fallan (`main.py:319`; tests `agent/tests/test_enforcement_revert.py:123-147`). No existe ningún mensaje de "no reversible" para `terminar_procesos` (ver HU-04). | DD | Precisar: "restitución de permisos = remoción de las entradas de denegación agregadas por el agente (`icacls /remove:d`)". |
| RF-12 | Implementado | **Implementado** | `config_store.py:88-110` (primer nivel empieza en 0, contiguos sin huecos ni solapes, último ≥100); `routes.py:350-357`; `frontend/src/components/ThresholdsForm.tsx`. | — | — |
| RF-13 | Implementado (alcance A) | **Parcial** | Rango 3–6: `schemas.py:184-189`, `config_store.py:93-94`; cross-check con `regla_piso.nivel_minimo`: `config_store.py:76-85` (fix mergeado, `fix/rf13-validacion-regla-piso` es ancestro de HEAD). **No hay UI para agregar/quitar niveles** (ni `ThresholdsForm` ni `ThresholdRangeEditor` tienen alta/baja). **No se revalidan `acciones` ni `notif_niveles` al cambiar umbrales** (discrepancia #2). | CI + DD | "…definir la cantidad de niveles (3–6) **vía API** (el dashboard edita los rangos de los niveles existentes)." Y corregir el código (ver §10). |
| RF-14 | Implementado | **Implementado** | `config_store.py:139-156` (keys = niveles vigentes, ids dentro de `ACCIONES_VALIDAS`); `routes.py:365-371`; `AccionesForm.tsx`. | — | — |
| RF-15 | Implementado | **Parcial** | Niveles: `config_store.py:237-258`, default **`{"bajo": False, "medio": True, "alto": False, "critico": False}`** (`:238`, `schemas.py:256`). Debounce: `notifications.py:45` `NOTIF_COOLDOWN_SEC` = **600 s, variable de entorno, no configurable desde el dashboard**; se marca solo después de un envío exitoso (`:359`). El correo incluye score, nivel, eventos recientes y explicación (`:301-343`). Narrativa generada con **Gemini** (`:195-270`). | DD + CI | "…con un intervalo mínimo por usuario (por defecto 10 min, configurable por variable de entorno `NOTIF_COOLDOWN_SEC`). Por defecto notifica solo el nivel `medio`." Confirmar con el autor si ese default es intencional (§9). |
| RF-16 | Implementado | **Implementado** | `UsersListPage.tsx` (score, nivel, `LearningProgressBadge` en `:101`); `UserDetailPage.tsx` + `RecentActivityPanel`; `HistorialUsuariosPage.tsx`; endpoints `routes.py:277-341`. | — | — |
| RF-17 | Implementado | **Parcial** | Tabla `historial_politicas` (`sql/002`); escritura `history_store.py:177-206`; **la dispara el frontend** en `onSuccess` (`frontend/src/lib/auditLog.ts:30-39`, forms: umbrales/acciones/reentrenamiento/notificaciones/aprendizaje). No es atómica con el `PUT`: un `PUT` hecho por API directa (curl o script) **no queda auditado**, y `PUT /config/eventos` no se audita nunca. No hay número de versión, solo filas before/after con timestamp y `actor` = hash FNV de la key (`auditLog.ts:9-21`). Vista: `AuditoriaPage.tsx` (diff before/after). | CI + RI | "Cada cambio de política hecho desde el dashboard se registra (antes/después, fecha, actor) y se consulta en la vista de auditoría." O mover la escritura de auditoría al `PUT` del lado API (§10). |
| RF-18 | Implementado — ventana informativa | **Implementado** | `config_store.py:59-61, 178-183` (1–365 días); `:159` regex `HH:MM-HH:MM` 24 h; **la ventana SÍ se respeta**: `reentrenamiento_scheduler.py:38-48, 81` (`_dentro_de_ventana`, soporta cruce de medianoche). El docstring `config_store.py:187-189` ("informativa… no dispara ningún scheduler") está obsoleto. | RI | Estado: "Implementado — el planificador solo dispara dentro de la ventana (puede cruzar medianoche); sin ventana configurada no restringe." |
| RF-19 | Implementado | **Implementado** (con otra redacción) | `sql/005`; `history_store.py:403-425` (incondicional, después de `update_state`, `hybrid_service.py:421`); adapter `scripts/export_clue_combinado.py:81` `SELECT payload FROM eventos_crudos ORDER BY id`, que exporta **todos** los eventos crudos + `data/clue.json` completo, sin filtro "desde el último entrenamiento". | RI | "…recopilar todos los eventos crudos recibidos y combinarlos con el dataset de referencia como insumo del reentrenamiento completo." |
| RF-20 | Implementado | **Implementado** | `reentrenamiento_scheduler.py:111-135` (`asyncio.create_subprocess_exec`, un proceso de SO por paso), `:138-157` (flag `reentrenamiento_automatico` + ventana + período), `:189-202` (loop cada 300 s), wiring `main.py:94`. Variante AWS: `scripts/run_reentrenamiento_task.py` + `POST /admin/reload-artifacts` (`routes.py:258-274`). | DD | Mencionar la variante standalone (tarea externa + endpoint de recarga). |
| RF-21 | Parcial | **Parcial** (coincide, con agravante) | `metricas_service.py:124-129` (`round(nuevo,6) <= round(vigente,6)`; sin vigente → promueve), `:138` (**ambos** modelos deben igualar o mejorar), `:151-157` (`reload_artifacts()` sin reiniciar); `artifacts.py:112-136`. Agravante: artefactos rechazados en disco (discrepancia #3a). Métrica ISO = tasa de anomalías en test, que depende de `contamination` (ver §9). | CI + DD | "…solo si **ambos** modelos igualan o mejoran su métrica (IsoForest: tasa de anomalías en test; LSTM: error medio de reconstrucción)…" y declarar que el rechazo no revierte los artefactos en disco. |
| RF-22 | Implementado | **Implementado** | `history_store.py:230-297`; `routes.py:402-433`; `RetrainingLogForm.tsx`. `cantidad_eventos` automático = `COUNT(*)` **total** de `eventos_crudos` (`reentrenamiento_scheduler.py:161`), no "eventos utilizados" desde el último. | DD | "…cantidad de eventos crudos acumulados…". |
| RF-23 | Implementado | **Implementado** | Estado implícito: `load_state` devuelve un estado por defecto para un uid desconocido y `update_state` lo crea (`redis_state.py:408, 477`); `total_events += 1` en `hybrid_service.py:230`. | — | — |
| RF-24 | Implementado | **Implementado** | `config_store.py:287-310` (default 20, rango 1–1000); `routes.py:479-493`; `redis_state.py:262-273`. | — | Matiz: el flag se apaga entero cuando el último evento es sobre recurso sensible (`redis_state.py:271-272`, `routes.py:333-336`), así que el dashboard puede mostrar a un usuario de 3 eventos como "no en aprendizaje". |
| RF-25 | Implementado | **Implementado** | `hybrid_service.py:364-369` (sensible → mapeo normal; en aprendizaje → `"alertar"`; si no → mapeo); `nivel_sugerido` se calcula antes y no cambia (`:359-362`). `EVENTOS_RECURSO_SENSIBLE` = `file_created/written/renamed/deleted` (`:156`). | DD | Precisar: "atenuar = forzar la acción `alertar`"; "recurso sensible = cualquier evento de archivo de la carpeta vigilada". Las notificaciones por correo **no** se atenúan (§9). |
| RF-26 | Implementado | **Implementado** | `LearningProgressBadge.tsx:9-22` usa `enAprendizaje` tal cual viene de la API (`if (!enAprendizaje) return null`); `totalEvents/umbral` solo para texto y barra. | — | — |
| RF-27 | Implementado | **Implementado** | Derivado on-read en cada evento y lectura (`hybrid_service.py:377-379`; `routes.py:161-165, 333-336`). | — | — |
| RF-28 | Implementado — Keycloak sin validación en vivo | **Implementado** (Keycloak: **RVV**) | `iam_providers.py:38-39` (Protocol), `:60-` Mock, `:141-` Keycloak, `:175-188` dispatch por `IAM_PROVIDER` (`mock`/`keycloak`/`none`, default `none`; el stub de Azure AD se eliminó); timeout 1,0 s (`:57, :86`); sync inline en `hybrid_service.py:461`. Tests: `api/tests/test_iam_providers.py` (14 tests) y `test_iam_service.py` (6). | — | Aclarar que cambiar `IAM_PROVIDER` requiere reiniciar la API (singleton, `iam_providers.py:7-10`). |
| RF-29 | Implementado | **Implementado** | `iam_service.py:41` TTL 1800 s; `:64-79` fail-safe `(None, None)`. **Las fallas ahora sí se cachean** (`:42, :76`: `(None, None)` con `IAM_FAIL_CACHE_TTL`, 60 s): con el IAM caído, cada uid paga el timeout como máximo una vez por minuto. Cuando se escribió esta auditoría no se cacheaban y, con el mock apagado en Windows, el replay de regresión bajó a ~1 evento/s (§8). | DD | Obsoleta: la sugerencia original ("una falla no se cachea…") describía el código del 2026-09-28; hoy corresponde decir que una falla se cachea 60 s. |
| RF-30 | Implementado | **Parcial** | Rol y departamento se guardan como `last_role`/`last_department` del **estado del usuario** (se pisa en cada evento, `hybrid_service.py:445-452`), se devuelven en la respuesta de `POST /eventos` y en `GET /usuarios/{uid}/score` (`routes.py:200-201`), y se muestran en `UserScoreCard.tsx:55-57`. **No quedan asociados a cada evento**: no están en `eventos_crudos`, ni en `historial_scores`, ni en la lista de eventos recientes. | RI | "El contexto IAM vigente del usuario se expone junto a su score actual (respuesta del evento, endpoint de score y detalle del usuario en el dashboard); no se historiza por evento." |

---

## 3. Requerimientos no funcionales

| ID | Estado v7 | Veredicto | Medible | Evidencia | Tipo | Texto / criterio propuesto |
|---|---|---|---|---|---|---|
| RNF-01 | No verificable | **No verificable** (coincide) | No | El instrumento **ya existe**: `hybrid_service.py:53-74` (últimas 100 latencias de `process_event`, promedio y p95) expuesto en `GET /health/metrics` (`routes.py:621-629`). Mediciones previas: ~3119 ms end-to-end antes del fix `localhost→127.0.0.1` (`profiling_cprofile_pipeline_real_20260909.md:13`), y la mayor parte se explicaba por la resolución de `localhost` (`fix_localhost_127001_20260909.md:100-115`). No hay medición posterior publicada. | DD | **Criterio**: "p95 de `process_event` ≤ 500 ms y p99 ≤ 1000 ms sobre ≥ 100 eventos con cache IAM caliente, API y Redis locales; se excluyen los eventos con envío de correo". **Medición**: correr `scripts/ensayo_demo_pep.py` o `simulator.py` contra una API local (Redis local, sin SMTP) con ≥ 100 eventos, y leer `GET /health/metrics`. Repetir con Upstash/Supabase para el escenario AWS. |
| RNF-02 | Parcial — no se midió | **Parcial** (coincide) | No | Mitigaciones presentes: `poll_interval` configurable (`agent/config.py:119`, `--poll-interval`), un solo snapshot de `psutil` por ciclo (`agent/main.py:231-240`), `Debouncer` 180/min, denylist y coalescencia. Sin medición de CPU/RSS. | DD | **Criterio**: "CPU promedio del proceso agente ≤ 5 % de un núcleo y p95 ≤ 15 %; RSS ≤ 150 MB, en 30 min de uso normal con `poll_interval=1 s`". **Medición**: muestrear `psutil.Process(pid_agente).cpu_percent(interval=1)` y `memory_info().rss` cada 5 s durante 30 min (en reposo y durante `demo_exfil.py`); reportar promedio, p95 y máximo. |
| RNF-03 | Parcial — credencial fija | **Parcial** (coincide) | Sí | `require_admin_key` en todos los `PUT/POST /config/*` (`routes.py`); login fijo `admin`/`operador` con password por env (default igual al usuario) en `auth.py:144-172`; gate de sesión en el cliente `App.tsx:87-90` (`sessionStorage`). Fail-open sin keys (`auth.py:82-94, 129-138`), mitigable con `SCORING_STRICT_AUTH=1`. | DD | Agregar "fail-open si no hay keys configuradas; el login del dashboard es un gate de UI, la autorización real es la `X-API-Key`". |
| RNF-04 | Implementado | **Implementado** | Sí | Nivel y acción vienen de la API (`agent/main.py:203-217`). Excepción menor: si la respuesta no trae `accion_id`, el agente cae a un mapeo local fijo por nivel (`enforcement.py:132-145`, `NIVEL_ORDEN` de 4 niveles, `:63-65`). | — | Declarar el fallback legacy. |
| RNF-05 | Implementado | **Parcial** | Sí | Reintentos + buffer + breaker: `api_client.py:63-119`, `event_buffer.py`, `agent/main.py:261-269`; tests `agent/tests/test_circuit_breaker.py` (6). Descartes por TTL, tope y debouncer, y bloqueo de cabeza de cola ante 4xx (discrepancia #5). | CI + RI | "…el agente no se detiene; los eventos no enviados se conservan en un buffer local hasta 3 h / 20 000 eventos, y lo que se descarte se registra en el log." Corregir el bloqueo ante 4xx (§10). |
| RNF-06 | Parcial — terminar no reversible | **Parcial** (coincide) | Sí | Ver RF-11. | — | — |
| RNF-07 | Implementado | **Implementado** | Sí | `PUT /config/{umbrales,acciones,notificaciones,aprendizaje,reentrenamiento,eventos}` (`routes.py:350-508`), todo leído de Redis por evento, sin caché. Fuera de runtime: debounce de notificación (env), regla de piso y `w_iso` (JSON fijo), `IAM_PROVIDER` (requiere reinicio). | DD | Listar explícitamente qué queda fijo (env/JSON). |
| RNF-08 | Implementado | **Implementado** (con observación) | Sí | Payload: `agent/collectors.py:484-498` (nombre de archivo o proceso, IP:puerto remoto, país, `isLocalIP`); `cmdline` se lee localmente solo para matchear marcadores y no se envía (`collectors.py:419-436`, `process_filter.py`). **Observación**: la API manda uid, eventos recientes y explicación a la API de Gemini de Google para redactar el correo (`notifications.py:19-26, 195-270`) cuando `GEMINI_API_KEY` está configurada. | DD | Agregar a RNF-08 (o a un RNF nuevo) que los datos de telemetría pueden salir a un proveedor LLM externo para la redacción del correo, o documentar la decisión (§9). |
| RNF-09 | Implementado | **Parcial** + **RVV** | Sí | Hash chain por uid con trigger `BEFORE INSERT` y `pg_advisory_xact_lock` (`sql/007:80-123`); verificador `scripts/verify_hash_chain.py`. Validación: `schemas.py:20-68` (tipos, ISO8601, ventana −90 d/+5 min, uid reservado), body ≤ 256 KB (`main.py:105, 123-132`). **No es "estricta"**: `EventoIn` no declara `extra="forbid"` (los campos extra se ignoran) y `params` es un `dict` libre. Si la migración 007 está aplicada en Supabase solo se puede confirmar en vivo. | RI | "…validación de esquema en la ingesta (tipos, formato de fecha y ventana temporal, identificadores reservados, tamaño máximo)". **RVV**: `python scripts/verify_hash_chain.py` contra Supabase (solo lectura). |
| RNF-10 | Implementado | **Parcial** | No (tal como está escrito) | Aislamiento de proceso real (`reentrenamiento_scheduler.py:111-135`), pero en el **mismo host** que la API y durante ~1 h 50 min (`estado_casos_de_uso.md:142`); no se midió su impacto en la latencia. El hot-swap final corre dentro del proceso de la API (`metricas_service.py:152`). | DD | **Criterio**: "p95 de `process_event` durante un reentrenamiento ≤ 1,5 × p95 en reposo". **Medición**: la misma de RNF-01, con el pipeline corriendo en paralelo. |
| RNF-11 | Parcial — sin XAI LSTM | **Parcial** (coincide) | Sí | `explainability.py:35-52` (z-score de las 8 features ISO contra el scaler de entrenamiento, top-N sobre umbral); persistido por día (`historial_scores.explicacion`, `sql/009`); `motivo` textual (`hybrid_service.py:134-144`). | DD | "Cada score se acompaña de la explicación del score vigente; se persiste una por día cerrado". |
| RNF-12 | Implementado | **Implementado** (redacción a corregir) | Sí | Proceso Python nativo (`agent/main.py`), **solo Windows** (`icacls`, `pythonw`, tarea programada). "Sin componentes hosteados en el endpoint" contradice que el agente mismo corre en el endpoint. | RI | Volver a la redacción del repo: "El agente debe ser compatible con Windows, escenario de despliegue objetivo (endpoints corporativos Windows)." |
| RNF-13 | No implementado | **No implementado** (coincide) | Sí | `agent/config.py:52` `http://`; diagnóstico `docs/general/diagnostico_rf02_tls_agente_api_20260905.md`. | — | — |

---

## 4. Casos de uso (paso a paso)

### CU-01

| Paso v7 | Código | Observación |
|---|---|---|
| 1. El agente captura y envía | `agent/main.py:270-278` → `handle_signal` `:183-201` → `api_client.post_event` | OK. |
| 2. La API valida el esquema, persiste el crudo y actualiza el estado | `routes.py:129-147`: Pydantic `EventoIn` → **dedup** (`dedup_service.py:35-51`) → `process_event` → **`update_state` primero** (`hybrid_service.py:409`), **`write_evento_crudo` después** (`:421`) | **Otro orden**: el crudo se persiste después de actualizar Redis y de calcular el score, y es best-effort. Falta el paso de dedup. |
| 3. Score híbrido + decaimiento + nivel/piso | `hybrid_service.py:292-362` | Falta mencionar el blend personal (RF-03). |
| 4. Explicación + acción | `:293, 363-369` | La explicación se calcula en el paso 3 (antes del nivel). OK. |
| 5. Respuesta | `routes.py:146-147` | **Antes** de responder también se envía el correo (paso 7) y se consulta IAM (`hybrid_service.py:426-452`). Los dos son sync e inline: la respuesta al agente espera SMTP (3 s), Gemini (6 s) e IAM (1–2 s). |
| 6. El agente ejecuta y confirma | `agent/main.py:217-222` | Confirma solo 4 acciones; tier admin (RF-10). |
| 7. Correo si el nivel notifica | `hybrid_service.py:426-433` | Ocurre **antes** del paso 5, no después. |

**Flujos alternativos existentes que el documento no lista:**

- **2c. Esquema inválido o fuera de ventana temporal** → 422 (`schemas.py:31-68`). **2d. Body > 256 KB** → 413 (`main.py:123-132`).
  El agente **bufferiza** ese 4xx y bloquea la cola (discrepancia #5).
- **2e. Evento duplicado** (mismo hash, TTL 6 h) → se devuelve la respuesta cacheada sin mutar nada (`routes.py:136-139`).
- **3b. Uid de tipo IP o más de 500 000 eventos** → `sin_score`, sin nivel ni acción (`hybrid_service.py:233-236`).
- **3c. Evento con fecha anterior al día en curso (backdated)** → no cierra día ni pisa el agregado, pero igual se scorea (`hybrid_service.py:248-291`; test `test_hybrid_service_backdated.py`).
- **3d. Nivel inexistente en `acciones`** → 400 (discrepancia #2).
- **5a. IAM caído** → respuesta sin rol ni departamento (RF-29).
- **2b (ya listado)**: el breaker **no pasa a "modo de sondeo" en general**. Solo espacia el reenvío del buffer (cada 300 s); los eventos nuevos se siguen enviando en cada ciclo (`agent/main.py:266-278`).
- **6a (ya listado)**: "queda registrado" = `last_confirmacion_*` en Redis, no consultable.
- **Postgres caído** → best-effort, no rompe `POST /eventos` (`history_store.py`, try/except con log).

### CU-02

| Paso | Código | Observación |
|---|---|---|
| 1 | `UsersListPage`, `ThresholdsConfigPage` | OK. |
| 2 | Forms de `ThresholdsConfigPage.tsx:100-213` | **La "cantidad de niveles" no se puede modificar desde la UI.** |
| 3 | `frontend/src/api/*.ts` → `PUT /config/*` | OK. |
| 4 | `config_store.py` validadores | Incompleto al cambiar umbrales (discrepancia #2). |
| 5 | Persistencia en Redis (`config_store.py`) + auditoría **desde el frontend** (`auditLog.ts`) | La auditoría no la registra la API (RF-17). |
| 6 | Lectura por evento sin caché | OK. |

Faltan: **5a. Postgres caído** → el cambio se aplica igual y la auditoría se pierde en silencio
(best-effort en `history_store.py:177-206`, `.catch` en `auditLog.ts:36-38`). **3b.** Un `PUT`
fuera del dashboard aplica sin auditoría.

### CU-03

| Paso | Código | Observación |
|---|---|---|
| Precondición "existen eventos crudos nuevos" | — | **No se verifica** (`debe_reentrenar` no mira volumen, `reentrenamiento_scheduler.py:72-83`; `export_clue_combinado.py:19-20` lo declara fuera de alcance). |
| 1 | `_tick` `:138-157` | OK (cada 300 s, flag + ventana + período). |
| 2 | `export_clue_combinado.py` (primer comando) | Exporta **todos** los eventos, no "los nuevos". |
| 3 | `ejecutar_pipeline_reentrenamiento` `:111-135` | OK (proceso aislado, pero sobrescribe `scripts/models/*`). |
| 4-5 | `comparar_y_promover` | OK para la memoria; en disco ya quedó el nuevo (discrepancia #3a). |
| 6 | `write_reentrenamiento_log` **antes** de comparar + `update_variacion_metrica` después (`:162-181`, `metricas_service.py:165-166`) | Otro orden: se inserta con placeholder y se actualiza. |
| 3a | — | **Distinto** (discrepancia #3b). |
| 1a | `POST /config/reentrenamiento-log` | OK. |

Falta: **1b. La API no está corriendo** → no hay reentrenamiento (el scheduler vive en el proceso
de la API). **4b. Parquet de test ausente o Postgres caído** → "no evaluable", sin promoción (`metricas_service.py:108-122`).

### CU-04

| Paso | Código | Observación |
|---|---|---|
| 1 | Estado implícito (RF-23) | OK. |
| 2 | `en_aprendizaje` on-read | OK. |
| 3 | `hybrid_service.py:364-369` | OK. |
| 4 | `LearningProgressBadge` | OK. |
| 5 | On-read | OK. |
| 3a | `EVENTOS_RECURSO_SENSIBLE` | OK; además apaga el flag entero (matiz de RF-24). |
| 2a | `get_umbral_aprendizaje()` por evento | OK. Faltaría decir que al **bajar** el umbral, los usuarios que ya lo superan salen de aprendizaje en su próxima lectura. |

Falta: **3b.** Durante el aprendizaje, el correo de notificación **no** se atenúa (`hybrid_service.py:426`
no mira `en_aprendizaje`). **3c.** El baseline personal empieza a pesar desde el primer evento (`_peso_personal` > 0).

---

## 5. Historias de usuario (criterio por criterio)

"Test auto." = test automático en el repo. "Lectura" = verificable leyendo código. "Manual" = prueba que tendría que correr el autor.

| HU | Criterio | Cobertura | Detalle |
|---|---|---|---|
| HU-01 | c1 evento con uid, tipo, timestamp | Test auto. parcial + lectura | `agent/tests/test_collectors_snapshot.py` (señales), `EventFactory.build` `collectors.py:484-498` sin test propio. **Falta**: test de `EventFactory.build` (campos obligatorios). |
| | c2 buffer y reenvío | Lectura | `event_buffer.py` sin test directo. **Falta**: test de `append_event`/`flush_pending` (orden, TTL, tope y el caso 4xx). |
| | c3 sin contenido/capturas/teclas | Lectura | `collectors.py:484-498`. **Falta**: test que fije las keys permitidas del payload. |
| HU-02 | c1 score 0–100 + nivel | Test auto. | `scripts/run_regression_test.py` (compara contra offline). |
| | c2 decaimiento tras inactividad | Test auto. | `run_regression_test.py` sobre `reports/score_hibrido/ejemplos_decaimiento.csv`. |
| | c3 "ambos modelos" → piso | **Criterio mal escrito** (es OR) + sin test | **Falta**: test unitario de `assign_nivel_con_piso` (iso solo, lstm solo, ambos, ninguno). |
| HU-03 | c1 terminar_y_denegar | Parcial | `agent/tests/test_process_filter.py:156-167` (terminate en dry-run); `test_enforcement_revert.py` (icacls mockeado). **Manual**: `scripts/demo_exfil.py` o `catalogo_acciones.py` con agente real en `DEMO_ROOT`. |
| | c2 confirma a la API | Sin test | **RVV**: con `SCORING_ADMIN_KEY` y agent key configuradas, correr `demo_exfil.py` y revisar el log del agente ("No se pudo confirmar… credencial") o `last_confirmacion_estado` en Redis. **Falta**: test de `_confirmar_accion`. |
| | c3 sin nuevo login | Lectura | No hay ningún código de sesión en el agente. |
| HU-04 | c1 permiso restituido | Test auto. parcial | `test_enforcement_revert.py:31-52` (camino de fallo y no-op); el éxito real de `icacls` es **manual**. |
| | c2 proceso reanudado | Test auto. | `test_enforcement_revert.py:55-120`. |
| | c3 terminado → "no reversible" | **No implementado** | No existe el mensaje. **Falta**: implementación o eliminar el criterio. |
| HU-05 | c1 lista con score, nivel, aprendizaje | Lectura + manual | `UsersListPage.tsx`; el frontend no tiene suite. |
| | c2 eventos recientes con explicación **de cada score** | **No cumple** | Ver RF-09. |
| HU-06 | c1 los eventos siguientes usan los rangos nuevos | Script (sin asserts) | `scripts/demo_umbrales_config.py` (in-process, FAKE_REDIS). **Falta**: test con asserts. |
| | c2 rechazo: solapados, <3/>6, acción de nivel inexistente | Lectura | `config_store.py:88-156`, `schemas.py:184-204`. **Falta**: test de validadores y test del caso inverso (umbrales cambiados con acciones viejas, discrepancia #2). |
| HU-07 | c1 correo con score, nivel, eventos, ≤1 por intervalo | Sin test | **Manual**: SMTP de prueba (por ejemplo `python -m smtpd`/MailHog local), `NOTIF_COOLDOWN_SEC=60`, dos eventos del nivel notificable en <60 s → un correo. **Falta**: test con `smtplib` mockeado. |
| | c2 cambio auditado | Sin test | **Manual**: cambiar un umbral en el dashboard y ver `AuditoriaPage`. |
| HU-08 | c1 persistencia 1–365 + ventana válida | Lectura | `config_store.py:162-213`. |
| | c2 rechazo fuera de rango/formato | Lectura | `config_store.py:178-203`. **Falta**: test de validadores y de `_dentro_de_ventana` (cruce de medianoche). |
| HU-09 | c1 pipeline en proceso aparte | Lectura | `reentrenamiento_scheduler.py:111-135`. **Falta**: test de `debe_reentrenar` (el glosario la describe como "testeada standalone sin I/O", pero en el repo no hay ningún test de esa función). |
| | c2 iguala/mejora → hot-swap sin reinicio | Test auto. parcial | `api/tests/test_reload_artifacts_endpoint.py` (endpoint de recarga); `comparar_y_promover` sin test. |
| | c3 peor → se conserva | Sin test | Y el disco no se conserva (discrepancia #3a). **Falta**: test de `comparar_y_promover` con `history_store` mockeado. |
| HU-10 | c1 historial visible | Lectura + manual | `RetrainingLogForm.tsx`. |
| | c2 carga manual | Lectura | `routes.py:402-412`. |
| HU-11 | c1 alta en aprendizaje | Lectura | RF-23/24. |
| | c2 acción atenuada, nivel igual | Lectura | `hybrid_service.py:359-369`. **Falta**: test. |
| | c3 recurso sensible → política normal | Lectura | `:364-365`. **Falta**: test. |
| HU-12 | c1 indicador eventos/umbral | Lectura | `LearningProgressBadge.tsx`. |
| | c2 umbral 1–1000 aplica desde el siguiente evento | Lectura | `config_store.py:293-310`, lectura por evento. |
| HU-13 | c1 salida automática + desaparece el indicador | Lectura | `LearningProgressBadge.tsx:10`. |
| HU-14 | c1 sin sesión no hay dashboard | Lectura | `App.tsx:87-90`. |
| | c2 config sin admin key → rechazo | Test auto. parcial | `test_reload_artifacts_endpoint.py:33-45` (403 sin key o con key incorrecta, para un endpoint admin). **Falta**: test parametrizado sobre todos los `PUT /config/*`. |
| HU-15 | c1 explicación y motivo persistidos | Test auto. | `api/tests/test_historial_scores_explicacion.py:40`. |
| | c2 no se recalculan tras reentrenar | Test auto. parcial + lectura | El mismo test verifica que se persiste lo del cierre; `get_historial` lee la columna tal cual. |
| HU-16 | c1 consulta y cachea en miss | Test auto. | `test_iam_service.py:36-60`. |
| | c2 IAM caído → evalúa igual | Test auto. | `test_iam_service.py:63`. Keycloak en vivo: **RVV** (`docs/general/setup_keycloak_local_iam.md`). |

---

## 6. Código no documentado en la v7 (código → doc)

**(a) Debería sumarse al documento**

| Elemento | Evidencia | Sugerencia |
|---|---|---|
| Baseline personal por usuario + blend | `personal_baseline_service.py`, `hybrid_service.py:315-342` | En RF-03 (es justamente el "comportamiento habitual de cada usuario" del objetivo). |
| Detección de drift del baseline (auditoría de self-poisoning) + `GET /config/drift-alerts` + tabla `drift_alerts` (`sql/004`) | `drift_service.py`, `routes.py:436-459` | RF nuevo (Baja) o nota en RF-03. **Ninguna vista del dashboard lo consume.** |
| Deduplicación server-side (hash, TTL 6 h) | `dedup_service.py`, `routes.py:136-139` | En RF-02 o RNF-05 (idempotencia). |
| Cobertura `sin_score` (uid IP / cuentas de servicio) | `coverage.py:26-33` | En RF-03. |
| Eventos backdated | `hybrid_service.py:248-291` | Flujo alternativo de CU-01. |
| Ventana temporal y tamaño de body en la ingesta | `schemas.py:14-47`, `main.py:105-132` | En RNF-09. |
| Límite configurable de eventos recientes (`PUT /config/eventos`, 1–200) | `config_store.py:261-284`, `routes.py:462-476` | En RF-16 y RNF-07. Tampoco tiene UI ni auditoría. |
| Destinatarios del correo (`emails_admin`) | `config_store.py:216-234` | En RF-15. |
| Narrativa del correo con Gemini (LLM externo) | `notifications.py:19-26, 160-270` | En RF-15 y RNF-08. |
| Gestión de agent keys (alta/revocación) + `historial_agent_keys` (`sql/008`) | `scripts/manage_agent_key.py` | En RF-02. Es una escritura a Redis/Postgres **fuera de la API**, excepción documentada en CLAUDE.md a la invariante "solo la API escribe". |
| `POST /admin/reload-artifacts` + `scripts/run_reentrenamiento_task.py` | `routes.py:258-274` | En RF-20/21 (variante standalone/AWS). |
| `GET /health`, `/health/ready`, `/health/metrics`, página `/salud` | `routes.py:576-629`, `SystemHealthPage.tsx` | RNF de observabilidad (y RNF-01 ya tiene instrumento). |
| `DELETE /usuarios/{uid}`, `POST /usuarios/{uid}/reset` | `routes.py:229-255` | RF de administración (o tooling, ver b). |
| Página `/alertas` (los 2 niveles más severos + "reconocer" en `sessionStorage`) | `AlertsPage.tsx:15-35` | En RF-16. |
| Login con 2 roles (`admin`/`operador`) | `auth.py:144-172` | En RNF-03 / HU-14. |
| Filtros de ruido del agente (denylist, coalescencia de navegadores, `Debouncer`) | `agent/config.py:74-126`, `collectors.py` | En RF-01 / RNF-02. |
| Hash chain `eventos_crudos` (`sql/007`) + `verify_hash_chain.py`, `backfill_hash_chain.py` | — | Ya está en RNF-09. Falta mencionar el verificador. |

**(b) Tooling interno o de demo, no hace falta documentarlo como RF**

`scripts/demo_exfil.py`, `ensayo_demo_pep.py`, `catalogo_acciones.py`, `demo_umbrales_config.py`,
`caso_*.py`, `demo_narracion.py`, `simulator.py`, `simulate_day_pass.py`, `ensayo_*` (latencia,
concurrencia, hash chain), `smoketest_jsonb_determinism.py`, `export_train_references.py`,
`extract_user_events.py`, `install/uninstall_agent_task.ps1`, `iam_mock/` (test double), flags del
agente `--hora-simulada`, `--dry-run-enforcement` y los overrides de país/`isLocalIP`
(`collectors.py:605-641`), `frontend/src/components/DemoToast.tsx`/`DemoNotificationsProvider.tsx`.

**(c) Código muerto o legacy**

`api/app/security/anonymization.py`, `api/app/security/hmac_integrity.py`, `api/security/crypto.py`
(no importados); `ml_core/` (`main.py`, `travel_logic.py`, "Impossible Travel", fuera del pipeline);
variables de `.env` sin consumidor (`UPSTASH_REDIS_REST_*`, `ISOLATION_FOREST_CONTAMINATION`,
`SCORE_THRESHOLD_ALERT`, `TIME_WINDOW_SECONDS`, `LANL_DATA_PATH`, `INJECTOR_RATE`, según sus propios
comentarios); `ACCION_SUGERIDA` con textos de 4 niveles fijos (`hybrid_service.py:76-81`), que con
niveles custom cae a "Sin descripcion configurada"; `api/tests/__pycache__/test_hybrid_service_5a_ancla_piso*.pyc`
(huérfano de la rama no mergeada).

**Desactualización en la documentación del repo (no en la v7), detectada de paso**

- `CLAUDE.md`, "Testing": lista 5 archivos de test en `api/tests/`, pero hay 7 (`test_health_ready.py`,
  `test_reload_artifacts_endpoint.py`) con 32 tests, y no menciona `agent/tests/` (5 archivos, 47 tests).
- `CLAUDE.md`, "Riesgos": menciona `api/app/main.py` y `legacy/app/`, y **ninguno de los dos existe** en el árbol.
- Glosario `agent_id`: dice que **no** entra a `CAMPOS_HASH`, pero `params` sí entra
  (`dedup_service.py:28`) y `agent_id` viaja dentro de `params` (`collectors.py:494`). O sea, el mismo
  evento reportado por dos agentes **no** se deduplica.
- Comentarios obsoletos: `hybrid_service.py:105` ("W_PERSONAL_MAX=1.0", el valor es 0.7);
  `config_store.py:187-189` (ventana "informativa"); `agent/main.py:18-23` (lista como fuera de alcance
  cola persistente, reintentos y tier propio de key, y los tres existen); `schemas.py:264` (4 forms, son 5).
- `docs/general/estado_casos_de_uso.md` (snapshot del 2026-08-12) y `checklist_cumplimiento_actual_20260827.md`
  siguen declarando RF-24/25 Parcial, RF-13 Parcial por "4 niveles fijos" y la ventana horaria como
  informativa. Los tres quedaron superados por el código.

---

## 7. Diff v6 vs v7

**La v6 no está disponible**: no existe en `docs/requerimientos/` ni en el historial de git
(`git log --all -- 'docs/requerimientos/*'` no devuelve nada; la v7 tampoco está trackeada). No se
pudo hacer el diff RF por RF que pide el Anexo B.

**Sustituto usado**: `docs/general/requerimientos_funcionales_50porciento.md`, que el propio repo
declara "fuente de la verdad para auditorías" (versión del 2026-08-09, alineada a 4 CU). Es la base
de todos los checklists previos. No es la v6, pero sirve para contrastar los puntos del Anexo B:

| Punto del Anexo B | Repo (50 %) | v7 | Qué describe mejor el código |
|---|---|---|---|
| **Numeración RF-03..RF-17** | RF-03 = seguir monitoreando si falla el envío; RF-04 = recuperar historial; RF-05 = score; RF-06 = decaimiento; RF-07 = umbral; RF-08 = acción por nivel; RF-09 = registrar; RF-10 = ejecutar; RF-11 = confirmar; RF-12 = listado; RF-13 = modificar umbral/regla; RF-14 = endpoint dedicado; RF-15 = validar política; RF-16 = aplicar sin reinicio; RF-17 = historial de versiones | Renumerado por completo (RF-03 = score, RF-04 = continuidad+decaimiento, RF-05 = umbrales, RF-06 = piso, RF-07 = acción, RF-08 = catálogo, RF-09 = registro, RF-10 = ejecutar+confirmar, RF-11 = revertir, RF-12 = umbrales en dashboard, RF-13 = cantidad de niveles, RF-14 = acción por nivel, RF-15 = notificaciones, RF-16 = listado, RF-17 = auditoría) | **Diferencia de sustancia**: los mismos IDs apuntan a cosas distintas. Todos los checklists, docstrings (`routes.py:211` "RF-11" = confirmar; `routes.py:279` "RF-09") y el glosario usan la numeración vieja. Hay que decidir cuál rige y hacer un mapeo. |
| RF-03 (v7) vs RF-05 (repo) | "score dinámico aplicando el modelo" | agrega 50/50 y 100 % ISO | v7 es más precisa, pero le falta el blend personal. |
| RF-06 (v7) — piso | no existía como RF propio (implícito en RF-07) | "ambos modelos" | **Ninguna** de las dos: el código es OR. |
| RF-08 (v7) — catálogo | incluido en RF-08 del repo, con los mismos 6 ids | los mismos 6 ids | Coinciden. |
| RF-10/11 (v7) | repo RF-10 ejecutar / RF-11 confirmar (fusionados en v7 RF-10) | v7 RF-11 = revertir (en el repo era RNF-06) | Reorganización, no contradicción. |
| RF-02 | "sin acumularlo en una cola local" | "conservarlos en un buffer local" | **Contradicción directa**; la v7 describe el código actual (`event_buffer.py`). |
| RF-19 | "recopilar… desde el último entrenamiento" (sin anonimización, nota) | igual + nota | Coinciden entre sí; el código exporta todo (ver RF-19). |
| RF-30 | — (no existe en el repo; IAM se documenta en CLAUDE.md como Eje 3/HU-16) | "asociado al evento y consultable" | La v7 sobredeclara (ver RF-30). |
| RNF-02 (título) | Rendimiento, "sondeo con frecuencia configurable" | Eficiencia, "liviano" | El repo es más concreto y verificable (el intervalo configurable existe). |
| RNF-05 | Confiabilidad, "no interrumpir el monitoreo" | Disponibilidad, "no perder eventos ni detenerse" | **El repo describe mejor el código**: el agente no se detiene, pero sí puede perder eventos. |
| RNF-07 | **Escalabilidad**, múltiples usuarios concurrentes con estado independiente | **Configurabilidad** en runtime | Cambio de sustancia. La escalabilidad del repo tiene soporte en código (`update_state` WATCH/MULTI/EXEC, `ensayo_concurrencia_redis.py`) y **desaparece de la v7**. |
| RNF-08 | **Mantenibilidad** (umbrales/reglas/periodicidad sin reinicio) | **Privacidad** | Cambio de sustancia. El contenido del RNF-08 del repo pasó al RNF-07 de la v7. |
| RNF-09 | **Usabilidad** (indicadores color/ícono) | **Integridad** (hash chain) | Cambio de sustancia. La usabilidad **desaparece de la v7** (el código la tiene: `lib/nivelDisplay.ts`, `RiskBadge.tsx`). |
| RNF-10 | Disponibilidad (reentrenamiento aislado) | Aislamiento (mismo contenido) | Coinciden. |
| RNF-12 | Portabilidad: **compatible con Windows** | "proceso nativo sin componentes hosteados" | **El repo describe mejor el código.** |
| Prioridades RF-01..17 | el repo **no tiene columna de prioridad** | Alta/Media asignadas | No hay contra qué contrastar. Las asignó la v7. |
| División HU-01..07 entre épicas | repo: Épica 1 = CU-01, Épica 2 = CU-02 | igual | Coinciden en reparto (el texto de los criterios no se contrastó uno a uno). |

---

## 8. Salidas de pytest / tsc / regresión

Todo corrió con el entorno neutralizado que se describe en la cabecera.

- **`python -m pytest api/tests -q`** → `32 passed, 23 warnings in 37.66s` (warnings de sklearn
  "X does not have valid feature names" y la deprecación de httpx en TestClient).
- **`python -m pytest agent/tests -q`** (con `AGENT_DEMO_ROOT` en el scratchpad, porque los tests de
  `--revert` llaman a `agent_main.main(["--revert"])` y borran los archivos de override de `DEMO_ROOT`)
  → `47 passed in 1.78s`.
- **`npx tsc --noEmit`** (frontend) → exit 0, sin errores.
- **`scripts/run_regression_test.py`**: primer intento con `IAM_PROVIDER=mock` y el mock apagado,
  **abortado a mano**. En Windows, cada conexión rechazada a `127.0.0.1:8002` tarda ~1 s, y como las
  fallas no se cachean (RF-29), el replay avanzaba ~1 evento/s (inviable para 59 000 eventos).
  Relanzado con `IAM_PROVIDER=azure_ad`, el stub que levanta `NotImplementedError` al instante y el
  fail-safe convierte en `(None, None)`; no cambia el score. Resultado:

REGRESSION_RESULT_PLACEHOLDER

---

## 9. Preguntas para el autor

1. **Numeración**: ¿rige la numeración de la v7 o la de `requerimientos_funcionales_50porciento.md`?
   Los checklists, los docstrings (`routes.py:211` "RF-11" = confirmar acción) y el glosario usan la vieja.
2. **Regla de piso**: ¿la intención es OR (como el código y el JSON) o AND (como la v7)? Si es OR, solo
   cambia la v7. Si es AND, cambia el código y hay que re-evaluar con regresión.
3. **Default de `notif_niveles`** = solo `medio` notifica, y `alto`/`critico` no. ¿Es intencional? Parece
   invertido respecto de la intuición ("preserva el comportamiento previo", `schemas.py:253-254`).
4. **Gemini**: ¿se acepta que uid, eventos y explicación salgan a un proveedor LLM externo? Si sí,
   ¿se documenta en RNF-08? Si no, ¿se desactiva o se anonimiza?
5. **Métrica de promoción ISO** = tasa de anomalías en test. Con `contamination` fijo esa tasa es casi
   constante por construcción. ¿Es un criterio de calidad significativo o conviene declararlo como limitación?
6. **Modelo rechazado en disco** (discrepancia #3a): ¿se acepta y se documenta, o el pipeline debería
   escribir en una carpeta de staging?
7. **CU-03 3a**: ¿el comportamiento deseado es "reintentar en el próximo ciclo" (doc) o "esperar el
   período completo" (código)?
8. **Confirmación del agente (RF-10)**: ¿baja `confirmar-accion` al tier agente o se declara la limitación?
   (Ya estaba abierta en CLAUDE.md.)
9. **RF-30**: ¿alcanza "contexto IAM vigente del usuario" o se quiere historizar por evento
   (por ejemplo, dentro de `eventos_crudos.payload` o en `historial_scores`)?
10. **Notificaciones durante el aprendizaje**: ¿deberían atenuarse como la acción?
11. **`en_aprendizaje` se apaga con un evento sensible**: ¿debería el dashboard mostrar el progreso
    igual (el flag de acción y el flag de UI son hoy el mismo)?
12. **RNF-07 Escalabilidad y RNF-09 Usabilidad del documento del repo**: ¿se descartaron a propósito en
    la v7 o se perdieron en la reconstrucción?
13. **Rama `feature/iam-adapter-keycloak`**: no es ancestro de HEAD, pero su contenido (Keycloak) está
    en el código. ¿Se integró por otro camino (squash/cherry-pick)? Solo para dejar clara la trazabilidad.
14. **Working tree**: al empezar esta sesión, `git status` mostraba `.claude/settings.json` modificado y
    `docs/requerimientos/` sin trackear, y ninguno de los dos cambios es de esta auditoría. ¿El `.docx`
    se va a versionar?

---

## 10. Acciones propuestas (ninguna ejecutada)

### Corregir el documento (v7 → v8)

| Prioridad | Acción |
|---|---|
| Alta | RF-06, HU-02 c3: "cualquiera de los dos modelos" (salvo que la pregunta 2 decida AND). |
| Alta | Decidir la numeración (pregunta 1) y agregar un anexo de mapeo v7 ↔ numeración del repo. |
| Alta | RF-09, HU-05 c2: reescribir según §2 (snapshot + recientes + cierre diario). |
| Alta | RF-18: quitar "la ventana horaria es informativa". |
| Alta | CU-03 3a: describir el comportamiento real (fila de fallo + espera del período), o marcarlo como pendiente de código. |
| Alta | RNF-05: reemplazar "no perder eventos" por los límites reales (TTL 3 h, tope 20 000, 180/min). |
| Media | RF-03: mencionar el baseline personal y `sin_score`. |
| Media | RF-01: precisar lo que se captura (sin lecturas, carpetas vigiladas, red de procesos marcados). |
| Media | RF-10, RF-13, RF-15, RF-17, RF-30: pasar a Parcial con la limitación textual de §2. |
| Media | RF-21: "ambos modelos"; métricas concretas; limitación de artefactos en disco. |
| Media | RF-19, RF-22: "todos los eventos crudos" / "eventos acumulados". |
| Media | RNF-01, RNF-02, RNF-10: adoptar los criterios numéricos de §3. |
| Media | RNF-09: "validación de esquema" (sin "estricta") y mencionar el verificador. |
| Media | RNF-12: volver a "compatible con Windows". |
| Media | Evaluar reincorporar Escalabilidad y Usabilidad (pregunta 12). |
| Media | CU-01/CU-02/CU-03/CU-04: sumar los flujos alternativos de §4 y corregir el orden de los pasos 2, 5 y 7 de CU-01. |
| Baja | HU-04 c3: quitarla o reformularla ("la reversión no aplica a procesos terminados"), salvo que se implemente. |
| Baja | Sumar al documento los elementos (a) de §6 (drift, dedup, `/config/eventos`, Gemini, agent keys, health). |
| Baja | Actualizar el resumen: RF 21/9, RNF 4/7/1/1. |

### Corregir el código (sesiones aparte, con decisión del autor)

| Prioridad | Acción | Riesgo / validación |
|---|---|---|
| Alta | `PUT /config/umbrales`: validar que `acciones` y `notif_niveles` vigentes sigan cubriendo exactamente los niveles nuevos (o aceptar un `PUT` combinado). Alternativa defensiva: fallback en `hybrid_service.py:365/369` ante un nivel sin acción. | Test de validador + `run_regression_test.py`. |
| Alta | Agente: no bufferizar 4xx, o descartarlos con log y seguir el flush (`agent/main.py:191-201`, `event_buffer.py:95-107`). | Test nuevo en `agent/tests/`. |
| Alta | Pipeline de reentrenamiento: escribir los artefactos en staging y copiarlos a `scripts/models/` solo si se promueve, o respaldar y restaurar ante un rechazo. | Toca CU-03. Validar con una corrida real (confirmar antes, CLAUDE.md). |
| Media | Cachear también las fallas IAM con TTL corto (por ejemplo 60 s) para no pagar el timeout en cada evento. | `test_iam_service.py`. |
| Media | Mover el registro de auditoría al propio `PUT /config/*` del lado API (atómico, cubre también las llamadas directas). | Quitar el `recordAuditEntry` del frontend en el mismo cambio. |
| Media | Exponer `last_confirmacion_*` en `GET /usuarios/{uid}/score` y en el detalle (RF-10/CU-01 6a) y resolver el tier de `confirmar-accion`. | — |
| Media | CU-03 3a: si se elige "reintentar en el próximo ciclo", no contar como "último" una fila de fallo en `get_ultimo_reentrenamiento`. | — |
| Baja | Tests faltantes de §5 (validadores de config, `assign_nivel_con_piso`, `debe_reentrenar`, `comparar_y_promover`, `EventFactory.build`, `event_buffer`). | Sin cambio de comportamiento. |
| Baja | Comentarios obsoletos (`hybrid_service.py:105`, `config_store.py:187-189`, `agent/main.py:18-23`, `schemas.py:264`) y actualizar `CLAUDE.md` (tests, `api/app/main.py`/`legacy/` inexistentes, dedup y `agent_id`). | Trivial. |
| Baja | Ofrecer UI para agregar o quitar niveles (RF-13), solo si se mantiene la redacción "desde el dashboard". | — |
