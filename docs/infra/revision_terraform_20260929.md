# Revisión de `infra/` (Terraform) — 2026-09-29

Rama: `analysis/revision-terraform` (creada desde `fix/auditoria-v7-altas`, 03844cd). Sin commit ni push.
Alcance: solo lectura. No se aplicó, desplegó ni corrigió nada. `terraform fmt -check -recursive` y `terraform validate` corridos: **ambos OK** (Terraform v1.16.4, provider aws v5.100.0).
Parte F (cuenta real): **no ejecutada** — pendiente de aprobación del autor (ver `docs/infra/parte_f_aprobaciones_20260929.md`). Todo lo que se dice del estado de la cuenta sale del `terraform.tfstate` local (extraído sin imprimir secretos) y es **evidencia indirecta**, no verificada contra AWS.

---

## 0. ALERTAS

Sin recursos verificados como prendidos (no se consultó la cuenta). Pero:

1. **Posible EC2 prendida — SIN VERIFICAR.** El state trae `aws_instance.api.instance_state = running` (dato viejo, de la creación) y `aws_ec2_instance_state.api.state = stopped`. Lo más probable es que esté apagada, pero solo la Parte F lo confirma. Aunque esté apagada, la Elastic IP y el EBS cobran (~USD 6/mes).
2. **Secreto de administrador dentro del build local del frontend (`frontend/dist/`).** `frontend/.env` define `VITE_SCORING_ADMIN_KEY` con valor, y **1 archivo de `frontend/dist/assets/` contiene ese valor** (comprobado por coincidencia exacta, valor no impreso). Si se hace `aws s3 sync ../frontend/dist/` tal como dice `infra/README.md:212`, la clave de administrador queda pública en CloudFront. **Bloqueante para el deploy del frontend.** Si esa clave es la misma que se cargue como `SCORING_ADMIN_KEY` en AWS, hay que rotarla. `dist/` y `.env` están gitignoreados (no hay fuga por git).
3. **`infra/tfplan_check.binary` está versionado en git** (commit 556c6b8; el `.gitignore` de infra solo cubre `*.tfplan`). Un plan binario puede incluir valores de variables y de recursos. No se abrió. El repo es privado, pero conviene sacarlo del índice.
4. **Secretos en texto plano en archivos versionados de `infra/` y `.github/`: ninguno.** Solo placeholders (`203.0.113.10/32` es una IP de documentación, `ssh-ed25519 ...` de ejemplo). La IP doméstica real y la clave pública SSH están en `terraform.tfvars` y en el state, ambos gitignoreados.
5. **El state local guardará secretos en claro** apenas cargues valores reales en SSM y corras un `plan`/`refresh` (hoy los 11 valores en el state son el placeholder). `terraform.tfstate` está gitignoreado (`infra/.gitignore:3`), pero vive solo en tu disco.

---

## 1. Resumen ejecutivo

**¿El Terraform está bien?** El código es prolijo y `validate` pasa. La parte de seguridad de red/IAM/S3 está mayormente bien pensada (bucket privado con OAC, IMDSv2 obligatorio, EBS cifrado, IAM sin comodines, secretos en SSM con `ignore_changes`, fail-closed con `SCORING_STRICT_AUTH=1`).

**¿Alcanza para una demo de punta a punta hoy? No.** Tiene bloqueantes en el despliegue de la aplicación y en el estado real de lo creado.

**Top 5 problemas, por gravedad**

| # | Problema | Gravedad |
|---|---|---|
| 1 | La API **no puede arrancar** en la EC2: la unit de systemd no monta los artefactos del modelo, y no existe la imagen ni ningún mecanismo que lleve código y artefactos (gitignoreados) a la instancia. `load_artifacts` hace `SystemExit(1)` si falta uno. | Bloqueante |
| 2 | **Región inconsistente y apply parcial:** el state tiene todo en `us-east-2`; el código y el README dicen `us-east-1`; **CloudFront nunca se creó** (no está en el state). Sin CloudFront no hay 443 para navegador ni agente. Un `plan` sin la variable de región apuntaría a otra región. | Bloqueante |
| 3 | **El agente no llega a la API desde la facultad** con el diseño actual (HTTP directo a `:8001`, y el SG está abierto a una IP doméstica /32). Hay que usar `https://<cloudfront>/api`. | Bloqueante |
| 4 | **Clave de admin horneada en `frontend/dist/`** (alerta 2). Un `s3 sync` la publica. | Bloqueante |
| 5 | Riesgo de OOM/arranque muy lento (TensorFlow en 1 GB + swap), CPU en modo `unlimited` (cobro posible) y `/docs` público por `:8001`. | Alto / Observación |

Otros relevantes: los `custom_error_response` 403/404→`index.html` (`frontend.tf:178-190`) probablemente también pisan los 403/404 reales de la API por `/api/*` (Observación alta, sección 3); `IAM_PROVIDER=mock` en el `.env` generado; SSH abierto sin SSM Session Manager; State local (dos computadoras); README dice "no se aplicó nunca" y no es cierto; scheduler de reentrenamiento en la EC2 comparte Redis/Supabase con la API local.

---

## 2. Inventario (Parte A)

### 2.1 Archivos de `infra/`

| Archivo | Qué hace |
|---|---|
| `versions.tf` | `required_version >= 1.5`, provider `hashicorp/aws ~> 5.60`, provider con `default_tags`, `data.aws_caller_identity`. Comentario: state local, sin backend remoto. |
| `variables.tf` | 12 variables (región, nombre, tags, EC2, red, SSH). |
| `main.tf` | Security Group + reglas, key pair, EC2, Elastic IP, estado de la instancia, bucket de deploy. |
| `frontend.tf` | Bucket del frontend, OAC, política de bucket, CloudFront Function y distribución. |
| `secrets.tf` | 11 parámetros SSM `SecureString` con placeholder. |
| `iam.tf` | Rol/instance profile de la EC2 y su política. |
| `outputs.tf` | 13 outputs (URLs, IP, comandos prender/apagar, nombres de parámetros). |
| `user_data.sh.tftpl` | Bootstrap: swap, Docker, `config.env`, `fetch-secrets.sh`, unit systemd. |
| `strip_api_prefix.js` | CloudFront Function: quita `/api`. |
| `terraform.tfvars.example` | Plantilla de variables. |
| `README.md` | Guía de uso (desactualizada en puntos clave, ver 2.5). |
| `.terraform.lock.hcl` | **Versionado** (aws 5.100.0). |
| `.gitignore` | Ignora state, tfvars, `.terraform/`, `*.tfplan`. |
| `terraform.tfstate` / `terraform.tfvars` | Locales, gitignoreados. Serial 36. |
| `tfplan_check.binary` | **Versionado** (ver alerta 3). |

Versiones: Terraform `>= 1.5` (sin tope superior; local y CI usan 1.16.4). Provider `~> 5.60`, lock en 5.100.0. Pineado razonablemente; el lock está versionado.

### 2.2 Recursos

| Tipo | Nombre | Archivo:línea | Propósito | Costo |
|---|---|---|---|---|
| `aws_security_group` | `api` | main.tf:28 | SG de la API | Ninguno |
| `aws_vpc_security_group_ingress_rule` | `api_app` | main.tf:38 | :8001 desde `api_allowed_cidr` (agente directo) | Ninguno |
| `aws_vpc_security_group_ingress_rule` | `api_cloudfront` | main.tf:55 | :8001 desde prefix list de CloudFront | Ninguno |
| `aws_vpc_security_group_ingress_rule` | `api_ssh` | main.tf:64 | SSH :22 desde `ssh_allowed_cidr` | Ninguno |
| `aws_vpc_security_group_egress_rule` | `api_todo` | main.tf:75 | Salida total | Ninguno |
| `aws_key_pair` | `api` | main.tf:86 | Clave SSH pública | Ninguno |
| `aws_instance` | `api` | main.tf:91 | EC2 t3.micro, gp3 30 GB | Por uso (instancia) + fijo (EBS ~2.40/mes) |
| `aws_eip` | `api` | main.tf:152 | IP fija y DNS estable | **Fijo ~3.60/mes**, también apagada |
| `aws_eip_association` | `api` | main.tf:160 | Asocia la EIP | Ninguno |
| `aws_ec2_instance_state` | `api` | main.tf:178 | Fuerza `running`/`stopped` | Ninguno |
| `aws_s3_bucket` + PAB + SSE | `deploy` | main.tf:196-221 | Bucket para código y artefactos | Centavos |
| `aws_s3_bucket` + PAB + SSE | `frontend` | frontend.tf:8-33 | Bucket privado del dashboard | Centavos |
| `aws_cloudfront_origin_access_control` | `frontend` | frontend.tf:35 | OAC hacia S3 | Ninguno |
| `aws_s3_bucket_policy` | `frontend` | frontend.tf:66 | Lectura solo desde la distribución | Ninguno |
| `aws_cloudfront_function` | `strip_api_prefix` | frontend.tf:94 | Reescribe `/api/x` → `/x` | Casi cero (free tier) |
| `aws_cloudfront_distribution` | `this` | frontend.tf:115 | Dominio HTTPS, S3 + proxy a EC2 | Por uso (free tier 1 TB) |
| `aws_ssm_parameter` | `this` (x11) | secrets.tf:42 | Secretos SecureString Standard | Gratis |
| `aws_iam_role` / `_role_policy` / `_instance_profile` | `api` | iam.tf:20,85,91 | Permisos de la EC2 | Ninguno |
| data sources | varios | iam.tf, frontend.tf, main.tf:51 | KMS alias, políticas de CloudFront, prefix list, identidad | Ninguno |

**En el state actual faltan** `aws_cloudfront_distribution.this` y `aws_s3_bucket_policy.frontend` (y por eso los outputs `cloudfront_url`/`cloudfront_distribution_id` tampoco existen).

### 2.3 Variables y outputs

| Variable | Default | Origen del valor |
|---|---|---|
| `aws_region` | `us-east-1` | Default; **el state indica que se aplicó con `us-east-2`** (no está en `terraform.tfvars`; probablemente `-var` o `TF_VAR_` puntual) |
| `project_name`, `tags_comunes`, `instance_type` (t3.micro), `root_volume_gb` (30), `swap_gb` (2), `instancia_encendida` (false), `api_port` (8001) | Sí | Default |
| `api_allowed_cidr` | `["0.0.0.0/0"]` | `terraform.tfvars` la angosta a un /32 doméstico |
| `vpc_id`, `subnet_id`, `ami_id` | Sí, **IDs fijos de la cuenta** (variables.tf:89, 98, 107) | Default en el código |
| `ssh_allowed_cidr`, `ssh_public_key` | **Obligatorias, sin default** | `terraform.tfvars` |

Secretos: **no** entran por variables de Terraform. Se crean 11 contenedores SSM con `PLACEHOLDER_CARGAR_MANUALMENTE` (`secrets.tf:57`) y `ignore_changes = [value]` (`secrets.tf:62`); el autor carga los valores reales por consola/CLI. Los outputs no exponen secretos.

### 2.4 Diagrama del flujo real que arma el código

```
                       (443, HTTPS, cert *.cloudfront.net)
 navegador ───────────►  CloudFront  [NO CREADO en el state]
                          │  /*          │  /api/*  (Function: quita "/api")
                          ▼              ▼  HTTP :8001, sin cache
                    S3 frontend      EC2 t3.micro (EIP, DNS público de la EIP)
                    (privado, OAC)     │  docker run --network host
                                       │  scoring-api:latest   ← NO EXISTE aún
                                       │  + artefactos          ← NO se montan
                                       │
 agente (Windows) ── HTTP :8001 directo (según README/outputs) ──► EC2   ✗ facultad bloquea
        └─ alternativa viable: HTTPS 443 → CloudFront → /api/*

 EC2 ──TLS──► Upstash Redis        (REDIS_URL, compartido con la API local)
     ──TLS──► Supabase Postgres    (SUPABASE_DB_URL, compartido)
     ──587──► smtp.gmail.com       (notificar_admin)
     ──HTTPS► Gemini               (texto de notificaciones, timeout 6 s)
     ──HTTPS► SSM Parameter Store  (fetch-secrets.sh en cada arranque, rol de instancia)
```

### 2.5 Diferencias contra el diseño declarado, `infra/README.md` y `CLAUDE.md`

| Tema | Diseño declarado / README / CLAUDE.md | Lo que hay realmente |
|---|---|---|
| Región | README: `us-east-1` | State: `us-east-2`. Código: default `us-east-1`. |
| "Nunca se aplicó" | `README.md:7` | El state (serial 36) prueba un apply parcial. |
| Agente → API | README: HTTP directo a `:8001` | Desde la facultad solo sirve 443: debe ir por CloudFront. |
| Créditos de CPU | Diseño: t3.micro barata | Sin `credit_specification`: queda `unlimited` (confirmado en el state). |
| Secretos "11 en SSM" | Igual | Igual (OK). |
| IAM acotado | Igual | Igual (OK). Falta la política para Session Manager. |
| Frontend sin claves | README:224 "VITE_SCORING_ADMIN_KEY no se pasa" | Está en `frontend/.env` y se hornea igual en el build local. |
| Estado / backend | "state local" | Igual; problema con dos PCs. |
| `IAM_PROVIDER` | CLAUDE.md: default `none` (fix v7) y "no se tocó infra" | `user_data.sh.tftpl:74` sigue con `mock`. |
| `SCORING_AGENT_KEY` | Diseño/CLAUDE.md: key por agente en Redis | No hace falta en el `.env` de la EC2 (la API ya no la lee); hay que provisionarla en Redis. |
| README "Limitaciones" #4 | Dice que `requirements.txt` no pinea tensorflow/numpy | Ya pinea (TF 2.16.1, numpy 1.26.4): README desactualizado. |
| Comentario `main.tf:127-130` | Habla de Secrets Manager | Ya se usa SSM: comentario viejo (inocuo). |

---

## 3. Veredictos de la Parte B

### Región y cuenta

| Ítem | Veredicto | Evidencia | Recomendación |
|---|---|---|---|
| Región del provider vs. la permitida | **Bloqueante** | `variables.tf:4` (`us-east-1`); state con ARNs `us-east-2` (EC2 en us-east-2c, EIP, SG, buckets, SSM); `README.md:3` | Decidir UNA región (la que permite el SCP) y fijarla en `terraform.tfvars`. Un plan sin variable apunta a otra región. |
| ¿Algo exige us-east-1? | OK | No hay ACM ni certificado propio; `viewer_certificate` usa el default de CloudFront (`frontend.tf:200-203`). CloudFront y su Function son globales. | Sin acción. Si algún día se agrega dominio propio, el ACM de CloudFront debe ir en us-east-1. |
| Data sources que fallaban por el SCP | OK (resuelto) | `variables.tf:83-108` reemplaza `aws_vpc`/`aws_subnet`/AMI por IDs fijos. `main.tf:8-19` lo documenta. | Los IDs están hardcodeados como default de variable: si la región cambia, esos IDs dejan de servir. Guardarlos en `terraform.tfvars` por región. |
| SCP y `ssm:GetParameter` de la instancia | Observación | El state contiene los valores de `/pfi-ueba/*`, es decir, `pfi-terraform` **sí** pudo leer esos parámetros; la denegación reportada parece ser del parámetro público de AMI. No hay evidencia sobre el rol de la instancia. | Confirmar en la primera prueba que `fetch-secrets.sh` no da `AccessDenied` (ver pregunta 8). |

### Estado de Terraform

| Ítem | Veredicto | Evidencia | Recomendación |
|---|---|---|---|
| Backend | **Observación (alta)** | `versions.tf:11-13` local, sin locking. Con dos computadoras, la segunda no ve ni puede destruir lo creado. | Ver opciones abajo. |
| Secretos en el state | **Observación** | `aws_ssm_parameter.this.value` se guarda en el state; hoy son placeholders, pero un `refresh` con valores reales los copia en claro. `.gitignore` cubre `*.tfstate` (`infra/.gitignore:3`). | Tratar el state como secreto; si se pasa a remoto, cifrado + acceso restringido. Alternativa: no leer el valor (`ignore_changes` ya evita escribir, no leer). |
| `tfplan_check.binary` versionado | **Observación (media)** | Solo `*.tfplan` está ignorado. | `git rm --cached` y agregar `*.binary`/`tfplan*` al `.gitignore`. |
| Lock del provider | OK | `.terraform.lock.hcl` versionado. | Sin acción. |

**Opciones de backend (sin implementarlas):**

| Opción | Costo | Complejidad | Notas |
|---|---|---|---|
| Backend S3 con `use_lockfile = true` (Terraform ≥ 1.10, OK con 1.16) | Centavos/mes | Media: hay que crear el bucket de state **fuera** de este stack (a mano/consola, con versioning y cifrado) y luego `terraform init -migrate-state`. No hace falta DynamoDB. | La opción "correcta" para dos PCs. Pide un permiso extra para `pfi-terraform` sobre ese bucket. |
| Seguir local y llevar el state cifrado entre PCs (ej. copiar a un lugar privado) | 0 | Baja, pero manual y propenso a pisar versiones | Aceptable si solo hay UNA persona y se disciplina "quien aplica, sube el state". |
| Terraform Cloud/HCP free | 0 | Media | Agrega un servicio externo; probablemente innecesario. |

### CloudFront y S3

| Ítem | Veredicto | Evidencia | Recomendación |
|---|---|---|---|
| Bucket privado + OAC (no OAI) | OK | `frontend.tf:35-41` (`sigv4`, `always`) | — |
| Política de bucket mínima | OK | `frontend.tf:43-71`: solo `s3:GetObject`, principal `cloudfront.amazonaws.com`, condición `AWS:SourceArn` de la distribución | La política no existe aún en la cuenta (depende de la distribución). |
| Public access block | OK | `frontend.tf:16-23` y `main.tf:204-211` | — |
| SPA (403/404 → `index.html`) | **Observación (alta)** para `/api/*`; OK para el SPA | `frontend.tf:178-190` | Las rutas de React funcionan. **Efecto colateral:** los `custom_error_response` son globales a la distribución y, según el comportamiento documentado de CloudFront, también reemplazan los 403/404 que devuelve el origen de `/api/*` por **200 + `index.html`**. La API responde 403 (`require_admin_key`, `auth.py:141`) y 404 de forma legítima: el dashboard recibiría HTML en vez del error, y el circuit breaker del agente (401/403, `agent/api_client.py`) **no vería el 403**. Verificar con una prueba real antes de la demo; si se confirma, el fix es sacar el mapeo de errores o resolver el SPA con una CloudFront Function en el behavior por defecto (no implementado aquí). |
| Origen `/api/*` = nombre de dominio | OK | `frontend.tf:133`: `aws_eip.api.public_dns` (estable con la EIP, sobrevive stop/start) | Depende de que la EIP no se libere. |
| Protocolo, puerto | OK | `frontend.tf:135-141` `http-only` a `:8001` | Tráfico CloudFront→EC2 sin cifrar (ver Parte C). |
| Métodos | OK | `frontend.tf:160` incluye PUT/POST/PATCH/DELETE/OPTIONS | — |
| Cache desactivada | OK | `frontend.tf:166` `Managed-CachingDisabled` | — |
| Headers/query strings | OK | `frontend.tf:167` `AllViewerExceptHostHeader` reenvía `X-API-Key`, `Authorization`, `Content-Type`, query strings y body. | — |
| Timeouts de origen | Observación | `frontend.tf:140` `origin_read_timeout = 60` (máximo por defecto). `POST /eventos` con SMTP (3 s, `notifications.py:44`) y Gemini (6 s, `:53`) queda por debajo. `/admin/reload-artifacts` carga TF+modelos y en una t3.micro puede superar 60 s → 504 aunque la recarga termine. | No usar `reload-artifacts` por CloudFront en la EC2; además duplica memoria durante la recarga (riesgo OOM). |
| Function `strip_api_prefix` | OK | `strip_api_prefix.js:11-20`: solo `/api/x`→`/x` y `/api`→`/`, solo viewer-request de `/api/*`. Las rutas de `routes.py` viven en la raíz (`/eventos`, `/usuarios`, `/config/*`, `/health*`, `/auth/login`). | Nota: `/api/docs` llegaría a `/docs` (ver seguridad). |
| Versión TLS mínima | Observación menor | `frontend.tf:202` `TLSv1`. Con el certificado default de CloudFront AWS igual fuerza `TLSv1`; para subirlo haría falta dominio + ACM. | Sin acción para la demo. |
| `VITE_API_URL` relativa | OK | `outputs.tf:21-28`, README:209, `ci.yml:40` (`/api`) | — |
| Alguna `VITE_*` con credencial | **Bloqueante (latente)** | `frontend/.env` tiene `VITE_SCORING_ADMIN_KEY` con valor; `dist/` local la contiene (alerta 2). `frontend/src/lib/dashboardAuth.ts:3` la usa de fallback. | Antes del build: vaciar esa variable o compilar con `VITE_SCORING_ADMIN_KEY=` en el entorno (el proceso pisa `.env`), verificar con grep que `dist/` no contiene el valor, y no sincronizar el `dist/` actual. Rotar la clave si se sospecha exposición. |

### EC2 y red

| Ítem | Veredicto | Evidencia | Recomendación |
|---|---|---|---|
| AMI / Python / dependencias | OK | AMI AL2023 x86_64 fija (`variables.tf:107`); la imagen usa `python:3.11-slim` (`docker_config/Dockerfile.api`) con `tensorflow==2.16.1`, `numpy==1.26.4` (`api/requirements.txt`). Compatible. La AMI del host no interviene (todo va en el contenedor). | `ignore_changes=[ami]` (`main.tf:136`) ya no tiene sentido con AMI fija; inocuo. |
| Memoria en t3.micro (1 GB) + 2 GB swap | **Observación (alta)** | `artifacts.py:57-99`: al arrancar carga IsolationForest (1.8 MB), autoencoder Keras (0.87 MB), 3 scalers y 2 referencias; los archivos son chicos (~3.2 MB) pero **importar TensorFlow 2.16 + Keras + sklearn + pandas + uvicorn** cuesta del orden de 0.7–1 GB de RSS (estimación mía, no medida). Con SO + Docker daemon (~150–250 MB) el sistema pasa a swap sobre EBS. | Probable arranque lento (minutos) y riesgo de OOM al recargar modelos o bajo carga. Plan B ya previsto en `variables.tf:32-38`: `t3.small` (2 GB, ~USD 0.0208/h). Probar el arranque real antes de la demo. |
| Créditos de CPU | **Observación (media)** | `main.tf:91-142` sin `credit_specification`; el state confirma `cpu_credits = unlimited`. Surplus: USD 0.05 por vCPU-hora. | Fijar `standard` corta el riesgo de cobro, pero limita a 10% de CPU sostenido por vCPU y el arranque de TF se vuelve lento. Para una demo de 3 h, `unlimited` cuesta centavos (ver Parte D); es una decisión del autor. |
| Security group | **Observación** | `main.tf:38-73`: :8001 abierto a `api_allowed_cidr` **y** a la prefix list de CloudFront; :22 abierto a `ssh_allowed_cidr`. Ni `0.0.0.0/0` de SSH (OK) ni `0.0.0.0/0` de :8001 en la práctica (en tfvars está angostado, pero el **default** del código sigue `0.0.0.0/0`, `variables.tf:80`). | Con solo CloudFront como camino (Parte C), `api_app` sobra: vaciar `api_allowed_cidr = []`. Verificar cuota: la prefix list de CloudFront consume ~55 reglas del límite por SG (60 por defecto). |
| SSH vs. Session Manager | **Observación** | `iam.tf` no adjunta `AmazonSSMManagedInstanceCore`; desde la facultad el 22 no pasa. | Agregar la política administrada y usar Session Manager para administrar. Requiere salida a los endpoints de SSM (hay egress total). |
| EBS | OK | `main.tf:108-113`: gp3 30 GB, cifrado, `delete_on_termination = true`. Alcanza (imagen con TF ~2.5–3.5 GB + venv en imagen + logs). | Logs de Docker sin rotación: agregar `--log-opt max-size`. |
| IMDSv2 | OK | `main.tf:102-106` `http_tokens = required`. `hop_limit = 2` permite contenedores en red bridge; la unit usa `--network host`, así que `1` bastaría. | Observación menor. |
| Elastic IP | OK / costo | `main.tf:152`. Cobra ~USD 0.005/h (USD 3.60/mes) **con la instancia apagada** y también prendida (IPv4 pública). Necesaria: el origen de CloudFront debe ser un nombre DNS estable. | Alternativa más barata: no. Sin EIP, el DNS público cambia en cada `start` y habría que actualizar la distribución (10–15 min) en cada demo. |

### `user_data` y despliegue de la aplicación

| Ítem | Veredicto | Evidencia | Recomendación |
|---|---|---|---|
| ¿Cómo llega el CÓDIGO? | **Bloqueante** | `user_data.sh.tftpl:3-8`: "NO despliega la aplicación". README:180 propone `rsync` desde tu PC + `docker build` en la instancia. Repo privado sin deploy key ni token en el `user_data`. | Decidir el camino (ver Parte E). El más simple: construir la imagen en tu PC, `docker save`, subirla al bucket de deploy y `docker load` en la EC2. |
| ¿Cómo llegan los ARTEFACTOS? | **Bloqueante** | `artifacts.py:38-49` lee 9 archivos: `scripts/models/{isolation_forest.joblib, lstm_autoencoder.keras, lstm_threshold.pkl}`, `data/feature/{scaler_isoforest,scaler_lstm,type_encoding}.pkl`, `models/score_hibrido/{config_score_hibrido.json, iso_train_reference.pkl, lstm_user_mean_error_train_reference.pkl}`. Están gitignoreados (`*.pkl`, `scripts/models/**`). La unit (`user_data.sh.tftpl:185-189`) **no monta ningún volumen**. Falta `FileNotFoundError` → `SystemExit(1)` (`main.py:78-91`). | Subir los 9 archivos (~3.2 MB) al bucket de deploy o hornearlos en la imagen; agregar los `-v ...:ro` a la unit. Nota: `Dockerfile.api` los excluye a propósito. |
| Actualización posterior | **Observación (alta)** | `user_data` corre solo en el primer arranque. `user_data_replace_on_change = true` (`main.tf:125`) hace que **cualquier edición del template reemplace la instancia** (y pierde lo desplegado a mano, IP pública auto-asignada, etc.; la EIP se reasocia). El cambio de `.env` de secretos sí se recoge con `systemctl restart` (`ExecStartPre`). Cambios de config no secreta (`/etc/scoring/config.env`) requieren editar a mano y reiniciar. | Corregir `IAM_PROVIDER` en el template implica **recrear la EC2**. Mejor mover esa config a un parámetro SSM o editar `config.env` una vez a mano. |
| Arranque de la API | Observación | `user_data.sh.tftpl:169-198`: unit con `Restart=always`, `enable` pero **no `start`** (sin imagen), corre como root en Docker (`docker run --rm`, `--network host`), sin usuario no root dentro del contenedor definido (la imagen `python:3.11-slim` corre como root), logs a journald. Tras un stop/start **arranca sola** (unit enabled + `docker.service` enabled) **una vez que exista la imagen**. | Agregar `USER` no root en el Dockerfile o `--user`; fuera de alcance de la demo. |
| Claves del `.env` (solo nombres) | Ver abajo | `user_data.sh.tftpl:53-82` y `secrets.tf:27-39` | — |
| `IAM_PROVIDER=mock` | **Observación** | `user_data.sh.tftpl:74-75`. El mock no se despliega: cada cache-miss paga el timeout (1 s). CLAUDE.md: la recomendación tras el fix v7 es `none`. | Cambiar a `none` (ojo: recrea la EC2 por `user_data_replace_on_change`, ver arriba). |
| `SCORING_STRICT_AUTH=1` | OK | `user_data.sh.tftpl:68` | Fail-closed: si faltan las keys, 503 en lugar de API abierta. |
| `SCORING_ADMIN_KEY` / `SCORING_API_KEY` | OK | `secrets.tf:30-31`; el script omite el placeholder (`user_data.sh.tftpl:128-131`) | Cargar valores reales antes de arrancar. |
| `SCORING_AGENT_KEY` | Observación | No está en `secretos`. La API ya no la lee (`auth.py:100-126`); usa entradas `scoring:agent_key:{hash}` en Redis. | Provisionar la key del agente en el Upstash con `scripts/manage_agent_key.py alta`. Es compartido con la API local. |
| `SCORING_FAKE_REDIS` | OK | No aparece en `config.env` ni en SSM → default apagado. | — |
| Credenciales de login | OK | `auth.py:150-171`: con `STRICT_AUTH=1`, `admin`/`operador` con password `admin`/`operador` o ausente quedan rechazados. | Cargar `ADMIN_PASSWORD` y `OPERADOR_PASSWORD` reales. |
| Otras variables leídas por la API | Info | `SMTP_FROM`, `KEYCLOAK_*`, `IAM_FAIL_CACHE_TTL`, `SCORING_DISABLE_TIME_WINDOW` no están definidas; `SMTP_FROM` no está en el `.env` ni en SSM. | Revisar si `notificar_admin` la necesita. |
| Claves generadas por `user_data` | Info | `config.env` (no secreto): `SCORING_REPO_ROOT`, `PYTHONUNBUFFERED`, `SCORING_CORS_ORIGINS` (vacío), `SCORING_STRICT_AUTH`, `IAM_PROVIDER`, `IAM_MOCK_URL`, `SMTP_HOST`, `SMTP_PORT`, `NOTIF_COOLDOWN_SEC`. `api.env` (0600): las 11 de SSM que ya no sean placeholder. | `SCORING_CORS_ORIGINS` vacío: con el proxy same-origin no molesta; pero `CORSMiddleware` recibe `['']`. Observación menor. |
| Conexión a Supabase | Observación | La API usa `create_engine(SUPABASE_DB_URL, pool_size=2, ...)` (`history_store.py:51`). La conexión directa de Supabase es **IPv6-only**; la EC2 de la VPC default en general tiene solo IPv4. | Usar la cadena del **pooler** (IPv4) en `SUPABASE_DB_URL` (pregunta 5). Si falla, el historial se degrada sin tumbar `POST /eventos` (best-effort). |
| Salida SMTP | OK | Puerto 587 (no el 25, que AWS limita). | — |

**Reentrenamiento en la EC2 y recursos compartidos**

| Ítem | Veredicto | Evidencia | Recomendación |
|---|---|---|---|
| ¿Qué impide que dispare un pipeline de ~1 h 50 en la EC2? | **Observación (alta)** | El scheduler arranca siempre (`main.py:94`) y consulta el flag en **Redis** (`reentrenamiento_scheduler.py:244-263`). `False` es el default, pero el flag vive en el mismo Upstash que usa tu API local: si alguna vez lo dejaste `True`, la EC2 también dispara. En la imagen no están `export_clue_combinado.py` ni los notebooks (solo `_audit_common.py` y `_score_common.py`, `Dockerfile.api:26-27`), así que el pipeline **fallaría en el primer paso** (no consume 1 h 50) y registraría una fila de fallo en `historial_reentrenamientos` (Supabase compartido) y haría backup/restauración de artefactos en un directorio de solo lectura. | Antes de la demo confirmar `reentrenamiento_automatico=False` en Redis (`GET /config/reentrenamiento`). No hay un interruptor por entorno (`SCORING_DISABLE_...`) para el scheduler. |
| API local + API en AWS contra el mismo Redis y Supabase | **Observación (alta)** | Estado de usuarios (`scoring:{uid}`), config (umbrales, acciones, aprendizaje), `dedup` y agent keys son comunes. Dos APIs procesando el mismo `uid` pueden competir (WATCH/MULTI/EXEC lo tolera) y ambos schedulers pueden actuar. Cierres de día y `eventos_crudos` escriben en el mismo Postgres con hash chain (RF 2.2): dos escritores concurrentes pueden intercalar la cadena. | Correr **una sola** API a la vez (la local o la de AWS) durante la demo; no dejar el agente apuntando a las dos. |

### IAM

| Ítem | Veredicto | Evidencia | Recomendación |
|---|---|---|---|
| Rol de instancia | OK | `iam.tf:40-83`: `ssm:GetParameter(s)` sobre los 11 ARNs explícitos; `kms:Decrypt` sobre la key `alias/aws/ssm`; `s3:GetObject`/`ListBucket` solo sobre el bucket de deploy. Sin comodines de más. | — |
| `AmazonSSMManagedInstanceCore` | Observación | No se adjunta. | Agregar si se usa Session Manager. |
| OIDC de GitHub Actions | No existe | `ci.yml` sin credenciales AWS ni secrets. | Para desplegar desde Actions se necesitaría: un `aws_iam_openid_connect_provider` de GitHub, un rol con `sub` acotado a `repo:<owner>/<repo>:ref:refs/heads/<rama>`, y permisos sobre S3/CloudFront/SSM SendCommand. No implementarlo ahora. |
| Usuario `pfi-terraform` | Info | El código asume que puede crear EC2/EIP/SG/S3/IAM/SSM/CloudFront/KMS-read. Está limitado por un SCP (denega `ec2:DescribeVpcs`/`Subnets` por CLI/API y `ssm:GetParameter` del parámetro público de AMI). | Sin cambios; el SCP obliga a los IDs fijos. |

### Seguridad expuesta a internet

| Ítem | Veredicto | Evidencia | Recomendación |
|---|---|---|---|
| `/docs`, `/openapi.json` | **Observación** | `main.py:109-114` no desactiva la documentación. Por `:8001` directo son públicos; por CloudFront `/api/docs` llegaría a `/docs` del origen (el behavior `/api/*` la deja pasar). | Cerrar `:8001` a CloudFront únicamente (vaciar `api_allowed_cidr`) o desactivar `docs_url`/`openapi_url` con una variable de entorno. Exponer el esquema no es una brecha por sí sola, pero regala el mapa de endpoints. |
| Endpoints admin (DELETE `/usuarios`, `/admin/reload-artifacts`, PUT `/config/*`) | OK con condición | `routes.py`: todos con `require_admin_key`. Con `SCORING_STRICT_AUTH=1` y `SCORING_ADMIN_KEY` cargada se exige la clave; sin ella responden 503. Cualquiera que llegue por CloudFront puede **intentar** llamarlos. | La barrera es solo la key. Una key larga y aleatoria alcanza para una demo de horas. |
| `POST /auth/login` | Observación | Sin rate limit ni bloqueo. Devuelve la `api_key` del rol al autenticar (`routes.py:642-656`). | Password fuerte; no exponer la URL. |
| Rate limiting / WAF | Observación | No hay. | Para una demo de pocas horas, no justifica AWS WAF (costo mensual fijo). Alcanza con keys fuertes y `api_allowed_cidr` vacío. |
| Logs | Observación | Journald + JSON de Docker sin rotación; no hay CloudWatch. La API no registra headers con claves (no hay logging de headers en `main.py`), pero uvicorn loguea path y query. | Limitar tamaño de logs de Docker. Retención: la del disco de la EC2 (se pierde si se recrea la instancia). |

---

## 4. Agente y TLS (Parte C)

- **¿El agente puede apuntar a `https://<dominio-cloudfront>/api`?** Sí, siempre que exista la distribución (hoy no). `ScoringClient` usa `requests.Session` sin `verify=` (`agent/api_client.py:65-70`), o sea verifica el certificado con el store por defecto; el certificado de CloudFront es de una CA pública, así que funciona. La ruta `/api/eventos` la reescribe la Function a `/eventos`.
- **Qué cambiar en el agente (solo describir):** ninguna línea de código si se pasa `--api-url https://<dominio>.cloudfront.net/api` (`agent/main.py:90`); es el único mecanismo (el default de `agent/config.py:52` es `http://127.0.0.1:8001`). La key individual del host va en `SCORING_AGENT_KEY` (`agent/config.py:55`). Timeouts: 30 s por request (`api_client.py:56`) con reintentos y buffer JSONL; CloudFront corta a 60 s, compatible.
- **Encaje con RNF-13 / RF-02:** el tramo agente→CloudFront queda cifrado con TLS; **CloudFront→EC2 va por HTTP en texto plano** (`frontend.tf:138`), aunque dentro de la infraestructura de AWS. `docs/general/auditoria_requerimientos_v7_20260928.md:153` marca RNF-13 "No implementado". Con este diseño se puede declarar como **cumplimiento parcial**: canal cifrado hasta el borde de AWS; falta el último salto. Para cerrarlo haría falta un ALB con ACM (fuera del alcance decidido) o TLS en la propia instancia. Es una **decisión del autor** cómo declararlo en la defensa.
- **Solo 443 desde la facultad:** el navegador entra por CloudFront (443). El agente, con el diseño actual del README (`http://<EIP>:8001`), **no funciona** desde la facultad; con `https://<cloudfront>/api` sí. Todo el tráfico debe entrar por CloudFront; el `:8001` directo solo sirve desde casa.

---

## 5. Costos (Parte D)

Precios de lista de us-east-1/us-east-2 (iguales para estos servicios); **estimaciones mías, sin verificar contra la factura**. No se sabe si la cuenta tiene créditos o free tier: no se pudo inferir.

| Concepto | Apagado (por mes) | Prendido (por hora) | Demo de 3 h |
|---|---|---|---|
| EC2 t3.micro | 0 | USD 0.0104 | USD 0.031 |
| EBS gp3 30 GB | USD 2.40 | (ya incluido en el fijo) | — |
| Elastic IP / IPv4 pública | USD 3.60 | (ya incluido en el fijo) | — |
| Surplus de CPU (`unlimited`) | 0 | 0 – 0.05 por vCPU-hora sobre el crédito; con un arranque pesado de TF, del orden de centavos | ~USD 0.00–0.20 (estimación) |
| CloudFront (free tier 1 TB / 10 M req) | ~0 | ~0 | ~0 |
| S3 (frontend + deploy, pocos MB) | < USD 0.05 | — | — |
| SSM Standard, KMS `aws/ssm`, CloudFront Function | 0 | — | — |
| Transferencia saliente (100 GB/mes gratis) | 0 | ~0 | ~0 |
| **Total aproximado** | **≈ USD 6.0/mes** | **≈ USD 0.01/h** | **≈ USD 0.03–0.25** |

- Con `t3.small` (plan B de memoria): 0.0208/h → ~USD 0.06 por demo.
- **Lo que queda con costo aunque la EC2 esté apagada:** EBS (2.40), Elastic IP (3.60), y centavos de S3. Si el spend limit es USD 20/mes, el fijo (~USD 6) consume el 30%.
- **Spend limit de USD 20 y controles "stop new resource launches" / "pause idle resources":** no lo puedo confirmar con la documentación a mano. Riesgo a evaluar: que iniciar una instancia detenida (`start-instances`) se cuente como "nuevo lanzamiento" si el límite ya está cerca, o que un recurso "idle" (instancia apagada, EIP sin asociar) sea pausado justo antes de la demo. Es una **pregunta para el autor**: probar el ciclo prender/apagar unos días antes y revisar la consola de Billing.
- **`aws_budgets_budget` o alarma de costo en el código:** **no hay**. Recomendación: crear a mano un Budget mensual con alerta al 50/80/100% (los primeros presupuestos son gratis) o agregarlo a Terraform en una tarea aparte.

---

## 6. CI/CD (Parte E)

`.github/workflows/ci.yml` (único workflow):

- Dispara en `push` y `workflow_dispatch`; `permissions: contents: read`.
- Job **`infra`** (`ci.yml:68-81`): `hashicorp/setup-terraform@v3` (1.16.4), `terraform fmt -check -recursive`, `terraform init -backend=false -input=false`, `terraform validate`. **Sin credenciales AWS, sin `secrets.*`, sin `plan`, sin `apply`.**
- Jobs `frontend` (lint + build con `VITE_API_URL=/api`, sin `VITE_SCORING_ADMIN_KEY`, o sea el bundle de CI **no** lleva la clave) y `api` (pytest con `SCORING_FAKE_REDIS=1`).
- **Confirmado: ningún workflow hace apply ni despliega.** Acciones pineadas por tag mayor, no por SHA (TODO en `ci.yml:20`).

**Camino mínimo para desplegar (descrito, sin armarlo):**

1. Frontend: build **local o en Actions** con `VITE_API_URL=/api` y `VITE_SCORING_ADMIN_KEY=` vacía; `aws s3 sync dist/ s3://<frontend_bucket> --delete`; `aws cloudfront create-invalidation --paths '/*'`.
2. API: construir la imagen en tu PC (o en Actions), `docker save | gzip` → bucket de deploy (junto con los 9 artefactos); en la EC2 (por Session Manager) `aws s3 cp` + `docker load`, agregar los `-v` a la unit y `systemctl restart scoring-api`.
3. Para automatizar desde Actions: OIDC + rol acotado (ver IAM).

---

## 7. Estado real de la cuenta (Parte F)

**No ejecutado.** El autor todavía no aprobó los comandos (ver `docs/infra/parte_f_aprobaciones_20260929.md`).

Lo único que se sabe sale del state local, **no verificado contra AWS**:

- Región de los recursos: `us-east-2`; cuenta 996918499646.
- Instancia `i-03baabd20c2e463fe` (t3.micro, `us-east-2c`), `credit_specification = unlimited`, root gp3 30 GB cifrado, IMDSv2 `required`.
- Elastic IP creada y asociada; SG con 3 reglas de entrada (`api_app` y `api_ssh` con un /32 doméstico, más la prefix list de CloudFront).
- 2 buckets S3, OAC, CloudFront Function, rol/perfil IAM, key pair y 11 parámetros SSM (todos con el placeholder, versión 1).
- **No existe en el state:** distribución de CloudFront, política del bucket frontend.
- Pendiente de confirmar: si hay algo `running`, si la distribución existe en la cuenta sin estar en el state, y el drift (`terraform plan`).

---

## 8. Qué falta para la demo (checklist ordenado)

### Decisiones del autor (primero)
1. **Región definitiva** (us-east-2 según el state; confirmar que el SCP la permite) y fijarla en `terraform.tfvars`.
2. **Camino de despliegue de la API:** imagen `docker save`/`load` vía bucket de deploy, `docker build` en la EC2, o sin Docker (venv + systemd). Recomendado: `docker save`/`load`.
3. **Tamaño de instancia:** t3.micro con swap (riesgo de arranque lento/OOM) vs. t3.small (USD 0.0208/h).
4. **`credit_specification`:** dejar `unlimited` (cobro potencial de centavos) o `standard` (más lento).
5. **Backend del state:** S3 con `use_lockfile` o seguir local con disciplina.
6. **Declaración de RNF-13** como cumplimiento parcial (TLS hasta CloudFront).
7. Una **sola** API activa durante la demo (local o AWS).
8. ¿Rotar `SCORING_ADMIN_KEY` (alerta 2)?

### Cambios en Terraform (nada aplicado; a discutir)
- Poner `IAM_PROVIDER=none` en `user_data.sh.tftpl:74` (recrea la EC2: hacerlo junto con los demás cambios del template).
- Montar los 3 directorios de artefactos (`-v ...:ro`) en la unit.
- `credit_specification` explícita.
- Adjuntar `AmazonSSMManagedInstanceCore` al rol.
- `api_allowed_cidr = []` (todo por CloudFront) y no dejar `0.0.0.0/0` de default.
- Resolver `aws_region` (default o `tfvars`).
- Opcional: `aws_budgets_budget`, backend S3, quitar `tfplan_check.binary` del repo y agregarlo al `.gitignore`.

### Cambios en la app
- Opción para desactivar `/docs`/`/openapi.json` en producción.
- Opción para desactivar el scheduler en la EC2 (hoy solo depende del flag en Redis).
- Corregir la ambigüedad `CORS` (`SCORING_CORS_ORIGINS` vacío).
- Frontend: no depender de `VITE_SCORING_ADMIN_KEY` para el build de producción.

### Pasos manuales en la consola / máquina
- Verificar en la consola (Billing) el estado de "spend limit" y de los controles de pausa.
- Confirmar por qué CloudFront no se creó (mensaje del apply; posible verificación de cuenta).
- Cargar los 11 valores reales en SSM (`put-parameter --overwrite`), usando cadena del **pooler** de Supabase para `SUPABASE_DB_URL`.
- Provisionar la agent key en Upstash (`scripts/manage_agent_key.py alta`).
- Confirmar `reentrenamiento_automatico=False` en Redis.
- Rebuild del frontend con la variable vacía y **grep** de `dist/` para confirmar que no contiene la clave.
- Probar el ciclo completo (prender → `/health/ready` → dashboard → agente → apagar) **antes** del día de la demo.

---

## 9. Runbook propuesto para el día de la demo (solo texto, no ejecutar)

Supuestos: la distribución de CloudFront existe, la imagen y los artefactos ya están cargados en la EC2, los secretos ya están en SSM, `<REGION>` es la definitiva.

**Antes (la noche previa)**
1. Confirmar que la API local está **apagada** y que el flag `reentrenamiento_automatico` está en `False`.
2. Revisar Billing (gasto del mes y límite).

**Prender**
1. `aws ec2 start-instances --region <REGION> --instance-ids <api_instance_id> --profile pfi`
2. Esperar 3–6 minutos (arranque de TensorFlow con swap). Para verificar que corre: `aws ec2 describe-instance-status --region <REGION> --instance-ids <id> --profile pfi`.
3. Verificar salud **por CloudFront** (443): `curl https://<dominio>.cloudfront.net/api/health/ready` → debe dar 200 (503 = artefactos o Redis mal).
4. Abrir `https://<dominio>.cloudfront.net` y loguearse.

**Apuntar el agente**
1. Definir `SCORING_AGENT_KEY` (la key individual de ese host).
2. `python -m agent.main --api-url https://<dominio>.cloudfront.net/api`
3. Comprobar en el dashboard que aparece el usuario y suben los eventos.

**Apagar y verificar**
1. Cortar el agente.
2. `aws ec2 stop-instances --region <REGION> --instance-ids <id> --profile pfi`
3. Verificar: `aws ec2 describe-instances --region <REGION> --instance-ids <id> --profile pfi --query "Reservations[].Instances[].State.Name"` → debe decir `stopped`.
4. Recordar: la EIP y el EBS siguen cobrando; el próximo `terraform apply` con `instancia_encendida=false` la volvería a apagar si la prendiste por CLI.

---

## 10. Preguntas para el autor

1. ¿Con qué región aplicaste (la que muestra el state es `us-east-2`) y cuál permite el SCP? ¿El README debe corregirse?
2. ¿Qué error dio el `apply` al crear CloudFront? ¿La cuenta pidió verificación?
3. ¿Hay hoy algo prendido en la cuenta (EC2, EIP, otra región)? — Parte F.
4. ¿La clave de `VITE_SCORING_ADMIN_KEY` de `frontend/.env` es la misma que `SCORING_ADMIN_KEY` de la API real?
5. ¿La `SUPABASE_DB_URL` es la conexión directa o la del pooler? La EC2 probablemente solo tiene IPv4.
6. ¿Preferís t3.micro con swap o t3.small para la demo? ¿Qué tan importante es que el arranque tarde poco?
7. ¿`credit_specification`: `unlimited` (default) o `standard`?
8. ¿El SCP también bloquea `ssm:GetParameter` para el **rol de la instancia**? (Solo se sabe que `pfi-terraform` sí puede leer `/pfi-ueba/*`.)
9. ¿Cómo querés declarar RNF-13 (TLS hasta CloudFront, HTTP hasta la EC2)?
10. ¿Vas a correr la API local y la de AWS a la vez alguna vez? Comparten Redis y Supabase.
11. ¿El repo seguirá privado? Si no se usa `git clone` en la EC2 (recomendado), no hace falta una deploy key.
12. ¿Querés un `aws_budgets_budget` en Terraform o lo creás a mano?
13. ¿Aprobás la Parte F (ver `docs/infra/parte_f_aprobaciones_20260929.md`)?
