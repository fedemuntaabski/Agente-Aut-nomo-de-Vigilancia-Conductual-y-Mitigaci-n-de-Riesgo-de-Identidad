# Ensayo de latencia (sesión 2): la lista completa que dejó pendiente la sesión 1

**Fecha**: 2026-09-09. **Tipo de sesión**: medición pura — sin cambios de código, sin commits,
sin propuestas de optimización. Mismo entorno descartable que las sesiones anteriores (Redis
local en Docker, sin pasar por HTTP completo salvo para el componente que por definición lo
exige). El fix ya identificado de `IAM_MOCK_URL` (localhost→127.0.0.1) **no se toca acá** — es
de otra sesión.

## Contexto

`docs/general/ensayo_latencia_componentes_pipeline_20260909.md` (sesión 1) midió
IsoForest+LSTM+Redis(`update_state`)+IAM y explicó ≈1036 ms de los ≈3119 ms reales
(33%, evento típico que no cierra chunk LSTM) — quedaban ≈2083 ms (67%) sin explicar. Esa
sesión nombró, sin medir ninguno: `resolver_rol_departamento()` completo, dedup por hash,
`push_recent_event()`, 4 lecturas de config, `personal_baseline_service`, `drift_service`,
`explicar_features()` (XAI) y overhead de FastAPI/Starlette/Pydantic. Esta sesión mide esa
lista completa, en el orden en que aparecen (o se repiten) dentro de `process_event()`
(`hybrid_service.py`) y `post_evento()` (`routes.py`).

## Metodología

Un solo script, `scripts/ensayo_latencia_componentes_pipeline_2.py`, con Redis descartable en
Docker (puerto 6382) — no hace falta `iam_mock/` corriendo: ningún componente de esta sesión
vuelve a pegarle al IAM real (`resolver_rol_departamento()` se mide solo en su overhead de
cache, sin re-pagar el `provider.resolve()` ya medido en la sesión 1). Todos los componentes de
cómputo puro (`personal_baseline_service`, `drift_service`, `explainability`, Pydantic) usan
datos realistas sacados de reproducir los mismos 3000 eventos reales de
`reports/score_hibrido/regresion_fase7/big-maroon-lynx-radiocontroller.jsonl` que usó la
sesión 1 — el `PersonalBaselineState` llega "maduro" (Welford con n=3000 en las 16 features),
no fabricado a mano, para que `personal_risk_percentile` devuelva un z-score real y no `None`
por falta de muestras. N=200 por componente, salvo donde se indica.

**Componentes Redis** (una ronda cada uno, medidos directo contra la función real, no un mock):
`iam_service._get_cached`/`_store_cached` (el overhead que `resolver_rol_departamento()` agrega
alrededor del `provider.resolve()` ya medido), `dedup_service.get_cached_response`/
`store_response` (con el payload real de una respuesta `EventoScoreOut`, no un placeholder),
`redis_state.push_recent_event` (con `max_len=None`, el caso real — resuelve el límite
configurado en el momento de la escritura), y las 4 lecturas de `config_store` que
`process_event()` hace por evento (`get_umbrales`, `get_acciones`, `get_notif_niveles`,
`get_umbral_aprendizaje`).

**Componentes de cómputo puro** (sin Redis): `update_personal_baseline` (Welford sobre 16
features), `personal_risk_percentile` (z-score + RMS + CDF normal) para los dos lados
(iso/lstm — se llama hasta 2 veces por evento), `check_and_rotate_anchor` (drift) en sus 3
caminos posibles (sin ancla todavía, ancla reciente sin rotar — el caso común, y ancla vieja
con rotación + comparación de las 16 features), y `explicar_features` (XAI).

**Overhead FastAPI/Starlette/Pydantic**: es el único componente de esta sesión que por
definición no se puede medir con una llamada a función directa — hace falta pasar por la capa
ASGI (routing, inyección de dependencias, `response_model`) para que la medición signifique
algo. Se usó `fastapi.testclient.TestClient` (transporte ASGI in-process de `httpx`, sin socket
real — mismo criterio de "in-process" que el resto de los ensayos, pero es el mínimo necesario
para tocar esta capa) contra un endpoint *stub* con el mismo contrato real (`EventoIn` de
entrada, `require_agent_key` como dependencia, `EventoScoreOut` como `response_model`) pero sin
lógica de negocio — devuelve una respuesta fija. Se midieron dos variantes de autenticación
porque importan al comparar: **(a)** `SCORING_ADMIN_KEY` configurada + header correcto — el
mismo escenario exacto que el ensayo que midió los ~3119 ms reales (`ensayo_pool_hash_chain_
20260909.md` seteaba esa variable antes de arrancar uvicorn), rama que compara con
`hmac.compare_digest` y no toca Redis; **(b)** sin ninguna key configurada (fail-open), rama que
sí dispara un `SCAN` a Redis (`auth.agent_key_configurada()`) antes de dejar pasar — no es el
escenario de los ~3119 ms, se mide aparte para no mezclar ambas ramas.

También se midieron por separado `EventoIn(**evento)` (parseo+validators), `EventoIn.
model_dump()` y `EventoScoreOut(**result)` (construcción) como referencia de la porción
puramente Pydantic — ya contenida dentro del número de `TestClient` de arriba, no se suman
aparte para no contar dos veces.

## Resultados

Todas las filas con n=200. Tiempos en ms.

| Componente | mean | p50 | p95 | max |
|---|---|---|---|---|
| `iam_service._get_cached` (miss) | 0.303 | 0.268 | 0.333 | 5.357 |
| `iam_service._store_cached` | 0.292 | 0.286 | 0.324 | 0.543 |
| `dedup_service.compute_event_hash` | 0.007 | 0.007 | 0.007 | 0.026 |
| `dedup_service.get_cached_response` (miss) | 0.301 | 0.295 | 0.350 | 0.498 |
| `dedup_service.store_response` | 0.300 | 0.290 | 0.351 | 0.514 |
| `redis_state.push_recent_event` | 0.864 | 0.847 | 0.998 | 1.201 |
| `config_store.get_umbrales` | 0.271 | 0.265 | 0.314 | 0.516 |
| `config_store.get_acciones` | 0.282 | 0.271 | 0.340 | 0.566 |
| `config_store.get_notif_niveles` | 0.281 | 0.272 | 0.334 | 0.493 |
| `config_store.get_umbral_aprendizaje` | 0.278 | 0.270 | 0.320 | 0.515 |
| `update_personal_baseline` | 0.0119 | 0.0118 | 0.0120 | 0.026 |
| `personal_risk_percentile` (iso) | 0.0047 | 0.0046 | 0.0047 | 0.022 |
| `personal_risk_percentile` (lstm) | 0.0047 | 0.0046 | 0.0049 | 0.010 |
| `check_and_rotate_anchor` (sin ancla) | 0.0019 | 0.0019 | 0.0021 | 0.010 |
| `check_and_rotate_anchor` (no-op, dias<7) | **0.0007** | 0.0006 | 0.0007 | 0.006 |
| `check_and_rotate_anchor` (rotación + 16 features) | 0.0093 | 0.0091 | 0.0095 | 0.023 |
| `explicar_features` (XAI) | 0.092 | 0.085 | 0.111 | 0.857 |
| `EventoIn(**evento)` (parseo+validators) | 0.0088 | 0.0077 | 0.0117 | 0.083 |
| `EventoIn.model_dump()` | 0.0028 | 0.0022 | 0.0026 | 0.028 |
| `EventoScoreOut(**result)` (construcción) | 0.0067 | 0.0060 | 0.0075 | 0.029 |
| FastAPI/ASGI completo, `TestClient` (admin key, escenario real) | **3.281** | 3.185 | 3.769 | 10.426 |
| FastAPI/ASGI completo, `TestClient` (fail-open, con `SCAN`) | 3.960 | 3.905 | 4.410 | 4.786 |

## Suma vs. total medido

Componente por componente, para el **evento típico** (no cierra chunk LSTM, no rota ancla de
drift, dedup en miss — mismo caso que sirve de comparación en la sesión 1):

| | mean (ms) |
|---|---|
| `resolver_rol_departamento` (overhead de cache, 2 rondas) | 0.595 |
| dedup (hash + get miss + store) | 0.609 |
| `push_recent_event` | 0.864 |
| config (4 lecturas) | 1.112 |
| `personal_baseline_service` (update + 2× percentile) | 0.021 |
| `check_and_rotate_anchor` (caso común, no-op) | 0.001 |
| `explicar_features` | 0.092 |
| FastAPI/ASGI completo (incluye Pydantic) | 3.281 |
| **Suma sesión 2** | **≈ 6.57 ms** |

Sumado a los ≈1036.2 ms ya explicados por la sesión 1 (evento típico):

**Suma total explicada: ≈1042.8 ms. Total real: ≈3119 ms. Sigue sin explicarse ≈2076 ms
(≈66.6% del total).**

La sesión 2 movió la aguja de 33.2% a 33.4% explicado — un cambio despreciable. Ninguno de los
8 candidatos que la sesión 1 dejó pendientes, sumados todos juntos, llega a los 7 ms.

## Qué salta como dominante

**Nada, y eso en sí mismo es el hallazgo de esta sesión.** El componente más caro medido acá
(FastAPI/ASGI completo, ~3.28 ms) es ~300 veces más chico que el gap que quedaba por explicar
(~2076 ms). La lista completa que la sesión 1 dejó pendiente — dedup, config, `push_recent_
event`, `personal_baseline`, drift, XAI, overhead de framework — queda descartada como causa
relevante del gap: todos sus componentes son operaciones de un solo Redis round-trip local
(~0.3-0.9 ms) o cómputo puro sub-milisegundo. Ninguno se acerca, ni sumados, a la magnitud de
IAM vía `localhost` (~1025 ms, sesión 1) — y mucho menos a los ~2076 ms que siguen sin
explicarse.

## Qué falta explicar

Con la lista completa de la sesión 1 ya medida y descartada, no quedan candidatos nombrados por
lectura de código sin medir. El gap de ≈2076 ms sigue sin una explicación con evidencia directa
en esta sesión. No se investiga más allá de lo pedido — nombrar posibles causas nuevas sin
medirlas sería repetir el mismo error que esta sesión vino a corregir (asumir en vez de
verificar). Si se decide perseguir el gap en una sesión futura, lo único que se puede decir con
la evidencia de hoy es negativo: no es Postgres/pool (`ensayo_pool_hash_chain_20260909.md`), no
es el trigger de hash chain (`ensayo_trigger_hash_chain.py`), y no es ninguno de los 12
componentes medidos entre las sesiones 1 y 2 (IsoForest, LSTM en caso normal, 2 rondas
`update_state`, IAM vía `localhost`, resolución de rol/departamento, dedup, `push_recent_
event`, 4 lecturas de config, baseline personal, drift, XAI, y el framework HTTP).

## Reproducibilidad

```bash
# 1. Redis descartable
docker run --rm -d --name redis-ensayo2 -p 6382:6379 redis:7

# 2. Ensayo (no hace falta iam_mock/ ni uvicorn corriendo)
REDIS_URL="redis://localhost:6382/0" python scripts/ensayo_latencia_componentes_pipeline_2.py
```
