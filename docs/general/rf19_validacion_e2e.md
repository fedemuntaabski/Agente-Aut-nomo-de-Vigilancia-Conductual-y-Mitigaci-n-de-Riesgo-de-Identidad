# RF-19 (`eventos_crudos`) — validación pre-commit: regresión + E2E real (2026-08-22)

Rama `feature/rf19-eventos-crudos`. Sesión de **solo validación**, sin tocar código, schema
ni lógica — ejecuta exactamente el "pendiente antes de considerar esto terminado" listado en
`docs/general/rf19_captura_eventos_crudos.md`. Nada comiteado ni pusheado; el usuario decide
después de ver este resultado.

## Paso 1 — Regresión

```
SCORING_API_KEY= SCORING_ADMIN_KEY= .venv/Scripts/python.exe scripts/run_regression_test.py
```

Resultado real: **6 discrepancias**, no la 1 que se esperaba al arrancar esta sesión.

```
- digital-harlequin-possum-procuratorfiscal 2020-05-15: esperado=97.198663 actual=95.104571 diff=2.094091
- digital-harlequin-possum-procuratorfiscal 2020-05-19: esperado=96.917058 actual=92.935623 diff=3.981435
- digital-harlequin-possum-procuratorfiscal 2020-05-20: esperado=97.007119 actual=92.378101 diff=4.629019
- digital-harlequin-possum-procuratorfiscal 2020-05-22: esperado=96.700776 actual=90.826723 diff=5.874053
- digital-harlequin-possum-procuratorfiscal 2020-09-08: esperado=98.742049 actual=97.725902 diff=1.016147
- big-maroon-lynx-radiocontroller 2022-09-29: esperado=31.421232 actual=49.269925 diff=17.848694
```

Corrida completa: ~989s (replay in-process, `SCORING_FAKE_REDIS=1`), 59249/59249 eventos del
uid data-rich.

### Por qué no se paró en el gate — diagnóstico hecho en esta misma sesión (read-only)

El criterio de arranque ("único MISMATCH conocido, `big-maroon-lynx-radiocontroller`
`diff≈0.920245`") estaba **desactualizado**, no roto por este cambio:

- `0.920245` es de **antes** de Fase 2a (`docs/general/correcciones_pre50_aplicadas.md`,
  2026-08-13, rama `mejoraDashboard`, previa al commit `aed9282` "commit fase 2a") o de una
  corrida con el blend de `personal_baseline` deshabilitado a mano vía monkeypatch
  (`docs/general/sesiones_49.md`, "Run 0").
- Las 6 discrepancias actuales ya fueron investigadas y cerradas en
  `docs/general/sesiones_42.md`–`sesiones_49.md`. `sesiones_44.md` confirma, dígito por
  dígito, que **Fase 2a por sí sola** (ya mergeada en esta rama antes de que existiera RF-19)
  reproduce exactamente estas 6 discrepancias, incluido el mismo `diff=17.848694`.
  `docs/general/fase2a_blend_personal_por_usuario.md` documenta una por una las 5 de
  `digital-harlequin-...` como consecuencia esperada del blend aplicado también en cobertura
  `parcial`. Es deuda conocida y abierta (no resuelta todavía), no un bug nuevo.
- Por lectura de código: `write_evento_crudo()` (`history_store.py`) se llama **después** de
  que el diccionario `response` ya está armado en `hybrid_service.process_event()`, dentro de
  un `try/except` que traga cualquier excepción — no tiene forma de alterar el score. RF-19
  queda descartado como causa por diseño del código, no solo por coincidencia con el
  histórico documentado.

**Gate tratado como superado** con este criterio corregido: mismas 6 discrepancias ya
documentadas, ninguna nueva, ninguna atribuible a RF-19.

## Paso 2 — E2E manual

### Arranque

```
cd api
../.venv/Scripts/python.exe -m uvicorn app.scoring.main:app --host 127.0.0.1 --port 8001
```

Sin overrides de env (`.env` raíz real: `SCORING_FAKE_REDIS=0`, `REDIS_URL` Upstash real,
`SUPABASE_DB_URL` Supabase real). `GET /health`:

```json
{"status":"healthy","artefactos_cargados":true,"redis_ok":true,"redis_modo":"real",
 "postgres_configurado":true,"postgres_ok":true, ...}
```

### Evento real — `POST /eventos`

uid: `smoketest-rf19-1787420653`. Payload enviado:

```json
{
  "id": 900001,
  "time": "2026-08-22T14:50:00Z",
  "uid": "smoketest-rf19-1787420653",
  "uidType": "user",
  "type": "file_created",
  "params": {"path": "C:/demo/rf19_smoketest.txt", "process": "notepad.exe"}
}
```

Respuesta: **200**, forma normal, sin diferencia visible respecto al comportamiento sin este
cambio:

```json
{"uid":"smoketest-rf19-1787420653","risk_score_hibrido":60.77923666612298,
 "nivel_sugerido":"medio","cobertura":"parcial",
 "accion_sugerida":"Registrar para revision periodica. Sin alerta activa.",
 "accion_id":"alertar","explicacion":[...],"en_aprendizaje":false,
 "total_events":1,"umbral_aprendizaje":20}
```

### Fila real en `eventos_crudos` (consulta ad hoc de solo lectura contra Supabase)

```sql
SELECT id, uid, ts, tipo_evento, payload, created_at
FROM eventos_crudos WHERE uid = 'smoketest-rf19-1787420653';
```

```json
{
  "id": 1,
  "uid": "smoketest-rf19-1787420653",
  "ts": "2026-08-22 14:50:00+00:00",
  "tipo_evento": "file_created",
  "payload": {
    "id": 900001,
    "uid": "smoketest-rf19-1787420653",
    "role": null,
    "time": "2026-08-22T14:50:00Z",
    "type": "file_created",
    "params": {"path": "C:/demo/rf19_smoketest.txt", "process": "notepad.exe"},
    "uidType": "user",
    "location": null,
    "isLocalIP": null
  },
  "created_at": "2026-08-22 17:44:51.592571+00:00"
}
```

`uid`/`ts`/`tipo_evento`/`payload` coinciden exactamente con el evento enviado. `payload` es
el `EventoIn.model_dump()` completo, crudo, como estaba pensado — confirma que no se
transforma a features antes de guardar. `id=1`: era la primera fila real de la tabla (recién
creada, sin datos previos).

### Test best-effort — Postgres caído para esta escritura puntual

Se relanzó el proceso uvicorn (mismo puerto, mismo comando) con `SUPABASE_DB_URL` sobreescrita
solo en el entorno de esa terminal (`postgresql://roto:roto@localhost:1/roto`) — nunca se tocó
el archivo `.env`, reversible por diseño con solo no re-exportar la variable. Mismo mecanismo
ya usado en `docs/general/sesiones_41.md` (punto 3b.6) para `drift_alerts`.

`GET /health` con la variable rota:

```json
{"status":"healthy","artefactos_cargados":true,"redis_ok":true,"redis_modo":"real",
 "postgres_configurado":true,"postgres_ok":false, ...}
```

`POST /eventos` con uid `smoketest-rf19-broken-1787420653`:

```
HTTP_STATUS:200
```

Misma forma de respuesta que el caso sano (`risk_score_hibrido`, `nivel_sugerido`, etc. todos
presentes) — el fallo de Postgres no se propaga al caller.

Log del proceso, línea exacta del swallow:

```
2026-08-22 14:46:20,833 - app.scoring.history_store - ERROR - No se pudo persistir eventos_crudos uid='smoketest-rf19-broken-1787420653' tipo_evento='file_created'
Traceback (most recent call last):
  File ".../sqlalchemy/engine/base.py", line 144, in __init__
    self._dbapi_connection = engine.raw_connection()
  ...
```

Verificación adicional (no pedida explícitamente, pero confirma el swallow real y no solo el
200): consulta contra Supabase real después del evento roto —

```
uid LIKE 'smoketest-rf19-broken%' -> count = 0
total filas en eventos_crudos -> count = 1  (solo la del evento sano)
```

Confirma que el evento con Postgres roto de verdad no se persistió (no es que haya escrito y
la lectura fallara) y que la tabla no quedó con datos huérfanos.

## Estado dejado

- Dos uids `smoketest-*` en Redis real (Upstash): `smoketest-rf19-1787420653`,
  `smoketest-rf19-broken-1787420653`. Pendiente de decisión del usuario (limpiar o dejar como
  evidencia).
- Una fila real en `eventos_crudos` (Supabase), `id=1`, uid `smoketest-rf19-1787420653`.
- Servidor uvicorn de prueba detenido al final de la sesión.
- Nada comiteado ni pusheado.

## Pendiente / no resuelto en esta sesión (fuera de alcance)

- Las 6 discrepancias del regression test siguen sin resolverse — son deuda de Fase 2a
  (`personal_baseline` blend), no de RF-19, y ya tienen investigación abierta en
  `sesiones_42.md`–`sesiones_49.md`. No se tocó nada al respecto acá.
- Retención/poda de `eventos_crudos`, adapter hacia Fase1-6, anonimización de `uid`: sin
  cambios, mismo estado que documenta `rf19_captura_eventos_crudos.md`.
