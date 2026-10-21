# 09 · Infraestructura (Terraform, Caddy, despliegue) y CI

Base: rama `estudio/defensa-27-10` @ `8e70724`. Solo lectura: **no se corrió Terraform, ni AWS, ni ningún servicio**. Rutas relativas a la raíz. Lo que falta: «NO ENCONTRADO».

---

## 1. Terraform (`infra/`)

Proveedor `hashicorp/aws ~> 5.60`, Terraform `>= 1.5`, state **local** sin backend remoto (`infra/versions.tf:2-14`). Región `us-east-2` (`infra/variables.tf:4`). Tags comunes por `default_tags` (`versions.tf:19-21`).

### 1.1 Recursos definidos
| Recurso | Archivo:línea | En uso | Notas |
|---|---|---|---|
| `aws_security_group.api` | `main.tf:29` | Sí | Ver §1.3 |
| `aws_vpc_security_group_ingress_rule.http_80` / `https_443` | `main.tf:64`, `:73` | Sí | `0.0.0.0/0`; 80 para ACME y redirección, 443 para dashboard y agente |
| `aws_vpc_security_group_ingress_rule.api_cloudfront` | `main.tf:49` | **No** | `count = var.cloudfront_habilitado ? 1 : 0`, default `false` (`variables.tf:107`) |
| `aws_vpc_security_group_egress_rule.api_todo` | `main.tf:82` | Sí | Salida abierta (Upstash, Supabase, SSM, Gemini, SMTP, paquetes) |
| `aws_instance.api` | `main.tf:93` | Sí | AMI Amazon Linux 2023 fija `ami-08be4b1b8afa29958` (`variables.tf:95`) |
| `aws_eip.api` + `aws_eip_association.api` | `main.tf:155`, `:163` | Sí | IP fija que sobrevive stop/start |
| `aws_ec2_instance_state.api` | `main.tf:186` | Sí | `running`/`stopped` según `instancia_encendida` (default `false`, `variables.tf:62`) |
| `aws_s3_bucket.deploy` (+ public access block, cifrado AES256) | `main.tf:204-229` | Sí | Canal de releases |
| `aws_ssm_parameter.this` (`for_each`) | `secrets.tf:42` | Sí | **11** SecureString |
| `aws_iam_role.api`, `aws_iam_role_policy.api`, `…_policy_attachment.ssm_core`, `aws_iam_instance_profile.api` | `iam.tf:22`, `:87`, `:95`, `:100` | Sí | Ver §1.4 |
| `aws_s3_bucket.frontend` (+ block, cifrado) | `frontend.tf:8-25` | **Sin uso** | Se crea, pero el dashboard se sirve desde la EC2 con Caddy |
| `aws_cloudfront_origin_access_control`, `aws_s3_bucket_policy` (count), `aws_cloudfront_function` ×2 (`strip_api_prefix`, `spa_rewrite`), `aws_cloudfront_distribution` (count) | `frontend.tf:35`, `:68`, `:98`, `:114`, `:135` | **No** | La distribución y la policy dependen de `cloudfront_habilitado = false`; las dos funciones y el OAC no tienen `count` (se crean igual) |
| Data sources | `main.tf:45` (prefix list CloudFront), `iam.tf:10`, `:36`, `:42`, `versions.tf:24` | — | |

Coincide con lo que dice el documento E90: todo en uso salvo CloudFront; el bucket de frontend queda sin uso. Detalle a tener presente: solo la distribución, su policy y la regla `:8001` están condicionadas; el bucket frontend, el OAC y las 2 funciones se crean aunque no se usen (`frontend.tf:35-134` no tiene `count` en esos).

### 1.2 Instancia
| Dato | Valor | Dónde |
|---|---|---|
| Tipo en el código | **`t3.small`** (default) | `variables.tf:39` |
| Tipo desplegado | **`t3.medium`**, vía `terraform.tfvars` local (no versionado; no existe en el checkout) | `infra/README.md:241`; `docs/verificacion/mediciones_aws_20261018.md:3` |
| Disco raíz | 30 GB `gp3`, **`encrypted = true`** | `variables.tf:45`, `main.tf:117-122` |
| Swap | 2 GB | `variables.tf:51`, `user_data.sh.tftpl:58-64` |
| IMDSv2 | `http_tokens = "required"`, `hop_limit = 1` | `main.tf:111-115` |
| Créditos CPU | `unlimited` | `main.tf:105-107` |
| `user_data` | `user_data_replace_on_change = true` | `main.tf:124-135` |
| Estado por defecto | apagada | `variables.tf:62`, `main.tf:186-193` |

### 1.3 Security group
Entradas: **80/tcp y 443/tcp** desde `0.0.0.0/0` (`main.tf:64-80`). **No hay regla 22**: sin SSH; la administración es por SSM (Session Manager/Run Command) (`main.tf:22-26`). Sólo si `cloudfront_habilitado = true` se agrega `:8001` desde el prefix list de CloudFront (`main.tf:49-60`); con el default no existe. Uvicorn escucha en `0.0.0.0:8001` (`user_data.sh.tftpl` `ExecStart`, `--host 0.0.0.0 --port ${api_port}`) pero el SG no lo expone.
Discrepancia menor: la `description` del SG sigue diciendo «puerto de la app y SSH de administración» (`main.tf:33`); es un texto obsoleto que se dejó para no forzar el reemplazo del SG (`:31-32`).

### 1.4 IAM role de la instancia (`iam.tf`)
- Trust: `ec2.amazonaws.com` (`:10-20`).
- Policy inline (`:42-85`): `ssm:GetParameter(s)` **solo sobre los ARN de los 11 parámetros**; `kms:Decrypt` solo sobre la clave `alias/aws/ssm`; `s3:GetObject` y `s3:ListBucket` solo del bucket de deploy.
- Más la managed policy `AmazonSSMManagedInstanceCore` (`:95-98`) para Session Manager/Run Command.
- Sin permisos de escritura sobre S3 ni sobre SSM.

### 1.5 SSM Parameter Store (`secrets.tf`)
**11 parámetros**, todos `SecureString`, tier Standard, valor inicial `PLACEHOLDER_CARGAR_MANUALMENTE`, con `ignore_changes = [value]` para que Terraform no pise lo cargado a mano (`secrets.tf:27-63`):
`SUPABASE_DB_URL`, `REDIS_URL`, `SCORING_API_KEY`, `SCORING_ADMIN_KEY`, `ADMIN_PASSWORD`, `OPERADOR_PASSWORD`, `SMTP_USER`, `SMTP_PASSWORD`, `GEMINI_API_KEY`, `HMAC_SECRET_KEY`, `ANONYMIZATION_SALT`.
Dos de los once están cargados pero **sin uso**: `HMAC_SECRET_KEY` y `ANONYMIZATION_SALT` apuntan a módulos que no existen (el propio comentario dice «hoy NO integrado», `secrets.tf:37-38`; CLAUDE.md confirma que se eliminaron). Conviene saberlo si preguntan por qué hay un parámetro de HMAC.
Cómo llegan a la app: `fetch-secrets.sh` (generado por `user_data`) lee cada parámetro con `--with-decryption`, **omite** los que siguen en placeholder o multilínea y escribe `/etc/scoring/api.env` (modo 0600), que usa systemd como `EnvironmentFile`; `ExecStartPre=+` lo relee en cada arranque (`user_data.sh.tftpl:140-198`, `scoring-api.service`).

### 1.6 Primer arranque (`user_data.sh.tftpl`)
Corre una vez como root (cloud-init), idempotente, Amazon Linux 2023, **sin Docker**: (1) swap; (2) `dnf install python3.11 …`; (3) usuario de sistema `scoring` sin login; (4) `/etc/scoring/config.env` (solo si no existe) con `SCORING_STRICT_AUTH=1`, `SCORING_DISABLE_SCHEDULER=1`, `SCORING_DISABLE_DOCS=1`, `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `NOTIF_COOLDOWN_SEC=600` (`:97-122`); (5) lector de secretos; (6) unit `scoring-api` (`User=scoring`, `Restart=on-failure`); (7) `daemon-reload`, `enable`, y la marca `/etc/scoring/.bootstrap-ok` (`:241-244`). No despliega la aplicación. Comentarios desactualizados en el mismo archivo mencionan CloudFront (`:113-115`).

---

## 2. Caddy (`infra/deploy/caddy/Caddyfile`)

```caddy
{$PFI_HOST} {
	encode gzip
	header Strict-Transport-Security "max-age=31536000"
	handle_path /api/* { reverse_proxy 127.0.0.1:8001 }
	@kc_admin path /auth/admin /auth/admin/* /auth/realms/master /auth/realms/master/*
	handle @kc_admin { respond "Not found" 404 }
	handle /auth/* { reverse_proxy 127.0.0.1:8080 }
	handle { root * /srv/pfi-frontend; try_files {path} /index.html; file_server }
}
```
(`Caddyfile:11-47`)
| Ruta | Destino | Detalle |
|---|---|---|
| `/api/*` | `127.0.0.1:8001` (uvicorn) | `handle_path` **quita el prefijo** `/api`, igual que hacía CloudFront (`:5-6`, `:21-23`) |
| `/auth/*` | `127.0.0.1:8080` (Keycloak, `--http-relative-path=/auth`) | **Sin** quitar el prefijo (`:25`, `:32-34`) |
| `/auth/admin*`, `/auth/realms/master*` | 404 | La consola admin y el realm master no se publican (`:28-31`) |
| `/` (resto) | `/srv/pfi-frontend` | SPA con `try_files {path} /index.html`; `index.html` con `Cache-Control: no-cache` y `assets/*` con `max-age=31536000, immutable` (`:40-45`) |

- **TLS**: automático por Caddy con Let's Encrypt/ZeroSSL; el host es `<ip-con-guiones>.sslip.io` (calculado desde la IP pública, `instalar_caddy.ps1:3`, `instalar_caddy.sh:31`); el correo de ACME sale de `PFI_EMAIL`. Puerto 80 sirve el desafío HTTP-01 y redirige. Línea de emergencia comentada: `tls internal` (`:12-15`). Caddy 2.11.7 (`instalar_caddy.sh:21`).
- **HSTS**: `max-age=31536000` (1 año), **sin** `includeSubDomains` ni `preload` (`:19`).
- **CSP**: **no hay** `Content-Security-Policy` (verificado: `grep -ci content-security` = 0). Tampoco `X-Frame-Options`/`X-Content-Type-Options`/`Referrer-Policy`. Es una limitación a admitir.

---

## 3. Publicación manual de releases (PowerShell + S3 + SSM Run Command)

No hay pipeline de CD. El flujo es manual, desde la PC del autor, con `aws` y el perfil `pfi`:
1. `infra/deploy/prender.ps1`: `ec2 start-instances`, espera `running` y «Online» en SSM, y chequea `curl http://127.0.0.1:8001/health/ready` por SSM (`prender.ps1:40`, `:80`).
2. `infra/deploy/empaquetar_api.ps1`: `git archive HEAD` de las rutas de código + los 9 artefactos de modelo; genera `release.tar.gz`, `.sha256`, `SHA256SUMS`, `requirements.sha256` y `manifest.json`; id `yyyyMMdd-HHmmss-<commit7>`; sube a `s3://pfi-ueba-deploy-<cuenta>/releases/<id>/` (`empaquetar_api.ps1:77-82`, `:110-112`, `:146-150`). `-SoloLocal` no toca AWS.
3. `infra/deploy/desplegar_api.ps1 -Release <id>`: valida el formato del id (`:15`), exige instancia `running` y SSM Online, y manda por `ssm send-command` (`AWS-RunShellScript`) el comando que baja `instalar_release.sh` desde S3 y lo ejecuta (`desplegar_api.ps1:35-40`; `_comun.ps1:197`).
4. `infra/deploy/instalar_release.sh` (en la instancia, como root): verifica SHA-256 del tarball y de los artefactos (`:53-62`), extrae en `/opt/scoring/releases/<id>`, recrea el `venv` **solo si cambió el hash de requirements**, cambia el symlink `/opt/scoring/current` de forma atómica (`ln -sfn` + `mv -T`, `:107-108`), reinicia y espera `/health/ready` hasta `MinutosSalud` (default 10); si no responde, **vuelve al symlink anterior** (`:127-133`). Límite documentado: el rollback no restaura el venv (`:18`).
5. Frontend: `desplegar_frontend.ps1` compila con `--mode aws` (`VITE_API_URL=/api`), chequea que el bundle no lleve secretos, lo sube al bucket de deploy (`frontend/<id>/`) y por SSM lo baja a `/srv/pfi-frontend` con symlink atómico (`desplegar_frontend.ps1:3-13`, `:126`).
6. Extras: `instalar_caddy.ps1`, `instalar_keycloak.ps1`, `apagar.ps1`, `estado.ps1`, `revisar_gastos.ps1` (alerta de gasto), `verificar_bootstrap.ps1`.

Qué decir si preguntan por el diseño: sin SSH ni registro de imágenes, el único canal es S3 + SSM; la instancia solo tiene `s3:GetObject` de ese bucket, así que no puede publicar nada.

---

## 4. GitHub Actions (`.github/workflows/ci.yml`)

Dispara en `push` y `workflow_dispatch` (`:9-11`); `permissions: contents: read`; cancela corridas anteriores de la misma rama (`:13-18`). Sin `secrets`, sin AWS (`:1-2`). Actions por tag mayor, sin pin por SHA (TODO en `:20`).

| Job | Runner | Versión | Qué corre | Umbral |
|---|---|---|---|---|
| `frontend` (`:23`) | ubuntu | **Node 24** (`:33`) | `npm ci`, `npm run lint`, `npm run build` con `VITE_API_URL=/api` | — |
| `api` (`:42`) | ubuntu | **Python 3.11** (`:49`) | `pytest api/tests` con `SCORING_FAKE_REDIS=1` (4 archivos ignorados), cobertura con ramas, y 4 tests del agente sin dependencia del SO | `coverage report --fail-under=85` sobre líneas+ramas combinado (`:94`); `cobertura_lineas.py` solo informativo (`--fail-under 0`, `:92-93`) |
| `agent-windows` (`:113`) | windows-latest | Python 3.11 (`:123`) | `pytest agent/tests` completo con cobertura | `scripts/cobertura_lineas.py --fail-under 85` sobre **líneas** (`:133-135`) |
| `infra` (`:142`) | ubuntu | **Terraform 1.16.4** (`:152`) | `terraform fmt -check -recursive`, `init -backend=false`, `validate` | — |

### Qué se omite y por qué (`ci.yml:56-61`, `:157-162`)
- 4 archivos de test del API (`test_health_ready`, `test_historial_scores_explicacion`, `test_hybrid_service_backdated`, `test_reload_artifacts_endpoint`): necesitan los artefactos de modelo, que **no están versionados**; sin ellos el `lifespan` hace `SystemExit(1)`. Los tests de configuración corren con la fixture `artefactos_stub`; los de `POST /eventos` se saltean.
- Por lo mismo, el 85 % de CI sin artefactos es «red contra regresiones», no la evidencia de cobertura; esa sale de `scripts/cobertura_local.ps1` con artefactos (`ci.yml:62-68`). CLAUDE.md da 87,1 % combinado en CI y 93,45 % / 92,21 % con artefactos.
- `scripts/`, `iam_mock`, `terraform plan/apply` y el deploy no se ejercitan en CI.
- `scripts/run_regression_test.py` (el gate real del scoring) **no** corre en CI.
- El umbral está 2 puntos por debajo de lo medido por la diferencia Python 3.11 (CI) vs 3.12 (medición local) (`ci.yml:70-73`).

---

## 5. Verificación contra el E90

Leyenda: ✅ coincide · ⚠️ difiere / matiz · ❌ NO ENCONTRADO.

| Afirmación E90 | Resultado | Evidencia |
|---|---|---|
| Umbral de aprendizaje 20 | ✅ | `config_store.py:315` |
| Rango 1–1000 | ✅ | `config_store.py:316-317`, validación `:333-336` |
| Excepción: `file_created`, `file_written`, `file_renamed`, `file_deleted` | ✅ | `hybrid_service.py:182` |
| Caché IAM 30 min | ✅ | `iam_service.py:41` (1800 s) |
| Keycloak en `127.0.0.1:8080` detrás de `/auth` | ✅ | `keycloak/instalar_keycloak.sh:110`; `Caddyfile:32-34` |
| IAM desactivado por defecto salvo en la nube | ⚠️ matiz | Default `none` (`iam_providers.py:433`). En la nube tampoco viene activado por `user_data` (`user_data.sh.tftpl:94-95`): se activa **después** con `instalar_keycloak`, que escribe `IAM_PROVIDER=keycloak` en un drop-in (`instalar_keycloak.sh:124-129`). Decir «activado en la nube» solo es cierto si se corrió ese script |
| Notificación con intervalo de 10 min | ✅ | `notifications.py:58`; `user_data.sh.tftpl:119` |
| Gemini recibe hasta 10 eventos | ✅ | `notifications.py:71`, `:242` |
| Demora máxima ~6 s | ⚠️ matiz | `GEMINI_TIMEOUT_SEC = 6.0` (`:66`) es el techo del **intento de Gemini**; el mail suma SMTP (3 s por operación, `:57`). Es síncrono dentro de `POST /eventos` |
| Dashboard: 9 pantallas | ✅ | 9 archivos en `src/pages/`; 9 rutas (`App.tsx:100-121`). La navbar muestra 6 |
| Refresco cada 2 s | ✅ | `lib/queryConfig.ts:1` (solo las lecturas de datos, no las de configuración) |
| Token en `sessionStorage` | ✅ | `lib/dashboardAuth.ts:11-12` |
| AWS `us-east-2` | ✅ | `variables.tf:4` |
| EC2 `t3.medium` | ⚠️ difiere en el código | El código dice `t3.small` (`variables.tf:39`; `README.md:8`, `:31`). `t3.medium` está en un `terraform.tfvars` local no versionado (`README.md:241`) y en las mediciones (`mediciones_aws_20261018.md:3`). Defender como «medium desplegado, small por defecto» |
| Solo puertos 80 y 443 | ✅ (con matiz) | `main.tf:64-80`; el `:8001` de CloudFront queda en `count = 0` (`:52`) |
| Sin SSH | ✅ | No hay regla 22; admin por SSM (`main.tf:22-26`). Descripción vieja del SG aún dice «SSH» (`:33`) |
| 11 parámetros SecureString | ✅ | `secrets.tf:27-39`, `:47` (2 sin uso real: HMAC y salt) |
| CI: Node 24 | ✅ | `ci.yml:33` |
| CI: Python 3.11 | ✅ | `ci.yml:49`, `:123` |
| CI: Terraform 1.16.4 | ✅ | `ci.yml:152` (el `required_version` del código es `>= 1.5`, `versions.tf:2`) |
| CI: umbral 85 % | ✅ con matiz | API: combinado líneas+ramas (`ci.yml:94`); agente: solo líneas (`:135`) |
| IMDSv2, disco cifrado | ✅ | `main.tf:111-122` |
| HSTS sin CSP | ✅ | `Caddyfile:19`; sin CSP |

---

## 6. Ocho preguntas probables del jurado

**1. ¿Por qué un usuario nuevo con riesgo crítico no recibe el castigo máximo?**
Porque mientras `total_events < umbral` (default 20) la API baja la **acción** a `alertar`, pero no el **nivel**: el crítico se ve igual en el dashboard (`hybrid_service.py:401-403`). Es una decisión de prudencia: con pocos eventos la línea base es inestable y un falso positivo ejecutaría un `terminar_y_denegar` sobre un usuario del que casi no se sabe nada. Los eventos de archivo (creación, modificación, renombrado, borrado) nunca se ablandan porque es donde está el daño real (`:182-189`).

**2. ¿El rol o el departamento del IAM influyen en el puntaje?**
No. Ningún modelo ni `features.py` lee `role`/`department` (grep sin coincidencias), y la consulta al IAM ocurre después de decidir nivel y acción, en un `update_state` aparte (`hybrid_service.py:440`, `:490-498`). Es enriquecimiento de contexto y, en el otro sentido, un canal para devolver el nivel al IAM.

**3. Si cae el IAM, ¿se cae el sistema?**
No. `resolver_rol_departamento` y `sincronizar_riesgo_iam` no levantan excepciones y cachean la falla 60 s (`iam_service.py:72-77`, `:111-116`); además el timeout es de 1 s (`iam_providers.py:72`). Costo real: la llamada es síncrona dentro de `POST /eventos`, así que un IAM lento suma latencia al primer evento de cada minuto por usuario.

**4. ¿Qué impide que Gemini cambie el nivel de riesgo o invente una acción?**
Nivel, score y acción ya están decididos y persistidos antes de llamar al mail (`hybrid_service.py:440-467`). El texto generado solo se concatena al cuerpo (`notifications.py:426-431`); los hechos van en un bloque fijo fuera del LLM (`:413-421`); los datos se sanean, truncan y escapan dentro de `<datos>` (`:122-126`, `:253-254`); la salida se valida (longitud, sin enlaces, con encabezado, sin acciones fuera del catálogo) y ante cualquier falla se usa un texto mecánico (`:257-274`).

**5. ¿Qué datos salen hacia Google?**
`uid` (sin anonimizar), nivel, score, hasta 10 eventos con hora, tipo y detalle (80 caracteres, que puede incluir parte de una ruta) y las features desviadas con su z-score (`notifications.py:222-254`). Es una decisión consciente documentada (el `uid` no se anonimiza en el sistema) y por eso `GEMINI_API_KEY` es opcional: sin ella no sale nada y el mail usa el formato mecánico.

**6. ¿La lógica de negocio está en el dashboard?**
No. El frontend no calcula puntaje, decay ni combinación; recibe `risk_score_hibrido`, `nivel_sugerido`, `accion_id` y la explicación ya calculados y los valida con Zod (`api/client.ts:49`). Lo único comparable es `franjaDeScore`, que ubica un score en la franja de umbrales solo para redactar un aviso y nunca cambia el dato (`lib/nivelDisplay.ts:131-140`). El gate de rutas del frontend es cosmético: la API valida el token en cada request.

**7. ¿Cómo se protege la sesión del dashboard?**
Login con usuario y contraseña (obligatorias, sin default) que devuelve un token opaco de 8 h guardado en `sessionStorage`, no la key fija; un 401 borra la sesión y redirige a `/login` (`dashboardAuth.ts`, `client.ts:29-34`). El operador ve `/umbrales` en solo lectura y el servidor devuelve 403 si intenta escribir. Límites a admitir: la UI usa HTTPS solo si se accede por el host de Caddy; no hay CSP; y hay un botón «Borrar usuario (demo)».

**8. ¿Qué tan segura y reproducible es la infraestructura?**
Un solo puerto de entrada público (80 y 443), sin SSH, sin credenciales en el repo: 11 secretos en SSM cifrados con la clave de AWS, leídos por un rol con permisos acotados a esos ARN; IMDSv2 obligatorio y disco cifrado (`main.tf:111-122`, `iam.tf:42-85`). Despliegue por S3 + SSM con verificación SHA-256 y rollback automático si `/health/ready` no responde (`instalar_release.sh:127-133`). Límites a admitir: CI no ejecuta `plan/apply` ni el test de regresión del scoring; el state de Terraform es local y de un solo operador; no hay CSP; `t3.small` es el default del código aunque lo desplegado es `t3.medium`; y la latencia medida (p95 3,1 s) incumple el objetivo de 500 ms extremo a extremo por los ~20 viajes a Redis/Postgres desde la EC2 (`docs/verificacion/mediciones_aws_20261018.md:93`).
