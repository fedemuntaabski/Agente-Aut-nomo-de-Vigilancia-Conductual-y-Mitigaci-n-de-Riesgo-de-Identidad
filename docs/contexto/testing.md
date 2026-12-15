# Testing

## Suites

- **API** (`api/tests/`, pytest): 596 aprobadas y 1 omitida en 62 archivos (14/12).
  - Las que hacen `POST /eventos` necesitan los artefactos de modelo. No están versionados (vienen en el paquete del dataset) y sin ellos las pruebas se saltean.
  - `api/tests/conftest.py` fija `SCORING_TERCER_MODELO=iso`, el camino por defecto (el `.env` local puede traer otro), así que la suite corre ese camino. Las 18 pruebas propias de la versión 1 piden la fixture `camino_v1`, que fija `lstm` y recarga los artefactos solo para ese test.
- **Agente** (`agent/tests/`, pytest, solo Windows): 233 pruebas en 19 archivos (09/12).
  - Incluye 3 con `icacls` real (`test_enforcement_icacls_real.py`): deniegan una carpeta temporal, verifican que el acceso falla, revierten y comparan la ACL antes y después.
  - Sin elevación, `icacls /restore` sale con 1300 y el agente usa `/remove:d`.
  - El fixture normaliza la ACL de la carpeta temporal con `icacls /reset` antes de medir: en el runner de GitHub el tmp de pytest trae ACEs explícitas sin herencia automática, y la comparación de antes y después fallaba por eso (09/12, `docs/evaluacion_comparticion_20261209/18_cierre.md`).
  - `test_enforcement_deny_vigente.py`: la denegación se reconoce como vigente leyendo la ACL cuando el listado funciona igual (proceso elevado con `SeBackupPrivilege`, como el runner).
- **Regresión del score** (`scripts/run_regression_test.py [--camino iso|lstm]`): reproduce por `POST /eventos` el historial real de 3 usuarios (67.066 eventos, intercalados por tiempo) y compara el puntaje y el nivel de cada usuario-día cerrado contra la simulación fuera de línea del mismo camino (`scripts/benchmark/puntuar.py`).
  - Tolerancia: 0 diferencias de nivel y |Δ| ≤ 0,5 (`iso`) o ≤ 0,05 (`lstm`).
  - Corre en local, porque necesita los artefactos: unos 22 min en `iso` y 25 min en `lstm`.
  - Cualquier cambio a `hybrid_service.py`, `isoforest_service.py`, `lstm_service.py`, `novedad_service.py` o `ubicacion_service.py` tiene que pasar este test.
- **Frontend** (`frontend/src/**/*.test.ts(x)`, vitest + Testing Library en jsdom): 128 pruebas en 15 archivos (14/12).
  - Cubren el cliente HTTP, los esquemas zod contra respuestas reales, los badges, los formularios de configuración (incluidos los errores de la API), las páginas principales con la API simulada (`src/test/api.tsx`), la guardia de sesión y la vista "Por qué pasó esto" (reglas de nivel del `motivo` y novedad de recurso como contexto).
  - `npm test` corre con cobertura v8 y falla por debajo del piso de `vite.config.ts` (líneas, sentencias y funciones 95 %, ramas 90 %).

Cómo correr la suite de la API en local sin tocar bases reales:

```bash
cd api
SCORING_FAKE_REDIS=1 SUPABASE_DB_URL= python -m pytest
```

`SUPABASE_DB_URL` vacía es necesaria: con una URL real, los tests que hacen `POST /eventos` escriben en `eventos_crudos`.

## CI

`.github/workflows/ci.yml` corre en cada `push`, sin secrets ni AWS, con cuatro jobs:

- `frontend`: `npm ci`, `lint`, `npm test` (cobertura como artifact, con piso de cobertura) y `build`.
- `api`: pytest sin artefactos de modelo (`SCORING_FAKE_REDIS=1`), umbral de cobertura combinado de 85 %.
- `agent-windows`: `agent/tests` completo en `windows-latest`, umbral de 85 % de líneas (`scripts/cobertura_lineas.py`).
- `infra`: `terraform fmt` y `terraform validate`.

Del 08/11 a principios de diciembre GitHub no iniciaba ninguna corrida (`startup_failure`). Desde el 09/12 los cuatro jobs pasan en la rama `evaluacion/comparticion` (run 48136999954).

## Cobertura

API y agente medidos el 2026-12-14 con `scripts/cobertura_local.ps1`, en el camino por defecto y con artefactos; frontend con `npm test`:

| Componente | Líneas | Con ramas | Sentencias | Archivos |
|---|---|---|---|---|
| API (incluye `scripts/_score_common.py` y `_audit_common.py`) | 95,55 % | 94,42 % | 3.640 | 35 |
| Agente | 93,71 % | 93,15 % | 1.240 | 8 |
| Frontend (`npm test`) | 99,28 % | ramas 93,55 % | 975 líneas | — |

Copia limpia sin artefactos ni `.env`, con los 4 archivos que ignora el CI: 515 aprobadas, 33 omitidas y 0 fallidas. Las omitidas son 28 por artefactos de modelo, 3 por datos v2 y 2 por la referencia Markov de sandbox.

El alcance está definido en `.coveragerc`.
