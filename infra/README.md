# `infra/` — Terraform del despliegue en AWS

Infraestructura para llevar el dashboard y la API del PFI a AWS (**`us-east-2`**,
la única región que permite el SCP de la Organization; `us-east-1` devuelve
*explicit deny*). Redis (Upstash) y Postgres (Supabase) **no migran**: la
instancia los consume por URL, solo necesita salida a internet.

> **Estado.** Existen en `us-east-2` la EC2 (apagada, `t3.small`, creada el
> 2026-09-29), la Elastic IP, los dos buckets, el rol IAM y los 11 parámetros SSM.
> **CloudFront no se creó** (la cuenta necesita que soporte de AWS lo habilite):
> se usa el **plan B** (ver "Plan B (sin CloudFront)"), con
> `cloudfront_habilitado = false`.

**La infraestructura tiene que estar APAGADA siempre**, salvo en la demo o en
pruebas puntuales.

---

## Arquitectura

```
                    ┌─────────────────────────────┐
  navegador ──HTTPS─│      CloudFront             │
  agente PEP ─HTTPS─│  (certificado *.cloudfront) │
                    └──────┬───────────────┬──────┘
                           │ /*            │ /api/*
                           │ (Function     │  (Function strip_api_prefix
                           │  spa_rewrite) │   saca el prefijo /api)
                           ▼               ▼ HTTP :8001 (solo prefix list de CloudFront)
                    ┌──────────────┐  ┌──────────────────┐
                    │ S3 privado   │  │ EC2 t3.small     │
                    │ (OAC, dist/) │  │ Elastic IP       │
                    └──────────────┘  │ uvicorn (systemd)│
                                      └────────┬─────────┘
                                               │
                                      ┌────────┴─────────┐
                                      ▼                  ▼
                                 Upstash Redis    Supabase Postgres
```

Sin Docker en la EC2: Python 3.11 + un venv en `/opt/scoring`, con la API como
unit de systemd. Sin SSH: la administración es por **SSM Session Manager** y
**Run Command**.

### Por qué todo entra por CloudFront

- **Navegador.** CloudFront sirve el dashboard por HTTPS. Un
  `fetch("http://<ip>:8001")` desde esa página lo bloquea el navegador por mixed
  content. El behavior `/api/*` hace que el navegador vea una llamada same-origin
  sobre HTTPS.
- **Agente PEP.** Desde la red de la facultad solo sale el puerto 443, y la EC2
  no admite tráfico directo (el Security Group solo abre `:8001` a la prefix list
  gestionada de CloudFront). El agente usa
  `python -m agent.main --api-url https://<dominio>.cloudfront.net/api`
  (`terraform output url_api_agente`; en plan B, `url_api_agente_plan_b`). El tramo agente→CloudFront va con TLS;
  CloudFront→EC2 va por HTTP plano (RNF-13 queda cubierto solo en parte: ver la
  revisión en `docs/infra/`).
- Las rutas de la API viven en la raíz (`/eventos`, `/usuarios`, `/config/*`, ver
  `api/app/scoring/routes.py`): `strip_api_prefix.js` borra el `/api` antes del
  origin.
- El dashboard usa BrowserRouter: `spa_rewrite.js` reescribe a `/index.html` las
  rutas sin extensión, **solo** en el behavior de S3. No se usa el mapeo global de
  errores 403/404, porque pisaba los 403/404 reales de la API con un 200 + HTML.

---

## Archivos

| Archivo | Qué define |
|---|---|
| `versions.tf` | Versión de Terraform y del provider AWS. State local. |
| `variables.tf` | Variables de entrada. Ninguna es obligatoria. |
| `main.tf` | Security Group, EC2, Elastic IP, estado de la instancia, bucket de deploy. |
| `frontend.tf` | Bucket S3 privado, OAC, dos CloudFront Functions y la distribución (solo con `cloudfront_habilitado = true`). |
| `secrets.tf` | Los 11 parámetros `SecureString` en SSM Parameter Store, con placeholder. |
| `iam.tf` | Rol de instancia: 11 parámetros SSM, bucket de deploy y `AmazonSSMManagedInstanceCore`. |
| `outputs.tf` | URLs, IDs y comandos de estado/prender/apagar/sesión. |
| `user_data.sh.tftpl` | Bootstrap del host: swap, Python 3.11, usuario `scoring`, lector de secretos, unit systemd. |
| `strip_api_prefix.js`, `spa_rewrite.js` | Las CloudFront Functions. |
| `deploy/*.ps1`, `deploy/instalar_release.sh` | Scripts de deploy y operación (empaquetar/desplegar la API, desplegar el frontend, prender, apagar, estado, verificar bootstrap). |
| `terraform.tfvars.example` | Plantilla. Copiar a `terraform.tfvars`. |

---

## Uso

### 1. Variables

```bash
cd infra
cp terraform.tfvars.example terraform.tfvars   # fija aws_region = "us-east-2"
```

Los IDs de VPC, subnet y AMI de `variables.tf` son de `us-east-2` (un SCP impide
resolverlos por data source). `terraform.tfvars` está gitignoreado. **Ningún
secreto de la aplicación va ahí.**

### 2. Aplicar

```bash
terraform init
terraform plan
terraform apply
```

CloudFront tarda **10-20 minutos** en propagarse. Por default la instancia queda
apagada (`instancia_encendida = false`).

**Primer apply de una instancia nueva:** `aws_instance` la crea corriendo y
`aws_ec2_instance_state` la apaga enseguida, lo que puede cortar el bootstrap a
mitad. Aplicá esa primera vez con `-var="instancia_encendida=true"`, esperá a que
exista `/etc/scoring/.bootstrap-ok` (por Session Manager) y recién después
apagá.

### 3. Cargar los secretos reales

Los 11 secretos viven en **SSM Parameter Store**, `SecureString`, bajo
`/pfi-ueba/`. Terraform los crea con `PLACEHOLDER_CARGAR_MANUALMENTE` y **no los
pisa nunca** (`ignore_changes = [value]`). Los valores de AWS deben ser **claves
nuevas, distintas de las locales**, y `SUPABASE_DB_URL` debe usar la cadena del
**Session Pooler** de Supabase (la conexión directa es IPv6-only).

```bash
aws ssm put-parameter --region us-east-2 --name /pfi-ueba/SCORING_ADMIN_KEY \
  --type SecureString --overwrite --value 'valor-real-aca'
```

`--overwrite` es obligatorio (los 11 existen desde el `apply`). Un parámetro que
siga con el placeholder **se omite** al armar el archivo de entorno de la
instancia. `config.env` trae `SCORING_STRICT_AUTH=1`: sin las keys cargadas la API
responde `503` en vez de quedar abierta.

| Parámetro | Para qué |
|---|---|
| `SUPABASE_DB_URL` | Postgres (Session Pooler). Sin esto el historial queda deshabilitado en silencio. |
| `REDIS_URL` | Upstash, formato `rediss://`. |
| `SCORING_API_KEY` / `SCORING_ADMIN_KEY` | Tiers dashboard y admin. |
| `ADMIN_PASSWORD` / `OPERADOR_PASSWORD` | Login del dashboard. Obligatorias: vacías, con `admin`/`operador` o con un placeholder (`TU_PASSWORD_ACA`, `PLACEHOLDER_CARGAR_MANUALMENTE`) el login se rechaza. |
| `SMTP_USER` / `SMTP_PASSWORD` | Acción `notificar_admin` (App Password de Gmail). |
| `GEMINI_API_KEY` | Módulo de notificaciones. |
| `HMAC_SECRET_KEY` / `ANONYMIZATION_SALT` | Módulos de seguridad hoy **no integrados**. |

La key del agente **no** es un parámetro SSM: se da de alta en Upstash con
`scripts/manage_agent_key.py alta` (la API resuelve `sha256(key)` contra Redis).

### 4. Prender / apagar / estado

Scripts en `infra/deploy/` (PowerShell 5.1/7, perfil `pfi` y región `us-east-2`
por parámetro, todos con `-DryRun`). **No dependen de `terraform output`**: la
instancia se encuentra por tag (`Name=pfi-ueba-api`), los buckets con el id de la
cuenta y CloudFront por su `comment`.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\infra\deploy\prender.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\infra\deploy\apagar.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\infra\deploy\estado.ps1
```

`prender.ps1` avisa al final que la instancia quedó prendida y cobra;
`apagar.ps1` confirma `stopped` releyendo el estado. La Elastic IP y el DNS
público **no cambian** entre ciclos. También sirven `terraform output
comando_prender`, `comando_apagar` y `comando_sesion` (Session Manager, sin SSH).
Si se prende por CLI, el próximo `terraform apply` la va a querer apagar (drift
esperado).

### 5. Desplegar la API

```powershell
.\infra\deploy\verificar_bootstrap.ps1          # solo tras el primer apply
.\infra\deploy\empaquetar_api.ps1                # imprime el id de release
.\infra\deploy\desplegar_api.ps1 -Release <id>
```

- `empaquetar_api.ps1`: `git archive` de HEAD (solo `api/` y los dos helpers de
  `scripts/`; aborta si hay cambios sin commitear) + los 9 artefactos del modelo
  desde el disco local (~2 MB en total) + `manifest.json` y `SHA256SUMS`; sube
  `release.tar.gz` a `s3://pfi-ueba-deploy-<cuenta>/releases/<id>/`. Con
  `-SoloLocal` no toca AWS.
- `desplegar_api.ps1`: manda `instalar_release.sh` por SSM Run Command. Verifica
  los sha256, crea/actualiza el venv **solo si cambiaron los requirements**,
  cambia el symlink `current` de forma atómica, reinicia `scoring-api`, espera
  `/health/ready` y, si falla, vuelve a la release anterior. Conserva las 2
  últimas releases.

Estructura en la EC2 y entrypoint: comentario al principio de
`user_data.sh.tftpl` (`/opt/scoring/{venv,releases/<id>,current}`;
`uvicorn app.scoring.main:app` desde `current/api`, igual que la API local).
Mientras el venv y el código no existan, la unit no arranca
(`ConditionPathExists`). Runbook completo: `docs/infra/runbook_demo.md`.

### 6. Desplegar el frontend

```powershell
.\infra\deploy\desplegar_frontend.ps1
```

Hace `npm run build -- --mode aws`: el modo `aws` lee `frontend/.env.aws`
(versionado, sin secretos: solo `VITE_API_URL=/api`; el dashboard se
autentica con el token de sesión del login) y **pisa** a `frontend/.env`, así que no hace falta ninguna variable de
entorno ni cuidado con el shell (en Vite 8 los archivos `.env.[mode]` ganan
sobre `.env`, incluso con valor vacío; se probó desde PowerShell sin variables).
Antes de subir verifica, sin imprimir valores, que la clave de `frontend/.env`
no aparece en `dist/`, que sí aparece `/api` y que no queda ninguna ruta de
disco; después hace `s3 sync --delete` y la invalidación de CloudFront (si la
distribución todavía no existe, sincroniza y avisa). `frontend/src/api/client.ts`
no tiene fallback para `VITE_API_URL`: sin `.env.aws` el bundle falla al cargar.
El dashboard obtiene la key del **login** (`POST /auth/login` devuelve la
`api_key` del rol) y la guarda en `sessionStorage`.

---

## Plan B (sin CloudFront)

Mientras AWS no habilite CloudFront, el dashboard y el proxy `/api/*` los sirve
**Caddy en la propia EC2** (certificado de Let's Encrypt, con fallback a ZeroSSL).

- **Variable `cloudfront_habilitado`** (`variables.tf`, default `false`, también en
  `terraform.tfvars.example`): con `false` un `apply` no crea la distribución ni la
  política del bucket del frontend, y los outputs de CloudFront valen `null`. Las
  CloudFront Functions y el OAC ya existen en el state y se dejan.
- **Host:** `<ip-con-guiones>.sslip.io` (`terraform output dominio_sslip`, hoy
  `3-147-149-208.sslip.io`). Agente: `--api-url $(terraform output -raw url_api_agente_plan_b)`.
  Si la Elastic IP cambia, cambia el host y hay que emitir otro certificado.
- **Security Group:** 80/tcp (challenge ACME y redirección) y 443/tcp abiertos a
  `0.0.0.0/0`; la regla de `:8001` (prefix list de CloudFront) deja de crearse. La API
  tiene que quedar detrás de Caddy, en `127.0.0.1:8001`.
- **`user_data.sh.tftpl` no se toca**: `user_data_replace_on_change = true`, así que
  cualquier cambio (incluso un comentario) reemplaza la instancia. Caddy, el cambio de
  bind de uvicorn y la copia del `dist/` se hacen por SSM Run Command.
- **Prefijo `/api`:** CloudFront lo quitaba; Caddy debe usar `handle_path /api/*`.
- Detalle y diagnóstico: `docs/infra/plan_b_sesion1.md`.

---

## Keycloak (IAM) en la misma EC2 — probado el 2026-10-15 (t3.medium)

`deploy/instalar_keycloak.ps1` instala Keycloak 26.8.1 por SSM (Java 21, H2 en el EBS, `/opt/keycloak`)
y `deploy/caddy/Caddyfile` lo publica en `/auth` (consola admin y realm master en 404). **No toca
`user_data.sh.tftpl`**: cambiarlo reemplaza la instancia, y agregar un parámetro SSM nuevo también lo
cambia (`secret_names`). Por eso los secretos nuevos viven en `/etc/scoring/keycloak.env` (generados en
la instancia) y la config en el drop-in `scoring-api.service.d/iam.conf`. La instancia corre en **`t3.medium`** (`terraform.tfvars`, local; cambio in-place): con TF + Keycloak
usa ~1,1 GB de 3,8 GB. Un `t3.small` no se probó. Orden: `prender.ps1` → `instalar_keycloak.ps1` → `instalar_caddy.ps1 -Email ...`.

## Costos (us-east-2)

Estimaciones a precio de lista, sin verificar contra la factura.

**Costos fijos con todo apagado** (no dependen de que la EC2 esté encendida):

| Recurso | Costo |
|---|---|
| EBS gp3 30 GB | ~USD 2.40/mes |
| Elastic IP (IPv4 pública) | ~USD 3.60/mes |
| S3, CloudFront sin tráfico, SSM Standard, KMS `aws/ssm`, Functions | ~USD 0 |
| **Total apagado** | **~USD 6/mes** |

**Encendida:** `t3.small` ~USD 0.0208/h. Los créditos de CPU están en
`unlimited`: el surplus se cobra a USD 0.05 por vCPU-hora y en una demo de pocas
horas son centavos.

---

## Limitaciones y riesgos conocidos

1. **State local, en UNA sola PC** (la PC de infra). Contiene secretos en claro
   una vez cargados los valores de SSM (el provider los lee en cada
   `plan`/`apply`): tratarlo como secreto y **no copiarlo a lugares compartidos**.
   Sin locking. Si se pierde, hay que importar los recursos a mano. Está
   gitignoreado (`*.tfstate`).
2. **CloudFront→EC2 va en HTTP plano**, dentro de la red de AWS. Cerrarlo pide un
   ALB con ACM (fuera del alcance decidido).
3. **Sin SSH**: si SSM falla (rol, agente, SCP), no hay otro camino de
   administración; se recrea la instancia.
4. **La API local y la de AWS comparten Redis y Supabase**: correr una sola a la
   vez. En la EC2 el scheduler de reentrenamiento y `/docs` están apagados
   (`SCORING_DISABLE_SCHEDULER=1`, `SCORING_DISABLE_DOCS=1` en `config.env`);
   confirmar además `reentrenamiento_automatico=False` en Redis.
5. **Familia `t3` (x86)**, no Graviton, por decisión de diseño.
6. **Sin backups, alarmas ni monitoreo** propios. El presupuesto de costos lo crea
   el autor a mano en la consola.
7. Un `apply` que toque la distribución tarda 5-15 minutos.

---

## Lo que este código NO hace

- No ejecuta nada por sí solo: no hay `init`, `plan` ni `apply` automáticos.
- No despliega la aplicación por sí solo: eso lo hacen los scripts de `infra/deploy/` (sección 5).
- No carga ningún valor real en Parameter Store ni da de alta la agent key.
- No crea backend remoto, OIDC de GitHub, WAF, ALB, dominio propio ni presupuesto.
- No modifica nada fuera de `infra/`.
