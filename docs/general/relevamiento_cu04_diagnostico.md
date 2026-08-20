# Diagnóstico CU-04 — Alta de usuario nuevo / cold-start

> Relevamiento READ-ONLY (2026-08-20). Sin cambios de código. Evidencia verificada contra el
> código real de la rama `mejoraDashboard`, no supuestos. Ver `docs/general/requerimientos_funcionales_50porciento.md`
> (fuente de RF/HU) y `docs/general/estado_casos_de_uso.md` (snapshot previo de CU-01 a CU-04).

---

## 0. Estado real de la rama `coldstart-mejoras-pre18`

**La premisa de "rama divergente sin mergear" es falsa.** `origin/coldstart-mejoras-pre18`
apunta exactamente al commit `f2abe5a` ("mejora agente + fix error riesgo", 2026-08-11), que ya
es ancestro directo de `mejoraDashboard` (aparece linealmente en su `git log`, no vía merge
commit). `git merge-base --is-ancestor origin/coldstart-mejoras-pre18 mejoraDashboard` → `YES
merged`. `git diff mejoraDashboard...origin/coldstart-mejoras-pre18 -- api/app/scoring/hybrid_service.py`
→ vacío. No hay commits únicos en esa rama ni conflictos posibles porque no hay divergencia. La
rama solo existe en remoto — no existe local (`git rev-parse --verify coldstart-mejoras-pre18`
→ error).

El código de "Acción 1" (umbral de 20 eventos) **ya está en la rama de trabajo actual**, no es
algo por traer de otro lado.

Nota aparte, fuera de alcance de este relevamiento pero relevante: `git status` muestra working
tree sucio (cambios sin commitear en `agent/*.py` y `api/app/scoring/{auth,routes,schemas}.py`).
No se analizó ese diff porque no fue pedido, pero antes de tocar `routes.py`/`schemas.py` para
lo de la sección 3 conviene revisar qué hay pendiente ahí.

---

## 1. Qué existe hoy vs. qué pide RF-23/27 y HU-11/13

Fuente formal: `docs/general/requerimientos_funcionales_50porciento.md` — Módulo 6 (línea 92) y
Épica 4 (línea 321), ambos marcados **"FUERA DE ALCANCE DEL 50%"** explícitamente en el
documento. Confirmado también en `docs/general/estado_casos_de_uso.md:118-136`: *"Estado real:
cero código"* para CU-04 formal.

Lo que sí existe en código (`api/app/scoring/hybrid_service.py:39-58,183-188`) es **"Acción
1"** — un mecanismo más rudimentario, documentado como mitigación puntual de CU-01, no como
implementación de CU-04 (`estado_casos_de_uso.md:55-58`: *"no es una implementación de CU-04,
que requeriría una línea base personal real"*).

| Req | Texto exacto | Cubierto hoy | Evidencia |
|---|---|---|---|
| **RF-23** | "El agente debe comenzar a recolectar y reportar eventos del usuario desde el momento en que se instala/activa" | **Sí, de hecho** (arquitectura ya lo hace desde siempre — no hay "modo inactivo" del agente) | `agent/collectors.py` — todos los colectores arrancan al iniciar el proceso |
| **RF-24** | "La API debe identificar cuándo un usuario no cuenta con línea base suficiente (umbral mínimo **configurable** de días/eventos) y **marcarlo en un estado 'en período de aprendizaje'**" | **Parcial y débil.** Umbral existe (`UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS = 20`, `hybrid_service.py:45`) pero: (1) solo eventos, no días; (2) **fijo en código, no configurable** — comentario propio del código lo confirma: *"No configurable en runtime todavia... requiere evidencia empirica adicional"* (`hybrid_service.py:43-44`); (3) **no existe ningún campo de estado explícito.** `UserScoringState` (`redis_state.py:154-177`) no tiene campo `en_aprendizaje`/`cold_start`/similar — grep confirmado sin resultados. La única señal es indirecta: `accion_id == "alertar"` | `hybrid_service.py:45,185`; `redis_state.py:154-177` |
| **RF-25** | "Aplicar durante el aprendizaje una política más permisiva/informativa **configurable** (ej. solo alertas sin bloquear)" | **Parcial.** Sí ablanda `accion_id` a `"alertar"` cuando `total_events < 20` y el evento no toca recurso sensible (`hybrid_service.py:183-188`). Pero: (1) **no toca `nivel_sugerido`** — el nivel calculado (puede ser `critico`) sigue mostrándose sin ablandar, solo cambia qué acción de enforcement se ejecuta; (2) **regla de piso no tiene warm-up** — confirmado en `relevamiento_score_hibrido_cu04.md` §4: "no existe ningún mínimo de eventos antes de que la regla de piso pueda aplicar"; caso real reproducido: uid nunca visto → primer evento → `nivel_sugerido="critico"` (`sesiones_19.md:40-72`); (3) política no es runtime-configurable | `hybrid_service.py:107-188` |
| **RF-26** | "Dashboard debe mostrar usuarios en aprendizaje en vista diferenciada, con indicador de progreso hacia la línea base" | **0%.** Ningún endpoint expone `total_events` ni el umbral (`EventoScoreOut`/`UsuarioResumen` en `schemas.py:64-80` no lo tienen — confirmado por grep). Cero componente de progress bar en `frontend/src` (grep `progress`/`Progress` → 0 resultados). Cero badge/vista diferenciada para "en aprendizaje" | `schemas.py:64-80`; frontend sin componentes relacionados |
| **RF-27** | "Transición automática al alcanzar el umbral, reflejada en el dashboard" | **Backend: sí, de hecho, ya funciona así** — el chequeo `state.total_events < UMBRAL...` (`hybrid_service.py:185`) se recalcula en cada evento, así que al cruzar 20 el próximo evento automáticamente cae al `else` (mapeo normal de acciones, línea 188). No hace falta job ni trigger explícito. **Dashboard: 0%** — no hay nada que reflejar porque RF-26 no está construido | `hybrid_service.py:183-188` |

### Cobertura conceptual estimada (parte a)

| Req | % cubierto |
|---|---|
| RF-23 | ~90% (satisfecho por arquitectura existente, sin gap real) |
| RF-24 | ~15% (umbral existe pero fijo y sin estado explícito — el corazón del requisito falta) |
| RF-25 | ~40% (ablanda acción, no nivel; no configurable; regla de piso sin warm-up) |
| RF-26 | 0% |
| RF-27 | ~35% (mecanismo backend automático ya funciona; falta la mitad "dashboard refleja") |
| **Promedio ponderado** | **~30-35%** |

Lectura honesta: no es que falte "un poco" en cada uno — **falta específicamente el campo de
estado consultable (RF-24) y todo el lado dashboard (RF-26/RF-27)**, que es justo lo que HU-11
y HU-12 piden como entregable observable. La parte de enforcement (RF-25) ya tiene una solución
parcial funcionando en producción, aunque más cruda que lo que pide el RF (no configurable, no
toca nivel).

---

## 2. Ruido de fondo — `ProcessCollector` sin filtrar

**Sigue vigente, confirmado en el código actual** (`agent/collectors.py:214-248`, clase
`ProcessCollector`): itera `psutil.process_iter()` completo sin allowlist/denylist/filtro de
owner — a diferencia de `AppAccessCollector` (sí usa allowlist, línea ~291) y `NetworkCollector`
(sí filtra por owner/scope, líneas 350-353).

Documentado con medición empírica en `docs/general/accion1_excepcion_recurso_y_ruido_fondo.md`
(sesión 2026-08-11, **decisión pendiente, fix no implementado** — línea 199 del doc: *"Decisión
pendiente, no implementar fix aún"*):
- Corrida real (~91s de agente activo, sin acción deliberada del usuario): `total_events` pasó
  de 0 a 19 — a un evento de agotar el umbral.
- Peor caso medido (shell/herramientas de fondo activas): ~1 evento/segundo sostenido.

**Impacto directo sobre CU-04 en escenario real (no demo puntual):** sí, es un problema
estructural, no cosmético. Si el umbral de "aprendizaje" es puramente `total_events < 20` y
`ProcessCollector` genera ruido no accionado por el usuario, el período de aprendizaje se agota
en **1-2 minutos de sistema encendido**, no en los días/eventos de actividad real que RF-24
insinúa ("umbral mínimo de días/eventos"). Esto vacía de sentido práctico tanto RF-24 como
RF-26 (la barra de progreso llegaría al 100% casi al instante, sin que el usuario haya hecho
nada) — **es un bloqueante conceptual para CU-04, no un detalle secundario**, y no fue
resuelto en la sesión que lo encontró.

---

## 3. Cambios mínimos para cerrar CU-04 formalmente (parte b)

No es una reescritura — son extensiones acotadas sobre lo que ya existe (Acción 1 como base).

**API (`api/app/scoring/`):**
1. `redis_state.py` — agregar campo(s) a `UserScoringState`, ej. `en_aprendizaje: bool` (o
   derivarlo en lectura desde `total_events`, ver pregunta 1 abajo) con default compatible con
   estados ya persistidos en Redis (dataclass con default cubre esto, pero confirmar el
   mecanismo de (de)serialización antes de asumir).
2. `schemas.py` — agregar a `EventoScoreOut` (línea 64) y `UsuarioResumen` (línea 74):
   `en_aprendizaje: bool`, `total_events: int`, y el umbral (o `eventos_faltantes`) para que el
   frontend pueda construir la barra de progreso sin hardcodear el 20.
3. `routes.py` — poblar esos campos al construir las respuestas (líneas ~115-123 y ~224-233).
4. Resolver el punto de RF-24 "corregir el ruido de fondo" (sección 2) — sin esto, cualquier
   indicador de progreso es engañoso. Mínimo: filtrar `ProcessCollector` (allowlist como
   `AppAccessCollector`, o excluir del conteo del umbral) — opciones ya listadas en el doc de
   sesión, decisión pendiente del autor.

**Frontend (`frontend/src/`):**
5. `types/schemas.ts` — extender `EventoScoreOutSchema`/`UsuarioResumenSchema` con los campos
   nuevos (y nota aparte: ya existe una desalineación previa — `accion_id` viaja en el schema
   Pydantic pero el Zod schema TS no lo declara; confirmar cómo Zod maneja hoy campos no
   declarados antes de asumir que agregar campos es sin riesgo).
6. Crear componente de progreso — **no existe ninguno reusable hoy** (grep sin resultados), hay
   que construirlo desde cero.
7. `UsersListPage.tsx` / `UserDetailPage.tsx` / `UserScoreCard.tsx` — vista diferenciada
   (badge/agrupación) + la barra de progreso nueva.

**Documentación:**
8. Actualizar `CLAUDE.md` (glosario + "Configuración: fija vs runtime") según lo que se decida
   en preguntas 2/3 abajo — obligatorio por el propio flujo de trabajo del proyecto (punto 7).

**Validación:**
9. `scripts/run_regression_test.py` no cubre acción/estado, solo score — no detecta regresiones
   acá. Validación manual mínima: `scripts/ensayo_demo_pep.py` con un uid fresco, confirmando
   que los campos nuevos aparecen y la transición ocurre al cruzar el umbral.

---

## 4. Riesgos sobre CU-01/CU-02 si se formaliza este estado (parte c)

- **CU-01 (demo):** si algún script de demo (`demo_exfil.py`, `ensayo_demo_pep.py`) corre
  contra un uid fresco (sin 20 eventos previos), el enforcement ya se ablanda hoy por Acción 1
  — no es nuevo. Pero agregar un badge visible "en aprendizaje" en el dashboard puede confundir
  al evaluador en pleno demo de CU-01 si el uid de la demo no tiene historial suficiente: vería
  "en aprendizaje, solo alerta" en vez de la reacción dramática de `terminar_y_denegar` que
  CU-01 busca mostrar. **Verificar que los scripts de demo usan/generan un uid con >20 eventos
  antes de la parte de CU-01**, o documentar explícitamente que deben.

- **CU-02 (config de acciones por nivel):** hallazgo no documentado hasta ahora — Acción 1
  **ignora silenciosamente** el mapeo `nivel→accion_id` que el admin configura vía
  `PUT /config/acciones` cuando `total_events < 20` (`hybrid_service.py:183-188`, el `elif`
  bypasea el `get_acciones()[nivel_sugerido]` normal). Si el dashboard ahora etiqueta
  visiblemente a un usuario como "en aprendizaje", un admin que configuró, por ejemplo,
  `crítico → terminar_y_denegar` puede esperar que se respete y no lo hace. Esto ya pasa hoy,
  pero formalizar el estado lo hace más visible/confuso. Requiere decisión (ver pregunta 5).

- **Contrato Redis:** agregar campos a `UserScoringState` es aditivo pero toca una estructura
  compartida por `update_state()` (WATCH/MULTI/EXEC, `redis_state.py`) — confirmar que estados
  ya persistidos sin el campo nuevo deserializan bien (no asumir, testear con un uid existente
  antes de dar por cerrado el cambio).

---

## 5. Preguntas — requieren decisión del autor antes de escribir código

1. **¿`nivel_sugerido` debe ablandarse también durante el aprendizaje**, o se mantiene como hoy
   (solo se ablanda `accion_id`, el nivel calculado sigue mostrándose tal cual, incluso
   `critico`)? Si sí, toca la regla de piso (`nivel_minimo`), que es constante fija de negocio
   — requiere evidencia documentada según `CLAUDE.md`.
2. **¿El umbral se queda en "20 eventos" fijo, o RF-24 exige también un componente de días**
   (ej. "7 días O 20 eventos, lo que ocurra primero")? Afecta el diseño del campo de estado y
   del cálculo de progreso para RF-26.
3. **¿El umbral pasa a ser runtime-editable desde el dashboard** (como pide "configurable" en
   RF-24), o se mantiene hardcodeado como hoy? Cambia si hay que sumar un endpoint
   `PUT /config/...` nuevo o alcanza con exponer la constante actual en modo lectura.
4. **¿Se resuelve primero el ruido de `ProcessCollector`** (sección 2), o se formaliza CU-04
   sabiendo que el indicador de progreso va a saturarse en minutos en cualquier demo con el
   agente corriendo? Recomendación: resolverlo antes o en paralelo — si no, RF-26/HU-12 quedan
   implementados pero sin sentido práctico.
5. **¿El override silencioso de Acción 1 sobre la config de acciones del admin (CU-02)** se
   mantiene tal cual, o debe convivir de otra forma con `PUT /config/acciones`?
6. Confirmar límite de alcance: **nada de baseline personal por usuario ni reentrenamiento** —
   eso queda fuera, es post-CU-04.

---

## Fuentes de este relevamiento

Lectura directa de código y docs, sin supuestos: `git log`/`git diff`/`git merge-base` sobre
`coldstart-mejoras-pre18`, `api/app/scoring/hybrid_service.py` (completo), `redis_state.py`,
`schemas.py`, `routes.py`, `agent/collectors.py`, `agent/config.py`,
`docs/general/requerimientos_funcionales_50porciento.md`,
`docs/general/estado_casos_de_uso.md`, `docs/general/relevamiento_score_hibrido_cu04.md`,
`docs/general/accion1_modo_usuario_nuevo.md`,
`docs/general/accion1_excepcion_recurso_y_ruido_fondo.md`, `frontend/src/types/schemas.ts`,
`frontend/src/pages/{UserDetailPage,UsersListPage}.tsx`, `frontend/src/components/UserScoreCard.tsx`.
No se ejecutó ni modificó nada.
