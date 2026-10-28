# G7: costo y latencia del flag Markov (2026-10-28)

## 1. Cache del perfil

`markov_service.actualizar` re-sumaba los conteos de los 90 días en cada evento (comentario `ponytail:`). Ahora el perfil sumado se guarda en un cache en proceso (`_cache`, LRU de `CACHE_MAX=4096`) bajo `perfil_id`, un uuid que se renueva cada vez que cambia `dias` (al cerrar el día). Un reset, otro proceso o un blob viejo sin la clave recalculan: no hay forma de leer un perfil de otro estado. Test `test_cache_del_perfil_da_el_mismo_score`: **mismo score y LLR exactos** con y sin cache en 8 días, y una entrada por día con perfil. Suite de Markov: 13 passed.

## 2. Latencia de `process_event` y RAM

`scripts/analysis/costo_flag.py` (FakeRedis, sin Postgres ni IAM, escrituras best-effort anuladas para no medir tracebacks; tracemalloc encendido en todas las corridas, así que las latencias absolutas están infladas por igual). Latencia de los días con perfil (4.º en adelante). Salidas: `data/sandbox/20261028b/g7/costo_*.json` [V].

| config | uids × días × eventos/día | ms media | p50 | p95 | pico tracemalloc |
|---|---|---|---|---|---|
| v1 (LSTM) | 50 × 6 × 20 | 37,8 | 32,3 | 49,4 | 5,3 MB |
| Markov con cache | 50 × 6 × 20 | 35,3 | 32,8 | 48,6 | 3,1 MB |
| Markov sin cache | 50 × 6 × 20 | 34,2 | 33,3 | 41,3 | 2,2 MB |
| Markov con cache | 1.000 × 4 × 3 | 31,4 | 30,6 | 35,3 | 11,5 MB |
| v1 (LSTM) | 1.000 × 4 × 3 | 31,7 | 30,6 | 38,7 | 8,8 MB |

**Lectura.**
- Con el volumen de CLUE/demo (decenas de eventos por uid y día, 3-5 días de perfil) el flag **no cambia la latencia**: las tres configuraciones quedan en 31-38 ms por evento en este entorno, dominadas por lo común (ISO, baseline personal, serialización del estado). Apagar el LSTM no se nota porque con el flag apagado el LSTM solo infiere al cerrar un chunk de 50 eventos.
- El cache **no aporta** a este volumen (perfil de pocos días; la diferencia está dentro del ruido) y suma ~1 MB por cada 50 uids en el proceso. Se justifica para el dominio host (miles de eventos por día y 90 días de perfil), donde la re-suma por evento crece con la ventana [I, no medido: no hay datos de host con ese volumen].
- RAM: 11,5 MB de pico con 1.000 uids y el flag contra 8,8 MB de v1 (+2,7 MB: estado Markov + cache); despreciable frente a los ~33 MB de la API (RNF-02).

## 3. Verificación de este `/goal`

- Suite de la API (`SUPABASE_DB_URL=` vacío, FakeRedis): **518 passed, 4 skipped** (`data/sandbox/20261028b/pytest_api.log`), incluido `test_iam_eventos` con el reloj fijo.
- `ensayo_demo_pep.py` con los flags apagados: primer alto en el evento 15, crítico en el 44, `terminar_y_denegar` confirmado por el agente; igual que `16_` (`data/sandbox/20261028b/demo_pep_flags_off.txt`) [V].
- `run_regression_test.py` con todos los flags apagados (`data/sandbox/20261028b/regresion/flags_off.txt`): `FALLO: 6 discrepancia(s)`, **las mismas 6 con valores idénticos** a `16_` §5 (`diff` sin diferencias) y 23 [WARMUP]. Ninguna discrepancia nueva: el default no cambió [V].
- SHA-256 de los 9 artefactos al final (`data/sandbox/20261028b/hash_final.json`): **idéntico** al inicial y al cierre del primer `/goal` (`cmp` sin diferencias) [V].
