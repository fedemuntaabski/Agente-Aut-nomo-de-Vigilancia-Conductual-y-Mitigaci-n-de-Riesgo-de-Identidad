variable "aws_region" {
  description = "Region de AWS. CloudFront es global, pero el certificado default y el resto del stack viven aca."
  type        = string
  default     = "us-east-1"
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
    Tipo de instancia de la API. t3.micro entra en Free Tier pero tiene 1 GiB de
    RAM, y api/requirements.txt incluye TensorFlow: el user_data crea swap para
    compensar. Si el arranque muere por OOM igual, subir a "t3.small" (2 GiB).
    Familia t3 (x86) deliberada, no t4g/Graviton.
  EOT
  type        = string
  default     = "t3.micro"
}

variable "root_volume_gb" {
  description = "Tamano del disco raiz en GiB. TensorFlow + imagen Docker ocupan varios GB; 30 es el tope del Free Tier de EBS."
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
  description = "Puerto donde escucha uvicorn. Debe coincidir con el CMD de docker_config/Dockerfile.api."
  type        = number
  default     = 8001
}

variable "api_allowed_cidr" {
  description = <<-EOT
    CIDR que pueden llegar al puerto de la API directamente (sin pasar por
    CloudFront). Abierto por default porque el agente PEP corre fuera de AWS, en
    el host Windows del autor, con IP domestica dinamica. La barrera real es la
    agent key. Si la IP del host es fija, restringir aca.
  EOT
  type        = list(string)
  default     = ["0.0.0.0/0"]
}

variable "vpc_id" {
  description = "ID de la VPC default de la cuenta."
  type        = string
  # Obtenido manualmente desde la consola AWS — data source bloqueado por SCP,
  # ver docs/general/ para contexto (SCP de Organization deniega ec2:DescribeVpcs
  # al usuario pfi-terraform vía CLI/API; la consola web sí puede leerlo).
  default = "vpc-019acf1a7c76ca700"
}

variable "subnet_id" {
  description = "ID de una subnet default de la VPC, para la instancia de la API."
  type        = string
  # Obtenido manualmente desde la consola AWS — data source bloqueado por SCP,
  # ver docs/general/ para contexto (SCP de Organization deniega ec2:DescribeSubnets
  # al usuario pfi-terraform vía CLI/API; la consola web sí puede leerlo).
  default = "subnet-08286f33fc096f0ec"
}

variable "ami_id" {
  description = "AMI Amazon Linux 2023, x86_64, para la instancia de la API."
  type        = string
  # Obtenido manualmente desde la consola AWS — data source bloqueado por SCP,
  # ver docs/general/ para contexto (SCP de Organization deniega ssm:GetParameter
  # al usuario pfi-terraform vía CLI/API; la consola web sí puede leerlo).
  default = "ami-08be4b1b8afa29958"
}

# ---------------------------------------------------------------------------
# SSH — ambas obligatorias, sin default a proposito
# ---------------------------------------------------------------------------

variable "ssh_allowed_cidr" {
  description = "CIDR permitidos para SSH (puerto 22). Sin default: hay que declararlo en terraform.tfvars, que esta gitignoreado. Usar [\"TU_IP/32\"], nunca 0.0.0.0/0."
  type        = list(string)
}

variable "ssh_public_key" {
  description = "Clave publica SSH en formato OpenSSH (contenido de ~/.ssh/id_ed25519.pub). Es publica, pero igual va en terraform.tfvars para no versionarla."
  type        = string
}
