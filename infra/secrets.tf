# ---------------------------------------------------------------------------
# SSM Parameter Store (SecureString)
#
# Un parametro por credencial. Terraform crea el CONTENEDOR con un valor
# placeholder; los valores reales los carga el autor despues, por consola de AWS
# o por CLI (ver infra/README.md). Ningun valor real entra jamas a un .tf ni al
# state versionado.
#
# Por que Parameter Store y no Secrets Manager: Secrets Manager cobra USD 0.40
# por secreto por mes (USD 4.40/mes por estos 11), y Parameter Store en tier
# Standard es gratis hasta 10.000 parametros de 4 KB. Este proyecto usa 11 de
# pocos bytes. Se pierden rotacion automatica, replicacion cross-region y
# politicas de recurso por secreto: nada de eso se usa aca.
#
# El nombre de cada parametro es "/<project_name>/<VARIABLE>", donde <VARIABLE>
# es exactamente el nombre de la variable de entorno que consume la API. El
# script fetch-secrets.sh del user_data se apoya en esa convencion para armar el
# env file sin una tabla de mapeo aparte.
# ---------------------------------------------------------------------------

locals {
  # SSM exige barra inicial para nombres jerarquicos: sin ella solo admite
  # nombres de un nivel, sin barras. Secrets Manager no la pedia.
  secret_prefix = "/${var.project_name}"

  # Clave = nombre exacto de la variable de entorno que lee la API.
  secretos = {
    SUPABASE_DB_URL    = "Cadena de conexion SQLAlchemy a Postgres (Supabase). Sin esto el historial queda deshabilitado en silencio."
    REDIS_URL          = "Cadena de conexion a Redis (Upstash), formato rediss://. Fuente de verdad operativa del scoring."
    SCORING_API_KEY    = "API key del tier dashboard (lectura + 3 rutas de escritura)."
    SCORING_ADMIN_KEY  = "API key del tier admin. Es superset de las demas: sin ella configurada la API queda fail-open."
    ADMIN_PASSWORD     = "Password del usuario admin en POST /auth/login."
    OPERADOR_PASSWORD  = "Password del usuario operador en POST /auth/login."
    SMTP_USER          = "Usuario SMTP para la accion de enforcement notificar_admin."
    SMTP_PASSWORD      = "App Password de Gmail para SMTP. Nunca la password de la cuenta."
    GEMINI_API_KEY     = "API key de Gemini, usada por el modulo de notificaciones."
    HMAC_SECRET_KEY    = "Clave del modulo api/app/security/hmac_integrity.py (hoy NO integrado)."
    ANONYMIZATION_SALT = "Salt del modulo api/app/security/anonymization.py (hoy NO integrado)."
  }
}

resource "aws_ssm_parameter" "this" {
  for_each = local.secretos

  name        = "${local.secret_prefix}/${each.key}"
  description = each.value
  type        = "SecureString"

  # Explicito: Standard es el tier gratuito. Advanced cobra por parametro.
  tier = "Standard"

  # Sin key_id: se usa la key administrada por AWS `alias/aws/ssm`, que no
  # cuesta nada. Una KMS key propia serian USD 1/mes y se comeria buena parte
  # del ahorro de haber dejado Secrets Manager.

  # Placeholder deliberado. El valor real NO se gestiona desde Terraform.
  value = "PLACEHOLDER_CARGAR_MANUALMENTE"

  lifecycle {
    # Critico: sin esto, cada `terraform apply` posterior pisaria el valor real
    # que el autor cargo por consola y volveria a dejar el placeholder.
    ignore_changes = [value]
  }
}
