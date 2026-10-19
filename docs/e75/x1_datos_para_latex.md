# E75 / X1: datos del repositorio para los marcadores del documento LaTeX

Fecha: 2026-10-08. Diagnóstico de solo lectura. No se modificó código, configuración ni infraestructura, y no se ejecutó nada contra AWS ni contra los mecanismos de mitigación.

**Contexto de ejecución.** Se trabajó sobre el working tree de `feature/cierre-modelos` (HEAD `82c298c`) sin cambiar de rama, porque en paralelo corre otra sesión (cierre de modelos, holdout y gate RF-21) con cambios sin commitear en `api/app/scoring/{history_store,main,metricas_service,reentrenamiento_scheduler}.py`, `CLAUDE.md`, el glosario y `scripts/benchmark/`. Para esos archivos se citó la versión commiteada (`git show HEAD:<ruta>`), y se marcan con **[WIP paralelo]** los datos que pueden cambiar cuando esa sesión termine. Este archivo no se commiteó: queda sin trackear.

**Niveles de certeza.** **Confirmado** = leído en código o configuración versionada. **Inferido** = deducido de documentación o de evidencia indirecta. **No determinable** = no se puede saber desde el repo.

---

## 1. Decaimiento temporal

| Dato | Valor | Fuente | Certeza |
|---|---|---|---|
| Vida media | `vida_media_dias = 3.0` días | `models/score_hibrido/config_score_hibrido.json:4` (versionado; único productor: Fase6) | Confirmado |
| Fórmula | `w_t = 1 - 0.5 ** (delta_dias / vida_media)`; `score_t = w_t*score_actual + (1-w_t)*score_(t-1)`; `delta_dias < 0` se lleva a 0 | `scripts/_score_common.py:86-107` | Confirmado |
| Uso online | `_fold_in_closed_day()` aplica el decay al cerrar el día, leyendo `artifacts.config["vida_media_dias"]` | `api/app/scoring/hybrid_service.py:192-199, 288, 383` | Confirmado |
| ¿Se puede cambiar en runtime? | **No.** Es fijo y se lee siempre del JSON. Ninguna ruta ni schema lo expone. | Docstring `api/app/scoring/config_store.py:3-5`; grep sin coincidencias en `routes.py`/`schemas.py`/`frontend/src` | Confirmado |
| Rango validado | No aplica (no se edita en runtime). La única validación es `half_life_days > 0` (`ValueError`) | `scripts/_score_common.py:96-97` | Confirmado |

## 2. Pipeline de entrenamiento (Fase 1 a Fase 6)

**Corrección para el documento: los notebooks están en `scripts/`, no en `ml_core/`.** `ml_core/` tiene solo `main.py` (una clase `MLPipeline` con IsolationForest `contamination=0.01` y una sesionización "dummy"), `travel_logic.py` y `requirements.txt`. No forma parte del pipeline vigente (CLAUDE.md, "Fuera de alcance"). Confirmado.

| Notebook | Qué hace (una línea) |
|---|---|
| `scripts/Fase1_analisis.ipynb` | Parsea CLUE-LDS línea a línea (muestreo determinístico 1/33) y genera features de entropía por usuario (`data/user_profile_entropy.csv`). |
| `scripts/Fase2_limpieza.ipynb` | Clasifica uids por volumen (`valid`, `service_account`, `low_activity`) y por tipo (`anonymous_ip`), y escribe parquets `clean_*` en chunks de 500.000 filas. |
| `scripts/Fase3_engineering.ipynb` | Genera las features de ambos modelos: agregado uid-día (8 features, IsoForest) y secuencias de 50 eventos (LSTM), más encoders y scalers. |
| `scripts/Fase4_forest.ipynb` | Entrena IsolationForest (`n_estimators=200, contamination=0.02, random_state=42`) con split temporal en el cuantil 0,8. |
| `scripts/Fase5_autoencoders.ipynb` | Entrena el autoencoder LSTM (`seq_len=50`) con split por usuario 70/15/15 y umbral en el p95 del error de reconstrucción. |
| `scripts/Fase6_score_hibrido.ipynb` | Combina IsoForest y LSTM en el score híbrido y fija `w_iso=0.5`, `vida_media_dias=3.0`, umbrales y `regla_piso` en `config_score_hibrido.json`. |

Fuente: `docs/scripts/arquitectura_scripts.md:120-125` (tabla del pipeline). Orden real: Fase1→5, Auditoria1, Auditoria2 (bloqueante), Fase6 y `export_train_references.py` (`:146-149`). Certeza: confirmado (los nombres de archivo verificados con `ls`; las descripciones, desde la documentación de arquitectura).

## 3. "253 sesiones etiquetadas"

**a. ¿Hay un conjunto con etiquetas de ataque en el repo?**
- Las 253 **no son de CLUE-LDS**. Son del dataset **LANL** legado: `data/summary_of_work.md:58-60` dice "Anomalous sessions (label=1) 253" sobre **7.614.573 sesiones LANL** (0,003 %). La etiqueta sale de las ventanas red team de LANL (`redteam.txt.gz`). Los archivos `sessions_features.*` **no existen en disco**, así que no se pueden verificar. Confirmado (ver `dataset_metricas_pfi75.md` §2, mismo relevamiento).
- CLUE-LDS no trae campo de etiqueta. `is_anomaly` en `scripts/models/*_test_results.parquet` es una **predicción del modelo**, no una etiqueta. Confirmado.
- `imbalanced-learn`/`SMOTE` solo aparecen en `ml_core/requirements.txt`, `README.md` y `alineaciones_pfi75.md`. Ningún notebook ni script del pipeline los importa. Confirmado.
- **Nuevo desde el E50:** existe un **benchmark con etiquetas sintéticas inyectadas** sobre CLUE-LDS: `scripts/benchmark/` (`generar_escenarios.py`, `puntuar.py`, `metricas.py`). Escenarios: S1 secuestro de cuenta por swap, S2 exfiltración inyectada (k=2/5/10) y S3 fuera de horario, cada uno con y sin país. Positivos = usuario-días de 924 "mundos" (27 víctimas, 77 ventanas de 7 días); negativos = 3.549 usuario-días originales de test de las víctimas. Seed 42, `manifest.json` con sha256. Fuente: `docs/analysis/benchmark_deteccion_baseline_20261006.md` §1. Confirmado.

**b. ¿Se usa hoy?** Las 253 de LANL, no: ningún notebook de Fase1-6 las consume (`docs/data/arquitectura_data.md:58`). El benchmark sintético sí está vigente como vara de evaluación offline, y la sesión paralela lo está conectando al gate de promoción (`scripts/benchmark/gate_promocion.py`, `api/app/scoring/sql/010_metricas_modelo_gate_benchmark.sql`, sin commitear) **[WIP paralelo]**. Confirmado.

**c. ¿Se pueden calcular precisión, exhaustividad y F1 sin reentrenar?**
- **Con etiquetas reales: no.** No existen para CLUE-LDS y las de LANL son de otro dataset y otra unidad (sesión vs. uid-día). Confirmado.
- **Con el benchmark sintético: sí, parcialmente, y ya está implementado sin reentrenar.** `scripts/benchmark/metricas.py:50-55` calcula ROC-AUC, PR-AUC, precisión@k, y recall y FPR en los umbrales operativos 70 y 90. F1 no se reporta directamente, pero sale de recall@umbral y de precisión con la misma matriz de positivos y negativos. Resultados: `docs/analysis/benchmark_deteccion_baseline_20261006.md`, `docs/analysis/candidatos_score_20261007.md` y `docs/analysis/modelos_v2_20261008.md`. Límite que hay que declarar en el documento: son ataques **sintéticos inyectados**, no ground truth, así que la cifra mide sensibilidad a esos patrones y no precisión en producción.

## 4. Infraestructura real

| Dato | Valor | Fuente | Certeza |
|---|---|---|---|
| Región AWS | `us-east-2` (la única que permite el SCP de la Organization; `us-east-1` da explicit deny) | `infra/variables.tf:1-5`, `infra/terraform.tfvars.example:12`, `infra/README.md:3` | Confirmado |
| Tipo de instancia | `t3.small` (2 GiB; TensorFlow en t3.micro arriesga OOM) | default `infra/variables.tf:32-40`; la instancia actual se creó el 2026-09-29 como t3.small (`docs/infra/plan_b_sesion1.md:10`, `docs/infra/plan_b_sesion2.md:5`) | Confirmado en .tf; el estado real, inferido desde la documentación |
| CloudFront definido | Sí, condicional: `count = var.cloudfront_habilitado ? 1 : 0` | `infra/frontend.tf:135-138`; variable `infra/variables.tf:98-108` (default `false`) | Confirmado |
| CloudFront creado | **No.** "La cuenta necesita que soporte de AWS lo habilite"; se usa el plan B | `infra/README.md:8-12` | Inferido (documentación; no hay tfstate para contrastar) |
| Proxy con TLS | **Caddy 2.11.7** en la propia EC2, con certificado ACME (Let's Encrypt/ZeroSSL) para un host `sslip.io`. Hay un fallback `tls internal` comentado | `infra/deploy/caddy/Caddyfile`, `infra/deploy/caddy/instalar_caddy.sh:21`; instalado por SSM el 2026-10-06 (commit `c8c52f2`, `docs/infra/plan_b_sesion2b.md`) | Confirmado (config); inferido (instalado) |
| Publicación de la API | Caddy en 443 → `handle_path /api/*` → `reverse_proxy 127.0.0.1:8001` (quita el prefijo `/api`). Un drop-in hace que uvicorn escuche solo en loopback. El SG abre 80 (ACME y redirección) y 443; el 8001 solo se abre a CloudFront si `cloudfront_habilitado=true`. Administración por SSM, sin SSH | `Caddyfile`; `instalar_caddy.sh:101`; `infra/main.tf:49-80`. La unit base usa `--host 0.0.0.0` (`infra/user_data.sh.tftpl:230`) y el drop-in de Caddy la pisa | Confirmado |
| Dashboard | Plan B: lo sirve Caddy desde `/srv/pfi-frontend`. Plan A: S3 privado detrás de CloudFront | `Caddyfile`; `infra/frontend.tf` | Confirmado |
| tfstate | **No está en esta PC.** El state es local "en la PC de infra" y está gitignoreado | `infra/versions.tf` (comentario de backend); `infra/README.md:256-260`; búsqueda de `*.tfstate*` sin resultados | No determinable desde este repo |
| Encendido | La instancia queda apagada por defecto (`instancia_encendida=false`) | `infra/variables.tf:54-60` | Confirmado |

**Contradicciones:**
- **Región us-east-2:** coinciden .tf, README y documento formal. Sin contradicción.
- **t3.small vs. t3.micro:** el .tf y el README dicen t3.small. `docs/infra/revision_terraform_20260929.md` (líneas 75, 96, 110, 308) y `sesion_infra_deploy_v1_20260929.md:27` dicen t3.micro, pero describen la instancia **anterior** (`describe-instances` del 2026-09-28), que se reemplazó por una t3.small el 2026-09-29. Si el documento formal dice t3.micro, está desactualizado.
- **CloudFront "no creado":** coincide con `infra/README.md:10`. La arquitectura que dibuja el README (líneas 20-35) todavía muestra CloudFront como entrada (plan A). Si el documento formal describe "TLS por CloudFront", tiene que pasar al plan B: TLS de punta a punta en la EC2, terminado por Caddy.
- `infra/main.tf:20-27` (comentario del SG) todavía dice "un solo puerto de entrada... agente entra por https://<cloudfront>/api"; quedó desactualizado frente a las reglas 80/443 del plan B. Es solo un comentario, no cambia el comportamiento.

## 5. Regiones de Upstash y Supabase

| Servicio | Región | Fuente | Certeza |
|---|---|---|---|
| Supabase (Postgres) | **`sa-east-1`** (São Paulo), por el hostname del session pooler `aws-0-<región>.pooler.supabase.com` | `SUPABASE_DB_URL` en `.env` de la raíz (no versionado) | Confirmado (hostname) |
| Upstash (Redis) | **No determinable.** El hostname `*.upstash.io` no codifica la región (es el nombre de la base) y ningún documento del repo la registra | `REDIS_URL` en `.env` de la raíz | No determinable (hay que consultar la consola de Upstash) |

Ninguno de los dos aparece en `infra/` con región propia: la EC2 los consume por URL (`infra/README.md:4-6`). Dato derivado: la API en us-east-2 habla con Postgres en sa-east-1, así que hay latencia interregional en las escrituras a Postgres.

## 6. Gemini (narrativa del correo de alerta)

Archivo único: `api/app/scoring/notifications.py`. Certeza: confirmado en código para toda la sección.

- **Modelos y endpoint:** `gemini-3.1-flash-lite` y luego `gemini-2.5-flash` (`:51-52`), vía `generateContent` con la key como query param (`:224-232`). `maxOutputTokens=400`. Timeout total de 6 s para todos los intentos (`:53`) y 1 reintento ante 429 por modelo (`:54, :237-244`).
- **Campos que entran al prompt** (`_armar_prompt_gemini`, `:160-192`):
  1. `uid` (`:174`)
  2. `nivel` de riesgo (`:174`)
  3. `score` con formato `x.x/100` (`:169`)
  4. Eventos recientes de Redis (`list_recent_events`, `:316`). Por cada evento: hora `HH:MM:SS` (`timestamp`), descripción del `tipo` (traducida con `TIPO_EVENTO_DESC` o el nombre crudo) y `detalle` (`:110-118`). `detalle` = nombre de archivo (`params.file`), nombre de proceso (`params.process`) o `ip_remota:puerto_remoto` (`hybrid_service.py:203-218`). Son hasta `eventos_recientes_limite` eventos (default 30, rango 1-200; `config_store.py:289-291`).
  5. Explicación XAI (top-3 features): nombre humanizado (`FEATURE_DESCRIPCIONES`), dirección y `z_score` (`:131-140`).
  6. El catálogo `ACCIONES_VALIDAS` (`:170, :191`).
- **Cómo se arma:** un único string f-string con instrucciones y datos **intercalados en el mismo mensaje `user`**. No hay system prompt, roles separados ni delimitadores de datos (`:171-192`, `:228`). Las instrucciones piden explicar sin proponer otro score ni nivel, y no inventar `accion_id`.
- **Sanitización o truncado de la telemetría:** **ninguna** en este camino. `uid` solo rechaza `\n\r\t` y prefijos reservados (`schemas.py:50-60`). `params` es un `dict` libre (`schemas.py:26`): el nombre de archivo o de proceso pasa tal cual al prompt, sin escapar ni truncar. Los únicos topes indirectos son el body de `POST /eventos` (256 KB, middleware en `main.py`) y la cantidad de eventos (máx. 200). Riesgo que hay que documentar: **inyección de prompt indirecta** a través de nombres de archivo o proceso que controla el host.
- **Qué se hace con la respuesta:** se toma solo `candidates[0].content.parts[0].text` (`:252-254`) y se descarta si tiene menos de 20 caracteres (`:259-261`). Se usa **solo como texto del cuerpo del correo** (`:318-328`), dentro de `MIMEText` plano (`:348`). **No dispara ninguna acción**: el nivel, la `accion_id` y el enforcement ya se decidieron antes en `process_event`, y la respuesta no se parsea ni se persiste. El asunto del correo no la incluye (`:301`).
- **Respaldo:** sin key, con timeout, error HTTP, 429 agotado, respuesta no parseable o corta, se cae al formato mecánico (`:329-343`): bullets de eventos recientes, bullets de features ("estuvo por encima/debajo de lo habitual (z=...)") y la guía fija `GUIA_QUE_HACER_AHORA` (`:87-94`), con este texto literal:
  - "Revisa los eventos listados mas abajo para contextualizar la alerta."
  - "Confirma si se trata de un falso positivo o de actividad efectivamente sospechosa."
  - "Si hace falta ajustar la politica, los umbrales y el mapeo de acciones se editan desde /umbrales en el dashboard."
  - "Si se confirma como sospechoso, escalalo para una revision mas profunda: este nivel no dispara una accion de contencion automatica adicional."
- El envío del correo nunca depende de Gemini, y cualquier falla queda logueada (`:268-270, :360-361`).
- **EC2:** `GEMINI_API_KEY` se lee de `api/.env` en local (`main.py`). En la EC2 depende de los parámetros SSM. No se verificó si está cargada en la instancia (no determinable sin AWS).

## 7. Seguridad: estado actual

| Pregunta | Respuesta | Fuente | Certeza |
|---|---|---|---|
| ¿Canal agente-API con TLS? | **Depende del despliegue.** El default del agente es `http://127.0.0.1:8001` (HTTP, local), configurable con `--api-url`. En AWS (plan B) el agente usa `https://<host>/api` y Caddy termina TLS con un certificado ACME válido. `requests` verifica el certificado por defecto y el agente no usa `verify=False` (grep sin coincidencias). Detrás de Caddy, el salto a uvicorn es HTTP por loopback | `agent/config.py:52`, `agent/main.py:90`, `Caddyfile`, `docs/infra/plan_b_caddy_sin_cloudfront.md:64,142` | Confirmado (código); inferido (uso real en la demo) |
| ¿Autenticación mutua (mTLS)? | **No.** No hay certificados de cliente en el agente ni en Caddy. El agente se autentica solo con `X-API-Key` | grep `cert=`/`ssl`/`verify` en `agent/` sin coincidencias; `Caddyfile` sin `client_auth` | Confirmado |
| ¿Clave del agente ligada a su identificador? | **Parcial.** Cada key se guarda en Redis como `scoring:agent_key:{sha256(key)}` → `{agent_id, enabled, created_at, label}`, con revocación individual (`scripts/manage_agent_key.py`). Pero `require_agent_key` solo comprueba que la entrada exista y tenga `enabled=true`, **sin cruzar el `agent_id` de la key con el `params.agent_id` del evento** (diferido a propósito). `SCORING_ADMIN_KEY` también pasa el tier agente | `api/app/scoring/auth.py:79-132` (lookup `:83`, chequeo `:118-120`, admin `:115`); CLAUDE.md, bullet `SCORING_AGENT_KEY` | Confirmado |
| ¿La clave admin o de consulta vive en el bundle o en el navegador? | **Bundle:** el código tiene un fallback `VITE_SCORING_ADMIN_KEY` (`frontend/src/lib/dashboardAuth.ts:3, :15`) que Vite incrusta en el JS si está definido al compilar. El `frontend/.env` local **sí lo define** (solo dev). El build de AWS usa `--mode aws` con `frontend/.env.aws`, donde la variable va vacía, y `desplegar_frontend.ps1:59-69` busca el valor de la `.env` local dentro de `dist/` para detectar una fuga antes de subir. **Navegador:** después del login, `POST /auth/login` devuelve la **API key estática del rol** (`routes.py:721-734`) y el frontend la guarda en **`sessionStorage`** (`dashboardAuth.ts:18-20`) para mandarla como `X-API-Key`. No es un token de sesión: es la key misma | archivos citados | Confirmado (código); inferido (que el bundle desplegado no la contenga: depende de que se use el script) |
| ¿Modo estricto? | `SCORING_STRICT_AUTH=1` (`auth.py:53`): sin keys configuradas devuelve 503 en vez de quedar abierto (fail-closed). Se activa por env var del proceso. En la EC2 está **fijado en `/etc/scoring/config.env`** por `infra/user_data.sh.tftpl:103-105`. En local, por defecto está apagado (fail-open) | archivos citados | Confirmado |

**Cambios desde el 04/10/2026** (`git log --since=2026-10-04` sobre auth, routes, agente, frontend e infra):
- `565f7b3`, `c0c379a`, `c8c52f2`, `ff2c5dc` (06/10): **plan B con Caddy**. Cambia el modelo de TLS: termina en la propia EC2 (antes: CloudFront → EC2 en HTTP), el 8001 deja de exponerse y la API pasa a escuchar en loopback. Es el único cambio relevante para seguridad.
- `7437c43` (05/10): `frontend/src/api/client.ts` solo formatea los mensajes de error 422. Sin impacto de seguridad.
- `05eb9a4` (07/10): `routes.py` solo cambia el feature set de la explicación. Sin impacto de seguridad.
- Sin cambios en `auth.py`, `agent/api_client.py`, `agent/config.py` ni `dashboardAuth.ts`. Confirmado.

## 8. Cobertura

**`pytest-cov` (y `coverage`) NO están instalados en `.venv`** (`pip show` → "Package(s) not found"). Tampoco figuran en `requirements*.txt` ni en `.github/workflows/ci.yml`. No se instalaron ni se corrieron. **Sin porcentajes.** Confirmado.

Si se mide más adelante, conviene excluir (o reportar aparte):
- **API (`api/app/scoring/`, 24 módulos):** `iam_providers.py` (Keycloak/mock, necesita servicios externos), `reentrenamiento_scheduler.ejecutar_pipeline_reentrenamiento` (lanza nbconvert de los notebooks), el camino real de SMTP y Gemini en `notifications.py`, y `history_store.py` contra Postgres real (la suite lo neutraliza a propósito). `api/app/main.py` no es la app real. `legacy/` es código muerto.
- **Agente (`agent/`, 7 módulos):** `enforcement.py` en sus ramas reales (`icacls`, terminar o suspender procesos: no se ejecutan en tests) y `main.py` (loop y CLI). La suite del agente es solo para Windows.
- **Fuera de cualquier medición de cobertura:** notebooks `Fase*`/`Auditoria*`, scripts de demo (`ensayo_demo_pep.py`, `demo_exfil.py`, `caso_*.py`, `simulator.py`), `scripts/benchmark/` y `scripts/analysis/`, `ml_core/`, `iam_mock/`, `frontend/` (no tiene suite).
- Caveat: los tests que hacen `POST /eventos` necesitan los artefactos de modelo no versionados y se saltean sin ellos (CLAUDE.md, "Testing"), así que una medición en CI daría una cobertura menor a la local en `hybrid_service`/`isoforest_service`/`lstm_service`.

## 9. Pruebas de RF-18, RF-19, RF-22 y RF-26

| RF | ¿Existe? | Archivo y nombre | Qué cubre / qué falta |
|---|---|---|---|
| RF-18 (ventana horaria) | **Parcial** | `api/tests/test_config_atomicidad.py`: `test_reentrenamiento_con_ventana_invalida_no_cambia_periodo_ni_flag` (:87), `test_reentrenamiento_valido_persiste_los_tres_campos` (:113), `test_reentrenamiento_sin_el_flag_preserva_el_valor_vigente` (:123); `api/tests/test_auditoria_api.py::test_put_reentrenamiento_audita_before_real_y_after` (:133) | Cubre la validación y la persistencia de `ventana_horaria`. **No hay test de `debe_reentrenar()`** (decisión dentro/fuera de la ventana, incluido el cruce de medianoche): grep sin coincidencias en `api/tests`. CLAUDE.md dice "testeada standalone sin I/O", pero esa prueba no está versionada |
| RF-19 (captura `eventos_crudos` + adapter) | **Parcial** | `api/tests/test_export_clue_filtro.py::test_motivo_exclusion` (:23, parametrizado) | Cubre solo el filtro del adapter (`motivo_exclusion`). **No hay test de `write_evento_crudo`**: la suite lo reemplaza por un no-op (`test_config_auth_y_validacion.py:63`, conftest) |
| RF-22 (log de reentrenamiento) | **Parcial** | `api/tests/test_config_auth_y_validacion.py`: `test_ruta_admin_rechaza_sin_key_y_con_key_de_dashboard` (:85), `test_ruta_admin_acepta_la_key_de_admin` (:93), `test_ruta_admin_sin_keys_configuradas_queda_abierta` (:100), `test_ruta_admin_con_strict_auth_y_sin_keys_da_503` (:107), parametrizados con `POST /config/reentrenamiento-log` (:43) | Cubre solo la autorización. `write_reentrenamiento_log` está mockeado (:60). No hay test de contenido ni de `GET /config/reentrenamiento-log`. `test_reentrenamiento_backup.py` lo usa como stub (:39) |
| RF-26 (aprendizaje, acción atenuada) | **Sí** | `api/tests/test_cu04_aprendizaje.py` (RF-23..27): `test_evento_de_archivo_no_apaga_en_aprendizaje_pero_si_la_atenuacion` (:83), `test_al_alcanzar_el_umbral_el_evento_de_archivo_sale_de_aprendizaje` (:99), `test_uid_nuevo_con_evento_de_proceso_atenua_la_accion_pero_no_el_nivel` (:117), `test_umbral_n_atenua_los_eventos_1_a_n_menos_1_y_el_n_es_normal` (:135), `test_cambio_de_umbral_entre_dos_eventos_subir_reingresa_y_bajar_sale` (:146); también `test_config_aprendizaje_put.py` (:48, :57, :63) | Necesita artefactos de modelo: sin ellos el módulo se saltea (docstring del archivo) |

Certeza: confirmado (grep de nombres de test sobre el working tree).

## 10. Paleta del dashboard por nivel

Fuente: `frontend/src/index.css`. Tema oscuro (default, `:root`, líneas 23-37) y tema claro (`:root[data-theme='light']`, líneas 85-99). Los componentes asignan color por **posición ordinal** del nivel, no por nombre (`frontend/src/lib/nivelDisplay.ts:44-59`). No hay hexadecimales hardcodeados en `.tsx`/`.ts` (grep). Confirmado.

| Nivel | Oscuro: texto | Oscuro: fondo / borde | Claro: texto | Claro: fondo / borde |
|---|---|---|---|---|
| bajo | `#34d399` | `rgba(16,185,129,.12)` / `rgba(16,185,129,.35)` (base `#10b981`) | `#166534` | `#dcfce7` / `#bbf7d0` |
| medio | `#fbbf24` | `rgba(245,158,11,.12)` / `.35` (base `#f59e0b`) | `#854d0e` | `#fef9c3` / `#fef08a` |
| alto | `#fb923c` | `rgba(249,115,22,.14)` / `.4` (base `#f97316`) | `#9a3412` | `#ffedd5` / `#fed7aa` |
| crítico | `#f87171` | `rgba(239,68,68,.16)` / `.45` (base `#ef4444`) | `#991b1b` | `#fee2e2` / `#fecaca` |
| 5.º nivel (si se configura) | `#fb7185` | base `#be123c` | `#9f1239` | `#ffe4e6` / `#fecdd3` |
| 6.º nivel (si se configura) | `#c084fc` | base `#9333ea` | `#6b21a8` | `#f3e8ff` / `#e9d5ff` |

(Los "base" en hexadecimal son la conversión de los `rgba` del tema oscuro.)

## 11. RNF-02 (consumo del agente)

**No existe salida.** El script `scripts/analysis/bench_rnf02_agente.py` existe (escribe por defecto `rnf02_agente.csv` en el cwd, `:52`), pero en el repo no hay ningún `rnf02*.csv` ni otro resultado (búsqueda de `*rnf02*` en todo el árbol). `benchmark_rnf_pfi75.md:55` lo confirma: "No se corrió medición: el agente no estaba corriendo y no se lanzó. Sin resultados de RNF-02." `docs/requerimientos/requerimientos_v7_3_para_latex.md:116` lo marca como "No verificable". **Sin media, p95 ni máximo de CPU/RSS.** Comando previsto: `benchmark_rnf_pfi75.md:68`. Confirmado. (RNF-01 sí tiene salida: `scripts/analysis/bench_rnf01_resultado.json`, fuera del alcance de este punto.)

## 12. Reentrenamiento: corridas reales y promoción

Regla vigente (en HEAD): se promueve solo si **ambos** modelos igualan o mejoran (`nuevo <= vigente`, redondeado a 6 decimales). IsoForest = tasa de anomalías en test; LSTM = error de reconstrucción medio en test (glosario `metricas_modelo`; `api/app/scoring/metricas_service.py`). **[WIP paralelo]:** la otra sesión está reemplazando esta regla por un gate basado en el benchmark (`metricas_service.py` con 282 líneas cambiadas sin commitear, `gate_promocion.py`, migración `010`). El documento formal debería describir la regla que quede después de ese commit.

Corridas reales registradas (en las tres el candidato salió peor y **no se promovió**; vigentes: `metricas_modelo` ids 15/16 del 2026-08-22, iso 0,007928 y lstm 0,115535):

| Fecha | Fila `historial_reentrenamientos` | iso vigente → candidato | lstm vigente → candidato | Resultado | Fuente |
|---|---|---|---|---|---|
| 2026-08-23 | id=14, `manual-corrida-real` | 0,007928 → 0,007928 (empata) | 0,115535 → **0,124841** (+0,0093, peor) | `promovio=False`, sin hot-swap | `docs/general/diagnostico_estado_real_20260825.md:91-93, 118-120` |
| 2026-08-25 | id=15, `scheduler-automatico` (100 % automática) | 0,007928 → 0,007928 (empata) | 0,115535 → **0,117471** (peor) | `promovio=False`; filas `metricas_modelo` 21/22 con `es_vigente=False` | `docs/general/rf20_rf21_corrida_automatica_real_20260825.md:49, 60-61, 73-80` |
| 2026-09-02 | id=17, `manual-corrida-real` (92 eventos de `eventos_crudos`: 27 replays + 65 de test) | 0,007928 → **0,008091** (peor) | 0,115535 → **0,122532** (+0,0070, peor) | `promovido=False`, sin hot-swap | `docs/general/rf21_promocion_real_intento2_20260902.md:20-25` |

Certeza: **inferido** (las filas de Postgres se transcribieron en esos documentos; no se consultó Supabase en este diagnóstico). Notas: (i) en la corrida del 02/09, Fase4/5 pisaron los artefactos en disco con los rechazados (`:26`); el respaldo y la restauración automáticos (`ARCHIVOS_RESPALDO`) se agregaron después, el 2026-09-28. (ii) La métrica comparada mide estabilidad, no calidad de detección (ver §3c).

## 13. Qué borra `DELETE /usuarios/{uid}`

Fuente: `api/app/scoring/routes.py:295-314` (sin cambios WIP) y `history_store.delete_historial` (`git show HEAD`, `:128-140`). Requiere `require_admin_key`. Si no había nada que borrar, devuelve 404. Confirmado.

| Almacén | ¿Se borra? | Detalle |
|---|---|---|
| Redis `scoring:{uid}` (estado vivo) | **Sí** | `reset_state` → `DEL` (`redis_state.py:412-413`) |
| Redis `scoring:{uid}:eventos` (eventos recientes) | **Sí** | `delete_recent_events` |
| Redis cooldown de notificación del uid | **Sí** | `delete_notif_cooldown` |
| Redis caché IAM `scoring:iam:{uid}` | **No** | Vence por TTL (1800 s éxito / 60 s falla) |
| Redis `scoring:dedup:{hash}` | **No** | La clave es un hash del evento, no del uid. TTL 6 h |
| Postgres `historial_scores` | **Sí** | `DELETE FROM historial_scores WHERE uid = :uid`. No traga errores |
| Postgres `eventos_crudos` | **No** | Append-only; el endpoint no lo toca |
| Cadena de hashes (`row_hash`/`prev_hash` de `eventos_crudos`, migración 007) | **No se toca** | Como los eventos crudos no se borran, la cadena por uid queda intacta y verificable |
| Postgres `drift_alerts` | **No** | Tiene `uid` (`sql/004:17`), pero no se borra |
| `historial_politicas`, `historial_reentrenamientos`, `metricas_modelo`, `historial_agent_keys` | **No** | No son por uid (o son de agente o globales) |

Consecuencia para el documento: el endpoint es una **herramienta de limpieza para demo** (docstring `:297-305`), no un "derecho al olvido". Los datos crudos del usuario y sus alertas de drift persisten en Postgres.
