# E75 / X2b: origen de las cifras del capítulo 10 frente al juego de modelos vigente

Fecha: 2026-10-08. Rama `analysis/e75-origen-cifras`, creada desde `82c298c` (rama del cierre de modelos; los cambios del cierre siguen sin commitear en el working tree y no forman parte de este commit). No se reentrenó, no se sobrescribió ningún artefacto (MD5 de los 12 archivos del set vigente iguales antes y después), no se ejecutó enforcement, nada contra AWS ni contra Redis/Postgres reales (todas las corridas con `SUPABASE_DB_URL=` vacío y FakeRedis; los traceback "SUPABASE_DB_URL no configurada" del log son esperados).

**Certeza.** **Confirmado** = leído en código, artefacto, output commiteado o recalculado en esta sesión. **Inferido** = deducido de documentación o de coincidencias numéricas. **No determinable** = no se puede saber desde el repo.

**Respuesta corta.** Ninguna de las cifras de modelo del capítulo 10 sale del juego vigente. Las de IsolationForest, LSTM y percentiles del híbrido son outputs de notebooks de la corrida manual del **23/08** (candidato que RF-21 rechazó). Las de 10.6, Jaccard y RNF-01 se midieron el **04/10 en otra PC** (Windows 10 19045, commits de fedemuntaabski), cuyo disco tenía artefactos de esa misma corrida. Pearson es del 26/08, sin script versionado. Recalculadas contra el vigente: cambian todas salvo Jaccard y el máximo de la curva (33,3 %).

---

## 1. Juego de modelos vigente hoy

Fuente principal: `docs/analysis/sesion_higiene_pipeline_20261006.md` §1 (decisión "opción 2"), MD5 y fechas verificados hoy en disco.

| Artefacto | Archivo | Fecha (mtime) | MD5 | Origen | Certeza |
|---|---|---|---|---|---|
| IsolationForest | `scripts/models/isolation_forest.joblib` | 2026-09-02 11:13 | `70d292c1…` | Fase4, corrida manual del 02/09 (`docs/general/rf21_promocion_real_intento2_20260902.md`, `historial_reentrenamientos` id=17) | Confirmado |
| Resultados test ISO | `scripts/models/isoforest_test_results.parquet` | 2026-09-02 11:13 | `1fe5c778…` | ídem | Confirmado |
| LSTM autoencoder | `scripts/models/lstm_autoencoder.keras` | 2026-09-02 11:32 | `02171124…` | Fase5, misma corrida | Confirmado |
| Umbral LSTM / test LSTM | `scripts/models/lstm_threshold.pkl`, `lstm_test_results.parquet` | 2026-09-02 11:32 | `45ba87ba…`, `abed2035…` | ídem | Confirmado |
| Escaladores | `data/feature/scaler_isoforest.pkl`, `scaler_lstm.pkl` | 2026-09-02 11:12-11:13 | `43e58164…`, `52e4ae39…` | Fase3, misma corrida | Confirmado |
| Codificación de tipos | `data/feature/type_encoding.pkl` | 2026-09-02 11:11 | `f039f8c5…` | ídem | Confirmado |
| Config del híbrido | `models/score_hibrido/config_score_hibrido.json` | 2026-09-02 11:38 | `7dbf6050…` | Fase6, misma corrida (único productor desde 06/10) | Confirmado |
| Referencias de percentil | `models/score_hibrido/iso_train_reference.pkl`, `lstm_user_mean_error_train_reference.pkl` | 2026-10-06 15:11 | `f147b1e7…`, `bea169bb…` | Regeneradas el 06/10 con `export_train_references.py` desde las salidas de Fase6 del 02/09 (antes eran del 28/08, de otro modelo) | Confirmado |
| Salidas offline de Fase6 | `data/processed/score_hibrido/*` | 2026-09-02 11:38 | `score_hibrido_final.csv` `9380aa16…` | Fase6, 02/09 | Confirmado |

Contexto: es el set que RF-21 **rechazó** el 02/09 (regla vieja `nuevo <= vigente`); quedó en disco porque en esa fecha no existía el respaldo/restauración, y el 06/10 se adoptó como vigente por ser el único set completo y coherente (ningún backup tenía scalers y codificación propios). El cierre del 08/10 lo confirmó (`CLAUDE.md`, "Estado final de los modelos").

**Filas vigentes de `metricas_modelo`.** Última transcripción documentada: ids 15 (`iso`, 0,007928, n=12.235) y 16 (`lstm`, 0,115535, n=37.254), `es_vigente=True`, 2026-08-22 (`docs/general/diagnostico_estado_real_20260825.md:118-119`; las corridas del 25/08 y 02/09 insertaron filas con `es_vigente=False`). **Esas filas describen el juego del 22/08, no el set cargado hoy** (el del 02/09 da 0,008091 / 0,122532). El gate nuevo usa `modelo='benchmark_dev'` y la migración 010 no se corrió, así que no hay fila que represente al set vigente. Certeza: inferido (no se consultó Supabase).

**Diferencias con el juego del 22/08.**

| | 22/08 | vigente (02/09 + ref. 06/10) | Fuente |
|---|---|---|---|
| Datos de entrada | `clue.json` (la tabla `eventos_crudos` estaba vacía o casi) | `clue_combinado.json` = `clue.json` + 92 eventos de `eventos_crudos` (27 replays de CLUE + 65 de test, `C2_datos_v1.md`) | `rf21_promocion_real_intento2_20260902.md` §1 |
| Test ISO | 12.235 uid-días, 97 anomalías (0,79 %) | 12.236, 99 (0,81 %) | `rf21_metricas_hotswap.md:96`; recalculado hoy |
| LSTM error medio test | 0,115535 | 0,1225 | ídem |
| LSTM tasa de anomalías test | 4,51 % | 4,18 % (umbral 0,1180) | `rf21_metricas_hotswap.md:56`; recalculado hoy |
| uids del híbrido offline | 908 | 909 | `score_hibrido_final.csv` |
| Referencias de percentil | propias de su corrida (no documentadas) | regeneradas 06/10 desde la corrida del 02/09 | higiene §1b |
| Archivos | **no se conservan completos en disco**: los pisaron las corridas del 23/08 y 25/08 (sin respaldo en esa época) | en `scripts/models/`, `data/feature/`, `models/score_hibrido/` | higiene §1a; inferido |

La fecha de entrenamiento de los artefactos del 22/08 no está documentada (solo la fecha en que se calcularon sus métricas): no determinable. IsolationForest es determinista con los mismos datos, por eso 97/12.235 aparece igual en julio, 22/08, 23/08 y 25/08.

---

## 2. Origen de cada cifra del documento

| Cifra del documento | Fuente | Fecha | Juego de artefactos | Certeza |
|---|---|---|---|---|
| RNF-01: p95 14,91 ms, p99 148,87 ms, 1000 eventos | `scripts/analysis/bench_rnf01_latencia.py` → `scripts/analysis/bench_rnf01_resultado.json` (`cliente_e2e_ms`); informe `benchmark_rnf_pfi75.md` (raíz). Commit `3bb99a2` | 2026-10-04 (fedemuntaabski) | PC distinta (Windows 10 19045, Intel, 15,9 GB), FakeRedis. El JSON solo dice `artefactos_cargados: true`. Por `metricas_sin_etiquetas.py` del mismo día en la misma PC, el disco tenía la corrida del 23/08 | Valor y fuente: confirmado. Juego: inferido |
| ISO 0,79 % (97 de 12.235) | Output commiteado de `scripts/Fase4_forest.ipynb` ("Anomalías detectadas en test: 97 de 12235 (0.79%)"), presente desde `1d9e5e6` (08/07); repetido por `metricas_sin_etiquetas.py` en `dataset_metricas_pfi75.md` §4.4 (04/10) | julio–23/08 | Juegos de julio, 22/08, 23/08 y 25/08 (ISO idéntico entre ellos); **no** el vigente | Confirmado |
| LSTM 3,99 % (1.487 de 37.254) | Output commiteado de `scripts/Fase5_autoencoders.ipynb`, introducido en `aac4eb8` (25/08 12:30, antes de la corrida automática de esa tarde) | corrida del 23/08 | Candidato del 23/08, rechazado por RF-21 | Inferido (ver fila siguiente) |
| LSTM error medio 0,1248 y umbral 0,1368 | Outputs de Fase5 (`mean: 0.1248`, `percentil 95 de train: 0.1368`) y Fase6 (`media=0.1248`, `lstm_threshold … 0.1368`), mismo commit `aac4eb8` | corrida del 23/08 | 0,1248 = 0,124841, métrica LSTM del candidato del 23/08 (`metricas_modelo` id=20). Fase1 c4 de esos outputs cuenta 50.522.931 líneas = `cantidad_eventos` de la fila id=14 (23/08) | Inferido (dos coincidencias independientes) |
| Híbrido mediana 41,6, p95 70,2, p99 82,6 | Output de `scripts/Fase6_score_hibrido.ipynb` celda 32 (`e206e063`): `p50=41.57 \| p95=70.20 \| p99=82.55` sobre `risk_score_hibrido` (post-decaimiento) de `df_dia`. Commit `aac4eb8`; también citado en `dataset_metricas_pfi75.md:79` | corrida del 23/08 | Candidato del 23/08 | Inferido |
| Pearson −0,20 (234 usuarios) | `docs/general/diagnostico_correlacion_iso_lstm_20260826.md` (solo en `origin/analysis/correlacion-iso-lstm`, `82edefb`): r = −0,2010, p = 0,002, sobre `data/processed/score_hibrido/{isoforest,lstm}_risk_full.parquet` (908 uids → anterior al 02/09). **Sin script versionado** | 2026-08-26 (fedemuntaabski) | Salidas de Fase6 de una corrida anterior al 02/09 en otra PC; cuál exactamente, no determinable | Valor: confirmado. Juego: no determinable |
| Jaccard 0,111 (15 usuarios) | `scripts/analysis/metricas_sin_etiquetas.py`; `dataset_metricas_pfi75.md:101` (26 uids con anomalía IF, 34 LSTM, 6 en ambos) | 2026-10-04 | PC de fedemuntaabski, artefactos de la corrida del 23/08 (el mismo script reprodujo ahí 0,79 % y 3,99 %) | Valor: confirmado. Juego: inferido |
| 10.6: 15 usuarios, E1-E4, atribuibles con umbral 70 (E4 2/15; total 4/60) y 16,8 % de usuario-días sin inyección en alto | `scripts/analysis/validacion_escenarios.py`; informe `validacion_escenarios_pfi75.md` (raíz). Commits `3bb99a2`/`05d98db` | 2026-10-04 | Misma PC y artefactos que la fila anterior. Las referencias de percentil de esa PC no están documentadas | Valor: confirmado. Juego: inferido |
| 10.6: sensibilidad por umbral, máximo 33,3 % en E4 con t=55 | `scripts/analysis/curva_umbral.py` sobre los CSV de la corrida anterior; informe `curva_umbral_pfi75.md` (raíz) | 2026-10-04 | ídem | ídem |

Los CSV originales de `reports/validacion_escenarios/` no están en esta PC (`reports/` está gitignoreado), así que no se pudo comparar uid por uid con la corrida del 04/10.

---

## 3. Recalculadas contra el juego vigente

Entorno: esta PC (Windows 11 26200, AMD, 31 GB, Python 3.11.9 del `.venv`), `SUPABASE_DB_URL=` vacío, FakeRedis, `IAM_PROVIDER=none`, SMTP y Gemini vacíos. Salidas al scratchpad, nada nuevo en el repo (`bench_rnf01_resultado.json` intacto; `reports/validacion_escenarios/` creado por los scripts y movido al scratchpad al terminar).

| Script | Duración | Cifras |
|---|---|---|
| `scripts/analysis/metricas_sin_etiquetas.py` | 1 s | ISO, LSTM, Jaccard |
| `scripts/analysis/bench_rnf01_latencia.py --out <scratchpad>` | 27 s | RNF-01 |
| `scripts/analysis/validacion_escenarios.py` (15 uids, seed 42) | 164 s | 10.6 |
| `scripts/analysis/curva_umbral.py` | 2 s | curva de 10.6 |

| Cifra | Anterior | Vigente | Cómo | Certeza |
|---|---|---|---|---|
| RNF-01 p95 | 14,91 ms | **13,01 ms** | script | Confirmado. **Ojo:** cambió también el hardware; la latencia no depende en forma apreciable del juego de modelos, así que la diferencia es sobre todo de la máquina |
| RNF-01 p99 | 148,87 ms | **108,93 ms** | script (media 12,98; p50 10,15; máx 873,52; 1000/1000 ok) | ídem |
| ISO tasa de anomalías en test | 0,79 % (97/12.235) | **0,81 % (99/12.236)** | script | Confirmado |
| LSTM tasa de anomalías en test | 3,99 % (1.487/37.254) | **4,18 % (1.558/37.254)** | script | Confirmado |
| LSTM error medio | 0,1248 | **0,1225** | script | Confirmado |
| LSTM umbral (p95 de train) | 0,1368 | **0,1180** | script (lee `lstm_threshold.pkl`) | Confirmado |
| Híbrido mediana / p95 / p99 | 41,6 / 70,2 / 82,6 | **42,0 / 69,3 / 82,8** (p90 61,1; media 42,73; 61.284 filas, 909 uids) | **sin script**: la cifra sale de una celda de Fase6, y re-ejecutar Fase6 sobrescribe artefactos. Valor obtenido por lectura directa de cuantiles de `risk_score_hibrido` en `data/processed/score_hibrido/score_hibrido_final.csv` (salida de Fase6 del 02/09, parte del set vigente), mismo cálculo que la celda 32 | Inferido (lectura, no recálculo con script; asume que `score_final` = `df_dia` de la celda 32) |
| Pearson (234 usuarios) | −0,20 | **no recalculado: no hay script versionado.** Referencia: el diagnóstico del 06/10 midió −0,218 ad-hoc con los modelos del 02/09 pero con las referencias viejas del 28/08 (`docs/analysis/diagnostico_entrenamiento_modelos.md:205,248`) | — | No determinable con el vigente |
| Jaccard (15 usuarios) | 0,111 | **0,111** (26 IF, 34 LSTM, 6 ambos: igual) | script | Confirmado |
| 10.6 atribuibles ≥ alto, por escenario | E1 1, E2 1, E3 0, E4 2 (total 4/60) | **E1 0, E2 1, E3 0, E4 2 (total 3/60)** | script | Confirmado |
| 10.6 detectados ≥ alto (bruto) / ya en alto antes | 3/2, 3/2, 2/2, 4/2 | 2/2, 3/2, 2/2, 4/2 | script | Confirmado |
| 10.6 crítico | 0/60 | 0/60 | script | Confirmado |
| 10.6 máximo de la curva atribuible | 33,3 % (E4, t=55) | **33,3 % (E4, t=55; también t=65)** | script | Confirmado |
| 10.6 usuario-días sin inyección en alto o crítico | 16,8 % (109/650) | **15,4 % (100/650)**; completa 14,3 % (79/553), parcial 21,6 % (21/97) | script | Confirmado |

Salvedades de 10.6: la entrada también cambió además del modelo (`clean_valid_*.parquet` tiene hoy 8.494.616 eventos contra 8.494.589 del 04/10, por los eventos reales del 02/09), y cambian hardware y Python. No se puede separar cuánto de la diferencia es del modelo. Con 15 uids, un uid = 6,7 pp: E1 bajando de 1 a 0 es un solo usuario.

---

## 4. Benchmark: tres cifras del informe contra `metricas_v1_holdout.csv`

Fuente: `data/benchmark/ampliado/metricas_v1_holdout.csv` (360 filas), subconjunto `HOLDOUT`. Tablas en `docs/analysis/informe_final_modelos.md:105, 129, 141`. En el CSV, `hibrido_decay` es el híbrido de producción y, para los modelos híbridos, `recall_70`/`fpr_70` son nivel ≥ alto con piso (`scripts/benchmark/metricas.py:48-49`).

| Tabla | Celda | Informe | CSV | Resultado |
|---|---|---|---|---|
| 5.1 | S2 k=10, sin país, híbrido HOLDOUT (ROC-AUC) | 0,80 [0,76–0,84] | `hibrido_decay` 0,7983 [0,7613–0,8406] | Coincide |
| 5.2 | S2 k=5, recall ≥ alto con país | 0,99 [0,98–1,00] | `hibrido_decay` `recall_70` 0,9900 [0,9800–0,9982] | Coincide |
| 5.3 | negativos HOLDOUT, ISO ≥ 70 | 0,31 [0,19–0,44] | `iso` `fpr_70` 0,3107 [0,1887–0,4448] | Coincide |

Adicional (sin elegirla al azar): 5.1 S2 k=10 ISO HOLDOUT 0,88 [0,82–0,93] = CSV 0,8780 [0,8193–0,9283].

**Positivos y negativos HOLDOUT por escenario** (iguales con y sin país, y para `iso`/`lstm`/`hibrido`/`hibrido_decay`):

| Escenario | n_pos | n_neg |
|---|---|---|
| S1_similar | 608 | 5.894 |
| S1_disimil | 699 | 5.894 |
| S2_k2, S2_k5, S2_k10 | 599 cada uno | 5.894 |
| S2_archivos_k2, _k5, _k10 | 599 cada uno | 5.894 |
| S3 | 599 | 5.894 |

La fila `lstm_seq` (por secuencia, no por usuario-día) usa otra unidad: n_neg 13.398 y n_pos entre 310 y 1.690 según escenario. En `HOLDOUT_sin_insample_v1` los números son menores.

**Precisión del híbrido en nivel alto: no está en el CSV.** Solo hay `prec_at_k` (precisión en los k primeros por score), que no es lo mismo. No se calculó.

Certeza de la sección: confirmado.

---

## 5. Gate de promoción

- **Commit: ninguno.** `scripts/benchmark/gate_promocion.py`, `api/tests/test_gate_promocion.py` y `api/app/scoring/sql/010_metricas_modelo_gate_benchmark.sql` están sin trackear, y `api/app/scoring/metricas_service.py`/`reentrenamiento_scheduler.py` están modificados sin commitear en el working tree heredado de `docs/s6b-verificacion`. `git log --all` sobre esos archivos no devuelve nada. En `HEAD` (`82c298c`) sigue la regla vieja `nuevo <= vigente`. Confirmado.
- **Márgenes:** `api/app/scoring/metricas_service.py:45` `MARGEN_AUC = 0.02` y `:46` `MARGEN_FPR = 0.01` (working tree); se aplican en `:86-87`. Confirmado.
- **¿Lo usa el reentrenamiento programado?** En el working tree sí: `reentrenamiento_scheduler.py:142` llama a `metricas_service.comparar_y_promover(reentrenamiento_id, respaldo)`, que es la versión con gate. Pero: (a) no está commiteado, así que ninguna rama ni despliegue lo tiene; (b) la escritura en `metricas_modelo` falla (best-effort) hasta que se corra la migración 010; (c) en la EC2 el scheduler está apagado (`SCORING_DISABLE_SCHEDULER=1`) y la release instalada es `c8c52f2` (06/10, `docs/infra/plan_b_sesion2b.md`), anterior al gate; (d) el gate nunca corrió desde el scheduler: solo se demostró con `gate_promocion.py` (vigente contra sí mismo promueve; `artifacts_v2` se rechaza por FPR, logs `data/benchmark/ampliado/gate_*.log`). Confirmado (a, b, c según documentos); (d) confirmado por `docs/analysis/sesion_cierre_modelos_20261008.md`.

---

## 6. Corridas reales de reentrenamiento

Filas de `historial_reentrenamientos` transcriptas en la documentación (no se consultó Supabase):

| id | Fecha | Actor | Qué fue | Comparación | Fuente |
|---|---|---|---|---|---|
| 6 | 22/08 | `scheduler-automatico` | Corrida temprana del scheduler, `cantidad_eventos=1`, `variacion_metrica` sin actualizar: no llegó a comparar | ninguna | `diagnostico_estado_real_20260825.md:90, 98-103` |
| 9, 10 | 22/08 | `validacion-rf21-real` / `-simulado` | Validación del mecanismo de hot-swap (camino 2 con métrica ISO fabricada), no reentrenamiento | 1 promoción "empata", 1 rechazo simulado | `rf21_metricas_hotswap.md:85-140` |
| 14 | 23/08 | `manual-corrida-real` | Pipeline manual + `comparar_y_promover()` manual, transcripto a mano | **rechazo** (LSTM 0,115535 → 0,124841) | `diagnostico_estado_real_20260825.md:91-93` |
| 15 | 25/08 | `scheduler-automatico` | Primera corrida 100 % automática | **rechazo** (LSTM → 0,117471) | `rf20_rf21_corrida_automatica_real_20260825.md:60-80` |
| 17 | 02/09 | `manual-corrida-real` | Segundo intento manual, 92 eventos de `eventos_crudos` (27 replays + 65 de test) | **rechazo** (ISO → 0,008091, LSTM → 0,122532) | `rf21_promocion_real_intento2_20260902.md` |

**Reconciliación.** Hubo **tres** corridas reales con comparación, las tres rechazadas (23/08, 25/08, 02/09), más una corrida automática incompleta (id=6) que no comparó nada, y dos filas de validación que no son reentrenamientos. El "dos rechazos" de `docs/analysis/diagnostico_entrenamiento_modelos.md:17, 216` no enumera las corridas: la sección F.2 que lo sustenta usa como evidencia la comparación ISO del 02/09 (0,007928 → 0,008091) y la de LSTM entre el backup previo al 02/09 y el modelo actual. Lo más probable es que haya contado los dos intentos manuales que la documentación llama "intento" e "intento 2" (`docs/general/rf21_promocion_real_intento2_20260902.md` se presenta como "repetición del intento" del 23/08; el informe de ese primer intento que cita, `docs/general/rf21_promocion_real_rechazada_20260823.md`, no existe en el repo) y no la corrida automática del 25/08, documentada en otro archivo (`rf20_rf21_…`). Certeza: tres corridas, inferido (de documentos); motivo de la diferencia, inferido. La conclusión de F.2 (rechazos decididos por ruido) vale también para la del 25/08: LSTM empeoró 0,0019 (0,115535 → 0,117471).

---

## 7. Despliegue plan B: ¿prueba de extremo a extremo?

**No hay evidencia en `docs/infra/` de una prueba agente → HTTPS (Caddy) → API en EC2 → puntaje → panel.** No determinable que se haya hecho; lo documentado es esto:

| Fecha | Qué se probó | Resultado | Documento |
|---|---|---|---|
| 2026-10-06 (sesión 2) | Caddy instalado por SSM, certificado ACME para `3-147-149-208.sslip.io`; dashboard subido | `https://…/api/health/ready` → 200; `https://…/` → 200 con el HTML del dashboard; `http://` → 308; `/api/docs` y `/api/openapi.json` → 404; stop+start: Caddy y uvicorn vuelven solos | `docs/infra/plan_b_sesion2.md` §3 (a-f) |
| 2026-10-06 (sesión 2b) | Release de API y dashboard desde el commit `c8c52f2` | `/api/health/ready` → 200 con TLS verificado, `{"status":"ready","artefactos_cargados":true,"redis_ok":true}`; dashboard → 200, bundle `index-DO0bF9dk.js` | `docs/infra/plan_b_sesion2b.md` §3-4 |

`plan_b_sesion2.md` §4 ("Correr el agente contra AWS") da **solo el comando** (`python -m agent.main --api-url https://3-147-149-208.sslip.io/api`), sin resultado. No hay registro de un `POST /eventos` desde un agente a la EC2, de un puntaje devuelto ni de un usuario visto en el panel desplegado. Tampoco de un login en el dashboard de AWS. Certeza: confirmado que no figura en los documentos; si se hizo fuera de ellos, no determinable.

**¿Quedó apagada?** Sí, según el último documento: instancia `i-0b2a6179e41985b60` **stopped** al cierre de las sesiones 2 y 2b del 06/10 (`apagar.ps1` + `describe-instances` aparte; `plan_b_sesion2.md:77, 95`, `plan_b_sesion2b.md:70`). Costo fijo con todo apagado: Elastic IP (~USD 3,65/mes) y EBS de 30 GB. No hay documento posterior en `docs/infra/`. Estado actual: no determinable sin consultar AWS (no se hizo).

Notas: la release de la EC2 (`c8c52f2`, 06/10) es anterior al cierre de modelos y al gate. Qué artefactos sirve la EC2 tampoco está verificado (`diagnostico_entrenamiento_modelos.md`, "siguen abiertos").
