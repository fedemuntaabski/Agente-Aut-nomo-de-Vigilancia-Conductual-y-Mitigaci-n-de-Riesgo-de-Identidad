# Verificación CU-04 e integración IAM — Alta de usuario, aprendizaje y adaptador IAM

> **Tipo**: verificación de solo lectura contra el código **actual**. No se modificó código, config ni datos. Los casos borde se ejecutaron con un script efímero fuera del repo contra la API in-process (`SCORING_FAKE_REDIS=1`, escrituras a Postgres neutralizadas, sin SMTP ni Gemini), sin tocar Redis/Postgres reales. El único archivo nuevo es este.
> **Rama / HEAD**: `fix/cu02-seguimiento` / `795dbd2`.
> **Documento verificado**: `docs/requerimientos/Requerimientos_CasosDeUso_HistoriasUsuario_v7.docx` (texto de RF-23..RF-30, CU-04 y HU-11/12/13/16 extraído del .docx).
> **Alcance**: CU-04 (flujo principal 1–5 y alternos 2a y 3a); RF-23 a RF-30; HU-11, HU-12, HU-13 y HU-16; Keycloak.
> **Convención de veredictos**: **Implementado** / **Parcial** / **No implementado** / **RVV** (requiere verificación en vivo: Keycloak real).
> **Tipos de divergencia**: **RI** redacción del doc incorrecta · **DD** doc desactualizado/incompleto · **CI** código incompleto respecto del requisito · **BUG** defecto de código · **INC** inconsistencia menor.
> Rutas relativas a la raíz del repo.

---

## 1. Resumen

| Ítem | Doc v7 | Verificado hoy | Nota corta |
|---|---|---|---|
| RF-23 | Implementado | **Implementado** | Alta implícita al primer evento: no hay registro de usuarios, `load_state` devuelve un estado por defecto y `update_state` lo persiste. Sin intervención del admin. |
| RF-24 | Implementado | **Implementado** | Default 20, rango 1–1000 validado en la API (400 fuera de rango), runtime-editable, leído por evento. Borde: el evento nº `umbral` ya sale de aprendizaje. `true` se acepta y guarda como 1 (BUG-2). Cambiar el umbral mueve también el peso del baseline personal (DD-5). |
| RF-25 | Implementado | **Implementado** (con matices) | Se atenúa solo `accion_id` (→ `alertar`); `nivel_sugerido` queda intacto en la respuesta y en lo persistido. **No** se atenúan: el texto `accion_sugerida` (CI-1), el correo de notificación (DD-4). "Recurso sensible" = 4 tipos de evento de archivo, constante fija, no configurable (CI-2). |
| RF-26 | Implementado | **Implementado** | El badge usa `en_aprendizaje` tal cual lo manda la API; eventos/umbral solo para texto y barra. |
| RF-27 | Implementado | **Implementado** | Estado derivado on-read, sin job. El badge devuelve `null` al salir. |
| RF-28 | Implementado — Keycloak sin validación en vivo | **Implementado** (Keycloak: **RVV**) · **DOC DESACTUALIZADO** | Adaptador `IAMProvider` seleccionable por `IAM_PROVIDER`. **Hoy son Mock y Keycloak; el stub de Azure AD se eliminó (`d40e059`) y el doc v7 aún lo menciona (DD-1).** Timeout 1,0 s medido (~1,02 s en caché miss). Default `none`: sin configurar, no se consulta ningún IAM. |
| RF-29 | Implementado | **Implementado** | TTL de éxito 1800 s y fail-safe verificados en vivo y con tests. Las fallas ahora **sí** se cachean (60 s): lo que decía la auditoría v7 ya no vale. |
| RF-30 | Implementado | **Parcial** | El contexto IAM **no queda asociado al evento**: se guarda un único `role/department` por usuario (el último), expuesto en `POST /eventos` y `GET /usuarios/{uid}/score`. No está en `eventos_crudos`, eventos recientes, historial, lista de usuarios ni correo (DD-3). |
| HU-11 | — | c1 ✔ · c2 ✔ (test: ninguno) · c3 ✔ (con matices) | |
| HU-12 | — | c1 ✔ · c2 ✔ | Sin test de la API que ejercite el aprendizaje en sí. |
| HU-13 | — | c1 ✔ | Sale al evento nº `umbral`; el badge nunca muestra `umbral/umbral`. |
| HU-16 | — | c1 ✔ · c2 ✔ | Probado con tests y en vivo con provider simulado. Keycloak real: **RVV**. |
| CU-04 2a | — | **Implementado** | Aplica desde el evento siguiente. Subir el umbral **reingresa** a aprendizaje a quien ya salió; bajarlo saca a quien ya lo superaba. |
| CU-04 3a | — | **Implementado** (con matiz) | Sensible → política normal. Además apaga el flag `en_aprendizaje` entero. |
| Keycloak | "validación en vivo registrada" pendiente | **RVV** | Sin evidencia de corrida real en el repo; solo tests con HTTP mockeado. No hay Keycloak ni mock IAM escuchando en esta máquina. |

> **Seguimiento (rama `fix/cu04-verificacion`)**: §1 a §6 describen el código a `795dbd2`. La resolución de cada divergencia (corregida, decisión de diseño o descartada) está en **§7**.

**Suite**: API **179/179** pasan (`.venv` del proyecto, `cd api && pytest tests`). Agente no ejecutada (fuera de alcance). Ningún test de la API cubre la atenuación de acción ni la transición de aprendizaje (ver §5).

---

## 2. Flujo CU-04 paso a paso

| Paso (doc v7) | Frontend | API | Observación |
|---|---|---|---|
| **Disparador.** Llega el primer evento de un uid no registrado | — (lo envía el agente, `POST /eventos`) | `post_evento` (`api/app/scoring/routes.py:178-196`) → `process_event` (`hybrid_service.py:226`) | No existe "registro de usuarios". "No registrado" = no hay key `scoring:{uid}` en Redis. |
| **1.** La API detecta que el usuario no existe y crea su estado | — | `_deserialize(None)` devuelve `UserScoringState()` (`redis_state.py:383-385`); `update_state` lo persiste (`:480-512`); `total_events += 1` (`hybrid_service.py:245`) | **Ejecutado**: uid nuevo → 200, `total_events=1`, `en_aprendizaje=True`; aparece en `GET /usuarios`. El alta es un efecto lateral del primer evento, no una operación. |
| **2.** Queda "en aprendizaje" según el umbral | — | `UserScoringState.en_aprendizaje(umbral, es_sensible)` = `total_events < umbral` (`redis_state.py:265-276`); umbral desde `config_store.get_umbral_aprendizaje()` (`config_store.py:320-324`, default 20) | Derivado on-read, no persistido. Se calcula en cada evento (`hybrid_service.py:392-394`) y en cada lectura (`routes.py:210-214` y `:383-386`). |
| **3.** Se evalúa normal, la acción se atenúa | — | `hybrid_service.py:374-384`: nivel calculado primero; `accion_id` = `alertar` si `total_events < umbral`, salvo evento sensible | **Ejecutado**: con todos los niveles mapeados a `terminar_y_denegar`, un evento `app_enabled` de uid nuevo devuelve `nivel_sugerido=critico` y `accion_id=alertar`. El agente actúa solo por `accion_id` (`agent/enforcement.py:131-139`). |
| **4.** El dashboard muestra al usuario en aprendizaje con su progreso | `LearningProgressBadge` en la lista (`UsersListPage.tsx:103`) y en el detalle (`UserScoreCard.tsx:64`, `UserDetailPage.tsx:85-87`); poll 2 s (`lib/queryConfig.ts:1`) | `GET /usuarios` (`routes.py:365-391`) y `GET /usuarios/{uid}/score` (`:199-251`) exponen `en_aprendizaje`, `total_events`, `umbral_aprendizaje` | El front no recalcula nada (RF-26). |
| **5.** Al alcanzar el umbral pasa a monitoreo normal | El badge devuelve `null` si `!enAprendizaje` (`LearningProgressBadge.tsx:10`) | Mismo cálculo derivado; sin job ni trigger | **Ejecutado** con umbral 3: eventos 1 y 2 → `en_aprendizaje=True`; evento **3** → `False` y `accion_id` vuelve al mapeo. Es decir, sale **al llegar** al umbral (el badge muestra 1/3 y 2/3, nunca 3/3). |
| **2a.** El admin modifica el umbral: aplica desde el evento siguiente | `AprendizajeThresholdForm.tsx` (valida 1–1000 en el cliente, `:18-24`) → `PUT /config/aprendizaje` | `put_config_aprendizaje` (`routes.py:557-569`) → `set_umbral_aprendizaje` (`config_store.py:327-337`); lectura por evento sin caché (`hybrid_service.py:246`) | Ver §3 RF-24 para qué pasa con usuarios ya por encima o por debajo. |
| **3a.** Evento sobre recurso sensible → política normal sin atenuación | — | `EVENTOS_RECURSO_SENSIBLE` (`hybrid_service.py:171`); `hybrid_service.py:379-380` y `redis_state.py:274-275` | **Ejecutado**: mismo uid en aprendizaje, `file_created` → `accion_id=terminar_y_denegar` y `en_aprendizaje=False`. |

---

## 3. Tablas por requerimiento

### RF-23 — Alta automática al primer evento

| Aspecto | Veredicto | Evidencia |
|---|---|---|
| Sin intervención del admin | **Implementado** | No hay endpoint ni paso de alta. `load_state` → `_deserialize(None)` → `UserScoringState()` (`redis_state.py:383-385, 411-412`); `update_state` hace WATCH/MULTI/EXEC y escribe la key (`:480-512`). |
| Estado inicial en aprendizaje | **Implementado** | `total_events=0` → tras el primer evento `1 < 20`. Ejecutado: `en_aprendizaje=True`, `motivo` "Usuario en período de aprendizaje (acción ablandada)". |
| Aparece en el dashboard | **Implementado** | `list_uids()` lo incluye; `GET /usuarios` lo devuelve. |
| Excepción: uid de tipo IP | **BUG-1** | `uidType=ipaddress` entra por la rama `sin_score` (`hybrid_service.py:248-251`) y **no** actualiza `continuity` ni `last_cobertura`. Ejecutado: `POST /eventos` responde `en_aprendizaje=False`, pero `GET /usuarios` lo lista con `en_aprendizaje=True`, `ultima_actividad=null`, y `GET /usuarios/{uid}/score` devuelve **404**. Misma situación para quien supere `SERVICE_ACCOUNT_VOLUME_THRESHOLD`. |
| Validación del uid | Observación | `EventoIn._validate_uid` rechaza vacíos, `\n\r\t` y prefijos/sufijos reservados (`schemas.py:50-61`). |

### RF-24 / HU-12 — Umbral por defecto 20, rango 1–1000, modificable en runtime

| Aspecto | Veredicto | Evidencia |
|---|---|---|
| Default 20 | **Implementado** | `UMBRAL_APRENDIZAJE_DEFAULT = 20` (`config_store.py:315`); `GET /config/aprendizaje` sin configurar devuelve 20. |
| Rango 1–1000 **en la API** | **Implementado** | Lo valida `config_store._validate_umbral_aprendizaje` (`:332-337`), no pydantic (`schemas.py:261-267` solo tipa `int`); el PUT lo traduce a 400 (`routes.py:566-568`). El front valida igual (`AprendizajeThresholdForm.tsx:18-24`) pero no es necesario. |
| Modificable en runtime | **Implementado** | Persistido en Redis (`scoring:config:umbral_aprendizaje`, sin TTL), `require_admin_key` (`routes.py:557`), auditado (`_auditar("aprendizaje", …)`, `:569`). Test: `test_auditoria_api.py:146-174`, auth en `test_config_auth_y_validacion.py:38`. |
| 2a: aplica desde el evento siguiente | **Implementado** | `get_umbral_aprendizaje()` se llama dentro de `_mutate` en cada evento (`hybrid_service.py:246`); sin `lru_cache` ni variable de módulo. Ejecutado: PUT entre dos `POST /eventos` y el segundo ya usa el valor nuevo. |

Resultados **ejecutados** (`PUT /config/aprendizaje`):

| Valor | Status | Respuesta |
|---|---|---|
| 0 | 400 | `umbral_usuario_nuevo_total_events debe estar entre 1 y 1000 (recibido: 0)` |
| 1 | 200 | 1 |
| 1000 | 200 | 1000 |
| 1001 | 400 | `… entre 1 y 1000 (recibido: 1001)` |
| -5 | 400 | `… (recibido: -5)` |
| 20.5 | 422 | pydantic `int_from_float` |
| `"abc"` | 422 | pydantic `int_parsing` |
| `null` | 422 | pydantic `int_type` |
| `true` | **200** | **guarda 1** (BUG-2: pydantic convierte `bool`→`int`; `GET` devuelve 1) |

Tras un 400 el `GET /config/aprendizaje` conserva el valor anterior (20): se valida antes de escribir.

**Qué pasa con usuarios que ya están más allá o más acá del nuevo umbral** (ejecutado, uid con 4 eventos, umbral 3→10→1):

| Cambio | Efecto | Evidencia |
|---|---|---|
| **Subir** el umbral por encima de `total_events` (3 → 10) | El usuario **vuelve a aprendizaje**: `GET /score` pasa de `en_aprendizaje=False` a `True` y el siguiente evento sale con `accion_id=alertar`. No existe un estado "graduado" persistido: es solo `total_events < umbral`. | `redis_state.py:276`. |
| **Bajar** el umbral por debajo de `total_events` (10 → 1) | Sale de aprendizaje en la **próxima lectura** (no hace falta un evento): `GET /score` pasa a `en_aprendizaje=False`. | ídem. |
| Entre el cambio y el próximo evento | **INC-1**: `en_aprendizaje` (derivado) refleja el umbral nuevo de inmediato, pero `accion_id`/`motivo` del último snapshot siguen siendo los del evento anterior. Ejecutado: tras subir a 10, `GET /score` muestra `en_aprendizaje=True` con `accion_id=terminar_y_denegar`; tras bajar a 1, `en_aprendizaje=False` con `accion_id=alertar`. Se corrige solo con el evento siguiente. | `routes.py:210-214` vs `:240`. |
| **DD-5**: efecto lateral sobre el score | El mismo umbral es `N_MIN` del blend con el baseline personal: `_peso_personal = min(total_events/umbral, 1) * 0.7` (`hybrid_service.py:126-127, 330`). Cambiar el umbral cambia el **score numérico** de los usuarios, no solo la atenuación. v7 no lo menciona. | Documentado en CLAUDE.md (`personal_baseline`); no en v7. |

Borde: `total_events` ya está incrementado cuando se compara, así que con umbral `N` los eventos `1..N-1` están en aprendizaje y el evento `N` ya se trata normal. Con umbral 1 nadie está nunca en aprendizaje. v7 dice "hasta acumular un umbral": consistente, pero conviene precisar "al alcanzarlo" (RF-27 lo dice así).

### RF-25 / HU-11 — Se atenúa la ACCIÓN, no el nivel informado

| Aspecto | Veredicto | Evidencia |
|---|---|---|
| Qué significa "atenuar" | **Implementado** | Forzar `accion_id = "alertar"` (`ACCION_USUARIO_NUEVO`, `hybrid_service.py:96`) mientras `total_events < umbral` (`:381-382`). Mismo valor que `ACCION_SIN_MAPEO`. |
| `nivel_sugerido` intacto en la respuesta | **Implementado** | El nivel se calcula en `:374-377`, antes de la rama de acción, y no se modifica. **Ejecutado**: aprendizaje con `nivel_sugerido=critico`, `accion_id=alertar`. |
| `nivel_sugerido` intacto en lo persistido | **Implementado** | `state.last_nivel_sugerido = nivel_sugerido` (`:398`) y `push_recent_event` guarda `nivel_sugerido` real (`:426-433`); `GET /score` y `eventos-recientes` lo devuelven sin cambios (ejecutado). |
| Qué se persiste de la acción | Observación | Se persiste la acción **ya atenuada**: `state.last_accion_id = "alertar"` (`:401`) y `accion_id` del evento reciente (`:431`). No queda registrado qué acción habría correspondido sin la atenuación. |
| Qué recibe el agente | **Implementado** | `accion_id` en la respuesta; el agente ejecuta por `accion_id` y solo cae al nivel si falta (`agent/enforcement.py:131-139`). El `nivel` que ve es el real. |
| Texto `accion_sugerida` | **CI-1** | `ACCION_SUGERIDA[nivel]` (`:76-81, 378`) **no** se atenúa. Ejecutado: `accion_id=alertar` junto a `accion_sugerida="Alerta inmediata y restriccion preventiva de permisos hasta revision."`. El historial diario guarda ese texto (`historial_scores.accion_sugerida`), no el `accion_id`. |
| Correo de notificación | **DD-4** | El gate es solo `notif_niveles[nivel]` (`:441`); no mira `en_aprendizaje`. Un usuario en aprendizaje con nivel que notifica manda correo igual. |
| `motivo` | Observación | Agrega "Usuario en período de aprendizaje (acción ablandada)" solo cuando el flag está activo (`construir_motivo`, `:149-159`). |

**Recurso sensible — cómo se define, de dónde sale, si es configurable** (HU-11 c3, CU-04 3a):

| Pregunta | Respuesta | Evidencia |
|---|---|---|
| Definición | Eventos cuyo `type` ∈ `{file_created, file_written, file_renamed, file_deleted}`. Procesos, apps vigiladas y red **nunca** son sensibles. | `EVENTOS_RECURSO_SENSIBLE`, `hybrid_service.py:171`. |
| De dónde sale la lista | Constante literal en el código de la API. Origen conceptual: el único colector de archivos del agente vigila **exclusivamente** `DEMO_ROOT/confidencial` (`agent/config.py:43-44`), así que "evento de archivo" equivale a "evento sobre la carpeta confidencial". Comentario justificativo en `hybrid_service.py:161-170` y `docs/general/accion1_excepcion_recurso_y_ruido_fondo.md`. | |
| ¿Configurable? | **No.** Ni env var, ni Redis, ni API, ni dashboard. Cambiarla requiere editar código y reiniciar. v7 dice "recursos sensibles" como si fuera un concepto del dominio (CI-2). | grep de `EVENTOS_RECURSO_SENSIBLE`: solo `hybrid_service.py` y `routes.py` (importa la constante). |
| Cómo decide la API | **Solo por `event["type"]`.** `EventoIn` no trae categoría ni ruta del recurso. Cualquier cliente que envíe `type=file_*` obtiene la política normal; la API confía en el tipo que reporta el agente. | `schemas.py:21-30`. |
| Efecto | La excepción es más amplia que la acción: `en_aprendizaje()` devuelve `False` directo para un evento sensible (`redis_state.py:274-275`), así que se apaga **el flag entero**, no solo la atenuación. | Ejecutado: uid con 2 eventos, 2.º `file_created` → `en_aprendizaje=False`. |
| Efecto en el dashboard | Las lecturas (`GET /score`, `GET /usuarios`) evalúan la excepción con `continuity.last_type` (`routes.py:211-214, 383-386`): un usuario de 3 eventos puede verse como "no en aprendizaje" mientras su último evento fue de archivo, y volver a verse en aprendizaje después de un evento de proceso. | Coincide con el matiz de la auditoría v7 (RF-24). |

### RF-26 / HU-12 c1 — Indicador de eventos acumulados sobre el umbral, estado desde la API

| Aspecto | Veredicto | Evidencia |
|---|---|---|
| Muestra `eventos/umbral` | **Implementado** | `En aprendizaje ({totalEvents}/{umbral})` + barra (`LearningProgressBadge.tsx:17-20`). |
| Consume el estado de la API | **Implementado** | La visibilidad depende de `enAprendizaje` tal cual (`:10`); `totalEvents/umbral` solo alimentan el texto y el porcentaje (`:12`). Campos del schema: `en_aprendizaje`, `total_events`, `umbral_aprendizaje` (`types/schemas.ts:23-25, 41-43`). Cero lógica de negocio en el front. |
| Dónde aparece | Lista (`UsersListPage.tsx:103`) y tarjeta de detalle (`UserScoreCard.tsx:64`). | |
| Refresco | Poll 2 s (`lib/queryConfig.ts:1`). | |

### RF-27 / HU-13 — Transición automática, el indicador desaparece

| Aspecto | Veredicto | Evidencia |
|---|---|---|
| Automática | **Implementado** | Sin job ni trigger; se recalcula en cada evento y cada lectura. |
| Indicador desaparece | **Implementado** | `if (!enAprendizaje) return null` (`LearningProgressBadge.tsx:10`), ≤2 s por el poll. |
| Momento de la salida | Observación | Al **recibir** el evento nº `umbral` (ejecutado con umbral 3: ev3 → `False`). El `total_events` mostrado nunca iguala al umbral mientras el badge es visible. |
| Reversible | Observación | Es reversible si sube el umbral (ver RF-24). La postcondición de v7 ("historial suficiente y política completa") se cumple solo mientras el umbral no cambie. |

### RF-28 / HU-16 — Adaptador `IAMProvider` seleccionable por configuración

| Aspecto | Veredicto | Evidencia |
|---|---|---|
| Interfaz | **Implementado** | `IAMProvider` (Protocol, método único `resolve(uid) -> (role, department)`), `iam_providers.py:38-43`. Cada provider hace solo la llamada cruda y levanta si falla; no cachea ni traga excepciones. |
| Implementaciones | **Mock y Keycloak** | `MockIAMProvider` (`:60-70`, `GET {IAM_MOCK_URL}/Users/{uid}`), `KeycloakIAMProvider` (`:141-170`, client-credentials + Admin REST API, `role`/`department` desde atributos custom, desenvuelve listas). |
| **Azure AD** | **DOC DESACTUALIZADO** | **v7 RF-28 dice "implementaciones Mock, Keycloak y un stub de Azure AD" y el control de cambios dice "RF-28 actualizado: patrón adaptador, Keycloak y stub de Azure AD". El stub se eliminó en `d40e059 chore: elimina stub AzureADIAMProvider`.** El docstring actual lo aclara (`iam_providers.py:17-21`: "Azure AD NO esta implementado") y `IAM_PROVIDER=azure_ad` hoy es un valor **desconocido** (ejecutado: `get_iam_provider()` → `ValueError: IAM_PROVIDER desconocido: 'azure_ad'`, tragado por el fail-safe; el evento sigue dando 200 sin rol). El texto correcto es "implementaciones Mock y Keycloak; Azure AD queda descrito como extensión futura". |
| Selección por configuración | **Implementado** | `IAM_PROVIDER` (env var) ∈ `mock` \| `keycloak` \| `none`; default `none` si falta o está vacío (`iam_providers.py:175`). Singleton lazy (`get_iam_provider`, `:180-189`). **Se lee al importar el módulo**: cambiarlo exige reiniciar la API. |
| Default `none` | Observación | Con `none`, `resolver_rol_departamento` devuelve `(None, None)` sin tocar cache ni provider (`iam_service.py:65-66`). En la configuración por defecto, `role`/`department` son siempre `null`. `infra/user_data.sh.tftpl:94-95` tampoco fija `IAM_PROVIDER`. |
| **Timeout corto en caché miss** | **Confirmado** | `IAM_TIMEOUT_SEC = 1.0` (`iam_providers.py:57`) y `KEYCLOAK_TIMEOUT_SEC = 1.0` (`:86`). **Medido**: contra `http://127.0.0.1:1` (puerto cerrado) y `http://10.255.255.1:8002` (no ruteable) el `POST /eventos` tardó **1018 ms y 1019 ms** con 200 y `role=null`. Keycloak puede pagarlo dos veces (token + query, ~2 s de peor caso; el token tiene su propio cache, `:97-138`). Es síncrono e inline en `process_event` (`hybrid_service.py:454-467`), fuera de `_mutate`. La respuesta al agente espera al IAM, pero la decisión de enforcement ya está tomada. |
| Config errónea queda silenciosa | **INC-4** | Un `IAM_PROVIDER` mal escrito no falla al arrancar: cada uid loguea un warning y cachea la falla 60 s. Ni `IAM_PROVIDER` ni `KEYCLOAK_*` aparecen en `.env.example`/infra (grep sin resultados). |
| Tests | Cobertura parcial | `test_iam_providers.py` (dispatch mock/keycloak/none/desconocido, singleton, desempaquetado de listas, atributo faltante, usuario inexistente, Admin API caída que propaga, cache y renovación del token) y `test_iam_service.py`. Todo con HTTP mockeado. |

Otros documentos con el mismo desfase de Azure AD: `docs/general/hu16_iam_adapter_keycloak.md` (título y "Tarea C") y `docs/general/auditoria_requerimientos_v7_20260928.md` (fila RF-28, que además cita líneas de `iam_providers.py` que ya no existen).

### RF-29 / HU-16 — Cache TTL 30 min y fail-safe

| Aspecto | Veredicto | Evidencia |
|---|---|---|
| TTL de éxito 30 min | **Implementado** | `IAM_CACHE_TTL_SECONDS = 1800` (`iam_service.py:41`), epoch-en-valor (`:49-61`). **Ejecutado** con el reloj adelantado: a 1799 s sigue cacheado (sin llamar al provider); a 1801 s expira y reconsulta. |
| Cache hit no llama al provider | **Implementado** | Test `test_cache_hit_no_llama_al_provider`. |
| Cache miss consulta y cachea | **Implementado** | Test `test_cache_miss_llama_al_provider_y_cachea` (segunda llamada: `calls == 1`). |
| Fail-safe: IAM caído → el scoring sigue | **Implementado** | `try/except Exception` → `(None, None)` (`iam_service.py:72-77`) más un segundo `try/except` en `process_event` (`hybrid_service.py:455-458`). **Ejecutado**: provider que levanta `requests.Timeout` → `POST /eventos` 200, `role=null`, `department=null`, `nivel_sugerido` y `accion_id` idénticos al caso con IAM (`critico`/`alertar`). |
| Cache de fallas | **Cambió respecto de la auditoría v7** | Una falla se cachea como `(None, None)` con `IAM_FAIL_CACHE_TTL` (60 s, `iam_service.py:42, 76`). **Ejecutado**: primer evento con IAM caído ~1019 ms; el segundo, 12 ms. La auditoría v7 (`auditoria_requerimientos_v7_20260928.md`, fila RF-29) dice lo contrario ("las fallas no se cachean") y está desactualizada. |
| ¿Hay test que simule la caída? | **Sí, a nivel de servicio y de provider; no de endpoint** | `test_provider_levanta_excepcion_devuelve_none_none_sin_propagar` (`test_iam_service.py:72`), `test_falla_se_cachea_con_ttl_corto_y_reintenta_al_vencer` (`:99`), `test_mock_provider_resolve_network_error_propaga` y `test_keycloak_provider_admin_api_caida_propaga` (`test_iam_providers.py`). **Falta** un test a través de `POST /eventos` que verifique 200 con el IAM caído, uno que fuerce la expiración del TTL de 30 min y uno con un timeout real (hoy todo es mockeado). Lo hecho en esta verificación cubre los tres de forma efímera. |
| Una falla pisa el rol conocido | **INC-3** | Si el éxito vence y el IAM está caído, `_mutate_iam` escribe `None` en `last_role/last_department` (`hybrid_service.py:460-465`). **Ejecutado**: usuario con `Analista/Seguridad`, el IAM cae → `POST` y `GET /score` devuelven `role=null`. Se pierde el último valor conocido hasta que el IAM responda (≥60 s). No hay "stale-while-error". |

### RF-30 — El contexto IAM queda asociado al evento y es consultable

| Dónde | ¿Está el rol/departamento IAM? | Evidencia |
|---|---|---|
| Respuesta de `POST /eventos` | **Sí** (`role`, `department` del momento) | `hybrid_service.py:466-467`; `EventoScoreOut` (`schemas.py:106-107`). |
| `GET /usuarios/{uid}/score` | **Sí**, el último valor del usuario | `state.last_role/last_department` (`redis_state.py:256-257`) → `routes.py:249-250`. Ejecutado. |
| Dashboard | **Sí, solo en el detalle** | `UserScoreCard.tsx:55-57` (`role · department`) desde `UserDetailPage.tsx:90`. |
| Lista `GET /usuarios` | **No** | `UsuarioResumen` no tiene los campos (`schemas.py:110-119`). Ejecutado. |
| Eventos recientes | **No** | `EventoRecienteItem` (`schemas.py:157-170`); ejecutado: keys `timestamp, tipo, risk_score_hibrido, nivel_sugerido, accion_id, detalle`. |
| `eventos_crudos` (Postgres) | **No** | El payload es `EventoIn.model_dump()` (`history_store.py:403-422`); su `role` es el que reporta el agente (siempre `None`), distinto del rol IAM. Ejecutado: `role=None`. |
| `historial_scores` / correo | **No** | `history_store.py` y `notifications.py` no mencionan rol ni departamento (0 coincidencias). |
| Dedup | Observación | Un reintento duplicado devuelve la respuesta cacheada, con el rol de aquel momento (`routes.py:186-188`). |

**Veredicto: Parcial.** v7 dice "asociado al evento evaluado y disponible para su consulta". Lo que existe es el **contexto vigente del usuario**, sobrescrito en cada evento, entregado en la respuesta de ese evento y consultable por uid. No hay historial del rol por evento, no se puede saber qué rol tenía un usuario cuando generó un evento pasado, y no es filtrable ni visible en la lista. La auditoría v7 ya lo marcaba como sobredeclarado; el código no cambió.

### Keycloak — ¿hay evidencia de validación en vivo?

**No. Sigue pendiente, como declara el doc.**

| Fuente | Qué dice |
|---|---|
| `docs/general/hu16_iam_adapter_keycloak.md:51` | "Validación en vivo contra un Keycloak real no se corrió en esta sesión… falta correr el matrix de 3 casos (uid encontrado / uid sin atributo o ausente / Keycloak caído)". |
| `docs/general/setup_keycloak_local_iam.md` | Solo pasos para levantar un realm local; no registra resultados. |
| Código y tests | `KeycloakIAMProvider` y 7 tests de Keycloak con `requests` mockeado (`test_iam_providers.py`). |
| Este equipo, hoy | Nada escucha en `127.0.0.1:8080` (Keycloak) ni en `127.0.0.1:8002` (mock IAM): probe sin respuesta. No se ejecutó ni se pudo ejecutar un caso real. |
| Búsqueda en el repo | No hay logs, capturas ni reportes de una corrida contra Keycloak. |

Qué no queda probado: obtención real del token (client-credentials), forma real de `attributes` (listas), manejo de 401/403 del Admin API y expiración real de `expires_in`. **Veredicto: RVV.** Para cerrarlo: levantar el realm del setup doc, cargar un usuario con `role`/`department`, otro sin atributos y apagar Keycloak, y registrar los 3 resultados (más la latencia del primer evento, token + query).

---

## 4. Divergencias clasificadas

| # | Tipo | Ítem | Descripción | Gravedad |
|---|---|---|---|---|
| DD-1 | DD | RF-28 | v7 (texto de RF-28 y control de cambios) menciona un "stub de Azure AD" que se eliminó (`d40e059`). Hoy: Mock y Keycloak. También desactualizados `hu16_iam_adapter_keycloak.md` y `auditoria_requerimientos_v7_20260928.md`. | Media |
| DD-2 | DD | CLAUDE.md | Dice que `infra/user_data.sh.tftpl` "sigue fijando `IAM_PROVIDER=mock` explícito en la EC2"; el archivo (`:94-95`) dice lo contrario: no lo fija a propósito, el default es `none` y el mock no se despliega. | Baja |
| DD-3 | DD/CI | RF-30 | El contexto IAM no queda asociado al evento: solo "último valor por usuario" (§3 RF-30). v7 lo declara Implementado. | Media |
| DD-4 | DD | RF-25 | v7 no dice que el correo de notificación no se atenúa, ni que el texto `accion_sugerida` sigue mostrando la acción del nivel. "Atenuar" = forzar `alertar`. | Baja |
| DD-5 | DD | RF-24 | El umbral de aprendizaje es también `N_MIN` del blend personal: cambiarlo altera el score numérico. | Baja |
| DD-6 | DD | Auditoría v7 | La fila RF-29 ("las fallas no se cachean, cada evento paga el timeout") ya no es cierta: hay cache de fallas de 60 s. Las líneas de código que cita para RF-24..29 están corridas. | Baja |
| CI-1 | CI | RF-25 | `accion_sugerida` (texto) no se atenúa: `accion_id=alertar` convive con "restriccion preventiva de permisos". El historial guarda el texto, no el `accion_id`. | Baja |
| CI-2 | CI | RF-25 | "Recurso sensible" es una constante de 4 tipos de evento, no configurable, decidida solo por `type` (la API no ve la ruta). Cualquier `type=file_*` obtiene la excepción. | Baja (declarado en CLAUDE.md) |
| BUG-1 | BUG | RF-23 / RF-26 | Uid `ipaddress` (y cuentas de volumen alto): `POST` dice `en_aprendizaje=False`, `GET /usuarios` dice `True`, `ultima_actividad=null` y `GET /score` da 404. El badge mostraría "En aprendizaje" para un uid que el scoring excluye. | Media |
| BUG-2 | BUG | RF-24 | `PUT /config/aprendizaje` con `true` devuelve 200 y guarda 1 (pydantic coacciona `bool`→`int`). | Baja |
| INC-1 | INC | RF-24 | Tras cambiar el umbral, `en_aprendizaje` (derivado) y `accion_id`/`motivo` (snapshot del último evento) quedan desalineados hasta el evento siguiente. | Baja |
| INC-2 | INC | RF-24 | 400 (rango, `config_store`) vs. 422 (tipo, pydantic) para entradas inválidas; el front no formatea `detail` en lista. | Baja |
| INC-3 | INC | RF-29 | Una falla del IAM tras expirar un éxito pisa `last_role/last_department` con `null` hasta 60 s. | Baja |
| INC-4 | INC | RF-28 | `IAM_PROVIDER` inválido no falla al arrancar; solo warning por uid. `IAM_PROVIDER`/`KEYCLOAK_*` no están en `.env.example`. | Baja |
| RVV-1 | RVV | RF-28 / HU-16 | Keycloak sin validación en vivo (§3). | Media (declarada) |

---

## 5. Tests faltantes

Existentes relevantes (API 179/179): `test_iam_service.py`, `test_iam_providers.py`, `test_auditoria_api.py` (PUT/GET `/config/aprendizaje`), `test_config_auth_y_validacion.py` (tier admin del PUT). Los `file_created` de `test_config_*` usan un evento sensible a propósito: ejercitan el camino **sin** atenuación. El frontend no tiene suite.

| Falta | Cubriría |
|---|---|
| `POST /eventos` de uid nuevo con evento no sensible: `en_aprendizaje=True`, `accion_id=alertar`, `nivel_sugerido` igual al caso sin atenuación | RF-23, RF-25, HU-11 c1/c2 |
| Mismo uid con `file_created`: `accion_id` = mapeo normal y `en_aprendizaje=False` | RF-25, HU-11 c3, CU-04 3a |
| Umbral N: eventos `1..N-1` en aprendizaje, evento `N` normal; sin atenuación desde ahí | RF-27, HU-13 |
| Cambio de umbral entre dos `POST` (subir reingresa, bajar sale) | RF-24, HU-12 c2, CU-04 2a |
| `PUT /config/aprendizaje` con 0, 1, 1000, 1001, `true`, 20.5 (status y que el store no cambia tras un 400) | RF-24 |
| Uid `ipaddress`: coherencia de `en_aprendizaje` entre `POST` y `GET /usuarios` | BUG-1 |
| `POST /eventos` con provider que levanta → 200, `role=null`, mismo nivel que sin IAM | RF-29, HU-16 c2 |
| Expiración del TTL de 30 min (reloj simulado, 1799/1801 s) | RF-29 |
| `IAM_PROVIDER` inválido → warning y evento 200 | RF-28 |
| Rol/departamento en `GET /usuarios/{uid}/score` tras un evento con provider simulado | RF-30 |
| Keycloak real (3 casos) | RVV-1 |

---

## 6. No ejecutado / RVV

- Keycloak real: ninguna instancia disponible; flujo de token y forma real de `attributes` sin verificar.
- Latencia con un IdP real: el timeout se midió contra un puerto cerrado y una IP no ruteable (~1,02 s), no contra Keycloak ni el mock vivo.
- Dashboard en navegador (badge, form de umbral): verificado por lectura de código, no ejecutado.
- Postgres/Supabase real: las escrituras (`eventos_crudos`, auditoría) se neutralizaron en la prueba efímera; el contenido de `eventos_crudos` se verificó interceptando el argumento de `write_evento_crudo`.
- Suite del agente y `scripts/run_regression_test.py`: no aplican (no se tocó scoring).

---

## 7. Seguimiento: resolución de las divergencias

Decisiones del autor sobre este informe. La rama `fix/cu04-verificacion` aplica las correcciones de código, tests y documentación que se indican.

| # | Resolución | Motivo / dónde |
|---|---|---|
| Flag `en_aprendizaje` apagado por recurso sensible (RF-24 / RF-26 / RF-27; antes DD, "parpadeo") | **Corregido** | El código apagaba el flag si el último evento era `file_*`; los requisitos dicen "en aprendizaje hasta acumular el umbral" y la demo de cold-start usa eventos de archivo, así que el badge parpadeaba justo ahí. Ahora `en_aprendizaje` depende solo del estado (`total_events < umbral`). La excepción de recurso sensible queda **solo** en la atenuación de `accion_id` (nuevo booleano de evento `accion_atenuada`, que además gobierna el texto "acción ablandada" del `motivo`). El agente no lee el flag, solo `accion_id`, así que no cambia el enforcement. |
| DD-1 (RF-28, stub de Azure AD en v7) | **Corregido en el .docx** | Hoy son Mock y Keycloak, y el default es `none`. Se quitó el stub del texto de RF-28 y del control de cambios. |
| DD-2 (CLAUDE.md dice que la EC2 fija `IAM_PROVIDER=mock`) | **Corregido en CLAUDE.md** | `infra/user_data.sh.tftpl:94-95` no lo fija a propósito; el default es `none`. |
| DD-3 (RF-30) | **Reescrito en el .docx** | El contexto IAM queda como **último valor por usuario** y viaja en la respuesta del evento evaluado. Asociarlo a cada evento obligaría a reordenar `process_event` y la prioridad del requisito es Baja. Con el texto nuevo, RF-30 queda Implementado. |
| DD-4 (el correo no se atenúa en aprendizaje) | **Intencional** | El administrador debe enterarse igual. Se declara en RF-25. |
| DD-5 (el umbral es también `N_MIN` del blend personal) | **Aclarado en el .docx (RF-24)** | Cambiarlo mueve el score numérico; subirlo reingresa a aprendizaje a quien ya salió. |
| CI-1 (`accion_sugerida` sin atenuar) | **No es defecto** | Es un texto descriptivo por nivel, no la acción ejecutada (la acción ejecutada es `accion_id`). Se aclara en RF-25. Fuera de alcance. |
| CI-2 (recurso sensible fijo) | **Decisión de diseño** | Son los 4 tipos `file_*`, decididos solo por el tipo de evento reportado. Se declara en RF-25. |
| BUG-1 (uid `ipaddress`) | **Descartado** | El agente manda `uidType` fijo `"name"`; solo se llega por API directa. |
| BUG-2 (`true` aceptado como 1) | **Descartado** | Cosmético. |
| INC-1 (desalineo entre flag derivado y snapshot tras cambiar el umbral) | Fuera de alcance | Se corrige solo con el evento siguiente. |
| INC-2 (400 vs. 422) | Fuera de alcance | |
| INC-3 (una falla del IAM pisa el rol conocido) | **Descartado** | Dura ~60 s (`IAM_FAIL_CACHE_TTL`). |
| INC-4 (`IAM_PROVIDER` inválido silencioso) | Parcial | Las variables quedan documentadas en `.env.example`; el arranque no valida el valor (fuera de alcance). |
| RVV-1 (Keycloak) | **Pendiente, declarado** | No hay Keycloak local ni Docker; la demo se apoya en el mock. El estado de RF-28 en el .docx dice "Keycloak pendiente de validación en vivo (la demo usa el mock)". |

**Tests agregados** (los checks de este informe pasaron de ejecuciones efímeras a tests): `api/tests/test_cu04_aprendizaje.py` (atenuación, transición, cambio de umbral y el badge estable con eventos de archivo), `api/tests/test_config_aprendizaje_put.py` (rango del umbral y valor intacto tras un 400), `api/tests/test_iam_service.py` (TTL de éxito con reloj simulado) y `api/tests/test_iam_eventos.py` (IAM caído, proveedor inválido y rol/departamento en `GET /usuarios/{uid}/score`). Los que ejecutan `POST /eventos` necesitan los artefactos de modelo no versionados: hacen skip si faltan.

**Nota para la demo**: en la EC2 `IAM_PROVIDER` no está fijado, así que corre con `none` y `role`/`department` salen siempre `null`. RF-28 a RF-30 solo se pueden mostrar en local, con el mock IAM levantado (`iam_mock/`, puerto 8002) y `IAM_PROVIDER=mock`.
