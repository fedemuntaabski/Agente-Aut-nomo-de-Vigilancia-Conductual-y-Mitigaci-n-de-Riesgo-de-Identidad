# Verificación cap. 9 contra el código (e75/entrega)

Solo lectura. Código congelado desde `a2d1f8a`. Rutas relativas a `api/app/scoring/` salvo indicación.

## Tabla resumen

| Punto | Estado | Valor real | archivo:línea |
|---|---|---|---|
| A1 endpoints con admin key en tier agente | ✓ | 2: `POST /eventos`, `POST /usuarios/{uid}/confirmar-accion` | `routes.py:193-194`, `:278-283` |
| A2 admin key saltea control de identidad | **Sí** | `require_agent_key` devuelve `None`; `autorizar_agente` retorna sin validar | `auth.py:172-174`, `:203-204` |
| A3 modo estricto / config que lo deshabilite | No cambia | Estricto solo afecta el caso sin admin ni agent keys (503) | `auth.py:179-188` |
| A4 test | Parcial | Cubierto confirmar-accion; no `POST /eventos` por HTTP | `test_auth_agente.py:104-105` |
| B1 estado en historial tras fallo | "pipeline en curso…" | Lo escribe `correr_reentrenamiento` | `reentrenamiento_scheduler.py:113-121` |
| B2 período desde | Fin del intento fallido | Sin reintento anticipado (salvo si no se escribió fila) | `:253-254`, `:176` |
| B3 coincide con cap. 4 | ✗ | Texto distinto; período sí se reinicia | — |
| C1 31 endpoints / 4 niveles | ✗ | **32** (4 público, 15 consulta, 11 admin, 2 agente) | `routes.py` |
| C2 operador 403; token 8 h; logout | ✓ | | `auth.py:239-241`, `:100`, `:135` |
| C3 `--revert` restituye y reanuda | ✓ | | `agent/main.py:331-338` |
| C4 regla de piso | ✓ (matiz) | LSTM solo con cobertura completa | `_score_common.py:129-138` |
| C5 ventana 90 d / +5 min; dedup 6 h | ✓ (matiz) | Desactivable con `SCORING_DISABLE_TIME_WINDOW=1` | `schemas.py:17-18,42-47`; `dedup_service.py:26` |
| C6 buffer 3 h / 20 000; breaker 5 min | ✓ | umbral 3 consecutivos de 401/403 | `agent/config.py:134,139,147,152` |
| C7 decay 3 d al cerrar el día | ✓ parcial | También provisorio en cada evento | `hybrid_service.py:285-289`, `:382-385` |
| C8 correo 10 min; IAM 30 min | ✓ | | `notifications.py:58`; `iam_service.py:41` |
| C9 aprendizaje | ✓ | 20 / 1–1000 / `file_*` no se atenúan | `config_store.py:315-317`; `hybrid_service.py:175-182` |
| C10 Gemini | ✓ (matiz) | 1 reintento corto por 429 antes de cambiar de modelo | `notifications.py:65-72,253,269` |
| C11 IP y volumen alto sin puntaje | ✓ | `ipaddress` o `total_events > 500 000` | `coverage.py:8-9` |
| C12 dashboard 2 s, 8 pantallas | ✓ | | `queryConfig.ts:1`; `App.tsx:99-118` |
| C13 planificador off en la nube | ✓ | | `infra/user_data.sh.tftpl:107-110` |
| C13 versión anterior al gate | no verificable | Sin commit/tag fijado ni evidencia en `docs/verificacion` | — |

## A. Clave de administración en el nivel agente

**A1.** Solo dos endpoints usan `require_agent_key`:

```python
# routes.py:193-194
@router.post("/eventos", response_model=EventoScoreOut)
def post_evento(evento: EventoIn, agente: dict | None = Depends(require_agent_key)) -> EventoScoreOut:
# routes.py:278-283
@router.post("/usuarios/{uid}/confirmar-accion", response_model=ConfirmarAccionOut)
def confirmar_accion(uid, confirmacion, agente: dict | None = Depends(require_agent_key))
```

Ambos aceptan la admin key (`auth.py:172-174`):

```python
admin = _configured("SCORING_ADMIN_KEY")
if admin and x_api_key and hmac.compare_digest(x_api_key, admin):
    return None
```

`POST /usuarios/{uid}/reset` (el otro que usa el agente) está en `require_admin_key` (`routes.py:306`); no es tier agente.

**A2. Sí, se saltea.** `require_agent_key` devuelve `None` con la admin key, y la validación cruzada corta con `None`:

```python
# auth.py:203-204
if entrada is None:
    return
```

Se llama en `routes.py:201` (`autorizar_agente(agente, evento.uid, evento.params.get("agent_id"))`) y `routes.py:291` (`autorizar_agente(agente, uid)`). Con la admin key se puede enviar eventos o confirmar acciones de cualquier `uid` y con cualquier `agent_id` (o sin él), sin 403. El fail-open (sin admin ni agent keys provisionadas) también devuelve `None` (`auth.py:179-189`).

**A3.** `SCORING_STRICT_AUTH=1` solo entra en la rama `admin is None and not agent_key_configurada()` (503, `auth.py:179-188`). Con admin configurada, el bypass sigue igual. No hay ninguna configuración que lo deshabilite en el nivel agente; la única forma de no tener bypass es no definir `SCORING_ADMIN_KEY` (entonces, con agent keys provisionadas, rige 401). Del lado agente: sin `SCORING_AGENT_KEY` no arranca salvo `--allow-admin-key`, aceptado solo con la API en loopback (`agent/config.py:235-248`).

**A4.** Pruebas:
- `test_auth_agente.py:77-78` `test_confirmar_accion_sigue_aceptando_key_de_admin`.
- `test_auth_agente.py:104-105` `test_confirmar_accion_de_uid_ajeno_con_admin_pasa` (admin + uid ajeno → 200).
- `test_require_agent_key.py:53` `test_admin_key_pasa`; `:99` `test_admin_y_fail_open_devuelven_none` (unitarios del `None`).
- `test_require_agent_key.py:86` `test_strict_auth_sin_keys_da_503`.
- **Sin test HTTP de `POST /eventos` con admin key + `agent_id`/`uid` ajeno**; los 403 de eventos (`test_auth_agente.py:124-140`) usan solo la key de agente.

## B. Planificador y pipeline que falla (CU-03 3a)

**B1.** Lo escribe `correr_reentrenamiento` **después** de que termina el pipeline, sin importar `exito`:

```python
# reentrenamiento_scheduler.py:113-121
reentrenamiento_id = history_store.write_reentrenamiento_log(
    fecha=fecha, cantidad_eventos=cantidad_eventos,
    variacion_metrica=("pipeline en curso — comparar_y_promover() actualiza este valor "
                       "si el paso de comparacion corre"),
    actor=actor)
```

(`INSERT` en `history_store.py:256`.) Solo `comparar_y_promover` lo reemplaza, y únicamente si `exito` (`:128-131`). Con un paso fallido, `ejecutar_pipeline_reentrenamiento` devuelve `False, "fallo en paso … (returncode=N)"` (`:240-241`): la fila queda con "pipeline en curso…" y el detalle del fallo solo va al log (`:122-127`). El texto "no finalizado" no existe en el código.
- Pipeline que no termina: `--ExecutePreprocessor.timeout=-1` (`:211`), no hay tope; la fila no se escribe hasta que termine.
- Excepción o cancelación: el `finally` restaura artefactos (`:137-141`) y **no se escribe fila**.

**B2.** El período se cuenta desde `created_at` (`DEFAULT now()`, `sql/003_create_historial_reentrenamientos.sql:21`) de la fila más reciente, sea del resultado que sea:

```python
# :253-254  ultimo = history_store.get_ultimo_reentrenamiento(); ultima_fecha = ultimo["created_at"]
# :176      return ahora - _a_naive_local(ultima_fecha) >= timedelta(days=periodo_dias)
```

O sea, desde el **fin del intento fallido**, no del último exitoso. Tras una fila de fallo no hay reintento hasta cumplirse el período. Salvo: si el intento falla sin escribir fila (excepción, cancelación, proceso muerto), `ultimo` no cambia y el loop reintenta en el siguiente tick (`INTERVALO_CHEQUEO_SEGUNDOS = 300`, `:35`, `:283`), o sea ~5 min.

**B3. ✗ No coincide** con "el intento queda registrado como no finalizado y el próximo reentrenamiento se dispara al cumplirse nuevamente el período". Real: queda registrado con "pipeline en curso…" (nunca corregido) y el período se reinicia desde el fin del intento. Mismo hallazgo que `docs/verificacion/e75_cap4_vs_codigo.md:60`. Test del camino fallido: `test_reentrenamiento_backup.py:88` solo verifica la restauración, no el contenido de la fila.

## C. Afirmaciones del capítulo 9

**C1. ✗ 32 endpoints, no 31** (32 decoradores `@router.*` en `routes.py`, único archivo con rutas).
- Público (4): `GET /health` 681, `GET /health/ready` 705, `POST /auth/login` 740, `POST /auth/logout` 754.
- Consulta, `require_api_key` (15): `GET /usuarios/{uid}/score` 217, `/usuarios/{uid}/eventos-recientes` 354, `/usuarios/{uid}/historial` 363, `/usuarios/historial` 384, `/usuarios` 392, `/config/umbrales` 418, `/config/acciones` 450, `/config/reentrenamiento` 466, `/config/reentrenamiento-log` 512, `/config/drift-alerts` 533, `/config/eventos` 559, `/config/aprendizaje` 576, `/config/notificaciones` 597, `/config/auditoria` 625, `/health/metrics` 726.
- Administración, `require_admin_key` (11): `POST /usuarios/{uid}/reset` 306, `DELETE /usuarios/{uid}` 313, `POST /admin/reload-artifacts` 335, `PUT /config/umbrales` 424, `/config/acciones` 455, `/config/reentrenamiento` 475, `POST /config/reentrenamiento-log` 499, `PUT /config/eventos` 564, `/config/aprendizaje` 581, `/config/notificaciones` 602, `POST /config/auditoria` 615.
- Agente (2): `POST /eventos` 193, `POST /usuarios/{uid}/confirmar-accion` 278.
- 4 + 15 + 11 + 2 = 32. Si el capítulo no cuenta uno de los públicos (p. ej. `/health/ready`), da 31; no verificable cuál excluye.

**C2. ✓.** `require_admin_key` acepta la admin key o un token con rol `admin`; el operador cae al 403 (`auth.py:237-241`). `SESION_TTL_SECONDS = 8 * 3600` (`:100`), vencido → se borra y 401 (`:129-131`); `POST /auth/logout` llama `cerrar_sesion` (`routes.py:754`, `auth.py:135`). Tests: `test_sesion_dashboard.py:79,83,92`; las 11 rutas admin en `test_config_auth_y_validacion.py:84`. Matiz: sin `SCORING_ADMIN_KEY` el tier admin queda abierto también al operador (`auth.py:230-236`).

**C3. ✓.** `agent/main.py:331-338`: `revert_outcome = enforcer.revert()`, `resume_outcome = enforcer.resume_suspended_processes()`, `ok = revert_outcome.ok and resume_outcome.ok`. `revert` restaura ACL desde backup (`enforcement.py:213`); la reanudación hace `proc.resume()` (`:444`).

**C4. ✓.** `assign_nivel_con_piso`: si `is_anomaly_iso or is_anomaly_lstm_user`, el nivel no baja de `nivel_piso` y no degrada niveles superiores (`_score_common.py:129-138`); `nivel_minimo: "alto"` (`models/score_hibrido/config_score_hibrido.json:24`). Matiz: `is_anomaly_lstm_user` solo puede ser true con cobertura completa (`hybrid_service.py:376-378`).

**C5. ✓.** `TIME_MAX_FUTURE = timedelta(minutes=5)`, `TIME_MAX_PAST = timedelta(days=90)` (`schemas.py:17-18`), validadas en `:44-47`; `DEDUP_TTL_SECONDS = 6 * 3600` (`dedup_service.py:26`). Matiz: `SCORING_DISABLE_TIME_WINDOW=1` desactiva la ventana (`schemas.py:42`).

**C6. ✓.** `DEFAULT_BUFFER_TTL_HOURS = 3.0` (`agent/config.py:134`), `DEFAULT_BUFFER_MAX_EVENTS = 20000` (`:139`), `DEFAULT_BREAKER_THRESHOLD = 3` (`:147`), `DEFAULT_BREAKER_POLL_INTERVAL_SEC = 300.0` (`:152`). `AUTH_STATUS_CODES = frozenset({401, 403})` (`agent/api_client.py:23`). Con el breaker abierto, `flush_pending` solo corre si pasaron 300 s (`agent/main.py:288`).

**C7. ✓ parcial.** `vida_media_dias: 3.0` (`config_score_hibrido.json:4`). Se aplica al cerrar el día (`_fold_in_closed_day`, `hybrid_service.py:285-289`) **y también de forma provisoria en cada evento**: `provisional_anchor = _fold_in_closed_day(...)`, `risk_score_hibrido = provisional_anchor.score` (`:382-385`). "Aplicado al cerrar el día" omite lo segundo.

**C8. ✓.** `NOTIF_COOLDOWN_SEC = int(os.getenv("NOTIF_COOLDOWN_SEC", "600"))` (`notifications.py:58`; 10 min, configurable por env); `IAM_CACHE_TTL_SECONDS = 1800` (`iam_service.py:41`). Matiz: el default de `IAM_PROVIDER` es `none` y en la nube `role`/`department` salen `null` (`infra/user_data.sh.tftpl:94`).

**C9. ✓.** `UMBRAL_APRENDIZAJE_DEFAULT = 20`, `MIN = 1`, `MAX = 1000` (`config_store.py:315-317`, validación `:333`). `accion_atenuada = en_aprendizaje and tipo_evento not in EVENTOS_RECURSO_SENSIBLE` (`hybrid_service.py:178-182`) con los 4 `file_*` (`:175`); acción atenuada → `ACCION_USUARIO_NUEVO` (`:393-395`).

**C10. ✓ con matices.** `GEMINI_MODELOS = ["gemini-3.1-flash-lite", "gemini-2.5-flash"]` (`notifications.py:65`); `GEMINI_TIMEOUT_SEC = 6.0` total del intento (`:66`, `deadline` `:299`); `MAX_CHARS_CAMPO = 80`, `MAX_EVENTOS_PROMPT = 10`, `MAX_CHARS_SALIDA = 1500` (`:70-72`); `.replace("<", "\\u003c").replace(">", "\\u003e")` (`:253`); salida sin `Que hacer ahora:` se rechaza (`:269-270`). Matiz: ante 429 reintenta una vez el mismo modelo (`GEMINI_MAX_REINTENTOS_429 = 1`, `:67`, `:327`) y recién después pasa a `gemini-2.5-flash`.

**C11. ✓.** `uidType == 'ipaddress'` y `total_events > 500_000` → `sin_score` (`coverage.py:8-9`, `hybrid_service.py:262-265`). El agente nunca manda `ipaddress` (`e75_cap4_vs_codigo.md:18`).

**C12. ✓.** `POLL_INTERVAL_MS = 2000` (`frontend/src/lib/queryConfig.ts:1`). Rutas: `/login` (`App.tsx:118`), `/` usuarios, `/usuarios/:uid`, `/historial`, `/alertas`, `/umbrales`, `/auditoria`, `/salud` (`:99-105`) = 8.

**C13.** Planificador desactivado en la nube: ✓, `SCORING_DISABLE_SCHEDULER=1` en `infra/user_data.sh.tftpl:107-110` y `infra/README.md:266-268`. "La versión instalada es anterior al criterio de no inferioridad": **no verificable desde el repo** (`user_data.sh.tftpl` no fija commit ni tag, y no hay evidencia en `docs/verificacion`).
