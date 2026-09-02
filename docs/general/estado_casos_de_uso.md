# Estado de los casos de uso — snapshot 2026-08-30

> Documento nuevo, generado para dar contexto rápido y actualizado (ej. a Claude Code Web u
> otro colaborador sin memoria de sesiones previas). No reemplaza las fuentes primarias, las
> resume y cruza contra código:
> - `docs/general/requerimientos_funcionales_50porciento.md` — definición de CU-01 a CU-04,
>   RF/RNF/HU (fuente de la verdad para requerimientos).
> - `docs/general/checklist_cumplimiento_50.md` — auditoría RF/RNF contra código, con
>   file:line.
> - `auditoria_demo_50.md` (raíz del repo) — inventario de scripts/docs de demo por CU.
> - `demo_50/` (raíz) — empaquetado de material de demo para CU-01/CU-02.
>
> Este snapshot puede desactualizarse. Ante duda, las fuentes de arriba mandan, y ante duda
> entre docs y código, el código manda (ver `CLAUDE.md`).

No existe una carpeta llamada "casos de uso" en el repo — el proyecto define 4 CU (CU-01 a
CU-04) dentro del documento de requerimientos funcionales de arriba.

## Resumen ejecutivo

| CU | Descripción | Alcance declarado | Estado real (verificado contra código) |
|---|---|---|---|
| CU-01 | Detección de desviación conductual + aislamiento automático del proceso | Dentro del hito 50%, implementación completa | **Implementado y demoable end-to-end** |
| CU-02 | Ajuste de umbrales y políticas desde el dashboard | Dentro del hito 50%, implementación completa | **Implementado, con 1 gap documentado** (alta de reglas nuevas). Login ya conectado y verificado (gate de UX/routing; la autorización real sigue siendo `X-API-Key`, sin cambios) |
| CU-03 | Reentrenamiento periódico del modelo | Fuera de alcance del 50%, solo diseño documentado | **Implementado** — RF-18 a RF-22 implementados y validados en sesiones posteriores al hito del 50% (ver `docs/general/diagnostico_estado_real_20260825.md` y `docs/general/rf20_rf21_corrida_automatica_real_20260825.md`); promoción real de un modelo genuinamente mejor aún sin ejercitarse |
| CU-04 | Alta de usuario nuevo / cold-start | Fuera de alcance del 50%, solo diseño documentado | **Parcial, implementación inicial** (cold-start + excepción recurso sensible; RF-24/25 no runtime-configurable) |

Ningún documento del repo sobre-declara el estado de estos 4 CU: la propia
`requerimientos_funcionales_50porciento.md:17` marca CU-03/CU-04 como "fuera de alcance ni de
la implementación ni de la demo de esta entrega" desde su encabezado.

---

## CU-01 — Detección de desviación conductual y aislamiento automático

**Flujo:** agente captura evento → API calcula score híbrido (IsoForest + LSTM) + decay →
si supera umbral, responde con acción concreta → agente ejecuta localmente → queda registrado.

**Evidencia de implementación:**
- Captura: `agent/collectors.py` — `FileSystemCollector` (:111), `ProcessCollector` (:193),
  `AppAccessCollector` (:234), `NetworkCollector` (:291). Cubre exactamente los 4 tipos de
  evento que describe `CLAUDE.md` (filesystem, procesos, apps vigiladas, red).
- Scoring: `api/app/scoring/hybrid_service.py`, `isoforest_service.py`, `lstm_service.py`.
- Demoable: `scripts/demo_exfil.py` (caso real, ráfaga de archivos + kill de proceso),
  `scripts/ensayo_demo_pep.py` (rehearsal seguro, in-process, `SCORING_FAKE_REDIS=1`),
  `scripts/caso_bajo_riesgo.py` (caso "bueno" — usuario normal se mantiene en bajo/medio,
  agregado 2026-08-12 para cubrir un gap señalado en `auditoria_demo_50.md`).

**Gaps conocidos, aceptados a propósito:**
- RF-02 (canal seguro): sin TLS entre agente y API — decisión de alcance, no bug.
- RNF-06 (reversibilidad de `terminar_procesos`): bug de exit code en `--revert` documentado
  en `auditoria_demo_50.md`, no bloqueante para la demo.

**Veredicto:** el caso de uso central del PFI, el más maduro y el único con evidencia de
ejecución real (no solo rehearsal).

---

## CU-02 — Ajuste de umbrales y políticas desde el dashboard

**Flujo:** admin loguea → ve usuarios con score en tiempo real → modifica umbral/regla → API
valida y persiste → aplica a próximas evaluaciones sin reiniciar nada → queda historial.

**Evidencia de implementación:**
- `ThresholdsForm.tsx`, `AccionesForm.tsx` (frontend) → `PUT /config/umbrales`,
  `PUT /config/acciones` → `config_store.py:57-108` (validación de rangos/acciones).
- Auditoría de cambios: `AuditoriaPage.tsx` + tabla `historial_politicas`.
- Catálogo completo de 6 acciones demostrado por `scripts/catalogo_acciones.py`
  (agregado 2026-08-12) vía `PUT /config/acciones`.

**Login del admin — corregido 2026-08-12 (estaba desactualizado):** el checklist previo
decía "desconectado" citando un comentario en `ThresholdsConfigPage.tsx:19-22` que quedó
obsoleto — el commit `27ed13a` ("login con admin", 2026-08-09) lo cableó *después* de esa
nota. Verificado hoy contra el código actual: ruta `/login` montada
(`frontend/src/App.tsx:115`), `ProtectedShell()` redirige ahí si no hay rol de sesión
(`App.tsx:87-90`), `LoginPage.tsx` llama `POST /auth/login` (`api/app/scoring/auth.py:62-80`)
con credencial fija `admin`/`admin` (override por env `ADMIN_PASSWORD`), sin roles reales ni
hashing fuerte. Es un gate de UX/routing vía `sessionStorage`
(`frontend/src/lib/dashboardAuth.ts`) — no reemplaza ni mejora la autorización de fondo: los
`PUT /config/*` siguen protegidos exactamente igual por `X-API-Key`
(`require_api_key`/`require_admin_key`, `auth.py:42-59`), sin cambios.

**Gaps conocidos, aceptados a propósito (RF-13, nota de alcance explícita en la fuente):**
- **No se pueden crear reglas nuevas**, solo editar los 4 niveles fijos (bajo/medio/alto/critico)
  — el RF original hablaba de "definir una nueva regla de política", no implementado así.
- Sin dimensión "rol"/"departamento" — descartada por no existir esa info en CLUE-LDS
  (nota de alcance explícita en RF-12/RF-13 de la fuente).

**Veredicto:** el flujo de configuración, incluido el login, funciona de punta a punta; el
único gap remanente es no poder crear reglas nuevas más allá de los 4 niveles fijos (RF-13).

---

## CU-03 — Reentrenamiento periódico del modelo — RF-18 a RF-22 implementados (alcance mínimo agregado 2026-08-20, ciclo automático completo validado 2026-08-25)

**Flujo (RF-18):** admin edita periodicidad y ventana horaria en el dashboard →
`PUT /config/reentrenamiento` valida ambos campos → `config_store.py` persiste los dos en la
misma key Redis (`scoring:config:reentrenamiento`, lectura-modificación-escritura para que
ninguno pise al otro) → `GET /config/reentrenamiento` los devuelve → dashboard los muestra.
Desde RF-20, ambos tienen efecto real: un scheduler periódico
(`reentrenamiento_scheduler.loop_reentrenamiento_periodico()`) los usa para decidir cuándo
disparar el pipeline de reentrenamiento.

**Flujo (RF-22):** admin corre a mano los notebooks `Fase4`–`Fase6` → carga en el dashboard
fecha / cantidad de eventos usados / variación de métrica / actor responsable de la carga
(opcional) → `POST /config/reentrenamiento-log` inserta en Postgres (`historial_reentrenamientos`)
→ `GET /config/reentrenamiento-log` lista el historial, más reciente primero, actualizándose
automáticamente sin refresh (invalidación de React Query).

**Evidencia de implementación:**
- `api/app/scoring/schemas.py` — `ReentrenamientoConfig.ventana_horaria: str | None` (RF-18);
  `ReentrenamientoLogEntryIn`/`Out`/`ReentrenamientoLogListOut` (RF-22).
- `api/app/scoring/config_store.py` — `VENTANA_HORARIA_RE`, `_get_reentrenamiento_dict`,
  `get_ventana_horaria`/`set_ventana_horaria`/`_validate_ventana_horaria`.
- `api/app/scoring/routes.py` — `GET`/`PUT /config/reentrenamiento` actualizados con
  `ventana_horaria`; `POST`/`GET /config/reentrenamiento-log` nuevos, mismo tier de auth que
  `/config/auditoria` (`require_admin_key` en escritura, `require_api_key` en lectura).
- `api/app/scoring/history_store.py` — `write_reentrenamiento_log`/`list_reentrenamiento_log`
  (mismo criterio write-best-effort/list-re-raise que `write_audit_entry`/`list_audit_entries`).
- `api/app/scoring/sql/003_create_historial_reentrenamientos.sql` — tabla nueva, append-only,
  mismo patrón que `002_create_historial_politicas.sql` (RLS habilitado sin políticas).
- Frontend: `frontend/src/types/schemas.ts` (`ReentrenamientoConfigSchema.ventana_horaria`,
  `ReentrenamientoLog*Schema`), `frontend/src/components/RetrainingPeriodForm.tsx` (input de
  ventana horaria), `frontend/src/components/RetrainingLogForm.tsx` (formulario con los 4 campos
  de la tabla — fecha, cantidad de eventos, variación de métrica, actor opcional — + lista con
  actualización automática), `frontend/src/pages/ThresholdsConfigPage.tsx` (sección "Log de
  reentrenamientos"),
  `frontend/src/hooks/useReentrenamientoLog.ts`, `frontend/src/api/reentrenamientoLog.ts`.
- Validación: `npx tsc --noEmit` sin errores.

**Estado por RF:**
- RF-18: **Implementado** — periodicidad (ya existía) + ventana horaria (agregada), ambas con
  efecto real desde RF-20: `reentrenamiento_scheduler.loop_reentrenamiento_periodico()` chequea
  cada 5 min (`INTERVALO_CHEQUEO_SEGUNDOS`) si la ventana horaria vigente y el período
  configurado ameritan disparar el pipeline. Probado manualmente en la UI (caso válido y caso
  inválido de `ventana_horaria`) y ejercitado end-to-end el 2026-08-25 (ver estado de
  RF-19/20/21 más abajo).
- RF-19, RF-20, RF-21: **Implementado.** La decisión original de no construir esta
  infraestructura fue revertida por trabajo posterior (2026-08-20 a 2026-08-24): captura de
  eventos crudos (RF-19, tabla `eventos_crudos` + adapter `export_clue_combinado.py`), scheduler
  real con proceso de SO aislado (RF-20, `reentrenamiento_scheduler.py`), y comparación de
  métricas + hot-swap de artefactos en la API viva (RF-21, `metricas_service.py`). El 2026-08-25
  se ejercitó el ciclo completo de punta a punta, sin ninguna intervención manual: el scheduler
  disparó solo (`loop_reentrenamiento_periodico` → `_tick()`), corrió Fase1-6 sobre
  `clue_combinado.json` (~1h50min reales) y `comparar_y_promover()` actualizó la fila resultante
  — `historial_reentrenamientos.id=15` (`cantidad_eventos=30`, real, de
  `COUNT(*) FROM eventos_crudos`; `actor='scheduler-automatico'`). Ver diagnóstico completo en
  `docs/general/relevamiento_cu03_reentrenamiento.md` (decisión original) y evidencia de la
  reversión en `docs/general/diagnostico_estado_real_20260825.md` y
  `docs/general/rf20_rf21_corrida_automatica_real_20260825.md`.
  **Lo que sigue sin ejercitarse**: esa corrida del 2026-08-25 dio `promovio=False` (iso empata,
  lstm empeora levemente respecto al baseline) — la promoción real con un modelo genuinamente
  mejor (hot-swap efectivo) todavía no ocurrió. No marcar esto como demostrado.
- RF-22: **Implementado (manual + automático).** Cumple el criterio de aceptación de HU-10 ("veo
  el registro correspondiente con sus métricas") tanto por la vía manual (el admin carga el log a
  mano después de correr los notebooks) como por la vía automática, ahora confirmada con datos
  reales: la fila `id=15` (2026-08-25) fue insertada y completada por el propio scheduler, sin
  transcripción manual. El formulario manual captura los 4 campos de la tabla (fecha, cantidad de
  eventos, variación de métrica, actor), con `actor` opcional — puede quedar NULL si no se
  completa, mismo criterio best-effort que el resto de los campos no obligatorios del sistema.
  Probado manualmente en la UI: alta de una entrada completa y actualización automática de la
  lista sin refresh.

**Veredicto:** CU-03 está implementado end-to-end — los 5 RF (RF-18 a RF-22) tienen evidencia en
código y fueron ejercitados con datos reales, incluyendo una corrida 100% automática de punta a
punta el 2026-08-25 (`historial_reentrenamientos.id=15`, sin intervención manual). Lo único que
sigue pendiente no es el mecanismo sino su resultado: la promoción real con un modelo
genuinamente mejor (hot-swap efectivo) todavía no se ejercitó — la única corrida completa dio
`promovio=False`. No hay script de demo dedicado — la prueba es manual contra la API/dashboard
reales (ver `docs/general/relevamiento_cu03_reentrenamiento.md` para el razonamiento de alcance
original, y `docs/general/rf20_rf21_corrida_automatica_real_20260825.md` para la corrida que
validó el ciclo completo).

---

## CU-04 — Alta de usuario nuevo y cold-start — FUERA DE ALCANCE DEL 50%, implementación inicial agregada 2026-08-20

**Flujo:** evento llega → `hybrid_service.py` calcula `total_events` del usuario → si
`total_events < UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS` (=20) y el evento no es sobre recurso
sensible, `en_aprendizaje=True` → API expone el flag + `umbral_aprendizaje` de solo lectura →
frontend muestra `LearningProgressBadge` leyendo ese flag tal cual (no lo recalcula).

**Evidencia de implementación:**
- `api/app/scoring/redis_state.py:179-190` — `UserScoringState.en_aprendizaje(umbral,
  es_evento_sensible)`.
- `api/app/scoring/hybrid_service.py:45` (`UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS = 20`), `:58`
  (`EVENTOS_RECURSO_SENSIBLE`), `:189-191` (ablanda `accion_id`), `:211-215` (arma
  `en_aprendizaje`/`umbral_aprendizaje` en la respuesta).
- `api/app/scoring/routes.py:127-132` (`GET /score`), `:242-247` (`GET /usuarios`) — exponen
  ambos campos.
- `api/app/scoring/schemas.py:75,77,87,89` — `en_aprendizaje: bool` / `umbral_aprendizaje: int`
  en `EventoScoreOut` y `UsuarioResumen`.
- Frontend: `frontend/src/components/LearningProgressBadge.tsx` (lee el flag, no lo recalcula)
  + call sites `UserScoreCard.tsx:14,55`, `UserDetailPage.tsx:82`, `UsersListPage.tsx:110`;
  tipos `frontend/src/types/schemas.ts:19,31`.
- Verificación en vivo: uids de prueba `smoketest-coldstart-1787253128` (bajo umbral) y
  `smoketest-sensible-1787253232` (evento sobre recurso sensible) contra Redis/Postgres reales,
  badge confirmado visualmente en navegador (`sesiones_39.md`, Paso 3-4).

**Estado por RF** (mismo criterio que RF-02/RF-13 arriba — decisión de alcance documentada, no
hallazgo nuevo):
- RF-23: **Implementado**.
- RF-24: **Implementado** — el estado "en período de aprendizaje" existe y se expone por API
  (`schemas.py:75,77`), y desde 2026-08-27 el umbral es runtime-configurable vía
  `PUT/GET /config/aprendizaje` (`config_store.get_umbral_aprendizaje()`/
  `set_umbral_aprendizaje()`, persistido en Redis, default=20 con justificación de orden de
  magnitud documentada en `docs/general/rf24_25_umbral_aprendizaje_configurable.md`) — ya no la
  constante fija `UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS` (eliminada de `hybrid_service.py`).
- RF-25: **Implementado**, mismo cambio — la política permisiva durante aprendizaje
  (`hybrid_service.py`) sigue aplicando, y ahora lee el mismo umbral runtime-configurable.
- RF-26: **Implementado** — confirmado visualmente en navegador real (no solo verificación
  estática de código).
- RF-27: **Implementado** — confirmado en vivo contra Redis/Postgres reales con los uids de
  prueba.

**Relación con XAI:** el gap de baseline personal por usuario (ver
`docs/api/xai_y_reentrenamiento.md`, sección "Limitaciones actuales", y
`docs/general/analisis_sistema_completo_post50.md` sección 4) sigue sin resolverse — un usuario
nuevo se sigue comparando contra la población de entrenamiento desde el primer evento; lo que
cambia con esta implementación es que la acción y el flag de aprendizaje se ablandan mientras
tanto, no el score en sí.

**Por qué sigue marcado "fuera de alcance del 50%" y no cerrado del todo:** RF-23 a RF-27
quedaron cubiertos (RF-24/25 pasaron a runtime-configurable el 2026-08-27), pero el pipeline de
reentrenamiento / baseline personal por usuario (HU-08 a HU-13) sigue marcado "FUERA DE ALCANCE
DEL 50%" en la fuente de requerimientos.

**Veredicto:** ya no es "cero código" — CU-04 tiene una primera implementación funcional y
demoable (cold-start + excepción de recurso sensible), con los 5 RF (RF-23 a RF-27) ya
implementados. Sigue sin pipeline de reentrenamiento ni baseline personal por usuario — esa es
la parte de CU-04 que sigue fuera de alcance y sigue siendo, según
`analisis_sistema_completo_post50.md`, la brecha más relevante a resolver en la segunda mitad
del PFI.

---

## Para quien retome el trabajo (ej. Claude Code Web)

- Lo demoable hoy es CU-01 completo y CU-02 completo salvo alta de reglas nuevas (RF-13),
  login incluido. Cualquier pedido de "demo" o "mostrar
  el sistema funcionando" debe apoyarse en `scripts/ensayo_demo_pep.py` (seguro, in-process) o
  `scripts/demo_exfil.py` (real, toca `DEMO_ROOT`).
- CU-03 está completo: RF-18 a RF-22 implementados, con el ciclo automático de punta a punta
  validado con datos reales el 2026-08-25 (ver `docs/general/rf20_rf21_corrida_automatica_real_20260825.md`).
  Lo único que falta ahí no es mecanismo sino resultado: una promoción real con un modelo
  genuinamente mejor (hot-swap efectivo) todavía sin ejercitarse (ver `CLAUDE.md`).
  CU-04 ya tiene una primera implementación (cold-start + excepción de recurso sensible,
  RF-23/26/27 Implementado, RF-24/25 Parcial) — lo que falta ahí es el mecanismo de baseline
  personal por usuario, no todo el CU desde cero. Ampliar cualquiera de los dos sigue
  requiriendo decisión del autor antes de empezar (ver `CLAUDE.md`, "Cuándo pedir confirmación
  al autor antes de avanzar").
- El gap de XAI para LSTM (documentado en `docs/api/xai_y_reentrenamiento.md`) es una mejora
  incremental sobre CU-01, no un CU nuevo — no confundir con CU-03/CU-04.
