# Correcciones pre-50% aplicadas — 2026-08-13

Resumen de ejecución del prompt de corrección de hallazgos de la auditoría pre-50%
(`auditoria_codigo_pre50.md`, `verificacion_requerimientos_50.md`,
`analisis_sistema_completo_post50.md` §10), sobre la rama `mejoraDashboard`.

## Bloque 1 — 4 diffs Categoría A

Aplicados los 3 diffs de código y el diff de documentación, tal cual estaban vetados:

1. **`api/app/scoring/routes.py`** — helper `_con_fallback_postgres(fn, *args, default, **kwargs)`,
   agregado después de `router = APIRouter()`. Reemplaza los 3 `try/except (SQLAlchemyError,
   RuntimeError)` en `list_usuarios_historial`, `get_config_auditoria` y `health` por llamadas al
   helper, mismo default y mismo criterio de excepción por sitio.
2. **`api/app/scoring/routes.py`** — helper `_fecha_str(valor)`, reemplaza el patrón
   `.isoformat() if hasattr(...) else ...` duplicado en `get_historial_usuario` y
   `get_config_auditoria`.
3. **`api/app/scoring/config_store.py`** — helper `_get_dict_config(key, default)`, `get_acciones()`
   y `get_notif_niveles()` delegan en él. Los otros 4 pares get/set (`umbrales`,
   `periodo_reentrenamiento`, `emails_admin`, `eventos_recientes_limite`) no se tocaron, según lo
   acotado por el propio doc de auditoría.
4. **`docs/api/arquitectura_api.md`** — agregados los dos bloques de corrección de la sección 1.5
   del doc de auditoría (notif_cooldown en §3.4, gate real de `notificar_admin` en §3.1 paso 17),
   más una tercera corrección no pedida explícitamente pero necesaria por consistencia: §3.6
   describía la misma condición vieja (`accion_id == "notificar_admin"`) que el punto 2 ya corregía
   en §3.1 — se corrigió ahí también, mismo bloque de trabajo.

### Resultado de `run_regression_test.py`

Corrida obligatoria después de los 3 cambios de código (1-3), con `SCORING_API_KEY=` y
`SCORING_ADMIN_KEY=` vacías en el entorno (instrucción del propio script para no chocar con
`TestClient`, que nunca manda `X-API-Key`):

```
SCORING_API_KEY= SCORING_ADMIN_KEY= python scripts/run_regression_test.py
```

Resultado: **1 discrepancia, exactamente la conocida y aceptada.**

```
[MISMATCH] big-maroon-lynx-radiocontroller 2022-09-29: esperado=31.421232 actual=30.500986 diff=0.920245 (tolerancia=0.5)
```

Es el caso ya documentado en el docstring del propio script (residuo permanente y esperado del
decaimiento exponencial sobre una señal LSTM que estuvo evolucionando toda la vida del usuario —
propiedad matemática, no defecto). Ningún otro usuario ni fecha dio MISMATCH. **Gate pasado, se
continuó con el resto del prompt.**

## Bloque 2 — `api/.env.example`

Reemplazados los valores reales commiteados por placeholders: `SMTP_USER`, `SMTP_PASSWORD`,
`SMTP_FROM` (credenciales reales de Gmail) y `GEMINI_API_KEY` (key real de Google AI Studio).
`SCORING_ADMIN_KEY`/`ADMIN_PASSWORD`/`OPERADOR_PASSWORD` ya eran placeholders, sin tocar.

**Pendiente del lado del autor, fuera del alcance de este agente**: las credenciales reales
siguen vivas en Gmail/Google AI Studio y en el historial de git. Rotarlas (nuevo App Password,
nueva API key) requiere acceso a esas consolas.

## Bloque 3 — Documentación desincronizada

- **3.1** — Corregidos los comentarios obsoletos en `frontend/src/pages/ThresholdsConfigPage.tsx`
  (líneas 43-46) y `frontend/src/lib/dashboardAuth.ts` (líneas 5-14), que decían "login
  desconectado/pospuesto". Reescritos para reflejar que el login está conectado hoy
  (`App.tsx:115` ruta `/login`, `ProtectedShell` gatea por sesión), pero sigue siendo solo un
  gate de UX vía `sessionStorage` — la autorización real de los 4 PUT `/config/*` sigue siendo
  exclusivamente `X-API-Key`/`VITE_SCORING_ADMIN_KEY`, sin cambios. Cambio de comentario
  únicamente, cero impacto en comportamiento.
- **3.2** — **Ya satisfecho, no se re-aplicó nada.** `checklist_cumplimiento_50.md` en
  `mejoraDashboard` ya tenía el texto corregido del commit `48b1830` sobre el estado del login
  (llegó vía el merge `692689d`, previo a esta sesión). Verificado con
  `git diff 48b1830 HEAD -- docs/general/checklist_cumplimiento_50.md` → vacío, antes y después
  del resto de los cambios de este bloque.
- **3.3** — Corregida la contradicción RF-04 en `checklist_cumplimiento_50.md` (líneas 5 y 74-78):
  la nota de exclusión decía "RF-04... corresponde a CU-04, fuera del hito 50%", contradiciendo
  tanto a `requerimientos_funcionales_50porciento.md` (que asigna RF-04 a CU-01) como a la propia
  tabla principal del checklist (que ya evaluaba RF-04 como Implementado). Corregido en ambos
  lugares donde aparecía la afirmación errónea, con nota de qué decía antes y por qué probablemente
  era un error de transcripción (posible confusión con RF-23).
- **3.4** — **Ya satisfecho, no se copió nada.** `estado_casos_de_uso.md` ya existe en
  `mejoraDashboard`, idéntico byte a byte a `origin/demo50%` (llegó por el mismo merge `692689d`).
  Verificado con `git diff origin/demo50% HEAD -- docs/general/estado_casos_de_uso.md` → vacío.

**Hallazgo no pedido explícitamente pero relevante**: `origin/demo50%` ya estaba completamente
mergeada en `mejoraDashboard` antes de empezar este prompt (merge commit `692689d`) — el supuesto
de desincronización entre ambas ramas que motivaba los pasos 3.2/3.4 y el Bloque 5 no era
correcto para el estado actual del repo. Ver Bloque 5 para el detalle completo.

## Bloque 4 — Nota RF-08 "modo usuario nuevo" (texto agregado, no decisión cerrada)

Agregada nota en `requerimientos_funcionales_50porciento.md` (junto a la tabla del Módulo 2, RF-08)
y actualizada la fila RF-08 en `checklist_cumplimiento_50.md`, documentando que para uids con
`state.total_events < 20` (fuera de eventos sobre recurso sensible), `accion_id` se sobreescribe a
`"alertar"` en vez del mapeo configurable — comportamiento real desde el commit `f2abe5a`, validado
en su momento con regression test, pero no reflejado hasta ahora en ningún documento formal de
requerimientos.

Encuadrado explícitamente como mitigación operativa de cold-start dentro de **CU-01**, **no** como
implementación de CU-04 (que requeriría una línea base personal real, RF-23/RF-25).

**Queda abierto**: el autor todavía tiene que confirmar si este encuadre es el que quiere mantener,
o si prefiere otra caracterización (por ejemplo, exponerlo como parámetro configurable en una
iteración futura, o formalizarlo como un RF nuevo). No se tomó ninguna decisión de alcance por
cuenta propia — solo se documentó el estado real tal como lo describe
`verificacion_requerimientos_50.md`.

## Bloque 5 — Plan de reconciliación de ramas (propuesta, sin ejecutar)

Escrito `docs/general/plan_reconciliacion_ramas.md`. Ningún comando de git con efecto de estado
(merge, cherry-pick, push) fue ejecutado — el documento es solo lectura de lo ya confirmado con
`git log`/`git diff`/`git merge-base`.

Hallazgo central: **no había divergencia real que reconciliar**. `origin/demo50%` es un ancestro
directo de `mejoraDashboard` (`git merge-base` = tip de `demo50%`), ya absorbida vía el merge
`692689d`. `mejoraDashboard` tiene 4 commits que `demo50%` no tiene (`692689d`, `b223379`,
`8b94ac9`, `f2abe5a`); `demo50%` no tiene ningún commit que `mejoraDashboard` no tenga.

**Recomendación del documento** (no ejecutada, pendiente de autorización del autor): declarar
`mejoraDashboard` la rama canónica formalmente, y actualizar `origin/demo50%` para que apunte al
mismo commit (fast-forward puro, sin riesgo de conflicto dado que es ancestro directo) — o,
alternativamente, dejarla como está y no volver a compararla. Riesgo de conflicto si se mergeara
"de verdad": ninguno, no hay nada que mergear.

**Queda abierto**: cuál de las dos opciones (actualizar `demo50%` vía push, o dejarla congelada)
ejecutar, y cuándo — decisión y acción del autor, fuera de este prompt.

## Archivos tocados

- `api/app/scoring/routes.py` (Bloque 1)
- `api/app/scoring/config_store.py` (Bloque 1)
- `docs/api/arquitectura_api.md` (Bloque 1)
- `api/.env.example` (Bloque 2)
- `frontend/src/pages/ThresholdsConfigPage.tsx` (Bloque 3.1)
- `frontend/src/lib/dashboardAuth.ts` (Bloque 3.1)
- `docs/general/checklist_cumplimiento_50.md` (Bloques 3.3 y 4)
- `docs/general/requerimientos_funcionales_50porciento.md` (Bloque 4)
- `docs/general/plan_reconciliacion_ramas.md` (Bloque 5, archivo nuevo)
- `docs/general/correcciones_pre50_aplicadas.md` (este archivo, nuevo)

Ningún cambio tocó `agent/`, el contrato del evento, ni los parámetros de negocio fijos (`w_iso`,
`vida_media_dias`, umbrales, regla de piso). Nada se commiteó — los cambios quedan en el working
tree de `mejoraDashboard`, a la espera de que el autor revise y decida el commit.
