# Tiempo de Redis y Postgres desde la EC2 y desde la PC (2026-10-18)

Complementa `mediciones_aws_20261018.md` §3, donde `POST /eventos` daba p95 3110 ms extremo a extremo y la API informaba 2489 ms promedio dentro de `process_event()`, con la hipótesis de que el tiempo se iba en las idas y vueltas a Redis (Upstash) y a Postgres (Supabase). Aquí se midió cada servicio por separado, se contaron los viajes de un evento y se comparó con lo ya medido.

Commit del repositorio: ver el commit de este documento, rama `analysis/latencia-componentes-aws-20261018`. EC2 encendida 16:17:53 y apagada 16:23:17 (hora local -0300), unos 5 min; confirmada `stopped`; gasto del mes sin cambio (USD 3,59, `revisar_gastos.ps1`: VERDE). Solo lectura: `total_eventos_crudos` antes y después = 1484.

## 1. Tiempo por servicio (n = 50 tras 5 de calentamiento)

Script: `scripts/analysis/bench_componentes_aws.py` (`perf_counter`, solo `PING`, `GET scoring:config:umbrales`, `SELECT 1` y `SELECT COUNT(*) FROM eventos_crudos`; sin escrituras y sin imprimir credenciales). Resultados crudos: `scripts/analysis/bench_componentes_aws_ec2.json` (ejecutado en la EC2 por SSM con el Python 3.11.16 de la API, 2026-10-18 19:19 UTC) y `scripts/analysis/bench_componentes_aws_pc.json` (PC en Argentina, Windows 10, Python 3.12.3, 2026-10-18 16:24 -0300). Destinos: Redis `caring-caiman-181890.upstash.io`; Postgres `aws-1-sa-east-1.pooler.supabase.com` (el nombre indica São Paulo).

Medias en ms (p95 entre paréntesis):

| Operación | Desde la EC2 (us-east-2) | Desde la PC (Argentina) |
|---|---|---|
| Redis `PING`, conexión reutilizada | **124,0** (124,5) | 43,3 (49,9) |
| Redis `GET`, conexión reutilizada | **124,6** (128,6) | 43,4 (52,4) |
| Redis conexión nueva + `PING` | 635,4 (648,7) | 346,3 (395,0) |
| Postgres `SELECT 1`, conexión reutilizada | **123,4** (123,7) | 48,4 (55,5) |
| Postgres `COUNT(*)` en `eventos_crudos` | **123,7** (123,8) | 48,1 (53,7) |
| Postgres conexión nueva + `SELECT 1` | 875,0 (897,2) | 390,4 (444,7) |
| TCP connect al host de Redis | 2,3 (5,6) | 65,5 (78,8) |
| TCP connect al host de Postgres | 124,0 (126,6) | 69,2 (79,3) |

Lectura:
- Desde la EC2, **cada comando a Redis y cada consulta a Postgres cuesta ~124 ms**, casi igual para los dos servicios y estable (p95 a 0,5 ms de la media). Esa igualdad indica una distancia común, la de us-east-2 a São Paulo; para Postgres coincide con el nombre del host. Que Redis esté en la misma región es una **inferencia** (misma latencia desde ambos puntos de medición), no un dato de Upstash. El TCP connect a Redis tarda solo 2 ms desde la EC2, lo que sugiere un punto de entrada cercano y un salto interno hacia el servidor real.
- Desde la PC el viaje cuesta 43 a 48 ms, coherente con Argentina a São Paulo. El TCP connect de la PC incluye la resolución de nombres de cada intento, por eso supera al comando reutilizado.
- Abrir una conexión nueva cuesta entre 6 y 9 veces más (635 a 875 ms desde la EC2): TLS y autenticación suman varios viajes. Por eso importa que la API reutilice conexiones; el pool de SQLAlchemy lo hace (`pool_size=2`, `pool_pre_ping=True`, `history_store.py:51-57`).

## 2. Viajes de red por evento (estimación)

Script: `scripts/analysis/contar_viajes_process_event.py` (resultado en `scripts/analysis/viajes_redis_resultado.json`, 40 eventos reales de un uid de `data/clue.json`, artefactos reales, Redis en memoria dentro de un proxy que cuenta una ida y vuelta por comando como lo haría redis-py contra un servidor: `WATCH` y el `GET` inmediato de un pipeline cuentan 1, los comandos entre `MULTI` y `EXECUTE` cuentan 0 y `EXECUTE` cuenta 1).

| Concepto | Viajes por `POST /eventos` |
|---|---|
| Redis dentro de `process_event()` + chequeo y registro de duplicado | **16** (mínimo 16, máximo 17 en los 40 eventos; mediana 16). Evento típico: 7 `GET`, 2 `WATCH`, 2 `GET` con `WATCH`, 2 `EXECUTE`, 1 `LPUSH`, 1 `LTRIM`, 1 `SET` |
| Redis, validación de la key de agente (`auth.py:102`, 1 `GET`) | 1 (fuera de `process_event()`, no incluido en el 2489 ms) |
| Postgres `write_evento_crudo()` (`history_store.py:403-425`) | 4 estimados, por lectura de código: verificación previa de la conexión (`pool_pre_ping`), `BEGIN`, `INSERT`, `COMMIT`. No se ejecutó (la medición usa Postgres vacío). Es una estimación sobre el comportamiento de SQLAlchemy y psycopg2, no una cuenta medida |

## 3. Comparación con lo medido

Todas las cifras de "medido" salen de documentos previos; las estimaciones son viajes × tiempo por viaje de §1.

| Caso | Estimación | Medido |
|---|---|---|
| `process_event()` en la EC2 | (16 + 4) × 124 ms ≈ **2480 ms** | **2489 ms** promedio de la API (`/health/metrics`, `mediciones_aws_20261018.md` §3) |
| Cliente → EC2, extremo a extremo | (17 + 4) × 124 ≈ 2600 ms de servicios; los ~450 ms restantes serían el viaje del cliente y Caddy (resto de la resta, no medido) | 3051 ms de media, 3110 ms de p95 (mismo documento) |
| Local → Upstash + Supabase (`revision_requerimientos_v7_5_20261015.md` §4.3) | 17 × 43,3 + 4 × 48,4 ≈ 930 ms | 921 ms de p50, 970 ms de media |

Las dos estimaciones de `process_event()` coinciden con la medición: 0,4 % de diferencia en la EC2 (2480 contra 2489 ms) y 1 % en local (930 contra 921 ms). Esto confirma, con medición y no solo por inferencia, que **el tiempo de `POST /eventos` en la nube es el producto de unos 20 viajes secuenciales por ~124 ms**, no cómputo (14,9 ms en entorno aislado) ni la distancia al cliente. Salvedades: la coincidencia depende de la estimación de 4 viajes de Postgres; si fueran 2 o 3 la suma quedaría en 2240 o 2360 ms. Es un único día y una única hora de medición.

## 4. Qué implica

- El límite de 500 ms de RNF-01 no se alcanza con esta topología aunque el código no cambie: solo los 16 viajes a Redis, a 124 ms, ya suman ~2000 ms.
- Con los datos de este informe, lo que reduciría el tiempo es acercar Redis y Postgres a la región de la API o bajar la cantidad de viajes por evento; ninguna de las dos cosas se probó ni se cambió aquí (la primera es infraestructura, la segunda toca `redis_state.py` y `hybrid_service.py`). Si la EC2 estuviera en la misma región que ambos servicios, la misma cuenta daría del orden de decenas de ms con un viaje de 1 a 2 ms; es un cálculo, no una medición.

## 5. Arranque en frío (dato aparte)

`prender.ps1` (start-instances, espera de running, SSM Online y `/health/ready` 200 por HTTPS): de 16:17:53 a 16:18:45, es decir **52 s** (una sola medición, 2026-10-18).

## 6. Texto sugerido para el LaTeX

> Las consultas desde la instancia a Redis (Upstash) y a PostgreSQL (Supabase, São Paulo) tardan 124 ms cada una (n = 50, conexión reutilizada), contra 43 a 48 ms desde un cliente en Argentina. Un evento requiere unos 20 viajes secuenciales (16 a Redis y 4 estimados a PostgreSQL), lo que da 2,48 s, valor que coincide con los 2,49 s que la API informa para el procesamiento del evento. La latencia extremo a extremo en la nube (p95 de 3,1 s) está dominada, por lo tanto, por la distancia entre la instancia y los servicios de datos y por la cantidad de viajes, y no por el cómputo del modelo.

## 7. Qué no se midió

La región real de Upstash (se infiere), la cantidad exacta de viajes de Postgres por evento (se estima), el tiempo de un `INSERT` real con el trigger de la cadena de hashes (ya medido aparte en `ensayo_pool_hash_chain_20260909.md`, local), la variación a lo largo del día y con otra región de despliegue.
