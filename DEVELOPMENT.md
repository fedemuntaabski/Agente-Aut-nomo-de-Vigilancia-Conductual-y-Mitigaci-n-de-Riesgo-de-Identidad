# Guía de Desarrollo - UEBA Backend

Este documento describe el workflow de desarrollo, estrategia de ramas y mejores prácticas del proyecto.

---

## 📚 Estructura de Ramas

```
main (stable releases)
 ↑
 └── dev (base de desarrollo)
      ↑
      ├── feature/auth-system
      ├── feature/dashboard
      ├── bugfix/redis-timeout
      └── docs/update-readme
```

### Ramas Principales

- **`main`**: Releases estables
  - Solo merges desde `dev`
  - Requiere tag de versión
  - CI/CD deploy automático
  
- **`dev`**: Base de desarrollo
  - Siempre en estado funcional
  - Merge desde PRs con review
  - CI/CD ejecuta tests obligatoriamente

### Ramas Feature

- `feature/*`: Nuevas funcionalidades
- `bugfix/*`: Correcciones de bugs
- `docs/*`: Actualizaciones de documentación
- `refactor/*`: Mejoras sin cambio de funcionalidad

---

## 🔄 Workflow: Crear Nueva Feature

### 1. Actualizar `dev`
```bash
git checkout dev
git pull origin dev
```

### 2. Crear Rama Feature
```bash
git checkout -b feature/nombre-descriptivo

# Ejemplo:
git checkout -b feature/add-alerting-system
```

### 3. Desarrollar
```bash
# Hacer cambios, commits regulares
git add .
git commit -m "feat(alerts): iniciar sistema de alertas"

# Más commits...
git commit -m "feat(alerts): integrar Supabase alerts"
git commit -m "test(alerts): agregar tests unitarios"
```

### 4. Tests Locales
```bash
# Ejecutar tests
make test

# Verificar linting
make lint

# Formatear código
make format
```

### 5. Push y Pull Request
```bash
git push origin feature/nombre-descriptivo
```

Luego en GitHub:
1. Abrir PR hacia `dev`
2. Descripción: qué cambios, por qué, cómo testear
3. Linkear cualquier issue relacionado
4. Esperar review

### 6. Code Review & Merge
- Mínimo 1 aprovación
- Todos los tests en verde ✅
- Merge automático o manual según política

---

## 💬 Convención de Commits

```
<type>(<scope>): <subject>

<body>

<footer>
```

### Types
- `feat`: Nueva funcionalidad
- `fix`: Corrección de bug
- `docs`: Cambios en documentación
- `style`: Cambios de formato (no lógica)
- `refactor`: Refactorización de código
- `test`: Agregar/actualizar tests
- `chore`: Cambios en build, deps, etc.

### Scopes
- `api`: Cambios en FastAPI
- `db`: Cambios en Supabase
- `cache`: Redis
- `auth`: Sistema de autenticación
- `alerts`: Alertas
- `scoring`: Motor de scoring UEBA

### Ejemplos
```bash
# Feature
git commit -m "feat(scoring): agregar cálculo de anomalía en tiempo real"

# Bug fix
git commit -m "fix(api): corregir timeout en endpoint /alerts"

# Documentación
git commit -m "docs(readme): actualizar instrucciones de setup"

# Refactoring
git commit -m "refactor(config): consolidar inicialización de Supabase"
```

---

## KISS & DRY: Patrones Recurrentes

### Singleton para Cliente Supabase
```python
# ❌ MAL: Instanciar en múltiples lugares
def route1():
    client = create_client(url, key)
    ...

def route2():
    client = create_client(url, key)  # Repetido
    ...

# ✅ BIEN: Singleton en config.py
# config.py
supabase = create_client(url, key)

# routes.py
from app.config import supabase
def route1():
    ...
```

### Schemas Pydantic Reutilizables
```python
# ❌ MAL: Definir schema en cada ruta
@router.post("/ingest")
def ingest(data: dict):
    ...

@router.put("/update")
def update(data: dict):
    ...

# ✅ BIEN: Schema centralizado
# models/event.py
class EventSchema(BaseModel):
    user_id: str
    ip_address: str
    ...

# routes.py
@router.post("/ingest")
def ingest(data: EventSchema):
    ...

@router.put("/update")
def update(data: EventSchema):
    ...
```

### Funciones Centralizadas
```python
# ✅ BIEN: Lógica centralizada, reutilizable
# services/scoring.py
def compute_user_risk_score(user_id: str) -> float:
    """Calcula score de riesgo para un usuario."""
    sessions = supabase.table("sessions").select("*").eq("user_id", user_id).execute()
    # ... lógica Isolation Forest
    return score

# routes/ingest.py
@router.post("/ingest/event")
def ingest(event: EventSchema):
    score = compute_user_risk_score(event.user_id)
    if score > THRESHOLD:
        create_alert(event.user_id, score)
    return {"score": score}

# routes/dashboard.py
@router.get("/user/{user_id}/risk")
def get_user_risk(user_id: str):
    score = compute_user_risk_score(user_id)
    return {"risk_score": score}
```

---

## 🧪 Testing

### Requisitos Mínimos
- **Cobertura**: 80%+ en cambios nuevos
- **Unit tests**: Para lógica de negocio
- **Integration tests**: Para endpoints
- **Mocks**: Supabase, Redis (no usar reales en CI)

### Ejecutar Tests
```bash
# Todos
pytest tests/ -v

# Con cobertura
pytest tests/ --cov=app --cov=ueba

# Archivo específico
pytest tests/test_api.py -v

# Test específico
pytest tests/test_api.py::test_ingest_event -v
```

### Estructura de Tests
```python
# ✅ BIEN: Descriptivo y modular
def test_ingest_event_creates_session():
    """Verifica que ingest cree sesión en BD."""
    event = EventSchema(user_id="user1", ...)
    response = client.post("/ingest/event", json=event.dict())
    assert response.status_code == 200

def test_score_above_threshold_creates_alert():
    """Verifica que score alto dispare alerta."""
    # Setup: mock Isolation Forest para retornar score alto
    # Action: ingestar evento
    # Assert: alerta creada en BD
    ...
```

---

## 📊 Calidad de Código

### Linting & Formatting
```bash
# Verificar (no modifica)
make lint

# Formatear automático
make format

# Limpieza de temporales
make clean
```

Configuración: USA **Ruff** para velocidad

### Pre-commit Hook (Opcional)
```bash
# Instalar
pip install pre-commit
pre-commit install

# Ejecuta automáticamente antes de commit
```

---

## 🚢 Preparar Release

### Versioning: Semantic Versioning
- `MAJOR.MINOR.PATCH` (e.g., 1.2.3)
- MAJOR: Cambios incompatibles
- MINOR: Nuevas funcionalidades (compatible)
- PATCH: Bug fixes

### Proceso Release
```bash
# 1. Mergear todas las features a dev
# 2. En dev, crear tag
git tag -a v1.0.0 -m "Release 1.0.0"
git push origin v1.0.0

# 3. CI/CD detecta tag y crea release
# 4. Mergear dev → main
git checkout main
git merge dev
git push origin main
```

---

## 🐛 Troubleshooting

### PR Conflicts
```bash
# Actualizar branch con main/dev
git fetch origin
git rebase origin/dev

# Resolver conflictos en editor
# Continuar rebase
git rebase --continue
git push --force-with-lease origin feature/branch
```

### Revertir Commit
```bash
# Crear nuevo commit que revierte cambios
git revert <commit-hash>

# O, reescribir historia (solo local)
git reset --soft HEAD~1
```

### Actualizar Branch Caducado
```bash
git checkout dev
git pull origin dev
git checkout feature/branch
git rebase dev
```

---

## 📄 Documentación

### Docstrings (Python)
```python
# ✅ Usar docstrings descriptivos
def compute_user_risk_score(user_id: str) -> float:
    """
    Calcula el score de riesgo de un usuario basado en anomalías.
    
    Args:
        user_id: ID del usuario a evaluar
        
    Returns:
        float: Score entre 0 (sin riesgo) y 1 (máximo riesgo)
        
    Raises:
        ValueError: Si user_id no existe
    """
    ...
```

### README Actualizado
- Documentar nuevos endpoints
- Actualizar dependencias si cambian
- Notar cambios de configuración

---

## 🎯 Checklist Pre-Merge

- [ ] Código escrito y testeado localmente
- [ ] `make test` pasa ✅
- [ ] `make lint` sin errores ✅
- [ ] `make format` ejecutado ✅
- [ ] Commits con mensajes descriptivos
- [ ] PR descripción clara y links a issues
- [ ] Documentación actualizada si aplica
- [ ] Code review aprobado 👍

---

**Última Actualización**: 2024-01-15
