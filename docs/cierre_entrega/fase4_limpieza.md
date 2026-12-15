# Fase 4 — Limpieza y organización del repo

Fecha: 14/12/2026. Rama `entrega/cierre-1612`. Los borrados se hicieron con `git rm` (quedan preparados para commit, sin commitear) y se revierten con `git restore --staged --worktree <ruta>`.

## 1. Archivos sin función

Para cada candidato busqué su nombre con `git grep` en todo el repo (código, scripts, `.github/`, `docker_config/`, `infra/`, README, `docs/`, `demo/`) y con `grep` en el LaTeX (`PFI-Latex/chapters`).

| Ruta | Evidencia | Acción |
|---|---|---|
| `capturas_e75/` (11 PNG) | 0 referencias en el repo y en el LaTeX. Las 11 son idénticas byte a byte (`cmp`) a `PFI-Latex/capturas_e75/`, que el LaTeX tampoco incluye | **Borrada** (`git rm -r`) |
| `data/user_profile_entropy.csv` | 11 referencias, 3 en código | Se queda |
| `DEMO.md` (raíz) | 10 referencias (8 en `docs/`, 2 en `demo/`) | Se queda |
| `scripts/caso_*.py`, `catalogo_acciones.py`, `demo_narracion.py`, `demo_umbrales_config.py` | Los usa `demo_narracion.py` o los citan otros scripts y docs | Se quedan |
| `scripts/ensayo_*.py`, `simulate_day_pass.py`, `smoketest_jsonb_determinism.py` | Citados en `api/app/scoring/routes.py:813`, `sql/007_*.sql:33`, `docs/api/dependencias_upstash_supabase.md` o en otros scripts como evidencia | Se quedan |
| `scripts/fase6_sin_lstm.py`, `backfill_hash_chain.py`, `verify_hash_chain.py`, `export_clue_combinado.py`, `extract_user_events.py` | 3 a 9 referencias en código | Se quedan |
| `docker_config/` | 7 referencias en código (`paths.py`, `user_data.sh.tftpl`, `simulator.py`) | Se queda |
| `reports/` (151 archivos versionados) | Los citan los documentos de evaluación como evidencia de cada cifra | Se queda; revisar archivo por archivo no entra en dos días |

Fuera de git (no salen en el zip del código, ver `fase1_checklist_entrega_y_videos.md` §1.1), pero ocupan lugar en tu disco y te conviene limpiarlos vos después de la entrega:

- `artifacts_v2/` (1,5 GB);
- `data/_viejo_20261210/` (30 GB);
- `_backup_clue_combinado_*` (9 MB);
- `htmlcov/`, `.coverage`, `api_run_20260901.log`, `alternativas_proximo_goal.md`.

## 2. Datos personales

| Ruta | Antes | Después |
|---|---|---|
| `demo/README.md:49` | dos casillas de Gmail personales | «llega a las casillas de administrador configuradas en el panel» |
| `demo/ensayos.md:44` | las mismas dos casillas | `<casillas del administrador>` |

`git grep "@gmail.com"` ya no encuentra nada fuera de los `.env.example` (que usan `tu_email@gmail.com`). Las casillas siguen en el historial de git, pero el zip del código se arma sin historial (`git archive`).

## 3. Otros cambios de esta fase

- `DATASETS.md`: se agregaron HEIAuthRisk (CC BY-NC 4.0) e IAM-UEBA (CC BY 4.0, sin re-identificación), que el documento usa para evaluar la regla de ubicación y que no figuraban. Datos tomados de `docs/data/heiauthrisk.md` y `docs/data/iam_ueba.md`.

## 4. Reorganización de carpetas

**No se movió nada.** Ningún movimiento mejora claramente lo suficiente como para justificar el riesgo a dos días de la entrega. Las rutas están citadas en:

- código: `api/app/scoring/paths.py` (`docker_config/`, `scripts/models/`, `models/score_hibrido/`, `data/feature/`);
- infraestructura: `infra/user_data.sh.tftpl`;
- CI: `.github/workflows/ci.yml` (`frontend/`, `api/`, `agent/`, `infra/`);
- más de 8 documentos de `docs/` y los scripts de la demo.

Candidatos para después de la defensa, si se quiere:

- mover `DEMO.md` a `demo/` (10 referencias que actualizar);
- juntar los scripts sueltos de `scripts/` en `scripts/demo/` y `scripts/ensayos/` (cada uno con 1 a 9 referencias);
- sacar `reports/` del repo de código y entregarlo con el paquete de datos.

**Rutas del LaTeX que cambiarían:** ninguna, porque no se movió nada. El Anexo H solo cita `README.md`, que no cambia. El borrado de `capturas_e75/` no afecta al LaTeX, que no cita esa ruta del repo.

## 5. Validación

Esta fase no tocó código ejecutable (imágenes, dos `.md` de `demo/` y `DATASETS.md`). No hace falta volver a correr las suites ni la regresión.
