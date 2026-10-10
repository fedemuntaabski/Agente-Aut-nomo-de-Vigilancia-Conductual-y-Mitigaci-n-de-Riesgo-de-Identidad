# Demo del 20/10: paso a paso

Probado en vivo el 2026-10-10 (informe 18). No contiene keys ni passwords: cada una va donde se indica. Todo desde la raíz del repo y con el `.venv`, nunca con el Python global.

Host: `https://3-147-149-208.sslip.io` (si la IP pública cambió, `prender.ps1` imprime el host nuevo).

## A. Antes de la demo (una vez, con anticipación)

1. **Key de la PC del compañero.** En su equipo: `python -I -c "import platform,getpass; print(f'{platform.node()}-{getpass.getuser()}')"` y pasarte ese `agent_id`. Después, desde tu equipo:
   ```powershell
   .\.venv\Scripts\python.exe scripts/manage_agent_key.py alta <agent_id> --uid demo-pfi --label demo
   ```
   La key se muestra una sola vez: pasársela por un canal privado (nunca por el repo ni por un informe).
2. **Keys ya dadas de alta:** `FEDE-PC-FEDE` (escritorio) y `LAPTOP-7E9NKCHE-feder` (notebook). Si alguna se perdió: `manage_agent_key.py revocar <agent_id>` y volver a dar de alta.
3. **Admin key real.** La de `api/.env` no coincide con la de la nube. Para el reset y `--no-notify`, `demo_exfil.py` necesita `SCORING_ADMIN_KEY` con el valor de SSM (`/pfi-ueba/SCORING_ADMIN_KEY`). Copiarlo a la consola de `demo_exfil` sin pegarlo en ningún archivo.
4. **Emails:** revisar en el dashboard (sección de notificaciones) qué niveles notifican. Hoy notifica `medio`. Desactivarlo antes de ensayar, salvo que quieras mostrar el email.
5. **Ensayo previo local, sin tocar la nube:** `python scripts/ensayo_demo_pep.py` debe terminar con `OK … ciclo PDP->PEP cerrado`.

## B. Prender y desplegar (si hace falta)

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File infra\deploy\prender.ps1
```
Esperar `/api/health/ready` = 200. Solo si cambió algo desde el commit `e1e7450`:
```powershell
infra\deploy\empaquetar_api.ps1            # imprime el id de release
infra\deploy\desplegar_api.ps1 -Release <id>
infra\deploy\instalar_caddy.ps1 -Email <mail>
infra\deploy\desplegar_frontend.ps1
```
La instancia **cobra mientras esté prendida**: prender el día de la demo y apagar al terminar.

## C. Correr la demo

1. **Login en el navegador:** abrir `https://3-147-149-208.sslip.io`. Como admin, un cambio de umbrales debe dar 200. Como operador, la página queda en solo lectura. Cerrar sesión al terminar.
2. **Agente, en PowerShell COMO ADMINISTRADOR** (clic derecho → "Ejecutar como administrador"). Si no, el `--revert` pierde las denegaciones previas:
   ```powershell
   .\.venv\Scripts\Activate.ps1
   Remove-Item Env:SCORING_ADMIN_KEY -ErrorAction SilentlyContinue
   $env:SCORING_AGENT_KEY = '<la key de ESTE equipo>'
   python -m agent.main --uid demo-pfi --country AR --hora-simulada 11 --api-url https://3-147-149-208.sslip.io/api
   ```
   Tiene que decir `Agente PEP activo` y mostrar eventos con su `score` y `nivel`. No debe aparecer `Circuit breaker ABIERTO`. Dejarla abierta.
3. **Exfiltración, en OTRA consola** (con el `.venv`, sin `SCORING_AGENT_KEY`):
   ```powershell
   .\.venv\Scripts\Activate.ps1
   $env:SCORING_ADMIN_KEY = '<admin key de SSM>'
   python scripts/demo_exfil.py --ciclos 14 --pausa 1.2 --vpn RU --vpn-desde-ciclo 7 --no-notify --api-url https://3-147-149-208.sslip.io/api
   ```
   Esta consola no se debe lanzar desde un wrapper con `demo_exfil` en la línea de comandos (el agente mata procesos con ese marcador).
4. **Qué se espera ver:** ciclos 1 a 6 en nivel `medio`/`bajo`; en el ciclo 7 se activa el país simulado (RU) y el nivel salta a **`critico`**, acción `terminar_y_denegar`. El agente termina el `python` de `demo_exfil` (rc=15, es normal) y deniega `C:\PFI_DEMO\confidencial`. Comprobarlo con `icacls C:\PFI_DEMO\confidencial` (aparece `(N)` para el usuario) o intentando abrir la carpeta. En el ensayo del 10/10 el score llegó a 97,06; no esperar que aparezca `alto` antes.
5. **Rechazos (opcional, para mostrar los controles):** con la key del agente, un `POST /api/eventos` con `uid` o `agent_id` ajeno da 403; un agente lanzado con `--api-url http://…` aborta antes de enviar nada.

## D. Cerrar (siempre, en este orden)

1. Detener el agente (Ctrl+C en su consola, o cerrar la ventana).
2. **Revertir, en PowerShell como administrador:**
   ```powershell
   $env:SCORING_AGENT_KEY = '<key>'
   python -m agent.main --revert --protected-path C:\PFI_DEMO\confidencial
   ```
   Debe decir `ACL restaurada desde acl_backup.txt` (sin `respaldo /remove:d`). Verificar con `icacls C:\PFI_DEMO\confidencial` que no quede `DENY` ni `(N)`.
3. **Reset del usuario** (con la admin key, desde tu consola): `POST /api/usuarios/demo-pfi/reset`, o simplemente volver a correr `demo_exfil.py`, que lo hace al inicio.
4. **Apagar y verificar:**
   ```powershell
   infra\deploy\apagar.ps1
   infra\deploy\estado.ps1        # debe decir (stopped)
   infra\deploy\revisar_gastos.ps1
   ```

## E. Si algo falla

| Síntoma | Causa y arreglo |
|---|---|
| `AttributeError: np.complex_` | Usaste el Python global. Activar el `.venv`. |
| 403 en el reset de `demo_exfil` | `SCORING_ADMIN_KEY` incorrecta: usar la de SSM. |
| 401 en `/config/notificaciones` o el reset | El token de sesión se invalidó. Usar la admin key fija, no un token de login. |
| `/revert` imprime `respaldo /remove:d` | La consola no era de administrador. Repetir elevado. |
| El agente aborta al arrancar | Falta `SCORING_AGENT_KEY`, o la URL no es `https://` fuera de loopback. |
| 403 en el agente | La key no corresponde a ese `agent_id` o `uid`. Volver a dar de alta con `--uid demo-pfi`. |
| No llega `/health/ready` | La instancia recién prendida tarda un par de minutos; si sigue, ver `estado.ps1` y `journalctl -u scoring-api`. |
