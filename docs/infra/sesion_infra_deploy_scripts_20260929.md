# Sesión infra-deploy-scripts — 2026-09-29

Rama: `feature/infra-deploy-scripts` (creada desde `feature/infra-deploy-v1`, HEAD 31593f6). Sin commit ni push.
Insumos: `docs/infra/sesion_infra_deploy_v1_20260929.md` (sección 5), `infra/user_data.sh.tftpl`, `infra/README.md`, `api/app/scoring/artifacts.py`.
**Nada se ejecutó contra AWS** salvo el único `terraform plan` (lecturas, aprobado). Los `.ps1` se probaron solo en `-DryRun`; el helper de ejecución se probó con comandos locales (`aws --version`, un subcomando inválido que falla al parsear, `cmd`, `python`).

**Rama base.** `feature/infra-deploy-v1` tenía 2 commits (708442f y 31593f6), no los 3 propuestos; el diff acumulado eran los mismos 18 archivos de la sesión anterior, así que no faltaba contenido. El autor aprobó crear la rama desde ahí.

---

## 0. Alertas

- Ningún recurso prendido por esta sesión: no se corrió ningún comando que modifique la cuenta. (El estado conocido de la sesión anterior: EC2 `stopped`.)
- Ningún secreto impreso. La clave de `frontend/.env` solo se compara dentro de los scripts, que imprimen "encontrada"/"no encontrada".
- **Corrección a la premisa del plan de contingencia** (sección 6, pregunta 3): cambiar `key_name` de una `aws_instance` **fuerza su reemplazo**; "abrir el 22 con un key pair sin reemplazar la instancia" no se puede. El runbook documenta las alternativas.

---

## 1. Parte 1 — Ajustes al `user_data` y resumen del plan

| Cambio | Archivo | Detalle |
|---|---|---|
| Se quita `SCORING_CORS_ORIGINS=` (vacío) del `config.env` | `infra/user_data.sh.tftpl` | El default está en `api/app/scoring/main.py:115`: `os.getenv("SCORING_CORS_ORIGINS", "http://localhost:5173")`. Con el proxy same-origin de CloudFront el navegador nunca hace una petición cross-origin, así que CORS no interviene; el default solo admite un origen local inocuo. Comentario en el template explicando el porqué. |
| `http_put_response_hop_limit = 1` | `infra/main.tf` | Sin contenedores no hace falta 2. |

`terraform fmt -check -recursive` OK · `terraform validate` OK · **un** `terraform plan -input=false -lock=false` (`AWS_PROFILE=pfi`, us-east-2): **`Plan: 7 to add, 1 to change, 6 to destroy`**, idéntico a la sesión anterior.

| Acción | Recursos |
|---|---|
| Crea | `aws_cloudfront_distribution.this`, `aws_cloudfront_function.spa_rewrite`, `aws_s3_bucket_policy.frontend`, `aws_iam_role_policy_attachment.ssm_core` (+ las 3 recreaciones) |
| Reemplaza | `aws_instance.api` (causa: `user_data`), `aws_eip_association.api`, `aws_ec2_instance_state.api` |
| Cambia en el lugar | `aws_vpc_security_group_egress_rule.api_todo` (solo `description`) |
| Destruye | `aws_key_pair.api`, `aws_vpc_security_group_ingress_rule.api_ssh[...]`, `aws_vpc_security_group_ingress_rule.api_app[...]` (más los 3 reemplazos) |

**No aparecen en el plan**: `aws_eip.api`, los dos buckets S3 (ni su bloqueo público ni el cifrado) ni los 11 `aws_ssm_parameter`. El `hop_limit` figura como `2 -> 1` dentro del reemplazo de la instancia. El próximo `apply` **reemplaza la EC2**.

---

## 2. Parte 2 — Frontend sin trampas de shell (`frontend/.env.aws`)

- `frontend/.env.aws` (versionado, sin secretos): `VITE_API_URL=/api` y `VITE_SCORING_ADMIN_KEY=` (vacía).
- El `.gitignore` raíz ignora `.env.*`; se agregó `!.env.aws` a `frontend/.gitignore` (una regla más profunda gana). Comprobado: `git status` lo muestra como archivo nuevo (`??`).
- **Verificación en la documentación/código de la versión instalada** (Vite 8.1.5, `node_modules/vite/dist/node/chunks/node.js`, función `loadEnv`): lee `.env`, `.env.local`, `.env.[mode]`, `.env.[mode].local` en ese orden y los fusiona con `Object.fromEntries`, donde **el último gana** (incluso con valor vacío); solo `process.env` los pisa. Por eso `.env.aws` gana sobre `.env`.
- **Prueba real, desde PowerShell, sin variables de entorno `VITE_*` seteadas** (0 variables al momento de la prueba): `npm run build -- --mode aws` → exit 0.

| Chequeo sobre `dist/` (4 archivos) | Resultado |
|---|---|
| La clave de `frontend/.env` aparece | **no encontrado** |
| `"/api"` aparece | **encontrado** |
| Rutas de disco (unidad `X:/` o `X:\`) | **0** (la regex se validó: detecta `` `E:/Git/api` `` del bundle malo de la sesión anterior) |

No se volvió al truco de `MSYS_NO_PATHCONV`. No se modificó `frontend/.env`. `desplegar_frontend.ps1` repite estos tres chequeos antes de subir.

---

## 3. Parte 3 — Scripts (`infra/deploy/`)

Criterios cumplidos: PowerShell 5.1/7 (probado solo en 5.1) del lado local y bash del lado de la EC2; `-DryRun` en todos los `.ps1`; `-PerfilAws` (alias `Profile`, default `pfi`) y `-Region` (default `us-east-2`) por parámetro; sin `terraform output`; instancia por tag, buckets con el id de cuenta (`sts get-caller-identity`), CloudFront por `comment`; mensajes en castellano; cortan ante el primer error; ninguno imprime secretos; el contenido a subir se chequea contra `.env*`/`*.tfstate*`. Los `.ps1` van en UTF-8 con BOM y CRLF (Windows PowerShell 5.1 lee un archivo sin BOM como ANSI y rompe las tildes).

### 3.1 Tabla de scripts

| Script | Qué hace | Parámetros propios |
|---|---|---|
| `_comun.ps1` | Funciones compartidas: `Invoke-Aws`, `Invoke-Nativo` (con `System.Diagnostics.Process`, no `2>`), `Get-InstanciaId` (tags `Name=pfi-ueba-api` + `Proyecto=PFI-UEBA`; falla si hay 0 o >1), `Get-Distribucion` (por `comment`), `Esperar-SsmOnline`, `Invoke-SsmComando` (JSON de `--parameters` en archivo temporal UTF-8 sin BOM), `Assert-ArchivosPermitidos`. | — |
| `empaquetar_api.ps1` | Aborta si hay cambios sin commitear en `api/`, `scripts/_audit_common.py`, `scripts/_score_common.py`. `git archive` de HEAD de solo esas rutas; copia los 9 artefactos obligatorios de `artifacts.py` (más opcionales si existen) con las mismas rutas relativas; `SHA256SUMS`, `requirements.sha256`, `manifest.json`; `tar.gz` y su `.sha256`; sube a `s3://pfi-ueba-deploy-<cuenta>/releases/<id>/` junto con `instalar_release.sh`. Imprime el id (`yyyyMMdd-HHmmss-<commit7>`). | `-SoloLocal`, `-DirSalida` |
| `instalar_release.sh` | (En la EC2, root, vía SSM.) Baja y verifica el tar; extrae a `/opt/scoring/releases/<id>`; verifica `SHA256SUMS`; crea/actualiza el venv **solo si cambió el hash de requirements** (`pip install --no-cache-dir`, con `TMPDIR` en disco porque `/tmp` es tmpfs); `chown scoring`; symlink `current` atómico; reinicia `scoring-api`; espera `/health/ready` en `127.0.0.1:8001` (default 10 min); si falla vuelve al symlink anterior, reinicia, borra la release fallida y sale con error; conserva las 2 últimas. Filtra credenciales del `journalctl` que imprime. | args: `<id> <bucket> [region] [minutos]` |
| `desplegar_api.ps1` | Exige `running` (si no, lo dice y sale; no la prende) y SSM Online; manda `instalar_release.sh` con `send-command` (`AWS-RunShellScript`, `executionTimeout` 3600 s); sondea `get-command-invocation` y muestra la salida. Valida el formato del id. | `-Release` (obligatorio), `-MinutosSalud`, `-TimeoutEjecucionSeg` |
| `desplegar_frontend.ps1` | `npm run build -- --mode aws`; los 3 chequeos de la Parte 2; chequeo de archivos prohibidos; `s3 sync --delete`; invalidación de CloudFront (si la distribución no existe, sincroniza y avisa). | `-SaltarBuild` |
| `prender.ps1` | `start-instances`; espera `running` y SSM Online; espera `/health/ready` por CloudFront si existe o por SSM (`curl` a localhost) si no; imprime URL del dashboard y del agente (`https://<cloudfront>/api`); **siempre** termina con el aviso grande "LA INSTANCIA QUEDÓ PRENDIDA…". | `-MinutosSalud` |
| `apagar.ps1` | `stop-instances`; espera `stopped`; relee el estado para confirmar; recuerda que EIP y EBS siguen cobrando (~USD 6/mes). | — |
| `estado.ps1` | Estado de la instancia, SSM, distribución de CloudFront y release activa (`readlink -f /opt/scoring/current` por SSM, solo si `running` y Online). Solo lectura. | — |
| `verificar_bootstrap.ps1` | Por SSM: `/etc/scoring/.bootstrap-ok`, `python3.11`, usuario `scoring`, unit `enabled`. Si SSM no ve la instancia: lo reporta como probable bloqueo del SCP y remite al plan de contingencia del runbook. | `-EsperaSsmMin` |

### 3.2 Salida de `-DryRun` (Windows PowerShell 5.1)

Todos terminaron con exit 0 y **todas las llamadas AWS salieron como `[DRY-RUN]`** (ninguna se ejecutó). Con `<ACCOUNT_ID>`, `<INSTANCE_ID>` y `<DISTRIBUTION_ID>` como marcadores.

`desplegar_api.ps1 -Release 20260929-150131-31593f6 -DryRun`:

```
=== Desplegar la API: release 20260929-150131-31593f6 ===
[DRY-RUN] aws --profile pfi --region us-east-2 sts get-caller-identity --query Account --output text
[DRY-RUN] aws --profile pfi --region us-east-2 ec2 describe-instances --filters Name=tag:Name,Values=pfi-ueba-api Name=tag:Proyecto,Values=PFI-UEBA Name=instance-state-name,Values=pending,running,stopping,stopped --query "Reservations[].Instances[].InstanceId" --output text
    Instancia: <INSTANCE_ID>   Bucket: pfi-ueba-deploy-<ACCOUNT_ID>
[DRY-RUN] aws ... ec2 describe-instances --instance-ids "<INSTANCE_ID>" --query "Reservations[0].Instances[0].State.Name" --output text
[DRY-RUN] aws ... ssm describe-instance-information --filters "Key=InstanceIds,Values=<INSTANCE_ID>" --query "InstanceInformationList[0].PingStatus" --output text
[DRY-RUN] comandos que se enviarian a la instancia:
            aws s3 cp s3://pfi-ueba-deploy-<ACCOUNT_ID>/releases/20260929-150131-31593f6/instalar_release.sh /tmp/instalar_release.sh --region us-east-2 --only-show-errors && bash /tmp/instalar_release.sh 20260929-150131-31593f6 pfi-ueba-deploy-<ACCOUNT_ID> us-east-2 10
[DRY-RUN] aws ... ssm send-command --instance-ids "<INSTANCE_ID>" --document-name AWS-RunShellScript --comment "pfi-ueba desplegar_api 20260929-150131-31593f6" --timeout-seconds 120 --parameters file://C:/Users/FEDE/AppData/Local/Temp/tmpD670.tmp --query Command.CommandId --output text
[DRY-RUN] aws ... ssm get-command-invocation --command-id "<COMMAND_ID>" --instance-id "<INSTANCE_ID>"
```

`empaquetar_api.ps1 -DryRun` (arma la release en local de verdad; solo la subida se imprime):

```
    Commit: 31593f6f695e6784784fd9ff12dac5f51d7d5d16
    Release: 20260929-150150-31593f6
[OK]    Codigo extraido del commit.
[OK]    Artefactos copiados: 12 (9 obligatorios).
[OK]    Sin .env ni tfstate en la release.
[OK]    release.tar.gz: 1.97 MB, sha256 88492d8e0177...
[DRY-RUN] aws ... sts get-caller-identity --query Account --output text
    Destino: s3://pfi-ueba-deploy-<ACCOUNT_ID>/releases/20260929-150150-31593f6/
[DRY-RUN] aws ... s3 cp <...>\release.tar.gz "s3://pfi-ueba-deploy-<ACCOUNT_ID>/releases/<id>/release.tar.gz" --only-show-errors
[DRY-RUN] aws ... s3 cp <...>\release.tar.gz.sha256 "s3://.../release.tar.gz.sha256" --only-show-errors
[DRY-RUN] aws ... s3 cp <...>\infra\deploy\instalar_release.sh "s3://.../instalar_release.sh" --only-show-errors
```

`desplegar_frontend.ps1 -DryRun` (el build y los chequeos son locales y corren de verdad): build OK; clave no encontrada; `/api` encontrado; 0 rutas de disco; luego `s3 sync <dist> "s3://pfi-ueba-frontend-<ACCOUNT_ID>/" --delete`, `cloudfront list-distributions --query "DistributionList.Items[?Comment=='pfi-ueba: dashboard + proxy a la API'].[Id,DomainName]"` y `cloudfront create-invalidation --distribution-id "<DISTRIBUTION_ID>" --paths "/*"`.

`prender.ps1 -DryRun`: `describe-instances` (por tags) → `start-instances` → `ec2 wait instance-running` → `ssm describe-instance-information` → `cloudfront list-distributions` → salud (por CloudFront o por SSM) → URLs y el banner "LA INSTANCIA QUEDÓ PRENDIDA: cobra mientras esté así. Apagala con apagar.ps1".
`apagar.ps1 -DryRun`: `stop-instances` → `ec2 wait instance-stopped` → `describe-instances` (releer estado) → recordatorio de EIP + EBS.
`estado.ps1 -DryRun`: `describe-instances`, `ssm describe-instance-information`, `cloudfront list-distributions`, y el comando SSM `readlink -f /opt/scoring/current`.
`verificar_bootstrap.ps1 -DryRun`: los 4 comandos de shell que enviaría por SSM (`.bootstrap-ok`, `python3.11`, `id scoring`, `systemctl is-enabled scoring-api`).

### 3.3 Pruebas adicionales (locales)

- Análisis sintáctico de los 8 `.ps1` con el parser de PowerShell 5.1: 0 errores.
- **Ida y vuelta de argumentos** por `Invoke-Nativo` (8 casos con espacios, comillas, barras finales y vacío, incluida la consulta JMESPath de CloudFront y `file://C:/...`): los 8 llegan idénticos. **Esta prueba encontró un error real**: la primera versión de la función de escape no escapaba comillas ni barras finales; se corrigió antes de seguir.
- `Invoke-Aws` real (sin red): con un subcomando inválido lanza una excepción con el mensaje limpio de aws (código 252); `Invoke-Nativo` devuelve stdout, stderr y código por separado (`cmd` con exit 3).
- `empaquetar_api.ps1` aborta si hay un archivo sin commitear en `api/` (probado con un archivo temporal, ya borrado); `desplegar_api.ps1` rechaza un id de release con formato inválido (evita inyección en el comando SSM); `Assert-ArchivosPermitidos` deja pasar `.env.example` y aborta ante `.env` y `*.tfstate*`.
- `bash -n infra/deploy/instalar_release.sh`: OK. **`shellcheck` no está instalado** (no se instaló nada); tampoco hay `pwsh` (PowerShell 7 no se probó).

### 3.4 Contenido del `release.tar.gz` de prueba (`empaquetar_api.ps1 -SoloLocal`, real)

Release `20260929-150131-31593f6`: `release.tar.gz` 2 067 024 bytes (1.97 MB), 67 archivos, sha256 `df120be59841…` (coincide con `sha256sum`). Búsqueda de `.env*`, `tfstate`, `.pem`, `__pycache__`, `.git`: **la única coincidencia es `api/.env.example`** (plantilla versionada, permitida).

```
manifest.json, requirements.sha256, SHA256SUMS                     (metadatos de la release)
scripts/_audit_common.py, scripts/_score_common.py                 (helpers que artifacts.py importa)
scripts/models/  isolation_forest.joblib 1 841 848 · lstm_autoencoder.keras 874 373 · lstm_threshold.pkl 116
                 lstm_split_users.pkl 41 260 (opcional) · isoforest_test_results.parquet 121 852 (opc.)
                 lstm_test_results.parquet 375 253 (opc.)
data/feature/    scaler_isoforest.pkl 858 · scaler_lstm.pkl 641 · type_encoding.pkl 943
models/score_hibrido/  config_score_hibrido.json 514 · iso_train_reference.pkl 392 544
                       lstm_user_mean_error_train_reference.pkl 1 454
api/             50 archivos: requirements.txt, .env.example, app/scoring/ (24 archivos .py + sql/001-009),
                 app/security/, security/crypto.py, app/__init__.py, app/utils/__init__.py, tests/ (10)
```

Son los 9 artefactos obligatorios de `artifacts.py:37-49` más 3 opcionales presentes localmente. La release incluye `api/tests` y los módulos de seguridad no integrados (≈ 100 KB): no hacen falta en la EC2 pero tampoco molestan (ver pregunta 6).

---

## 4. Parte 4 — Permisos por script (para que el autor los contraste)

No se modificó IAM. No se sabe qué permisos tiene `pfi-terraform` ni qué niega el SCP (que ya niega, por ejemplo, `ec2:DescribeInstances` en us-east-1).

| Script | Acciones de AWS que usa |
|---|---|
| `empaquetar_api.ps1` (sin `-SoloLocal`) | `sts:GetCallerIdentity`; `s3:PutObject` sobre `pfi-ueba-deploy-<cuenta>/releases/*` |
| `desplegar_api.ps1` | `sts:GetCallerIdentity`; `ec2:DescribeInstances`; `ssm:DescribeInstanceInformation`; `ssm:SendCommand` (documento `AWS-RunShellScript` + la instancia); `ssm:GetCommandInvocation` |
| `desplegar_frontend.ps1` | `sts:GetCallerIdentity`; `s3:ListBucket`, `s3:PutObject`, `s3:DeleteObject` sobre `pfi-ueba-frontend-<cuenta>` (`sync --delete`); `cloudfront:ListDistributions`; `cloudfront:CreateInvalidation` |
| `prender.ps1` | `ec2:DescribeInstances` (también lo usa `ec2 wait`); `ec2:StartInstances`; `ssm:DescribeInstanceInformation`; `cloudfront:ListDistributions`; y, si no hay CloudFront, `ssm:SendCommand` + `ssm:GetCommandInvocation` |
| `apagar.ps1` | `ec2:DescribeInstances`; `ec2:StopInstances` |
| `estado.ps1` | `ec2:DescribeInstances`; `ssm:DescribeInstanceInformation`; `cloudfront:ListDistributions`; `ssm:SendCommand` + `ssm:GetCommandInvocation` |
| `verificar_bootstrap.ps1` | `ec2:DescribeInstances`; `ssm:DescribeInstanceInformation`; `ssm:SendCommand` + `ssm:GetCommandInvocation` |

**Lado instancia** (rol `pfi-ueba-api-role`, ya definido en `iam.tf`): `s3:GetObject` y `s3:ListBucket` sobre el bucket de deploy (lo usa `instalar_release.sh`), `ssm:GetParameter(s)` sobre los 11 parámetros, `kms:Decrypt` sobre `alias/aws/ssm` y la política administrada `AmazonSSMManagedInstanceCore`.

---

## 5. Parte 5 — Runbook

`docs/infra/runbook_demo.md`: primer apply (una sola vez, con `-var instancia_encendida=true`; CloudFront va a fallar hasta que responda soporte y es lo esperado; `verificar_bootstrap.ps1`; empaquetar y desplegar; salud; apagar; cuando soporte habilite CloudFront, `apply` de nuevo y `desplegar_frontend.ps1`), plan de contingencia si SSM no ve la instancia, una semana antes / el día anterior / el día de la demo, chequeos previos, cómo apuntar el agente (`--api-url https://<cloudfront>/api` + `SCORING_AGENT_KEY`), plan B local con los comandos de `DEMO.md` y `docs/scripts/hallazgos_scripts_2.md`, cierre y "apagar y verificar siempre".

Dato relevante para el día de la demo (está en el runbook): `POST /usuarios/{uid}/reset` exige `SCORING_ADMIN_KEY`, que la agent key no satisface (caveat ya documentado en `CLAUDE.md`), así que el reset hay que hacerlo con la admin key desde otro cliente.

---

## 6. Preguntas abiertas

1. **Sin `shellcheck` ni `pwsh`.** `instalar_release.sh` solo pasó `bash -n`; los `.ps1` solo se probaron en Windows PowerShell 5.1. ¿Instalamos `shellcheck` y probamos PowerShell 7 antes del primer despliegue?
2. **La ruta real contra AWS no se probó.** No se ejercitó `ssm send-command`, `get-command-invocation`, `ec2 wait`, `s3 sync` ni `create-invalidation`. Puntos que solo se verán con AWS real: que el CLI acepte `--parameters file://C:/…` en Windows; que `--timeout-seconds 120` (plazo de entrega del comando) alcance; el tiempo del `pip install` de TensorFlow en la instancia.
3. **Premisa del key pair.** El plan de contingencia pedido ("abrir el 22 con un key pair, sin reemplazar la instancia") no es posible: `key_name` fuerza el reemplazo. En el runbook quedaron dos caminos (A: agregar key pair + regla 22 en Terraform y aceptar otro reemplazo, barato mientras la instancia esté vacía; B: regla de SG por consola + EC2 Instance Connect, sin key pair, sujeto a permisos/SCP no verificados). ¿Cuál preferís?
4. **Límites del rollback.** `instalar_release.sh` vuelve al symlink anterior pero **no revierte el venv**: si una release cambia `requirements.txt` y falla, el venv ya tiene las dependencias nuevas. Y el primer despliegue no tiene release anterior a la cual volver (detiene `scoring-api`).
5. **`/tmp` en la EC2.** En AL2023 `/tmp` es tmpfs (RAM): `instalar_release.sh` mueve `TMPDIR` de `pip` a `/var/tmp` para no llenar la memoria con las ruedas de TensorFlow. No se probó en una instancia real.
6. **Contenido de la release.** Incluye `api/tests` y los módulos de seguridad no integrados (≈ 100 KB) y `pytest`/`httpx` se instalan en el venv porque están en `requirements.txt`. ¿Los excluimos de la release?
7. **Permisos y SCP.** La tabla de la sección 4 es solo una lista; no sabemos cuáles de esas acciones niega el SCP para `pfi-ueba` (SSM y CloudFront son los más sensibles).
8. **`git archive` de HEAD.** Por diseño la release sale del commit actual: hay que commitear (y no basta con tener los cambios en el árbol) antes de empaquetar. Además, `empaquetar_api.ps1` también aborta con archivos sin trackear en `api/` (más estricto de lo estrictamente necesario).
9. **Fin de línea.** Los `.ps1` quedan con BOM y CRLF y `instalar_release.sh` con LF (`infra/.gitattributes`: `*.sh eol=lf`). Con `core.autocrlf=true` en la otra PC, eso se mantiene.
10. **Comportamiento del apply con CloudFront fallando.** Se asume que Terraform crea todo lo demás y solo falla la distribución (y la política del bucket, que depende de ella); conviene confirmarlo en el primer apply real.

---

## 7. Commits propuestos (sin trailer ni mención de Claude, como pidió el autor)

Nada se commiteó.

**Commit 1 — infra y deploy**
```
git add infra/deploy infra/main.tf infra/user_data.sh.tftpl infra/README.md
git commit -m "infra: scripts de deploy y operacion (SSM), hop_limit 1 y sin CORS vacio en user_data"
```

**Commit 2 — frontend**
```
git add frontend/.env.aws frontend/.gitignore
git commit -m "frontend: modo de build aws (.env.aws) sin la clave de admin"
```

**Commit 3 — docs**
```
git add docs/infra/runbook_demo.md docs/infra/sesion_infra_deploy_scripts_20260929.md
git commit -m "docs: runbook de la demo y sesion de scripts de deploy"
```
