# Verificación pre-entrega E75

Fecha: 2026-10-10. Solo lectura: sin merges, commits ni push. El único archivo creado es este.

Referencias:
- Cifras declaradas: `informes_codigo_e75/21_cifras_finales.md`, §5. Se midieron sobre `e75/entrega` en `4b1c218`.
- Commit verificado: `e75/entrega` = `origin/e75/entrega` = `1cee548`. Desde `4b1c218` entraron dos commits, `f574a96` y `1cee548`, que tocan 4 archivos: `ci.yml`, `metricas_service.py`, `api/requirements.txt` y `test_gate_promocion.py`.
- Rama base: `main` = `origin/main` = `abb678e` ("Initial commit"). Se tomó como base por decisión del autor.

## 1. Ramas

| Afirmación | Encontrado | Coincide | Evidencia |
|---|---|---|---|
| Existe la rama `e75/cierre` | No existe ni en local ni en origin. La única rama remota con "cierre" en el nombre es `origin/feature/cierre-modelos` (`82c298c`), que no es ancestro de `e75/entrega` | No verificable | `git branch -a`; `git ls-remote --heads origin` → solo `refs/heads/feature/cierre-modelos` |
| Commits de `e75/entrega` adelante/atrás de la base | 290 adelante, 0 atrás | Sí (informativo) | `git rev-list --left-right --count main...e75/entrega` → `0 290` |
| Local y remoto sincronizados | `e75/entrega` = `origin/e75/entrega` = `1cee548` | Sí | `git rev-parse` |
| Conflictos previsibles al mergear en la base | Ninguno: `main` es ancestro de `e75/entrega`, así que el merge es fast-forward | Sí | `git merge-tree --write-tree --name-only origin/main e75/entrega` → rc=0, árbol `908c187`, sin conflictos |
| Archivos tocados en las dos ramas | 0: `main` no tiene commits propios desde el merge-base `abb678e` | Sí | `comm -12` de `git diff --name-only` sobre ambos lados → 0 |
| Estado de `e75/cierre` respecto de la base | — | No verificable | La rama no existe |

## 2. CI (`.github/workflows/ci.yml`)

| Afirmación | Encontrado | Coincide | Evidencia |
|---|---|---|---|
| Última corrida en `e75/entrega` | Run `38067001836`, push, 2026-10-10T16:16:38Z, resultado **success**, SHA `1cee54889290a256f8c4d4c6c16baccf01f3fb77` (HEAD actual) | Sí | `gh run view 38067001836 --json headSha,conclusion,jobs` |
| Job `frontend` | success | Sí | job `114256567980` |
| Job `api` | success. Pytest: 326 passed, 18 skipped. Los 4 tests del agente sin dependencia del SO: 25 passed. Coverage TOTAL: 78 % combinado | Sí | job `114256567906` |
| Job `agent-windows` | success. 177 passed. Cobertura: 89.34 % de líneas y 88.14 % combinada; mensaje `OK: cobertura de lineas 89.34 % (umbral 85.0 %)` | Sí | job `114256568023` |
| Job `infra` | success | Sí | job `114256567954` |
| Última corrida en `e75/cierre` | No hay corridas: la rama no existe | No verificable | `gh run list --workflow ci.yml --branch e75/cierre` → vacío |
| Dependencia de Parquet en los requisitos de la API | `pyarrow==16.1.0` | Sí | `api/requirements.txt:16` (comentario en `:15`) |
| Umbral de cobertura del job `api` = 74 % | `coverage report --include=... --fail-under=74`, sobre el combinado (líneas + ramas). `cobertura_lineas.py` corre con `--fail-under 0` y es solo informativo | Sí | `.github/workflows/ci.yml:93` y `:91-92` |
| Umbral de `agent-windows` = 85 % | `cobertura_lineas.py ... --fail-under 85`, sobre líneas | Sí | `.github/workflows/ci.yml:132-134` |
| El historial reciente del CI es verde | La corrida de `9667eff` falló porque faltaba pyarrow (corregido en `f574a96`). Las dos últimas corridas son success | Sí (informativo) | `gh run list --branch e75/entrega -L 3` |

## 3. Cifras del documento (con artefactos, local)

Cómo se midió: el mismo entorno aislado y los mismos `--include` de `scripts/cobertura_local.ps1`, con `.venv` (Python 3.12), artefactos de modelo presentes y `-p no:cacheprovider -W ignore`. La salida fue a un directorio temporal de la sesión para no escribir en `reports/`. El SHA medido es `1cee548`; `git status` quedó limpio.

| Afirmación | Encontrado | Coincide | Evidencia |
|---|---|---|---|
| 352 pruebas en la API | Se recolectan 353: 350 passed y 3 skipped. Los 3 skipped están en `test_paridad_features_v2.py:37/62/87` y saltan con "sin artifacts_v2/ o data/processed/" porque este checkout no tiene `artifacts_v2/`. La prueba número 353 es la que agregó `f574a96` en `test_gate_promocion.py`, después de la medición del informe | No (+1 prueba, 3 sin correr en este entorno) | pytest `-rs` sobre `api/tests` |
| 177 pruebas en el agente | 177 passed | Sí | pytest `agent/tests` |
| 529 en total | 530 recolectadas (353 + 177) | No (+1) | suma de las dos filas anteriores |
| Cobertura de líneas de la API: 93,9 % | 93,52 %: 2469 sentencias, 160 sin cubrir. El informe declara 2465 sentencias y 2315 cubiertas | No (−0,39 pp) | `cobertura_lineas.py` sobre el JSON de la API → `TOTAL 2469 160 93.52 91.84` |
| Cobertura de líneas del agente: 89,3 % | 89,34 % (1116 sentencias, 119 sin cubrir) | Sí | `TOTAL 1116 119 89.34 88.14`; el CI da el mismo valor |
| Cobertura líneas+ramas de la API: 92,4 % | 91,84 % | No (−0,59 pp) | ídem |
| Cobertura líneas+ramas del agente: 88,1 % | 88,14 % | Sí | ídem |
| Archivos de test: 35 en la API y 14 en el agente | 35 y 14 | Sí | `ls api/tests/test_*.py`, `ls agent/tests/test_*.py` |

Causa probable de la diferencia en la API (sin confirmar): la medición del informe tenía `artifacts_v2/` en disco, así que corrían los 3 tests de paridad v2, que ejercitan código del feature set v2. Además, `f574a96` sumó 4 sentencias a `metricas_service.py`. No se puede reproducir 93,9 % / 92,4 % sin `artifacts_v2/`.

## 4. CI sin artefactos

| Afirmación | Encontrado | Coincide | Evidencia |
|---|---|---|---|
| Se excluyen 4 archivos | 4 `--ignore`: `test_health_ready.py`, `test_historial_scores_explicacion.py`, `test_hybrid_service_backdated.py`, `test_reload_artifacts_endpoint.py` | Sí | `.github/workflows/ci.yml:75-78` |
| Se omiten 15 pruebas (informe 21: 328 passed + 15 skipped) | En el CI real de `1cee548` se omiten **18**: 326 passed + 18 skipped. La suma de recolectadas da 344 = 343 del informe + 1 test nuevo | No | Log del job `114256567906`. Desglose de skipped: `test_cu04_aprendizaje` 5, `test_iam_eventos` 3, `test_paridad_features_v2` 3, `test_e2e_pdp_pep` 2, `test_score_confirmacion` 2, y 1 cada uno en `test_config_auth_y_validacion`, `test_config_umbrales_put` y `test_eventos_recientes_explicacion` |
| Origen de la diferencia | En el CI los 3 tests de `test_paridad_features_v2.py` saltan siempre, porque no hay `artifacts_v2/`; 15 + 3 = 18. El informe 21 los contó como passed porque lo midió con `artifacts_v2/` local. `informes_codigo_e75/22_ci_fix.md:18` sí reporta 326 / 18 | — | `22_ci_fix.md:18` contra `21_cifras_finales.md:43` |

## 5. Restos

| Afirmación | Encontrado | Coincide | Evidencia |
|---|---|---|---|
| Sin TODO/FIXME en código versionado | Un solo TODO real: `# TODO: pinear las actions por SHA de commit mas adelante`. Los demás aciertos son la palabra "TODO" en mayúsculas dentro de docstrings (`run_regression_test.py`, `verify_hash_chain.py`, `ablacion_orden_lstm.py`), no marcadores | Sí, salvo 1 TODO (menor) | `.github/workflows/ci.yml:20` |
| Sin prints de debug | No hay `print(` en `api/app` ni en `agent` fuera de tests, ni `console.log`/`console.debug` en `frontend/src`, ni `breakpoint()`/`pdb` en `*.py`. Los `print` de `scripts/` son salida de CLI | Sí | `git grep` |
| Sin credenciales en archivos versionados | No aparecen AWS keys, `sk-`, `AIza`, `ghp_`, claves privadas ni URLs con password real. Las URLs con credencial que aparecen son de prueba (`postgresql://u:p@...invalid` en tests) o placeholders (`rediss://default:PASSWORD@ENDPOINT`). `frontend/.env.aws` solo tiene `VITE_API_URL=/api`. `infra/secrets.tf:57` usa el placeholder `PLACEHOLDER_CARGAR_MANUALMENTE` | Sí | `git grep` con patrones de secretos; `cat frontend/.env.aws` |
| `api/.env.example` sin claves | Solo placeholders: `tu_correo@<dominio>`, `tu_app_password_de_16_caracteres`, `TU_GEMINI_KEY_ACA` | Sí | `api/.env.example:13-21` |
| Hostname de infraestructura en docs | `caring-caiman-181890.upstash.io` aparece en la documentación. Es el endpoint, sin password | Sí (informativo) | `docs/api/dependencias_upstash_supabase.md:11` |
| Sin comentarios obsoletos del tipo "RF-21 sin implementar" | No aparece "RF-21 sin implementar": los comentarios de RF-21 dicen "implementado" (`config_store.py:21`, `artifacts.py:69,125`). Sí hay **dos comentarios obsoletos de otro tipo** (filas siguientes) | Parcial | `git grep -E "RF-?21"` |
| Docstring de `personal_baseline_service.py` | Dice "100% aditivo ... no participa todavia de risk_score_hibrido_dia ... queda para una fase futura no implementada". Es falso desde Fase 2a: el mismo módulo define `blend_con_personal`/`personal_risk_percentile` y `hybrid_service` los usa en el score | No (obsoleto) | `api/app/scoring/personal_baseline_service.py:4-7` |
| Comentario final de `ci.yml` | Dice "tests del agente (agent/tests) salvo los 4 archivos nuevos ...: el resto es Windows-only", dentro de "Fuera de alcance". El job `agent-windows` (`:112-139`) ya corre `agent/tests` completo | No (obsoleto) | `.github/workflows/ci.yml:156-157` |
| CLAUDE.md, sección "Testing y validación" | Dice 244 tests / 28 archivos en la API, 86 tests / 10 archivos en el agente, y un CI con los jobs frontend/api/infra. La realidad es 353 / 35 en la API, 177 / 14 en el agente, y 4 jobs que incluyen `agent-windows` | No (doc desactualizada) | `CLAUDE.md`, sección "Testing y validación" |

## 6. Demo (`informes_codigo_e75/19_demo_paso_a_paso.md`)

| Afirmación | Encontrado | Coincide | Evidencia |
|---|---|---|---|
| Existe `19_demo_paso_a_paso.md` | Existe en `e75/entrega` (81 líneas) | Sí | `informes_codigo_e75/19_demo_paso_a_paso.md` |
| `scripts/manage_agent_key.py alta <agent_id> --uid ... --label ...` / `revocar` | Existen los subcomandos `alta`/`revocar`; `--uid` es obligatorio y repetible; existe `--label` | Sí | `scripts/manage_agent_key.py:137,139,142` |
| `scripts/ensayo_demo_pep.py` termina con `OK … ciclo PDP->PEP cerrado` | El mensaje existe | Sí | `scripts/ensayo_demo_pep.py:300` |
| `infra\deploy\{prender,empaquetar_api,desplegar_api,instalar_caddy,desplegar_frontend,apagar,estado,revisar_gastos}.ps1` | Los 8 existen en `e75/entrega` | Sí | `git cat-file -e e75/entrega:<ruta>` |
| `desplegar_api.ps1 -Release <id>`, `instalar_caddy.ps1 -Email <mail>` | Los dos parámetros existen y son obligatorios | Sí | `desplegar_api.ps1:20`, `instalar_caddy.ps1:21` |
| Commit de referencia `e1e7450` | Existe y es ancestro de `e75/entrega` | Sí | `git merge-base --is-ancestor` |
| `/api/health/ready` | La ruta existe | Sí | `api/app/scoring/routes.py:705` |
| `python -m agent.main --uid --country --hora-simulada --api-url` / `--revert --protected-path` | Los 6 flags existen | Sí | `agent/main.py:85,89,91,100,121,126` |
| Mensajes "Agente PEP activo", "Circuit breaker ABIERTO", "ACL restaurada desde ...", "respaldo /remove:d" | Los 4 existen | Sí | `agent/main.py:269`, `agent/api_client.py:154`, `agent/enforcement.py:240`, `agent/enforcement.py:223` |
| `scripts/demo_exfil.py --ciclos --pausa --vpn --vpn-desde-ciclo --no-notify --api-url` | Los 6 flags existen | Sí | `scripts/demo_exfil.py:155,156,158,160,166,168` |
| El agente mata procesos con el marcador `demo_exfil` | `DEFAULT_PROCESS_MARKERS = ("demo_exfil",)` | Sí | `agent/config.py:56` |
| `POST /api/usuarios/demo-pfi/reset` con admin key | La ruta existe con `require_admin_key` | Sí | `api/app/scoring/routes.py:306` |
| Host `3-147-149-208.sslip.io`, valor SSM de admin key, resultado en vivo (crítico, 97,06) | Depende de la nube y de la IP pública del momento | No verificable | Fuera del repo |

## Discrepancias, por gravedad

1. **Alta: no existe la rama `e75/cierre`**, ni en local ni en origin, así que no se pudo comparar ni ver su CI. Si el documento la nombra, hay que corregir el nombre (¿`feature/cierre-modelos`? Esa rama no está mergeada en `e75/entrega`) o crearla.
2. **Media: las pruebas omitidas en el CI sin artefactos son 18, no 15.** El CI real de `1cee548` da 326 passed + 18 skipped; los 3 extra son `test_paridad_features_v2.py`, que en el CI salta siempre. El informe 21 (`:43`) declara 328 / 15; el informe 22 (`:18`) ya tiene 326 / 18. Los 4 archivos excluidos sí coinciden.
3. **Media: la cobertura de la API no se reproduce.** Da 93,52 % de líneas y 91,84 % combinada, contra 93,9 % y 92,4 % declarados; hay 2469 sentencias contra 2465. Causa probable: falta `artifacts_v2/` en este checkout (3 tests skipped) y `f574a96` es posterior a la medición. Para sostener 93,9 / 92,4 hay que volver a medir con `artifacts_v2/` en `1cee548`. Si no, conviene citar el SHA medido (`4b1c218`).
4. **Baja: el conteo de pruebas cambió.** La API tiene 353 pruebas, no 352, por el test agregado en `f574a96`, y el total es 530, no 529. El agente (177) coincide.
5. **Baja: hay comentarios obsoletos en el código.** El docstring de `api/app/scoring/personal_baseline_service.py:4-7` dice que el baseline no participa del score, lo que es falso desde Fase 2a. El comentario de `.github/workflows/ci.yml:156-157` presenta `agent/tests` como fuera de alcance, cuando `agent-windows` ya lo corre.
6. **Baja: la sección "Testing y validación" de `CLAUDE.md` está desactualizada** (244 / 86 tests, 28 / 10 archivos, CI de 3 jobs).
7. **Menor: queda un TODO** en `.github/workflows/ci.yml:20` (pinear las actions por SHA).

Sin hallazgos en credenciales, prints de debug ni comandos de la demo.
