# RF-24/25: umbral de "usuario en aprendizaje" configurable en runtime

Rama: `feature/cu04-umbral-configurable`. Fecha: 2026-08-27.

## Parte 0 — análisis: ¿20 eventos es razonable?

Hasta esta sesión, `UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS = 20` era una constante fija en
`hybrid_service.py`, sin evidencia empírica documentada (mismo criterio de transparencia
que `w_iso`/`vida_media_dias`/`regla_piso`, ver CLAUDE.md "Configuración: fija vs.
runtime"). Antes de exponerla como configurable, se corrió un análisis rápido sobre datos
reales para tener con qué justificar el default si se pregunta en la presentación.

**Fuente 1 descartada — `eventos_crudos` (Postgres, captura en vivo vía RF-19):** solo 32
filas / 4 uids en el momento del análisis — insuficiente para conclusión estadística
alguna (es la tabla de captura real del agente, con muy poco uso local acumulado).

**Fuente 2 usada — `data/processed/clean_valid_*.parquet`** (salida de Fase2 sobre
CLUE-LDS, la misma población de referencia que ya usa el análisis de
`personal_risk_percentile`, ver CLAUDE.md): 17 archivos, 291 uids categorizados como
"valid" (excluye explícitamente `service_account`, `anonymous_ip`, `low_activity` — las
otras 3 categorías del dataset, que no representan un usuario humano típico), 8.49M
eventos con timestamp real.

Resultado (script ad-hoc, solo lectura, no versionado):

| Métrica | Valor |
|---|---|
| uids con `>=20` eventos totales | 291 / 291 (100%) |
| tiempo hasta el 20.º evento — p25 | 0.58 h (35 min) |
| tiempo hasta el 20.º evento — mediana | 68.5 h (~2.9 días) |
| tiempo hasta el 20.º evento — p90 | 2231.7 h (~93 días) |
| eventos acumulados en el 1.er día calendario — mediana | 11 |
| uids con `<20` eventos en su 1.er día | 173 / 291 (59.5%) |
| uids con `>=20` eventos en su 1.er día | 118 / 291 (40.5%) |

**Lectura:** en el caso típico (mediana), 20 eventos no se agota trivialmente por ruido de
fondo — corresponde a un orden de magnitud de "más de un día de actividad real", y el
usuario mediano ni siquiera llega a 20 eventos en su primer día. Al mismo tiempo, hay
variancia enorme entre usuarios (p25 vs. p90 difieren en más de 3 órdenes de magnitud) y
un 40% de usuarios activos sí agota el umbral en su primer día — un umbral único fijo para
toda la población es una simplificación conocida, no una calibración fina.

**Recomendación:** mantener `20` como default (orden de magnitud razonable, consistente
con el diseño original de Accion 1), pero la variancia observada respalda volverlo
runtime-configurable (RF-24/25) para que el operador pueda ajustarlo según el contexto de
despliegue, sin requerir un cambio de código. No se aplicó ningún cambio de valor en esta
sesión — solo la posibilidad de configurarlo.

## Parte 1 — implementación

Mismo patrón que el resto de la configuración runtime-editable (`config_store.py`,
lectura desde Redis con fallback a default de módulo), tomando `EVENTOS_RECIENTES_REDIS_KEY`
(config escalar simple, sin hermanos en la misma key) como plantilla más cercana en vez del
patrón lectura-modificación-escritura de `ReentrenamientoConfig` (que sí tiene 3 campos
compartiendo una key).

- **`api/app/scoring/config_store.py`**: `UMBRAL_APRENDIZAJE_REDIS_KEY =
  "scoring:config:umbral_aprendizaje"`, `UMBRAL_APRENDIZAJE_DEFAULT = 20`,
  `UMBRAL_APRENDIZAJE_MIN = 1`, `UMBRAL_APRENDIZAJE_MAX = 1000` (cota arbitraria de
  sanidad, no una constante de negocio calibrada). `get_umbral_aprendizaje()` /
  `set_umbral_aprendizaje()` / `_validate_umbral_aprendizaje()`.
- **`api/app/scoring/hybrid_service.py`**: se eliminó la constante
  `UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS` del módulo. `_mutate()` lee
  `umbral_aprendizaje = get_umbral_aprendizaje()` una vez por evento (mismo lugar/patrón
  que ya usa `get_umbrales()`/`get_acciones()` dentro del mismo closure), y lo pasa a
  `_peso_personal()`, `_sin_score_response()`, `state.en_aprendizaje()` y al campo de
  salida `umbral_aprendizaje`. `N_MIN` del blend de `personal_baseline` (Fase 2a) sigue
  reusando este mismo valor, ahora dinámico en vez de la constante fija — sin crear una
  constante nueva, mismo criterio que el diseño original.
- **`api/app/scoring/routes.py`**: nuevos `GET /config/aprendizaje` (`require_api_key`) y
  `PUT /config/aprendizaje` (`require_admin_key`), mismo patrón que `/config/eventos`. Los
  3 call-sites que antes importaban la constante desde `hybrid_service`
  (`POST /eventos` vía `EventoScoreOut`, `GET /usuarios/{uid}/score`, `GET /usuarios`)
  pasaron a leer `get_umbral_aprendizaje()` de `config_store` (una sola vez antes del loop
  en el listado, para no repetir el GET a Redis por uid).
- **`api/app/scoring/schemas.py`**: `AprendizajeConfig` (campo
  `umbral_usuario_nuevo_total_events: int`), mismo shape que `EventosConfig`.
  `AuditoriaEntryIn.form` documenta el nuevo valor `'aprendizaje'`.
- **`redis_state.py`**: sin cambios — `UserScoringState.en_aprendizaje(umbral, ...)` ya
  recibía el umbral por parámetro desde su diseño original (CU-04), pensado justamente
  para evitar acoplarse a una constante de módulo.
- **Frontend**: `types/schemas.ts` (`AprendizajeConfigSchema`,
  `UMBRAL_APRENDIZAJE_MIN/MAX`), `types/index.ts` (tipo `AprendizajeConfig`),
  `api/aprendizaje.ts`, `hooks/useAprendizaje.ts` (mismo patrón React Query +
  `recordAuditEntry` que `useReentrenamiento.ts`), `components/AprendizajeThresholdForm.tsx`
  (mismo patrón que `RetrainingPeriodForm.tsx`, adaptado a un único campo numérico), nueva
  sección "Umbral de aprendizaje" en `ThresholdsConfigPage.tsx` (mismo grid de 2 columnas
  que ya tiene "Acción por nivel" y "Periodicidad de reentrenamiento"). `AuditForm` en
  `lib/auditLog.ts` extendido con `'aprendizaje'`.
- **No se tocó** `nivel_sugerido`/`assign_nivel_con_piso()` — sigue sin ablandarse durante
  el aprendizaje, solo `accion_id` (Accion 1), decisión ya tomada y vigente.
- `LearningProgressBadge.tsx` no requirió cambios: ya leía `umbral`/`en_aprendizaje` como
  props desde la respuesta de la API, sin hardcodear 20.

## Validación

- `npx tsc --noEmit` (frontend): 0 errores.
- `python -m py_compile` sobre los 4 archivos backend editados: sin errores de sintaxis.
- API levantada en local contra Redis (Upstash) y Postgres (Supabase) reales:
  - `GET /config/aprendizaje` sin configurar → `{"umbral_usuario_nuevo_total_events": 20}`
    (default).
  - `PUT /config/aprendizaje` con `25` → persiste, `GET` posterior lo confirma.
  - `PUT` con `0` (fuera de rango) → `400` con mensaje de validación.
  - `PUT` sin `X-API-Key` admin → `403`.
  - `POST /eventos` de prueba tras el `PUT` de `25` → `EventoScoreOut.umbral_aprendizaje
    == 25` y `en_aprendizaje == true` (total_events por debajo del nuevo umbral) — confirma
    el flujo completo `config_store` → `hybrid_service` → respuesta.
  - Config revertida a `20` y uid de prueba (`test_rf24_verificacion`) borrado
    (`DELETE /usuarios/{uid}`) al terminar, para no dejar contaminación en el Redis real.
- No se probó manualmente el formulario en el dashboard (navegador) en esta sesión — solo
  `tsc --noEmit` y curl directo contra la API. Pendiente de una pasada visual antes de dar
  el formulario por completamente verificado end-to-end.
