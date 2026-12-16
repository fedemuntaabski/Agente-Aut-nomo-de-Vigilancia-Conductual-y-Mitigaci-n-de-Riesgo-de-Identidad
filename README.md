# UMBRAL: Agente Autónomo de Vigilancia Conductual y Mitigación de Riesgo de Identidad

UMBRAL es un sistema de analítica del comportamiento de usuarios y entidades (UEBA) que calcula en tiempo real un puntaje de riesgo para cada identidad a partir de su actividad y, cuando el riesgo lo justifica, aplica mitigaciones automáticas en el equipo donde esa identidad trabaja.

El sistema apunta al uso indebido de credenciales válidas, como una sesión robada o un usuario interno que se aparta de su forma habitual de trabajar. Son amenazas que los controles basados en firmas no ven, porque cada acción, por separado, está permitida. UMBRAL aprende la línea base de cada usuario y mide cuánto se aparta de ella su comportamiento actual.

Proyecto Final Integrador.

**Autores:** Federico Muntaabski y Santiago Mociulsky.

## Arquitectura

El diseño sigue el modelo Zero Trust de NIST SP 800-207 y separa el punto que aplica las políticas (PEP) del punto que las decide (PDP):

```
  Equipo del usuario (Windows)          Servidor
 +-----------------------------+       +-------------------------------------+
 |  Agente (PEP)               | HTTPS |  API de scoring (PDP)               |
 |  - captura de actividad     |------>|  - modelos y reglas de riesgo       |
 |  - ejecución de mitigación  |<------|  - estado por usuario (Redis)       |
 +-----------------------------+ acción|  - historial y auditoría (Postgres) |
                                       +-------------------------------------+
                                          |              |              |
                                     Dashboard      Keycloak (IAM)   Correo al
                                     (React)                         administrador
```

1. **Captura.** El agente observa en el equipo la actividad sobre archivos, procesos, conexiones de red salientes y la sesión del usuario, la traduce a eventos y la envía a la API.
2. **Decisión.** La API combina un modelo de detección de anomalías (Isolation Forest sobre el agregado diario de cada usuario) con reglas de negocio: ubicación nueva, línea base propia y exposición de contenido hacia destinos externos. El puntaje resultante decae con el tiempo y se traduce en un nivel (`bajo`, `medio`, `alto` o `critico`) y en la acción asociada.
3. **Mitigación.** El agente ejecuta la acción que devuelve la API: alertar, terminar los procesos involucrados o denegar el acceso a una carpeta protegida. El nivel de riesgo se informa al proveedor de identidad, que puede cerrar la sesión, y el administrador recibe una notificación por correo.
4. **Supervisión.** El dashboard muestra el estado de cada usuario, su historial y la explicación de cada nivel, y permite configurar umbrales, acciones y notificaciones.

El agente nunca decide el riesgo y solo actúa dentro de un directorio acotado. La API es la única que escribe el estado y el historial.

## Características principales

- Puntaje de riesgo continuo por usuario, con decaimiento temporal y umbrales configurables en tiempo de ejecución.
- Modelos entrenados con datos reales de actividad (CLUE-LDS).
- Explicabilidad: cada nivel se acompaña de las variables que más influyeron en él.
- Mitigación local reversible, acotada a un directorio protegido.
- Integración bidireccional con Keycloak: rol y departamento del usuario hacia el modelo y nivel de riesgo hacia el IAM.
- Historial de eventos con cadena de hashes para detectar alteraciones.
- Reentrenamiento programado, con validación previa a la promoción del modelo y detección de deriva.
- Agente resiliente: buffer local de eventos, circuit breaker y credencial individual por equipo.

## Tecnologías

| Capa | Tecnologías |
|---|---|
| Agente | Python 3.11 (Windows), psutil |
| API | Python 3.11, FastAPI, scikit-learn, pandas |
| Estado e historial | Redis, PostgreSQL |
| Dashboard | React 19, TypeScript, Vite, TanStack Query, zod, Tailwind CSS |
| Identidad | Keycloak |
| Infraestructura | AWS EC2, Terraform, Docker |
| Integración continua | GitHub Actions |

## Estructura del repositorio

| Carpeta | Contenido |
|---|---|
| `agent/` | Agente para Windows (PEP): captura de eventos, envío a la API y ejecución de acciones |
| `api/` | API de scoring (PDP): modelos, reglas, estado en Redis e historial en Postgres |
| `frontend/` | Dashboard de monitoreo y configuración |
| `scripts/` | Pipeline de entrenamiento (notebooks `Fase1` a `Fase6`), auditorías, benchmark, regresión y evaluación |
| `models/` | Configuración del puntaje híbrido y calibración |
| `iam_keycloak/` | Instalación y configuración de Keycloak |
| `infra/` | Terraform y scripts de despliegue en AWS |
| `docker_config/` | Imágenes de la API y del reentrenamiento |
| `demo/` | Scripts y guion de la demostración |
| `reports/` | Resultados de las evaluaciones |
| `docs/` | Documentación técnica ([índice](docs/README.md)) |

## Requisitos

- Python 3.11 y Node.js 20 o superior.
- Redis y PostgreSQL. Para pruebas locales, `SCORING_FAKE_REDIS=1` reemplaza Redis por una implementación en memoria.
- Windows para el agente.
- Los artefactos de los modelos entrenados, que no se versionan y se entregan por separado (`entrega_dataset.zip`, se descomprime en la raíz del repositorio).

## Puesta en marcha

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r api/requirements.txt -r agent/requirements.txt -r requirements-dev.txt
copy .env.example .env    # completar ADMIN_PASSWORD, OPERADOR_PASSWORD, REDIS_URL, etc.

# API (desde api/)
cd api; ..\.venv\Scripts\python -m uvicorn app.scoring.main:app --port 8001

# Dashboard
cd frontend; npm install; npm run dev

# Agente (desde la raíz; la credencial del agente se explica en agent/README.md)
.\.venv\Scripts\python -m agent.main --uid demo-pfi --country AR
```

El despliegue en AWS se describe en [infra/README.md](infra/README.md).

## Pruebas

```powershell
.\.venv\Scripts\python -m pytest api/tests
.\.venv\Scripts\python -m pytest agent/tests
cd frontend; npm run lint; npm test
```

La integración continua ejecuta el lint, las pruebas y la compilación del frontend, las pruebas de la API en Linux, las del agente en Windows y la validación de Terraform. Detalle en [docs/contexto/testing.md](docs/contexto/testing.md).

## Datos

Los modelos se entrenaron con CLUE-LDS (Landauer et al., 2022, licencia CC BY 4.0). Las fuentes, licencias y forma de obtener cada dataset están en [DATASETS.md](DATASETS.md). Los datos, los archivos `.env` y las credenciales no se versionan.

## Documentación

- [docs/README.md](docs/README.md): índice general.
- [docs/contexto/decisiones.md](docs/contexto/decisiones.md): arquitectura, flujo de un evento y decisiones de diseño.
- [docs/contexto/estado_modelos.md](docs/contexto/estado_modelos.md): modelos vigentes y métricas.
- [docs/contexto/limitaciones.md](docs/contexto/limitaciones.md): limitaciones conocidas.
- [docs/diagramas/](docs/diagramas/): diagramas UML.
