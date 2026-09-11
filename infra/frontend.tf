# ---------------------------------------------------------------------------
# Bucket del frontend.
#
# Privado de punta a punta: no es un bucket "website". El unico que puede leerlo
# es CloudFront, via Origin Access Control.
# ---------------------------------------------------------------------------

resource "aws_s3_bucket" "frontend" {
  bucket = "${var.project_name}-frontend-${data.aws_caller_identity.current.account_id}"

  tags = {
    Name = "${var.project_name}-frontend"
  }
}

resource "aws_s3_bucket_public_access_block" "frontend" {
  bucket = aws_s3_bucket.frontend.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "frontend" {
  bucket = aws_s3_bucket.frontend.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_cloudfront_origin_access_control" "frontend" {
  name                              = "${var.project_name}-frontend-oac"
  description                       = "OAC para que CloudFront lea el bucket privado del dashboard."
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

data "aws_iam_policy_document" "frontend_bucket" {
  statement {
    sid    = "SoloEstaDistribucionDeCloudFront"
    effect = "Allow"

    principals {
      type        = "Service"
      identifiers = ["cloudfront.amazonaws.com"]
    }

    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.frontend.arn}/*"]

    # Sin esta condicion, cualquier distribucion de CloudFront de cualquier
    # cuenta podria usar este bucket como origin.
    condition {
      test     = "StringEquals"
      variable = "AWS:SourceArn"
      values   = [aws_cloudfront_distribution.this.arn]
    }
  }
}

resource "aws_s3_bucket_policy" "frontend" {
  bucket = aws_s3_bucket.frontend.id
  policy = data.aws_iam_policy_document.frontend_bucket.json

  depends_on = [aws_s3_bucket_public_access_block.frontend]
}

# ---------------------------------------------------------------------------
# Politicas administradas de CloudFront, resueltas por nombre en vez de por el
# UUID hardcodeado.
# ---------------------------------------------------------------------------

data "aws_cloudfront_cache_policy" "optimized" {
  name = "Managed-CachingOptimized"
}

data "aws_cloudfront_cache_policy" "disabled" {
  name = "Managed-CachingDisabled"
}

data "aws_cloudfront_origin_request_policy" "all_viewer_except_host" {
  name = "Managed-AllViewerExceptHostHeader"
}

# ---------------------------------------------------------------------------
# Funcion que saca el prefijo /api antes de ir al origin EC2.
# ---------------------------------------------------------------------------

resource "aws_cloudfront_function" "strip_api_prefix" {
  name    = "${var.project_name}-strip-api-prefix"
  runtime = "cloudfront-js-2.0"
  comment = "Reescribe /api/<ruta> a /<ruta> para el origin de la API."
  publish = true
  code    = file("${path.module}/strip_api_prefix.js")
}

# ---------------------------------------------------------------------------
# Distribucion.
#
# Dos origins bajo un mismo dominio HTTPS:
#   /*      -> S3 con el build del dashboard
#   /api/*  -> EC2:8001 por HTTP
#
# El segundo origin es lo que evita el bloqueo por mixed content: el navegador
# solo habla HTTPS contra CloudFront, y el salto CloudFront -> EC2 en texto
# plano ocurre dentro de la red de AWS, fuera del alcance de la politica del
# navegador.
# ---------------------------------------------------------------------------

resource "aws_cloudfront_distribution" "this" {
  enabled             = true
  comment             = "${var.project_name}: dashboard + proxy a la API"
  default_root_object = "index.html"
  price_class         = "PriceClass_100" # Norteamerica y Europa: lo mas barato.

  origin {
    origin_id                = "s3-frontend"
    domain_name              = aws_s3_bucket.frontend.bucket_regional_domain_name
    origin_access_control_id = aws_cloudfront_origin_access_control.frontend.id
  }

  origin {
    origin_id = "ec2-api"

    # DNS publico de la Elastic IP, no la IP: CloudFront rechaza una direccion
    # IP literal como custom origin. Este nombre es estable mientras la EIP
    # exista, y sobrevive al ciclo stop/start de la instancia.
    domain_name = aws_eip.api.public_dns

    custom_origin_config {
      http_port              = var.api_port
      https_port             = 443 # Obligatorio por schema, no se usa.
      origin_protocol_policy = "http-only"
      origin_ssl_protocols   = ["TLSv1.2"]
      origin_read_timeout    = 60
    }
  }

  default_cache_behavior {
    target_origin_id       = "s3-frontend"
    viewer_protocol_policy = "redirect-to-https"
    allowed_methods        = ["GET", "HEAD", "OPTIONS"]
    cached_methods         = ["GET", "HEAD"]
    compress               = true
    cache_policy_id        = data.aws_cloudfront_cache_policy.optimized.id
  }

  ordered_cache_behavior {
    path_pattern           = "/api/*"
    target_origin_id       = "ec2-api"
    viewer_protocol_policy = "redirect-to-https"

    # Lista completa: el dashboard hace PUT (/config/*), POST (/auth/login,
    # /config/auditoria) y DELETE (/usuarios/{uid}).
    allowed_methods = ["GET", "HEAD", "OPTIONS", "PUT", "POST", "PATCH", "DELETE"]
    cached_methods  = ["GET", "HEAD"]
    compress        = true

    # Nada de cache: son respuestas de scoring en vivo. Y AllViewerExceptHostHeader
    # reenvia el header X-API-Key, las query strings y el body sin tocarlos.
    cache_policy_id          = data.aws_cloudfront_cache_policy.disabled.id
    origin_request_policy_id = data.aws_cloudfront_origin_request_policy.all_viewer_except_host.id

    function_association {
      event_type   = "viewer-request"
      function_arn = aws_cloudfront_function.strip_api_prefix.arn
    }
  }

  # El dashboard usa BrowserRouter: una recarga en /usuarios/abc pide esa clave
  # a S3, que no existe. Con OAC un objeto ausente devuelve 403, no 404, asi que
  # hay que mapear los dos a index.html y dejar que React resuelva la ruta.
  custom_error_response {
    error_code            = 403
    response_code         = 200
    response_page_path    = "/index.html"
    error_caching_min_ttl = 0
  }

  custom_error_response {
    error_code            = 404
    response_code         = 200
    response_page_path    = "/index.html"
    error_caching_min_ttl = 0
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  # Certificado compartido de CloudFront: da HTTPS sobre el dominio
  # *.cloudfront.net sin dominio propio ni ACM.
  viewer_certificate {
    cloudfront_default_certificate = true
    minimum_protocol_version       = "TLSv1"
  }

  tags = {
    Name = "${var.project_name}-cdn"
  }
}
