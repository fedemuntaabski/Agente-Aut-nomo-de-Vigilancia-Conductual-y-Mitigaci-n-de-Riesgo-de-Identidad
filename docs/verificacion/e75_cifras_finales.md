# Cifras finales E75

Fecha: 2026-10-10. Rama `e75/ajustes-finales`, creada desde `e75/entrega` (`1cee548`), con un commit: `a2d1f8a` "docs: corrige comentarios obsoletos y CLAUDE.md". Ese commit toca tres cosas, y ninguna es código ejecutable:
- el docstring de `personal_baseline_service.py`;
- el comentario final de `ci.yml`;
- la sección "Testing y validación" de `CLAUDE.md`.

Sin push.

## Cómo se midió

- **Con artefactos.** Mismo entorno aislado y mismos `--include` que `scripts/cobertura_local.ps1`, con estas variables:
  - `SCORING_FAKE_REDIS=1`, `REDIS_URL=redis://127.0.0.1:1/0`, `IAM_PROVIDER=none`, `SCORING_DISABLE_SCHEDULER=1`.
  - Vacías: `SUPABASE_*`, `UPSTASH_*`, `SCORING_*_KEY`, `*_PASSWORD`, `SMTP_*` y `GEMINI_API_KEY`.

  Se corrió con `.venv` (Python 3.12), `-p no:cacheprovider -W ignore`, y los artefactos v1 (`scripts/models`, `data/feature`, `models/score_hibrido/*.pkl`) y v2 (`artifacts_v2/`, fechas originales 06-07/10) en disco. `COVERAGE_FILE` y los JSON fueron al directorio temporal de la sesión, no a `reports/`. En la tabla, `<runner>` es ese script, que fija las variables en `os.environ` antes de `pytest.main`, igual que `cobertura_local.ps1`.
- **CI sin artefactos.** El comando literal del job `api` (`ci.yml:73-79` y `:93`) y el paso de los 4 tests del agente (`:102-107`), con `SCORING_FAKE_REDIS=1`. Se corrió en un `git worktree` temporal y limpio de `a2d1f8a`, sin archivos ignorados (ni artefactos, ni `artifacts_v2/`, ni `.env`), igual que el runner del CI. Usó el mismo `.venv` (3.12); el CI usa 3.11. El worktree se borró después.

## Tabla

| Cifra | Valor | Comando que la produce |
|---|---|---|
| SHA medido | `a2d1f8acb9bad703b6cfed605b1be73abd15cf72` | `git rev-parse HEAD` |
| `artifacts_v2/` presente | Sí, con `data/feature/` completo (`lstm_sequences.npy`, `isoforest_features.parquet`, scalers, `sequence_uid_map.pkl`, `type_encoding.pkl`) | `ls -la artifacts_v2/data/feature` |
| Archivos de test de la API / del agente | 35 / 14 | `ls api/tests/test_*.py \| wc -l`; `ls agent/tests/test_*.py \| wc -l` |
| **API con artefactos: recolectadas / aprobadas / omitidas** | **353 / 353 / 0** | `python <runner> -q -p no:cacheprovider -W ignore api/tests -rs --cov --cov-report=` |
| **Agente: recolectadas / aprobadas / omitidas** | **177 / 177 / 0** | `python <runner> -q -p no:cacheprovider -W ignore agent/tests -rs --cov --cov-report=` |
| **Total de pruebas** | **530** (353 + 177) | suma de las dos anteriores |
| API: sentencias / cubiertas / % líneas | 2469 / 2319 / **93,92 %** | `coverage json --include="api/app/*,scripts/_score_common.py,scripts/_audit_common.py"` + `scripts/cobertura_lineas.py <json> --fail-under 85` |
| API: ramas / cubiertas / % combinado (líneas + ramas) | 520 / 444 / **92,44 %** | ídem (`totals.percent_covered` del JSON) |
| Agente: sentencias / cubiertas / % líneas | 1116 / 997 / **89,34 %** | `coverage json --include="agent/*"` + `scripts/cobertura_lineas.py <json> --fail-under 85` |
| Agente: ramas / cubiertas / % combinado | 300 / 251 / **88,14 %** | ídem |
| **Total ponderado, % líneas** | 3316 / 3585 = **92,50 %** | suma de sentencias y líneas cubiertas de los dos JSON |
| **Total ponderado, % combinado** | (3316 + 695) / (3585 + 820) = **91,06 %** | suma de sentencias + ramas de los dos JSON |
| Meta del 85 % de líneas por componente | Cumplida: API 93,92 y agente 89,34 | salida `OK:` de `cobertura_lineas.py` |
| **CI sin artefactos, job `api`: aprobadas / omitidas** | **326 / 18** (344 recolectadas, 4 archivos excluidos con `--ignore`) | `python -m pytest api/tests -q --tb=short -p no:cacheprovider --ignore=api/tests/test_health_ready.py --ignore=api/tests/test_historial_scores_explicacion.py --ignore=api/tests/test_hybrid_service_backdated.py --ignore=api/tests/test_reload_artifacts_endpoint.py --cov --cov-report= -rs` |
| Omitidas en el CI por falta de artefactos de modelo | 13: `test_cu04_aprendizaje` 5, `test_iam_eventos` 3, `test_e2e_pdp_pep` 2, `test_score_confirmacion` 2, `test_eventos_recientes_explicacion` 1 ("faltan artefactos de modelo no versionados (ARTIFACT_PATHS)") | ídem, `-rs` |
| Omitidas en el CI porque ejercitan scoring real con el stub | 2: `test_config_auth_y_validacion` 1, `test_config_umbrales_put` 1 ("ejercita scoring real (POST /eventos): necesita artefactos de modelo") | ídem |
| Omitidas en el CI por falta de `artifacts_v2/` | 3: `test_paridad_features_v2` ("sin artifacts_v2/ o data/processed/") | ídem |
| CI sin artefactos: cobertura combinada del job `api` | 78 % (2469 sentencias, 498 sin cubrir; 520 ramas, 48 parciales). Supera el umbral de 74 %, `coverage report` sale con rc=0 | `python -m coverage report --include="api/app/*,scripts/_score_common.py,scripts/_audit_common.py" --fail-under=74` |
| CI: 4 tests del agente sin dependencia del SO | 25 passed | `python -m pytest -q -p no:cacheprovider agent/tests/test_no_reversible.py agent/tests/test_confirmacion_estado.py agent/tests/test_event_buffer_oserror.py agent/tests/test_event_factory_contract.py` |
| Comparación con el CI real de `1cee548` (run `38067001836`) | Iguales: 326 / 18, 78 %, 25 passed | `gh run view 38067001836 --log --job 114256567906` |

## Diferencias con `informes_codigo_e75/21_cifras_finales.md` (medido en `4b1c218`)

| Cifra | Informe 21 | Ahora (`a2d1f8a`) | Motivo |
|---|---|---|---|
| Pruebas de la API | 352 | 353 | +1 test en `test_gate_promocion.py` (`f574a96`) |
| Total de pruebas | 529 | 530 | ídem |
| Sentencias de la API | 2465 (2315 cubiertas) | 2469 (2319 cubiertas) | +4 sentencias en `metricas_service.py` (`f574a96`), todas cubiertas |
| % líneas / combinado de la API | 93,91 / 92,43 | 93,92 / 92,44 | ídem |
| Total ponderado de líneas / combinado | 92,49 / 91,05 | 92,50 / 91,06 | ídem |
| CI sin artefactos | 328 passed / 15 skipped | 326 / 18 | Hoy el CI recolecta 344 pruebas, una más que las 343 del informe 21. Pasan 2 menos y se omiten 3 más; los 3 son de `test_paridad_features_v2`, que en el CI se omite siempre por falta de `artifacts_v2/`. La medición del informe 21 tenía `artifacts_v2/` en disco |
| Agente | 177; 89,34 / 88,14 | 177; 89,34 / 88,14 | Sin cambio |

Las cifras de la tesis que siguen siendo válidas redondeadas: 93,9 % / 89,3 % de líneas y 92,4 % / 88,1 % combinado. Hay que actualizar: 352 → 353 en la API, 529 → 530 en total, y 15 → 18 omitidas en el CI sin artefactos.

## SHA para pushear

`e75/ajustes-finales` → **`a2d1f8acb9bad703b6cfed605b1be73abd15cf72`**

Este archivo y `e75_preentrega.md` quedan sin commitear.
