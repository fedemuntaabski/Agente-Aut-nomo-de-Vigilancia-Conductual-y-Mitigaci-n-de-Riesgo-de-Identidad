# Diagnóstico de estado real del repo — 2026-08-25

> Informe de solo lectura. No se aplicó ningún cambio de código, no se hizo ningún commit,
> no se escribió nada en Redis/Postgres (todas las consultas fueron `SELECT`/`KEYS`/`SCAN`/lectura
> de archivos). Compara lo que documenta `docs/general/estado_casos_de_uso.md` (2026-08-12),
> `docs/general/checklist_cumplimiento_50.md` (2026-08-09/13) y `CLAUDE.md` (2026-08-24) contra
> el código, git y el estado vivo de Redis (Upstash) y Postgres (Supabase) al 2026-08-25.
>
> Para este diagnóstico, CU-03 y CU-04 se evalúan **en alcance** (no "fuera de alcance del 50%"),
> por instrucción explícita del autor — el proyecto ya superó ese hito.

---

## 1. Estado de git

**La premisa de que los 7 archivos siguen sin commitear ya no aplica.** Verificado hoy contra
el repo real: **los 7 están commiteados, working tree limpio.**

| Archivo | Estado | Último commit |
|---|---|---|
| `api/app/scoring/redis_state.py` | Committed (clean) | `d3df915` — 2026-08-21 — "Fase 2b: drift alert del baseline personal" |
| `api/app/scoring/hybrid_service.py` | Committed (clean) | `8265b00` — 2026-08-24 — "mejoras a la api" |
| `api/app/scoring/routes.py` | Committed (clean) | `e764d0f` — 2026-08-22 — "segundo propmt" |
| `frontend/src/components/LearningProgressBadge.tsx` | Committed (clean) | `260d330` — 2026-08-20 — "primer avance coldstart" |
| `frontend/src/components/UserScoreCard.tsx` | Committed (clean) | `260d330` — 2026-08-20 — "primer avance coldstart" |
| `frontend/src/pages/UserDetailPage.tsx` | Committed (clean) | `602d549` — 2026-08-24 — "cambios a agentes" |
| `frontend/src/pages/UsersListPage.tsx` | Committed (clean) | `260d330` — 2026-08-20 — "primer avance coldstart" |

- Rama activa: **`feature/auditoria-frontend`**, HEAD `aac4eb8` ("actualizacion",
  2026-08-25 12:30:44 -0300) — sincronizada con `origin/feature/auditoria-frontend`, sin
  divergencia.
- `git status`: **"nothing to commit, working tree clean"**. Sin merge/rebase en curso, sin
  entradas en `git stash list`, sin HEAD desacoplado.
- Los `.ipynb`/`scripts/*.py` que aparecían como `M` en el snapshot inicial de la sesión ya
  quedaron capturados en el commit `aac4eb8` (HEAD actual). Diff de ese commit: mayormente
  ruido de outputs de notebook re-ejecutado (miles de líneas de progreso `tqdm` en
  `Fase2_limpieza.ipynb`), con al menos **un cambio de código real**:
  `DATA_PATH = Path('../data/clue.json')` → `Path('../data/clue_combinado.json')` en
  `Fase2_limpieza.ipynb` — coherente con el adapter de RF-19 (ver sección 3).
- 104 commits adelante de `main` (`main` solo tiene el commit inicial `abb678e`, totalmente
  contenido en esta rama).
- Ramas locales presentes (no chequeadas): `coldstart-mejoras-pre18`,
  `feature/auditoria-agent`, `feature/auditoria-api`, `feature/cold-start`,
  `feature/cu03-reentrenamiento`, `feature/rf19-adapter-clue-combinado`,
  `feature/rf19-eventos-crudos`, `feature/rf20-scheduler-reentrenamiento`,
  `feature/rf21-metricas-hotswap`, `main`.

**Conclusión:** no hay riesgo de trabajo perdido ni pendiente de commitear en estos 7 archivos.
Si la sospecha inicial venía de una sesión anterior, ya fue resuelta por commits posteriores.

---

## 2. RF-22 — ¿el log de reentrenamientos quedó automatizado?

**Sí, confirmado: la tabla `historial_reentrenamientos` recibe filas automáticamente, sin
intervención humana, además del camino manual que ya existía.**

Hay exactamente dos call sites de `write_reentrenamiento_log(`:

- **Manual** — `api/app/scoring/routes.py:331`, dentro del handler `POST
  /config/reentrenamiento-log` (`post_reentrenamiento_log()`).
- **Automático** — `api/app/scoring/reentrenamiento_scheduler.py:163-171`, dentro de `_tick()`
  (invocado cada `INTERVALO_CHEQUEO_SEGUNDOS=300` desde `loop_reentrenamiento_periodico()`,
  líneas 190-203):

```python
logger.warning("Disparando pipeline de reentrenamiento automatico (scheduler-automatico)")
exito, detalle = await ejecutar_pipeline_reentrenamiento()
cantidad_eventos = history_store.contar_eventos_crudos()
reentrenamiento_id = history_store.write_reentrenamiento_log(
    fecha=date.today().isoformat(),
    cantidad_eventos=cantidad_eventos,
    variacion_metrica="pipeline en curso — comparar_y_promover() actualiza este valor ...",
    actor="scheduler-automatico",
)
```

El `INSERT ... RETURNING id` real está en `history_store.py:220-240`. Después,
`metricas_service.comparar_y_promover()` (llamada solo desde `_tick()` si el pipeline terminó
con éxito) reemplaza el placeholder de `variacion_metrica` de esa misma fila vía
`history_store.update_variacion_metrica()` (`history_store.py:246-265`, único caller:
`metricas_service.py:166`).

### La fila id=14 específicamente — **no es un caso del camino automático**

Consulta directa a Postgres (Supabase), `SELECT id, fecha, actor, cantidad_eventos,
variacion_metrica FROM historial_reentrenamientos`:

```
(6,  2026-08-22, 'scheduler-automatico', 1,        'no capturada — ver hallazgo RF-21 ...')
(14, 2026-08-23, 'manual-corrida-real',  50522931, 'iso: 0.007928 -> 0.007928 (mejora, pero
                                                     el otro lado no); lstm: 0.115535 ->
                                                     0.124841 (rechazado, empeora)')
```

Solo **2 filas existen en total** en la tabla:

- **id=6** (2026-08-22, `actor="scheduler-automatico"`): esta sí es una corrida real del
  scheduler automático — pero `cantidad_eventos=1` y `variacion_metrica` se quedó en el
  placeholder sin actualizar. Es decir, el ciclo automático insertó la fila, pero
  `comparar_y_promover()` no llegó a actualizarla (falla del pipeline, corrida de prueba
  temprana, o ejecutada antes de que RF-21 completara el wiring — no se pudo determinar la
  causa exacta solo con la fila).
- **id=14** (2026-08-23, `actor="manual-corrida-real"`): **el `actor` fue tipeado a mano** en
  un `POST /config/reentrenamiento-log` manual — el campo `actor` es texto libre que carga el
  admin. `cantidad_eventos=50522931` (50 millones) es un valor que **no coincide con ningún
  dato real del sistema** — `eventos_crudos` tiene hoy 30 filas totales (ver sección 4) —, por
  lo que es casi seguro un valor tipeado a mano / placeholder de prueba, no un conteo real.
  El `variacion_metrica`, en cambio, sí es texto real y coincide exactamente con las métricas
  persistidas en `metricas_modelo` (ver abajo) — probablemente el admin corrió el pipeline y
  `comparar_y_promover()` manualmente (fuera del scheduler) y después transcribió el resultado
  a mano vía el endpoint manual.

**Cruce con `metricas_modelo`** (4 filas totales, todas reales, ninguna fabricada
encontrada en la tabla actual):

```
(15, 'iso',  0.00792807519411524, 12235, es_vigente=True,  2026-08-22 20:43:34)  ← baseline
(16, 'lstm', 0.11553501607593,    37254, es_vigente=True,  2026-08-22 20:43:35)  ← baseline
(19, 'iso',  0.00792807519411524, 12235, es_vigente=False, 2026-08-23 19:14:37)  ← comparación
(20, 'lstm', 0.124840552070968,   37254, es_vigente=False, 2026-08-23 19:14:37)  ← comparación
```

Esto **confirma en datos reales** el camino "empata en iso, empeora en lstm → no promueve"
que `CLAUDE.md` documenta como validado, y confirma también que **la promoción real con un
modelo genuinamente nuevo sigue sin ejercitarse** (ambas filas nuevas quedaron
`es_vigente=False`, igual que las baseline). No se encontró ningún valor de iso "inflado a
mano" persistido hoy en la tabla — si existió durante la sesión de validación, no quedó en el
estado actual.

**Conclusión RF-22:** el mecanismo automático existe y funciona (fila id=6 lo prueba), pero
**la única corrida con datos completos y realistas (id=14) fue cargada manualmente**, no por
el scheduler. El scheduler automático solo se ejercitó una vez, con datos mínimos
(`cantidad_eventos=1`) y sin que `comparar_y_promover()` completara la actualización de esa
fila. Esto es un matiz importante que ni `estado_casos_de_uso.md` ni `CLAUDE.md` distinguen
explícitamente — ambos hablan de "la corrida real del 2026-08-23" sin aclarar que el registro
de esa fecha fue una carga manual.

---

## 3. Cruce RF/RNF contra código real

Fuente de requerimientos: `docs/general/requerimientos_funcionales_50porciento.md`. Auditoría
previa de referencia: `docs/general/checklist_cumplimiento_50.md` (cubre RF-01 a RF-17 y RNF-01,
02, 05-12). Todo lo de abajo fue releído contra el código actual, no copiado de los docs.

### RF-01 a RF-17 (CU-01/CU-02) — sin cambios de fondo desde el checklist previo

| ID | Estado | Evidencia | ¿Contradice doc? |
|---|---|---|---|
| RF-01 | Implementado | `agent/collectors.py` `EventFactory.build`, `detect_real_is_local_ip()` | No |
| RF-02 | Parcial (alcance aceptado) | `agent/config.py` — HTTP plano, sin TLS; `X-API-Key` opcional (fail-open) | No — gap de alcance documentado en CLAUDE.md |
| RF-03 | Implementado | `agent/main.py` `except requests.RequestException` | No |
| RF-04 | Implementado | `redis_state.py` `update_state()` WATCH/MULTI/EXEC | No |
| RF-05 | Implementado | `hybrid_service.py:139` `process_event()`; `combine_weighted_average` | No |
| RF-06 | Implementado | `scripts/_score_common.py` `apply_temporal_decay()` | No |
| RF-07 | Implementado | `hybrid_service.py:283` `assign_nivel_con_piso()` | No |
| RF-08 | Implementado (con excepción cold-start documentada) | `hybrid_service.py:288-291`; catálogo `config_store.py:87` `ACCIONES_VALIDAS` | No |
| RF-09 | Implementado | `redis_state.py` `push_recent_event()`; mirror Postgres | No |
| RF-10 | Implementado | `agent/enforcement.py` `_apply_accion()` | No |
| RF-11 | Implementado | `agent/api_client.py` `confirmar_accion()` | No |
| RF-12 | Implementado | `frontend/src/pages/UsersListPage.tsx` | No |
| RF-13 | Parcial (alcance aceptado) | Solo editar 4 niveles fijos, sin alta de reglas nuevas | No — nota de alcance explícita en la fuente |
| RF-14 | Implementado | `frontend/src/api/umbrales.ts` → `PUT /config/umbrales` | No |
| RF-15 | Implementado | `config_store.py:65,117,169` validaciones | No |
| RF-16 | Implementado | `config_store.get_umbrales()`/`get_acciones()` sin caché | No |
| RF-17 | Implementado | `AuditoriaPage.tsx` + `historial_politicas` | No |

### RF-18 a RF-22 (CU-03) — **los 5 confirmados Implementado en código actual**

| ID | Estado | Evidencia | ¿Contradice doc? |
|---|---|---|---|
| RF-18 | Implementado | `schemas.py:174` `ventana_horaria`; `config_store.py:127-169`; `routes.py:294-320` | No — ya coincidía |
| RF-19 | Implementado (sin anonimización de `uid`, decisión consciente) | `sql/005_create_eventos_crudos.sql`; `history_store.py:370` `write_evento_crudo()` (llamada incondicional en `hybrid_service.process_event()`, fuera del closure `_mutate`); adapter `scripts/export_clue_combinado.py`; **confirmado que `Fase1_analisis.ipynb` ya lee `clue_combinado.json`** (cambio visible en el commit `aac4eb8` de hoy, sección 1) | **Sí — contradice `estado_casos_de_uso.md`** (marca RF-19 "fuera de alcance"). `CLAUDE.md` es correcto. |
| RF-20 | Implementado | `reentrenamiento_scheduler.py` completo: `debe_reentrenar()`, `ejecutar_pipeline_reentrenamiento()`, `_tick()`, `loop_reentrenamiento_periodico()`; wiring confirmado en `main.py:41,86` (`asyncio.create_task` en `lifespan`) | **Sí — contradice `estado_casos_de_uso.md`** (marca "sin scheduler"). `CLAUDE.md` correcto. |
| RF-21 | Implementado (camino "empata→promueve"/"empeora→rechaza" verificado en datos reales, ver sección 2; promoción con modelo genuinamente nuevo aún sin ejercitar) | `metricas_service.py` `calcular_metrica_iso/lstm()`, `bootstrap_metricas_vigentes()` (llamada en `main.py:85`), `comparar_y_promover()`; `artifacts.py:123` `reload_artifacts()` vs `load_artifacts()`; tabla `sql/006_create_metricas_modelo.sql` | **Sí — contradice `estado_casos_de_uso.md`**. `CLAUDE.md` correcto. |
| RF-22 | Implementado (manual + automático, con el matiz de la sección 2) | `routes.py:323-342`; `history_store.py:200,246`; `sql/003_create_historial_reentrenamientos.sql` | No — ya coincidía en estado, aunque el matiz de la fila id=14 no está documentado en ningún doc previo |

### RF-23 a RF-27 (CU-04)

| ID | Estado | Evidencia | ¿Contradice doc? |
|---|---|---|---|
| RF-23 | Implementado | Agente reporta desde el arranque | No |
| RF-24 | Parcial (alcance aceptado) | `redis_state.py:225` `en_aprendizaje()`; umbral fijo `UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS=20` (`hybrid_service.py:56`), sin `PUT` que lo exponga | No |
| RF-25 | Parcial (alcance aceptado) | `hybrid_service.py:288-293` ablanda solo `accion_id`; `nivel_sugerido` se calcula antes e independientemente vía `assign_nivel_con_piso()` (líneas 283-286) — regla de piso intacta | No |
| RF-26 | Implementado | `schemas.py:75,77,87,89`; `routes.py` `GET /score`/`GET /usuarios`; `LearningProgressBadge.tsx` + call sites (`UserScoreCard.tsx:14,55`, `UserDetailPage.tsx:85,87`, `UsersListPage.tsx:110`) | No |
| RF-27 | Implementado | Transición automática, recalculado en cada evento sin job/trigger | No |

### RNF-01 a RNF-12

| ID | Estado | Evidencia | ¿Contradice doc? |
|---|---|---|---|
| RNF-01 | No verificable | `process_event()` sigue siendo `def` sync, sin instrumentación de latencia | No — mismo veredicto que el checklist |
| RNF-02 | Parcial (alcance aceptado) | `agent/config.py` `DEFAULT_POLL_INTERVAL_SEC` configurable; sin medición de CPU/memoria | No |
| RNF-05 | Implementado | Igual que RF-03 | No |
| RNF-06 | **Parcial — pero cambió el motivo desde el checklist** | `agent/enforcement.py:83-89` `RevertOutcome(actions, ok)`; `revert()` ahora devuelve `ok=False` si `icacls` falla; `agent/main.py:259-275` agrega `ok = revert_outcome.ok and resume_outcome.ok` → `return 0 if ok else 1`; 12 tests en `agent/tests/test_enforcement_revert.py` pasan, cubriendo los 3 casos de exit code | **Sí — contradice `checklist_cumplimiento_50.md:38`**, que dice literalmente *"`agent/main.py:243-253`: `--revert` siempre retorna exit code 0 aunque `icacls /remove:d` falle internamente (bug ya documentado ..., no corregido)"*. El fix es del 2026-08-24 (posterior a ese checklist del 2026-08-09/13). Sigue Parcial, pero ahora solo por la irreversibilidad inherente de `terminar_procesos` (no reversible por naturaleza del SO, no por el bug de exit code — ya corregido) |
| RNF-07 | Implementado | `redis_state.py` `max_retries=20` en `update_state()` | No |
| RNF-08 | Implementado | Extendido a `ventana_horaria`/`reentrenamiento_automatico` vía `PUT /config/reentrenamiento`, sin reinicio | No |
| RNF-09 | Implementado | `RiskBadge.tsx` color/ícono por nivel | No |
| RNF-10 | **Implementado — cambió de estado desde el checklist** | Pipeline corre en `asyncio.create_subprocess_exec` (`reentrenamiento_scheduler.py:127`), proceso de SO separado del que sirve `/eventos`; `asyncio.create_task` no bloqueante | **Sí — contradice `checklist_cumplimiento_50.md:42`**, que dice *"No implementado — No existe proceso de reentrenamiento automático en runtime"*. Era correcto al 2026-08-09/13; el trabajo de RF-20 (2026-08-22) lo implementó después. |
| RNF-11 | Implementado | `explainability.py` `explicar_features()`, z-score sobre 8 features | No |
| RNF-12 | Implementado | `agent/enforcement.py` `icacls`, `USERDOMAIN`; sin guard runtime de SO (nota de calidad, no incumplimiento) | No |

---

## 4. Housekeeping y datos huérfanos (solo inventario — sin borrar nada)

Infraestructura real del proyecto: **Redis = Upstash** (`REDIS_URL` en `.env` raíz, `rediss://...upstash.io`),
**Postgres = Supabase** (`SUPABASE_DB_URL` en `.env` raíz) — ambos remotos, no contenedores
locales (`docker ps` no responde: Docker Desktop no está corriendo). `api/.env` no define
conexión propia — usa las mismas.

### Redis (Upstash) — inventario completo, 24 keys en total en la base

```
scoring:catalogo-acciones-demo(:eventos)
scoring:config:acciones
scoring:config:email_admin
scoring:config:emails_admin
scoring:config:eventos_recientes
scoring:config:notif_niveles
scoring:config:reentrenamiento
scoring:config:umbrales
scoring:demo-canal-no-monitoreado:eventos
scoring:demo-conexion-red(:eventos, :notif_cooldown)
scoring:demo-pfi(:eventos)
scoring:drift-fase2b-test(:eventos, :notif_cooldown)
scoring:drift-fase2b-test-broken(:eventos, :notif_cooldown)
scoring:usuario-normal-demo(:eventos, :notif_cooldown)
```

- **`smoketest-*`**: **cero coincidencias** — ni con el patrón exacto ni en el dump completo de
  la base. Los uids `smoketest-coldstart-1787253128` y `smoketest-sensible-1787253232`
  mencionados en `estado_casos_de_uso.md` ya no existen en Redis hoy (lo más probable:
  expiraron por TTL o Upstash los purgó; no hay nada que limpiar manualmente, ya no están).
- **`scoring:config:*` vs `config:*`**: la premisa de que `scoring:config:*` es un prefijo
  huérfano/viejo es **incorrecta** — es el prefijo **real y activo**, confirmado en el propio
  código (`config_store.py:45,48,86,184,205,226`, todas las `*_REDIS_KEY` usan
  `"scoring:config:..."`). El prefijo `config:*` (sin el `scoring:` adelante) **no existe en
  ningún lado del código ni tiene ninguna key en Redis** (0 resultados). No hay nada huérfano
  acá — la sospecha original no se confirma.
- Resto de las keys: son datos de demo/prueba con nombres descriptivos
  (`demo-pfi`, `demo-conexion-red`, `demo-canal-no-monitoreado`, `usuario-normal-demo`,
  `catalogo-acciones-demo`, `drift-fase2b-test` + variante `-broken`) — corresponden a los
  scripts `scripts/simulate_day_pass.py`, `scripts/catalogo_acciones.py`,
  `scripts/caso_conexion_red.py`, `scripts/caso_app_no_monitoreada.py` y a la sesión de
  validación de Fase 2b (drift). Son pocos (24 keys totales) y con nombres autoexplicativos —
  no hay ruido acumulado significativo.

### Postgres (Supabase) — inventario

**`historial_reentrenamientos`** — 2 filas totales (ver detalle completo en sección 2):
id=6 (scheduler automático, datos mínimos, métrica sin actualizar) e id=14 (carga manual,
`cantidad_eventos` con valor no creíble, `variacion_metrica` real).

**`metricas_modelo`** — 4 filas totales (ver detalle en sección 2): 2 baseline
(`es_vigente=True`, 2026-08-22) + 2 de la comparación del 2026-08-23 (`es_vigente=False`,
rechazadas). **No se encontró ningún valor fabricado/inflado a mano persistido hoy** — las 4
filas tienen valores que corresponden a cálculos reales sobre los parquets.

**`eventos_crudos`** — 30 filas totales:
```
digital-harlequin-possum-procuratorfiscal: 24 filas
test-hybrid-backdated-uid: 6 filas
```
Ningún uid con prefijo `smoketest`. Volumen bajo — sin ruido significativo que limpiar (y de
todos modos, RF-19 documenta explícitamente que esta tabla no tiene TTL/poda como deuda
conocida, no es algo nuevo).

**`drift_alerts`** — 1 fila: `id=2`, uid `digital-harlequin-possum-procuratorfiscal`, lado
`lstm`, fecha `2020-09-08` (fecha claramente sintética/de prueba, no una fecha real de
2026 — coherente con datos de test de la sesión de Fase 2b).

**Tablas existentes en el schema `public`**: `drift_alerts`, `eventos_crudos`,
`historial_politicas`, `historial_reentrenamientos`, `historial_scores`, `metricas_modelo`.

### Procesos huérfanos

`tasklist` filtrado por `uvicorn|python|node|redis-server|postgres`: **sin coincidencias de
`uvicorn`, `python` o `node`** — no hay ningún servidor de desarrollo (API, dashboard) corriendo
en segundo plano. Sí aparecen 7 procesos `postgres.exe` como *Services* de Windows — esto es un
Postgres local instalado como servicio del sistema, **no relacionado con este proyecto** (el
proyecto usa Supabase remoto, sin `DATABASE_URL` local en ningún `.env`) — no requiere acción,
es infraestructura ajena a este repo.

---

## 5. Documentación desactualizada (sin corregir todavía)

- **`docs/general/estado_casos_de_uso.md`** (2026-08-12) — desactualizado en:
  - Línea 25: tabla resumen marca CU-03 como *"Fuera de alcance del 50%, solo diseño
    documentado"* / *"No implementado — solo una preferencia de periodicidad persistida, sin
    pipeline"*. Contradicho por el código: RF-18 a RF-22 están todos implementados (sección 3).
  - Líneas 135-142: marca RF-19/20/21 *"Fuera de alcance — decisión consciente, no hallazgo
    pendiente"*. El propio texto que sigue en esas líneas argumenta por qué se decidió no
    implementarlos — esa decisión fue revertida por trabajo posterior (2026-08-20 a
    2026-08-24) que el documento no refleja.
  - El propio documento se autodeclara desactualizable en su encabezado (líneas 12-14: "ante
    duda entre docs y código, el código manda") — no es una inconsistencia indebida, pero su
    tabla resumen y su sección CU-03 quedaron objetivamente obsoletas y no deberían citarse sin
    la advertencia de fecha.
  - El resto del documento (CU-01, CU-02, CU-04) sigue siendo una descripción razonablemente
    fiel del estado actual — no se encontró contradicción de código en esas secciones.

- **`docs/general/checklist_cumplimiento_50.md`** (2026-08-09/13) — desactualizado en:
  - Línea 38 (RNF-06): dice *"`--revert` siempre retorna exit code 0 aunque `icacls
    /remove:d` falle internamente ... no corregido"*. El fix está en código desde el
    2026-08-24 (`agent/main.py:259-275`, con tests que lo cubren). El estado sigue siendo
    Parcial, pero por otra razón (irreversibilidad de `terminar_procesos`, no por el bug).
  - Línea 42 (RNF-10): dice *"No implementado — No existe proceso de reentrenamiento
    automático en runtime"*. Correcto en su momento (2026-08-09/13); el trabajo de RF-20
    (2026-08-22) lo implementó después. Hoy es Implementado.
  - El resto del checklist (RF-01 a RF-17, RNF-01/02/05/07/08/09/11/12) sigue vigente sin
    contradicción encontrada.

- **`CLAUDE.md`** (2026-08-24) — es la fuente correcta y actualizada; sus afirmaciones sobre
  RF-18 a RF-22, RNF-06 y RNF-10 se verificaron ciertas contra el código, no solo repetidas.
  Único matiz no capturado ni siquiera ahí: la distinción entre la fila id=6 (automática,
  datos mínimos) y la fila id=14 (manual, con el `cantidad_eventos` de valor no creíble) de
  `historial_reentrenamientos` — ver sección 2.

---

## Resumen — deuda técnica ya aceptada vs. hallazgos nuevos

**No son hallazgos nuevos** (ya documentados como decisión consciente, no repetir como bug):
RF-02 (sin TLS), RF-13 (sin alta de reglas nuevas), RF-24/25 (umbral fijo no configurable),
auth fail-open, retención sin poda de `eventos_crudos`, irreversibilidad de `terminar_procesos`,
promoción de modelo genuinamente nuevo aún sin ejercitar (RF-21).

**Hallazgos que sí ameritan actualizar documentación** (no bugs de código, solo desalineación
doc↔código):
1. `estado_casos_de_uso.md` — CU-03/RF-19-21 deben pasar de "fuera de alcance"/"no
   implementado" a "implementado" (sección 3 y 5).
2. `checklist_cumplimiento_50.md` — RNF-06 y RNF-10 deben actualizarse a su estado real
   (sección 3 y 5).
3. La distinción id=6 (automático, incompleto) vs id=14 (manual, con dato de
   `cantidad_eventos` no creíble) en `historial_reentrenamientos` no está documentada en
   ningún lado — vale la pena aclararla si se va a citar "la corrida real del 2026-08-23" como
   evidencia de que el camino automático fue ejercitado de punta a punta (sección 2).
