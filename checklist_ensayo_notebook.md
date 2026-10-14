# Checklist: ensayo de la demo en notebook Windows

Rama `e75/entrega`, HEAD `d560079`. Solo lectura: no se abrieron los `.env` reales, no se tocó AWS/Redis/Postgres. Todo sale de código y de `.env.example`. Lo que no se pudo verificar sin AWS o sin los `.env` está marcado **NO VERIFICADO**.

Todos los comandos, desde la raíz del repo, en PowerShell.

---

## 1. Requisitos de la notebook

| Qué | Dato | Fuente |
|---|---|---|
| Python | **3.11** (README y CI). El `.venv` del escritorio es 3.12.3 (`.venv/pyvenv.cfg`) y también anda: CI mide local con 3.12. Fuera de 3.11/3.12: no verificado. | `README.md:36,71`; `.github/workflows/ci.yml:49,72,122` |
| SO | Windows (el agente es Windows-only; usa `icacls`, que viene con Windows) | `README.md:72`; `agent/enforcement.py:132` |
| Requirements del agente | `agent/requirements.txt`: `requests>=2.32`, `psutil>=7.0`, `python-dotenv>=1.0` | `agent/requirements.txt:1-3` |
| `demo_exfil.py` | Importa `agent.config` (→ `dotenv`, `requests` vía `agent/api_client.py`) y `demo_narracion` (`requests`). Con `agent/requirements.txt` alcanza. | `scripts/demo_exfil.py:43-52`; `scripts/demo_narracion.py:23`; `agent/config.py:16-18` |
| `manage_agent_key.py` | Necesita `redis`, `python-dotenv`, `sqlalchemy`, `psycopg2` (pins en `scripts/requirements.txt:23,32,38,39`). **No instalar `scripts/requirements.txt` entero**: trae tensorflow, pandas, jupyter (`:1-16`). Solo hace falta en la PC que da de alta keys. | `scripts/manage_agent_key.py:39-43` |
| pywin32 u otro | **No**. Ningún módulo del agente importa `win32*`/`ctypes` (grep de imports en `agent/*.py`). Solo `psutil`, `requests`, `dotenv` y `icacls`/`subprocess`. | `agent/enforcement.py:55-67`; `agent/collectors.py:38-52` |
| Carpeta de demo | Hay que crearla antes (ver §7) | `agent/config.py:275-295` |
| Consola | **PowerShell elevada** (ver §9) | `informes_codigo_e75/18_en_vivo.md:25` |

Instalación mínima (agente + demo_exfil):
```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r agent\requirements.txt
```
Además, solo en la PC que da de alta keys:
```powershell
.\.venv\Scripts\python.exe -m pip install redis==5.0.0 sqlalchemy==2.0.52 psycopg2-binary==2.9.9
```
(`py -3.11` es un comando de ejemplo, no está en el repo. `scripts/requirements.txt:23` pinea `redis==5.0.0`.)

AWS CLI: `prender.ps1`/`apagar.ps1` llaman a `aws` con `--profile pfi --region us-east-2` (§3). La notebook necesita `aws` en el PATH y el perfil `pfi` configurado, o `-PerfilAws <otro>`. Los scripts no instalan ni configuran nada de eso.

---

## 2. Variables de entorno (solo nombres)

Qué `.env` se lee y cuándo:
- **`agent/config.py:20`** hace `load_dotenv()` sin ruta. `python-dotenv` busca un `.env` desde el directorio del archivo hacia arriba, o sea el `.env` de la raíz del repo, si existe. Las variables ya definidas en el shell **no se pisan**. Lo importan el agente **y** `demo_exfil.py` (`scripts/demo_exfil.py:43`).
- **`manage_agent_key.py:46`** hace `load_dotenv(REPO_DIR / ".env")`, o sea el `.env` de la raíz.
- La API lee `api/.env` solo para `SMTP_*`/`GEMINI_*`. No aplica a la notebook.

### Agente (`python -m agent.main`)
| Variable | Obligatoria | Fuente |
|---|---|---|
| `SCORING_AGENT_KEY` | **Sí**, salvo `--allow-admin-key` con API en loopback. Sin ella el agente no arranca. | `agent/config.py:57,191,243-249` |
| `AGENT_AUTO_CREATE_DEMO_DIR` (`=1`) | No. Si no, la carpeta debe existir. | `agent/config.py:220-222,275-278` |
| `AGENT_DEMO_ROOT` | No (default `C:/PFI_DEMO`; debe ser absoluta). | `agent/config.py:25-41` |
| `AGENT_WATCH_DIRS` | No (default `DEMO_ROOT\confidencial`). | `agent/config.py:173-180` |
| `AGENT_LOG_FILE` | No. | `agent/main.py:128` |
| `SCORING_ADMIN_KEY` | Solo con `--allow-admin-key` (demo local). En la demo cloud **no** va. | `agent/main.py:141` |
| `USERDOMAIN` | Del SO; arma el principal para `icacls`. | `agent/enforcement.py:116` |

### `scripts/demo_exfil.py`
| Variable | Obligatoria | Fuente |
|---|---|---|
| `SCORING_ADMIN_KEY` | **Sí en la práctica**: sin ella se **omite el reset** (`:119`) y `--no-notify` no se aplica (`:229-231`). | `scripts/demo_exfil.py:117,215` |
| `SCORING_API_KEY` | No, pero **tiene prioridad** sobre la admin key para las lecturas GET (`_api_key()`). Ver trampa abajo. | `scripts/demo_exfil.py:59-62,77,219` |

**Trampa (no está en la guía 19):** `_api_key()` devuelve `SCORING_API_KEY` si existe, y `demo_exfil` importa `agent.config`, que carga el `.env` de la raíz. Si el `.env` de la notebook trae un `SCORING_API_KEY` local, las lecturas contra la nube usan esa key y no la de SSM: 401 probable. **NO VERIFICADO** (no se abrió el `.env`). Comprobar solo los nombres:
```powershell
Select-String -Path .env -Pattern '^\s*(SCORING_[A-Z_]+)\s*=' | ForEach-Object { ($_.Line -split '=')[0] }
```
Si aparece `SCORING_API_KEY`, setear antes de correr: `$env:SCORING_API_KEY = '<SCORING_API_KEY de SSM>'` o sacarla del `.env`. (Si no hay `.env` en la notebook, no pasa nada.)

### `scripts/manage_agent_key.py`
| Variable | Obligatoria | Fuente |
|---|---|---|
| `SUPABASE_DB_URL` | **Sí**: sin ella falla con `RuntimeError`. | `scripts/manage_agent_key.py:47,56-57` |
| `REDIS_URL` | **Sí** para apuntar a la Redis de la nube; el default es `redis://127.0.0.1:6379/0`. | `scripts/manage_agent_key.py:49,65` |

Ambas del `.env` de la raíz (formato en `.env.example:8,17`). **Cuidado en `alta`**: escribe en Redis (`:93`) **antes** de loguear en Postgres (`:95`), y la key se imprime después (`:98-101`). Si falta `SUPABASE_DB_URL` o Postgres no responde, la entrada queda en Redis pero **la key no se imprime y se pierde**. Si pasa: `revocar <agent_id>` y repetir `alta`.

---

## 3. `prender.ps1` y `apagar.ps1`

Ruta: `infra\deploy\prender.ps1`, `infra\deploy\apagar.ps1` (ambos cargan `_comun.ps1`).

| | `prender.ps1` | `apagar.ps1` |
|---|---|---|
| Perfil / región / proyecto (default) | `pfi` / `us-east-2` / `pfi-ueba` (`prender.ps1:20-22`) | idem (`apagar.ps1:14-16`) |
| Parámetros | `-PerfilAws` (alias `-Profile`), `-Region`, `-Proyecto`, `-MinutosSalud` (3), `-DryRun` | `-PerfilAws`, `-Region`, `-Proyecto`, `-DryRun` |
| Qué hace | Busca la instancia por tag (`_comun.ps1:117-127`) → `ec2 start-instances` (`:40`) → `wait instance-running` (`:45`) → espera SSM Online, 300 s (`:48`) → sondea `https://<host>/api/health/ready` hasta `-MinutosSalud` (`:63-74`). Si no responde y SSM está Online, prueba loopback por SSM (`:80`). | `ec2 stop-instances` + `wait instance-stopped` (`:33-34`) → relee el estado y confirma `stopped`; si no, error y `exit 1` (`:37-48`). |
| Imprime | Instancia, `[OK]`/`[AVISO]`, `Dashboard : https://<ip-con-guiones>.sslip.io`, `Agente    : python -m agent.main --api-url https://<host>/api   (con SCORING_AGENT_KEY)` (`:86-88`) y **siempre** el recuadro rojo "LA INSTANCIA QUEDÓ PRENDIDA" (`:90-97`) | `[OK] Confirmado: la instancia esta stopped.` y aviso de que la Elastic IP y el EBS siguen cobrando (~USD 6/mes) (`:42-51`) |

Comandos:
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File infra\deploy\prender.ps1 -DryRun   # ensayo: solo imprime
powershell -NoProfile -ExecutionPolicy Bypass -File infra\deploy\prender.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File infra\deploy\apagar.ps1
infra\deploy\estado.ps1      # debe decir (stopped) (doc 19 §D.4; mismo param -PerfilAws, estado.ps1:13-14)
```
Nota: en `-DryRun`, `Invoke-Aws` solo imprime el comando (`_comun.ps1:88-91`), así que ese ensayo no necesita credenciales AWS.

### ¿La URL depende de la IP?
**Sí, pero la IP es fija (Elastic IP)**:
- `Get-HostSslip` arma `<ip-con-guiones>.sslip.io` con `PublicIpAddress` de la instancia (`_comun.ps1:138-144`).
- La Elastic IP está declarada en `infra/main.tf:155-165` y su output la describe como "Fija: sobrevive al ciclo stop/start" (`infra/outputs.tf:65`). **NO VERIFICADO** que siga asociada hoy (requiere AWS). `prender.ps1` imprime el host real, y esa es la fuente de verdad.
- **Caddyfile**: `{$PFI_HOST}` y `{$PFI_EMAIL}` salen de `/etc/caddy/pfi.env` en la EC2 (`infra/deploy/caddy/Caddyfile:2,8,11`); `instalar_caddy.ps1` pasa el host calculado (`:56,62`). El host queda fijado **en la EC2, no en el repo**. Si la IP cambiara hay que reinstalar Caddy (`instalar_caddy.ps1 -Email <mail>`, `:21`).
- **`VITE_API_URL`**: `/api` relativo en el build AWS (`frontend/.env.aws:4`), o sea el frontend **no** depende de la IP. En local es `http://127.0.0.1:8001` (`frontend/.env.example:4`).
- **user_data**: no fija la URL pública (`grep sslip` en `user_data.sh.tftpl`: sin resultados).
- **Agente**: la URL va por `--api-url` en la línea de comandos; no hay URL pública en config ni en `.env`.
- Host citado en la guía 19 (`:5`): `https://3-147-149-208.sslip.io`. Si `prender.ps1` imprime otro, vale el impreso.

---

## 4. Parámetros SSM para el día de la demo

Convención: `/<project_name>/<VARIABLE>` con `project_name=pfi-ueba` (`infra/secrets.tf:22,43`; el script de bootstrap lee `$PREFIX/$nombre` en `infra/user_data.sh.tftpl:155-161` y lo confirma: "da /pfi-ueba/SCORING_ADMIN_KEY").

| Parámetro | Para qué |
|---|---|
| `/pfi-ueba/SCORING_ADMIN_KEY` | Reset del uid, `--no-notify`, config. **El único que hace falta** para `demo_exfil.py`. |
| `/pfi-ueba/SCORING_API_KEY` | Solo si aparece la trampa de `SCORING_API_KEY` de §2. |
| `/pfi-ueba/ADMIN_PASSWORD`, `/pfi-ueba/OPERADOR_PASSWORD` | Login del dashboard (`infra/secrets.tf:34-35`). |

Lista completa de nombres: `infra/secrets.tf:28-39`. La key del agente **no está en SSM**: vive en Redis y se da de alta con `manage_agent_key.py` (§1, §2).

Comando exacto (sin imprimirlo en pantalla ni guardarlo en un archivo):
```powershell
$env:SCORING_ADMIN_KEY = aws ssm get-parameter --profile pfi --region us-east-2 --name /pfi-ueba/SCORING_ADMIN_KEY --with-decryption --query Parameter.Value --output text
```
Es el mismo formato que usa `user_data.sh.tftpl:157-162` (`--with-decryption --query Parameter.Value --output text`), con `--profile pfi --region us-east-2` de `_comun.ps1:96`. Si el parámetro sigue con `PLACEHOLDER_CARGAR_MANUALMENTE`, el valor no sirve (`user_data.sh.tftpl:120-170`). **NO VERIFICADO** que tenga el valor real cargado.

---

## 5. Arrancar el agente

Comando (de `prender.ps1:88` y `informes_codigo_e75/19_demo_paso_a_paso.md:36-41`), en consola **elevada**:
```powershell
.\.venv\Scripts\Activate.ps1
$env:SCORING_AGENT_KEY = '<key de ESTE equipo>'
python -m agent.main --uid demo-pfi --country AR --hora-simulada 11 --api-url https://<host>.sslip.io/api
```
- **Clave del agente**: `--api-key` (`agent/main.py:92`) o env `SCORING_AGENT_KEY` (default de `--api-key`, `agent/config.py:191`). Se manda como `X-API-Key`.
- **`--api-url` http fuera de loopback**: se rechaza antes de enviar (`agent/config.py:236`, `exigir_https_fuera_de_loopback`).
- **Flags** (`agent/main.py:85-129`): `--uid`, `--agent-id` (default `<hostname>-<usuario>`, `config.py:166-170`), `--country`, `--api-url`, `--api-key`, `--allow-admin-key`, `--watch-dir` (repetible), `--protected-path`, `--process-marker`, `--app-marker`, `--network-scope {marked,all}`, `--max-events-per-minute`, `--poll-interval`, `--breaker-threshold`, `--breaker-poll-interval`, `--hora-simulada`, `--dry-run-enforcement`, `--revert`, `--log-file`.
- **¿Enforcement real o dry-run por defecto?** **Real.** `dry_run_enforcement` es `False` por defecto (`agent/config.py:214`) y el flag `--dry-run-enforcement` es `store_true` (`agent/main.py:124-125`). El log de arranque muestra `dry_run=False` (`agent/main.py:269-270`). Para ensayar sin tocar la máquina: agregar `--dry-run-enforcement`.
- Éxito: log `Agente PEP activo. uid=… agent_id=… api=… vigilando=… dry_run=False`. Ctrl+C manda `session:end` (`agent/main.py:303-306`).
- **El `agent_id` de la notebook** debe coincidir con el dado de alta. Ver el actual: `python -I -c "import platform,getpass; print(f'{platform.node()}-{getpass.getuser()}')"` (el mismo cálculo que `config.py:166-170`), o pasar `--agent-id`. El `--uid` debe estar entre los `--uid` del alta, o la API responde 403 (`scripts/manage_agent_key.py:13-16`).

Alta de key (en la PC que tenga `SUPABASE_DB_URL`/`REDIS_URL` de la nube):
```powershell
.\.venv\Scripts\python.exe scripts\manage_agent_key.py alta <agent_id> --uid demo-pfi --label demo
.\.venv\Scripts\python.exe scripts\manage_agent_key.py revocar <agent_id>
```
(`--uid` obligatorio y repetible, `--label`, `--actor`: `manage_agent_key.py:136-144`.) La key se muestra una sola vez.

---

## 6. `demo_exfil.py` del guion

Comando (guía 19 `:48`):
```powershell
.\.venv\Scripts\Activate.ps1
$env:SCORING_ADMIN_KEY = '<admin key de SSM>'
python scripts/demo_exfil.py --ciclos 14 --pausa 1.2 --vpn RU --vpn-desde-ciclo 7 --no-notify --api-url https://<host>.sslip.io/api
```
- Flags: `--ciclos` (def. 5), `--pausa` (1.5), `--vpn`, `--vpn-desde-ciclo` (1), `--uid` (def. `demo-pfi`), `--api-url` (def. `http://127.0.0.1:8001`), `--no-notify`, `--reset/--no-reset` (reset por defecto), `--carpeta`, `--dashboard-url`, `--no-abrir-navegador`, `--no-abrir-explorer`, `--no-guardar-reporte` (`scripts/demo_exfil.py:152-181`; `demo_narracion.py:54-100`).
- **Credencial**: `SCORING_ADMIN_KEY` para el reset (`:117-121`, header `X-API-Key`), el `PUT /config/notificaciones` de `--no-notify` (`:238,276`) y su restauración. Las lecturas GET usan `SCORING_API_KEY` si existe, si no la admin key (`:62`). **No** usa la key del agente.
- **Reset del uid**: **al inicio**, antes del primer ciclo y antes del vigía: `resetear_uid()` → `POST {api_url}/usuarios/{uid}/reset` (`:207`; `:109-123`). Con `--no-reset` se omite; sin `SCORING_ADMIN_KEY` se omite con aviso (`:119`). Después verifica el reset (`demo_narracion.verificar_reset_uid`, `:208-211`).
- Ciclos: crea/modifica/renombra/borra `dump_NN.dat` en la carpeta vigilada (`:127-150`) y lanza un `python` efímero de 2,5 s por ciclo (`:99-106`, `VIDA_AUXILIAR_SEG=2.5`).
- VPN: en el ciclo 7 escribe `RU` en `country_override.txt` e `isLocalIP=false` (`:261-266`), ambos en `DEMO_ROOT` (`agent/config.py:112,117`).
- Si el agente deniega la carpeta, `demo_exfil` sale con código 2 (`:271-273`).
- **Lo que abre por defecto y la guía no menciona**: navegador en `http://127.0.0.1:5173/usuarios/demo-pfi` (`demo_narracion.py:27`, `demo_exfil.py:191`), el Explorador de Windows (`:192`) y guarda un reporte en `docs/general/reportes/` (`demo_narracion.py:100`). En la notebook no hay frontend en `127.0.0.1:5173`. Para no abrir una pestaña muerta ni ensuciar el repo, agregar `--dashboard-url https://<host>.sslip.io --no-guardar-reporte` (o `--no-abrir-navegador`). **NO ejecutado**, solo leído.

---

## 7. Recurso/carpeta sensible

- Definida en `agent/config.py:32,44-47`: `DEMO_ROOT = C:/PFI_DEMO` (fijo, **no** depende de la máquina ni del usuario de Windows); `DEFAULT_WATCH_DIR = DEFAULT_PROTECTED_PATH = C:\PFI_DEMO\confidencial`; `acl_backup.txt`, `suspended_procesos.json`, `event_buffer.jsonl`, `country_override.txt` e `islocalip_override.txt` cuelgan de `DEMO_ROOT` (`:47-49,112,117`).
- Único override: `AGENT_DEMO_ROOT` (absoluta). `--watch-dir` y `--protected-path` deben resolver dentro de `DEMO_ROOT` o el agente aborta (`config.py:224-231,267-273`).
- **Hay que crearla antes** (`agent/config.py:280-295` aborta si no existe):
  ```powershell
  New-Item -ItemType Directory -Force C:\PFI_DEMO\confidencial
  ```
  o arrancar con `$env:AGENT_AUTO_CREATE_DEMO_DIR = '1'` (`config.py:275-278`). Mensajes del propio código: `config.py:282-286,291-295`.
- La denegación usa el **usuario de Windows actual** (`DOMINIO\usuario`, `enforcement.py:114-117`; `/deny usuario:(OI)(CI)F`, `:480`). Es dinámico, no hay ningún usuario fijo en el código.
- `demo_exfil.py` falla si `--carpeta` no existe (`:186-188`).

---

## 8. Salud de la API y panel

| Qué | URL / comando | Fuente |
|---|---|---|
| Readiness (200 si OK, 503 si no; sin auth) | `curl.exe -s -o NUL -w "%{http_code}" https://<host>.sslip.io/api/health/ready` | `api/app/scoring/routes.py:705-722` |
| Health (siempre 200, estado en el body) | `curl.exe -s https://<host>.sslip.io/api/health` | `routes.py:681-690` |
| Panel | `https://<host>.sslip.io` (Caddy sirve `/srv/pfi-frontend`; `/api/*` → uvicorn 127.0.0.1:8001 sin prefijo) | `Caddyfile:21-29`; `prender.ps1:53` |

Usar `curl.exe` (no el alias `curl` de PowerShell 5.1). `/api/health/ready` es lo que sondea `prender.ps1:63-67`. Tras `prender.ps1` puede tardar unos minutos (guía 19 §E).

---

## 9. Reversión

Comando (guía 19 §D.2), **PowerShell elevada**:
```powershell
python -m agent.main --revert --protected-path C:\PFI_DEMO\confidencial
```
Lógica: `agent/main.py:324-343`, `Enforcer.revert()` en `agent/enforcement.py:213-263`. `--revert` solo valida el alcance (`validate_scope`, `main.py:325`); **no exige** `SCORING_AGENT_KEY` ni API (la guía 19 `:59` lo setea de más, es inofensivo).

| Caso | Qué hace | Qué deja |
|---|---|---|
| **Elevado** | `icacls C:\PFI_DEMO /restore C:\PFI_DEMO\acl_backup.txt /C` (`:233`). Log `ACL de … restaurada desde …`; acción `ACL restaurada desde acl_backup.txt en <ruta>` (`:239-240`). Borra `acl_backup.txt` (`:241`). | Vuelve la ACL previa, **incluidas las denegaciones que ya existían antes del agente**. Sin `DENY`/`(N)` nuevos. |
| **Sin elevar** | `/restore` falla (error 1300: necesita `SeRestorePrivilege`, `informes_codigo_e75/18_en_vivo.md:25`) → cae al respaldo `icacls <carpeta> /remove:d <usuario> /T /C` (`:246-252`). Acción `respaldo /remove:d usado: …` (`:249`). | **Pierde las denegaciones previas** del usuario en todo el árbol. Informe 18 `:58`: "Sin elevación degrada a `/remove:d`". |
| Sin `acl_backup.txt` | Va directo a `/remove:d` (`:228-229`) | igual que sin elevar |
| Ambos | Además borra `country_override.txt`, `islocalip_override.txt` (`main.py:340-345`), reanuda procesos suspendidos (`:327`) y avisa que los procesos terminados no se recuperan (`:334-336`). | |

Verificar: `icacls C:\PFI_DEMO\confidencial` sin `DENY` ni `(N)`.

---

## 10. Discrepancias de `19_demo_paso_a_paso.md` con el código en `d560079`

1. **§B, "solo si cambió algo desde `e1e7450`" — sí cambió.** `git diff e1e7450..HEAD -- api agent frontend scripts infra`: 22 archivos, incluidos `api/app/scoring/{features,hybrid_service,isoforest_service,lstm_service,history_store,metricas_service,redis_state,routes,main}.py`, `api/requirements.txt` y la migración `010_metricas_modelo_gate_benchmark.sql`. Commits: `1d55caf`, `529d828`, `4b1c218`, `f574a96`, `a2d1f8a`. Qué versión corre en la EC2 **NO VERIFICADO** (requiere AWS). Hay que decidir si se redespliega o se prueba la versión vieja. Informe 18 (`:47`, ensayo del 10/10) corrió contra la anterior.
2. **§C.3, `demo_exfil.py` abre navegador, Explorador y guarda reporte con defaults** apuntando a `127.0.0.1:5173` (`demo_narracion.py:27,56-60`; `demo_exfil.py:191-192`; `demo_narracion.py:100`). La guía no pasa `--dashboard-url`/`--no-abrir-*`/`--no-guardar-reporte`.
3. **§A.3/§C.3, falta la advertencia de `SCORING_API_KEY`** (`demo_exfil.py:59-62`, §2 de este checklist). La guía solo habla de `SCORING_ADMIN_KEY`.
4. **§C.2, `Remove-Item Env:SCORING_ADMIN_KEY` no garantiza nada**: `load_dotenv()` (`agent/config.py:20`) la recarga desde el `.env` de la raíz si existe. No rompe nada porque el agente solo la lee con `--allow-admin-key` (`main.py:141`), pero la línea no hace lo que sugiere. Lo que sí protege es no pasar `--allow-admin-key`.
5. **§D.2, `$env:SCORING_AGENT_KEY` para `--revert` no es necesaria** (`main.py:324-343`, no llama a `validate_api`). Inofensivo.
6. **§D.3, "volver a correr `demo_exfil.py`" resetea solo si `SCORING_ADMIN_KEY` está en el entorno** (`demo_exfil.py:117-120`). Sin ella lo omite y sigue.
7. **`DEMO.md` contradice la guía** en elevación: `DEMO.md:48` "no elevado"; la guía 19 y el informe 18 dicen elevado, y el código lo confirma (§9). Ya anotado en `docs/verificacion/e75_demo_diagnostico.md:58`. Además `DEMO.md:46` apunta a `http://localhost:8001` (el repo usa `127.0.0.1`, ver CLAUDE.md).
8. **§A.1, el `agent_id` del compañero**: coincide con `default_agent_id()` (`config.py:166-170`). Sin discrepancia. Pero la guía no menciona que, si el `--uid` del agente no está entre los del alta, la API da 403 (`manage_agent_key.py:13-16`); lo cubre la tabla E de la guía.
9. **§A.2, keys "ya dadas de alta" (`FEDE-PC-FEDE`, `LAPTOP-7E9NKCHE-feder`)**: **NO VERIFICADO** (están en Redis de la nube). Si el `agent_id` de esta notebook difiere, hay que volver a hacer `alta`.
10. **§A.4, "hoy notifica `medio`"**: estado en Redis, **NO VERIFICADO** desde el repo. `--no-notify` lo apaga durante la corrida (`demo_exfil.py:236-242`) y lo restaura al final (`:274-278`).
11. **§A.5, `ensayo_demo_pep.py`**: coincide (`:300` imprime el OK; usa FakeRedis, `:47`), es local y no toca la nube.
12. **Host fijo de §5 de la guía (`3-147-149-208`)**: coincide con el diseño de IP fija, pero **NO VERIFICADO** hoy (§3).

Sin discrepancias en: pasos de `prender.ps1`/`apagar.ps1`/`estado.ps1`, flags del agente (`--uid`, `--country`, `--hora-simulada`, `--api-url`, `--revert`, `--protected-path`), mensaje `Agente PEP activo`, 403 por `uid`/`agent_id` ajeno, abort con `http://` fuera de loopback, rc=15 del proceso terminado (no se pudo verificar el valor numérico, solo que el marcador `demo_exfil` es el default, `agent/config.py:56`).
