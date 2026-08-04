# Hallazgos y changelog de sesión — scripts/pipeline offline, serie 1

Historial de hallazgos y cambios puntuales sobre `scripts/` que no forman parte del relevamiento de arquitectura vigente (`arquitectura_scripts.md`) ni del diagnóstico de staleness del pipeline de datos (`docs/data/diagnostico_pipeline_datos.md`). Consolidado desde `docs/general/RESOLUCION_BLOQUEANTES.md` en la reorganización de 2026-08-04 — contenido íntegro, no resumido; ver `docs/general/sesiones_1.md` para el mapa completo viejo→nuevo de esa reorganización.

## 1. Artefactos de modelo faltantes — API no arrancaba (2026-08-03)

Resolución de uno de los 5 hallazgos bloqueantes listados en `DEMO.md` en su momento (el archivo `priorizacion_hallazgos.md` que citaba no existe en el repo ni en su historial git).

Los datos fuente sí estaban en disco en ese entorno (`data/clue.json`, `data/processed/`, `data/feature/`) — no era un problema de dataset ausente, sino de artefactos derivados sin generar. Se separaron en dos grupos:

**Generados en esa sesión** (derivables sin reentrenar, valores ya fijados en `Fase6_score_hibrido.ipynb`):
- `models/score_hibrido/iso_train_reference.pkl`
- `models/score_hibrido/lstm_user_mean_error_train_reference.pkl`
- `models/score_hibrido/config_score_hibrido.json`
- Vía `scripts/export_train_references.py`, extendido con `export_config_score_hibrido()`.

**Pendiente entonces (decisión: modo degradado explícito, no se reentrena)**:
- `scripts/models/isolation_forest.joblib`
- `scripts/models/lstm_threshold.pkl`
- `scripts/models/lstm_autoencoder.keras`
- `scripts/models/lstm_split_users.pkl`
- Solo se generan corriendo manualmente, en Jupyter, `Fase4_forest.ipynb` y luego `Fase5_autoencoders.ipynb`. No hay pipeline scripteado para esto.

El fallo de arranque de la API por artefacto faltante en sí (mensaje crudo sin contexto) se resolvió del lado API — ver `docs/api/hallazgos_api_1.md` §5.

## 2. `scripts/requirements.txt` incompleto (2026-08-03)

**Resuelto**:
- Agregado `requests>=2.32` y `psutil>=7.0`.
- Corregido el comentario que decía que `fastapi`/`redis`/`httpx` eran "solo para `run_regression_test.py`" — `ensayo_demo_pep.py` también los usa.
- Traducidos los comentarios en portugués al español.
- Verificado: `pip install --dry-run` resuelve sin conflictos, `ensayo_demo_pep.py --help` corre sin `ModuleNotFoundError`.

## 3. Pendientes documentados en 2026-08-03, estado sin re-verificar en esta serie

- **Correr manualmente** `scripts/Fase4_forest.ipynb` y `scripts/Fase5_autoencoders.ipynb` para generar los 4 binarios de `scripts/models/`. Sin esto, la API sigue sin poder arrancar del todo (falla con mensaje claro, no crashea feo) — salvo que ya se hayan generado en una sesión posterior, verificar contra `docs/data/diagnostico_pipeline_datos.md` antes de asumir el estado actual.
- **Docker: `api` no puede importar `scripts/` dentro del contenedor** porque `docker-compose.yml` solo monta `../api:/app`, sin `scripts/`, `data/` ni `models/` — `_audit_common` no se puede importar. Confirmado que sigue roto en una corrida real posterior (2026-08-04), ver `docs/general/sesiones_1.md`. No resuelto a la fecha de esta serie.
- **Docker: variables de entorno** — `docker-compose.yml` pasa `HMAC_SECRET_KEY` / `ANONYMIZATION_SALT` que nadie lee (módulos de seguridad no integrados, ver `CLAUDE.md`), y omite `SUPABASE_DB_URL` / `SCORING_API_KEY` / `SCORING_ADMIN_KEY` / `SCORING_CORS_ORIGINS`. No resuelto.

## 4. Secuencia para levantar todo en un clon limpio (referencia, 2026-08-03)

Con los 4 binarios de `scripts/models/` ya generados (paso manual, ver punto 1):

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

Con Docker (nota: `api` no arranca dentro del contenedor, ver punto 3; `redis` y `frontend` sí funcionan):

```bash
docker compose -f docker_config/docker-compose.yml up --build
```

**Nota de entorno (2026-08-04, no específica de `scripts/` pero relevante para cualquiera que siga esta secuencia)**: `api/requirements.txt` tiene `tensorflow` y `numpy` sin pin de versión — instalar sin fijarlos puede resolver una combinación incompatible con el artefacto `.keras` ya entrenado (Keras 3.x rompió su propio formato de serialización entre versiones). La versión que sí generó los artefactos actuales es `tensorflow==2.16.1` (pin real en `scripts/requirements.txt`, coherente con el entorno de entrenamiento) — usar ese mismo pin también para `api/` evita el problema. Ver `docs/general/sesiones_3.md` para el diagnóstico completo de esta sesión.
