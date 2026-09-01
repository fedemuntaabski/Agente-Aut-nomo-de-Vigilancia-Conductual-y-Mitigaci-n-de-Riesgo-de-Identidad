# Diagnóstico: score~26 + nivel "Alto" + acción "alertar" en tabla Eventos recientes

Fecha: 2026-08-11

## Reporte original

Corriendo `demo_exfil.py`, la tabla "Eventos recientes" del dashboard mostraba filas como:

```
8/11/2026, 11:11:00 AM  app_disabled  26.46  Alto  alertar  python.exe
8/11/2026, 11:10:51 AM  file_deleted  26.47  Alto  alertar  dump_14.tmp
8/11/2026, 11:10:43 AM  file_created  26.59  Alto  alertar  dump_14.dat
```

Con umbrales vigentes (`bajo[0,40)`), 26 cae en banda "bajo", no "alto". Con el mapeo de
acciones por defecto (`alto -> terminar_procesos`), "alertar" no debería aparecer junto a
"Alto". Se pidió determinar si el desacople está en la vista, en el mapeo, o en el cálculo
real del score.

## Veredicto

**No hay bug de cálculo (`hybrid_service.py`) ni de vista (frontend).** Son dos mecanismos
distintos, ambos explicables con evidencia, uno de ellos (b) confirmado en vivo como una
config runtime actualmente desviada del default:

| Campo mostrado | Explicación | Estado |
|---|---|---|
| `nivel="Alto"` con `score≈26` | `regla_piso`: comportamiento documentado y esperado | Código, no requiere acción |
| `accion="alertar"` con `nivel="Alto"` | Override de `scoring:config:acciones` en Redis (`alto->alertar` en vez de `terminar_procesos`) | **Confirmado activo hoy** — requiere decisión |

## Parte A — Origen de la tabla (solo lectura de código)

**Tabla**: `frontend/src/pages/UserDetailPage.tsx:101-142`, sección "Eventos recientes".
Passthrough puro, sin lógica de negocio local:
- `evento.risk_score_hibrido` — línea 124, solo `.toFixed(2)` para formato.
- `evento.nivel_sugerido` — línea 127, vía `<RiskBadge nivel={...} />`; `RiskBadge.tsx:26-38`
  solo mapea el string a un estilo/ícono estático, no recalcula nivel contra umbrales.
- `evento.accion_id` — línea 129, renderizado verbatim (`{evento.accion_id ?? '—'}`), sin
  tabla de mapeo local.

**Fuente de datos**: `GET /usuarios/{uid}/eventos-recientes`
(`frontend/src/api/eventosRecientes.ts:5-7`). `frontend/src/api/client.ts:15-28` confirma que
`request()` solo hace `schema.parse(await res.json())` (validación Zod) — cero transformación
numérica.

**Conclusión Parte A**: el frontend no es la fuente del desacople.

## Parte A.1 — `demo_exfil.py` es pista falsa

`scripts/demo_exfil.py` nunca hace HTTP, nunca construye payload, nunca imprime
score/nivel/acción — solo simula actividad de filesystem (`write_text`/`rename`/`unlink`)
para que el agente la detecte vía polling. El diff sin commitear en este archivo (guard
`destino.unlink()` antes de `rename()`, defensivo contra `FileExistsError` en Windows) es
irrelevante al desacople reportado.

El script que sí hace `POST /eventos` en loop e imprime una tabla score/nivel/acción es
`scripts/ensayo_demo_pep.py:129-151`, pero su columna "acción" la recalcula localmente
(`acciones_previstas(nivel)`, línea 62-71) contra la lógica de enforcement del agente —
nunca imprime literalmente "alertar". Tampoco es la fuente de la tabla reportada (que es la
del dashboard, no la de consola).

## Parte A.2 — Backend de `/eventos-recientes`

`api/app/scoring/routes.py:161-167`: lee la lista Redis `scoring:{uid}:eventos` (ring buffer
RF-09, `redis_state.py:254-284`, cap default 30 vía `push_recent_event`/`list_recent_events`).
Esto es una desviación deliberada y documentada (RF-09) del invariante "Redis no persiste
eventos crudos" — agregada específicamente para esta feature de historial reciente.

Punto crítico verificado: `accion_id` queda **congelado al momento del evento**, no se
recalcula al leer. `hybrid_service.py:162`: `accion_id = get_acciones()[nivel_sugerido]`,
evaluado una única vez con el config vigente en ese instante, y empujado ya resuelto a
`push_recent_event` (`hybrid_service.py:183-190`). El endpoint de lectura
(`list_recent_events`) hace solo `json.loads` sobre el blob guardado — cero llamada a
`get_acciones()` en el camino de lectura.

## Parte B — Mecanismo 1: `nivel="Alto"` con `score≈26` (regla_piso)

`hybrid_service.py:156-160` + `scripts/_score_common.py:85-101` (`assign_nivel_con_piso`):
si IsoForest (`is_anomaly_iso`, `isoforest_service.py:81`) o LSTM
(`is_anomaly_lstm_user = risk > percentil 95`, `lstm_service.py:79`, solo bajo cobertura
completa) marcan anomalía de forma independiente, `nivel_sugerido` se pisa a mínimo "alto"
sin importar cuán bajo sea el score combinado. Documentado explícitamente en
`models/score_hibrido/config_score_hibrido.json:23-26`
(`"regla_piso": {"nivel_minimo": "alto", "condicion": "is_anomaly_iso OR is_anomaly_lstm_user"}`).

Nota: `EventoScoreOut` no expone `is_anomaly_iso`/`is_anomaly_lstm_user` directamente, así
que no se puede confirmar desde la respuesta cruda cuál de los dos disparó el piso para estos
eventos puntuales — pero el mecanismo en sí está confirmado por código y es exactamente
consistente con score bajo + nivel alto. **No es un bug.**

## Parte B — Mecanismo 2: `accion="alertar"` con `nivel="Alto"` (config override, confirmado en vivo)

Verificación en vivo realizada contra la instancia real de Redis (Upstash, `REDIS_URL` en
`.env` raíz — la misma que usa el sistema en las demos, no un Redis local descartable):

Stack Docker Compose (`docker_config/docker-compose.yml`) resultó **no utilizable para esta
verificación**: el contenedor `api` crashea al build actual —
`ModuleNotFoundError: No module named '_audit_common'`. Causa: `Dockerfile.api` solo hace
`COPY api/ .`, y `artifacts.py:20-23` resuelve `SCRIPTS_DIR` como
`REPO_ROOT/scripts` con `REPO_ROOT = Path(__file__).resolve().parents[3]` — dentro del
contenedor esto apunta fuera de `/app` a un path que no existe, porque `scripts/` nunca se
copia a la imagen ni se monta (el volumen de compose es `../api:/app`, no el repo completo).
Es un problema de infraestructura de Docker preexistente, separado de este diagnóstico — no
se tocó `Dockerfile.api` ni `docker-compose.yml` (fuera de alcance de este pedido).

Se corrió la API en el host directamente (`.venv` ya existente en la raíz, deps ya instaladas)
con `uvicorn app.scoring.main:app`, que carga el `.env` real de la raíz vía `load_dotenv`
(`api/app/scoring/main.py:14-27`) — apuntando genuinamente a Redis/Upstash real, no a un
stand-in. Resultado de `GET /config/acciones`:

```json
{"bajo":"alertar","medio":"alertar","alto":"alertar","critico":"terminar_y_denegar"}
```

vs. `GET /config/umbrales`:

```json
{"bajo":[0.0,40.0],"medio":[40.0,70.0],"alto":[70.0,90.0],"critico":[90.0,100.0001]}
```

**Umbrales**: idénticos al default, sin desvío. **Acciones**: `alto` está mapeado a
`"alertar"` en vez del default `ACCIONES_DEFAULT["alto"]="terminar_procesos"`
(`config_store.py:109-114`). Esto confirma, sin ambigüedad, que en algún momento se ejecutó
`PUT /config/acciones` (`routes.py:248-254`) escribiendo `alto->alertar` en la key Redis
`scoring:config:acciones`, y **esa sobreescritura sigue activa hoy** — no es un estado
pasado ya revertido.

Actualización (sesión post-50%, 2026-09-01): este override dejó de ser un hallazgo de
diagnóstico sin explicar — el autor confirmó que es una decisión deliberada, no un leftover
de prueba a revertir (ver `CLAUDE.md`, sección "Restricciones y limitaciones conocidas", y
entrada de glosario `accion_id`). `ACCIONES_DEFAULT` sigue sin tocarse a propósito.

Esto explica exactamente el patrón observado: cada evento de las filas reportadas, al
procesarse, calculó `accion_id = get_acciones()["alto"]` = `"alertar"` (el valor vigente en
ese momento), y ese valor quedó congelado en el ring buffer `scoring:{uid}:eventos`.

## Parte C — ¿Hace falta tocar código?

No. Ni `hybrid_service.py`, ni `_score_common.py`, ni umbrales, ni `regla_piso` están
involucrados — ambos mecanismos son comportamiento de código correcto. El desacople completo
se explica por (a) una regla de negocio documentada (`regla_piso`) funcionando como se
diseñó, y (b) un estado de configuración runtime (`scoring:config:acciones`) que quedó
desviado del default, probablemente de una sesión de prueba anterior donde se hizo
`PUT /config/acciones` y no se revirtió.

## Recomendación (acción operativa, no cambio de código)

Decidir con el autor si el mapeo `alto->alertar` fue intencional (ej. una prueba de la
feature de mapeo runtime) o quedó así por descuido. Si no fue intencional, revertir a
default con `PUT /config/acciones` (`{"bajo":"alertar","medio":"alertar",
"alto":"terminar_procesos","critico":"terminar_y_denegar"}`) antes de la próxima demo, para
que el enforcement real (`terminar_procesos`) se dispare como se espera en nivel "alto". No
se revirtió automáticamente en este diagnóstico — es una decisión del autor, no un bug de
código a corregir unilateralmente.

Nota aparte (no se actúa sobre esto aquí, va como observación para el roadmap): el cambio de
`scoring:config:acciones` no queda versionado ni logueado en ningún lado — no hay forma de
saber cuándo ni por qué se hizo el override. Si se quiere evitar que esto vuelva a pasar sin
que nadie lo note, sería una mejora a proponer aparte (auditoría de cambios de config), fuera
de alcance de este diagnóstico puntual.
