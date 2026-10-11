# E75: diagnóstico para la demo del 20/10 (solo lectura)

Rama `e75/entrega`, HEAD `30c070a`, 2026-10-11. Sin AWS: la CLI no tiene credenciales (`NoCredentials`), así que lo de la EC2 sale de scripts, informes y git, no de la nube.

## A. Qué versión corre en la EC2

### A1. Cómo se publica
- **API**: `infra/deploy/empaquetar_api.ps1`. Aborta si hay cambios sin commitear en `api/`, `scripts/_audit_common.py`, `scripts/_score_common.py` (`:57-64`). Id = `yyyyMMdd-HHmmss-<commit7>` (`:65-67`), código por `git archive HEAD` (`:78`), manifest con `release`, `commit` completo, `fecha_utc`, sha256 de artefactos (`:116-123`). Sube a `s3://<proyecto>-deploy-<cuenta>/releases/<id>/` (`:146-150`). **Ligado a commit: sí** (id + `manifest.json`). Los **artefactos de modelo salen del disco local, no de git** (`:88-107`): el commit no fija los modelos, solo el sha256 del manifest.
- **Instalación**: `desplegar_api.ps1` valida formato del id (`:34`) y manda `instalar_release.sh` por SSM (`:54-59`); este deja `/opt/scoring/current -> releases/<id>` (`instalar_release.sh:106-109`), conserva 2 releases (`:146-158`).
- **Dashboard**: `desplegar_frontend.ps1`. Id = solo timestamp `yyyyMMdd-HHmmss` (`:107`), `/srv/pfi-frontend-releases/<id>` + symlink (`:122-133`). **No hay chequeo de git limpio ni commit en el id**: el frontend NO queda ligado a un commit.
- **Endpoint de versión**: no existe. `/health` y `/health/ready` no traen versión (`schemas.py:362-385`, `routes.py:681-723`).

### A2. Estado con CLI
No ejecutable (sin credenciales). Comandos de solo lectura que habría que correr con perfil `pfi`, región `us-east-2`:
- `aws ec2 describe-instances --filters Name=tag:Name,Values=<…> --query "Reservations[].Instances[].[InstanceId,State.Name]" --profile pfi --region us-east-2`
- `aws s3 ls s3://pfi-ueba-deploy-<cuenta>/releases/ --profile pfi --region us-east-2` y `aws s3 ls s3://pfi-ueba-deploy-<cuenta>/frontend/ …` (el prefijo `frontend/<id>/` solo existe en plan B, `desplegar_frontend.ps1:118`)
- `infra/deploy/estado.ps1` hace lo mismo y además `readlink` por SSM, pero **solo con la instancia running** (`estado.ps1:48-59`) y usa `ssm send-command`, que vos me prohibiste.
Última instancia conocida según informe 18: **stopped** (`informes_codigo_e75/18_en_vivo.md:19`).

### A3. Qué commit corre (por documentación, no verificado en AWS)
`informes_codigo_e75/18_en_vivo.md:3,14`: API release **`20261010-115202-e1e7450`** (commit `e1e7450`, 2026-10-10), frontend **`20261010-115453`**, Caddy 2.11.7. Instancia apagada al cierre (`:19`). Guía 19 confirma: "Solo si cambió algo desde el commit `e1e7450`" (`19_demo_paso_a_paso.md:24`). `docs/verificacion/e75_preentrega.md:84` verifica que `e1e7450` existe y es ancestro de `e75/entrega`.
Posición en git: `e1e7450` (10/10 10:02) es ancestro de HEAD `30c070a`. Commits posteriores que tocan `api/` (`git diff --stat e1e7450 HEAD`: 22 archivos, +793/−252): `1d55caf` gate RF-21 (12:16), `529d828` feature set v1/v2, `58fd902` replay A/B, `4b1c218` test auth, `f574a96` pyarrow en `api/requirements.txt`, `a2d1f8a` comentarios. Frontend/agent/infra: `git diff --stat` sin cambios.

| Pregunta | Respuesta | Evidencia |
|---|---|---|
| (i) key de agente ligada a `agent_id` y `uids` (RF-02) | **Sí** | `d5844e7` (09/10 18:01) ancestro de `e1e7450` (`git merge-base --is-ancestor`); `auth.py:196-223` |
| (ii) login con token de sesión | **Sí** | `b234d78` (09/10 18:00) ancestro de `e1e7450`; informe 18 §4 lo probó en la nube (token 43 car., operador 403, logout 401) |
| (iii) criterio de promoción por no inferioridad | **No** | `1d55caf` (10/10 12:16) es posterior al deploy (11:52) y NO es ancestro de `e1e7450`; en `e1e7450` `metricas_service.py` no tiene `MARGEN_AUC`/`benchmark`. Además el scheduler está apagado en la EC2 (`user_data.sh.tftpl:110`), así que el gate no corre allá igual (`e75_cap10_vs_repo.md:209`) |

Consecuencia: lo que muestra la EC2 es el scoring/auth de `e1e7450`; el gate (iii) solo se demuestra con `gate_promocion.py`/local. Migración `010` pendiente según CLAUDE.md (informe 21 dice resultado de la migración — confirmar).

### A4. Si hubiera que comprobarlo con la instancia encendida (solo lectura)
- `readlink -f /opt/scoring/current` y `cat /opt/scoring/current/manifest.json` (por SSM Session/Run Command; ver `estado.ps1:55`). El manifest trae `release`, `commit`, `fecha_utc`.
- `readlink -f /srv/pfi-frontend` para el frontend.
- Sin SSM: no hay endpoint que exponga la versión. Mejora opcional (no hecha): agregar versión a `/health`.

---

## B. Agente en otra PC contra la EC2

### B1. Configuración
- No hay `.env.example` del agente; `agent/config.py:20` hace `load_dotenv()` (cwd) pero el flujo documentado usa variables de entorno y flags.
- **URL**: solo `--api-url` (`main.py:91`; `runbook_demo.md:98`: "único mecanismo"); default `http://127.0.0.1:8001` (`config.py:54`), sin env var.
- **Clave**: `SCORING_AGENT_KEY` (`config.py:57,191`) o `--api-key`. Sin ella el agente no arranca (`config.py:243-249`). `--allow-admin-key` solo con API en loopback (`:238`).
- **agent_id**: `--agent-id`, default `platform.node()-getpass.getuser()` (`config.py:166-170`). **uid**: `--uid`, mismo default (`:162-163`); la demo usa `demo-pfi` (`demo_exfil.py:56`).
- **Carpetas**: `AGENT_WATCH_DIRS` (separadas por `os.pathsep`, `config.py:173-180`), default `C:\PFI_DEMO\confidencial` (`:45`); todo debe estar bajo `DEMO_ROOT` (`AGENT_DEMO_ROOT` lo cambia, `:25-44`; validación `:224-231,267-273`); `AGENT_AUTO_CREATE_DEMO_DIR=1` crea las carpetas (`:220-222,275-278`).
- **Simulación**: `--hora-simulada 11` (`main.py:121`), `--country AR` (`:89`), `--dry-run-enforcement` (`:124`); override de país por archivo `DEMO_ROOT\country_override.txt` (`config.py:112`) que escribe `demo_exfil --vpn`.
- Otras: `AGENT_LOG_FILE` (`main.py:128`), `--protected-path`, `--process-marker` (default `demo_exfil`, `config.py:56`).

### B2. Alta de clave
- Herramienta: `python scripts/manage_agent_key.py alta <agent_id> --uid <uid> [--uid …] [--label L]` (`manage_agent_key.py:24-25,136-140`); `revocar <agent_id>` (`:106-128`).
- **Base**: no importa `api/`; usa `REDIS_URL` y `SUPABASE_DB_URL` del `.env` **de la raíz del repo donde se corre** (`:46-49,61-65`). Para que la EC2 la vea, tu `.env` tiene que apuntar al **mismo Redis (Upstash)** que usa la EC2. Tu `.env` apunta a Upstash (`caring-caiman-181890.upstash.io`) y Supabase pooler sa-east-1; que la EC2 use el mismo está afirmado en `runbook_demo.md:83` y `user_data.sh.tftpl:109`, **no verificado** (SSM sin credenciales). Alta escribe Redis (`:92`) y luego loguea en `historial_agent_keys` (`:95`); si falta `SUPABASE_DB_URL` el log falla (`:56`) — comportamiento exacto tras la clave creada: no verificado.
- **Formato de uids**: la key valida `uid in entrada["uids"]` (comparación exacta de string, `auth.py:221`) y `params.agent_id == key.agent_id` (`:216`). **El usuario de Windows NO tiene que estar en `uids`**: `uid` es el usuario vigilado, un id libre (`demo-pfi`). Lo que sí debe coincidir **exactamente** (mayúsculas incluidas) es `agent_id` de la key con el que envía el agente: por defecto `HOST-usuario` tal como lo devuelve `platform.node()`/`getpass.getuser()` (sin dominio, sin normalizar). Informe 18 dio de alta `Santi-PC-User` (`18_en_vivo.md:12`). Comando para obtener el valor exacto: `19_demo_paso_a_paso.md:9`. Alternativa robusta: pasar `--agent-id` explícito igual al del alta.

### B3. Requisitos de la PC
- Python: el agente no declara versión; CI corre agent con 3.11 (`.github/workflows/ci.yml:122`). Dependencias: `requests>=2.32`, `psutil>=7.0`, `python-dotenv>=1.0` (`agent/requirements.txt`). El `.venv` del repo carga TensorFlow; **el Python global falla con NumPy 2** (`18_en_vivo.md:10,69`), irrelevante para una PC que solo corre el agente (sin TF).
- Windows-only; carpeta `C:\PFI_DEMO\confidencial` o `AGENT_AUTO_CREATE_DEMO_DIR=1`.
- **Consola elevada**: `icacls /restore` necesita `SeRestorePrivilege` (`enforcement.py:213-244`). Sin elevar: error 1300 y `revert()` cae a `/remove:d`, perdiendo las denegaciones previas (`18_en_vivo.md:22-26`); `/deny` y `/save` funcionan sin elevar. **Contradicción**: `DEMO.md:46` dice "no elevado"; la guía 19 (`:36`) y el informe 18 dicen elevado. Vale lo segundo.

### B4. ¿`https://<host>/api`?
Sí. `exigir_https_fuera_de_loopback` acepta cualquier host con `https` (`api_client.py:58-66`) y `ScoringClient` solo hace `rstrip("/")` y concatena la ruta (`:86-88,105`). Caddy: `handle_path /api/*` quita el prefijo y proxy a `127.0.0.1:8001` (`Caddyfile:21-23`). URL exacta: `--api-url https://3-147-149-208.sslip.io/api` (guía 19 `:41`; la IP puede cambiar si se reasigna: `prender.ps1` imprime la nueva). Con `http://` aborta (rc=1) (`18_en_vivo.md:18`). Con **IP pelada** no hay cert válido; hace falta el nombre sslip.io (Let's Encrypt para el host `{$PFI_HOST}`, `Caddyfile:11`).

---

## C. Guion de la demo (`informes_codigo_e75/19_demo_paso_a_paso.md`, probada 10/10)

### C1. Resumen y supuestos
A) Antes: alta de key por PC (`:9-14`), admin key real de SSM (`:15`), revisar emails (`:16`), ensayo local `ensayo_demo_pep.py` (`:17`). B) Prender (`prender.ps1`) y desplegar solo si cambió algo desde `e1e7450` (`:19-31`). C) Login navegador, agente elevado con `--api-url https://…/api`, `demo_exfil.py` en otra consola con `--vpn RU --vpn-desde-ciclo 7 --no-notify`; se espera `critico` en ciclo 7 (97,06) con `terminar_y_denegar` (`:33-52`). D) Cierre: detener agente, `--revert` elevado, reset, `apagar.ps1` (`:54-69`).
**Asume la EC2** (host sslip.io) y **agente + `demo_exfil` en la misma PC** (el agente mata el proceso `demo_exfil` y `--vpn` escribe en `DEMO_ROOT` local, `config.py:56,112`). La API no está en la PC del agente. Alternativa local (`DEMO.md:41-72`, `runbook_demo.md:114-137`) asume API en `127.0.0.1:8001`.

### C2. Choques
| Restricción | Paso | Choque |
|---|---|---|
| Agente rechaza `http` fuera de loopback | `DEMO.md:57-62` (sin `--api-url`) y cualquier uso del default contra la EC2 | Local OK; contra EC2 hay que pasar `https://…/api` (guía 19 ya lo hace). `--allow-admin-key` (`DEMO.md:62`) no sirve contra la EC2 |
| Planificador apagado en EC2 | No hay paso de reentrenamiento en la guía | Sin choque, pero tampoco se puede **demostrar** reentrenamiento/gate en la EC2 (`user_data.sh.tftpl:107-111`) |
| API local y EC2 comparten Redis/Postgres | `19:17` ensayo local; `DEMO.md` completo; `runbook_demo.md:83` ("API local APAGADA") | Tu `.env` apunta a Upstash/Supabase reales y **no** define `SCORING_DISABLE_SCHEDULER` (solo `SCORING_FAKE_REDIS=0`, `.env:37`; el flag se lee en `main.py:96`). Una API local arrancada contra ese Redis: comparte `scoring:{uid}`, sesiones (`scoring:session:*`, `auth.py:36`), dedup, config; y si `reentrenamiento_automatico=True` en ese Redis el scheduler local dispararía el pipeline (default `False`, `config_store.py:236`). El **ensayo local con `ensayo_demo_pep.py`** hay que correrlo con `SCORING_FAKE_REDIS=1` y `SUPABASE_DB_URL=` vacío (`CLAUDE.md` Testing) para no ensuciar el estado ni los `eventos_crudos` de la nube |
| Login requiere contraseñas | `19:35` | EC2: `ADMIN_PASSWORD`/`OPERADOR_PASSWORD` en SSM (versión 3, `18_en_vivo.md:9`), distintas de las locales. Local: deben estar en el `.env` **raíz**, no en `api/.env` (`.env` raíz las define; valor no mostrado). Con placeholder el login da 401 (`CLAUDE.md`) |
| Otros (informe 18 §7) | `19:15,16,43-52` | `SCORING_ADMIN_KEY` de `api/.env` ≠ la de SSM (403 en reset); el `--no-notify` falla con token de sesión (401 por reset que invalida sesiones, `18:66`) → usar admin key fija; emails reales posibles (`notif` en `medio`); PC del compañero **sin ensayar** con agente real (`18:70`) |

### C3. Estado previo
- Usuario `demo-pfi` (key atada con `--uid demo-pfi`); `demo_exfil` resetea el uid al inicio (`demo_exfil.py:109-123,207`, requiere `SCORING_ADMIN_KEY`). Cold-start: `en_aprendizaje` hasta `umbral_aprendizaje=20` eventos (`CLAUDE.md`); los eventos `file_*` nunca se ablandan.
- Umbrales y acciones: defaults/Redis `bajo/medio/alto→alertar`, `critico→terminar_y_denegar`; umbrales 40/70/90. Verificar `GET /config/umbrales` y `/config/acciones` en el dashboard; `notif_niveles` desactivar o usar admin key.
- Carpeta `C:\PFI_DEMO\confidencial` en la PC del agente.
- **Script de limpieza**: no hay uno único. El reset por usuario (`POST /usuarios/demo-pfi/reset`, admin key, o implícito en `demo_exfil.py`) **solo borra el estado Redis de ese uid**; `eventos_crudos` e `historial_scores` en Postgres son append-only y no se tocan, así que el historial citado en el documento no se afecta. Riesgo: `demo_exfil`/agente escriben filas nuevas `demo-pfi` en `eventos_crudos` de la nube (crecen los totales de `/health`).

---

## D. Recomendación (una topología)

**Dashboard + API en la EC2 (sslip.io) con TLS; agente + `demo_exfil` en la PC de la demo (consola administrador); API local apagada.** Es la topología ya probada el 10/10. La PC del compañero corre su propio agente con su propia key (`--uid demo-pfi`, `agent_id` propio) contra `https://<host>/api`.

Pasos mínimos (R = solo lectura, M = modifica estado):
1. R — Conseguir credenciales AWS (`aws login`) y verificar release: `aws s3 ls …/releases/`, `aws ec2 describe-instances`.
2. R — En la PC del compañero: `python -I -c "import platform,getpass; print(f'{platform.node()}-{getpass.getuser()}')"`.
3. M (Redis + Postgres de la nube) — `scripts/manage_agent_key.py alta <agent_id> --uid demo-pfi` (si la key de `Santi-PC-User` ya existe, no hace falta; `revocar` si se perdió). Entregar por canal privado.
4. M (cuesta dinero) — `prender.ps1`; esperar `/api/health/ready` 200 (R).
5. M — `empaquetar_api.ps1` + `desplegar_api.ps1` **solo si querés incluir el gate (iii)/commits post-`e1e7450`**; si no, no desplegar (la guía lo dice, `19:24`). El frontend no cambió desde `e1e7450`, no hace falta redeploy.
6. R — Login admin y operador en navegador (no probado el 10/10).
7. M — Desactivar `notif_niveles` en el dashboard, o usar admin key fija de SSM en la consola de `demo_exfil`.
8. R — En ambas PCs: consola elevada, `.venv`/deps agente, `C:\PFI_DEMO\confidencial` existe; **ensayar la PC del compañero** antes del 20/10.
9. M — Demo (agente + `demo_exfil`); cierre con `--revert` elevado, reset del uid, `apagar.ps1`, `estado.ps1` (R), `revisar_gastos.ps1` (R).
Evitar: levantar la API local contra el Redis real (si hace falta, `SCORING_FAKE_REDIS=1` + `SUPABASE_DB_URL=`).

---

