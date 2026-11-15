# Inventario de código E75

Diagnóstico de solo lectura, hecho el 2026-10-09. El único archivo creado en el repo es este. No hubo commits ni push, y nada con efecto real: ni terraform, ni AWS, ni Supabase, ni Upstash, ni SMTP, ni Gemini. No se copian valores de secretos. De `.env`, tfvars y tfstate solo se mencionan nombres de variables o de archivos.

## Rama

- **Rama de partida:** `integracion/plan-b-75`. Es la rama con el commit más reciente del repo. `main` está congelada en `abb678e` (2026-04-16, "Initial commit", 1 solo commit).
- **Último commit:** `ff2c5dc` (2026-10-06 11:09 -0300), "docs(infra): sesion 2b del plan B, API y dashboard desde el mismo commit". Tiene 226 commits por encima de `main`.
- **Rama de trabajo creada:** `revision-codigo-e75`, desde ese HEAD, sin commits.
- **Cambios sin commitear: sí, 101 entradas** (se arrastran en el working tree y no se tocaron):
  - 84 modificados. La mayoría en `docs/`, pero también **código**:
    - `scripts/_score_common.py` (+38/−7), que la API importa en runtime.
    - `scripts/_audit_common.py` (+13/−6), también importado por la API.
    - Los notebooks `scripts/Fase3`–`Fase6` y varios `scripts/*.py`.
  - 15 sin trackear, entre ellos:
    - documentación de trabajo previa (no incluida), documentación de trabajo previa (no incluida) y `scripts/benchmark/`.
    - `scripts/models_snapshot_20261006/`: snapshot completo de artefactos.
    - `scripts/evidencia/*.py` y `scripts/evidencia/gap_5a_full_run.pid`.
  - 2 borrados: `data/summary_of_work.md y `data/user_profile_entropy.csv`. **La carpeta `data/` no existe en el disco.**
  - ⚠️ Las corridas de tests de abajo usan la versión del working tree de `_score_common.py` y `_audit_common.py`, no la commiteada.
- **Ramas locales con commits que no están en `integracion/plan-b-75`.** El resto de las 40 ramas locales ya están contenidas.

  | Rama | Commits fuera | Fecha último | Asunto |
  |---|---|---|---|
  | documentación de trabajo previa (no incluida) | 1 | 2026-08-26 | documentacion |
  | `feature/piso-ancla-y-xai` | 1 | 2026-08-26 | commit cambios |

## Estructura

- **Carpetas principales:**

  | Carpeta | Contenido |
  |---|---|
  | `agent/` | PEP, Python, Windows |
  | `api/` | PDP, FastAPI |
  | `frontend/` | React 19 + Vite 8 + TypeScript 6, Tailwind 4 |
  | `infra/` | Terraform y scripts de deploy PS1/sh |
  | `scripts/` | Notebooks Fase1-6 y Auditoria, demo, regresión, benchmark |
  | `iam_mock/` | Mock de IAM en FastAPI |
  | `ml_core/` | Entrenamiento offline aparte |
  | `models/` | Solo `score_hibrido/config_score_hibrido.json` está versionado |
  | `docker_config/` | Docker (deprioritizado) |

  También hay `docs/`, `reports/` y varios `.md` de análisis sueltos en la raíz (`*_pfi75.md`).
- **Lenguajes** (archivos versionados):

  | Lenguaje | Archivos | Detalle |
  |---|---|---|
  | Python | 104 | api 51, scripts 31, agent 19, ml_core 2, iam_mock 1 |
  | TypeScript | 82 | 45 `.ts` y 37 `.tsx` |
  | Terraform | 7 | más 1 `.tftpl` |
  | Notebooks | 12 | `.ipynb` |
  | SQL | 9 | |
  | PowerShell | 12 | |
  | Shell | 2 | |
- **Archivos de dependencias:**
  - `api/requirements.txt`, con pines `tensorflow==2.16.1`, `numpy==1.26.4`, `pandas==2.2.2` y `pytest==9.1.1`.
  - `agent/requirements.txt`, `scripts/requirements.txt`, `iam_mock/requirements.txt` y `ml_core/requirements.txt`.
  - `frontend/package.json`, con `package-lock.json`.
  - No hay `pyproject.toml`, `setup.cfg`, `setup.py`, `pytest.ini` ni `tox.ini`.
- **Python:**
  - `.venv` local: **3.12.3** (`C:\Python312`).
  - CI: **3.11** (`.github/workflows/ci.yml`, igual que la EC2 con `python3.11` en `infra/user_data.sh.tftpl`).
  - ⚠️ Diferencia de versión menor entre lo local y el CI/EC2.
  - Versiones del `.venv` coherentes con los pines: TF 2.16.1, numpy 1.26.4, pandas 2.2.2, fastapi 0.104.1, scikit-learn 1.4.2.
- **Node en CI:** 24 (`actions/setup-node`).

## Tests

**Cómo se corren hoy.** CI en `.github/workflows/ci.yml`, en cada `push` y `workflow_dispatch`, sin secrets. Tiene tres jobs:

- **`frontend`:** `npm ci`, `npm run lint` (oxlint) y `npm run build`. **No hay tests.**
- **`api`:**
  - `pytest api/tests` con `SCORING_FAKE_REDIS=1` y `-p no:cacheprovider`, ignorando 4 archivos: `test_health_ready.py`, `test_historial_scores_explicacion.py`, `test_hybrid_service_backdated.py` y `test_reload_artifacts_endpoint.py`.
  - Después corre 4 archivos de `agent/tests`: `test_no_reversible`, `test_confirmacion_estado`, `test_event_buffer_oserror` y `test_event_factory_contract`.
- **`infra`:** `terraform fmt -check`, `init -backend=false` y `validate`.

**Configuración de pytest.** No hay `pytest.ini` ni `pyproject`. Todo vive en `api/tests/conftest.py`:

- Vacía `SUPABASE_DB_URL`, `SMTP_HOST` y `GEMINI_API_KEY` antes de importar la app.
- Fixture autouse que neutraliza todas las escrituras de `history_store`. Además, cualquier `create_engine` hace fallar el test.
- Fixture opt-in `artefactos_stub`: config real con modelos "prohibidos", para que el lifespan arranque sin artefactos.
- Fixture `requiere_artefactos_reales`: hace skip sin artefactos.

`agent/tests` no tiene conftest.

**Fuera del CI:**

- `scripts/run_regression_test.py`: compara offline contra online y necesita la API levantada con artefactos.
- `scripts/smoketest_jsonb_determinism.py`: necesita Postgres.
- `iam_mock/` y `ml_core/` no tienen tests.

**Suites:**

| Suite | Archivos | Tests |
|---|---|---|
| `api/tests` | 25 | 220 |
| `agent/tests` | 10 | 86 |
| Frontend | 0 | 0 |

Detalle por archivo en `api/tests`:

| Archivo | Tests |
|---|---|
| test_config_auth_y_validacion | 59 |
| test_auth_login | 21 |
| test_iam_providers | 15 |
| test_auditoria_api | 14 |
| test_scoring_reglas | 14 |
| test_auth_agente | 9 |
| test_config_atomicidad | 9 |
| test_deploy_flags | 8 |
| test_require_agent_key | 8 |
| test_config_aprendizaje_put | 7 |
| test_config_umbrales_put | 7 |
| test_iam_service | 6 |
| test_notificaciones_smtp | 6 |
| test_reentrenamiento_backup | 6 |
| test_cu04_aprendizaje | 5 |
| test_drift_service | 5 |
| test_reload_artifacts_endpoint | 4 |
| test_config_mensajes_niveles | 3 |
| test_health_ready | 3 |
| test_iam_eventos | 3 |
| test_aislamiento_postgres | 2 |
| test_eventos_recientes_explicacion | 2 |
| test_score_confirmacion | 2 |
| test_historial_scores_explicacion | 1 |
| test_hybrid_service_backdated | 1 |

Detalle por archivo en `agent/tests`:

| Archivo | Tests |
|---|---|
| confirmacion_estado | 14 |
| process_filter | 14 |
| collectors_snapshot | 13 |
| event_buffer_4xx | 13 |
| enforcement_revert | 10 |
| circuit_breaker | 6 |
| config_demo_root | 5 |
| event_buffer_oserror | 4 |
| event_factory_contract | 3 |
| no_reversible | 2 |

**Qué necesita cada test:**

- **Artefactos de modelo**, 22 tests en total:
  - 4 archivos que el CI ignora (9 tests): `health_ready` 3, `historial_scores_explicacion` 1, `hybrid_service_backdated` 1 y `reload_artifacts_endpoint` 4.
  - 4 archivos con `skipif` propio (11 tests): `cu04_aprendizaje` 5, `iam_eventos` 3, `score_confirmacion` 2 y `eventos_recientes_explicacion` 1 de sus 2.
  - 2 tests con `requiere_artefactos_reales`, en `config_auth_y_validacion` y `config_umbrales_put`.
- **Servicios reales:** ninguno. Redis va siempre con fake (`SCORING_FAKE_REDIS=1`). Postgres, SMTP (`smtplib.SMTP` falseado) y los providers de IAM están mockeados o bloqueados.
- **Windows:** `agent/tests` está declarado Windows-only, salvo los 4 archivos del CI. En esta máquina, Windows, corrió entero.

## Corrida base

Entorno común a todas las corridas:

- `.venv` (Python 3.12.3) con `-p no:cacheprovider -W ignore`.
- Para que no se lea nada real del `.env` de la raíz (que trae `REDIS_URL`, `SUPABASE_*`, `UPSTASH_*` y keys), se fijaron en el proceso:
  - `SCORING_FAKE_REDIS=1` y `REDIS_URL=redis://127.0.0.1:1/0`.
  - Vacías: `SUPABASE_*`, `UPSTASH_*`, `SCORING_*_KEY`, `*_PASSWORD`, `SMTP_HOST` y `GEMINI_API_KEY`.
  - `IAM_PROVIDER=none` y `SCORING_DISABLE_SCHEDULER=1`.

`load_dotenv` no pisa variables ya presentes, así que esos valores mandan.

| Corrida | Raíz de artefactos | Resultado | Duración (pytest / pared) |
|---|---|---|---|
| API como CI, árbol limpio emulado | `SCORING_REPO_ROOT` → copia en carpeta temporal con solo `scripts/_score_common.py`, `_audit_common.py` y `config_score_hibrido.json` | **198 passed, 13 skipped, 0 failed** | 18.8 s / 20.3 s |
| API suite completa (25 archivos) | `SCORING_REPO_ROOT` → copia en carpeta temporal de `scripts/models_snapshot_20261006/` (`scripts/models`, `data/feature`, `models/score_hibrido`) | **220 passed, 0 skipped, 0 failed** | 20.4 s / 21.9 s |
| Agente, 4 archivos del CI | n/a | **23 passed** | 0.35 s / 0.9 s |
| Agente, suite completa | n/a | **86 passed** | 1.1 s / 1.7 s |

Los 13 skips coinciden con lo que documenta documentación de trabajo previa (no incluida) (198 + 13).

**Hallazgo sobre el estado real de la raíz del repo** (sin `SCORING_REPO_ROOT`): la corrida no es reproducible tal cual.

- `scripts/models/` existe y es idéntico al del snapshot, pero `data/feature/` no existe: faltan `scaler_isoforest.pkl`, `scaler_lstm.pkl` y `type_encoding.pkl`.
- Los 4 archivos con `skipif` propio solo chequean `scripts/models/*`, entonces **no se saltean y fallan**. El lifespan hace `SystemExit(1)` por el scaler ausente y queda `CancelledError`.
- Resultado:
  - Como CI: **198 passed, 2 skipped, 1 failed, 10 errors**.
  - Completa: **198 passed, 2 skipped, 10 failed, 10 errors**.
- Causa: hay dos criterios distintos de "hay artefactos". `conftest._artefactos_reales()` mira todo `ARTIFACT_PATHS`, mientras que los `skipif` locales de `test_cu04_aprendizaje`, `test_iam_eventos`, `test_score_confirmacion` y `test_eventos_recientes_explicacion` miran solo `scripts/models`.

**No corrido:**

- `scripts/run_regression_test.py`: necesita la API levantada.
- `smoketest_jsonb_determinism.py`: necesita Postgres.
- Frontend (lint/build): no se pidió y no tiene tests.
- Terraform: ni `validate`, ni `plan`, ni `apply`.

**Observación lateral:** el glosario (`metricas_modelo`, sesión 2026-10-08) dice que `bootstrap_metricas_vigentes` ya no existe, pero en esta rama sigue en `api/app/scoring/main.py:44,93` y `metricas_service.py:63`. Lo usan `conftest.py:100` y `test_deploy_flags.py:57`. Ese cambio del gate no está commiteado en esta rama, o vive en otra.

## Cobertura (herramientas)

- **`pytest-cov` y `coverage`: no instalados** en el `.venv`. Tampoco figuran en ningún `requirements*.txt`.
- **Configuración:** no hay `.coveragerc`, ni `pyproject.toml` con `[tool.coverage]`, ni `setup.cfg`.
- **Tests del frontend:** no hay. `package.json` no tiene script `test` ni vitest/jest en las dependencias. Solo `lint` (oxlint) y `build` (`tsc -b && vite build`).

## Infra

- **Terraform** (`infra/`):
  - `main.tf`, `frontend.tf`, `iam.tf`, `secrets.tf`, `variables.tf`, `outputs.tf` y `versions.tf`, más `.terraform.lock.hcl` y `terraform.tfvars.example`.
  - Funciones CloudFront del plan A: `spa_rewrite.js` y `strip_api_prefix.js`.
  - Locales e ignorados por git (no se abrieron): `terraform.tfstate`, `terraform.tfstate.backup`, `terraform.tfvars` y `tfplan_check.binary`.
  - Versión fijada en CI: 1.16.4.
- **EC2:**
  - **`infra/user_data.sh.tftpl`:**
    - Arranque inicial: `dnf install python3.11` y venv con `api/requirements.txt`.
    - Crea `/etc/scoring/config.env` con `SCORING_DISABLE_SCHEDULER=1` y `SCORING_DISABLE_DOCS=1`, sin `IAM_PROVIDER`.
    - Unidad systemd: `uvicorn app.scoring.main:app --host 0.0.0.0 --port ${api_port}`.
    - **No instala Caddy.**
  - **Proxy Caddy (plan B):**
    - `infra/deploy/caddy/Caddyfile`: sitio `{$PFI_HOST}`, `encode gzip`, `handle_path /api/*` → `reverse_proxy 127.0.0.1:8001` (quita `/api`, igual que lo hacía CloudFront) y `tls internal` comentado como emergencia.
    - `infra/deploy/caddy/instalar_caddy.sh`: instala el binario, crea `/etc/caddy/pfi.env` (`PFI_HOST`, `PFI_EMAIL`), la unidad systemd y `caddy validate`.
    - Los manda `infra/deploy/instalar_caddy.ps1` por SSM, embebidos en base64.
  - **Otros scripts de deploy** en `infra/deploy/`: `prender`, `apagar`, `estado`, `desplegar_api`, `desplegar_frontend`, `empaquetar_api`, `instalar_release.sh`, `verificar_bootstrap`, `revisar_gastos` y `_comun.ps1`.
  - **Toggle Terraform:** `variable "cloudfront_habilitado"` (`variables.tf:98`). El plan B (false) es el default, y lo usan `count` en `frontend.tf` (×3) y `main.tf` (×1).
  - **Docs:** documentación de trabajo previa (no incluida) y `plan_b_sesion1/1b/2/2b.md`.
- **Dónde está el plan B:**
  - `integracion/plan-b-75` **es la rama de partida**. Sus commits del plan B incluyen:
    - `565f7b3`: variable `cloudfront_habilitado`.
    - `c0c379a`: merge "Integra plan B (Caddy sin CloudFront)".
    - `c8c52f2`: Caddy y dashboard por SSM.
    - `ff2c5dc`: sesión 2b.
  - La rama de feature `feature/infra-plan-b-caddy` **está mergeada**: es ancestro de `integracion/plan-b-75`, con 0 commits fuera.
  - **No está en `main`** (congelada).
