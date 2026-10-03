# CI: tests de config sin artefactos — 2026-10-03

Rama `fix/ci-tests-sin-artefactos` (desde `fix/m6-login-defaults`). Sin commits ni push.

## Causa
Sin `scripts/models/**` ni `*.pkl` (gitignored), `load_artifacts()` levanta `FileNotFoundError` y el `lifespan` (`main.py:73`) hace `SystemExit(1)` en cada `with TestClient(app)`. `test_aislamiento_postgres` fallaba por arrastre: lanza un subproceso pytest sobre `test_auditoria_api` + `test_config_umbrales_put`.

## Diagnóstico por archivo
| Archivo | Endpoints | ¿Scoring real? | Resultado |
|---|---|---|---|
| `test_config_umbrales_put` | `PUT/GET /config/*`, 1× `POST /eventos` | **1 test**: `test_evento_en_nivel_sin_accion_usa_alertar_y_no_devuelve_400` | stub; ese test → skip sin artefactos |
| `test_config_auth_y_validacion` | `PUT/GET /config/*`, 2× `POST /eventos` en 1 test | **1 test**: `test_politica_de_acciones_nueva_aplica_al_evento_siguiente_sin_reiniciar` | stub; ese test → skip sin artefactos |
| `test_auditoria_api` | solo `/config/*` | no | stub |
| `test_config_atomicidad` | solo `/config/*` | no | stub |
| `test_config_mensajes_niveles` | solo `/config/*` | no | stub |
| `test_aislamiento_postgres` | subproceso de los dos primeros | no | pasa sin cambios |

Los `/config/*` solo leen `artifacts.config["umbrales"]` (`get_umbrales`). Los modelos del stub son `_Prohibido` (lanzan `AssertionError` al usarse): si otro test tocara scoring, fallaría, no pasaría en falso. Corrida limpia sin fallas confirma que ningún otro lo hace.

## Cambios
- `api/tests/conftest.py`: fixture opt-in `artefactos_stub` (scope module, porque `test_config_auth_y_validacion` crea el `TestClient` en una fixture de módulo) y `requiere_artefactos_reales` (skip). Con artefactos reales en disco el stub es no-op: los tests corren contra los modelos reales.
  - Stub: `load_artifacts` y `bootstrap_metricas_vigentes` de `main` reemplazados (patrón de `test_deploy_flags.py`), `artifacts._artifacts` = `Artifacts` con el `config_score_hibrido.json` real versionado.
- 5 archivos: `pytestmark = pytest.mark.usefixtures("artefactos_stub")`; `client(artefactos_stub)` en `test_config_auth_y_validacion`; los 2 tests de scoring piden `requiere_artefactos_reales`.
- `.github/workflows/ci.yml`: los 4 `--ignore` se mantienen; comentario corregido (ver abajo). Sin tocar triggers, dependabot ni SHAs.
- `CLAUDE.md` (Testing) actualizado.

## INTERNALERROR
Los 4 ignorados corridos de a uno en árbol limpio (Windows, venv del repo):

| Archivo | Resultado |
|---|---|
| `test_health_ready` | 3 failed |
| `test_historial_scores_explicacion` | 1 failed |
| `test_hybrid_service_backdated` | 1 failed |
| `test_reload_artifacts_endpoint` | 4 failed |

Ninguno produjo INTERNALERROR; sin los `--ignore` toda la suite da 9 failed, sin abortar. El comentario original de `ci.yml` ("uno de esos tests aborta toda la sesión con INTERNALERROR") **no se pudo reproducir**; se reescribió a "fallan, 9 failed". Puede ser específico de Linux/otra versión: no verificado en `ubuntu-latest`.

## Resultados
- **Worktree limpio** (`C:\w\ci`, HEAD + estado actual aplicado, sin `scripts/models` ni `.env`), comando exacto del job: **198 passed, 13 skipped, 0 failed, 0 errors**. Los 13 skipped: 2 nuevos (`POST /eventos`) + 11 preexistentes que ya se saltean sin artefactos.
- **Repo principal con artefactos** (`api/`, `.venv`): **220 passed**, igual que antes; sin skips nuevos.
- Worktree eliminado (`git worktree list` solo muestra el principal).
- No verificado: corrida en GitHub Actions real.
