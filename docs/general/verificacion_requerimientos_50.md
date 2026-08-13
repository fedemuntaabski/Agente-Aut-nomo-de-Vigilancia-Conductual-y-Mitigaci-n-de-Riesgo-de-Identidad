# Verificación de requerimientos — CU-01/CU-02, pre-entrega 50%

Fecha: 2026-08-13. Auditoría de solo lectura, cero cambios de código.

## Nota metodológica — leer antes de usar este documento

1. **El `.docx` pedido como fuente
   (`docs/requerimientos/Requerimientos_CasosDeUso_HistoriasUsuario_corregido.docx`)
   no existe en el repo** — no aparece en el working tree, en ninguna rama
   (`mejoraDashboard`, `origin/demo50%`) ni en ningún commit del historial de
   git bajo ningún nombre. Se usó como sustituto
   `docs/general/requerimientos_funcionales_50porciento.md`, que contiene el
   mismo contenido conceptual (4 CU, RF/RNF/HU, versión corregida
   2026-08-09, reemplaza una versión previa de 12 casos de uso).

2. **Divergencia de ramas.** El código auditado es el de `mejoraDashboard`
   (rama activa al momento de esta auditoría). Los documentos de estado
   (`checklist_cumplimiento_50.md` en su versión corregida del 12/08, y
   `estado_casos_de_uso.md`) se leyeron desde `origin/demo50%` vía
   `git show origin/demo50%:<path>`, **sin cambiar de rama** — sigue siendo
   una operación de solo lectura. Ambas ramas comparten base hasta el commit
   `7a32858` (2026-08-11 13:36) y divergen así:
   - `origin/demo50%`: `77a3fa1` y `48b1830` (ambos 2026-08-12, solo
     documentación — es la auditoría de seguimiento del 12/08).
   - `mejoraDashboard` (código auditado acá): `f2abe5a` (2026-08-11 18:23,
     toca `api/app/scoring/hybrid_service.py`) y `8b94ac9` (2026-08-11
     20:49, solo `frontend/`).

   Consecuencia directa: **la auditoría de seguimiento del 12/08 nunca vio**
   el cambio de `hybrid_service.py` que sí está en el código auditado acá
   (rama `mejoraDashboard`), y esa misma rama nunca incorporó la corrección
   de estado de CU-02 que se hizo el 12/08 en `demo50%` — el
   `checklist_cumplimiento_50.md` presente en `mejoraDashboard` hoy sigue
   siendo la versión desactualizada del 09/08 (ver contradicción #1 más
   abajo).

3. **Alcance de re-verificación**: para los RF/RNF/HU cuya evidencia de
   código no cambió desde la auditoría de seguimiento del 12/08 (confirmado
   con `git log 7a32858..HEAD -- agent/ api/`, que solo devuelve `f2abe5a`
   tocando `hybrid_service.py`), se reusa el veredicto de esa auditoría
   citando la fuente, sin re-verificar desde cero. Todo lo que depende de
   `hybrid_service.py` (RF-08 y, transitivamente, HU-03) se re-verificó
   contra el código actual. RNF-01/02/06/10 se re-chequearon explícitamente
   porque la auditoría del 12/08 declaró su alcance como solo
   "RF-01, 03, 05–17" — **ningún RNF fue tocado en esa pasada**.

---

## Tabla RF — CU-01 (Módulos 1-3, soportan CU-01)

| ID | Estado | Evidencia | Nota |
|---|---|---|---|
| RF-01 | Implementado | `agent/collectors.py:391` `EventFactory.build`; `:484` `detect_real_is_local_ip()` | Reusado de la auditoría 12/08, sin cambios de código desde entonces. |
| RF-02 | **Parcial** | `agent/config.py:25` `DEFAULT_API_URL="http://localhost:8001"` (HTTP plano); `agent/api_client.py:22-25` (`X-API-Key` opcional, fail-open) | Sin TLS — decisión de alcance ya documentada (`CLAUDE.md` filosofía #5), no un defecto sorpresivo. Sin cambios de código. |
| RF-03 | Implementado | `agent/main.py:159,169` (`except requests.RequestException`) | Reusado de 12/08, sin cambios. |
| RF-04 | Implementado | `api/app/scoring/redis_state.py:307-342` `update_state()`, WATCH/MULTI/EXEC | Reusado de 12/08, sin cambios de código. **Ver contradicción #5**: la propia auditoría de seguimiento del 12/08 excluyó este RF de su re-verificación alegando que "corresponde a CU-04" — pero el documento fuente lo asigna a CU-01 (Módulo 2), y el propio checklist lo evalúa dentro de la tabla de RF-01 a RF-17 (rango CU-01/CU-02). |
| RF-05 | Implementado | `hybrid_service.py:134,140-143` (combinación ponderada IsoForest+LSTM) | Reusado de 12/08. Esta línea sí vive en el archivo que cambió (`hybrid_service.py`), pero el diff de `f2abe5a` no toca el cálculo de `risk_score_hibrido` — confirmado leyendo el diff completo del commit. |
| RF-06 | Implementado | `scripts/_score_common.py:55` `apply_temporal_decay()` | Reusado de 12/08. Fuera del alcance de este documento (`scripts/`), sin cambios de todos modos. |
| RF-07 | Implementado | `hybrid_service.py:157-160` `assign_nivel_con_piso()` | Reusado de 12/08. `f2abe5a` no toca `nivel_sugerido` ni `regla_piso` — confirmado en el diff (comentario propio del commit: "No se tocó `nivel_sugerido`... `regla_piso`..."). |
| RF-08 | **Implementado, con comportamiento adicional no reflejado en el texto del RF** | `hybrid_service.py` (mapeo base `get_acciones()[nivel_sugerido]`, catálogo `config_store.py:75-82`, 6 acciones); commit `f2abe5a` agrega `UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS=20`/`ACCION_USUARIO_NUEVO="alertar"`: para `uid` con `state.total_events < 20` y evento fuera de `EVENTOS_RECURSO_SENSIBLE` (`file_created/written/renamed/deleted`), `accion_id` se fuerza a `"alertar"` en vez del mapeo configurado | **Re-verificado, cambio real desde el 12/08.** El texto del RF-08 ("responder con una acción concreta... mapeada por nivel de riesgo mediante una política configurable") sigue cumpliéndose para uids con historial (`total_events >= 20` o evento sobre el recurso sensible) — pero para uids nuevos, el mapeo configurable queda sobreescrito por una regla fija no expuesta en `PUT /config/acciones` ni mencionada en el RF. Está documentado y validado con evidencia empírica en `docs/general/accion1_modo_usuario_nuevo.md` y `accion1_excepcion_recurso_y_ruido_fondo.md` (2026-08-11, con regression test antes/después sin nuevos MISMATCH), pero **no aparece en `requerimientos_funcionales_50porciento.md` ni en ninguna versión de `checklist_cumplimiento_50.md`/`estado_casos_de_uso.md`**. Ver contradicción #3. |
| RF-09 | Implementado | `redis_state.py:258` `push_recent_event()`; `history_store.py` mirror | Reusado de 12/08, sin cambios. |
| RF-10 | Implementado | `agent/enforcement.py:131-145` `_apply_accion()` | Reusado de 12/08, sin cambios. |
| RF-11 | Implementado | `agent/api_client.py:48` `confirmar_accion()`; `agent/main.py:145-161` | Reusado de 12/08, sin cambios. |

## Tabla RF — CU-02 (Módulo 4)

| ID | Estado | Evidencia | Nota |
|---|---|---|---|
| RF-12 | Implementado | `frontend/src/pages/UsersListPage.tsx:26,31` | Reusado de 12/08, sin cambios (commit `8b94ac9` tocó `frontend/` pero es solo estética, sin cambio de lógica de filtro — no verificado línea por línea en esta pasada por estar `frontend/` fuera del alcance de código de esta auditoría; si se necesita certeza total, revisar `8b94ac9` contra `UsersListPage.tsx` específicamente). |
| RF-13 | **Parcial** | `ThresholdsForm.tsx`, `AccionesForm.tsx`, `config_store.py:57-71,101-108` | Reusado de 12/08. Sigue sin soporte para definir una regla nueva más allá de los 4 niveles fijos — gap ya conocido y documentado. |
| RF-14 | Implementado | `frontend/src/api/umbrales.ts:5-11` → `PUT /config/umbrales` | Reusado de 12/08. |
| RF-15 | Implementado | `config_store.py:57` `_validate_umbrales()`; `:101` `_validate_acciones()` | Reusado de 12/08, líneas confirmadas idénticas en la lectura directa de esta auditoría. |
| RF-16 | Implementado | `config_store.get_umbrales()`/`get_acciones()` sin caché, leen Redis por invocación | Reusado de 12/08, confirmado en la lectura directa de `config_store.py` de esta auditoría. |
| RF-17 | Implementado | `frontend/src/hooks/useUmbrales.ts:13`; `history_store.py:161-193` (`historial_politicas`) | Reusado de 12/08. Nota que ya traía el checklist: `POST /config/auditoria` depende de que el frontend lo llame explícitamente tras cada guardado — confirmado en `routes.py:305-311`, sin cambios. |

**Resumen RF (17 en alcance)**: 15 Implementado + 1 Implementado-con-matiz
(RF-08) + 1 Parcial (RF-13). Ninguno No implementado. RF-02 sigue Parcial
por decisión de alcance (sin TLS), no cuenta aparte en este resumen porque
ya está contado arriba en la tabla de CU-01.

## Tabla RNF — re-verificación explícita (12/08 no tocó ningún RNF)

| ID | Estado | Evidencia (re-verificada 2026-08-13) | Cambió desde 09/08? |
|---|---|---|---|
| RNF-01 | No verificable desde el código | Sin instrumentación de latencia en `api/app/scoring/`; `process_event()` sigue siendo síncrono (`def`, no `async def`) — confirmado en la lectura directa de `hybrid_service.py` de esta auditoría | No |
| RNF-02 | **Parcial** | Frecuencia configurable: `agent/main.py` flag `--poll-interval`, `agent/config.py` `DEFAULT_POLL_INTERVAL_SEC=1.0` — confirmado sin cambios (git log de `agent/` desde `7a32858` no devuelve ningún commit). Consumo de CPU/memoria: sin medición, los 3 colectores siguen recorriendo `psutil.process_iter()` completo cada ciclo sin acotar costo | No |
| RNF-06 | **Parcial** | `denegar_carpeta` revierte limpio (`enforcement.py:165-185`); `suspender_proceso` revierte vía `proc.resume()` con estado persistido; `terminar_procesos` sigue sin contraparte de reversión (irreversible por naturaleza del SO); `agent/main.py --revert` sigue devolviendo exit code 0 aunque `icacls /remove:d` falle internamente — bug confirmado de nuevo en esta auditoría (ver `docs/general/auditoria_codigo_pre50.md` §2.1) | No — mismo estado, mismo bug, sin fix aplicado |
| RNF-10 | No implementado | Sin proceso de reentrenamiento automático en runtime; `PUT /config/reentrenamiento` solo persiste una preferencia de periodicidad, no dispara nada — confirmado sin cambios en `config_store.py` (lectura directa de esta auditoría) | No — consecuencia esperada, CU-03 fuera de alcance del 50% |
| RNF-05 | Implementado | Misma evidencia que RF-03 | No (reusado, sin cambios de código en `agent/main.py`) |
| RNF-07 | Implementado | `redis_state.py` key `scoring:{uid}` por usuario, WATCH/MULTI/EXEC con `max_retries=20` | No (reusado) |
| RNF-08 | Implementado | Mismo mecanismo que RF-16 | No (reusado) |
| RNF-09 | Implementado | `frontend/src/components/RiskBadge.tsx` — color/ícono por nivel | No (reusado, `frontend/` fuera de alcance de código de esta auditoría) |
| RNF-11 | Implementado | `api/app/scoring/explainability.py:35-52` `explicar_features()` | No — `f2abe5a` no toca `explainability.py` ni el cálculo de `explicacion` |
| RNF-12 | Implementado | `agent/enforcement.py:93-95` (`icacls`), `DEMO_ROOT=Path("C:/PFI_DEMO")` | No (reusado) |

**Resumen RNF (10 en alcance)**: 6 Implementado, 2 Parcial (RNF-02, RNF-06),
1 No implementado (RNF-10, esperado — CU-03 fuera de alcance), 1 No
verificable (RNF-01). Idéntico al resumen de la auditoría del 09/08 y del
12/08 — la re-verificación explícita de esta sesión no encontró ningún
cambio, incluyendo en RNF-06, el único que había bajado de estado entre el
04/08 y el 09/08 por el crecimiento del catálogo de acciones.

## Tabla HU — CU-01/CU-02

| HU | Estado | Evidencia | Nota |
|---|---|---|---|
| HU-01 | Implementado | = RF-01 | Sin cambios. |
| HU-02 | **Parcial** | = RF-02/RF-03 | Sin cambios (espejo de RF-02, sin TLS). |
| HU-03 | Implementado, mismo matiz que RF-08 | = RF-04 a RF-09 | El GWT 3 ("se determina y devuelve una acción concreta de mitigación") se sigue cumpliendo literalmente — no especifica que el mapeo deba ser siempre el configurado en `PUT /config/acciones` sin excepciones. Se marca la nota igual que RF-08 para que quede visible, no porque el criterio de aceptación escrito falle. |
| HU-04 | Implementado | = RF-10/RF-11 | Sin cambios. |
| HU-05 | Implementado | = RF-12 | Sin cambios. |
| HU-06 | Implementado | = RF-13 a RF-16 | **Ambigüedad ya señalada, sigue vigente**: el título dice "Modificar o crear una regla", pero ningún GWT prueba "crear" una regla nueva, y el código tampoco lo soporta (mismo gap que RF-13). El criterio de aceptación escrito se cumple igual — es el título el que promete de más. |
| HU-07 | Implementado | = RF-17 | Sin cambios. |
| HU-14 | Excluida | — | Ligada a RNF-03, que el documento fuente marca explícitamente fuera de la auditoría de cumplimiento de esta entrega. |

**Resumen HU (7 en alcance + 1 excluida)**: 6 Implementado (uno con nota,
HU-03), 1 Parcial (HU-02), 1 Excluida (HU-14). Sin cambios de estado
respecto a la auditoría del 09/08.

---

## Confirmación CU-03/CU-04 — sin implementación fuera de lo documentado, con una salvedad

Reusando `estado_casos_de_uso.md` (`origin/demo50%`, 2026-08-12) como base,
re-verificado contra el código de `mejoraDashboard`:

- **CU-03 (reentrenamiento)**: confirmado sin pipeline real. Solo existe
  `PUT /config/reentrenamiento` (persiste una preferencia de periodicidad,
  `config_store.py`) y `reentrenamiento_automatico: bool = False`
  (`schemas.py:120`, flag informativo, no accionable). Ningún commit desde
  `7a32858` toca esto. **Confirmado: nada implementado de más respecto a lo
  ya documentado.**

- **CU-04 (cold-start)**: `estado_casos_de_uso.md` afirma "cero código...
  ni umbral mínimo de días/eventos para salir de él". **Esto ya no es
  literalmente exacto en la rama `mejoraDashboard`** — no por un CU-04
  completo (sigue sin estado "en período de aprendizaje" explícito, sin
  vista diferenciada en el dashboard, sin transición automática con
  indicador de progreso, es decir RF-24/26/27 siguen sin nada), pero sí
  existe hoy en `hybrid_service.py` un umbral de eventos (`< 20`) que aplica
  una política más permisiva a usuarios nuevos — que es exactamente la idea
  central de RF-25 ("aplicar, durante el período de aprendizaje, una
  política más permisiva/informativa"), implementada de forma parcial e
  informal dentro de CU-01, sin declararse como una implementación de CU-04.
  **No se resuelve acá si esto debe contar como "adelanto de CU-04" o
  quedar como está** — es una decisión del autor, señalada en el backlog
  (`docs/general/analisis_sistema_completo_post50.md`, sección 10). A los
  efectos de esta verificación: **CU-04 formalmente sigue sin
  implementación** (ninguno de sus 5 RF se cumple tal como están escritos),
  pero ya no es exacto decir "cero código relacionado".

---

## Contradicciones encontradas (documentadas, sin resolver)

**#1 — Estado de CU-02/login, versión presente en la rama activa vs. versión
corregida.** `checklist_cumplimiento_50.md` tal como existe hoy en
`mejoraDashboard` (commit `14848de`, 2026-08-09) todavía dice: *"Paso 1 del
flujo documentado [...] marcado **Fuera de alcance del 50% (decisión del
autor, login para entrega futura)**, no evaluado [...] existe código de
login [...] pero está desconectado — no montado en ninguna ruta, confirmado
por comentario explícito del desarrollador en
`frontend/src/pages/ThresholdsConfigPage.tsx:19-22` ('Login desconectado
(pospuesto)')."* La versión corregida (`origin/demo50%`, commit `48b1830`,
2026-08-12) dice lo opuesto: *"**Corregido 2026-08-12** [...] Paso 1 [...]
está conectado y verificado: ruta `/login` montada
(`frontend/src/App.tsx:115`) [...]."* **Agravante confirmado en esta
sesión**: el comentario *"// Login desconectado (pospuesto) -> no hay gate
ni rol que reaccionar a un 401/403..."* sigue presente hoy, línea por línea,
en `frontend/src/pages/ThresholdsConfigPage.tsx:43` de la rama
`mejoraDashboard` — pese a que `App.tsx` sí monta `/login`. El propio código
tiene un comentario obsoleto que contradice su propio routing, y la rama
activa nunca recibió la corrección documental del 12/08.

**#2 — `estado_casos_de_uso.md` no existe en la rama activa.** Solo vive en
`origin/demo50%`. Un lector que trabaje sobre `mejoraDashboard` (como esta
misma auditoría) no tiene ese documento disponible salvo que sepa buscarlo
en la otra rama — cosa que no es obvia sin este mismo hallazgo.

**#3 — RF-08 modificado en código sin reflejo en ningún documento de
requerimientos.** Ver tabla RF arriba. `requerimientos_funcionales_50porciento.md`
(ambas ramas, es el mismo archivo, sin commits posteriores a `14848de`) y
`checklist_cumplimiento_50.md` (ambas versiones) describen el mapeo
nivel→acción como una función directa de `get_acciones()[nivel_sugerido]`,
sin excepción. El comportamiento real desde `f2abe5a` tiene una excepción no
documentada en ninguno de esos archivos.

**#4 — Alcance de la auditoría del 12/08 no cubrió RNF, pese a que podría
leerse como que sí.** La sección "Auditoría de seguimiento — 2026-08-12" de
`checklist_cumplimiento_50.md` declara su alcance explícitamente: *"RF-01,
03, 05–17; excluye RF-02, RF-04"* — cero RNF. Cualquier lectura apresurada
del documento (por ejemplo, alguien que solo vea el título "Auditoría de
seguimiento" sin leer la letra chica del alcance) podría asumir que RNF-06
—el hallazgo más señalado del documento— fue re-confirmado el 12/08. No es
así: su evidencia y fecha siguen siendo las del 09/08. Esta misma auditoría
(sección "Tabla RNF" arriba) es la primera re-verificación real de RNF desde
el 09/08.

**#5 — RF-04 excluido de la re-verificación del 12/08 con una justificación
que contradice al documento fuente.** La sección "Auditoría de seguimiento"
de `checklist_cumplimiento_50.md` dice: *"RF-04 (línea base personal)
corresponde a CU-04, fuera del hito 50%"*. Pero
`requerimientos_funcionales_50porciento.md` (Módulo 2, línea 41) asigna
RF-04 explícitamente a **CU-01** ("soporta CU-01"), y el propio checklist
—en su tabla principal de RF-01 a RF-17, la misma sección que dice cubrir
CU-01/CU-02— evalúa RF-04 como Implementado dentro de ese rango. La
exclusión de la pasada del 12/08 parece un error de transcripción (quizás
confundiendo RF-04 con RF-23, el requerimiento equivalente de CU-04 sobre
recolección desde la instalación), no una reclasificación real de alcance.
No se corrige acá cuál versión vale — se documenta para que el autor decida.

---

## Nota sobre mapeo de IDs viejos (RF-13, RNF-01/02/06/10)

No se encontró en git ninguna versión previa de los requerimientos "armada
sobre 12 casos de uso" que la cabecera de
`requerimientos_funcionales_50porciento.md` menciona como reemplazada — el
archivo tiene un único commit en toda su historia (`14848de`), sin versión
anterior trackeada bajo ningún nombre reconocible en el repositorio. **Los
IDs actuales en `checklist_cumplimiento_50.md`,
`requerimientos_funcionales_50porciento.md` y `estado_casos_de_uso.md` YA
son el esquema nuevo de 4 CU** — consistentes entre sí en los tres
documentos. Si existe una numeración vieja de 12 CU en algún lado, no está
en este repositorio (probablemente vivía solo en el `.docx` original, que
tampoco está presente — ver nota metodológica, punto 1).
