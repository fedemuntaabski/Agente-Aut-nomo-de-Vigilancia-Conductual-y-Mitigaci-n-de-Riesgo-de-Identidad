# Auditoría de código pre-50% — `agent/` + `api/app/scoring/`

Fecha: 2026-08-13. Tipo: relevamiento de solo lectura, cero cambios de código.
**No se aplicó ningún diff de los propuestos abajo** — cada uno queda para
aprobación manual del autor, uno por uno, en una sesión aparte. Rama
auditada: `mejoraDashboard` (working tree en el momento de esta auditoría).

Metodología: 3 agentes de exploración de solo lectura (uno sobre `agent/`,
uno sobre `api/app/scoring/`, uno sobre documentación de requerimientos) +
lectura directa de los archivos candidatos a diff para verificar líneas
exactas antes de proponer cualquier cambio.

---

## 0. Seguridad — urgente, aparte del resto

**`api/.env.example` (commiteado) contiene credenciales reales, no
placeholders.** Contraste línea por línea:

| Línea | Variable | Valor | Es placeholder? |
|---|---|---|---|
| 3 | `SCORING_ADMIN_KEY` | `TU_ADMIN_KEY_ACA` | Sí |
| 4 | `ADMIN_PASSWORD` | `TU_PASSWORD_ACA` | Sí |
| 5 | `OPERADOR_PASSWORD` | `TU_PASSWORD_ACA` | Sí |
| 16 | `SMTP_USER` | `<correo-autor-2>` (email real de terceros) | **No — email personal real** |
| 17 | `SMTP_PASSWORD` | `xk…wjg` (16 car. alfanuméricos, formato exacto de Gmail App Password) | **No — credencial real** |
| 18 | `SMTP_FROM` | `<correo-autor-2>` (mismo email real de terceros) | **No — mismo email real** |
| 22 | `GEMINI_API_KEY` | `AQ…fQ` (formato/longitud de key real de Google AI Studio) | **No — credencial real** |

Coincide con lo que documenta `docs/api/arquitectura_api.md:217` y con el
comentario de `notifications.py:47-50` ("Verificado contra la API real de
Gemini... con esta key") — son credenciales que efectivamente se usaron
contra servicios reales, no ejemplos inventados.

**Recomendación**: rotar el Gmail App Password y la Gemini API key ahora,
independientemente de cuándo se corrija el archivo — ambas ya están en el
historial de git, y reescribir historia de git para purgarlas es una
operación aparte, de mayor riesgo, que el autor debe decidir explícitamente
si quiere emprender.

**Diff propuesto (Categoría A — solo reemplaza el archivo `.env.example`,
no toca ningún archivo que la API lea en runtime más que como plantilla)**:

```diff
--- a/api/.env.example
+++ b/api/.env.example
@@
-SMTP_HOST=smtp.gmail.com
-SMTP_PORT=587
-SMTP_USER=[REDACTED - email real de terceros, ver docs/general/backlog_viejo_20260827.md]
-SMTP_PASSWORD=[REDACTED - App Password Gmail real, ver docs/general/backlog_viejo_20260827.md]
-SMTP_FROM=[REDACTED - email real de terceros, ver docs/general/backlog_viejo_20260827.md]
+SMTP_HOST=smtp.gmail.com
+SMTP_PORT=587
+SMTP_USER=tu_correo@<dominio>
+SMTP_PASSWORD=tu_app_password_de_16_caracteres
+SMTP_FROM=tu_correo@<dominio>
@@
-GEMINI_API_KEY=[REDACTED - key real, ver docs/general/backlog_viejo_20260827.md]
+GEMINI_API_KEY=TU_GEMINI_KEY_ACA
```

No cambia comportamiento del sistema (el proceso real lee `.env`, no
`.env.example`) — sin impacto en `run_regression_test.py` ni en scoring/
enforcement.

---

## 1. Categoría A — candidatos triviales, con diff propuesto

### 1.1 `agent/` — ninguno

Los tres agentes exploradores no encontraron imports muertos, referencias a
archivos inexistentes, ni duplicación que pudiera desacoplarse sin tocar
lógica de enforcement — toda la duplicación real en `agent/` vive en el
camino de decisión de qué proceso matar/suspender/filtrar (ver §2.1) y por
lo tanto es Categoría B.

### 1.2 `api/app/scoring/routes.py` — `except (SQLAlchemyError, RuntimeError):` repetido

Idéntico en tres lugares — `list_usuarios_historial` (línea 195),
`get_config_auditoria` (línea 320), `health` (línea 368) — mismo criterio ya
documentado en el comentario de la línea 196-200 ("único fallo esperado de
Postgres..."). Unificar en un helper no cambia qué excepciones se atrapan ni
qué valor por defecto se devuelve en cada caso.

```diff
--- a/api/app/scoring/routes.py
+++ b/api/app/scoring/routes.py
@@
 router = APIRouter()
 
+def _con_fallback_postgres(fn, *args, default, **kwargs):
+    """Unicas fallas esperadas del acceso a Postgres: la jerarquia de
+    SQLAlchemy (conexion, timeout, tabla ausente, URL invalida) y el
+    RuntimeError de get_engine() sin SUPABASE_DB_URL. Cualquier otra
+    excepcion se propaga en vez de disfrazarse de 'Postgres no disponible'."""
+    try:
+        return fn(*args, **kwargs), True
+    except (SQLAlchemyError, RuntimeError):
+        return default, False
+
@@ def list_usuarios_historial(limit: int = 500) -> UsuariosHistorialOut:
     limit = max(1, min(limit, 1000))
-    try:
-        uids = list_historial_uids(limit)
-        postgres_ok = True
-    except (SQLAlchemyError, RuntimeError):
-        # Unicas fallas esperadas del acceso a Postgres: la jerarquia de SQLAlchemy
-        # (conexion, timeout, tabla ausente, URL invalida) y el RuntimeError de
-        # `get_engine` sin SUPABASE_DB_URL. `list_historial_uids` ya logueo el
-        # stacktrace antes de re-lanzar; aca solo se degrada. Cualquier otra
-        # excepcion se propaga en vez de disfrazarse de "Postgres no disponible".
-        uids, postgres_ok = [], False
+    uids, postgres_ok = _con_fallback_postgres(list_historial_uids, limit, default=[])
     items = [UsuarioHistorialItem(uid=uid) for uid in uids]
     return UsuariosHistorialOut(items=items, total=len(items), postgres_ok=postgres_ok)
@@ def get_config_auditoria(limit: int = 50) -> AuditoriaListOut:
     limit = max(1, min(limit, 200))
-    try:
-        rows = list_audit_entries(limit)
-        postgres_ok = True
-    except (SQLAlchemyError, RuntimeError):
-        rows, postgres_ok = [], False
+    rows, postgres_ok = _con_fallback_postgres(list_audit_entries, limit, default=[])
@@ def health() -> HealthStatus:
     ...
-    try:
-        list_historial_uids(limit=1)
-        postgres_ok = True
-    except (SQLAlchemyError, RuntimeError):
-        postgres_ok = False
+    _, postgres_ok = _con_fallback_postgres(list_historial_uids, limit=1, default=None)
```

Preserva exactamente el comportamiento actual (mismo default `[]`/`None` por
sitio, mismo criterio de excepciones). Sin impacto en scoring/enforcement —
solo reorganiza manejo de errores de lectura de Postgres.

### 1.3 `api/app/scoring/routes.py` — conversión `.isoformat()` duplicada

`get_historial_usuario` (línea 178) y `get_config_auditoria` (línea 328)
repiten el mismo `hasattr(..., "isoformat")` guard.

```diff
--- a/api/app/scoring/routes.py
+++ b/api/app/scoring/routes.py
@@
 router = APIRouter()
 
+def _fecha_str(valor) -> str:
+    return valor.isoformat() if hasattr(valor, "isoformat") else valor
+
@@ def get_historial_usuario(...):
     items = [
         HistorialScoreItem(
-            fecha=row["fecha"].isoformat() if hasattr(row["fecha"], "isoformat") else row["fecha"],
+            fecha=_fecha_str(row["fecha"]),
             risk_score_hibrido=row["risk_score_hibrido"],
@@ def get_config_auditoria(limit: int = 50) -> AuditoriaListOut:
             ...
-            timestamp=row["created_at"].isoformat() if hasattr(row["created_at"], "isoformat") else row["created_at"],
+            timestamp=_fecha_str(row["created_at"]),
```

Ambos helpers (1.2 y 1.3) pueden ir juntos en el mismo diff si el autor los
aprueba a la vez — son independientes entre sí.

### 1.4 `api/app/scoring/config_store.py` — `get_acciones`/`get_notif_niveles` con la misma forma

De los 6 pares get/set del módulo, solo estos dos comparten forma
*idéntica* (dict validado contra las 4 claves de `NIVEL_ORDEN`, sin
transformación de tipo, con fallback a una constante de módulo vía
`dict(DEFAULT)`). Los otros cuatro (`umbrales`, `periodo_reentrenamiento`,
`emails_admin`, `eventos_recientes_limite`) tienen formas genuinamente
distintas — `umbrales` cae a `artifacts.config` en vez de una constante y
convierte tipos; los otros tres envuelven el valor en un dict de una sola
clave (`{"periodo_dias": ...}`, `{"emails_admin": ...}`, `{"limite": ...}`).
Forzarlos al mismo helper agregaría una capa de indirección sin quitar
duplicación real — se dejan como están, no se proponen para A ni se listan
en el backlog de B (no es un hallazgo, es una duplicación que no conviene
resolver).

```diff
--- a/api/app/scoring/config_store.py
+++ b/api/app/scoring/config_store.py
@@
 ACCIONES_REDIS_KEY = "scoring:config:acciones"
@@
-def get_acciones() -> dict[str, str]:
-    raw = get_redis_client().get(ACCIONES_REDIS_KEY)
-    return json.loads(raw) if raw else dict(ACCIONES_DEFAULT)
+def _get_dict_config(key: str, default: dict) -> dict:
+    raw = get_redis_client().get(key)
+    return json.loads(raw) if raw else dict(default)
+
+
+def get_acciones() -> dict[str, str]:
+    return _get_dict_config(ACCIONES_REDIS_KEY, ACCIONES_DEFAULT)
@@
 NOTIF_NIVELES_REDIS_KEY = "scoring:config:notif_niveles"
 NOTIF_NIVELES_DEFAULT = {"bajo": False, "medio": True, "alto": False, "critico": False}
 
 
 def get_notif_niveles() -> dict[str, bool]:
-    raw = get_redis_client().get(NOTIF_NIVELES_REDIS_KEY)
-    return json.loads(raw) if raw else dict(NOTIF_NIVELES_DEFAULT)
+    return _get_dict_config(NOTIF_NIVELES_REDIS_KEY, NOTIF_NIVELES_DEFAULT)
```

`set_acciones`/`set_notif_niveles` también podrían unificarse en un
`_set_dict_config(key, value, validator)`, pero es opcional — dejar solo el
`get` ya reduce la duplicación real sin tocar la parte de validación
(distinta por diseño entre ambas: `_validate_acciones` chequea pertenencia
al catálogo, `_validate_notif_niveles` chequea tipo `bool`).

### 1.5 `docs/api/arquitectura_api.md` — texto desactualizado sobre `notif_cooldown`

Es corrección de **documentación**, no de código — no afecta
comportamiento del sistema, se incluye en Categoría A por eso.

**Punto 1** — §3.4 (reset), líneas ~298-308, sigue afirmando que ni
`POST .../reset` ni `DELETE /usuarios/{uid}` limpian `scoring:{uid}:notif_cooldown`.
Eso fue cierto cuando se escribió (`sesiones_11.md`, 2026-08-08) pero ya no:
`routes.py:135` (`reset_usuario`) y `routes.py:154` (`delete_usuario`) ambos
llaman `delete_notif_cooldown(uid)` hoy — confirmado leyendo el archivo
actual. Siguiendo el propio estilo del documento (agrega correcciones en vez
de reescribir el texto original), proponer agregar después de la línea que
dice *"...no hay atajo por API para forzar un segundo email en un reensayo
inmediato."*:

```diff
+**Corrección (auditoría pre-50%, 2026-08-13):** lo de arriba ya no es así.
+`routes.py:132-136` (`reset_usuario`) y `routes.py:139-158` (`delete_usuario`)
+llaman ambos a `delete_notif_cooldown(uid)` — confirmado contra el código
+actual. El fix llegó en un commit posterior a esta sección y a la corrección
+de `sesiones_11.md`, sin que se actualizara este documento en su momento.
+Hoy un reset o un delete sí liberan el cooldown de `notificar_admin`.
```

**Punto 2** — §3.1 paso 17 (línea 204) y la nota de línea 227-228 describen
el disparo de `notificar_admin_si_corresponde` como condicionado a
`response["accion_id"] == "notificar_admin"`. Ese ya no es el mecanismo:
`hybrid_service.py` (confirmado por el agente de auditoría, entorno de
`process_event`) llama al gate con
`get_notif_niveles().get(response.get("nivel_sugerido"), False)` —
independiente de `accion_id`, por nivel. Coincide con lo que el propio
documento describe correctamente en otra sección (`NotificacionesConfig`,
§3.6) — es una inconsistencia interna del documento, no solo con el código.
Proponer agregar, después de la línea 204-206:

```diff
+**Corrección (auditoría pre-50%, 2026-08-13):** la condición de disparo de
+arriba (`accion_id == "notificar_admin"`) describe un mecanismo anterior.
+El gate real hoy es `get_notif_niveles().get(nivel_sugerido, False)` —
+independiente de `accion_id`, configurable por nivel vía
+`PUT /config/notificaciones` (ver `NotificacionesConfig` en §3.6, que sí
+describe el mecanismo correcto — esta sección quedó desactualizada).
```

Nota: los números de línea de este punto (204, 227-228, 298-308) fueron
confirmados por el agente explorador contra el archivo en el momento de la
auditoría; si el documento se editó después, releer antes de aplicar el
diff literal — el contenido a corregir es lo que importa, no el número
exacto de línea.

---

## 2. Categoría B — solo documentado, sin diff, va al backlog

Ver `docs/general/analisis_sistema_completo_post50.md`, sección **"Hallazgos
de auditoría de código pre-50%"** para el detalle completo con estimación de
esfuerzo. Resumen de qué entra en esa categoría y por qué:

### 2.1 `agent/`

- Filtro "proceso propio + mismo usuario + marcador en cmdline" triplicado
  entre `collectors.py` (`NetworkCollector._matched_pids`) y `enforcement.py`
  (`_terminate_marked_processes`, `_suspend_marked_processes`) — toca
  directamente qué proceso se mata/suspende, Categoría B por definición.
- `NETWORK_SCOPE_MARKED`/`NETWORK_SCOPE_ALL` duplicadas en `collectors.py` y
  `config.py` — mismos valores hoy, pero sincronización manual entre dos
  archivos que deciden alcance de captura de red.
- **Resuelto el 2026-08-24**: `revert()` devuelve `RevertOutcome(actions, ok)` y `agent/main.py` hace `return 0 if ok else 1` (tests en `agent/tests/test_enforcement_revert.py`). Texto original:
  Bug confirmado: `agent/main.py --revert` siempre devuelve exit code 0
  aunque `icacls /remove:d` falle internamente (`enforcement.py:165-186`
  traga el fallo devolviendo `[]`, `main.py:243-253` nunca inspecciona el
  resultado). Relacionado con RNF-06 — ver `verificacion_requerimientos_50.md`.
- Asimetría de manejo de errores: `NetworkCollector.poll()` envuelve su
  `_snapshot()`/`_matched_pids()` en try/except; `ProcessCollector.poll()` y
  `AppAccessCollector.poll()` no.
- `main.py:run()` no protege `enforcer.apply(...)` (línea 181) con ningún
  try/except — fallas de red degradan con gracia, fallas de enforcement no
  anticipadas tumban el proceso completo del agente.
- `Enforcer._deny_vigente` (`enforcement.py:187-207`) muta `self._path_denied`
  pese a que su nombre sugiere una consulta pura.
- `watch_dirs` no tiene el mismo guardrail de `DEMO_ROOT` que `protected_path`
  en `AgentConfig.validate()` — con `AGENT_AUTO_CREATE_DEMO_DIR=1` el agente
  puede crear carpetas fuera de `DEMO_ROOT` vía `--watch-dir`.

### 2.2 `api/app/scoring/`

- `POST /eventos` (`routes.py:79-83`, el endpoint más crítico del PDP) no
  tiene ningún try/except propio — un evento mal formado que dispare una
  excepción no anticipada en `process_event` cae como 500 crudo.
- `DELETE /usuarios/{uid}` no captura el re-lanzamiento que
  `history_store.delete_historial` está documentado explícitamente para
  producir — el "necesita saber si falló" documentado en el código nunca se
  traduce en una respuesta HTTP controlada.
- Asimetría `history_store.get_historial` (traga cualquier excepción,
  devuelve `[]`) vs. `list_historial_uids`/`delete_historial` (re-lanzan) —
  y `HistorialScoresOut` no tiene campo `postgres_ok` a diferencia de
  `UsuariosHistorialOut`/`AuditoriaListOut`, que sí lo tienen.
- Nombre engañoso: `accion_id="notificar_admin"` sigue en el catálogo
  configurable, pero ya no dispara nada por sí solo — el gate real es
  `notif_niveles` por `nivel_sugerido` (ver §1.5 arriba). Un admin puede
  configurar `nivel→accion_id="notificar_admin"` esperando que dispare un
  mail y no pasa nada si `notif_niveles[nivel]` es `False`.
- `SERVICE_ACCOUNT_VOLUME_THRESHOLD = 500_000` duplicado literal en
  `hybrid_service.py:29` y `coverage.py:19` — toca el umbral de
  reclasificación a `sin_score`, con efecto indirecto sobre `cobertura` y
  por lo tanto sobre cuánta confianza se deposita en el score. Categoría B
  por tocar clasificación de negocio, no solo estructura.
- Lista de niveles hardcodeada en `schemas.py` (`UmbralesConfig.as_dict`,
  `AccionesConfig.as_dict`, default de `NotificacionesConfig.notif_niveles`)
  en vez de reusar `config_store.NIVEL_ORDEN` — unificar requeriría que
  `schemas.py` importe `config_store.py` (o viceversa); no se confirmó
  ausencia de ciclo de import en el grafo relevado, así que ante la duda
  queda en B en vez de proponerse como diff.
- TensorFlow sin pin de versión en `api/requirements.txt` (línea 17:
  `tensorflow` a secas), mientras `ml_core/requirements.txt` sí fija
  versiones exactas. Dentro del propio `api/requirements.txt` conviven pines
  estrictos (`fastapi==0.104.1`, `scikit-learn==1.4.2`) con dependencias sin
  versión (`sqlalchemy`, `cryptography`, `python-jose`, `joblib`,
  `tensorflow`, `pandas`, `numpy`, `scipy`, `requests`).
- Lógica nueva de `hybrid_service.py` (commit `f2abe5a`, 2026-08-11, rama
  `coldstart-mejoras-pre18` no mergeada a `mejoraDashboard` en el momento de
  escribir esto salvo que ya se haya mergeado — confirmar estado de rama
  actual antes de decidir): para `uid` con `state.total_events < 20` y
  evento fuera de `EVENTOS_RECURSO_SENSIBLE`, fuerza `accion_id="alertar"`
  en vez del mapeo `get_acciones()[nivel_sugerido]`. **No es código sin
  documentar** — está justificado y validado en detalle en
  `docs/general/accion1_modo_usuario_nuevo.md` y
  `docs/general/accion1_excepcion_recurso_y_ruido_fondo.md` (ambos
  2026-08-11, con regression test corrido antes/después, sin nuevos
  MISMATCH), pero **no está reflejado en ningún documento formal de
  requerimientos** (`requerimientos_funcionales_50porciento.md`,
  `checklist_cumplimiento_50.md`, `estado_casos_de_uso.md`) — tiene
  solapamiento conceptual con RF-24/25 de CU-04 (período de aprendizaje),
  implementado dentro de CU-01. Ver detalle en
  `verificacion_requerimientos_50.md`.

---

## 3. Objetivo 2 — archivos sin uso (resultado negativo, documentado)

Ambos agentes reconstruyeron el grafo de imports completo, dentro y fuera
del alcance (`scripts/`, `legacy/`, `frontend/`, docs) para cada archivo
`.py` de `agent/` y `api/app/scoring/`.

**Ningún archivo está sin uso** en ninguno de los dos paquetes — los 5
módulos de `agent/` (`api_client.py`, `collectors.py`, `config.py`,
`enforcement.py`, `main.py`) se importan desde `agent/main.py` y/o desde
`scripts/simulator.py`, `scripts/simulate_day_pass.py`, `scripts/demo_exfil.py`,
`scripts/ensayo_demo_pep.py`; los 14 módulos de `api/app/scoring/` son todos
alcanzables desde `main.py` (entrypoint real), que a su vez lo importan
`scripts/run_regression_test.py` y `scripts/ensayo_demo_pep.py`, además de
ser el target de `uvicorn` documentado.

Corroborado de forma independiente por `docs/general/auditoria_repo_pre18.md`
(2026-08-11, inventario read-only de todo el repo, no solo de este alcance):
esa auditoría tampoco lista ningún archivo de `agent/` ni de
`api/app/scoring/` como candidato a borrar — sus candidatos confirmados
(`legacy/`, `api/app/security/*`, `api/security/crypto.py`,
`scripts/DuckClue1.py`, `package-lock.json` de raíz) están todos fuera del
alcance de esta auditoría (agent/api), y quedan documentados ahí, no acá,
para no duplicar el hallazgo.

---

## 4. Confirmación de hallazgos conocidos

| # | Hallazgo | Estado | Evidencia |
|---|---|---|---|
| 1 | Python 3.11 (Docker) vs. 3.12.3 (`.venv` local) | **No confirmable con la evidencia actual** | `docker_config/Dockerfile.api:1` fija `python:3.11-slim`. El `.venv` de este entorno resuelve a 3.11.9 (`pyvenv.cfg`), no 3.12.3. Ningún archivo de `agent/`/`api/` declara versión de Python. La brecha real y verificable hoy es "Docker fija 3.11, nada más en el repo fija ninguna versión" — no un conflicto 3.11/3.12 documentable desde el repo. Si el 3.12.3 existe en otra máquina del autor, es evidencia externa al repositorio. |
| 2 | TensorFlow pineado en `ml_core/requirements.txt` pero no en `api/requirements.txt` | **Confirmado** | `ml_core/requirements.txt` fija todo (`scikit-learn==1.3.2`, etc.); `api/requirements.txt:17` tiene `tensorflow` sin versión, junto a otras 8 dependencias también sin pin. |
| 3 | `api/.env.example` con credenciales reales | **Confirmado, urgente** | Ver §0. |
| 4 | `legacy/app/services/redis_service.py` con 4 key patterns bajo `"user:"` sin uso real | **Confirmado, ya documentado previamente** | Los 4 métodos estáticos (`_user_metadata_key`, `_user_risk_score_key`, `_user_session_count_key`, `_user_unique_ips_key`) existen y son código funcional dentro de `legacy/`, pero `legacy/` en su conjunto está confirmado sin ningún import externo (`docs/general/auditoria_repo_pre18.md`, hallazgo #1: cero resultados de `import legacy` fuera de `legacy/`). Fuera del alcance de esta auditoría (no es `agent/` ni `api/app/scoring/`) — se documenta solo para cerrar el cross-check pedido. |
| 5 | Bug `agent/main.py --revert` exit code 0 con fallo interno de `icacls /remove:d` | **Confirmado; resuelto el 2026-08-24** (exit code 1 si `icacls` falla, `agent/tests/test_enforcement_revert.py`) | Ver §2.1. También corroborado en `checklist_cumplimiento_50.md` (ambas versiones, 09/08 y 12/08) como motivo de que RNF-06 bajó de Implementado a Parcial. |
| 6 | `docs/api/arquitectura_api.md` con frase desactualizada sobre `notif_cooldown` | **Confirmado, dos puntos distintos** | Ver §1.5. |
| 7 | Referencia viva a `LANL_DATA_PATH` como mecanismo de testing | **Refutado dentro del alcance auditado** | Cero ocurrencias en `agent/`. Única referencia en código vivo (no doc) es `legacy/app/config.py:65`, fuera del alcance de esta auditoría y ya confirmado código muerto. El inyector real es efectivamente `scripts/simulator.py` (importa `agent.api_client.ScoringClient`) y `scripts/demo_exfil.py` (importa `agent.config`). |
| 8 (no pedido, hallado de paso) | `accion_id="alto"` con override runtime en Redis | **No verificable desde código — dato de runtime** | El default hardcodeado en `config_store.py:86` es `alto→terminar_procesos`. La documentación más reciente (`arquitectura_api.md:286-294`) describe un override de demo activo en **`medio`**, no en `alto` (`medio→notificar_admin` en esa fecha). Si hoy hay un override distinto sobre `alto`, es posterior a esa documentación y solo se puede confirmar contra `GET /config/acciones` en el Redis real, no desde el código. |

---

## 5. Resumen — una línea por hallazgo

| ID | Archivo | Categoría | Resumen |
|---|---|---|---|
| S-1 | `api/.env.example` | **Urgente/seguridad** | Credenciales reales de Gmail App Password y Gemini API key commiteadas sin anonimizar. |
| A-1 | `api/app/scoring/routes.py` | A | `except (SQLAlchemyError, RuntimeError)` repetido 3 veces → helper `_con_fallback_postgres`. |
| A-2 | `api/app/scoring/routes.py` | A | Conversión `.isoformat()` repetida 2 veces → helper `_fecha_str`. |
| A-3 | `api/app/scoring/config_store.py` | A | `get_acciones`/`get_notif_niveles` con forma idéntica → helper `_get_dict_config`. |
| A-4 | `docs/api/arquitectura_api.md` | A (doc) | Texto desactualizado sobre cuándo se limpia `notif_cooldown` y qué dispara `notificar_admin`. |
| B-1 | `agent/collectors.py` + `enforcement.py` | B | Filtro de marcador de proceso triplicado — toca qué proceso se mata/suspende. |
| B-2 | `agent/collectors.py` + `config.py` | B | `NETWORK_SCOPE_*` duplicadas en dos archivos. |
| B-3 | `agent/main.py` + `enforcement.py` | B | ~~Bug confirmado: `--revert` devuelve exit code 0 con fallo interno de `icacls`.~~ Resuelto el 2026-08-24. |
| B-4 | `agent/collectors.py` | B | Colectores con protección de errores inconsistente (`NetworkCollector` sí, `ProcessCollector`/`AppAccessCollector` no). |
| B-5 | `agent/main.py` | B | `enforcer.apply()` sin try/except — fallas de enforcement no anticipadas tumban el agente. |
| B-6 | `agent/enforcement.py` | B | `_deny_vigente` muta estado pese a nombre de consulta pura. |
| B-7 | `agent/config.py` | B | `watch_dirs` sin el guardrail de `DEMO_ROOT` que sí tiene `protected_path`. |
| B-8 | `api/app/scoring/routes.py` | B | `POST /eventos` sin try/except propio. |
| B-9 | `api/app/scoring/routes.py` + `history_store.py` | B | `DELETE /usuarios/{uid}` no captura el re-lanzamiento documentado de `delete_historial`. |
| B-10 | `api/app/scoring/history_store.py` | B | Asimetría `get_historial` (traga) vs. resto (re-lanza); falta `postgres_ok` en `HistorialScoresOut`. |
| B-11 | `api/app/scoring/config_store.py` | B | `accion_id="notificar_admin"` ya no dispara nada por sí solo — nombre engañoso en el catálogo. |
| B-12 | `hybrid_service.py` + `coverage.py` | B | `SERVICE_ACCOUNT_VOLUME_THRESHOLD` duplicado — afecta clasificación de `cobertura`. |
| B-13 | `schemas.py` + `config_store.py` | B | Lista de 4 niveles hardcodeada en 3 lugares de `schemas.py`, riesgo de ciclo de import sin confirmar. |
| B-14 | `api/requirements.txt` | B | TensorFlow y 8 dependencias más sin pin de versión. |
| B-15 | `api/app/scoring/hybrid_service.py` | B | Lógica de "modo usuario nuevo" (commit `f2abe5a`) sin reflejo en documentos formales de requerimientos — ya documentada en sesiones, no en RF/checklist. |
| — | `agent/`, `api/app/scoring/` | — | Objetivo 2: ningún archivo sin uso en ninguno de los dos paquetes (resultado negativo, verificado). |
