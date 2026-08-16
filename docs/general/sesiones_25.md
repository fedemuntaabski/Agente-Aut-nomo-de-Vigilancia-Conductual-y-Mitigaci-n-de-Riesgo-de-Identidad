# Sesión 25 — Cierre del bloqueante #1: override `/config/acciones` en Redis real

Fecha: 2026-08-16. Cambio de config runtime únicamente (`PUT /config/acciones`
vía la API, sin tocar código). Sigue el pedido de cerrar el bloqueante ya
diagnosticado en `docs/general/diagnostico_score_alto_visual.md` y reconfirmado
activo en `sesiones_23.md` (línea 100-102) y `sesiones_24.md` (Q1, línea 56-65).

## Pedido

1. `GET /config/acciones` contra Redis real, sin asumir que sigue igual a la
   última vez.
2. Si coincide con `ACCIONES_DEFAULT`, no tocar nada.
3. Si difiere, `PUT /config/acciones` con el default exacto.
4. Reconfirmar con un segundo `GET` que el `PUT` quedó aplicado.
5. Evaluar impacto en Escenas 2/3 ya validadas.

## Procedimiento

- API levantada igual que en `sesiones_23.md`:
  `.venv/Scripts/python.exe -m uvicorn app.scoring.main:app --port 8001`
  desde `api/`, `.env` del repo (`SCORING_FAKE_REDIS=0`, confirmado en
  `.env` raíz y en `api/.env`).
- `GET /health` antes y después del `PUT`:
  ```json
  {"status":"healthy","artefactos_cargados":true,"redis_ok":true,
   "redis_modo":"real","postgres_configurado":true,"postgres_ok":true, ...}
  ```
  `redis_modo=real` confirmado en ambas lecturas — no se trabajó contra fake redis
  en ningún momento.

### Estado ANTES (`GET /config/acciones`, header `X-API-Key` con `SCORING_ADMIN_KEY`)

```json
{"bajo":"alertar","medio":"alertar","alto":"alertar","critico":"terminar_y_denegar"}
```

Confirma exactamente lo que documentaba `diagnostico_score_alto_visual.md`: el
override `alto→alertar` seguía activo en Redis real al 2026-08-16, sin cambios
desde el 2026-08-11 (más de 5 días sin que nadie lo revirtiera). `bajo`,
`medio` y `critico` ya estaban en su valor default — el único campo desviado
era `alto`.

### PUT aplicado

`PUT /config/acciones`, header `X-API-Key` con `SCORING_ADMIN_KEY` (requiere
`require_admin_key`, `api/app/scoring/routes.py:254`), body:

```json
{"bajo":"alertar","medio":"alertar","alto":"terminar_procesos","critico":"terminar_y_denegar"}
```

Respuesta: `200`, eco del mismo JSON.

### Estado DESPUÉS (segundo `GET /config/acciones`, independiente de la respuesta del PUT)

```json
{"bajo":"alertar","medio":"alertar","alto":"terminar_procesos","critico":"terminar_y_denegar"}
```

Coincide exacto con `ACCIONES_DEFAULT` (`api/app/scoring/config_store.py:83-88`).
Confirmado con un `GET` separado, no se asumió éxito solo porque el `PUT` no dio
error.

## Impacto en Escenas 2/3 (punto 5 del pedido)

- `scoring:config:acciones` es una clave global en Redis (`config_store.py:74`,
  sin `{uid}`), y `get_acciones()`/`set_acciones()` no toman uid — el mapeo
  afecta a **todos** los uids por igual. No hay aislamiento por escena a nivel
  de config.
- Pero el `accion_id` queda **congelado en cada evento** al momento de
  procesarlo (`hybrid_service.py:162`, escrito una sola vez al ring buffer
  `scoring:{uid}:eventos`) — no se recalcula al leer. Por eso este fix **no
  contamina retroactivamente** nada ya grabado/validado:
  - **Escena 3** (`demo-canal-no-monitoreado`, validada en `sesiones_23.md`)
    mostró `accion_id=alertar` en nivel `medio`. `medio→alertar` es igual al
    default y nunca estuvo afectado por este override (que era específicamente
    `alto→alertar`). No requiere re-validación.
  - **Escena 2** (`demo_exfil.py`, uid `demo-pfi`) es la que sí dependía de
    este fix: su guion espera nivel alto → `terminar_procesos`. Con el mapeo
    ya corregido, queda desbloqueada para la próxima corrida/grabación.
  - Importante: esta sesión **no volvió a correr la Escena 2 end-to-end** — el
    pedido era cerrar el config, no re-grabar la demo. Falta una corrida real
    de `demo_exfil.py` con el mapeo ya corregido para confirmar en vivo que
    nivel alto → `terminar_procesos` orgánicamente, antes de dar la escena por
    cerrada para grabación.

## Estado del bloqueante

Resuelto en Redis real al 2026-08-16. No se tocó `hybrid_service.py` ni
ninguna constante de negocio — solo el valor runtime en
`scoring:config:acciones` vía el endpoint ya existente.

Pendiente (no bloqueante para este cierre, pero a hacer antes de grabar): correr
`demo_exfil.py` una vez con el mapeo corregido para verificar en vivo que la
Escena 2 efectivamente muestra `terminar_procesos`/`terminar_y_denegar`, y
confirmar qué queda en `critico` cuando se combina con el override de VPN
(`sesiones_24.md` lo dejaba como "sin reconfirmación reciente").
