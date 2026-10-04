# Redis real alineado a la política de 4 niveles (pfi75)

Fecha: 2026-10-04. Rama `fix/alineaciones-pfi75`. API local `127.0.0.1:8001` contra el Redis real (Upstash) y Supabase del `.env`. Único write de negocio: un `PUT /config/umbrales`.

## 1. Backup textual (antes del cambio)

```
scoring:config:umbrales      = {"bajo": [0.0, 20.0], "medio": [20.0, 40.0], "alto": [40.0, 70.0], "critico": [70.0, 90.0], "extremo": [90.0, 100.0001]}
scoring:config:acciones      = {"bajo": "alertar", "medio": "alertar", "alto": "terminar_procesos", "critico": "terminar_y_denegar", "extremo": "terminar_y_denegar"}
scoring:config:notif_niveles = {"bajo": false, "medio": true, "alto": false, "critico": false, "extremo": true}
```

Para revertir: un `PUT /config/umbrales` con estos tres valores (mismo formato, las 3 claves juntas).

## 2. Request enviado

`PUT http://127.0.0.1:8001/config/umbrales`, header `X-API-Key: <SCORING_ADMIN_KEY, redactada>`:

```json
{"bajo":[0,40],"medio":[40,70],"alto":[70,90],"critico":[90,100.0001],
 "acciones":{"bajo":"alertar","medio":"alertar","alto":"alertar","critico":"terminar_y_denegar"},
 "notif_niveles":{"bajo":false,"medio":true,"alto":false,"critico":false}}
```

Un solo intento.

## 3. Respuesta

`200` — `{"bajo":[0.0,40.0],"medio":[40.0,70.0],"alto":[70.0,90.0],"critico":[90.0,100.0001]}`

## 4. Verificaciones

| Chequeo | Resultado |
|---|---|
| `GET /config/umbrales` | 200, 4 niveles, igual al request |
| `GET /config/acciones` | 200, `{"bajo":"alertar","medio":"alertar","alto":"alertar","critico":"terminar_y_denegar"}` |
| `GET /config/notificaciones` | 200, `notif_niveles` = `{"bajo":false,"medio":true,"alto":false,"critico":false}` (`emails_admin` sin cambios) |
| `GET /usuarios` | 200, `total=11`, no rompe |
| uids con `last_nivel_sugerido="extremo"` (scan de Redis, 11 uids) | **ninguno** — nada que listar |
| `GET /config/auditoria` | 3 filas nuevas (umbrales, acciones, notificaciones; 2026-10-04T14:28:44-45Z) con before/after |

Niveles de los 11 uids tras el cambio (recalculados desde score + umbrales vigentes): critico ×6 (197608, 197609, agentid-verify-uid, catalogo-acciones-demo, demo-pfi, smoketest-aprendizaje-1788116888), alto ×1 (FEDE-PC-FEDE), medio ×2 (drift-fase2b-test, drift-fase2b-test-broken), bajo ×2 (demo-conexion-red, usuario-normal-demo). Con los umbrales viejos varios de estos habrían salido en otro nivel (p. ej. 70-90 era critico, ahora alto).

## 5. API

Levantada con `SCORING_DISABLE_SCHEDULER=1 SCORING_DISABLE_DOCS=1`; artefactos cargados, `redis_modo=real`, `postgres_ok=true`. Log sin errores (solo el aviso de TensorFlow sobre "round-off errors"). Bajada (PID 13108 terminado), puerto 8001 sin listener.

## 6. Efectos laterales

- Escrituras a Redis: solo las 3 keys de config, vía el `MSET` atómico de `set_umbrales`.
- Escrituras a Postgres: 3 filas en `historial_politicas` (esperadas). El arranque no insertó nada visible en `metricas_modelo` que haya chequeado; no verifiqué esa tabla.
- Fuera de lo pedido y no tocado: estados de uid, `agent_key:*`, `dedup:*`. Sin commit.
- `emails_admin` real configurado en Redis sigue intacto.
