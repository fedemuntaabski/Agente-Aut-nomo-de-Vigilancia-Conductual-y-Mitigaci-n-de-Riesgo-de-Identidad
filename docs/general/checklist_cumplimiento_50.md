# Checklist de cumplimiento — Hito 50% PFI

> Auditoría de solo lectura, 2026-08-09. Fuente de verdad: `docs/general/requerimientos_funcionales_50porciento.md` (versión corregida 2026-08-09). Alcance: RF-01 a RF-17, RNF-01/02/05/06/07/08/09/10/11/12 (RNF-03/04 excluidos por marca del propio documento fuente), CU-01, CU-02, HU-01 a HU-07 y HU-14 (HU-08 a HU-13 pertenecen a CU-03/CU-04, fuera de alcance del 50%). No se modificó código ni datos en esta sesión — toda evidencia proviene de lectura estática de `agent/`, `api/`, `frontend/` y documentación existente.
>
> **Auditoría de seguimiento, 2026-08-12.** Re-verificación de solo lectura sobre RF-01, 03, 05–17 (excluye RF-02 — canal seguro/TLS, pospuesto por decisión del autor — y RF-04, ya evaluado Implementado en la tabla principal y sin cambios que reevaluar; ver corrección 2026-08-13 al pie, sección "Auditoría de seguimiento", sobre por qué la justificación original de esta exclusión era incorrecta). Motivo: el commit `27ed13a` ("login con admin", 2026-08-09) cableó el login del dashboard *después* del commit del checklist original (`14848de`, mismo día) — la fila CU-02 quedó desactualizada en ese punto. Ver sección "Auditoría de seguimiento" al final de la tabla RF y la fila CU-02 corregida abajo. Ningún otro RF cambió de estado; solo se corrieron unos pocos números de línea por commits posteriores (`bf96bda`, `c3e0534`) sin cambio de lógica.

## Requerimientos Funcionales (RF-01 a RF-17)

| ID | Estado | Evidencia | Nota |
|---|---|---|---|
| RF-01 | Implementado | `agent/collectors.py:111-402` `EventFactory.build`; `detect_real_is_local_ip()` L484-505 | Evento manda `{"process"/"file": nombre}`, no ruta completa ni cmdline (confirmado `sesiones_5.md:24-30`, contrato deliberado). "Red corporativa" es heurística RFC1918, no detección real de red corporativa — aproximación declarada. |
| RF-02 | **Parcial** | `agent/config.py:25` `DEFAULT_API_URL="http://localhost:8001"` (HTTP plano); `agent/api_client.py:22-25` (`X-API-Key` opcional, fail-open); `agent/main.py:18-25` docstring declara TLS mutuo fuera de alcance | Sin cola local: cumplido. Baja latencia: sin medición pero diseño síncrono directo. "Canal seguro": no hay TLS, coincide con decisión ya documentada (`CLAUDE.md` filosofía #5, `sesiones_1.md:87`) — sigue vigente, sin cambio de código desde la última auditoría. |
| RF-03 | Implementado | `agent/main.py:167-171` (`except requests.RequestException: log; return`), loop `L214-219` | Evento fallido se descarta sin reintento; monitoreo continúa. |
| RF-04 | Implementado | `api/app/scoring/redis_state.py:307-342` `update_state()`, WATCH/MULTI/EXEC sobre `scoring:{uid}` | Recupera baseline completo antes de mutar el estado. |
| RF-05 | Implementado | `hybrid_service.py:130-143`; `isoforest_service.py:76-89`; LSTM autoencoder vía `lstm_service.py` | IsoForest + LSTM combinados vía `combine_weighted_average`. |
| RF-06 | Implementado | `scripts/_score_common.py:55-75` `apply_temporal_decay()` | `vida_media_dias=3.0` fijo (no runtime-editable por diseño, ver CLAUDE.md "Configuración: fija vs. runtime") — el RF no exige que sea configurable. |
| RF-07 | Implementado | `hybrid_service.py:156-160` `assign_nivel_con_piso()` | Compara score vs umbrales configurados + aplica regla de piso. |
| RF-08 | **Implementado, con comportamiento adicional no reflejado en el texto del RF** (agregado 2026-08-13) | `hybrid_service.py:161-162`; catálogo `config_store.py:75-82` (6 acciones exactas: `alertar`, `terminar_procesos`, `denegar_carpeta`, `terminar_y_denegar`, `suspender_proceso`, `notificar_admin`); commit `f2abe5a` agrega `UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS=20`/`ACCION_USUARIO_NUEVO="alertar"` | Mapeo nivel→acción configurable vía `PUT /config/acciones` — sigue cumpliéndose para uids con historial. Para `uid` con `state.total_events < 20` y evento fuera de `EVENTOS_RECURSO_SENSIBLE`, `accion_id` se sobreescribe a `"alertar"` sin pasar por el mapeo configurado (mitigación de cold-start dentro de CU-01, **no** una implementación de CU-04/RF-23). Ver nota agregada en `requerimientos_funcionales_50porciento.md` junto a RF-08 — pendiente de confirmación de encuadre por el autor. |
| RF-09 | Implementado | `redis_state.py:258-278` `push_recent_event()`; `history_store.py:42-77` mirror en Postgres al cierre de día | Lista de eventos recientes acotada (30 por defecto, configurable vía `PUT /config/eventos`), no ilimitada — por diseño. |
| RF-10 | Implementado | `agent/enforcement.py:112-145` `_apply_accion()`; `agent/main.py:181` | Ejecución 100% local, sin re-autenticación del usuario, sin dependencia de sistema externo. |
| RF-11 | Implementado | `agent/api_client.py:48-57` `confirmar_accion()`; `agent/main.py:145-160` | Reporta `"ejecutado"`/`"fallido"` a la API; no distingue idempotencia ("ya estaba aplicado") de fallo real — limitación documentada en el propio código (`main.py:145-149`). |
| RF-12 | Implementado | `frontend/src/pages/UsersListPage.tsx:25-59`; poll cada 7s (`useUsersList.ts`, `queryConfig.ts`) | Antes Parcial por falta de filtro "rol" (`sesiones_1.md:112`) — el documento corregido ya no exige esa dimensión; el cambio de estado es por corrección de alcance del documento, no por cambio de código. |
| RF-13 | **Parcial** | `ThresholdsForm.tsx`, `AccionesForm.tsx`, `schemas.ts:88-113` (validación de contigüidad de rangos) | Modificar umbral o mapeo nivel→acción existente: sí. Definir una regla nueva más allá de los 4 niveles fijos (`bajo/medio/alto/critico`): no existe en la UI, el conjunto de reglas es una estructura cerrada. El motivo de "Parcial" cambió respecto a la auditoría previa (antes era "sin dimensión rol", ahora es "sin poder crear regla nueva"), el estado se mantiene igual por coincidencia, no por la misma causa. |
| RF-14 | Implementado | `frontend/src/api/umbrales.ts:5-11`, `acciones.ts` → `PUT /config/umbrales`, `PUT /config/acciones`, con header `X-API-Key` | Endpoints dedicados de configuración. |
| RF-15 | Implementado | `api/app/scoring/config_store.py:57-71` `_validate_umbrales()`, `:101-108` `_validate_acciones()` | Rechaza rangos no contiguos/solapados y acciones fuera del catálogo, `HTTPException(400)`. |
| RF-16 | Implementado | `config_store.get_umbrales()`/`get_acciones()` leen de Redis en cada invocación, sin caché en memoria de proceso | Política nueva se aplica sin reiniciar agente ni API. |
| RF-17 | Implementado | `frontend/src/pages/AuditoriaPage.tsx` + `GET/POST /config/auditoria` (`api/app/scoring/history_store.py:145-194`, tabla `historial_politicas`) | Nota: `POST /config/auditoria` no se dispara automáticamente desde los `PUT` de configuración — depende de que el frontend lo llame explícitamente tras cada guardado exitoso (`frontend/src/hooks/useUmbrales.ts:13`, vía `lib/auditLog.ts`). La completitud del historial depende de esa disciplina del frontend, no de una garantía atómica del lado API. |

**Resumen RF**: Implementado 15 · Parcial 2 (RF-02, RF-13) · No implementado 0 · No verificable 0.

## Requerimientos No Funcionales (en alcance: RNF-01, 02, 05, 06, 07, 08, 09, 10, 11, 12)

| ID | Estado | Evidencia | Nota |
|---|---|---|---|
| RNF-01 | No verificable desde el código | Sin instrumentación de latencia en `api/app/scoring/`; `process_event()` es síncrono (no `async def`) | Requiere benchmark real bajo carga, no re-ejercitado en esta sesión de solo lectura. Mismo veredicto que la auditoría previa (`sesiones_1.md:144`). |
| RNF-02 | **Parcial** | Frecuencia configurable: `agent/main.py:101-102` flag `--poll-interval`; `agent/config.py:51` `DEFAULT_POLL_INTERVAL_SEC=1.0`. Consumo de CPU/memoria: sin medición en código ni en documentación | La mitad del requisito (frecuencia configurable) está verificada en código. La otra mitad ("sin consumo perceptible") es una afirmación de diseño sin benchmark que la respalde; los 3 colectores recorren `psutil.process_iter()` completo cada ciclo, costo no acotado ni medido. Sin cambio respecto a `sesiones_1.md:145`. |
| RNF-05 | Implementado | Misma evidencia que RF-03 (`agent/main.py:167-171,214-219`) | Falla transitoria de red no interrumpe el loop de monitoreo. |
| RNF-06 | **Parcial** — ver hallazgo destacado abajo | `denegar_carpeta` revierte limpio vía `icacls /remove:d` (`agent/enforcement.py:165-185`). `suspender_proceso` revierte vía `proc.resume()`, estado persistido en `suspended_procesos.json` (`enforcement.py:325-371`). `terminar_procesos` no tiene contraparte de reversión — matar un proceso es irreversible por naturaleza del SO. `agent/enforcement.py:83-89` `RevertOutcome(actions, ok)`; `revert()` devuelve `ok=False` si `icacls` falla; `agent/main.py:259-275` agrega `ok = revert_outcome.ok and resume_outcome.ok` → `return 0 if ok else 1` (fix del 2026-08-24, 12 tests en `agent/tests/test_enforcement_revert.py`). | La auditoría previa (`sesiones_1.md:147`, 2026-08-04) tenía este RNF como **Implementado**, cuando solo existía `denegar_carpeta` en el catálogo. El catálogo de acciones creció en `sesiones_5.md` (2026-08-07: se agregaron `suspender_proceso`, `terminar_y_denegar`, `notificar_admin`). Evaluado hoy contra las 6 acciones reales que pide el documento corregido, una de las acciones con estado persistente (`terminar_procesos`) no es reversible — el estado baja a Parcial. El bug de exit code está corregido desde 2026-08-24 — el estado sigue Parcial únicamente por la irreversibilidad inherente de `terminar_procesos` (no reversible por naturaleza del SO), no por el bug (ver `docs/general/diagnostico_estado_real_20260825.md`, sección 3, fila RNF-06). |
| RNF-07 | Implementado | `redis_state.py:180-181` key `scoring:{uid}` por usuario; WATCH/MULTI/EXEC con reintento, `max_retries=20` (`redis_state.py:318-324`) | Mejora respecto a `sesiones_1.md:148`, que documentaba `max_retries=5` insuficiente bajo concurrencia real (Upstash) — ya corregido a 20. |
| RNF-08 | Implementado | Mismo mecanismo que RF-16; también `RetrainingPeriodForm.tsx` + `PUT /config/reentrenamiento` para periodicidad | Umbrales, mapeo de acción y periodicidad de reentrenamiento editables sin reiniciar/redeployar ningún componente. |
| RNF-09 | Implementado | `frontend/src/components/RiskBadge.tsx:5-24` — color + ícono (`lucide-react`) por nivel; API expone `nivel_sugerido` categórico (`schemas.py`) | División correcta PDP/frontend: la API no manda color, el frontend sí — no es una carencia. |
| RNF-10 | Implementado | Pipeline corre en `asyncio.create_subprocess_exec` (`api/app/scoring/reentrenamiento_scheduler.py:127`), proceso de SO separado del que sirve `/eventos`; `asyncio.create_task` no bloqueante desde el `lifespan` de `main.py` (RF-20). Ejercitado con datos reales el 2026-08-25: ver `docs/general/rf20_rf21_corrida_automatica_real_20260825.md`. | Era correcto al 2026-08-09/13 (no existía nada); el trabajo de RF-20 (2026-08-22 en adelante) lo implementó, confirmado con una corrida automática de punta a punta el 2026-08-25 (`historial_reentrenamientos.id=15`). |
| RNF-11 | Implementado | `api/app/scoring/explainability.py:35-52` `explicar_features()` — z-score contra las 8 features de entrenamiento, hasta 3 features con `|z| >= 1.0` | Wireado end-to-end: `POST /eventos`, `GET /usuarios/{uid}/score`, email de `notificar_admin`, y UI (`UserScoreCard.tsx`). Disponible para el score vivo actual; no hay justificación retroactiva por evento histórico en la tabla de "eventos recientes" — nota menor, no baja el estado. |
| RNF-12 | Implementado | `agent/enforcement.py:93-95` (`icacls`), `USERDOMAIN` (var. de entorno Windows), `DEMO_ROOT=Path("C:/PFI_DEMO")` | El requisito solo exige compatibilidad con Windows, no exclusividad — cumple. Sin guard runtime de SO (`platform.system()`) que impida correr en otro SO, pero es nota de calidad, no de incumplimiento. |

**Resumen RNF** (10 en alcance): Implementado 7 · Parcial 2 (RNF-02, RNF-06) · No implementado 0 · No verificable 1 (RNF-01).

## Casos de Uso

| ID | Estado | Nota |
|---|---|---|
| CU-01 | Parcial (arrastrado de RF-02) | Flujo completo (captura → envío → score → decisión → enforcement → confirmación) funciona end-to-end. El único punto débil es el canal no cifrado (RF-02), una decisión de alcance ya documentada, no un defecto sorpresivo. |
| CU-02 | Parcial (arrastrado de RF-13) | **Corregido 2026-08-12** (antes decía login desconectado/fuera de alcance — ya no es así). Paso 1 del flujo ("el administrador inicia sesión en el dashboard") **está conectado y verificado**: ruta `/login` montada (`frontend/src/App.tsx:115`), gate `ProtectedShell()` redirige a `/login` si no hay rol de sesión (`App.tsx:87-90`), `LoginPage.tsx` llama `POST /auth/login` (`auth.py:62-80`) con credencial fija `admin`/`admin` (override por env `ADMIN_PASSWORD`), sin roles reales — es un gate de UX/routing vía `sessionStorage` (`dashboardAuth.ts`), no una capa de autorización nueva: la autorización real de `PUT /config/*` sigue siendo `X-API-Key` (`require_api_key`/`require_admin_key`, `auth.py:42-59`), sin cambios. El único gap remanente de CU-02 es RF-13 (no poder definir reglas nuevas más allá de los 4 niveles fijos). |

## Historias de Usuario (HU-01 a HU-07, HU-14)

| ID | Estado | Evidencia | Nota |
|---|---|---|---|
| HU-01 | Implementado | = RF-01 | Los 2 criterios Given/When/Then se cumplen, incluyendo el flag de red externo vía heurística RFC1918. |
| HU-02 | **Parcial** | = RF-02 / RF-03 | GWT 2 (falla de red no interrumpe el agente) cumple. GWT 1 ("canal autenticado y de baja latencia") — autenticado sí (API key opcional, fail-open), baja latencia sin medición, sin TLS. |
| HU-03 | Implementado | = RF-04 a RF-09 | Los 3 GWT cumplen. |
| HU-04 | Implementado | = RF-10 / RF-11 | Los 2 GWT cumplen. |
| HU-05 | Implementado | = RF-12 | Los 2 GWT cumplen (listado con score + filtro por nivel). |
| HU-06 | Implementado | = RF-13 / RF-14 / RF-15 / RF-16 | Los 3 GWT escritos (modificar umbral existente y validar consistencia; rechazar rangos solapados con error visible; aplicar política sin reiniciar) se cumplen literalmente. **Nota a avisar**: el título de la HU dice "Modificar o crear una regla", pero ningún GWT prueba "crear" una regla nueva, y el código tampoco lo soporta (ver RF-13). El criterio de aceptación escrito se cumple igual — el título promete más de lo que el GWT exige. |
| HU-07 | Implementado | = RF-17 | GWT cumple (ver antes/después con fecha y actor en `AuditoriaPage.tsx`). |
| HU-14 | **Excluida** | — | Ligada únicamente a RNF-03, que el propio documento fuente ya marca excluido de la auditoría de esta entrega. No evaluada, respetando esa marca — la propia HU-14 trae la misma nota de alcance en el documento fuente. |

**Resumen HU** (7 en alcance + 1 excluida): Implementado 6 · Parcial 1 (HU-02) · Excluida 1 (HU-14).

## Auditoría de seguimiento — 2026-08-12 (RF-01, 03, 05–17; excluye RF-02, RF-04)

Re-verificación de solo lectura de los 15 RF en alcance (CU-01/CU-02), cruzando cada cita de
evidencia de la auditoría del 2026-08-09 contra el código actual. Motivo del alcance: RF-02
(canal seguro/TLS) sigue pospuesto por decisión del autor. RF-04 (recuperación de
historial/baseline por evento) sí pertenece a CU-01 —`requerimientos_funcionales_50porciento.md`
lo asigna ahí, no a CU-04— y ya estaba evaluado Implementado en la tabla principal (fila RF-04
arriba); no se reevaluó en esta pasada por no haber cambiado. **Corrección (auditoría pre-50%,
2026-08-13):** una versión anterior de esta nota decía "RF-04... corresponde a CU-04, fuera del
hito 50%", contradiciendo tanto al documento fuente como a la tabla principal de este mismo
archivo — probable error de transcripción (posible confusión con RF-23, el equivalente de CU-04
sobre línea base personal). Corregido acá.

| ID | Estado | Evidencia (2026-08-12) | Cambió vs. 2026-08-09 |
|---|---|---|---|
| RF-01 | Implementado | `agent/collectors.py:391` `EventFactory.build`; `:484` `detect_real_is_local_ip()` | No — misma lógica, línea de `build` corregida (391, no 111). |
| RF-03 | Implementado | `agent/main.py:159,169` (`except requests.RequestException`) | No — mismo comportamiento, líneas movidas por commits posteriores no relacionados. |
| RF-05 | Implementado | `hybrid_service.py:134,140-143` (combinación ponderada IsoForest+LSTM); `isoforest_service.py:76` | No. |
| RF-06 | Implementado | `scripts/_score_common.py:55` `apply_temporal_decay()` | No — línea idéntica. |
| RF-07 | Implementado | `hybrid_service.py:157-160` `assign_nivel_con_piso()` | No. |
| RF-08 | Implementado | `hybrid_service.py:162` (`accion_id`); catálogo `config_store.py:75-82` (6 acciones) | No — línea del catálogo idéntica. |
| RF-09 | Implementado | `redis_state.py:258` `push_recent_event()`; mirror en `history_store.py` | No — línea idéntica. |
| RF-10 | Implementado | `agent/enforcement.py:131-145` `_apply_accion()` | No — misma lógica, línea corrida (antes 112, ahora 131). |
| RF-11 | Implementado | `agent/api_client.py:48` `confirmar_accion()`; `agent/main.py:145-161` `_confirmar_accion()`/`_estado_confirmacion()` | No — el código ahora tiene comentario propio citando "RF-11" explícitamente. |
| RF-12 | Implementado | `frontend/src/pages/UsersListPage.tsx:26,31` (filtro por `nivel_sugerido`) | No. |
| RF-13 | **Parcial** | `ThresholdsForm.tsx`, `AccionesForm.tsx`, `config_store.py:57-71,101-108` | No — sigue sin soporte para regla nueva más allá de los 4 niveles fijos. |
| RF-14 | Implementado | `frontend/src/api/umbrales.ts:5-11` → `PUT /config/umbrales` | No. |
| RF-15 | Implementado | `config_store.py:57` `_validate_umbrales()`; `:101` `_validate_acciones()` | No — líneas idénticas. |
| RF-16 | Implementado | `config_store.get_umbrales()`/`get_acciones()` sin caché, leen Redis por invocación | No. |
| RF-17 | Implementado | `frontend/src/hooks/useUmbrales.ts:13` `recordAuditEntry()`; `history_store.py:161-193` (`historial_politicas`) | No — línea de `useUmbrales.ts` idéntica. |

**Resumen ejecutivo de esta auditoría de seguimiento**: de los 15 RF en alcance (excl. RF-02,
RF-04): **14 Implementado, 1 Parcial (RF-13), 0 No implementado, 0 No verificable**. Ningún RF
individual cambió de estado respecto al 2026-08-09. El único cambio real de esta sesión es
textual, sobre la descripción de CU-02: el gap de "login desconectado" ya no es correcto — el
login está conectado (ver fila CU-02 arriba) — y el gap remanente de CU-02 queda acotado
exclusivamente a RF-13.

## Resumen ejecutivo

De 17 RF en alcance: 15 Implementados, 2 Parciales (RF-02 sin canal cifrado, RF-13 sin soporte para reglas nuevas más allá de los 4 niveles fijos) — ninguno No implementado. De 10 RNF en alcance: 7 Implementados, 2 Parciales, 0 No implementados, 1 No verificable sin benchmark en vivo (RNF-01). De 7 HU en alcance: 6 Implementadas, 1 Parcial (HU-02, espejo de RF-02); HU-14 queda excluida por la regla de alcance ya fijada en el documento fuente.

**Hallazgo que sí sorprende**: RNF-06 (reversibilidad de las acciones de mitigación) pasó de Implementado (auditoría del 2026-08-04, `sesiones_1.md:147`) a Parcial hoy. No es una regresión de código: en la auditoría previa solo existía `denegar_carpeta` en el catálogo de acciones, y esa sí revierte limpio. El catálogo creció el 2026-08-07 (`sesiones_5.md`) para incluir `terminar_procesos`, `suspender_proceso` y `terminar_y_denegar`. Evaluado hoy contra el catálogo completo de 6 acciones que exige el documento corregido, `terminar_procesos` resulta irreversible por naturaleza del sistema operativo (no hay forma de "revivir" un proceso terminado) — eso solo ya justifica Parcial. Un segundo problema existía en paralelo: el exit code de `agent/main.py --revert` siempre devolvía 0 incluso si `icacls /remove:d` fallaba internamente al intentar revertir `denegar_carpeta` (bug documentado en `docs/agente/hallazgos_agente_2.md:151-178`). **Ese bug de exit code está corregido desde 2026-08-24** (`agent/main.py:259-275`, cubierto por 12 tests en `agent/tests/test_enforcement_revert.py`) — RNF-06 sigue Parcial hoy únicamente por la irreversibilidad inherente de `terminar_procesos`, no por el bug.
