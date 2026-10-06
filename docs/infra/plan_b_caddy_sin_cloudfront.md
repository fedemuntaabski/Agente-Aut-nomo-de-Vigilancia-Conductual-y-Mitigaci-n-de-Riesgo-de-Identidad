# Plan B: HTTPS sin CloudFront (Caddy en la EC2)

**Proyecto:** PFI — agente PEP + API PDP (UEBA / Zero Trust)
**Cuenta AWS:** 996918499646 · perfil `pfi` · región `us-east-2`
**Fecha de redacción:** 06/10/2026
**Fecha de activación:** 10/10/2026, si soporte de AWS no habilitó CloudFront para ese día
**Ubicación sugerida en el repo:** `docs/infra/plan_b_caddy_sin_cloudfront.md`

---

## 1. Resumen en tres líneas

- Si CloudFront no se habilita, se instala **Caddy** (un servidor web liviano) **en la misma EC2** que ya corre la API.
- Caddy escucha en el **puerto 443 con un certificado gratuito y válido** (Let's Encrypt, con ZeroSSL como respaldo) para un nombre del tipo `3-147-149-208.sslip.io`, que no hay que comprar ni registrar.
- Caddy **sirve el dashboard** y **reenvía `/api/*` a uvicorn** (`127.0.0.1:8001`). El agente y el navegador hablan solo por HTTPS 443, que la red de la facultad no bloquea.

No cambia la lógica de la API, no hace falta recrear la instancia y el código de CloudFront queda en el repo por si soporte responde más adelante.

---

## 2. Criterio de activación (qué hacer hasta el 10/10)

| Fecha | Acción |
|---|---|
| 06/10 → 09/10 | Nada en AWS. Seguí con el resto del PFI. Si podés, respondé el caso de soporte pidiendo novedades (por chat o teléfono si la consola te lo ofrece; la verificación de cuenta entra en "Account and billing"). |
| **10/10** | Revisás el caso. **Si CloudFront ya funciona → este documento se archiva.** Si no hay respuesta o la respuesta no lo habilita → se activa el plan B. |
| 11/10 en adelante | Fases 1 a 6 de este documento. |

> **Margen real:** la entrega del 75% es el 20/10. Si arrancás el 11/10, quedan 9 días. El plan B lleva unas 2 sesiones de Claude Code + 1 prueba con la instancia prendida. El ensayo completo tiene que quedar hecho **antes del 15/10** para tener una semana de colchón.

---

## 3. Cómo queda la arquitectura

### Con CloudFront (lo planeado, bloqueado)

```
Navegador / Agente ──HTTPS──▶ CloudFront ──HTTP:8001──▶ EC2 (uvicorn)
                                  └──▶ S3 / origen del dashboard
```

### Con el plan B

```
Navegador ──HTTPS:443──┐
                       ▼
                 EC2 · Caddy (443, certificado válido)
                   ├── /          → archivos del dashboard (dist/ compilado)
                   └── /api/*     → reverse proxy a 127.0.0.1:8001 (uvicorn)
                       ▲
Agente PEP ──HTTPS:443─┘   API_BASE_URL = https://<ip-con-guiones>.sslip.io/api
```

**Qué es sslip.io:** un DNS público y gratuito que resuelve cualquier nombre con una IP adentro a esa misma IP. `3-147-149-208.sslip.io` resuelve a `3.147.149.208`. Eso permite pedir un certificado válido sin tener dominio propio.

---

## 4. Comparación CloudFront vs plan B

| Aspecto | CloudFront | Plan B (Caddy) |
|---|---|---|
| Depende de soporte de AWS | Sí (bloqueado hoy) | No |
| Costo extra | ~0 | ~0 por Caddy; ~USD 3,65/mes si se usa Elastic IP (ver §6) |
| TLS (RNF-13) | Parcial: cliente→CloudFront cifrado, CloudFront→EC2 en HTTP | **Completo**: el TLS termina en la propia instancia |
| Funciona desde la facultad | Sí (443) | Sí (443) |
| Puerto 8001 expuesto a internet | Solo a CloudFront (prefix list) | **No hace falta exponerlo** (Caddy le habla por localhost) |
| CORS | Necesario si el front y la API están en orígenes distintos | No hace falta: front y API en el mismo origen |
| Dependencias de terceros | AWS | sslip.io (DNS) + Let's Encrypt / ZeroSSL (certificado) |
| Protección ante tráfico/ataques | CDN de AWS adelante | La EC2 queda directo en internet en 443 |

Para el PFI, el plan B no es una solución "de segunda": en TLS queda **mejor** que CloudFront tal como estaba diseñado. Lo que se pierde es la capa de CDN, que para una demo no importa.

---

## 5. Riesgos y cómo se cubren

### R1 — Límite de certificados de Let's Encrypt para sslip.io (el riesgo más importante)

Let's Encrypt limita cuántos certificados se emiten por semana para cada dominio registrado, y **sslip.io es compartido por miles de usuarios**. En 2026 ese límite se agotó varias veces (issue #108 del repo de sslip.io): el mantenedor pidió aumentos y Let's Encrypt los concedió, pero la demanda volvió a crecer.

**Mitigaciones, en orden:**
1. **Emitir el certificado una sola vez y temprano** (en la prueba de la Fase 3), no el día de la demo. Caddy lo guarda en disco (`/var/lib/caddy`) y el disco EBS persiste al apagar la instancia. El certificado dura 90 días; las renovaciones prácticamente no chocan con ese límite.
2. **Que la IP no cambie** (Elastic IP, ver §6). Si la IP cambia, cambia el nombre y hay que emitir un certificado nuevo en cada arranque, cada vez expuesto al límite.
3. **Respaldo automático con ZeroSSL:** Caddy, por defecto, prueba Let's Encrypt y si falla pasa a ZeroSSL. Para que el respaldo funcione hay que configurar un `email` en el Caddyfile.
4. **Plan C de emergencia (solo si 1-3 fallan el día de la demo):** `tls internal` (certificado autofirmado de Caddy). El navegador muestra una advertencia que se acepta a mano, y el agente necesitaría confiar en la CA de Caddy. Funciona, pero se ve feo frente al jurado: es solo para no quedarse sin demo.

### R2 — La IP pública cambia en cada arranque
Sin Elastic IP, cada vez que prendés la instancia AWS le asigna otra IP pública → otro nombre sslip.io → otro certificado + cambiar `API_BASE_URL` del agente. **Se cubre con una Elastic IP** (§6).

### R3 — La instancia queda expuesta en 443 a todo internet
Con IPs no fijas (casa y facultad), no se puede restringir por IP. Mitigaciones:
- La instancia está **apagada salvo demos/pruebas** (ya es la regla).
- Escrituras protegidas por `X-API-Key` y el agente por su clave (RF 2.3).
- **Desactivar `/docs`, `/redoc` y `/openapi.json` en producción** (pendiente que ya teníamos anotado; con el plan B pasa a ser obligatorio).
- El frontend compilado **sin `VITE_SCORING_ADMIN_KEY`** (también pendiente).
- El puerto 8001 deja de estar abierto hacia afuera.

### R4 — sslip.io caído el día de la demo
Muy poco probable, pero si pasa, el nombre no resuelve. Alternativa del mismo tipo: `nip.io` (mismo formato, otro proveedor). Implica emitir otro certificado → hacerlo con tiempo, no en el momento.

### R5 — La red de la facultad
El 443 saliente es tráfico web normal; no debería estar bloqueado. **Igual se prueba** desde los datos del celular (simula "otra red") y, si podés, una vez desde la facultad antes del 20/10.

---

## 6. Decisión que tenés que tomar: ¿Elastic IP sí o no?

| | Con Elastic IP (**recomendado**) | Sin Elastic IP |
|---|---|---|
| Costo | ~USD 3,65/mes **siempre** (AWS cobra USD 0,005/h por cada IPv4 pública, esté en uso o no) | Solo las horas que la instancia está prendida |
| URL | Fija: se configura una vez en el agente | Cambia en cada arranque |
| Certificado | Se emite una vez, dura 90 días | Uno nuevo por arranque (expuesto a R1 cada vez) |
| Riesgo el día de la demo | Bajo | Medio-alto |

Con el presupuesto de USD 20/mes y los créditos (~USD 120), la Elastic IP entra sin problema. **Recordatorio para después de la entrega final:** liberar la Elastic IP (si no, sigue cobrando aunque todo esté apagado). Agregalo al `revisar_gastos.ps1`.

---

## 7. Paso a paso

### Fase 1 — Preparación en código (sin tocar AWS) · ~1-2 h
1. Abrí VS Code, Claude Code en **plan mode**.
2. Pegá el **Prompt 1** (§8). Hace un diagnóstico de solo lectura y deja los cambios de Terraform y de la app en una rama nueva, hasta un `terraform plan`.
3. Traeme el `.md` que genera (`docs/infra/plan_b_sesion1.md`) **antes de aprobar nada**. Lo reviso contra este documento.

### Fase 2 — `terraform apply` · ~10 min
4. Con mi revisión y tu OK, autorizás el `apply` en Claude Code. Debería crear/modificar solo: Elastic IP + asociación, reglas 80/443 del Security Group, y (si se decide) quitar la exposición de 8001. **No debe reemplazar la instancia.** Si el plan dice `must be replaced` en la EC2 → frenar y traérmelo.

### Fase 3 — Instalación de Caddy y prueba de una hora · ~1-2 h (instancia prendida)
5. Pegá el **Prompt 2** (§8). Arma el script de instalación (vía SSM, sin SSH), el Caddyfile y el deploy del dashboard.
6. Prendés la instancia con tus scripts de siempre.
7. Corrés la instalación (con tu aprobación explícita en Claude Code).
8. Verificás, en este orden:
   - `https://<host>/` → carga el dashboard con **candado válido** en el navegador.
   - `https://<host>/api/health/ready` → responde OK.
   - Login del dashboard funciona y muestra datos.
   - `http://<host>/` redirige solo a `https://`.
   - `https://<host>/api/docs` → **no** debe estar disponible.
9. **Apagás la instancia** y confirmás en la consola que quedó `stopped`.

### Fase 4 — Agente apuntando al plan B · ~30 min
10. En la PC donde corre el agente: `API_BASE_URL=https://<host>/api` (es la misma variable que se iba a usar con CloudFront).
11. Prendés la instancia, corrés el agente **conectado a los datos del celular** y verificás que los eventos llegan (en el dashboard y en Postgres, no solo en el log del agente).
12. Apagás.

### Fase 5 — Documentación · ~1 h
13. Actualizar en el documento formal: RNF-13 pasa a **Implementado** (TLS extremo a extremo); describir el despliegue con Caddy y la decisión de no usar CloudFront (con la causa: verificación de cuenta pendiente con soporte). Es una decisión de ingeniería defendible frente al jurado.
14. Actualizar README de `infra/` y el manual de operación (prender → esperar → URL → apagar).

### Fase 6 — Ensayo completo · antes del 15/10
15. Desde cero, como el día de la entrega: prender → `health/ready` → dashboard → agente desde otra red → escenario de demo → apagar → `revisar_gastos.ps1`.

### Rollback (si algo sale mal)
- Detener Caddy: `sudo systemctl disable --now caddy` (por SSM). La API sigue corriendo en 8001 como antes.
- Revertir las reglas del SG y la Elastic IP con `terraform apply` sobre la rama anterior (revisando el plan).
- Nada de esto toca datos de Supabase ni Upstash.

### Si CloudFront se habilita después
No hay que elegir enseguida. Para la entrega del 75% conviene **no cambiar lo que ya está ensayado**. Después se decide: CloudFront podría ponerse adelante de Caddy (origen HTTPS), y ahí se libera la Elastic IP.

---

## 8. Prompts para Claude Code

> Ambos prompts asumen plan mode. Antes de pegarlos, reemplazá `TU_EMAIL` por tu mail real (lo usa Caddy para Let's Encrypt/ZeroSSL; no se publica).

### Prompt 1 — Diagnóstico y cambios de Terraform/app (sin tocar AWS)

```
Contexto: PFI (agente PEP + API PDP). Infraestructura Terraform en AWS, cuenta
996918499646, perfil "pfi", región us-east-2 (un SCP de la organización bloquea
las demás regiones). La API ya corre en una EC2 (sin Docker, venv, uvicorn en
el puerto 8001, administrada por Session Manager, sin SSH). CloudFront NO se
pudo crear: la cuenta tiene pendiente una verificación con soporte de AWS. Se
activa un plan B: Caddy en la propia EC2, puerto 443, certificado de Let's
Encrypt (con fallback a ZeroSSL) para el nombre <ip-con-guiones>.sslip.io,
sirviendo el dashboard compilado y haciendo reverse proxy de /api/* a
127.0.0.1:8001. Los scripts de operación viven en infra/deploy/ (usá las
convenciones y helpers de _comun.ps1: Invoke-Aws, mensajes en castellano,
PowerShell 5.1 compatible, UTF-8 con BOM).

Leé primero, si existen: docs/infra/*.md (en especial los reportes de las
sesiones de deploy y de CloudFront), infra/README*, infra/deploy/*.ps1 y el
documento docs/infra/plan_b_caddy_sin_cloudfront.md.

REGLAS
- Rama nueva desde la rama de infra más reciente (verificalo con git log):
  feature/infra-plan-b-caddy. No hagas commit ni push. Si se genera un mensaje
  de commit, que NO lleve trailer Co-Authored-By ni "Generated with".
- Prohibido correr terraform apply, terraform destroy, o cualquier comando de
  AWS que cree, modifique, prenda, apague o borre recursos. Permitido:
  comandos describe/list/get y terraform init/validate/plan.
- No borres ni modifiques el código de CloudFront más allá de lo mínimo para
  que un apply no vuelva a intentar crearlo (ver punto B.1).
- Si algo de lo que encontrás contradice este prompt, frená y reportalo en
  vez de resolverlo por tu cuenta.

PARTE A — Diagnóstico (solo lectura), reportar con evidencia:
1. Estado real: qué recursos están en el state (terraform state list) y cuáles
   faltan respecto del código. Confirmar que lo único faltante es CloudFront.
2. IP pública de la instancia: ¿es una Elastic IP o una IP automática? (mirar
   el código y aws ec2 describe-addresses / describe-instances).
3. Security Group: listar todas las reglas de ingreso actuales.
4. Sistema operativo de la AMI (distro y versión) y cómo se instala software
   hoy en user_data (dnf/yum/apt), para decidir cómo instalar Caddy.
5. Cómo está definido el servicio de la API en la instancia (systemd unit,
   usuario, puerto, bind 0.0.0.0 o 127.0.0.1).
6. Prefijo /api: en el diseño de CloudFront, ¿la API recibía las rutas con
   /api adelante o CloudFront lo quitaba? Revisar los behaviors/functions de
   CloudFront y el router de FastAPI (root_path, prefijos). Necesito saber si
   Caddy tiene que quitar el prefijo (handle_path) o mantenerlo (handle).
7. Dashboard: dónde se iba a servir el frontend compilado (S3 + CloudFront u
   otro), cómo se configura la URL de la API en el build (VITE_API_URL u otra
   variable, o hardcodeada) y si el build depende de VITE_SCORING_ADMIN_KEY.
8. Agente: confirmar que ScoringClient toma API_BASE_URL del entorno y que
   verifica TLS (no tiene verify=False).
9. Estado de /docs, /redoc y /openapi.json en la API: ¿hay forma de
   desactivarlos por variable de entorno?

PARTE B — Cambios propuestos (en la rama, sin aplicar):
1. Terraform: variable booleana (por ejemplo cloudfront_habilitado, default
   false en terraform.tfvars) que haga que los recursos de CloudFront y lo que
   dependa de ellos usen count = 0. Así un apply no vuelve a fallar.
2. Terraform: Elastic IP (aws_eip + asociación a la instancia existente).
   Verificar en el plan que la instancia NO se reemplaza.
3. Terraform: reglas de ingreso 80/tcp y 443/tcp desde 0.0.0.0/0 en el SG de
   la instancia. Proponer (sin aplicar todavía) quitar la exposición del 8001
   hacia afuera; explicar qué reglas de 8001 existen y cuáles se pueden sacar.
4. App: variable de entorno que desactive /docs, /redoc y /openapi.json en
   producción (default: activado en local, desactivado si la variable lo
   indica). Si ya existe, solo documentarla.
5. Frontend: que el build de producción use la API en ruta relativa (/api)
   cuando se sirve desde el mismo origen, y que no requiera
   VITE_SCORING_ADMIN_KEY. Mostrar el diff, no cambiar comportamiento local.
6. Correr terraform validate y terraform plan. Copiar el resumen del plan
   (add/change/destroy) y listar recurso por recurso qué cambia.

ENTREGABLE
docs/infra/plan_b_sesion1.md con: resultados de la Parte A (con la evidencia
de cada punto), lista de archivos modificados con el diff resumido, salida
resumida del plan, riesgos detectados y preguntas abiertas para el autor.
Terminá sin aplicar nada.
```

### Prompt 2 — Instalación de Caddy, deploy del dashboard y prueba

> Pegalo **después** de que el `apply` de la Fase 2 esté hecho y revisado.

```
Contexto: continuación del plan B del PFI (ver
docs/infra/plan_b_caddy_sin_cloudfront.md y docs/infra/plan_b_sesion1.md).
El apply ya creó la Elastic IP y las reglas 80/443. Cuenta 996918499646,
perfil "pfi", región us-east-2. La instancia se administra por Session
Manager (sin SSH). Scripts en infra/deploy/ con helpers de _comun.ps1,
PowerShell 5.1, mensajes en castellano, UTF-8 con BOM.

REGLAS
- Misma rama feature/infra-plan-b-caddy. Sin commit ni push. Sin trailer
  Co-Authored-By ni "Generated with".
- Prohibido terraform apply/destroy y comandos que borren recursos.
- Prender la instancia, correr comandos por SSM en ella y apagarla SOLO con
  mi aprobación explícita en el momento, comando por comando.
- Al terminar cualquier prueba, la instancia tiene que quedar apagada y
  verificada como "stopped".

QUÉ ARMAR
1. infra/deploy/caddy/Caddyfile, con este esquema (ajustar handle vs
   handle_path según el punto A.6 de la sesión 1):

   {
       email TU_EMAIL
   }
   {$PFI_HOST} {
       encode gzip
       handle_path /api/* {
           reverse_proxy 127.0.0.1:8001
       }
       handle {
           root * /srv/pfi-frontend
           try_files {path} /index.html
           file_server
       }
   }

   PFI_HOST se calcula a partir de la Elastic IP (puntos -> guiones +
   ".sslip.io"). No usar "tls internal" salvo como opción documentada de
   emergencia, comentada.
2. infra/deploy/instalar_caddy.ps1: instala Caddy en la instancia vía SSM
   (aws ssm send-command), según la distro detectada en la sesión 1. Preferir
   el método oficial de Caddy para esa distro; si no hay repo oficial, el
   binario oficial de GitHub Releases verificando el checksum. Crear usuario
   de sistema caddy, unit de systemd con permiso para el puerto 443
   (AmbientCapabilities=CAP_NET_BIND_SERVICE), datos en /var/lib/caddy
   (persisten en el EBS), Caddyfile en /etc/caddy/Caddyfile, variable PFI_HOST
   en un EnvironmentFile. Idempotente: si ya está instalado, no reinstalar.
   Mostrar la salida del comando SSM.
3. infra/deploy/deploy_frontend.ps1: compila el dashboard en modo producción
   (API relativa /api, sin VITE_SCORING_ADMIN_KEY) y lo sube a
   /srv/pfi-frontend en la instancia. Sin SSH: proponer el mecanismo (por
   ejemplo, subir el zip a un bucket S3 existente del proyecto y bajarlo desde
   la instancia por SSM). Si hace falta un bucket o permiso de IAM nuevo,
   frenar y explicarlo antes, porque implica un apply.
4. Actualizar el script de prender para que, al terminar, espere a que
   https://<PFI_HOST>/api/health/ready responda y muestre la URL final.
5. Agregar a revisar_gastos.ps1 la detección de Elastic IPs asignadas
   (aws ec2 describe-addresses) con su costo aproximado mensual.

PRUEBA (con mi aprobación paso a paso)
a. Prender la instancia.
b. Correr instalar_caddy.ps1 y deploy_frontend.ps1.
c. Ver journalctl -u caddy: confirmar qué emisor dio el certificado
   (Let's Encrypt o ZeroSSL). Si falla por rate limit, reportar el error
   textual y NO reintentar en bucle.
d. Verificar con curl desde mi PC:
   - https://<PFI_HOST>/api/health/ready -> 200
   - https://<PFI_HOST>/ -> 200 y HTML del dashboard
   - http://<PFI_HOST>/ -> redirección a https
   - https://<PFI_HOST>/api/docs y /api/openapi.json -> no disponibles
   - certificado válido (sin -k / sin ignorar errores de TLS)
e. Apagar la instancia y confirmar "stopped".

ENTREGABLE
docs/infra/plan_b_sesion2.md con: archivos creados, salida de cada
verificación, emisor y fecha de vencimiento del certificado, URL final para
el agente (API_BASE_URL), problemas encontrados y estado final de la
instancia.
```

---

## 9. Checklist final (antes del 20/10)

- [ ] Caso de soporte revisado el 10/10 y decisión tomada
- [ ] Sesión 1 revisada (plan sin reemplazo de la EC2)
- [ ] `apply` hecho: Elastic IP + 80/443
- [ ] Caddy instalado, certificado válido emitido (anotar emisor y vencimiento)
- [ ] Dashboard y `/api/health/ready` OK por HTTPS
- [ ] `/docs` y `/openapi.json` desactivados
- [ ] 8001 sin exposición pública (o justificada)
- [ ] Agente enviando eventos por HTTPS desde otra red (datos del celular), confirmado en dashboard y en Postgres
- [ ] Ensayo completo hecho, instancia apagada y `revisar_gastos.ps1` limpio
- [ ] Documento formal: RNF-13 actualizado y decisión de despliegue explicada
- [ ] Recordatorio post-entrega final: liberar la Elastic IP
