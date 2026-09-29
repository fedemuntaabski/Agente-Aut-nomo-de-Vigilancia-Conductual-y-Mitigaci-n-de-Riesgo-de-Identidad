# `infra/` — Terraform del despliegue en AWS

Infraestructura para llevar el dashboard y la API del PFI a AWS (**`us-east-2`**,
la única región que permite el SCP de la Organization; `us-east-1` devuelve
*explicit deny*). Redis (Upstash) y Postgres (Supabase) **no migran**: la
instancia los consume por URL, solo necesita salida a internet.

> **Estado.** Hubo un `apply` parcial en `us-east-2` (2026-09-27/28): existen la
> EC2 (apagada, hoy `t3.micro`), la Elastic IP, los dos buckets, el rol IAM y los
> 11 parámetros SSM. **CloudFront no se creó** (la cuenta necesita que soporte de
> AWS lo habilite). El código actual reemplaza la EC2 (ver "Próximo apply").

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
  (`terraform output url_api_agente`). El tramo agente→CloudFront va con TLS;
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
| `frontend.tf` | Bucket S3 privado, OAC, dos CloudFront Functions y la distribución. |
| `secrets.tf` | Los 11 parámetros `SecureString` en SSM Parameter Store, con placeholder. |
| `iam.tf` | Rol de instancia: 11 parámetros SSM, bucket de deploy y `AmazonSSMManagedInstanceCore`. |
| `outputs.tf` | URLs, IDs y comandos de estado/prender/apagar/sesión. |
| `user_data.sh.tftpl` | Bootstrap del host: swap, Python 3.11, usuario `scoring`, lector de secretos, unit systemd. |
| `strip_api_prefix.js`, `spa_rewrite.js` | Las CloudFront Functions. |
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
| `ADMIN_PASSWORD` / `OPERADOR_PASSWORD` | Login del dashboard. |
| `SMTP_USER` / `SMTP_PASSWORD` | Acción `notificar_admin` (App Password de Gmail). |
| `GEMINI_API_KEY` | Módulo de notificaciones. |
| `HMAC_SECRET_KEY` / `ANONYMIZATION_SALT` | Módulos de seguridad hoy **no integrados**. |

La key del agente **no** es un parámetro SSM: se da de alta en Upstash con
`scripts/manage_agent_key.py alta` (la API resuelve `sha256(key)` contra Redis).

### 4. Prender / apagar

```bash
terraform output comando_estado     # solo lectura
terraform output comando_prender    # aws ec2 start-instances ...
terraform output comando_apagar     # aws ec2 stop-instances ...
terraform output comando_sesion     # aws ssm start-session ... (sin SSH)
```

La Elastic IP y el DNS público **no cambian** entre ciclos. Si se prende por CLI,
el próximo `terraform apply` la va a querer apagar (drift esperado).

### 5. Desplegar la API

Fuera del alcance de este Terraform (lo arma una sesión aparte: scripts de
deploy por S3 + SSM Run Command). La estructura que espera la unit `scoring-api`
está documentada al principio de `user_data.sh.tftpl`:

- `/opt/scoring/venv` — `python3.11 -m venv` + `pip install -r api/requirements.txt`.
- `/opt/scoring/releases/<ts>/` — `api/`, `scripts/_audit_common.py`,
  `scripts/_score_common.py` y los 9 artefactos del modelo (~3.2 MB) en
  `scripts/models/`, `data/feature/` y `models/score_hibrido/`.
- `/opt/scoring/current` — symlink a la release vigente.
- Entrypoint: `uvicorn app.scoring.main:app --host 0.0.0.0 --port 8001` desde
  `current/api` (igual que la API local). Mientras el venv y el código no
  existan, la unit no arranca (`ConditionPathExists`).

Verificar: `curl "$(terraform output -raw url_health_ready)"` → 200 sano / 503
degradado.

### 6. Desplegar el frontend

```bash
cd ../frontend
# VITE_SCORING_ADMIN_KEY vacía: si está en frontend/.env se hornea en el bundle
MSYS_NO_PATHCONV=1 VITE_API_URL=/api VITE_SCORING_ADMIN_KEY= npm run build
```

Dos trampas en Windows, verificadas: en **Git Bash** sin `MSYS_NO_PATHCONV=1`,
`VITE_API_URL=/api` llega a Vite como `E:/Git/api` (ruta de MSYS) y el bundle
apunta a un lugar inexistente; en **PowerShell** no se puede exportar una
variable vacía (`$env:X=''` la borra) y Vite toma entonces la clave de
`frontend/.env`. Usá el comando de arriba en Git Bash.

**Antes de subir**, comprobar que el valor de la clave de `frontend/.env` no
aparece en ningún archivo de `dist/` (y que el bundle contiene `` `/api` `` y
ninguna ruta `E:/Git`). Después:

```bash
aws s3 sync dist/ "s3://$(terraform output -raw frontend_bucket)/" --delete
aws cloudfront create-invalidation --distribution-id "$(terraform output -raw cloudfront_distribution_id)" --paths '/*'
```

`VITE_API_URL=/api` es obligatorio (`frontend/src/api/client.ts` no tiene
fallback). El dashboard obtiene la key del **login** (`POST /auth/login` devuelve
la `api_key` del rol) y la guarda en `sessionStorage`.

---

## Próximo apply: REEMPLAZA la EC2

`user_data_replace_on_change = true` y el `user_data` cambió (sin Docker, sin
SSH, `t3.small`, créditos `unlimited` explícitos). El próximo `apply` **reemplaza
la instancia** (hoy está vacía, es el momento barato) y recrea la asociación de la
Elastic IP y el recurso de estado. Además destruye el key pair y las reglas SSH y
de acceso directo del Security Group, y crea CloudFront y la política del bucket
del frontend. La Elastic IP, los buckets y los parámetros SSM no se tocan.

Cualquier cambio futuro del template `user_data` vuelve a reemplazar la
instancia (y se pierde lo desplegado en ella).

---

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
- No despliega la aplicación (venv, código, artefactos): ver sección 5.
- No carga ningún valor real en Parameter Store ni da de alta la agent key.
- No crea backend remoto, OIDC de GitHub, WAF, ALB, dominio propio ni presupuesto.
- No modifica nada fuera de `infra/`.
