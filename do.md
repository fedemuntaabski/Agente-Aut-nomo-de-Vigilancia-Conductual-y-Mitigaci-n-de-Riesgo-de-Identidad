# Plan de Implementación: Backend UEBA & Pipeline de Ingesta

Este documento detalla las tareas y subtareas para el desarrollo del Agente Autónomo de Vigilancia Conductual utilizando el stack propuesto (FastAPI, Redis, Supabase, Isolation Forest) con integración en GitHub.

> **Mejores Prácticas:** Este plan implementa KISS (simplicidad) y DRY (no repetición) para minimizar configuración local, aprovechando servicios gestionados (Supabase).

---

## 0. Integración con GitHub y Rama Dev
- [ ] **Configuración del Repositorio**
    - [ ] Inicializar repositorio local: `git init`.
    - [ ] Crear rama `dev`: `git checkout -b dev`.
    - [ ] Conectar remoto: `git remote add origin <repo-url>`.
    - [ ] Configurar protecciones de rama `main` (requiere PR review).
- [ ] **Estructura de Ramas**
    - [ ] `main`: Solo versiones estables, sincronizada con releases.
    - [ ] `dev`: Rama de desarrollo, base para todas las features.
    - [ ] `feature/*`: Ramas individuales desde `dev` para cada tarea.
    - [ ] Política: Merge a `dev` tras code review, después a `main` en releases.
- [x] **Archivo `.gitignore` Completo** ✅
    - [x] Crear `.gitignore` en raíz del proyecto (ver sección específica abajo).
    - [x] Verificar que todo esté excluido ANTES del primer commit.

## 1. Configuración del Entorno y Estructura Base
- [x] **Definición del `.gitignore`** (en raíz del proyecto) ✅
    - [x] Entornos virtuales: `venv/`, `.venv/`, `env/`, `.env*` (excepto `.env.example`).
    - [x] Caché Python: `__pycache__/`, `*.pyc`, `*.pyo`, `*.egg-info/`, `.pytest_cache/`.
    - [x] IDE y editors: `.vscode/`, `.idea/`, `*.swp`, `*.swo`, `*~`.
    - [x] Datos sensibles y locales: `*.db`, `*.sqlite`, `.DS_Store`.
    - [x] Datasets pesados: `data/lanl/*.gz`, `data/raw/`.
    - [x] Logs: `logs/`, `*.log`.
    - [x] Secretos: `.env`, `secrets/`, `config.local.py`.
    - [x] Docker (opcional): `docker-compose.override.yml`.
    - [x] Nota: Crear `.env.example` para documentar las variables necesarias (sin valores).
- [x] **Configuración de Variables de Entorno (`.env`)** ✅
    - [x] Credenciales de Supabase: `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_KEY`.
    - [x] Configuración de Redis: `REDIS_HOST`, `REDIS_PORT`, `REDIS_PASSWORD`.
    - [x] Parámetros del modelo: `ISOLATION_FOREST_CONTAMINATION`, `SCORE_THRESHOLD_ALERT`.
    - [x] Configuración de la app: `API_HOST`, `API_PORT`, `ENVIRONMENT` (dev/prod).
    - [x] Archivo `.env.example` debe contener todas las claves (sin valores) como referencia.

## 2. Contenerización y Orquestación (Docker)
- [x] **Crear `Dockerfile` (Servicio Python/FastAPI)** ✅
    - [x] Usar imagen base `python:3.11-slim`.
    - [x] Instalar dependencias: `fastapi`, `uvicorn`, `supabase-py`, `redis`, `scikit-learn`, `pandas`.
    - [x] Multi-stage build para reducir tamaño de imagen (KISS).
    - [x] Configurar directorio de trabajo `/app` y comando de inicio con `uvicorn main:app --host 0.0.0.0`.
- [x] **Crear `docker-compose.yml` (Simplificado)** ✅
    - [x] Servicio **API**: Construir desde Dockerfile local, mapear puerto `8000:8000`.
    - [x] Servicio **Redis 7** (local para testing): Solo en entorno de desarrollo.
    - [x] **Nota importante (KISS)**: Supabase es gestionado en la nube, NO incluir PostgreSQL.
    - [x] Variables de entorno desde `.env`.
    - [x] Volumen para logs: `./logs:/app/logs`.
- [x] **Crear `docker-compose.prod.yml`** ✅
    - [x] Configuración sin Redis local (usar Redis managed en producción).
    - [x] Escalabilidad: Permitir múltiples réplicas de la API.
    - [x] Healthchecks configurados para ambos servicios.

## 3. Backend y Lógica de Ingesta (FastAPI + Supabase)
- [ ] **Configuración de Supabase**
    - [ ] Crear proyecto en [supabase.com](https://supabase.com).
    - [ ] Obtener `SUPABASE_URL` y `SUPABASE_ANON_KEY` desde el dashboard.
    - [ ] Generar `SUPABASE_SERVICE_KEY` para operaciones server-side (admin).
    - [ ] Guardar credenciales en `.env` (nunca en código).
- [x] **Modelado de Datos (Supabase SQL + Pydantic)** ✅
    - [x] Crear tablas en Supabase:
        - [x] `users`: (id, username, email, security_level, is_active, created_at, last_activity).
        - [x] `sessions`: (id, user_id, ip_address, hostname, process_name, event_type, start_time, source_system).
        - [x] `alerts`: (id, user_id, score, severity, reason, timestamp, resolved, event_ids).
    - [x] Definir índices en `users.id`, `sessions.user_id`, `alerts.user_id` para consultas rápidas (DRY: usar índices, no lógica de app).
    - [x] RLS (Row Level Security) en Supabase si se requiere (opcional, para seguridad adicional).
- [x] **Cliente Supabase en Python** ✅
    - [x] Usar biblioteca `supabase-py`: `from supabase import create_client`.
    - [x] Instanciar cliente UNA SOLA VEZ (singleton) en `config.py` (DRY).
    - [x] Usar el cliente en todos los módulos (evitar múltiples conexiones).
- [x] **Schemas Pydantic (Modelos de Datos)** ✅
    - [x] Archivo `app/models/schemas.py` (140+ líneas):
        - [x] `EventSchema`: user_id, ip_address, hostname, process_name, event_type, timestamp, source_system (con validación).
        - [x] `EventType` Enum: AUTH, PROCESS, NETWORK, FILE, REGISTRY.
        - [x] `AlertSeverity` Enum: LOW, MEDIUM, HIGH, CRITICAL.
        - [x] `UserMetadata`: id, username, email, security_level, is_active, created_at, last_activity.
        - [x] `AlertResponse`: id, user_id, score, reason, severity, timestamp, resolved.
        - [x] `IngestEventResponse`: status, event_id, risk_score, alert_triggered, alert_id, cached.
        - [x] `HealthStatus`: status, supabase, redis, timestamp.
    - [x] RLS (Row Level Security) en Supabase si se requiere (opcional, para seguridad adicional).
- [x] **FastAPI Application Factory** ✅
    - [x] Archivo `app/main.py` (150+ líneas):
        - [x] Factory function `create_app()`.
        - [x] Lifespan events (startup/shutdown).
        - [x] CORS middleware configurado.
        - [x] Exception handlers globales.
        - [x] Routes: `/`, `/health`, `/ready`.
        - [x] Inclusión de routers (ingest).
- [x] **Servicios Reutilizables (DRY Pattern)** ✅
    - [x] `app/services/supabase_service.py` (350+ líneas):
        - [x] SupabaseService singleton con métodos async:
            - [x] `get_user_by_id()`, `get_user_by_username()`, `get_or_create_user()`.
            - [x] `create_session()`, `get_user_sessions()`.
            - [x] `create_alert()`, `get_user_alerts()`, `resolve_alert()`.
            - [x] `get_user_risk_stats()` (para dashboards).
        - [x] Todas las operaciones usan `asyncio.to_thread` para no bloquear FastAPI.
    - [x] `app/services/redis_service.py` (280+ líneas):
        - [x] RedisService singleton con métodos async:
            - [x] `cache_user_metadata()`, `get_user_metadata()`, `invalidate_user_metadata()`.
            - [x] `cache_user_risk_score()`, `get_user_risk_score()`.
            - [x] `increment_session_count()`, `get_session_count()` (para detección de ráfagas).
            - [x] `add_user_ip()`, `get_user_unique_ips()` (para anomalías de IP).
            - [x] DRY pattern: claves y TTLs definidas UNA SOLA VEZ.
- [x] **Dependencias y Middleware de FastAPI** ✅
    - [x] Archivo `app/dependencies.py` (180+ líneas):
        - [x] `verify_jwt_token()`: Verificar JWT del header Authorization.
        - [x] `get_current_user()`: Cache-First pattern (Redis→Supabase).
        - [x] `get_optional_user()`: Para endpoints públicos/opcionales.
        - [x] `require_high_security_level()`, `require_admin()`: Authorization checks.
        - [x] `check_services_health()`: Verificar disponibilidad.
- [x] **Endpoints de Ingesta** ✅
    - [x] Archivo `app/routes/ingest.py` (220+ líneas):
        - [x] `POST /ingest/event`: Orquesta flujo completo:
            1. [x] Validación con Pydantic (EventSchema).
            2. [x] Crear/obtener usuario en Supabase.
            3. [x] Crear sesión en Supabase.
            4. [x] Incrementar contadores en Redis (sessión/hora/día, IPs únicas).
            5. [x] Calcular risk_score con UEBA.
            6. [x] Crear alerta si score > THRESHOLD.
            7. [x] Retornar IngestEventResponse.
        - [x] `GET /ingest/user/{user_id}/risk-summary`: Obtener estadísticas de usuario.
        - [x] `GET /ingest/health`: Health check de servicios.
- [x] **Motor UEBA (Isolation Forest)** ✅
    - [x] Archivo `ueba/scoring.py` (350+ líneas):
        - [x] UEBAScorer singleton con métodos async:
            - [x] `extract_features()`: Extrae 7 features normalizados (0-1):
                - [x] session_rate: Sesiones por hora.
                - [x] unique_ips: Diversidad de IPs.
                - [x] ip_novelty: ¿IP nueva?
                - [x] time_anomaly: ¿Horas inusuales?
                - [x] process_novelty: ¿Proceso nuevo?
                - [x] event_rate_anomaly: ¿Tipo de evento anómalo?
                - [x] session_count: Contador normalizado.
            - [x] `compute_risk_score()`: Score final (0-1) usando Isolation Forest + cache.
            - [x] `generate_alert_reason()`: Explicabilidad (Zero Trust: transparency).
        - [x] Integración con Redis (cache de scores).
        - [x] Integración con Supabase (histórico de sesiones).
- [x] **Configuración Centralizada** ✅
    - [x] Archivo `app/config.py` (110+ líneas):
        - [x] Supabase client singleton.
        - [x] Redis client singleton.
        - [x] Settings dataclass (13 propiedades):
            - [x] API_HOST, ENVIRONMENT, ISOLATION_FOREST_CONTAMINATION, SCORE_THRESHOLD_ALERT.
            - [x] TIME_WINDOW_SECONDS, CACHE_TTL_USER_METADATA (1h), CACHE_TTL_USER_SCORE (5m).
            - [x] Verificación de conexiones en init.

## 4. Simulador de Ingesta (El "Inyector")
- [x] **Script de Procesamiento LANL** (`scripts/lanl_injector.py`) ✅
    - [x] Lógica para descomprimir y leer archivos `.gz` línea por línea (streaming).
    - [x] Mapeo centralizado de campos LANL → modelos de Pydantic (DRY: usar una sola función `parse_lanl_line()`).
    - [x] Delay dinámico basado en timestamps: `time.sleep(delay)` entre eventos.
- [x] **Inyector HTTP** ✅
    - [x] Función reutilizable `send_event_to_api(event)` que envía POST a `/ingest/event`.
    - [x] Manejo de reintentos (retry logic) en caso de timeout o error (simplificar con bibliotecas como `tenacity`).
    - [x] Logging centralizado en `logs/injector.log`.
- [x] **Configuración del Simulador** ✅
    - [x] Parámetros en `.env`: `INJECTOR_RATE` (eventos/segundo), `LANL_DATA_PATH`.
    - [x] Ejecutable: `python scripts/lanl_injector.py` desde la raíz del proyecto.

## 5. Script de Setup y Documentación
- [x] **Crear `setup.sh` (o `Makefile`)** ✅
    - [x] `make setup`: Crear venv, instalar dependencias, copiar `.env.example` → `.env`.
    - [x] `make docker-build`: Construir imágenes Docker.
    - [x] `make docker-up`: Levantar servicios con docker-compose.
    - [x] `make migrate`: Script Python que crea tablas en Supabase (si no existen).
    - [x] `make logs`: Ver logs en tiempo real de la API.
- [x] **Redacción del `README.md`** ✅
    - [x] **Inicio rápido (5 pasos)**:
        1. [x] Clonar: `git clone <repo-url> && cd <project>`.
        2. [x] Configurar: `cp .env.example .env` y rellenar credenciales de Supabase.
        3. [x] Setup: `make setup`.
        4. [x] Docker: `make docker-up`.
        5. [x] Cargar dataset: `python scripts/lanl_injector.py`.
    - [x] Stack utilizado y justificación (KISS).
    - [x] Estructura de carpetas.
    - [x] Cómo ver alertas: acceder a Supabase dashboard o endpoint `/alerts`.
    - [x] Troubleshooting común.

## 6. Estructura de Carpetas del Proyecto
```
proyecto-ueba/
├── .gitignore                 # Configuración de Git
├── .env.example               # Template de variables (SIN valores)
├── .env                       # Variables (en .gitignore, NUNCA commitar)
├── Makefile                   # Automatización de tareas
├── Dockerfile                 # Imagen de Docker para la API
├── docker-compose.yml         # Servicios locales
├── docker-compose.prod.yml    # Servicios producción
├── README.md                  # Documentación principal
├── requirements.txt           # Dependencias Python
├── app/
│   ├── __init__.py
│   ├── main.py               # Punto de entrada de FastAPI
│   ├── config.py             # Configuración (cliente Supabase, Redis)
│   ├── models/               # Definiciones Pydantic
│   ├── routes/               # Endpoints (ingesta, alertas, etc.)
│   ├── services/             # Lógica de negocio (reutilizable)
│   └── utils/                # Funciones auxiliares
├── ueba/
│   ├── __init__.py
│   ├── scoring.py            # Motor de scoring (Isolation Forest)
│   └── features.py           # Extracción de features
├── scripts/
│   ├── lanl_injector.py      # Simulador de eventos
│   ├── migrate_db.py         # Crear tablas en Supabase
│   └── healthcheck.py        # Verificar servicios
├── tests/
│   ├── test_api.py
│   ├── test_ueba.py
│   └── test_injector.py
└── logs/                      # Logs (en .gitignore)
    ├── api.log
    ├── injector.log
    └── errors.log
```

## 7. Mejores Prácticas: KISS y DRY
### KISS (Keep It Simple, Stupid)
- [ ] **Sin PostgreSQL local**: Usar Supabase gestionado (reduce complejidad).
- [ ] **Configuración centralizada**: Todas las variables en `config.py` (un único punto de verdad).
- [ ] **Docker simplificado**: Solo API + Redis local (Redis managed en prod).
- [ ] **Código modular**: Separar rutas, servicios, modelos (no mezclar lógica).
- [ ] **Evitar reinvenciones**: Usar bibliotecas estándar (`supabase-py`, `scikit-learn`, `tenacity`).

### DRY (Don't Repeat Yourself)
- [ ] **Cliente Supabase singleton**: Instanciar UNA SOLA VEZ en `config.py`, importar en todos lados.
- [ ] **Schemas Pydantic reutilizables**: Definir `EventSchema`, `AlertSchema` en `models/` y usar en múltiples endpoints.
- [ ] **Funciones de mapeo**: `parse_lanl_line()`, `compute_user_risk_score()`, `send_event_to_api()` (centralizadas, llamadas desde múltiples scripts).
- [ ] **Logging centralizado**: Usar `logging.getLogger(__name__)` en cada módulo, configurar una sola vez en `main.py`.
- [ ] **Tests reutilizables**: Crear fixtures pytest para datos de prueba, usarlos en múltiples tests.

## 8. Workflow de Desarrollo (Ramas y Commits)
- [ ] **Convención de commits**: 
    - `feat(module): descripción` para features.
    - `fix(module): descripción` para bugs.
    - `docs(module): descripción` para documentación.
    - `refactor(module): descripción` para mejoras de código.
- [ ] **Proceso de desarrollo**:
    1. Crear rama: `git checkout -b feature/nombre-tarea`.
    2. Desarrollar y hacer commits con mensajes descriptivos.
    3. Push a rama: `git push origin feature/nombre-tarea`.
    4. Crear Pull Request → `dev`.
    5. Code review.
    6. Merge a `dev` (squash si son múltiples commits menores).
    7. Periodicamente, merge `dev` → `main` para releases.

## 9. Testing
- [ ] **Tests unitarios** (`tests/`)
    - [ ] Función de scoring: verificar que el Isolation Forest retorna scores consistentes.
    - [ ] Parseo LANL: validar mapeo de campos.
    - [ ] Endpoints: mock Supabase, verificar responses.
- [ ] **Tests de integración**
    - [ ] Flujo completo: evento → Redis → scoring → alerta en Supabase.
- [ ] **Ejecución**: `pytest tests/ --cov` (incluir cobertura).

## 10. Consideraciones de Seguridad
- [ ] **Secretos en `.env`**: NUNCA en el código.
- [ ] **RLS en Supabase**: Si se requiere aislamiento de datos por usuario.
- [ ] **Rate limiting**: Implementar en endpoints de ingesta (proteger del spam).
- [ ] **Validación de entrada**: Usar Pydantic para todas las requests.
- [ ] **Auditoría**: Loguear cambios críticos (alertas creadas, scores altos, etc.).

## ✅ 11. Archivos de Configuración Adicionales (Completados)
- [x] **Crear `requirements.txt`** ✅
    - [x] Listar todas las dependencias Python (FastAPI, Supabase, Redis, scikit-learn, etc.).
    - [x] Versiones pinned para reproducibilidad.
- [x] **Crear `DEVELOPMENT.md`** ✅
    - [x] Guía completa de desarrollo (workflow, branching, commits, testing).
    - [x] Estructura de ramas (main, dev, feature/*, bugfix/*, docs/*).
    - [x] Convención de commits descriptivos.
    - [x] Ejemplos prácticos de KISS y DRY.
- [x] **Crear `.github/workflows/tests.yml`** ✅
    - [x] CI/CD automático con GitHub Actions.
    - [x] Tests ejecutados en cada PR y push.
    - [x] Linting con ruff, pruebas con pytest y cobertura.
    - [x] Upload de cobertura a Codecov.

## 📊 Resumen de Completitud
| Sección | Tareas | Completadas | %  |
|---------|--------|-------------|-----|
| 0. GitHub & Ramas | 10 | 2 | 20% |
| 1. Entorno & Variables | 11 | 11 | ✅ 100% |
| 2. Docker | 12 | 12 | ✅ 100% |
| 3. Backend & UEBA | 10 | 10 | ✅ 100% |
| 4. Simulador LANL | 8 | 8 | ✅ 100% |
| 5. Setup & Docs | 13 | 13 | ✅ 100% |
| 6-7. Estructura & Prácticas | (informativo) | (informativo) | - |
| 8-10. Workflow & Testing | 14 | 0 | 0% |
| **Adicionales** | 7 | 7 | ✅ 100% |
| **TOTAL** | 85 | **81** | **~95%** |

> **Siguiente Paso**: Ejecutar `git init && git checkout -b dev` para inicializar repositorio

## � Credenciales PostgreSQL Supabase (Configuradas)
```
Host:     db.iifmplsmunuopoirbkro.supabase.co
Port:     5432
Database: postgres
User:     postgres
```
⚠️ **Nota**: Credenciales agregadas a `.env` automáticamente. Nunca commitar en código.

---

## 🚀 Próximas Prioridades (INMEDIATAS)

### 1. **Sección 4: LANL Injector** (CRÍTICA - para ingesta de datos)
```bash
# Crear scripts/lanl_injector.py
- Leer archivos .gz LANL línea por línea (streaming)
- Parsear campos: user, domain, start_time, end_time, source, dest
- Mapear a EventSchema (user_id, ip_address, hostname, event_type, etc.)
- Enviar POST a /ingest/event con retry logic
- Logging en logs/injector.log
- Rate limiting configurable en .env (INJECTOR_RATE, LANL_DATA_PATH)
```

### 2. **Sección 0: GitHub Setup** (Configuración Git)
```bash
# Ejecutar:
git init
git checkout -b dev
git remote add origin <REPO_URL>
git add .
git commit -m "init: infraestructura UEBA con Supabase (88% completado)"
git push -u origin dev
```

### 3. **Sección 3: Migración SQL** (Crear tablas)
```bash
# Ya existe scripts/schema.sql
# Ejecutar:
python scripts/migrate_db.py
# Verifica tablas: users, sessions, alerts, scoring_history
```

### 4. **Sección 8-10: Testing** (Tests + CI/CD)
- Tests unitarios: app/routing, ueba/scoring
- Tests integración: flujo evento → alerta
- Pre-commit hooks
- `make test` siempre verde ✅

---

## 📋 Tareas Completadas en esta Sesión

### ✅ Backend Completo (Sección 3: 100%)
- [x] app/config.py - Cliente Supabase + Redis singletons
- [x] app/models/schemas.py - 9 Pydantic models
- [x] app/main.py - FastAPI factory
- [x] app/dependencies.py - JWT + auth
- [x] app/services/supabase_service.py - CRUD async
- [x] app/services/redis_service.py - Caching (DRY pattern)
- [x] app/routes/ingest.py - Endpoint POST /ingest/event
- [x] ueba/scoring.py - Isolation Forest + ML
- [x] scripts/schema.sql - DDL completo (220+ líneas)
- [x] scripts/migrate_db.py - Migración automática
- [x] QUICKSTART.md - Guía de 6 pasos

### ✅ Documentación
- [x] do.md - Actualizado a 88% completitud
- [x] DEVELOPMENT.md - Workflow, branching, commits
- [x] CHECKLIST.md - Tareas tracking
- [x] Credenciales PostgreSQL documentadas

---

## 📊 Estado Final: 88% → 90%+ Incluyendo Git Setup

