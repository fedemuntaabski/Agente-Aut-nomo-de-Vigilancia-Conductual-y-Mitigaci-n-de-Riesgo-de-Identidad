# Agente Autónomo de Vigilancia Conductual y Mitigación de Riesgo de Identidad

Proyecto Final Integrador. Sistema UEBA que calcula en tiempo real el riesgo de cada
usuario a partir de su comportamiento y aplica mitigaciones en el equipo donde trabaja.

## Componentes

| Carpeta | Contenido |
|---|---|
| `api/` | API de scoring en FastAPI (PDP): modelos, estado por usuario en Redis e historial en Postgres |
| `agent/` | Agente para Windows (PEP): envía eventos a la API y ejecuta la acción que le devuelve |
| `frontend/` | Dashboard en React + Vite |
| `scripts/` | Entrenamiento (notebooks `Fase1`–`Fase6`), regresión, benchmark y demo |
| `iam_keycloak/` | Keycloak que provee rol y departamento de cada usuario |
| `infra/` | Terraform y despliegue en AWS |
| `docs/` | Documentación técnica ([índice](docs/README.md)) |

## Requisitos

Python 3.11, Node.js 20, Redis (o `SCORING_FAKE_REDIS=1` para pruebas locales) y Windows
para el agente. La API necesita los artefactos de modelo, que no se versionan y se
entregan aparte (`entrega_dataset.zip`, se descomprime en la raíz).

## Puesta en marcha

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r api/requirements.txt -r agent/requirements.txt -r requirements-dev.txt
copy .env.example .env    # completar ADMIN_PASSWORD, OPERADOR_PASSWORD, REDIS_URL, etc.

# API (desde api/)
cd api; ..\.venv\Scripts\python -m uvicorn app.scoring.main:app --port 8001

# Dashboard
cd frontend; npm install; npm run dev

# Agente (desde la raíz; ver agent/README.md para la key del agente)
.\.venv\Scripts\python -m agent.main --uid demo-pfi --country AR
```

## Tests

```powershell
.\.venv\Scripts\python -m pytest api/tests
.\.venv\Scripts\python -m pytest agent/tests
cd frontend; npm test
```

## Datos

Se usa CLUE-LDS (licencia CC BY 4.0); cómo obtenerlo en [DATASETS.md](DATASETS.md).
Los archivos `.env` y las keys no se versionan.
