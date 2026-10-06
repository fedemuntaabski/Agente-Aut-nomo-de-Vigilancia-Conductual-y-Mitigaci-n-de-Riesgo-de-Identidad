# Plan B (Caddy sin CloudFront) — sesión 1b

Rama `feature/infra-plan-b-caddy`. Sin push, sin merge/rebase, **nada aplicado**. Solo `describe`/`list`, `terraform validate`/`plan` y `git` (lectura, salvo los dos commits autorizados).

## 0. Contradicción con el prompt

`docs/infra/plan_b_caddy_sin_cloudfront.md` ("ya copiado al repo") **no está**: ni en el árbol de trabajo (`find`/`ls docs/infra`) ni en git (`git ls-files | grep -i caddy`, vacío). No bloqueó las tareas, pero hay que copiarlo (o confirmar que se descartó) antes de la sesión 2.

## 1. Permiso de lectura del `dist/` desde la instancia — ya existe, sin cambios

- Buckets en Terraform: `aws_s3_bucket.deploy` (`pfi-ueba-deploy-<cuenta>`, `main.tf`) y `aws_s3_bucket.frontend` (`pfi-ueba-frontend-<cuenta>`, `frontend.tf`). Sin CloudFront ya no hay `aws_s3_bucket_policy.frontend`.
- Cómo llega hoy el código de la API: `empaquetar_api.ps1` sube `release.tar.gz` a `s3://pfi-ueba-deploy-<cuenta>/releases/<id>/`; `desplegar_api.ps1` manda `instalar_release.sh` por SSM y este hace `aws s3 cp s3://<bucket>/releases/<id>/…` (`instalar_release.sh:52-54`).
- IAM del rol de la instancia (`infra/iam.tf`, `data.aws_iam_policy_document.api`):
  - `LeerBucketDeDeploy`: `s3:GetObject` sobre `${aws_s3_bucket.deploy.arn}/*` (cualquier prefijo).
  - `ListarBucketDeDeploy`: `s3:ListBucket` sobre el bucket deploy.
  - Sobre el bucket **frontend**: nada.
- **Conclusión:** la instancia ya puede bajar el `dist/` del **bucket deploy**, bajo cualquier prefijo; propuesta `s3://pfi-ueba-deploy-<cuenta>/frontend/<id>/`. No se modificó `iam.tf`; el plan no cambia.
- **Ojo para la sesión 2:** `desplegar_frontend.ps1` hoy sincroniza al bucket `-frontend-` (la instancia no lo puede leer). La sesión 2 debe subir el `dist/` al bucket deploy (script nuevo o parámetro), o bien agregar lectura sobre el bucket frontend (un statement más en `iam.tf`, update in-place del `aws_iam_role_policy`).

## 2. Outputs que desaparecen — ningún script los usa

Se buscó con `git grep` cada output de `infra/outputs.tf` (`url_health_ready`, `url_api_agente`, `cloudfront_url`, `cloudfront_distribution_id`, `valor_vite_api_url`, `api_public_ip/dns`, `comando_*`, `frontend_bucket`, `deploy_bucket`, `api_instance_id`, `nombres_parametros`, `terraform output`) en todo el repo, fuera de `infra/outputs.tf` y de `docs/general`:

- **Scripts (`infra/deploy/*.ps1`, `*.sh`, `scripts/`, `.github/`)**: ninguna lectura. `_comun.ps1:6` declara que no depende de `terraform output` (busca la instancia por tag, los buckets por id de cuenta, y CloudFront por `comment` con `Get-Distribucion`, que devuelve `$null` si no existe).
- **Solo documentación** los menciona: `infra/README.md` (corregido en esta sesión), `docs/infra/revision_terraform_20260929.md:89,295,363`, `docs/infra/sesion_infra_deploy_v1_20260929.md:50`, `docs/audit-github-actions.md:217` ("14 outputs"), `RESUMEN_MIGRACION_SSM.md`.
- Cambios propuestos (no aplicados en scripts): ninguno obligatorio. Opcionales para la sesión 2: `verificar`/`estado.ps1` podrían probar `https://<dominio_sslip>/api/health/ready` en vez de depender de CloudFront; `desplegar_frontend.ps1` debería saltar la invalidación sin distribución (ya avisa y sigue).

## 3. Ramas

Base común de ambas ramas: `ad3ec86` ("cambios infraestructura session 2").

Grafo resumido (de `git log --graph --oneline --all`, parte relevante; las ramas `analysis/*`, `docs/*` y `fix/*` están todas por debajo de `fix/textos-dashboard-heuristica`):

```
* 75d98db (fix/textos-dashboard-heuristica) cambios en readme.md y .env
* 7437c43 fix(frontend): textos y fechas del dashboard según evaluación heurística
* 7a8c324 (analysis/curva-umbral-pfi75) cambios
  ... (50 commits de app/frontend/agente/tests/docs) ...
* ad3ec86 cambios infraestructura session 2    <- base común
| * 565f7b3 (feature/infra-plan-b-caddy) infra: plan B sin CloudFront ...
| * aeed15d (feature/infra-revisar-gastos) demo y revision gastos
|/
```

- **Rama con el código de app/frontend/agente más reciente:** `fix/textos-dashboard-heuristica` (`75d98db`, 2026-10-05).
- **En `fix/textos-dashboard-heuristica` y no en `feature/infra-plan-b-caddy`:** 50 commits (`git rev-list --count A..B`), todo código de app/tests/docs (236 archivos respecto de la base, 8063+/20442-); toca `infra/` solo en `infra/README.md` (1 línea, la fila de `ADMIN_PASSWORD`).
- **En `feature/infra-plan-b-caddy` y no en `fix/textos-dashboard-heuristica`:** 2 commits: `aeed15d` (`revisar_gastos.ps1`, runbook, README) y `565f7b3` (plan B).
- **Conflictos:** `git merge-tree --write-tree --name-only` entre los tips es **limpio** (exit 0), y también simulando el cambio de `infra/README.md` de esta sesión (commit temporal sin rama; la 1 línea de HEAD y mis ediciones tocan zonas distintas). Ningún conflicto esperado.
- **Orden de integración propuesto** (para que el deploy salga con el código más reciente; nada de esto se ejecutó):
  1. Mergear `feature/infra-plan-b-caddy` en `fix/textos-dashboard-heuristica` (o en una rama de integración nueva a partir de ella).
  2. Desde `infra/` de esa rama: `terraform plan` y `apply` (sección 5).
  3. Desde esa misma rama, **sin cambios sin commitear** (`empaquetar_api.ps1` hace `git archive HEAD` y aborta si hay cambios): `empaquetar_api.ps1` y `desplegar_api.ps1`. Si se empaquetara desde `feature/infra-plan-b-caddy` sola, se desplegaría código viejo (a `ad3ec86`).
  4. Sesión 2: Caddy + `dist/` por SSM (compilar el frontend también desde la rama integrada).

## 4. Commits

| Commit | Contenido |
|---|---|
| `565f7b3` | Sesión 1: `infra/{variables,frontend,main,outputs}.tf`, `terraform.tfvars.example`, `docs/infra/plan_b_sesion1.md`. |
| (siguiente, ver `git log -1`) | `infra/README.md` + este documento. |

Sin trailers `Co-Authored-By` ni "Generated with". `infra/terraform.tfvars` (gitignoreado) no se tocó.

## 5. `infra/README.md`

Se quitó la sección "Próximo apply: REEMPLAZA la EC2" y el aviso de estado equivalente (la instancia ya es `t3.small`, creada el 2026-09-29, y el plan no la reemplaza). Se agregó la sección "Plan B (sin CloudFront)": variable `cloudfront_habilitado`, host `sslip.io`, 80/443 abiertos y `:8001` cerrado, `user_data` intocable, `handle_path /api/*`. Se ajustaron dos referencias (output para el agente, fila de `frontend.tf`).

## 6. Plan final

`terraform validate` OK, `terraform fmt -check` OK. `terraform plan` (perfil `pfi`, state local): **`Plan: 2 to add, 0 to change, 1 to destroy.`**

| Recurso | Acción |
|---|---|
| `aws_vpc_security_group_ingress_rule.http_80` | crear (tcp 80, 0.0.0.0/0) |
| `aws_vpc_security_group_ingress_rule.https_443` | crear (tcp 443, 0.0.0.0/0) |
| `aws_vpc_security_group_ingress_rule.api_cloudfront[0]` | destruir (`sgr-0ee2f2261f8c2eb86`, 8001 desde `pl-b6a144df`) |
| `aws_instance.api`, `aws_eip.api`, `aws_eip_association.api`, `aws_security_group.api`, `aws_ec2_instance_state.api`, IAM, buckets, SSM | sin cambios |

Outputs: `+ dominio_sslip = "3-147-149-208.sslip.io"`, `+ url_api_agente_plan_b = "https://3-147-149-208.sslip.io/api"`, `- url_health_ready` (valor viejo del state). **La instancia no se reemplaza y no se crea una segunda Elastic IP.**

## 7. Comando de apply propuesto (NO ejecutado)

Desde la rama ya integrada (sección 3, paso 1), con el perfil `pfi`:

```powershell
cd infra
$env:AWS_PROFILE = 'pfi'
terraform plan -input=false -out=plan_b.tfplan     # revisar: 2 add / 0 change / 1 destroy
terraform apply plan_b.tfplan
```

Aplicar el plan guardado garantiza que se ejecuta exactamente lo revisado (`*.tfplan` está gitignoreado). `instancia_encendida` queda en `false`: la instancia sigue apagada y el Security Group se modifica igual. **Efecto a tener en cuenta:** al destruirse la regla de `:8001` y no existir todavía Caddy, la API no es alcanzable desde afuera hasta la sesión 2 (hoy tampoco lo es: solo la usaba CloudFront, que no existe).

## 8. Preguntas abiertas

1. ¿Falta copiar `plan_b_caddy_sin_cloudfront.md`? (sección 0).
2. Sesión 2: ¿el `dist/` va al bucket deploy (`frontend/<id>/`, sin cambios de IAM) o se agrega lectura sobre el bucket frontend?
3. ¿Se hace el merge de la rama infra en `fix/textos-dashboard-heuristica` antes del apply, como propone la sección 3?

## 9. Contraste con `plan_b_caddy_sin_cloudfront.md`

El documento se escribió antes del diagnóstico de la sesión 1. El diseño es consistente con lo hecho (Caddy en 443, `handle_path /api/*`, 80/443 abiertos, proxy a `127.0.0.1:8001`, sin reemplazo de la EC2, rollback), pero hay supuestos que el estado real contradice. Se recomienda actualizarlo antes de la sesión 2.

1. **La Elastic IP ya existe** (`eipalloc-0dee9d94962f7ae72`, `3.147.149.208`, asociada y en Terraform; caso (a) de la sesión 1). El doc asume que hay que crearla (§6, Prompt 1 B.2, Fase 2, checklist). El apply real solo crea 80/443 y destruye la regla de 8001; el costo de la EIP (~USD 3,6/mes) ya se paga hoy.
2. **`API_BASE_URL` no existe en el agente** (§3, Fase 4 paso 10, Prompt 1 A.8): la URL va por `--api-url` (`agent/main.py:90`, default `agent/config.py:52`). Corregir el doc o decidir agregar la variable (cambio de agente). `terraform output url_api_agente_plan_b` ya da el valor.
3. **`/docs` y `VITE_SCORING_ADMIN_KEY` figuran como pendientes** (R3, §9) pero ya están resueltos (`SCORING_DISABLE_DOCS=1`, `main.py:118-128`; `frontend/.env.aws`). Verificar en la instancia que su `config.env` real las tenga (se escribe una sola vez, en el primer boot).
4. **Scripts:** el doc crea `deploy_frontend.ps1`, pero ya existe `desplegar_frontend.ps1` (build `--mode aws`, sube al bucket `-frontend-`, asume CloudFront); "prender" es `prender.ps1`. Conviene adaptar, no duplicar.
5. **Bucket del `dist/`:** el rol ya lee el bucket deploy (sección 1) → `s3://pfi-ueba-deploy-<cuenta>/frontend/<id>/` sin apply extra. El bucket `-frontend-` no es legible por la instancia.
6. **Ramas:** el doc usa "la misma rama" en la sesión 2, pero `feature/infra-plan-b-caddy` no tiene el frontend reciente (50 commits de `fix/textos-dashboard-heuristica`). Mergear antes (merge-tree limpio) o el `dist/` sale viejo.
7. **Email de Caddy (`TU_EMAIL`):** se registra en Let's Encrypt/ZeroSSL (externo). Pedirlo al autor en la sesión 2; no deducirlo.
8. **Caddy en AL2023:** usar el binario oficial de GitHub Releases verificando el checksum. El certificado requiere la instancia prendida con 80/443 alcanzables.
9. **Fechas:** hoy 2026-10-06; el doc activa el plan B el 10/10 si soporte no habilitó CloudFront.

El documento del autor (`plan_b_caddy_sin_cloudfront.md`) sigue sin trackear y no se modificó.
