# ---------------------------------------------------------------------------
# Red: se usa la VPC y las subnets default de la cuenta.
#
# Decision de alcance: sin VPC custom, sin subnets privadas, sin NAT Gateway. La
# instancia necesita salida a internet para llegar a Upstash (Redis), Supabase
# (Postgres) y SSM Parameter Store; la subnet default ya tiene Internet Gateway.
#
# vpc_id y subnet_id ya no salen de data sources: un SCP a nivel Organization
# deniega ec2:DescribeVpcs y ec2:DescribeSubnets al usuario pfi-terraform vía
# CLI/API (la consola web sí puede leerlos) — ver var.vpc_id/var.subnet_id en
# variables.tf.
# ---------------------------------------------------------------------------

# Amazon Linux 2023, x86_64. ami_id ya no se resuelve por el parametro publico
# de SSM: el mismo SCP de arriba deniega ssm:GetParameter al usuario
# pfi-terraform vía CLI/API — ver var.ami_id en variables.tf. Es un ID fijo de
# us-east-2 (los IDs de AMI, VPC y subnet son propios de cada region).

# ---------------------------------------------------------------------------
# Security Group
#
# Un solo puerto de entrada: el de la API, y solo desde el prefix list de
# CloudFront. Sin SSH y sin acceso directo: la administracion es por SSM Session
# Manager / Run Command, y el agente PEP entra por https://<cloudfront>/api
# (desde la red de la facultad solo pasa el 443). No hay dominio ni certificado
# en la instancia: el HTTPS lo termina CloudFront y habla HTTP contra este origin.
# ---------------------------------------------------------------------------

resource "aws_security_group" "api" {
  name = "${var.project_name}-api-sg"
  # La description de un SG fuerza su reemplazo si cambia: se deja la original
  # ("...y SSH...", ya obsoleta) para no recrear el SG y sus reglas.
  description = "API de scoring: puerto de la app y SSH de administracion."
  vpc_id      = var.vpc_id

  tags = {
    Name = "${var.project_name}-api-sg"
  }
}

# CloudFront (behavior /api/*) llega por su prefix list gestionado, no por
# 0.0.0.0/0 — ver infra/README.md seccion "Por que CloudFront proxya la API".
# El prefix list ocupa ~46-55 reglas de la cuota de 60 por SG: no agregar otras
# reglas de entrada sin revisar la cuota.
data "aws_ec2_managed_prefix_list" "cloudfront" {
  name = "com.amazonaws.global.cloudfront.origin-facing"
}

resource "aws_vpc_security_group_ingress_rule" "api_cloudfront" {
  # Unica regla de :8001. Sin CloudFront (plan B) no hay quien la use: Caddy llega
  # a uvicorn por loopback. Apagarla tambien libera ~50 reglas de la cuota de 60.
  count = var.cloudfront_habilitado ? 1 : 0

  security_group_id = aws_security_group.api.id
  description       = "Puerto de la API para el origin de CloudFront (behavior /api/*)."
  prefix_list_id    = data.aws_ec2_managed_prefix_list.cloudfront.id
  from_port         = var.api_port
  to_port           = var.api_port
  ip_protocol       = "tcp"
}

# Plan B (Caddy en la EC2): 443 para navegador y agente; 80 para el challenge
# HTTP-01 de Let's Encrypt/ZeroSSL y la redireccion a HTTPS.
resource "aws_vpc_security_group_ingress_rule" "http_80" {
  security_group_id = aws_security_group.api.id
  description       = "Caddy: challenge HTTP-01 de ACME y redireccion a HTTPS."
  cidr_ipv4         = "0.0.0.0/0"
  from_port         = 80
  to_port           = 80
  ip_protocol       = "tcp"
}

resource "aws_vpc_security_group_ingress_rule" "https_443" {
  security_group_id = aws_security_group.api.id
  description       = "Caddy: dashboard y proxy /api/* (navegador y agente PEP)."
  cidr_ipv4         = "0.0.0.0/0"
  from_port         = 443
  to_port           = 443
  ip_protocol       = "tcp"
}

resource "aws_vpc_security_group_egress_rule" "api_todo" {
  security_group_id = aws_security_group.api.id
  description       = "Salida abierta: Upstash, Supabase, SSM (Parameter Store y Session Manager), Gemini, SMTP, repositorios de paquetes."
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "-1"
}

# ---------------------------------------------------------------------------
# Instancia
# ---------------------------------------------------------------------------

resource "aws_instance" "api" {
  ami           = var.ami_id
  instance_type = var.instance_type
  subnet_id     = var.subnet_id

  vpc_security_group_ids = [aws_security_group.api.id]
  iam_instance_profile   = aws_iam_instance_profile.api.name

  # Creditos de CPU en "unlimited" a proposito (es el default de la familia t3,
  # se deja explicito). Con "standard" el arranque de TensorFlow se estrangula al
  # baseline de CPU y tarda mucho mas; con "unlimited" el surplus se cobra a
  # USD 0.05 por vCPU-hora, que en una demo de pocas horas son centavos.
  credit_specification {
    cpu_credits = "unlimited"
  }

  # IMDSv2 obligatorio: sin esto, cualquier SSRF en la app podria leer las
  # credenciales del rol de instancia desde el servicio de metadatos.
  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
  }

  root_block_device {
    volume_size           = var.root_volume_gb
    volume_type           = "gp3"
    encrypted             = true
    delete_on_termination = true
  }

  user_data = templatefile("${path.module}/user_data.sh.tftpl", {
    swap_gb       = var.swap_gb
    aws_region    = var.aws_region
    api_port      = var.api_port
    secret_prefix = local.secret_prefix
    secret_names  = join(" ", keys(local.secretos))
  })

  # Cambiar el user_data reemplaza la instancia. Es lo correcto: el bootstrap
  # solo corre en el primer boot, asi que un user_data nuevo sobre una instancia
  # vieja no tendria ningun efecto.
  user_data_replace_on_change = true

  # El instance profile puede existir antes que su policy. Sin esta espera, el
  # fetch-secrets.sh del primer boot puede correr sin permiso de leer SSM y
  # dejar el env file vacio.
  depends_on = [aws_iam_role_policy.api]

  tags = {
    Name = "${var.project_name}-api"
  }
}

# ---------------------------------------------------------------------------
# Elastic IP
#
# IP fija que sobrevive al ciclo stop/start. Ademas da un DNS publico estable
# (ec2-<ip>.<region>.compute.amazonaws.com) que es lo que CloudFront usa como origin:
# CloudFront no acepta una IP literal como custom origin.
# ---------------------------------------------------------------------------

resource "aws_eip" "api" {
  domain = "vpc"

  tags = {
    Name = "${var.project_name}-api-eip"
  }
}

resource "aws_eip_association" "api" {
  instance_id   = aws_instance.api.id
  allocation_id = aws_eip.api.id
}

# ---------------------------------------------------------------------------
# Estado de la instancia.
#
# Default: apagada. El stack se puede aplicar entero sin dejar computo corriendo
# 24/7. Para prender:
#   terraform apply -var="instancia_encendida=true"
# o, mas rapido y sin tocar el state, el comando del output `comando_prender`.
#
# Si se prende por AWS CLI, el proximo `terraform apply` la va a querer apagar
# de nuevo (drift). Es esperado: el .tf declara "apagada" salvo que se diga lo
# contrario.
#
# OJO en el primer apply de una instancia nueva: aws_instance la crea corriendo y
# esta apagada casi de inmediato, asi que el bootstrap de user_data puede
# cortarse a la mitad. Aplicar la primera vez con instancia_encendida=true, esperar
# a que exista /etc/scoring/.bootstrap-ok (Session Manager) y recien despues apagar.
# ---------------------------------------------------------------------------

resource "aws_ec2_instance_state" "api" {
  instance_id = aws_instance.api.id
  state       = var.instancia_encendida ? "running" : "stopped"

  # La EIP se asocia mientras la instancia todavia esta corriendo por primera
  # vez; recien despues se apaga.
  depends_on = [aws_eip_association.api]
}

# ---------------------------------------------------------------------------
# Bucket de deploy
#
# Canal para llevar el codigo y los artefactos del modelo (~3.2 MB: los 9
# archivos que enumera api/app/scoring/artifacts.py) desde la maquina del autor
# hasta la instancia (aws s3 cp + SSM Run Command). Sin SSH ni ECR, es el unico
# camino de despliegue.
# ---------------------------------------------------------------------------

resource "aws_s3_bucket" "deploy" {
  bucket = "${var.project_name}-deploy-${data.aws_caller_identity.current.account_id}"

  tags = {
    Name = "${var.project_name}-deploy"
  }
}

resource "aws_s3_bucket_public_access_block" "deploy" {
  bucket = aws_s3_bucket.deploy.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "deploy" {
  bucket = aws_s3_bucket.deploy.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}
