# Seguridad: credenciales y canal agente↔API (E75)

Diagnóstico de solo lectura hecho el 2026-10-09, en la rama `revision-codigo-e75`. El único archivo creado es este. No hubo commits ni push, y no se ejecutó nada con efecto real: ni terraform (`plan`/`apply`), ni AWS CLI, ni la EC2, ni servicios externos.

**Cómo se trataron los secretos.** No se copió ningún valor. Para saber si un secreto filtrado sigue vigente, sus valores se compararon dentro de un script contra `.env`, `api/.env` y el `infra/terraform.tfstate` local. Esos tres archivos no están versionados. El script solo imprimió booleanos (igual / distinto) y longitudes.

Contexto: la devolución del profesor marca el objetivo 7 como no cumplido:

> Proteger las credenciales del sistema y el canal entre sus componentes mediante cifrado en tránsito y autenticación mutua entre el agente y la API.

Señala dos huecos:

1. La clave de administrador puede quedar expuesta en el navegador.
2. No hay mTLS ni firma de las respuestas del PDP.

---

## 1. Canal agente → API

### URL base, TLS y timeouts

| Aspecto | Qué hay | Dónde |
|---|---|---|
| URL base | Flag `--api-url`. **No hay variable de entorno.** Default `http://127.0.0.1:8001` | `agent/main.py:90`, `agent/config.py:52` |
| URL en el runbook de AWS | `--api-url https://3-147-149-208.sslip.io/api` | `docs/infra/plan_b_sesion2.md` §4 |
| Tarea programada del agente | Default `http://127.0.0.1:8001` | `scripts/install_agent_task.ps1:12` |
| Verificación del certificado | `requests.Session` sin `verify=`, o sea el default `verify=True` contra el bundle de `certifi`. **Correcto:** no hay `verify=False` en ningún lado (grep en `agent/` y `scripts/`) | `agent/api_client.py:65,89` |
| Timeout | `timeout_sec=30.0`, un solo valor que cubre conexión y lectura | `agent/api_client.py:56,89` |
| Reintentos | 2 reintentos con backoff exponencial de 0.25 s más jitter, ante ConnectionError, Timeout y 5xx | `agent/api_client.py:57-58,81-99` |
| Credencial | Header `X-API-Key`, fijado en la sesión | `agent/api_client.py:69-70` |
| Origen de la key | `SCORING_AGENT_KEY`; **si falta, usa `SCORING_ADMIN_KEY`** | `agent/config.py:55,187-188` |

### ¿Puede hablar en HTTP plano fuera de localhost? Sí

`--api-url` acepta cualquier esquema y cualquier host: no hay validación. Si alguien pasa `http://3-147-149-208.sslip.io/api`, pasa esto:

1. El `POST /api/eventos` sale **en claro por el puerto 80**, que está abierto a `0.0.0.0/0` (sección 1, SG). Lleva el header `X-API-Key` y el cuerpo del evento.
2. Caddy responde `308` y redirige a https.
3. `requests` sigue el 308 conservando método y cuerpo, y la segunda petición sí va por TLS.

Visto desde afuera, el agente "funciona". Pero **la key y el evento viajan en claro una vez por cada evento**, y nada lo avisa: HSTS no aplica a `requests`.

Arreglo de esfuerzo S, del lado del agente: en `AgentConfig.validate()` o en `ScoringClient.__post_init__`, rechazar `http://` salvo que el host sea `127.0.0.1`, `::1` o `localhost`. Son unas 5 líneas.

### Caddy (plan B)

Archivos: `infra/deploy/caddy/Caddyfile` e `infra/deploy/caddy/instalar_caddy.sh`. Se instalan por SSM con `infra/deploy/instalar_caddy.ps1`.

| Aspecto | Qué hay |
|---|---|
| Dominio | `{$PFI_HOST}`, que vale `<ip-con-guiones>.sslip.io`. Lo calcula `instalar_caddy.ps1:56` a partir de la Elastic IP. El host se valida contra la regex `^[0-9]+-[0-9]+-[0-9]+-[0-9]+\.sslip\.io$` (`instalar_caddy.sh:31`) |
| Certificado | HTTPS automático de Caddy: Let's Encrypt por HTTP-01, con ZeroSSL de respaldo. Verificado en `docs/infra/plan_b_sesion2.md` §3c: `CN=3-147-149-208.sslip.io`, emisor LE `YE2`, vence el 2027-01-04. `tls internal` está comentado como emergencia (`Caddyfile:12-15`) |
| HTTP → HTTPS | Redirección automática de Caddy con `308`, verificada en sesión 2 §3d |
| Proxy | `handle_path /api/*` → `reverse_proxy 127.0.0.1:8001`, quitando el prefijo `/api` (`Caddyfile:19-21`). El resto es la SPA desde `/srv/pfi-frontend` |
| Bind de la API | La unit del `user_data` arranca con `--host 0.0.0.0` (`infra/user_data.sh.tftpl:230`). El drop-in que crea `instalar_caddy.sh:104-113` la reescribe a `--host 127.0.0.1`. Verificado con `ss` (sesión 2 §3e): `LISTEN 127.0.0.1:8001`, y Caddy en `*:80` y `*:443` |
| Docs públicos | `SCORING_DISABLE_DOCS=1`: `/api/docs` y `/api/openapi.json` dan 404 (verificado) |
| Cabeceras | **No hay HSTS ni CSP.** Caddy no agrega HSTS por defecto. Sin CSP, un XSS en el dashboard podría leer `sessionStorage` (sección 3) |

Nota de robustez: si la instancia se recrea (por ejemplo, por un cambio en `user_data`) y no se vuelve a correr `instalar_caddy.ps1`, la API vuelve a escuchar en `0.0.0.0:8001`. El SG lo tapa, porque no hay regla para el 8001 en el plan B, pero es una sola capa de defensa.

### Security groups (`infra/main.tf`)

| Regla | Puerto | Origen | Condición |
|---|---|---|---|
| `api_cloudfront` | 8001 (`var.api_port`) | prefix list de CloudFront | Solo si `cloudfront_habilitado = true`. En `terraform.tfvars` local está en `false` (es el default, `variables.tf:98`), así que **no se crea** |
| `http_80` | 80 | `0.0.0.0/0` | Siempre (`main.tf:64-71`): ACME HTTP-01 y redirección |
| `https_443` | 443 | `0.0.0.0/0` | Siempre (`main.tf:73-80`): dashboard y `/api/*` |
| SSH | — | — | No hay. La administración va por SSM |
| egress | todos | `0.0.0.0/0` | `main.tf:82-87` |

Como las IP de casa y de la facultad no son fijas, restringir el 443 por origen no es viable. El comentario de `main.tf:24-25` registra además que **en la red de la facultad solo pasa el 443**, y eso condiciona las opciones de mTLS (sección 5).

---

## 2. Autenticación de la API

### `require_agent_key` y las keys por agente

`api/app/scoring/auth.py:106-132`. El orden de evaluación es:

1. Si `X-API-Key` coincide con `SCORING_ADMIN_KEY` (`hmac.compare_digest`), pasa. Es un bypass, superset de las keys de agente.
2. Si no, busca `sha256(key)` en Redis en `scoring:agent_key:{hash}` (`_agent_key_lookup`, `auth.py:79-85`). Si la entrada existe y tiene `enabled=true`, pasa.
3. Si no hay admin key **ni** ninguna agent key cargada (`agent_key_configurada`, un SCAN), hay fail-open; con `STRICT_AUTH` da 503.
4. En cualquier otro caso, 401.

La entrada en Redis se crea con `scripts/manage_agent_key.py alta <agent_id>` y tiene la forma `{agent_id, enabled, created_at, label}`.

**No hay validación cruzada: la identidad de la key se descarta.** `require_agent_key` devuelve `None` y se usa como `dependencies=[Depends(require_agent_key)]`. Por eso ni `post_evento` (`routes.py:180`) ni `confirmar_accion` (`routes.py:260-282`) llegan a ver el `agent_id` de la key. En consecuencia:

- `evento.uid` puede ser cualquiera: una key válida manda eventos a nombre de cualquier usuario. Esto confirma lo que dice el documento.
- `evento.params["agent_id"]` lo arma el agente (`agent/collectors.py:494`) y la API no lo contrasta con nada.
- `POST /usuarios/{uid}/confirmar-accion` acepta cualquier `uid`, así que una key puede falsear la confirmación de enforcement de otro usuario.

**Dónde haría falta la validación:**

1. `auth.py`: que `require_agent_key` devuelva la entrada, o `None` cuando pasó por admin o fail-open.
2. `routes.py:180`: recibirla como parámetro, `agente = Depends(require_agent_key)`, en vez de ponerla en `dependencies=[...]`.
3. En `post_evento`, **antes** del dedup (`routes.py:186`, para que un evento ajeno no reciba la respuesta cacheada de otro): si `agente` no es `None`, exigir `evento.params.get("agent_id") == agente["agent_id"]` y `evento.uid in agente["uids"]`. Si no se cumple, 403.
4. En `confirmar_accion` (`routes.py:270`), exigir `uid in agente["uids"]`.
5. `scripts/manage_agent_key.py alta`: agregar `--uid` (repetible) y guardar `uids` en la entrada. Hace falta porque el runbook corre el agente con `--uid demo-pfi`, mientras que el `agent_id` por defecto es `host-usuario`. No se puede asumir `uid == agent_id`.

**Qué rompería:**

| Afectado | Efecto |
|---|---|
| Keys ya cargadas en Upstash (sin `uids`) | Quedan rechazadas. Hay que volver a darlas de alta, o tratar la falta de `uids` como "solo agent_id" en una transición |
| `api/tests/test_require_agent_key.py` (8 tests) | Hay que adaptarlos al nuevo valor de retorno. Se suman tests de 403 por cruce |
| Agente | Un 403 por desajuste cuenta como error de auth (`AUTH_STATUS_CODES`, `api_client.py:22`). El circuit breaker abre a los 3 y bufferiza: es el comportamiento correcto, pero tiene que quedar documentado |
| Scripts de demo y regresión | **No se rompen.** Todos los que postean eventos (`ensayo_demo_pep.py`, `simulator.py`, `simulate_day_pass.py`, `run_regression_test.py`, `caso_*.py`, etc.) usan `SCORING_ADMIN_KEY`, que sigue siendo bypass. `demo_exfil.py` no postea |
| Contrato del evento | Sin cambios: `agent_id` ya viaja en `params` desde el prerequisito 1 |

### Modo permisivo y `SCORING_STRICT_AUTH`

| Tier | Configuración | `STRICT_AUTH` ≠ 1 | `STRICT_AUTH=1` |
|---|---|---|---|
| Dashboard (`require_api_key`, `auth.py:88-103`) | Sin `SCORING_API_KEY` ni `SCORING_ADMIN_KEY` | **Abierto** | 503 |
| | Alguna de las dos configurada | Valida (401) | Valida (401) |
| Agente (`require_agent_key`) | Sin admin key **y** sin agent keys en Redis | **Abierto** | 503 |
| | Admin key **o** al menos una agent key | Valida (401) | Valida (401) |
| Admin (`require_admin_key`, `auth.py:135-147`) | Sin `SCORING_ADMIN_KEY` | **Abierto** | 503 |
| | Con admin key | Valida (403) | Valida (403) |
| Login (`authenticate`, `auth.py:169-199`) | Password ausente, igual al ejemplo o placeholder | Rechaza siempre | Rechaza siempre |
| | Password OK pero sin la key del tier | Devuelve `api_key=None`: el dashboard queda en el modo abierto del tier | Rechaza |

Matiz: en el tier agente, una agent key cargada en Redis "enciende" la validación aunque falte la admin key. Pero los tiers dashboard y admin siguen abiertos si faltan sus env vars.

### Qué está activo en la nube

- `/etc/scoring/config.env` fija `SCORING_STRICT_AUTH=1` (`infra/user_data.sh.tftpl:105`): fail-closed.
- Según el `infra/terraform.tfstate` local (refresh del 2026-10-06, serial 54), en los parámetros SSM:
  - `SCORING_ADMIN_KEY` y `SCORING_API_KEY` están **cargadas** (64 caracteres, distintas de las del `.env` local). La auth está activa.
  - **`ADMIN_PASSWORD` y `OPERADOR_PASSWORD` siguen con el placeholder `TU_PASSWORD_ACA`.**
    - `fetch-secrets.sh` solo omite `PLACEHOLDER_CARGAR_MANUALMENTE` (`user_data.sh.tftpl:147,169`), así que el placeholder llega al entorno.
    - Después `authenticate()` lo rechaza (`auth.py:152,160`).
    - Consecuencia: **en la EC2 no se puede hacer login en el dashboard con ningún usuario.**
    - Salvedad: si los valores se cargaron por consola después de ese refresh, el tfstate no lo refleja. Hay que verificarlo en vivo (sección 6).
  - `HMAC_SECRET_KEY` y `ANONYMIZATION_SALT` siguen en `PLACEHOLDER_CARGAR_MANUALMENTE`. Sus módulos ya no existen, así que son parámetros muertos.
- Las agent keys no están en SSM: viven en Upstash. Además, **Redis y Supabase son los mismos para la API local y la de la EC2**: `REDIS_URL` y `SUPABASE_DB_URL` de SSM son iguales a las del `.env` raíz. Una agent key sirve contra las dos APIs, y el runbook ya exige tener apagada la local (`docs/infra/runbook_demo.md` §5).

### `SCORING_ADMIN_KEY`: dónde se usa y quién la conoce

**Uso:**

- Tier admin: `reset`, `DELETE /usuarios`, todos los `PUT /config/*`, `POST /config/auditoria`, `POST /config/reentrenamiento-log` y `/admin/reload-artifacts`.
- Superset del tier dashboard.
- **Bypass del tier agente** en `/eventos` y `/confirmar-accion`.

**Quién la conoce:**

| Dónde | Detalle |
|---|---|
| SSM `/pfi-ueba/SCORING_ADMIN_KEY` | Origen del valor |
| EC2 | `/etc/scoring/api.env` (0600, root) y el entorno del proceso uvicorn |
| **Cualquier navegador que haga login como admin** | `POST /auth/login` la devuelve en claro (`auth.py:188`, `routes.py:719-732`) y queda en `sessionStorage` (sección 3) |
| El autor | La usa para el reset de cierre de demo (`runbook_demo.md` §7) |
| `infra/terraform.tfstate` local | En claro: Terraform guarda el valor de los `SecureString` al hacer refresh. Está gitignored |
| Scripts de `scripts/` | Por variable de entorno |
| **El host del agente, si no define `SCORING_AGENT_KEY`** | Fallback de `agent/config.py:187-188`. En ese caso el agente anda con la clave maestra |

---

## 3. Clave de administración en el frontend (hueco 1)

### ¿Entra en el bundle?

**En el build de AWS, no.** Lo verifiqué:

- `desplegar_frontend.ps1` compila con `npm run build -- --mode aws`. Usa `frontend/.env.aws`, versionado, con `VITE_SCORING_ADMIN_KEY` vacío (longitud 0).
- En `frontend/dist/assets/index-DO0bF9dk.js` (build del 2026-10-06), el fallback compila a `sessionStorage.getItem(...)||void 0`.
- El valor de la key de `frontend/.env` **no aparece** en `dist/`.
- `desplegar_frontend.ps1:60-78` hace ese mismo chequeo antes de subir.

**En un build común, sí.** `npm run build` sin `--mode aws`, o `npm run dev`, hornea `VITE_SCORING_ADMIN_KEY` de `frontend/.env` (no versionado; 18 caracteres, la misma admin key de desarrollo del `.env` raíz):

- `frontend/src/lib/dashboardAuth.ts:3,15` usa `ENV_FALLBACK`.
- Esa key de desarrollo es **distinta** de la de SSM, pero aparece en 3 docs de HEAD (sección 4).

### Variables `VITE_*`

Solo hay dos (`frontend/src/vite-env.d.ts:4-5`):

- `VITE_API_URL`: no es secreto.
- `VITE_SCORING_ADMIN_KEY`: es secreto, y como toda `VITE_*` termina en el JS público si tiene valor.

### Login y `X-API-Key`: el hueco real hoy

El hueco no está en el bundle, está en la respuesta del login:

1. `LoginPage.tsx:23` → `POST /auth/login` → `authenticate()` devuelve **la `SCORING_ADMIN_KEY` misma** (o la `SCORING_API_KEY` para el operador).
2. `setDashboardKey()` la guarda en `sessionStorage` (`dashboardAuth.ts:18-19`).
3. `get`, `put`, `postWithKey` y `del` la mandan como `X-API-Key` (`frontend/src/api/client.ts:44-95`).

Consecuencias:

- Es la clave maestra: también sirve para `DELETE /usuarios` y para mandar eventos como agente.
- **No vence ni se puede revocar** por sesión. Cerrar sesión solo la borra del navegador (`clearDashboardKey`). Revocarla implica rotar la clave en SSM y reiniciar.
- La lee cualquier script del origen (un XSS, una extensión) y cualquiera con las devtools abiertas. No hay CSP.
- `ProtectedShell` (`App.tsx:85-107`) solo mira si hay un rol en `sessionStorage`: **es un control de interfaz, no de seguridad.** Quien tenga la key no necesita el dashboard.

### Alternativas

| Opción | Esfuerzo | API | Frontend |
|---|---|---|---|
| **(a) Token de sesión opaco en Redis (recomendada)** | S-M | `login` genera `secrets.token_urlsafe(32)` y guarda `scoring:session:{sha256}` → `{role, expira_epoch}`, con TTL de unas 8 h según el patrón "epoch en el valor" de `dedup_service`/`notif_cooldown`, porque `_InMemoryRedis` no soporta `expire`. `require_api_key` y `require_admin_key` aceptan, además de la key fija, un token vigente del rol que corresponde. `POST /auth/logout` lo borra. `LoginOut.api_key` pasa a ser el token. `list_uids` excluye el prefijo `session:` (mismo fix que `agent_key:`). Sin dependencias nuevas ni secretos nuevos en SSM | Casi nada: el campo que devuelve el login ya se guarda y se manda como `X-API-Key`. Quitar `VITE_SCORING_ADMIN_KEY` (`dashboardAuth.ts:3,15`, `vite-env.d.ts:5`, `.env*`). Llamar a logout al salir |
| (b) Cookie HttpOnly + Secure + SameSite=Strict | M | Igual que (a), pero el token va en `Set-Cookie`, y `require_*` lee la cookie. Hace falta pensar el CSRF: SameSite=Strict más un header propio obligatorio | `fetch(..., {credentials:'include'})` y sacar el manejo de la key. En la nube es same-origin vía Caddy, así que funciona. En desarrollo (5173 contra 8001) hace falta el proxy de Vite. El token deja de ser legible por JS |
| (c) JWT firmado (HMAC) de corta duración | M | Hace falta un secreto de firma nuevo (parámetro SSM → `secrets.tf` → **terraform apply**), y PyJWT o una implementación a mano. No se puede revocar antes de que venza sin una lista negra | Igual que (a) |
| (d) OIDC con Keycloak (ya existe para IAM) | L | Validación de tokens OIDC, client público con PKCE | Flujo de login nuevo. Fuera de alcance para el 20/10 |

Con (a), la `SCORING_ADMIN_KEY` queda solo en SSM, en la EC2 y en las herramientas del autor. **Ningún navegador la vuelve a ver.**

---

## 4. Secretos en el repo

### Commiteados

Repo público, según `docs/audit-secrets-history.md`. Ningún valor se reproduce acá.

| # | Tipo | Dónde está hoy en HEAD | Commit de entrada | ¿Sigue vigente? |
|---|---|---|---|---|
| 1 | **Gmail App Password** (`SMTP_PASSWORD`, 16 caracteres) | **SÍ:** `docs/general/backlog_viejo_20260827.md:28` y `:60` | `c3e0534` (2026-08-10) en `api/.env.example:17`. Siguió en `b223379`, `f5c353f` y `6d93398` (2026-08-27, fecha en que entró el doc de backlog) | **Sí, y no se rotó: es el mismo valor que hoy está en SSM (según el tfstate) y en `api/.env`.** 67 de 72 ramas remotas contienen `c3e0534` |
| 2 | Google / Gemini API key (53) | No | `c3e0534`, en `api/.env.example:22` | **Rotada:** el valor del historial no coincide con el actual de SSM ni de `api/.env`. Sigue en el historial público, conviene confirmar que la vieja esté revocada en AI Studio |
| 3 | Email personal (`SMTP_USER`) | Sí, en 10 docs (`docs/archivo/hoja_comandos_demo_grabada.md`, `docs/general/fix_notificar_admin_smtp.md`, `docs/infra/plan_b_sesion2.md`, entre otros) | `c3e0534` y siguientes | Es PII, no un secreto |
| 4 | Admin key de **desarrollo local** (18) | Sí: `docs/general/diagnostico_migracion_aws_20260902.md`, `docs/general/manual_grabacion_6_escenas.md`, `docs/general/preguntas_abiertas_migracion_aws_20260905.md` | `e068605` y siguientes | Es la del `.env` raíz y `frontend/.env`. **No es la de producción.** Abre solo la API local (loopback), pero esa API apunta al mismo Upstash y Supabase |
| 5 | Prefijos de 2 caracteres más longitud de los secretos 1 a 3 | `docs/audit-secrets-history.md` | — | Filtra poco, pero conviene dejar solo la longitud |

Otros resultados:

- Escaneo por patrones sobre HEAD (`AKIA…`, `AIza…`, `ghp_`, `github_pat_`, `sk-`, `xox?-`, bloques `PRIVATE KEY`, `AQ.…`, y URLs `postgres://` o `redis://` con contraseña): **0 hallazgos reales**. Lo mismo en `*.ipynb`, `*.py`, `*.ps1` y `*.sh`.
- `REDIS_URL`, `SUPABASE_DB_URL`, `SCORING_ADMIN_KEY` y `SCORING_API_KEY` de producción **no aparecen** en HEAD ni en el historial (`git log -S` sobre todas las refs).
- Archivos versionados con formato de secreto: `.env.example`, `api/.env.example`, `frontend/.env.example` y `frontend/.env.aws` (todos placeholders o vacíos), `infra/terraform.tfvars.example`, `infra/secrets.tf` (solo placeholders) y el `Caddyfile` (sin secretos: el email va en `/etc/caddy/pfi.env` en la instancia).
- No versionados (gitignored): `.env`, `api/.env`, `frontend/.env`, `infra/terraform.tfvars`, `infra/terraform.tfstate` y `.backup`, y `tfplan_check.binary`. **El tfstate guarda descifrados los 9 SecureString cargados.** Es local, pero es la copia más completa de las credenciales de producción fuera de AWS.
- `2757550` (2026-10-03) es un checkpoint en `refs/agents/...` que vuelve a contener varios de estos valores. Es una ref local, no una rama, y no está en `origin`.

### Credenciales de producción

Viven en **SSM Parameter Store** (`infra/secrets.tf`): 11 parámetros `SecureString` en el tier Standard, cifrados con la key gestionada `alias/aws/ssm`. Terraform crea el contenedor con un placeholder y `ignore_changes=[value]`; el autor carga el valor real por consola.

La EC2 los lee así:

1. `/usr/local/bin/fetch-secrets.sh` (`user_data.sh.tftpl:140-198`) llama a `aws ssm get-parameter --with-decryption` por cada nombre.
2. Usa el rol de instancia (`infra/iam.tf:48-69`: `ssm:GetParameter(s)` y `kms:Decrypt`), con IMDSv2 obligatorio (`main.tf:111-115`).
3. Escribe `/etc/scoring/api.env` con permisos 0600 root, omitiendo placeholders y valores multilínea.
4. La unit lo carga como `EnvironmentFile`, y `ExecStartPre=+` lo vuelve a leer en cada arranque (`user_data.sh.tftpl:226-229`).

`SCORING_AGENT_KEY` no está en SSM: las agent keys viven en Redis, guardadas como hash.

---

## 5. Factibilidad de mTLS con la infra actual

### Dónde exigir el certificado de cliente

En Caddy, la política TLS (`tls { client_auth { … } }`) es **por sitio**, y el sitio se elige por SNI en el handshake. Pedir certificado solo para una ruta no es posible: el handshake ocurre antes de conocer la ruta. Hay tres opciones:

| Opción | Cómo | A favor | En contra | ¿`terraform apply`? |
|---|---|---|---|---|
| **1. Subdominio en :443 (recomendada)** | Segundo sitio `agente.{$PFI_HOST}`. sslip.io resuelve prefijos: `agente.3-147-149-208.sslip.io` → misma IP. Lleva `client_auth require_and_verify` y proxy solo a `/eventos` y `/usuarios/*/confirmar-accion` | El navegador nunca recibe un pedido de certificado. Usa el 443, que es lo único que pasa en la facultad. El SG no cambia | Un segundo certificado de LE sobre `sslip.io` (riesgo R1 de rate limit, `docs/infra/plan_b_caddy_sin_cloudfront.md`). Hay que aflojar la regex de host de `instalar_caddy.sh:31` o pasar el subdominio aparte. Con client auth, Caddy exige que el Host coincida con el SNI (bien: no se puede saltear el sitio con mTLS) | **No** |
| 2. Otro puerto (8443) | Sitio `{$PFI_HOST}:8443` con client auth. Reusa el mismo certificado, porque va por hostname | No pide un certificado de LE nuevo | **La red de la facultad solo deja pasar el 443** (`main.tf:24-25`). Hace falta una regla nueva en el SG | **Sí** (no reemplaza la instancia; cuesta USD 0) |
| 3. `verify_if_given` en el sitio actual más un matcher | `client_auth { mode verify_if_given … }` y en `/api/eventos*` y `/api/usuarios/*/confirmar-accion` un `@sincert expression {http.request.tls.client.fingerprint} == ""` → `respond 403` | Sin certificado nuevo ni apply | El servidor manda CertificateRequest a todos: en Windows, Chrome y Edge pueden mostrar el **diálogo de selección de certificado** en el dashboard si el usuario tiene alguno instalado. Mezcla las dos políticas en un solo sitio | No |

Boceto del Caddyfile para la opción 1 (sin probar):

```caddyfile
agente.{$PFI_HOST} {
	tls {
		client_auth {
			mode require_and_verify
			trusted_ca_cert_file /etc/caddy/agentes_ca.pem
		}
	}
	@agente path /api/eventos /api/usuarios/*/confirmar-accion
	handle @agente {
		uri strip_prefix /api
		reverse_proxy 127.0.0.1:8001 {
			header_up X-Client-Cert-Fingerprint {http.request.tls.client.fingerprint}
			header_up X-Client-Cert-Subject {http.request.tls.client.subject}
		}
	}
	handle { respond 404 }
}

{$PFI_HOST} {
	# ...sitio actual, más:
	request_header -X-Client-Cert-Fingerprint
	request_header -X-Client-Cert-Subject
	# opcional: rechazar /api/eventos acá para obligar a usar el sitio con mTLS
}
```

### Cómo le llega la identidad a la API

Caddy inyecta el fingerprint SHA-256 del certificado en `X-Client-Cert-Fingerprint`. `header_up` pisa cualquier valor que mande el cliente, y en el sitio del dashboard se borra con `request_header -…`.

El header es confiable **solo porque uvicorn escucha en `127.0.0.1`**: nadie llega a la API sin pasar por Caddy. Por eso conviene fijar también `--host 127.0.0.1` en la unit base (`user_data.sh.tftpl:230`), no solo en el drop-in. Ojo: cambiar el `user_data` reemplaza la instancia (`main.tf:135`).

En la API:

- Guardar `cert_fingerprint` en la entrada `scoring:agent_key:{hash}`, con `manage_agent_key.py alta --cert agente.crt`.
- En `require_agent_key`, exigir que el fingerprint del header coincida con el de la entrada de la key.
- Encadenado con la validación de la sección 2 (`params.agent_id` y `uid`), queda la cadena **certificado ↔ key ↔ agent_id ↔ uid**.

En local, sin Caddy y sin header, se puede apagar con un flag (por ejemplo `SCORING_REQUIRE_CLIENT_CERT=1` solo en `config.env`).

### Del lado del agente

- **Cliente HTTP:**
  - En `ScoringClient.__post_init__` (`agent/api_client.py:67-70`): `self._session.cert = (crt, key)` cuando estén configurados.
  - Nuevas `AGENT_CLIENT_CERT` y `AGENT_CLIENT_KEY` (variable de entorno más flag) en `AgentConfig` (`agent/config.py:180`) y `build_parser` (`agent/main.py:81`).
  - Opcional: `AGENT_CA_BUNDLE` para `session.verify` si se usara `tls internal`.
  - Lo usan el agente y `scripts/simulator.py`, que comparten `ScoringClient`.
- **Almacenamiento en Windows:**
  - `requests` necesita certificado y clave en PEM, **con la clave sin passphrase**: no soporta claves cifradas.
  - Ubicación propuesta: `%ProgramData%\pfi-agent\` (fuera de `DEMO_ROOT`, para que el enforcement no la toque), con `icacls` que dé acceso solo al usuario del agente y a SYSTEM.
  - Usar el almacén de certificados de Windows (clave no exportable) requeriría una dependencia nueva (`truststore` no sirve para certificados de cliente; habría que ir a `requests-pkcs12` o `wincertstore`). No se justifica para el PFI.
- **Aprovisionamiento:**
  - CA propia offline con `openssl` (ya viene en Git Bash) o `step`.
  - Un certificado por agente, con `CN=<agent_id>`, `extendedKeyUsage=clientAuth` y validez corta (30-90 días).
  - La clave de la CA queda fuera del repo y de la EC2: en la instancia solo se sube `agentes_ca.pem`.
- **Revocación:**
  - Caddy no consulta CRL ni OCSP para certificados de cliente.
  - Opción práctica: revocar **en la API**, con `enabled=false` en la entrada que tiene el fingerprint (inmediato; reusa `manage_agent_key.py revocar`).
  - Alternativa: `trusted_leaf_cert_file` por agente en Caddy, borrar el certificado y hacer `caddy reload` por SSM.
  - La validez corta acota el daño en ambos casos.

### Terraform y `user_data`

| Opción | Cambios | Apply |
|---|---|---|
| Opción 1 (subdominio) | **Ninguno en Terraform.** `instalar_caddy.ps1` ya manda archivos embebidos en base64 por SSM: se suma `agentes_ca.pem` y el Caddyfile nuevo. Hay que relajar la validación del host en `instalar_caddy.sh:31` | No hace falta. Mandar comandos por SSM sí requiere la instancia prendida y tu autorización |
| Opción 2 (8443) | Una `aws_vpc_security_group_ingress_rule` nueva | **`terraform apply`**: no reemplaza la instancia y cuesta USD 0, pero necesita autorización |
| Fijar `--host 127.0.0.1` en la unit base | Cambio en `user_data` | **Reemplaza la instancia.** No hacerlo antes de la demo; el drop-in alcanza |

### Prueba en local, sin AWS

**Variante A, sin Caddy ni dependencias nuevas:** uvicorn con TLS y verificación de cliente.

```bash
openssl req -x509 -newkey rsa:2048 -nodes -keyout ca.key -out ca.pem -days 30 -subj "/CN=pfi-ca-local"
# certificado de servidor para 127.0.0.1 y certificado de cliente CN=<agent_id>, firmados por ca.key
cd api && uvicorn app.scoring.main:app --port 8443 \
  --ssl-keyfile srv.key --ssl-certfile srv.crt --ssl-ca-certs ../ca.pem --ssl-cert-reqs 2
curl --cacert ca.pem https://127.0.0.1:8443/health                                  # → falla el handshake
curl --cacert ca.pem --cert agente.crt --key agente.key https://127.0.0.1:8443/health  # → 200
```

En este modo no hay header de fingerprint: sirve para probar el agente (`cert=`) y el rechazo en el handshake.

**Variante B, con Caddy para Windows:** un solo binario. Caddyfile local con `localhost`/`agente.localhost`, `tls internal`, la misma `client_auth` y `reverse_proxy 127.0.0.1:8001`. Así se prueba el header que inyecta Caddy y la validación en la API. El agente necesitaría confiar en la CA local de Caddy (`session.verify=<root.crt>`).

### Firma de respuestas del PDP

El agente ya verifica el certificado del servidor (`verify=True` contra la cadena de Let's Encrypt). TLS le garantiza que la respuesta (`nivel_sugerido`, `accion_id`) viene del servidor legítimo y no fue alterada en el camino.

Firmar cada respuesta con una clave del PDP solo agregaría dos cosas:

- No repudio, o sea una prueba guardable de qué decidió el PDP.
- Protección frente a un proxy comprometido. El tramo Caddy→uvicorn es loopback en el mismo host.

Con TLS verificado (y mTLS para la otra dirección), **no hace falta**. Alcanza con documentarlo como decisión de diseño y citar la verificación de TLS de la sección 6.

### Esfuerzo y riesgo

| | |
|---|---|
| Esfuerzo | **L** en total (unos 2-3 días). Encima de B, mTLS suma **M**: Caddyfile y CA, parámetros del agente, fingerprint en la API, script de alta, pruebas locales |
| Riesgo para la demo del 20/10 | **Medio-alto**. Toca el Caddy en producción, pide un segundo certificado de LE sobre un dominio compartido y agrega un paso más de aprovisionamiento en la PC de la demo. Mitigación: subdominio aparte (el sitio actual no cambia) y volver atrás quitando el bloque y haciendo `caddy reload` |

---

## 6. Checklist de verificación en vivo

Para correr después, **con tu autorización**. Todo desde la raíz del repo, en PowerShell. `<host>` es `3-147-149-208.sslip.io`.

**Antes de prender**

- [ ] API local apagada: comparte Upstash y Supabase con la EC2.
- [ ] Agent key del host dada de alta: `python scripts/manage_agent_key.py alta <agent_id> --label demo`. Anotar la key, que se muestra una sola vez.
- [ ] `ADMIN_PASSWORD` y `OPERADOR_PASSWORD` cargadas en SSM por consola, con valores reales. Según el tfstate siguen en el placeholder.

**Prender**

- [ ] `.\infra\deploy\prender.ps1` y esperar `/api/health/ready` = 200. TensorFlow tarda.
- [ ] `.\infra\deploy\estado.ps1`: instancia `running`, URL del agente `https://<host>/api`.

**TLS de punta a punta**

- [ ] `curl.exe -v https://<host>/api/health/ready`: en la salida, `SSL certificate verify ok`, `subject: CN=<host>`, emisor Let's Encrypt, `HTTP/1.1 200`.
- [ ] `openssl s_client -connect <host>:443 -servername <host> </dev/null` (Git Bash): `Verify return code: 0 (ok)` y TLSv1.3.
- [ ] `curl.exe -v http://<host>/api/health`: `308` hacia https.
- [ ] `curl.exe -m 10 http://3.147.149.208:8001/health`: **timeout** (8001 cerrado).
- [ ] `curl.exe -s -o NUL -w "%{http_code}" https://<host>/api/docs`: `404`.

**Rechazos**

- [ ] `curl.exe -s -w "%{http_code}" -X POST https://<host>/api/eventos -H "Content-Type: application/json" -d "{}"`: `401` (sin key; la auth corre antes que la validación del cuerpo).
- [ ] Igual pero con `-H "X-API-Key: invalida"`: `401`.
- [ ] `curl.exe -s -w "%{http_code}" https://<host>/api/usuarios`: `401` (tier dashboard).
- [ ] Revocar una key de prueba (`manage_agent_key.py revocar <agent_id_prueba>`) y repetir el POST con esa key: `401`.
- [ ] *(Después de B)* POST con una key válida y `params.agent_id` o `uid` ajenos: `403`.
- [ ] *(Después de C)* `curl.exe https://agente.<host>/api/eventos` sin `--cert`: el handshake falla. Con `--cert agente.crt --key agente.key` y la key: `200`.

**Agente real**

- [ ] `$env:SCORING_AGENT_KEY = '<key individual>'` y confirmar que **no** esté definida `SCORING_ADMIN_KEY` en esa consola, para que no entre el fallback.
- [ ] `$env:AGENT_LOG_FILE = "$env:TEMP\agente_aws.log"`, luego `python -m agent.main --uid demo-pfi --country AR --hora-simulada 11 --api-url https://<host>/api`.
- [ ] `python scripts/demo_exfil.py`. En el log, líneas `-> score=… nivel=…` sin `Circuit breaker ABIERTO` ni errores TLS.
- [ ] Dashboard en `https://<host>`: login con las passwords cargadas y el uid `demo-pfi` con eventos.
- [ ] *(Opcional)* Desde los datos del celular, para descartar la red de casa: repetir `curl.exe -v https://<host>/api/health/ready`.

**Cierre y apagado**

- [ ] Cortar el agente y correr `python -m agent.main --revert`.
- [ ] Reset: `Invoke-RestMethod -Method Post -Uri https://<host>/api/usuarios/demo-pfi/reset -Headers @{ 'X-API-Key' = $env:SCORING_ADMIN_KEY }`.
- [ ] Borrar la key de la consola: `Remove-Item Env:SCORING_ADMIN_KEY, Env:SCORING_AGENT_KEY`.
- [ ] `.\infra\deploy\apagar.ps1` y después `.\infra\deploy\estado.ps1`: **`stopped`**.
- [ ] `.\infra\deploy\revisar_gastos.ps1`: en verde.

---

## Tabla de opciones

| Opción | Qué cierra del reclamo del profe | Qué queda abierto | Esfuerzo | Riesgo para la demo | Requiere terraform apply |
|---|---|---|---|---|---|
| **(A) Solo documentar** | Nada técnico. Da transparencia y deja diseño y plan | Los dos huecos tal como están. La admin key sigue en el navegador. La key de agente no está atada a la identidad. Sigue la App Password filtrada | S (horas) | Nulo | No |
| **(B) TLS verificado + key ligada al agent_id/uid + clave admin fuera del navegador** | **Hueco 1 completo**: token de sesión opaco con vencimiento y revocación; la admin key no sale del servidor ni entra al bundle. **Hueco 2, parte "autenticación del agente"**: cada key queda atada a un `agent_id` y sus `uid`. Agente solo por https fuera de loopback; TLS server-auth verificado con evidencia, lo que cubre la integridad de las respuestas del PDP. Saca la admin key del fallback del agente. Más la higiene: rotar la App Password, sacarla de HEAD y cargar las passwords reales | Falta la autenticación **mutua** a nivel TLS (el agente se autentica con un secreto compartido, no con un certificado). Sin firma de respuestas (justificado). Sin CSP ni HSTS (opcional, S en Caddy) | **M** (1-2 días con tests) | Bajo-medio: hay que volver a dar de alta las keys con `--uid` y probar el login. Se valida en local con la suite de `api/tests` y `ensayo_demo_pep.py` | **No** |
| **(C) B + mTLS en Caddy (subdominio)** | Todo lo de B, más **autenticación mutua real**: el certificado de cliente se verifica en el handshake y queda atado a la key y al `agent_id`. Cumple literalmente el objetivo 7 | Revocación a mano (API o reload de Caddy, sin CRL). Clave privada en un PEM en disco. No repudio de las respuestas (no hace falta). Depende de un segundo certificado de LE sobre sslip.io | **L** (2-3 días) | **Medio-alto**: cambio en el Caddy productivo, certificado nuevo y un paso más en la PC de la demo | **No** con subdominio; **sí** con puerto 8443 (que además está bloqueado en la facultad) |

## Recomendación para la entrega del 20/10

**Hacer B completo y dejar C diseñado, haciéndolo solo si sobra tiempo.**

**1. Ya, sin código (urgente):**

- Revocar y regenerar la **App Password de Gmail**, cargar la nueva en SSM y en `api/.env`, y borrarla de `docs/general/backlog_viejo_20260827.md:28,60`. Hoy está viva en un repo público.
- Cargar `ADMIN_PASSWORD` y `OPERADOR_PASSWORD` reales en SSM.
- Confirmar que la Gemini key vieja esté revocada.

**2. Código para B, en este orden de impacto y riesgo:**

1. Rechazar `http://` fuera de loopback en el agente (S).
2. Sacar el fallback a `SCORING_ADMIN_KEY` del agente (`config.py:188`) (S).
3. Token de sesión opaco en vez de la admin key en `/auth/login` y quitar `VITE_SCORING_ADMIN_KEY` (S-M).
4. Validación cruzada key ↔ `agent_id`/`uid` en `/eventos` y `/confirmar-accion` (S-M).

Validar con `api/tests`, `agent/tests`, `run_regression_test.py`, `ensayo_demo_pep.py` y `demo_exfil.py`, y después correr la checklist de la sección 6.

**3. mTLS (C):** solo si B queda estable y probado en la EC2 antes del 15/10 aproximadamente. Por subdominio, sin tocar el sitio actual, y con la reversión preparada. Si no, documentarlo en la tesis como siguiente paso, con el diseño de la sección 5 (Caddy por subdominio, CA propia, fingerprint atado a la key y prueba local con uvicorn `--ssl-cert-reqs 2`). También explicar por qué la firma de respuestas no hace falta con TLS verificado.

B cierra el hueco 1 y la mitad de autenticación del hueco 2 con bajo riesgo para la demo. C es lo único que cumple literalmente "autenticación mutua", pero arriesga la demo. Si no llega, se presenta con diseño completo y una justificación honesta.
