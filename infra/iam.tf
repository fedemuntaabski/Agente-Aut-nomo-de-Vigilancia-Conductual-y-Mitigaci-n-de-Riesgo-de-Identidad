# ---------------------------------------------------------------------------
# Rol de instancia de la API.
#
# Permisos minimos: leer exactamente los 11 parametros SSM de secrets.tf y leer
# el bucket de deploy, mas la politica administrada de Session Manager (unica
# via de administracion: no hay SSH). Sin AdministratorAccess, sin wildcard de
# recurso en las politicas propias.
# ---------------------------------------------------------------------------

data "aws_iam_policy_document" "ec2_assume_role" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "api" {
  name               = "${var.project_name}-api-role"
  description        = "Rol de la instancia EC2 que corre la API de scoring."
  assume_role_policy = data.aws_iam_policy_document.ec2_assume_role.json
}

# La key administrada `aws/ssm` se crea recien cuando la cuenta guarda su primer
# parametro SecureString. El depends_on difiere la lectura hasta despues de que
# existan los parametros; sin el, este data source puede no encontrar nada en el
# primer apply de una cuenta nueva.
#
# Efecto colateral esperado: al depender de un recurso, el data source se
# resuelve en apply-time, asi que la policy de abajo figura como "known after
# apply" en el plan. No es un error.
data "aws_kms_alias" "ssm" {
  name = "alias/aws/ssm"

  depends_on = [aws_ssm_parameter.this]
}

data "aws_iam_policy_document" "api" {
  statement {
    sid    = "LeerParametrosDelProyecto"
    effect = "Allow"

    actions = [
      "ssm:GetParameter",
      "ssm:GetParameters",
    ]

    # Lista explicita de ARNs, no un prefijo con comodin: si manana alguien crea
    # otro parametro en la cuenta, esta instancia no lo alcanza.
    resources = [for p in aws_ssm_parameter.this : p.arn]
  }

  statement {
    sid     = "DescifrarParametrosSecureString"
    effect  = "Allow"
    actions = ["kms:Decrypt"]

    # Con la key por default este statement es tecnicamente redundante: la key
    # policy de `aws/ssm` ya concede kms:Decrypt a los principals de la cuenta
    # bajo condicion kms:ViaService, asi que `get-parameter --with-decryption`
    # funciona con solo el permiso de SSM. Se deja igual por dos razones: el
    # permiso queda explicito y auditable en vez de implicito en una key policy
    # que no controlamos, y si algun dia se pasa a una KMS key propia solo hay
    # que cambiar el data source de arriba.
    resources = [data.aws_kms_alias.ssm.target_key_arn]
  }

  statement {
    sid       = "LeerBucketDeDeploy"
    effect    = "Allow"
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.deploy.arn}/*"]
  }

  statement {
    sid       = "ListarBucketDeDeploy"
    effect    = "Allow"
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.deploy.arn]
  }
}

resource "aws_iam_role_policy" "api" {
  name   = "${var.project_name}-api-policy"
  role   = aws_iam_role.api.id
  policy = data.aws_iam_policy_document.api.json
}

# Session Manager / Run Command: el agente de SSM de AL2023 se registra con esta
# politica administrada. Reemplaza al SSH.
resource "aws_iam_role_policy_attachment" "ssm_core" {
  role       = aws_iam_role.api.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_instance_profile" "api" {
  name = "${var.project_name}-api-profile"
  role = aws_iam_role.api.name
}
