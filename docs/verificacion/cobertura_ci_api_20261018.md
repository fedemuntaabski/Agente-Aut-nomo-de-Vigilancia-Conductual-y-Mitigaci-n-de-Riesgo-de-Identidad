# Cobertura del job `api` de CI: de 80,04 % a 87,03 % (2026-10-18)

Parte de `docs/verificacion/cifras_tesis_20261018.md` (medición inicial, commit `c3a9add`).

## Valor final

| Medición | Antes | Después |
|---|---|---|
| Job `api` de CI (sin artefactos), líneas + ramas | **80,04 %** | **87,03 %** (2461 + 491 de 2784 + 608) |
| Job `api` de CI, solo líneas | 81,79 % | 88,40 % |
| Umbral `--fail-under` del job | 74 % | **85 %** |
| Pruebas de la API (`--collect-only`) | 397 | **446** (+49) |
| Pruebas ejecutadas en el job (sin artefactos) | 369 pasadas, 19 omitidas | 418 pasadas, 19 omitidas, 0 fallidas |
| Local con artefactos, API líneas / líneas + ramas | 94,00 % / 92,60 % | 94,72 % / 93,48 % |
| Local con artefactos, agente líneas / líneas + ramas | 89,34 % / 88,14 % | sin cambio (89,34 % / 88,14 %) |
| Local con artefactos, pruebas | 397 + 177 | 446 pasadas + 177 pasadas |

Total de pruebas para la tesis: **446 (API) + 177 (agente) = 623**.

## Cómo se midió

- Commit: `55bbd5d` (pruebas nuevas) más la edición de `.github/workflows/ci.yml` y `CLAUDE.md` (commit siguiente de la misma rama `analysis/cobertura-ci-api`).
- Job `api`: `git archive HEAD` en un directorio limpio (sin `scripts/models`, `data/feature` ni `models/score_hibrido/*.pkl`), comando exacto del job (`pytest api/tests ... --ignore` de los 4 archivos `--cov`), servicios vaciados y `SCORING_FAKE_REDIS=1` (`run_ci.py` del scratchpad), Python 3.12.3 / Windows. `coverage report --include="api/app/*,scripts/_score_common.py,scripts/_audit_common.py"`. 2026-10-18.
- Local: `scripts/cobertura_local.ps1`, 2026-10-18 (446 y 177 pasadas, salida 0).
- CI real corre en Python 3.11 / Ubuntu: no se midió ahí; por eso el umbral queda 2 puntos bajo lo medido.

## Qué se agregó

Sin datos sintéticos: ni datasets, ni escenarios, ni modelos. Cada prueba usa entradas mínimas escritas a mano dentro del test y expectativas calculadas aparte (por ejemplo, Welford contra `statistics`, entropía con `math.log2`). `.coveragerc` sin cambios, sin `pragma: no cover`, sin `--omit`.

| Archivo nuevo | Pruebas | Qué verifica | Elementos (líneas + ramas) nuevos cubiertos |
|---|---|---|---|
| `api/tests/test_personal_baseline_service.py` | 13 | Welford, congelamiento ante anomalía, z-score, percentil RMS, blend | `personal_baseline_service.py` 20,0 → 100 % (+40) |
| `api/tests/test_features_unitarias.py` | 15 | helpers de feature set, features LSTM por evento (v1 y v2), agregado diario (v1 y v2, zona horaria, entropía) | `features.py` 35,9 → 100 % (+84) |
| `api/tests/test_artifacts_carga.py` | 6 | `_build_artifacts`, `load`, `reload` (éxito y falla que conserva el set anterior), `get` sin cargar | `artifacts.py` 60,9 → 98,6 % (+26) |
| `api/tests/test_routes_sin_scoring.py` | 15 | score/eventos recientes/`DELETE` de un uid, `/config/eventos`, `POST /eventos` inválido y con error de datos, `reload-artifacts`, `/health/ready` 503, `/health/metrics` | `routes.py` 81,7 → 96,4 % (+58) |

Efecto colateral: `dedup_service.py` +4, `config_store.py` +4, `hybrid_service.py` +19 (el camino de `GET /score`), 1 en `redis_state.py` y 1 en `schemas.py`.

**Matiz sobre `test_artifacts_carga.py`**: escribe archivos reales (pickle, joblib, JSON) en un directorio temporal y apunta ahí las rutas del módulo; solo reemplaza la carga del autoencoder Keras (necesita TensorFlow y el modelo real) con un valor fijo. Verifica el cableado archivo → campo, no la carga de TensorFlow. Esa parte sigue cubierta solo con artefactos reales.

## Qué sigue bajo en CI (sin artefactos)

| Módulo | % | Elementos sin cubrir |
|---|---|---|
| `hybrid_service.py` | 24,9 | 181 |
| `lstm_service.py` | 40,4 | 28 |
| `iam_providers.py` | 92,2 | 26 |
| `notifications.py` | 89,4 | 25 |
| `main.py` | 77,8 | 20 |

`hybrid_service.py` y `lstm_service.py` necesitan modelos (o dobles de modelos, descartados por pedido del autor); con artefactos locales `hybrid_service.py` está en 87,1 %.

## Cambios en el repositorio

- `.github/workflows/ci.yml`: `--fail-under=74` → `85`; comentario con la medición nueva.
- `CLAUDE.md` (sección Testing): umbral 85 %, 43 archivos, 446 pruebas.
- Si las cifras de la tesis dicen 74 % o 530 pruebas, actualizarlas a 85 % y 623 pruebas.

## Pendiente

El umbral de 85 % no se ejecutó en el CI real (no hay push). Antes de confiar en él, verificar el primer run en GitHub: si Python 3.11 / Ubuntu diera más de 2 puntos menos, bajarlo a 83–84 %.
