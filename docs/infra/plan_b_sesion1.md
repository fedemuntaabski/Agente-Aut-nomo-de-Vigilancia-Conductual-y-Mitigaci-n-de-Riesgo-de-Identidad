# Plan B (Caddy sin CloudFront) — sesión 1

Rama: `feature/infra-plan-b-caddy`, creada desde `feature/infra-revisar-gastos` (`aeed15d`). Sin commit ni push. **No se aplicó nada**: solo comandos `describe`/`list`, `terraform state list`, `validate` y `plan`.

## 0. Contradicciones con el prompt (reportadas, no resueltas)

1. `docs/infra/plan_b_caddy_sin_cloudfront.md` **no existe**. Tampoco hay un reporte de sesión específico de CloudFront; en `docs/infra/` solo hay `revision_terraform_20260929.md`, `sesion_infra_deploy_v1_20260929.md`, `sesion_infra_deploy_scripts_20260929.md`, `parte_f_aprobaciones_20260929.md` y `runbook_demo.md`.
2. El agente **no tiene `API_BASE_URL`**. La URL sale de `--api-url` (`agent/main.py:90`) con default `DEFAULT_API_URL = "http://127.0.0.1:8001"` (`agent/config.py:52`). Lo que sí lee del entorno es la key (`SCORING_AGENT_KEY`, fallback `SCORING_ADMIN_KEY`, `config.py:55,188`).
3. "Rama de infra más reciente": `feature/infra-revisar-gastos` **no es ancestro** de `fix/textos-dashboard-heuristica` (HEAD al empezar). Se partió de ella; los commits posteriores no-infra de HEAD quedan fuera de esta rama.
4. `infra/README.md` ("Próximo apply: REEMPLAZA la EC2") está desactualizado: la instancia ya fue reemplazada (`LaunchTime 2026-09-29T18:12:12Z`, `t3.small`) y el plan actual **no** la reemplaza.

## Parte A — diagnóstico

### A.1 Estado vs. código
`terraform state list` (33 recursos gestionados + data sources) contra el código: faltan en el state solo `aws_cloudfront_distribution.this` y `aws_s3_bucket_policy.frontend` (esta depende de la distribución). Existen en state: 2 `aws_cloudfront_function`, `aws_cloudfront_origin_access_control`, instancia, EIP, SG con 2 reglas, buckets, IAM y los 11 parámetros SSM. **Confirmado: lo único faltante es CloudFront** (y su política de bucket).

### A.2 Elastic IP — caso (a)
- `aws ec2 describe-addresses`: una sola EIP, `eipalloc-0dee9d94962f7ae72`, `3.147.149.208`, `AssociationId eipassoc-070ea35cf30c58052`, `InstanceId i-0b2a6179e41985b60`, tags `ManagedBy=terraform`, `Name=pfi-ueba-api-eip`.
- `describe-instances`: `i-0b2a6179e41985b60`, `stopped`, IP pública `3.147.149.208`.
- Código: `aws_eip.api` y `aws_eip_association.api` en `infra/main.tf` (sección "Elastic IP"); ambos en el state (ids coinciden con el refresh del plan).
- **Caso (a)**: existe, está en Terraform y asociada. No se tocó nada.

### A.3 Security Group (`sg-0003cbfc1fd38286c`, `pfi-ueba-api-sg`) — reglas reales
| Dir | Proto | Puerto | Origen | Descripción |
|---|---|---|---|---|
| Ingreso | tcp | 8001 | prefix list `pl-b6a144df` (CloudFront origin-facing) | "Puerto de la API para el origin de CloudFront" |
| Egreso | todo | todo | 0.0.0.0/0 | salida abierta |

No hay SSH ni otra regla de 8001 (el `api_app` con CIDR casero que mencionaba `revision_terraform` ya no existe). La única exposición de 8001 es la de la prefix list.

### A.4 SO y bootstrap
AMI `ami-08be4b1b8afa29958` = `al2023-ami-2023.12.20260918.0-kernel-6.18-x86_64` (Amazon Linux 2023). `user_data.sh.tftpl` instala con **`dnf install -y`** (python3.11, unzip, tar, gzip). Caddy no está en los repos de AL2023: habrá que instalar el binario oficial (o COPR) por **SSM Run Command**, no por `user_data` (cualquier cambio de `user_data` reemplaza la instancia por `user_data_replace_on_change = true`).

### A.5 Servicio de la API
Unit `scoring-api` (`user_data.sh.tftpl`, sección 6): `User=scoring`, `WorkingDirectory=/opt/scoring/current/api`, `ExecStart=/opt/scoring/venv/bin/uvicorn app.scoring.main:app --host 0.0.0.0 --port 8001`, `EnvironmentFile=/etc/scoring/config.env` y `api.env`. **Bind `0.0.0.0`**: con Caddy en la misma máquina conviene `127.0.0.1` (cambio de unit por SSM, sesión siguiente).

### A.6 Prefijo `/api`
CloudFront **quitaba** el prefijo: `infra/strip_api_prefix.js` reescribe `/api/x` → `/x`. FastAPI monta rutas en la raíz (`routes.py`, `APIRouter()` sin prefijo; no se usa `root_path`). **Caddy debe usar `handle_path /api/*`** (strip), no `handle`.

### A.7 Dashboard
Se iba a servir desde S3 privado + CloudFront (OAC). La URL de la API se fija en el build: `frontend/src/api/client.ts:4` lee `VITE_API_URL` sin fallback; `frontend/.env.aws` (modo `aws`, versionado) trae `VITE_API_URL=/api` y `VITE_SCORING_ADMIN_KEY=` vacía. El build de AWS **no depende** de `VITE_SCORING_ADMIN_KEY`; la key sale del login (`POST /auth/login`, `sessionStorage`). `desplegar_frontend.ps1` ya compila en `--mode aws` y verifica que la clave no quede en `dist/`.

### A.8 Agente
Ver §0.2. `ScoringClient` (`agent/api_client.py`) usa `requests.Session` sin `verify=False` ni parámetro `verify` (grep de `verify`/`ssl`/`CA_BUNDLE` en `agent/*.py`: sin resultados) → verifica TLS con el bundle por defecto de `requests`.

### A.9 `/docs`, `/redoc`, `/openapi.json`
Ya se desactivan por variable de entorno: `SCORING_DISABLE_DOCS=1` (`api/app/scoring/main.py:118-128`), y `config.env` del bootstrap ya la fija en 1. Solo documentado; sin cambios.

## Parte B — cambios en la rama

| Archivo | Cambio |
|---|---|
| `infra/variables.tf` | Nueva `cloudfront_habilitado` (bool, default `false`). |
| `infra/terraform.tfvars` (gitignoreado) y `terraform.tfvars.example` | `cloudfront_habilitado = false`. |
| `infra/frontend.tf` | `count = var.cloudfront_habilitado ? 1 : 0` en `aws_cloudfront_distribution.this`, `aws_s3_bucket_policy.frontend` y `data.aws_iam_policy_document.frontend_bucket` (este usa `...this[0].arn`). Functions, OAC y data de políticas **no** se condicionaron (ya existen en state; condicionarlas las destruiría sin necesidad). |
| `infra/main.tf` | `api_cloudfront` (8001 desde prefix list) con el mismo `count`; nuevas `http_80` y `https_443` desde `0.0.0.0/0`. |
| `infra/outputs.tf` | Outputs de CloudFront → `null` con la variable en false; nuevos `dominio_sslip` y `url_api_agente_plan_b`. |
| `infra/user_data.sh.tftpl` | **Sin cambios** (reemplazaría la EC2). |
| App / frontend | **Sin diff**: B.4 (`SCORING_DISABLE_DOCS`) y B.5 (`.env.aws`, `VITE_API_URL=/api`, sin admin key) ya estaban implementados. |

**B.2 (EIP):** caso (a), sin cambios.
**B.3 (8001):** la única regla de 8001 es la de la prefix list de CloudFront; con CloudFront deshabilitado no sirve a nadie (Caddy llega por loopback), así que queda gateada por la misma variable. Quitarla además libera ~50 de las 60 reglas de cuota del SG que ocupa la prefix list, así que sumar 80/443 no arriesga pasarse del tope.

### Plan (`terraform validate` OK, `fmt -check` OK; `terraform plan`, state local, perfil `pfi`)
**`Plan: 2 to add, 0 to change, 1 to destroy.`**

| Recurso | Acción |
|---|---|
| `aws_vpc_security_group_ingress_rule.http_80` | crear (tcp 80, 0.0.0.0/0) |
| `aws_vpc_security_group_ingress_rule.https_443` | crear (tcp 443, 0.0.0.0/0) |
| `aws_vpc_security_group_ingress_rule.api_cloudfront[0]` | destruir (sgr-0ee2f2261f8c2eb86, 8001 desde `pl-b6a144df`) |
| `aws_instance.api`, `aws_eip.api`, `aws_eip_association.api`, `aws_security_group.api`, resto | sin cambios |

Outputs: `+ dominio_sslip = "3-147-149-208.sslip.io"`, `+ url_api_agente_plan_b = "https://3-147-149-208.sslip.io/api"`, `- url_health_ready` (el valor en el state era viejo, `http://3.147.149.208:8001/...`). **La instancia no se reemplaza, no se crea una segunda EIP, no hay otros destroys.**

## Riesgos
1. **Aplicar el plan quita el 8001 antes de que exista Caddy**: hasta que Caddy esté instalado y la unit bindee a loopback, la API deja de ser alcanzable desde afuera (hoy tampoco lo es: nadie más que CloudFront, que no existe). El agente y el dashboard no tendrán camino hasta la sesión de Caddy.
2. **Cualquier cambio en `user_data.sh.tftpl` reemplaza la EC2** (también un comentario). Todo lo de Caddy y el bind a `127.0.0.1` debe ir por SSM.
3. Uvicorn sigue en `0.0.0.0:8001`: aunque el SG ya no lo exponga, conviene `127.0.0.1`.
4. Puerto 80 abierto a internet: necesario para HTTP-01; Caddy solo redirige/responde challenge.
5. `sslip.io` es un dominio compartido: pueden aplicar los rate limits de Let's Encrypt (de ahí el fallback a ZeroSSL). Un cambio de EIP cambia el hostname y obliga a emitir otro certificado.
6. El state es local y se refresca contra AWS en cada plan (contiene secretos en claro): no copiarlo.
7. `desplegar_frontend.ps1` y `_comun.ps1:Get-Distribucion` asumen CloudFront (devuelven `$null`/avisan sin romper), pero el publicado del `dist/` para Caddy aún no existe.
8. Los outputs del state están parcialmente viejos (`url_health_ready`): se refrescan solo con un apply.

## Preguntas abiertas
1. ¿Se acepta que `api_cloudfront` (8001) quede gateado por `cloudfront_habilitado` (y se destruya con el apply), o se prefiere dejarla hasta tener Caddy andando?
2. ¿Rama base correcta? Se tomó `feature/infra-revisar-gastos`; HEAD tiene commits posteriores no-infra.
3. Sesión siguiente: script `infra/deploy/instalar_caddy.ps1` (SSM, Caddyfile con `handle_path /api/*`, `file_server` con fallback SPA, ACME con fallback a ZeroSSL), cambio de `--host` a `127.0.0.1` y cómo publicar `dist/` en la EC2 (¿vía bucket de deploy?).
4. Agente: ¿se agrega soporte de `API_BASE_URL` o se sigue con `--api-url`?
