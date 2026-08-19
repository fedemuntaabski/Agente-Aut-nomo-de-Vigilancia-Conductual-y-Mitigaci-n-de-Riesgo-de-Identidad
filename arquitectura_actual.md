# Arquitectura actual — documento de referencia viva

No es para entrega formal. Snapshot generado 2026-08-19 por auditoría read-only, para orientarse rápido en el estado real del repo. Ante duda, el código manda sobre este documento (igual criterio que CLAUDE.md).

## Estructura de carpetas real (2 niveles)

```
<repo root>
├── .claude/
├── .env, .env.example, .gitignore
├── CLAUDE.md, DEMO.md, README.md, RESUMEN_REDISENO_FRONTEND.md
├── auditoria_demo_50.md, modelo_datos_pfi.md, xai_reversibilidad_pfi.md
├── auditoria_archivos_no_usados.md, arquitectura_actual.md  (este relevamiento)
├── package-lock.json
├── agent/                    ← PEP
│   ├── __init__.py, main.py, api_client.py, collectors.py, config.py, enforcement.py
│   └── requirements.txt
├── api/                      ← PDP
│   ├── app/
│   │   ├── scoring/          ← app activa (única con lógica de negocio)
│   │   ├── security/         ← NO integrado (ver auditoría)
│   │   └── utils/            ← placeholder vacío
│   ├── security/              ← NO integrado (crypto.py)
│   ├── requirements.txt, .env, .env.example
├── data/
│   ├── clue.json, user_profile_entropy.csv, summary_of_work.md
│   ├── feature/, processed/
├── demo_50/
│   ├── README.md, docs/, evidencia/, scripts/
├── docker_config/
│   ├── Dockerfile.api, Dockerfile.ml_core, docker-compose.yml
├── docs/
│   ├── README.md              ← índice
│   ├── agente/, api/, data/, frontend/, general/ (+reportes/), models/, scripts/
├── frontend/                  ← dashboard read-only + config runtime
│   ├── package.json, index.html, vite.config.ts, tsconfig*.json
│   ├── .env, .env.example
│   └── src/  (api/, components/, hooks/, lib/, pages/, types/, App.tsx, main.tsx)
├── legacy/                    ← código muerto confirmado, no importado por nadie
│   ├── README.md, app/
├── ml_core/                   ← no auditado en profundidad, fuera de alcance
│   ├── main.py, travel_logic.py, requirements.txt
├── models/                    ← artefactos entrenados
│   ├── isolation_forest.joblib, lstm_autoencoder.keras, lstm_threshold.pkl, ...
│   └── score_hibrido/         ← config fija (w_iso, vida_media_dias, umbrales base)
└── scripts/                   ← pipeline offline + demo/regresión
    ├── Fase1-6.ipynb, Auditoria1-6.ipynb   ← pipeline entrenamiento (NO tocar, post-50%)
    ├── demo_*.py, caso_*.py, catalogo_acciones.py   ← 6 escenas demo grabada
    ├── run_regression_test.py   ← único test automatizado del repo
    ├── simulator.py, simulate_day_pass.py, ensayo_demo_pep.py, ensayo_concurrencia_redis.py
    ├── extract_user_events.py, export_train_references.py
    ├── _score_common.py, _audit_common.py   ← importados en runtime por api/app/scoring/artifacts.py
    ├── install/uninstall_agent_task.ps1
    └── requirements.txt
```

## Qué hace cada componente

### `agent/` — Policy Enforcement Point (PEP)

Corre en el host (Windows-only). Entrypoint real: `python -m agent.main --uid <uid> --country <cc>`. Captura eventos por polling (filesystem, procesos, apps vigiladas, conexiones salientes) vía `collectors.py`, los manda a la API vía `api_client.py` (`ScoringClient`), y ejecuta localmente lo que la API decide vía `enforcement.py` (terminar proceso, denegar carpeta con `icacls`, alertar). `config.py` centraliza constantes del agente (incluye allowlist de nombres de script para demo, ej. `demo_exfil`). Puede registrarse como Windows Scheduled Task (`scripts/install_agent_task.ps1`). **Nunca calcula ni decide nivel de riesgo** — invariante de CLAUDE.md.

### `api/app/scoring/` — Policy Decision Point (PDP)

Única app FastAPI activa. Entrypoint real: `api/app/scoring/main.py`, servida con `uvicorn app.scoring.main:app --reload --port 8001` desde `api/`. Componentes internos:
- `routes.py` — expone endpoints (`/eventos`, `/usuarios`, `/score`, `/historial`, `/config/*`).
- `hybrid_service.py` — combina `isoforest_service.py` (IsolationForest, agregado diario) + `lstm_service.py` (autoencoder LSTM, secuencia de 50 eventos), aplica decay exponencial + regla de piso, decide `nivel_sugerido`/`accion_id`.
- `redis_state.py` — única fuente de verdad operativa (`scoring:{uid}`).
- `history_store.py` — mirror de agregados diarios en Postgres, solo lectura para historial, nunca para decidir en vivo.
- `config_store.py` — umbrales/mapeo de acción/período de reentrenamiento/email admin, editables en runtime, persistidos en Redis.
- `explainability.py` — XAI por contribución de features (z-score).
- `coverage.py` — clasifica completitud de info disponible por usuario.
- `notifications.py` — resuelve `accion_id="notificar_admin"` vía SMTP (env vars, no hardcodeado).
- `auth.py` — API keys (`SCORING_API_KEY`/`SCORING_ADMIN_KEY`), fail-open si no están configuradas.
- `artifacts.py` — carga artefactos de modelo entrenados; hace `sys.path.insert` de `scripts/` para importar `_score_common.py`/`_audit_common.py` (única dependencia cruzada real entre `api/` y `scripts/`).

**No integrados / código muerto dentro de `api/`** (ver `auditoria_archivos_no_usados.md` para evidencia): `api/app/security/anonymization.py`, `api/app/security/hmac_integrity.py`, `api/security/crypto.py`, `api/app/utils/__init__.py`.

### `scripts/` — pipeline ML offline + herramientas de demo/regresión

- **Pipeline de entrenamiento** (`Fase1`–`Fase6.ipynb`): reentrenamiento manual, no tocar en esta sesión.
- **Notebooks de auditoría** (`Auditoria1`–`6.ipynb`): validación, no forman parte del pipeline productivo.
- **Único test automatizado**: `run_regression_test.py` — compara score offline (recorriendo historial completo) vs. online (API real), con tolerancia definida.
- **Escenas de demo grabada** (6): `caso_bajo_riesgo.py`, `demo_exfil.py`, `caso_app_no_monitoreada.py`, `catalogo_acciones.py`, `caso_conexion_red.py`, `demo_umbrales_config.py` — comparten narración vía `demo_narracion.py`.
- **Herramientas generales**: `simulator.py` (replay HTTP), `simulate_day_pass.py`, `ensayo_demo_pep.py` (levanta la API in-process para ensayo), `ensayo_concurrencia_redis.py` (load test standalone), `extract_user_events.py`/`export_train_references.py` (pasos de pipeline de datos, one-shot).
- **Librerías runtime compartidas con la API**: `_score_common.py`, `_audit_common.py` — no son scripts sueltos, son dependencia real de `api/app/scoring/artifacts.py`.

### `frontend/src` — dashboard

Vite + React + TS. Comandos: `npm run dev` (puerto por defecto, consume `VITE_API_URL` de `frontend/.env`, apunta a `http://localhost:8001`), `npm run build` (`tsc -b && vite build`). Estructura: `api/` (llamadas HTTP a la API), `hooks/` (data fetching, ej. `useUsersList`, `useUmbrales`, `useNotificaciones`), `components/`, `pages/` (8 páginas, todas wireadas en el routing de `App.tsx`), `types/` (schemas compartidos). Cero lógica de scoring — solo lectura + editor de config operativa (umbrales, mapeo de acción, período de reentrenamiento, email admin). Poll cada 7s.

### `ml_core/`

Servicio propio en `docker_config/docker-compose.yml`, entrypoint `python main.py`. No auditado en profundidad en este relevamiento (mismo alcance que CLAUDE.md declara: "Fuera de alcance de este documento").

### `legacy/`

App FastAPI previa (ingest con JWT/Supabase), confirmada rota y sin importadores externos. Se conserva solo como referencia histórica. No ejecutar ni reutilizar sin auditar primero.

## Cómo se conectan los componentes

```
Host → agent (poll+diff) → POST /eventos → api/app/scoring
  → IsolationForest (agregado diario) + LSTM autoencoder (secuencia 50 eventos)
  → combinación ponderada (w_iso) + decay exponencial + regla de piso
  → nivel_sugerido + accion_id
  → Redis (scoring:{uid}, estado vivo) [+ Postgres si cierra el día, historial_scores]
  → respuesta al agente → enforcement local (agent/enforcement.py)
  → dashboard (poll 7s) lee GET /usuarios, /score, /historial
```

Redis = única fuente de verdad operativa. Postgres = mirror de agregados diarios, nunca releído para decidir en vivo. Cierre de día reactivo (detectado al llegar evento con fecha nueva), sin scheduler.

## Comandos reales de arranque (de README raíz)

```bash
# API
cd api
uvicorn app.scoring.main:app --reload --port 8001

# Frontend
cd frontend
npm run dev

# Agente (host, no containerizado)
python -m agent.main --uid demo-pfi --country AR
# o como Scheduled Task: scripts/install_agent_task.ps1 / uninstall_agent_task.ps1

# ml_core
cd ml_core
python main.py

# Docker Compose (API, ml_core, redis, frontend; agente queda en host)
docker compose -f docker_config/docker-compose.yml up --build
```

## Fuera de alcance de este relevamiento

- `legacy/app/` — confirmado sin importadores externos, pero no se auditó su lógica interna archivo por archivo.
- `ml_core/` — no auditado en profundidad, mismo alcance que CLAUDE.md.
- `models/` (artefactos entrenados) — no son código, no evaluados.
- Notebooks (`Fase*`, `Auditoria*`) — pipeline de entrenamiento, post-50%, no tocados.
- Config fija de score híbrido (`w_iso`, `vida_media_dias`, umbrales, regla de piso) — este doc no cuestiona ni recalibra esos valores, solo referencia dónde viven (`models/score_hibrido/config_score_hibrido.json`).

Para invariantes, glosario de dominio y filosofía de ingeniería completa, ver `CLAUDE.md` — este documento es un mapa rápido de estructura, no reemplaza esa fuente.
