# Implementación: validación estricta de esquema en POST /eventos

2026-08-28, rama `feature/rf-validacion-esquema` (creada desde `analysis/rf-validacion-esquema`), sobre el diagnóstico `docs/general/relevamiento_validacion_esquema.md`. Sin commit — pendiente del autor.

## 1. Qué se implementó

### `api/app/scoring/schemas.py`

- **`time` con rango razonable**: `_validate_time_iso8601` extendido. Nuevas constantes módulo-nivel `TIME_MAX_FUTURE = timedelta(minutes=5)` y `TIME_MAX_PAST = timedelta(days=90)`. Después del parseo ISO8601 ya existente, si el `datetime` resultante quedó naive se asume UTC (mismo criterio que ya aplicaba el `.replace("Z", "+00:00")` de antes); se compara contra `datetime.now(timezone.utc)` y se levanta `ValueError` (→ 422 automático vía Pydantic, mismo patrón que el resto del validador) si excede cualquiera de las dos cotas.
- **`id` no negativo**: `id: int` → `id: int = Field(ge=0)`. No se tocó ningún otro uso de `id` en el resto del código (confirmado por el diagnóstico: hoy solo se persiste en `eventos_crudos`, no participa del scoring).

### `api/app/scoring/main.py`

- Middleware `limitar_tamano_body_eventos`, registrado con `@app.middleware("http")` dentro de `create_scoring_app()`, junto al `CORSMiddleware` ya existente. Chequea únicamente `request.method == "POST" and request.url.path == "/eventos"` (el router no tiene prefix, así que la ruta real es `/eventos` exacto) — otros endpoints (`PUT /config/*`, etc.) no se ven afectados. Si el header `Content-Length` supera `MAX_EVENTO_BODY_BYTES = 262144` (256 KB), devuelve `413` con `JSONResponse` antes de llamar a `call_next`. Solo mira el header, no hace streaming/chunked-body accounting — consistente con el pedido y con el criterio de simplicidad del proyecto.

No se tocó `params`, `location`, `role`, `isLocalIP`, scoring, features, notebooks, ni ningún otro endpoint.

## 2. Resultado de cada caso de validación

Probado con `TestClient(app)` (bajo `with`, para disparar `lifespan`/`load_artifacts`), `SCORING_FAKE_REDIS=1`, sin `SCORING_API_KEY`/`SCORING_ADMIN_KEY`.

| caso | esperado | resultado |
|---|---|---|
| `uid` numérico (`123`) | 422 (sin cambios) | **422** — `string_type` en `uid`, confirmado sin regresión |
| `time` no parseable (`"ayer"`) | 422 (sin cambios) | **422** — `"time debe tener formato ISO8601"`, sin regresión |
| Campo requerido faltante (`type`) | 422 (sin cambios) | **422** — `"Field required"`, sin regresión |
| `time` año `0001` | 422 (nuevo) | **422** — `"time no puede tener mas de 90 dias de antiguedad"` |
| `time` año `9999` | 422 (nuevo) | **422** — `"time no puede estar mas de 5 minutos en el futuro"` |
| `id` negativo (`-1`) | 422 (nuevo) | **422** — `greater_than_equal`, `ctx: {"ge": 0}` |
| Body normal (`id` positivo, `time` actual) | 200, sin regresión | **200 OK** |
| Body `POST /eventos` > 256 KB (`params` inflado a ~300 KB) | 413 (nuevo) | **413** — `"Body excede el limite de 256 KB para POST /eventos"` |

Los 8 casos pedidos se comportan como se esperaba. Sin regresiones detectadas en los 3 casos ya cubiertos por el diagnóstico original.

## 3. Regression test (`scripts/run_regression_test.py`)

**No se pudo correr completo en este entorno**: falla antes de llegar al replay, por un fixture faltante preexistente y no relacionado con este cambio —

```
FileNotFoundError: ...\reports\score_hibrido\ejemplos_decaimiento.csv
```

Ese archivo no existe en el árbol de trabajo actual; no fue tocado ni generado por esta implementación. Es un gap de entorno/datos preexistente, no una consecuencia de los cambios de este documento.

**Para no dejar la pregunta central sin responder**, se verificó directamente el punto que el diagnóstico ya anticipaba como riesgo: se tomó el mismo mecanismo que usa el script (`TestClient` sobre `app.scoring.main.app`, `SCORING_FAKE_REDIS=1`) y se reprodujeron los primeros eventos reales de un fixture de regresión existente (`reports/score_hibrido/regresion_fase7/big-maroon-lynx-radiocontroller.jsonl`, mismo uid que usa el script para el caso de convergencia de historial completo, `FULL_HISTORY_CONVERGENCE_UID`).

Resultado — **confirmado, no es un caso aislado**:

```
2017-07-07T10:00:02Z -> 422  "time no puede tener mas de 90 dias de antiguedad"
2017-07-07T10:00:03Z -> 422  "time no puede tener mas de 90 dias de antiguedad"
2017-07-07T10:00:03Z -> 422  "time no puede tener mas de 90 dias de antiguedad"
```

El dataset real (`data/clue.json`, y por extensión todos los fixtures de `reports/score_hibrido/regresion_fase7/*.jsonl` extraídos de él) tiene timestamps de **2017**. `run_regression_test.py` reproduce ese historial completo vía `POST /eventos` (`scripts/run_regression_test.py:1-3`, docstring). Con la ventana de 90 días del punto 1, **el primer evento de cada usuario ya rechaza con 422**, y por lo tanto el replay entero del script fallaría — no es un caso límite marginal, es el 100% del dataset de regresión.

## 4. Hallazgo no previsto — impacto en pruebas/demo existentes

Este no es un problema del código nuevo en sí (la ventana de 90 días funciona exactamente como se pidió), sino un **conflicto directo con la infraestructura de testing existente**:

- `scripts/run_regression_test.py` (el único test automatizado del repo, según CLAUDE.md) queda **inutilizable tal cual** mientras la ventana de 90 días esté activa en `EventoIn`, porque reproduce datos históricos de 2017 vía el mismo endpoint que ahora los rechaza.
- Cualquier otro script/demo que reproduzca eventos de `data/clue.json` o de `reports/score_hibrido/regresion_fase7/*.jsonl` tal cual (sin reescribir `time` a "ahora") tendría el mismo problema — no se relevó exhaustivamente cuáles además de `run_regression_test.py` lo hacen, por estar fuera del alcance pedido para esta sesión.
- No se aplicó ningún workaround (ni excepción para testing, ni flag para desactivar la ventana, ni reescritura de timestamps en los fixtures) — no fue pedido, y tocar la regla de negocio o los fixtures sin instrucción explícita del autor iría contra la filosofía de "cambios a parámetros de negocio requieren evidencia documentada, no intuición" de CLAUDE.md.

**Queda para que el autor decida** (no resuelto en esta sesión): si `run_regression_test.py` debe reescribir los `time` de los eventos replayados a timestamps recientes antes de mandarlos (cambiaría la naturaleza de la comparación offline/online, hoy pensada para reproducir el historial real tal cual), si la ventana de 90 días debe ser desactivable en un modo test, o si se acepta que el regression test quede roto hasta una decisión de este tipo.
