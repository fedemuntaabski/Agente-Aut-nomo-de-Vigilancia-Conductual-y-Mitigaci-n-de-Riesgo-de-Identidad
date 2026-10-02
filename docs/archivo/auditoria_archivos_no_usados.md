# Auditoría de archivos sin uso

Diagnóstico read-only. Nada borrado, movido ni modificado. Generado 2026-08-19 vía grafo de imports real (grep de `import`/`from`, no supuesto por nombre de archivo) sobre `agent/`, `api/`, `scripts/`, `frontend/src`, más búsqueda de legacy no-.py.

## Candidatos a eliminar — ordenados por confianza

| Ruta | Motivo | Confianza | Evidencia (qué se corrió) |
|---|---|---|---|
| `legacy/app/` (14 archivos: `config.py`, `dependencies.py`, `main.py`, `models/*`, `routes/*`, `services/*`) | App de ingest previa (JWT/Supabase), rota desde inicio de Fase 7 (`ingest.py` importa módulo inexistente `ueba.scoring`; `config.py` lanza `ValueError` sin credenciales Supabase reales). `legacy/README.md` se autodocumenta como código muerto. | **Alta** | Grep de string `legacy` en `agent/`, `api/`, `scripts/`, `frontend/src`: cero imports reales. Únicas 3 coincidencias fueron en docstrings de texto plano de `scripts/generar_word_*.py` (no trackeados), no imports. |
| `api/app/security/anonymization.py` | Módulo de anonimización nunca integrado a la app activa. | **Alta** | Grep de `anonymization`, `app.security`, `from app import security` en todo el repo: cero hits fuera del propio archivo. Confirma lo ya documentado en README/CLAUDE.md. |
| `api/app/security/hmac_integrity.py` | Módulo de integridad HMAC nunca integrado. | **Alta** | Grep de `hmac_integrity`: cero hits fuera del propio archivo. |
| `api/security/crypto.py` | Módulo de cripto nunca integrado (carpeta paralela `api/security/`, distinta de `api/app/security/`). | **Alta** | Grep de `security.crypto` y cualquier import del módulo: cero hits. |
| `api/app/utils/__init__.py` | Paquete placeholder — solo docstring `"""Utility Functions and Helpers"""`, sin funciones, nunca referenciado. | **Alta** | Grep de `app.utils`, `import utils` en todo el repo: cero hits. |
| `scripts/DuckClue1.py` | Path hardcodeado roto (`data2/raw/clue.json`, carpeta que no existe en el repo), sin guard `if __name__ == "__main__"` — ejecuta query DuckDB al importarse. Ya señalado como muerto en `docs/scripts/arquitectura_scripts.md` §9.3. | **Alta** | Grep de `DuckClue1` en todo el repo: cero referencias. Confirma doc existente. |

## Hallazgos que requieren juicio (no son "borrar directo")

| Ruta | Motivo | Confianza | Evidencia |
|---|---|---|---|
| `docs/general/reportes/` (17 archivos timestamped: 9× `2_demo_exfil_*`, 4× `5_caso_conexion_red_*`, resto variado) | Reportes auto-generados de corridas repetidas de escenarios demo. Sin política de retención documentada. Candidato a conservar solo la corrida más reciente por escenario, no a vaciar la carpeta entera. | **Media** | Glob de `docs/general/reportes/*.md` + revisión de `docs/README.md`: no menciona política de retención para esta carpeta. |
| `demo_50/docs/guion_demo_50porciento_1.md` y `demo_50/docs/manual_demo_18082026.md` | Copias **intencionales** (documentadas en `demo_50/README.md`: "los originales en `docs/general/` siguen siendo la fuente; estas copias son para tener todo junto el día de la demo") pero confirmadas **desactualizadas** respecto al original: falta paso "levantar el frontend", paso de login al dashboard, y referencia a `puntos_criticos_demo.md`. No se recomienda borrar — se recomienda refrescar la copia desde el original antes de la próxima demo. | **Media** (hallazgo de staleness, no de código muerto) | `diff` directo entre cada copia y su original en `docs/general/`. Contraejemplo de control: `demo_50/docs/DEMO.md` vs `DEMO.md` raíz — `diff` sin diferencias, esa copia sí está sincronizada. |
| `scripts/generar_word_*.py` (12 archivos: `generar_word_agente_pep.py`, `generar_word_auth_reset.py`, `generar_word_corrida_integracion.py`, `generar_word_demo_pep_hora.py`, `generar_word_fase10_visibilidad.py`, `generar_word_fase7.py`, `generar_word_fase8.py`, `generar_word_fase9_historial.py`, `generar_word_migracion_upstash.py`, `generar_word_revision_demo_sistema.py`, `generar_word_score_hibrido.py`, `generar_word_simulador.py`) | Presentes en disco pero **no trackeados por git**, excluidos explícitamente por `.gitignore:143` ("Generadores de informes .docx (no aportan valor al sistema)"). Ya fuera del árbol versionado por diseño — no son "código muerto sin detectar", son residuos locales de este entorno específico. | **Baja** (no requieren acción de borrado de repo; a lo sumo limpieza manual local si molestan) | `git ls-files scripts \| grep generar_word` → vacío. `.gitignore` confirma exclusión deliberada. Uno de ellos (`generar_word_score_hibrido.py`) sí importa `scripts/_score_common.py`, pero nada lo importa de vuelta. |

## Premisas descartadas (verificadas, no aplican)

- **`seccion_tecnologias_pfi` (.md o .docx)**: no existe en ninguna forma. Glob de `**/*tecnologias*pfi*`, `**/*tecnologias*`, `**/*seccion*` y búsqueda de `.docx` en todo el árbol (excluyendo node_modules/.venv/notebooks): cero coincidencias. No hay par .md/.docx que comparar.
- **`.env` raíz con puerto 8000 viejo**: ya corregido en el archivo vivo (`API_PORT=8001` actual). El valor 8000 solo sobrevive dentro de `legacy/app/main.py:164` y `legacy/app/config.py:44`, ambos dentro de la carpeta ya confirmada muerta arriba. `docs/general/sesiones_18.md` documenta el fix histórico, coincide con el estado actual del archivo.
- **Archivos `.bak`/`.old`/`*_old.*`/backup sueltos**: ninguno encontrado en el árbol del proyecto (glob de los 4 patrones, excluyendo node_modules/.venv). Los únicos hits de `*copy*`/`*backup*` cayeron dentro de `node_modules` (paquetes npm legítimos) o `.claude/skills/` (archivos de referencia de skills, no del proyecto).

## Código activo verificado SIN orphans (para que quede constancia de qué se revisó y no dio positivo)

- **`frontend/src`** — 72 archivos, grafo de imports relativos completo: cero huérfanos. Todos los `pages/*` están wireados en el routing de `App.tsx`; todos los `components/*`, `hooks/*`, `lib/*`, `api/*` tienen al menos un import entrante confirmado.
- **`agent/`** (6 archivos) — todos importados por `agent/main.py` (entrypoint real, `python -m agent.main`) o por scripts de demo.
- **`api/app/scoring/`** (17 archivos, la app activa) — cada archivo tiene importador confirmado dentro del propio paquete o es el entrypoint (`main.py`, servido vía `uvicorn app.scoring.main:app`).
- **`scripts/_score_common.py` y `scripts/_audit_common.py`** — no parecen entrypoints pero son dependencia cruzada real: `api/app/scoring/artifacts.py` hace `sys.path.insert` de `scripts/` específicamente para importarlos. **No son candidatos de borrado** pese a no tener `__main__`.
- Todos los scripts de demo (`caso_bajo_riesgo.py`, `caso_app_no_monitoreada.py`, `catalogo_acciones.py`, `caso_conexion_red.py`, `demo_umbrales_config.py`, `demo_exfil.py`, `ensayo_demo_pep.py`, `run_regression_test.py`, `simulator.py`, `simulate_day_pass.py`, `extract_user_events.py`, `export_train_references.py`, `ensayo_concurrencia_redis.py`) están confirmados como entrypoints reales, documentados en README raíz y/o `docs/general/hoja_comandos_demo_grabada.md`.
- `scripts/demo_narracion.py` — sin `__main__`, pero es helper compartido real, importado por las 5 escenas de demo.

## NO TOCAR — excluido a propósito de este relevamiento

Confirmado explícitamente que lo siguiente quedó **fuera del alcance por restricción del pedido**, no por descuido:

- Carpeta de notebooks: `scripts/Fase*.ipynb` (Fase1–Fase6), `scripts/Auditoria*.ipynb` (Auditoria1–6) — pipeline de entrenamiento, post-50% según indicación.
- `.venv` (cualquier ubicación) — no leído, no globbeado.
- `node_modules` (`frontend/node_modules`) — no leído, no globbeado.
- `package-lock.json` (raíz) y `frontend/package-lock.json` — gestionados por npm, no evaluados como candidatos.
- Estructura de carpetas actual — no se propone ningún cambio de organización, solo candidatos de archivo puntual.
- `ml_core/` — no auditado en profundidad (fuera de alcance de CLAUDE.md también), no se emite veredicto sobre sus archivos.
- `models/` (artefactos `.joblib`, `.keras`, `.pkl`, `.parquet`) — son salidas de entrenamiento, no código; no evaluados.
- `legacy/app/` **contenido interno** — se confirmó que la carpeta completa no tiene importadores externos (ver tabla de arriba), pero no se auditó archivo por archivo su lógica interna ni sus propias dependencias cruzadas internas — irrelevante si se borra el árbol completo.
