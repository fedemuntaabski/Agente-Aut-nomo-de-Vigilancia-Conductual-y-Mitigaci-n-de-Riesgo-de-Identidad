# Sesión — CU-04 formal: estado `en_aprendizaje` (cold-start)

Rama `feature/cold-start`, creada desde `mejoraDashboard`. Ningún commit hecho en esta sesión —
todo queda en el working tree para revisión y commit manual del autor.

Punto de partida: `docs/general/relevamiento_cu04_diagnostico.md` (relevamiento read-only de la
misma fecha). Cobertura previa de CU-04 ~30-35%; ya existía "Acción 1" (ablanda `accion_id` a
`"alertar"` mientras `total_events < 20`) pero sin campo de estado explícito, sin exposición por
API y sin nada en el dashboard.

## Qué se hizo

1. **Fix de ruido de fondo en `ProcessCollector`** (`agent/collectors.py`, `agent/config.py`,
   `agent/main.py`). `ProcessCollector` iteraba `psutil.process_iter()` sin ningún filtro,
   documentado como bloqueante conceptual para CU-04 (medido en
   `docs/general/accion1_excepcion_recurso_y_ruido_fondo.md`: ~3 eventos de ruido puro en 75.6s
   sin actividad del usuario; ~19 eventos en 91s, a un evento de agotar el umbral de 20).
2. Método derivado `UserScoringState.en_aprendizaje(umbral)` en `api/app/scoring/redis_state.py`
   — no persistido, no toca `_deserialize`/`asdict`, sin riesgo de romper blobs viejos en Redis.
3. Campos nuevos de solo lectura en `EventoScoreOut`/`UsuarioResumen`
   (`api/app/scoring/schemas.py`): `en_aprendizaje`, `total_events`, `umbral_aprendizaje`.
4. Poblados en los 4 sitios de construcción reales (no 3 — se encontró uno extra durante la
   implementación, ver hallazgos): `hybrid_service.py:_mutate`, `hybrid_service.py:
   _sin_score_response`, `routes.py:get_score`, `routes.py:list_usuarios`.
5. Zod schemas extendidos (`frontend/src/types/schemas.ts`) — confirmado que `z.object()` en
   Zod v4 es "strip" por default (agregar campos declarados no rompe `.parse()`).
6. Componente nuevo `frontend/src/components/LearningProgressBadge.tsx` (no existía ninguno
   reusable de progreso) — mismo shape que `RiskBadge`/`CoverageBadge`, más barra de progreso.
   Nuevos tokens Tailwind `--learning-bg/text/border` en `frontend/src/index.css`, mismo patrón
   que `--risk-*`/`--coverage-*` (dark/light/`@theme`).
7. Usado en `UserScoreCard.tsx` (junto a `RiskBadge`/`CoverageBadge`), `UserDetailPage.tsx`
   (pasa las props nuevas) y `UsersListPage.tsx` (columna nueva "Aprendizaje").
8. `CLAUDE.md` actualizado: glosario (`en_aprendizaje`), sección "Configuración: fija vs.
   runtime" (`UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS` ahora expuesto en lectura), y nota en
   "Restricciones y limitaciones conocidas" sobre el denylist de `ProcessCollector`.
9. `scripts/ensayo_demo_pep.py` extendido para imprimir `en_aprendizaje`/`total_events` en cada
   fila del ensayo.

## Decisiones tomadas durante la sesión (no especificadas de antemano)

- **Umbral: solo eventos (20), sin componente de días** — confirmado explícitamente por el
  usuario ante la pregunta abierta #2 del relevamiento (RF-24 sugiere "días/eventos", pero se
  descartó por evitar inventar regla de negocio nueva sin evidencia empírica).
- **Fix de ruido: denylist de nombres de proceso**, no filtro por owner/sesión. Se descartó
  el filtro de owner (mirror de `NetworkCollector`) como única solución porque `svchost.exe`
  (SYSTEM) sí queda filtrado, pero `chrome.exe` (mismo usuario que el agente) no — y es
  justamente el tipo de ruido medido en el doc de sesión previo. Se descartó excluir tipos de
  evento del conteo del umbral sin tocar el colector (no resuelve el problema en origen) y subir
  el umbral (requiere evidencia empírica nueva, ya señalado como pendiente en el código).
  Validado en vivo contra el proceso real de esta máquina: `svchost.exe` efectivamente queda
  excluido del snapshot de `ProcessCollector`.
- **`_sin_score_response` (hybrid_service.py) recibe `total_events` como parámetro nuevo** — no
  estaba en el pedido original ni en el relevamiento; se encontró durante la implementación que
  es un 4to sitio de construcción de `EventoScoreOut` (uid tipo `ipaddress`/volumen de cuenta de
  servicio) que también necesitaba los 3 campos nuevos para no dejar un hueco en el schema.
  `en_aprendizaje` se fija en `False` ahí — el concepto de aprendizaje personal no aplica a ese
  caso.
- **Sin `eventos_faltantes` en el schema** — el frontend lo calcula
  (`umbral_aprendizaje - total_events`) en vez de duplicar superficie de API.
- **`LearningProgressBadge` devuelve `null` cuando ya se cruzó el umbral** — la transición
  automática a evaluación normal queda visible sin lógica adicional en cada page.

## Hallazgo nuevo no previsto

El pedido original (punto 10) pedía verificar si los scripts de demo de CU-01 usan un uid con
más de 20 eventos antes de la parte de `terminar_procesos`/`terminar_y_denegar`. La
investigación encontró algo más específico: **los eventos de archivo que disparan ese
enforcement (`file_created`/`file_written`/`file_renamed`/`file_deleted`, en
`EVENTOS_RECURSO_SENSIBLE`) ya bypasean el ablande de Acción 1 hoy, sin importar `total_events`**
— el enforcement dramático de `demo_exfil.py`/`catalogo_acciones.py` nunca estuvo gateado por el
umbral de 20.

El riesgo real es otro: el badge `en_aprendizaje` que se agrega en esta sesión es puramente
`total_events < 20`, **sin la misma excepción por tipo de evento**. Con un uid fresco, el
dashboard puede mostrar "en aprendizaje" al mismo tiempo que ya se ejecutó
`terminar_y_denegar` — contradicción visual (el badge sugiere modo permisivo, pero ya hubo
enforcement duro). No se corrigió, tal como se pidió ("señalalo como riesgo, no lo arregles
vos") — queda para decisión del autor si conviene que `en_aprendizaje` respete la misma
excepción de recurso sensible.

`caso_conexion_red.py` y `caso_app_no_monitoreada.py` sí quedan genuinamente gateados por el
umbral (eventos no sensibles), pero por diseño no apuntan a `terminar_procesos`/
`terminar_y_denegar`, así que no aplica el mismo riesgo.

## Pendiente / no verificado en esta sesión

- **No se pudo correr la validación en vivo contra Redis/Postgres** (paso 9 del plan): este
  entorno no tiene Redis ni Docker disponibles (ni `redis-server`, ni `docker`, ni un contenedor
  corriendo). Se hizo en su lugar una verificación estática: import directo de
  `redis_state.py`/`schemas.py`/`hybrid_service.py`/`routes.py` sin errores, `EventoScoreOut`/
  `UsuarioResumen` exponen los 3 campos nuevos, `UserScoringState.en_aprendizaje(20)` devuelve
  el booleano esperado, y el denylist de `ProcessCollector` efectivamente excluye `svchost.exe`
  del snapshot real de esta máquina. **Falta correr `scripts/ensayo_demo_pep.py` con la API y
  Redis reales para confirmar la transición automática de `en_aprendizaje` al cruzar el umbral.**
- `scripts/run_regression_test.py` tampoco se corrió por la misma razón (además de no cubrir
  este cambio, según ya estaba documentado).
- Frontend: `npx tsc -b --noEmit` corrió limpio (exit 0) sobre todos los archivos tocados —
  confirma tipos correctos, pero no reemplaza probar la UI real en el navegador (no se levantó
  el dashboard contra una API viva en esta sesión, por la misma falta de Redis).
- La desalineación preexistente `accion_id` (Pydantic sí, Zod no) mencionada en el relevamiento
  se dejó exactamente como estaba — fuera de alcance de este cambio.
- El override silencioso de Acción 1 sobre `PUT /config/acciones` (CU-02) se mantiene tal cual,
  ahora visible vía el badge — no se le agregó lógica nueva, según lo pedido.
