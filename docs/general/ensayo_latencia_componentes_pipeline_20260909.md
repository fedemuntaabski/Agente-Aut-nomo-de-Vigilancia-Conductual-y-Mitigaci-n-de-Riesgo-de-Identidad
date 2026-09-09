# Ensayo de latencia: descomponer los ~3.1s de `POST /eventos`

**Fecha**: 2026-09-09. **Tipo de sesión**: medición pura — sin cambios de código, sin commits, sin
propuestas de optimización. Microbenchmarks en proceso, sin pasar por el request HTTP completo,
mismo criterio que `ensayo_trigger_hash_chain.py`. Ningún componente medido acá toca Postgres.

## Contexto

`docs/general/ensayo_pool_hash_chain_20260909.md` midió ~3.1s de latencia base por `POST /eventos`
(concurrencia=1) y descartó pool Postgres (hold-time <1ms) y trigger de hash chain (+0.04-0.06ms)
como causa. Señaló 4 sospechosos sin medir ninguno: inferencia IsoForest, inferencia LSTM, las dos
rondas Redis `WATCH/MULTI/EXEC` de `update_state()`, y la llamada a IAM. Esta sesión los mide.

## Metodología

Un solo script, `scripts/ensayo_latencia_componentes_pipeline.py`, corrido con `iam_mock/` real
corriendo (puerto 8002) y Redis descartable en Docker (puerto 6381) — ningún componente pasa por la
API HTTP completa, cada función se llama directo en proceso:

- **IsoForest** (`score_isoforest`): `feature_dict` real, sacado de reproducir los primeros 3000
  eventos reales de `reports/score_hibrido/regresion_fase7/big-maroon-lynx-radiocontroller.jsonl`
  (uid con 5 años / ~59k eventos reales) contra un `IsoDayState` local — mismo mecanismo que
  `hybrid_service._mutate`, sin Redis ni HTTP. N=200 llamadas sobre ese `feature_dict` fijo.
- **LSTM**: el mismo replay construye un `LstmState` maduro real (60 chunks de 50 eventos
  completados sobre los 3000 eventos). Se midieron por separado:
  - `compute_lstm_user_risk()` — lo pedido literal. N=200.
  - `update_lstm_buffer()`, desglosado por lo que se descubrió al leer el código (no está en
    `compute_lstm_user_risk`, que solo agrega `error_sum`/`chunks_completed` ya calculados): el
    autoencoder Keras corre **dentro de `update_lstm_buffer()`**, y solo cuando el buffer completa
    un chunk de 50 (1 de cada 50 llamadas) — las otras 49 son un append en memoria. Se midieron los
    60 cierres de chunk reales que ocurrieron durante el replay (no forzados), y las 2940 llamadas
    normales.
- **Redis**: `update_state(uid, lambda s: s)` — closure no-op, aísla el costo puro del round-trip
  (`WATCH`+`GET`+`MULTI/SET`+`EXEC`) contra Redis real, separado de cualquier cómputo. N=200.
- **IAM**: `get_iam_provider().resolve(uid)` directo (sin pasar por el cache Redis de
  `iam_service.py`), contra `iam_mock/` corriendo local, uid real del dataset (`test-uid`). N=200,
  usando `IAM_MOCK_URL` **tal cual está configurada por default en el código** (`http://localhost:8002`).

## Resultados

| Componente | n | mean | p50 | p95 | max |
|---|---|---|---|---|---|
| IsoForest (`score_isoforest`) | 200 | 8.96 ms | 8.82 ms | 10.03 ms | 13.62 ms |
| LSTM (`compute_lstm_user_risk`) | 200 | 0.0093 ms | 0.0091 ms | 0.0098 ms | 0.025 ms |
| LSTM (`update_lstm_buffer`, caso normal) | 2940 | 0.0019 ms | 0.0018 ms | 0.0025 ms | 0.0108 ms |
| LSTM (`update_lstm_buffer`, cierre de chunk) | 60 | 195.67 ms | 127.11 ms | 134.52 ms | **4186.62 ms** |
| Redis (`update_state`, una ronda) | 200 | 1.117 ms | 1.052 ms | 1.245 ms | 8.326 ms |
| IAM (`resolve`, vía `localhost`, default real) | 200 | **1025.0 ms** | 1026.6 ms | 1031.5 ms | 1033.2 ms |

### Hallazgo no pedido pero necesario: el número de IAM tenía que verificarse, no asumirse

1025ms por llamada a un mock local que responde en milisegundos (confirmado con `curl`: <300ms
incluyendo arranque del proceso `curl`) no cuadraba. Se verificó con evidencia directa, no se
adivinó: un `requests.get` aislado a `http://localhost:8002/...` tarda consistentemente ~1.01-1.03s;
el mismo request a `http://127.0.0.1:8002/...` (mismo mock, mismo puerto, mismo proceso) tarda
**9.56 ms mean / 14.9 ms p50** — 100x más rápido. La causa es resolución de `localhost` en esta
máquina (Python intenta IPv6 `::1` primero, nada escucha ahí, y solo cae a IPv4 tras un lapso
cercano al timeout configurado — `IAM_TIMEOUT_SEC=1.0`), no el mock en sí ni la red. **Es relevante
para este ensayo, no un artefacto de la medición**: `IAM_MOCK_URL` (`iam_providers.py`) usa
`"http://localhost:8002"` como default real en el código — cualquier instancia del proyecto corriendo
en una máquina con este mismo comportamiento de resolución paga este costo en producción tal cual,
sin que nadie lo haya tocado. No se investiga más ni se propone arreglo — eso es una decisión de otra
sesión; acá solo se deja documentado con la comparación `localhost` vs `127.0.0.1` como evidencia.

### Nota sobre el `max_ms` de 4186 ms en cierre de chunk LSTM

El `p95` (134.5 ms) y el `max` (4186.6 ms) del cierre de chunk están muy separados — consistente con
un único cierre de chunk (probablemente el primero de los 60, en un proceso recién arrancado)
pagando el costo de "primera inferencia" de TensorFlow (construcción de grafo/autotuning de
kernels), mientras los siguientes 59 estabilizan en ~127-135 ms. No se aisló ese caso puntual dentro
de esta sesión — queda como dato observado, no como conclusión cerrada.

## Suma vs. total medido

**No se puede sumar "un" número de LSTM** — depende de si el evento cierra un chunk (1 de cada 50) o
no (49 de cada 50). Se comparan ambos casos contra los ~3119 ms medidos en el ensayo anterior
(concurrencia=1, uid nuevo — que por construcción nunca puede cerrar un chunk en su primer evento,
así que el caso relevante para esa comparación puntual es el "caso normal"):

| | IsoForest | LSTM | Redis (×2 rondas) | IAM | **Suma** |
|---|---|---|---|---|---|
| Evento típico (no cierra chunk) | 8.96 ms | 0.0019 + 0.0093 ≈ 0.011 ms | 2 × 1.117 = 2.23 ms | 1025.0 ms | **≈ 1036.2 ms** |
| Evento que cierra chunk (1/50) | 8.96 ms | ~127-135 ms (excl. outlier) + 0.0093 ms | 2.23 ms | 1025.0 ms | **≈ 1163-1171 ms** |

Contra el total real medido la sesión anterior (~3119 ms, caso "evento típico" por ser uid nuevo):

**Suma explicada: ≈1036 ms. Total real: ≈3119 ms. Falta explicar ≈2083 ms (~67% del total).**

## Qué falta explicar

La suma de los 4 componentes pedidos no cierra la cuenta — falta ~2.08s, más de lo que cualquiera de
los 4 componentes medidos aporta individualmente (incluso IAM). Candidatos no medidos en esta sesión,
visibles por lectura de `hybrid_service.py`/`routes.py` pero sin medir (fuera del alcance de lo
pedido, quedan para otra sesión si se decide perseguirlos):

- `resolver_rol_departamento()` completo (no solo `provider.resolve()`): agrega 2 rondas Redis de
  cache alrededor de la llamada IAM (`iam_service.py`), no contadas en el número de IAM de arriba.
- `get_cached_response()`/`store_response()` del dedup por hash (`dedup_service.py`, `routes.py`):
  2 rondas Redis más, antes/después de `process_event()`.
- `push_recent_event()` (Redis `LPUSH`+`LTRIM`).
- Lecturas de config (`get_umbrales()`, `get_acciones()`, `get_notif_niveles()`,
  `get_umbral_aprendizaje()`) — cada una potencialmente una ronda Redis, se leen varias veces por
  evento.
- `personal_baseline_service` (`update_personal_baseline`, `personal_risk_percentile`,
  `blend_con_personal`) y `drift_service.check_and_rotate_anchor()` — cómputo adicional sobre las 16
  features (Welford, z-scores), no medido.
- `explicar_features()` (XAI).
- Overhead de FastAPI/Starlette/Pydantic (parseo y validación de `EventoIn`, serialización de
  `EventoScoreOut`).
- `write_evento_crudo()` ya está descartado como causa relevante por el ensayo anterior (~0.4-0.5ms).

Ninguno de estos se midió acá — nombrarlos no es afirmar que expliquen el gap, es señalar dónde
seguir si se decide cerrar la cuenta en una sesión futura.

## Qué salta como dominante

**IAM, vía la resolución de `localhost` en esta máquina, es el componente individual más caro
medido: ~1025 ms, ~33% del total real de ~3119 ms** — más que IsoForest, LSTM (caso normal) y Redis
juntos. Sigue sin ser mayoría absoluta del total (67% del total queda sin explicar por ninguno de los
4 componentes medidos), así que no se puede afirmar que IAM sea "el" cuello de botella del pipeline
completo — es el más caro de los 4 medidos, nada más. Nada de esto se traduce en una recomendación en
esta sesión, por alcance explícito.

## Reproducibilidad

```bash
# 1. Redis descartable
docker run --rm -d --name redis-ensayo -p 6381:6379 redis:7

# 2. IAM mock real
(cd iam_mock && uvicorn main:app --port 8002 &)

# 3. Ensayo (no hace falta levantar la API — todo corre en proceso)
export REDIS_URL="redis://localhost:6381/0"
python scripts/ensayo_latencia_componentes_pipeline.py

# 4. Comparación localhost vs 127.0.0.1 para IAM (diagnóstico del hallazgo no pedido)
python -c "
import time, requests
for url in ['http://localhost:8002/Users/test-uid', 'http://127.0.0.1:8002/Users/test-uid']:
    t0 = time.perf_counter(); requests.get(url, timeout=5); print(url, (time.perf_counter()-t0)*1000, 'ms')
"
```
