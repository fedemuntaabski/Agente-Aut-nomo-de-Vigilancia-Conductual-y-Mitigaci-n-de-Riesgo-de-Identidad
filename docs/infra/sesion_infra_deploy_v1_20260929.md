# Sesión infra-deploy-v1 — 2026-09-29

Rama: `feature/infra-deploy-v1` (creada desde `analysis/revision-terraform`, HEAD 03844cd). Sin commit ni push. **No se aplicó nada**: solo se dejó el código listo y se revisó un `terraform plan`.
Insumos: `docs/infra/revision_terraform_20260929.md` y `docs/infra/parte_f_aprobaciones_20260929.md`.

---

## 0. Alertas

- **Recursos prendidos: ninguno.** La única EC2 de `us-east-2` está `stopped`. No se pudo consultar `us-east-1` (ver sección 1).
- **Costo fijo activo con todo apagado**: EBS 30 GB + Elastic IP asociada (~USD 6/mes). No es un recurso prendido, es lo que ya se sabía.
- **Secretos.** No se imprimió ningún valor de secreto ni el contenido de `frontend/.env`.
  - El `frontend/dist/` que había antes de la sesión **contenía la clave de administrador** (revisión anterior). Ya se reconstruyó sin ella (sección 4.3): verificado "no encontrado".
  - **9 de los 11 parámetros SSM ya tienen valores reales** (versión 2). El próximo `apply` los leerá y los escribirá **en claro en `infra/terraform.tfstate`** (local, gitignoreado). Tratar el state como secreto.
  - Pregunta abierta: no se puede verificar (sin `--with-decryption`) si esos valores son las claves NUEVAS para AWS o las mismas que las locales.
- `infra/tfplan_check.binary` quedó **fuera del índice de git** (`git rm --cached`, staged) y el archivo local sigue en disco.

---

## 1. Resultado de la Fase 1 — estado real de la cuenta y drift

Comandos 1-8 de `parte_f_aprobaciones_20260929.md` (solo lectura, `--profile pfi`) y el plan opción A.

| # | Resultado |
|---|---|
| 1 `sts get-caller-identity` | Cuenta 996918499646, usuario `pfi-terraform`. |
| 2 `describe-instances` us-east-2 | 1 instancia `i-03baabd20c2e463fe`, **`stopped`**, `t3.micro`, lanzada 2026-09-28 12:00 UTC. |
| 3 `describe-addresses` us-east-2 | 1 Elastic IP (3.147.149.208) **asociada** a esa instancia. |
| 4 `describe-instances` us-east-1 | **`UnauthorizedOperation`: explicit deny por un SCP** de la Organization (política `p-u04mf83v`). Confirma que us-east-1 no está permitida; no se pudo verificar si hay algo ahí (el SCP lo impide). |
| 5 `cloudfront list-distributions` | **Sin distribuciones** (salida vacía). Coincide con el state. |
| 6 `get-public-access-block` (2 buckets) | Frontend y deploy: los 4 bloqueos en `true`. |
| 7 `ssm describe-parameters` us-east-2 | 11 parámetros `SecureString`. Versión **2**: `ADMIN_PASSWORD`, `GEMINI_API_KEY`, `OPERADOR_PASSWORD`, `REDIS_URL`, `SCORING_ADMIN_KEY`, `SCORING_API_KEY`, `SMTP_PASSWORD`, `SMTP_USER`, `SUPABASE_DB_URL`. Versión **1** (aún placeholder): `ANONYMIZATION_SALT`, `HMAC_SECRET_KEY` (módulos no integrados). |
| 8 `budgets describe-budgets` | Existe 1 presupuesto, "Presupuesto", límite **USD 20**. |
| Plan opción A (`TF_VAR_aws_region=us-east-2`, código de antes de esta sesión) | **`Plan: 2 to add, 0 to change, 0 to destroy`**: solo `aws_cloudfront_distribution.this` y `aws_s3_bucket_policy.frontend`. Sin otro drift. |

Conclusión: región real **us-east-2** (como se esperaba), nada prendido, sin distribuciones, sin sorpresas. No hizo falta frenar la sesión.

---

## 2. Cambios de Terraform, archivo por archivo

| Archivo | Cambio | Por qué |
|---|---|---|
| `variables.tf` | `aws_region` default `us-east-2` (descripción: única región que permite el SCP). `instance_type` default `t3.small`. Se **eliminan** `ssh_allowed_cidr`, `ssh_public_key`, `api_allowed_cidr`. Comentarios: `vpc_id`/`subnet_id`/`ami_id` son de us-east-2. `api_port` y `root_volume_gb` sin Docker. | Región del SCP; TensorFlow en 1 GiB era el riesgo de OOM; sin SSH ni acceso directo. |
| `main.tf` | Se eliminan `aws_key_pair.api`, la regla `api_ssh` y la regla `api_app`. En :8001 queda **solo** la regla de la prefix list de CloudFront. `key_name` fuera de la instancia. **`credit_specification { cpu_credits = "unlimited" }`** explícito, con comentario (con `standard` el arranque de TF se estrangula; el surplus cuesta centavos por demo). Se borran el comentario viejo de Secrets Manager y `lifecycle.ignore_changes=[ami]`. `api_port` pasa al `templatefile`. Comentarios de SG, EIP, bucket de deploy y del riesgo de bootstrap cortado por el `stopped` inicial. `user_data_replace_on_change = true` se mantiene. | Pedido de la sesión. Se **conservó la `description` original del SG** ("…y SSH…", ya obsoleta) porque cambiarla **fuerza el reemplazo del SG** y de sus reglas (lo detectó el primer plan); queda anotado en un comentario. |
| `iam.tf` | Nuevo `aws_iam_role_policy_attachment.ssm_core` con `AmazonSSMManagedInstanceCore`. | Session Manager / Run Command reemplazan al SSH. |
| `frontend.tf` | Se eliminan los dos `custom_error_response` 403/404. Nueva `aws_cloudfront_function.spa_rewrite` (viewer-request) asociada **solo** al `default_cache_behavior`; `/api/*` sigue únicamente con `strip_api_prefix`. | Con el mapeo global, los 403/404 reales de la API llegaban como 200 + HTML. |
| `spa_rewrite.js` (nuevo) | Reescribe a `/index.html` toda URI cuyo último segmento no tiene `.`; los assets con extensión pasan. Comentario con el motivo. | Rutas de React (BrowserRouter). |
| `user_data.sh.tftpl` | Reescrito **sin Docker**: swap 2 GB; `dnf install python3.11 python3.11-pip unzip tar gzip` (sin `dnf update` completo); usuario de sistema `scoring` (home `/var/lib/scoring`, sin login); `/opt/scoring/releases`, `/etc/scoring`; `config.env` **sin `IAM_PROVIDER`** ni `IAM_MOCK_URL`, con `SCORING_REPO_ROOT=/opt/scoring/current`, `SCORING_STRICT_AUTH=1`, `SCORING_DISABLE_SCHEDULER=1`, `SCORING_DISABLE_DOCS=1`, SMTP; `fetch-secrets.sh` que ahora escribe `VAR="valor"` **escapado para systemd** (`\` y `"`) porque `EnvironmentFile` no es `docker --env-file`; unit `scoring-api` (ver sección 5); marca `/etc/scoring/.bootstrap-ok` al final. | Pedido de la sesión. |
| `outputs.tf` | Se quitan `comando_ssh`, `api_url_directa` y el `url_health_ready` por IP. Se agregan `region`, `url_api_agente` (`https://<cf>/api`), `url_health_ready` por CloudFront, `comando_estado`, `comando_sesion`; prender/apagar con la región correcta. | Sin acceso directo ni SSH. |
| `terraform.tfvars.example` | Solo `aws_region = "us-east-2"` y opcionales. Sin variables obligatorias. | — |
| `terraform.tfvars` (local, gitignoreado) | Reescrito con solo `aws_region = "us-east-2"` (se quitaron las claves ssh/`api_allowed_cidr`). | Las variables ya no existen. |
| `.gitignore` (infra) | `+ tfplan*`, `+ *.binary`; comentario de tfvars actualizado. | Evitar versionar planes. |
| `tfplan_check.binary` | `git rm --cached` (archivo local intacto). | Un plan binario puede contener valores. |
| `.gitattributes` (infra, **nuevo, no pedido**) | `*.tftpl` y `*.sh` con `eol=lf`. | El repo usa `core.autocrlf=true`: en la segunda PC, `user_data.sh.tftpl` se descargaría con CRLF y bash fallaría en el primer boot de la EC2. Ver pregunta 9. |
| `README.md` (infra) | Reescrito: región us-east-2, apply parcial (no "nunca se aplicó"), agente por `https://<cloudfront>/api`, sin Docker ni SSH, sin la nota vieja de requirements, aviso de **state local en UNA sola PC con secretos**, costos fijos con todo apagado (EBS + EIP), advertencia de que el próximo apply reemplaza la EC2, y las dos trampas del build en Windows (sección 4.3). | Pedido de la sesión. |

No se hizo (según lo pedido): backend remoto, OIDC ni deploy desde Actions, WAF, ALB, dominio propio, `aws_budgets_budget`.

---

## 3. Resumen del plan (código nuevo, región us-east-2)

`terraform fmt -check -recursive` OK · `terraform validate` OK · `terraform plan -input=false -lock=false` (aprobado, sin `-out`): **`Plan: 7 to add, 1 to change, 6 to destroy`**.

| Acción | Recursos |
|---|---|
| **Crea (7)** | `aws_cloudfront_distribution.this`, `aws_cloudfront_function.spa_rewrite`, `aws_s3_bucket_policy.frontend`, `aws_iam_role_policy_attachment.ssm_core`, y las 3 recreaciones de abajo. |
| **Reemplaza** | `aws_instance.api` (**causa: cambio de `user_data`**, tal como se esperaba), `aws_eip_association.api` y `aws_ec2_instance_state.api` (por depender de la instancia nueva). |
| **Cambia en el lugar (1)** | `aws_vpc_security_group_egress_rule.api_todo` (solo la `description`). |
| **Destruye (6, incluye los 3 reemplazos)** | `aws_instance.api`, `aws_eip_association.api`, `aws_ec2_instance_state.api`, `aws_key_pair.api`, `aws_vpc_security_group_ingress_rule.api_ssh[...]`, `aws_vpc_security_group_ingress_rule.api_app[...]`. |

**Confirmación explícita:** la **Elastic IP (`aws_eip.api`)**, los **dos buckets S3** (y su public access block y cifrado) y los **11 parámetros SSM** **no aparecen en el plan**: no se destruyen, no se reemplazan ni se modifican (verificado por búsqueda en la salida del plan). Se recrea la *asociación* de la EIP con la instancia nueva, que es otro recurso; la IP `3.147.149.208` y el DNS que usa CloudFront como origin no cambian.

**El próximo `apply` REEMPLAZA la instancia EC2** (hoy vacía) y cambia el tipo a `t3.small`. Cualquier cambio futuro del template de `user_data` la reemplazará de nuevo.

Nota sobre el primer plan de la sesión: cambiar la `description` del SG daba `9 to destroy` (reemplazo del SG y sus reglas); se corrigió antes del plan final.

---

## 4. Cambios en la app y tests

### 4.1 `SCORING_DISABLE_SCHEDULER=1` (`api/app/scoring/main.py`, `lifespan`)
Con la variable en `1`, el `lifespan` no crea la Task de `loop_reentrenamiento_periodico` y lo deja en el log con un warning. Sin la variable, el comportamiento es el de siempre. `bootstrap_metricas_vigentes()` se sigue ejecutando.

### 4.2 `SCORING_DISABLE_DOCS=1` (`create_scoring_app()`)
Con `1`, `FastAPI(docs_url=None, redoc_url=None, openapi_url=None)`: `/docs`, `/redoc` y `/openapi.json` devuelven 404. Sin la variable, todo igual que antes.

### 4.3 Frontend
`dashboardAuth.ts` **no necesitó cambios**: `getDashboardKey()` devuelve `sessionStorage || ENV_FALLBACK || undefined`, y con `VITE_SCORING_ADMIN_KEY` vacía el fallback es `''` (falsy). La key sale del login (`LoginPage.tsx:23` guarda la `api_key` que devuelve `POST /auth/login`).

Build verificado: `MSYS_NO_PATHCONV=1 VITE_API_URL=/api VITE_SCORING_ADMIN_KEY= npm run build` (Git Bash). Comparación con un script (solo imprime el veredicto): **"no encontrado"** en todo `dist/`; el bundle contiene `` `/api` `` y ninguna ruta `E:/Git`. No se modificó `frontend/.env`.

**Dos trampas de Windows, encontradas y verificadas en esta sesión** (documentadas en `infra/README.md`):
1. En Git Bash sin `MSYS_NO_PATHCONV=1`, `VITE_API_URL=/api` se convierte en `E:/Git/api` y el bundle apuntaría a esa ruta.
2. En PowerShell no se puede exportar una variable vacía (`$env:X=''` la elimina), así que Vite toma la clave de `frontend/.env` y **la vuelve a hornear** (la comprobación dio "encontrado" en ese build; se reconstruyó después).

### 4.4 Tests
- Nuevo `api/tests/test_deploy_flags.py` (8 tests, sin artefactos ni Redis real; corren también en CI): docs por default (200) y con flag (404) para `/docs`, `/redoc`, `/openapi.json`, con `/health` intacto; el scheduler arranca por default y no arranca con la flag (con el warning en el log).
- `pytest api/tests`: **57 passed** (49 previos + 8 nuevos). `pytest agent/tests`: **60 passed**.
- `tsc --noEmit` (`tsconfig.app.json` y `tsconfig.node.json`): sin errores. La compilación de producción terminó bien.
- `CLAUDE.md`: agregado un bullet en "Configuración" con las dos variables.

---

## 5. Estructura de carpetas esperada en la EC2 y entrypoint

(Para la próxima sesión, que arma los scripts de deploy. También está comentada al principio de `infra/user_data.sh.tftpl`.)

```
/opt/scoring/
  venv/                          python3.11 -m venv + pip install -r api/requirements.txt
  releases/<timestamp>/          layout del repo
    api/                         app/scoring/main.py es el entrypoint
    scripts/_audit_common.py
    scripts/_score_common.py     ancla de paths.py
    scripts/models/isolation_forest.joblib
    scripts/models/lstm_autoencoder.keras
    scripts/models/lstm_threshold.pkl
    scripts/models/lstm_split_users.pkl                       (opcional)
    scripts/models/{isoforest,lstm}_test_results.parquet      (opcionales, best-effort)
    data/feature/scaler_isoforest.pkl
    data/feature/scaler_lstm.pkl
    data/feature/type_encoding.pkl
    models/score_hibrido/config_score_hibrido.json
    models/score_hibrido/iso_train_reference.pkl
    models/score_hibrido/lstm_user_mean_error_train_reference.pkl
  current -> releases/<timestamp>    symlink que actualiza el deploy
/etc/scoring/config.env          no secreto (creado una vez, editable)
/etc/scoring/api.env             secretos (0600 root; lo regenera fetch-secrets.sh en cada arranque)
/etc/scoring/.bootstrap-ok       marca de bootstrap completo
```

- **Entrypoint**: `/opt/scoring/venv/bin/uvicorn app.scoring.main:app --host 0.0.0.0 --port 8001`, `WorkingDirectory=/opt/scoring/current/api`, usuario `scoring`, sin `--reload`.
- **Unit** `scoring-api.service`: `EnvironmentFile` = `config.env` + `api.env`; `ExecStartPre=+fetch-secrets.sh` (root); `Restart=on-failure`; `TimeoutStartSec=600`; `ConditionPathExists` sobre `/opt/scoring/venv/bin/uvicorn` y `/opt/scoring/current/api/app/scoring/main.py` (no arranca ni entra en loop hasta que se despliegue). Habilitada, sin `start`.

**Fuentes de cada dato**

| Dato | Fuente |
|---|---|
| Entrypoint `uvicorn app.scoring.main:app` | `api/app/scoring/main.py:5` |
| Correr la API local desde `api/` | `docs/general/arquitectura_actual.md:118-119`, `docker_config/Dockerfile.api` (`WORKDIR /app/api`, `CMD uvicorn … --host 0.0.0.0 --port 8001`) |
| Los 9 artefactos y sus rutas | `api/app/scoring/artifacts.py:37-49` (`ARTIFACT_PATHS`, `_build_artifacts`) |
| Raíz del repo (`SCORING_REPO_ROOT` o ancla `scripts/_score_common.py`) | `api/app/scoring/paths.py` |
| Rutas `data/feature` y `scripts/models` relativas al propio `_audit_common.py` | `scripts/_audit_common.py:12-13,44-45` |
| Solo dos helpers de `scripts/` en el despliegue | `docker_config/Dockerfile.api` (`COPY scripts/_audit_common.py scripts/_score_common.py`) |
| Parquets opcionales | `api/app/scoring/metricas_service.py:25-26` (best-effort) |

---

## 6. Qué tiene que hacer el autor antes del `apply`

1. **Esperar la habilitación de CloudFront** (caso abierto con soporte de AWS). Sin eso, el `apply` va a fallar de nuevo en la distribución. Mientras no llegue, `terraform plan` sigue funcionando.
2. **Cargar los valores reales en SSM** (`put-parameter --overwrite`, región `us-east-2`):
   - claves **NUEVAS para AWS, distintas de las locales** (`SCORING_API_KEY`, `SCORING_ADMIN_KEY`, `ADMIN_PASSWORD`, `OPERADOR_PASSWORD`);
   - `SUPABASE_DB_URL` con la cadena del **Session Pooler** de Supabase (IPv4);
   - hoy 9 de 11 ya están en versión 2: confirmar que son valores nuevos. `HMAC_SECRET_KEY` y `ANONYMIZATION_SALT` siguen con placeholder (módulos no integrados; se omiten solos).
3. **Dar de alta la agent key en Upstash** para el host de la demo (`scripts/manage_agent_key.py alta`). Es Redis compartido con la API local.
4. **Confirmar `reentrenamiento_automatico=False`** en Redis (`GET /config/reentrenamiento`).
5. Primer `apply` con `-var="instancia_encendida=true"`, esperar `/etc/scoring/.bootstrap-ok` por Session Manager, y recién después apagar (ver pregunta 1).
6. Correr **una sola** API a la vez (local o AWS): comparten Redis y Supabase.

---

## 7. Commits propuestos (sin trailer ni mención de Claude, como pidió el autor)

Nada se commiteó. El `git rm --cached` de `infra/tfplan_check.binary` ya está en el índice (va en el commit 1).

**Commit 1 — infra**
```
git add infra/.gitattributes infra/.gitignore infra/README.md infra/frontend.tf infra/iam.tf infra/main.tf infra/outputs.tf infra/spa_rewrite.js infra/terraform.tfvars.example infra/user_data.sh.tftpl infra/variables.tf
git commit -m "infra: despliegue sin Docker ni SSH en us-east-2 (t3.small, SSM, spa_rewrite)"
```
(la baja de `infra/tfplan_check.binary` ya está staged).

**Commit 2 — app**
```
git add api/app/scoring/main.py api/tests/test_deploy_flags.py CLAUDE.md
git commit -m "api: SCORING_DISABLE_SCHEDULER y SCORING_DISABLE_DOCS para el despliegue en EC2"
```

**Commit 3 — docs**
```
git add docs/infra/revision_terraform_20260929.md docs/infra/parte_f_aprobaciones_20260929.md docs/infra/sesion_infra_deploy_v1_20260929.md
git commit -m "docs: revision de infra y sesion infra-deploy-v1"
```

---

## 8. Preguntas abiertas

1. **Bootstrap cortado.** `aws_ec2_instance_state = stopped` apaga la instancia nueva casi de inmediato y puede cortar el `user_data` a mitad (cloud-init no lo reintenta). ¿Aplicás la primera vez con `instancia_encendida=true` y apagás cuando exista `.bootstrap-ok`, o preferís reejecutar el bootstrap por SSM Run Command?
2. **SCP y SSM.** ¿El SCP permite adjuntar `AmazonSSMManagedInstanceCore` al rol y que la instancia se registre en Systems Manager? El plan no lo puede anticipar; se verá en el `apply`. Sin SSM y sin SSH no hay forma de administrar la instancia.
3. **Descripción del SG.** Quedó con el texto obsoleto "…y SSH de administración" para no forzar el reemplazo del SG. ¿Lo dejás así o lo corregís aceptando que se recree?
4. **Claves nuevas.** Los 9 parámetros con versión 2: ¿son las claves nuevas para AWS o las locales? No se puede verificar sin descifrar.
5. **`SCORING_CORS_ORIGINS=` vacío.** Se mantuvo como estaba (pasa `['']` a `CORSMiddleware`); con el proxy same-origin no molesta. ¿Lo eliminamos para que use el default?
6. **`dnf update -y` omitido** para acortar el primer arranque. ¿Alguna razón para volver a incluirlo?
7. **`http_put_response_hop_limit = 2`** sigue igual; sin contenedores, `1` alcanza. ¿Lo bajamos (recrearía la instancia igual)?
8. **Región del SCP.** El SCP niega `ec2:DescribeInstances` en us-east-1, así que no se puede descartar que haya recursos sueltos allí. ¿Hay algo que se haya creado alguna vez en us-east-1?
9. **`.gitattributes` (no pedido).** Lo agregué en `infra/` para que la segunda PC no obtenga `user_data.sh.tftpl` con CRLF. ¿Lo dejás?
10. **Presupuesto.** Ya existe uno de USD 20 en la cuenta. ¿Tiene alertas configuradas (50/80/100%)?
11. **`terraform.tfvars` local** quedó con solo la región; se perdió la referencia local a la clave pública SSH y a la IP doméstica (ya no se usan; sin SSH no hacen falta).
12. **CloudFront pendiente.** ¿Hay novedad del caso con soporte de AWS?
