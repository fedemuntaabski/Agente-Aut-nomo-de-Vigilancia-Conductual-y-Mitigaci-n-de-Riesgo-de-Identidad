# Sesión 27 — Escena nueva: `PUT /config/umbrales` (RF-13/14/15/16, CU-02)

Fecha: 2026-08-16. Cierra el gap identificado en `sesiones_24.md`: `catalogo_acciones.py`
ejercita el mapeo nivel→acción (`/config/acciones`), pero ningún script tocaba el umbral
NUMÉRICO (`/config/umbrales`). RF-13/14/15/16 son específicamente sobre ese umbral, y CU-02 es
la mitad del alcance de la entrega del 50%. Script nuevo: `scripts/demo_umbrales_config.py`. No
se tocó `hybrid_service.py` ni ninguna constante de negocio.

## Diseño

`catalogo_acciones.py` corre in-process (`TestClient` + `SCORING_FAKE_REDIS=1` forzado) — sirve
para su propósito pero no puede usarse para correr contra Redis real. El script nuevo se separa
de `catalogo_acciones.py` (namespaces y mecanismos de conexión distintos) y sigue el patrón de
`simulate_day_pass.py`/`caso_app_no_monitoreada.py`: HTTP real vía `requests` contra una API ya
levantada aparte, sin `SCORING_FAKE_REDIS`, sin importar `app.scoring.main` in-process.

Secuencia: `GET /config/acciones` (referencia) → `GET /config/umbrales` (original) → `PUT`
válido (perturba el límite bajo/medio en ±5, recalculado a partir del valor real leído, sin
hardcodear números) → `GET` para confirmar que quedó activo sin reiniciar nada (RF-16) → `PUT`
inválido (fuerza que `medio` se solape con `alto`, rompiendo contigüidad, RF-15) → restaurar el
original en `try/finally` (mismo cuidado que `catalogo_acciones.py`) → `GET /config/acciones` de
nuevo para confirmar en vivo que no cambió.

## Validación end-to-end real (API real, Redis real vía Upstash)

- API: `.venv/Scripts/python.exe -m uvicorn app.scoring.main:app --host 127.0.0.1 --port 8001`
  desde `api/`, `.env` raíz sin overrides (`SCORING_FAKE_REDIS=0`, confirmado). Sin
  `docker compose` (memoria `docker-compose-api-roto`).
- `GET /health` antes de correr, no asumido:
  `{"status":"healthy","redis_ok":true,"redis_modo":"real","postgres_configurado":true,"postgres_ok":true,...}`
- `python scripts/demo_umbrales_config.py --api-url http://localhost:8001`

### Salida completa de la corrida

```
GET /config/acciones (antes)  -> {'bajo': 'alertar', 'medio': 'alertar', 'alto': 'terminar_procesos', 'critico': 'terminar_y_denegar'}
GET /config/umbrales (original) -> bajo=[0.0, 40.0] medio=[40.0, 70.0] alto=[70.0, 90.0] critico=[90.0, 100.0001]

PUT /config/umbrales (valido) -> status=200
  antes:   bajo=[0.0, 40.0] medio=[40.0, 70.0] alto=[70.0, 90.0] critico=[90.0, 100.0001]
  despues: bajo=[0.0, 45.0] medio=[45.0, 70.0] alto=[70.0, 90.0] critico=[90.0, 100.0001]
  GET posterior coincide (RF-16 OK, sin restart): bajo=[0.0, 45.0] medio=[45.0, 70.0] alto=[70.0, 90.0] critico=[90.0, 100.0001]

PUT /config/umbrales (invalido, medio/alto solapados) -> status=400
  body enviado: bajo=[0.0, 45.0] medio=[45.0, 75.0] alto=[70.0, 90.0] critico=[90.0, 100.0001]
  detail exacto: los rangos deben ser contiguos, sin huecos ni solapes (75.0 != 70.0)

PUT /config/umbrales (restaurar original) -> status=200
  restaurado y confirmado: bajo=[0.0, 40.0] medio=[40.0, 70.0] alto=[70.0, 90.0] critico=[90.0, 100.0001]

GET /config/acciones (despues) -> {'bajo': 'alertar', 'medio': 'alertar', 'alto': 'terminar_procesos', 'critico': 'terminar_y_denegar'}
  /config/acciones no cambio: confirmado namespace separado de /config/umbrales.

Resultado: RF-13/15/16 demostrados, umbrales restaurados, namespaces confirmados separados.
```

Exit code 0. `GET /config/acciones` coincide con `ACCIONES_DEFAULT` en ambas lecturas (antes y
después) — sin override activo, y sin cambio alguno durante la corrida.

## Confirmaciones puntuales pedidas

- **RF-16 (aplica sin reiniciar)**: el `GET /config/umbrales` inmediatamente después del `PUT`
  válido, contra la misma instancia de API corriendo, devuelve exactamente el valor recién
  escrito — `bajo=[0.0, 45.0] medio=[45.0, 70.0]...` en ambas lecturas.
- **RF-15 (validación de consistencia)**: el `PUT` con `medio=[45.0, 75.0]` (solapa con
  `alto=[70.0, 90.0]`) fue rechazado con **400** y `detail` exacto: `"los rangos deben ser
  contiguos, sin huecos ni solapes (75.0 != 70.0)"` — mensaje literal de
  `_validate_umbrales` (`api/app/scoring/config_store.py:57-71`).
- **Namespace separado de `/config/acciones`**: confirmado en vivo, no solo por lectura de
  código — `GET /config/acciones` devolvió el mismo valor (`ACCIONES_DEFAULT`) antes y después
  de la secuencia completa de `PUT`s sobre `/config/umbrales`. Persistencia confirmada aparte
  en `config_store.py`: `scoring:config:umbrales` vs. `scoring:config:acciones`, keys de Redis
  distintas.
- **Restauración**: `PUT` final con los umbrales originales, confirmado con un `GET` posterior
  idéntico al valor leído al inicio de la corrida — el ambiente de grabación no queda con
  umbrales corridos.

## Limpieza

API detenida (`taskkill` sobre el proceso de `uvicorn`). No se creó ni modificó ningún uid, no
se tocó Postgres.

## Estado

Apta para grabar. RF-13/14/15/16 y la mitad de CU-02 que faltaba (umbral numérico) quedan
demostrados con una corrida real contra Redis real, valores exactos capturados sin editar.
