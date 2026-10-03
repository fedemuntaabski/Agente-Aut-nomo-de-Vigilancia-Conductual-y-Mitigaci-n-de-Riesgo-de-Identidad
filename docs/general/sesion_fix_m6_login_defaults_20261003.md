# Sesión 2026-10-03 — verificación del CI, M6 (login sin defaults) y comentarios del CI

Rama: `fix/m6-login-defaults` (desde `docs/propuesta-ci`). Sin commits ni push.

## Parte A — job `api` del CI en un árbol limpio

- Worktree limpio de `HEAD` (`94693ce`) en `C:\w\ci` (ruta corta: en el scratchpad `git worktree add` falla con `Filename too long` en dos docs de `docs/general/`; en Linux no aplica). Sin untracked: no hay `scripts/models/*` ni `models/score_hibrido/*.pkl` (solo `config_score_hibrido.json` está versionado). Worktree borrado al terminar.
- Comando: exactamente el del job (`-v --tb=short -p no:cacheprovider`, los mismos 4 `--ignore`, `SCORING_FAKE_REDIS=1`).
- Intérprete: **Python 3.12.3** (el `.venv` del repo principal, no un venv nuevo: no se reinstaló TF). Versiones: tensorflow 2.16.1, numpy 1.26.4, pandas 2.2.2, scikit-learn 1.4.2, fastapi 0.104.1, pytest 9.1.1 (coinciden con los pines; CI usa 3.11).

**Resultado: 91 passed, 29 failed, 59 errors, 11 skipped. El job `api` falla en un árbol limpio.**

| Archivo | Resultado |
|---|---|
| `test_auth_agente`, `test_config_aprendizaje_put`, `test_deploy_flags`, `test_drift_service`, `test_iam_providers`, `test_iam_service`, `test_notificaciones_smtp`, `test_reentrenamiento_backup`, `test_require_agent_key`, `test_scoring_reglas`, `test_eventos_recientes_explicacion` (1), `test_auditoria_api` (5 de 23), `test_aislamiento_postgres` (1 de 3) | pasan |
| `test_config_umbrales_put` | 14 failed |
| `test_auditoria_api` | 18 failed |
| `test_config_atomicidad` | 18 failed |
| `test_config_mensajes_niveles` | 6 failed |
| `test_aislamiento_postgres` | 2 failed (lanza un `pytest` hijo sobre `test_auditoria_api` + `test_config_umbrales_put`, que fallan igual) |
| `test_config_auth_y_validacion` | 118 errors (fallan en el fixture) |
| `test_cu04_aprendizaje`, `test_iam_eventos`, `test_score_confirmacion`, `test_eventos_recientes_explicacion` | 11 skipped (se saltean solos sin artefactos) |

Agent tests (4 archivos del job, `psutil` ya instalado): 23 passed.

**Explicación de la inconsistencia.** `test_config_umbrales_put.py`, `test_auditoria_api.py` y `test_config_atomicidad.py` **sí** disparan el `SystemExit(1)`: hacen `with TestClient(app)`, eso corre el `lifespan` (`api/app/scoring/main.py:72-91`), `load_artifacts()` levanta `FileNotFoundError` (`scripts/models/isolation_forest.joblib`) y el `lifespan` lo convierte en `raise SystemExit(1)`. Lo mismo hacen `test_config_mensajes_niveles.py` y `test_config_auth_y_validacion.py`. La premisa de `ci.yml` ("los 4 archivos ignorados son los que necesitan artefactos") es incompleta: necesitan artefactos esos 4 **más estos 5**. Además el comentario del CI dice que uno de los 4 ignorados aborta la sesión con `INTERNALERROR`; en esta corrida no hubo `INTERNALERROR`, pytest registró el `SystemExit` como failed/error por test (no se probó cada uno de los 4 ignorados por separado).
En el repo principal pasan porque `scripts/models/*` y los `.pkl` existen localmente (gitignored). Los tests nuevos no tienen ese problema (usan `create_scoring_app()` sin entrar al `with TestClient`).

**No se modificó `ci.yml` por este hallazgo** (fuera de alcance pedido). Opciones para otra sesión: sumar los 5 archivos a los `--ignore`, o hacer que esos tests parcheen `load_artifacts` como `test_deploy_flags.py`. No verificado en GitHub Actions real ni en Python 3.11/Linux.

## Parte B — M6 (RNF-03)

`api/app/scoring/auth.py`:
- Nuevo `_password_configurada(var, valor_ejemplo)`: devuelve la password de la env var, o `None` + `logger.warning` (nombra la env var, nunca el valor) si falta, está vacía o vale `admin`/`operador`.
- `authenticate()`: sin defaults en `os.getenv`; si `_password_configurada` da `None` devuelve `None` siempre (401 genérico en `/auth/login`, el motivo solo en el log). El chequeo de `SCORING_ADMIN_KEY`/`SCORING_API_KEY` ausente sigue únicamente bajo `strict_auth_enabled()`, como antes. `require_*`, tiers y X-API-Key no se tocaron. Docstrings actualizados; `logger` agregado al módulo.

Tests nuevos `api/tests/test_auth_login.py` (13 casos, no existía ninguno de `/auth/login`): sin env var → 401 (+ warning en log y la env var no aparece en la respuesta); env var igual al default → 401; env var propia → 200 con rol y key del tier, default y password incorrecta → 401; todo con `SCORING_STRICT_AUTH` ausente y `=1` (mismo resultado); usuario inexistente → 401.

Docs actualizados:
- `.env.example` (raíz): placeholders `TU_PASSWORD_ACA` en vez de `admin`/`operador` (con los valores viejos el login quedaría rechazado) y texto "obligatorias".
- `README.md`: `ADMIN_PASSWORD`/`OPERADOR_PASSWORD` en la lista de variables de la API.
- `infra/README.md`: fila de la tabla SSM.
- `CLAUDE.md`: nota en el bullet de auth fail-open.
- `docs/verificacion/00_resumen.md`: fila M6 marcada con lo resuelto y lo que sigue abierto.
- `docs/audit-github-actions.md`: filas de `ADMIN_PASSWORD`/`OPERADOR_PASSWORD`.
- `docs/analisis-integracion-iam.md` (sin trackear): línea del login.
- `api/.env.example` ya tenía placeholders (sin cambios).

No tocados, a propósito: `sesiones_N.md`, `docs/archivo/`, `docs/frontend/login_admin_gate_historia.md` y los informes fechados `docs/verificacion/02_cu02.md`, `docs/infra/revision_terraform_20260929.md`, `docs/api/hallazgos_api_5.md` (snapshots de un HEAD anterior; siguen diciendo "default admin/admin"). Frontend sin cambios → no se corrió `npm run build`.

## Parte C — comentarios (solo texto)
- `ci.yml`: Python 3.11 "el de la EC2 (`infra/user_data.sh.tftpl`)" (confirmado: `dnf install python3.11`); comentario de pins reemplazado por "ya están pineados en `api/requirements.txt`".
- `api/requirements.txt`: se quitó "sin CI".

## pytest `api/tests` en el repo principal (con artefactos)
- Antes: **199 passed** (22.4 s).
- Después: **212 passed** (17.9 s). Diferencia: +13 (los de `test_auth_login.py`), sin regresiones.
- Sin ejecutar: `scripts/run_regression_test.py` (no se tocó scoring), `agent/tests` completo, frontend.

## No verificado
- Corrida real en GitHub Actions (Python 3.11, Linux): todo lo de Parte A es local, Windows, Python 3.12.
- Cuál de los 4 `--ignore` originales produce `INTERNALERROR` en solitario.
- `.env` real de la raíz y SSM/EC2: si alguna instancia dependía del default `admin`/`operador`, su login ahora se rechaza (infra ya pide passwords reales).
