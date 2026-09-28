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
# pfi-terraform vía CLI/API — ver var.ami_id en variables.tf. Al ser un ID fijo
# en vez de "siempre la ultima", el lifecycle.ignore_changes de aws_instance.api
# de abajo ya no protege contra drift de una release nueva de Amazon; sigue sin
# hacer daño dejarlo.

# ---------------------------------------------------------------------------
# Security Group
#
# Solo dos puertos de entrada. Ni 80 ni 443: no hay dominio ni certificado en la
# instancia, el HTTPS lo termina CloudFront y habla HTTP contra este origin.
# ---------------------------------------------------------------------------

resource "aws_security_group" "api" {
  name        = "${var.project_name}-api-sg"
  description = "API de scoring: puerto de la app y SSH de administracion."
  vpc_id      = var.vpc_id

  tags = {
    Name = "${var.project_name}-api-sg"
  }
}

resource "aws_vpc_security_group_ingress_rule" "api_app" {
  for_each = toset(var.api_allowed_cidr)

  security_group_id = aws_security_group.api.id
  description       = "Acceso directo del agente PEP (no pasa por CloudFront, ver api_cloudfront)."
  cidr_ipv4         = each.value
  from_port         = var.api_port
  to_port           = var.api_port
  ip_protocol       = "tcp"
}

# CloudFront (behavior /api/*) llega por su prefix list gestionado, no por
# 0.0.0.0/0 — ver infra/README.md seccion "Por que CloudFront proxya la API".
data "aws_ec2_managed_prefix_list" "cloudfront" {
  name = "com.amazonaws.global.cloudfront.origin-facing"
}

resource "aws_vpc_security_group_ingress_rule" "api_cloudfront" {
  security_group_id = aws_security_group.api.id
  description       = "Puerto de la API para el origin de CloudFront (behavior /api/*)."
  prefix_list_id    = data.aws_ec2_managed_prefix_list.cloudfront.id
  from_port         = var.api_port
  to_port           = var.api_port
  ip_protocol       = "tcp"
}

resource "aws_vpc_security_group_ingress_rule" "api_ssh" {
  for_each = toset(var.ssh_allowed_cidr)

  security_group_id = aws_security_group.api.id
  description       = "SSH de administracion y deploy."
  cidr_ipv4         = each.value
  from_port         = 22
  to_port           = 22
  ip_protocol       = "tcp"
}

resource "aws_vpc_security_group_egress_rule" "api_todo" {
  security_group_id = aws_security_group.api.id
  description       = "Salida abierta: Upstash, Supabase, SSM Parameter Store, repositorios de paquetes."
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "-1"
}

# ---------------------------------------------------------------------------
# Instancia
# ---------------------------------------------------------------------------

resource "aws_key_pair" "api" {
  key_name   = "${var.project_name}-api-key"
  public_key = var.ssh_public_key
}

resource "aws_instance" "api" {
  ami           = var.ami_id
  instance_type = var.instance_type
  subnet_id     = var.subnet_id

  key_name               = aws_key_pair.api.key_name
  vpc_security_group_ids = [aws_security_group.api.id]
  iam_instance_profile   = aws_iam_instance_profile.api.name

  # IMDSv2 obligatorio: sin esto, cualquier SSRF en la app podria leer las
  # credenciales del rol de instancia desde el servicio de metadatos.
  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 2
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
    secret_prefix = local.secret_prefix
    secret_names  = join(" ", keys(local.secretos))
  })

  # Cambiar el user_data reemplaza la instancia. Es lo correcto: el bootstrap
  # solo corre en el primer boot, asi que un user_data nuevo sobre una instancia
  # vieja no tendria ningun efecto.
  user_data_replace_on_change = true

  # El instance profile puede existir antes que su policy. Sin esta espera, el
  # fetch-secrets.sh del primer boot puede correr sin permiso de leer Secrets
  # Manager y dejar el env file vacio.
  depends_on = [aws_iam_role_policy.api]

  lifecycle {
    # El parametro de SSM apunta siempre a la ultima AMI de AL2023. Sin esto,
    # cada apply posterior a una release de Amazon destruiria la instancia ya
    # configurada. Para actualizar la AMI a proposito: `terraform taint`.
    ignore_changes = [ami]
  }

  tags = {
    Name = "${var.project_name}-api"
  }
}

# ---------------------------------------------------------------------------
# Elastic IP
#
# IP fija que sobrevive al ciclo stop/start. Ademas da un DNS publico estable
# (ec2-<ip>.compute-1.amazonaws.com) que es lo que CloudFront usa como origin:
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
# o desde CI hasta la instancia. Existe porque ECR quedo fuera del alcance
# decidido y sin esto no hay ningun camino hacia la instancia mas que scp.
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
