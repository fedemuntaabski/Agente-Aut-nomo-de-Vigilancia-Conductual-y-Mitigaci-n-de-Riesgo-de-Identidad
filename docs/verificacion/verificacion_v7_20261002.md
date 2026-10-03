# Verificación de cumplimiento contra requerimientos v7 (2026-10-02)

## 0. Alcance, fuente y método

- **Fuente sustituida.** El pedido nombraba `docs/requerimientos/requerimientos_v7_1.md`. Ese archivo no existe. Por indicación del autor se usó `docs/requerimientos/Requerimientos_CasosDeUso_HistoriasUsuario_v7.docx` (v7, 28-sep-2026), convertido a texto fuera del repo. Todo lo que sigue es contra v7, no contra una v7.1.
- **Código verificado:** HEAD de `chore/limpieza-ponytail` (`ea791b5`).
- **Fuera de alcance:** CU-03, RF-18 a RF-22, HU-08 a HU-10, RNF-10, RNF-13, `infra/`.
- **En alcance:** RF-01..17 y RF-23..30 (25 RF), RNF-01..09, 11, 12 (11 RNF), 30 criterios Dado/Cuando/Entonces de 13 HU, flujos alternativos de CU-01/02/04.
- **Solo lectura.** No se editó código, tests ni config; no se ejecutó el agente ni enforcement; no se tocó Redis, Postgres, SMTP ni Keycloak. Escritura única: este informe.
- **Cómo se hizo.** Tres subagentes de lectura (agente, scoring/IAM, config/auth/dashboard) abrieron el código en HEAD criterio por criterio. Yo re-abrí en HEAD las líneas decisivas: `scripts/_score_common.py:97`, `routes.py:206-210`, `routes.py:396-399`, `routes.py:510-512`, `agent/main.py:162-166`, `agent/event_buffer.py:38-41`, `config_store.py:130-133`, `_score_common.py:80-82`. El resto del `archivo:línea` viene de los subagentes y no lo re-abrí uno por uno. La auditoría previa (`docs/general/auditoria_requerimientos_v7_20260928.md`, contra `556c6b8`) se usó solo como pista.
- **Sondas ejecutadas** (en memoria, `SCORING_FAKE_REDIS=1`, sin servicios): `assign_nivel_con_piso`, `apply_temporal_decay`, `_validate_umbrales` y `PUT` de reentrenamiento, notificaciones y aprendizaje con `TestClient`. Las sondas dan evidencia de nivel (a) reforzado, no (b) ni (c).

### Tests (nivel b)

`pytest api/tests agent/tests` con entorno aislado: **115 passed** (agente 60, API 55), 0 failed, 18.9 s. Árbol de tests sin cambios.

| Archivo | Tests |
|---|---|
| agent: test_circuit_breaker / collectors_snapshot / config_demo_root / enforcement_revert / event_buffer_4xx / process_filter | 6 / 13 / 4 / 8 / 13 / 14 |
| api: test_config_umbrales_put / deploy_flags / drift_service / health_ready / historial_scores_explicacion / hybrid_service_backdated / iam_providers / iam_service / reentrenamiento_backup / reload_artifacts_endpoint | 7 / 8 / 5 / 3 / 1 / 1 / 15 / 5 / 6 / 4 |

**No se corrió** `scripts/run_regression_test.py` (~58 min). Su evidencia se cita desde docs como nivel (c). Según `sesion_fix_auditoria_v7_20260928.md:414` hoy sale en FALLO por 6 discrepancias atribuidas al blend personal (Fase 2a), así que no sirve de gate.

Escala de evidencia: (a) el código existe; (b) un test lo ejercita; (c) hay log o doc de sesión en vivo.

---

## 1. Resumen ejecutivo

| | Cumple | Parcial | No cumple | No verificable | Total |
|---|---|---|---|---|---|
| RF en alcance | 14 | 11 | 0 | 0 | 25 |
| RNF en alcance | 4 | 6 | 0 | 1 | 11 |
| Criterios de HU | 22 | 7 | 1 | 0 | 30 |

La v7 declara 24 de los 25 RF en alcance como Implementado y uno (RF-02) como Parcial. Mi recuento da 14 Cumple y 11 Parcial. Para los RNF en alcance, la v7 declara 6 Implementado (RNF-04, 05, 07, 08, 09, 12), 4 Parcial (RNF-02, 03, 06, 11) y 1 No verificable (RNF-01); mi recuento da 4 Cumple, 6 Parcial y 1 No verificable (bajan RNF-05 y RNF-09).

### Qué falta de verdad (CÓDIGO INCUMPLE: el requerimiento es correcto y el código no llega)

1. **HU-04 c3 / RNF-06.** No existe ningún mensaje de "no reversible" para un proceso terminado, ni en agente, ni en API, ni en frontend. `--revert` sale con exit 0 en silencio. Único veredicto **No cumple**.
2. **RF-10 / HU-03 c2.** `POST /usuarios/{uid}/confirmar-accion` exige `require_admin_key` (`routes.py:206-210`). Un agente con key individual recibe 403, se pierde la confirmación (sin retry ni buffer) y el log dice "credencial revocada" (engañoso). Además `_estado_confirmacion` (`main.py:162-166`) devuelve "fallido" cada vez que la lista de acciones está vacía, y eso pisa un "ejecutado" previo. Ningún endpoint ni vista expone `last_confirmacion_*`. No hay test.
3. **RNF-05 / CU-01 2a, 2b.** "No perder eventos ni detenerse" no se sostiene: hay descartes por diseño (TTL 3 h, tope 20000 que descarta el evento nuevo, 4xx definitivos, Debouncer) y `append_event` no captura `OSError` (`event_buffer.py:38-41`), así que un disco lleno o un permiso denegado tumba el loop. `flush_pending` tampoco captura. Con el breaker abierto, `handle_signal` sigue enviando cada evento nuevo contra la key muerta; el "sondeo" solo cubre el flush.
4. **RF-17 / HU-07 c2 / postcondición de CU-02.** La auditoría la escribe el frontend (`auditLog.ts:30-39`), no la API. Un `PUT` directo no queda auditado, `PUT /config/eventos` nunca se audita, no hay número de versión, y el `actor` es un hash FNV de la key.
5. **CU-02 4a.** `PUT /config/reentrenamiento` escribe `periodo_dias` y el flag antes de validar `ventana_horaria` (`routes.py:396-399`). `PUT /config/notificaciones` escribe `emails_admin` antes de validar `notif_niveles` (`routes.py:510-512`). Reproducido con sonda: responden 400 y la política ya cambió. El caso de notificaciones está aceptado en `parte_a_historial_y_parte_b_notif_independiente.md:90-95`; el de reentrenamiento no aparece documentado.
6. **RF-13.** El dashboard no puede agregar ni quitar niveles (`ThresholdsForm.tsx:63-73` itera sobre los existentes). El alta exige `PUT` directo, admitido en `rf13_implementacion_alcance_a_20260827.md:141-145`. CU-02 y HU-06 piden hacerlo desde el dashboard.
7. **RF-16 / HU-05 c1.** El listado de usuarios no muestra el score numérico (`UsersListPage.tsx:78-83`); solo el detalle lo hace. **HU-05 c2:** no hay explicación por evento reciente (`EventoRecienteItem`, `schemas.py:156-168`); la explicación aparece una sola vez, para el score actual.
8. **RF-01 / HU-01 c1.** El texto promete "accesos a archivos" y "conexiones de red". El agente no captura lecturas y la red se limita por defecto a procesos marcados. Se resuelve implementando o acotando el texto: es decisión del autor, por eso lo dejo como CÓDIGO INCUMPLE con esa salvedad.

### Qué está desactualizado en el doc (DOC DESACTUALIZADO: el código es lo decidido y la v7 dice otra cosa)

1. **RF-06 / HU-02 c3.** La v7 dice piso "cuando **ambos** modelos corroboran". El código aplica el piso si **cualquiera** marca anomalía (`_score_common.py:97`: `if not (is_anomaly_iso or is_anomaly_lstm_user)`). Coincide con `config_score_hibrido.json` (`regla_piso.condicion`: "…OR…"), el glosario y CLAUDE.md. Sonda: (0,0)→bajo, (1,0)→alto, (0,1)→alto, (1,1)→alto. En cobertura parcial solo ISO puede disparar el piso. Si el autor quisiera "ambos", pasaría a CÓDIGO INCUMPLE.
2. **RF-09.** La v7 dice que cada evento queda registrado con score, nivel, acción y explicación en Redis y Postgres. El código guarda un snapshot `last_*` en Redis más una lista acotada sin explicación; Postgres tiene `eventos_crudos` (payload, sin score) y una fila de `historial_scores` por día cerrado con la explicación del último evento del día. Es el diseño de CLAUDE.md ("Postgres es un mirror de solo agregados diarios"). Mismo problema en **HU-15 c1**.
3. **RF-28.** La v7 menciona un stub de Azure AD que se eliminó en `d40e059`, y no menciona el default `IAM_PROVIDER=none` ni el caché de fallas de 60 s.
4. **RF-30.** El contexto IAM se guarda como `last_role`/`last_department` del usuario y se pisa en cada evento. No queda asociado a cada evento (no está en la lista de recientes, ni en `historial_scores`, ni en `eventos_crudos`).
5. **RF-03.** El modo parcial es "Isolation Forest mezclado con el baseline personal" (`W_PERSONAL_MAX=0.7`, `hybrid_service.py:330-335`), no IF puro, y hay un caso `sin_score`.
6. **RF-26 / HU-13.** La API calcula `en_aprendizaje` con `es_evento_sensible` del último evento (`routes.py:334-337`). Un usuario con `total_events < umbral` y último evento `file_*` aparece sin badge hasta el siguiente evento no sensible: el indicador parpadea. Es una decisión documentada en el glosario, pero la v7 no la dice.
7. **RNF-09.** "Validación estricta de esquema" sobre-promete: `EventoIn` no declara `extra="forbid"`, `params`/`location` son dict libres y el límite de 256 KB depende del header `Content-Length`.

### Defectos que ningún doc declara

- **Techo 100.0 en umbrales.** `_validate_umbrales` (`config_store.py:132`) rechaza techo `<100.0` pero acepta `100.0` exacto; entonces un score de exactamente 100.0 hace que `assign_nivel` levante `ValueError` (`_score_common.py:82`) y `POST /eventos` responda 400. El default `100.0001` lo evita. También acepta techos `>100`.
- **Decaimiento con `delta_days < 0`** produce scores fuera de [0,100] (sonda: ancla 90, hoy 10, -3 días da 170). Hueco preexistente listado en CLAUDE.md, alcanzable por API directa.
- **`flush_pending` descarta el veredicto** de los eventos reenviados: lo bufferizado se puntúa pero nunca dispara enforcement.
- **`--revert` no llama `AgentConfig.validate()`**, así que no aplica la guarda de DEMO_ROOT; `AGENT_DEMO_ROOT` puede apuntar a cualquier ruta absoluta con solo un warning.
- **Fallback nivel→acción en el agente** (`enforcement.py:63-65`): lógica de negocio en el PEP, con los 4 nombres de nivel fijos y mapeo viejo. Solo corre si falta `accion_id`.
- **CLAUDE.md dice "No hay CI configurado"**, pero existe `.github/workflows/ci.yml`. Y dice 49 tests en `api/tests/`; hay 55.

---

## 2. Requerimientos funcionales

| ID | v7 dice | Veredicto | Nivel | Evidencia principal | Clasificación |
|---|---|---|---|---|---|
| RF-01 | Implementado | **Parcial** | a, b parcial, c | Colectores `agent/collectors.py:117-464`; lecturas no capturadas (`:33-34`); red solo de procesos marcados por defecto (`config.py:155-157`). Tests: `test_collectors_snapshot.py` (procesos, apps, red); FileSystemCollector sin tests. Vivo: `sesiones_35.md:107-117`. Segundo plano vía tarea programada, sin evidencia en vivo. | CÓDIGO INCUMPLE (alcance del texto) |
| RF-02 | Parcial — sin TLS | **Parcial** | a, b parcial, c parcial | Key por agente: `auth.py:100-126`; agente cae a admin key (`config.py:187-189`); `http://` plano (`config.py:52`); buffer `event_buffer.py:24-41`. Tests: `test_event_buffer_4xx.py`, `test_circuit_breaker.py`; sin test de `require_agent_key`. Vivo: `resiliencia_agente_api_implementacion_20260828.md:65`; e2e con key revocada pendiente. | Coincide |
| RF-03 | Implementado | **Cumple** | a, c parcial | `hybrid_service.py:356-364`, `coverage.py:26-33`. Sin test unitario; regresión en FALLO por diseño. | DOC DESACTUALIZADO (blend personal, `sin_score`) |
| RF-04 | Implementado | **Cumple** | a, c parcial | `hybrid_service.py:181-189,271-285,368-371`, `_score_common.py:55-75`, vida media 3.0 días. Sonda: gaps 1/3/10/30 días dan 73.5/50.0/17.9/10.08. Defecto con `delta_days<0` (170). | Coincide |
| RF-05 | Implementado | **Cumple** | a, b parcial, c | `_score_common.py:78-82`, `config_store.py:64`. Defecto de borde 100.0. Vivo: `accion1_excepcion_recurso_y_ruido_fondo.md:78-84`. | Coincide |
| RF-06 | Implementado | **Parcial** | a | `_score_common.py:97` (OR). Sin test ni observación en vivo de piso elevando el nivel (`xai_campos_adicionales_implementacion.md:106-112`). | DOC DESACTUALIZADO |
| RF-07 | Implementado | **Cumple** | a, b parcial, c | `hybrid_service.py:379-384,412`; test `test_evento_en_nivel_sin_accion_usa_alertar_y_no_devuelve_400`. Riesgo `ACCIONES_DEFAULT` aceptado en CLAUDE.md. | Coincide |
| RF-08 | Implementado | **Cumple** | a, b parcial, c parcial | `config_store.py:137` (6 ids), `PUT /config/acciones`. `catalogo_acciones.py`: "4/6 confirmadas en vivo". `notificar_admin` es no-op en el agente. | Coincide |
| RF-09 | Implementado | **Parcial** | a, b parcial, c parcial | Redis `hybrid_service.py:397-403,426-433`; Postgres `history_store.py:61-105,403-425`. Test `test_historial_scores_explicacion.py` (espía, no Postgres real). Migración 009 sin registro de aplicación a Supabase real. | DOC DESACTUALIZADO |
| RF-10 | Implementado | **Parcial** | a, c obsoleta | `main.py:169-184,229-234`, `routes.py:206-210`, `auth.py:129-141`, `config.py:187-189`. Sin tests. Vivo solo anterior al tier agente (`guion_demo_50porciento_1.md:46-47`). | CÓDIGO INCUMPLE |
| RF-11 | Implementado | **Cumple** | a, b parcial, c carpeta | `enforcement.py:181-204,339-388`, `main.py:315-331`. Tests solo de fallo y exit codes (`test_enforcement_revert.py`). Vivo: `guion_demo_50porciento_1.md:49`. Reanudación sin evidencia en vivo. Reversión solo por CLI local. | Coincide |
| RF-12 | Implementado | **Cumple** | a, c parcial | `config_store.py:111-133`, `routes.py:351-364`. Sonda: solape→400 con mensaje específico. Ningún test cubre solape, huecos ni primer=0. | Coincide |
| RF-13 | Implementado (alcance A) | **Parcial** | a, b parcial, c | API valida 3–6 y exige `acciones`+`notif_niveles` en el mismo `MSET` (`config_store.py:70-96`); tests `test_config_umbrales_put.py:55-108`. Sin UI de alta/baja. Sin test de <3 / >6. | CÓDIGO INCUMPLE (UI) |
| RF-14 | Implementado | **Cumple** | a, b parcial | `config_store.py:167-179`, `hybrid_service.py:100-111`; tests `:73-86,110-129`. Sin test de `PUT /config/acciones` directo. | Coincide |
| RF-15 | Implementado | **Cumple** | a, c | `hybrid_service.py:441-448`, `notifications.py:45,292-294,301-344`. Intervalo solo por env (`NOTIF_COOLDOWN_SEC`, 600 s). Sin tests. Vivo: `fix_notificar_admin_smtp.md:82-90`; llegada real del mail "pendiente de confirmación del autor" (`:97,104-108`). | Coincide |
| RF-16 | Implementado | **Parcial** | a | `UsersListPage.tsx:78-83` sin score; detalle `UserDetailPage.tsx:93-168`. Sin tests (el frontend no tiene suite). | CÓDIGO INCUMPLE (menor) |
| RF-17 | Implementado | **Parcial** | a | `auditLog.ts:30-39`, `routes.py:518-541`, `sql/002`. Sin tests. | CÓDIGO INCUMPLE |
| RF-23 | Implementado | **Cumple** | a, c | `redis_state.py:383-386,480-515`. Sin test dedicado. Vivo: `accion1_excepcion_recurso_y_ruido_fondo.md:78-84`. | Coincide |
| RF-24 | Implementado | **Cumple** | a, c | `config_store.py:311-333`, `routes.py:491-500`. Ningún test menciona `umbral_aprendizaje`. Vivo: `cierre_rf24_25_umbral_aprendizaje_20260909.md:78-81`. | Coincide |
| RF-25 | Implementado | **Cumple** | a, c | `hybrid_service.py:171,373-384`. Sin tests. Vivo: `accion1_excepcion_recurso_y_ruido_fondo.md:78-84`. | Coincide |
| RF-26 | Implementado | **Parcial** | a, c parcial | API `routes.py:317-341`; frontend `LearningProgressBadge.tsx:10-17`. Parpadeo con eventos sensibles. | DOC DESACTUALIZADO |
| RF-27 | Implementado | **Cumple** | a, c parcial | `redis_state.py:265-277`, `hybrid_service.py:246,392-394`. Sin tests. | Coincide |
| RF-28 | Implementado — Keycloak sin validación en vivo | **Parcial** | a, b | `iam_providers.py:38-189`; `test_iam_providers.py` (15). Keycloak sin validación en vivo (`hu16_iam_adapter_keycloak.md:51`). | DOC DESACTUALIZADO |
| RF-29 | Implementado | **Cumple** | a, b, c (mock) | `iam_service.py:41-42,64-80`; `test_iam_service.py` (5). Ningún test fija el TTL de 1800 s ni `POST /eventos` con IAM caído. Vivo: `hu_iam_mock_role_department.md:23`. | Coincide |
| RF-30 | Implementado | **Parcial** | a, c | `hybrid_service.py:460-467`, `routes.py:201-202`. Sin tests. | DOC DESACTUALIZADO |

## 3. Requerimientos no funcionales

| ID | v7 dice | Veredicto | Nivel | Evidencia principal | Clasificación |
|---|---|---|---|---|---|
| RNF-01 | No verificable | **No verificable** | a (instrumento), c vieja | `hybrid_service.py:53-74`, `/health/metrics` (`routes.py:628-636`). Sin umbral numérico; ≈3119 ms antes del fix `127.0.0.1` (`profiling_cprofile_pipeline_real_20260909.md:13`); sin medición posterior. Falta: definir umbral (p95) y medir N≥100 eventos con IAM `none`. | Coincide |
| RNF-02 | Parcial | **Parcial** | a | Un `process_iter` por ciclo (`main.py:243,286`), Debouncer. Sin medición de CPU/RAM. `append_event` recorre todo el archivo en cada evento bufferizado (`event_buffer.py:28-31`). | Coincide |
| RNF-03 | Parcial — login fijo | **Parcial** | a, b muy parcial, c | `require_admin_key` en todo lo que muta (`routes.py:206,230,237,259,351,372,390,409,474,491,508,518`); login `auth.py:144-172` con contraseñas por defecto iguales al usuario; gate de UI solo de cliente (`App.tsx:87-90`); fail-open sin keys. Test solo sobre `/admin/reload-artifacts` (`test_reload_artifacts_endpoint.py:34-43`). Vivo: `cierre_rf24_25_umbral_aprendizaje_20260909.md:81-83`. | Coincide |
| RNF-04 | Implementado | **Cumple** | a, c | El agente despacha por `accion_id` (`enforcement.py:147-161`). Salvedad: fallback local nivel→acción (`:63-65`). Vivo: `sesiones_35.md:107-111`. | Coincide, con salvedad |
| RNF-05 | Implementado | **Parcial** | a, b parcial, c | Ver Resumen punto 3. Tests: `test_circuit_breaker.py`, `test_event_buffer_4xx.py`; sin tests de TTL, tope, `OSError` ni orden. Vivo: `resiliencia_agente_api_implementacion_20260828.md:65-71`; breaker probado contra stub, no contra la API real. | CÓDIGO INCUMPLE |
| RNF-06 | Parcial | **Parcial** | a, b parcial, c carpeta | `terminar_procesos` irreversible (`enforcement.py:251-255`). Falta el aviso (HU-04 c3). | Coincide |
| RNF-07 | Implementado | **Cumple** | a, c | Todo se lee de Redis por evento (`hybrid_service.py:105,246,373,441`). Fuera de runtime: `NOTIF_COOLDOWN_SEC`, `w_iso`, regla de piso, SMTP, `IAM_PROVIDER`. Vivo: `rf24_25_umbral_aprendizaje_configurable.md:104-106`. | Coincide |
| RNF-08 | Implementado | **Cumple** | a | Payload `collectors.py:484-498`; nunca se abre un archivo (`:144-152`); `agent/requirements.txt` sin captura. Sin test del payload. Viajan nombres de archivo y proceso e IP:puerto (metadatos). | Coincide |
| RNF-09 | Implementado | **Parcial** | hash chain a, c; esquema a, c | Trigger `sql/007`, verificado en vivo (`hash_chain_eventos_crudos_implementacion.md:151-200`); sin pytest ni prueba de detección de fila alterada. Esquema `schemas.py:20-68` sin `extra="forbid"`. | DOC DESACTUALIZADO |
| RNF-11 | Parcial | **Parcial** | a, b parcial, c parcial | `explainability.py:35-52` (z-score ISO top-3); sin XAI LSTM; la explicación ignora el blend personal. `test_historial_scores_explicacion.py`. | Coincide |
| RNF-12 | Implementado | **Cumple** | a, c parcial | `python -m agent.main`, deps `requests`/`psutil`/`python-dotenv`. Windows-only (`icacls`). Tarea programada sin evidencia en vivo. | Coincide |

## 4. Historias de usuario: criterios Dado/Cuando/Entonces

| HU / criterio | Veredicto | Nivel | Evidencia | Clasificación |
|---|---|---|---|---|
| HU-01 c1 (evento con uid, tipo, timestamp llega a la API) | Parcial | a, c | `collectors.py:484-498`; vivo `sesiones_35.md:107-117`. Lecturas de archivo no capturadas. | CÓDIGO INCUMPLE (alcance) |
| HU-01 c2 (API caída → buffer → reenvío) | Cumple | a, b, c | `event_buffer.py:24-124`; test `test_auth_transitorios_y_red_siguen_bufferizandose`. Pérdidas acotadas (RNF-05). | — |
| HU-01 c3 (sin contenido, capturas ni teclas) | Cumple | a | `collectors.py:144-152,484-498`. Sin test. | — |
| HU-02 c1 (score 0–100 y nivel de umbrales vigentes) | Cumple, con defecto de borde | a, c | Defectos: techo 100.0 y `delta_days<0`. | — |
| HU-02 c2 (decaimiento tras inactividad) | Cumple | a, c parcial | Decae por delta de días entre fechas con actividad, al cerrar el día y en cada evento. Sin test; la regresión hoy falla. | — |
| HU-02 c3 (ambos marcan → piso) | Cumple en el literal | a | Piso real por OR; "ambos" es subconjunto. Sin test ni observación en vivo. | DOC DESACTUALIZADO (RF-06) |
| HU-03 c1 (terminar_y_denegar) | Cumple en alcance de diseño | a, b parcial, c | `enforcement.py:154-155`; vivo `sesiones_35.md:108-111`. Mata procesos con marcador (`demo_exfil`) en cmdline, no "el proceso" del evento. Sin test del despacho. | — |
| HU-03 c2 (agente confirma) | Parcial | a, c obsoleta | Ver RF-10. | CÓDIGO INCUMPLE |
| HU-03 c3 (sin nuevo login) | Cumple por ausencia | a | El agente no toca sesión (sin logoff, bloqueo ni MFA). Sin test ni verificación en vivo explícita. | — |
| HU-04 c1 (carpeta denegada → restituye) | Cumple | a, b parcial, c | `enforcement.py:181-204`; vivo `guion_demo_50porciento_1.md:49`. Sin test del camino de éxito. `/remove:d` quita cualquier denegación del usuario sobre el árbol. | — |
| HU-04 c2 (proceso suspendido → reanuda) | Cumple | a | `enforcement.py:339-388`. Sin test de éxito ni evidencia en vivo. | — |
| HU-04 c3 (proceso terminado → informa no reversible) | **No cumple** | — | Sin mensaje en ningún componente; no se persiste qué se terminó. | CÓDIGO INCUMPLE |
| HU-05 c1 (usuario con score, nivel, aprendizaje) | Parcial | a | Listado sin score. | CÓDIGO INCUMPLE |
| HU-05 c2 (detalle con explicación de cada score) | Parcial | a | Sin explicación por evento. | CÓDIGO INCUMPLE |
| HU-06 c1 (umbrales nuevos aplican a eventos siguientes) | Cumple | a, c | `hybrid_service.py:373`; `rf13_implementacion_alcance_a_20260827.md:81-86`. El test solo verifica persistencia. | — |
| HU-06 c2 (rechazo con mensaje específico) | Cumple | a, b parcial, c | Mensajes específicos para solape, <3/>6 (422), acción inexistente. Sin test de solape ni de 2/7 niveles. | — |
| HU-07 c1 (correo con score, nivel, eventos; máx. uno por intervalo) | Cumple | a, c | `notifications.py:292-359`. Intervalo solo por env. Sin tests. Entrega real no confirmada. | — |
| HU-07 c2 (cambio registrado con fecha y valores) | Parcial | a | Solo cambios hechos desde el dashboard. | CÓDIGO INCUMPLE |
| HU-11 c1 (uid nuevo → estado en aprendizaje) | Cumple | a, c | Salvedad: si el primer evento es sensible, se informa `en_aprendizaje=false`. | — |
| HU-11 c2 (acción atenuada, nivel no cambia) | Cumple | a, c | `hybrid_service.py:373-384`. Sin test. | — |
| HU-11 c3 (recurso sensible → política normal) | Cumple | a, c | `hybrid_service.py:171,379-381`. Alcance = 4 tipos `file_*`. | — |
| HU-12 c1 (indicador de eventos sobre umbral) | Cumple, con parpadeo | a, c débil | `LearningProgressBadge.tsx:10-17`. | — |
| HU-12 c2 (umbral 1–1000 aplica desde el evento siguiente) | Cumple | a, c | `config_store.py:328-333`; sonda 0→400, 1001→400, 1000→200. Sin test. | — |
| HU-13 c1 (alcanza umbral → monitoreo normal, indicador desaparece) | Cumple | a | On-read, sin job. También desaparece antes de tiempo con evento sensible. | — |
| HU-14 c1 (sin login no accedo) | Parcial | a | Gate solo de cliente; la protección real es la API key; `VITE_SCORING_ADMIN_KEY` puede quedar en el bundle; fail-open sin keys. | Coincide con RNF-03 |
| HU-14 c2 (config sin clave admin se rechaza) | Cumple, condicionado a `SCORING_ADMIN_KEY` | a, b parcial, c | `auth.py:129-141`. Sin test sobre `/config/*`. | — |
| HU-15 c1 (explicación y motivo en el historial) | Parcial | a, b | Solo el último evento de cada día cerrado. | DOC DESACTUALIZADO |
| HU-15 c2 (no se recalculan tras reentrenar) | Cumple | a | Ningún código toca filas de `historial_scores` salvo `write_closed_day`/`delete_historial`. Sin test post-reload. | — |
| HU-16 c1 (consulta rol y departamento y cachea) | Cumple | b, c (mock) | `test_cache_miss_llama_al_provider_y_cachea`. Con el default `none` no se ejerce. Keycloak sin validación en vivo. | — |
| HU-16 c2 (IAM caído → evento se evalúa igual) | Cumple | b, c (mock) | `test_provider_levanta_excepcion_devuelve_none_none_sin_propagar`. Test a nivel de servicio, no de `POST /eventos`. | — |

## 5. Flujos alternativos de CU

| Flujo | Veredicto | Evidencia | Clasificación |
|---|---|---|---|
| CU-01 2a (API caída: buffer y reintento) | Parcial | Igual que HU-01 c2 y RNF-05. | CÓDIGO INCUMPLE |
| CU-01 2b (clave rechazada: breaker y sondeo) | Parcial | `api_client.py:116-137`, `main.py:279-281`. `handle_signal` ignora el breaker. Tests `test_circuit_breaker.py` a nivel de cliente; el gate de `main.py` sin test. | CÓDIGO INCUMPLE (parcial) |
| CU-01 3a (usuario nuevo → CU-04) | Cumple | Sin bifurcación en `process_event`. | — |
| CU-01 6a (acción falla en SO: informa y registra) | Parcial | Log local sí; informe a API con estado inferido y 403 con key de agente; no consultable. | CÓDIGO INCUMPLE |
| CU-02 3a (sesión o clave inválida → rechazo) | Cumple, condicionado a `SCORING_ADMIN_KEY` | `auth.py:129-141`. | — |
| CU-02 4a (inválida → rechazo y política sin cambios) | Parcial | Atómico en umbrales, acciones, aprendizaje y eventos; no atómico en reentrenamiento y notificaciones. | CÓDIGO INCUMPLE |
| CU-02 postcondición (activa sin reiniciar y auditada) | Parcial | Activa: cumple. Auditada: solo desde el dashboard. | CÓDIGO INCUMPLE |
| CU-04 2a (admin cambia umbral: aplica al evento siguiente) | Cumple | `hybrid_service.py:246`. El efecto sobre un evento siguiente no se observó en vivo. | — |
| CU-04 3a (recurso sensible: política normal) | Cumple | Igual que HU-11 c3. | — |

## 6. Tests faltantes (hallazgos)

No escribí ninguno.

- **Scoring:** `assign_nivel_con_piso` (fija el OR); decaimiento con gap y con `delta_days<=0`; borde 100.0; aprendizaje (umbral, atenuación, evento sensible, flag estable); `PUT /config/aprendizaje` 0/1/1000/1001; `POST /eventos` con IAM caído; TTL de 1800 s; `EventoIn` y 413; trigger de hash chain con detección de fila alterada; HU-15 c2 post-`reload_artifacts`; un test rápido de decaimiento y piso con datos sintéticos que reemplace a la regresión de 58 min como gate.
- **Config/auth:** solape, hueco, primer≠0, <3/>6 en umbrales; `PUT /config/acciones` directo; `PUT /config/reentrenamiento` con ventana inválida (hoy fallaría) y `PUT /config/notificaciones` con `notif_niveles` inválido (hoy fallaría); `require_admin_key` sobre cada `PUT/POST /config/*`, fail-open y 503 estricto; login; notificaciones con `smtplib` mockeado (cuerpo y cooldown).
- **Agente:** `EventFactory.build` (claves y ausencia de contenido); `_confirmar_accion`/`_estado_confirmacion`; `confirmar-accion` con agent key; `require_agent_key`; `Enforcer._apply_accion` y `_do_deny`; camino de éxito de `revert()` y `resume_suspended_processes()`; `protected_path` fuera de DEMO_ROOT y `--revert` sin `validate()`; buffer (TTL, tope, `OSError`, orden); loop con breaker abierto; `Debouncer` y `FileSystemCollector`.

## 7. No verificable y pendientes en vivo

- **RNF-01:** falta umbral numérico y medición posterior al fix de `127.0.0.1`.
- **Keycloak (RF-28):** sin corrida en vivo (`hu16_iam_adapter_keycloak.md:51`).
- **Hash chain hoy (RNF-09):** la última verificación documentada es de agosto; `verify_hash_chain.py` contra Supabase hoy requiere ejecución con credenciales. Tampoco hay registro de que `sql/009` se aplicara a Supabase real.
- **Piso (RF-06):** nunca se observó `regla_piso_aplicada=true` en vivo.
- **Key de agente revocada de punta a punta:** breaker y sondeo con la API real (`agent_key_storage_implementacion_20260828.md:150-170`).
- **`suspender_proceso` real y reanudación:** solo hay corrida dry-run.
- **Llegada real del correo (RF-15)** y **tarea programada en segundo plano (RF-01, RNF-12):** sin confirmación.
- **Regresión de scoring:** no se corrió; está en FALLO por diseño desde Fase 2a.

## 8. Contraste con la auditoría del 28-sep

Resueltos desde entonces (código en HEAD y test): `PUT /config/umbrales` ya no deja `acciones`/`notif_niveles` desalineados; 4xx definitivos ya no bloquean el buffer; backup y restauración de artefactos tras rechazo; `IAM_PROVIDER=none` por defecto y caché de fallas de 60 s.

Siguen abiertos: auditoría del lado cliente (RF-17), tier de `confirmar-accion` (RF-10), contexto IAM por evento (RF-30), mensaje de HU-04 c3, solapamiento OR/AND del piso.

Refutado: la auditoría decía que el listado muestra el score (`UsersListPage.tsx`). No lo muestra.

## 9. Incidente durante la verificación

Al cerrar, `git status` mostró `.github/workflows/ci.yml` **modificado**; el estado inicial de la sesión estaba limpio. El archivo cambió a las 21:34:14 del 2-oct (hora local) mientras corrían los subagentes. El diff agrega `--ignore=api/tests/test_config_umbrales_put.py` y cambia "4 archivos ignorados" por "5". **Yo no lo edité**, y a los subagentes les pedí solo lectura. No sé quién lo hizo (puede ser una edición tuya en paralelo). No lo revertí. Revisalo: si no fue tuyo, lo hizo uno de los subagentes y esta verificación dejó de ser estrictamente de solo lectura.

Además, `docs/verificacion/` (este informe) queda sin trackear, como pediste.
