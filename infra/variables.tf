variable "aws_region" {
  description = "Region de AWS. La unica que permite el SCP de la Organization es us-east-2 (us-east-1 devuelve explicit deny). CloudFront es global, pero el resto del stack vive aca."
  type        = string
  default     = "us-east-2"
}

variable "project_name" {
  description = "Prefijo para el nombre de todos los recursos. Solo minusculas, digitos y guiones (se usa en nombres de bucket S3)."
  type        = string
  default     = "pfi-ueba"

  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9-]{1,30}[a-z0-9]$", var.project_name))
    error_message = "project_name debe ser minusculas, digitos y guiones, entre 3 y 32 caracteres, sin empezar ni terminar en guion."
  }
}

variable "tags_comunes" {
  description = "Tags aplicados a todos los recursos via default_tags del provider."
  type        = map(string)
  default = {
    Proyecto  = "PFI-UEBA"
    Entorno   = "demo"
    ManagedBy = "terraform"
  }
}

# ---------------------------------------------------------------------------
# EC2 / API
# ---------------------------------------------------------------------------

variable "instance_type" {
  description = <<-EOT
    Tipo de instancia de la API. t3.small (2 GiB de RAM): api/requirements.txt
    incluye TensorFlow, que en 1 GiB (t3.micro) arranca muy lento y arriesga OOM
    aun con swap. Familia t3 (x86) deliberada, no t4g/Graviton.
  EOT
  type        = string
  default     = "t3.small"
}

variable "root_volume_gb" {
  description = "Tamano del disco raiz en GiB. El venv con TensorFlow ocupa varios GB; 30 es el tope del Free Tier de EBS."
  type        = number
  default     = 30
}

variable "swap_gb" {
  description = "Tamano del swapfile creado en el primer boot. Mitiga el OOM de TensorFlow en instancias de 1 GiB."
  type        = number
  default     = 2
}

variable "instancia_encendida" {
  description = <<-EOT
    Estado deseado de la instancia de la API. Default false: el stack se aplica
    con la instancia APAGADA para no pagar computo 24/7. Prender con
    `terraform apply -var="instancia_encendida=true"` o con el comando de AWS CLI
    que devuelve el output `comando_prender`.
  EOT
  type        = bool
  default     = false
}

variable "api_port" {
  description = "Puerto donde escucha uvicorn (unit systemd scoring-api). CloudFront lo alcanza por la prefix list del SG."
  type        = number
  default     = 8001
}

variable "vpc_id" {
  description = "ID de la VPC default de la cuenta EN us-east-2."
  type        = string
  # Obtenido manualmente desde la consola AWS — data source bloqueado por SCP,
  # ver docs/general/ para contexto (SCP de Organization deniega ec2:DescribeVpcs
  # al usuario pfi-terraform vía CLI/API; la consola web sí puede leerlo).
  default = "vpc-019acf1a7c76ca700"
}

variable "subnet_id" {
  description = "ID de una subnet default de la VPC (us-east-2), para la instancia de la API."
  type        = string
  # Obtenido manualmente desde la consola AWS — data source bloqueado por SCP,
  # ver docs/general/ para contexto (SCP de Organization deniega ec2:DescribeSubnets
  # al usuario pfi-terraform vía CLI/API; la consola web sí puede leerlo).
  default = "subnet-08286f33fc096f0ec"
}

variable "ami_id" {
  description = "AMI Amazon Linux 2023, x86_64, EN us-east-2, para la instancia de la API. Los IDs de vpc_id/subnet_id/ami_id son de us-east-2: en otra region no sirven."
  type        = string
  # Obtenido manualmente desde la consola AWS — data source bloqueado por SCP,
  # ver docs/general/ para contexto (SCP de Organization deniega ssm:GetParameter
  # al usuario pfi-terraform vía CLI/API; la consola web sí puede leerlo).
  default = "ami-08be4b1b8afa29958"
}

variable "cloudfront_habilitado" {
  description = <<-EOT
    Plan A (true): crea la distribucion de CloudFront y la politica del bucket del
    frontend, y deja entrar al :8001 solo a la prefix list de CloudFront. Plan B
    (false, default): la cuenta no pudo crear CloudFront (pendiente de verificacion
    con soporte de AWS); el dashboard y el proxy /api/* los sirve Caddy en la propia
    EC2 por 80/443. Con false un apply no intenta crear CloudFront.
  EOT
  type        = bool
  default     = false
}
