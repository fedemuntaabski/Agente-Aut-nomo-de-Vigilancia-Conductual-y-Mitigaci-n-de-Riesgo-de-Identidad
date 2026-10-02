# Resumen — Secrets Manager → SSM Parameter Store

**Fecha:** 2026-09-10
**Alcance:** edición de código Terraform únicamente. No se ejecutó `terraform init`, `plan` ni `apply`, no se llamó al AWS CLI, no se creó ni modificó ningún recurso real, no se hizo ningún commit.
**Archivo:** este resumen no debe commitearse.

El código de `infra/` nunca se aplicó, así que no hubo state real, ni drift, ni migración de valores: es una reescritura limpia.

---

## Por qué

Secrets Manager cobra **USD 0.40 por secreto por mes**. Con 11 secretos son USD 4.40/mes fijos, el rubro más caro de todo el stack.

SSM Parameter Store con tipo `SecureString` cubre el mismo caso de uso —valor cifrado en reposo, leído por la instancia con su rol de IAM— y en tier Standard es **gratis** hasta 10.000 parámetros de 4 KB cada uno. Este proyecto usa 11, de pocos bytes.

Lo que se dejó en el camino y no se usaba: rotación automática, replicación cross-region, versionado con etapas (`AWSCURRENT`/`AWSPREVIOUS`) y políticas de recurso por secreto.

---

## Diff conceptual

### Recursos

| Antes | Ahora |
|---|---|
| `aws_secretsmanager_secret.this` (×11) | `aws_ssm_parameter.this` (×11) |
| `aws_secretsmanager_secret_version.placeholder` (×11) | — (el valor va en el mismo recurso) |
| — | `data.aws_kms_alias.ssm` (nuevo) |

De 22 recursos a 11, más un data source.

### Atributos que cambiaron

| Antes | Ahora | Por qué |
|---|---|---|
| `name = "pfi-ueba/VAR"` | `name = "/pfi-ueba/VAR"` | SSM exige barra inicial para nombres jerárquicos; sin ella solo admite nombres de un nivel, sin barras. |
| `secret_string = "PLACEHOLDER…"` | `value = "PLACEHOLDER…"` | Distinto nombre de atributo. |
| `ignore_changes = [secret_string]` | `ignore_changes = [value]` | Mismo propósito: Terraform nunca pisa el valor real cargado a mano. |
| `recovery_window_in_days = 0` | — | SSM borra de inmediato y no bloquea el nombre. El problema que ese argumento resolvía no existe. |
| — | `type = "SecureString"` | Es lo que activa el cifrado con KMS. |
| — | `tier = "Standard"` | Explícito: es el tier gratuito. `Advanced` cobra por parámetro. |

Sin `key_id`: se usa la key administrada `alias/aws/ssm`, que no cuesta nada. Una KMS key propia serían USD 1/mes y se comería buena parte del ahorro.

### Permisos de IAM

**Antes** — un statement:

```hcl
actions = ["secretsmanager:GetSecretValue", "secretsmanager:DescribeSecret"]
resources = [for s in aws_secretsmanager_secret.this : s.arn]
```

**Ahora** — dos statements:

```hcl
# LeerParametrosDelProyecto
actions   = ["ssm:GetParameter", "ssm:GetParameters"]
resources = [for p in aws_ssm_parameter.this : p.arn]

# DescifrarParametrosSecureString
actions   = ["kms:Decrypt"]
resources = [data.aws_kms_alias.ssm.target_key_arn]
```

Los dos statements de S3 (bucket de deploy) no se tocaron. Se mantiene el criterio original: ARNs explícitos, sin wildcard de recurso, sin `AdministratorAccess`.

### Sobre el statement de KMS

Con la key por default es **técnicamente redundante**: la key policy de `aws/ssm` ya concede `kms:Decrypt` a los principals de la cuenta bajo condición `kms:ViaService`, así que `get-parameter --with-decryption` funciona con solo el permiso de SSM. Se incluyó igual, según decidiste, por dos razones: deja el permiso explícito y auditable en vez de implícito en una key policy que no controlamos, y si algún día se migra a una KMS key propia el statement ya está y solo cambia el data source.

El `data.aws_kms_alias.ssm` lleva `depends_on = [aws_ssm_parameter.this]` porque **la key `aws/ssm` se crea recién cuando la cuenta guarda su primer SecureString**. Sin esa espera, el data source podría no encontrar nada en el primer apply de una cuenta nueva.

> **Efecto esperado en el `plan`:** al depender de un recurso, el data source se resuelve en apply-time, así que `aws_iam_role_policy.api` va a figurar como *known after apply*. No es un error — conviene saberlo para no confundirlo con uno.

### El lector de la instancia

Única línea funcional que cambió en `fetch-secrets.sh`:

```diff
-valor="$(aws secretsmanager get-secret-value \
-  --region "$REGION" --secret-id "$PREFIX/$nombre" \
-  --query SecretString --output text 2>/dev/null || true)"
+valor="$(aws ssm get-parameter \
+  --region "$REGION" --name "$PREFIX/$nombre" \
+  --with-decryption --query Parameter.Value \
+  --output text 2>/dev/null || true)"
```

`$PREFIX` ya trae la barra inicial, así que la interpolación no se tocó.

Todo lo demás del script se conservó intacto: omitir valores vacíos o `None`, omitir los que siguen en `PLACEHOLDER_CARGAR_MANUALMENTE`, omitir los que tengan saltos de línea, y escribir `VAR=valor` crudo sin comillas para `docker --env-file`. El nombre del archivo tampoco cambió — está referenciado desde el `ExecStartPre` de la unit de systemd.

---

## Archivos tocados

| Archivo | Qué cambió |
|---|---|
| `infra/secrets.tf` | Reescrito. `aws_ssm_parameter` con `for_each` sobre el mismo `local.secretos` de siempre. `local.secret_prefix` pasa de `var.project_name` a `"/${var.project_name}"`. |
| `infra/iam.tf` | Statement de lectura reemplazado; statement de KMS y data source `aws_kms_alias` agregados. |
| `infra/user_data.sh.tftpl` | La llamada al CLI en `fetch-secrets.sh`, más cuatro comentarios. |
| `infra/outputs.tf` | `nombres_secrets` → `nombres_parametros`, apuntando a los paths de SSM. |
| `infra/README.md` | Sección "Cargar los secrets reales" con el comando nuevo y los 11 paths con prefijo; tabla de costos; menciones sueltas en "Operación", tabla de archivos y "Lo que este código NO hace". |

**Además, tres cadenas de prosa desactualizadas** en archivos que habías marcado como intocables. Lo propuse en el plan y lo aprobaste:

- `infra/main.tf:6` — comentario de cabecera de la sección de red.
- `infra/main.tf:67` — el `description` de la regla de egress. Ojo: es un **atributo de recurso**, no un comentario; en un stack ya aplicado aparecería como diff. Acá no, porque nunca se aplicó.
- `infra/terraform.tfvars.example:4` — "Esos van a Secrets Manager".

`local.secret_prefix` y `local.secretos` conservan sus nombres exactos, que es lo que permitió no tocar la interpolación de `main.tf:108` donde se renderiza el `user_data`.

**Sin cambios:** `frontend.tf`, `strip_api_prefix.js`, `variables.tf`, `.gitignore`. Nada fuera de `infra/`.

---

## Cómo cargar los valores ahora

```bash
aws ssm put-parameter \
  --region us-east-1 \
  --name /pfi-ueba/SCORING_ADMIN_KEY \
  --type SecureString \
  --overwrite \
  --value 'valor-real-aca'
```

`--overwrite` es **obligatorio**: sin él, `put-parameter` sobre un parámetro que ya existe falla con `ParameterAlreadyExists`, y los 11 existen desde el `apply` con su placeholder. Era el error más fácil de comerse en esta migración.

Por consola: Systems Manager → Parameter Store → el parámetro → *Edit*.

Paths: `/pfi-ueba/` + `SUPABASE_DB_URL`, `REDIS_URL`, `SCORING_API_KEY`, `SCORING_ADMIN_KEY`, `ADMIN_PASSWORD`, `OPERADOR_PASSWORD`, `SMTP_USER`, `SMTP_PASSWORD`, `GEMINI_API_KEY`, `HMAC_SECRET_KEY`, `ANONYMIZATION_SALT`. También salen del output `nombres_parametros`.

---

## Costos actualizados (us-east-1)

| Recurso | Antes | Ahora |
|---|---|---|
| EC2 t3.micro encendida | ~USD 0.0104/h (Free Tier: 750 h/mes) | sin cambios |
| EC2 apagada | USD 0 de cómputo | sin cambios |
| EBS gp3 30 GB | ~USD 2.40/mes | sin cambios |
| Elastic IP | ~USD 3.60/mes | sin cambios |
| S3 + CloudFront | centavos | sin cambios |
| Almacén de secretos | **USD 4.40/mes** (Secrets Manager) | **USD 0** (Parameter Store Standard) |
| KMS | — | **USD 0** (`alias/aws/ssm`, administrada por AWS) |

**Ahorro: USD 4.40/mes**, o sea ~USD 53/año.

> **Corrección sobre la cifra que mencionaste.** Planteaste que el piso bajaría a ~USD 3.60 "dominado solo por la Elastic IP", pero eso deja afuera el disco: los 30 GB de EBS gp3 se cobran esté la instancia encendida o apagada (~USD 2.40/mes). **El piso real con todo apagado queda en ~USD 6/mes**: EBS 2.40 + Elastic IP 3.60. El README quedó escrito con esa cifra.

Para bajar más, si hiciera falta: achicar `root_volume_gb` (está en 30, el tope del Free Tier de EBS) si la imagen con TensorFlow entra más apretada, o liberar la Elastic IP mientras el stack no se usa — a costa de perder la IP fija y tener que rehacer el origin de CloudFront.

---

## Verificación pendiente

Terraform **no está instalado en esta máquina**, así que el código no pudo validarse ni con `validate`. Cuando lo instales:

```bash
terraform fmt -check -recursive infra/
terraform -chdir=infra init -backend=false
terraform -chdir=infra validate
```

Ya verificado en esta sesión por grep: **cero referencias vivas** a `secretsmanager`, `aws_secretsmanager_*`, `nombres_secrets`, `--secret-id`, `SecretString` o `secret_string` en todo `infra/`. Las únicas menciones de "Secrets Manager" que quedan son las que explican *por qué* se migró (cabecera de `secrets.tf` y sección de costos del README).

Chequeo de que no se coló nada sensible:

```bash
git grep -nE "(password|secret|key)\s*=\s*\"[^\"]{8,}\"" infra/
```

Solo deberían aparecer los `PLACEHOLDER_CARGAR_MANUALMENTE`.

Prueba funcional, cuando se aplique: cargar un parámetro con `put-parameter --overwrite`, correr `sudo /usr/local/bin/fetch-secrets.sh` en la instancia y verificar que `/etc/scoring/api.env` tiene esa variable y **no** las que siguen en placeholder.

---

## Sigue pendiente de la sesión anterior

El tipo de cuenta de AWS todavía no está confirmado (`docs/general/preguntas_abiertas_migracion_aws_20260905.md:558`). Si resulta ser **AWS Academy / Learner Lab**, el `aws_iam_role` propio falla porque esas cuentas fuerzan `LabRole`. Ese riesgo no cambió con esta migración — si acaso baja un poco, porque Parameter Store suele estar permitido en cuentas educativas donde Secrets Manager no lo está.
