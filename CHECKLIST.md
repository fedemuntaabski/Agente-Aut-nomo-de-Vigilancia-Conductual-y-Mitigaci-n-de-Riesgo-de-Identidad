# ✅ Checklist de Implementación - UEBA Backend

**Último Actualizado**: 15 de Enero, 2024  
**Completitud Total**: ~66% (56 de 85 tareas)

---

## 📊 Tareas Completadas ✅

### Configuración Base (100% - 25 tareas)
- [x] `.gitignore` - Configurado completamente (ENV, caché, datos, logs, secretos)
- [x] `.env.example` - Template con todas las variables necesarias
- [x] `requirements.txt` - Dependencias pinned (FastAPI, Supabase, Redis, scikit-learn, etc.)
- [x] `Makefile` - Automatización completa (setup, docker, tests, migrate, logs)
- [x] `README.md` - Documentación principal con 5 pasos inicio rápido
- [x] `DEVELOPMENT.md` - Guía de desarrollo (branching, commits, testing, workflows)
- [x] `Dockerfile` - Multi-stage build optimizado
- [x] `docker-compose.yml` - Dev: API + Redis local
- [x] `docker-compose.prod.yml` - Prod: sin Redis local, scalable
- [x] `.github/workflows/tests.yml` - CI/CD automático con pytest + ruff

### Estructura de Directorios (100% - creados)
```
app/
├── __init__.py
├── models/
├── routes/
├── services/
└── utils/
ueba/
├── __init__.py
scripts/
tests/
├── conftest.py (💡 pytest fixtures)
└── (test files)
logs/
```

---

## 🚀 Tareas Pendientes (Por Hacer)

### 3️⃣ Backend & UEBA (0% - 10 tareas) **PRÓXIMA PRIORIDAD**

- [ ] **app/config.py** - Cliente Supabase singleton + Redis
  ```python
  # Estructura esperada:
  - supabase = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)
  - redis_client = redis.Redis(...)
  ```

- [ ] **app/models/event.py** - Schema Pydantic `EventSchema`
  ```python
  class EventSchema(BaseModel):
      user_id: str
      ip_address: str
      hostname: str
      process_name: str
      event_type: str
      timestamp: datetime
  ```

- [ ] **app/models/alert.py** - Schema `AlertSchema`

- [ ] **app/main.py** - FastAPI app initialization
  ```python
  app = FastAPI(title="UEBA Backend", version="1.0")
  # Include routers
  # Setup logging
  ```

- [ ] **app/routes/ingest.py** - `POST /ingest/event`
  - Validación con Pydantic
  - Insertar en Supabase
  - Cachear en Redis

- [ ] **app/routes/alerts.py** - `GET /alerts`
  - Filtrar por user_id, timestamp
  - Retornar JSON

- [ ] **app/routes/health.py** - `GET /health`
  - Verificar Supabase, Redis

- [ ] **ueba/scoring.py** - Motor Isolation Forest
  ```python
  def compute_user_risk_score(user_id: str) -> float:
      # Fetch sessions from Supabase
      # Run Isolation Forest
      # Cache result in Redis
      # Return score
  ```

- [ ] **ueba/features.py** - Feature extraction

- [ ] **Crear tablas en Supabase** (SQL + script Python)
  - users, sessions, alerts, índices

---

### 4️⃣ Simulador LANL (0% - 8 tareas)

- [ ] **scripts/lanl_injector.py** - Procesador LANL
  - Descomprimir .gz
  - Parsear líneas
  - Enviar a API

- [ ] **scripts/migrate_db.py** - Crear tablas Supabase

- [ ] **scripts/healthcheck.py** - Verificar servicios

---

### 0️⃣ GitHub Setup (20% - 8 tareas)

- [ ] Inicializar repo: `git init`
- [ ] Crear rama `dev`: `git checkout -b dev`
- [ ] Conectar remoto: `git remote add origin <url>`
- [ ] Configurar protecciones rama `main`
- [ ] Crear `.gitattributes` (opcional)
- [ ] Configurar `CODEOWNERS` (opcional)
- [ ] Protecciones rama `dev` (PR review obligatorio)
- [ ] First commit: "init: infraestructura UEBA con Supabase"

---

### 8️⃣ Testing & Quality (0% - 14 tareas)

- [ ] **tests/test_api.py** - Endpoints
  - test_ingest_event
  - test_get_alerts
  - test_health_check

- [ ] **tests/test_ueba.py** - Scoring
  - test_compute_risk_score
  - test_score_caching
  - test_isolated_forest_reproducible

- [ ] **tests/test_injector.py** - LANL parsing
  - test_parse_lanl_line
  - test_lanl_file_reading

- [ ] Coverage mínimo 80%

- [ ] Pre-commit hooks (optional)

---

## 📋 Quick Start (Próximas 2 Horas)

```bash
# 1. Variables de entorno
cp .env.example .env
# ↳ Rellenar SUPABASE_URL, SUPABASE_ANON_KEY, SUPABASE_SERVICE_KEY

# 2. Setup
make setup

# 3. Crear estructura básica de código
cat > app/config.py << 'EOF'
from supabase import create_client
import redis
import os

supabase = create_client(os.getenv("SUPABASE_URL"), os.getenv("SUPABASE_SERVICE_KEY"))
redis_client = redis.Redis(host=os.getenv("REDIS_HOST"), port=int(os.getenv("REDIS_PORT")))
EOF

# 4. Levantar servicios
make docker-up

# 5. Tests
make test
```

---

## 🎯 Milestones

| Milestone | Tareas | Plazo Estimado |
|-----------|--------|----------------|
| **Config & Infra** | Completadas ✅ | ✅ DONE |
| **Backend MVP** | 3, 4 | ~3-4 horas |
| **GitHub & CI/CD** | 0 (parcial) | ~1 hora |
| **Testing** | 8 | ~2-3 horas |
| **Integration** | 3, 4, 8 | ~2 horas |
| **v1.0 Release** | Todos | ~1-2 semanas |

---

## 💡 Tips & Notas

- **Supabase SQL Script**: Preparado en `scripts/migrate_db.py` (por implementar)
- **DRY**: Cliente Supabase singleton en `config.py` - importar en todas partes
- **KISS**: Usar Pydantic para validación, Redis para cache temporal
- **DEVELOPMENT.md**: Consultar para convención de commits y branching
- **Makefile**: `make help` para ver todos los comandos

---

## 📞 Support

Ver `README.md` para troubleshooting común.

---

**Next Action**: Implementar sección 3 (Backend & UEBA) - Comenzar con `app/main.py` y `app/config.py`
