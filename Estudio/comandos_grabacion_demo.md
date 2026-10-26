# Hoja de comandos: grabación de la demo (27/10)

Verificada contra el código de la rama `demo/grabacion-27-10` (sobre `3fac50f`, release desplegada). Todo desde la raíz del repo, en PowerShell, con el `.venv` activo.
Sin claves ni contraseñas en este archivo: solo los comandos que las leen.

- **Consola A** = agente (PEP). **Consola B** = scripts/escenarios. Dos ventanas distintas, ambas en la raíz del repo.
- **Admin** = PowerShell abierta con clic derecho → Ejecutar como administrador.
- Variables que se usan abajo (se definen en cada consola nueva, paso 1 y 2):

```powershell
$H = 'https://' + ((aws ec2 describe-instances --profile pfi --region us-east-2 --filters 'Name=tag:Proyecto,Values=PFI-UEBA' 'Name=instance-state-name,Values=running' --query 'Reservations[].Instances[].PublicIpAddress' --output text).Trim() -replace '\.','-') + '.sslip.io'; $API = "$H/api"; $H
```

Esa línea calcula `$H` y `$API` sola (IP actual de la instancia prendida) e imprime el host. Va al principio de cada consola nueva; nada que editar a mano. Requiere la instancia prendida (paso 1).

Estado del código: `git diff --stat 3fac50f HEAD -- api agent frontend infra` está vacío y no hay cambios sin commitear en esas carpetas → **no hace falta redesplegar**.

---

## 1. Prender la instancia (cualquier consola, sin admin)

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\infra\deploy\prender.ps1
```

Esperado: `[OK] /health/ready por HTTPS: 200` (hasta 3 min; si no llega, avisa y sigue). Al final imprime `Dashboard : https://<host>` y `Agente : python -m agent.main --api-url https://<host>/api`.

- **El host puede cambiar.** Sale de `Get-HostSslip` (`infra/deploy/_comun.ps1:138-143`): IP pública actual de la instancia con guiones + `.sslip.io`. Es una Elastic IP (fija entre stop/start), pero si el script imprime otro, vale el impreso. Las líneas de `$H` de abajo lo recalculan solas.
- Desde acá cobra: apagar en el paso 8.

---

## 2. Preparar la Consola B (sin admin)

```powershell
.\.venv\Scripts\Activate.ps1
$H = 'https://' + ((aws ec2 describe-instances --profile pfi --region us-east-2 --filters 'Name=tag:Proyecto,Values=PFI-UEBA' 'Name=instance-state-name,Values=running' --query 'Reservations[].Instances[].PublicIpAddress' --output text).Trim() -replace '\.','-') + '.sslip.io'; $API = "$H/api"; $H
$env:SCORING_ADMIN_KEY = aws ssm get-parameter --profile pfi --region us-east-2 --name /pfi-ueba/SCORING_ADMIN_KEY --with-decryption --query Parameter.Value --output text
$env:SCORING_API_KEY   = aws ssm get-parameter --profile pfi --region us-east-2 --name /pfi-ueba/SCORING_API_KEY   --with-decryption --query Parameter.Value --output text
```

Esperado: sin salida; el `SCORING_API_KEY` de SSM pisa el del `.env` local (si no, las lecturas contra la nube dan 401).

Contraseña del dashboard (para el login, se imprime en pantalla):

```powershell
aws ssm get-parameter --profile pfi --region us-east-2 --name /pfi-ueba/ADMIN_PASSWORD --with-decryption --query Parameter.Value --output text
```

Esperado: una línea con la contraseña; usuario `admin`.

---

## 3. Pre-grabación, caso bueno (P4)

**Consola A (sin admin, dry-run):**

```powershell
.\.venv\Scripts\Activate.ps1
$H = 'https://' + ((aws ec2 describe-instances --profile pfi --region us-east-2 --filters 'Name=tag:Proyecto,Values=PFI-UEBA' 'Name=instance-state-name,Values=running' --query 'Reservations[].Instances[].PublicIpAddress' --output text).Trim() -replace '\.','-') + '.sslip.io'; $API = "$H/api"; $H
$env:SCORING_AGENT_KEY = [Environment]::GetEnvironmentVariable('SCORING_AGENT_KEY_CASOS','User')
python -m agent.main --uid usuario-normal-demo --agent-id LAPTOP-7E9NKCHE-feder-casos --watch-dir C:/PFI_DEMO/normal --country AR --hora-simulada 11 --dry-run-enforcement --api-url $API
```

Esperado: `Agente PEP activo. uid=usuario-normal-demo … dry_run=True` y queda esperando. (La carpeta `C:/PFI_DEMO/normal` la crea el script de la Consola B; si el agente arranca antes y aborta por carpeta inexistente, correr primero `New-Item -ItemType Directory -Force C:\PFI_DEMO\normal`.)

**Consola B** (con el agente ya corriendo):

```powershell
python scripts/caso_bajo_riesgo.py --api-url $API --dashboard-url $H --no-guardar-reporte
```

El script resetea el uid y **se frena en `Presionar Enter cuando el agente ya este corriendo y sondeando...`**: apretar Enter recién con el agente arriba. Abre solo el dashboard y el Explorador (agregar `--no-abrir-navegador` / `--no-abrir-explorer` si no se quiere).

Esperado: `usuario-normal-demo` queda en `bajo`/`medio`, `accion_id=alertar`; termina con `Caso bueno confirmado …` y exit 0 (exit 1 si cruza a `alto`/`critico`). Con el default actual son 3 ciclos.

**Cerrar:** Ctrl+C en la Consola A (manda `session:end`).

---

## 4. Escena central (P2/P3): agente con enforcement REAL

**Consola A COMO ADMINISTRADOR** (cerrar la del paso 3 y abrir una nueva elevada):

```powershell
Set-Location 'G:\pfi\Agente-Aut-nomo-de-Vigilancia-Conductual-y-Mitigaci-n-de-Riesgo-de-Identidad'
.\.venv\Scripts\Activate.ps1
$H = 'https://' + ((aws ec2 describe-instances --profile pfi --region us-east-2 --filters 'Name=tag:Proyecto,Values=PFI-UEBA' 'Name=instance-state-name,Values=running' --query 'Reservations[].Instances[].PublicIpAddress' --output text).Trim() -replace '\.','-') + '.sslip.io'; $API = "$H/api"; $H
$env:SCORING_AGENT_KEY = [Environment]::GetEnvironmentVariable('SCORING_AGENT_KEY','User')
python -m agent.main --uid demo-pfi --agent-id LAPTOP-7E9NKCHE-feder --country AR --hora-simulada 11 --api-url $API
```

Sin `--dry-run-enforcement` (enforcement real). Si `C:\PFI_DEMO\confidencial` no existe: `New-Item -ItemType Directory -Force C:\PFI_DEMO\confidencial`.

Esperado, la línea de arranque correcta (`agent/main.py:273`):

```
Agente PEP activo. uid=demo-pfi agent_id=LAPTOP-7E9NKCHE-feder api=https://<host>/api vigilando=(...confidencial...) dry_run=False
```

más un warning `Timestamps SIMULADOS … a las 11:00 hora argentina` (`main.py:276`). Si dice `dry_run=True` falta quitar el flag. Si aborta con `Configuracion invalida` (exit 1): falta `SCORING_AGENT_KEY` o la URL no es `https://`.

---

## 5. Escena central: el ataque (Consola B)

Con el agente ya corriendo:

```powershell
python scripts/demo_exfil.py --ciclos 14 --pausa 1.2 --vpn RU --vpn-desde-ciclo 7 --no-notify --api-url $API --dashboard-url $H --no-guardar-reporte
```

Todos los flags existen (`scripts/demo_exfil.py:154-174`, `scripts/demo_narracion.py:54-100`). Por defecto el script abre el dashboard en `/usuarios/demo-pfi` y el Explorador en la carpeta; agregar `--no-abrir-navegador` y/o `--no-abrir-explorer` si preferís abrirlos a mano.

Esperado: ciclos 1-6 en `bajo`/`medio`; en el ciclo 7 (VPN RU) salta a `critico` con `accion_id=terminar_y_denegar`; el agente termina el `python` de `demo_exfil` y deniega la carpeta (el script puede imprimir `ACCESO DENEGADO` y salir con 2, o quedar cortado por el agente).

Dashboard a mostrar (existen todas en `frontend/src/App.tsx:101-107`):

| Ruta | Qué se ve |
|---|---|
| `/` | listado de usuarios |
| `/usuarios/demo-pfi` | score, eventos con explicación, última confirmación del agente. Botón **"¿Por qué este nivel?"** (`UserDetailPage.tsx:56-62`) lleva a la explicación |
| `/usuarios/demo-pfi/explicacion` | contribución de features |
| `/umbrales` | umbrales, mapeo de acciones, umbral de aprendizaje (20 por defecto) |
| `/auditoria` | cambios de config |

---

## 6. Mostrar el efecto en cámara

Explorador (si no lo abrió el script) y verificación de la denegación, en cualquier consola:

```powershell
explorer C:\PFI_DEMO\confidencial
icacls C:\PFI_DEMO\confidencial
```

Esperado: el Explorador muestra "acceso denegado"; `icacls` lista una entrada `DENY` con `(F)` para tu usuario (el agente aplica `/deny <usuario>:(OI)(CI)F`, `agent/enforcement.py:456`; no aparece `(N)`).

---

## 7. Entre tomas, para repetir

1. **Ctrl+C** al agente en la Consola A (no matarlo).
2. **Revertir, en consola de ADMINISTRADOR:**

```powershell
python -m agent.main --revert --protected-path C:\PFI_DEMO\confidencial
```

Esperado: `ACL restaurada desde acl_backup.txt en …`, `pais simulado limpiado (country_override.txt)`, `isLocalIP simulado limpiado (islocalip_override.txt)`. Si dice `respaldo /remove:d usado`, la consola no era admin: repetir elevado. (`--protected-path` es opcional: el default es el mismo, `agent/config.py:46`.)

3. **Verificar ACL y overrides:**

```powershell
icacls C:\PFI_DEMO\confidencial
Test-Path C:\PFI_DEMO\country_override.txt, C:\PFI_DEMO\islocalip_override.txt
```

Esperado: `icacls` sin `DENY`; `Test-Path` devuelve `False` y `False`.

4. **Reset del uid.** `demo_exfil.py` ya resetea `demo-pfi` solo al inicio (`--reset` es el default; `--no-reset` lo apaga) **siempre que `SCORING_ADMIN_KEY` esté cargada en la Consola B**; si no, lo omite en silencio (`demo_exfil.py:117-120`, `173-177`). Reset manual opcional:

```powershell
Invoke-RestMethod -Method Post -Uri "$API/usuarios/demo-pfi/reset" -Headers @{ 'X-API-Key' = $env:SCORING_ADMIN_KEY }
```

Esperado: respuesta 200 sin error.

---

## 8. Apagar y verificar

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\infra\deploy\apagar.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\infra\deploy\estado.ps1
```

Esperado: `apagar.ps1` imprime `Confirmado: la instancia esta stopped.` (exit 1 si no); `estado.ps1` imprime `Instancia : i-… (stopped)`. Apagada igual cobran la Elastic IP y el EBS (~USD 6/mes).

---

## Qué pasa en cámara (verificado en el código)

- **Proceso que termina el agente en `terminar_procesos`:** los del mismo usuario, distintos del propio PID, cuya línea de comandos contenga algún `process_markers`; por defecto solo `demo_exfil` (`agent/config.py:56`, `agent/process_filter.py:32-42`, `agent/enforcement.py:270-300`). Mata el `python scripts/demo_exfil.py`, **no** la ventana de PowerShell de la Consola B (su línea de comandos es `powershell.exe`). Salvedad: si la Consola B se lanzara con el comando adentro (`powershell -Command "python scripts/demo_exfil.py …"`), esa PowerShell también coincide y se cierra. Correr `demo_exfil` escrito en la consola, no como argumento de otra.
- **Mapeo de acciones por defecto** (`api/app/scoring/config_store.py:146-151`): `critico → terminar_y_denegar`; `bajo`, `medio` y `alto → alertar`.
- **Umbral de aprendizaje por defecto:** 20 (`config_store.py:315`).

---

## Si falla

| Síntoma | Causa y arreglo |
|---|---|
| 401 en el agente / `Circuit breaker ABIERTO` | Key revocada o consola abierta antes de guardar la variable de usuario. Abrir consola nueva y releer `SCORING_AGENT_KEY`. |
| 401 en lecturas de `demo_exfil`/`caso_*` | `SCORING_API_KEY` del `.env` pisando la de SSM. Repetir el paso 2. |
| 403 en el agente | Key, `--agent-id` y `--uid` no coinciden. `demo-pfi` ↔ `SCORING_AGENT_KEY` + `LAPTOP-7E9NKCHE-feder`; `usuario-normal-demo` ↔ `SCORING_AGENT_KEY_CASOS` + `LAPTOP-7E9NKCHE-feder-casos`. |
| 403 en el reset | `SCORING_ADMIN_KEY` incorrecta: usar la de SSM, no la del `.env`. |
| El agente aborta al arrancar (`Configuracion invalida`) | Falta `SCORING_AGENT_KEY`, o `--api-url` no es `https://` fuera de loopback. `--allow-admin-key` no sirve contra la nube. |
| No sube de nivel | El agente no estaba corriendo antes del script (en `caso_bajo_riesgo`, no se apretó Enter con el agente arriba), o hay otro agente/escenario activo. |
| `--revert` imprime `respaldo /remove:d usado` | La consola no era administrador. Repetir elevado. |
| `/health/ready` no llega a 200 | Recién prendida tarda unos minutos; si sigue, `estado.ps1`. |

---

## Discrepancias encontradas (DEMO_FACULTAD.md vs. código)

`DEMO_FACULTAD.md` no está en la rama actual; se leyó de `origin/estudio/defensa-27-10`. Todos los flags que usa existen tal cual; las diferencias son estas:

1. **Ciclos de `caso_bajo_riesgo`:** el doc dice 8 ciclos (≈ 1 min). El default ahora es 3 (`scripts/caso_bajo_riesgo.py:64`, edición sin commitear del 26/10 porque 8 llegaba a `alto`).
2. **Ciclos de `caso_conexion_red` (P6):** el doc no da número, pero el default pasó de 25 a 5 (`scripts/caso_conexion_red.py:100`, sin commitear; margen corto: máx. 69,5 vs. umbral de `alto` 70).
3. **Pausa por Enter:** `caso_bajo_riesgo` bloquea en `input()` hasta que se apriete Enter (`scripts/caso_bajo_riesgo.py:219`); el doc no lo menciona.
4. **`--allow-admin-key` en el comando que imprime/sugiere `caso_bajo_riesgo`** (`caso_bajo_riesgo.py:24` y `:202`): contra la nube se rechaza (solo loopback, `agent/main.py:93-95`). El doc acierta al usar la key de casos; no copiar el comando que imprime el script.
5. **Reset "siempre":** el doc dice que los escenarios resetean su uid al inicio; solo ocurre con `SCORING_ADMIN_KEY` cargada, si no se omite sin error (`scripts/demo_exfil.py:117-120`).
6. **Salida de `icacls`:** el doc dice `(N)` / `DENY`. El agente aplica `/deny <usuario>:(OI)(CI)F` (`agent/enforcement.py:456`), así que se ve `DENY` + `(F)`; `(N)` no aparece.
7. **`--protected-path` en `--revert`:** redundante, su default es la misma carpeta (`agent/config.py:46`); se deja por explicitud.
8. **Aperturas automáticas:** los comandos del doc no pasan `--no-abrir-navegador` / `--no-abrir-explorer`, así que `demo_exfil` y `caso_*` abren el dashboard y el Explorador solos (`scripts/demo_narracion.py:54-94`).
9. **Invocación de `caso_bajo_riesgo`:** el doc usa `python -m scripts.caso_bajo_riesgo`; no hay `scripts/__init__.py` (funciona como paquete de espacio de nombres), pero el resto usa `python scripts/…`. Esta hoja usa la forma `python scripts/caso_bajo_riesgo.py`.
