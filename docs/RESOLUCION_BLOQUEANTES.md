# Resolución de hallazgos bloqueantes UEBA

Resultado de resolver los 5 hallazgos 🔴 bloqueantes listados en `DEMO.md` (el
archivo `priorizacion_hallazgos.md` que citaba no existe en el repo ni en su
historial git). Ver también `docs/arquitectura/arquitectura_*.md`, actualizados
en este mismo trabajo.

## 1. `frontend/src/lib/queryConfig.ts` no existía

**Causa raíz encontrada**: `.gitignore` tenía una regla `lib/` sin anclar
(boilerplate de entorno virtual Python) que ignoraba cualquier carpeta llamada
`lib` en todo el repo, incluida `frontend/src/lib/`. Nada ahí pudo commitearse
nunca.

**Resuelto**:
- Se quitó la regla `lib/`/`lib64/` del `.gitignore` (redundante: `venv/`,
  `.venv/`, `env/`, `ENV/` ya cubren recursivamente los `lib/` de entornos
  virtuales Python).
- Se creó `frontend/src/lib/queryConfig.ts` con `export const POLL_INTERVAL_MS
  = 7000`.
- Verificado: `npm run build` compila, el archivo queda trackeado por git.

## 2. Artefactos de modelo faltantes (API no arranca)

Los datos fuente sí están en disco en este entorno (`data/clue.json`,
`data/processed/`, `data/feature/`) — no era un problema de dataset ausente,
sino de artefactos derivados sin generar. Se separaron en dos grupos:

**Generados en este trabajo** (derivables sin reentrenar, valores ya fijados en
`Fase6_score_hibrido.ipynb`):
- `models/score_hibrido/iso_train_reference.pkl`
- `models/score_hibrido/lstm_user_mean_error_train_reference.pkl`
- `models/score_hibrido/config_score_hibrido.json`
- Vía `scripts/export_train_references.py`, extendido con
  `export_config_score_hibrido()`.

**Pendiente (decisión: modo degradado explícito, no se reentrena en este
trabajo)**:
- `scripts/models/isolation_forest.joblib`
- `scripts/models/lstm_threshold.pkl`
- `scripts/models/lstm_autoencoder.keras`
- `scripts/models/lstm_split_users.pkl`
- Solo se generan corriendo manualmente, en Jupyter, `Fase4_forest.ipynb` y
  luego `Fase5_autoencoders.ipynb`. No hay pipeline scripteado para esto.

**Resuelto en el mientras tanto**: el `lifespan` de `api/app/scoring/main.py`
ahora captura `FileNotFoundError` de `load_artifacts()`, loguea qué archivo
falta y cómo generarlo, y hace `SystemExit(1)` — falla clara y accionable en
vez de un `FileNotFoundError` crudo sin contexto.

## 3. Agente exigía crear `C:/PFI_DEMO` a mano

**Resuelto** (opción elegida: auto-crear vía flag opt-in, no por defecto):
- Nueva env var `AGENT_AUTO_CREATE_DEMO_DIR=1`: si está seteada,
  `AgentConfig.validate()` crea `watch_dir`/`protected_path` con
  `mkdir(parents=True)` — pero solo después de pasar el chequeo de blast radius
  existente (deben resolver dentro de `DEMO_ROOT`), sin relajar esa guarda.
- Sin la env var, comportamiento sin cambios: aborta, pero ahora el mensaje de
  error incluye el comando `mkdir` exacto a correr.
- Documentado en README, sección "Variables de entorno > Agente".

## 4. Docker: puertos y `VITE_SCORING_API_KEY`

- El mismatch de puertos (compose mapeaba `8000:8000`, uvicorn escucha en
  `8001`) **ya estaba resuelto** antes de este trabajo (commit del mismo día).
  Los docs de arquitectura seguían describiéndolo como roto — corregidos.
- Se agregó `VITE_SCORING_API_KEY=${VITE_SCORING_API_KEY:-}` al servicio
  `frontend` del compose, leída del host/`.env`.
- Verificado con contenedor real: la env var llega al proceso dentro de
  Docker.

**Hallazgo nuevo, fuera del alcance de estos 5 puntos**: el servicio `api` del
compose igual no arranca — `docker-compose.yml` solo monta `../api:/app`, sin
`scripts/`, `data/` ni `models/`, así que `_audit_common` no se puede importar
dentro del contenedor (`ModuleNotFoundError`). Esto ya estaba documentado como
finding independiente (#2) en `docs/arquitectura/arquitectura_api.md`; no se
tocó porque no es uno de los 5 bloqueantes originales.

## 5. `scripts/requirements.txt` incompleto

**Resuelto**:
- Agregado `requests>=2.32` y `psutil>=7.0`.
- Corregido el comentario que decía que `fastapi`/`redis`/`httpx` eran "solo
  para `run_regression_test.py`" — `ensayo_demo_pep.py` también los usa.
- Traducidos los comentarios en portugués al español.
- Verificado: `pip install --dry-run` resuelve sin conflictos,
  `ensayo_demo_pep.py --help` corre sin `ModuleNotFoundError`.

---

## Qué queda pendiente (decisión tuya)

- **Correr manualmente** `scripts/Fase4_forest.ipynb` y
  `scripts/Fase5_autoencoders.ipynb` para generar los 4 binarios de
  `scripts/models/`. Sin esto, la API sigue sin poder arrancar del todo (falla
  con mensaje claro, no crashea feo).
- **Finding #2 de Docker** (`api` no puede importar `scripts/` dentro del
  contenedor porque el compose no monta esos volúmenes) — no resuelto, no
  estaba en el alcance de estos 5 puntos.
- **Finding #3 de Docker** (`docker-compose.yml` pasa `HMAC_SECRET_KEY` /
  `ANONYMIZATION_SALT` que nadie lee, y omite `SUPABASE_DB_URL` /
  `SCORING_API_KEY` / `SCORING_ADMIN_KEY` / `SCORING_CORS_ORIGINS`) — tampoco
  resuelto, mismo motivo.

## Secuencia para levantar todo en un clon limpio

Con los 4 binarios de `scripts/models/` ya generados (paso manual pendiente
arriba):

```bash
# Dependencias
pip install -r api/requirements.txt -r scripts/requirements.txt -r agent/requirements.txt
cd frontend && npm install && cd ..

# Artefactos derivables (no reentrena nada)
python scripts/export_train_references.py

# API (puerto 8001)
cd api
uvicorn app.scoring.main:app --reload --port 8001
cd ..

# Frontend (puerto 5173)
cd frontend
npm run dev
cd ..

# Agente PEP (host, no dockerizado)
# Opción A: crear la carpeta a mano
mkdir "C:\PFI_DEMO\confidencial"
python agent/main.py

# Opción B: dejar que el agente la cree
set AGENT_AUTO_CREATE_DEMO_DIR=1
python agent/main.py
```

Con Docker (nota: `api` todavía no arranca dentro del contenedor, ver finding
#2 arriba; `redis` y `frontend` sí funcionan):

```bash
docker compose -f docker_config/docker-compose.yml up --build
```
