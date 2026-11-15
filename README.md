# Cloud-Native UEBA Security System

Sistema UEBA monorepo para scoreo de riesgo en tiempo real, visualización operativa y aplicación local de mitigaciones en el endpoint. El flujo activo del proyecto combina un motor de scoring FastAPI, un agente PEP en la máquina host, un frontend Vite/React y un conjunto de scripts para demo, replay y validación.

## Objetivo

Calcular un score híbrido de riesgo por usuario a partir de eventos de comportamiento, mantener estado operacional por usuario en Redis, persistir historial diario agregado en Postgres/Supabase cuando corresponde y exponer un dashboard para observar usuarios, historial, umbrales y salud del sistema.

## Estado actual

El estado activo del repositorio es el siguiente:

- La API es [api/app/scoring/main.py](api/app/scoring/main.py).
- El frontend vigente está en [frontend/src/App.tsx](frontend/src/App.tsx) y navega entre usuarios, detalle de usuario, historial, umbrales y salud.
- El agente PEP corre en el host desde [agent/main.py](agent/main.py) y aplica mitigación local según el `nivel_sugerido` devuelto por la API.
- El entrenamiento offline es el pipeline de notebooks `Fase1`–`Fase6` en `scripts/`; la inferencia en tiempo real vive en `api/app/scoring/`.

## Arquitectura

El repositorio está organizado como un monorepo con estos subsistemas activos:

- `api/`: FastAPI del motor de scoring en tiempo real. Carga artefactos, calcula score híbrido, expone endpoints de usuarios, configuración, historial y salud.
- `agent/`: agente local tipo PEP. Recolecta señales de sistema, las envía a la API y ejecuta acciones locales de contención.
- `frontend/`: dashboard en React + TypeScript + Vite, con React Router, React Query, Recharts y Tailwind CSS 4.
- `scripts/`: replayer, demo, regresión y utilidades de extracción/exportación.
- `docs/`: documentación de arquitectura y de XAI/reentrenamiento.
- `docker_config/`: Dockerfiles y `docker-compose.yml` para API, Redis y frontend.
- `data/`: artefactos y datasets del proyecto, incluyendo CSV/PKL/NPY y resultados procesados.
- `models/`: configuración fija de negocio del score híbrido (`config_score_hibrido.json`) y referencias de percentil de entrenamiento; los binarios entrenados (IsolationForest, LSTM) viven en `scripts/models/`, no acá — ver `docs/models/arquitectura_models.md`.

## Tecnologías utilizadas

- Python 3.11
- FastAPI
- Uvicorn
- Redis
- SQLAlchemy + psycopg2-binary
- Pydantic v2
- scikit-learn
- TensorFlow
- pandas, numpy, scipy, joblib
- React 19
- TypeScript
- Vite
- React Router
- TanStack Query
- Recharts
- Tailwind CSS 4
- Oxlint

## Estructura del proyecto

```text
agent/                  Agente PEP local y enforcement (Windows)
api/app/scoring/        API de scoring (PDP) y persistencia operacional
frontend/               Dashboard web
scripts/                Pipeline de entrenamiento (Fase1-6), auditorías, demo, regresión y exportaciones
  benchmark/            Partición DEV/HOLDOUT, puntuado y gate de promoción
  evidencia/            Scripts y resultados que respaldan las cifras de la memoria
  etiquetado/           Etiquetado provisional de CLUE DEV
  optc/                 Piloto de transferencia sobre DARPA OpTC
demo/                   Guion y ensayos de la demo
iam_keycloak/           Configuración del Keycloak de la demo
iam_mock/               IdP simulado para desarrollo
infra/                  Terraform y scripts de despliegue en AWS
docker_config/          Dockerfiles y compose (referencia)
docs/                   Arquitectura y documentación técnica (índice en docs/README.md)
informes_codigo_e75/    Informes de auditoría de código (cobertura, seguridad, notificaciones)
capturas_e75/           Capturas del dashboard
research_notes/         Relevamiento de datasets reales
data/                   Datos (no versionados; se entregan aparte, ver "Contenido de la entrega")
models/                 Config fija del score híbrido y referencias de calibración
```

## Contenido de la entrega

- **Código** (`entrega_codigo.zip`): este repositorio, sin historial de git.
- **Dataset y artefactos** (`entrega_dataset.zip`): se descomprime en la raíz del repositorio y completa las carpetas no versionadas:
  - `data/processed/`: eventos limpios de CLUE-LDS por usuario (parquet).
  - `data/feature/`: features y scalers derivados (`isoforest_features.parquet`, `lstm_sequences.npy`, `scaler_*.pkl`, `type_encoding.pkl`, `sequence_uid_map.pkl`).
  - `data/benchmark/ampliado/manifest.json`: partición DEV/HOLDOUT usada por el gate.
  - `scripts/models/` y `models/score_hibrido/`: modelos entrenados y referencias de calibración que la API necesita para arrancar.

  El dataset crudo (CLUE-LDS, ~14 GB) no se incluye por tamaño; se descarga desde Zenodo (ver [DATASETS.md](DATASETS.md)) y se coloca en `data/clue.json` para correr el pipeline desde `Fase1`.

## Requisitos previos

- Python 3.11
- Node.js 20 o superior recomendado para `frontend/`
- Docker y Docker Compose para levantar Redis y los contenedores auxiliares
- Windows para ejecutar el agente con enforcement real, ya que el PEP está pensado para esa plataforma

## Variables de entorno

### API de scoring

Todas estas variables van en el `.env` de la **raíz del repo**. De `api/.env` la API solo
lee `SMTP_*` y `GEMINI_*` (`api/app/scoring/main.py:32-35`); cualquier otra clave puesta
ahí se ignora en silencio.

- `REDIS_URL`: URL de Redis. Por defecto `redis://127.0.0.1:6379/0`.
- `SCORING_FAKE_REDIS`: si vale `1`, usa un stand-in en memoria para pruebas locales.
- `SCORING_API_KEY`: key para el tier dashboard.
- `SCORING_ADMIN_KEY`: key para el tier admin/ops.
- `ADMIN_PASSWORD` / `OPERADOR_PASSWORD`: passwords del login del dashboard (`POST /auth/login`). Hay que definirlas en `.env`: sin ellas, o con el valor `admin`/`operador`, el login de ese usuario se rechaza siempre.
- `SCORING_CORS_ORIGINS`: lista separada por comas para CORS. Por defecto `http://localhost:5173`.
- `SUPABASE_DB_URL`: URL de Postgres/Supabase para persistir historial cerrado.

### Agente

- `SCORING_ADMIN_KEY`: key usada por defecto por el agente y por scripts que emiten `POST /eventos`.
- `AGENT_AUTO_CREATE_DEMO_DIR`: si vale `1`, el agente crea `C:\PFI_DEMO\confidencial` (y
  `watch_dir`/`protected_path` si son otras rutas dentro de `C:\PFI_DEMO`) en vez de abortar
  si no existen. Sin esta variable hay que crear la carpeta a mano antes de arrancar el
  agente o `scripts/demo_exfil.py`.

### Frontend

- `VITE_API_URL`: URL base de la API de scoring. Por defecto `http://localhost:8001`.
- Sin keys en el frontend: `POST /auth/login` devuelve un token de sesión opaco (8 h,
  `POST /auth/logout` lo invalida) que el dashboard manda como `X-API-Key`.
  `VITE_SCORING_ADMIN_KEY` ya no existe.

## Dependencias principales

### `api/requirements.txt`

- fastapi
- uvicorn[standard]
- sqlalchemy
- psycopg2-binary
- redis
- aioredis
- pydantic
- python-dotenv
- joblib
- scikit-learn
- tensorflow
- pandas
- numpy
- scipy
- requests

### `agent/requirements.txt`

- requests
- psutil

### `scripts/requirements.txt`

- pandas
- numpy
- matplotlib
- seaborn
- jupyter
- ipykernel
- scikit-learn
- pyarrow
- tqdm
- scipy
- joblib
- duckdb
- tensorflow
- fastapi
- httpx
- redis

## Instalación

### 1. Clonar y preparar entornos

En la práctica, el repo usa un único `.venv` en la raíz para todo (`api/`, `agent/`, `scripts/`) —
`python -m venv .venv` desde la raíz, y `.venv/Scripts/python.exe` (o `../.venv/Scripts/python.exe`
desde subcarpetas) para correr cualquier componente. Si se prefiere aislar dependencias por
componente, también es posible crear entornos separados:

```bash
python -m venv api/.venv
python -m venv agent/.venv
python -m venv scripts/.venv
```

Activar el entorno correspondiente en cada carpeta antes de instalar.

### 2. Instalar backend

```bash
cd api
pip install -r requirements.txt
```

### 3. Instalar agente

```bash
cd agent
pip install -r requirements.txt
```

### 4. Instalar scripts

```bash
cd scripts
pip install -r requirements.txt
```

### 5. Instalar frontend

```bash
cd frontend
npm install
```

## Ejecución local

### Backend

La API activa corre desde la carpeta `api/` (si se corre desde la raíz falla con
`No module named 'app'`, salvo que se agregue `--app-dir api`):

```powershell
.\.venv\Scripts\Activate.ps1      # PowerShell (si bloquea: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned)
cd api
uvicorn app.scoring.main:app --reload --port 8001
```

Sin activar el venv: `..\.venv\Scripts\python.exe -m uvicorn app.scoring.main:app --reload --port 8001`.

Login del dashboard: usuarios `admin` y `operador`, con las passwords de
`ADMIN_PASSWORD`/`OPERADOR_PASSWORD` del `.env` raíz (ver arriba).

Si se desea usar Redis y el frontend con Docker, el compose del repo usa el mismo servicio Redis y expone la API por `8001` dentro del contenedor.

### Frontend

```bash
cd frontend
npm run dev
```

Por defecto consume `http://localhost:8001`. Si la API vive en otra URL, ajustar `VITE_API_URL` en `frontend/.env`.

### Agente

El agente no se containeriza. Debe ejecutarse en la máquina host:

```bash
python -m agent.main --uid demo-pfi --country AR
```

Opciones útiles:

- Requiere `SCORING_AGENT_KEY` (alta con `scripts/manage_agent_key.py alta <agent_id> --uid <uid>`)
  y, fuera de loopback, una `--api-url` `https://`. Ver `agent/README.md`.
- `--allow-admin-key`: solo demo local con la API en `127.0.0.1`, usa `SCORING_ADMIN_KEY`.
- `--hora-simulada 11`: sella eventos con una hora declarada para demo.
- `--dry-run-enforcement`: simula acciones sin tocar el sistema.
- `--revert`: restaura el ACL y limpia el override de país simulado.
- `--watch-dir` (repetible) / env `AGENT_WATCH_DIRS`: agrega carpetas vigiladas además de la de demo.
- `--process-marker` (repetible): agrega marcadores de línea de comandos para identificar procesos vigilados (default: `demo_exfil`).
- `--app-marker` (repetible): agrega ejecutables a la allowlist de vigilancia de apps de exfiltración (default: compresores, clientes de sync a la nube, FTP/SFTP y clientes de email — ver `agent/config.py:DEFAULT_APP_MARKERS`).
- `--network-scope {marked,all}`: `marked` (default) observa red solo de procesos marcados; `all` observa conexiones salientes de cualquier proceso del usuario actual, como sensor de red independiente.
- `--max-events-per-minute`: tope global de eventos/minuto del debouncer (default: 40).
- `--log-file` / env `AGENT_LOG_FILE`: además de stdout, loguea a un archivo con rotación.

El agente ejecuta la acción que indica `accion_id` en la respuesta de la API
(`alertar`/`terminar_procesos`/`denegar_carpeta`/`terminar_y_denegar`); si la respuesta no
trae ese campo (API vieja o degradada), cae a un fallback por `nivel_sugerido`. El mapeo
nivel→`accion_id` es configurable desde el dashboard (`PUT /config/acciones`, ver sección
"Frontend" abajo). Además de archivos y procesos, observa conexiones de red salientes
(`--network-scope`) y arranque/cierre de aplicaciones típicamente asociadas a
exfiltración (`--app-marker`).

#### Arranque en segundo plano (Tarea Programada de Windows)

`scripts/install_agent_task.ps1` registra el agente como una Tarea Programada de Windows
que arranca al iniciar la sesión del usuario actual, corriendo con `pythonw.exe` (sin
ventana de consola visible):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install_agent_task.ps1 -Uid demo-pfi -Country AR -ApiUrl http://localhost:8001
```

Para desinstalarla:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\uninstall_agent_task.ps1
```

**Limitaciones, explícitas:**

- Corre en la sesión interactiva del usuario logueado (`schtasks /sc onlogon`), **no** como
  servicio de Windows con privilegios separados: si el usuario cierra sesión, el agente
  también termina.
- Sin supervisión de caídas ni reinicio automático si el proceso muere.
- Requiere permisos para registrar tareas programadas en la cuenta que lo instala
  (`schtasks /create`); en cuentas restringidas por política local puede fallar con
  "Acceso denegado" — no hay bypass automático para eso, hay que resolverlo a nivel de
  permisos de la cuenta/máquina.
- **No es equivalente a un EDR real**: no tiene hardening anti-tamper (el usuario puede
  terminar el proceso o deshabilitar la tarea desde el Programador de tareas), ni
  aislamiento de privilegios frente al usuario que vigila.

### Docker Compose

El archivo de composición vive en `docker_config/docker-compose.yml`:

```bash
docker compose -f docker_config/docker-compose.yml up --build
```

Servicios definidos:

- `api`
- `redis`
- `frontend`

El agente PEP queda fuera de Docker y corre en el host.

## Scripts disponibles

- `python scripts/demo_exfil.py`: genera actividad anómala sobre la carpeta vigilada para la demo del agente.
- `python scripts/demo_exfil.py --vpn RU`: agrega override de país simulado durante la demo.
- `python scripts/ensayo_demo_pep.py`: ensayo guiado de la demo del agente.
- `python scripts/run_regression_test.py`: test de regresión offline contra online (correr con `SCORING_API_KEY=`, `SCORING_ADMIN_KEY=` y `SCORING_AGENT_KEY=` vacías).
- `python scripts/simulator.py --uid <uid>`: replayer HTTP de eventos contra la API de scoring.
- `python scripts/extract_user_events.py`: extracción de eventos por usuario.
- `python scripts/export_train_references.py`: exportación de referencias de entrenamiento.

## Artefactos de modelo

`api/app/scoring/artifacts.py` necesita, para arrancar la API, los siguientes artefactos
(todos gitignoreados, no se commitean):

1. `data/feature/{scaler_isoforest,scaler_lstm,type_encoding}.pkl` — generados por
   `Fase3_engineering.ipynb` a partir de `data/processed/`.
2. `models/score_hibrido/{iso_train_reference.pkl,lstm_user_mean_error_train_reference.pkl,config_score_hibrido.json}`
   — generados corriendo `python scripts/export_train_references.py` (no reentrena nada,
   solo requiere que `data/processed/score_hibrido/*.parquet` ya exista).
3. `scripts/models/{isolation_forest.joblib,lstm_threshold.pkl,lstm_autoencoder.keras,lstm_split_users.pkl}`
   — **no hay pipeline scripteado**: se generan corriendo manualmente, en orden,
   `scripts/Fase4_forest.ipynb` y `scripts/Fase5_autoencoders.ipynb` en Jupyter.

Si falta cualquiera de estos archivos, la API loguea qué falta exactamente y aborta en el
`lifespan` en vez de crashear con un `FileNotFoundError` sin contexto.

## Módulos importantes

### API de scoring

- [api/app/scoring/routes.py](api/app/scoring/routes.py): endpoints de eventos, usuarios, historial, configuración y health.
- [api/app/scoring/hybrid_service.py](api/app/scoring/hybrid_service.py): orquestación del score híbrido.
- [api/app/scoring/isoforest_service.py](api/app/scoring/isoforest_service.py): features y score de Isolation Forest.
- [api/app/scoring/lstm_service.py](api/app/scoring/lstm_service.py): parte LSTM del score, solo con `SCORING_TERCER_MODELO=lstm` (v1). El default es ISO + novedad de recurso, sin LSTM ni Markov: ver `docs/contexto/estado_modelos.md`.
- [api/app/scoring/redis_state.py](api/app/scoring/redis_state.py): estado por usuario en Redis o stand-in en memoria.
- [api/app/scoring/history_store.py](api/app/scoring/history_store.py): persistencia del historial cerrado.
- [api/app/scoring/auth.py](api/app/scoring/auth.py): autenticación por API key.
- [api/app/scoring/artifacts.py](api/app/scoring/artifacts.py): carga de artefactos entrenados.

### Agente

- [agent/main.py](agent/main.py): bucle principal del PEP.
- [agent/collectors.py](agent/collectors.py): colectores de señales de sistema.
- [agent/enforcement.py](agent/enforcement.py): acciones locales de mitigación.
- [agent/config.py](agent/config.py): configuración y límites de seguridad del agente.
- [agent/api_client.py](agent/api_client.py): cliente HTTP hacia la API.

### Frontend

- [frontend/src/App.tsx](frontend/src/App.tsx): rutas principales y navbar.
- [frontend/src/pages/UsersListPage.tsx](frontend/src/pages/UsersListPage.tsx): listado de usuarios.
- [frontend/src/pages/UserDetailPage.tsx](frontend/src/pages/UserDetailPage.tsx): detalle y score de usuario.
- [frontend/src/pages/HistorialUsuariosPage.tsx](frontend/src/pages/HistorialUsuariosPage.tsx): usuarios con historial.
- [frontend/src/pages/ThresholdsConfigPage.tsx](frontend/src/pages/ThresholdsConfigPage.tsx): configuración de umbrales, mapeo nivel→acción y reentrenamiento.
- [frontend/src/pages/SystemHealthPage.tsx](frontend/src/pages/SystemHealthPage.tsx): estado del sistema.

### Scripts

- [scripts/simulator.py](scripts/simulator.py): replay HTTP de historiales reales.
- [scripts/run_regression_test.py](scripts/run_regression_test.py): regresión reproducible del motor.
- [scripts/demo_exfil.py](scripts/demo_exfil.py): escenario de riesgo local.
- [scripts/ensayo_demo_pep.py](scripts/ensayo_demo_pep.py): ensayo de la demo.
- [scripts/install_agent_task.ps1](scripts/install_agent_task.ps1) / [scripts/uninstall_agent_task.ps1](scripts/uninstall_agent_task.ps1): registro/baja del agente como Tarea Programada de Windows.

## Documentación adicional

- [docs/README.md](docs/README.md) — índice de toda la documentación
- [docs/contexto/decisiones.md](docs/contexto/decisiones.md) — arquitectura PEP/PDP, invariantes y decisiones de diseño
- [docs/contexto/estado_modelos.md](docs/contexto/estado_modelos.md) — modelos y métricas vigentes
- [docs/api/arquitectura_api.md](docs/api/arquitectura_api.md)
- [docs/agente/arquitectura_agent.md](docs/agente/arquitectura_agent.md)
- [docs/frontend/arquitectura_frontend.md](docs/frontend/arquitectura_frontend.md)
- [docs/scripts/arquitectura_scripts.md](docs/scripts/arquitectura_scripts.md)
- [docs/data/arquitectura_data.md](docs/data/arquitectura_data.md)
- [docs/models/arquitectura_models.md](docs/models/arquitectura_models.md)
- [docs/api/xai_y_reentrenamiento.md](docs/api/xai_y_reentrenamiento.md)
- [DEMO.md](DEMO.md)

## Funcionalidades implementadas

- Ingesta de eventos en la API de scoring vía `POST /eventos`.
- Cálculo de score híbrido con cobertura parcial/completa.
- Estado operacional por usuario en Redis.
- Persistencia de historial diario cerrado en Postgres/Supabase.
- Consulta de usuarios, historial, umbrales y salud del sistema.
- Dashboard web para navegación operacional.
- Agente local con acciones de mitigación sobre procesos y carpeta protegida.
- Replayer y utilidades para demo y regresión.

## Funcionalidades pendientes o limitaciones inferibles

- El agente puede arrancar automáticamente al iniciar sesión vía Tarea Programada
  (`scripts/install_agent_task.ps1`), pero no es un servicio de Windows: corre en la
  sesión del usuario, sin privilegios separados ni supervisión de caídas
  (`sc.exe`/NSSM quedan como trabajo futuro). No se pudo verificar en este entorno de
  desarrollo por falta de permisos de `schtasks` en la cuenta local (ver sección
  "Arranque en segundo plano" arriba). Tiene logging opcional a archivo rotado
  (`--log-file`/env `AGENT_LOG_FILE`).
- "Intentos de acceso a sistemas" en el sentido de autenticación contra otros
  hosts/recursos corporativos no está cubierto: requeriría integrarse con logs de
  autenticación (Windows Security Event Log, IAM), fuera de alcance de esta ronda (ver
  docstring de `AppAccessCollector` en `agent/collectors.py`).
- No hay TLS mutuo ni firma de respuestas del PDP.
- La persistencia en Redis es operacional; el modo `SCORING_FAKE_REDIS=1` es sólo para pruebas locales.
- El historial en Postgres depende de `SUPABASE_DB_URL`; si no está configurado, esa persistencia se degrada sin romper el scoreo.
- El frontend depende de una API reachable desde `VITE_API_URL`.

## Licencia y autores

Proyecto Final Integrador (uso académico). Los datos de CLUE-LDS se usan bajo licencia CC BY 4.0 (ver [DATASETS.md](DATASETS.md)).

## Nota de seguridad

No versionar archivos de secretos, llaves o `.env`. La autenticación del motor se controla por API keys y el agente usa rutas acotadas por `DEMO_ROOT` para evitar impacto fuera del escenario previsto.

El sistema no implementa anonimización, integridad HMAC ni criptografía propia: los módulos que las esbozaban nunca se integraron y se eliminaron (recuperables desde git). Ver `docs/contexto/limitaciones.md`.
