# 8. Ítem 11: latencia en la nube (código listo, medición en la nube pendiente)

Criterios (de `alternativas_proximo_goal.md`): p95 en la nube ≤ 3.110 ms (valor del 16/11) y 0 diferencias en la regresión.

## Diagnóstico

`scripts/evidencia/contar_viajes_process_event.py --n 40` (cuenta un viaje de red por comando, como redis-py; ajustado: un pipeline sin `WATCH` solo cuenta el `EXECUTE`). Sin contar la validación de la key de agente (+1 GET) ni Postgres.

| configuración | viajes a Redis por evento (mediana) | desglose |
|---|---|---|
| antes (release 20261207) | **17** | 8 GET (6 de config, estado, dedup) · 2 × (WATCH + GET + EXEC) de `update_state` · LPUSH · LTRIM · SET dedup |
| + cache de config 5 s | 11 | la config se lee 1 vez cada 5 s |
| + LPUSH y LTRIM en un pipeline sin transacción | **10** | — |

El segundo `update_state` es el del enriquecimiento IAM y queda separado a propósito (`redis_state.py`, comentario de `_mutate_iam`). El `SCAN` de `auth.agent_key_configurada` solo corre cuando no se manda key (camino sin auth); en la EC2 hay key, así que no pesa.

## Cambios

- `redis_state.push_recent_event`: LPUSH + LTRIM en `pipeline(transaction=False)` (un viaje). El Redis falso encola las dos operaciones en su pipeline.
- EC2: `SCORING_CONFIG_CACHE_SEG=5` agregado de forma idempotente a `/etc/scoring/config.env` por `instalar_release.sh`, que corre en cada despliegue (también en instancias nuevas). **No** se toca `user_data.sh.tftpl`: tiene `user_data_replace_on_change = true` y el próximo `terraform apply` reemplazaría la instancia. La API corre con un solo proceso uvicorn: un `PUT /config/*` vacía la cache en ese mismo proceso, así que no se sirve config vieja. Local no cambia (sigue en 0).

## Medido

| medida | antes | ahora | criterio |
|---|---|---|---|
| regresión `run_regression_test.py --camino iso` | 0 diferencias | **0 diferencias**, máx. \|Δ\| 0,0 (67.066 eventos, 1.923 usuario-días) | pasa |
| latencia local p95 (`bench_rnf01_latencia.py`, 1.000 eventos) | 13,90 ms | **13,33 ms** (`scripts/evidencia/bench_rnf01_resultado_iso_20261209.json`) | sin regresión |
| suites | — | api 588 passed · agente 206 passed | verde |
| **latencia nube p95** | 3.671 ms | **sin medir** | pendiente |

Estimación (no medida): a ~124 ms por viaje, 7 viajes menos ≈ −870 ms → p95 esperado ~2.800 ms.

## Pendiente para cerrar el ítem

`infra/deploy/prender.ps1` → `empaquetar_api.ps1` + `desplegar_api.ps1 -Release <id>` → `python scripts/evidencia/bench_aws_latencia.py --base-url https://<ip>.sslip.io/api --out scripts/evidencia/bench_aws_resultado_<fecha>.json` → **`infra/deploy/apagar.ps1`**. Revisar que `/etc/scoring/config.env` tenga la línea nueva.
