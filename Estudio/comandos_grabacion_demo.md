# Guion de comandos: grabación de la demo (27/10)

Verificado contra la rama `demo/grabacion-27-10` (sobre `3fac50f`, release desplegada; no hace falta redesplegar). PC `SANTI-PC`, usuario `User`. Sin claves en este archivo: solo los comandos que las leen.

**Cómo leer esta hoja:** seguí los pasos en orden. Cada paso dice **en qué consola**, **cuándo** correrlo, **qué tenés que ver** y **cuál sigue**. Si algo no coincide con "Ves:", ir a [Si falla](#si-falla).

## Antes de empezar

| Nombre | Qué es |
|---|---|
| **Consola A** | PowerShell donde corre el agente (PEP). |
| **Consola B** | PowerShell donde corren los scripts de escenario. |
| **Admin** | PowerShell abierta con clic derecho → *Ejecutar como administrador*. |
| `$H` / `$API` | URL del dashboard y de la API en la nube. Se calculan solas con la línea larga de `aws ec2 ...` (requiere la instancia prendida). |

Copiá cada bloque entero y pegalo en la consola indicada.

---

# FASE 0 — Una sola vez en esta PC (alta de agent keys)

> Si ya tenés `SCORING_AGENT_KEY` y `SCORING_AGENT_KEY_CASOS` guardadas (y son **distintas** entre sí), saltá al **Paso 1**.

### Paso 0.1 — Prender la instancia · cualquier consola

```powershell
Set-Location 'C:\Users\User\OneDrive\Escritorio\PFI\Agente-Aut-nomo-de-Vigilancia-Conductual-y-Mitigaci-n-de-Riesgo-de-Identidad-1'
powershell -NoProfile -ExecutionPolicy Bypass -File .\infra\deploy\prender.ps1
```

**Ves:** `[OK] /health/ready por HTTPS: 200` (hasta 3 min).
**Siguiente:** Paso 0.2, en la misma consola.

### Paso 0.2 — Dar de alta las dos keys · misma consola

```powershell
.\.venv\Scripts\Activate.ps1
$env:REDIS_URL       = aws ssm get-parameter --profile pfi --region us-east-2 --name /pfi-ueba/REDIS_URL       --with-decryption --query Parameter.Value --output text
$env:SUPABASE_DB_URL = aws ssm get-parameter --profile pfi --region us-east-2 --name /pfi-ueba/SUPABASE_DB_URL --with-decryption --query Parameter.Value --output text
```

Después, **uno por vez** (cada uno imprime una key distinta, una sola vez; anotala):

```powershell
python scripts/manage_agent_key.py alta Santi-PC-User --uid demo-pfi --label demo-santi
```

**Ves:** `Agent key provisionada para agent_id='Santi-PC-User', uids=['demo-pfi'].` + `KEY EN CLARO ...` → esta es **KEY_DEMO**.

```powershell
python scripts/manage_agent_key.py alta Santi-PC-User-casos --uid usuario-normal-demo --label casos-santi
```

**Ves:** lo mismo para `Santi-PC-User-casos` → esta es **KEY_CASOS** (tiene que ser distinta de KEY_DEMO).

**Siguiente:** Paso 0.3.

### Paso 0.3 — Guardar las keys como variables de usuario · misma consola

Reemplazá `<KEY_DEMO>` y `<KEY_CASOS>` por lo impreso en el paso anterior (**cada una la suya; no pegues la misma dos veces**, si no `usuario-normal-demo` da 403):

```powershell
[Environment]::SetEnvironmentVariable('SCORING_AGENT_KEY', '_UIiX4Ja0VP1DXk3nW2M9NgdQSXAjcpTzGshb5BKXwM', 'User')
[Environment]::SetEnvironmentVariable('SCORING_AGENT_KEY_CASOS', 'IWy7xIMBLNIQgNbxHc8h98ET5X_pvY1Jv4yPmvOlSeU', 'User')
```

**Ves:** nada.
**Después:** cerrá esta consola (las consolas abiertas no ven las variables nuevas). Si te equivocaste: `python scripts/manage_agent_key.py revocar <agent_id>` y repetir el `alta` de ese agent_id.
**Siguiente:** Paso 2 (la instancia ya está prendida, saltá el Paso 1).

---

# FASE 1 — Arranque (cada día de grabación)

### Paso 1 — Prender la instancia · cualquier consola, sin admin

```powershell
Set-Location 'C:\Users\User\OneDrive\Escritorio\PFI\Agente-Aut-nomo-de-Vigilancia-Conductual-y-Mitigaci-n-de-Riesgo-de-Identidad-1'
powershell -NoProfile -ExecutionPolicy Bypass -File .\infra\deploy\prender.ps1
```

**Ves:** `[OK] /health/ready por HTTPS: 200` (hasta 3 min) y al final `Dashboard : https://<host>`.
**Ojo:** desde acá cobra; apagar en el Paso 12.
**Siguiente:** Paso 2.

### Paso 2 — Preparar la Consola B · consola nueva, sin admin

Abrí una PowerShell nueva (será la **Consola B** durante toda la grabación):

```powershell
Set-Location 'C:\Users\User\OneDrive\Escritorio\PFI\Agente-Aut-nomo-de-Vigilancia-Conductual-y-Mitigaci-n-de-Riesgo-de-Identidad-1'
.\.venv\Scripts\Activate.ps1
$H = 'https://' + ((aws ec2 describe-instances --profile pfi --region us-east-2 --filters 'Name=tag:Proyecto,Values=PFI-UEBA' 'Name=instance-state-name,Values=running' --query 'Reservations[].Instances[].PublicIpAddress' --output text).Trim() -replace '\.','-') + '.sslip.io'; $API = "$H/api"; $H
$env:SCORING_ADMIN_KEY = aws ssm get-parameter --profile pfi --region us-east-2 --name /pfi-ueba/SCORING_ADMIN_KEY --with-decryption --query Parameter.Value --output text
$env:SCORING_API_KEY   = aws ssm get-parameter --profile pfi --region us-east-2 --name /pfi-ueba/SCORING_API_KEY   --with-decryption --query Parameter.Value --output text
```

**Ves:** solo el host (`https://<ip-con-guiones>.sslip.io`).
**Siguiente:** Paso 3, en la Consola B.

### Paso 3 — Login en el dashboard · Consola B

```powershell
aws ssm get-parameter --profile pfi --region us-east-2 --name /pfi-ueba/ADMIN_PASSWORD --with-decryption --query Parameter.Value --output text
```

**Ves:** la contraseña. Abrí `$H` en el navegador, usuario `admin` + esa contraseña.
**Siguiente:** Paso 4.

---

# ESCENA P4 — Caso bueno (usuario normal, sin enforcement)

### Paso 4 — Arrancar el agente en dry-run · Consola A nueva, sin admin

Abrí otra PowerShell (será la **Consola A**):

```powershell
Set-Location 'C:\Users\User\OneDrive\Escritorio\PFI\Agente-Aut-nomo-de-Vigilancia-Conductual-y-Mitigaci-n-de-Riesgo-de-Identidad-1'
.\.venv\Scripts\Activate.ps1
$H = 'https://' + ((aws ec2 describe-instances --profile pfi --region us-east-2 --filters 'Name=tag:Proyecto,Values=PFI-UEBA' 'Name=instance-state-name,Values=running' --query 'Reservations[].Instances[].PublicIpAddress' --output text).Trim() -replace '\.','-') + '.sslip.io'; $API = "$H/api"; $H
$env:SCORING_AGENT_KEY = [Environment]::GetEnvironmentVariable('SCORING_AGENT_KEY_CASOS','User')
New-Item -ItemType Directory -Force C:\PFI_DEMO\normal | Out-Null
python -m agent.main --uid usuario-normal-demo --agent-id Santi-PC-User-casos --watch-dir C:/PFI_DEMO/normal --country AR --hora-simulada 11 --dry-run-enforcement --api-url $API
```

**Ves:** `Agente PEP activo. uid=usuario-normal-demo … dry_run=True` y queda esperando. **No cierres esta consola.**
**Siguiente:** Paso 5, en la Consola B.

### Paso 5 — Correr el caso bueno · Consola B

**Cuándo:** el agente de la Consola A ya muestra `Agente PEP activo`.

```powershell
python scripts/caso_bajo_riesgo.py --api-url $API --dashboard-url $H --no-guardar-reporte
```

El script resetea el uid, abre el dashboard y el Explorador, y **se frena** en:
`Presionar Enter cuando el agente ya este corriendo y sondeando...` → **apretá Enter**.

**Ves:** `usuario-normal-demo` en `bajo`/`medio`, `accion_id=alertar`; termina con `Caso bueno confirmado …` (3 ciclos).
**Siguiente:** Paso 6.

### Paso 6 — Cerrar el agente del caso bueno · Consola A

**Cuándo:** el Paso 5 terminó.

Apretá **Ctrl+C** en la Consola A y **cerrá esa ventana** (la escena siguiente necesita una consola de administrador).
**Siguiente:** Paso 7.

---

# ESCENA P2/P3 — Ataque con enforcement REAL

### Paso 7 — Arrancar el agente real · Consola A nueva, COMO ADMINISTRADOR

Abrí PowerShell con clic derecho → *Ejecutar como administrador* (nueva **Consola A**):

```powershell
Set-Location 'C:\Users\User\OneDrive\Escritorio\PFI\Agente-Aut-nomo-de-Vigilancia-Conductual-y-Mitigaci-n-de-Riesgo-de-Identidad-1'
.\.venv\Scripts\Activate.ps1
$H = 'https://' + ((aws ec2 describe-instances --profile pfi --region us-east-2 --filters 'Name=tag:Proyecto,Values=PFI-UEBA' 'Name=instance-state-name,Values=running' --query 'Reservations[].Instances[].PublicIpAddress' --output text).Trim() -replace '\.','-') + '.sslip.io'; $API = "$H/api"; $H
$env:SCORING_AGENT_KEY = [Environment]::GetEnvironmentVariable('SCORING_AGENT_KEY','User')
New-Item -ItemType Directory -Force C:\PFI_DEMO\confidencial | Out-Null
python -m agent.main --uid demo-pfi --agent-id Santi-PC-User --country AR --hora-simulada 11 --api-url $API
```

**Ves:**
```
Agente PEP activo. uid=demo-pfi agent_id=Santi-PC-User api=https://<host>/api vigilando=(...confidencial...) dry_run=False
```
más un warning `Timestamps SIMULADOS … a las 11:00 hora argentina`. Tiene que decir **`dry_run=False`**. **No cierres esta consola.**
**Siguiente:** Paso 8, en la Consola B.

### Paso 8 — Lanzar el ataque · Consola B

**Cuándo:** el agente del Paso 7 ya muestra `Agente PEP activo … dry_run=False`.

Escribilo directo en la Consola B (no dentro de `powershell -Command "..."`, si no el agente también cierra esa ventana):

```powershell
python scripts/demo_exfil.py --ciclos 14 --pausa 1.2 --vpn RU --vpn-desde-ciclo 7 --no-notify --api-url $API --dashboard-url $H --no-guardar-reporte
```

El script resetea `demo-pfi` solo y abre el dashboard en `/usuarios/demo-pfi` y el Explorador.

**Ves:**
- ciclos 1-6: `bajo`/`medio`;
- ciclo 7 (VPN RU): salta a **`critico`**, `accion_id=terminar_y_denegar`;
- el agente mata el `python` de `demo_exfil` y deniega la carpeta (el script imprime `ACCESO DENEGADO` y sale con código 2, o queda cortado).

**Siguiente:** Paso 9.

### Paso 9 — Mostrar el dashboard · navegador

**Cuándo:** el nivel ya está en `critico`. Recorrer en este orden:

| # | Ruta | Qué mostrar |
|---|---|---|
| 1 | `/` | listado de usuarios, `demo-pfi` en crítico |
| 2 | `/usuarios/demo-pfi` | score, eventos con explicación, última confirmación del agente |
| 3 | botón **"¿Por qué este nivel?"** → `/usuarios/demo-pfi/explicacion` | contribución de features |
| 4 | `/umbrales` | umbrales, mapeo de acciones, umbral de aprendizaje (20) |
| 5 | `/auditoria` | cambios de config |

**Siguiente:** Paso 10.

### Paso 10 — Mostrar la carpeta bloqueada · Consola B

```powershell
explorer C:\PFI_DEMO\confidencial
```

**Ves:** "acceso denegado" en el Explorador.

```powershell
icacls C:\PFI_DEMO\confidencial
```

**Ves:** una entrada `DENY` con `(F)` para tu usuario.
**Siguiente:** si querés otra toma → Paso 11. Si terminaste → Paso 12.

---

# ENTRE TOMAS — Para repetir la escena del ataque

### Paso 11 — Dejar todo como antes

1. **Consola A (admin):** apretá **Ctrl+C** al agente (no cierres la ventana).
2. **Misma Consola A (admin)** — revertir ACL y overrides:

```powershell
python -m agent.main --revert --protected-path C:\PFI_DEMO\confidencial
```

**Ves:** `ACL restaurada desde acl_backup.txt en …`, `pais simulado limpiado (country_override.txt)`, `isLocalIP simulado limpiado (islocalip_override.txt)`. Si dice `respaldo /remove:d usado`, la consola no era admin: repetir en una admin.

3. **Misma Consola A** — verificar:

```powershell
icacls C:\PFI_DEMO\confidencial
Test-Path C:\PFI_DEMO\country_override.txt, C:\PFI_DEMO\islocalip_override.txt
```

**Ves:** `icacls` sin `DENY`; `Test-Path` devuelve `False` y `False`.

4. **Reset del uid:** no hace falta, `demo_exfil.py` lo hace solo (si la Consola B tiene `SCORING_ADMIN_KEY` del Paso 2). Manual, opcional, en la Consola B:

```powershell
Invoke-RestMethod -Method Post -Uri "$API/usuarios/demo-pfi/reset" -Headers @{ 'X-API-Key' = $env:SCORING_ADMIN_KEY }
```

5. **Volver a arrancar el agente** en la Consola A (admin, ya preparada), solo esta línea:

```powershell
python -m agent.main --uid demo-pfi --agent-id Santi-PC-User --country AR --hora-simulada 11 --api-url $API
```

**Siguiente:** Paso 8 (lanzar el ataque de nuevo).

---

# CIERRE

### Paso 12 — Apagar la instancia · cualquier consola

**Cuándo:** terminaste de grabar. Antes, Ctrl+C al agente y Paso 11.2 (`--revert`) para no dejar la carpeta bloqueada.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\infra\deploy\apagar.ps1
```

**Ves:** `Confirmado: la instancia esta stopped.`

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\infra\deploy\estado.ps1
```

**Ves:** `Instancia : i-… (stopped)`. Fin. (Apagada igual cobran la Elastic IP y el EBS, ~USD 6/mes.)

---

## Resumen rápido (para tener a la vista)

| Paso | Consola | Comando |
|---|---|---|
| 1 | cualquiera | `prender.ps1` |
| 2 | B | preparar (`$H`, `$API`, keys SSM) |
| 3 | B | contraseña → login dashboard |
| 4 | A | agente `usuario-normal-demo` dry-run |
| 5 | B | `caso_bajo_riesgo.py` → Enter |
| 6 | A | Ctrl+C, cerrar |
| 7 | A **admin** | agente `demo-pfi` real |
| 8 | B | `demo_exfil.py` |
| 9 | navegador | `/` → detalle → explicación → umbrales → auditoría |
| 10 | B | `explorer` + `icacls` |
| 11 | A **admin** | Ctrl+C → `--revert` → verificar → agente de nuevo → Paso 8 |
| 12 | cualquiera | `apagar.ps1` + `estado.ps1` |

---

## Si falla

| Síntoma | Causa y arreglo |
|---|---|
| 401 en el agente / `Circuit breaker ABIERTO` | Key revocada o consola abierta antes de guardar la variable de usuario. Abrir consola nueva y releer `SCORING_AGENT_KEY`. |
| 401 en lecturas de `demo_exfil`/`caso_*` | `SCORING_API_KEY` del `.env` pisando la de SSM. Repetir el Paso 2. |
| 403 en el agente | Key, `--agent-id` y `--uid` no coinciden. `demo-pfi` ↔ `SCORING_AGENT_KEY` + `Santi-PC-User`; `usuario-normal-demo` ↔ `SCORING_AGENT_KEY_CASOS` + `Santi-PC-User-casos`. Si las dos variables tienen la misma key, rehacer el alta de `-casos` (Fase 0). |
| 403 en el reset | `SCORING_ADMIN_KEY` incorrecta: usar la de SSM, no la del `.env`. |
| El agente aborta al arrancar (`Configuracion invalida`) | Falta `SCORING_AGENT_KEY`, o `--api-url` no es `https://`. `--allow-admin-key` no sirve contra la nube. |
| `dry_run=True` en el Paso 7 | Se coló `--dry-run-enforcement`: sacarlo. |
| No sube de nivel | El agente no estaba corriendo antes del script (en `caso_bajo_riesgo`, se apretó Enter sin el agente arriba), o hay otro agente/escenario activo. |
| `--revert` imprime `respaldo /remove:d usado` | La consola no era administrador. Repetir elevado. |
| `/health/ready` no llega a 200 | Recién prendida tarda unos minutos; si sigue, `estado.ps1`. |
| `$H` sale vacío | La instancia no está prendida: Paso 1. |

---

## Apéndice: qué pasa en cámara (verificado en el código)

- **Proceso que termina el agente en `terminar_procesos`:** los del mismo usuario, distintos del propio PID, cuya línea de comandos contenga algún `process_markers`; por defecto solo `demo_exfil` (`agent/config.py:56`, `agent/process_filter.py:32-42`, `agent/enforcement.py:270-300`). Mata el `python scripts/demo_exfil.py`, **no** la ventana de PowerShell de la Consola B. Salvedad: si la Consola B se lanzara con el comando adentro (`powershell -Command "python scripts/demo_exfil.py …"`), esa PowerShell también coincide y se cierra.
- **Mapeo de acciones por defecto** (`api/app/scoring/config_store.py:146-151`): `critico → terminar_y_denegar`; `bajo`, `medio` y `alto → alertar`.
- **Umbral de aprendizaje por defecto:** 20 (`config_store.py:315`).
- **Host:** sale de `Get-HostSslip` (`infra/deploy/_comun.ps1:138-143`), IP pública con guiones + `.sslip.io`. Es Elastic IP (fija entre stop/start); si `prender.ps1` imprime otro, vale el impreso.
- **Denegación:** el agente aplica `/deny <usuario>:(OI)(CI)F` (`agent/enforcement.py:456`), por eso se ve `DENY` + `(F)`, no `(N)`.
- **Reset en `demo_exfil`:** `--reset` es el default; sin `SCORING_ADMIN_KEY` cargada lo omite en silencio (`demo_exfil.py:117-120`, `173-177`).

## Apéndice: discrepancias DEMO_FACULTAD.md vs. código

`DEMO_FACULTAD.md` no está en la rama actual; se leyó de `origin/estudio/defensa-27-10`. Todos los flags que usa existen; las diferencias:

1. **Ciclos de `caso_bajo_riesgo`:** el doc dice 8 (≈ 1 min); el default ahora es 3 (`scripts/caso_bajo_riesgo.py:64`, porque 8 llegaba a `alto`).
2. **Ciclos de `caso_conexion_red` (P6):** default pasó de 25 a 5 (`scripts/caso_conexion_red.py:100`; margen corto: máx. 69,5 vs. umbral `alto` 70). P6 no está en este guion.
3. **Pausa por Enter:** `caso_bajo_riesgo` bloquea en `input()` (`scripts/caso_bajo_riesgo.py:219`); el doc no lo menciona.
4. **`--allow-admin-key`** en el comando que imprime `caso_bajo_riesgo` (`:24`, `:202`): contra la nube se rechaza (solo loopback, `agent/main.py:93-95`). No copiar el comando que imprime el script.
5. **Reset "siempre":** solo con `SCORING_ADMIN_KEY` cargada.
6. **Salida de `icacls`:** el doc dice `(N)`; se ve `DENY` + `(F)`.
7. **`--protected-path` en `--revert`:** redundante (default igual, `agent/config.py:46`); se deja por explicitud.
8. **Aperturas automáticas:** `demo_exfil` y `caso_*` abren dashboard y Explorador solos (`scripts/demo_narracion.py:54-94`); `--no-abrir-navegador` / `--no-abrir-explorer` lo apagan.
9. **Invocación de `caso_bajo_riesgo`:** el doc usa `python -m scripts.caso_bajo_riesgo`; esta hoja usa `python scripts/caso_bajo_riesgo.py`.
