output "cloudfront_url" {
  description = "URL publica del dashboard. Es tambien el origen de las llamadas a /api/*."
  value       = "https://${aws_cloudfront_distribution.this.domain_name}"
}

output "cloudfront_distribution_id" {
  description = "ID de la distribucion. Hace falta para invalidar la cache tras cada deploy del frontend."
  value       = aws_cloudfront_distribution.this.id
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
  description = "Elastic IP de la API. Fija: sobrevive al ciclo stop/start."
  value       = aws_eip.api.public_ip
}

output "api_public_dns" {
  description = "DNS publico de la Elastic IP. Es lo que CloudFront usa como origin de /api/*."
  value       = aws_eip.api.public_dns
}

output "api_url_directa" {
  description = <<-EOT
    URL de la API sin pasar por CloudFront. Es la que va en el --api-url del
    agente PEP: el agente no es un navegador, asi que el HTTP en texto plano no
    lo bloquea nada. El dashboard NO debe usar esta URL.
  EOT
  value       = "http://${aws_eip.api.public_ip}:${var.api_port}"
}

output "url_health_ready" {
  description = "Probe de readiness: 200 si artefactos y Redis estan bien, 503 si no. Sin autenticacion."
  value       = "http://${aws_eip.api.public_ip}:${var.api_port}/health/ready"
}

output "comando_ssh" {
  description = "Conexion a la instancia (requiere la clave privada del par declarado en ssh_public_key)."
  value       = "ssh ec2-user@${aws_eip.api.public_ip}"
}

output "comando_prender" {
  description = "Prende la instancia sin tocar el state de Terraform. El proximo `terraform apply` la va a querer apagar de nuevo."
  value       = "aws ec2 start-instances --region ${var.aws_region} --instance-ids ${aws_instance.api.id}"
}

output "comando_apagar" {
  description = "Apaga la instancia sin tocar el state de Terraform."
  value       = "aws ec2 stop-instances --region ${var.aws_region} --instance-ids ${aws_instance.api.id}"
}

output "nombres_parametros" {
  description = "Paths de los parametros SecureString creados en SSM Parameter Store. Todos arrancan con un placeholder y hay que cargarlos a mano."
  value       = [for p in aws_ssm_parameter.this : p.name]
}
