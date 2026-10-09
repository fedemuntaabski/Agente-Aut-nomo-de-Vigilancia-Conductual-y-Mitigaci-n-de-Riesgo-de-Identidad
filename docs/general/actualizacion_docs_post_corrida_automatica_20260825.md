# Actualización de docs post-corrida-automática — 2026-08-25

> Edición de documentación pura (sin tocar `agent/`, `api/`, `frontend/`), rama
> `docs/actualizacion-post-corrida-automatica-20260825`, sin commit — a criterio del autor. Base:
> `docs/general/diagnostico_estado_real_20260825.md` y
> `docs/general/rf20_rf21_corrida_automatica_real_20260825.md`. Listado exacto de qué cambió en
> cada uno de los 3 archivos, para revisar sin diffear a mano.

---

## 1. `docs/general/estado_casos_de_uso.md`

### a) Tabla resumen (fila CU-03) — solo columna "Estado real"

Antes:
```
| CU-03 | Reentrenamiento periódico del modelo | Fuera de alcance del 50%, solo diseño documentado | **No implementado** — solo una preferencia de periodicidad persistida, sin pipeline |
```
Después:
```
| CU-03 | Reentrenamiento periódico del modelo | Fuera de alcance del 50%, solo diseño documentado | **Implementado** — RF-18 a RF-22 implementados y validados en sesiones posteriores al hito del 50% (ver `docs/general/diagnostico_estado_real_20260825.md` y `docs/general/rf20_rf21_corrida_automatica_real_20260825.md`); promoción real de un modelo genuinamente mejor aún sin ejercitarse |
```
Columna "Alcance declarado" quedó intacta (es un hecho histórico, no cambia con el código).

### b) Encabezado de la sección CU-03

Antes:
```
## CU-03 — Reentrenamiento periódico del modelo — alcance mínimo agregado 2026-08-20 (RF-18 + RF-22)
```
Después:
```
## CU-03 — Reentrenamiento periódico del modelo — RF-18 a RF-22 implementados (alcance mínimo agregado 2026-08-20, ciclo automático completo validado 2026-08-25)
```

### c) Bullet RF-19/20/21 — reemplazo completo

Antes:
```
- RF-19, RF-20, RF-21: **Fuera de alcance — decisión consciente, no hallazgo pendiente.**
  HU-09 requiere construir infraestructura de entrenamiento productivo (extracción de eventos,
  aislamiento de proceso, versionado de modelos) que el proyecto deliberadamente no adoptó por
  su filosofía de simplicidad, y que además violaría invariantes de diseño ya vigentes (Redis
  sin eventos crudos, `artifacts.py` de carga única); se prioriza demostrar el mecanismo
  completo (RF-18/22) sobre construir el pipeline pesado sin la robustez productiva que
  requeriría. Ver diagnóstico completo con evidencia file:línea en
  `docs/general/relevamiento_cu03_reentrenamiento.md` y justificación en `CLAUDE.md`.
```
Después:
```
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
```

### d) Bullet RF-22 — ampliado (ya decía "Implementado (versión manual)")

Antes:
```
- RF-22: **Implementado (versión manual).** Cumple el criterio de aceptación de HU-10 ("veo el
  registro correspondiente con sus métricas") sin depender de que RF-19/20/21 existan — el admin
  carga el log a mano después de correr los notebooks, como ya hacía antes de esta entrega.
  El formulario captura los 4 campos de la tabla (fecha, cantidad de eventos, variación de
  métrica, actor), con `actor` opcional — puede quedar NULL si no se completa, mismo criterio
  best-effort que el resto de los campos no obligatorios del sistema. Probado manualmente en la
  UI: alta de una entrada completa y actualización automática de la lista sin refresh.
```
Después:
```
- RF-22: **Implementado (manual + automático).** Cumple el criterio de aceptación de HU-10 ("veo
  el registro correspondiente con sus métricas") tanto por la vía manual (el admin carga el log a
  mano después de correr los notebooks) como por la vía automática, ahora confirmada con datos
  reales: la fila `id=15` (2026-08-25) fue insertada y completada por el propio scheduler, sin
  transcripción manual. El formulario manual captura los 4 campos de la tabla (fecha, cantidad de
  eventos, variación de métrica, actor), con `actor` opcional — puede quedar NULL si no se
  completa, mismo criterio best-effort que el resto de los campos no obligatorios del sistema.
  Probado manualmente en la UI: alta de una entrada completa y actualización automática de la
  lista sin refresh.
```

### e) Párrafo "Veredicto" de CU-03

Antes:
```
**Veredicto:** CU-03 deja de ser "cero código" — RF-18 y RF-22 están implementados end-to-end
(config/persistencia/UI y tabla/endpoints/UI respectivamente). RF-19/20/21 (HU-09, la parte de
mayor prioridad formal) siguen sin implementar, mismo criterio de alcance consciente que
RF-24/25 en CU-04: no es un vacío, es una decisión documentada con la razón puesta por escrito.
No hay script de demo dedicado — la prueba es manual contra la API/dashboard reales (ver
`docs/general/relevamiento_cu03_reentrenamiento.md` sección (b) para el razonamiento de alcance
mínimo detrás de esta entrega).
```
Después:
```
**Veredicto:** CU-03 está implementado end-to-end — los 5 RF (RF-18 a RF-22) tienen evidencia en
código y fueron ejercitados con datos reales, incluyendo una corrida 100% automática de punta a
punta el 2026-08-25 (`historial_reentrenamientos.id=15`, sin intervención manual). Lo único que
sigue pendiente no es el mecanismo sino su resultado: la promoción real con un modelo
genuinamente mejor (hot-swap efectivo) todavía no se ejercitó — la única corrida completa dio
`promovio=False`. No hay script de demo dedicado — la prueba es manual contra la API/dashboard
reales (ver `docs/general/relevamiento_cu03_reentrenamiento.md` para el razonamiento de alcance
original, y `docs/general/rf20_rf21_corrida_automatica_real_20260825.md` para la corrida que
validó el ciclo completo).
```

### f) Sección final "Para quien retome el trabajo" (bullet CU-03/CU-04)

Antes:
```
- CU-03 ya tiene alcance mínimo implementado (RF-18 completo, RF-22 versión manual) — lo que
  falta ahí es el pipeline de entrenamiento productivo real (RF-19/20/21, HU-09), fuera de
  alcance por decisión consciente (ver `CLAUDE.md` y `docs/general/relevamiento_cu03_reentrenamiento.md`).
  CU-04 ya tiene una primera implementación (cold-start + excepción de recurso sensible,
```
Después:
```
- CU-03 está completo: RF-18 a RF-22 implementados, con el ciclo automático de punta a punta
  validado con datos reales el 2026-08-25 (ver `docs/general/rf20_rf21_corrida_automatica_real_20260825.md`).
  Lo único que falta ahí no es mecanismo sino resultado: una promoción real con un modelo
  genuinamente mejor (hot-swap efectivo) todavía sin ejercitarse (ver `CLAUDE.md`).
  CU-04 ya tiene una primera implementación (cold-start + excepción de recurso sensible,
```

**No tocado**: secciones CU-01, CU-02, CU-04.

---

## 2. `docs/general/checklist_cumplimiento_50.md`

### a) Fila RNF-06 (Evidencia + Nota)

Antes (columna Evidencia, fragmento; texto viejo, el bug ya está resuelto, ver "Después"):
```
`agent/main.py:243-253`: `--revert` siempre retorna exit code 0 aunque `icacls /remove:d` falle internamente (bug ya documentado en `docs/agente/hallazgos_agente_2.md:151-178`, no corregido).
```
Después:
```
`agent/enforcement.py:83-89` `RevertOutcome(actions, ok)`; `revert()` devuelve `ok=False` si `icacls` falla; `agent/main.py:259-275` agrega `ok = revert_outcome.ok and resume_outcome.ok` → `return 0 if ok else 1` (fix del 2026-08-24, 12 tests en `agent/tests/test_enforcement_revert.py`).
```
Columna Nota — agregado al final: "El bug de exit code está corregido desde 2026-08-24 — el
estado sigue Parcial únicamente por la irreversibilidad inherente de `terminar_procesos` (no
reversible por naturaleza del SO), no por el bug (ver
`docs/general/diagnostico_estado_real_20260825.md`, sección 3, fila RNF-06)."

Estado de la fila: sigue **Parcial** (sin cambio) — cambió el motivo, no el veredicto.

### b) Fila RNF-10 — reemplazo completo

Antes:
```
| RNF-10 | No implementado | No existe proceso de reentrenamiento automático en runtime (`CLAUDE.md`: "Todo reentrenamiento es manual", pipeline por notebooks `Fase1`-`Fase6`); `PUT /config/reentrenamiento` solo persiste una preferencia de periodicidad, no dispara ni ejecuta nada | Mismo veredicto que la auditoría previa (`sesiones_1.md:151`). No es sorpresa: el propio documento fuente ya marca el Módulo 5/CU-03 (reentrenamiento automático) fuera de alcance del 50%. RNF-10 queda formalmente en el rango de IDs auditado por instrucción explícita, pero no tiene feature en runtime que evaluar. |
```
Después:
```
| RNF-10 | Implementado | Pipeline corre en `asyncio.create_subprocess_exec` (`api/app/scoring/reentrenamiento_scheduler.py:127`), proceso de SO separado del que sirve `/eventos`; `asyncio.create_task` no bloqueante desde el `lifespan` de `main.py` (RF-20). Ejercitado con datos reales el 2026-08-25: ver `docs/general/rf20_rf21_corrida_automatica_real_20260825.md`. | Era correcto al 2026-08-09/13 (no existía nada); el trabajo de RF-20 (2026-08-22 en adelante) lo implementó, confirmado con una corrida automática de punta a punta el 2026-08-25 (`historial_reentrenamientos.id=15`). |
```

### c) Consistencia de agregados

"Resumen RNF":
```
Antes:  Implementado 6 · Parcial 2 (RNF-02, RNF-06) · No implementado 1 (RNF-10) · No verificable 1 (RNF-01).
Después: Implementado 7 · Parcial 2 (RNF-02, RNF-06) · No implementado 0 · No verificable 1 (RNF-01).
```

"Resumen ejecutivo" final:
```
Antes:  ...De 10 RNF en alcance: 6 Implementados, 2 Parciales, 1 No implementado (RNF-10, consecuencia esperada de que el reentrenamiento automático es Módulo 5/CU-03, fuera de alcance del 50%), 1 No verificable sin benchmark en vivo (RNF-01)...
Después: ...De 10 RNF en alcance: 7 Implementados, 2 Parciales, 0 No implementados, 1 No verificable sin benchmark en vivo (RNF-01)...
```

Párrafo "Hallazgo que sí sorprende":
```
Antes (cierre del párrafo):
...y además el exit code de `agent/main.py --revert` siempre devuelve 0 incluso si `icacls
/remove:d` falla internamente al intentar revertir `denegar_carpeta` — un bug ya documentado en
`docs/agente/hallazgos_agente_2.md:151-178` que nunca se corrigió. Vale la pena que esto quede
visible antes de la entrega del 50%.

Después:
...— eso solo ya justifica Parcial. Un segundo problema existía en paralelo: el exit code de
`agent/main.py --revert` siempre devolvía 0 incluso si `icacls /remove:d` fallaba internamente al
intentar revertir `denegar_carpeta` (bug documentado en `docs/agente/hallazgos_agente_2.md:151-178`).
**Ese bug de exit code está corregido desde 2026-08-24** (`agent/main.py:259-275`, cubierto por 12
tests en `agent/tests/test_enforcement_revert.py`) — RNF-06 sigue Parcial hoy únicamente por la
irreversibilidad inherente de `terminar_procesos`, no por el bug.
```

**No tocado**: filas RF-01 a RF-17, RNF-01/02/05/07/08/09/11/12; secciones de HU y "Auditoría de
seguimiento — 2026-08-12".

---

## 3. `CLAUDE.md`

### Bullet "Log de reentrenamientos" — agregado al final (sin reescribir lo existente)

Antes (última oración del bullet):
```
Desde RF-21, `variacion_metrica` de las filas automáticas (`actor="scheduler-automatico"`) ya no
es un placeholder fijo — `comparar_y_promover()` la reemplaza con el resultado real de la
comparación; el flujo manual de este bullet no cambia.
```
Después (misma oración + agregado):
```
Desde RF-21, `variacion_metrica` de las filas automáticas (`actor="scheduler-automatico"`) ya no
es un placeholder fijo — `comparar_y_promover()` la reemplaza con el resultado real de la
comparación; el flujo manual de este bullet no cambia. Tres filas reales ilustran el matiz
automático-vs-manual (ver `docs/general/diagnostico_estado_real_20260825.md` sección 2 y
`docs/general/rf20_rf21_corrida_automatica_real_20260825.md`): `id=6` (2026-08-22,
`actor="scheduler-automatico"`) fue una corrida automática real pero con datos mínimos
(`cantidad_eventos=1`) y `variacion_metrica` sin actualizar — corrida temprana/incompleta;
`id=14` (2026-08-23, `actor="manual-corrida-real"`) fue cargada a mano vía el endpoint manual,
con `cantidad_eventos=50522931` no creíble (no coincide con ningún dato real del sistema) pero
`variacion_metrica` real, transcripta desde una corrida manual del pipeline; `id=15` (2026-08-25,
`actor="scheduler-automatico"`, `cantidad_eventos=30`, coincide con `COUNT(*) FROM
eventos_crudos`) es la corrida 100% automática de punta a punta, sin intervención manual — la
evidencia real de que el camino automático (RF-20+RF-21+RF-22) funciona completo.
```

**No tocado**: "Restricciones y limitaciones conocidas" (bullet CU-03/RF-19-21) — ya documentaba
correctamente que la promoción real con un modelo genuinamente nuevo sigue sin ejercitarse; ese
hecho no cambió con la corrida del 2026-08-25 (`promovio=False`). No se creó ninguna sección
nueva sobre el incidente del apagón — no fue pedido y no había un lugar natural para eso.

---

## Verificación hecha

- Releídos los 3 archivos completos tras editar — sin referencias contradictorias remanentes a
  "RF-19/20/21 fuera de alcance" o "RNF-10 no implementado".
- Ningún archivo de `agent/`, `api/` ni `frontend/` tocado — confirmar con `git diff --stat`.
- Sin commit — a criterio del autor.
