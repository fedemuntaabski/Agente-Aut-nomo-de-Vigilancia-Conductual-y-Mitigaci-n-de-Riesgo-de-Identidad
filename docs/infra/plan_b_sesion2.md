# Plan B (Caddy sin CloudFront), sesión 2

Fecha: 2026-10-06. Rama `integracion/plan-b-75`. Sin commit ni push. Terraform sin tocar (ni `apply` ni `destroy`), `user_data.sh.tftpl` sin tocar. Todo lo que cambió en la instancia fue por SSM Run Command. Cada paso con la instancia (prender, instalar, desplegar, verificar, reiniciar, apagar) se hizo con aprobación explícita del autor en el momento.

Instancia `i-0b2a6179e41985b60` (AL2023, t3.small), Elastic IP `3.147.149.208`, host `3-147-149-208.sslip.io`.

## 1. Archivos

| Archivo | Cambio |
|---|---|
| `infra/deploy/caddy/Caddyfile` | Nuevo. `handle_path /api/*` → `127.0.0.1:8001` (quita el prefijo, como CloudFront), el resto sirve `/srv/pfi-frontend` con fallback SPA. `email {$PFI_EMAIL}` y `{$PFI_HOST}` salen de `/etc/caddy/pfi.env` (el mail no queda en el repo). `tls internal` comentado como emergencia. |
| `infra/deploy/caddy/instalar_caddy.sh` | Nuevo, corre en la instancia, idempotente. Caddy 2.11.7 del release oficial de GitHub, checksum SHA-512 oficial verificado. Usuario `caddy`, datos en `/var/lib/caddy`, unit con `CAP_NET_BIND_SERVICE`. Drop-in `scoring-api.service.d/override.conf`: toma el `ExecStart` real y le cambia `--host 0.0.0.0` por `127.0.0.1` (la unit original no se edita). `caddy validate` antes de habilitar. |
| `infra/deploy/instalar_caddy.ps1` | Nuevo. `-Email` obligatorio. Calcula el host desde la IP de la instancia y manda el `.sh` y el Caddyfile en base64 por SSM. Imprime stdout y stderr completos. No prende la instancia. |
| `infra/deploy/desplegar_frontend.ps1` | Con distribución de CloudFront: camino de antes. Sin distribución (plan B): sube `dist/` a `s3://pfi-ueba-deploy-<cuenta>/frontend/<id>/` (la instancia ya lee ese bucket, sin cambios de IAM) y por SSM lo baja a `/srv/pfi-frontend-releases/<id>`, `chown caddy`, y swap atómico con symlink + `mv -T` sobre `/srv/pfi-frontend`. Conserva las 2 últimas releases en la instancia. Mantiene los chequeos de que la admin key no quede en `dist/`. |
| `infra/deploy/prender.ps1` | Reemplaza la rama CloudFront: espera hasta 3 min `https://<host>/api/health/ready` (TLS verificado), con un intento por loopback si falla, para distinguir "falta Caddy" de "API caída". Imprime el dashboard y el comando del agente. |
| `infra/deploy/estado.ps1` | Agrega la línea con la URL del plan B. |
| `infra/deploy/revisar_gastos.ps1` | Costo aproximado de la Elastic IP (USD 0,005/h ≈ USD 3,65/mes) por IP y total. |
| `infra/deploy/_comun.ps1` | Nuevo `Get-HostSslip`. |
| `infra/.gitattributes` | `deploy/caddy/Caddyfile` con `eol=lf`. |

Los outputs de Terraform que desaparecen sin CloudFront siguen sin ser usados por ningún script (ver sesión 1b, sección 2).

## 2. Verificaciones locales previas
- Parser de PowerShell: 0 errores en los 6 `.ps1` tocados, todos con BOM. `bash -n` OK sobre `instalar_caddy.sh`.
- `-DryRun` de `instalar_caddy.ps1`, `prender.ps1` y `desplegar_frontend.ps1`. Limitación: en `-DryRun` `Get-Distribucion` devuelve un valor de reemplazo, así que la rama Caddy de `desplegar_frontend.ps1` solo se ejercitó en la prueba real.
- Build local `--mode aws`: 4 archivos en `dist/`, sin la clave de `frontend/.env`, `/api` presente, sin rutas de disco ni `.env`.

## 3. Prueba con la instancia

**a. Prender.** `running`, SSM Online. Antes de Caddy, `/health/ready` por HTTPS no respondió en 3 min y el intento por loopback dio OK (API viva, falta Caddy), como se esperaba.

**b. `instalar_caddy.ps1 -Email fedemunta@gmail.com` + `desplegar_frontend.ps1`.**
```
[instalar_caddy] bajando caddy_2.11.7_linux_amd64.tar.gz (instalado: ninguno)
[instalar_caddy] checksum verificado
[instalar_caddy] instalado: v2.11.7 h1:yj0Y4fYZGPkSvibBJ1sTWE33xC0fxztVyXEW5iIdUT4=
[instalar_caddy] scoring-api: ExecStart del drop-in = /opt/scoring/venv/bin/uvicorn app.scoring.main:app --host 127.0.0.1 --port 8001
Valid configuration
[instalar_caddy] Caddyfile valido
[instalar_caddy] OK: caddy activo en :80/:443 para 3-147-149-208.sslip.io
```
En stderr salió un warning de `caddy validate` (`neither $XDG_CONFIG_HOME nor $HOME are defined`): se corre como root sin `$HOME`; no afecta al servicio, que sí tiene `XDG_*` en la unit.
```
[OK] Subido a s3://pfi-ueba-deploy-996918499646/frontend/20261006-105007/
frontend activo: /srv/pfi-frontend-releases/20261006-105007
```

**c. Certificado.** Emisor: **Let's Encrypt** (`acme-v02.api.letsencrypt.org-directory`, intermedia `YE2`), sin necesidad de ZeroSSL ni rate limit. Emitido en el primer arranque (`certificate obtained successfully`, HTTP-01).
```
subject=CN=3-147-149-208.sslip.io
notBefore=Oct  6 12:50:51 2026 GMT
notAfter=Jan  4 12:50:50 2027 GMT
```
Vence el **4/1/2027**. Caddy renueva solo; el certificado y la cuenta ACME quedan en `/var/lib/caddy` (EBS).

**d. Desde la PC, sin ignorar TLS (`curl.exe`, `ssl_verify_result=0` en todas):**

| Request | Resultado |
|---|---|
| `https://3-147-149-208.sslip.io/api/health/ready` | 200 |
| `https://3-147-149-208.sslip.io/` | 200, HTML del dashboard (`<title>UEBA Dashboard</title>`) |
| `http://3-147-149-208.sslip.io/` | 308 → `https://3-147-149-208.sslip.io/` |
| `https://…/api/docs` | 404 |
| `https://…/api/openapi.json` | 404 |
| `http://3.147.149.208:8001/` | sin respuesta (timeout a los 10 s) |

**e. En la instancia (SSM):**
```
LISTEN 127.0.0.1:8001  users:(("uvicorn",pid=2521))
LISTEN *:443           users:(("caddy",pid=2549))
LISTEN *:80            users:(("caddy",pid=2549))
```
`/etc/scoring/config.env` tiene `SCORING_DISABLE_DOCS=1` (verifica el pendiente de la sesión 1b).

**f. Reinicio (stop + start).** Caddy `enabled` y `active` sin intervención, uvicorn en `127.0.0.1:8001`, Caddy en `:80`/`:443`. Journal de ese arranque: sin `obtaining certificate` ni `certificate obtained successfully` (**0 emisiones**), solo `enabling automatic TLS certificate management`: reutilizó el certificado guardado. Dos `connection refused` a `127.0.0.1:8001` en el journal son de las consultas de `prender.ps1` antes de que uvicorn terminara de cargar TensorFlow; `/health/ready` por HTTPS dio 200 en cuanto la API arrancó.

**g. Apagado.** `apagar.ps1` y `describe-instances` independiente: **`stopped`**. `revisar_gastos.ps1`: VERDE, 1 Elastic IP asociada (esperada, ~USD 3,65/mes), EBS de 30 GB asociado, sin CloudFront, gasto del mes USD 1,01 sobre el límite de USD 20.

## 4. Correr el agente contra AWS
Con la instancia prendida (`prender.ps1`), desde la raíz del repo:
```powershell
$env:SCORING_AGENT_KEY = '<key individual del agente>'
python -m agent.main --api-url https://3-147-149-208.sslip.io/api
```
El agente no tiene `API_BASE_URL`: la URL va por `--api-url`. La key sale de `SCORING_AGENT_KEY` (la key individual provisionada con `scripts/manage_agent_key.py alta`, o `SCORING_ADMIN_KEY` como fallback del agente). **Pendiente, no verificado en esta sesión:** que el agente real envíe eventos por este camino desde otra red (datos del celular) y que lleguen al dashboard y a Postgres; también que haya una agent key provisionada en el Redis que usa la EC2.

## 5. Problemas y notas
- Sin fallas en la instalación ni en la emisión del certificado.
- `prender.ps1` ahora espera hasta 3 min por HTTPS; en un arranque en frío con TensorFlow la API puede tardar más y el script avisa sin fallar (la API sigue levantando).
- `/health/ready` por HTTPS en el primer arranque después de prender puede dar 502 de Caddy hasta que uvicorn termina de cargar los modelos.
- Los `dist/` viejos del bucket de deploy (`frontend/<id>/`) no se borran.
- La Elastic IP cobra ~USD 3,65/mes aunque todo esté apagado: liberarla después de la entrega final.

## 6. Estado final
Instancia `i-0b2a6179e41985b60`: **stopped** (verificado). Cambios locales sin commitear en `infra/` y este documento.
