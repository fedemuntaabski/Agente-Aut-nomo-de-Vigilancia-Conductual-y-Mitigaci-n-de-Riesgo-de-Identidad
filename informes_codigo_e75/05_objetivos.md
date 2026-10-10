# E75 / 05: cumplimiento de los objetivos específicos ("Producto entregado")

Diagnóstico de solo lectura del 2026-10-09, en la rama `revision-codigo-e75` (HEAD `cfa154b`).

Reglas que se respetaron:
- El único archivo creado es este.
- No hubo commits ni push, y nada se ejecutó con efecto real.
- No se copiaron secretos.

**Fuentes.** Los informes C0–C4 (`00_inventario.md` a `04_modelo.md`) y el código. No se repitieron mediciones: las cifras de CPU, memoria y latencia salen de mediciones ya registradas en el repo, que se citan en cada caso. El texto de la tesis **no** se usó como evidencia.

**Criterio de estado.**
- **Cumplido:** todas las partes del enunciado tienen evidencia en código, tests o mediciones.
- **Parcial:** el núcleo existe, pero falta al menos una parte del enunciado.
- **No cumplido:** falta la parte central o la cifra comprometida no se alcanza.

**Esfuerzo:**
- S: menos de ½ día.
- M: 1 a 2 días.
- L: más de 2 días.

---

## 1. Tabla de objetivos

| # | Objetivo (resumido) | Estado | Evidencia (archivo:línea / test) | Qué falta | Implementar (esfuerzo) | Reformular (texto propuesto) | Recomendación para el 20/10 |
|---|---|---|---|---|---|---|---|
| 1 | Agente Windows: solo metadatos, canal cifrado y autenticado, ≤5 % CPU y ≤150 MB RSS | **Parcial** | **Metadatos:** `agent/collectors.py` (EventFactory `:494`; sin contenido, sin capturas, sin teclado). Viajan nombres de archivo y de proceso, IP y puerto remotos (`docs/verificacion/00_resumen.md` RF-01).<br>**TLS:** Let's Encrypt con Caddy en AWS. Hay redirección 308 y la API escucha en `127.0.0.1` (C2 §1). El agente verifica el certificado: `requests` con `verify=True` por defecto (`agent/api_client.py:65,89`).<br>**Auth:** key por agente, guardada como hash en Redis (`api/app/scoring/auth.py:106-132`, `scripts/manage_agent_key.py`). Tests: `test_require_agent_key.py` (8) y `test_auth_agente.py` (9).<br>**Consumo:** CPU media 0,09 % (máx. 0,16 %), RSS máx. 33,25 MB, en 30 min y 360 muestras (`scripts/analysis/bench_rnf02_agente.py`, `scripts/analysis/rnf02_agente.csv`, `docs/e75/x3_rnf02.md`). | • El agente acepta `http://` hacia cualquier host. La key y el evento viajan en claro antes del 308 (C2 §1).<br>• Si falta `SCORING_AGENT_KEY`, el agente usa `SCORING_ADMIN_KEY` (`agent/config.py:187-188`).<br>• La key no está ligada a `agent_id` ni a `uid`: cualquier key envía eventos a nombre de cualquier usuario (C2 §2).<br>• El consumo se midió solo con carga baja: sin ráfagas, sin enforcement real, en un único equipo de 16 núcleos lógicos. | • Rechazar `http://` fuera de loopback (S).<br>• Quitar el fallback a la admin key (S).<br>• Validar key ↔ `agent_id`/`uid` en `/eventos` y `/confirmar-accion` (S-M).<br>• Repetir `bench_rnf02_agente.py` durante `demo_exfil.py` (S).<br>**Total: M.** | "…los envíe a una API central por un canal cifrado con TLS, autenticándose con una credencial individual y revocable por agente, y consuma como máximo el 5 % de la CPU y 150 MB de memoria residente en operación normal." | **(i) Implementar.** Coincide con el paquete B de C2, de bajo riesgo para la demo. La medición en ráfaga es barata y cierra la objeción de "carga baja". |
| 2 | Modelo híbrido IF + LSTM AE sobre un dataset público, evaluado contra las metas de 10.5.1 | **Parcial** | **Pipeline:** `scripts/Fase1_analisis.ipynb` a `Fase6_score_hibrido.ipynb`, sobre CLUE-LDS (público, CC BY 4.0). Artefactos con MD5 verificados (C4, tabla inicial).<br>**Evaluación:**<br>• `scripts/analysis/metricas_sin_etiquetas.py`: ISO 0,81 %, LSTM 4,18 %, Jaccard 0,111.<br>• `scripts/analysis/validacion_escenarios.py` y `curva_umbral.py`: replay de 15 uids con E1–E4.<br>• `scripts/benchmark/{generar_escenarios,puntuar,metricas}.py`: HOLDOUT.<br>Cifras vigentes en C4 §2–§5 y `informes_codigo_e75/modelo/`. | • **La evaluación se hizo, pero no muestra separación:**<br>&nbsp;&nbsp;– con t=70, la detección atribuible es de 0–13,3 % por escenario, contra 14,2 % de días normales que superan el umbral;<br>&nbsp;&nbsp;– en la zona de 55 a 65, la detección máxima (33,3 %) convive con 26–71 % de falsas alertas;<br>&nbsp;&nbsp;– "en ningún umbral la detección supera con claridad a la tasa base" (C4 §4).<br>• HOLDOUT (ROC-AUC 0,80; FPR ≥ alto 4,3 %) no se puede reverificar en esta PC (C4 §5).<br>• Las metas numéricas de 10.5.1 no están en el repo: hay que compararlas a mano.<br>• "92 eventos reales del agente" es incorrecto (C4 §5 aviso 1). | Mejorar la detección exige reentrenar o cambiar features (L). No es realista para el 20/10 y además toca el contrato del evento y los artefactos. | "Entrenar un modelo híbrido de detección de anomalías (Isolation Forest y LSTM Autoencoder) sobre un conjunto de datos público de comportamiento de usuarios, y evaluarlo con escenarios de ataque inyectados y un conjunto reservado (HOLDOUT), informando la tasa de detección y la de alertas sobre actividad normal frente a las metas definidas en la sección 10.5.1." | **(ii) Reformular.** Hay que reportar con honestidad si se alcanzan las metas (C4 da todas las cifras) y corregir el texto de los "92 eventos". El objetivo conserva su contenido: entrenar, evaluar y contrastar. |
| 3 | Score 0–100 por evento, continuidad entre sesiones, decay, p95 ≤ 500 ms | **Cumplido** (con salvedad) | **Score:** `api/app/scoring/hybrid_service.py` (`process_event`, `_mutate`). Umbrales `[0,100.0001)` (RF-05, tests en `test_scoring_reglas.py`).<br>**Continuidad:** estado por uid en Redis (`api/app/scoring/redis_state.py`, `UserScoringState`). No depende de la sesión del agente.<br>**Decay:** `vida_media_dias` (`models/score_hibrido/config_score_hibrido.json`), aplicado al cerrar el día. Test: `test_hybrid_service_backdated.py`.<br>**Latencia:** `scripts/analysis/bench_rnf01_latencia.py` → `bench_rnf01_resultado.json`. Con n=1000 y 50 de calentamiento: **p95 14,9 ms**, p99 148,9 ms, máx. 880 ms, 0 errores (`benchmark_rnf_pfi75.md`). | • Se midió con **Redis falso** (en memoria), no con Upstash: no incluye la latencia de red de WATCH/MULTI/EXEC.<br>• La notificación con Gemini y SMTP es **síncrona** dentro de `POST /eventos` y puede sumar unos 6 s en los eventos que notifican (C3 §8).<br>• Un IAM con miss de caché suma ~1 s (hoy `IAM_PROVIDER=none` por defecto).<br>• El decay se aplica al cierre del día: dentro del día el score es provisional. | Una corrida con `bench_rnf01_latencia.py --redis-real` (S). **Requiere tu autorización**, porque escribe en Upstash real. Opcional: sacar la notificación del request (M, patrón nuevo en el repo). | "…con una latencia de evaluación de percentil 95 menor o igual a 500 ms, medida en el servidor de la API sin incluir el envío de notificaciones por correo." | **Mantener el objetivo.** Hacer la corrida con Redis real si la autorizás; si no, agregar la aclaración de medición. |
| 4 | Respuesta graduada (de alerta a terminar procesos y denegar carpetas), reversible cuando el SO lo permita | **Parcial** | **Acciones:** 6 valores de `accion_id` (`agent/enforcement.py:70-75`, despacho en `:151-165`): `alertar`, `suspender_proceso` (reversible), `terminar_procesos`, `denegar_carpeta` y `terminar_y_denegar`. El mapeo por nivel es configurable (`PUT /config/acciones`).<br>**Denegar:** `icacls /deny` con backup previo `/save` (`enforcement.py:412-449`).<br>**Revertir:** `--revert` (`agent/main.py:319-344`).<br>**Bug de exit 0: corregido.** `RevertOutcome` (`enforcement.py:88-94`) y `return 0 if ok else 1` (`main.py:333,344`). Tests: `test_enforcement_revert.py:32` (falla icacls → `ok=False`) y `:131-155` (exit 1 si falla revert o resume). Los 10 tests pasan (C0). | • **La reversión borra denegaciones que el agente no creó.** `revert()` ejecuta `icacls <ruta> /remove:d <usuario> /T /C` (`enforcement.py:202`), que quita todas las ACE de denegación de ese usuario en todo el árbol, incluidas las que existían antes.<br>• El docstring (`enforcement.py:38-39`) afirma lo contrario ("quita exactamente la entrada… agregada").<br>• El backup `acl_backup.txt` existe, pero solo se usa como fallback manual y se borra tras revertir (`:451-468`).<br>• Con `/C`, icacls sigue ante errores por archivo: no se verificó si devuelve un código distinto de 0 ante un éxito parcial.<br>• `icacls` real solo se probó a mano.<br>• Mapeo por defecto: `bajo`, `medio` y `alto` → `alertar`; `critico` → `terminar_y_denegar`. La graduación existe por configuración, no en el default. | `revert()`: restaurar desde el backup con `icacls <padre> /restore acl_backup.txt` y usar `/remove:d` solo si no hay backup. Corregir el docstring. Test con `subprocess.run` falso (el patrón ya está en `test_enforcement_revert.py`). **S-M.** | "…reversible cuando el sistema operativo lo permita (la suspensión se reanuda y el acceso a la carpeta se restaura; la terminación de procesos no es reversible)." Con eso se declara, además, la limitación de `/remove:d`. | **(i) Implementar.** Es un cambio acotado al agente, testeable sin Windows real y que cierra un defecto que un evaluador puede reproducir. Si no llega, alcanza con (ii) más la corrección del docstring. |
| 5 | Panel con riesgo por usuario y su explicación; modificar umbrales, acciones y notificaciones sin reiniciar | **Cumplido** | **A1 (explicación por evento): cerrado.** Campo `explicacion` en `EventoRecienteItem` (`api/app/scoring/schemas.py:179`), guardado en `hybrid_service.py:416` y mostrado en `frontend/src/pages/UserDetailPage.tsx:166-167`. Test: `api/tests/test_eventos_recientes_explicacion.py` (2).<br>**A2 (resultado del enforcement visible): cerrado.** `last_confirmacion_*` en `GET /usuarios/{uid}/score` (`routes.py:252-256`, recortado a `DETALLE_CONFIRMACION_MAX`) y en `frontend/src/components/UserScoreCard.tsx:25-28`. Test: `test_score_confirmacion.py` (2).<br>**Explicación del score actual:** `UserScoreCard.tsx:78-83`.<br>**Config en caliente:** `frontend/src/api/{umbrales,acciones,notificaciones,aprendizaje,reentrenamiento}.ts` → `PUT /config/*`. Se lee de Redis en cada evento (RNF-07; test "política nueva aplicada al evento siguiente" en `test_config_auth_y_validacion.py`). | • La explicación cubre solo IsolationForest (RNF-11; C4 §3).<br>• Desde la UI no se agregan ni quitan niveles; solo por API (RF-13, alcance A).<br>• La confirmación guarda solo la última (se pisa).<br>• Sin tests de frontend.<br>• Operativo: si las passwords siguen en el placeholder en SSM, **en la EC2 no se puede hacer login** (C2 §2). | Nada de código. Cargar las passwords en SSM (sin código). | No hace falta. | **Mantener.** Declarar en la tesis que la explicación es de IsolationForest. |
| 6 | Reentrenamiento periódico aislado de producción y período de aprendizaje para usuarios nuevos | **Parcial** | **Planificador real (no solo manual):** `loop_reentrenamiento_periodico` arrancado como `asyncio.Task` en el lifespan (`api/app/scoring/main.py:98-102`). `debe_reentrenar` y la ventana horaria en `reentrenamiento_scheduler.py:144-190`, el pipeline como subprocesos de SO (`:192-242`), `_tick` y el loop en `:244-282`. Respaldo y restauración de artefactos: `test_reentrenamiento_backup.py` (6). Corrida automática real de punta a punta, `historial_reentrenamientos.id=15` (glosario).<br>**Aprendizaje:** `en_aprendizaje` y umbral configurable (`config_store.get_umbral_aprendizaje`). Tests: `test_cu04_aprendizaje.py` (5) y `test_config_aprendizaje_put.py` (7). | • **RF-21 (promoción) nunca se ejercitó con éxito.** La única corrida automática real dio `promovio=False` (`docs/general/rf20_rf21_corrida_automatica_real_20260825.md:49`).<br>• **Esta rama tiene el gate viejo** (`metricas_service.py:63,93`, `bootstrap_metricas_vigentes`), mientras que el glosario describe el gate nuevo del 2026-10-08, que no está commiteado acá (C0, observación lateral).<br>• "Aislado" quiere decir proceso de SO separado, pero en el mismo host y escribiendo los mismos artefactos en disco (mitigado con backup).<br>• En la EC2, `SCORING_DISABLE_SCHEDULER=1`: el reentrenamiento no corre en la nube.<br>• `debe_reentrenar` y `_dentro_de_ventana` no tienen test. | • Test unitario de `debe_reentrenar` (función pura) (S).<br>• Mergear el gate nuevo a esta rama (S-M, revisar conflictos con los tests de `conftest.py:100` y `test_deploy_flags.py:57`).<br>• Ejercitar una promoción real (L; sobrescribe `scripts/models/*` y requiere confirmación tuya, según CLAUDE.md). | "Mantener la vigencia del modelo mediante un reentrenamiento periódico que se ejecuta en procesos separados del servicio de producción y promueve el modelo nuevo solo si mejora las métricas de comparación, y tratar a los usuarios nuevos con un período de aprendizaje." | **(ii) Reformular + test S.** El planificador real existe y se demostró. Declarar que la promoción con un modelo genuinamente nuevo no se ejercitó, y resolver qué gate es el entregado. |
| 7 | Proteger credenciales y canal: cifrado en tránsito y **autenticación mutua** agente↔API | **Parcial** (cerca de No cumplido) | **Cifrado:** TLS con certificado de Let's Encrypt (`CN=3-147-149-208.sslip.io`, verificado), 308 de http a https, sin puerto 8001 público, `/docs` en 404 (C2 §1).<br>**Credenciales de producción:** SSM SecureString con lectura por rol de instancia e IMDSv2 (C2 §4).<br>**Agent keys:** solo hash en Redis, con revocación por `enabled=false`. | • **Sin mTLS:** el agente se autentica con un secreto compartido, no con un certificado.<br>• **La admin key llega al navegador:** `POST /auth/login` la devuelve y queda en `sessionStorage` (`auth.py:188`, `dashboardAuth.ts:18-19`). No vence ni se revoca por sesión (C2 §3).<br>• **App Password de Gmail viva** en HEAD de un repo público (`docs/general/backlog_viejo_20260827.md:28,60`; C2 §4 #1).<br>• Sin HSTS ni CSP.<br>• El agente acepta http (ver objetivo 1).<br>• Sin firma de respuestas: C2 la justifica como innecesaria con TLS verificado. | • **B de C2 (M):** https obligatorio, sin fallback admin, token de sesión opaco en Redis, validación key ↔ `agent_id`/`uid`.<br>• **C de C2 (L):** mTLS en Caddy por subdominio `agente.<host>`, CA propia y fingerprint atado a la key. Riesgo medio-alto para la demo. | "Proteger las credenciales del sistema y el canal entre sus componentes mediante cifrado en tránsito (TLS), autenticación del servidor por certificado y autenticación de cada agente con una credencial individual, revocable y ligada a su identidad; la autenticación mutua por certificado de cliente queda diseñada como extensión." | **B + (ii).** Hacer C solo si B queda estable en la EC2 antes del ~15/10 (C2 recomendación). La rotación de la App Password es urgente e independiente. |
| 8 | Analizar el tratamiento de datos personales (Ley 25.326 y normativa laboral) e identificar controles | **Parcial** (el análisis no es verificable en código) | El repo no tiene el análisis: el grep de "25.326" no da ningún documento de análisis. Controles existentes en código:<br>• **Minimización:** solo metadatos, sin contenido, capturas ni teclado (RF-01).<br>• **Alcance:** enforcement limitado a `DEMO_ROOT` (`agent/config.py:222`, `validate_scope`).<br>• **Acceso:** auth por niveles.<br>• **Integridad:** hash chain en `eventos_crudos` (migración 007).<br>• **Proporcionalidad:** período de aprendizaje y acción atenuada. | Controles que el análisis probablemente pida y **no** están:<br>• anonimización o seudonimización: los módulos se eliminaron y `uid` = host-usuario se guarda crudo;<br>• **retención**: `eventos_crudos` crece sin límite y no hay poda;<br>• **transferencia a un tercero o al exterior**: nombres de archivo, nombres de proceso, IP y `uid` se envían a Gemini sin delimitar ni agregar (C3 §2 y §4);<br>• aviso o consentimiento al empleado;<br>• registro de acceso a los datos. | • Controles ★ de C3: `system_instruction`, delimitado y truncado, validación de salida, key en header (S en conjunto).<br>• Seudonimizar `uid` en el prompt (S).<br>• Poda por antigüedad de `eventos_crudos` (M).<br>• Dejar Gemini apagado por defecto en la demo (S, sin código: no cargar `GEMINI_API_KEY`). | "Analizar el tratamiento de datos personales que realiza el sistema a la luz de la Ley 25.326 y de la normativa laboral argentina, e identificar los controles que lo hacen viable, distinguiendo los implementados en el prototipo de los requeridos para un despliegue productivo." | **(ii) Reformular + ★ de C3.** El objetivo es analítico; lo que pesa es que el análisis no prometa controles que el código no tiene (anonimización, retención). |
| 9 | Pruebas automatizadas con cobertura ≥ 85 %, pruebas de extremo a extremo y evaluación de usabilidad del panel | **No cumplido** | **Cobertura** (C1 §2, alcance propuesto):<br>• producto (API con artefactos + agente en Windows): **76,6 % de líneas / 73,7 % combinado**;<br>• API: 81,6 / 79,2;<br>• agente: 65,6 / 62,3;<br>• lo que el CI puede medir hoy: 59 / 55.<br>Suites: 220 tests de API y 86 de agente, todos en verde (C0). CI en `.github/workflows/ci.yml`, sin medición de cobertura.<br>**E2E:**<br>• `scripts/ensayo_demo_pep.py`: PDP→PEP in-process, rc=0, pero **solo con `SCORING_DISABLE_TIME_WINDOW=1`** (`pruebas_pfi75.md` §2);<br>• `scripts/demo_exfil.py`;<br>• `test_cu04_aprendizaje.py`: `POST /eventos` con modelos reales;<br>• `scripts/run_regression_test.py`: **no verde**, con 6 discrepancias, una sin atribuir, y hoy sin insumos para correr (`pruebas_pfi75.md` §3).<br>**Usabilidad:** `textos_dashboard_heuristica.md` es una revisión de textos con criterio de Nielsen. **No hay evaluación de usabilidad formal documentada** (`docs/requerimientos/cierre_v7_3.md` §2, RNF-15). | • Faltan +472 unidades (combinado) o +288 líneas para el 85 % del producto (C1 §5).<br>• El CI no mide cobertura y, sin artefactos ni Windows, no podría llegar (C1 §7).<br>• Frontend sin tests.<br>• E2E no automatizados en CI, y el ensayo con defaults falla con 422.<br>• Sin evaluación de usabilidad. | • 85 % combinado en API y agente: 6-8 días (L).<br>• **85 % de líneas en la API: +81 líneas, ~1-2 días (M)**, con `history_store` (engine mock), `redis_state`, `schemas` y `main`.<br>• `.coveragerc`, pytest-cov y reporte HTML en CI (S).<br>• Evaluación heurística del panel: 10 heurísticas × pantallas, con hallazgos y severidad (S-M).<br>• Ajustar `ensayo_demo_pep.py` a la ventana temporal (S). | "Verificar el sistema con pruebas automatizadas que alcancen una cobertura de código mínima del 85 % en el componente de decisión (API), reportando la del agente; pruebas de extremo a extremo del flujo captura→decisión→acción, y una evaluación heurística de usabilidad del panel." | **(i) parcial + (ii).** Llevar la API al 85 % de líneas con el reporte, hacer la evaluación heurística documentada y reformular el alcance del 85 %. Llegar al 85 % en todo el producto no es realista para el 20/10 sin inflar con exclusiones, cosa que C1 §4.4 desaconseja. |

**Resumen:**

| Estado | Objetivos |
|---|---|
| Cumplido | 2 (obj. 3 y 5) |
| Parcial | 6 (obj. 1, 2, 4, 6, 7 y 8) |
| No cumplido | 1 (obj. 9) |

---

## 2. Verificaciones puntuales pedidas

**Obj. 1, "canal cifrado y autenticado" (C2).**
- **Cifrado: sí, en el despliegue AWS.** Caddy con Let's Encrypt, el agente verifica el certificado y no hay `verify=False` en `agent/` ni en `scripts/`.
- **En local el canal es HTTP** (`DEFAULT_API_URL=http://127.0.0.1:8001`). Es aceptable en loopback.
- **Hueco real:** no hay validación de esquema. Con `--api-url http://<host>` la key sale en claro una vez por evento.
- **Autenticado:** sí, con una key individual por agente (hash en Redis). Pero sin ligadura a la identidad y con fallback a la admin key.

**Obj. 4.**
- **Exit 0 con fallo: el bug ya no existe en el código actual.** Se arregló con `RevertOutcome` y el código de salida (`main.py:333,344`), con tests (`test_enforcement_revert.py:32,131-155`). Los documentos que lo siguen describiendo como abierto (`docs/general/auditoria_codigo_pre50.md:284,388`, `actualizacion_docs_post_corrida_automatica_20260825.md:147`) están desactualizados.
- **Matiz no verificado:** con `/T /C`, `icacls` puede fallar en algunos archivos y seguir. Que en ese caso devuelva un código distinto de 0, y por lo tanto `ok=False`, depende de `icacls` y no está probado.
- **Borrado de denegaciones ajenas: _resuelto después de este informe_ (ver nota al pie); texto original:** (M3 de `docs/verificacion/00_resumen.md`). Detalle:
  - `/remove:d <usuario>` sobre el árbol completo (`enforcement.py:202`) borra cualquier ACE de denegación de ese usuario, también las previas al agente.
  - El docstring de `enforcement.py:38-39` es incorrecto.
  - El backup `/save` que permitiría restaurar con precisión se descarta tras una reversión exitosa (`:451-468`).

**Obj. 5.**
- **A1 cerrado:** explicación por evento en la API, la UI y un test.
- **A2 cerrado:** la última confirmación de enforcement se ve en `GET /score` y en `UserScoreCard`, con un test.
- Los dos tests que lo cubren necesitan artefactos de modelo (`skipif`), así que **no corren en el CI** (C0).

**Obj. 6.**
- **Hay planificador real**, no solo ejecución manual: es un `asyncio.Task` periódico, chequea cada 300 s, respeta la ventana y el período y lanza el pipeline como subproceso.
- También existe la ejecución manual (`scripts/run_reentrenamiento_task.py`) y el log manual (RF-22).
- **RF-21 nunca promovió un modelo.** Las corridas registradas terminaron en `promovio=False`. El gate de esta rama es el criterio viejo (tasa de anomalías ISO y error LSTM), y el glosario documenta otro que no está en esta rama.

**Obj. 7 (C2).** Se cumple el cifrado en tránsito. **No se cumple la autenticación mutua.** Hay credenciales expuestas: la admin key en el navegador y la App Password en el repo público.

**Obj. 9 (C1).** 73,7 % combinado y 76,6 % de líneas sobre el producto. No llega al 85 % con ningún alcance defendible.

---

## 3. Requerimientos con estado para revisar en la tesis

"Doc v7.3" es el estado que declara `docs/requerimientos/requerimientos_v7_3_para_latex.md`.

| Req | Estado en doc v7.3 | Estado verificado en código | Evidencia | Prueba automatizada hoy | Acción en la tesis |
|---|---|---|---|---|---|
| RF-02 | Parcial: canal sin TLS (ver RNF-13) | **Parcial**, por otro motivo | Ya hay TLS en AWS (C2 §1). Key por agente (`auth.py:106-132`) y buffer y breaker (`agent/event_buffer.py`, `agent/api_client.py:64,122-132`). Faltan: ligadura key ↔ `agent_id`/`uid`, rechazo de http y quitar el fallback admin (`agent/config.py:187-188`) | Sí: `test_require_agent_key.py` (8), `test_auth_agente.py` (9), `test_circuit_breaker.py`, `test_event_buffer_*`. Sin test de `manage_agent_key.py` | Cambiar el motivo: "Parcial — la clave no está ligada al `agent_id`/`uid` y el agente no exige HTTPS" (o Implementado si se hace B) |
| RF-31 | (redacción asistida por Gemini) | **Implementado**, servicio opcional con texto de respaldo | `api/app/scoring/notifications.py:160-270`; llamada en `hybrid_service.py:446-452` (C3) | **Parcial:** solo el respaldo (`test_notificaciones_smtp.py`, 6, sin Gemini). Cliente, timeout, 429 y rama con narrativa sin test | Usar la redacción de C3 §11 y declarar la llamada síncrona |
| RNF-03 | Parcial: login con credencial fija | **Parcial** | `authenticate()` rechaza passwords por defecto y placeholders (`auth.py:152,160`). Pero el login devuelve la admin key, que queda en `sessionStorage`; hay fail-open sin keys fuera de `STRICT_AUTH`; y según el tfstate las passwords de la EC2 están en placeholder (C2 §2-3) | Sí: `test_auth_login.py` (21) y `test_config_auth_y_validacion.py` (13 rutas). Falta la enumeración automática de rutas | Mantener Parcial. Agregar "la clave del nivel se entrega al navegador" (o Implementado con el token de sesión de B) |
| RNF-05 | Parcial: descarte por TTL y tope | **Parcial** (confirmado) | Descarte del evento nuevo con el buffer lleno (`agent/event_buffer.py:24-45`) y por TTL (`:99`). Con el breaker abierto solo se espacia el flush (`agent/main.py:283`): los eventos nuevos siguen haciendo POST (M5 sigue abierto) | Parcial: `test_event_buffer_4xx.py` (13), `test_event_buffer_oserror.py` (4), `test_circuit_breaker.py` (6). Sin test de TTL, tope ni orden | Sin cambio |
| RNF-09 | Parcial: verificación manual de la cadena (2026-08-28), sin test ni inmutabilidad; esquema no estricto | **Parcial** (confirmado) | Hash chain en la migración SQL 007 más `scripts/verify_hash_chain.py` (manual). `EventoIn` sin `model_config`/`extra="forbid"` (grep sin resultados en `api/`) | **No:** sin pytest de `compute_row_hash` ni de la cadena | Sin cambio |
| RNF-11 | Parcial: cubre IF; LSTM sin XAI | **Parcial** (confirmado) | Las explicaciones de las 3 detecciones atribuibles son 100 % variables de IsolationForest (C4 §3). `explainability.py` explica features del agregado diario | Sí: `test_eventos_recientes_explicacion.py` y `test_historial_scores_explicacion.py` (necesitan artefactos; fuera del CI) | Sin cambio |
| RNF-13 | **No implementado**: depende de la migración a AWS | **Implementado en el despliegue AWS**; local en HTTP | Caddy con Let's Encrypt, 308 y API en 127.0.0.1 (`infra/deploy/caddy/Caddyfile`, `instalar_caddy.sh:104-113`). Verificado en `docs/infra/plan_b_sesion2.md` §3c-3e (C2 §1). El agente no exige https | No automatizada. Hay una checklist manual (C2 §6) | **Actualizar:** "Implementado en el despliegue (TLS con certificado público); el agente no rechaza URLs `http://`". Cambia el resumen de la matriz (1 No implementado → 0) |
| RF-18 | Implementado (sin prueba registrada) | **Implementado** | `reentrenamiento_scheduler.py:144-190` | **Parcial:** persistencia y validación de formato (`test_config_atomicidad.py:91-131`, `test_auditoria_api.py:136-144`). **`debe_reentrenar` y `_dentro_de_ventana` siguen sin test** | Registrar la prueba parcial. Test S recomendado |
| RF-19 | Implementado (sin prueba registrada) | **Implementado** | `history_store.write_evento_crudo`, invocado desde `hybrid_service.process_event` | **Sigue sin prueba:** `write_evento_crudo` está neutralizado en toda la suite (`api/tests/conftest.py:26`). `history_store.py` tiene 30,6 % de cobertura (C1 §3.a) | Sigue "sin prueba" |
| RF-22 | Implementado (sin prueba registrada) | **Implementado** | `POST/GET /config/reentrenamiento-log`; UI `frontend/src/api/reentrenamientoLog.ts` | **Solo auth:** `test_config_auth_y_validacion.py:43` verifica que el POST exige admin. Sin test funcional (alta, listado, `update_variacion_metrica` neutralizado en `conftest.py:24`) | Sigue sin prueba funcional |
| RF-26 | Implementado (sin prueba registrada) | **Implementado** | `en_aprendizaje` expuesto por la API; `LearningProgressBadge.tsx` | **Parcial:** el campo de la API se prueba en `test_cu04_aprendizaje.py` (necesita artefactos). El indicador del dashboard no tiene test (frontend sin suite) | "Prueba parcial: API automatizada; indicador del panel, verificación manual" |
| RF-31 | — | ver arriba | — | **Parcial** (solo respaldo) | Ver arriba |

**Conclusión sobre los "sin prueba registrada":**
- RF-19 y RF-22 siguen sin prueba funcional.
- RF-18, RF-26 y RF-31 tienen prueba parcial (validación de configuración, campo de la API y texto de respaldo, respectivamente), pero no de su lógica central.

---

## 4. Qué hacer antes del 20/10, por prioridad

Orden: primero lo que el profesor marcó como crítico (objetivo 7 y cobertura) y lo que puede romper la demo; después el impacto en "Producto entregado".

1. **Higiene de credenciales** (horas, sin código; ver C2, recomendación 1).
   - Rotar la App Password de Gmail y borrarla de `docs/general/backlog_viejo_20260827.md`.
   - Cargar `ADMIN_PASSWORD` y `OPERADOR_PASSWORD` reales en SSM. **Sin eso, el login del dashboard en la EC2 falla durante la demo.**
   - Confirmar que la Gemini key vieja esté revocada.
2. **Obj. 7 y obj. 1: paquete B de C2** (M, 1-2 días). Cierra el hueco 1 del profesor y la mitad de autenticación del hueco 2:
   - agente solo por https fuera de loopback;
   - sin fallback a la admin key;
   - token de sesión opaco en vez de la admin key en `/auth/login`;
   - validación key ↔ `agent_id`/`uid`.

   Además, reformular el objetivo 7 (texto de la §1). mTLS solo si sobra tiempo.
3. **Obj. 9: cobertura** (M, 1-2 días).
   - Tests de la API hasta ≥85 % de líneas: `history_store` con engine mock, `redis_state`, `schemas` y `main`.
   - `.coveragerc` versionado, pytest-cov y reporte HTML como evidencia (C1 §7).
   - Reformular el alcance del 85 % y declarar el frontend fuera del umbral.
   - Hacer y documentar una **evaluación heurística de usabilidad** del panel (S-M).
   - Arreglar `ensayo_demo_pep.py` para que corra con defaults (S).
4. **Obj. 4: reversión precisa** (S-M). `revert()` restaura desde `acl_backup.txt` y usa `/remove:d` solo como fallback, con un test. Corregir el docstring.
5. **Obj. 2: tesis** (S, sin código). Reformular según la §1 y reemplazar cifras con C4 (Pearson 234 usuarios, curva completa, tasas por nivel con piso, quitar "92 eventos reales").
6. **Obj. 6** (S).
   - Test de `debe_reentrenar`.
   - Decidir qué gate se entrega (merge del nuevo o glosario alineado con el viejo).
   - Reformular, declarando que la promoción no se ejercitó.
7. **Obj. 3** (S). Corrida `bench_rnf01_latencia.py --redis-real` (**con tu autorización**: escribe en Upstash). Declarar que la notificación con Gemini es síncrona.
8. **Obj. 8** (S). Controles ★ de C3 en `notifications.py` y reformular, separando controles implementados de recomendados (retención y seudonimización).
9. **Requerimientos** (S, documento). Actualizar RF-02 y RNF-13 (y el resumen de la matriz) según la §3. Registrar la prueba parcial de RF-18, RF-26 y RF-31.

Si se hacen los puntos 1 a 4, quedan:

| Estado | Objetivos |
|---|---|
| Cumplido | 3, 4 y 5 |
| Cumplido una vez reformulado | 1, 2, 6, 7 y 8 |
| Parcial | 9 (85 % solo en la API) |

---

## 5. No verificado

- **Metas de 10.5.1:** no están en el repo. El estado del objetivo 2 se apoya en las cifras de C4, no en la comparación contra esas metas.
- **HOLDOUT:** no se puede reverificar en esta PC (falta `data/benchmark/ampliado/` y es de un solo uso).
- **`icacls` real:** éxito parcial con `/C` y restauración real.
- **Latencia con Upstash real.**
- **Estado de las passwords en SSM:** se infiere del tfstate local del 2026-10-06. Pueden haberse cargado después.

---

[^e75]: Este informe es una foto previa a la implementación. Lo que luego se resolvió (obj. 4 / M3, seguridad, Gemini, ensayo, cobertura) está en los informes 11 a 15 (`11_seguridad_b.md`, `12_gemini.md`, `13_revert.md`, `14_ensayo.md`, `15_cobertura.md`); prevalecen sobre las partes de este documento que los contradicen.
