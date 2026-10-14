# Inventario para el .zip de entrega (E75)

Rama `e75/inventario-zip`, desde `e75/entrega` HEAD `c355e60`. Relevamiento de solo lectura (2026-10-12). Sin commitear. No se tocó Redis, Postgres ni AWS. Tamaños en bytes reales; MB = 10^6 bytes.

## 1. Secretos en archivos versionados (HEAD)

### 1.1 Búsqueda (`git grep -nIE ... HEAD`)

| Patrón | Resultado en HEAD |
|---|---|
| `GEMINI_API_KEY=` | `api/.env.example:21` (placeholder, ver 1.2); `informes_codigo_e75/01_cobertura.md:40` (nombre de variable sin valor) |
| `SMTP_PASSWORD=` | `api/.env.example:16` (placeholder); `informes_codigo_e75/10_consolidacion.md:255` y `docs/general/backlog_viejo_20260827.md:28` / `docs/general/auditoria_codigo_pre50.md:51` (texto `<REDACTADO>` / `[REDACTED...]`, sin valor) |
| `PASSWORD=` | `.env.example:53-54` (`TU_PASSWORD_ACA`); `api/.env.example:16`; docs con valores de demo/test: `docs/frontend/login_admin_gate_historia.md:148,149` (`admin`/`operador`), `:282` (`admintest`/`operadortest`); `docs/general/ensayo_pool_hash_chain_20260909.md:120` y `profiling_cprofile_pipeline_real_20260909.md:190` (`POSTGRES_PASSWORD=test`) |
| `AKIA[0-9A-Z]{16}` | 0 coincidencias |
| `AIza...`, `ghp_...`, `sk-...`, `AQ.<token>` | 0 coincidencias (las únicas apariciones de "AIza"/"AKIA" son texto de `docs/audit-*.md` y `docs/verificacion/e75_preentrega.md:67` que describen la búsqueda) |
| 16 letras minúsculas (con o sin espacios 4x4) junto a pass/smtp/gmail/app | 0 coincidencias; los hits sueltos de `[a-z]{16}` son palabras ("retroactivamente", etc.) |
| URLs `postgres(ql)://user:pass@`, `redis(s)://user:pass@` | solo placeholders y de prueba: `.env.example:4,8,11,17` (`PASSWORD@db.PROJECT_REF...`, `PASSWORD@ENDPOINT`); `api/tests/test_aislamiento_postgres.py:24`, `api/tests/test_history_store_engine_falso.py:75,82` (`u:p@...invalid`); `scripts/ensayo_trigger_hash_chain.py:14` (`postgres:test@localhost:5433`) |
| Otros `*_KEY/SECRET/TOKEN = <20+ chars>` fuera de docs | solo `api/tests/test_reload_artifacts_endpoint.py:30` (`test-admin-key-reload`, valor de test) |

Conclusión: **no hay credenciales reales en el árbol de HEAD**.

### 1.2 Archivos `.env*` versionados

`git ls-files | grep -iE '\.env|secret|credential|\.pem|\.tfvars|\.tfstate'` → `.env.example`, `api/.env.example`, `frontend/.env.aws`, `frontend/.env.example`, `infra/secrets.tf`, `infra/terraform.tfvars.example`, `docs/audit-secrets-history.md`.

`.env.example` (raíz):

| Línea | Variable | Valor | Veredicto |
|---|---|---|---|
| 8 | `SUPABASE_DB_URL` | `post…` (`postgresql://postgres:PASSWORD@db.PROJECT_REF...`) | placeholder |
| 17 | `REDIS_URL` | `redi…` (`rediss://default:PASSWORD@ENDPOINT:6379`) | placeholder |
| 22 | `UPSTASH_REDIS_REST_URL` | `REST…` | placeholder |
| 23 | `UPSTASH_REDIS_REST_TOKEN` | `REST…` | placeholder |
| 34 | `SCORING_API_KEY` | vacío | vacío (fail-open) |
| 35 | `SCORING_ADMIN_KEY` | vacío | vacío (fail-open) |
| 42 | `SCORING_CORS_ORIGINS` | `http…` (localhost:5173) | no secreto |
| 53 | `ADMIN_PASSWORD` | `TU_P…` | placeholder (`PASSWORDS_PLACEHOLDER`, el login lo rechaza) |
| 54 | `OPERADOR_PASSWORD` | `TU_P…` | placeholder |

`api/.env.example`:

| Línea | Variable | Valor | Veredicto |
|---|---|---|---|
| 13 | `SMTP_HOST` | `smtp…` (smtp.gmail.com) | no secreto |
| 14 | `SMTP_PORT` | `587` | no secreto |
| 15 | `SMTP_USER` | `tu_e…` (`tu_email@gmail.com`) | placeholder |
| 16 | `SMTP_PASSWORD` | `tu_a…` (`tu_app_password_de_16_caracteres`) | placeholder |
| 17 | `SMTP_FROM` | `tu_e…` | placeholder |
| 21 | `GEMINI_API_KEY` | `TU_G…` | placeholder |

`frontend/.env.example:4` `VITE_API_URL=http…` (loopback); `frontend/.env.aws:4` `VITE_API_URL=/api`; `infra/terraform.tfvars.example` solo `aws_region` (otras líneas comentadas); `infra/secrets.tf:57` placeholder `PLACEHOLDER_CARGAR_MANUALMENTE` (ver `docs/verificacion/e75_preentrega.md:67`).

### 1.3 Datos sensibles que sí siguen en HEAD (no son claves)

- **Correos personales** (`@gmail.com`, uno de ellos de una tercera persona) en 13 archivos de docs: `docs/archivo/demo_50/docs/manual_demo_18082026.md`, `docs/archivo/hoja_comandos_demo_grabada.md`, `docs/general/{auditoria_codigo_pre50,backlog_viejo_20260827,diagnostico_migracion_aws_20260910,exploratorio_notif_y_monitoreo,fix_notificar_admin_smtp,manual_demo_18082026,parte_a_historial_y_parte_b_notif_independiente,plan_testing_funcional_inyector}.md`, `docs/infra/plan_b_sesion2.md`, `docs/verificacion/e75_preentrega.md`, `informes_codigo_e75/18_en_vivo.md`.
- **Hosts reales de Upstash/Supabase** (sin credencial) en `docs/api/dependencias_upstash_supabase.md:11,192` y `docs/api/hallazgos_api_3.md:19,30`.
- `docs/audit-secrets-history.md` (auditoría previa, 2026-09-26) afirma que una App Password de Gmail y una API key de Gemini **estuvieron** publicadas en `api/.env.example`/docs de 49 y 21 ramas remotas (repo público). En HEAD actual los valores ya no están; el zip hecho con `git archive` no lleva historia. **Siguen sin rotar según ese documento** (no verificado aquí).

### 1.4 Ignorados en disco con secretos reales: NO deben entrar al zip

No se abrieron (no pedido). Existen en disco, ignorados por git: `.env`, `api/.env`, `frontend/.env`, `infra/terraform.tfstate`, `infra/terraform.tfstate.backup`, `infra/terraform.tfvars`, `infra/tfplan_check.binary`. Por eso el zip sale de `git archive`, nunca de comprimir la carpeta.

## 2. Tamaño de lo versionado

`git archive --format=zip HEAD` → **3 903 814 bytes (3,9 MB)**, 627 archivos. Archivo temporal borrado.

Por carpeta (bytes sin comprimir de blobs): `docs/` 4 320 052 (272), `scripts/` 2 040 918 (65), `informes_codigo_e75/` 653 792 (29), `api/` 429 605 (74), `frontend/` 246 107 (95), `agent/` 186 096 (26), `infra/` 136 344 (28), `CLAUDE.md` 67 875, `data/` 60 536 (2: `summary_of_work.md`, `user_profile_entropy.csv`). Mayores: `scripts/Fase6_score_hibrido.ipynb` 530 252, `scripts/Fase1_analisis.ipynb` 384 031, `docs/e75/figuras/curva_umbral_vigente.png` 177 515.

## 3. Ignorado y existente en disco

Reglas: `.gitignore` (`/data/`, `*.joblib`, `*.pkl`, `*.keras`, `*.parquet`, `scripts/models/**`, `scripts/models_backup/`, `reports/*` salvo `reports/score_hibrido/ejemplos_decaimiento.csv`).

| Ruta | Tamaño |
|---|---|
| `data/` | 30 GB (`clue.json` 14 GB, `clue_combinado.json` 14 GB, `processed/` 1,1 GB, `feature/` 520 MB, `benchmark/` 106 MB) |
| `data/feature/` | 520 MB, de ellos `lstm_sequences.npy` 543 161 728 B; scalers/encoding < 1 KB cada uno |
| `data/processed/` | 1,1 GB (`clean_service_account_*` 84 archivos; `clean_valid_*` 17 archivos = 253 831 304 B; `clean_low_activity_*` 95 500 B) |
| `data/benchmark/` | 106 MB (`ampliado/` 86 MB) |
| `reports/` | 209 MB (`score_hibrido/` 199 MB, de ellos `regresion_fase7/` 199 MB) |
| `models/` | 389 KB (3 archivos, ver §5) |
| `scripts/models/` | 3,2 MB |
| `scripts/models_backup/` | no existe en disco |
| `scripts/analysis/` | 1,1 GB (`gap_5a_checkpoint/` 1,0 GB, `replay_events_full.parquet` 61 MB) |
| `artifacts_v2/` | 1,5 GB (`seed43/` 474 MB, `seed44/` 474 MB, `data/` 470 MB, `logs/` 99 MB, `models/` 389 KB, `notebooks/` 1,1 MB, `scripts/` 3,0 MB) |
| `.venv/` | 2,4 GB |
| `frontend/node_modules/` | 176 MB |
| `infra/.terraform/` | 686 MB |

## 4. Artefactos que cita el documento

Versionados (en el zip por defecto):

| Archivo | Bytes | Versionado |
|---|---|---|
| `docs/analysis/informe_final_modelos.md` | 32 707 | sí |
| `docs/analysis/sesion_cierre_modelos_20261008.md` | 44 247 | sí |
| `docs/analysis/modelos_v2_20261008.md` | 29 418 | sí |
| `docs/analysis/candidatos_score_20261007.md` | 56 443 | sí |
| `docs/analysis/benchmark_deteccion_baseline_20261006.md` | no medido | sí (en `git ls-files`) |
| `scripts/benchmark/README.md` y `scripts/benchmark/{puntuar,metricas,generar_escenarios,gate_promocion,...}.py` | 2 926 (README) | sí |
| `api/app/scoring/sql/010_metricas_modelo_gate_benchmark.sql` | no medido | sí |

**No versionados** (`data/benchmark/` ignorado), citados en `docs/analysis/informe_final_modelos.md:103` y `docs/analysis/sesion_cierre_modelos_20261008.md:29,40,46,392,431,488`:

| Archivo (`data/benchmark/ampliado/`) | Bytes |
|---|---|
| `manifest.json` (contiene `holdout_usos`, línea 317, y sha256) | 14 607 |
| `metricas_v1_holdout.csv` / `.md` / `.log` | 134 863 / 67 621 / 62 821 |
| `metricas_v1_holdout_intento1_crash.log` | 1 620 |
| `metricas_v2_holdout.csv` / `.md` / `.log` | 29 903 / 15 158 / 14 449 |
| `carga_alertas_v1_holdout.csv` / `_v2_` | 1 593 / 420 |
| `gate_vig_vs_vig.log` / `gate_v2_vs_vig.log` (evaluación del criterio de no inferioridad) | 10 363 / 10 372 |
| `comparacion_v1_v2.csv` / `_contexto.json` | 446 720 / 805 |
| Subtotal (14 archivos) | **811 315** |

Insumos pesados del benchmark (no son los resultados citados): `scores_v1_holdout.parquet`, `dias_*_holdout.parquet`, `chunks_*_holdout.parquet`, `secuencias_*_holdout.parquet` = 20 491 077 B en total; `mundos.parquet` 79 025; `escenarios.parquet` 17 872 875.

No hay archivo propio de HOLDOUT ni de "no inferioridad" en `reports/` (la búsqueda por nombre en `reports/` y `docs/` no devolvió ninguno; `reports/score_hibrido/` solo trae `ejemplos_decaimiento.csv` versionado, `sweep_w_iso.csv`, etc.). La evaluación del criterio de no inferioridad vive en los dos `gate_*.log` y en `docs/analysis/sesion_cierre_modelos_20261008.md:431`.

## 5. Artefactos que necesita la API / la evaluación local

### 5.1 API (`load_artifacts`, `api/app/scoring/artifacts.py:35-44, 71-96`)

Raíz = `REPO_ROOT` (`api/app/scoring/paths.py:28-47`, ancla `scripts/_score_common.py`; override `SCORING_REPO_ROOT`).

| Artefacto | Ruta exacta | Cargado en | Bytes | Versionado |
|---|---|---|---|---|
| IsolationForest | `scripts/models/isolation_forest.joblib` | `artifacts.py:71` | 1 857 512 | no |
| LSTM autoencoder | `scripts/models/lstm_autoencoder.keras` | `artifacts.py:75` → `scripts/_audit_common.py:52` | 874 373 | no |
| Umbral LSTM | `scripts/models/lstm_threshold.pkl` | `artifacts.py:88` | 116 | no |
| Scaler ISO | `data/feature/scaler_isoforest.pkl` | `artifacts.py:72` | 858 | no |
| Scaler LSTM | `data/feature/scaler_lstm.pkl` | `artifacts.py:77` | 641 | no |
| Encoding de tipos | `data/feature/type_encoding.pkl` | `artifacts.py:79` | 943 | no |
| Config híbrido | `models/score_hibrido/config_score_hibrido.json` | `artifacts.py:91` | 514 | **sí** |
| Referencia ISO | `models/score_hibrido/iso_train_reference.pkl` | `artifacts.py:93` | 392 544 | no |
| Referencia LSTM | `models/score_hibrido/lstm_user_mean_error_train_reference.pkl` | `artifacts.py:95` | 1 454 | no |

Sin versionar: **3 128 441 B (3,1 MB)** (los 8 no versionados). `lstm_split_users.pkl` (41 260 B) solo se nombra en el mensaje de error de `main.py:83-84`; no lo carga `load_artifacts`. `data/feature/lstm_sequences.npy` (543 MB) lo lee `scripts/_audit_common.py:20` solo para auditorías, no para servir ni puntuar.

Lo restante de la API en runtime (`SUPABASE_DB_URL`, `REDIS_URL`) es configuración por entorno, no archivos.

### 5.2 Evaluación local (`scripts/benchmark/puntuar.py`)

`cargar_artefactos` (`puntuar.py:74-89`) usa los mismos 9 de arriba bajo `--artifacts-dir` (default repo, `:244`). Además:

| Insumo | Ruta | Leído en | Bytes |
|---|---|---|---|
| Mundos | `data/benchmark/ampliado/mundos.parquet` | `puntuar.py:263` | 79 025 |
| Escenarios | `data/benchmark/ampliado/escenarios.parquet` | `puntuar.py:264` | 17 872 875 |
| Población | `data/processed/clean_valid_*.parquet` (17) + `clean_low_activity_*.parquet` (1) | `puntuar.py:273-275` | 253 831 304 + 95 500 |
| Chequeo opcional | `data/processed/score_hibrido/isoforest_risk_full.parquet`, `scripts/models/lstm_test_results.parquet` (375 854) | `puntuar.py:218,224` | opcional |

El gate de promoción (`api/app/scoring/metricas_service.py:37,52-55`) exige `data/benchmark/ampliado/{mundos,escenarios}.parquet` y `scripts/models/isoforest_test_results.parquet` (122 602 B); sin ellos falla en modo seguro.

`data/processed/clean_*` no es el JSON crudo (`clue*.json`), pero son 254 MB de datos derivados del dataset CLUE-LDS (CC BY 4.0): decidir si entran.

## 6. Propuesta

Ambas excluyen `data/clue*.json`, `.venv/`, `node_modules/`, `infra/.terraform/`, `.env*`, `tfstate`/`tfvars`, `artifacts_v2/`, `reports/` pesado.

| Variante | Contenido | Tamaño estimado (sin comprimir) |
|---|---|---|
| **(a) Solo código** | `git archive HEAD` | **3,9 MB** (medido) |
| **(b) Código + mínimos de §4 y §5** | (a) + 8 artefactos de la API (3 128 441 B) + 14 archivos HOLDOUT/gate de §4 (811 315 B) | **≈ 7,8 MB** (3 903 814 + 3 128 441 + 811 315 = 7 843 570 B) |
| (b+) opcional, para reproducir `puntuar.py` | (b) + `mundos`+`escenarios` (17 951 900 B) + `clean_valid/low_activity` (253 926 804 B) | ≈ 280 MB |

Notas para armar (b): los artefactos ignorados no entran con `git archive`; hay que copiarlos con el mismo layout (`scripts/models/`, `data/feature/`, `models/score_hibrido/`, `data/benchmark/ampliado/`). Con (a) solo, la API no arranca (`main.py:77-90`, `SystemExit(1)`), porque faltan binarios; el zip debe decir cómo regenerarlos (`scripts/Fase4`/`Fase5`/`export_train_references.py`).

Antes de entregar, decidir sobre §1.3: correos personales y hosts de Upstash/Supabase en docs versionados, y la rotación pendiente de la App Password y la key de Gemini.
