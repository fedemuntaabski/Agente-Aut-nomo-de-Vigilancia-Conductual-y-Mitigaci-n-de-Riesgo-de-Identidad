# Arquitectura AWS actual (vigente)

Fuente: `infra/*.tf`, `infra/user_data.sh.tftpl`, `infra/deploy/**` y `infra/terraform.tfvars` (local), rama `chore/revision-scripts-infra` (2026-10-16). Revisión estática: no se consultó AWS. Valores secretos enmascarados; no se muestra el id de cuenta.

## 1. Resumen

- Región única: **`us-east-2`** (un SCP de la Organization deniega las demás; `us-east-1` da explicit deny). Profile de AWS CLI de los scripts: `pfi`.
- Una sola instancia **EC2** (Amazon Linux 2023, x86_64, **sin Docker**) con la API (uvicorn bajo systemd), **Caddy** (HTTPS + dashboard + proxy) y, opcionalmente, **Keycloak**.
- **CloudFront NO está desplegado.** `cloudfront_habilitado = false` (default y tfvars). Con ese valor Terraform no crea la distribución, ni la bucket policy del frontend, ni la regla `:8001` del Security Group. Quedan en el state solo el OAC y las 2 CloudFront Functions (costo 0, sin uso). Motivo: la cuenta necesita verificación por soporte de AWS.
- **Apagado por defecto:** `instancia_encendida = false` → `aws_ec2_instance_state` deja la EC2 en `stopped`. Hay que prenderla a mano (`prender.ps1`) y apagarla (`apagar.ps1`).
- Redis (Upstash) y Postgres (Supabase) son **externos**, no están en AWS; se alcanzan por internet.

## 2. Recursos (Terraform)

| Recurso | Nombre / detalle | Archivo |
|---|---|---|
| VPC y subnet | **default** de la cuenta (IDs fijados en `variables.tf` por SCP: no hay data source). Sin VPC propia, sin subnets privadas, sin NAT | `main.tf`, `variables.tf` |
| Security Group | `pfi-ueba-api-sg` | `main.tf` |
| EC2 | `pfi-ueba-api`; tipo por default `t3.small`, **`t3.medium` en `terraform.tfvars` local** (por Keycloak); créditos CPU `unlimited`; IMDSv2 obligatorio; AMI AL2023 fija | `main.tf` |
| EBS raíz | gp3, 30 GB (var `root_volume_gb`), cifrado, `delete_on_termination` | `main.tf` |
| Elastic IP | `pfi-ueba-api-eip`, asociada a la instancia; da IP fija entre stop/start | `main.tf` |
| Estado de la EC2 | `aws_ec2_instance_state`: `stopped` salvo `instancia_encendida=true` | `main.tf` |
| S3 deploy | `pfi-ueba-deploy-<cuenta>`: releases de la API y `frontend/<id>/`; privado, cifrado AES256, public access block | `main.tf` |
| S3 frontend | `pfi-ueba-frontend-<cuenta>`: origen de CloudFront. **Sin uso en plan B** (la EC2 no puede leerlo) | `frontend.tf` |
| SSM Parameter Store | 11 `SecureString` Standard, clave KMS administrada `aws/ssm` | `secrets.tf` |
| IAM | rol `pfi-ueba-api-role` + instance profile `pfi-ueba-api-profile` | `iam.tf` |
| CloudFront | distribución **inexistente** (`count=0`); OAC + 2 Functions (`strip-api-prefix`, `spa-rewrite`) presentes en state, inactivos | `frontend.tf` |
| Tags | `Proyecto=PFI-UEBA`, `Entorno=demo`, `ManagedBy=terraform` (default_tags) + `Name` por recurso | `versions.tf`, `variables.tf` |

State de Terraform: **local**, en una sola PC, sin locking ni backend remoto. Contiene los valores de SSM en claro una vez cargados: tratarlo como secreto.

## 3. Red y puertos

Security Group `pfi-ueba-api-sg` (ingress):

| Puerto | Origen | Para qué | Condición |
|---|---|---|---|
| 443/tcp | 0.0.0.0/0 | Caddy: dashboard y `/api/*` (navegador y agente PEP) | siempre |
| 80/tcp | 0.0.0.0/0 | Caddy: challenge ACME HTTP-01 y redirección a HTTPS | siempre |
| 8001/tcp | prefix list `com.amazonaws.global.cloudfront.origin-facing` | origin de CloudFront | **solo con `cloudfront_habilitado=true` → hoy NO existe** |

- Egress: todo abierto (Upstash, Supabase, SSM, Gemini, SMTP, GitHub, repos de paquetes).
- **Sin SSH.** Administración solo por SSM Session Manager / Run Command.
- Puertos internos de la EC2 (loopback, no expuestos): API uvicorn `127.0.0.1:8001`; Keycloak `127.0.0.1:8080` (relative path `/auth`). Original `user_data` arranca uvicorn en `0.0.0.0:8001`; `instalar_caddy.sh` agrega un drop-in de systemd que lo pasa a `127.0.0.1`. Hasta correr `instalar_caddy.ps1` la API escucha en `0.0.0.0:8001`, pero el SG no admite tráfico en ese puerto desde internet.
- Dominio: sin dominio propio. Host `https://<ip-con-guiones>.sslip.io` (derivado de la Elastic IP, p. ej. `1-2-3-4.sslip.io`); certificado de Let's Encrypt/ZeroSSL emitido por Caddy. Si la EIP cambia, cambia el host y se emite otro certificado.

## 4. Rutas en Caddy (`infra/deploy/caddy/Caddyfile`)

| Ruta | Destino |
|---|---|
| `/api/*` | `handle_path` (quita el prefijo `/api`) → `127.0.0.1:8001` (FastAPI, rutas en la raíz) |
| `/auth/*` | `127.0.0.1:8080` (Keycloak). `/auth/admin*` y `/auth/realms/master*` responden 404 |
| resto | archivos estáticos de `/srv/pfi-frontend` (symlink al `dist/` activo, `try_files → /index.html`); `index.html` con `no-cache`, `/assets/*` inmutable |

## 5. Secretos (SSM Parameter Store)

Path `/pfi-ueba/<VARIABLE>`; el nombre del parámetro es el de la variable de entorno que lee la API. Terraform los crea con un placeholder y **nunca pisa** el valor real (`ignore_changes=[value]`).

| Parámetro | Valor |
|---|---|
| `SUPABASE_DB_URL`, `REDIS_URL` | `********` |
| `SCORING_API_KEY`, `SCORING_ADMIN_KEY` | `********` |
| `ADMIN_PASSWORD`, `OPERADOR_PASSWORD` | `********` |
| `SMTP_USER`, `SMTP_PASSWORD`, `GEMINI_API_KEY` | `********` |
| `HMAC_SECRET_KEY`, `ANONYMIZATION_SALT` | `********` (módulos hoy no integrados) |

Al arrancar `scoring-api`, `ExecStartPre=+/usr/local/bin/fetch-secrets.sh` lee los 11 con `ssm get-parameter --with-decryption`, **omite** los que siguen en placeholder y escribe `/etc/scoring/api.env` (0600, root). La key del agente PEP **no** está en SSM: se da de alta en Redis con `scripts/manage_agent_key.py alta`. Los secretos de Keycloak se generan en la instancia (`/etc/scoring/keycloak.env`).

Config no secreta en `/etc/scoring/config.env`: `SCORING_REPO_ROOT=/opt/scoring/current`, `SCORING_STRICT_AUTH=1`, `SCORING_DISABLE_SCHEDULER=1`, `SCORING_DISABLE_DOCS=1`, `SMTP_HOST/PORT`, `NOTIF_COOLDOWN_SEC`. Sin `IAM_PROVIDER` (default `none`) salvo que se instale Keycloak (drop-in `iam.conf`).

## 6. IAM

Rol de instancia `pfi-ueba-api-role` (trust: `ec2.amazonaws.com`):

- `ssm:GetParameter`, `ssm:GetParameters` sobre **los 11 ARNs** (lista explícita, sin comodín).
- `kms:Decrypt` sobre la key `alias/aws/ssm`.
- `s3:GetObject` sobre `pfi-ueba-deploy-<cuenta>/*` y `s3:ListBucket` sobre ese bucket. **No** puede leer el bucket del frontend.
- Política administrada `AmazonSSMManagedInstanceCore` (Session Manager / Run Command).

Quien opera usa un usuario IAM propio (`pfi-terraform`, profile `pfi`) restringido por un SCP de la Organization (sin `ec2:DescribeVpcs/Subnets`, `ssm:GetParameter` público, ni regiones distintas de us-east-2).

## 7. Flujo de una request (plan B vigente)

```
Navegador ──HTTPS 443──▶ <ip>.sslip.io  (Elastic IP → EC2, SG: 80/443)
Agente PEP ─HTTPS 443──▶ <ip>.sslip.io/api
                              │ Caddy (EC2)
        ┌─────────────────────┼───────────────────────────┐
        │ /api/*  (quita /api)│ /auth/*                   │ resto
        ▼                     ▼                           ▼
 uvicorn 127.0.0.1:8001   Keycloak 127.0.0.1:8080   /srv/pfi-frontend (dashboard)
 FastAPI = PDP (scoring)  (IAM, opcional)
        │
        ├──▶ Upstash Redis   (rediss://, estado vivo y config; internet)
        ├──▶ Supabase Postgres (Session Pooler; historial y eventos_crudos; internet)
        ├──▶ SMTP / Gemini   (opcional)
        └──▶ Keycloak :8080 por loopback (si IAM_PROVIDER lo incluye)
```

1. El navegador carga el dashboard por HTTPS desde Caddy y llama a `/api/...` en el mismo origen (`VITE_API_URL=/api`, sin CORS ni mixed content).
2. El agente PEP (en el host del usuario) usa `--api-url https://<host>.sslip.io/api` con su key individual; desde redes que solo dejan salir 443 funciona igual.
3. Caddy termina TLS, quita `/api` y reenvía a uvicorn por loopback. La API consulta Redis (fuente de verdad operativa) y escribe en Postgres (historial). Tanto Redis como Postgres se alcanzan por internet desde la EC2 (egress abierto, sin NAT).
4. Nada entra por 8001 desde fuera: no hay regla de SG para ese puerto en plan B.

Plan A (CloudFront, **inactivo**): navegador → CloudFront (`/*` → S3 con OAC y `spa-rewrite`; `/api/*` → EC2:8001 por HTTP con `strip-api-prefix`) con SG abierto en 8001 solo a la prefix list de CloudFront. Se reactiva con `cloudfront_habilitado=true` cuando AWS habilite la cuenta.

## 8. Qué está apagado / qué cobra

| Elemento | Estado por defecto | Costo |
|---|---|---|
| EC2 | **stopped** (`instancia_encendida=false`) | por hora solo si está running (t3.small ≈ USD 0,0208/h; t3.medium ≈ el doble) |
| Elastic IP | siempre asignada | ≈ USD 3,65/mes aunque esté apagada |
| EBS 30 GB gp3 | siempre | ≈ USD 2,40/mes |
| S3 (2 buckets), SSM Standard, KMS `aws/ssm`, IAM | siempre | ≈ 0 |
| CloudFront (distribución) | **no existe** | 0 |
| Caddy / Keycloak | se instalan por SSM con la EC2 prendida; dejan de correr al apagar | dentro del costo de la EC2 |
| **Total con todo apagado** | | **≈ USD 6/mes** |

## 9. Despliegue y operación (`infra/deploy/`)

`prender.ps1` / `apagar.ps1` / `estado.ps1` / `revisar_gastos.ps1` (operación y costos), `verificar_bootstrap.ps1` (primer apply), `empaquetar_api.ps1` → `desplegar_api.ps1` (release en S3 → `instalar_release.sh` por SSM; venv solo si cambian requirements; symlink `current`; rollback si no pasa `/health/ready`), `desplegar_frontend.ps1` (build `--mode aws` → bucket de deploy → `/srv/pfi-frontend` por SSM), `instalar_caddy.ps1`, `instalar_keycloak.ps1`. Orden de un arranque en frío: `prender` → (`instalar_keycloak`) → `instalar_caddy -Email …` → `desplegar_api` → `desplegar_frontend`.

Estructura en la EC2: `/opt/scoring/{venv, releases/<ts>, current}` (se conservan 2 releases), `/etc/scoring/{config.env, api.env, .bootstrap-ok}`, `/srv/pfi-frontend[-releases]`, `/etc/caddy`, `/opt/keycloak`.

## 10. Drift y puntos a confirmar

- `instance_type`: default `t3.small` en `variables.tf`, **`t3.medium` en `terraform.tfvars`** (gitignoreado). Confirmar con `terraform plan`/consola cuál rige; los textos de costo de los scripts hablan de `t3.small`.
- El `terraform.tfstate` local no lista `aws_s3_bucket` ni `aws_cloudfront_distribution` (esperable para CloudFront). Si los buckets existen en la cuenta (el README dice que sí), confirmar con `terraform state list` que el state es el vigente.
- Comentarios y textos que aún describen CloudFront como camino principal (README, descripciones del SG y de outputs, `user_data.sh.tftpl`) están desactualizados; no se tocan los `.tf` (cambiar `user_data` reemplaza la instancia).
- Riesgos aceptados: HTTP plano solo en plan A; sin backups, alarmas ni monitoreo propios; sin SSH (si SSM falla, se recrea la instancia); la API local y la de AWS comparten Redis y Supabase (correr una sola a la vez).
