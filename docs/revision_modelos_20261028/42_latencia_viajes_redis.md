# H7. Menos viajes a Redis por evento, detrás de flag (tercer `/goal`, 29/10)

## Problema
`docs/verificacion/latencia_componentes_aws_20261018.md`: en la EC2 `POST /eventos` cuesta ~2,5 s porque hace ~20 viajes secuenciales a ~124 ms (16 a Redis, ~4 a Postgres). De los 16 de Redis, 7 eran `GET` sueltos y la mayoría leía configuración (`scoring:config:*`) que casi nunca cambia.

## Cambio
`api/app/scoring/config_store.py`: todas las lecturas de config pasan por `_get(key)`; con `SCORING_CONFIG_CACHE_SEG=<segundos>` el valor se guarda en memoria del proceso por ese tiempo. Cualquier `set`/`mset` de config en el mismo proceso vacía el cache. Sin la variable (o `0`) `_get` hace exactamente el `GET` de antes. Sin cambio de contrato, de features ni de modelos; la EC2 no se tocó.

Límite conocido: con dos APIs sobre el mismo Redis (local y EC2), un `PUT /config/*` en una se ve en la otra recién al vencer el TTL. Un valor de 30-60 s es razonable para una demo [I, sin evidencia empírica propia].

Tests: `api/tests/test_config_cache.py` (apagado = un `GET` por lectura y cache vacío; prendido = cachea y un `PUT` invalida; vence por TTL con otra API escribiendo).

## Medición [V]
`scripts/analysis/contar_viajes_process_event.py` (40 eventos reales de `clue.json`, Redis en memoria con proxy que cuenta viajes), salidas en `data/sandbox/20261029/h7/`:

| | mediana | media | mín-máx | `GET` sueltos (evento típico) |
|---|---|---|---|---|
| sin flag | 16 | 16,43 | 15-17 | 8 |
| `SCORING_CONFIG_CACHE_SEG=60` | **11** | 11,18 | 11-17 | 2 |

Sin flag da la misma mediana que el informe del 18/10 (16): el default no cambió. El primer evento sigue en 17 (cache frío).

## Efecto esperado en la nube [I]
5 viajes menos × ~124 ms ≈ −620 ms por evento en la EC2 (de ~2,5 s a ~1,9 s dentro de `process_event()`); sigue lejos de los 500 ms de RNF-01. Es un cálculo con el tiempo por viaje del 18/10, no una medición en la EC2 (no se tocó sin aprobación). Lo que falta para bajar más: agrupar el resto de lecturas en un `MGET`/pipeline (estado + dedup + cooldown) o acercar Redis/Postgres a la región de la API.

## Decisión pendiente del autor
Activarlo en la EC2 (`/etc/scoring/config.env`) y con qué TTL.
