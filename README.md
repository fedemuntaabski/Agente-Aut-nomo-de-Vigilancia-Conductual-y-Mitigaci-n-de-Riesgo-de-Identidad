# Agente Autónomo de Vigilancia Conductual - Backend UEBA

**Estado del Proyecto:** Pre-Alpha | **Rama Activa:** `dev`

Sistema de detección de anomalías comportamentales usando Isolation Forest, FastAPI, Redis y Supabase.

---

## 🚀 Inicio Rápido (5 Pasos)

### 1. Clonar el Repositorio
```bash
git clone <repo-url>
cd proyecto-ueba
```

### 2. Configurar Variables de Entorno
```bash
# Copiar template
cp .env.example .env

# Editar .env y rellenar:
# - SUPABASE_URL
# - SUPABASE_ANON_KEY
# - SUPABASE_SERVICE_KEY
```

**Obtener credenciales de Supabase:**
1. Crear cuenta en [supabase.com](https://supabase.com)
2. Crear nuevo proyecto
3. Copiar URL y claves desde Settings → API

### 3. Setup del Entorno
```bash
# En Windows (PowerShell/CMD)
make setup

# O manualmente:
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
```

### 4. Levantar Servicios
```bash
# Docker + Redis
make docker-up

# Verificar que todo está corriendo:
# - API: http://localhost:8000
# - API Docs: http://localhost:8000/docs
```

### 5. Cargar Dataset LANL
```bash
# Inyectar eventos desde LANL
python scripts/lanl_injector.py

# En otra terminal, ver logs:
docker-compose logs -f api
```

---

## 📋 Stack Tecnológico

| Componente | Tecnología | Justificación |
|-----------|-----------|--------------|
| **API** | FastAPI | Rápida, async-ready, documentación automática |
| **DB** | Supabase (PostgreSQL managed) | KISS: sin mantenimiento local, RLS incluido |
| **Cache** | Redis | Contadores temporales, sesiones en tiempo real |
| **ML** | Scikit-learn (Isolation Forest) | Simple, eficiente, no requiere GPU |
| **Deploy** | Docker | Reproducibilidad, dev ≈ prod |

### Mejores Prácticas Implementadas
- **KISS (Keep It Simple, Stupid)**: Sin PostgreSQL local, sin complejidades innecesarias
- **DRY (Don't Repeat Yourself)**: Cliente Supabase singleton, schemas Pydantic reutilizables
- **Logs centralizados**: `logging.getLogger(__name__)` en cada módulo
- **Configuración centralizada**: Un único `.env` y `config.py`

---

## 📁 Estructura del Proyecto

```
proyecto-ueba/
├── .gitignore                 # Control de versiones
├── .env.example               # Template de variables (SIN valores)
├── Makefile                   # Automatización
├── Dockerfile                 # Build para la API
├── docker-compose.yml         # Orquestación local (API + Redis)
├── docker-compose.prod.yml    # Producción (sin Redis local)
├── requirements.txt           # Dependencias Python
├── README.md                  # Este archivo
│
├── app/
│   ├── __init__.py
│   ├── main.py               # Punto de entrada FastAPI
│   ├── config.py             # Cliente Supabase (singleton), Redis
│   ├── models/               # Schemas Pydantic (reutilizables)
│   ├── routes/               # Endpoints
│   │   ├── ingest.py        # POST /ingest/event
│   │   ├── alerts.py        # GET /alerts
│   │   └── health.py        # GET /health
│   ├── services/             # Lógica de negocio
│   │   └── supabase_service.py
│   └── utils/                # Funciones auxiliares
│
├── ueba/
│   ├── __init__.py
│   ├── scoring.py            # compute_user_risk_score(user_id)
│   └── features.py           # Feature engineering
│
├── scripts/
│   ├── lanl_injector.py      # Simulador eventos LANL
│   ├── migrate_db.py         # Crear tablas Supabase
│   └── healthcheck.py        # Verificar servicios
│
├── tests/
│   ├── test_api.py
│   ├── test_ueba.py
│   └── test_injector.py
│
└── logs/                      # Generado en runtime (.gitignore)
```

---

## 🔌 Endpoints Principales

### Ingesta de Eventos
```http
POST /ingest/event
Content-Type: application/json

{
  "user_id": "user123",
  "ip_address": "192.168.1.1",
  "hostname": "WORKSTATION-01",
  "process_name": "powershell.exe",
  "event_type": "auth",
  "timestamp": "2024-01-15T10:30:00Z"
}
```

**Respuesta:**
```json
{
  "status": "processed",
  "score": 0.45,
  "alert_triggered": false
}
```

### Ver Alertas
```http
GET /alerts?user_id=user123&since=2024-01-15
```

**Respuesta:**
```json
{
  "alerts": [
    {
      "id": 1,
      "user_id": "user123",
      "severity": "high",
      "reason": "Anomalía de comportamiento detectada",
      "timestamp": "2024-01-15T10:35:00Z",
      "resolved": false
    }
  ]
}
```

### Salud del Sistema
```http
GET /health
```

---

## 🔐 Variables de Entorno

Ver [.env.example](.env.example) para lista completa. Principales:

| Variable | Descripción |
|----------|-------------|
| `SUPABASE_URL` | URL del proyecto Supabase |
| `SUPABASE_ANON_KEY` | Clave anónima (cliente) |
| `SUPABASE_SERVICE_KEY` | Clave de servicio (servidor, admin) |
| `REDIS_HOST` | Host de Redis (localhost en dev) |
| `ISOLATION_FOREST_CONTAMINATION` | % anómalas esperadas (0.05 = 5%) |
| `SCORE_THRESHOLD_ALERT` | Umbral para disparar alertas (0.75 = 75%) |

**⚠️ IMPORTANTE:**
- `.env` está en `.gitignore` → NUNCA commitar
- Usar `.env.example` como referencia
- En CI/CD, inyectar variables directamente

---

## 📊 Base de Datos (Supabase)

### Tablas Necesarias

**users**
```sql
CREATE TABLE users (
  id BIGSERIAL PRIMARY KEY,
  username TEXT UNIQUE NOT NULL,
  email TEXT,
  created_at TIMESTAMP DEFAULT NOW()
);
```

**sessions**
```sql
CREATE TABLE sessions (
  id BIGSERIAL PRIMARY KEY,
  user_id BIGINT REFERENCES users(id),
  ip_address INET,
  hostname TEXT,
  start_time TIMESTAMP NOT NULL,
  end_time TIMESTAMP,
  created_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_sessions_user_id ON sessions(user_id);
```

**alerts**
```sql
CREATE TABLE alerts (
  id BIGSERIAL PRIMARY KEY,
  user_id BIGINT REFERENCES users(id),
  severity TEXT,
  reason TEXT,
  timestamp TIMESTAMP NOT NULL,
  resolved BOOLEAN DEFAULT FALSE,
  created_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_alerts_user_id ON alerts(user_id);
```

Ejecutar con:
```bash
make migrate
```

---

## 🧪 Testing

### Ejecutar Tests
```bash
make test
```

### Cobertura
```bash
pytest tests/ --cov=app --cov=ueba
```

### Tests Incluidos
- **test_api.py**: Endpoints (mock Supabase)
- **test_ueba.py**: Scoring y features
- **test_injector.py**: Parseo de LANL

---

## 🛠️ Desarrollo

### Crear Nueva Feature
```bash
# Crear rama desde dev
git checkout -b feature/nombre-feature

# Hacer cambios...
# Ejecutar tests
make test

# Commit con mensaje descriptivo
git commit -m "feat(module): descripción concisa"

# Push y crear PR → dev
git push origin feature/nombre-feature
```

### Commits Convención
- `feat(module): ...` → Nueva feature
- `fix(module): ...` → Bug fix
- `docs(module): ...` → Documentación
- `refactor(module): ...` → Mejora de código
- `test(module): ...` → Tests

### Code Quality
```bash
make lint      # Verificar (ruff)
make format    # Formatear (ruff format)
make clean     # Limpiar temporales
```

---

## 📦 Dependencias Principales

```
fastapi==0.104.1
uvicorn[standard]==0.24.0
supabase==2.0.0
redis==5.0.0
scikit-learn==1.3.2
pandas==2.0.3
pydantic==2.4.2
python-dotenv==1.0.0
```

Ver [requirements.txt](requirements.txt) para versiones exactas.

---

## 🚢 Deployment

### Docker Local (Dev)
```bash
make docker-up      # API + Redis local
make docker-down    # Detener
make docker-logs    # Ver logs
```

### Producción (Indicaciones)
1. Usar `docker-compose.prod.yml` (sin Redis local)
2. Inyectar secretos desde variables de entorno
3. Usar Redis managed (Upstash, AWS ElastiCache)
4. Habilitar RLS en Supabase
5. Configurar rate limiting

---

## 🐛 Troubleshooting

### "Cannot connect to Supabase"
- Verificar credenciales en `.env`
- Comprobar que el proyecto está activo en [supabase.com](https://supabase.com)
- Revisar logs: `docker-compose logs api`

### "Redis connection refused"
```bash
# Verificar que Redis está corriendo
docker-compose ps

# Reiniciar servicios
make docker-down && make docker-up
```

### "Database table doesn't exist"
```bash
make migrate
```

### "Pytest fails: 'No module named supabase_py'"
```bash
pip install -r requirements.txt
# O dentro del venv:
make setup
```

---

## 📝 Notas de Desarrollo

- **Rama principal**: `main` (releases estables)
- **Rama de desarrollo**: `dev` (merged desde features)
- **Policy**: PR review antes de merge a `dev`
- **Testing**: Mínimo 80% cobertura antes de release

---

## 🎯 Próximos Pasos

- [ ] Dashboard web (React/Svelte)
- [ ] Webhooks para notificaciones
- [ ] Mejoras de ML (Autoencoder, Clustering)
- [ ] Kafka para ingesta de alto volumen
- [ ] Métricas de Prometheus

---

## 📞 Contacto & Support

Para problemas, sugerencias o contribuciones, abrir un issue en GitHub.

---

**Last Updated**: 2024-01-15 | **License**: MIT
