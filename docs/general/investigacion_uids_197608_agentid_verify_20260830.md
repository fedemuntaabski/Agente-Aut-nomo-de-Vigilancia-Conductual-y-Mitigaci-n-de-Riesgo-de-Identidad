# Investigación puntual: uids `197608` y `agentid-verify-uid` (2026-08-30)

Continuación de `docs/general/diagnostico_regression_vs_pipeline_real_20260830.md`.
Investigación 100% read-only (Redis real vía `REDIS_URL`, Postgres real vía
`SUPABASE_DB_URL`, mismo patrón de conexión que `scripts/manage_agent_key.py` /
`scripts/verify_hash_chain.py`). **No se ejecutó ningún DELETE ni ninguna escritura** en
esta sesión — ni en Redis, ni en Postgres, ni en código.

## Por qué esta investigación

El diagnóstico previo agrupó "contaminación de `eventos_crudos` por la corrida cortada de
`run_regression_test.py`" como "todo lo insertado el 28/08" (12,420 filas por `ts`), y listó
aparte 13 uids `smoketest-*`/`test-*` ya conocidos con 0 claves vivas en Redis. Quedaron 2
uids sin investigar puntualmente porque coincidían de fecha con ese bucket: `197608` y
`agentid-verify-uid`. A diferencia de los 13 conocidos, estos 2 **sí tienen claves vivas**
(`scoring:{uid}`, `scoring:{uid}:eventos`) — señal de que podrían no ser el mismo replay.

## Hallazgo central: la contaminación real no es "todo el 28/08"

El diagnóstico previo agrupó por `ts` (timestamp del evento, que en un replay es la fecha
*simulada* del dataset histórico, no la fecha real de inserción). El eje correcto para
aislar la corrida cortada es `created_at` (hora real de inserción, wall-clock).

Histograma real de `created_at` el 28/08 (UTC):

| hora | filas |
|---|---|
| 09:00–14:59 | 9 |
| 17:00 | 8 (uid `197608`) |
| 18:00 | 5,799 |
| 19:00 | 6,605 |

Dentro de la ventana 18:00–20:00 (12,404 filas), desglosado por uid:

| uid | filas | `created_at` min | `created_at` max |
|---|---|---|---|
| `structural-teal-starfish-homeeconomist` | 8,215 | 18:39:07 | 19:08:55 |
| `big-maroon-lynx-radiocontroller` | 4,163 | 19:08:55 | 19:24:18 |
| `digital-harlequin-possum-procuratorfiscal` | 24 | 18:39:00 | 18:39:07 |
| `auth-tier-test` | 1 | 18:05:11 | — |
| `agentid-verify-uid` | 1 | 19:58:57 | — |

Los primeros 3 uids son exactamente los que usa el dataset de fixture de
`reports/score_hibrido/regresion_fase7/*.jsonl` (`scripts/run_regression_test.py:105,232`
carga uids desde `ejemplos_decaimiento.csv`, y esos 3 archivos `.jsonl` están ahí). Forman
una **ráfaga contigua** 18:39:00→19:24:18 (~45 min), consistente con "corrida cortada a mano
a los ~55min" del diagnóstico previo — y coherente con `total = 12,402` filas
(8,215+4,163+24), muy cerca de los "13,188/59,249 eventos procesados" que reportó esa
sesión (la diferencia son los `OperationalError` intermitentes swallowed que el diagnóstico
previo ya documentó).

`auth-tier-test` (18:05) y `agentid-verify-uid` (19:58) caen en el mismo bucket horario
**por coincidencia de reloj**, no porque sean parte de esa ráfaga: `auth-tier-test` ocurre
34 min *antes* de que arranque; `agentid-verify-uid` ocurre 34 min *después* de que termina.
`auth-tier-test` ya estaba catalogado en CLAUDE.md entre los 13 `smoketest-*`/`test-*`
conocidos — no es parte de esta investigación puntual.

Nota aparte (fuera del alcance pedido, dejo constancia): los 3 uids de fixture tienen en
total 27 filas más fuera de esta ventana (`big-maroon-lynx-radiocontroller` +3,
`digital-harlequin-possum-procuratorfiscal` +24) — probablemente de otra corrida en 24/08 o
27/08 (esos días tienen 30 y 146 filas respectivamente en la tabla). No investigado; el
DELETE propuesto más abajo no las toca.

Los 3 uids de fixture **no tienen ninguna clave viva en Redis real** (`scoring:{uid}` no
existe para ninguno) — coherente con que `run_regression_test.py` fuerza
`SCORING_FAKE_REDIS=1`: nunca tocó Redis real, solo Postgres real por el bug ya diagnosticado
(el test no vaciaba `SUPABASE_DB_URL`, fix ya escrito sin commitear en
`scripts/run_regression_test.py` local).

## Uid 1: `197608`

**Redis** (`scoring:197608`, clave viva):
- `total_events = 8`, `last_nivel_sugerido = "critico"`, `last_accion_id = "alertar"`,
  `last_risk_score_hibrido ≈ 79.39`.
- `iso_day`: 8 eventos, un solo `distinct_types = ["file_access"]`, país `"unknown"`.
- `scoring:197608:eventos` (LLEN=8) coincide 1:1 con las 8 filas de `eventos_crudos`.

**Postgres** (`eventos_crudos`, 8 filas, `uid='197608'`):
- Los 8 eventos son **idénticos**: `tipo_evento="file_access"`,
  `payload.params.path = "C:/demo/test.txt"`, `role="empleado"`, `location.country="AR"`,
  `isLocalIP=true`.
- Comprimidos en **10 segundos reales**: `created_at` 17:32:29.758806 → 17:32:39.403708.
- Ocurre **antes** de que arranque la ráfaga de contaminación (17:32 vs 18:39) — no se
  superpone con ella en absoluto.

**Código y docs**:
- Grep del repo completo (código + `docs/`) por `197608`: **0 matches**.
- El uid no aparece en ningún archivo de `reports/score_hibrido/regresion_fase7/*.jsonl` ni
  en `ejemplos_decaimiento.csv` — no pertenece al dataset que replayea
  `run_regression_test.py`.
- No coincide con ninguna convención de naming de uid de test conocida en el repo
  (`smoketest-{timestamp}`, `test-*`, `{adjetivo}-{color}-{animal}-{oficio}` del dataset
  CLUE-LDS). Es puramente numérico, sin precedente.
- Grep adicional bypaseando `.gitignore` (el grep del repo lo excluye — `data/**/*.json`)
  encontró `197608` literal en `data/clue.json`, línea 197608 — pero es el campo `id`
  (número de evento secuencial del dataset), no el `uid` de esa fila: el `uid` real ahí es
  `nice-orange-centipede-taxidriver`. Coincidencia numérica sin relación, no explica el
  origen del uid `197608` en `eventos_crudos`.

**Conclusión**: 8 eventos idénticos a una misma ruta en 10 segundos no es comportamiento
humano — es un script/curl-loop de prueba (la ruta `C:/demo/test.txt` sugiere alguna prueba
manual de filesystem, en el espíritu de `DEMO_ROOT`, pero con un uid numérico ad hoc en vez
de un nombre convencional). **No es replay de `run_regression_test.py`** (no está en su
dataset, y ocurre antes de que esa corrida arrancara). Es un artefacto de prueba de **otra
sesión no documentada**, sin relación con la corrida cortada del 28/08.

## Uid 2: `agentid-verify-uid`

**Redis** (`scoring:agentid-verify-uid`, clave viva):
- `total_events = 1`, `last_nivel_sugerido = "critico"`, `last_accion_id = "alertar"`.
- `iso_day`: 1 evento, `distinct_types = ["proceso_iniciado"]`, país `"AR"`.

**Postgres** (`eventos_crudos`, 1 fila, id=12602):
- `created_at = 2026-08-28 19:58:57.915275+00` — es literalmente el **último `created_at`
  de toda la tabla** (`max(created_at)` global = este mismo valor).
- `tipo_evento = "proceso_iniciado"`, `payload.params = {"process": "verify_agentid.exe",
  "agent_id": "agentid-verify-agent"}`.
- 34 minutos **después** de que terminó la ráfaga de contaminación (19:24:18 → 19:58:57) —
  no se superpone con ella.

**Código y docs**:
- Grep del repo completo por `agentid-verify`: 0 matches literales (el uid nunca quedó
  escrito en ningún archivo).
- `docs/general/agent_id_contrato_prerequisito1_20260828.md` (sesión RF 2.3, prerequisito 1
  — implementación de `agent_id` viajando en `params` del evento, mismo día) documenta un
  "paso 5" de verificación que mandó un `POST /eventos` real con `agent_id` en `params`, sin
  registrar el uid exacto usado.
- El payload encontrado (`process="verify_agentid.exe"`, `agent_id="agentid-verify-agent"`)
  encaja exactamente con ese propósito — nombre de proceso y de agent_id ambos
  autodescriptivos de "esto es una verificación manual de agent_id".
- No está en el dataset de fixture de `run_regression_test.py` (mismo grep, 0 matches).

**Conclusión**: prueba deliberada, de un solo evento, con propósito documentado (verificar
manualmente que `agent_id` viaja correctamente en `params`, RF 2.3 — muy probablemente el
paso 5 exacto de `agent_id_contrato_prerequisito1_20260828.md`, aunque ese doc no dejó
registrado el uid). **No es replay de `run_regression_test.py`** ni está relacionada con la
corrida cortada: es una acción manual distinta, del mismo día, que casualmente corrió 34 min
después de que esa corrida terminara.

## Conclusión general

Ninguno de los 2 uids es replay del test cortado. Tampoco son "datos reales" de un usuario
genuino (ambos son artefactos de prueba por contenido: ráfaga idéntica de 10s en un caso,
proceso literalmente llamado `verify_agentid.exe` en el otro) — pero **no son la
contaminación que se buscaba purgar**, y agruparlos con ella habría sido un falso positivo.

- `197608`: artefacto de prueba de otra sesión, no documentada, no relacionada.
- `agentid-verify-uid`: verificación manual documentada de RF 2.3 (agent_id), no relacionada.

Su destino final (borrar como housekeeping general de datos de prueba, o dejar como
evidencia — mismo dilema ya señalado para los 13 uids `smoketest-*`/`test-*` en CLAUDE.md)
es una decisión aparte del autor, fuera del alcance de esta purga puntual.

## Query de purge corregida

La query ingenua ("todo lo insertado/con `ts` del 28/08") habría borrado también estos 2
uids (y `auth-tier-test`, y las 27 filas de fixture de otra fecha). La query correcta usa
whitelist de los 3 uids de fixture confirmados **y** la ventana horaria contigua exacta de
la ráfaga — así excluye por construcción a cualquier uid no confirmado, sin depender de una
lista de exclusión que haya que mantener actualizada.

```sql
-- Preview: correr primero y confirmar count = 12402 antes de decidir el DELETE
SELECT count(*) FROM eventos_crudos
WHERE uid IN (
    'structural-teal-starfish-homeeconomist',
    'big-maroon-lynx-radiocontroller',
    'digital-harlequin-possum-procuratorfiscal'
)
AND created_at >= '2026-08-28 18:39:00+00'
AND created_at <  '2026-08-28 19:24:19+00';

-- DELETE -- NO ejecutado en esta sesión. A criterio y ejecución exclusiva del autor.
DELETE FROM eventos_crudos
WHERE uid IN (
    'structural-teal-starfish-homeeconomist',
    'big-maroon-lynx-radiocontroller',
    'digital-harlequin-possum-procuratorfiscal'
)
AND created_at >= '2026-08-28 18:39:00+00'
AND created_at <  '2026-08-28 19:24:19+00';
```

Notas sobre esta query:
- No usa `ts::date = '2026-08-28'` (agruparía de más, por fecha simulada del evento, no por
  fecha real de inserción).
- No usa solo `created_at::date = '2026-08-28'` (seguiría incluyendo `197608`,
  `agentid-verify-uid` y `auth-tier-test`, que caen ese mismo día real).
- La ventana horaria (`18:39:00` a `19:24:19`) es la ráfaga contigua real medida en esta
  sesión — más ajustada que "18:00–20:00", para no depender únicamente de la whitelist de
  uid como única barrera de seguridad.
- Pendiente sin resolver, fuera de esta purga: las ~27 filas de estos mismos 3 uids fuera de
  esta ventana (otra fecha, no investigada) — esta query no las toca.
- `auth-tier-test` (ya catalogado) y cualquier otro uid `smoketest-*`/`test-*` de la lista de
  13 conocida en CLAUDE.md **no** están en esta whitelist — su limpieza, si se decide, es un
  DELETE aparte, ya evaluado en la sesión previa.

## Qué se ejecutó en esta sesión

Solo lectura: `GET`/`LLEN`/`LRANGE`/`EXISTS` sobre Redis real, y `SELECT` sobre Postgres
real (Supabase). Ningún `DELETE`, `SET`, `UPDATE` ni cambio de código/config. Conexión con el
mismo patrón que scripts existentes del repo (`.env` → `REDIS_URL`/`SUPABASE_DB_URL`,
`NullPool`, sin persistir ningún script nuevo en el árbol).
