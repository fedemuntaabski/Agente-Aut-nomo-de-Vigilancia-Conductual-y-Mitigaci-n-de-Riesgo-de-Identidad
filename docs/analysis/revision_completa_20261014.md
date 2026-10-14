# Revisión completa del sistema — mejoras posibles (2026-10-14)

Rama `feature/iam-keycloak-bidireccional`. Revisión de solo lectura: no se corrigió
nada de lo que sigue (salvo la sección 0, ya hecha). Cada punto tiene evidencia
verificada en esta sesión, no supuesta. Presentación: **27/10/2026**; la rama
`e75/entrega` no se toca.

Prioridades:
- **P0**: puede arruinar la grabación o la defensa. Hacer antes del 27/10.
- **P1**: arreglo chico y seguro, con valor visible. Conviene antes del 27/10, en rama aparte.
- **P2**: mejora real, pero después de la entrega o como trabajo futuro en la defensa.

---

## 0. Ya resuelto en esta sesión

- **El .docx de requerimientos v7.3 estaba desactualizado respecto de su propio `.md`**: la revisión del 2026-10-10 (RF-02 y RNF-13 → Implementado, RNF-01 → Parcial, RNF-02 → Implementado) estaba solo en `requerimientos_v7_3_para_latex.md`. El v7.4 (docx y md) las incorpora, junto con RF-31/RF-32/HU-17. Ver `docs/requerimientos/cierre_v7_4.md`.
- Integración IAM bidireccional, badge en el dashboard y Escena 7 del manual, ensayada.

---

## 1. Demo y documentación operativa

### 1.1 [P0] El manual contradice el mapeo de acciones vigente
- **Evidencia**: `docs/general/manual_grabacion_6_escenas.md:95` espera en el preflight `"alto":"terminar_procesos"`, y la Escena 2 (`:224`, `:259`) tiene como objetivo "mostrar `terminar_procesos` al llegar a `alto`". Pero `ACCIONES_DEFAULT` (`api/app/scoring/config_store.py:146-151`) es `alto→alertar`, `critico→terminar_y_denegar`, y CLAUDE.md dice que es deliberado. En el ensayo de hoy: `alto → alertar`, `critico → terminar_y_denegar`.
- **Impacto**: quien siga el preflight al pie de la letra hace `PUT` del mapeo viejo y cambia la política sin querer; la Escena 2 promete algo que no va a pasar.
- **Propuesta**: alinear el preflight y la Escena 2 al mapeo vigente. Hay dos opciones: que la escena muestre `alertar` en alto y `terminar_y_denegar` en crítico (extender a 14 ciclos, como en la Escena 7), o que use un mapeo temporal con restauración (patrón ya existente en `catalogo_acciones.py`). Decisión del autor.
- **Esfuerzo**: 30 min de texto + 1 ensayo.

### 1.2 [P0] Rutas y supuestos del manual que no aplican en esta máquina
- El manual usa `C:\venvs\agente_ueba\Scripts\python.exe`; acá no existe (el venv es `.venv`). Sección 2 dice que "nadie corrió el dashboard en un browser real": ya se hizo hoy (Escena 7, polling de 2 s observado).
- `frontend/.env` tiene `VITE_API_URL=http://localhost:8001`, contra la regla de `127.0.0.1` de CLAUDE.md (cuesta 1-2 s por conexión en esta PC). Es local del autor: cambiarlo a mano.
- **Propuesta**: parametrizar el intérprete al principio del manual ("`$PY` = ruta del venv") y actualizar la sección 2.

### 1.3 [P1] El título del manual dice "6 escenas" y ya son 7
Se mantuvo el nombre del archivo por las referencias; renombrar cuando se haga limpieza de docs.

---

## 2. Seguridad

### 2.1 [P1] Login y API keys con caracteres no ASCII → error 500
- **Evidencia**: `auth.py:153,173,237,278,290` usan `hmac.compare_digest(str, str)`. Con un string no ASCII levanta `TypeError: comparing strings with non-ASCII characters is not supported` (verificado). Un `POST /auth/login` con password `contraseñá`, o un header `X-API-Key` con `ñ`, termina en 500 en vez de 401.
- **Propuesta**: comparar bytes: `hmac.compare_digest(a.encode(), b.encode())`. Una línea por uso + 1 test.

### 2.2 [P1] Sin límite de intentos en `POST /auth/login`
- Ni la API (`routes.py:745`) ni Caddy (`infra/deploy/caddy/Caddyfile`) limitan intentos. El dashboard en la EC2 queda expuesto a fuerza bruta.
- **Propuesta mínima**: contador por IP en Redis con ventana (mismo patrón epoch-en-valor que `dedup_service`), 429 después de N fallos. O delegar el login al IAM (ver 6.1).

### 2.3 [P1] `POST /config/auditoria` permite escribir entradas de auditoría arbitrarias
- **Evidencia**: `routes.py:620-627` acepta `form/actor/before/after` del cliente. Los `PUT /config/*` ya auditan solos (`_auditar`, `routes.py:181`), y el frontend no llama a este endpoint (solo hace GET, `frontend/src/api/auditoria.ts:6`).
- **Impacto**: un token admin puede fabricar entradas con cualquier `actor`, lo que debilita RF-17 como evidencia.
- **Propuesta**: borrar el endpoint (código muerto con riesgo). Revisar también el glosario, que todavía menciona `recordAuditEntry` del frontend.

### 2.4 [P2] El agente corre como el propio usuario monitoreado
- **Evidencia**: `scripts/install_agent_task.ps1:31` crea la tarea `/sc onlogon /rl limited` con el usuario logueado; la key del agente vive en su entorno.
- **Impacto**: el usuario vigilado puede matar el agente, leer su key y mandar eventos benignos para bajar su score. Es la amenaza típica de un UEBA.
- **Propuesta**: servicio de Windows como SYSTEM, key en DPAPI de máquina y señal de vida (ver 3.2). Mencionarlo en la defensa como limitación conocida.

### 2.5 [P2] Dependencias de 2023
`fastapi==0.104.1` (Starlette 0.27) y `tensorflow==2.16.1`. Actualizar exige correr `run_regression_test.py` (paridad numérica). Las actions de CI no están pineadas por SHA (TODO en `.github/workflows/ci.yml`).

---

## 3. API y datos

### 3.1 [P1] Las claves de dedup nunca se borran
- **Evidencia**: `dedup_service.store_response` guarda `expires_at` dentro del valor (sin TTL nativo, porque `_InMemoryRedis.set` no acepta `ex`, `redis_state.py:41`) y solo se ignora al leer. Hoy el Redis real tiene 295 claves, de las cuales **239 (81 %) son dedup muertas** (medido con `SCAN` de solo lectura). Crece una clave por evento, cada una con la respuesta completa.
- **Impacto**: memoria del plan de Upstash, y `list_uids()` (`redis_state.py:347`) hace `SCAN` de todo el keyspace en **cada** `GET /usuarios`, que el dashboard pide cada 2 s: se vuelve más lento a medida que crecen los eventos. Lo mismo pasa con `scoring:session:*` (ya marcado con `ponytail:` en `auth.py:111`).
- **Propuesta**: `set(..., ex=TTL)` con Redis real; agregar `ex` ignorado a `_InMemoryRedis.set`. ~10 líneas + test.

### 3.2 [P1] No hay forma de ver que un agente dejó de reportar
- `ultima_actividad` (`schemas.py:126`) es el `time` **del evento**, que con `--hora-simulada` es falso, así que no sirve como señal de vida. No existe un "visto por última vez" en hora de recepción ni una alerta de "agente silencioso".
- **Propuesta**: guardar `recibido_epoch` (hora del servidor) en `UserScoringState` y mostrar en el listado "sin reportar hace N min" pasado un umbral. Esto es lectura de estado, no lógica de scoring, así que respeta PEP/PDP.

### 3.3 [P2] Ya documentados en CLAUDE.md, sin cambios
Sigue pendiente lo que el propio CLAUDE.md ya lista: retención de `eventos_crudos` (crece sin límite), huecos de eventos tardíos (`is_backdated`), IAM y SMTP síncronos en `POST /eventos`, Postgres caído no degrada `/health/ready`.

---

## 4. Modelos (ver `docs/analysis/informe_final_modelos.md`)

Todos documentados y con decisión tomada; se listan para planificar trabajo futuro:

- **[P2] Zona horaria**: v1 calcula horas en UTC; CLUE es Viena y el agente corre en Argentina. Es el arreglo de mayor relación valor/esfuerzo del lado ML (features horarias corridas 3-5 h), pero exige reentrenar y re-pasar el gate RF-21.
- **[P2] Dependencia del país**: la detección "con país" y el crítico de la demo VPN salen de `n_distinct_countries`/`country_changed`. Conviene decirlo explícitamente en la defensa: es la limitación que más fácil puede detectar un evaluador.
- **[P2] LSTM sin señal secuencial** (Spearman 0,989 al permutar) y salto 100 % ISO → 50/50 al cerrar el primer chunk.
- **[P2] Sesgo del RMS en usuarios inmaduros**: decisión final de no rediseñar.

---

## 5. Frontend

- **[P1] Los "vistos" de alertas son por pestaña**: `AlertsPage.tsx:14` usa `lib/alertAck.ts`, que guarda en `sessionStorage`. Si se cierra la pestaña se pierden, y otro analista no los ve. Para el discurso de "uso real de un analista SOC", un ack en la API (quién, cuándo, comentario) es la mejora más visible.
- **[P2]** Sin tests de frontend; páginas de listado y forms de `/umbrales` duplicados; bundle de recharts de 764 kB (los tres ya documentados).

---

## 6. Integración IAM (lo nuevo) — siguientes pasos

1. **[P2] Login del dashboard con Keycloak (OIDC)**: reemplaza los 2 usuarios en memoria de `auth.py:263` y de paso resuelve 2.1/2.2. Es el siguiente paso natural para "complemento del IAM".
2. **[P2] Estándar de señales**: OpenID Shared Signals Framework / CAEP en vez de la Admin API propietaria de Keycloak.
3. **[P2] Cache de "uid desconocido para el IAM"**: hoy, con Keycloak activo, un uid que no existe en el realm cuesta una consulta por evento (marcado con `ponytail:` en `iam_service.py`).
4. **[P2]** `POST /usuarios/{uid}/reset` podría limpiar también `ueba_risk_level` (hoy hay que usar `scripts/reset_iam_demo.py`).

---

## 7. Repositorio y documentación

- **[P1] CLAUDE.md desactualizado en varios puntos verificados**:
  - Dice que `legacy/app/` es código muerto a no tocar: `legacy/` ya no existe.
  - Dice que `api/requirements.txt` "sigue sin pin de tensorflow/numpy/pandas": están pineados (`tensorflow==2.16.1`, `numpy==1.26.4`, `pandas==2.2.2`, y la CI lo confirma).
  - El glosario menciona `recordAuditEntry` en el frontend: no existe.
- **[P2] Tamaño de CLAUDE.md + glosario**: ~96 kB (~25 k tokens) que se cargan en cada sesión, con párrafos de historia de sesiones. Conviene dejar en CLAUDE.md solo invariantes y reglas, y mover la historia a `docs/`. Bajaría el costo por sesión y el riesgo de contradicciones como las de arriba.
- **[P2] Basura en la raíz**: 14 informes `*_pfi75.md` sueltos en la raíz (`alineaciones_pfi75.md`, `benchmark_rnf_pfi75.md`, …), ignorados como `api_run_20260901.log`, `_backup_clue_combinado_*`, `htmlcov/`. `docs/general/` tiene 160 archivos sin índice por fecha. Mover los informes a `docs/e75/` y archivar.
- **[P2] `ml_core/` y `docker_config/`**: fuera de uso según CLAUDE.md (Docker deprioritizado, compose roto con `VITE_SCORING_API_KEY`). Decidir si borrar o marcar como archivo.

---

## Orden sugerido hasta el 27/10

1. **1.1 y 1.2** (manual alineado y ensayado): sin esto, la grabación puede mostrar algo distinto de lo que se narra.
2. **2.1, 2.3 y 3.1**: tres arreglos chicos, con test, en una rama aparte. No tocan scoring.
3. **3.2 o 5 (ack en la API)**: elegir **uno** de los dos como mejora visible para el evaluador.
4. Corregir los 3 puntos desactualizados de CLAUDE.md (7, primer ítem).

Todo lo marcado P2 queda como "trabajo futuro" en la defensa, sin implementar.
