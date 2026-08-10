# Parte A (verificación historial_scores) + Parte B (notificación independiente por nivel)

Sesión 2026-08-10, entrega del 50% (CU-01/CU-02) el 18/08/2026.

## Parte A — Verificación de `historial_scores` (Postgres/Supabase)

### Metodología

1. `GET /health` con la API levantada contra el `.env` de raíz.
2. Query directa a `historial_scores` vía `SUPABASE_DB_URL` (Session Pooler, mismo mecanismo que
   `docs/api/hallazgos_api_3.md`): conteo total, agrupado por uid, y las 10 filas más recientes.
3. Smoke test en vivo con uid descartable `smoketest-historial-20260810`: dos `POST /eventos` con
   `time` en fechas calendario distintas (2026-08-08 y 2026-08-09) para forzar un cierre de día,
   confirmación de la fila nueva, `DELETE /usuarios/{uid}` y confirmación de que la fila desapareció.

### Hallazgos

**`GET /health`**: `postgres_configurado: true`, `postgres_ok: true` — la conexión real funciona.

**Estado de la tabla al momento de esta sesión: 0 filas.** Esto es inesperado respecto al último
estado conocido (memoria de sesión `historial-scores-truncated`, 2026-07-24: 1920 filas, 3 uids
tras un `TRUNCATE` + re-seed deliberado con los 3 presets del simulador). La secuencia
`historial_scores_id_seq` está en `10362` (`is_called=true`) — es decir, ya se insertaron más de
10 mil filas históricamente (bastante más que las 1920 del re-seed de julio), pero hoy la tabla
está vacía. No hay ningún `TRUNCATE`/`DELETE` masivo documentado en las sesiones posteriores
revisadas (`sesiones_18.md`, `sesiones_19.md`, y el resto de `docs/general/`) que explique este
vaciado — es una anomalía sin causa raíz identificada en esta sesión, **no una falla del mecanismo
de escritura** (ver smoke test abajo). No se investigó más a fondo por estar fuera del alcance de
esta verificación (solo lectura); queda como hallazgo a seguir.

No hay 10 filas recientes que listar ni desglose por uid — la tabla está vacía al momento de la
consulta.

**Smoke test (prueba de que el mecanismo funciona hoy, en vivo):**

| Paso | Resultado |
|---|---|
| `POST /eventos` #1 (`time=2026-08-08T10:00:00Z`) | 200, `nivel_sugerido=medio` |
| `POST /eventos` #2 (`time=2026-08-09T09:05:00Z`, cruza el día) | 200, cierre de día detectado |
| Fila en `historial_scores` para el uid | 1 fila: `id=10363, fecha=2026-08-08, risk_score_hibrido=50.99, nivel_sugerido=medio, cobertura=parcial, accion_sugerida='Registrar para revision periodica...'` |
| `DELETE /usuarios/smoketest-historial-20260810` | 204 |
| Fila tras el DELETE | 0 filas — `delete_historial()` sí la eliminó |

Confirma exactamente la semántica documentada en `history_store.py`: la fila persistida es la del
**día que cierra** (2026-08-08, fecha del primer evento), no la del evento entrante que dispara el
cierre. `id=10363` es consistente con el `10362` de la secuencia antes del test — la numeración
sigue avanzando desde el estado previo al vaciado, otra confirmación indirecta de que la tabla
tuvo filas antes y fue vaciada, no que nunca tuvo datos.

### Conclusión Parte A

El mecanismo de escritura (`write_closed_day`, cierre de día reactivo por fecha de evento) y de
borrado (`delete_historial` vía `DELETE /usuarios/{uid}`) funcionan correctamente hoy — probado en
vivo end-to-end. El hallazgo a reportar al autor es que **la tabla está actualmente vacía sin una
causa documentada**, contradiciendo el último estado registrado en memoria (1920 filas/3 uids,
2026-07-24). Si se necesita historial poblado para la demo del 18/08 (ej. para la Escena 7,
opcional), hay que re-sembrar la tabla antes de esa fecha — no asumir que las 1920 filas siguen
ahí.

## Parte B — Notificación independiente por nivel

### Contexto del cambio

Antes: `notificar_admin` era una de las 6 acciones de enforcement, mapeada 1 a 1 por nivel vía
`PUT /config/acciones`. El mail solo se disparaba si esa era la acción resultante para el nivel
del evento (`accion_id == "notificar_admin"` en `hybrid_service.py`). Esto impedía tener, por
ejemplo, `alto → terminar_procesos` y mail simultáneamente — había que elegir una sola acción por
nivel.

Ahora: la notificación es un tick independiente por nivel (`notif_niveles`), evaluado siempre,
sin importar qué acción de enforcement se haya decidido para ese evento.

### Decisión de diseño

- **Nuevo campo** `notif_niveles: dict[str, bool]` en `NotificacionesConfig`, con las 4 keys
  `bajo`/`medio`/`alto`/`critico`. **Default: `{"bajo": false, "medio": true, "alto": false,
  "critico": false}`** — preserva exactamente el comportamiento orgánico de demo que ya existía
  (hoy `medio→notificar_admin` es lo que dispara el mail en la Escena 6; con el default nuevo,
  `notif_niveles.medio=true` produce el mismo resultado sin que nadie tenga que tocar nada).
- El disparo del mail pasa a depender únicamente de `notif_niveles[nivel_sugerido] == True`,
  evaluado en el mismo punto donde antes se chequeaba `accion_id`, después de calcular
  nivel/acción y antes de responder `POST /eventos`. Único call site, sin duplicar lógica.
- **`notificar_admin` se queda en `ACCIONES_VALIDAS`** (catálogo de 6 acciones de enforcement, sin
  cambios) — decisión: menor blast radius, no rompe configuraciones ya guardadas en Redis ni la
  UI de 6 acciones (`AccionesForm.tsx`). Pierde todo efecto especial en el código de notificación:
  es una acción más, no-op respecto al mail, igual que las otras 5 lo eran ya respecto a enforcement
  fuera de su propia categoría.
- `PUT /config/notificaciones` reemplaza completo (`emails_admin` + `notif_niveles` juntos), mismo
  patrón que el resto de la config (`/config/acciones`, `/config/umbrales`) — no hay merge parcial.
- **Riesgo aceptado, no resuelto en este cambio:** si `set_emails_admin` tiene éxito pero
  `set_notif_niveles` lanza `ValueError` (payload inválido), el primero ya quedó persistido en
  Redis — no hay transacción entre ambas escrituras. Ningún endpoint de config en este proyecto usa
  transacciones Redis para escrituras multi-key, así que esto es coherente con el resto del código
  y con la filosofía de no sobre-invertir en robustez fuera del alcance del PFI. Queda documentado
  acá por si se decide resolverlo más adelante.

### Archivos tocados

**Backend:**
- `api/app/scoring/schemas.py` — `NotificacionesConfig.notif_niveles`, docstring reescrito.
- `api/app/scoring/config_store.py` — `NOTIF_NIVELES_REDIS_KEY`, `NOTIF_NIVELES_DEFAULT`,
  `get_notif_niveles()`, `set_notif_niveles()`, `_validate_notif_niveles()` (mismo patrón que
  `_validate_acciones`: exige las 4 keys de `NIVEL_ORDEN`, valores bool).
- `api/app/scoring/routes.py` — `GET`/`PUT /config/notificaciones` leen/escriben `notif_niveles`.
- `api/app/scoring/hybrid_service.py` — único cambio en este archivo: la condición de disparo pasó
  de `response.get("accion_id") == "notificar_admin"` a
  `get_notif_niveles().get(response.get("nivel_sugerido"), False)`. No se tocó nada del cálculo de
  score, `_mutate`, ni la asignación de `accion_id`/`accion_sugerida`.

**Frontend:**
- `frontend/src/types/schemas.ts` — `NotifNivelesConfigSchema` (objeto con 4 booleans) +
  extensión de `NotificacionesConfigSchema`.
- `frontend/src/components/NotificacionesForm.tsx` — 4 checkboxes (uno por nivel, usando
  `NIVEL_ORDEN`), estado local `notifNiveles`, mergeado en el `onSave`. Sin cambios en
  `frontend/src/api/notificaciones.ts` ni `frontend/src/hooks/useNotificaciones.ts` (pass-through
  genérico por schema, el hook de auditoría ya registra el diff automáticamente).
- `npx tsc --noEmit`: sin errores.

### Verificación

1. **`scripts/run_regression_test.py`**: corrido con `SCORING_API_KEY= SCORING_ADMIN_KEY=` (como
   indica su propio docstring), contra los 3 uids históricos (~59 mil eventos de
   `big-maroon-lynx-radiocontroller`, más `digital-harlequin-possum-procuratorfiscal` y
   `structural-teal-starfish-homeeconomist`). Resultado:
   - **`digital-harlequin-possum-procuratorfiscal`** (categoría "cobertura parcial: match exacto
     obligatorio", criterio 1 del docstring): 8/8 fechas, sin diferencias. Esta es la categoría que
     de fallar indicaría un bug real — pasó limpia.
   - **`structural-teal-starfish-homeeconomist`**: solo entradas `[WARMUP]` (diagnóstico, no
     exigido por el script).
   - **`big-maroon-lynx-radiocontroller`**: entradas `[WARMUP]` esperadas durante la convergencia
     inicial, más **1 `[MISMATCH]`** en la última fecha del historial (2022-09-29): esperado
     31.421232, actual 30.500986, diff=0.920245 contra una tolerancia de 0.5. El script terminó con
     `FALLO: 1 discrepancia(s) real(es)`.

   Esta única discrepancia cae exactamente en la categoría que el propio docstring del script
   describe como "residuo pequeño y permanente" del decaimiento exponencial sobre una señal que
   estuvo evolucionando (criterio 2, "cobertura completa al final de TODO el historial" — se exige
   brecha *chica*, no cero). No es la categoría de match exacto obligatorio. Se confirmó con
   `git diff -- api/app/scoring/hybrid_service.py` que el único cambio de esta sesión en ese
   archivo es el import de `get_notif_niveles` y el swap de la condición de disparo del mail — no
   se tocó `_mutate`, el cálculo de `risk_score_hibrido`, ni el manejo de `closed_day`. Por
   construcción, este cambio no puede haber causado esa discrepancia. Se reporta igual, con
   transparencia, como un hallazgo preexistente del pipeline de score (fuera del alcance de esta
   sesión — no se tocó ningún archivo de cálculo) que el autor puede querer investigar aparte,
   posiblemente recalibrando `FULL_HISTORY_TOLERANCE` con evidencia, no ajustándolo a mano.
2. **Default tras arranque limpio**: `GET /config/notificaciones` (Redis sin `PUT` previo) →
   `{"emails_admin": [...], "notif_niveles": {"bajo": false, "medio": true, "alto": false,
   "critico": false}}` — confirmado, coincide con el default que preserva la demo.
3. **Prueba de desacople con uids descartables** (`smoketest-notif-20260810`,
   `smoketest-notif2-20260810`, ambos borrados al final): con `notif_niveles.medio=false` y
   `notif_niveles.alto=true`, un burst de eventos llevó al uid a `nivel_sugerido=alto` con
   `accion_id=terminar_procesos` (el mapeo por defecto, **no** `notificar_admin`). El log de la API
   muestra:
   ```
   notificar_admin: usando narrativa de Gemini (uid=smoketest-notif2-20260810)
   notificar_admin: email enviado a fedemunta@gmail.com, ssantiagomociulsky@gmail.com (uid=smoketest-notif2-20260810)
   ```
   disparado exactamente al cruzar a `alto`, sin ningún intento previo en `bajo`/`medio` (estaban en
   `false`), y con `terminar_procesos` como acción de enforcement activa en simultáneo — prueba
   directa de que el mail ya no depende de `accion_id == "notificar_admin"`. Eventos subsiguientes
   en el mismo nivel loguearon `omitido por cooldown activo`, confirmando que el cooldown de 600s
   sigue intacto y sin relación con este cambio.
4. **Restauración de defaults**: `notif_niveles` vuelto a `{"bajo": false, "medio": true, "alto":
   false, "critico": false}`, `/config/acciones` vuelto a `{"bajo":"alertar",
   "medio":"notificar_admin","alto":"terminar_procesos","critico":"terminar_y_denegar"}` (el mapeo
   de siempre). Ambos uids descartables (`smoketest-notif-20260810`, `smoketest-notif2-20260810`,
   `smoketest-historial-20260810` de la Parte A) fueron eliminados con `DELETE /usuarios/{uid}`.

Confirmado: los defaults nuevos preservan el comportamiento de demo actual sin que nadie tenga que
tocar el dashboard — el mail sigue disparándose orgánicamente al pasar por `medio`, exactamente
como antes de este cambio.

### Documentación actualizada (documentos vivos de la demo — el autor debe tener en cuenta que cambiaron)

- **`docs/general/manual_demo_18082026.md`**: resumen inicial, checklist previo (nuevo ítem para
  `notif_niveles`, corregida la razón de por qué se chequea `/config/acciones`), Escena 6
  reescrita (el mecanismo ya no es "medio→notificar_admin", es `notif_niveles.medio`), y corregida
  la afirmación desactualizada de que "ni DELETE ni reset limpian notif_cooldown" (ese gap ya se
  había corregido en `sesiones_19.md`, antes de este cambio — el manual todavía no lo reflejaba).
- **`docs/general/guion_demo_50porciento_1.md`** (línea ~38): agregada una nota aclarando que, al
  momento de la corrida de 6/6 documentada en la tabla de esa sección, el mail dependía del mapeo
  `medio→notificar_admin`; con este cambio ya no es así, aunque el resultado observado en esa tabla
  histórica no se alteró (solo la explicación del mecanismo).

No se tocó `docs/api/arquitectura_api.md` (fuera del alcance pedido para esta sesión, aunque
también contiene la misma afirmación desactualizada sobre `notif_cooldown` — queda pendiente para
una próxima pasada de documentación).
