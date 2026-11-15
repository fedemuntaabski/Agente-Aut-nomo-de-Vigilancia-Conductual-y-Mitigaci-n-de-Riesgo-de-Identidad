# Testing

## Suites

- **API** (`api/tests/`, pytest): 547 pruebas. Las que hacen `POST /eventos` necesitan los artefactos de modelo (no versionados; vienen en el paquete del dataset) y se saltean sin ellos. `api/tests/conftest.py` fija `SCORING_TERCER_MODELO=lstm`, así que la suite corre la versión 1 salvo los tests que eligen otro camino (`test_camino_iso.py`, `test_sin_lstm.py`, `test_markov_service.py`, `test_novedad_service.py`).
- **Agente** (`agent/tests/`, pytest, solo Windows): 200 pruebas.
- **Regresión del score** (`scripts/run_regression_test.py`): compara el score calculado offline (recorriendo el historial completo de un usuario) contra el que produce la API online, con tolerancia definida. Cualquier cambio a `hybrid_service.py`, `isoforest_service.py` o `lstm_service.py` debe pasar este test.
- **Frontend**: sin suite de tests; `npm run lint` y `npm run build`.

Cómo correr la suite de la API en local sin tocar bases reales:

```bash
cd api
SCORING_FAKE_REDIS=1 SUPABASE_DB_URL= python -m pytest
```

`SUPABASE_DB_URL` vacía es necesaria: con una URL real, los tests que hacen `POST /eventos` escriben en `eventos_crudos`.

## CI

`.github/workflows/ci.yml` corre en cada `push`, sin secrets ni AWS, con cuatro jobs:

- `frontend`: `npm ci`, `lint`, `build`.
- `api`: pytest sin artefactos de modelo (`SCORING_FAKE_REDIS=1`), umbral de cobertura combinado de 85 %.
- `agent-windows`: `agent/tests` completo en `windows-latest`, umbral de 85 % de líneas (`scripts/cobertura_lineas.py`).
- `infra`: `terraform fmt` y `terraform validate`.

## Cobertura

Medido el 2026-11-14. Con artefactos (`scripts/cobertura_local.ps1`): API 95,25 % de líneas / 93,86 % con ramas; agente 91,90 % / 91,20 %; total 94,40 % / 93,17 %. Configuración de CI (sin artefactos, sobre una copia limpia del repositorio): 508 pruebas aprobadas, 30 omitidas, 86 % combinado. Alcance definido en `.coveragerc`; detalle en `informes_codigo_e75/15_cobertura.md`.
