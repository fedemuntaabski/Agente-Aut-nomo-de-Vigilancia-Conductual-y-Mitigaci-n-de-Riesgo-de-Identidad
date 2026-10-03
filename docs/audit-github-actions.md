> Snapshot histórico, desactualizado. Ver docs/propuesta-ci-minimo.md.

# Auditoría read-only para GitHub Actions y migración AWS/Terraform

Fecha: 2026-09-26. Rama: `analysis/preguntas-migracion-aws`. Alcance: solo lectura del repo. No se instaló nada, no se ejecutó ningún deploy y no se modificó ningún archivo salvo este reporte.

Convenciones: las rutas son relativas a la raíz del repo. "No encontrado" significa que se buscó y no existe. "No verificable desde el repo" significa que depende de estado en GitHub o AWS que el repo no contiene. Ningún valor de secreto figura en este documento, solo nombres.

`gh` CLI **no está instalado** en esta máquina (`gh: command not found`). Por eso no se pudo consultar secrets, variables, environments ni branch protection de GitHub.

---

## 1. Estructura del repo

### 1.1 Componentes

| Componente | Rol | Lenguaje y runtime | Gestor | Lockfile | Pin de versiones |
|---|---|---|---|---|---|
| `agent/` | PEP, corre en el host Windows | Python. Versión no declarada | pip | No encontrado | Solo mínimos `>=` en `agent/requirements.txt` (requests, psutil, python-dotenv) |
| `api/` | PDP, FastAPI (`api/app/scoring/main.py`) | Python 3.11 en imagen (`docker_config/Dockerfile.api:18`). El venv local es 3.12.3 (`.venv/pyvenv.cfg`) | pip | No encontrado | Mixto en `api/requirements.txt`. `fastapi==0.104.1`, `redis==5.0.0`, `scikit-learn==1.4.2`, `pydantic==2.4.2`. Sin pin: `sqlalchemy`, `tensorflow`, `numpy`, `pandas`, `scipy`, `joblib`, `cryptography`, `python-jose`, `requests`, `pytest` |
| `frontend/` | Dashboard SPA | Node. Sin `engines`. `README.md:74` recomienda Node 20+. TypeScript ~6.0.2, React ^19.2.7, Vite ^8.1.1 | npm | `frontend/package-lock.json` | Rangos con caret |
| `iam_mock/` | Mock de IAM, FastAPI, puerto 8002 | Python | pip | No encontrado | `fastapi==0.104.1`, `uvicorn[standard]==0.24.0`. Sin Dockerfile |
| `ml_core/` | Entrenamiento offline, servicio propio | Python 3.11 (`docker_config/Dockerfile.ml_core`) | pip | No encontrado | Casi todo `==` (numpy 1.24.3, pandas 2.0.3, scikit-learn 1.3.2, duckdb 1.5.2). `joblib` sin pin |
| `scripts/` | Pipeline ML (notebooks Fase1-6), demos y herramientas | Python 3.12 en imagen de reentrenamiento (`docker_config/Dockerfile.reentrenamiento:24`) | pip | No encontrado | Mayormente `==` (tensorflow 2.16.1, numpy 1.26.4, scikit-learn 1.4.2, httpx 0.25.1). `sqlalchemy>=2.0` y otros `>=` |
| `infra/` | Terraform | HCL. `required_version >= 1.5`, provider `hashicorp/aws ~> 5.60` (`infra/versions.tf:2-8`) | terraform | `.terraform.lock.hcl`: No encontrado | n/a |
| `docker_config/` | Dockerfiles y compose | n/a | n/a | n/a | n/a |
| `legacy/`, `models/`, `data/` | Código muerto, artefactos de modelo y datos | n/a | n/a | n/a | Fuera del alcance de CI |

Otros hallazgos de estructura:

- `package-lock.json` en la raíz es un lockfile vacío (`"packages": {}`) sin `package.json` asociado.
- No existe `.python-version`, `.nvmrc`, `pyproject.toml`, `pytest.ini`, `Makefile`, ni configuración de `ruff` o `mypy`.
- Discrepancia de versiones de Python: `README.md:36` dice 3.11, el venv local es 3.12.3, la imagen API usa 3.11 y la imagen de reentrenamiento usa 3.12.
- Discrepancia de numpy y scikit-learn entre componentes: `api/requirements.txt` deja numpy y tensorflow sin pin, `scripts/requirements.txt` fija numpy 1.26.4 y tensorflow 2.16.1, `ml_core/requirements.txt` fija numpy 1.24.3 y scikit-learn 1.3.2. Los artefactos de modelo se comparten entre componentes.
- `scripts/run_agent_task.cmd` contiene rutas de otro usuario (`C:\Users\User\...`). No está en `git ls-files`; lo regenera `scripts/install_agent_task.ps1`.

### 1.2 Dockerfiles, compose y scripts de build

Ver sección 6. No hay Makefile. Los scripts de build existentes son `frontend/package.json` (scripts npm) y `scripts/install_agent_task.ps1` (instala el agente como tarea programada de Windows).

---

## 2. Workflows existentes

- `.github/`: **No encontrado**. No hay ningún workflow.
- `dependabot.yml`: No encontrado.
- `CODEOWNERS`: No encontrado.
- Templates de PR o de issues: No encontrado.
- Actions de terceros, permissions, environments, concurrency, cache y artifacts: no aplica, porque no hay workflows.
- `.claude/skills/ui-styling/scripts/tests/requirements.txt` existe, pero pertenece a un skill de Claude, no al proyecto.
- `CLAUDE.md` (sección "Testing y validación") confirma: "No hay CI configurado (no hay `.github/workflows`)". `infra/README.md:325` y `RESUMEN_INFRA_AWS.md:114` dejan un workflow de GitHub Actions explícitamente fuera del alcance de la entrega de infra.

Configuración del repo en GitHub (branch protection, environments, secrets, variables, required checks, permisos por defecto de `GITHUB_TOKEN`): **No verificable desde el repo**. Faltaría `gh` instalado y autenticado, o acceso al panel de Settings.

---

## 3. Inventario de variables de entorno y secretos

Leyenda de la columna "Dónde se define hoy": `.env local` = archivo no trackeado (`.gitignore:72`, `frontend/.gitignore:14`, sin historia en git); `SSM placeholder` = parámetro creado por Terraform con valor `PLACEHOLDER_CARGAR_MANUALMENTE` y carga manual del valor real (`infra/secrets.tf:20-27,42`); `config.env` = `infra/user_data.sh.tftpl:53-80`; `GitHub secret` = No encontrado para ninguna variable, no hay workflows. Los valores de los `.env` locales no se leyeron.

Fase: b = build, t = test, r = runtime.

### 3.1 API

| Nombre | Comp. | Archivo:línea de uso | Sensible | Fase | Default en código | Dónde se define hoy | Servicio externo |
|---|---|---|---|---|---|---|---|
| `SUPABASE_DB_URL` | api | `api/app/scoring/history_store.py:20` | Sí | r | No. Sin valor, el historial se desactiva en silencio | `.env` local, SSM placeholder | Supabase Postgres |
| `REDIS_URL` | api | `api/app/scoring/redis_state.py:26` | Sí (lleva password) | r | `redis://127.0.0.1:6379/0` | `.env` local, SSM placeholder, compose (`redis://redis:6379`) | Upstash Redis |
| `SCORING_API_KEY` | api | `api/app/scoring/auth.py:42` | Sí | r | No. Sin valor, tier abierto | `.env` local, SSM placeholder | Ninguno |
| `SCORING_ADMIN_KEY` | api | `api/app/scoring/auth.py:42` | Sí | r | No. Sin valor, fail-open | `.env` local, SSM placeholder | Ninguno |
| `SCORING_STRICT_AUTH` | api | `api/app/scoring/auth.py:47` | No | r | No (off) | `config.env` (`=1`) | Ninguno |
| `ADMIN_PASSWORD` | api | `api/app/scoring/auth.py:153,156` | Sí | r | Sí, `"admin"` (con `STRICT_AUTH=1` el login se rechaza si sigue el default, `auth.py:151-155`) | SSM placeholder | Ninguno |
| `OPERADOR_PASSWORD` | api | `api/app/scoring/auth.py:166,169` | Sí | r | Sí, `"operador"` (mismo guard bajo `STRICT_AUTH`) | SSM placeholder | Ninguno |
| `SCORING_CORS_ORIGINS` | api | `api/app/scoring/main.py:115` | No | r | `http://localhost:5173` | `config.env` (vacío) | Ninguno |
| `SCORING_REPO_ROOT` | api | `api/app/scoring/paths.py:29` | No | b/r | No (se calcula por ancla) | `Dockerfile.api:28` (`/app`), `config.env` | Ninguno |
| `SCORING_FAKE_REDIS` | api | `api/app/scoring/redis_state.py:127` | No | t | No (off) | Se fija en el import de los tests, `api/.env.example:1`, `.env` local | Ninguno |
| `SCORING_DISABLE_TIME_WINDOW` | api | `api/app/scoring/schemas.py:41` | No | t | No (off) | `scripts/run_regression_test.py:68` | Ninguno |
| `IAM_PROVIDER` | api | `api/app/scoring/iam_providers.py:185` | No | r | `mock` | `config.env` (`mock`) | Selecciona backend IAM |
| `IAM_MOCK_URL` | api | `api/app/scoring/iam_providers.py:43` | No | r | `http://127.0.0.1:8002` | `config.env` | `iam_mock` local |
| `KEYCLOAK_BASE_URL` | api | `api/app/scoring/iam_providers.py:70` | No | r | `http://127.0.0.1:8080` | No definido en infra | Keycloak |
| `KEYCLOAK_REALM` | api | `api/app/scoring/iam_providers.py:71` | No | r | `""` | No definido en infra | Keycloak |
| `KEYCLOAK_CLIENT_ID` | api | `api/app/scoring/iam_providers.py:72` | No | r | `""` | No definido en infra | Keycloak |
| `KEYCLOAK_CLIENT_SECRET` | api | `api/app/scoring/iam_providers.py:73` | Sí | r | `""` | No definido en infra | Keycloak |
| `SMTP_HOST` | api | `api/app/scoring/notifications.py:287` | No | r | No. Sin valor no se envía email | `config.env` (`smtp.gmail.com`) | Gmail SMTP |
| `SMTP_PORT` | api | `api/app/scoring/notifications.py:296` | No | r | `587` | `config.env` | Gmail SMTP |
| `SMTP_USER` | api | `api/app/scoring/notifications.py:297` | Sí | r | No | `api/.env` local, SSM placeholder | Gmail SMTP |
| `SMTP_PASSWORD` | api | `api/app/scoring/notifications.py:298` | Sí | r | No | `api/.env` local, SSM placeholder | Gmail SMTP |
| `SMTP_FROM` | api | `api/app/scoring/notifications.py:299` | No | r | Sí, cae a `SMTP_USER` | No definido en infra | Gmail SMTP |
| `GEMINI_API_KEY` | api | `api/app/scoring/notifications.py:206` | Sí | r | No. Sin valor, el email usa formato mecánico | `api/.env` local, SSM placeholder | Google Gemini |
| `NOTIF_COOLDOWN_SEC` | api | `api/app/scoring/notifications.py:45` | No | r | `600` | `config.env` | Ninguno |
| `HMAC_SECRET_KEY` | api | `api/app/security/hmac_integrity.py:9` | Sí | r | Sí, `"dev_secret_key"` | compose (literal, línea 12), SSM placeholder | Ninguno. Módulo no integrado |
| `ANONYMIZATION_SALT` | api | `api/app/security/anonymization.py:7` | Sí | r | Sí, salt estático de desarrollo | compose (literal, línea 13), SSM placeholder | Ninguno. Módulo no integrado |

`api/app/scoring/main.py:32-35` carga el `.env` de la raíz completo con `load_dotenv` y, de `api/.env`, copia solo las claves `SMTP_*` y `GEMINI_*`.

### 3.2 Agente

| Nombre | Comp. | Archivo:línea | Sensible | Fase | Default | Dónde se define hoy | Servicio externo |
|---|---|---|---|---|---|---|---|
| `SCORING_AGENT_KEY` | agent | `agent/config.py:55,188` | Sí | r | Cae a `SCORING_ADMIN_KEY` | `.env` local del host | API de scoring |
| `SCORING_ADMIN_KEY` | agent | `agent/config.py:188` | Sí | r | No | `.env` local del host | API de scoring |
| `AGENT_DEMO_ROOT` | agent | `agent/config.py:28` | No | r | Default calculado, no verificado | No definido | Ninguno |
| `AGENT_WATCH_DIRS` | agent | `agent/config.py:175` | No | r | No | No definido | Ninguno |
| `AGENT_AUTO_CREATE_DEMO_DIR` | agent | `agent/config.py:218` | No | r | Off | No definido | Ninguno |
| `AGENT_LOG_FILE` | agent | `agent/main.py:120` | No | r | No | No definido | Ninguno |
| `USERDOMAIN` | agent | `agent/enforcement.py:104` | No | r | No | Variable del SO Windows | Ninguno |

### 3.3 Frontend

| Nombre | Comp. | Archivo:línea | Sensible | Fase | Default | Dónde se define hoy | Servicio externo |
|---|---|---|---|---|---|---|---|
| `VITE_API_URL` | frontend | `frontend/src/api/client.ts:4` | No | b | No. `.replace` sobre `undefined` lanza error | `frontend/.env` local, compose (`http://localhost:8001`), salida de Terraform (`/api`) | API de scoring |
| `VITE_SCORING_ADMIN_KEY` | frontend | `frontend/src/lib/dashboardAuth.ts:3` | **Sí**, queda embebida en el bundle y visible en devtools | b | No (opcional) | `frontend/.env` local | API de scoring |
| `VITE_SCORING_API_KEY` | frontend | Solo `docker_config/docker-compose.yml:51`. **Ningún código la lee** | Sí | b/r | `${...:-}` vacío | compose | Ninguno |

### 3.4 ml_core, scripts, tooling e infra

| Nombre | Comp. | Archivo:línea | Sensible | Fase | Default | Dónde se define hoy | Servicio externo |
|---|---|---|---|---|---|---|---|
| `DATA_PATH` | ml_core | `ml_core/main.py:67` | No | r | `../data/processed/auth.csv` | compose | Ninguno |
| `SUPABASE_DB_URL` | scripts | `scripts/backfill_hash_chain.py:35`, `manage_agent_key.py:42`, `export_clue_combinado.py:44`, `ensayo_trigger_hash_chain.py:30`, `verify_hash_chain.py:33`, `smoketest_jsonb_determinism.py:31`, `ensayo_profile_pipeline_real.py:56` | Sí | r (operación manual) | No (`""` en `ensayo_profile_pipeline_real.py`) | `.env` local | Supabase |
| `REDIS_URL` | scripts | `scripts/manage_agent_key.py:44`, `ensayo_profile_pipeline_real.py:50`, `ensayo_latencia_componentes_pipeline.py:28`, `ensayo_latencia_componentes_pipeline_2.py:30` | Sí | r | `redis://127.0.0.1:6379/0` | `.env` local | Upstash |
| `SCORING_ADMIN_KEY` | scripts | `scripts/run_reentrenamiento_task.py:74`, `ensayo_concurrencia_redis.py:26`, `ensayo_carga_pool_hash_chain.py:41`, `simulator.py:130`, `simulate_day_pass.py:109`, `demo_exfil.py:116`, `demo_umbrales_config.py:107`, `catalogo_acciones.py:127` | Sí | r | No | `.env` local | API de scoring |
| `SCORING_API_KEY` | scripts | `scripts/catalogo_acciones.py:128`, `caso_conexion_red.py:111`, `caso_bajo_riesgo.py:75`, `caso_app_no_monitoreada.py:106`, `demo_exfil.py:61` | Sí | r | Cae a la admin key | `.env` local | API de scoring |
| `SCORING_API_URL` | scripts | `scripts/ensayo_concurrencia_redis.py:25`, `ensayo_carga_pool_hash_chain.py:40` | No | t | `http://127.0.0.1:8001` | No definido | API de scoring |
| `SCORING_RELOAD_URL` | scripts | `scripts/run_reentrenamiento_task.py:73` | No | r | `DEFAULT_RELOAD_URL` | No definido | API de scoring |
| `ENSAYO_OUT_DIR` | scripts | `scripts/ensayo_trigger_hash_chain.py:126` y otros `ensayo_*` | No | t | `"."` | No definido | Ninguno |
| `IAM_MOCK_URL` | scripts | `scripts/ensayo_profile_pipeline_real.py:62` (aborta si está seteada) | No | t | No | No definido | `iam_mock` |
| `SCORING_FAKE_REDIS` | scripts | `scripts/ensayo_demo_pep.py:39`, `run_regression_test.py:67` (`setdefault "1"`) | No | t | Se fija en el script | El propio script | Ninguno |
| `GEMINI_API_KEY`, `GOOGLE_API_KEY` | tooling | `.claude/skills/design/scripts/{logo,icon,cip}/generate.py` (líneas 59, 56, 212) | Sí | r | No | No definido | Gemini. Herramienta de Claude, no del proyecto |
| `PYTHONUNBUFFERED` | infra | `docker_config/Dockerfile.api:29`, `Dockerfile.reentrenamiento:51` | No | r | Fijado a 1 | Dockerfile, `config.env` | Ninguno |
| `aws_region`, `project_name`, `tags_comunes`, `instance_type`, `root_volume_gb`, `swap_gb`, `instancia_encendida`, `api_port`, `api_allowed_cidr`, `ssh_allowed_cidr`, `ssh_public_key` | infra | `infra/variables.tf` | Ninguna está marcada `sensitive`. `ssh_public_key` es pública | Terraform | Sí, salvo `ssh_allowed_cidr` y `ssh_public_key` | `terraform.tfvars` local (gitignoreado), `infra/terraform.tfvars.example` | AWS |
| `UPSTASH_REDIS_REST_URL`, `UPSTASH_REDIS_REST_TOKEN` | raíz | Solo `.env.example` y `.env` local. Ningún código las lee | Sí (el token) | n/a | n/a | `.env` local | Upstash |

El `.env` local de la raíz también contiene claves que ningún código lee: `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_KEY`, `API_HOST`, `API_PORT`, `API_URL`, `ENVIRONMENT`, `ISOLATION_FOREST_CONTAMINATION`, `SCORE_THRESHOLD_ALERT`, `TIME_WINDOW_SECONDS`, `LANL_DATA_PATH`, `INJECTOR_RATE`, `LOG_LEVEL`. `IAM_TIMEOUT_SEC` y `KEYCLOAK_TIMEOUT_SEC` son constantes de código (`api/app/scoring/iam_providers.py:47,76`), no variables de entorno.

### 3.5 Clasificación Secrets vs Variables

**Deberían ir a Secrets:** `SUPABASE_DB_URL`, `REDIS_URL`, `SCORING_API_KEY`, `SCORING_ADMIN_KEY`, `SCORING_AGENT_KEY`, `ADMIN_PASSWORD`, `OPERADOR_PASSWORD`, `SMTP_USER`, `SMTP_PASSWORD`, `GEMINI_API_KEY`, `HMAC_SECRET_KEY`, `ANONYMIZATION_SALT`, `KEYCLOAK_CLIENT_SECRET`. Las 11 primeras del listado de infra ya tienen su parámetro SSM (`infra/secrets.tf`).

**Pueden ir a Variables (no sensibles):** `SCORING_STRICT_AUTH`, `SCORING_CORS_ORIGINS`, `IAM_PROVIDER`, `IAM_MOCK_URL`, `KEYCLOAK_BASE_URL`, `KEYCLOAK_REALM`, `KEYCLOAK_CLIENT_ID`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM`, `NOTIF_COOLDOWN_SEC`, `VITE_API_URL`, variables de Terraform no sensibles.

**Caso especial:** `VITE_SCORING_ADMIN_KEY` es sensible por naturaleza, pero al ser una variable `VITE_*` termina en texto plano dentro del bundle publicado. Guardarla como Secret no evita esa exposición. `frontend/.env.example:6-15` advierte que no debe usarse en un deploy real.

---

## 4. Servicios externos y acoplamientos

| Servicio | Quién lo usa | Cómo se conecta | Archivo:línea | Acoplamiento |
|---|---|---|---|---|
| Redis (Upstash en cloud, `redis:alpine` en compose) | api, scripts | `redis==5.0.0`, URL `REDIS_URL` (`rediss://` en Upstash) | `api/app/scoring/redis_state.py:19,26`, `api/app/scoring/routes.py:7` | Bajo. Es Redis estándar por URL. `aioredis==2.0.1` está pineado en `api/requirements.txt` pero no se encontró importado en `api/app` |
| Postgres (Supabase) | api, scripts | SQLAlchemy y `psycopg2-binary`, `SUPABASE_DB_URL`, conexión directa al puerto 5432, pool 2 más overflow 3 | `api/app/scoring/history_store.py:13,20` | Medio. El nombre y la doc apuntan a Supabase, pero el código es Postgres estándar. Las tablas vienen de `api/app/scoring/sql/001..009_*.sql`, aplicadas a mano. Alembic: No encontrado. `docs/api/dependencias_upstash_supabase.md` documenta el detalle |
| SMTP (Gmail) | api | `smtplib` | `api/app/scoring/notifications.py:32,353` | Bajo. Host y puerto configurables |
| Google Gemini | api | `requests` directo, sin SDK | `api/app/scoring/notifications.py:36,206` | Bajo. Opcional, con fallback |
| Keycloak | api | Client-credentials más Admin REST API, con timeout de 1 s | `api/app/scoring/iam_providers.py:70-76,195` | Bajo. Detrás de la interfaz `IAMProvider` |
| `iam_mock` | api | HTTP `GET /Users/{uid}` en el puerto 8002 | `api/app/scoring/iam_providers.py:43,55` | Bajo, pero no arranca en EC2: `config.env` apunta a `127.0.0.1:8002` y nada lo levanta |
| AWS SSM Parameter Store | EC2 (shell, no Python) | `aws ssm get-parameters` en `/usr/local/bin/fetch-secrets.sh` | `infra/user_data.sh.tftpl:88-105` | Alto para el despliegue actual |
| AWS S3, CloudFront, EC2, IAM | infra | Terraform | `infra/*.tf` | Alto, es la infra objetivo |
| API de scoring | agent, frontend, scripts | HTTP con `requests` (agente) y fetch (frontend) | `agent/api_client.py`, `frontend/src/api/client.ts:4` | Propio del sistema |

- `boto3`: No encontrado. El código Python no toca AWS. Solo lo hacen los scripts de shell dentro del `user_data`.
- Hosting del frontend: SPA estática. Depende del fallback 403/404 a `/index.html` de CloudFront (`infra/frontend.tf`) y del proxy same-origin `/api/*` con `infra/strip_api_prefix.js`. Ningún archivo específico de Vercel, Netlify, Render o Amplify: No encontrado.
- CORS por defecto `http://localhost:5173` (`api/app/scoring/main.py:115`). En AWS debe fijarse al dominio de CloudFront; hoy `config.env` lo deja vacío.

---

## 5. Comandos reales de build, test y lint

| Componente | Build | Test | Lint | Necesita servicios externos |
|---|---|---|---|---|
| `frontend/` | `npm run build` → `tsc -b && vite build` (`frontend/package.json:6-11`) | No encontrado. Sin script `test` ni framework. `CLAUDE.md` lo confirma | `npm run lint` → `oxlint`, config `frontend/.oxlintrc.json` | No |
| `api/` | Imagen: `docker build -f docker_config/Dockerfile.api` | `pytest` sobre `api/tests/` (7 archivos: `test_drift_service`, `test_health_ready`, `test_historial_scores_explicacion`, `test_hybrid_service_backdated`, `test_iam_providers`, `test_iam_service`, `test_reload_artifacts_endpoint`). Sin `pytest.ini` ni `pyproject.toml` | No encontrado | Redis y Postgres no: seis de los siete archivos fijan `SCORING_FAKE_REDIS=1` al importar y `SCORING_API_KEY`/`SCORING_ADMIN_KEY` vacías. **Sí necesitan artefactos de modelo** al menos `test_hybrid_service_backdated` y `test_reload_artifacts_endpoint` (se cargan de `scripts/models`, `data/feature`, `models/score_hibrido`), que no están completos en git |
| `agent/` | No encontrado | `pytest` sobre `agent/tests/` (5 archivos: `test_circuit_breaker`, `test_collectors_snapshot`, `test_config_demo_root`, `test_enforcement_revert`, `test_process_filter`). `pytest` no figura en `agent/requirements.txt` | No encontrado | No, pero el agente es Windows-only. Un runner Linux podría fallar en tests de collectors o enforcement (No verificado) |
| `scripts/` | n/a | `scripts/run_regression_test.py` (offline vs online). Requiere correr antes `extract_user_events.py` y `export_train_references.py` y tener datos locales. Falla si `SCORING_API_KEY` o `SCORING_ADMIN_KEY` están seteadas. `scripts/ensayo_demo_pep.py` corre offline. `scripts/ensayo_concurrencia_redis.py` necesita Redis real | No encontrado | Datos locales pesados (`data/clue.json` ~14.8 GB según `Dockerfile.reentrenamiento`) |
| `iam_mock/`, `ml_core/` | `ml_core` con Dockerfile propio | No encontrado | No encontrado | n/a |
| `infra/` | n/a | `terraform validate` y `plan`: No verificado | `terraform fmt`: No verificado | Credenciales AWS |

Estado de los tests hoy: **No verificado**. No se ejecutó nada, para no instalar dependencias ni tocar el entorno. No hay evidencia en el repo de una corrida reciente.

---

## 6. Contenedores y artefactos

| Dockerfile | Base | Puertos | Healthcheck | Usuario | Notas |
|---|---|---|---|---|---|
| `docker_config/Dockerfile.api` | `python:3.11-slim` (línea 18) | Sin `EXPOSE`. `CMD uvicorn app.scoring.main:app --host 0.0.0.0 --port 8001` (línea 33) | No encontrado (el probe `/health/ready` existe en la app, no en la imagen) | root (sin `USER`) | Solo código. Los artefactos de modelo se montan `:ro` en `/app/scripts/models`, `/app/data/feature`, `/app/models/score_hibrido`. Sin ellos la app falla al arrancar. `ENV SCORING_REPO_ROOT=/app`, `PYTHONUNBUFFERED=1` (líneas 28-29). Sin `ARG` |
| `docker_config/Dockerfile.api.dockerignore` | n/a | n/a | n/a | n/a | Allowlist: `*`, `!api/`, `!scripts/_audit_common.py`, `!scripts/_score_common.py`. Excluye `**/.env` y `api/tests/` |
| `docker_config/Dockerfile.ml_core` | `python:3.11-slim` | Sin `EXPOSE` | No encontrado | root | Instala `build-essential`. Sin dockerignore propio: el contexto incluye `data/` (~30 GB según el comentario de la allowlist de la API) |
| `docker_config/Dockerfile.reentrenamiento` | `python:3.12-slim` (línea 24) | Sin `EXPOSE` | No encontrado | `reentrenamiento` uid 1000 (`USER`, líneas 48-49). Es la única imagen no root | Job de una corrida (`CMD python scripts/run_reentrenamiento_task.py`). Sin dockerignore propio. `COPY scripts/` trae todo, incluidos notebooks y `scripts/models`. No está en compose. Espera `data/clue.json` montado (EFS o volumen, "todavía no escrito") |
| `docker_config/docker-compose.yml` | Línea 1 `version: "3.8"` (obsoleto) | `api` 8001:8001, `redis` 6379:6379, `frontend` 5173 | No encontrado | n/a | Servicios `api`, `ml_core`, `redis`, `frontend` (`node:lts-alpine`, tag flotante, `npm install && npm run dev`, líneas 44-51). `redis:alpine` sin pin. Bind mount `../api:/app/api`. Literales `HMAC_SECRET_KEY=dev_secret_key` y `ANONYMIZATION_SALT=dev_salt` (líneas 12-13). No incluye Postgres, `.env` ni `SCORING_API_KEY`. `VITE_API_URL` usa `localhost`. El agente y `iam_mock` no están. `CLAUDE.md` declara Docker deprioritizado |

- Registry al que se publica: **No encontrado**. No hay push a ECR ni a Docker Hub. La imagen se construye en la propia EC2 (`infra/README.md:183`) con el tag `scoring-api:latest`.
- Artefactos de build: `frontend/dist/` (local, ignorado), imagen `scoring-api:latest`. Los artefactos de modelo (`.pkl`, `.keras`, `.joblib`) no están completos en git.

---

## 7. Deploy e infraestructura actual

### 7.1 Cómo se despliega hoy

Todo es manual (según `infra/README.md`, `RESUMEN_INFRA_AWS.md` y `RESUMEN_MIGRACION_SSM.md`):

1. `terraform apply` crea el stack con la instancia apagada (`instancia_encendida=false`, `infra/variables.tf:52-61`).
2. Se cargan los valores reales en SSM con `aws ssm put-parameter --overwrite`.
3. Se enciende la instancia, se entra por SSH, se hace `docker build` en el host (`infra/README.md:183`) y se copian los 9 artefactos de modelo (~3.2 MB).
4. Frontend: build con `VITE_API_URL=/api`, `aws s3 sync frontend/dist/ s3://<bucket>/ --delete` e invalidación de CloudFront (`infra/README.md:212-214`).
5. Se ajusta `SCORING_CORS_ORIGINS` al dominio de CloudFront y se apunta el agente con `--api-url http://<eip>:8001`.

`RESUMEN_INFRA_AWS.md` (2026-09-10) indica que `terraform init`, `plan` y `apply` **nunca se corrieron** y que Terraform no está instalado en la máquina del autor. Que el stack haya existido alguna vez en AWS: No verificable desde el repo.

Agente: `scripts/install_agent_task.ps1:31` registra la tarea `PFI-AgentePEP` con `schtasks /create ... /sc onlogon /rl limited`. No es un servicio de Windows ni tiene supervisión de caídas.

### 7.2 Terraform existente (`infra/`)

- **Backend de estado:** local, sin bucket ni locking (`infra/versions.tf:11-13`). `.terraform.lock.hcl`: No encontrado. `.gitignore` cubre `*.tfstate*`, `*.tfvars`, `.terraform/`, `*.tfplan`.
- **Recursos:** VPC y subredes por defecto (data sources), security group, key pair, `aws_instance` (IMDSv2 obligatorio, gp3 cifrado, `user_data_replace_on_change`), Elastic IP, `aws_ec2_instance_state`, bucket S3 de deploy (`${project}-deploy-${account_id}`), bucket S3 del frontend detrás de CloudFront con OAC, distribución con dos orígenes (`s3-frontend` y `ec2-api` en `http-only` puerto 8001, `infra/frontend.tf:138`), CloudFront Function `strip_api_prefix.js`, 11 SecureString de SSM, rol IAM e instance profile con `ssm:GetParameter(s)` acotado, `kms:Decrypt` sobre `alias/aws/ssm` y S3 `GetObject`/`ListBucket` sobre el bucket de deploy.
- **Sin ID de cuenta hardcodeado:** usa `data.aws_caller_identity`. Solo `us-east-1` (`infra/variables.tf:3`) y la ruta SSM de la AMI AL2023 (`infra/main.tf:22-24`) están fijos.
- **`user_data.sh.tftpl`:** crea swap, instala docker, git y jq, escribe `/etc/scoring/config.env`, genera `fetch-secrets.sh` y una unidad systemd `scoring-api.service` que corre `docker run --network host` con dos `--env-file`. No construye la imagen: hay que hacerlo a mano.
- **Outputs:** 14 (`infra/outputs.tf`), incluido `valor_vite_api_url = "/api"`.

### 7.3 Estrategia de entornos

**No encontrado.** Un único entorno. No hay workspaces, ni tfvars por entorno, ni módulos. `tags_comunes` fija `Entorno = "demo"` (`infra/variables.tf:18-26`). En código Python y frontend no hay distinción dev/staging/prod salvo `SCORING_STRICT_AUTH` y `SCORING_FAKE_REDIS`. El `.env` local tiene una clave `ENVIRONMENT` que ningún código lee.

Otros archivos de plataforma (`vercel.json`, `render.yaml`, `netlify.toml`, `amplify.yml`, `fly.toml`, `Procfile`): No encontrado.

---

## 8. Autenticación hacia proveedores cloud

- Workflows con credenciales o OIDC: **No encontrado** (no hay workflows).
- Credenciales cloud de larga duración referenciadas en el repo (`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, service account keys): No encontrado. El escaneo de patrones `AKIA`, `AIza`, `ghp_` y claves privadas PEM sobre archivos trackeados no dio resultados.
- Mecanismo actual: las credenciales AWS de quien opera Terraform vienen de la configuración local de AWS CLI (`infra/README.md`). La EC2 usa un rol de instancia con perfil (`infra/iam.tf`), sin claves.
- Referencias a GitHub OIDC (`token.actions.githubusercontent.com`, `aws_iam_openid_connect_provider`) en `infra/`: No encontrado.
- Credenciales cloud no-AWS referenciadas: `SUPABASE_DB_URL` y `REDIS_URL` (Upstash) son credenciales de servicios externos, ver sección 3. `GEMINI_API_KEY` y `SMTP_PASSWORD` también.
- `RESUMEN_INFRA_AWS.md` deja abierto si la cuenta es AWS Academy o Learner Lab. En ese caso el rol IAM propio fallaría porque esas cuentas fuerzan `LabRole`. **No verificable desde el repo.**

---

## 9. Observaciones relevantes para la migración a AWS/Terraform

Solo observaciones, sin implementación.

**Acoplado a proveedores actuales**
- Redis a Upstash y Postgres a Supabase por URL (`REDIS_URL`, `SUPABASE_DB_URL`). El código es estándar, pero la infra actual asume ambos como SaaS externos. La egress abierta del security group existe justo para alcanzarlos (`infra/main.tf:66`).
- Secretos vía SSM Parameter Store dentro del `user_data` (`infra/user_data.sh.tftpl:88-105`). Es específico de AWS.
- El frontend depende de CloudFront para el proxy `/api` y para el fallback de SPA.
- El nombre `SUPABASE_DB_URL` es específico de proveedor en código y en scripts.

**Hardcodeado que habría que parametrizar**
- Región `us-east-1` (`infra/variables.tf:3`), tipo de instancia, tamaños de disco y swap.
- Puerto 8001 en `Dockerfile.api:33`, `user_data`, compose y security group.
- `SCORING_CORS_ORIGINS` vacío en `config.env` y `http://localhost:5173` como default en código.
- Tag de imagen `scoring-api:latest` sin versionado ni registry.
- `IAM_PROVIDER=mock` con `IAM_MOCK_URL=http://127.0.0.1:8002`, sin nada que arranque el mock en EC2.
- `minimum_protocol_version = "TLSv1"` (`infra/frontend.tf:202`) y origen `http-only` (`infra/frontend.tf:138`).

**Rutas, hosts y puertos fijos**
- El agente usa `127.0.0.1:8001` por defecto y su tarea programada lo repite (`scripts/install_agent_task.ps1`). En AWS necesita `--api-url` explícito.
- La API asume la disposición de directorios `scripts/models`, `data/feature`, `models/score_hibrido` bajo `SCORING_REPO_ROOT`.
- `docker-compose.yml` usa `localhost` y un bind mount de `../api`.

**Qué falta para entornos separados**
- Backend remoto de estado con locking y `.terraform.lock.hcl`.
- Tfvars por entorno, workspaces o módulos. Hoy hay un solo stack "demo".
- Parámetros SSM con prefijo por entorno (hoy `/<project_name>/`, un solo prefijo).
- Registry de imágenes. Sin él, un pipeline no tiene dónde publicar y la EC2 compila en el host.
- Origen de los artefactos de modelo para CI y para el despliegue (ver sección 11).
- Bases Redis y Postgres separadas por entorno (hoy un único `REDIS_URL` y un único `SUPABASE_DB_URL`).
- Migraciones SQL versionadas y aplicadas por una herramienta (hoy manuales).

**Impacto directo en un pipeline de CI**
- Los tests de la API no corren en un checkout limpio si dependen de artefactos ausentes de git.
- Falta una versión de Python única. Hay tres en juego (3.11, 3.12 y la que declare la máquina de CI).
- Sin lockfiles Python, la resolución de dependencias no es reproducible entre corridas. El propio `Dockerfile.reentrenamiento` lo reconoce como "deriva confirmada".
- El frontend necesita `VITE_API_URL` en build. Sin ella el bundle falla en ejecución al cargar `client.ts:4`.

---

## 10. Riesgos y deuda detectados

### Crítico
- Ningún hallazgo crítico confirmado. No hay secretos reales en archivos trackeados (escaneo de patrones sobre `git ls-files`). Los `.env` locales están ignorados y sin historia en git. **Limitación:** no se escaneó el contenido de archivos ignorados ni la historia completa de git más allá de los `.env`.

### Alto
- `frontend/src/lib/dashboardAuth.ts:3`: `VITE_SCORING_ADMIN_KEY` se hornea en el bundle público. Cualquiera que abra el sitio obtiene la clave de administración. Documentado como trade-off en `frontend/.env.example:6-15`, pero inaceptable para un despliegue real.
- `infra/variables.tf:80`: `api_allowed_cidr` por defecto `["0.0.0.0/0"]`. El puerto 8001 de la API queda abierto al mundo. Documentado como limitación aceptada en `RESUMEN_INFRA_AWS.md`.
- `infra/frontend.tf:138`: tráfico CloudFront a EC2 en HTTP plano. Incluye la API key en tránsito.
- Sin CI y sin registry: nada valida un cambio antes de llegar a la EC2, y la imagen se construye a mano en el host (`infra/README.md:183`).
- `infra/versions.tf:11-13`: estado de Terraform local, sin locking. La pérdida del archivo deja los recursos huérfanos.
- Fail-open de auth: sin `SCORING_API_KEY`/`SCORING_ADMIN_KEY` la API queda abierta (`api/app/scoring/auth.py:42-47`). Solo `SCORING_STRICT_AUTH=1` lo evita; `config.env` lo activa en EC2, pero el default de código sigue siendo abierto. Declarado como deliberado en `CLAUDE.md`.

### Medio
- `api/app/scoring/auth.py:153,166`: defaults `"admin"` y `"operador"` para las contraseñas del dashboard. Con `STRICT_AUTH=1` el login se rechaza si siguen en su default, pero sin ese flag el login funciona con ellas.
- `api/app/security/hmac_integrity.py:9` y `api/app/security/anonymization.py:7`: secretos con default de desarrollo. Los módulos no están integrados, pero Terraform provisiona `HMAC_SECRET_KEY` y `ANONYMIZATION_SALT` de todos modos.
- `docker_config/docker-compose.yml:12-13`: literales de secretos de desarrollo commiteados.
- `infra/frontend.tf:202`: `minimum_protocol_version = "TLSv1"`. Protocolo débil.
- Dependencias sin pin ni lockfile en `api/requirements.txt` (`tensorflow`, `numpy`, `pandas`, `scipy`, `sqlalchemy`, `cryptography`, `python-jose`, `pytest`). Los rebuilds pueden derivar. `CLAUDE.md` ya lo registra para TF y numpy.
- Versiones inconsistentes de numpy, scikit-learn y tensorflow entre `api/`, `scripts/` y `ml_core/` sobre artefactos de modelo compartidos.
- `docker_config/Dockerfile.api`: sin `USER` (corre como root), sin `HEALTHCHECK` ni `EXPOSE`.
- `docker_config/Dockerfile.ml_core` y `Dockerfile.reentrenamiento`: sin dockerignore propio, el contexto de build manda `data/`.
- `infra/secrets.tf`: valores reales cargados a mano. No hay rotación ni auditoría de quién los cargó.
- `iam_mock` no se levanta en EC2 y no tiene Dockerfile. Con `IAM_PROVIDER=mock`, `role` y `department` quedan en `None` (fail-safe, sin bloqueo).
- `api/app/scoring/history_store.py:20`: con `SUPABASE_DB_URL` vacía el historial se apaga en silencio. En un despliegue mal configurado no hay señal fuerte.
- Actions de terceros sin pinear: no aplica hoy (no hay workflows). Es una regla a fijar cuando se creen.
- Sin `permissions` explícito en workflows: no aplica hoy, misma razón.

### Bajo
- `docker_config/docker-compose.yml:51`: `VITE_SCORING_API_KEY` sin consumidor (la variable real es `VITE_SCORING_ADMIN_KEY`). Consecuencia: el stack dockerizado da 403 en los `PUT /config/*` contra un backend con clave admin. Ya documentado en `CLAUDE.md`.
- `docker_config/docker-compose.yml:1`: `version: "3.8"` obsoleto. Tags flotantes `redis:alpine` y `node:lts-alpine`.
- `package-lock.json` vacío en la raíz, sin `package.json`.
- `scripts/run_agent_task.cmd` con rutas de otro usuario (no trackeado).
- `docs/api/dependencias_upstash_supabase.md:220` contiene el ref de un proyecto Supabase con la contraseña enmascarada. El ref identifica el proyecto pero no es una credencial. Confirmar si se quiere publicar.
- Variables de `.env` sin consumidor (`SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_KEY`, `UPSTASH_REDIS_REST_*`, `LANL_DATA_PATH`, entre otras).
- `api/requirements.txt`: `aioredis==2.0.1` pineado y sin import encontrado en `api/app`.
- `RESUMEN_INFRA_AWS.md` aún menciona Secrets Manager y una tabla de costos previa a la migración a SSM. Manda `RESUMEN_MIGRACION_SSM.md`.
- Sin `.terraform.lock.hcl`, sin alarmas ni monitoreo en la infra.

---

## 11. Preguntas abiertas

1. ¿Qué tipo de cuenta AWS se usa? Si es AWS Academy o Learner Lab, el rol IAM propio y la federación OIDC pueden no ser posibles (rol `LabRole` forzado).
2. ¿Se aplicó alguna vez `terraform apply` en una cuenta real? El repo dice que no. No hay estado ni forma de saberlo desde el código.
3. ¿Qué versión de Python es la objetivo? Hay 3.11 (API y ml_core) y 3.12 (reentrenamiento y venv local).
4. ¿Cómo debería obtener CI los artefactos de modelo que necesitan los tests de la API (`scripts/models`, `data/feature`, `models/score_hibrido`)? ¿Se suben a git, a S3 o se mockean?
5. ¿Los tests del agente deben correr en CI? El agente es Windows-only, y eso implica un runner Windows o dejarlos fuera del pipeline.
6. ¿Hay secrets, variables, environments o branch protection ya configurados en el repositorio de GitHub? No verificable sin `gh` o acceso a Settings.
7. ¿Hay más de un entorno previsto (dev, staging, prod) o solo la demo? Determina la estructura de tfvars, workspaces y prefijos SSM.
8. ¿Se mantendrán Upstash y Supabase o se migra a ElastiCache y RDS? Cambia el modelo de red, los secretos y el security group.
9. ¿Hay un registry previsto (ECR)? Hoy la imagen se construye en la EC2.
10. ¿Se acepta seguir horneando `VITE_SCORING_ADMIN_KEY` en el bundle para el despliegue AWS, o se prevé un login real? Afecta qué va a Secrets y qué queda expuesto.
11. ¿Se quiere seguir con `iam_mock` en la EC2 o pasar a Keycloak? Hoy nada arranca el mock allí.
12. ¿Es sensible el ref de proyecto Supabase de `docs/api/dependencias_upstash_supabase.md:220`? Decidir si se redacta.
13. ¿Los `.env` locales contienen claves reales de Supabase, Upstash, Gmail y Gemini? No se leyeron valores; conviene confirmar que se rotarán antes de cargar nada a GitHub Secrets.
14. ¿Debe el pipeline cubrir también `ml_core`, `scripts` y `iam_mock`, o solo `api`, `frontend` e `infra`?
