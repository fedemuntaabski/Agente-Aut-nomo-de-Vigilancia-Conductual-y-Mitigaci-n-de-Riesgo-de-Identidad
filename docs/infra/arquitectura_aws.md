# Arquitectura de despliegue en AWS

Estado al 2026-10-16. Fuente: `infra/` (Terraform y scripts de deploy). Ante discrepancia, manda el código.

## 1. Alcance

En AWS corren la **API (PDP)** y el **dashboard**, más un **Keycloak** como proveedor de identidad. El **agente (PEP)** corre en el host del usuario y no se despliega en AWS. Redis y Postgres **no migran**: son servicios gestionados externos que la API consume por URL.

| Componente | Dónde corre | Observación |
|---|---|---|
| API de scoring (FastAPI + uvicorn) | EC2 en AWS | Modelos in-process, sin Docker |
| Dashboard (React, build estático) | EC2 (Caddy) | Plan B; el diseño original usaba S3 + CloudFront |
| Keycloak 26.8.1 (IAM) | Misma EC2 | Java 21, base H2 en el EBS |
| Redis (estado vivo) | Upstash | Fuente de verdad operativa |
| Postgres (historial) | Supabase | Conexión por Session Pooler |
| Agente PEP | Host Windows del usuario | Entra por HTTPS:443 |

Región `us-east-2`: es la única que permite el SCP de la Organization (`us-east-1` devuelve *explicit deny*).

## 2. Vista general (estado vigente: plan B)

```
 navegador ──HTTPS:443──┐
 agente PEP ─HTTPS:443──┤
                        ▼
              ┌──────────────────────────────────────────┐
              │ EC2 t3.medium + Elastic IP (us-east-2)   │
              │                                          │
              │  Caddy :80/:443  (TLS Let's Encrypt)     │
              │    /api/*  ─► uvicorn 127.0.0.1:8001     │
              │               (API de scoring, systemd)  │
              │    /auth/* ─► Keycloak 127.0.0.1:8080    │
              │    /*      ─► /srv/pfi-frontend (SPA)    │
              └───────────────┬──────────────────────────┘
                              │ salida a internet
              ┌───────────────┼───────────────┐
              ▼               ▼               ▼
       Upstash Redis   Supabase Postgres   SMTP / Gemini
```

Host público: `<ip-con-guiones>.sslip.io` (sin dominio propio). Si la Elastic IP cambia, cambia el host y hay que emitir otro certificado.

### Diseño original con CloudFront (definido en Terraform, no desplegado)

La cuenta no tiene CloudFront habilitado (requiere intervención de soporte de AWS), así que la variable `cloudfront_habilitado` vale `false`. El Terraform ya define el diseño alternativo:

- Distribución CloudFront con dos orígenes bajo un mismo dominio HTTPS: `/*` hacia un bucket S3 privado (acceso por Origin Access Control) y `/api/*` hacia la EC2 por HTTP:8001.
- Dos CloudFront Functions: `strip_api_prefix` (quita `/api` antes del origen, porque FastAPI monta las rutas en la raíz) y `spa_rewrite` (reescribe a `/index.html` las rutas sin extensión, solo en el behavior de S3).
- El Security Group solo abriría `:8001` a la prefix list gestionada de CloudFront.

En el plan B, Caddy cumple ambos roles: `handle_path /api/*` quita el prefijo y `try_files {path} /index.html` resuelve las rutas de la SPA.

## 3. Cómputo

- **Instancia**: `t3.medium` (x86, Amazon Linux 2023), disco gp3 de 30 GB cifrado, swap de 2 GB. Con la API y Keycloak usa ~1,1 GB de 3,8 GB. `t3.small` es el valor por defecto en Terraform, pero no se probó con Keycloak.
- **Créditos de CPU en `unlimited`**: con `standard`, el arranque de TensorFlow se estrangula al baseline de CPU.
- **IMDSv2 obligatorio** (`http_tokens = required`): mitiga que un SSRF lea las credenciales del rol de instancia.
- **Elastic IP** fija: sobrevive al ciclo stop/start y mantiene estable el host público.
- **Sin Docker**: Python 3.11 con un venv en `/opt/scoring/venv`; la API corre como unit de systemd (`scoring-api`) con `uvicorn app.scoring.main:app` desde `current/api`.
- **Layout en disco**: `/opt/scoring/releases/<id>/` (código y 9 artefactos de modelo, ~3 MB) y un symlink `current` que apunta a la release activa.
- **Bootstrap** (`user_data.sh.tftpl`, corre una vez por instancia): swap, Python 3.11, usuario de sistema `scoring`, lector de secretos y unit de systemd. Deja la marca `/etc/scoring/.bootstrap-ok` al terminar. Cambiar el `user_data` reemplaza la instancia (`user_data_replace_on_change`).
- **La infraestructura está apagada por defecto** (`instancia_encendida = false`) y se prende solo para demos o pruebas.

## 4. Red y seguridad perimetral

- VPC y subnet **default** de la cuenta, sin NAT ni subnets privadas (decisión de alcance). La subnet default ya tiene Internet Gateway, suficiente para llegar a Upstash, Supabase y SSM.
- **Security Group**: ingreso 80/tcp (desafío ACME y redirección a HTTPS) y 443/tcp desde `0.0.0.0/0`. Egreso abierto. **No hay SSH ni acceso directo a 8001**: uvicorn escucha solo en loopback detrás de Caddy.
- **Administración** exclusivamente por **SSM Session Manager y Run Command**. Si SSM falla, no hay otra vía y se recrea la instancia.
- **TLS**: Let's Encrypt (con fallback a ZeroSSL) terminado en Caddy; cabecera `Strict-Transport-Security`. El tramo agente→servidor va cifrado de extremo a extremo.
- **Rutas publicadas de Keycloak**: `/auth/*`, salvo la consola admin y el realm `master`, que responden 404. La API habla con Keycloak por loopback; el administrador entra por port-forward de Session Manager.
- **Cache HTTP**: `assets/` (con hash de Vite) se cachea un año como `immutable`; el resto se revalida (`no-cache`).

## 5. Identidad, secretos y permisos

**Rol IAM de la instancia** (mínimo privilegio, sin comodines de recurso en las políticas propias):

- `ssm:GetParameter(s)` sobre la lista explícita de los 11 parámetros del proyecto.
- `kms:Decrypt` sobre la key administrada `alias/aws/ssm`.
- `s3:GetObject` y `s3:ListBucket` sobre el bucket de deploy.
- Política administrada `AmazonSSMManagedInstanceCore` (Session Manager y Run Command).

**Secretos**: 11 parámetros `SecureString` en SSM Parameter Store bajo `/pfi-ueba/<VARIABLE>`, tier Standard (gratuito). Se eligió Parameter Store sobre Secrets Manager por costo (USD 4,40/mes frente a cero). Se pierde rotación automática, que aquí no se usa.

- Terraform crea el contenedor con el valor `PLACEHOLDER_CARGAR_MANUALMENTE` y nunca lo pisa (`ignore_changes = [value]`). Los valores reales los carga el autor a mano.
- Un parámetro que sigue con el placeholder se omite al armar el archivo de entorno de la instancia.
- El archivo de entorno trae `SCORING_STRICT_AUTH=1`: sin las keys cargadas, la API responde 503 en lugar de quedar abierta.
- La key del agente **no** está en SSM: se da de alta en Redis con `scripts/manage_agent_key.py alta` (la API resuelve `sha256(key)` contra Redis). Las keys de Keycloak se generan en la instancia (`/etc/scoring/keycloak.env`).

Parámetros: `SUPABASE_DB_URL`, `REDIS_URL`, `SCORING_API_KEY`, `SCORING_ADMIN_KEY`, `ADMIN_PASSWORD`, `OPERADOR_PASSWORD`, `SMTP_USER`, `SMTP_PASSWORD`, `GEMINI_API_KEY`, `HMAC_SECRET_KEY`, `ANONYMIZATION_SALT`. Los dos últimos corresponden a módulos de seguridad que hoy no están integrados.

## 6. Almacenamiento

| Recurso | Uso | Protección |
|---|---|---|
| Bucket S3 de deploy | Releases empaquetadas (`release.tar.gz`, manifest y `SHA256SUMS`) | Acceso público bloqueado, cifrado AES256 |
| Bucket S3 del frontend | Build del dashboard (`dist/`); sirve de origen en el diseño con CloudFront | Privado, cifrado AES256, lectura solo vía OAC |
| EBS gp3 30 GB | Sistema, venv, releases, Keycloak (H2) | Cifrado |
| Upstash Redis | Estado vivo por usuario (`rediss://`) | Externo, TLS |
| Supabase Postgres | Historial y eventos crudos (Session Pooler, la conexión directa es solo IPv6) | Externo |

## 7. Despliegue y operación

Scripts PowerShell en `infra/deploy/`, todos con `-DryRun`. No dependen de `terraform output`: encuentran la instancia por tag (`Name=pfi-ueba-api`) y los buckets por el id de cuenta.

| Script | Función |
|---|---|
| `prender.ps1` / `apagar.ps1` / `estado.ps1` | Ciclo de vida de la EC2 (la IP y el DNS no cambian entre ciclos) |
| `verificar_bootstrap.ps1` | Confirma `/etc/scoring/.bootstrap-ok` tras el primer apply |
| `empaquetar_api.ps1` | `git archive` de HEAD (aborta si hay cambios sin commitear) más los 9 artefactos; sube la release a S3 |
| `desplegar_api.ps1` | Ejecuta `instalar_release.sh` por SSM Run Command |
| `desplegar_frontend.ps1` | `npm run build -- --mode aws`, verificaciones, `s3 sync` y copia del `dist/` a Caddy |
| `instalar_caddy.ps1`, `instalar_keycloak.ps1` | Instalan el proxy y el IAM por SSM, sin tocar `user_data` |
| `revisar_gastos.ps1` | Control de costos |

**Despliegue de la API** (`instalar_release.sh`): verifica los sha256, crea o actualiza el venv solo si cambiaron los requirements, cambia el symlink `current` de forma atómica, reinicia `scoring-api` y espera a que `GET /health/ready` responda 200. Si falla, vuelve a la release anterior. Conserva las dos últimas.

**Orden de arranque con Keycloak**: `prender.ps1` → `instalar_keycloak.ps1` → `instalar_caddy.ps1`.

**Probes de salud**: `/health` siempre responde 200 (el estado va en el body); `/health/ready` responde 503 si los artefactos no están cargados o Redis está caído, y es el que usa el deploy.

## 8. Configuración específica de la instancia

- `SCORING_DISABLE_SCHEDULER=1`: la EC2 no ejecuta el reentrenamiento periódico (no tiene el pipeline de notebooks).
- `SCORING_DISABLE_DOCS=1`: no se exponen `/docs`, `/redoc` ni `/openapi.json`.
- `IAM_PROVIDER` no se fija en `user_data`; Keycloak se configura por un drop-in de systemd (`scoring-api.service.d/iam.conf`). Sin proveedor, `role` y `department` salen `null`.
- La API local y la de AWS **comparten Redis y Supabase**: debe correr una sola a la vez, y hay que confirmar `reentrenamiento_automatico=False` en Redis antes de una demo.

## 9. Estimación de costos (us-east-2, precio de lista, sin verificar contra factura)

| Concepto | Costo |
|---|---|
| EBS gp3 30 GB | ~USD 2,40/mes |
| Elastic IP (IPv4 pública) | ~USD 3,60/mes |
| S3, SSM Standard, KMS `aws/ssm` | ~USD 0 |
| **Total con todo apagado** | **~USD 6/mes** |
| EC2 encendida | `t3.small` ~USD 0,0208/h (`t3.medium` ~USD 0,0416/h) |

El *surplus* de créditos de CPU se cobra a USD 0,05 por vCPU-hora; en demos de pocas horas son centavos.

## 10. Infraestructura como código

Terraform (`infra/*.tf`): `main.tf` (Security Group, EC2, Elastic IP, estado de la instancia, bucket de deploy), `frontend.tf` (S3, OAC, CloudFront Functions y distribución condicional), `iam.tf`, `secrets.tf`, `variables.tf`, `outputs.tf` y `versions.tf`. El workflow `ci.yml` valida `terraform fmt` y `validate`.

## 11. Limitaciones conocidas (deliberadas, no bugs)

1. **State de Terraform local, en una sola PC**, sin locking ni backend remoto. Contiene secretos en claro una vez cargados los valores de SSM: no se versiona ni se comparte.
2. **Sin SSH**: SSM es la única vía de administración.
3. **Instancia única, sin alta disponibilidad**, sin Auto Scaling, sin balanceador. Alcance de PFI.
4. **Sin backups, alarmas ni monitoreo propios.** El presupuesto de costos lo crea el autor a mano en la consola.
5. **Sin WAF, ALB, dominio propio ni backend remoto de Terraform** (fuera del alcance decidido).
6. **Keycloak con base H2 en el EBS**, no apta para producción; sin backup.
7. **Certificado sobre `sslip.io`**: depende de un servicio de DNS público de terceros y cambia con la Elastic IP.
8. **Familia `t3` (x86)**, no Graviton, por decisión de diseño.
9. **Keycloak validado en `t3.medium`**; la combinación con `t3.small` no se probó.

## 12. Referencias

- `infra/README.md`: guía de uso del Terraform y los scripts.
- `docs/infra/runbook_demo.md`: runbook de la demo.
- documentación de trabajo previa (no incluida) y `plan_b_sesion*.md`: diagnóstico y ejecución del plan B.
- documentación de trabajo previa (no incluida): revisión del Terraform.
- `iam_keycloak/README.md`: realm y flujo de IAM bidireccional.
