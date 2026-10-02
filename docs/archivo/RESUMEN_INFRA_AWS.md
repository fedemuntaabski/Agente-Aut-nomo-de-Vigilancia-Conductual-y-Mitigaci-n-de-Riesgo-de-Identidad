# Resumen — Terraform de migración a AWS

**Fecha:** 2026-09-10
**Alcance:** generación de código Terraform únicamente. No se ejecutó `terraform init`, `plan` ni `apply`, no se llamó al AWS CLI, no se creó ningún recurso real, no se hizo ningún commit.
**Archivo:** este resumen no debe commitearse.

---

## Qué se generó

Once archivos, todos dentro de `infra/`. **Nada fuera de esa carpeta se tocó.**

| Archivo | Contenido |
|---|---|
| `versions.tf` | Terraform ≥ 1.5, provider AWS ~> 5.60, región desde variable, `default_tags`. State local, sin backend remoto. |
| `variables.tf` | 11 variables. Dos sin default (obligatorias): `ssh_allowed_cidr` y `ssh_public_key`. |
| `main.tf` | VPC/subnet default, Security Group, AMI por parámetro de SSM, key pair, instancia EC2, Elastic IP, estado apagado, bucket de deploy. |
| `frontend.tf` | Bucket S3 privado, Origin Access Control, CloudFront Function, distribución con dos origins. |
| `secrets.tf` | Los 11 secrets pedidos, creados con placeholder. |
| `iam.tf` | Rol de instancia, policy inline acotada, instance profile. |
| `outputs.tf` | 14 outputs: URLs, IP, IDs y los comandos de prender/apagar ya armados. |
| `user_data.sh.tftpl` | Bootstrap del host: swap, Docker, lector de secrets, unit de systemd. |
| `strip_api_prefix.js` | CloudFront Function que borra el prefijo `/api`. |
| `terraform.tfvars.example` | Plantilla, sin valores reales. |
| `.gitignore` | Excluye `*.tfstate*`, `*.tfvars`, `.terraform/`, `*.tfplan`. |
| `README.md` | Instrucciones completas de uso, operación, costos y limitaciones. |

---

## Decisiones tomadas durante la sesión

### 1. CloudFront proxya `/api/*` hacia la EC2

**Problema detectado:** CloudFront sirve el dashboard por HTTPS. Un `fetch("http://<elastic-ip>:8001")` desde esa página lo bloquea el navegador por *mixed content*. El diseño original —frontend en CloudFront, API por HTTP directo— no habría funcionado en un navegador.

**Solución (elegida por vos):** un segundo origin en la misma distribución, apuntando al DNS público de la Elastic IP, con `origin_protocol_policy = "http-only"` y `http_port = 8001`. El navegador ve una llamada same-origin sobre HTTPS; el salto en texto plano ocurre dentro de la red de AWS. Sin dominio propio, sin ACM, sin costo extra.

**Detalle que apareció al implementarlo:** las rutas de la API viven en la raíz (`/eventos`, `/usuarios`, `/config/*` — `api/app/scoring/routes.py:129-635`), sin prefijo `/api`. Por eso hizo falta `strip_api_prefix.js`, una CloudFront Function en el evento *viewer-request*, asociada solo a ese behavior.

**Consecuencia fuera de `infra/`:** el frontend debe buildearse con `VITE_API_URL=/api`.

### 2. SSH obligatorio y explícito

`ssh_allowed_cidr` no tiene default: sin declararlo en `terraform.tfvars` (gitignoreado), Terraform no aplica. Lo mismo con `ssh_public_key`.

### 3. `t3.micro` + 2 GB de swap

`api/requirements.txt` incluye TensorFlow (~600 MB instalado) y el `lifespan` carga el autoencoder LSTM en memoria; `t3.micro` tiene 1 GiB de RAM. El `user_data` crea un swapfile de 2 GB en el primer boot. Si el arranque muere igual, `instance_type = "t3.small"` es una sola línea en `terraform.tfvars`.

---

## Cómo aplicarlo

```bash
cd infra
cp terraform.tfvars.example terraform.tfvars
# completar ssh_allowed_cidr (curl -s https://checkip.amazonaws.com) y ssh_public_key

terraform init
terraform plan
terraform apply     # 10-20 min la primera vez, CloudFront se propaga lento
```

Al terminar, la instancia queda **apagada**. Los pasos siguientes (cargar secrets, prender, desplegar API, desplegar frontend) están detallados en `infra/README.md`.

### Validación estática antes de aplicar

Terraform **no está instalado** en esta máquina (`terraform version` → command not found), así que el código no pudo verificarse ni siquiera con `validate`. Cuando lo instales:

```bash
terraform fmt -check -recursive infra/
terraform -chdir=infra init -backend=false
terraform -chdir=infra validate
```

Y un chequeo de que no se coló nada sensible:

```bash
git grep -nE "(password|secret|key)\s*=\s*\"[^\"]{8,}\"" infra/
```

Solo deberían aparecer los `PLACEHOLDER_CARGAR_MANUALMENTE`.

---

## Los 11 secrets

Terraform crea los contenedores con valor `PLACEHOLDER_CARGAR_MANUALMENTE`. Los valores reales se cargan por afuera y Terraform **nunca los pisa** (`lifecycle { ignore_changes = [secret_string] }`).

```bash
aws secretsmanager put-secret-value \
  --region us-east-1 \
  --secret-id pfi-ueba/SCORING_ADMIN_KEY \
  --secret-string 'valor-real'
```

Nombres: `pfi-ueba/` + `SUPABASE_DB_URL`, `REDIS_URL`, `SCORING_API_KEY`, `SCORING_ADMIN_KEY`, `ADMIN_PASSWORD`, `OPERADOR_PASSWORD`, `SMTP_USER`, `SMTP_PASSWORD`, `GEMINI_API_KEY`, `HMAC_SECRET_KEY`, `ANONYMIZATION_SALT`.

Dos detalles que importan:

- `recovery_window_in_days = 0`. Sin esto, un `terraform destroy` bloquea los nombres 30 días y el stack no se puede recrear.
- El script `fetch-secrets.sh` de la instancia **omite** cualquier secret que siga con el placeholder. Dejar `SCORING_ADMIN_KEY` con un valor público y conocido sería peor que no tenerla.

---

## Qué falta configurar a mano

1. **Cargar los 11 secrets** con valores reales (paso 3 del README).
2. **Desplegar la API.** El `user_data` deja el host listo —Docker, swap, lector de secrets, unit `scoring-api.service` habilitada— pero no construye la imagen: en el primer boot no existe. Hay que llevar el repo a la instancia y correr `docker build -f docker_config/Dockerfile.api`.
3. **Copiar los artefactos del modelo.** El Dockerfile no los hornea, los espera montados. Son 9 archivos, ~3.2 MB (`api/app/scoring/artifacts.py:35-45`); de `data/feature` solo se leen tres `.pkl` chicos, **no** los 519 MB de `lstm_sequences.npy`. Hay que respetar el layout (`/app/scripts/models`, `/app/data/feature`, `/app/models/score_hibrido`) y agregar los `-v ...:ro` al `ExecStart` de la unit. El bucket de deploy existe para esto y el rol ya tiene permiso de lectura.
4. **Buildear y subir el frontend** con `VITE_API_URL=/api`, `aws s3 sync` e invalidación de CloudFront.
5. **Completar `SCORING_CORS_ORIGINS`** en `/etc/scoring/config.env` con el dominio de CloudFront.
6. **Apuntar el agente** con `--api-url http://<elastic-ip>:8001` (no tiene variable de entorno, solo el flag).
7. **GitHub Actions**: secrets y variables, más el `.yml`. Fuera del alcance de esta sesión, como pediste.

---

## Seguridad — qué quedó bien y qué no

**Bien:**
- Ningún secreto real en ningún `.tf`. Todo va a Secrets Manager.
- `terraform.tfvars` y `*.tfstate*` gitignoreados.
- Policy IAM con lista explícita de ARNs, sin wildcard de recurso, sin `AdministratorAccess`.
- Bucket del frontend privado con OAC, y bucket policy condicionada por `AWS:SourceArn` — otra distribución de otra cuenta no puede usarlo como origin.
- IMDSv2 obligatorio (`http_tokens = "required"`): un SSRF en la app no alcanza las credenciales del rol.
- Disco raíz cifrado, buckets con SSE, public access block completo.
- `SCORING_STRICT_AUTH=1` por default: sin keys cargadas la API responde 503 en vez de quedar fail-open.

**Limitaciones aceptadas, documentadas en el README:**
- Puerto 8001 abierto a `0.0.0.0/0` por default, porque el agente PEP corre fuera de AWS con IP dinámica. La API queda alcanzable sin pasar por CloudFront; la defensa real son las API keys.
- El salto CloudFront → EC2 va en HTTP plano. Cerrarlo pide un ALB con ACM, fuera del alcance decidido.
- State local sin locking ni backup.
- Sin alarmas ni monitoreo.

---

## Costos aproximados

| Recurso | Costo |
|---|---|
| EC2 t3.micro encendida | ~USD 0.0104/h (Free Tier: 750 h/mes el primer año) |
| EC2 apagada | USD 0 de cómputo |
| EBS gp3 30 GB | ~USD 2.40/mes, esté encendida o no |
| Elastic IP | ~USD 3.60/mes, **también con la instancia apagada** |
| S3 + CloudFront | centavos con tráfico de demo |
| Secrets Manager | USD 0.40/mes × 11 ≈ **USD 4.40/mes** |

Piso mensual con todo apagado: **~USD 10**, dominado por Secrets Manager y la Elastic IP. Si molesta, la alternativa es SSM Parameter Store (`SecureString`, gratis), a costa de reescribir `secrets.tf` y el lector del `user_data`.

---

## Riesgo pendiente de confirmar

El tipo de cuenta de AWS sigue sin estar definido en el repo — es la pregunta 1 del Grupo B en `docs/general/preguntas_abiertas_migracion_aws_20260905.md:558`. Si resulta ser **AWS Academy / Learner Lab**, hay restricciones fuertes que este código no contempla: tipos de instancia limitados, rol de instancia forzado a `LabRole` (el `aws_iam_role` propio fallaría), y en algunos casos CloudFront y Secrets Manager directamente bloqueados. Vale la pena confirmarlo antes del primer `apply`.
