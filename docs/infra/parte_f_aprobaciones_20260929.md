# Parte F — pedido de aprobación de comandos (solo lectura)

Para la revisión de `infra/`, necesito mirar la cuenta AWS real. Todos los comandos de abajo **solo leen**: no crean, no modifican, no prenden, no apagan ni borran nada, y ninguno muestra el valor de un secreto. Cada uno usa `--profile pfi`.

Respondé en el chat con **el número de cada comando que aprobás** (ej.: "apruebo 1, 2, 3, 5, 6, 7 y el plan A"). Lo que no apruebes queda como "no ejecutado" en el informe.

## Por qué hace falta

Leyendo el `terraform.tfstate` local (sin imprimir secretos) vi tres cosas que solo se pueden confirmar mirando la cuenta:

1. Los recursos figuran en la región **us-east-2**, pero el código y el README dicen **us-east-1**.
2. El state **no tiene** la distribución de CloudFront: el `apply` parece haber quedado a medias. Sin CloudFront no hay HTTPS por el puerto 443, que es lo único que anda desde la facultad.
3. El state dice que la instancia EC2 está `running` en un atributo y `stopped` en otro. Necesito saber si hay algo prendido costando plata.

## A) Cómputo y cuenta

| # | Comando | Qué me dice |
|---|---|---|
| 1 | `aws sts get-caller-identity --profile pfi` | Con qué cuenta y usuario estoy consultando. |
| 2 | `aws ec2 describe-instances --region us-east-2 --profile pfi --query "Reservations[].Instances[].{Id:InstanceId,Estado:State.Name,Tipo:InstanceType,Lanzada:LaunchTime}" --output table` | Si la EC2 está `running` o `stopped`. Si está prendida, te aviso en MAYÚSCULAS. No la apago yo. |
| 3 | `aws ec2 describe-addresses --region us-east-2 --profile pfi --query "Addresses[].{Ip:PublicIp,Asociada:AssociationId,Instancia:InstanceId}" --output table` | La Elastic IP. Cuesta unos USD 3.60/mes aunque la instancia esté apagada. |
| 4 | `aws ec2 describe-instances --region us-east-1 --profile pfi --query "Reservations[].Instances[].{Id:InstanceId,Estado:State.Name}" --output table` | Si quedó algo suelto en us-east-1 (la región que dice el código). |

## B) CloudFront, buckets, secretos (solo nombres) y presupuesto

| # | Comando | Qué me dice |
|---|---|---|
| 5 | `aws cloudfront list-distributions --profile pfi --query "DistributionList.Items[].{Id:Id,Dominio:DomainName,Estado:Status}" --output table` | Si existe o no la distribución que falta en el state. |
| 6 | `aws s3api get-public-access-block --bucket pfi-ueba-frontend-996918499646 --profile pfi` y lo mismo con `--bucket pfi-ueba-deploy-996918499646` | Que los dos buckets sigan con el acceso público bloqueado. |
| 7 | `aws ssm describe-parameters --region us-east-2 --profile pfi --query "Parameters[].{Nombre:Name,Version:Version,Tipo:Type}" --output table` | Solo nombres y número de versión. **Sin valores, sin `--with-decryption`.** Versión mayor a 1 = ya cargaste un valor real. |
| 8 | `aws budgets describe-budgets --account-id 996918499646 --profile pfi --query "Budgets[].{Nombre:BudgetName,Limite:BudgetLimit}" --output table` | Si ya hay una alarma de costo creada en la cuenta. |

## C) Drift (elegí UNA opción o ninguna)

`terraform plan` no escribe nada ni cambia el state; hace lecturas contra la cuenta y muestra qué crearía, cambiaría o destruiría. Nunca corro `apply`. Uso `-lock=false` para no tocar el lock.

| Opción | Comando | Para qué |
|---|---|---|
| **A** | `cd infra` y `TF_VAR_aws_region=us-east-2 terraform plan -input=false -lock=false` | Ver el estado real de lo desplegado. Debería mostrar la distribución de CloudFront como "a crear". |
| **B** | `cd infra` y `terraform plan -input=false -lock=false` | Ver qué pasaría si alguien corre el plan tal cual está el código hoy (región us-east-1): posible recreación de todo o error por el SCP. |
| **C** | Ninguno | La sección de drift del informe queda como "no ejecutado". |

Mi recomendación: 1 a 8 y la opción A. La opción B es útil para probar que el desajuste de región es un problema real, pero no es imprescindible.

## Lo que no voy a hacer, aunque me lo apruebes

`terraform apply`, `destroy`, `import`, `taint`, cualquier `state` que modifique, `aws ssm get-parameter --with-decryption`, y cualquier `start/stop/create/put/delete/terminate` de AWS.
