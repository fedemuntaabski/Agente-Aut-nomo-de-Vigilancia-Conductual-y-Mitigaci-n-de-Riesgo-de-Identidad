output "region" {
  description = "Region donde vive el stack (todos los comandos de abajo la incluyen)."
  value       = var.aws_region
}

output "cloudfront_url" {
  description = "URL publica del dashboard. Es tambien el origen de las llamadas a /api/*."
  value       = var.cloudfront_habilitado ? "https://${aws_cloudfront_distribution.this[0].domain_name}" : null
}

output "cloudfront_distribution_id" {
  description = "ID de la distribucion. Hace falta para invalidar la cache tras cada deploy del frontend. null con cloudfront_habilitado=false."
  value       = var.cloudfront_habilitado ? aws_cloudfront_distribution.this[0].id : null
}

output "url_api_agente" {
  description = <<-EOT
    Valor para el --api-url del agente PEP. Pasa por CloudFront (HTTPS, puerto
    443): desde la red de la facultad es lo unico que sale. No hay acceso
    directo a la EC2.
  EOT
  value       = var.cloudfront_habilitado ? "https://${aws_cloudfront_distribution.this[0].domain_name}/api" : null
}

output "url_health_ready" {
  description = "Probe de readiness por CloudFront: 200 si artefactos y Redis estan bien, 503 si no. Sin autenticacion."
  value       = var.cloudfront_habilitado ? "https://${aws_cloudfront_distribution.this[0].domain_name}/api/health/ready" : null
}

output "dominio_sslip" {
  description = "Plan B: nombre sslip.io de la Elastic IP (<ip-con-guiones>.sslip.io). Es el dominio del certificado de Caddy."
  value       = "${replace(aws_eip.api.public_ip, ".", "-")}.sslip.io"
}

output "url_api_agente_plan_b" {
  description = "Plan B: valor para el --api-url del agente PEP (HTTPS 443 contra Caddy, que quita el prefijo /api)."
  value       = "https://${replace(aws_eip.api.public_ip, ".", "-")}.sslip.io/api"
}

output "frontend_bucket" {
  description = "Bucket donde va el contenido de frontend/dist."
  value       = aws_s3_bucket.frontend.bucket
}

output "deploy_bucket" {
  description = "Bucket para llevar codigo y artefactos del modelo hasta la instancia."
  value       = aws_s3_bucket.deploy.bucket
}

output "valor_vite_api_url" {
  description = <<-EOT
    Valor que debe tomar VITE_API_URL al buildear el frontend. Es una ruta
    relativa a proposito: el dashboard queda same-origin con CloudFront y el
    navegador no bloquea las llamadas por mixed content.
  EOT
  value       = "/api"
}

output "api_instance_id" {
  description = "ID de la instancia de la API."
  value       = aws_instance.api.id
}

output "api_public_ip" {
  description = "Elastic IP de la API. Fija: sobrevive al ciclo stop/start. No es alcanzable directamente (el SG solo admite a CloudFront)."
  value       = aws_eip.api.public_ip
}

output "api_public_dns" {
  description = "DNS publico de la Elastic IP. Es lo que CloudFront usa como origin de /api/*."
  value       = aws_eip.api.public_dns
}

output "comando_estado" {
  description = "Estado de la instancia (running / stopped). Solo lectura."
  value       = "aws ec2 describe-instances --region ${var.aws_region} --instance-ids ${aws_instance.api.id} --query \"Reservations[].Instances[].State.Name\" --output text"
}

output "comando_prender" {
  description = "Prende la instancia sin tocar el state de Terraform. El proximo `terraform apply` la va a querer apagar de nuevo."
  value       = "aws ec2 start-instances --region ${var.aws_region} --instance-ids ${aws_instance.api.id}"
}

output "comando_apagar" {
  description = "Apaga la instancia sin tocar el state de Terraform."
  value       = "aws ec2 stop-instances --region ${var.aws_region} --instance-ids ${aws_instance.api.id}"
}

output "comando_sesion" {
  description = "Abre una shell en la instancia por Session Manager (no hay SSH). Requiere el plugin de Session Manager para el AWS CLI y la instancia encendida."
  value       = "aws ssm start-session --region ${var.aws_region} --target ${aws_instance.api.id}"
}

output "nombres_parametros" {
  description = "Paths de los parametros SecureString creados en SSM Parameter Store. Todos arrancan con un placeholder y hay que cargarlos a mano."
  value       = [for p in aws_ssm_parameter.this : p.name]
}
