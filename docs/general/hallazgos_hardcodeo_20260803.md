# Hallazgos de hardcodeo tipo isLocalIP — barrido rápido

Fecha: 2026-08-03
Alcance: barrido rápido, **no exhaustivo**, sobre `agent/`, `api/app/scoring/` y
`frontend/src/`, buscando valores hardcodeados sospechosos que se hagan pasar por datos
reales (booleanos fijos, TODO/FIXME, mocks en el flujo principal) — la misma clase de
defecto que tenía `isLocalIP` antes del fix documentado en
`docs/general/fix_isLocalIP_y_versionado_politicas_20260803.md`. Ningún ítem de esta
lista fue corregido — es un insumo para que el autor decida qué vale la pena tocar.

Resultado general: cero marcadores `TODO`/`FIXME`/`HACK`/`XXX` en los tres árboles.

## 1. `resolve_country`/`country_provider` — función gemela de `isLocalIP`, no auditada por el fix

`agent/collectors.py:419` (`resolve_country`) y `:433` (`country_provider`).

Por qué es sospechoso: comparte el mismo patrón de override-file y la misma estructura
que `resolve_is_local_ip`/`is_local_ip_provider` (`collectors.py:488,507`) — los
docstrings de ambas parejas se declaran explícitamente "mismo patrón que". El bug de
`isLocalIP` vivía justo en esta familia de funciones (literal fijo en vez de cálculo
real). `resolve_country` no fue tocado por el fix de `isLocalIP` — vale re-auditar si
tiene la misma clase de defecto potencial (comportamiento fail-open/fail-closed, parseo
del archivo de override) o si ya estaba bien desde el principio.

## 2. `fake_redis_activo` — seam de test intencional, pero riesgo de quedar activo sin querer

- `api/app/scoring/redis_state.py:85` — `def fake_redis_activo() -> bool:` → `return
  os.getenv("SCORING_FAKE_REDIS") == "1"` (línea 88)
- Usado en `api/app/scoring/main.py:24,35-36` (warning en logs si está activo) y
  `api/app/scoring/routes.py:31,277` (expuesto en la respuesta de `/health` como
  `redis_modo`)

Por qué es sospechoso: no es hardcodeo silencioso — está gateado por env var y logueado
con warning cuando se activa, así que no se hace pasar por dato real sin avisar. Se lista
igual porque `docs/api/salud_diagnostico_20260803.md:8` nota que **todos los ensayos
hasta ahora corrieron con `SCORING_FAKE_REDIS=1`** — el camino con Redis real puede estar
sub-testeado, vale confirmar antes de una demo que dependa de persistencia real.

## 3. Defaults de configuración vía `os.getenv(..., default)`

- `agent/config.py:20` — `DEFAULT_API_URL = "http://localhost:8001"`
- `api/app/scoring/main.py:78` — `origins = os.getenv("SCORING_CORS_ORIGINS",
  "http://localhost:5173").split(",")`
- `api/app/scoring/redis_state.py:19` — `REDIS_URL = os.getenv("REDIS_URL",
  "redis://localhost:6379/0")`

Por qué se listan: son los únicos hardcodeos de IP/`localhost` encontrados en los tres
árboles. Ninguno es un hardcodeo ciego — los tres son defaults de `os.getenv` overrideables
por variable de entorno. Prioridad baja, incluidos porque el barrido los pidió
explícitamente.

## 4. Campo `isLocalIP` en el contrato — gap estructural ya conocido, no nuevo

`api/app/scoring/schemas.py:16-17` (`EventoIn`) sigue aceptando `role`/`isLocalIP` sin que
ningún módulo de `api/app/scoring/` los lea (confirmado por grep antes y después del fix,
según el propio fix doc). No es un hardcodeo — es un campo del contrato sin consumidor.
Ya está documentado como gap estructural en `docs/api/arquitectura_api.md:636-637` y
`docs/api/review_funcionamiento_api.md:436-439`; se menciona acá solo para que quede
junto al resto de los hallazgos de esta familia.

## 5. `frontend/src/lib/auditLog.ts` — verificado, sin hallazgos nuevos

Se leyó el archivo completo al corregir Tarea 3 de esta misma sesión (consistencia de
docs): ya no queda ningún mock/hardcodeo residual — `recordAuditEntry` llama
`postAuditoria()` (API real vía `POST /config/auditoria`), es best-effort con `.catch`
que solo loguea, sin fallback a `sessionStorage`. Nada que listar acá.

## Fuera de alcance de este barrido

`legacy/app/` no fue incluido (fuera de las tres carpetas pedidas y CLAUDE.md ya marca
`legacy/` como código muerto que no debe tratarse como referencia). Se detectó de paso, en
`docs/api/arquitectura_api.md:94`, que `legacy/app/routes/ingestion.py` tiene un stub con
`TODO` y respuesta enlatada — mencionado acá solo como nota, no como hallazgo accionable,
dado que `legacy/` está fuera de alcance.
