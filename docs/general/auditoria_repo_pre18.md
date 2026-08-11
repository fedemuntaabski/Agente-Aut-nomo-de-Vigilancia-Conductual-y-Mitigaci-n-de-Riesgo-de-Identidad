# Auditoría de repo pre-18/08 — inventario (paso 1/2, solo lectura)

Fecha: 2026-08-11. Alcance: inventario read-only del repo completo, previo a una limpieza en dos pasos. **Nada se borró ni movió en esta sesión** — este documento solo lista lo encontrado y propone acciones para decidir en el paso 2.

Excluido de cualquier sugerencia de borrado/movimiento, por instrucción explícita: cualquier `.ipynb`, datasets CLUE-LDS (`data/`), `models/`, migraciones de base de datos, y todo bajo `docker_config/`.

Metodología: 3 agentes de exploración en paralelo (mapa de estructura, inventario archivo-por-archivo de `scripts/`+`docs/`, verificación grep de candidatos a código muerto) + greps puntuales de cierre (`package-lock.json` raíz, `scripts/DuckClue1.py`, `.claude/scheduled_tasks.lock`). 340 archivos trackeados por git en total.

---

## 1. Estructura actual (2-3 niveles)

### Raíz
| Path | Qué es |
|---|---|
| `README.md`, `CLAUDE.md`, `DEMO.md` | Docs principales del proyecto |
| `.gitignore` | Reglas Python/Node/ML (venv, node_modules, pycache, *.pkl/.joblib/.h5/.keras/.parquet/.npy, `reports/`, `.env`, logs) |
| `.env` / `.env.example` | Secrets reales (untracked, OK) / template (tracked) |
| `package-lock.json` | Ver hallazgo #6 — lockfile stub, probable accidente |
| `.venv/` | Virtualenv Python, untracked |
| `.claude/` | Config de Claude Code: `skills/` (paquetes vendored, no propios del proyecto) + `scheduled_tasks.lock` |

### `agent/` — PEP, host collector/enforcer (Windows-only)
`main.py`, `collectors.py`, `enforcement.py`, `config.py`, `api_client.py`, `requirements.txt`. `agent/__pycache__/` presente en disco, no trackeado.

### `api/` — PDP, FastAPI backend
- `api/app/scoring/` — lógica de negocio real: `routes.py`, `main.py` (entrypoint verdadero), `hybrid_service.py`, `isoforest_service.py`, `lstm_service.py`, `history_store.py`, `redis_state.py`, `notifications.py`, `config_store.py`, `schemas.py`, `auth.py`, `artifacts.py`, `coverage.py`, `explainability.py`, `features.py` + `sql/` (schema/migraciones, no auditado en detalle)
- `api/app/security/` — `anonymization.py`, `hmac_integrity.py` — ver hallazgos #2-3
- `api/app/utils/` — package vacío (`__init__.py` solo)
- `api/security/` — `crypto.py`, carpeta hermana separada de `api/app/security/` — ver hallazgo #4

### `frontend/` — dashboard React+TS+Vite, solo lectura + config
`src/api/` (clientes por recurso), `src/components/` (18 componentes), `src/hooks/` (React Query), `src/lib/` (auth, audit log, notif de escritorio), `src/pages/` (rutas), `src/types/`. `node_modules/` (~194M) y `dist/` (build) untracked.

### `scripts/` — pipeline ML offline + herramientas de demo/regresión
Notebooks Fase1-6 + Auditoria1-6 (pipeline secuencial + validación). Módulos compartidos `_score_common.py` y `_audit_common.py` (**ambos código vivo**, ver sección 2). Tooling de test/regresión: `run_regression_test.py`, `extract_user_events.py`, `export_train_references.py`, `ensayo_concurrencia_redis.py`. Tooling de demo: `simulator.py`, `simulate_day_pass.py`, `demo_exfil.py`, `ensayo_demo_pep.py`. Scheduling Windows: `install_agent_task.ps1`, `uninstall_agent_task.ps1`, `run_agent_task.cmd`. 13 `generar_word_*.py` presentes en disco pero **gitignored** (no trackeados). `scripts/models/` (artefactos entrenados) 100% gitignored.

### `docs/` — snapshots de arquitectura por subsistema (español)
`docs/README.md` (índice, parcialmente desactualizado — ver hallazgo doc), `docs/agente/`, `docs/api/`, `docs/frontend/`, `docs/data/`, `docs/models/`, `docs/scripts/` (arquitectura + hallazgos numerados por subsistema), `docs/general/` (34 archivos: `sesiones_1..19.md` como log secuencial, requisitos, checklists, diagnósticos puntuales).

### `models/` — artefactos serializados de score híbrido (no profundizado, por instrucción)
`models/score_hibrido/config_score_hibrido.json` (único tracked), `iso_train_reference.pkl`, `lstm_user_mean_error_train_reference.pkl`.

### `data/` — datasets (no profundizado, por instrucción)
`clue.json` (**14.8 GB**, untracked, solo se menciona su existencia), `data/feature/`, `data/processed/` (~1GB+532M, todo untracked/gitignored).

### `legacy/` — app FastAPI anterior, retirada
`README.md` (explica el retiro) + `app/` (`config.py`, `dependencies.py`, `main.py`, `models/schemas.py`, `routes/{dashboard,ingest,ingestion}.py`, `services/{impossible_travel,redis_service,risk_scoring,supabase_service}.py`). 15 archivos, **todos trackeados**.

### `ml_core/` — módulo standalone de impossible-travel
`main.py`, `travel_logic.py`, `requirements.txt`. Separado de `api/app/scoring`. **Fuera de alcance de este análisis** (CLAUDE.md lo marca explícitamente como no auditado en profundidad) — no se propone ninguna acción sin confirmación del autor.

### `docker_config/` — no tocado por instrucción
`Dockerfile.api`, `Dockerfile.ml_core`, `docker-compose.yml`.

### `reports/` — outputs generados, 100% gitignored
16 subcarpetas (~205MB), 0 archivos trackeados. Espejo de los `generar_word_*.py` y de las auditorías de `scripts/`.

---

## 2. Candidatos a borrar/mover (con justificación y verificación grep)

### Confirmados, seguros

**1. `legacy/` (15 archivos trackeados)**
Qué es: app FastAPI anterior, con su propio README explicando el retiro.
Por qué ya no hace falta: grep de `legacy` como import en `agent/`, `api/` (excl. `legacy/`), `frontend/`, `scripts/` → **cero resultados**. Único uso es referencia en prosa.
Verificación: referenciado solo en `README.md:13,17,29,65,424` y `CLAUDE.md:62,110,120,143,161` (todas menciones descriptivas, no imports). Al borrar, esas líneas quedan desactualizadas — actualizar en el mismo pase si se decide borrar.

**2. `api/app/security/anonymization.py`**
Qué es: módulo de anonimización, presente pero no integrado (ya documentado en CLAUDE.md).
Por qué ya no hace falta: sin `import anonymization` fuera del propio archivo, en ningún lado del repo.
Verificación: única referencia externa es `ANONYMIZATION_SALT` en `docker_config/docker-compose.yml:13`, que alimenta un módulo que nadie importa (no se toca docker_config, solo se deja constancia).

**3. `api/app/security/hmac_integrity.py`**
Qué es: módulo de integridad HMAC, no integrado.
Por qué ya no hace falta: sin imports externos. `HMAC_SECRET_KEY` (env var) solo la lee este mismo módulo.
Verificación: grep limpio, cero referencias de import fuera del archivo.

**4. `api/security/crypto.py`**
Qué es: módulo de criptografía, carpeta separada de `api/app/security/`.
Por qué ya no hace falta: sin imports externos (`from api.security import...` → cero hits).
Verificación: grep limpio. **Nota de riesgo**: el módulo escribe key material a disco al importarse (líneas 20-24) — hoy inofensivo porque nadie lo importa, pero si se reactiva sin revisar, ese side-effect en import-time es un hazard real.

**5. `scripts/DuckClue1.py`**
Qué es: script exploratorio ad-hoc de 30 líneas sobre DuckDB, sin funciones ni `__main__`.
Por qué ya no hace falta: ruta hardcodeada rota (`data2/raw/clue.json`, el dataset real vive en `data/clue.json`). El propio `docs/scripts/arquitectura_scripts.md` (líneas 96, 315, 343, 368, 394, 475, 499-503) lo llama textualmente "código muerto con una ruta rota" y dice que fue "superado por `extract_user_events.py`".
Verificación: trackeado en git, confirmado sin uso real.

**6. `package-lock.json` (raíz, 161 bytes, trackeado)**
Qué es: lockfile npm en la raíz del repo.
Por qué ya no hace falta: contenido confirmado = `{"packages": {}}`, un stub vacío de haber corrido `npm install` en el directorio equivocado. El lockfile real y con contenido está en `frontend/package-lock.json` (77.9KB).
Verificación: leído directamente, confirmado vacío/inútil.

### Menor prioridad (ya fuera de git, no ensucian el repo trackeado)

**7. `scripts/generar_word_*.py` (13 archivos)**
Qué es: generadores de informes Word de sesiones puntuales ya cerradas (fase7, fase8, fase9_historial, migracion_upstash, demo_pep_hora, etc.) — cada uno resume trabajo ya hecho, no recalcula nada.
Estado real: **ya gitignored** (`.gitignore:143`, patrón `scripts/generar_word_*.py`), confirmado untracked vía `git status --ignored`. No son parte del repo trackeado — su existencia en disco es cosa del filesystem local del autor, no del repositorio. Sin acción de git necesaria; opcional limpieza local si se quiere.

### NO son candidatos — confirmado código vivo (corrige sospecha registrada en memoria previa)

- **`scripts/_audit_common.py`** — importado en runtime por `api/app/scoring/artifacts.py:25` (con `sys.path.insert` agregado específicamente para alcanzar `scripts/`) y por los notebooks Auditoria3/4/5 + Fase6. Dentro del módulo, la función `load_lstm_split_arrays()` no la usa la API (solo notebooks) — detalle interno, no amerita borrar el módulo.
- **`scripts/_score_common.py`** — mismo caso, importado por `api/app/scoring/artifacts.py`.
- **`scripts/export_train_references.py`** — corre una sola vez, pero su output es dependencia dura de arranque de la API ("la API no arranca sin ellos", según `docs/scripts/arquitectura_scripts.md`). No mover ni borrar el script.
- **`scripts/ensayo_concurrencia_redis.py`** — herramienta de verificación adyacente a regresión (ejercita el retry path de `redis_state.py` bajo Redis real, RNF-07). Cuenta como test tooling reusable.

### Sin decisión automática — requieren al autor

- **`scripts/install_agent_task.ps1`, `uninstall_agent_task.ps1`, `run_agent_task.cmd`** — tooling de despliegue del agente como Scheduled Task de Windows, con rutas absolutas hardcodeadas a un checkout específico. ¿Sigue en uso operativo o quedó obsoleto? No hay forma de confirmarlo por grep — es una pregunta de proceso, no de código.
- **`ml_core/`** — CLAUDE.md lo marca explícitamente como fuera de alcance de este documento y no auditado en profundidad. Posible implementación temprana/alternativa de impossible-travel (predecesora de `legacy/app/services/impossible_travel.py`), sin confirmar. No se propone ninguna acción sin decisión explícita del autor.

### Mejora de documentación (no es borrado)

- **`docs/README.md`** no indexa varios archivos que ya existen: `docs/scripts/hallazgos_scripts_2.md` y `_3.md` (solo indexa `_1` y `_4`), `docs/general/sesiones_6.md` a `sesiones_19.md` (solo indexa `_1` a `_5`), y ~13 docs de `docs/general/` de agosto 2026 (`accion1_*`, `analisis_sistema_completo_post50.md`, `checklist_cumplimiento_50.md`, `diagnostico_score_alto_visual.md`, `exploratorio_notif_y_monitoreo.md`, `fix_notificar_admin_smtp.md`, `manual_demo_18082026.md`, `parte_a_historial_y_parte_b_notif_independiente.md`, `plan_testing_funcional_inyector.md`, `prueba_historial_scores.md`, `relevamiento_score_hibrido_cu04.md`, `requerimientos_funcionales_50porciento.md`, `verificacion_redis_real_y_demo_pfi.md`). Recomendación: refrescar el índice, no borrar nada.
- **`docs/scripts/arquitectura_scripts.md`** tampoco menciona `ensayo_concurrencia_redis.py` en su inventario (§2), aunque el archivo existe y está trackeado. Mismo tipo de refresco pendiente.

### Chequeos de higiene, sin hallazgos (confirmado limpio)

- `__pycache__`/`.pyc`: ninguno trackeado en git (todos en `agent/`, `api/app/`, `api/app/scoring/`, `scripts/` son untracked, cubiertos por `.gitignore`).
- `node_modules/`: `frontend/node_modules/` (~194M) untracked, correctamente gitignored.
- `.env` (todas las variantes: raíz, `api/`, `frontend/`): correctamente gitignored, solo los `.env.example` están trackeados. Sin secrets filtrados.
- `.bak`/`.old`/`.orig`/"copy": sin hits reales (los 3 falsos positivos encontrados son "copywriting" dentro de `.claude/skills/`, ajeno al proyecto).
- Logs sueltos (`.log`): ninguno encontrado en el repo.
- Docs con sufijos `_v1`/`_v2`/`_old`/`_draft`: ninguno encontrado. La serie `sesiones_1..19.md` es un log cronológico secuencial, no versiones duplicadas del mismo doc — cada una se referencia como continuación de la anterior.
- `.claude/scheduled_tasks.lock`: no trackeado, sin acción necesaria.

---

## 3. Estructura propuesta (propuesta, no aplicada)

- **`legacy/`**: decisión binaria pendiente — eliminar del todo, o mover a algo tipo `archive/legacy/` fuera del árbol activo. Como tiene su propio README explicando el retiro, podría preservarse fuera del path principal en vez de borrarse sin más.
- **`api/app/security/` + `api/security/`**: mismo destino para ambas — hoy son dos carpetas hermanas con nombres solapados (`security/` en dos ubicaciones distintas) y cero uso real. Si se reactivan a futuro, unificarlas en una sola ubicación evita la confusión actual.
- **`package-lock.json` de raíz**: borrar (ya confirmado como stub vacío).
- **`docs/README.md`**: refrescar como índice real de lo que existe hoy en `docs/`.
- **`ml_core/`**: pendiente de decisión explícita del autor antes de proponer cualquier movimiento — no incluido en esta propuesta de reestructuración.
- **Resto de la estructura** (`agent/`, `api/app/scoring/`, `frontend/src/*`, `scripts/` notebooks+tooling, `docs/<subsistema>/`) ya está razonablemente separada según el patrón PEP/PDP/frontend/scripts/docs del proyecto — no se propone reorganización mayor ahí.

---

## Resumen para paso 2

| Acción | Ítems |
|---|---|
| Borrar (alta confianza) | `legacy/`, `api/app/security/anonymization.py`, `api/app/security/hmac_integrity.py`, `api/security/crypto.py`, `scripts/DuckClue1.py`, `package-lock.json` (raíz) |
| Actualizar referencias tras borrar `legacy/` | `README.md` (líneas 13,17,29,65,424), `CLAUDE.md` (líneas 62,110,120,143,161) |
| Sin acción de git necesaria | `scripts/generar_word_*.py` (ya gitignored) |
| Preguntar al autor antes de decidir | `scripts/install_agent_task.ps1`/`uninstall_agent_task.ps1`/`run_agent_task.cmd`, `ml_core/` |
| Refrescar (no borrar) | `docs/README.md`, `docs/scripts/arquitectura_scripts.md` (inventario de scripts) |
| No tocar (código vivo, corrige sospecha previa) | `scripts/_audit_common.py`, `scripts/_score_common.py`, `scripts/export_train_references.py`, `scripts/ensayo_concurrencia_redis.py` |
