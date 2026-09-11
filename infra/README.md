# `infra/` — Terraform del despliegue en AWS

Infraestructura para llevar el dashboard y la API del PFI a AWS (`us-east-1`).
Redis (Upstash) y Postgres (Supabase) **no migran**: la instancia los sigue
consumiendo por URL, solo necesita salida a internet.

> Este código **no se aplicó nunca**. Nada de lo que describe existe en AWS
> todavía. Lo que sigue son las instrucciones para aplicarlo cuando quieras.

---

## Arquitectura

```
                    ┌─────────────────────────────┐
  navegador ──HTTPS─│      CloudFront             │
                    │  (certificado *.cloudfront) │
                    └──────┬───────────────┬──────┘
                           │ /*            │ /api/*
                           │               │  (CloudFront Function
                           │               │   saca el prefijo /api)
                           ▼               ▼ HTTP
                    ┌──────────────┐  ┌──────────────────┐
                    │ S3 privado   │  │ EC2 t3.micro     │
                    │ (OAC, dist/) │  │ Elastic IP :8001 │
                    └──────────────┘  └────────┬─────────┘
                                               │
  agente PEP ──HTTP directo a :8001────────────┘
  (host Windows)                               │
                                      ┌────────┴─────────┐
                                      ▼                  ▼
                                 Upstash Redis    Supabase Postgres
```

### Por qué CloudFront proxya la API

CloudFront sirve el dashboard por HTTPS. Un `fetch("http://<elastic-ip>:8001")`
desde esa página lo bloquea el navegador por **mixed content**, y el dashboard
no funcionaría. El behavior `/api/*` resuelve eso: el navegador ve una llamada
same-origin sobre HTTPS, y el salto en texto plano ocurre dentro de la red de
AWS. No hace falta dominio propio ni certificado en la instancia.

Como las rutas de la API viven en la raíz (`/eventos`, `/usuarios`,
`/config/*`, ver `api/app/scoring/routes.py`), una CloudFront Function
(`strip_api_prefix.js`) borra el `/api` antes de que el pedido llegue al origin.

El **agente PEP no pasa por CloudFront**: no es un navegador, así que le habla
directo a `http://<elastic-ip>:8001`. Por eso el puerto queda abierto en el
Security Group.

---

## Archivos

| Archivo | Qué define |
|---|---|
| `versions.tf` | Versión de Terraform y del provider AWS. State local. |
| `variables.tf` | Todas las variables de entrada. Dos son obligatorias. |
| `main.tf` | VPC/subnet default, Security Group, AMI, key pair, EC2, Elastic IP, estado de la instancia, bucket de deploy. |
| `frontend.tf` | Bucket S3 privado, OAC, CloudFront Function y la distribución con sus dos origins. |
| `secrets.tf` | Los 11 parámetros `SecureString` en SSM Parameter Store, creados con placeholder. |
| `iam.tf` | Rol de instancia con permisos acotados a esos 11 parámetros y al bucket de deploy. |
| `outputs.tf` | URLs, IP, y los comandos de prender/apagar ya armados. |
| `user_data.sh.tftpl` | Bootstrap del host: swap, Docker, lector de secrets, unit de systemd. |
| `strip_api_prefix.js` | La CloudFront Function. |
| `terraform.tfvars.example` | Plantilla de variables. Copiar a `terraform.tfvars`. |

---

## Uso

### 1. Variables de entrada

```bash
cd infra
cp terraform.tfvars.example terraform.tfvars
```

Completar las dos obligatorias:

```bash
curl -s https://checkip.amazonaws.com   # tu IP, para ssh_allowed_cidr
cat ~/.ssh/id_ed25519.pub               # para ssh_public_key
```

`terraform.tfvars` está gitignoreado. **Ningún secreto de la aplicación va acá.**

### 2. Aplicar

```bash
terraform init
terraform plan
terraform apply
```

La primera vez tarda **10-20 minutos**: CloudFront se propaga lento.

Al terminar, la instancia queda **apagada** (`instancia_encendida = false`).

### 3. Cargar los secrets reales

Los 11 secretos viven en **SSM Parameter Store**, tipo `SecureString`, bajo el
prefijo `/pfi-ueba/`. Terraform crea cada parámetro con el valor
`PLACEHOLDER_CARGAR_MANUALMENTE`; los valores reales se cargan por afuera, y
Terraform **no los pisa nunca** (`ignore_changes = [value]`).

Por CLI:

```bash
aws ssm put-parameter \
  --region us-east-1 \
  --name /pfi-ueba/SCORING_ADMIN_KEY \
  --type SecureString \
  --overwrite \
  --value 'valor-real-aca'
```

`--overwrite` es obligatorio: sin él, `put-parameter` sobre un parámetro que ya
existe falla con `ParameterAlreadyExists`, y los 11 existen desde el `apply` con
su placeholder.

O por la consola de AWS: Systems Manager → Parameter Store → el parámetro →
*Edit*.

Los 11 paths salen del output `nombres_parametros`:

| Parámetro | Para qué |
|---|---|
| `/pfi-ueba/SUPABASE_DB_URL` | Postgres. Sin esto el historial queda deshabilitado en silencio. |
| `/pfi-ueba/REDIS_URL` | Upstash, formato `rediss://`. Sin esto la API no arranca sana. |
| `/pfi-ueba/SCORING_API_KEY` | Tier dashboard. |
| `/pfi-ueba/SCORING_ADMIN_KEY` | Tier admin, superset de las demás. |
| `/pfi-ueba/ADMIN_PASSWORD` | Login del dashboard. |
| `/pfi-ueba/OPERADOR_PASSWORD` | Login del dashboard. |
| `/pfi-ueba/SMTP_USER` | Acción `notificar_admin`. |
| `/pfi-ueba/SMTP_PASSWORD` | App Password de Gmail, no la password de la cuenta. |
| `/pfi-ueba/GEMINI_API_KEY` | Módulo de notificaciones. |
| `/pfi-ueba/HMAC_SECRET_KEY` | `api/app/security/hmac_integrity.py` (hoy no integrado). |
| `/pfi-ueba/ANONYMIZATION_SALT` | `api/app/security/anonymization.py` (hoy no integrado). |

El nombre después del último `/` es exactamente el de la variable de entorno que
lee la API: de ahí sale el env file, sin tabla de mapeo.

Un parámetro que siga con el placeholder **se omite** al armar el env file de la
instancia: dejar `SCORING_ADMIN_KEY` con un valor público y conocido sería peor
que no tenerla.

> Ojo con la interacción entre esto y el fail-open de la API: `config.env` trae
> `SCORING_STRICT_AUTH=1`, así que si las keys no están cargadas la API responde
> `503` en vez de quedar abierta. Es el comportamiento deseado; para depurar,
> poner `SCORING_STRICT_AUTH=0` en `/etc/scoring/config.env`.

### 4. Prender la instancia

Dos caminos, equivalentes:

```bash
# Declarativo. Deja el state consistente.
terraform apply -var="instancia_encendida=true"

# Rápido. El próximo `terraform apply` la va a querer apagar de nuevo (drift
# esperado: el .tf declara "apagada" salvo que se diga lo contrario).
aws ec2 start-instances --region us-east-1 --instance-ids $(terraform output -raw api_instance_id)
```

Para apagar, lo mismo con `false` / `stop-instances`. La Elastic IP y el DNS
público **no cambian** entre ciclos.

### 5. Desplegar la API

El `user_data` deja el host listo (Docker, swap, lector de secrets, unit de
systemd) pero **no despliega la aplicación**: en el primer boot la imagen no
existe.

```bash
# Desde tu máquina, con la instancia encendida:
IP=$(terraform output -raw api_public_ip)

# a) llevar el repo (o clonarlo desde la instancia)
rsync -av --exclude data/ --exclude .git/ ../ ec2-user@$IP:/opt/scoring/repo/

# b) construir la imagen en la instancia
ssh ec2-user@$IP 'cd /opt/scoring/repo && docker build -f docker_config/Dockerfile.api -t scoring-api:latest .'

# c) arrancar
ssh ec2-user@$IP 'sudo systemctl start scoring-api && sudo systemctl status scoring-api'
```

**Artefactos del modelo.** `docker_config/Dockerfile.api` no los hornea: los
espera montados. Son 9 archivos, ~3.2 MB en total (los enumera
`api/app/scoring/artifacts.py`); de `data/feature` solo se leen tres `.pkl`
chicos, **no** los 519 MB de `lstm_sequences.npy`. Hay que copiarlos a la
instancia respetando el layout (`/app/scripts/models`, `/app/data/feature`,
`/app/models/score_hibrido`) y agregar los `-v ... :ro` correspondientes al
`ExecStart` de `/etc/systemd/system/scoring-api.service`. El bucket de deploy
(`terraform output deploy_bucket`) está para eso, y el rol de instancia ya tiene
permiso de lectura sobre él.

Verificar:

```bash
curl -s "$(terraform output -raw url_health_ready)"   # 200 sano / 503 degradado
```

### 6. Desplegar el frontend

```bash
cd ../frontend
VITE_API_URL=/api npm run build

cd ../infra
aws s3 sync ../frontend/dist/ "s3://$(terraform output -raw frontend_bucket)/" --delete

aws cloudfront create-invalidation \
  --distribution-id "$(terraform output -raw cloudfront_distribution_id)" \
  --paths '/*'
```

`VITE_API_URL=/api` es obligatorio. `frontend/src/api/client.ts` hace
`(import.meta.env.VITE_API_URL as string).replace(...)` sin fallback: si la
variable falta en build time, el bundle tira `TypeError` al cargar y se ve una
pantalla en blanco.

`VITE_SCORING_ADMIN_KEY` **no** se pasa en el build: queda horneada en el bundle
y visible en las devtools de cualquiera. La key se ingresa en el login del
dashboard y vive en `sessionStorage`.

### 7. Últimos ajustes

Completar `SCORING_CORS_ORIGINS` en la instancia con el dominio de CloudFront:

```bash
ssh ec2-user@$IP 'sudo sed -i "s|^SCORING_CORS_ORIGINS=.*|SCORING_CORS_ORIGINS=https://TU_DOMINIO.cloudfront.net|" /etc/scoring/config.env && sudo systemctl restart scoring-api'
```

Con el proxy same-origin el dashboard no depende de CORS, pero conviene dejarlo
bien igual.

Y apuntar el agente PEP a la API:

```powershell
python -m agent.main --api-url http://<elastic-ip>:8001
```

El agente **no** tiene variable de entorno para esto, solo el flag de línea de
comandos.

---

## Operación

| Qué | Cómo |
|---|---|
| Prender / apagar | `terraform output comando_prender` / `comando_apagar` |
| Ver logs de la API | `ssh ec2-user@$IP 'sudo journalctl -u scoring-api -f'` |
| Ver el bootstrap | `ssh ec2-user@$IP 'sudo cat /var/log/bootstrap-scoring.log'` |
| Recargar un secret actualizado | `ssh ec2-user@$IP 'sudo systemctl restart scoring-api'` |
| Readiness | `curl $(terraform output -raw url_health_ready)` |
| Destruir todo | `terraform destroy` |

`ExecStartPre` vuelve a leer Parameter Store en cada arranque del servicio, así
que actualizar un parámetro y reiniciar alcanza; no hay que tocar la instancia.

---

## Costos aproximados (us-east-1)

| Recurso | Costo |
|---|---|
| EC2 t3.micro encendida | ~USD 0.0104/h (Free Tier cubre 750 h/mes el primer año) |
| EC2 apagada | USD 0 de cómputo |
| EBS gp3 30 GB | ~USD 2.40/mes, se paga esté o no encendida |
| Elastic IP | ~USD 0.005/h ≈ 3.60/mes, **también con la instancia apagada** |
| S3 + CloudFront | centavos con tráfico de demo |
| SSM Parameter Store (Standard) | **USD 0** — hasta 10.000 parámetros de 4 KB |
| KMS `alias/aws/ssm` | **USD 0** — key administrada por AWS |

El piso mensual con todo apagado ronda los **USD 6**, repartido entre el disco
EBS (~2.40) y la Elastic IP (~3.60). Nada más tiene costo fijo.

Los secretos estaban originalmente en Secrets Manager, que cobra USD 0.40 por
secreto por mes (USD 4.40/mes por estos 11). Parameter Store cubre el mismo caso
de uso gratis. Lo que se dejó en el camino —rotación automática, replicación
cross-region, políticas de recurso por secreto— no se usaba.

Para bajar más: `root_volume_gb` está en 30 (el tope del Free Tier de EBS) y se
podría achicar si la imagen de TensorFlow entra más apretada; y liberar la
Elastic IP mientras el stack no se usa ahorra los USD 3.60, a costa de perder la
IP fija y tener que rehacer el origin de CloudFront.

---

## Limitaciones y riesgos conocidos

1. **OOM en `t3.micro`.** 1 GiB de RAM contra TensorFlow (~600 MB instalado) más
   el autoencoder LSTM cargado en el `lifespan`. El `user_data` crea 2 GB de
   swap para compensar, pero es EBS y es lento. Si el arranque muere igual:
   `instance_type = "t3.small"` en `terraform.tfvars`.
2. **Puerto 8001 abierto al mundo por default.** Hace falta para el agente PEP,
   que corre fuera de AWS con IP doméstica dinámica. La consecuencia es que la
   API también es alcanzable sin pasar por CloudFront. La defensa real son las
   API keys más `SCORING_STRICT_AUTH=1`. Si tu IP es fija, restringí
   `api_allowed_cidr`.
3. **CloudFront → EC2 va en HTTP plano.** Dentro de la red de AWS, pero sin
   cifrar. Cerrar eso pide un ALB con ACM, que quedó fuera del alcance decidido.
4. **Familia `t3` (x86), no Graviton**, por decisión de diseño. Además
   `api/requirements.txt` no pinea `tensorflow` ni `numpy`, con lo cual ARM
   agregaría un riesgo extra de resolución de versiones.
5. **`IAM_PROVIDER=mock` apunta a `127.0.0.1:8002`,** y `iam_mock/` no se
   despliega. El fail-safe de `iam_service.py` lo tolera (devuelve rol y
   departamento nulos), pero cada cache-miss paga el timeout. Si molesta, hay
   que desplegar el mock o cambiar de provider.
6. **State local, sin locking.** Un solo operador. Si el archivo `.tfstate` se
   pierde, hay que importar los recursos a mano.
7. **Sin backups, sin alarmas, sin monitoreo.** Alcance de demo.
8. **Un `terraform apply` que toque la distribución tarda 5-15 minutos.**

---

## Lo que este código NO hace

- No ejecuta nada por sí solo: no hay `init`, `plan` ni `apply` automáticos.
- No despliega la aplicación ni construye la imagen Docker.
- No copia los artefactos del modelo a la instancia.
- No crea el workflow de GitHub Actions ni carga sus secrets.
- No carga ningún valor real en Parameter Store.
- No modifica nada fuera de `infra/`.
