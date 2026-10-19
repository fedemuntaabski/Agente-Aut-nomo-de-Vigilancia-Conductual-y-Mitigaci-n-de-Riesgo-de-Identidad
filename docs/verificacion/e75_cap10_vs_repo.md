# E75 — Capítulo 10 (pruebas y resultados) contra el repo

- Repo de código: rama `e75/entrega`, SHA `80cfe2f1b3eec919d2cfa7949f92519287bbd1d7` (árbol limpio al verificar).
- Documento: `G:\Latex\PFI-Latex\chapters\pruebas.tex` (repo LaTeX, rama `e75/cap4-requerimientos`, SHA `957784d`). "l.N" = línea de `pruebas.tex`.
- Fecha de verificación: 2026-10-10. Solo lectura: no se re-ejecutó benchmark ni entrenamiento. Única ejecución: `pytest` de la API con cobertura de `metricas_service.py` (salida fuera del repo).
- "Fecha" = último commit del archivo (`git log -1`). `data/` y `reports/` están en `.gitignore` → para ellos se indica mtime.
- Abreviaturas de fuentes: `x2b` = `docs/e75/x2b_origen_cifras.md`; `x3` = `docs/e75/x3_rnf02.md`; `x4` = `docs/e75/x4_cifras.md`; `x5` = `docs/e75/x5_cifras_restantes.md`; `M` = `data/benchmark/ampliado/metricas_v1_holdout.md`; `MAN` = `data/benchmark/ampliado/manifest.json`; `IE` = `informes_codigo_e75/`.

Importante: `validacion_escenarios_pfi75.md`, `curva_umbral_pfi75.md`, `dataset_metricas_pfi75.md` (raíz) y `reports/validacion_escenarios/*` son del 04/10 y usan el juego de modelos del 23/08 (`x2b:58`, `IE/04_modelo.md:69`). Las fuentes vigentes son `x2b`, `x4`, `x5` (cfa154b, 2026-10-09) e `IE/04_modelo.md` + `IE/modelo/*` (dbfec45, 2026-10-09).

## 10.3 Pruebas funcionales

| Cifra | Valor en el documento | Fuente | Fecha | Valor encontrado | Veredicto |
|---|---|---|---|---|---|
| Cadena de decisión | l.184: 1.er evento medio, alto en el 15, crítico en el 44 | `IE/14_ensayo.md:63-76` (`ensayo_demo_pep.py`, rc=0); también `IE/18_en_vivo.md:10` | 2026-10-09 / 2026-10-10 | "primer 'medio': evento #1", "primer 'alto': evento #15", "primer 'critico': evento #44" | Coincide |
| Corrida real del planificador | l.186, l.585: ~1 h 50 min; LSTM 0,1155 → 0,1175; no promovida | `docs/general/rf20_rf21_corrida_automatica_real_20260825.md:47-49` | 2026-08-26 (mtime 2026-08-25) | 15:05:29 → 16:55:46 "~1h50min de cómputo real"; `lstm: 0.115535 -> 0.117471 (rechazado, empeora)`, `promovio=False`; historial id=15, **25/08/2026** | Coincide (corrida del 25/08, no la del 02/09; ver respuesta final) |
| Cadena de hashes 100 % (agosto) | l.187 | `docs/general/hash_chain_eventos_crudos_implementacion.md:170-173, 208-211` | 2026-08-28 | "cadena hash intacta en los 13 uid(s)" → "100% OK, 0 discrepancias"; tras inserción de prueba: 14 uids OK | Coincide (la fuente cuenta cadenas por uid) |
| 50 escrituras concurrentes PostgreSQL | l.188, l.601 | `docs/general/ensayo_pool_hash_chain_20260909.md:80-82` | 2026-09-09 (mtime 2026-10-06) | concurrencia 50: 50/50, Δ errores_postgres_total 0 | Coincide |
| 0,042 ms por inserción (septiembre) | l.188, l.601 | `docs/general/ensayo_pool_hash_chain_20260909.md:60` | 2026-09-09 | "Overhead +0.042 ms" (media, 200 INSERT; p95 +0.058) | Coincide |
| Ensayo concurrencia Redis (`scripts/ensayo_concurrencia_redis.py`) | l.170 solo "ensayos de concurrencia" (RNF-14), sin cifras | `docs/api/dependencias_upstash_supabase.md:26-32, 56-71` | 2026-08-04 / 2026-08-05 | Ver detalle abajo | Resultado documentado (sin salida cruda versionada) |

Detalle ensayo Redis (2026-08-04, contra Upstash real, mismo uid):
- Antes de la corrección: `--n 20 --workers 8` → 3/20 y 4/20 con HTTP 500 (`WatchError`, `max_retries=5` agotado).
- Corrección: `max_retries=20` + backoff con jitter.
- Después: `--n 20 --workers 8` 20/20; `--n 30 --workers 15` 30/30; `--n 20 --workers 8` 20/20 → "70/70 escrituras concurrentes sin error 500".

## 10.4 Requerimientos no funcionales

| Cifra | Valor en el documento | Fuente | Fecha | Valor encontrado | Veredicto |
|---|---|---|---|---|---|
| Tabla 10.VII CPU media / p95 / máx | l.248: 0,09 / 0,14 / 0,16 | `x3:19` | 2026-10-09 (mtime 2026-10-08) | `0.09 \| 0.14 \| 0.16` | Coincide |
| Tabla 10.VII memoria | l.250: 33,02 / 33,24 / 33,25 MB | `x3:20`; crudo `scripts/analysis/rnf02_agente.csv` | 2026-10-09 | `33.02 \| 33.24 \| 33.25` | Coincide |
| Muestras | l.235: 360 | `x3:23` | 2026-10-09 | "Muestras: 360 (… ninguna perdida)" | Coincide |
| Eventos | l.235: ~112 | `x3:25` | 2026-10-09 | "~112 durante la ventana medida … todos respondidos" | Coincide |
| RNF-01 (Tabla 10.VI, referencia) | l.212-224: 16,96 / 13,35 / 14,91 / 148,87 / 880,26 ms; 0 errores de 1000; 59 ev/s | `scripts/analysis/bench_rnf01_resultado.json` → `cliente_e2e_ms` | 2026-10-04 (mtime 2026-10-06) | media 16.96, p50 13.35, p95 14.91, p99 148.87, max 880.26, ok 1000, errores 0, 59.0 ev/s | Coincide |
| Segunda medición p95 / p99 | l.230: 13,0 / 108,9 ms | `x2b:78-79` | 2026-10-09 (mtime 2026-10-08) | 13,01 ms / 108,93 ms (media 12,98; máx 873,52) | Coincide (JSON crudo no versionado) |
| 1000 de 1000 | l.230 | `x2b:79` | 2026-10-09 | "1000/1000 ok" | Coincide |
| Otro equipo | l.230: Windows 11, AMD, 16 lógicos | `x2b:67`; núcleos en `x3:7` | 2026-10-09 | "Windows 11 26200, AMD, 31 GB"; 16 lógicos en x3 (mismo equipo, inferido) | Coincide |

## 10.5 Modelo

| Cifra | Valor en el documento | Fuente | Fecha | Valor encontrado | Veredicto |
|---|---|---|---|---|---|
| Eventos CLUE | l.259: 50.522.931 | `x5:98`; `IE/04_modelo.md:165` | 2026-10-09 | "50.523.023 = 50.522.931 de clue.json + 92 extra" | Coincide |
| Tras limpieza | l.259: 8.494.616 | `x5:100` | 2026-10-09 | "8.494.616 en clean_valid_*.parquet" | Coincide |
| Duplicados | l.259: 27 | `x5:101` | 2026-10-09 | "Las 27 reproducciones de CLUE: sí, como duplicados" | Coincide |
| Referencias de percentil regeneradas 6/10 | l.259 | `x2b:24`; mtime `models/score_hibrido/*_reference.pkl` 2026-10-06 15:11 | 2026-10-09 | "Regeneradas el 06/10 con export_train_references.py" | Coincide |
| IF tasa | l.282, l.318: 0,81 % (99 de 12 236) | `x2b:80`; `IE/04_modelo.md:161` | 2026-10-09 | "0,81 % (99/12.236)" | Coincide |
| LSTM tasa | l.283, l.320: 4,18 % (1 558 de 37 254) | `x2b:81` | 2026-10-09 | "4,18 % (1.558/37.254)" | Coincide |
| Error medio / umbral | l.322: 0,1225 / 0,1180 | `x2b:82-83` | 2026-10-09 | 0,1225 / 0,1180 (lee `lstm_threshold.pkl`) | Coincide |
| Híbrido mediana / p95 / p99 | l.324: 42,0 / 69,3 / 82,8 | `x2b:84`; `IE/04_modelo.md:155-157` | 2026-10-09 | 42,0 / 69,3 / 82,8 (41,95 / 69,34 / 82,81) | Coincide (x2b lo marca "Inferido": leído del CSV, sin script) |
| Pearson | l.326: −0,22 (234 usuarios) | `IE/04_modelo.md:77`; `x4:33` | 2026-10-09 | "234 usuarios \| −0,2183 \| 7,7·10⁻⁴" | Coincide |
| Jaccard | l.328: 0,111 (15 en común) | `x2b:86`; `IE/04_modelo.md:81,161` | 2026-10-09 | 0,111 (26 IF, 34 LSTM, 6 ambos); 15 = usuarios presentes en ambos test sets | Coincide (redacción: marcados por ambos = 6, no 15) |
| r restringida | l.332: −0,41 (p = 0,13) | `IE/04_modelo.md:78` | 2026-10-09 | "15 usuarios \| −0,4099 \| 0,13" | Coincide |
| Meta: escenarios detectados | l.285: 5,0 % (3 de 60) | `x2b:87` | 2026-10-09 | "total 3/60" | Coincide |
| Meta: latencia | l.287: 14,9 ms | `scripts/analysis/bench_rnf01_resultado.json` (p95 14.91, 04/10) | 2026-10-04 | 14,91 (medición 04/10); la vigente da 13,01 (`x2b:78`) | Coincide con la medición del 04/10 |

### ¿Cuándo se fijaron las metas de la Tabla 10.VIII?

- Repo de código: sin registro (`git log --all -S "metas de evaluaci"` vacío; ningún .md con las metas).
- Repo LaTeX:
  - Propuestas el 2026-10-07 en `documentacion/e75/textos_e75.md:209-234` (T9; commit e7211f3, 15:30): "tienen que quedar fijadas antes de reentrenar".
  - Insertadas en `pruebas.tex` en el commit `35cb083` (2026-10-07 16:08, "P2 E75 T9: metas de evaluacion del modelo al comienzo de 10.5"). Es el único commit que devuelve `git log -S` para cada meta, así que no cambiaron después. Entraron con la marca `[[DECIDIR: los valores de las metas…]]`.
  - Ese mismo commit ya tenía la columna Resultado con las cifras del 04/10 (0,79 %, 3,99 %, 13,3 %, 6,7 % (4 de 60), 16,8 %, 14,9 ms). Esos resultados estaban en la tesis desde `1d65ba1` (2026-10-04), y en el código desde `3bb99a2` y `05d98db` (2026-10-04).
  - La frase de la l.294 ("Las metas se fijan antes de cualquier reentrenamiento posterior…") entró en `6cc8575` (2026-10-08 10:23) y reemplazó al DECIDIR.
  - Los resultados se pasaron al juego vigente en `23d3a5b` (2026-10-08 15:45).
- Conclusión: las metas se fijaron el 07/10, **después** de conocer los primeros resultados (04/10) y **antes** de pasar al juego vigente (08/10). No hubo reentrenamiento posterior.

## 10.6 Escenarios y heurística

| Cifra | Valor en el documento | Fuente | Fecha | Valor encontrado | Veredicto |
|---|---|---|---|---|---|
| Tabla 10.X E1–E4 | l.364-370: 2/2/0/0, 3/2/1/0, 2/2/0/0, 4/2/2/0 | `IE/modelo/replay/resumen.csv:2-5`; `x2b:87-89` | 2026-10-09 | E1 2,0,2,0,0; E2 3,0,2,1,0; E3 2,0,2,0,0; E4 4,0,2,2,0 | Coincide (el `reports/validacion_escenarios/resumen.csv` del 04/10 es la corrida vieja) |
| Días sin inyección en alto | l.286, l.374: 15,4 % (100 de 650) | `x2b:91`; `x5:39`; `curva_completa.csv:8` | 2026-10-09 | 15,4 % (100/650) | Coincide |
| Cobertura completa | l.374: 14,3 % (79 de 553) | `x2b:91`; `IE/04_modelo.md:113` | 2026-10-09 | 14,3 % (79/553) | Coincide |
| Cobertura parcial | l.374: 21,6 % (21 de 97) | ídem | 2026-10-09 | 21,6 % (21/97) | Coincide |
| Con puntaje | l.374: 14,2 % | `IE/04_modelo.md:126,133`; `curva_completa.csv:8` | 2026-10-09 | 14,2 % (14.15) | Coincide |
| Completa por puntaje | l.374: 12,8 % | ídem | 2026-10-09 | 12,8 % (12.84) | Coincide |
| Suba de la mediana | l.376: +3,9 a +5,6 | `x5:34` | 2026-10-09 | vigente **3,5 a 5,6** (E1 3,5; E3 4,3; E4 5,4; E2 5,6); 3,9 viene de `validacion_escenarios_pfi75.md:36` (04/10) | **Difiere (3,5 a 5,6)** |
| Máximo mediano | l.376: 63,7–65,8 | `x5:35` | 2026-10-09 | vigente **63,5 a 65,6** (E3 63,5; E1 64,0; E2 64,2; E4 65,6); viejo de `curva_umbral_pfi75.md:24` (04/10) | **Difiere (63,5–65,6)** |
| civilian-gray-weasel | l.376: 64,4 → 70,6 | `IE/04_modelo.md:95-97`; `x5:47-49` | 2026-10-09 | 64,4 → 70,6 | Coincide |
| vivacious-aquamarine-prawn | l.376: 68,8 → 72,9 y 72,8 | ídem | 2026-10-09 | 68,8 → 72,9; 68,8 → 72,8 | Coincide |
| Sin variable sobre el umbral | l.376: 7 de 60 | `x5:37` | 2026-10-09 | "7 de 60 (6 en E1, 1 en E3)" | Coincide |
| 10.6.3: 33,3 % en 55 y 65 | l.389 | `x4:51,53`; `curva_completa.md:6,8` | 2026-10-09 | 33,3 (5/15) en t=55 y t=65 | Coincide |
| 10.6.3: 93,3 % por encima en 40 | l.389 | `x5:38`; `curva_completa.csv:2` | 2026-10-09 | 93,3 % (14/15) | Coincide |
| 10.6.3: 13,3 % en 70 | l.389 | `curva_completa.csv:8` (`*_previo_ya_pct`) | 2026-10-09 | 13.33 | Coincide |
| 10.6.3: 98,9 / 71,1 / 26,3 / 14,2 / 0 % | l.389 | `IE/04_modelo.md:120,123,125,126,130` | 2026-10-09 | 98,9 (643/650); 71,1 (462/650); 26,3 (171/650); 14,2 (92/650); 0,0 (0/650) | Coincide (única fuente: replay 09/10) |
| 10.6.4: país desconocido | l.395: 99,946 % | `curva_umbral_pfi75.md:28`; vigente `x4:66` | 2026-10-04 / 2026-10-09 | 99,946 % (8.490.037/8.494.589, clean_valid 23/08); vigente 99,95 % (8.490.054/8.494.616) | Coincide con la fuente vieja; la vigente solo da 99,95 % |
| 10.6.4: LSTM vs log del volumen | l.395: −0,68 | `docs/analysis/diagnostico_entrenamiento_modelos.md:132` | 2026-10-09 (doc 2026-10-06) | "−0,68" (ad-hoc, script no versionado; modelos 02/09 con referencias viejas, `x4:36`) | Coincide (sin script versionado) |

## 10.7 Benchmark

Fuente principal: `M` y `MAN` (mtime 2026-10-08 10:49, gitignored, tag `v1_holdout` en `MAN["holdout_usos"][1]`, sha256 registrado). La columna "Híbrido" corresponde a la fila `hibrido_decay` (`scripts/benchmark/metricas.py:11`: "hibrido nivel >= alto / == critico (con piso)").

| Cifra | Valor en el documento | Fuente | Fecha | Valor encontrado | Veredicto |
|---|---|---|---|---|---|
| Víctimas | l.435: 123 (DEV 63, HOLDOUT 60) | `MAN` claves `victimas`/`dev`/`holdout`; `docs/analysis/modelos_v2_20261008.md:112` | mtime 2026-10-08 / 2026-10-09 | 123 / 63 / 60 | Coincide |
| Válidas | l.435: 62 y 57 | `MAN["holdout_usos"][1]["subconjuntos"]` | mtime 2026-10-08 | DEV 62, HOLDOUT 57 | Coincide |
| En entrenamiento del LSTM | l.435, l.514: 47 de 57 | `docs/analysis/modelos_v2_20261008.md:291`; `informe_final_modelos.md:83` | 2026-10-09 | "47 de sus 57 víctimas … en el train del LSTM v1" (`HOLDOUT_sin_insample_v1: 10`) | Coincide |
| Prevalencia | l.437: 0,08–0,09 | `docs/analysis/benchmark_deteccion_baseline_20261006.md:108` | 2026-10-09 | "prevalencia de positivos ≈ 0,08-0,09" | Coincide |
| Remuestreos | l.441: 1 000 | `MAN["holdout_usos"][1]["n_boot"]` | mtime 2026-10-08 | 1000 | Coincide |
| Tasas sin decaimiento | l.490: 0,08 DEV / 0,05 HOLDOUT / 0,07 test | `M:388, 396, 404` (filas `hibrido`) | mtime 2026-10-08 | 0.08 [0.04–0.13] / 0.05 [0.02–0.10] / 0.07 [0.04–0.10] | Coincide |
| Corte | l.435: 2 de agosto de 2021 | `informe_final_modelos.md:81`; `MAN["corte"]` | — | "2021-08-02"; manifest `"2021-08-03"` | Coincide con el informe (manifest usa otra convención; no es cifra pedida) |

### Tabla 10.XII (ROC-AUC, l.454-460) — IF / LSTM / Híbrido

| Escenario | Documento | Fuente | Encontrado | Veredicto |
|---|---|---|---|---|
| S1 similar | 0,46 [0,37–0,55] / 0,56 [0,51–0,61] / 0,58 [0,52–0,65] | M:211/212/214 | 0.46 [0.37–0.55] / 0.56 [0.51–0.61] / 0.58 [0.52–0.65] | Coincide |
| S1 disímil | 0,62 [0,52–0,70] / 0,62 [0,56–0,67] / 0,68 [0,63–0,73] | M:201/202/204 | 0.62 [0.52–0.70] / 0.62 [0.56–0.67] / 0.68 [0.63–0.73] | Coincide |
| S2 k=2 | 0,76 [0,70–0,82] / 0,57 [0,53–0,61] / 0,75 [0,71–0,80] | M:261/262/264 | 0.76 [0.70–0.82] / 0.57 [0.53–0.61] / 0.75 [0.71–0.80] | Coincide |
| S2 k=5 | 0,85 [0,80–0,91] / 0,61 [0,57–0,65] / 0,79 [0,76–0,84] | M:271/272/274 | 0.85 [0.80–0.91] / 0.61 [0.57–0.65] / 0.79 [0.76–0.84] | Coincide |
| S2 k=10 | 0,88 [0,82–0,93] / 0,62 [0,58–0,66] / 0,80 [0,76–0,84] | M:251/252/254 | 0.88 [0.82–0.93] / 0.62 [0.58–0.66] / 0.80 [0.76–0.84] | Coincide |
| S2 solo archivos k=10 | 0,59 [0,53–0,65] / 0,63 [0,59–0,67] / 0,67 [0,63–0,72] | M:221/222/224 | 0.59 [0.53–0.65] / 0.63 [0.59–0.67] / 0.67 [0.63–0.72] | Coincide |
| S3 | 0,90 [0,85–0,95] / 0,56 [0,51–0,60] / 0,80 [0,77–0,84] | M:281/282/284 | 0.90 [0.85–0.95] / 0.56 [0.51–0.60] / 0.80 [0.77–0.84] | Coincide |

### Tabla 10.XIII (recall del híbrido, l.477-483) — alto sin país / alto con país / crítico sin país / crítico con país

| Escenario | Documento | Fuente (sin / con) | Encontrado | Veredicto |
|---|---|---|---|---|
| S1 similar | 0,12 [0,06–0,19] / 0,12 [0,06–0,19] / 0,00 / 0,00 | M:214 / M:209 | 0.12 [0.06–0.19] / 0.12 [0.06–0.19] / 0.00 [0.00–0.01] / 0.00 [0.00–0.01] | Coincide |
| S1 disímil | 0,18 [0,10–0,27] / 0,18 [0,10–0,27] / 0,00 / 0,00 | M:204 / M:199 | 0.18 [0.10–0.27] ×2 / 0.00 [0.00–0.00] ×2 | Coincide |
| S2 k=2 | 0,19 [0,12–0,28] / 0,91 [0,87–0,94] / 0,01 / 0,12 [0,07–0,18] | M:264 / M:259 | 0.19 [0.12–0.28] / 0.91 [0.87–0.94] / 0.01 [0.00–0.01] / 0.12 [0.07–0.18] | Coincide |
| S2 k=5 | 0,27 [0,18–0,37] / 0,99 [0,98–1,00] / 0,00 / 0,12 [0,07–0,18] | M:274 / M:269 | 0.27 [0.18–0.37] / 0.99 [0.98–1.00] / 0.00 [0.00–0.01] / 0.12 [0.07–0.18] | Coincide |
| S2 k=10 | 0,30 [0,20–0,41] / 0,99 [0,98–1,00] / 0,01 / 0,10 [0,05–0,16] | M:254 / M:249 | 0.30 [0.20–0.41] / 0.99 [0.98–1.00] / 0.01 [0.00–0.02] / 0.10 [0.05–0.16] | Coincide |
| S2 solo archivos k=10 | 0,11 [0,04–0,19] / 0,79 [0,71–0,86] / 0,00 / 0,10 [0,05–0,16] | M:224 / M:219 | 0.11 [0.04–0.19] / 0.79 [0.71–0.86] / 0.00 [0.00–0.00] / 0.10 [0.05–0.16] | Coincide |
| S3 | 0,29 [0,20–0,41] / 0,30 [0,20–0,41] / 0,04 [0,01–0,07] / 0,04 [0,01–0,08] | M:284 / M:279 | 0.29 [0.20–0.41] / 0.30 [0.20–0.41] / 0.04 [0.01–0.07] / 0.04 [0.01–0.08] | Coincide |

El documento omite el intervalo solo en valores puntuales 0,00/0,01, igual que la fuente.

### Tabla 10.XIV (tasa de alertas en negativos, l.500-502) — IF / LSTM / Híbrido alto / Híbrido crítico

| Base | Documento | Fuente | Encontrado | Veredicto |
|---|---|---|---|---|
| Negativos DEV (6 127 días, 62 usuarios) | 0,23 [0,15–0,31] / 0,10 [0,04–0,18] / 0,06 [0,02–0,11] / 0,00 | M:386, 387, 389 | 6127/62: 0.23 [0.15–0.31] / 0.10 [0.04–0.18] / 0.06 [0.02–0.11] / 0.00 [0.00–0.00] | Coincide |
| Negativos HOLDOUT (5 894 / 57) | 0,31 [0,19–0,44] / 0,08 [0,03–0,14] / 0,04 [0,02–0,09] / 0,00 | M:394, 395, 397 | 5894/57: 0.31 [0.19–0.44] / 0.08 [0.03–0.14] / 0.04 [0.02–0.09] / 0.00 [0.00–0.00] | Coincide |
| Período de test del IF (12 236 / 262) | 0,26 [0,20–0,34] / 0,09 [0,05–0,14] / 0,05 [0,03–0,09] / 0,00 | M:402, 403, 405 | 12236/262: 0.26 [0.20–0.34] / 0.09 [0.05–0.14] / 0.05 [0.03–0.09] / 0.00 [0.00–0.00] | Coincide |

## 10.8 Usabilidad (correcciones "Corregido")

Las correcciones vienen todas del commit `7437c43` (2026-10-05, "fix(frontend): textos y fechas del dashboard según evaluación heurística") y están documentadas en `textos_dashboard_heuristica.md`. Rutas relativas a `frontend/src/`.

| Corrección | Valor en el documento | Fuente (componente:línea) | Veredicto |
|---|---|---|---|
| Formato único de fecha | l.541 | `lib/formatFecha.ts:3-7, 11-14` (`toLocaleString('es-AR')`). Lo usan `pages/UsersListPage.tsx:110`, `pages/AlertsPage.tsx:91`, `pages/UserDetailPage.tsx:154`, `components/UserScoreCard.tsx:93`, `pages/AuditoriaPage.tsx:41`, `components/RetrainingLogForm.tsx:146,148`, `components/RiskTimeline.tsx:27`. No hay otro `toLocaleString` en `src` | Coincide |
| Explicación en lenguaje natural (sin valores z) | l.547 | `lib/featureLabels.ts:3-21`; usado en `components/UserScoreCard.tsx:33` y `pages/UserDetailPage.tsx:168` | Coincide |
| Mensajes de validación legibles | l.545 | `api/client.ts:17-24` (`detailToMessage`, une los `msg` del 422), aplicado en `:36` y `:52`; 403 en `pages/ThresholdsConfigPage.tsx:64-68`, mostrado en `components/ThresholdsForm.tsx:56` | Coincide |
| Textos sin términos internos | l.543 | `pages/UserDetailPage.tsx:34`; `pages/ThresholdsConfigPage.tsx:148,166,211`; `pages/AuditoriaPage.tsx:71,81`; `components/RetrainingLogForm.tsx:136`; `RetrainingPeriodForm.tsx:26`, `AprendizajeThresholdForm.tsx:20`, `NotificacionesForm.tsx:28`. Las búsquedas de RF-/CU-/Postgres/Redis/VITE_ solo dan comentarios de código | Coincide |
| Eventos recientes sin cantidad fija | l.549 | `pages/UserDetailPage.tsx:125` | Coincide |

No se verificó la línea exacta de la corrección de tildes y nombres de nivel (l.539, `lib/nivelDisplay.ts`).

## 10.9 (Tabla 10.XVI) y 10.2.4

| Cifra | Valor en el documento | Fuente | Fecha | Valor encontrado | Veredicto |
|---|---|---|---|---|---|
| p25 hasta 20 eventos | l.581: 35 minutos | `docs/general/rf24_25_umbral_aprendizaje_configurable.md:29` | 2026-08-27 | "0.58 h (35 min)" | Coincide |
| p90 | l.581: ~93 días | ídem `:31` | 2026-08-27 | "2231.7 h (~93 días)" | Coincide |
| Debajo de 20 eventos el primer día | l.581: 59,5 % | ídem `:33` | 2026-08-27 | "173 / 291 (59.5%)" | Coincide |
| Usuarios sin secuencia de 50 | l.599: 19,6 % | `docs/general/lstm_chunk1_timing_20260927.md:35` | 2026-09-27 | "57 / 291 (19.6%)" | Coincide |
| Agrupación de navegadores | l.593: −80 % | `docs/general/fix_ruido_navegador_coalescencia_20260910.md:231-238`; `pruebas_pfi75.md:193` | 2026-09-10 / 2026-10-04 | 10 → 2, "80% del ruido de navegador eliminado" | Coincide |
| localhost → 127.0.0.1 | l.591: 2067 ms → 16,7 ms | `docs/general/fix_localhost_127001_20260909.md:112-113` | 2026-09-09 | 2067.0 / 16.7 | Coincide |
| Diferencias en la regresión | l.595, l.634: seis (cinco de un usuario) | `IE/14_ensayo.md:201, 215`; `IE/16_resumen_goal.md:75` | 2026-10-09 | "FALLO: 6 discrepancia(s) real(es)"; "Las 5 discrepancias de harlequin … blend personal"; big-maroon 31,42 → 33,99 | Coincide |
| Pruebas agregadas | l.613: 66 API y 66 agente | `IE/15_cobertura.md:157-158` | 2026-10-09 | "API: 269 → 335 (+66)"; "Agente: 111 → 177 (+66)" | Coincide (ver nota 4) |
| Cobertura previa | l.148, l.613: 84,2 % / 69,4 % | `IE/15_cobertura.md:17-18` | 2026-10-09 | 84.18 / 69.44 | Coincide (ver nota 4) |
| Módulo de métricas de promoción | l.148: 98,8 % | `IE/10b_gate.md:27`; re-ejecución de pytest (ver nota 3) | 2026-10-10 | "metricas_service.py 98,8 %"; pytest hoy: 85 sentencias, 1 sin cubrir (84/85 = 98,8 %) | Coincide |
| Recalibración por cuantiles | l.621: 50,1 / 71,9 / 81,8 | `docs/analysis/candidatos_score_20261007.md:12`; `informe_final_modelos.md:167` | 2026-10-09 | "medio 50,1, alto 71,9, crítico 81,8" | Coincide |
| Nivel medio | l.621: 60 % → 32 % | `candidatos_score_20261007.md:12, 137` | 2026-10-09 | "deja de marcar el 60% … pasa a marcar el 32%" | Coincide |
| Decaimiento | l.625: empeora 0,004 a 0,10 de ROC-AUC | `docs/analysis/benchmark_deteccion_baseline_20261006.md:205`; `informe_final_modelos.md:179` | 2026-10-09 | "−0,004 a −0,10 de AUC" (benchmark v1, 27 víctimas, como dice la l.619) | Coincide |

## Notas

1. Los resultados HOLDOUT (`data/benchmark/ampliado/*`) están en `.gitignore`. Solo tienen mtime (2026-10-08) y el sha256 que registra el manifest.
2. Segunda medición de latencia: el JSON crudo no está en el repo (quedó en un scratchpad). La única fuente es `x2b:78-79`.
3. 98,8 %: `reports/cobertura/resumen.md:29` (mtime 2026-10-10 09:39) da 28,0 %, pero ese reporte es anterior a la integración del gate de promoción. Se re-ejecutaron las pruebas de la API con `pytest tests --cov=app.scoring.metricas_service` sobre `80cfe2f`: 353 aprobadas, 85 sentencias, 1 sin cubrir (98,8 %). Archivo de cobertura escrito fuera del repo.
4. `docs/e75/b1_cobertura_backend.md:9,17` (rama previa `test/cobertura-b1`) da otras cifras previas: agente 66,4 %, API 244 → 350, agente 86 → 153. La tesis sigue a `IE/15_cobertura.md`.
5. l.186/l.585: "conserva el modelo vigente" se refiere al juego del 22/08, que ya no está completo en disco (`x2b:41`). El juego en servicio hoy es el que RF-21 rechazó el 02/09; la l.259 lo reconoce.

## Resumen

### (1) Difiere

| Línea | Documento | Encontrado | Fuente |
|---|---|---|---|
| l.376 | suba de la mediana +3,9 a +5,6 | **3,5 a 5,6** | `x5:34` (el valor del documento sale de la corrida del 04/10 con el juego del 23/08) |
| l.376 | máximo mediano 63,7–65,8 | **63,5 a 65,6** | `x5:35` (ídem) |

### (2) Sin fuente

Ninguna cifra quedó sin fuente. Algunas tienen una fuente débil:
- Segunda latencia, 13,0 / 108,9 ms: solo el resumen `x2b`; el JSON crudo no está versionado.
- Ensayo de concurrencia sobre Redis: documentado sin salida cruda, y el capítulo no lo cuantifica.
- −0,68: el script ad-hoc no está versionado.
- 99,946 %: solo la fuente del 04/10. La fuente vigente da 99,95 %.
- Mediana / p95 / p99 del híbrido: `x2b` las marca "Inferido".
- Benchmark HOLDOUT: archivos gitignored, solo mtime.
- Jaccard "15 en común" (l.328): la cifra coincide, pero los usuarios marcados por ambos modelos son 6.

### (3) Corridas reales de reentrenamiento y juego del 2 de septiembre

| Fecha | id / actor | Resultado | Qué pasó con su juego | Fuente |
|---|---|---|---|---|
| 22/08 | 6, `scheduler-automatico` | Incompleta (`cantidad_eventos=1`, sin métrica ni comparación) | Desconocido | `docs/general/diagnostico_estado_real_20260825.md:90, 98-103` |
| 22/08 | 9 y 10, `validacion-rf21-real` / `-simulado` | Validación de hot-swap con métrica ISO fabricada; no es un reentrenamiento | Sin modelo nuevo | `docs/general/rf21_metricas_hotswap.md:85-144` |
| 23/08 | 14, `manual-corrida-real` | Rechazada: ISO empate, LSTM 0,115535 → 0,124841 | Quedó en disco y la sobrescribió la corrida del 25/08 | `diagnostico_estado_real_20260825.md:91-93, 118-121` |
| 25/08 | 15, `scheduler-automatico` (única automática completa) | Rechazada: ISO empate, LSTM 0,115535 → 0,117471, ~1 h 50 min | Quedó en disco. Probablemente es `scripts/models_backup_pre_corrida_20260901/` (copiado el 01/09; inferido, ningún documento lo dice) | `rf20_rf21_corrida_automatica_real_20260825.md:47-49`; `docs/analysis/sesion_higiene_pipeline_20261006.md:21-22` |
| 02/09 | 17, `manual-corrida-real` (92 eventos de `eventos_crudos`: 27 replays + 65 de test) | Rechazada: ISO 0,007928 → 0,008091, LSTM 0,115535 → 0,122532 | Sobrescribió `scripts/models/`. Se adoptó como vigente el 06/10 (referencias regeneradas) y se confirmó el 08/10. `scripts/models_snapshot_20261006/` es el mismo juego con las referencias del 28/08 | `docs/general/rf21_promocion_real_intento2_20260902.md:20-26`; `sesion_higiene_pipeline_20261006.md:24-26`; `docs/analysis/sesion_s6b_verificacion_20261008.md:77` |

Resúmenes en `docs/e75/x1_datos_para_latex.md:162-170` y `x2b:139-147`. Después del 02/09 no hubo ninguna corrida real: el gate del 08/10 solo se demostró con `gate_promocion.py` y el planificador de la EC2 está apagado (`x2b:131`).

**Respuesta:** la corrida del planificador citada en 10.3 (l.186 y l.585: ~1 h 50 min, LSTM 0,1155 → 0,1175, no promovida) es la automática del **25 de agosto de 2026** (id=15). **No es** la del 2 de septiembre. Esa fue manual (id=17), RF-21 también la rechazó (LSTM → 0,1225), y su juego es el que se adoptó como vigente el 06/10.
