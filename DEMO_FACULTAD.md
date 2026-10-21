# Demo en la facultad: qué probar y cómo

Preparado el 2026-10-21. Notebook `LAPTOP-7E9NKCHE` (usuario `feder`). Todo desde la raíz del repo, en PowerShell, con el `.venv` (nunca el Python global).

Host: `https://3-147-149-208.sslip.io` (la IP es fija; si `prender.ps1` imprime otro, vale el impreso). En todo el documento `<H>` = ese host.

Convenciones de este documento:
- **Consola A** = la del agente (PEP). **Consola B** = la de scripts/escenarios. Son dos ventanas de PowerShell distintas, las dos en la raíz del repo y con el `.venv` activo.
- "Admin" = PowerShell abierta con clic derecho → Ejecutar como administrador (hace falta para que `icacls` pueda denegar y restaurar carpetas).
- Cada prueba se puede hacer sola; solo hay que cumplir §2 (preparación) una vez y cerrar bien cada prueba antes de la siguiente (regla de oro, §2.4).

---

## 0. Estado al 21/10 (ya hecho)

- EC2 `i-0b2a6179e41985b60` con la release `20261021-162446-3fac50f` (HEAD `3fac50f`), sana. **Apagada** (`stopped`, confirmado con `estado.ps1` el 21/10 al cierre de la sesión de preparación).
- Parámetros SSM con valores reales (sin placeholders). `reentrenamiento_automatico=false`.
- Key de agente para `agent_id=LAPTOP-7E9NKCHE-feder`, **solo uid `demo-pfi`**, guardada en la variable de usuario `SCORING_AGENT_KEY`.
- Segunda key de agente (independiente, sin revocar la primera): `agent_id=LAPTOP-7E9NKCHE-feder-casos`, uids `usuario-normal-demo`, `demo-canal-no-monitoreado`, `demo-conexion-red`, guardada en la variable de usuario `SCORING_AGENT_KEY_CASOS`. Verificado: autentica (no da 401).
- Carpeta `C:\PFI_DEMO\confidencial` creada.
- Ensayo en la nube OK: login admin, agente en dry-run, `demo_exfil.py` llegó a `critico` (96,9, `terminar_y_denegar`) sin anomalías.
- Keycloak **sí está** en la EC2 (verificado el 21/10): servicio `keycloak` activo, realm `ueba-demo` responde 200 en `<H>/auth/realms/ueba-demo`, consola `/auth/admin` en 404 (por diseño), `GET /config/iam` muestra el proveedor `keycloak` (`secret_definido: true`). RAM libre ~1,8 GB de 3,8 GB.

**Dos keys, dos agent_id (importante):**

| Pruebas | Variable de usuario | `--agent-id` | uids permitidos |
|---|---|---|---|
| P2, P3, P10 | `SCORING_AGENT_KEY` | `LAPTOP-7E9NKCHE-feder` | `demo-pfi` |
| P4, P5, P6 | `SCORING_AGENT_KEY_CASOS` | `LAPTOP-7E9NKCHE-feder-casos` | `usuario-normal-demo`, `demo-canal-no-monitoreado`, `demo-conexion-red` |

La API valida que key, `agent_id` y `uid` coincidan; si no, **403**. Por eso en cada bloque de abajo aparece explícito qué key y qué `--agent-id` usar.

### ¿Existen los casos P1 a P10? (revisado el 21/10)

| Prueba | Existe | Dónde |
|---|---|---|
| P1 login/roles | Sí, probado (login admin OK) | `frontend/src/pages/LoginPage.tsx`, `POST /auth/login` |
| P2/P3 exfiltración | Sí, corrido en la nube | `scripts/demo_exfil.py` |
| P4 caso bueno | Sí; no corrido en la nube | `scripts/caso_bajo_riesgo.py` |
| P5 app no monitoreada | Sí; no corrido en la nube | `scripts/caso_app_no_monitoreada.py` |
| P6 conexión de red | Sí; no corrido en la nube | `scripts/caso_conexion_red.py` |
| P7 umbrales | Sí; no corrido en la nube | `scripts/demo_umbrales_config.py`, `/umbrales` |
| P8 rechazos | Implementado (`auth.py`, `agent/config.py`); no probado | ver CLAUDE.md |
| P9 dashboard | Sí | rutas `/`, `/usuarios/:uid`, `/usuarios/:uid/explicacion`, `/historial`, `/alertas`, `/umbrales`, `/auditoria`, `/salud` |
| P10 Keycloak | Instalado en la EC2; la toma completa con OTP nunca se grabó | `iam_keycloak/`, `scripts/reset_iam_demo.py` |

---

## 1. Antes de salir de casa

- [ ] Cargador, batería al 100 %.
- [ ] Hotspot del celular como respaldo (por si la red de la facultad bloquea `sslip.io` o los puertos 80/443).
- [ ] `aws sts get-caller-identity --profile pfi` responde (cuenta 996918499646).
- [ ] En una consola **nueva** de PowerShell, las dos keys existen (largo 43 cada una):
  ```powershell
  [Environment]::GetEnvironmentVariable('SCORING_AGENT_KEY','User').Length
  [Environment]::GetEnvironmentVariable('SCORING_AGENT_KEY_CASOS','User').Length
  ```
- [ ] Poder abrir PowerShell **como administrador**.
- [ ] `git status` limpio en `api/`, `agent/`, `infra/` (si cambiás código, hay que redesplegar).
- [ ] Opcional: `python scripts/ensayo_demo_pep.py` termina con `OK … ciclo PDP->PEP cerrado` (local, no toca la nube).

---

## 2. Preparación en la facultad

### 2.1 Prender la instancia
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\infra\deploy\prender.ps1
```
Esperar `[OK] /health/ready por HTTPS: 200` (~3 min). **Desde acá cobra**: apagar al final (§4). Verificación rápida: abrir `<H>` en el navegador, tiene que cargar la pantalla de login.

### 2.2 Variables de entorno por consola (sin pegarlas en archivos)
Se setean **en cada consola nueva**; no persisten.

**Consola A (agente, Admin):**
```powershell
.\.venv\Scripts\Activate.ps1
$env:SCORING_AGENT_KEY = [Environment]::GetEnvironmentVariable('SCORING_AGENT_KEY','User')        # P2/P3/P10
# o, para P4/P5/P6:
$env:SCORING_AGENT_KEY = [Environment]::GetEnvironmentVariable('SCORING_AGENT_KEY_CASOS','User')
```
(El agente siempre lee la variable `SCORING_AGENT_KEY`; lo que cambia es de qué variable de usuario la llenás.)

**Consola B (scripts):**
```powershell
.\.venv\Scripts\Activate.ps1
$env:SCORING_ADMIN_KEY = aws ssm get-parameter --profile pfi --region us-east-2 --name /pfi-ueba/SCORING_ADMIN_KEY --with-decryption --query Parameter.Value --output text
$env:SCORING_API_KEY   = aws ssm get-parameter --profile pfi --region us-east-2 --name /pfi-ueba/SCORING_API_KEY   --with-decryption --query Parameter.Value --output text
```
**Trampa:** el `.env` de la raíz trae un `SCORING_API_KEY` local; si no lo pisás con el de SSM, las lecturas contra la nube dan 401.

### 2.3 Contraseñas del dashboard (para P1)
```powershell
aws ssm get-parameter --profile pfi --region us-east-2 --name /pfi-ueba/ADMIN_PASSWORD    --with-decryption --query Parameter.Value --output text
aws ssm get-parameter --profile pfi --region us-east-2 --name /pfi-ueba/OPERADOR_PASSWORD --with-decryption --query Parameter.Value --output text
```

### 2.4 Regla de oro de concurrencia
**Un solo agente** y **un solo escenario a la vez**. Antes de cada escenario nuevo: cerrar el agente anterior con **Ctrl+C** (no matarlo: así manda `session:end`). Los escenarios resetean su uid al inicio, así que se pueden repetir.

---

## 3. Pruebas, en orden

Marcar cada una. Todos los comandos asumen la raíz del repo.

### P1. Dashboard y login
**Qué demuestra:** autenticación con token de sesión y dos roles (admin edita, operador solo lee).
**Necesitás:** navegador, contraseñas de §2.3. No hace falta agente ni scripts.

1. Abrir `<H>`. Login con usuario `admin` y la password de `ADMIN_PASSWORD`.
2. Ir a `/umbrales`, cambiar un umbral (por ejemplo `medio` 40 → 45), **Guardar**: tiene que dar OK. Revertirlo al valor original y guardar de nuevo.
3. Cerrar sesión. Login con usuario `operador` y `OPERADOR_PASSWORD`: `/umbrales` queda en solo lectura (campos deshabilitados, sin botón de guardar).
4. Cerrar sesión (el token se invalida en el servidor).

**Esperado:**
- [ ] Admin guarda OK; operador no puede editar.
- [ ] Tras cerrar sesión, volver a una ruta interna manda al login.

**Si falla:** 401 = password incorrecta o placeholder (releer SSM); pantalla en blanco = la instancia no terminó de arrancar (§2.1).

### P2 + P3. Exfiltración con enforcement real (escena principal)
**Qué demuestra:** ciclo completo PEP→PDP→PEP: el agente captura archivos reales, la API sube el riesgo a `critico` y el agente **termina el proceso y deniega la carpeta** `C:\PFI_DEMO\confidencial`.
**Necesitás:** Consola A **Admin** con `SCORING_AGENT_KEY` (la de `demo-pfi`); Consola B con las keys de §2.2. La carpeta `C:\PFI_DEMO\confidencial` tiene que existir (si no: `New-Item -ItemType Directory C:\PFI_DEMO\confidencial`).

**Consola A (Admin), agente con enforcement REAL** (sin `--dry-run-enforcement`):
```powershell
python -m agent.main --uid demo-pfi --agent-id LAPTOP-7E9NKCHE-feder --country AR --hora-simulada 11 --api-url https://3-147-149-208.sslip.io/api
```
Tiene que decir `Agente PEP activo … dry_run=False` y quedarse esperando. Si aborta al arrancar, ver "Si falla".

**Consola B**, con el agente ya corriendo:
```powershell
python scripts/demo_exfil.py --ciclos 14 --pausa 1.2 --vpn RU --vpn-desde-ciclo 7 --no-notify --api-url https://3-147-149-208.sslip.io/api --dashboard-url https://3-147-149-208.sslip.io --no-guardar-reporte
```
El script resetea el uid, crea archivos en la carpeta vigilada y simula salida por VPN (RU) desde el ciclo 7.

**Esperado:**
- [ ] Agente: eventos con `score` y `nivel`. **No** aparece `Circuit breaker ABIERTO`.
- [ ] Ciclos 1 a 6: `bajo`/`medio`. Ciclo 7 (país RU): salta a `critico`, `accion_id=terminar_y_denegar`.
- [ ] El agente termina el `python` de `demo_exfil` (rc=15 es normal) y deniega la carpeta.
- [ ] En una consola: `icacls C:\PFI_DEMO\confidencial` muestra `(N)` / `DENY` para tu usuario, o directamente no se puede abrir la carpeta.
- [ ] Dashboard `<H>/usuarios/demo-pfi`: badge crítico, tabla de eventos con explicación (top-3 features) y la última confirmación de acción del agente.

Referencia del ensayo (dry-run): bajo 21,7 → medio 45,3 → alto 68,6 → critico 96,9.

**Cerrar antes de seguir:** Ctrl+C al agente y revertir la carpeta (§4 pasos 1–3). Si no se revierte, el resto de las pruebas con esa carpeta fallan.

**Si falla:** 403 en el reset = `SCORING_ADMIN_KEY` incorrecta (usar SSM); 401 en el agente = key revocada o consola abierta antes de guardar la variable; agente aborta = falta `SCORING_AGENT_KEY` o la URL no es `https://`; `demo_exfil` 401 en lecturas = `SCORING_API_KEY` del `.env` pisando la de SSM.

### P4. Caso bueno (bajo riesgo)
**Qué demuestra:** actividad cotidiana normal **no** dispara `alto`/`critico` ni enforcement (contraparte de P2).
**Necesitás:** Consola A con `SCORING_AGENT_KEY` ← `SCORING_AGENT_KEY_CASOS` (§2.2). No hace falta Admin (es dry-run). El script crea solo `C:/PFI_DEMO/normal`.

**Consola A:**
```powershell
$env:SCORING_AGENT_KEY = [Environment]::GetEnvironmentVariable('SCORING_AGENT_KEY_CASOS','User')
python -m agent.main --uid usuario-normal-demo --agent-id LAPTOP-7E9NKCHE-feder-casos --watch-dir C:/PFI_DEMO/normal --country AR --hora-simulada 11 --dry-run-enforcement --api-url https://3-147-149-208.sslip.io/api
```
**Consola B:**
```powershell
python -m scripts.caso_bajo_riesgo --api-url https://3-147-149-208.sslip.io/api --dashboard-url https://3-147-149-208.sslip.io --no-guardar-reporte
```
Genera 8 ciclos de archivos normales y procesos efímeros (≈ 1 min), monitorea y resetea el uid al inicio.

**Esperado:**
- [ ] Solo `bajo`/`medio`, `accion_id=alertar`; nunca `alto`/`critico` (el script devuelve exit 1 si cruza).
- [ ] Dashboard `<H>/usuarios/usuario-normal-demo`: score bajo, "en aprendizaje" visible mientras `total_events` < 20.

**Cerrar:** Ctrl+C al agente. Los archivos `nota_*` de `C:/PFI_DEMO/normal` quedan; se pueden borrar a mano.
**Si falla:** 403 = usaste la key de `demo-pfi` o el `--agent-id` equivocado; no sube de nivel = el agente no estaba corriendo antes del script.

### P5. App fuera del inventario
**Qué demuestra:** el agente detecta una aplicación vigilada que aparece/desaparece (`app_enabled`/`app_disabled`) y el riesgo sube a `medio` con `alertar`.
**Necesitás:** igual que P4 (key de casos, sin Admin). El script abre y cierra **Notepad** solo, en primer plano.

**Consola A:**
```powershell
$env:SCORING_AGENT_KEY = [Environment]::GetEnvironmentVariable('SCORING_AGENT_KEY_CASOS','User')
python -m agent.main --uid demo-canal-no-monitoreado --agent-id LAPTOP-7E9NKCHE-feder-casos --app-marker notepad.exe --dry-run-enforcement --api-url https://3-147-149-208.sslip.io/api
```
**Consola B:**
```powershell
python scripts/caso_app_no_monitoreada.py --api-url https://3-147-149-208.sslip.io/api --dashboard-url https://3-147-149-208.sslip.io --no-guardar-reporte
```
**Esperado:**
- [ ] Se ven ventanas de Notepad abrirse y cerrarse; el agente loguea `app_enabled`/`app_disabled`.
- [ ] El nivel sube hasta `medio` (el objetivo default; sin VPN no llega a `alto`), `accion_id=alertar`.
- [ ] No hay kill visible de Notepad: esa escena no lo promete (el enforcement solo mata procesos de `process_markers`).

**Cerrar:** Ctrl+C al agente; cerrar Notepads sueltos.
**Si falla:** no pasa nada = falta `--app-marker notepad.exe` (Notepad no está en el inventario por default); 403 = key o `--agent-id` incorrectos.

### P6. Conexión de red saliente
**Qué demuestra:** el agente detecta conexiones TCP salientes reales (`NetworkCollector`) de un proceso marcado.
**Necesitás:** igual que P4 (key de casos, sin Admin). El script abre conexiones por loopback a sí mismo; no usa internet.

**Consola A:**
```powershell
$env:SCORING_AGENT_KEY = [Environment]::GetEnvironmentVariable('SCORING_AGENT_KEY_CASOS','User')
python -m agent.main --uid demo-conexion-red --agent-id LAPTOP-7E9NKCHE-feder-casos --process-marker caso_conexion_red.py --dry-run-enforcement --api-url https://3-147-149-208.sslip.io/api
```
(`--dry-run-enforcement` es obligatorio acá: si no, un `terminar_procesos` real mataría la consola del propio escenario.)

**Consola B:**
```powershell
python scripts/caso_conexion_red.py --api-url https://3-147-149-208.sslip.io/api --dashboard-url https://3-147-149-208.sslip.io --no-guardar-reporte
```
**Esperado:**
- [ ] `medio`, `accion_id=alertar` (eventos `public_share_accessed`).
- [ ] **Variante a `alto` con VPN:** agregar al comando de la Consola B `--vpn RU --vpn-desde-ciclo 13 --objetivo-nivel alto`. Esa variante deja archivos de override de país: al terminar, revertir con §4 (`--revert`).

**Cerrar:** Ctrl+C al agente.
**Si falla:** sin eventos = el marcador `caso_conexion_red.py` no está en el cmdline (correr el script con ese nombre, no copiado); 403 = key/`--agent-id`.

### P7. Umbrales configurables (sin agente)
**Qué demuestra:** `PUT /config/umbrales` (RF-13/15/16) es un namespace separado de `/config/acciones`; valida contigüidad y restaura.
**Necesitás:** solo Consola B con `SCORING_ADMIN_KEY` de SSM. **No** necesita agente ni uid.

```powershell
python scripts/demo_umbrales_config.py --api-url https://3-147-149-208.sslip.io/api --dashboard-url https://3-147-149-208.sslip.io --no-guardar-reporte
```
**Esperado:**
- [ ] Paso 3: PUT válido → 200; paso 4: el cambio queda activo sin reiniciar; paso 5: PUT inválido (solapa medio/alto) → **400** con el `detail` exacto; paso 6: umbrales restaurados; paso 7: `/config/acciones` sin cambios.
- [ ] Dashboard `<H>/auditoria`: aparecen los PUT del script (actor, antes/después).
- [ ] Dashboard `<H>/umbrales`: quedan los valores originales.

**Si falla:** 403/401 = `SCORING_ADMIN_KEY` mal (usar SSM, no el `.env`).

### P8. Controles de seguridad (opcional, rápido)
**Qué demuestra:** auth fail-closed en la nube y validación key↔agente↔uid.
**Necesitás:** Consola B con las keys de §2.2 más `SCORING_AGENT_KEY` de `demo-pfi` a mano.

- [ ] **HTTP sin TLS aborta:** `python -m agent.main --uid demo-pfi --agent-id LAPTOP-7E9NKCHE-feder --api-url http://3.147.149.208/api` → el agente se niega a arrancar (solo acepta `https://` fuera de loopback) sin enviar nada.
- [ ] **uid fuera del alta → 403:** en la Consola A con la key de `demo-pfi`, `python -m agent.main --uid otro-uid --agent-id LAPTOP-7E9NKCHE-feder --dry-run-enforcement --api-url https://3-147-149-208.sslip.io/api` y generar un evento: la API responde 403 y el breaker se abre tras 3.
- [ ] **Admin key en `/api/eventos` → 403** (modo estricto):
  ```powershell
  $h = @{ 'X-API-Key' = $env:SCORING_ADMIN_KEY; 'Content-Type' = 'application/json' }
  Invoke-RestMethod -Method Post -Uri https://3-147-149-208.sslip.io/api/eventos -Headers $h -Body '{}' -SkipHttpErrorCheck
  ```
- [ ] **Sin header de key → 401:** el mismo `Invoke-RestMethod` sin `X-API-Key`.

Nota: un body `{}` es inválido; el status que importa es el de **auth** (401/403 llegan antes que la validación del body). Si recibís 422, la auth pasó: no era el caso esperado.

### P9. Qué mostrar en el dashboard
Con algún usuario con datos (el último de P2 o P4), recorrer:
- [ ] `<H>/` listado de usuarios: badge "sin reportar" (tras 15 min sin eventos), "en aprendizaje" con barra de progreso.
- [ ] `<H>/usuarios/<uid>`: explicación por evento (top-3 features por z-score), historial de score, última confirmación de acción del agente (`terminar_y_denegar`, estado, detalle).
- [ ] `<H>/usuarios/<uid>/explicacion`: contribución de features.
- [ ] `<H>/historial`, `<H>/alertas`: días cerrados y alertas.
- [ ] `<H>/umbrales` (solo admin edita) y `<H>/auditoria`: cambios de config.
- [ ] `<H>/salud`: estado de API, Redis, modelos.

### P10. IAM con Keycloak (opcional)
**Qué demuestra:** la API devuelve el nivel de riesgo al IAM (atributo `ueba_risk_level`); con `alto`/`critico` Keycloak exige OTP en el siguiente login, y `critico` revoca sesiones.
**Estado:** Keycloak está en la EC2 y responde (verificado 21/10). La toma completa con OTP **nunca se grabó**: ensayarla antes si se va a mostrar. Guion detallado: `docs/general/manual_grabacion_6_escenas.md`, "Escena 7 en AWS".
**Necesitás:** Consola A con `SCORING_AGENT_KEY` de `demo-pfi`; la API local **apagada** (comparte Redis); celular con Google/Microsoft Authenticator (o `pyotp`); port-forward de SSM para la Admin API.

1. Password de `demo-pfi`/`analista-1` en AWS: abrir sesión en la EC2 (`terraform output comando_sesion`, desde `infra/`) y `sudo cat /etc/scoring/keycloak.env` (`KC_DEMO_PASSWORD`; **no** es `Demo-1234`). Ahí también está `KEYCLOAK_CLIENT_SECRET`.
2. Port-forward (consola aparte, la deja abierta):
   ```powershell
   aws ssm start-session --profile pfi --region us-east-2 --document-name AWS-StartPortForwardingSession --parameters portNumber=8080,localPortNumber=8080 --target i-0b2a6179e41985b60
   ```
3. Preflight (reset de estado de API y de Keycloak):
   ```powershell
   # API: reset del uid (admin key)
   Invoke-RestMethod -Method Post -Uri https://3-147-149-208.sslip.io/api/usuarios/demo-pfi/reset -Headers @{ 'X-API-Key' = $env:SCORING_ADMIN_KEY }
   # Keycloak: sin atributo, sin OTP, sin sesiones
   $env:KEYCLOAK_CLIENT_SECRET = '<el de keycloak.env>'
   python scripts/reset_iam_demo.py --uid demo-pfi --base-url http://127.0.0.1:8080/auth
   ```
4. Agente (Consola A, dry-run) y ataque (Consola B), como en P2/P3 pero con `--dry-run-enforcement`:
   ```powershell
   python -m agent.main --uid demo-pfi --agent-id LAPTOP-7E9NKCHE-feder --country AR --hora-simulada 11 --dry-run-enforcement --api-url https://3-147-149-208.sslip.io/api
   python scripts/demo_exfil.py --ciclos 14 --pausa 1.2 --vpn RU --vpn-desde-ciclo 7 --no-notify --api-url https://3-147-149-208.sslip.io/api --dashboard-url https://3-147-149-208.sslip.io --no-guardar-reporte
   ```
5. Esperado: dashboard `<H>/usuarios/demo-pfi` muestra el badge "IAM: {nivel}". Login de `demo-pfi` en la consola de cuenta `<H>/auth/realms/ueba-demo/account` pide enrolar OTP (QR → app del celular → código de 6 dígitos).
6. Administración en vivo: `<H>/umbrales` → "Proveedores de identidad (IAM)": ver el proveedor, **Probar conexión**.

Cada reset borra el OTP: en la app del celular, borrar la entrada vieja. Sin Keycloak, `role`/`department` salen `null` (`IAM_PROVIDER=none`).

---

## 4. Cierre (siempre, en este orden)

1. **Ctrl+C** al agente (no matarlo).
2. **Revertir, en PowerShell COMO ADMINISTRADOR:**
   ```powershell
   python -m agent.main --revert --protected-path C:\PFI_DEMO\confidencial
   ```
   Debe decir `ACL restaurada desde acl_backup.txt`. Si dice `respaldo /remove:d`, la consola no era admin: repetir elevado. También limpia los overrides de país/IP de `--vpn`.
3. `icacls C:\PFI_DEMO\confidencial`: sin `DENY` ni `(N)`. Y `dir C:\PFI_DEMO\country_override.txt C:\PFI_DEMO\islocalip_override.txt` no debe mostrar nada.
4. Reset de los uids usados (o volver a correr el escenario, que resetea al inicio):
   ```powershell
   Invoke-RestMethod -Method Post -Uri https://3-147-149-208.sslip.io/api/usuarios/demo-pfi/reset -Headers @{ 'X-API-Key' = $env:SCORING_ADMIN_KEY }
   ```
   (repetir con `usuario-normal-demo`, `demo-canal-no-monitoreado`, `demo-conexion-red` si se usaron; si hiciste P10, también `scripts/reset_iam_demo.py`).
5. **Apagar:**
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\infra\deploy\apagar.ps1
   powershell -NoProfile -ExecutionPolicy Bypass -File .\infra\deploy\estado.ps1   # debe decir (stopped)
   powershell -NoProfile -ExecutionPolicy Bypass -File .\infra\deploy\revisar_gastos.ps1
   ```
   Apagada igual cobran la Elastic IP y el EBS (~USD 6/mes).

---

## 5. Si algo falla

| Síntoma | Causa y arreglo |
|---|---|
| Agente: 401 / breaker abierto | Key revocada, o consola abierta antes de guardar la variable. Abrir consola nueva y revisar `SCORING_AGENT_KEY`. |
| Agente: 403 | La key no corresponde a ese `agent_id` o `uid`. Usar la tabla de §0 (P2/P3/P10 vs. P4–P6). |
| Agente aborta al arrancar | Falta `SCORING_AGENT_KEY`, o la URL no es `https://` fuera de loopback. |
| `demo_exfil`: 403 en el reset | `SCORING_ADMIN_KEY` incorrecta: usar la de SSM. |
| `demo_exfil`/casos: 401 en lecturas | `SCORING_API_KEY` del `.env` local pisando la de SSM. Setearla (§2.2). |
| 401 en `/config/notificaciones` o el reset | El token de sesión se invalidó: usar la admin key fija, no un token de login. |
| `AttributeError: np.complex_` | Usaste el Python global. Activar el `.venv`. |
| `--revert` imprime `respaldo /remove:d` | Consola no elevada. Repetir como administrador. |
| `/health/ready` no llega a 200 | Recién prendida tarda unos minutos. Si sigue: `estado.ps1`. |
| No abre `sslip.io` | Red bloqueada: usar hotspot del celular. |
| Código 255 del agente | Fue matado a la fuerza (Stop-Process). Cerrar con Ctrl+C. |
| Un escenario no sube de nivel | El agente no estaba corriendo antes del script, o había otro agente/escenario activo (§2.4). |

---

## 6. Limitaciones que conviene decir si preguntan

- **Latencia:** `POST /eventos` desde Argentina a la EC2: p95 ~3,1 s (n=300). La mayor parte son ~20 viajes secuenciales a Redis (Upstash) y Postgres (Supabase), ~124 ms c/u desde la EC2 (us-east-2). El cómputo en sí es ~15 ms; la meta de 500 ms de RNF-01 no se cumple extremo a extremo con esta topología.
- **Modelos:** la detección "con país" sale en gran parte de `n_distinct_countries`/`country_changed` (VPN RU); sin país el recall es bajo (híbrido 0,10 con umbrales de producción, especificidad 0,96). El LSTM no aporta señal secuencial real.
- **Salto al cerrar el primer chunk del LSTM** (evento 50): el blend pasa de 100 % IsolationForest a 50/50 en un solo evento.
- **RMS del baseline personal:** sesgado hacia percentiles altos en usuarios con poco historial. Decisión documentada: no rediseñar.
- **Brecha de dominio:** los modelos se entrenaron con logs de colaboración cloud (CLUE-LDS); el agente traduce telemetría de host a ese vocabulario.
- **Auth:** en la EC2 `SCORING_STRICT_AUTH=1` (fail-closed); en local sin keys la API queda abierta (fail-open).
- **IAM:** en la EC2 hay Keycloak instalado; el mock solo corre en local. Sin proveedor, `role`/`department` salen `null`.
- **Sin heartbeat:** "sin reportar" no distingue agente caído de usuario inactivo.
- **Windows-only** el agente; el enforcement actúa solo dentro de `C:\PFI_DEMO`.
