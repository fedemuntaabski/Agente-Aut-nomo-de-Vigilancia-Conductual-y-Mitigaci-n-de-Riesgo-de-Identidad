# Testing

## Suites

- **API** (`api/tests/`, pytest): 548 pruebas. Las que hacen `POST /eventos` necesitan los artefactos de modelo (no versionados; vienen en el paquete del dataset) y se saltean sin ellos. `api/tests/conftest.py` fija `SCORING_TERCER_MODELO=iso`, el camino por defecto (el `.env` local puede traer otro), así que la suite corre ese camino. Las 18 pruebas propias de la versión 1 piden la fixture `camino_v1`, que fija `lstm` y recarga los artefactos solo para ese test.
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

Medido el 2026-11-15, con la suite en el camino por defecto. Con artefactos (`scripts/cobertura_local.ps1`): API 95,29 % de líneas / 94,01 % con ramas; agente 91,90 % / 91,20 %; total 94,43 % / 93,28 %. Copia limpia del repositorio en Windows (sin artefactos): 508 aprobadas, 31 omitidas y 9 que fallan igual que en el commit anterior (`test_health_ready.py`, `test_reload_artifacts_endpoint.py`, `test_hybrid_service_backdated.py`, `test_historial_scores_explicacion.py`: arrancan la API sin `artefactos_stub` y el lifespan corta por `isolation_forest.joblib` faltante). Alcance definido en `.coveragerc`; detalle en `informes_codigo_e75/15_cobertura.md`.
