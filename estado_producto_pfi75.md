# Estado del producto para la entrega 75 % del PFI

> Relevamiento de **solo lectura** sobre la rama `analysis/estado-producto-pfi75` (creada desde `docs/d10-hu07`, HEAD `34e20aa`, 2026-10-04). No se ejecutó la API, los tests, terraform ni nada que escriba en Redis/Postgres.
> **[V]** = verificado leyendo código o el docx en esta sesión. **[I]** = inferido, o tomado de un documento del repo (`docs/verificacion/`, `CLAUDE.md`, `infra/README.md`) sin contrastarlo con código vivo.
> Las líneas citadas son las de HEAD. `CLAUDE.md` cita líneas viejas en varios puntos (ver sección final).

---

## 1. Requerimientos

**Fuente:** `docs/requerimientos/Requerimientos_CasosDeUso_HistoriasUsuario_v7.docx` es el único .docx de la carpeta. No existe archivo "v7.1": la portada dice "Versión 7.1 — 3 de octubre de 2026" [V]. Se contrastó con `docs/verificacion/00_resumen.md` (consolidado al HEAD `c831a6e`, anterior a los fixes A1/A2) [V].

### 1.1 Numeración respecto del documento del 50 %

| Concepto | Esquema del 50 % | Docx actual [V] | Sobran |
|---|---|---|---|
| RF | RF-01..RF-27 | RF-01..RF-30 | RF-28, RF-29, RF-30 (IAM) |
| RNF | RNF-01..RNF-12 | RNF-01..RNF-13 | RNF-13 (TLS) |
| HU | HU-01..HU-14 | HU-01..HU-16 | HU-15 (explicación por día cerrado), HU-16 (IAM) |
| CU | — | CU-01..CU-04 | — |

HU-14 es el login/gate del dashboard y se traza a RNF-03. RF-18 a RF-22 (CU-03) y HU-08 a HU-10 quedaron fuera de `docs/verificacion`.

Resumen declarado por el docx (línea 606 del texto extraído) [V]: **30 RF, 28 Implementado y 2 Parcial (RF-02, RF-21). 13 RNF, 5 Implementado, 5 Parcial (RNF-03, 05, 06, 09, 11), 1 No implementado (RNF-13), 2 No verificable (RNF-01, 02).**

### 1.2 Tabla RF

"Verificado" parte de `00_resumen.md` §1, con RF-09 y RF-10 ajustados porque A1 y A2 ya están aplicados. Evidencia `[V]` = línea leída en esta sesión; `[I]` = del resumen.

| ID | Descripción corta | Estado verificado | Evidencia |
|---|---|---|---|
| RF-01 | Agente recolecta metadatos sin contenido | Implementado | `agent/collectors.py:8-17,484-498` [V] |
| RF-02 | Envío autenticado con key por agente + buffer | **Parcial** (sin TLS; key no ligada a `agent_id`) | `api/app/scoring/auth.py:106-126` [V] |
| RF-03 | Score híbrido IF+LSTM (50/50 o solo IF) | Implementado | `hybrid_service.py:136,154` [V]; `coverage.py` |
| RF-04 | Decay temporal (al cerrar el día) | Implementado | [I] |
| RF-05 | Nivel por umbrales | Implementado | [I] |
| RF-06 | Regla de piso (OR de los dos modelos) | Implementado | [I] |
| RF-07 | `accion_id` en la respuesta | Implementado | [I] |
| RF-08 | Catálogo de 6 acciones | Implementado | `config_store.py:139-145` [V] |
| RF-09 | Estado vigente, eventos recientes e historial diario con explicación | Implementado (cerrado por A1, `5758980`) | `hybrid_service.py:437`, `schemas.py:177-179`, `UserDetailPage.tsx:165` [I, del agente 1] |
| RF-10 | Ejecución local + confirmación a la API | Implementado (cerrado por A2, `e0995cb`); M7 abierto | `routes.py:252-256`, `UserScoreCard.tsx:23-26` [I] |
| RF-11 | Revertir enforcement | Implementado (M3 abierto) | `enforcement.py:201` [V] |
| RF-12 | Editar umbrales | Implementado | [I] |
| RF-13 | 3 a 6 niveles | Implementado con límites (sin UI para agregar/quitar) | `config_store.py:70-96` [I] |
| RF-14 | Acción por nivel | Implementado | [I] |
| RF-15 | Niveles que notifican + debounce (env var, no runtime) | Implementado | [I] |
| RF-16 | Listado y detalle de usuarios | Implementado | `UsersListPage.tsx:80,101` [I] |
| RF-17 | Auditoría append-only (log, no versionado) | Implementado | `routes.py:165` [I] |
| RF-18 | Periodicidad y ventana horaria | Implementado. El docx dice "la ventana horaria es informativa": **está desactualizado**, el scheduler la aplica (`reentrenamiento_scheduler.py:144`) | [V] |
| RF-19 | Captura de eventos crudos | Implementado | `history_store.py:403` [V] |
| RF-20 | Disparador del pipeline | Implementado | `reentrenamiento_scheduler.py:244-269` [V] |
| RF-21 | Comparación de métricas + hot-swap | **Parcial** (promoción con modelo genuinamente nuevo sin ejercitar) | `metricas_service.py:93` [V] |
| RF-22 | Log de reentrenamientos | Implementado | `history_store.py:230,256` [V] |
| RF-23 | Alta implícita | Implementado | [I] |
| RF-24 | Umbral de aprendizaje configurable (default 20, 1–1000) | Implementado | `routes.py:555,560` [V] |
| RF-25 | Atenuar solo `accion_id`, salvo recurso sensible | Implementado | [I] |
| RF-26 | Badge de aprendizaje | Implementado | `AprendizajeThresholdForm.tsx` [V] (existe) |
| RF-27 | Transición automática | Implementado | [I] |
| RF-28 | Adaptador IAM Mock/Keycloak/none | Implementado; Keycloak **sin corrida real** | `iam_providers.py:38,60,141,175` [V] |
| RF-29 | Cache IAM 30 min + fail-safe + cache de fallas 60 s | Implementado | `iam_service.py:64` [V] |
| RF-30 | Rol/departamento en la respuesta del evento | Implementado | `hybrid_service.py:455-458` [I] |

### 1.3 Tabla RNF

| ID | Estado verificado | Nota |
|---|---|---|
| RNF-01 | No verificable | Sin umbral ni benchmark (sección 7) |
| RNF-02 | No verificable | Sin medición de CPU/mem (sección 7) |
| RNF-03 | Parcial | 14 rutas de escritura, 13 con auth + `/auth/login`; fail-open sin keys; key en `sessionStorage` [I] |
| RNF-04 | Implementado | Fallback de 4 niveles en el agente si falta `accion_id` (`enforcement.py:63-65,128-133`) [V] |
| RNF-05 | Parcial (docx lo declara Parcial) | Descarte por TTL 3 h, tope 20 000, `Debouncer`; M5 abierto |
| RNF-06 | Parcial | `terminar_procesos` irreversible |
| RNF-07 | Implementado | Config en Redis leída por evento |
| RNF-08 | Implementado | Con las observaciones de privacidad de RF-01 |
| RNF-09 | Parcial | Hash chain sin test pytest ni inmutabilidad; `EventoIn` sin `extra="forbid"` (`schemas.py:21-30`) [V] |
| RNF-10 | No verificado | Fuera del alcance de `docs/verificacion` |
| RNF-11 | Parcial | XAI solo IsolationForest (`explainability.py:35-52`) [V] |
| RNF-12 | Implementado | Solo Windows |
| RNF-13 | No implementado | TLS |

### 1.4 HU

| HU | Estado | Nota |
|---|---|---|
| HU-01..HU-04 | Cumplen | HU-02 c3 se cumple con OR; HU-03/04 dependen de `icacls` real (manual) |
| HU-05 | Cumple (c2 cerrado por A1) | |
| HU-06, HU-07, HU-11..HU-16 | Cumplen | HU-07 ya dice "con qué nivel de clave"; Keycloak real sin verificar (HU-16) |
| HU-08..HU-10 | No verificadas | CU-03 |

### 1.5 Hallazgos A/M, D y C

| Ítem | Estado hoy | Evidencia |
|---|---|---|
| A1 explicación en eventos recientes | **Cerrado** (`5758980`) | `hybrid_service.py:437`, `schemas.py:177-179` |
| A2 última confirmación expuesta | **Cerrado** (`e0995cb`) | `routes.py:252-256`, `schemas.py:110-113` |
| M1 `agent_id` no validado contra la key | **Abierto** [V] | `auth.py:106-126`; `agent_id` solo aparece en `auth.py` dentro de `api/app/scoring/` |
| M3 `/remove:d` borra todas las ACE de denegación | **Abierto** [V] | `agent/enforcement.py:201` |
| M4 `EventoIn` sin `extra="forbid"`, hash chain sin test | **Abierto** [V] | `schemas.py:21-30` |
| M5 con breaker abierto los eventos nuevos siguen haciendo POST | **Abierto** | `agent/main.py:283-295` [I] |
| M6 passwords por defecto | **Cerrado en lo del rechazo** (`56fa25c`); fail-open sin keys y key en bundle siguen | `auth.py:155,169` [V] |
| M7 fallo al guardar suspensión sale como `ejecutado` | **Abierto** | `enforcement.py:331-336` [I] |
| D1..D27 | **Aplicados** en el texto del docx (D10 también, `34e20aa`); la portada ya dice 7.1 | [V, por texto] |
| D28 (nota de prioridades RF-01..RF-17 en Anexo B) | **Sin aplicar** | docx línea 628 [V] |
| C1..C12 | Resueltos por texto | [I] |
| C13 (IAM en CU-01) | **Sin aplicar**: el paso 4 de CU-01 no menciona IAM | docx CU-01, líneas 279-296 [V] |
| C14 (sesión = gate de UI, API valida la key) | **Sin aplicar**: CU-02 3a sigue igual | docx [V] |
| C15 (prioridades RF-16 / RF-06) | **Sin aplicar** | = D28 |

---

## 2. Funcionalidades post-50 %

Todas implementadas [V]. "Test" significa que hay un archivo que cubre el tema, no que pase (no se corrió la suite).

| Funcionalidad | Archivos principales | Test |
|---|---|---|
| Baseline personal (Welford + blend) | `personal_baseline_service.py:20,28,76,89`; `hybrid_service.py:123-126,339-366`; `redis_state.py:182,195` | **Sin test directo** (`grep` en `api/tests` sin resultados) |
| Alerta de drift | `drift_service.py:62`; `history_store.py:300`; `routes.py:512` (`GET /config/drift-alerts`); `sql/004` | `test_drift_service.py` |
| `eventos_crudos` + hash chain | `history_store.py:403`; trigger `sql/007_add_hash_chain_eventos_crudos.sql:80,118-123`; `scripts/backfill_hash_chain.py`, `verify_hash_chain.py` | Solo ensayos manuales en `scripts/ensayo_*hash_chain.py`; sin pytest de `compute_row_hash` |
| Scheduler + `comparar_y_promover` + `metricas_modelo` + `historial_reentrenamientos` | `reentrenamiento_scheduler.py:97,178,217,244,269`; `metricas_service.py:63,93`; `sql/003`, `sql/006`; arranque en `main.py:46,73` | Parcial: `test_reentrenamiento_backup.py` (con `comparar_y_promover` simulado) |
| Ventana horaria | `reentrenamiento_scheduler.py:144`; `config_store.py:223,230`; `routes.py:445-475` | Sin unit de `_dentro_de_ventana` |
| Umbral de aprendizaje configurable | `routes.py:555,560`; `config_store.py` (default 20) | `test_config_aprendizaje_put.py`, `test_cu04_aprendizaje.py` |
| Niveles configurables 3–6 | `schemas.py:188-235`; `config_store.py:70-117`; `routes.py:403` | `test_config_umbrales_put.py`, `test_config_mensajes_niveles.py` |
| Adaptador IAM (`IAM_PROVIDER` = `none`/`mock`/`keycloak`) | `iam_providers.py:38,60,141,175,180`; `iam_service.py:64`; `iam_mock/main.py` | `test_iam_providers.py`, `test_iam_service.py`, `test_iam_eventos.py` |
| `explicacion` en `historial_scores` | `explainability.py:35`; `history_store.py:68-102,162`; `routes.py:342` | `test_historial_scores_explicacion.py` (**excluido del CI**), `test_eventos_recientes_explicacion.py` |
| Validación de esquema | `schemas.py:21-69` (`EventoIn`: ventana −90 d/+5 min, uid sin control ni prefijos reservados) | Parcial; sin test dedicado de `EventoIn` |
| Keys por agente + circuit breaker | API: `auth.py:67,79,106`, `sql/008`, `scripts/manage_agent_key.py`. Agente: `api_client.py:59-67,116` | `test_auth_agente.py`, `test_require_agent_key.py`, `agent/tests/test_circuit_breaker.py` (**no corre en CI**) |
| `/health/metrics` | `routes.py:705-713`; `hybrid_service.py:53-74` (deque `maxlen=100`, en memoria) | **Sin test** |
| Login admin/operador | `routes.py:719`; `auth.py:155,169`; `frontend/src/pages/LoginPage.tsx` | `test_auth_login.py` |

Tamaño de la suite por conteo de `def test_` [V]: **129 en `api/tests` (26 archivos) y 75 en `agent/tests` (11 archivos)**. Esto no coincide con los 220 y 86 que cita `00_resumen.md`/`CLAUDE.md`: esos son tests **ejecutados** (la parametrización multiplica los casos). No se pudo reproducir la cifra sin correr pytest.

---

## 3. Inventario técnico

### 3.1 Python y librerías

| Entorno | Versión [V] |
|---|---|
| `.venv` local (`.venv/pyvenv.cfg`) | **3.12.3** |
| CI (`ci.yml:49`) | 3.11 |
| EC2 (`infra/user_data.sh.tftpl:71`) | 3.11 |
| `Dockerfile.api:18`, `Dockerfile.ml_core:1` | 3.11-slim |
| `Dockerfile.reentrenamiento:24` | 3.12-slim |

No hay una versión única: desarrollo en 3.12, despliegue y CI en 3.11.

`api/requirements.txt` **pinea todo con `==`** [V]: fastapi 0.104.1, uvicorn[standard] 0.24.0, sqlalchemy 2.0.52, psycopg2-binary 2.9.9, redis 5.0.0, pydantic 2.4.2, scikit-learn 1.4.2, **tensorflow 2.16.1**, pandas 2.2.2, numpy 1.26.4, scipy 1.13.0, joblib 1.4.2, requests 2.34.2, pytest 9.1.1, httpx 0.25.1. Esto contradice a `CLAUDE.md` y a `00_resumen.md` §8, que dicen que TF/numpy no están pineados.

Otros [V]: `agent/requirements.txt` con `>=` (requests ≥2.32, psutil ≥7.0, python-dotenv ≥1.0); `ml_core/requirements.txt` con scikit-learn 1.3.2 y numpy 1.24.3 (distintos de la API); `iam_mock` con fastapi 0.104.1. Frontend (`package.json`, rangos `^`): react 19.2, react-router-dom 7.18, @tanstack/react-query 5.101, recharts 3.9, zod 4.4, vite 8.1, typescript ~6.0, tailwindcss 4.3. Versiones exactas instaladas del frontend: [I] (no se leyó `package-lock.json`).

### 3.2 Endpoints de la API: 31 [V]

Todos en `api/app/scoring/routes.py`. Niveles: **público**, **dashboard** = `require_api_key` (acepta key de dashboard o admin), **admin** = `require_admin_key`, **agente** = `require_agent_key`. Sin keys configuradas la API es fail-open (con `SCORING_STRICT_AUTH=1` devuelve 503).

| Método | Ruta | Auth | Línea |
|---|---|---|---|
| POST | `/eventos` | agente | 180 |
| GET | `/usuarios/{uid}/score` | dashboard | 201 |
| POST | `/usuarios/{uid}/confirmar-accion` | agente | 260 |
| POST | `/usuarios/{uid}/reset` | admin | 285 |
| DELETE | `/usuarios/{uid}` | admin | 292 |
| POST | `/admin/reload-artifacts` | admin | 314 |
| GET | `/usuarios/{uid}/eventos-recientes` | dashboard | 333 |
| GET | `/usuarios/{uid}/historial` | dashboard | 342 |
| GET | `/usuarios/historial` | dashboard | 363 |
| GET | `/usuarios` | dashboard | 371 |
| GET / PUT | `/config/umbrales` | dashboard / admin | 397 / 403 |
| GET / PUT | `/config/acciones` | dashboard / admin | 429 / 434 |
| GET / PUT | `/config/reentrenamiento` | dashboard / admin | 445 / 454 |
| POST / GET | `/config/reentrenamiento-log` | admin / dashboard | 478 / 491 |
| GET | `/config/drift-alerts` | dashboard | 512 |
| GET / PUT | `/config/eventos` | dashboard / admin | 538 / 543 |
| GET / PUT | `/config/aprendizaje` | dashboard / admin | 555 / 560 |
| GET / PUT | `/config/notificaciones` | dashboard / admin | 576 / 581 |
| POST / GET | `/config/auditoria` | admin / dashboard | 594 / 604 |
| GET | `/health` | público | 660 |
| GET | `/health/ready` | público (503 si no está listo) | 684 |
| GET | `/health/metrics` | dashboard | 705 |
| POST | `/auth/login` | público (usuario + password) | 719 |

Además FastAPI expone `/docs`, `/redoc` y `/openapi.json` salvo `SCORING_DISABLE_DOCS=1` (`main.py:118-126`) [V]; la EC2 lo desactiva.

### 3.3 Frontend: 8 rutas, 8 páginas [V]

`frontend/src/App.tsx:95-118`. Pública: `/login`. Protegidas: `/` (`UsersListPage`), `/usuarios/:uid` (`UserDetailPage`), `/historial`, `/alertas`, `/umbrales`, `/auditoria`, `/salud`.

### 3.4 Dependencias externas

| Dependencia | Uso | Evidencia |
|---|---|---|
| Gemini | Opcional, con fallback mecánico, para redactar el correo | `notifications.py:51-52,206` [V] |
| SMTP | Opcional; sin `SMTP_HOST` solo loguea | `notifications.py:44,287-298` [V] |
| Upstash Redis | Estado vivo; se usa por `REDIS_URL` con el cliente `redis` estándar. Las variables `UPSTASH_REDIS_REST_*` no las lee ningún código Python | `redis_state.py:26` [V]; `scripts/generar_word_migracion_upstash.py:166` |
| Supabase (Postgres) | Historial; `SUPABASE_DB_URL`; RLS sin políticas | `history_store.py:20,43-52` [V] |
| AWS | Solo infraestructura (Terraform); el código de la API no importa `boto3` | `infra/*.tf` [V] |
| Keycloak | Opcional (`IAM_PROVIDER=keycloak`), sin corrida real | `iam_providers.py:80-83,115,152` [V] |

---

## 4. Despliegue

### 4.1 Terraform (`infra/`) [V por lectura, apply no ejecutado]

- **Red/cómputo:** `aws_security_group.api` (`main.tf:29`, ingress solo desde la prefix list de CloudFront), `aws_instance.api` (`main.tf:69`, IMDSv2 obligatorio, gp3 cifrado), `aws_eip` + asociación, `aws_ec2_instance_state.api`, bucket de deploy.
- **IAM/secretos:** rol, política e instance profile con SSM core (`iam.tf`); `aws_ssm_parameter.this` (`secrets.tf:42`).
- **Frontend:** bucket S3 privado con OAC, dos CloudFront Functions y la distribución (`frontend.tf:8-131`).
- Defaults: `t3.small`, 30 GB, `us-east-2`, puerto 8001.
- **Estado real [I, de `infra/README.md`]:** hubo un apply parcial. Existen la EC2 (hoy `t3.micro`, **apagada**), la EIP, los buckets, el rol y 11 parámetros SSM. **CloudFront no se creó** (la cuenta requiere habilitación de soporte de AWS). No se consultó AWS.

### 4.2 Cómo corre cada componente

| Componente | Hoy | Evidencia |
|---|---|---|
| API en AWS | Nativa en EC2 (Amazon Linux 2023): Python 3.11, venv `/opt/scoring`, systemd, uvicorn :8001. **Sin Docker.** Deploy por S3 + SSM; sin SSH | `user_data.sh.tftpl` [V] |
| API local | `uvicorn` nativo; el agente apunta a `http://127.0.0.1:8001` | `agent/config.py:52` [V] |
| Agente | Nativo en Windows (`icacls`, `psutil`); nunca en contenedor | `docker-compose.yml:24-26` [V] |
| Frontend | Vite dev server en local; S3 + CloudFront previsto, no desplegado | [I] |
| Redis / Postgres | Externos (Upstash / Supabase) | [V] |
| Reentrenamiento | Subprocesos de SO desde la API (`jupyter nbconvert`), o `scripts/run_reentrenamiento_task.py` | [V] |

### 4.3 Docker

`docker_config/` **no se usa y probablemente no funciona tal cual [I]** (no se ejecutó). Razones verificadas en archivo: manda `VITE_SCORING_API_KEY`, variable retirada del código (`docker-compose.yml:51`); trae `HMAC_SECRET_KEY` y `ANONYMIZATION_SALT` hardcodeados (`:12-13`) para módulos eliminados; la API necesita artefactos de modelo montados como volúmenes. `Dockerfile.api` está bien armado (`python:3.11-slim`, `SCORING_REPO_ROOT=/app`) y `CLAUDE.md` documenta paridad numérica contra el venv local [V por lectura, I por la paridad]. `CLAUDE.md` declara Docker "deprioritizado".

### 4.4 CI (`.github/workflows/ci.yml`) [V]

- Se dispara en `push` y `workflow_dispatch`; **no hay `pull_request`**. Permisos de solo lectura.
- `frontend`: Node 24, `npm ci`, `lint`, `build` (`VITE_API_URL=/api`).
- `api`: Python 3.11, `pytest api/tests` con `SCORING_FAKE_REDIS=1`, **ignorando 4 archivos** que necesitan artefactos de modelo (`test_health_ready`, `test_historial_scores_explicacion`, `test_hybrid_service_backdated`, `test_reload_artifacts_endpoint`), más **4 archivos de `agent/tests`** sin dependencia del SO (`test_no_reversible`, `test_confirmacion_estado`, `test_event_buffer_oserror`, `test_event_factory_contract`).
- `infra`: Terraform 1.16.4, `fmt -check`, `init -backend=false`, `validate`.
- Deliberadamente fuera: `scripts/` (incluido `run_regression_test.py`), `ml_core`, `iam_mock`, `terraform plan/apply`, deploy.

---

## 5. Mapeo agente → esquema del modelo

**Contrato:** `EventFactory.build` (`agent/collectors.py:484-498`) [V] arma `id` (contador), `time` (ISO con `Z`), `uid` (host+usuario), `uidType` fijo `"name"` (el comentario `:488` advierte que `"ipaddress"` haría que el motor descarte el evento), `type`, `params` (`{**signal.params, "agent_id"}`), `location={"countryCode": ...}`, `role=None` e `isLocalIP`. El receptor es `EventoIn` (`schemas.py:21-30`), que acepta cualquier clave en `params`.

| Señal del SO | `type` enviado | Colector | `params` |
|---|---|---|---|
| Archivo creado | `file_created` | `FileCollector.poll`, `collectors.py:179-182` | `{file}` |
| Archivo modificado | `file_written` | idem | `{file}` |
| Archivo renombrado | `file_renamed` | `_pair_renames`, `:194-208` (alta + baja del mismo tamaño) | `{file, anterior}` |
| Archivo borrado | `file_deleted` | `:180` | `{file}` |
| Proceso iniciado / terminado | `app_enabled` / `app_disabled` | `ProcessCollector.poll`, `:286-300` | `{process}` |
| Proceso vigilado (compresores, nube, FTP, email) | `app_enabled` / `app_disabled` | `AppAccessCollector`, `:376-390` | `{process, categoria: "app_vigilada"}` |
| Conexión saliente | `public_share_accessed` | `NetworkCollector.poll`, `:450-466` | `{pid, ip_remota, puerto_remoto}` |
| Arranque / parada del agente | `login_successful` / `logout_occured` | constantes `:67-68`, uso en `main.py` | — |

Constantes y docstring del mapeo: `collectors.py:8-17,60-68`. El vocabulario del modelo (`data/feature/type_encoding.pkl`) tiene **44 tipos** de CLUE-LDS (colaboración de archivos tipo Nextcloud); los 9 que usa el agente están todos dentro. **Ninguno es nativo de proceso o red**: `app_*` existe en el dataset con semántica de aplicación Nextcloud, y `public_share_accessed` es una aproximación semántica explícita para red (`collectors.py:24-30`). Es una decisión de diseño documentada, no un mapeo natural.

**Qué consume el modelo** [V]:
- LSTM (`features.py:19-22,59-98`): `type_encoded`, `hour_sin/cos`, `dow_sin/cos`, `time_delta_sec`, `country_changed`, `type_changed`. **No usa `params`, `isLocalIP` ni `role`.** Un `type` fuera del vocabulario da `type_encoded=None` y se descarta.
- IsolationForest (`features.py:25-28`): `n_events`, `n_distinct_types`, `n_distinct_countries`, `n_file_events`, `n_login_events`, `avg_hour`, `off_hours_ratio`, `type_entropy`.
- `FILE_EVENT_TYPES = {file_accessed, file_written, file_created}` y `LOGIN_EVENT_TYPES = {login_attempt, login_successful, login_failed}` (`features.py:15-16`): `file_renamed`, `file_deleted` y `app_*` **no suman a `n_file_events`**; `app_*` no suma a ninguno de los dos conteos.
- `isLocalIP` (`collectors.py:580-601`) describe el **host** (True si alguna interfaz IPv4 es RFC1918, y True si no puede enumerar), no la IP remota de la conexión.

---

## 6. Mapeo nivel → acción

| Fuente | `bajo` | `medio` | `alto` | `critico` | Evidencia |
|---|---|---|---|---|---|
| Default en código (`ACCIONES_DEFAULT`) | alertar | alertar | **terminar_procesos** | terminar_y_denegar | `config_store.py:146-151` [V] |
| Runtime (Redis `scoring:config:acciones`) | alertar | alertar | **alertar** | terminar_y_denegar | `CLAUDE.md` [I]: **no se consultó Redis** |
| Fallback del agente si falta `accion_id` | — | — | termina procesos (`NIVEL_TERMINAR_PROCESO="alto"`) | deniega carpeta (`NIVEL_DENEGAR_CARPETA="critico"`) | `enforcement.py:63-65,128-133` [V] |

Consecuencias para CU-01: el mapeo vigente en operación es el de Redis, pero un reset de Redis volvería al default de código (`alto→terminar_procesos`). Con `accion_id` presente el agente ejecuta directo (`enforcement.py:135-148`). `alertar` y `notificar_admin` no hacen nada en el agente; el correo lo decide `notif_niveles`. En aprendizaje (`total_events < umbral`, default 20) la acción se atenúa a `alertar` salvo eventos de recurso sensible (`hybrid_service.py:84-98`) [V por el agente 3].

---

## 7. Limitaciones vigentes

| Tema | Estado | Evidencia |
|---|---|---|
| **TLS agente↔API** | El default del agente es `http://127.0.0.1:8001` [V]. En AWS, según `infra/README.md` [I], iría TLS agente→CloudFront y HTTP CloudFront→EC2:8001; como CloudFront no se creó, **hoy no hay TLS en ningún tramo desplegado**. RNF-13 "No implementado"; RF-02 Parcial | `agent/config.py:52` |
| **RNF-01** | **Sin umbral definido** en el docx ni en el código: No verificable. `00_resumen.md` §5 propone p95 ≤ 500 ms y p99 ≤ 1 s sin respaldo empírico. `/health/metrics` devuelve `muestras`, `promedio_ms`, `p95_ms` de `process_event()` sobre una ventana de las **últimas 100 muestras en memoria** (se pierde al reiniciar; `None` con <2 muestras). Mide latencia interna de scoring, **no** la latencia HTTP extremo a extremo | `routes.py:705-713`, `hybrid_service.py:53-74` [V] |
| **RNF-02** | **No hay ninguna medición de CPU/memoria del agente** en el código ni en los docs de resultados. No verificable (el docx ya lo marca así) | [V por ausencia] |
| **`--revert` con exit 0** | **Corregido** [V]: `agent/main.py:319-339` devuelve `0` solo si `revert_outcome.ok and resume_outcome.ok` y falla con `1` ante scope inválido (commits `91047bc`, `b31c7e9`, `daff5d2`, con test). **M3 resuelto en `e75/revert-acl`** (`informes_codigo_e75/13_revert.md`): la reversión restaura la ACL previa desde `acl_backup.txt` (`icacls /save` y `/restore`); `/remove:d` queda solo como respaldo explícito (log `WARNING`). Sin verificar con `icacls` real. `terminar_procesos` no es reversible; el aviso es genérico | |
| **XAI del LSTM** | **No existe.** `explicar_features` explica solo IsolationForest (z-score del scaler, top-3 con \|z\| ≥ 1); un score empujado por el LSTM no identifica ninguna feature. `explicacion` es `None` si `sin_score` o `uidType=ipaddress` | `explainability.py:35-52` [V] |
| **RMS de `personal_risk`** | `_rms_percentile` hace RMS de z-scores y lo pasa por la CDF normal de dos colas: sesgo estructural hacia percentiles altos (usuarios inmaduros ~78/100 en comportamiento típico; maduros ~51/100; simulación Monte Carlo ~66/100). Decisión del autor: **documentar, no rediseñar** (5 sesiones de diagnóstico) | `personal_baseline_service.py:64-73` [V]; `CLAUDE.md` [I] |
| **Cold-start** | Cobertura parcial hasta cerrar un chunk LSTM de 50 eventos: ahí el score es 100 % IsolationForest y al cerrar salta a 50/50 en un solo evento. Sobre 291 uids (8,49 M eventos) el 80,4 % cierra el primer chunk (mediana ~8 días, p90 ~85 días) y **el 19,6 % nunca lo cierra** (todos por tener <50 eventos totales). El umbral de aprendizaje (20) es independiente: un usuario puede salir de aprendizaje y seguir en cobertura parcial | `hybrid_service.py:136,154`; `coverage.py`; `CLAUDE.md` / `lstm_chunk1_timing_20260927.md` [I] |
| **Otras del agente** | El sondeo puede perder operaciones que ocurren y se deshacen entre ciclos; lecturas de archivo no generan señal; un navegador ya abierto al arrancar el agente no genera `app_enabled`; M5 (con breaker abierto, los eventos nuevos siguen haciendo POST y con buffer lleno se descarta el **nuevo**) | docstring de `collectors.py`; `agent/main.py:283-295` [I] |
| **Auth** | Fail-open sin keys; key de admin en `sessionStorage`/bundle; M1: cualquier agent key opera sobre cualquier `uid` | `auth.py:100-126` [V] |

---

## Afirmaciones del documento del 50 % que hoy son falsas o quedaron viejas

No se encontró en el repo el documento formal del 50 % (solo `docs/archivo/demo_50/` y `docs/archivo/auditoria_demo_50.md`). La lista sale de lo que el repo prueba que cambió desde entonces; contrastar contra el texto del documento formal.

1. **Totales:** "RF-01..RF-27 / RNF-01..RNF-12 / HU-01..HU-14" → hoy RF-01..30, RNF-01..13, HU-01..16.
2. **`agent/main.py --revert` devuelve 0 aunque falle** → corregido (`main.py:319-339`).
3. **A1 (explicación por evento) y A2 (confirmación de acción) abiertos** → cerrados (`5758980`, `e0995cb`). `00_resumen.md` también quedó viejo en ese punto.
4. **Estado de RF-09 y RF-10 como "Parcial"** (según `00_resumen.md`) → Implementado; el docx ya los marca así.
5. **Ventana horaria "informativa" (RF-18, docx línea 137)** → el scheduler la aplica (`reentrenamiento_scheduler.py:144`).
6. **Reentrenamiento manual / sin job periódico** → existe `loop_reentrenamiento_periodico` (`main.py:46,73`) con `comparar_y_promover` y hot-swap; solo la promoción con un modelo genuinamente nuevo sigue sin ejercitarse.
7. **Credencial única compartida del agente** → keys por agente en Redis (hash SHA-256), `scripts/manage_agent_key.py`, `historial_agent_keys`, circuit breaker; falta validar `agent_id` (M1).
8. **Login `admin/admin` por defecto** → `authenticate()` rechaza passwords por defecto/placeholder (`auth.py:155,169`).
9. **Mapeo `alto→terminar_procesos`** → vigente en Redis es `alto→alertar`; el default de código sigue con el mapeo viejo (`config_store.py:146-151`).
10. **"Rol y departamento como variable del modelo" / IAM como enriquecimiento de la evaluación** → ningún modelo los usa; es solo contexto mostrado. IAM default `none`; en la EC2 `role`/`department` salen siempre `null`. Azure AD no existe.
11. **"No hay CI configurado"** (`CLAUDE.md` y documentos previos) → existe `.github/workflows/ci.yml` con 3 jobs (sin `pull_request`, sin `run_regression_test.py`).
12. **Conteos de tests viejos** ("49/60", "86/179") → `CLAUDE.md` y `00_resumen.md` dicen 220/86 ejecutados; por conteo de `def test_` hay 129 (API) y 75 (agente).
13. **`api/requirements.txt` sin pin de TensorFlow/numpy/pandas** (`CLAUDE.md`, `00_resumen.md` §8) → están pineados (`tensorflow==2.16.1`, `numpy==1.26.4`, `pandas==2.2.2`). Lo que sí difiere es la imagen Docker frente al venv, según `CLAUDE.md` [I].
14. **"Python 3.x" único** → local 3.12.3, CI/EC2/`Dockerfile.api` 3.11, `Dockerfile.reentrenamiento` 3.12.
15. **`confirmar-accion` en tier admin** → usa `require_agent_key` (`routes.py:260`).
16. **Líneas de código citadas en `CLAUDE.md`**: `ACCIONES_DEFAULT` está en `config_store.py:146-151` (no `:109-114`); el bloque IAM de `process_event` está cerca de `hybrid_service.py:455-458` (no `:439-448`). Revalidar el resto antes de citar.
17. **Docker como camino de despliegue** → la API desplegada corre nativa en EC2; Docker está deprioritizado y el compose mantiene variables y secretos de módulos eliminados.
18. **Despliegue en AWS como hecho** → apply parcial: EC2 apagada, CloudFront sin crear, sin TLS efectivo.
19. **Anonimización / HMAC / criptografía** (si el documento del 50 % las menciona como existentes) → no existen; los módulos se eliminaron.
20. **Pendientes de texto en el docx v7.1:** D28 (nota de prioridades en Anexo B), C13 (CU-01 paso 4 sin IAM), C14 y C15 siguen sin aplicar.
