# Auditoría de secretos en historial git (READ-ONLY)

Repo: `fedemuntaabski/Agente-Aut-nomo-de-Vigilancia-Conductual-y-Mitigaci-n-de-Riesgo-de-Identidad` (PÚBLICO)
Fecha auditoría: 2026-09-26. Rama de trabajo: `analysis/preguntas-migracion-aws` (HEAD `34acc33`).
Alcance: 163 commits (`git rev-list --all`), 47 ramas locales, 53 ramas remotas, 0 tags, 0 stashes.
Ningún valor de secreto aparece en este documento: formato `2 primeros chars + **** + longitud`.
NO se modificó el repo, NO se rotó nada.

---

## 1) Resumen ejecutivo

### CRÍTICO (3)
1. **Gmail App Password real (probable)** `xk****16`, 16 letras minúsculas, forma exacta de App Password. Publicada en `api/.env.example` y en docs, en 49 de 53 ramas remotas. **SIGUE PRESENTE EN HEAD** (`docs/general/backlog_viejo_20260827.md:28,60`).
2. **Google API key (Gemini) probable** `AQ****53` (formato nuevo `AQ.…` de Google). Publicada en `api/.env.example:22` y `docs/general/auditoria_codigo_pre50.md:60`; en las puntas de 21 ramas remotas. No está en HEAD, pero sí en el historial publicado.
3. **Cuenta Gmail personal** usada como `SMTP_USER` (`ss****28`, 28 chars, dirección de correo real). Presente en HEAD (`docs/archivo/hoja_comandos_demo_grabada.md:75,404,410`; `docs/general/parte_a_historial_y_parte_b_notif_independiente.md:156`) y en 49 ramas remotas.

### ALTO
- Todas las credenciales críticas están en ramas remotas publicadas, aunque **no** en `origin/main` (su tip es `abb678e`, 2026-04-16, anterior al primer commit afectado `c3e0534`, 2026-08-10) ni en `origin/dev`. Borrar/rotar la key de la rama HEAD no basta: el historial de 49 ramas sigue público y GitHub cachea commits huérfanos y forks.
- `.gitignore` **no cubre** `*.tfstate*`, `*.tfvars`, `*.pem` (ver §4). Hay `infra/` (Terraform) ya trackeada: riesgo alto de que un `terraform.tfstate` / `terraform.tfvars` reales se suban por error. Hoy no existe ninguno en el historial.

### MEDIO
- Credenciales por defecto débiles documentadas: `ADMIN_PASSWORD` = `ad****5` (5 chars) y `OPERADOR_PASSWORD` = `op****8` (8 chars) en `.env.example:47-48` y docs. Son defaults de demo, no secretos, pero si se desplegaron así en AWS son adivinables.
- `docker_config/docker-compose.yml:12-13` con `HMAC_SECRET_KEY=de****14` y `ANONYMIZATION_SALT=de****8` (defaults dev; módulos no integrados).
- Datos de infraestructura/PII en docs de HEAD (ver §5): emails personales, hosts de Upstash/Supabase, IPs.

Sin hallazgos de: AWS access keys (`AKIA…`), tokens GitHub, `sk-…`, Slack, bloques `PRIVATE KEY`, ni URLs con contraseña real embebida (las URLs con credenciales son de demo local, contraseña de 4 chars tipo `test`/`root`).

---

## 2) Tabla de hallazgos

Ramas = remotas (`origin/*`) cuya PUNTA contiene el valor. Todas excluyen `origin/main` y `origin/dev`.

| # | Commit inicial (fecha) | Commit final | Ramas remotas con el valor | Archivo:línea | Variable / tipo | Clasif. | En HEAD | Servicio | Dónde rotar |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `c3e0534` (2026-08-10) | `6d93398` (2026-08-27) | 49/53 (47 locales) | `api/.env.example:17`; `docs/general/auditoria_codigo_pre50.md:51,56`; `docs/general/backlog_viejo_20260827.md:28,60` | `SMTP_PASSWORD` `xk****16` (Gmail App Password) | **real (probable)** | **SÍ** (`backlog_viejo_20260827.md:28,60`) | Gmail / Google Account | myaccount.google.com/apppasswords → revocar y regenerar |
| 2 | `c3e0534` (2026-08-10) | `6d93398` (2026-08-27) | 21/53 (20 locales) | `api/.env.example:22`; `docs/general/auditoria_codigo_pre50.md:59,60` | `GEMINI_API_KEY` `AQ****53` | **real (probable)**, formato Google `AQ.` | NO | Google Gemini (AI Studio / Cloud) | aistudio.google.com/apikey o Cloud Console → Credentials: borrar y crear nueva |
| 3 | `c3e0534` (2026-08-10) | `6d93398` (2026-08-27) | 49/53 (47 locales) | `api/.env.example:16`; `docs/archivo/hoja_comandos_demo_grabada.md:75,404,410`; `docs/general/parte_a_historial_y_parte_b_notif_independiente.md:156`; `docs/general/auditoria_codigo_pre50.md:50,55,57` | `SMTP_USER` `ss****28` (email personal) | **real** (PII, no secreto) | **SÍ** | Gmail | No se rota; usar 2FA y revisar accesos |
| 4 | `65e8ceb` (2026-07-24) | HEAD | 53/53 | `.env.example:47,48`; `docs/frontend/login_admin_gate_historia.md:148,149,282` | `ADMIN_PASSWORD` `ad****5`, `OPERADOR_PASSWORD` `op****8` | **dudoso** (default demo débil) | SÍ | Propia de la app | Cambiar en el entorno real (AWS Secrets Manager / env del despliegue) |
| 5 | `b490cff` (2026-05-06) | HEAD | 53/53 | `docker_config/docker-compose.yml:12,13` | `HMAC_SECRET_KEY` `de****14`, `ANONYMIZATION_SALT` `de****8` | placeholder / default dev | SÍ | Propia de la app | Módulos no integrados; generar valores fuertes si se activan |
| 6 | `efadf9d` (2026-09-09) | HEAD | varias | `scripts/ensayo_trigger_hash_chain.py:14`; `docs/general/ensayo_pool_hash_chain_20260909.md:132`; `docs/general/profiling_cprofile_pipeline_real_20260909.md:198`; `docs/general/fix_dockerfile_api_health_ready_20260910.md:182`; `docs/general/rf19_validacion_e2e.md:132` | URL con credencial embebida (`postgresql://<user>:<pw 4 chars>@localhost…`, `redis://…`) | placeholder (Postgres local de demo, contraseña de 4 chars) | SÍ | Postgres local | N/A (no es servicio publicado) |
| 7 | `65e8ceb` (2026-07-24) | HEAD | 53/53 | `.env.example:8,17,22,23,29,32` | `SUPABASE_DB_URL`, `REDIS_URL`, `UPSTASH_REDIS_REST_*`, `SCORING_*_KEY` | placeholder (URLs con `USER:PASSWORD@HOST`, texto explicativo, `REPLACE_ME`) | SÍ | — | — |
| 8 | `34acc33` (2026-09-10) | HEAD | `analysis/preguntas-migracion-aws` (local) | `infra/secrets.tf:28-38` | 11 variables (`SUPABASE_DB_URL`…`ANONYMIZATION_SALT`) | placeholder (texto descriptivo: "Cargar manualmente…", "Password de…") | SÍ | — | — |
| 9 | varias (2026-08-02 a 2026-08-28) | HEAD | varias | `docs/**`, `api/app/scoring/main.py:62-69` | `SCORING_API_KEY`/`SCORING_ADMIN_KEY`/`VITE_SCORING_ADMIN_KEY` con `test-…`, `pfi-…`, `POR…` | placeholder (prosa de docs, valores `test-*`, mensajes de error) | SÍ | Propia de la app | — |
| 10 | `bdbdf34` / `536f152` | `e068605` / `2d2341e` | ramas antiguas | `legacy/app/config.py:17-60`; `api/app/config.py`; `app/config.py`; `scripts/migrate_db.py` | `SUPABASE_URL`/`SUPABASE_SERVICE_KEY` | placeholder (`os.getenv(...)` sin valor) | NO | Supabase | — |
| 11 | `263d9b5` (2026-07-17) | HEAD | 53/53 | `.claude/skills/design/scripts/{icon,logo}/generate.py:56,59` | `GEMINI_API_KEY` | placeholder (`os.environ`, lectura de env) | SÍ | — | — |

Notas de clasificación:
- #1 y #2: no se puede verificar contra el servicio (sin red, read-only). La clasificación "real (probable)" se basa en la forma exacta del valor (16 letras minúsculas asociadas a `SMTP_PASSWORD`; prefijo y longitud de key de Google) y en que no coincide con ningún patrón de placeholder.
- Los valores de la fila #1/#2 fueron reemplazados en `api/.env.example` por placeholders (`tu_…`) en algún commit posterior, y en `auditoria_codigo_pre50.md` por `[REDACTADO]`. Redactar no elimina el historial.
- Escaneo por patrón genérico (AKIA, AIza, ghp_, github_pat_, gho_, sk-, xox, PRIVATE KEY) sobre todo el historial (incluye `.ipynb`): **0 hallazgos**. `data/` excluido del escaneo (ignorado por git).

---

## 3) Archivos sensibles que existieron en el historial

Búsqueda de `.env*`, `*.tfstate*`, `*.tfvars`, `*.pem`, `*.key`, `id_rsa*`, JSON de credenciales, dumps (`.sql/.dump/.bak`), `.cmd/.ps1`:

| Archivo | Commits (fechas) | En HEAD | Comentario |
|---|---|---|---|
| `.env.example`, `api/.env.example`, `frontend/.env.example` | 2026-07-17 … 2026-09-09 (muchos) | SÍ | **Nunca hubo un `.env` real trackeado.** `api/.env.example` contuvo credenciales reales entre 2026-08-10 y 2026-08-27 (ver §2 #1-#3). |
| `infra/terraform.tfvars.example` | `34acc33` (2026-09-10) | SÍ | Ejemplo con IPs (ver §5). No es `.tfvars` real. |
| `scripts/run_agent_task.cmd` | `c3e0534` (2026-08-10), `2878ad8` (2026-08-27) | (está en `.gitignore`) | Wrapper generado con rutas absolutas del equipo; ya estuvo commiteado. Revisar por rutas locales/usuario. |
| `scripts/install_agent_task.ps1`, `uninstall_agent_task.ps1` | `c5d12fb` (2026-08-01), `2878ad8`, `efadf9d` | SÍ | Scripts sin credenciales detectadas. |
| `*.sql` (migraciones `001`–`009`, `scripts/schema.sql`) | 2026-04-16 … 2026-09-01 | SÍ | Solo DDL, sin datos. |
| `*.tfstate*`, `*.tfvars` reales, `*.pem`, `*.key`, `id_rsa*`, JSON de cloud, dumps | — | — | **Ninguno existió nunca.** |

---

## 4) Cobertura del `.gitignore` actual

| Elemento | ¿Cubierto? | Detalle |
|---|---|---|
| `.env` | SÍ | `.env`, `.env.local`, `.env.*.local`, `.env.prod`, `.env.*.prod`. **Gap**: un `.env.staging`/`.env.development` sin sufijo `.local` NO queda ignorado; sugerir `.env.*` con excepción `!.env.example`. |
| `*.tfstate*` | **NO** | Sin regla. |
| `*.tfvars` | **NO** | Sin regla (el ejemplo `terraform.tfvars.example` es legítimo, pero `terraform.tfvars` real quedaría trackeable). |
| `.terraform/` | **NO** | Sin regla. |
| `*.pem` | **NO** | Solo `*.key`, `*.bin`. |
| Artefactos de modelo | SÍ | `*.joblib`, `*.pkl`, `*.h5`, `*.keras`, `*.parquet`, `*.npy`, `scripts/models/**`, `models/**/*.{json,csv,png}` (excepto `config_score_hibrido.json`), `data/**`. |
| Credenciales JSON de cloud | NO | Sin regla. |
| `scripts/run_agent_task.cmd` | SÍ | Ya ignorado. |

---

## 5) Otros datos sensibles publicados en HEAD (archivo:línea, tipo)

- Cuenta/ID de 12 dígitos (posible AWS Account ID, verificar): `docs/general/plan_testing_funcional_inyector.md:65`
- Ref/host de proyecto Supabase: `docs/api/hallazgos_api_3.md:19`, `docs/api/dependencias_upstash_supabase.md:192`
- Hostname Upstash: `docs/api/dependencias_upstash_supabase.md:11`, `docs/general/agent_key_storage_implementacion_20260828.md:142`, `docs/api/hallazgos_api_3.md:30`
- IPs no privadas (verificar si son públicas/Elastic IP o ejemplos): `docs/api/xai_y_reentrenamiento.md:259`, `docs/general/diagnostico_migracion_aws_reentrenamiento_20260902.md:327`, `docs/general/diagnostico_rf19_20_21_reentrenamiento_automatico.md:334`, `infra/terraform.tfvars.example:11,32`
- Emails personales (tipo EMAIL): `docs/api/dependencias_upstash_supabase.md:11`, `docs/api/review_funcionamiento_api.md:308`, `docs/archivo/demo_50/docs/manual_demo_18082026.md:52`, `docs/archivo/hoja_comandos_demo_grabada.md:75,404,410`, `docs/general/agent_key_storage_implementacion_20260828.md:142`, `docs/general/auditoria_codigo_pre50.md:25,27,55,57`, `docs/general/backlog_viejo_20260827.md:24,26`, `docs/general/diagnostico_migracion_aws_20260910.md:66`, `docs/general/exploratorio_notif_y_monitoreo.md:10,13,29`, `docs/general/fix_notificar_admin_smtp.md:23,74,86,107`, `docs/general/manual_demo_18082026.md:61`, `docs/general/parte_a_historial_y_parte_b_notif_independiente.md:156`, `docs/general/plan_testing_funcional_inyector.md:84,210`
- Contraseñas de demo (`ADMIN_PASSWORD`, `OPERADOR_PASSWORD`) documentadas: `.env.example:47-48`, `docs/frontend/login_admin_gate_historia.md:148,149,282`, `docs/frontend/login_admin_tier_fix.md:125,126`, `docs/frontend/verificacion_login_y_fix_403_readonly.md:37`

---

## 6) Qué no pude verificar

- Validez real de las credenciales #1 y #2: no hay acceso a red ni corresponde probarlas. Confirmar en la consola de cada servicio (Gmail: actividad del App Password; Google: uso de la key).
- Forks, PRs, objetos huérfanos/reflog en GitHub y caches de commits: no accesibles desde el clon local. Un commit publicado puede seguir siendo alcanzable por SHA aunque se reescriba el historial; por eso la rotación es obligatoria, borrar historial no la reemplaza.
- Ramas remotas no fetcheadas o borradas en GitHub que aún tengan objetos accesibles.
- Contenido dentro de archivos binarios/comprimidos y de `data/` (ignorado, no versionado).
- Reflog local y stashes: 0 stashes; reflog no se consideró parte del historial público.
- Los posibles Account ID/IP públicas de §5 requieren revisión visual: la herramienta detecta el patrón, no su significado.
- Valores parcialmente detectados solo por forma (e.g. si `AQ****53` corresponde a una key de Gemini activa o a otro producto de Google).
