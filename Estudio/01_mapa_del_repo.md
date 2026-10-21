# 01 · Mapa del repo (UMBRAL)

> Generado el 2026-10-21 en modo solo lectura. Rama de trabajo: `estudio/defensa-27-10`, creada desde `fix/e75-limitaciones-menores` @ `8e70724`.
> Convención: `ruta:línea` apunta al código actual. «NO ENCONTRADO» = lo busqué y no está.

---

## 1. Árbol del repo (3 niveles, sin `node_modules`, `.venv`, artefactos pesados)

Fuente: `ls` + `git ls-files` (cantidad de archivos versionados entre paréntesis).

```
.
├── agent/                  PEP. Agente Windows (10 archivos .py/md + tests/)
│   └── tests/              17 archivos de pruebas del agente (Windows-only salvo 4)
├── api/                    PDP. Backend FastAPI
│   ├── app/scoring/        Toda la lógica de negocio (35 archivos): scoring, auth, config, IAM, Redis, Postgres
│   │   └── sql/            Migraciones 001–010 (tablas Postgres), se aplican a mano
│   └── tests/              46 archivos versionados (pytest)
├── frontend/               Dashboard React 19 + Vite 8 + Tailwind 4
│   └── src/                api/, components/, hooks/, lib/, pages/, types/ (87 archivos)
├── scripts/                Pipeline ML offline + herramientas de demo/regresión
│   ├── Fase1…Fase6_*.ipynb Pipeline de entrenamiento (secuencial)
│   ├── Auditoria1…6_*.ipynb Validaciones, no son parte del pipeline productivo
│   ├── benchmark/          Benchmark de detección (escenarios S1–S7, gate RF-21)
│   ├── analysis/           Scripts de análisis puntual y salidas (60 archivos)
│   └── (demo/ensayo)       caso_*.py, demo_*.py, ensayo_*.py, simulator.py, manage_agent_key.py…
├── iam_mock/               Servicio FastAPI "IAM falso" (puerto 8002) + dataset.json
├── iam_keycloak/           Realm versionado de Keycloak + instalador (IAM real de la demo)
├── infra/                  Terraform (AWS EC2 + S3/CloudFront) y scripts de despliegue
│   └── deploy/             .ps1 de empaquetar/desplegar/prender/apagar + Caddy + Keycloak
├── docker_config/          Dockerfile.api, Dockerfile.reentrenamiento, compose (deprioritizado)
├── .github/workflows/      ci.yml (4 jobs: frontend, api, agent-windows, infra)
├── models/score_hibrido/   Config e referencias de percentil del score híbrido (binarios gitignorados)
├── artifacts_v2/           Set de modelos v2 (candidato NO promovido) — gitignorado/no versionado
├── data/                   Datasets y features (CLUE-LDS). Casi todo gitignorado
│   ├── clue.json, clue_combinado.json, user_profile_entropy.csv
│   ├── feature/            Scalers, encoding, secuencias LSTM (generados por Fase3)
│   ├── processed/          Salidas de limpieza/score (gitignorado)
│   └── benchmark/          Mundos/escenarios/scores del benchmark (gitignorado)
├── reports/score_hibrido/  Salidas CSV de Fase6 (1 archivo versionado)
├── docs/                   Documentación por subsistema
│   ├── agente/ api/ frontend/ data/ models/ scripts/ infra/   Snapshots de arquitectura
│   ├── general/            169 informes de sesiones/diagnósticos (el grueso)
│   ├── analysis/ verificacion/ requerimientos/ e75/ diagramas/ archivo/
├── informes_codigo_e75/    19 informes de la auditoría E75 (+ modelo/)
├── capturas_e75/           11 capturas PNG del dashboard
├── htmlcov/                Reporte HTML de cobertura local (generado)
├── Estudio/                ← esta carpeta (documentación de estudio)
├── CLAUDE.md, README.md, DEMO.md                 Contexto del proyecto / demo
├── *_pfi75.md, modelo_datos_pfi.md, xai_*.md …   Documentos sueltos en la raíz (v7.5 de la tesis)
├── requirements-dev.txt    pytest-cov / coverage (CI)
└── api_run_20260901.log, _backup_clue_combinado_20260825_20260828_142542/   Restos locales
```

Nota: los binarios de modelo están **gitignorados** (`.gitignore:65-70` → `/data/`, `scripts/models/**`, `*.joblib`, `*.pkl`, `*.keras`, `*.parquet`, `*.npy`). Un clon limpio no tiene modelos: la API no arranca sin ellos (ver §5).

---

## 2. Los 5 subsistemas

### 2.1 API (PDP) — `api/`
- **Ubicación**: `api/app/scoring/`. Ojo: `api/app/main.py` **no existe** como app real; el entrypoint es `api/app/scoring/main.py` (`create_scoring_app()` en `main.py:117`, `lifespan` en `main.py:72`).
- **Se ejecuta** (desde `api/`, si no falla con `No module named 'app'`, `README.md:197-207`):
  ```powershell
  cd api
  uvicorn app.scoring.main:app --reload --port 8001
  ```
- **Lee `.env`**: raíz (`load_dotenv`, `main.py:32`) y de `api/.env` solo `SMTP_*`/`GEMINI_*` (`main.py:33-35`).
- **Dependencias** (`api/requirements.txt`): fastapi 0.104.1, uvicorn[standard] 0.24.0, sqlalchemy 2.0.52, psycopg2-binary 2.9.9, redis 5.0.0, pydantic 2.4.2, python-dotenv 1.0.0, joblib 1.4.2, scikit-learn 1.4.2, tensorflow 2.16.1, pandas 2.2.2, pyarrow 16.1.0, numpy 1.26.4, scipy 1.13.0, requests 2.34.2, pytest 9.1.1, httpx 0.25.1.
- **Tests**: `python -m pytest api/tests -v` (CI: `ci.yml:74-81`, con `SCORING_FAKE_REDIS=1`). Localmente con `SUPABASE_DB_URL=` vacío.

### 2.2 Agente (PEP) — `agent/`
- **Ubicación**: `agent/` (`main.py`, `collectors.py`, `enforcement.py`, `api_client.py`, `event_buffer.py`, `config.py`, `process_filter.py`).
- **Punto de entrada**: `agent/main.py:323` (`main()`), loop en `run()` `agent/main.py:250`.
- **Se ejecuta** (desde la raíz, Windows, `README.md:228`, `DEMO.md:59-61`):
  ```powershell
  python -m agent.main --uid demo-pfi --country AR                       # requiere SCORING_AGENT_KEY
  python -m agent.main --uid demo-pfi --country AR --hora-simulada 11 --allow-admin-key   # demo local, API en 127.0.0.1
  python -m agent.main --dry-run-enforcement                              # no ejecuta acciones, solo loguea (agent/main.py:123)
  python -m agent.main --revert                                           # deshace ACLs/suspensiones (agent/main.py:125)
  ```
- **Argumentos** (`agent/main.py:84-127`): `--uid --agent-id --country --api-url --api-key --allow-admin-key --watch-dir --protected-path --process-marker --app-marker --network-scope --max-events-per-minute --poll-interval --breaker-threshold --breaker-poll-interval --hora-simulada --dry-run-enforcement --revert --log-file`.
- **Dependencias** (`agent/requirements.txt`): requests>=2.32, psutil>=7.0, python-dotenv>=1.0.
- **Alta de key individual** (necesaria para arrancar): `scripts/manage_agent_key.py alta <agent_id> --uid <uid>` (`README.md:232-233`).
- **Colectores** (`agent/collectors.py`): `FileSystemCollector:117`, `ProcessCollector:211`, `AppAccessCollector:333`, `NetworkCollector:390`, `EventFactory:467`.

### 2.3 Dashboard — `frontend/`
- **Entrypoint**: `frontend/src/main.tsx` + `App.tsx`. Páginas en `frontend/src/pages/` (Users, UserDetail, UserExplanation, Alerts, Historial, Thresholds, Auditoria, SystemHealth, Login).
- **Se ejecuta** (`frontend/package.json` scripts): 
  ```bash
  cd frontend && npm run dev      # vite
  npm run build                   # tsc -b && vite build
  npm run lint                    # oxlint
  ```
- **Dependencias** (`frontend/package.json`, rangos `^`): react ^19.2.7, react-dom ^19.2.7, react-router-dom ^7.18.1, @tanstack/react-query ^5.101.2, recharts ^3.9.2, zod ^4.4.3, sonner ^2.0.7, lucide-react ^1.25.0; dev: vite ^8.1.1, typescript ~6.0.2, tailwindcss ^4.3.3, @tailwindcss/vite ^4.3.3, @vitejs/plugin-react ^6.0.3, oxlint ^1.71.0.
- **Sin suite de tests** (CLAUDE.md). Poll de 2 s (`POLL_INTERVAL_MS = 2000`, `frontend/src/lib/queryConfig.ts:1`).

### 2.4 Pipeline de entrenamiento — `scripts/Fase*.ipynb`
- **Entrypoint**: notebooks en orden `Fase1_analisis → Fase2_limpieza → Fase3_engineering → Fase4_forest → Fase5_autoencoders → Fase6_score_hibrido`; último paso `scripts/export_train_references.py`. Auto-disparo: `api/app/scoring/reentrenamiento_scheduler.py` (`jupyter nbconvert --execute`, un subproceso por notebook).
- **Se ejecuta**: manual en Jupyter, o automático vía scheduler si `reentrenamiento_automatico=True`; manual por CLI `scripts/run_reentrenamiento_task.py`. **No se ejecutó nada en esta sesión.**
- **Entrada de datos**: `data/clue.json` (CLUE-LDS) o `data/clue_combinado.json` (`scripts/export_clue_combinado.py` desde `eventos_crudos`).
- **Dependencias**: las mismas de la API (tensorflow 2.16.1, scikit-learn 1.4.2, pandas 2.2.2…) más Jupyter (**NO ENCONTRADO** en ningún `requirements*.txt`; se asume instalado en el `.venv`).

### 2.5 Scripts de validación / demo — `scripts/`
| Qué | Archivo | Comando (desde raíz, con `.venv`) |
|---|---|---|
| Regresión offline vs online (gate del score) | `scripts/run_regression_test.py` | `SCORING_API_KEY= SCORING_ADMIN_KEY= python scripts/run_regression_test.py` (`:8-14`, usa FakeRedis) |
| Ensayo demo PEP | `scripts/ensayo_demo_pep.py` | `python scripts/ensayo_demo_pep.py` |
| Demo exfiltración | `scripts/demo_exfil.py` | `python scripts/demo_exfil.py` |
| Casos de demo | `caso_bajo_riesgo.py`, `caso_app_no_monitoreada.py`, `caso_conexion_red.py`, `catalogo_acciones.py`, `demo_umbrales_config.py` | `python scripts/<archivo>` |
| Benchmark de detección | `scripts/benchmark/{generar_escenarios,puntuar,metricas}.py` | ver `scripts/benchmark/README.md:9-14` |
| Gate RF-21 manual | `scripts/benchmark/gate_promocion.py` | `--candidato RAIZ --vigente .` (`README.md` del benchmark) |
| Evaluación controlada S4–S7 | `scripts/benchmark/{generar_controlados,clasificacion,integridad_artefactos}.py` | NO ENCONTRADO comando único en README; ver docstrings |
| Cobertura con artefactos | `scripts/cobertura_local.ps1` | `.\scripts\cobertura_local.ps1` |
| Hash chain | `verify_hash_chain.py`, `backfill_hash_chain.py` | requieren `SUPABASE_DB_URL` — **tocan Postgres real, no correr sin cuidado** |
| Alta/revocación de keys de agente | `scripts/manage_agent_key.py` | escribe en Redis/Postgres reales |

### Servicios auxiliares
- **IAM mock**: `iam_mock/main.py:13` → `cd iam_mock && uvicorn main:app --reload --port 8002` (requirements en `iam_mock/requirements.txt`).
- **Keycloak**: `iam_keycloak/instalar_keycloak.ps1` + `realm-ueba-demo.json`; KC 26.8.1 (`CLAUDE.md`).
- **Infra AWS**: `infra/*.tf` (`terraform fmt/validate` en CI, `ci.yml:153-155`); despliegue con `infra/deploy/*.ps1`. **No ejecutar `apply`.**

---

## 3. Diagramas

### 3.1 Componentes

```mermaid
flowchart LR
    subgraph Host["Host Windows (PEP)"]
        AG["agent/main.py<br/>collectors + enforcement"]
        BUF[("event_buffer.jsonl<br/>DEMO_ROOT")]
    end
    subgraph API["API FastAPI (PDP) api/app/scoring"]
        R["routes.py<br/>POST /eventos"]
        AUTH["auth.py<br/>keys / sesiones"]
        HS["hybrid_service.py<br/>process_event"]
        ML["isoforest_service + lstm_service<br/>artifacts.py (in-process)"]
        CS["config_store.py"]
        IAMS["iam_service + iam_providers"]
        SCH["reentrenamiento_scheduler.py<br/>loop 300 s"]
    end
    REDIS[("Redis / Upstash<br/>estado vivo scoring:*")]
    PG[("Postgres / Supabase<br/>historial + eventos_crudos")]
    FE["frontend/ React<br/>poll 2 s, solo lectura + config"]
    IAM["Keycloak / Entra / mock<br/>IAM"]
    NB["scripts/Fase1–6 notebooks<br/>(subproceso)"]
    ART[("Artefactos en disco<br/>scripts/models, data/feature, models/score_hibrido")]

    AG -- "POST /eventos (X-API-Key agente)" --> R
    AG <-. "buffer si API cae" .-> BUF
    R --> AUTH
    R --> HS
    HS --> ML
    ML --> ART
    HS --> CS
    HS <--> REDIS
    HS --> PG
    HS --> IAMS --> IAM
    FE -- "GET /usuarios, /score, /historial; PUT /config/*" --> R
    CS <--> REDIS
    SCH --> NB --> ART
    SCH -- "reload_artifacts()" --> ML
    R -- "nivel, accion_id" --> AG
```

### 3.2 Un evento, de punta a punta

```mermaid
sequenceDiagram
    autonumber
    participant H as Host (FS/procesos/red)
    participant A as agent/main.py
    participant API as routes.py POST /eventos
    participant D as dedup_service
    participant P as hybrid_service.process_event
    participant R as Redis
    participant G as Postgres
    participant I as IAM
    H->>A: cambio detectado (poll cada 1 s)
    A->>A: Debouncer + EventFactory.build (agent/collectors.py:467)
    A->>API: POST /eventos (agent/main.py:209 post_event)
    API->>API: require_agent_key + autorizar_agente (routes.py:208-215)
    API->>D: get_cached_response(hash) (routes.py:218)
    D-->>API: duplicado → respuesta cacheada (fin)
    API->>P: process_event(uid, event, artifacts) (routes.py:224)
    P->>R: update_state(uid, _mutate) WATCH/MULTI/EXEC (hybrid_service.py:440)
    Note over P: IsoForest (agregado diario) + LSTM (50 eventos)<br/>blend personal, decay, regla_piso, nivel, accion_id
    P->>G: write_evento_crudo (hybrid_service.py:454)
    P-->>G: write_closed_day si cierra el día (:456)
    P->>I: resolver_rol_departamento / sincronizar_riesgo_iam (:475, :485)
    P-->>API: dict resultado
    API->>D: store_response(hash) (routes.py:226)
    API-->>A: EventoScoreOut (score, nivel, accion_id)
    A->>A: enforcer.apply(nivel, accion_id) (agent/main.py:242)
    A->>API: POST /usuarios/{uid}/confirmar-accion (agent/main.py:247)
    Note over A,API: Si falla la red: evento al buffer JSONL y reenvío oldest-first (event_buffer.flush_pending)
```

---

## 4. Variables de entorno

Solo nombres y defaults; **no se leyó ningún valor secreto** (`.env` existe pero no se abrió). Plantillas: `.env.example` (raíz), `api/.env.example`, `frontend/.env.example`.

| Variable | Componente | Default | Para qué sirve | Fuente |
|---|---|---|---|---|
| `REDIS_URL` | API, scripts | `redis://127.0.0.1:6379/0` | Conexión a Redis (estado vivo). En el `.env` real apunta a Upstash | `api/app/scoring/redis_state.py:26` |
| `SCORING_FAKE_REDIS` | API, tests | apagado (`=="1"` activa) | Redis en memoria para tests/regresión | `redis_state.py:131` |
| `SUPABASE_DB_URL` | API, scripts | sin default (vacío = sin Postgres) | Postgres (historial, eventos_crudos, auditoría) | `history_store.py:20` |
| `SCORING_API_KEY` | API, scripts | sin default (vacío = tier abierto) | Key del tier dashboard (lectura) | `auth.py:5,74-78` |
| `SCORING_ADMIN_KEY` | API, scripts, agente demo | sin default | Key del tier admin; en agente solo con `--allow-admin-key` | `auth.py:78`, `agent/main.py:140` |
| `SCORING_AGENT_KEY` | Agente | sin default (el agente no arranca) | Key individual del agente (hash en Redis) | `agent/config.py:57,191` |
| `SCORING_STRICT_AUTH` | API | apagado | `=1`: fail-closed (503 sin keys) y admin key rechazada para agentes | `auth.py:71` |
| `ADMIN_PASSWORD` / `OPERADOR_PASSWORD` | API | sin default (obligatorias) | Login del dashboard `POST /auth/login` | `auth.py:286,298` |
| `SCORING_CORS_ORIGINS` | API | `http://localhost:5173` | Orígenes CORS permitidos | `main.py:130` |
| `SCORING_DISABLE_SCHEDULER` | API | apagado | `=1`: no arranca el loop de reentrenamiento (EC2) | `main.py:98` |
| `SCORING_DISABLE_DOCS` | API | apagado | `=1`: sin `/docs`, `/redoc`, `/openapi.json` | `main.py:120` |
| `SCORING_DISABLE_TIME_WINDOW` | API | apagado | `=1`: desactiva la validación de `time` (rechaza eventos >5 min en el futuro o >90 días en el pasado) | `schemas.py:42` |
| `SCORING_REPO_ROOT` | API | autodetectado por ancla `scripts/_score_common.py` | Override de raíz del repo (Docker/AWS) | `paths.py:29` |
| `SCORING_REENTRENAMIENTO_TIMEOUT_SEC` | API | `14400` (4 h) | Tope del pipeline de reentrenamiento | `reentrenamiento_scheduler.py:44` |
| `SCORING_ZONA_HORARIA` | API | `America/Argentina/Buenos_Aires` | Zona para horas del feature set | `features.py:73` |
| `IAM_PROVIDER` | API | `none` | `none`/`mock`/`keycloak`/`entra:NOMBRE`/lista | `iam_providers.py:433` |
| `IAM_FAIL_CACHE_TTL` | API | `60` s | TTL del cache de fallas del IAM | `iam_service.py:42` |
| `IAM_MOCK_URL` | API | `http://127.0.0.1:8002` | URL del mock IAM | `iam_providers.py:68` |
| `KEYCLOAK_BASE_URL` | API, scripts | `http://127.0.0.1:8080` | URL de Keycloak | `iam_providers.py:100` |
| `KEYCLOAK_REALM` / `KEYCLOAK_CLIENT_ID` / `KEYCLOAK_CLIENT_SECRET` | API, scripts | vacío | Realm y client confidencial de Keycloak | `iam_providers.py:101-103` |
| `KEYCLOAK_<NOMBRE>_*` / `ENTRA_<NOMBRE>_TENANT/CLIENT_ID/CLIENT_SECRET` | API | — | Credenciales de proveedores IAM nombrados | `iam_providers.py:21` (docstring) |
| `NOTIF_COOLDOWN_SEC` | API | `600` | Enfriamiento entre mails por uid | `notifications.py:58` |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASSWORD` / `SMTP_FROM` | API | puerto `587`; resto sin default | Envío de mail de `notificar_admin` | `notifications.py:381-393` |
| `GEMINI_API_KEY` | API | sin default | Texto asistido de notificación | `notifications.py:288` |
| `AGENT_DEMO_ROOT` | Agente | `C:/PFI_DEMO` | Único scope de enforcement (path absoluto) | `agent/config.py:30` |
| `AGENT_WATCH_DIRS` | Agente | `DEMO_ROOT/confidencial` | Carpetas vigiladas | `agent/config.py:177` |
| `AGENT_AUTO_CREATE_DEMO_DIR` | Agente | apagado | `=1`: crea la carpeta demo sola | `agent/config.py:221` |
| `AGENT_LOG_FILE` | Agente | sin default | Archivo de log | `agent/main.py:127` |
| `VITE_API_URL` | Frontend | `.env.example`: `http://127.0.0.1:8001` (en código sin default: `.replace` fallaría si falta) | URL base de la API | `frontend/src/api/client.ts:4` |
| `SCORING_API_URL` | Scripts de ensayo | `http://127.0.0.1:8001` | API objetivo de los `ensayo_*` | `scripts/ensayo_carga_pool_hash_chain.py:40` |
| `SCORING_RELOAD_URL` | `run_reentrenamiento_task.py` | `http://127.0.0.1:8001/admin/reload-artifacts` | Endpoint de hot-swap | `scripts/run_reentrenamiento_task.py:69-73` |
| `PFI_FEATURE_SET` / `PFI_OUTPUT_ROOT` | Pipeline/benchmark | `v1` / `.` | Versión de feature set y raíz de salida | `scripts/_score_common.py:19-20` |
| `ENSAYO_OUT_DIR` | Scripts de ensayo | `.` | Directorio de salida | `ensayo_carga_pool_hash_chain.py:149` |
| `UPSTASH_REDIS_REST_URL` / `_TOKEN` | — | — | Aparecen en `.env.example:22-23`, **no los lee ningún código de `api/` ni `agent/`** (solo `scripts/cobertura_local.ps1` y `generar_word_migracion_upstash.py`) | — |

---

## 5. Artefactos del modelo

**La API los carga una sola vez al iniciar**: `lifespan` (`api/app/scoring/main.py:72-76`) → `load_artifacts()` (`artifacts.py:112`) → `_build_artifacts()` (`artifacts.py:65-109`). Si falta alguno: log de error y `SystemExit(1)`.

| Artefacto | Ruta (`artifacts.py:35-45`) | Qué es | Generado por |
|---|---|---|---|
| `isolation_forest.joblib` | `scripts/models/` | IsolationForest | `Fase4_forest.ipynb` celda 7 |
| `lstm_autoencoder.keras` | `scripts/models/` | Autoencoder LSTM (carga vía `_audit_common.load_autoencoder`, `scripts/_audit_common.py:51`) | `Fase5_autoencoders.ipynb` celda 11 |
| `lstm_threshold.pkl` | `scripts/models/` | Umbral p95 de error; solo se usa para el chequeo de `/health` (`artifacts.py:81-87`) | `Fase5` celda 11 |
| `scaler_isoforest.pkl` | `data/feature/` | Scaler de las 8 features ISO | `Fase3_engineering.ipynb` celda 11 |
| `scaler_lstm.pkl` | `data/feature/` | Scaler de las features LSTM | `Fase3` celda 8 |
| `type_encoding.pkl` | `data/feature/` | Mapa tipo de evento → índice (embedding) | `Fase3` celda 6 |
| `config_score_hibrido.json` | `models/score_hibrido/` | `w_iso`, `vida_media_dias`, umbrales, regla_piso | `Fase6_score_hibrido.ipynb` celda 35 |
| `iso_train_reference.pkl` | `models/score_hibrido/` | Referencia de percentil ISO | `scripts/export_train_references.py` (último paso del pipeline) |
| `lstm_user_mean_error_train_reference.pkl` | `models/score_hibrido/` | Referencia de percentil LSTM por usuario | `scripts/export_train_references.py` |

Verificado con `ls`: los 9 existen en disco (fechas: modelos y scalers 2 sep 2026; referencias 6 oct 2026). Todos **gitignorados**.

Otros binarios relacionados (no los carga la API al iniciar): `scripts/models/isoforest_test_results.parquet`, `lstm_test_results.parquet`, `lstm_split_users.pkl`, `data/feature/{isoforest_features.parquet,lstm_sequences.npy (543 MB),sequence_uid_map.pkl}`.

**Hot-swap (RF-21)**: `reload_artifacts()` (`artifacts.py:124`) reconstruye todo desde disco. **Respaldo previo al reentrenamiento**: `ARCHIVOS_RESPALDO` (`reentrenamiento_scheduler.py:61-79`, 17 archivos) a `scripts/models_backup/<ts>/`.

Código compartido: `scripts/_score_common.py` y `scripts/_audit_common.py` (la API los importa agregando `scripts/` a `sys.path`, `artifacts.py:22-27`).

---

## 6. Git

- **Rama de origen**: `fix/e75-limitaciones-menores`, HEAD `8e70724`, árbol limpio. **Rama actual**: `estudio/defensa-27-10` (creada, sin commits propios).
- **¿Existe `b499fa3`?** Sí (`git cat-file -t b499fa3` → `commit`).
- **Commits entre `b499fa3` y `HEAD`**: **39** (`git rev-list --count b499fa3..HEAD`). 176 archivos tocados, +9225/−400.

### Últimos 10 commits
```
8e70724 fix(dashboard): mostrar los proveedores IAM de la auditoría como nombre (tipo) en vez de [object Object]
6398f6c imagenes
605cca3 fix(ci): quitar ml_core/reports reincorporado en 388d43d, rompía el checkout en Windows por rutas largas
bf2d70d Merge branch 'fix/e75-limitaciones-menores' of https://github.com/fedemuntaabski/Agente-... into fix/e75-limitaciones-menores
eeaab86 docs: informe de la ronda 2 de correcciones E75
d8d0edd test(agente): con el circuit breaker abierto el cierre de sesión se bufferiza y vence con la vigencia de 3 horas
580511a refactor(agente): quitar el mapeo de respaldo nivel→acción que la API nunca activa
b01b538 fix(scheduler): registrar como fallido el reentrenamiento cuando falla la comparación del modelo
388d43d .
f4111a4 docs: informe de correcciones E75 y cifras de pruebas y cobertura
```

### Qué cambió desde `b499fa3` (código; `git diff --stat`, 47 archivos de código, +1994/−151)
| Tema | Commits clave | Archivos |
|---|---|---|
| **IAM**: proveedor Entra ID + registro de tipos + Keycloak visible como desplegado | `2e08973` | `api/app/scoring/iam_providers.py` (+164), `config_store.py`, `iam_service.py` (cache de fallas, `3275a8c`) |
| **Agente**: breaker abierto → bufferizar sin enviar; buffer lleno descarta lo más viejo; suspensión parcial; quitar mapeo de respaldo nivel→acción | `871fd76`, `613529f`, `040ddf7`, `580511a` | `agent/main.py`, `event_buffer.py`, `enforcement.py` (−42) |
| **Auth**: admin key rechazada en modo estricto para endpoints del agente | `f9f5632` | `api/app/scoring/auth.py` (+7), `routes.py` |
| **Scheduler**: registrar reentrenamientos fallidos, timeout, respaldo con referencias | `f647106`, `b01b538`, `3275a8c` | `reentrenamiento_scheduler.py` (+82), `scripts/export_clue_combinado.py` |
| **Benchmark**: evaluación controlada S4–S7 + métricas de clasificación | `869451e` | `scripts/benchmark/{clasificacion,generar_controlados,integridad_artefactos}.py`, `puntuar.py` |
| **Dashboard**: volver a `/login` ante 401; mostrar proveedores IAM como nombre | `e989cd4`, `8e70724` | `frontend/src/api/client.ts`, `lib/dashboardAuth.ts`, `LoginPage.tsx`, `IamProvidersForm.tsx`, `AuditoriaPage.tsx` |
| **CI/Docker**: umbral de cobertura 85 %, se saca `ml_core` | `6b26f52`, `605cca3`, `c4d5d42`, `f9ef195` | `.github/workflows/ci.yml`, `docker_config/*`, `ml_core/` (borrado) |
| **Tests nuevos (API)** | `55bbd5d` | `test_personal_baseline_service`, `test_features_unitarias`, `test_artifacts_carga`, `test_routes_sin_scoring`, `test_reentrenamiento_backup`, `test_clasificacion_benchmark`, etc. |
| **Docs/análisis**: mediciones AWS, métricas de clasificación, requerimientos v7.5, cifras de tesis | varios `docs:` / `analysis:` | `docs/verificacion/*`, `scripts/analysis/*`, `modelo_datos_pfi75.md` |

**Implicancia para la defensa**: lo que corre en la EC2 (`b499fa3` según CLAUDE.md, release real `20261015-143709-b499fa3`) **no incluye** estos 39 commits; si mostrás código local, diferirá de lo desplegado (ej. el rechazo de la admin key en modo estricto, `auth.py`, y el buffer del agente).

---

## 7. Cosas raras detectadas
1. `Estudio/` ya existía, vacía y sin versionar.
2. `UPSTASH_REDIS_REST_*` están en `.env.example` pero ningún código de la API/agente las lee.
3. `frontend/src/api/client.ts:4` hace `.replace` sobre `import.meta.env.VITE_API_URL` sin default: si falta la variable, el dashboard falla al cargar.
4. CLAUDE.md dice que v1 calcula horas en UTC; `features.py:73` expone `SCORING_ZONA_HORARIA` con default `America/Argentina/Buenos_Aires`. **Verificar en la lectura de `features.py` (archivo 04/05) cuál rige.**
5. Raíz con mucho ruido (`htmlcov/`, `api_run_20260901.log`, `_backup_clue_combinado_*`, `*_pfi75.md`), y el repo tiene un `.claude/` versionado.
6. `jupyter` no figura en ningún requirements.
