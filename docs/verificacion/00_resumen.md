# Verificación consolidada — CU-01, CU-02, CU-04 e IAM

> **Tipo**: consolidación de solo lectura de `01_cu01.md`, `02_cu02.md` y `03_cu04_iam.md`, re-contrastada contra el código de **HEAD `c831a6e`** (rama `fix/cu04-verificacion`). No se modificó código, config ni datos; el único archivo nuevo es este.
> **Documento verificado ("v7.1")**: `docs/requerimientos/Requerimientos_CasosDeUso_HistoriasUsuario_v7.docx` tal como queda tras `07283f9` (reescritura de RF-24, RF-25, RF-28, RF-30 y Keycloak). El .docx sigue rotulado "Versión 7"; aquí se lo llama v7.1.
> **Fuera de alcance**: CU-03 (RF-18 a RF-22, HU-08 a HU-10), RNF-10 y RNF-13 (TLS).
> **Niveles de evidencia** (definidos en este documento; el pedido no los fijaba):
> **a** = ejecutado (test pytest o corrida efímera contra la API in-process) · **b** = lectura de código con `archivo:línea` · **c** = sin evidencia directa (requiere verificación en vivo, o solo el doc lo afirma).

## 0. Qué cambió desde los tres informes

Los informes se escribieron en HEADs distintos y `02_cu02.md` quedó **parcialmente obsoleto**: varios de sus hallazgos ya están cerrados. Lo que sigue refleja HEAD.

| Hallazgo original | Estado hoy | Commit |
|---|---|---|
| 02 BUG-1: `PUT /config/notificaciones` y `/reentrenamiento` escribían antes de rechazar | **Cerrado** (valida todo antes de escribir; tests en `test_config_atomicidad.py`) | `3468d6c` |
| 02 CI-1: la lista de usuarios no mostraba el score | **Cerrado** (`UsersListPage.tsx:80,101`) | `1f35812` |
| 02 CI-4: la auditoría dependía del frontend | **Cerrado** (`_auditar` dentro de cada `PUT`, `routes.py:165`; `POST /config/auditoria` queda solo para registro manual) | `d647ed5`, `03db1a8` |
| 02 CI-5: el rechazo de acciones/notif no nombraba el nivel ofensor | **Cerrado** (`test_config_mensajes_niveles.py`) | `b3ce026` |
| `PUT /config/reentrenamiento` pisaba `reentrenamiento_automatico` si se omitía | **Cerrado** | `795dbd2` |
| 02 "tests faltantes" (tier admin, casos borde de `PUT`, SMTP simulado, política aplicada al evento siguiente, auditoría) | **Agregados** (`test_config_auth_y_validacion.py`, `test_notificaciones_smtp.py`, `test_auditoria_api.py`) | `b31cf9e`, `f381a08`, `333163c` |
| 03 flag `en_aprendizaje` apagado por recurso sensible | **Cerrado** | `41937ba` |
| 03 tests de CU-04 e IAM | **Agregados** (`test_cu04_aprendizaje.py`, `test_config_aprendizaje_put.py`, `test_iam_eventos.py`, `test_iam_service.py`) | `0a8b822`, `73db430` |

**Suite al HEAD final** (`.venv`, env de CI, `-p no:cacheprovider`): API **220 passed** con artefactos (198 passed + 13 skipped en árbol limpio con el comando del CI) (los informes decían 86 y 179: el número sube porque entraron tests entre medio), agente **86 passed**. `git status` sin cambios tras las corridas. No ejecutado: `scripts/run_regression_test.py`, `verify_hash_chain.py`, `icacls` real, SMTP/Gemini real, Keycloak real.

---

## 1. Matriz de trazabilidad (RF-01 a RF-17 y RF-23 a RF-30)

RF-18 a RF-22 quedan fuera. "Doc v7.1" = estado que declara el .docx. Notas con ⚠ = el estado verificado coincide con lo que declara el doc pero la redacción hay que corregirla (ver §4).

| RF | CU | HU | Estado según doc v7.1 | Estado verificado | Ev. | Nota |
|---|---|---|---|---|---|---|
| RF-01 | CU-01 | HU-01 | Implementado | **Implementado** | b | Sin contenido/capturas/teclado. Viajan nombres de archivo/proceso, IP/puerto remotos y `uid`=host+usuario (privacidad, §4 D25). El test de contrato usa params sintéticos. |
| RF-02 | CU-01 | HU-01 | Parcial — canal sin TLS | **Parcial** | a | Clave por agente en Redis, buffer y breaker OK. Sin validación cruzada de `agent_id`: cualquier agent key opera sobre cualquier uid (`auth.py:100-126`). |
| RF-03 | CU-01 | HU-02 | Implementado | **Implementado** ⚠ | b | "Cobertura parcial" real = no cerró un chunk LSTM de 50 eventos; no es "poco historial". Sin test directo de `determine_coverage` ni del blend. |
| RF-04 | CU-01 | HU-02 | Implementado | **Implementado** ⚠ | a | Decay al **cerrar el día**; dentro del día el score es provisional. Tests del decay y del Δ negativo; `_fold_in_closed_day` sin test. |
| RF-05 | CU-01 | HU-02 | Implementado | **Implementado** ⚠ | a | Techo real `100.0001` (intervalos `[low,high)`). |
| RF-06 | CU-01 | HU-02 | Implementado | **Implementado** ⚠ | a | Condición **OR**, no "ambos". El piso exige que exista el nivel `alto`. |
| RF-07 | CU-01 | HU-03 | Implementado | **Implementado** | b | `accion_id` en la respuesta de `POST /eventos` y `GET /score`. |
| RF-08 | CU-01 | HU-03 | Implementado | **Implementado** ⚠ | b | 6 acciones. `notificar_admin` no hace nada en API ni agente; el correo lo gobierna `notif_niveles`. |
| RF-09 | CU-01 | HU-05, HU-15 | Implementado | **Parcial** | b | Redis: snapshot + lista de eventos sin explicación. Postgres: 1 fila por día cerrado (con explicación) y crudos por evento sin score. No es "cada evento con explicación". |
| RF-10 | CU-01 | HU-03 | Implementado | **Parcial** | b | La confirmación llega y se guarda solo en Redis (`last_confirmacion_*`, se pisa), sin endpoint ni UI que la lea; no se reintenta si se pierde. |
| RF-11 | CU-01 | HU-04 | Implementado — `terminar_procesos` no reversible | **Implementado** | a | `--revert` valida scope (`daff5d2`). `icacls /remove:d` borra **todas** las ACE de denegación del usuario, no solo la del agente. Éxito real de `icacls`: manual (c). |
| RF-12 | CU-02 | HU-06 | Implementado | **Implementado** | a | Validación completa en la API; hueco, solape, inicio ≠ 0 y techo ≤ 100 → 400. |
| RF-13 | CU-02 | HU-06 | Implementado (alcance A) | **Implementado** (con límites) | a | 3–6 niveles (2 y 7 → **422**). Sin UI para agregar/quitar niveles; `alto` no se puede quitar ni renombrar. |
| RF-14 | CU-02 | HU-06 | Implementado | **Implementado** | a | Acciones validadas contra los niveles vigentes; el mensaje ya nombra sobrantes y faltantes. |
| RF-15 | CU-02 | HU-07 | Implementado | **Implementado** ⚠ | a | Correo con score, nivel y eventos; cooldown por uid, se marca solo tras envío OK (tests con SMTP simulado). El intervalo es env var `NOTIF_COOLDOWN_SEC`, no editable en runtime. Envío SMTP real: c. |
| RF-16 | CU-02 | HU-05 | Implementado | **Implementado** | a/b | Lista con score, nivel, aprendizaje y acción; detalle con eventos recientes. Frontend sin suite (UI: b). La explicación por evento es HU-05 c2, no RF-16. |
| RF-17 | CU-02 | HU-07 | Implementado | **Implementado** ⚠ | a | Auditoría escrita por la API en los 5 formularios, append-only con before/after. "Versionado" = log con timestamp, sin número de versión ni restauración. `actor` = hash de la key. Juicio: se acepta "versionado" como log; con lectura estricta sería Parcial. |
| RF-23 | CU-04 | HU-11 | Implementado | **Implementado** | a | Alta implícita al primer evento. |
| RF-24 | CU-04 | HU-11, HU-12 | Implementado | **Implementado** | a | Default 20, rango 1–1000 en la API, leído por evento. Evento nº N ya sale de aprendizaje. |
| RF-25 | CU-04 | HU-11 | Implementado | **Implementado** | a | Atenúa solo `accion_id`; `nivel_sugerido` intacto; recurso sensible = 4 tipos `file_*`. |
| RF-26 | CU-04 | HU-12 | Implementado | **Implementado** | a/b | API en tests; badge por lectura (sin suite de frontend). |
| RF-27 | CU-04 | HU-13 | Implementado | **Implementado** | a/b | Transición derivada on-read, sin job. |
| RF-28 | Transversal | HU-16 | Implementado — Keycloak pendiente | **Implementado** (Keycloak: **RVV**) | a / c | Adaptador `IAMProvider` Mock/Keycloak/none, default `none`. Keycloak solo con HTTP mockeado: sin corrida real. |
| RF-29 | Transversal | HU-16 | Implementado | **Implementado** | a | TTL 1800 s, fail-safe y cache de fallas 60 s (tests + corrida efímera). |
| RF-30 | Transversal | HU-16 | Implementado | **Implementado** | a | Se juzga contra el texto v7.1 ("último valor por usuario, no se persiste por evento"), no contra el v7 original. |

### RNF en alcance

| RNF | Doc v7.1 | Verificado | Ev. | Nota |
|---|---|---|---|---|
| RNF-01 | No verificable | **No verificable** | c | Sin umbral ni benchmark (§5). |
| RNF-02 | Parcial — no se midió CPU/memoria | **No verificable** | c | "Parcial" no tiene medición que lo sostenga. |
| RNF-03 | Parcial — credencial fija | **Parcial** | a | 14 rutas de escritura: 13 con auth (tests parametrizados) + `/auth/login`. Passwords por defecto ya rechazadas (M6, `fix/m6-login-defaults`); fail-open sin keys, key en `sessionStorage`. |
| RNF-04 | Implementado | **Implementado** | b | Salvedad: fallback legacy de 4 niveles en el agente si falta `accion_id`. |
| RNF-05 | Implementado | **Parcial** ⚠ | a | "No perder eventos" es falso: descarte por TTL 3 h, tope 20 000 (descarta el nuevo) y `Debouncer`. "Modo de sondeo" = solo el flush; los eventos nuevos siguen haciendo POST. |
| RNF-06 | Parcial | **Parcial** | a | `terminar_procesos` irreversible; el aviso vive en `detalle`/log, no en el dashboard. |
| RNF-07 | Implementado | **Implementado** | a | Config en Redis leída por evento, sin caché. |
| RNF-08 | Implementado | **Implementado** | b | Con las observaciones de RF-01. |
| RNF-09 | Implementado | **Parcial** ⚠ | b / c | Hash chain sin test ni inmutabilidad, truncado no detectado, `verify_hash_chain.py` no ejecutado (c). Esquema no estricto (`extra="ignore"`). |
| RNF-11 | Parcial | **Parcial** | b | Solo IsoForest, también con cobertura completa. |
| RNF-12 | Implementado | **Implementado** ⚠ | b | Solo Windows; la redacción "sin componentes hosteados en el endpoint" es incorrecta. |

### Criterios de aceptación de las HU (resumen)

✔ cumple · ◐ cumple en parte · ✘ no cumple.

| HU | c1 | c2 | c3 | Observación |
|---|---|---|---|---|
| HU-01 | ✔ | ✔ | ✔ | c2 sin test de TTL/tope/orden. |
| HU-02 | ✔ | ✔ | ✔ (OR) | c3 dice "ambos". |
| HU-03 | ✔ | ✔ | ✔ | `icacls` real: manual. |
| HU-04 | ✔ | ✔ | ✔ | c3 informa solo en `detalle`/log. |
| HU-05 | ✔ | ◐ | — | c2: la explicación es una sola, la del score actual; los eventos recientes no la traen. |
| HU-06 | ✔ | ✔ | — | |
| HU-07 | ✔ | ✔ | — | c2 ✔ (fecha y valores); el título pide "quién" y el actor es el hash de la key. SMTP real: c. |
| HU-11 | ✔ | ✔ | ✔ | |
| HU-12 | ✔ | ✔ | — | |
| HU-13 | ✔ | — | — | |
| HU-14 | ✔ (gate de UI) | ✔ | — | Fail-open sin `SCORING_ADMIN_KEY`. |
| HU-15 | ✔ (por día cerrado) | ✔ | — | |
| HU-16 | ✔ | ✔ | — | Keycloak real: c. |

---

## 2. Conteos

| | Implementado | Parcial | No implementado | No verificable | Total |
|---|---|---|---|---|---|
| **RF en alcance — según doc v7.1** | 24 | 1 (RF-02) | 0 | 0 | 25 |
| **RF en alcance — verificado** | 22 | 3 (RF-02, 09, 10) | 0 | 0 | 25 |
| **RNF en alcance — según doc v7.1** | 6 (04, 05, 07, 08, 09, 12) | 4 (02, 03, 06, 11) | 0 | 1 (01) | 11 |
| **RNF en alcance — verificado** | 4 (04, 07, 08, 12) | 5 (03, 05, 06, 09, 11) | 0 | 2 (01, 02) | 11 |

Brecha: el doc sobredeclara RF-09 y RF-10 (Implementado → Parcial), RNF-05 y RNF-09 (Implementado → Parcial) y RNF-02 (Parcial → No verificable). Si se corrigen A1 y A2 de §3, RF-09 y RF-10 pasan a Implementado.

---

## 3. Código incumple

Prioridad = impacto en la defensa del PFI. Esfuerzo: S ≤ 1 h, M ≤ 1 día, L > 1 día. Sin los ítems excluidos al final.

### Alta

| # | Req | Incumplimiento | Esfuerzo | Fix mínimo |
|---|---|---|---|---|
| A1 | HU-05 c2, RF-09 | Los eventos recientes no traen la explicación de su score (`EventoRecienteItem`, `schemas.py:157-170`; `push_recent_event`). La explicación es solo la del score actual y la del cierre de día. La explicabilidad es objetivo de evaluación del proyecto. | M | Guardar la explicación en la entrada de la lista (campo con default `None`, ya hay precedente con `detalle`) y mostrarla en el detalle. Alternativa de menor costo: corregir HU-05 c2 (§4 D6) y declararlo. |
| A2 | RF-10, CU-01 6a y postcondición | El resultado de la acción (incluido el fallo) se guarda en Redis (`last_confirmacion_*`, `routes.py`) pero ninguna respuesta ni pantalla lo expone; se pisa en cada confirmación; si el POST se pierde no se reintenta. El flujo captura→decisión→**enforcement visible** queda cortado en el último paso. | M | Exponer `last_confirmacion_*` en `EventoScoreOut`/`GET /score` y mostrarlo en `UserScoreCard`. El reintento y el histórico en Postgres son opcionales. |

### Media

| # | Req | Incumplimiento | Esfuerzo | Nota |
|---|---|---|---|---|
| M1 | RF-02 | `agent_id` no se valida contra la key: cualquier agent key postea o confirma por cualquier uid. Pesa en un proyecto "Zero Trust". Está declarado como diferido en CLAUDE.md, pero el doc solo reconoce la falta de TLS. | M | Comparar el `agent_id` resuelto de la key con `params.agent_id`. |
| M2 | HU-07, RF-17 | `actor` identifica el tier de la key, no a la persona; todos los admins comparten key. | L | Exige sesión por usuario; solo vale la pena si se decide dejar de ser "credencial fija" (RNF-03). Alternativa: corregir el texto de HU-07 (§4 D10). **Resuelto por la vía de texto (D10)**: HU-07 dice "con qué nivel de clave" (v7.1, `0a271c9`); no se implementa sesión por persona, se mantiene la credencial fija (RNF-03). |
| M3 (**resuelto**, ver `informes_codigo_e75/13_revert.md`: restore desde backup; `/remove:d` solo como respaldo) | RF-11, RNF-06 | `icacls /remove:d` quita todas las ACE de denegación del usuario sobre el árbol, no solo la agregada por el agente; el docstring dice lo contrario. Puede revertir denegaciones previas del SO. | M | Restaurar desde `acl_backup.txt` (`/restore`) en vez de `/remove:d`, o corregir el docstring. |
| M4 | RNF-09 | `EventoIn` ignora campos extra (sin `model_config`); 413 solo por `Content-Length`; la cadena de hashes no tiene test pytest, no detecta truncado y ningún trigger/`REVOKE` bloquea `UPDATE`/`DELETE`. | S–M | `extra="forbid"` (revisar contra el contrato frágil del agente y `ensayo_demo_pep.py`) + test de `compute_row_hash`. La inmutabilidad es M. |
| M5 | RNF-05, CU-01 2b | Con el breaker abierto los eventos nuevos siguen haciendo POST cada ciclo; con el buffer lleno se descarta el evento **nuevo**; un timeout de 30 s × 3 puede bloquear el loop ~90 s. | S | No postear mientras `breaker_open` (excepto el sondeo). |
| M6 | RNF-03 | Defaults `admin/admin` y `operador/operador`; fail-open sin keys; con `VITE_SCORING_ADMIN_KEY` la key de admin queda en el bundle. Declarado como Parcial. | S | Rechazar contraseñas por defecto también sin `STRICT_AUTH`, o dejarlo declarado. **Resuelto el rechazo de passwords por defecto** (rama `fix/m6-login-defaults`: `authenticate()` rechaza siempre sin `ADMIN_PASSWORD`/`OPERADOR_PASSWORD` propias); fail-open sin keys y key en bundle siguen abiertos. |
| M7 | RF-10 | Un fallo al guardar el estado de suspensión se reporta como advertencia y la confirmación sale `ejecutado` (`enforcement.py:331-336`). | S | Sumarlo a `ultimos_fallos`. |

### Baja

| # | Req | Incumplimiento | Esfuerzo |
|---|---|---|---|
| B1 | RF-13, HU-06 | El dashboard no agrega, quita ni renombra niveles (alcance A declarado). | L |
| B2 | RF-13, RF-06 | Piso acoplado al nombre `alto`; `ACCION_SUGERIDA` y `ACCIONES_DEFAULT`/`NOTIF_NIVELES_DEFAULT` con 4 claves; fallback del agente con 4 niveles. | M |
| B3 | RF-15 | El intervalo de debounce no se edita en runtime. | S |
| B4 | RF-12 | El cliente acepta techo = 100; la API exige > 100 (`frontend/src/types/schemas.ts:141-144`). | S |
| B5 | API/front | 400 (`config_store`) vs 422 (pydantic); el front no formatea `detail` en lista. | S |
| B6 | RF-08 | Comentarios obsoletos que sugieren que `notificar_admin` dispara el correo (`notifications.py:1-17`, `agent/main.py:69`). | S |
| B7 | RF-09 | No existe historial por evento con score/nivel/acción en Postgres (solo por día cerrado). | L (o corregir el doc) |

### Excluidos (decisión del autor en `03_cu04_iam.md` §7 o ya cerrados)

BUG-1 de CU-04 (uid `ipaddress`: el agente manda `uidType` fijo), BUG-2 (`true` aceptado como 1), INC-1 a INC-3 de CU-04, CI-1 (`accion_sugerida` es descriptivo), CI-2 (recurso sensible fijo, decidido por tipo), DD-4 (el correo no se atenúa por diseño). INC-4 (`IAM_PROVIDER` inválido silencioso) quedó parcial: variables documentadas en `.env.example`, sin validación al arrancar.

---

## 4. Doc desactualizado

Las citas son literales del .docx. "§" indica la sección del documento.

| # | Dónde | Texto actual | Redacción propuesta |
|---|---|---|---|
| D1 | RF-03 | "con cobertura parcial (usuario sin historial suficiente) se usa Isolation Forest." | "con cobertura parcial (el usuario aún no completó una secuencia de 50 eventos de tipo conocido para el LSTM) se usa solo Isolation Forest. Los identificadores de tipo IP y las cuentas de volumen muy alto (más de 500 000 eventos) quedan sin score." |
| D2 | RF-04 | "…aplicar un decaimiento temporal del riesgo acumulado según el tiempo transcurrido sin actividad." | Agregar: "El decaimiento se aplica al cerrar cada día calendario; dentro del día el score es provisional y no modifica el acumulado." |
| D3 | RF-05 | "…crítico [90,100])." | "…crítico [90,100], implementado como [90,100.0001) para que el score 100 tenga nivel)." |
| D4 | RF-06 | "…cuando ambos modelos corroboran la anomalía, evitando que el blend diluya una señal fuerte." | "…cuando al menos uno de los dos modelos marca anomalía, evitando que el blend diluya una señal fuerte." |
| D5 | HU-02 c3 | "Dado que ambos modelos marcan anomalía, entonces se aplica la regla de piso." | "Dado que al menos uno de los dos modelos marca anomalía, entonces el nivel no queda por debajo del piso (por defecto, alto)." |
| D6 | RF-09 | "Cada evento evaluado debe quedar registrado con su score, nivel, acción sugerida y explicación, tanto en el estado operativo (Redis) como en el historial diario (Postgres)." | "El estado vigente de cada usuario (último score, nivel, acción y explicación) y una lista acotada de eventos recientes (score, nivel, acción) se mantienen en Redis. El historial diario (Postgres) guarda una fila por día cerrado con score, nivel, acción sugerida, explicación y motivo del último evento del día. Los eventos crudos se persisten uno por uno, sin score." (Mismo ajuste en HU-05 c2 si no se hace A1: "…veo sus eventos recientes y la explicación del score actual".) |
| D7 | RF-10, Estado | "Implementado" | "Parcial — la confirmación se guarda (último resultado por usuario, en Redis) pero no se expone en la API ni en el dashboard" (se revierte si se hace A2). |
| D8 | RF-08 | "notificar_admin (desacoplada del enforcement)" | "notificar_admin (no ejecuta nada en el agente; el correo lo dispara la configuración de niveles que notifican, RF-15)" |
| D9 | HU-07 c1 | "…como máximo uno por intervalo configurado." | "…como máximo uno por intervalo mínimo por usuario (10 minutos por defecto, variable de entorno `NOTIF_COOLDOWN_SEC`)." |
| D10 | HU-07 (historia) | "…para enterarme de los casos relevantes y saber quién cambió qué." | "…para enterarme de los casos relevantes y saber cuándo y qué cambió, y con qué nivel de clave." **Resuelto**: texto ya aplicado en la v7.1 del documento (`0a271c9`, HU-07); decisión de no hacer M2. |
| D11 | RF-17 | "Cada cambio de política (umbrales, acciones, notificaciones) debe persistirse con versionado y quedar consultable en una vista de auditoría." | "Cada cambio de política (umbrales, acciones, notificaciones, reentrenamiento y umbral de aprendizaje) debe registrarlo la API en un historial append-only con fecha, valores anteriores y nuevos e identificador del actor (hash de la clave, no de la persona), consultable en una vista de auditoría. No se numeran versiones ni se restauran." |
| D12 | RNF-05 | "Ante caída de la API o errores de autenticación, el agente no debe perder eventos ni detenerse (buffer local con TTL, reintentos y circuit breaker)." Estado "Implementado". | "Ante caída de la API o errores de autenticación, el agente no debe detenerse: los eventos no enviados se conservan en un buffer local acotado (TTL 3 h, tope 20 000; los descartes se registran) y se reenvían al restablecerse la conexión, con reintentos y circuit breaker." Estado "Parcial — hay descarte por TTL y tope". |
| D13 | CU-01 2b | "2b. La clave del agente es rechazada: se abre el circuit breaker y el agente pasa a modo de sondeo." | "2b. La clave del agente es rechazada: se abre el circuit breaker y el reenvío del buffer pasa a sondeo cada 5 minutos; el agente sigue vigilando y aplicando acciones localmente." (Ajustar si se hace M5.) |
| D14 | CU-01 flujo 2 | "2. La API valida el esquema, persiste el evento crudo y actualiza el estado del usuario." | "2. La API valida el esquema, descarta reenvíos duplicados, actualiza el estado del usuario y persiste el evento crudo (best-effort, después de actualizar el estado)." |
| D15 | CU-01 flujo 3 y 7 | "3. La API calcula el score híbrido, aplica decaimiento temporal…" / "7. Si el nivel está configurado para notificar, la API envía un correo al administrador." | Paso 3: agregar "combinado con el baseline personal del usuario". Paso 7: "…envía un correo al administrador (de forma síncrona, antes de responder al agente; si falla, no afecta la respuesta)". |
| D16 | RNF-09 | "…con encadenamiento de hashes verificable y validación estricta de esquema en la ingesta." Estado "Implementado". | "…con encadenamiento de hashes verificable y validación de tipos, formato, ventana temporal, identificadores reservados y tamaño en la ingesta (los campos desconocidos se ignoran)." Estado "Parcial — cadena sin verificación ejecutada ni inmutabilidad; esquema no estricto". |
| D17 | RNF-12 | "El agente corre como un proceso nativo por dispositivo, sin componentes hosteados en el endpoint." | "El agente corre como un proceso nativo por dispositivo (Windows), sin servidor propio ni contenedores." |
| D18 | CU-04 postcondición | "El usuario tiene historial suficiente y se evalúa con la política completa." | "El usuario sale del aprendizaje y se le aplica la acción del mapeo sin atenuación. Su cobertura de score puede seguir siendo parcial hasta completar 50 eventos para el LSTM (RF-03)." |
| D19 | RF-28 / HU-16 | RF-28: "…para enriquecer el contexto del evento…". HU-16: "…para enriquecer la evaluación con el contexto que ya existe." | RF-28: "…para mostrar el contexto organizacional del usuario…". HU-16: "…para ver en el dashboard el contexto organizacional que ya existe." Ningún modelo usa rol ni departamento como variable. |
| D20 | RF-27 | "La transición de "en aprendizaje" a monitoreo normal debe ser automática al alcanzar el umbral." | Agregar "(el evento número N, con N igual al umbral, ya se evalúa sin atenuación)". |
| D21 | HU-04 c3 | "Dado un proceso terminado, entonces el sistema informa que no es reversible." | "…entonces el resultado de la acción indica que no es reversible (en el detalle de la confirmación y en el log del agente)." |
| D22 | RF-02, Estado | "Parcial — canal sin TLS (ver RNF-13)" | "Parcial — canal sin TLS (ver RNF-13); la clave no está ligada al `agent_id`" (se revierte si se hace M1). |
| D23 | RF-13, nota de alcance | "…Nota de alcance: reglas libres sin orden (motor de reglas) quedan fuera de alcance." | Agregar: "La cantidad de niveles se define por API (`PUT /config/umbrales` junto con `acciones` y `notif_niveles`); el dashboard edita los rangos de los niveles existentes pero no agrega ni quita niveles, y el nivel `alto` no puede eliminarse (regla de piso)." |
| D24 | RNF-02, Estado | "Parcial — no se midió CPU/memoria" | "No verificable — sin medición de CPU ni memoria, ni umbral definido" (§5). |
| D25 | RF-01 / RNF-08 | "No captura contenido, pantallas ni pulsaciones de teclado." | Agregar: "Los metadatos incluyen nombres de archivo y de proceso, IP y puerto remotos y el identificador host-usuario." |
| D26 | Resumen de §6 | "Resumen: 30 RF — 28 Implementado, 2 Parcial (RF-02, RF-21). 13 RNF — 7 Implementado, 4 Parcial (RNF-02, 03, 06, 11), 1 No implementado (RNF-13), 1 No verificable (RNF-01)." | "30 RF — 26 Implementado, 4 Parcial (RF-02, 09, 10, 21). 13 RNF — 5 Implementado, 5 Parcial (RNF-03, 05, 06, 09, 11), 1 No implementado (RNF-13), 2 No verificable (RNF-01, 02)." Válido si no se hacen los fixes de §3; RF-18 a 22 y RNF-10/13 se dejan como declara el doc. |
| D27 | Portada y Anexo A | "Versión 7 — 28 de septiembre de 2026" | "Versión 7.1 — 3 de octubre de 2026"; agregar fila en el Anexo A: "v7.1 \| RF-24/25/28/30 reescritos; correcciones de RF-03 a RF-17 y RNF-02, 05, 09, 12 tras la verificación." |
| D28 | Anexo B | "Prioridades de RF-01 a RF-17: solo están confirmadas las de RF-18 a RF-22." | Confirmar o sacar la nota. RF-16 figura "Alta" y RF-06 "Media" sin respaldo en el doc. |

### Otros documentos desactualizados (no son el v7.1)

- **`CLAUDE.md`**: conteos de tests ("10 archivos, 49 tests" API y "6 archivos, 60 tests" agente; hoy 195 y 86); "No hay CI configurado" (existe `.github/workflows/ci.yml`); sigue describiendo `confirmar-accion` en tier admin (el código usa `require_agent_key`, `routes.py:253`).
- **`docs/general/hu16_iam_adapter_keycloak.md`** (título y "Tarea C") y **`docs/general/auditoria_requerimientos_v7_20260928.md`** (filas RF-28 y RF-29, y líneas de código citadas): siguen mencionando el stub de Azure AD y que las fallas del IAM no se cachean.
- **`02_cu02.md`** (esta carpeta): su resumen, §3 4a y §4 describen defectos ya cerrados (ver §0). `01_cu01.md` y `03_cu04_iam.md` conservan su valor como evidencia por requerimiento.

---

## 5. RNF-01, RNF-02 y RNF-03: qué falta para pasarlos a verificables

No se corrió ningún benchmark. Los umbrales son propuestas sin respaldo empírico propio; los fija el autor.

**RNF-01 (rendimiento).**
- Métrica: latencia p50/p95/p99 de `POST /eventos` medida en el cliente, por cobertura (parcial/completa).
- Umbral propuesto: p95 ≤ 500 ms y p99 ≤ 1 s, con `IAM_PROVIDER=none`, artefactos cargados y conexión a `127.0.0.1`.
- Medición: 50 eventos de calentamiento, 1000 secuenciales y 5 min a 10 req/s concurrentes; partir de `docs/general/ensayo_latencia_componentes_pipeline_20260909.md` y `profiling_cprofile_pipeline_real_20260909.md`.
- Caso aparte: IAM caído en caché miss (≈1,02 s medido en `03_cu04_iam.md` §3); declarar si cuenta dentro o fuera del umbral.

**RNF-02 (eficiencia del agente).**
- Métrica: CPU % (media y pico) y RSS (MB) del proceso agente.
- Umbral propuesto: CPU media ≤ 2 % de un núcleo en reposo y ≤ 5 % bajo ráfaga; RSS ≤ 100 MB.
- Medición: `psutil.Process(pid).cpu_percent(interval=1)` y `memory_info().rss` a 1 Hz durante 10 min, en tres escenarios: reposo, ráfagas en la carpeta vigilada (hasta el tope del `Debouncer`, 180/min) y API caída con el buffer lleno (el `append` cuenta líneas en cada evento, O(n)).
- Alternativa sin código: Windows Performance Monitor sobre el proceso.

**RNF-03 (autenticación).**
- Métrica: porcentaje de rutas POST/PUT/DELETE con dependencia de auth; objetivo 100 % salvo `/auth/login` (hoy 13 de 14).
- Medición: test que enumera `router.routes` y falla ante una ruta de escritura nueva sin `require_*_key` fuera de una allowlist. Los tests por ruta ya existen (`test_config_auth_y_validacion.py`); falta la enumeración automática.
- Para pasar de Parcial a Implementado: arranque sin contraseñas por defecto y sin fail-open fuera de desarrollo, e identidad individual en el `actor` (M2/M6 de §3).

---

## 6. Contradicciones dentro del propio documento

| # | Textos en conflicto | Propuesta |
|---|---|---|
| C1 | **HU-07** promete "saber quién cambió qué", pero su criterio 2 pide solo "fecha y valores", **RF-17** no menciona actor y **RF-22** (CU-03) sí incluye "actor". | Decidir si el actor entra a RF-17 y al criterio 2, o quitar "quién" de HU-07 (D10, D11). El "quién" de HU-07 quedó resuelto con D10 (texto: "con qué nivel de clave"); D11 ya cubre RF-17. |
| C2 | **RF-06** y **HU-02 c3** dicen "ambos modelos"; el código, el glosario y la config usan OR. | D4, D5. |
| C3 | **HU-05 c2** y **RF-16** piden "la explicación de cada score" por evento; **RF-09**, **RNF-11** y **HU-15** la guardan por día cerrado. | A1 o D6. |
| C4 | **RF-09** dice "cada evento… historial diario (Postgres)": un evento por fila y un historial diario se excluyen. **HU-15 c1** dice "dado un evento evaluado… se persisten", la v4 la había ajustado a "persistencia histórica". | D6; alinear HU-15 c1: "…al cierre del día, la explicación y el motivo del último evento del día se persisten en el historial". |
| C5 | **RF-03** (cobertura parcial = "sin historial suficiente") y **CU-04** (postcondición "historial suficiente") usan "historial" para dos umbrales distintos: 50 eventos para el LSTM y 20 (configurable) para el aprendizaje. Con el umbral por defecto, un usuario sale de aprendizaje y sigue en cobertura parcial. | D1, D18. |
| C6 | **RF-15** habla de "un intervalo mínimo"; **HU-07 c1** dice "intervalo configurado"; **RNF-07** enumera lo que se modifica en runtime y no incluye el debounce, que es env var. | D9. |
| C7 | **RNF-05** exige "no perder eventos" y a la vez define un "buffer local con TTL": el TTL pierde eventos por definición. | D12. |
| C8 | **CU-01 postcondición** ("la mitigación quedó aplicada o registrada como fallida") y flujo 6a ("queda registrado") vs. **RF-10** (confirma a la API; sin registro consultable). | A2 o D7. |
| C9 | **HU-16** y **RF-28** "enriquecer la evaluación / el contexto del evento" vs. **RF-30** ("último valor por usuario… no se persiste por evento") y el hecho de que ningún modelo lee rol ni departamento. | D19. |
| C10 | **RF-12** dice "desde el dashboard"; **RF-13**, **HU-06** y **CU-02 paso 2** prometen definir la cantidad de niveles, pero el dashboard no tiene UI para eso. | D23. |
| C11 | **RNF-12** ("sin componentes hosteados en el endpoint") vs. **RF-01** (el agente corre en el endpoint). | D17. |
| C12 | **RF-24** ("hasta acumular un umbral") vs. **RF-27/HU-13** ("al alcanzar el umbral"): el evento N ya sale de aprendizaje. | D20. |
| C13 | **CU-01** lista RF-28 a RF-30 y HU-16 entre sus requerimientos, pero su flujo principal no tiene un paso de consulta al IAM. | Agregar al paso 4: "…y resuelve rol y departamento desde el IAM (con caché y fail-safe)". |
| C14 | **CU-02 3a** ("la sesión o la clave de administrador no son válidas: la operación se rechaza") vs. **HU-14 c1** ("sin sesión no accedo al dashboard"): la API solo valida la clave; el guard del dashboard es de UI (mira `sessionStorage`). | Aclarar que la sesión es un gate de UI y la API valida la clave. |
| C15 | **Prioridades**: RF-16 "Alta" y RF-06 "Media" sin respaldo (Anexo B). Hallazgos de la verificación afectan a RF-16 y RF-17 en CU-02 con prioridades distintas. | D28. |

---

## 7. Tests faltantes (deduplicados)

Deduplicado contra los tests existentes en HEAD (195 API, 86 agente). "Criterios" cuenta criterios de aceptación de HU, flujos alternos de CU y RF distintos que el test cubriría. Los marcados **manual** no tienen suite posible hoy (el frontend no tiene).

| # | Test | Criterios | Cant. | Estado |
|---|---|---|---|---|
| 1 | `handle_signal` extremo a extremo con cliente falso: señal → enforcement → `POST confirmar-accion`, con fallo de `icacls` (6a) | HU-03 c1, HU-03 c2, CU-01 paso 6, CU-01 6a, RF-10 | 5 | Parcial (`test_confirmacion_estado.py` cubre `_estado_confirmacion` y `_confirmar_accion`, no el flujo) |
| 2 | Buffer: TTL, tope, orden oldest-first, `buffered_at` con reloj real + breaker: sondeo a 300 s y "los eventos nuevos siguen haciendo POST"; retry/backoff de `_request` | HU-01 c2, CU-01 2a, CU-01 2b, RNF-05, RF-02 | 5 | Parcial (solo 4xx y `OSError`; `test_circuit_breaker.py` usa `connect_retry_attempts=0`) |
| 3 | Checklist manual de dashboard: score en la lista, badge de aprendizaje que aparece y desaparece, login y gate, forms de `/umbrales`, auditoría | HU-05 c1, HU-12 c1, HU-13 c1, HU-14 c1, HU-06 c1 | 5 | **manual** |
| 4 | `GET /historial` con `explicacion`/`motivo` y `explicacion=None`; `explicar_features` y `construir_motivo` (top-3, `|z| ≥ 1`, lista vacía); no recalcular tras reentrenar | HU-15 c1, HU-15 c2, RNF-11, RF-09 | 4 | Parcial (un solo caso, `test_historial_scores_explicacion.py`) |
| 5 | Payload por collector real: conjunto exacto de claves por tipo (`file`, `anterior`, `process`, `pid/ip_remota/puerto_remoto`, `agent_id`), sin `cmdline` ni rutas | HU-01 c1, HU-01 c3, RF-01, RNF-08 | 4 | Parcial (contrato con params sintéticos) |
| 6 | `determine_coverage` (`ipaddress`, > 500 000, chunk 49 vs 50) y blend 50/50 vs 100 % IF con `w_iso_efectivo` | RF-03, HU-02 c1, CU-01 paso 3 | 3 | No existe |
| 7 | `_fold_in_closed_day`: primer día, score provisional del mismo día (w ≈ 0,206), cierre de día | RF-04, HU-02 c2, HU-15 c1 | 3 | No existe (el decay puro sí) |
| 8 | `--revert`: argumentos exactos de `icacls`, éxito de resume | HU-04 c1, HU-04 c2, RF-11 | 3 | Parcial (fallo y no-op) |
| 9 | Política nueva aplicada al evento siguiente para **umbrales** y **notificaciones** | HU-06 c1, CU-02 paso 6, RNF-07 | 3 | Parcial (solo acciones) |
| 10 | `POST /eventos` en un nivel que notifica dispara el correo, y `notificar_admin` como `accion_id` no | CU-01 paso 7, RF-08, RF-15 | 3 | Parcial (SMTP simulado a nivel de función) |
| 11 | `authenticate` y `POST /auth/login`: credenciales válidas e inválidas, `STRICT_AUTH` con contraseñas por defecto | HU-14 c1, RNF-03 | 2 | Existe: `api/tests/test_auth_login.py` (21 casos) |
| 12 | `EventoIn`: campo extra, ventana temporal, uid reservado, 413 por `Content-Length` | RNF-09, CU-01 paso 2 | 2 | No existe |
| 13 | Explicación en los eventos recientes | HU-05 c2, RF-16 | 2 | Condicionado a A1 |
| 14 | Keycloak real: uid encontrado, uid sin atributos, Keycloak caído, y latencia del primer evento | HU-16 c1, RF-28 | 2 | **manual**, RVV |
| 15 | `compute_row_hash` puro + verificación de cadena offline sobre filas de ejemplo | RNF-09 | 1 | No existe |
| 16 | `POST /eventos` con piso ausente → 400 (el 400 de `PUT` sin `alto` ya está cubierto) | RF-06 | 1 | Parcial |
| 17 | `manage_agent_key.py` (alta/revocación), `POST /eventos` con agent key, lectura de `SCORING_AGENT_KEY` en el agente | RF-02 | 1 | No existe |

---

## 8. Fuera de alcance (sin desarrollar)

- CU-03: el doc v7.1 dice que la ventana horaria de reentrenamiento "es informativa", pero CLAUDE.md dice que el scheduler la aplica.
- Promoción real de un modelo nuevo sin ejercitar (RF-21).
- Dos APIs contra el mismo Redis con `reentrenamiento_automatico` encendido.
- Infra: la EC2 corre con `IAM_PROVIDER=none` (RF-28 a RF-30 solo se muestran en local); `docker-compose` desactualizado; TLS (RNF-13) depende de la migración a AWS.
- `api/requirements.txt` sin pin de TensorFlow/numpy: el `python` global (numpy 2) rompe los tests de la API; hay que usar `.venv`.
- `.github/workflows/ci.yml` comenta un `INTERNALERROR` que la corrida completa de la suite no reprodujo.
- Hay `.pyc` huérfanos de `test_hybrid_service_5a_ancla_piso` en `api/tests/__pycache__` sin su `.py` (ignorados por git).
