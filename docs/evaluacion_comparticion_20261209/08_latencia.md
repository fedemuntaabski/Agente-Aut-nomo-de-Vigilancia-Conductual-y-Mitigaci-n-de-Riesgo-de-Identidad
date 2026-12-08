# 8. Ítem 11: latencia en la nube (medido el 08/12: mejora, pero no pasa el criterio absoluto)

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
| **latencia nube p95** | 3.671 ms (07/12) · 3.513 ms (08/12, misma sesión) | **3.296 ms** | **no pasa** (≤ 3.110) |

Estimación (no medida): a ~124 ms por viaje, 7 viajes menos ≈ −870 ms → p95 esperado ~2.800 ms.

## Medición en la nube (08/12/2026)

AWS autorizado por el autor al pedir que se siga `alternativas_proximo_goal.md`, cuya recomendación es A. Secuencia: `prender.ps1` → línea de base con la release vigente → `empaquetar_api.ps1` (release **`20261208-131900-821991d`**, HEAD de la rama con la auditoría del autor) → `desplegar_api.ps1` → verificación por SSM → benchmark → replay A3 → demo → `apagar.ps1` (stopped confirmado; gasto del mes USD 1,48, VERDE).

Antes de desplegar: suites con HEAD api 592 y agente 206 passed; viajes a Redis con `SCORING_CONFIG_CACHE_SEG=5` **10** por evento (el SADD del SET de uids de la auditoría va dentro de la transacción de `update_state` y no suma viajes).

| medida | release 20261207 (misma sesión) | release 20261208 | criterio |
|---|---|---|---|
| `POST /eventos` p50 | 3.331,6 ms | **2.692,2 ms** (−19 %) | — |
| `POST /eventos` media | 3.377,5 ms | **2.879,0 ms** (−15 %) | — |
| `POST /eventos` p95 | 3.513,1 ms | **3.296,3 ms** (−6 %) | ≤ 3.110 ms: **no pasa** |
| `POST /eventos` p99 | 6.307,7 ms | 3.375,3 ms | — |
| RTT `GET /health` p50 | 1.322,4 ms | 1.336,8 ms | (red, igual) |
| errores | 0 | 0 | — |
| replay A3 (689 eventos, flags y config vivas) | — | **0 diferencias** de nivel, acción o piso; máx. \|Δ score\| 0,0; la exposición dispara igual que en local | pasa |
| demo de Lucía en la nube (`demo/ensayo_completo.ps1`) | crítico 31,5 s, confirmado 42,7 s (07/12) | **crítico 30,1 s, confirmado 35,3 s**; ventana cerrada, carpeta denegada, Keycloak crítico y sesiones 1 → 0, reversión OK | pasa |

Lectura: el ahorro de 7 viajes se ve (p50 −640 ms, cerca de la estimación de −870 ms), pero el p95 queda 186 ms por encima del criterio. La red pesa más que el cómputo: solo el GET `/health` tarda ~1,3 s desde esta PC, y el criterio (3.110 ms, del 16/11) se fijó con otra red. Por regla, el ítem queda **no pasa** contra el criterio absoluto y **mejora** contra la línea de base de la misma sesión. No se abre el PR a `main` (el plan lo condicionaba a que A pasara): queda como decisión del autor.

Notas:
- El campo `eventos_crudos_antes_despues` del benchmark ahora lee la estimación de `/health` (`pg_class.reltuples`, cambio de la auditoría) y no se mueve: un `COUNT(*)` directo en Postgres confirma que los 110 eventos se guardaron (6.523 → 6.633).
- La EC2 queda con la release `20261208-131900-821991d` (rama `evaluacion/comparticion`, no `main`); la anterior `20261207-160450-5148463` se conserva para rollback.
- Quedan en la nube: Lucía en crítico (`reset_toma.ps1` la vuelve a bajo) y el uid `test-aws-lat-1`. La key `aws-lat-agent` se revocó.
- Evidencia: `scripts/evidencia/bench_aws_resultado_base_20261208.json`, `bench_aws_resultado_20261208.json`, `reports/evaluacion_comparticion/demo_nube_ensayo_20261208.txt`; replay A3 en `data/sandbox/20261208_goal/` (no versionado).
