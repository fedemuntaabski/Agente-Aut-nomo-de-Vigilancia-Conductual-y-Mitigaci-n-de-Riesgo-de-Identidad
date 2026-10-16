# Revisión estática de scripts de infraestructura AWS (2026-10-16)

Rama: `chore/revision-scripts-infra` (sin commit ni push). Alcance: lectura de código contra `infra/*.tf`; **no se ejecutó nada contra AWS ni Terraform**. Validación: solo parseo local de PowerShell (0 errores en los 4 scripts editados). Arquitectura vigente: `docs/arquitectura_aws_actual.md`.

## 1. Inventario y estado

| Script | Qué hace | Estado |
|---|---|---|
| `infra/deploy/_comun.ps1` | Funciones comunes (aws con profile/región, búsqueda por tag, SSM, buckets, sslip) | **corregido** |
| `infra/deploy/estado.ps1` | Estado de instancia/SSM/release y, ahora, costos activos | **corregido** |
| `infra/deploy/prender.ps1` | start + espera SSM + health por Caddy | **corregido** |
| `infra/deploy/apagar.ps1` | stop + confirma `stopped` | **corregido** |
| `infra/deploy/desplegar_api.ps1` | Instala una release por SSM (`instalar_release.sh`) | ok |
| `infra/deploy/empaquetar_api.ps1` | `git archive` + 9 artefactos → bucket de deploy | ok |
| `infra/deploy/desplegar_frontend.ps1` | build `--mode aws`; con CloudFront → S3 + invalidación, sin él → bucket de deploy + SSM | ok (depende del fix de `_comun.ps1`) |
| `infra/deploy/instalar_caddy.ps1` (+ `caddy/`) | Caddy plan B + API a loopback | ok |
| `infra/deploy/instalar_keycloak.ps1` (+ `keycloak/`) | Keycloak en la EC2, `/auth` | ok |
| `infra/deploy/verificar_bootstrap.ps1` | Verifica el bootstrap de `user_data` por SSM | ok |
| `infra/deploy/revisar_gastos.ps1` | Auditoría de costos, solo lectura, semáforo | ok |
| `scripts/install_agent_task.ps1`, `uninstall_agent_task.ps1`, `prueba_manual_revert_acl.ps1`, `scripts/cobertura_local.ps1`, `iam_keycloak/instalar_keycloak.ps1` | Agente en Windows, tests, Keycloak local | fuera de alcance AWS; sin referencias obsoletas |
| `.venv/Scripts/Activate.ps1`, `frontend/node_modules/.bin/*.ps1` | Terceros | no aplica |

**Ningún script está obsoleto** en el sentido de depender de la arquitectura vieja: no hay referencias a `us-east-1`, a la cuenta de la facultad ni a Docker. Los scripts ya asumen plan B (Caddy, `sslip.io`, `/api` sin CloudFront). La rama CloudFront de `desplegar_frontend.ps1` y `Get-Distribucion` quedan como camino **condicional inactivo**, no obsoleto: se reactivan si `cloudfront_habilitado=true`.

### Contraste con los `.tf`

| Dato | `.tf` | Scripts | Resultado |
|---|---|---|---|
| Región | `us-east-2` | default `us-east-2` en todos | coincide |
| Profile CLI | n/a | `pfi` | coincide con `docs/infra/runbook_demo.md` (no verificable sin AWS) |
| Proyecto / tags | `pfi-ueba`; `Name=pfi-ueba-api`, `Proyecto=PFI-UEBA` | `Get-InstanciaId` filtra por esos tags | coincide |
| Buckets | `pfi-ueba-deploy-<cuenta>`, `pfi-ueba-frontend-<cuenta>` | `Get-BucketDeploy/Frontend` | coincide |
| Puerto API | `api_port=8001` | 8001 en `instalar_release.sh`, Caddyfile, `prender.ps1` | coincide |
| Security Group | 80 y 443 abiertos; 8001 solo con CloudFront | Caddy usa 80/443; API a loopback | coincide |
| Keycloak | n/a | `127.0.0.1:8080`, `/auth` en Caddyfile y en `instalar_keycloak.sh` | coincide |
| Parámetros SSM | `/pfi-ueba/<VAR>` ×11 | los scripts no los tocan (los lee `fetch-secrets.sh` del `user_data`) | coincide |
| Artefactos de modelo | 9 de `artifacts.py` | lista de `empaquetar_api.ps1` | coincide |
| Tipo de instancia | default `t3.small`; `terraform.tfvars` local `t3.medium` | textos de costo hablan de `t3.small`; `instalar_keycloak.ps1` ya avisa de `t3.medium` | **drift tfvars vs default**, ver arquitectura §10 |

Obsoletos fuera de scripts (solo se reportan; la tarea limita las correcciones a scripts y los `.tf` no se tocan): diagrama y "Por qué todo entra por CloudFront" de `infra/README.md`, y su frase sobre `desplegar_frontend` ("si la distribución todavía no existe, sincroniza y avisa"; hoy sube por SSM al plan B); `https://<cloudfront>/api` en `docs/infra/runbook_demo.md`; comentarios de `main.tf` (SG), `outputs.tf`, `user_data.sh.tftpl` y `terraform.tfvars.example`. Los `.tf` no se editan: cambiar `user_data` reemplaza la instancia.

## 2. Correcciones y motivos

### 2.1 `_comun.ps1`: `Get-Distribucion` ya no aborta si CloudFront no responde

Con la cuenta sin verificar para CloudFront, `aws cloudfront list-distributions` puede fallar. `Invoke-Aws` lanza ante código ≠ 0 y `$ErrorActionPreference='Stop'`, así que caían `estado.ps1` y `desplegar_frontend.ps1` en el plan B, que llama a esta función antes de decidir la ruta. Ahora un fallo se trata como "no hay distribución" y se avisa.

### 2.2 `estado.ps1`: muestra qué genera costo

Antes solo decía si la EC2 estaba running; la Elastic IP y el EBS (costo fijo ≈ USD 6/mes), el tipo de instancia y una EIP suelta no aparecían. Ahora: tipo de instancia, `describe-addresses` por tag `pfi-ueba-api-eip`, `describe-volumes` del volumen raíz, URL del plan B calculada desde la **EIP** (se muestra también con la instancia apagada; antes `Get-HostSslip` exigía running), CloudFront como "no creada (plan B)" y bloque final **COSTOS ACTIVOS** (error rojo si hay EC2 running; aviso por EIP/EBS y por EIP sin asociar). Sigue siendo solo lectura.

### 2.3 `prender.ps1` / `apagar.ps1`: estados transitorios

`start-instances` sobre una instancia `stopping` y `stop-instances` sobre una `pending` fallan con `IncorrectInstanceState`. `prender` espera `stopped` si está `stopping` y no reintenta `start` si ya está `pending`; `apagar` espera `running` si está `pending` antes de apagar. Ya estaba bien: instancia ya `running`/`stopped` (aviso), confirmación releyendo el estado, banner final de "queda prendida".

## 3. Diff

```diff
diff --git a/infra/deploy/_comun.ps1 b/infra/deploy/_comun.ps1
index 90d9715..d20b624 100644
--- a/infra/deploy/_comun.ps1
+++ b/infra/deploy/_comun.ps1
@@ -145,12 +145,21 @@ function Get-HostSslip([string]$InstanciaId) {
 
 # Devuelve @{Id; Dominio} de la distribucion cuyo comment es
 # "<proyecto>: dashboard + proxy a la API" (frontend.tf), o $null si no existe.
+# Plan B: la cuenta no tiene CloudFront habilitado y list-distributions puede fallar
+# (cuenta sin verificar / sin permiso). Eso equivale a "no hay distribucion": se avisa y
+# se devuelve $null en vez de abortar estado.ps1 y desplegar_frontend.ps1.
 function Get-Distribucion {
     $comment = $Proyecto + ': dashboard + proxy a la API'
-    $r = Invoke-Aws -EnSeco "<DISTRIBUTION_ID>`t<DOMINIO>.cloudfront.net" -Argumentos @(
-        'cloudfront', 'list-distributions',
-        '--query', ("DistributionList.Items[?Comment=='" + $comment + "'].[Id,DomainName]"),
-        '--output', 'text')
+    try {
+        $r = Invoke-Aws -EnSeco "<DISTRIBUTION_ID>`t<DOMINIO>.cloudfront.net" -Argumentos @(
+            'cloudfront', 'list-distributions',
+            '--query', ("DistributionList.Items[?Comment=='" + $comment + "'].[Id,DomainName]"),
+            '--output', 'text')
+    }
+    catch {
+        Escribir-Aviso ('No se pudo consultar CloudFront (se asume que no hay distribucion): ' + $_.Exception.Message)
+        return $null
+    }
     $texto = ([string]$r).Trim()
     if ($texto -eq '' -or $texto -eq 'None') { return $null }
     $campos = @($texto -split '\s+' | Where-Object { $_ -ne '' })
diff --git a/infra/deploy/apagar.ps1 b/infra/deploy/apagar.ps1
index 27d72d2..c0271a7 100644
--- a/infra/deploy/apagar.ps1
+++ b/infra/deploy/apagar.ps1
@@ -30,6 +30,11 @@ if ($estado -eq 'stopped') {
     Escribir-Aviso 'La instancia ya estaba stopped.'
 }
 else {
+    if ($estado -eq 'pending') {
+        # stop-instances falla con IncorrectInstanceState mientras arranca.
+        Escribir-Aviso 'La instancia se esta iniciando (pending): se espera a que quede running antes de apagarla.'
+        Invoke-Aws -Argumentos @('ec2', 'wait', 'instance-running', '--instance-ids', $instancia) | Out-Null
+    }
     Invoke-Aws -Argumentos @('ec2', 'stop-instances', '--instance-ids', $instancia) | Out-Null
     Invoke-Aws -Argumentos @('ec2', 'wait', 'instance-stopped', '--instance-ids', $instancia) | Out-Null
 }
diff --git a/infra/deploy/estado.ps1 b/infra/deploy/estado.ps1
index a65b28e..745e49b 100644
--- a/infra/deploy/estado.ps1
+++ b/infra/deploy/estado.ps1
@@ -1,10 +1,12 @@
 ﻿<#
 .SYNOPSIS
-    Muestra el estado de la infraestructura (solo lectura).
+    Muestra el estado de la infraestructura y que recursos estan generando costo (solo lectura).
 
 .DESCRIPTION
-    Estado de la instancia, si figura Online en SSM, si existe la distribucion de CloudFront y
+    Estado de la instancia (tipo, running/stopped), Elastic IP, volumen EBS, si figura Online en
+    SSM, la URL del plan B (Caddy en la EC2), si existe la distribucion de CloudFront (hoy no) y
     la ultima release instalada (por SSM; solo si la instancia esta running y Online).
+    Termina con el bloque "COSTOS ACTIVOS": que cobra por hora y que cobra aunque este apagada.
 
 .PARAMETER DryRun
     Imprime cada comando AWS sin ejecutarlo.
@@ -19,13 +21,43 @@ param(
 
 . "$PSScriptRoot\_comun.ps1"
 
+# Campos separados por espacios de una consulta --output text. 'None' (valor nulo del CLI) -> ''.
+function Get-Campos([string]$Texto) {
+    return @(([string]$Texto).Trim() -split '\s+' | ForEach-Object { if ($_ -eq 'None') { '' } else { $_ } })
+}
+
 Escribir-Titulo 'Estado'
 if (Test-DryRun) { Escribir-Aviso 'Modo -DryRun: los comandos AWS solo se imprimen.' }
 
 $instancia = Get-InstanciaId
-$estado = Get-EstadoInstancia -InstanciaId $instancia -EnSeco 'running'
-Write-Host ('Instancia      : ' + $instancia + '  (' + $estado + ')')
-if ($estado -eq 'running') { Escribir-Aviso 'La instancia esta PRENDIDA y cobra. Apagala con apagar.ps1.' }
+$d = Get-Campos (Invoke-Aws -EnSeco 'running t3.medium 1.2.3.4 vol-0dryrun' -Argumentos @(
+        'ec2', 'describe-instances', '--instance-ids', $instancia,
+        '--query', 'Reservations[0].Instances[0].[State.Name,InstanceType,PublicIpAddress,BlockDeviceMappings[0].Ebs.VolumeId]',
+        '--output', 'text'))
+$estado = [string]$d[0]
+$tipo = [string]$d[1]
+$volumenId = [string]$d[3]
+Write-Host ('Instancia      : ' + $instancia + '  (' + $estado + ', ' + $tipo + ')')
+
+# Elastic IP del proyecto (tag Name de main.tf). Sigue cobrando con la instancia apagada.
+$e = Get-Campos (Invoke-Aws -EnSeco '1.2.3.4 eipassoc-0dryrun' -Argumentos @(
+        'ec2', 'describe-addresses',
+        '--filters', ('Name=tag:Name,Values=' + $Proyecto + '-api-eip'),
+        '--query', 'Addresses[0].[PublicIp,AssociationId]', '--output', 'text'))
+$ip = [string]$e[0]
+$eipAsociada = ($e.Count -gt 1 -and $e[1] -ne '')
+if ($ip -eq '') { Write-Host ('Elastic IP     : no se encontro (tag Name=' + $Proyecto + '-api-eip)') }
+else { Write-Host ('Elastic IP     : ' + $ip + $(if ($eipAsociada) { '  (asociada)' } else { '  (SIN ASOCIAR)' })) }
+
+# Volumen raiz.
+$gb = ''
+if ($volumenId -ne '') {
+    $v = Get-Campos (Invoke-Aws -EnSeco '30 gp3 in-use' -Argumentos @(
+            'ec2', 'describe-volumes', '--volume-ids', $volumenId,
+            '--query', 'Volumes[0].[Size,VolumeType,State]', '--output', 'text'))
+    $gb = [string]$v[0]
+    Write-Host ('EBS raiz       : ' + $volumenId + '  ' + $v[0] + ' GB ' + $v[1] + ' (' + $v[2] + ')')
+}
 
 $ssm = 'no aplica (instancia no running)'
 $online = $false
@@ -39,16 +71,19 @@ if ($estado -eq 'running') {
 }
 Write-Host ('SSM            : ' + $ssm)
 
+# Plan B: el host sslip sale de la Elastic IP, asi que se muestra tambien con la instancia apagada.
+if ($ip -match '^\d+\.\d+\.\d+\.\d+$') {
+    $hostSslip = ($ip -replace '\.', '-') + '.sslip.io'
+    Write-Host ('Plan B (Caddy) : https://' + $hostSslip + '   agente: https://' + $hostSslip + '/api')
+    if ($estado -ne 'running') { Write-Host '                 (la URL no responde mientras la instancia no este running)' }
+}
+
 $cf = Get-Distribucion
-if ($null -eq $cf) { Write-Host 'CloudFront     : no existe la distribucion' }
+if ($null -eq $cf) { Write-Host 'CloudFront     : no creada (plan B: cloudfront_habilitado=false)' }
 else {
     Write-Host ('CloudFront     : ' + $cf.Id + '  https://' + $cf.Dominio)
     Write-Host ('URL del agente : https://' + $cf.Dominio + '/api')
 }
-if ($estado -eq 'running') {
-    $hostSslip = Get-HostSslip $instancia
-    Write-Host ('Plan B (Caddy) : https://' + $hostSslip + '   agente: https://' + $hostSslip + '/api')
-}
 
 $release = 'no se consulta (la instancia no esta running y Online)'
 if ($estado -eq 'running' -and $online) {
@@ -57,3 +92,14 @@ if ($estado -eq 'running' -and $online) {
     elseif ($r.Estado -eq 'Success') { $release = $r.Salida.Trim() } else { $release = 'error al consultar (' + $r.Estado + ')' }
 }
 Write-Host ('Release activa : ' + $release)
+
+# --- Costos activos -------------------------------------------------------------------------------
+Escribir-Titulo 'COSTOS ACTIVOS'
+if ($estado -eq 'running') { Escribir-Error ('EC2 ' + $tipo + ' PRENDIDA: cobra por hora. Apagala con apagar.ps1.') }
+elseif ($estado -eq 'stopped') { Escribir-Ok 'EC2 apagada: sin costo de computo.' }
+else { Escribir-Aviso ('EC2 en estado "' + $estado + '": transitorio, volve a correr estado.ps1.') }
+if ($ip -ne '') { Escribir-Aviso ('Elastic IP ' + $ip + ': cobra siempre (~USD 3,65/mes), este o no la instancia prendida.') }
+if ($gb -ne '') { Escribir-Aviso ('EBS ' + $gb + ' GB: cobra siempre (~USD 2,40/mes por 30 GB gp3).') }
+if ($ip -ne '' -and -not $eipAsociada) { Escribir-Aviso 'La Elastic IP esta SIN ASOCIAR: es costo sin uso.' }
+if ($estado -eq 'stopped') { Escribir-Info 'Costo fijo con todo apagado: ~USD 6/mes (EIP + EBS). S3, SSM Standard y KMS aws/ssm: ~0.' }
+Escribir-Info 'Para revisar el resto de la cuenta (otras regiones, snapshots, NAT, LB): revisar_gastos.ps1.'
diff --git a/infra/deploy/prender.ps1 b/infra/deploy/prender.ps1
index da90798..90901f0 100644
--- a/infra/deploy/prender.ps1
+++ b/infra/deploy/prender.ps1
@@ -36,7 +36,15 @@ $estado = Get-EstadoInstancia -InstanciaId $instancia
 if ($estado -eq 'running') {
     Escribir-Aviso 'La instancia ya estaba running.'
 }
+elseif ($estado -eq 'pending') {
+    Escribir-Aviso 'La instancia ya se esta iniciando (pending): no se vuelve a llamar start-instances.'
+}
 else {
+    if ($estado -eq 'stopping') {
+        # start-instances falla con IncorrectInstanceState mientras se apaga.
+        Escribir-Aviso 'La instancia se esta apagando (stopping): se espera a que termine antes de prenderla.'
+        Invoke-Aws -Argumentos @('ec2', 'wait', 'instance-stopped', '--instance-ids', $instancia) | Out-Null
+    }
     Invoke-Aws -Argumentos @('ec2', 'start-instances', '--instance-ids', $instancia) | Out-Null
 }
 $prendida = $true
```

## 4. Pendientes y riesgos no corregidos (por alcance)

- `desplegar_frontend.ps1` (plan B) hace `chown caddy:caddy`: falla si Caddy no está instalado. Orden correcto: `instalar_caddy.ps1` antes. El `set -e` remoto lo hace fallar de forma visible.
- `prender.ps1` espera `/health/ready` por HTTPS hasta 3 minutos: antes de desplegar la API o instalar Caddy el aviso es esperado.
- Los textos de costo fijos ("EBS 30 GB", "≈ USD 6/mes") quedan desactualizados si cambia `root_volume_gb`; el costo por hora depende de `t3.small` vs `t3.medium`.
- Comentarios y README con CloudFront como camino principal (sección 1).

## 5. Comandos que necesitan tu autorización para probarse

Ninguno se ejecutó. Todos de solo lectura; requieren credenciales del profile `pfi`.

| # | Comando | Qué consulta |
|---|---|---|
| 1 | `.\infra\deploy\estado.ps1 -DryRun` | Nada: imprime los comandos AWS sin ejecutarlos |
| 2 | `.\infra\deploy\estado.ps1` | `ec2 describe-instances`, `describe-addresses`, `describe-volumes`; si está running, `ssm describe-instance-information` y un `send-command` de `readlink`; `cloudfront list-distributions` |
| 3 | `.\infra\deploy\revisar_gastos.ps1 -SoloRegionPrincipal` | describe/list de EC2, EBS, snapshots, EIP, NAT, ELB, RDS, CloudFront, S3 y `budgets describe-budgets` |
| 4 | `terraform state list` (en `infra/`) | Nada en AWS; lee el state local para aclarar buckets/CloudFront |
| 5 | `.\infra\deploy\prender.ps1 -DryRun` y `.\infra\deploy\apagar.ps1 -DryRun` | Imprimen los comandos de escritura sin ejecutarlos; el `describe-instances` de estado también se imprime |

Nunca: `prender.ps1` o `apagar.ps1` sin `-DryRun`, `terraform apply`, `terraform destroy`.
