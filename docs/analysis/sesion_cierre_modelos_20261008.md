# Sesión de cierre de modelos: HOLDOUT, RF-21 con benchmark y documentación (2026-10-08)

**Rama:** `feature/cierre-modelos`, creada desde `feature/modelos-v2` después de commitear `docs/analysis/modelos_v2_20261008.md` (`82c298c docs(analysis): modelos v2 y benchmark ampliado DEV/HOLDOUT`, sin trailers). Esta sesión no tiene commits.
**Decisión previa (no revisada):** producción = set v1 vigente, combinación vigente (media acumulada del LSTM, promedio 0,5, decay) y umbrales 40/70/90. v2 no se promueve.
**Alcance:** no se escribió en Redis ni en Postgres reales (`SUPABASE_DB_URL=` vacío, FakeRedis; los traceback "SUPABASE_DB_URL no configurada" de los logs son esperados). No se reentrenó nada, no se tocaron los artefactos vigentes ni `artifacts_v2/`. El SQL nuevo **no se ejecutó**.
**Informe consolidado:** `docs/analysis/informe_final_modelos.md`.

Resumen:
- **HOLDOUT confirma DEV.** Híbrido en producción, HOLDOUT sin país: ROC-AUC S1 0,58/0,68, S2 0,75-0,80, S3 0,80; recall ≥alto 0,12-0,30; con país en S2 ≥0,91. FPR ≥alto 4% en negativos HOLDOUT y 5% en la población de test; crítico ~0. ISO solo: S2 0,76-0,88 y S3 0,90 (limpio, split temporal).
- **LSTM in-sample optimista**: 47/57 víctimas HOLDOUT están en su train. Las 10 restantes casi no tienen historia: sus chunks salen solo de los eventos inyectados, así que el LSTM en ese subconjunto no es interpretable (1,00 en S2_k10, 0,50 en S3).
- **ISO v2 HOLDOUT** (informativo): S2 0,98-0,99, S1 0,42/0,52, S2_archivos 0,50-0,58, FPR ≥70 0,38. No cambia la decisión.
- **RF-21**: gate de no-inferioridad sobre el benchmark DEV implementado. Vigente vs vigente → promueve; `artifacts_v2` vs vigente → **rechaza por (b)** (FPR ≥alto 0,0734 > 0,0657). Agrega ~7,4 min al pipeline.
- Tests: `api/tests` 244 passed (12 nuevos), `agent/tests` 86 passed. Regresión: ver §4.

---

## 1. Evaluación HOLDOUT

### 1.1 Cómo se corrió

```
puntuar.py --run ampliado --tag v1_holdout --holdout                              # 09:54:40-09:58:02, 3 min 22 s
puntuar.py --run ampliado --tag v2_holdout --holdout --artifacts-dir artifacts_v2  # 09:58:02-10:01:56, 3 min 54 s
metricas.py --run ampliado --tag v2_holdout --holdout --n-boot 1000 --modelos iso   # 10:02:09-10:06:27
metricas.py --run ampliado --tag v1_holdout --holdout --n-boot 1000                 # 10:22:18-10:49:02 (segundo intento, ver 1.3)
```
Paridad del puntuado (chequeo automático de `puntuar.py`): v1 ISO 61.284/61.284 días, max |diff| 0,218 (el único día preexistente `silent-gray-hawk…` 2020-05-05, [V2 §6]); LSTM 36 uids diff 0. v2: ISO diff 0, LSTM 107 uids diff 0.

### 1.2 Registro en el manifest (`data/benchmark/ampliado/manifest.json["holdout_usos"]`)

| tag | inicio | fin | commit | sha256 de las salidas |
|---|---|---|---|---|
| v2_holdout (`--modelos iso`) | 2026-10-08T10:02:09-03:00 | 10:06:27 | 82c298c | scores `e2b7af13…0afb`, metricas.csv `0defab71…bd1c8`, metricas.md `765edd75…2c82d`, carga `849226ac…327a9` |
| v1_holdout | 2026-10-08T10:22:18-03:00 | 10:49:02 | 82c298c | scores `e2790c29…5159`, metricas.csv `1a0e2c47…de995`, metricas.md `19e93c47…8d5f`, carga `d6151e18…0728` |

Hashes completos en el manifest. `metricas.py --holdout` se niega a reevaluar un tag ya registrado, y `generar_escenarios.py` conserva `holdout_usos` si regenera el manifest.

### 1.3 Incidente: primer intento de métricas v1 abortado

El primer `metricas.py --tag v1_holdout --holdout` (10:00-10:21) terminó con `ValueError: zero-size array to reduction operation minimum` en la métrica auxiliar por secuencia (`lstm_seq`) del subconjunto `HOLDOUT_sin_insample_v1`: un remuestreo de esas 10 víctimas no tenía ningún chunk. El error ocurrió **antes de escribir cualquier salida** (el CSV, el markdown, la carga y el registro se escriben al final), así que no se vio ninguna cifra de HOLDOUT. Fix de una línea (`len(y) == 0 or …`) y segunda corrida, la que se reporta. Log del intento: `data/benchmark/ampliado/metricas_v1_holdout_intento1_crash.log`. El puntuado (`scores_v1_holdout.parquet`) es el mismo en los dos intentos.

Antes del HOLDOUT, el código nuevo de `metricas.py` se ensayó en DEV solo (`--tag v1`, 20 remuestreos, 21 s); esas salidas se borraron. El subconjunto que falló no existe en DEV, por eso el ensayo no lo detectó.

## 2. Tablas DEV / HOLDOUT (v1 vigente)

Subconjuntos: DEV 62 víctimas, HOLDOUT 57, HOLDOUT sin in-sample del LSTM v1 10 (65 días negativos). "híbrido (decay)" = sistema en producción; "híbrido sin decay" = referencia. Componentes: riesgo ≥70 / ≥90. Celda = estimación [IC 95%, bootstrap 1.000 sobre víctimas]. Fuente: `data/benchmark/ampliado/metricas_v1_holdout.{csv,md}`, `carga_alertas_v1_holdout.csv`.

### 2.1 Métricas por escenario y país

#### ROC-AUC — DEV

| escenario | país | ISO | LSTM | híbrido (decay) | híbrido sin decay |
|---|---|---|---|---|---|
| S1_similar | sin | 0,53 [0,45–0,61] | 0,52 [0,46–0,57] | 0,58 [0,50–0,64] | 0,56 [0,49–0,64] |
| S1_similar | con | 0,53 [0,46–0,60] | 0,58 [0,53–0,64] | 0,61 [0,53–0,68] | 0,61 [0,53–0,68] |
| S1_disimil | sin | 0,65 [0,57–0,73] | 0,59 [0,53–0,64] | 0,68 [0,60–0,75] | 0,68 [0,60–0,76] |
| S1_disimil | con | 0,65 [0,57–0,73] | 0,63 [0,57–0,68] | 0,70 [0,63–0,77] | 0,71 [0,64–0,78] |
| S2_k2 | sin | 0,80 [0,75–0,86] | 0,57 [0,52–0,60] | 0,74 [0,68–0,80] | 0,79 [0,73–0,84] |
| S2_k2 | con | 0,99 [0,98–1,00] | 0,72 [0,68–0,76] | 0,87 [0,83–0,90] | 0,96 [0,93–0,98] |
| S2_k5 | sin | 0,89 [0,85–0,93] | 0,59 [0,53–0,63] | 0,78 [0,73–0,83] | 0,85 [0,79–0,89] |
| S2_k5 | con | 0,99 [0,98–1,00] | 0,77 [0,73–0,81] | 0,87 [0,84–0,91] | 0,96 [0,94–0,98] |
| S2_k10 | sin | 0,91 [0,87–0,94] | 0,59 [0,54–0,64] | 0,78 [0,73–0,83] | 0,85 [0,81–0,90] |
| S2_k10 | con | 0,99 [0,98–1,00] | 0,80 [0,76–0,84] | 0,88 [0,84–0,91] | 0,96 [0,95–0,98] |
| S2_archivos_k2 | sin | 0,58 [0,52–0,64] | 0,57 [0,52–0,61] | 0,61 [0,55–0,67] | 0,62 [0,56–0,68] |
| S2_archivos_k2 | con | 0,99 [0,97–1,00] | 0,72 [0,68–0,76] | 0,86 [0,83–0,90] | 0,95 [0,93–0,97] |
| S2_archivos_k5 | sin | 0,61 [0,54–0,67] | 0,59 [0,54–0,63] | 0,63 [0,58–0,70] | 0,65 [0,58–0,71] |
| S2_archivos_k5 | con | 0,99 [0,97–1,00] | 0,76 [0,72–0,81] | 0,87 [0,83–0,90] | 0,96 [0,93–0,98] |
| S2_archivos_k10 | sin | 0,65 [0,59–0,71] | 0,60 [0,55–0,65] | 0,66 [0,60–0,72] | 0,68 [0,61–0,74] |
| S2_archivos_k10 | con | 0,99 [0,97–1,00] | 0,80 [0,76–0,85] | 0,87 [0,84–0,91] | 0,96 [0,94–0,98] |
| S3 | sin | 0,93 [0,89–0,96] | 0,54 [0,49–0,58] | 0,79 [0,74–0,84] | 0,87 [0,83–0,91] |
| S3 | con | 0,93 [0,90–0,96] | 0,60 [0,56–0,65] | 0,81 [0,77–0,86] | 0,89 [0,86–0,92] |

#### ROC-AUC — HOLDOUT

| escenario | país | ISO | LSTM | híbrido (decay) | híbrido sin decay |
|---|---|---|---|---|---|
| S1_similar | sin | 0,46 [0,37–0,55] | 0,56 [0,51–0,61] | 0,58 [0,52–0,65] | 0,56 [0,48–0,62] |
| S1_similar | con | 0,46 [0,37–0,54] | 0,61 [0,55–0,66] | 0,61 [0,55–0,66] | 0,59 [0,52–0,66] |
| S1_disimil | sin | 0,62 [0,52–0,70] | 0,62 [0,56–0,67] | 0,68 [0,63–0,73] | 0,71 [0,65–0,76] |
| S1_disimil | con | 0,62 [0,53–0,70] | 0,64 [0,59–0,70] | 0,69 [0,65–0,74] | 0,73 [0,68–0,78] |
| S2_k2 | sin | 0,76 [0,70–0,82] | 0,57 [0,53–0,61] | 0,75 [0,71–0,80] | 0,80 [0,76–0,84] |
| S2_k2 | con | 1,00 [0,99–1,00] | 0,66 [0,62–0,71] | 0,87 [0,84–0,90] | 0,95 [0,93–0,97] |
| S2_k5 | sin | 0,85 [0,80–0,91] | 0,61 [0,57–0,65] | 0,79 [0,76–0,84] | 0,86 [0,82–0,89] |
| S2_k5 | con | 1,00 [1,00–1,00] | 0,72 [0,69–0,76] | 0,87 [0,84–0,91] | 0,96 [0,94–0,98] |
| S2_k10 | sin | 0,88 [0,82–0,93] | 0,62 [0,58–0,66] | 0,80 [0,76–0,84] | 0,87 [0,83–0,91] |
| S2_k10 | con | 1,00 [1,00–1,00] | 0,76 [0,72–0,81] | 0,87 [0,85–0,90] | 0,96 [0,94–0,98] |
| S2_archivos_k2 | sin | 0,50 [0,46–0,55] | 0,57 [0,53–0,61] | 0,59 [0,55–0,63] | 0,58 [0,54–0,62] |
| S2_archivos_k2 | con | 1,00 [0,99–1,00] | 0,66 [0,62–0,71] | 0,87 [0,84–0,90] | 0,95 [0,93–0,97] |
| S2_archivos_k5 | sin | 0,54 [0,50–0,60] | 0,61 [0,57–0,65] | 0,64 [0,60–0,68] | 0,64 [0,61–0,68] |
| S2_archivos_k5 | con | 1,00 [0,99–1,00] | 0,72 [0,69–0,77] | 0,87 [0,84–0,90] | 0,96 [0,94–0,97] |
| S2_archivos_k10 | sin | 0,59 [0,53–0,65] | 0,63 [0,59–0,67] | 0,67 [0,63–0,72] | 0,68 [0,64–0,73] |
| S2_archivos_k10 | con | 1,00 [0,99–1,00] | 0,76 [0,72–0,81] | 0,87 [0,84–0,91] | 0,96 [0,94–0,98] |
| S3 | sin | 0,90 [0,85–0,95] | 0,56 [0,51–0,60] | 0,80 [0,77–0,84] | 0,88 [0,85–0,91] |
| S3 | con | 0,90 [0,85–0,95] | 0,59 [0,55–0,63] | 0,81 [0,78–0,85] | 0,89 [0,86–0,92] |

#### ROC-AUC — HOLDOUT_sin_insample_v1

| escenario | país | ISO | LSTM | híbrido (decay) | híbrido sin decay |
|---|---|---|---|---|---|
| S1_similar | sin | 0,60 [0,43–0,76] | 0,71 [0,57–0,86] | 0,54 [0,39–0,67] | 0,53 [0,40–0,65] |
| S1_similar | con | 0,60 [0,45–0,77] | 0,71 [0,57–0,87] | 0,58 [0,41–0,74] | 0,58 [0,42–0,73] |
| S1_disimil | sin | 0,43 [0,31–0,58] | 0,78 [0,63–0,88] | 0,46 [0,27–0,62] | 0,53 [0,37–0,66] |
| S1_disimil | con | 0,43 [0,30–0,58] | 0,78 [0,64–0,89] | 0,52 [0,32–0,69] | 0,59 [0,42–0,72] |
| S2_k2 | sin | 0,76 [0,65–0,87] | 0,54 [0,50–0,60] | 0,77 [0,65–0,88] | 0,76 [0,64–0,88] |
| S2_k2 | con | 1,00 [1,00–1,00] | 0,54 [0,50–0,59] | 0,98 [0,96–1,00] | 1,00 [1,00–1,00] |
| S2_k5 | sin | 0,87 [0,82–0,94] | 0,81 [0,76–0,86] | 0,87 [0,82–0,94] | 0,85 [0,80–0,92] |
| S2_k5 | con | 1,00 [1,00–1,00] | 0,81 [0,77–0,85] | 0,98 [0,96–1,00] | 1,00 [1,00–1,00] |
| S2_k10 | sin | 0,88 [0,81–0,95] | 1,00 [1,00–1,00] | 0,80 [0,69–0,89] | 0,80 [0,70–0,90] |
| S2_k10 | con | 1,00 [1,00–1,00] | 1,00 [1,00–1,00] | 0,97 [0,94–0,99] | 0,99 [0,98–1,00] |
| S2_archivos_k2 | sin | 0,27 [0,11–0,43] | 0,54 [0,50–0,60] | 0,29 [0,08–0,49] | 0,30 [0,13–0,44] |
| S2_archivos_k2 | con | 1,00 [1,00–1,00] | 0,54 [0,50–0,59] | 0,98 [0,96–1,00] | 1,00 [1,00–1,00] |
| S2_archivos_k5 | sin | 0,36 [0,14–0,56] | 0,81 [0,77–0,85] | 0,50 [0,29–0,64] | 0,51 [0,35–0,63] |
| S2_archivos_k5 | con | 1,00 [1,00–1,00] | 0,81 [0,77–0,85] | 0,98 [0,96–1,00] | 1,00 [1,00–1,00] |
| S2_archivos_k10 | sin | 0,37 [0,23–0,51] | 1,00 [1,00–1,00] | 0,53 [0,39–0,66] | 0,56 [0,45–0,67] |
| S2_archivos_k10 | con | 1,00 [1,00–1,00] | 1,00 [1,00–1,00] | 0,96 [0,94–0,99] | 0,99 [0,98–1,00] |
| S3 | sin | 0,97 [0,94–0,99] | 0,50 [0,50–0,50] | 0,96 [0,92–1,00] | 0,97 [0,94–0,99] |
| S3 | con | 0,97 [0,94–0,99] | 0,50 [0,50–0,50] | 0,96 [0,92–0,99] | 0,97 [0,94–0,99] |

#### PR-AUC — DEV

| escenario | país | ISO | LSTM | híbrido (decay) | híbrido sin decay |
|---|---|---|---|---|---|
| S1_similar | sin | 0,12 [0,09–0,17] | 0,14 [0,11–0,17] | 0,14 [0,11–0,19] | 0,14 [0,11–0,19] |
| S1_similar | con | 0,12 [0,09–0,17] | 0,17 [0,14–0,21] | 0,15 [0,12–0,20] | 0,15 [0,12–0,21] |
| S1_disimil | sin | 0,18 [0,13–0,25] | 0,18 [0,13–0,25] | 0,18 [0,14–0,26] | 0,18 [0,14–0,27] |
| S1_disimil | con | 0,18 [0,13–0,25] | 0,21 [0,16–0,30] | 0,19 [0,15–0,28] | 0,20 [0,16–0,29] |
| S2_k2 | sin | 0,27 [0,22–0,37] | 0,13 [0,11–0,16] | 0,20 [0,16–0,28] | 0,23 [0,19–0,33] |
| S2_k2 | con | 0,82 [0,69–0,94] | 0,25 [0,20–0,35] | 0,46 [0,35–0,62] | 0,71 [0,59–0,85] |
| S2_k5 | sin | 0,38 [0,30–0,52] | 0,14 [0,12–0,17] | 0,23 [0,19–0,35] | 0,29 [0,23–0,43] |
| S2_k5 | con | 0,85 [0,74–0,96] | 0,29 [0,23–0,41] | 0,47 [0,36–0,63] | 0,73 [0,61–0,87] |
| S2_k10 | sin | 0,43 [0,34–0,57] | 0,14 [0,12–0,17] | 0,23 [0,19–0,34] | 0,30 [0,24–0,43] |
| S2_k10 | con | 0,87 [0,75–0,96] | 0,29 [0,22–0,41] | 0,47 [0,36–0,64] | 0,74 [0,61–0,89] |
| S2_archivos_k2 | sin | 0,12 [0,11–0,16] | 0,13 [0,11–0,16] | 0,13 [0,11–0,16] | 0,13 [0,11–0,15] |
| S2_archivos_k2 | con | 0,77 [0,62–0,92] | 0,26 [0,20–0,36] | 0,45 [0,36–0,60] | 0,70 [0,57–0,83] |
| S2_archivos_k5 | sin | 0,14 [0,12–0,18] | 0,14 [0,12–0,17] | 0,13 [0,12–0,18] | 0,14 [0,12–0,17] |
| S2_archivos_k5 | con | 0,78 [0,64–0,93] | 0,29 [0,21–0,41] | 0,46 [0,35–0,61] | 0,71 [0,59–0,86] |
| S2_archivos_k10 | sin | 0,17 [0,13–0,23] | 0,14 [0,12–0,18] | 0,15 [0,12–0,19] | 0,15 [0,13–0,19] |
| S2_archivos_k10 | con | 0,80 [0,66–0,93] | 0,30 [0,22–0,43] | 0,46 [0,35–0,63] | 0,73 [0,60–0,88] |
| S3 | sin | 0,44 [0,34–0,60] | 0,12 [0,11–0,15] | 0,29 [0,22–0,42] | 0,37 [0,29–0,52] |
| S3 | con | 0,44 [0,34–0,60] | 0,15 [0,13–0,20] | 0,31 [0,24–0,47] | 0,43 [0,33–0,60] |

#### PR-AUC — HOLDOUT

| escenario | país | ISO | LSTM | híbrido (decay) | híbrido sin decay |
|---|---|---|---|---|---|
| S1_similar | sin | 0,08 [0,06–0,13] | 0,15 [0,11–0,21] | 0,14 [0,11–0,21] | 0,14 [0,10–0,19] |
| S1_similar | con | 0,08 [0,06–0,13] | 0,17 [0,13–0,23] | 0,15 [0,12–0,21] | 0,15 [0,12–0,22] |
| S1_disimil | sin | 0,14 [0,10–0,24] | 0,18 [0,14–0,26] | 0,22 [0,16–0,35] | 0,24 [0,17–0,35] |
| S1_disimil | con | 0,14 [0,09–0,23] | 0,21 [0,15–0,29] | 0,24 [0,17–0,37] | 0,27 [0,19–0,38] |
| S2_k2 | sin | 0,26 [0,23–0,35] | 0,13 [0,11–0,18] | 0,23 [0,19–0,33] | 0,28 [0,22–0,39] |
| S2_k2 | con | 0,91 [0,86–0,97] | 0,19 [0,15–0,28] | 0,51 [0,43–0,64] | 0,71 [0,63–0,83] |
| S2_k5 | sin | 0,37 [0,32–0,49] | 0,14 [0,11–0,19] | 0,28 [0,22–0,40] | 0,35 [0,27–0,46] |
| S2_k5 | con | 0,92 [0,86–0,97] | 0,23 [0,18–0,34] | 0,52 [0,43–0,65] | 0,73 [0,65–0,84] |
| S2_k10 | sin | 0,43 [0,38–0,56] | 0,14 [0,11–0,19] | 0,29 [0,23–0,40] | 0,36 [0,28–0,48] |
| S2_k10 | con | 0,92 [0,87–0,98] | 0,24 [0,19–0,37] | 0,52 [0,43–0,65] | 0,74 [0,66–0,85] |
| S2_archivos_k2 | sin | 0,11 [0,09–0,15] | 0,13 [0,10–0,17] | 0,12 [0,10–0,16] | 0,12 [0,10–0,16] |
| S2_archivos_k2 | con | 0,90 [0,84–0,95] | 0,19 [0,15–0,28] | 0,50 [0,42–0,63] | 0,71 [0,61–0,81] |
| S2_archivos_k5 | sin | 0,13 [0,10–0,18] | 0,14 [0,11–0,19] | 0,14 [0,11–0,18] | 0,14 [0,11–0,18] |
| S2_archivos_k5 | con | 0,90 [0,85–0,96] | 0,23 [0,18–0,35] | 0,51 [0,43–0,65] | 0,72 [0,63–0,83] |
| S2_archivos_k10 | sin | 0,15 [0,12–0,21] | 0,15 [0,11–0,20] | 0,15 [0,13–0,20] | 0,15 [0,13–0,20] |
| S2_archivos_k10 | con | 0,91 [0,85–0,96] | 0,24 [0,19–0,37] | 0,51 [0,42–0,66] | 0,73 [0,65–0,84] |
| S3 | sin | 0,37 [0,29–0,55] | 0,13 [0,10–0,17] | 0,36 [0,29–0,48] | 0,44 [0,36–0,57] |
| S3 | con | 0,37 [0,29–0,56] | 0,14 [0,12–0,20] | 0,37 [0,30–0,51] | 0,47 [0,39–0,60] |

#### PR-AUC — HOLDOUT_sin_insample_v1

| escenario | país | ISO | LSTM | híbrido (decay) | híbrido sin decay |
|---|---|---|---|---|---|
| S1_similar | sin | 0,68 [0,45–0,84] | 0,71 [0,55–0,87] | 0,54 [0,38–0,70] | 0,56 [0,39–0,70] |
| S1_similar | con | 0,68 [0,48–0,84] | 0,71 [0,54–0,86] | 0,56 [0,40–0,74] | 0,60 [0,41–0,76] |
| S1_disimil | sin | 0,48 [0,37–0,64] | 0,77 [0,55–0,89] | 0,49 [0,32–0,67] | 0,51 [0,35–0,69] |
| S1_disimil | con | 0,48 [0,37–0,64] | 0,77 [0,55–0,90] | 0,53 [0,35–0,73] | 0,57 [0,39–0,74] |
| S2_k2 | sin | 0,68 [0,57–0,83] | 0,41 [0,31–0,52] | 0,65 [0,52–0,81] | 0,68 [0,56–0,83] |
| S2_k2 | con | 1,00 [1,00–1,00] | 0,41 [0,31–0,51] | 0,98 [0,96–1,00] | 1,00 [1,00–1,00] |
| S2_k5 | sin | 0,79 [0,67–0,91] | 0,76 [0,68–0,83] | 0,75 [0,60–0,90] | 0,74 [0,64–0,87] |
| S2_k5 | con | 1,00 [1,00–1,00] | 0,76 [0,68–0,82] | 0,98 [0,95–1,00] | 1,00 [1,00–1,00] |
| S2_k10 | sin | 0,74 [0,62–0,90] | 1,00 [1,00–1,00] | 0,65 [0,47–0,83] | 0,62 [0,47–0,80] |
| S2_k10 | con | 1,00 [1,00–1,00] | 1,00 [1,00–1,00] | 0,96 [0,93–0,99] | 0,99 [0,97–1,00] |
| S2_archivos_k2 | sin | 0,27 [0,19–0,39] | 0,41 [0,31–0,52] | 0,28 [0,19–0,46] | 0,28 [0,19–0,40] |
| S2_archivos_k2 | con | 1,00 [1,00–1,00] | 0,41 [0,31–0,52] | 0,98 [0,95–1,00] | 1,00 [1,00–1,00] |
| S2_archivos_k5 | sin | 0,31 [0,20–0,47] | 0,76 [0,68–0,83] | 0,37 [0,24–0,52] | 0,37 [0,26–0,51] |
| S2_archivos_k5 | con | 1,00 [1,00–1,00] | 0,76 [0,68–0,83] | 0,98 [0,95–1,00] | 1,00 [1,00–1,00] |
| S2_archivos_k10 | sin | 0,30 [0,22–0,44] | 1,00 [1,00–1,00] | 0,38 [0,28–0,53] | 0,39 [0,29–0,52] |
| S2_archivos_k10 | con | 1,00 [1,00–1,00] | 1,00 [1,00–1,00] | 0,95 [0,92–0,98] | 0,98 [0,97–1,00] |
| S3 | sin | 0,95 [0,91–0,99] | 0,36 [0,29–0,42] | 0,95 [0,89–0,99] | 0,95 [0,91–0,99] |
| S3 | con | 0,95 [0,91–0,99] | 0,36 [0,30–0,43] | 0,95 [0,89–0,99] | 0,95 [0,91–0,99] |

#### recall ≥alto — DEV

| escenario | país | ISO | LSTM | híbrido (decay) | híbrido sin decay |
|---|---|---|---|---|---|
| S1_similar | sin | 0,27 [0,20–0,34] | 0,17 [0,08–0,26] | 0,12 [0,06–0,20] | 0,16 [0,09–0,24] |
| S1_similar | con | 0,27 [0,20–0,34] | 0,24 [0,16–0,33] | 0,13 [0,06–0,21] | 0,18 [0,12–0,27] |
| S1_disimil | sin | 0,41 [0,35–0,48] | 0,21 [0,12–0,30] | 0,11 [0,06–0,17] | 0,17 [0,11–0,23] |
| S1_disimil | con | 0,41 [0,35–0,47] | 0,31 [0,21–0,42] | 0,12 [0,06–0,18] | 0,19 [0,13–0,26] |
| S2_k2 | sin | 0,69 [0,61–0,75] | 0,16 [0,08–0,26] | 0,18 [0,11–0,26] | 0,26 [0,18–0,34] |
| S2_k2 | con | 1,00 [1,00–1,00] | 0,34 [0,24–0,45] | 0,90 [0,87–0,93] | 0,97 [0,95–0,99] |
| S2_k5 | sin | 0,90 [0,85–0,94] | 0,18 [0,09–0,27] | 0,25 [0,16–0,34] | 0,36 [0,26–0,47] |
| S2_k5 | con | 1,00 [1,00–1,00] | 0,41 [0,30–0,54] | 0,98 [0,97–0,99] | 1,00 [1,00–1,00] |
| S2_k10 | sin | 0,93 [0,88–0,96] | 0,18 [0,10–0,28] | 0,28 [0,19–0,37] | 0,40 [0,30–0,50] |
| S2_k10 | con | 1,00 [1,00–1,00] | 0,45 [0,33–0,57] | 0,99 [0,99–1,00] | 1,00 [0,99–1,00] |
| S2_archivos_k2 | sin | 0,31 [0,23–0,39] | 0,16 [0,09–0,26] | 0,06 [0,03–0,11] | 0,11 [0,07–0,15] |
| S2_archivos_k2 | con | 1,00 [1,00–1,00] | 0,35 [0,25–0,47] | 0,66 [0,58–0,74] | 0,88 [0,80–0,95] |
| S2_archivos_k5 | sin | 0,36 [0,27–0,44] | 0,18 [0,09–0,27] | 0,08 [0,04–0,14] | 0,11 [0,07–0,16] |
| S2_archivos_k5 | con | 1,00 [1,00–1,00] | 0,40 [0,28–0,51] | 0,68 [0,60–0,76] | 0,91 [0,86–0,95] |
| S2_archivos_k10 | sin | 0,41 [0,32–0,49] | 0,18 [0,10–0,28] | 0,12 [0,05–0,21] | 0,15 [0,09–0,22] |
| S2_archivos_k10 | con | 1,00 [1,00–1,00] | 0,46 [0,34–0,58] | 0,76 [0,68–0,82] | 0,93 [0,88–0,97] |
| S3 | sin | 1,00 [1,00–1,00] | 0,16 [0,09–0,27] | 0,28 [0,20–0,39] | 0,44 [0,33–0,56] |
| S3 | con | 1,00 [1,00–1,00] | 0,24 [0,15–0,33] | 0,31 [0,22–0,41] | 0,54 [0,42–0,66] |

#### recall ≥alto — HOLDOUT

| escenario | país | ISO | LSTM | híbrido (decay) | híbrido sin decay |
|---|---|---|---|---|---|
| S1_similar | sin | 0,23 [0,16–0,29] | 0,24 [0,13–0,35] | 0,12 [0,06–0,19] | 0,15 [0,09–0,22] |
| S1_similar | con | 0,23 [0,16–0,29] | 0,29 [0,18–0,41] | 0,12 [0,06–0,19] | 0,17 [0,11–0,25] |
| S1_disimil | sin | 0,43 [0,38–0,49] | 0,24 [0,14–0,36] | 0,18 [0,10–0,27] | 0,22 [0,13–0,32] |
| S1_disimil | con | 0,43 [0,38–0,49] | 0,32 [0,21–0,44] | 0,18 [0,10–0,27] | 0,24 [0,17–0,33] |
| S2_k2 | sin | 0,69 [0,61–0,76] | 0,20 [0,10–0,31] | 0,19 [0,12–0,28] | 0,28 [0,19–0,37] |
| S2_k2 | con | 1,00 [1,00–1,00] | 0,30 [0,20–0,41] | 0,91 [0,87–0,94] | 0,96 [0,92–0,99] |
| S2_k5 | sin | 0,87 [0,81–0,92] | 0,22 [0,12–0,33] | 0,27 [0,18–0,37] | 0,37 [0,26–0,49] |
| S2_k5 | con | 1,00 [1,00–1,00] | 0,37 [0,26–0,51] | 0,99 [0,98–1,00] | 1,00 [0,99–1,00] |
| S2_k10 | sin | 0,91 [0,87–0,95] | 0,22 [0,14–0,33] | 0,30 [0,20–0,41] | 0,41 [0,30–0,53] |
| S2_k10 | con | 1,00 [1,00–1,00] | 0,41 [0,29–0,54] | 0,99 [0,98–1,00] | 1,00 [0,99–1,00] |
| S2_archivos_k2 | sin | 0,29 [0,21–0,39] | 0,20 [0,10–0,30] | 0,06 [0,03–0,10] | 0,09 [0,05–0,13] |
| S2_archivos_k2 | con | 1,00 [1,00–1,00] | 0,31 [0,21–0,42] | 0,66 [0,57–0,75] | 0,85 [0,77–0,93] |
| S2_archivos_k5 | sin | 0,32 [0,23–0,41] | 0,22 [0,12–0,32] | 0,08 [0,04–0,13] | 0,12 [0,07–0,19] |
| S2_archivos_k5 | con | 1,00 [1,00–1,00] | 0,38 [0,27–0,50] | 0,71 [0,63–0,79] | 0,88 [0,80–0,95] |
| S2_archivos_k10 | sin | 0,40 [0,31–0,50] | 0,22 [0,13–0,34] | 0,11 [0,04–0,19] | 0,15 [0,08–0,23] |
| S2_archivos_k10 | con | 1,00 [1,00–1,00] | 0,41 [0,28–0,56] | 0,79 [0,71–0,86] | 0,93 [0,87–0,97] |
| S3 | sin | 1,00 [1,00–1,00] | 0,20 [0,10–0,31] | 0,29 [0,20–0,41] | 0,41 [0,29–0,56] |
| S3 | con | 1,00 [1,00–1,00] | 0,24 [0,14–0,35] | 0,30 [0,20–0,41] | 0,44 [0,31–0,58] |

#### recall ≥alto — HOLDOUT_sin_insample_v1

| escenario | país | ISO | LSTM | híbrido (decay) | híbrido sin decay |
|---|---|---|---|---|---|
| S1_similar | sin | 0,33 [0,14–0,52] | 0,05 [0,00–0,14] | 0,09 [0,00–0,27] | 0,20 [0,04–0,34] |
| S1_similar | con | 0,33 [0,15–0,53] | 0,11 [0,00–0,33] | 0,11 [0,00–0,26] | 0,26 [0,08–0,40] |
| S1_disimil | sin | 0,15 [0,06–0,28] | 0,23 [0,00–0,46] | 0,13 [0,00–0,34] | 0,08 [0,01–0,21] |
| S1_disimil | con | 0,15 [0,05–0,29] | 0,47 [0,11–0,71] | 0,15 [0,03–0,36] | 0,17 [0,07–0,29] |
| S2_k2 | sin | 0,43 [0,26–0,61] | 0,03 [0,00–0,08] | 0,35 [0,16–0,55] | 0,46 [0,26–0,62] |
| S2_k2 | con | 1,00 [1,00–1,00] | 0,08 [0,00–0,19] | 0,97 [0,92–1,00] | 1,00 [1,00–1,00] |
| S2_k5 | sin | 0,65 [0,43–0,82] | 0,24 [0,09–0,36] | 0,54 [0,33–0,74] | 0,41 [0,25–0,55] |
| S2_k5 | con | 1,00 [1,00–1,00] | 0,62 [0,53–0,70] | 0,97 [0,92–1,00] | 1,00 [1,00–1,00] |
| S2_k10 | sin | 0,65 [0,44–0,84] | 0,38 [0,16–0,63] | 0,38 [0,16–0,63] | 0,35 [0,14–0,59] |
| S2_k10 | con | 1,00 [1,00–1,00] | 0,95 [0,88–1,00] | 1,00 [1,00–1,00] | 1,00 [1,00–1,00] |
| S2_archivos_k2 | sin | 0,08 [0,02–0,15] | 0,03 [0,00–0,08] | 0,03 [0,00–0,08] | 0,08 [0,00–0,15] |
| S2_archivos_k2 | con | 1,00 [1,00–1,00] | 0,08 [0,00–0,19] | 0,97 [0,92–1,00] | 1,00 [1,00–1,00] |
| S2_archivos_k5 | sin | 0,11 [0,03–0,18] | 0,24 [0,10–0,37] | 0,08 [0,00–0,20] | 0,11 [0,00–0,24] |
| S2_archivos_k5 | con | 1,00 [1,00–1,00] | 0,62 [0,53–0,71] | 0,97 [0,91–1,00] | 1,00 [1,00–1,00] |
| S2_archivos_k10 | sin | 0,08 [0,00–0,18] | 0,38 [0,12–0,61] | 0,05 [0,00–0,17] | 0,08 [0,00–0,21] |
| S2_archivos_k10 | con | 1,00 [1,00–1,00] | 0,92 [0,83–1,00] | 0,95 [0,88–1,00] | 0,97 [0,91–1,00] |
| S3 | sin | 1,00 [1,00–1,00] | 0,00 [0,00–0,00] | 0,89 [0,73–1,00] | 1,00 [1,00–1,00] |
| S3 | con | 1,00 [1,00–1,00] | 0,00 [0,00–0,00] | 0,89 [0,74–1,00] | 1,00 [1,00–1,00] |

#### recall crítico — DEV

| escenario | país | ISO | LSTM | híbrido (decay) | híbrido sin decay |
|---|---|---|---|---|---|
| S1_similar | sin | 0,04 [0,01–0,08] | 0,02 [0,00–0,05] | 0,00 [0,00–0,00] | 0,00 [0,00–0,00] |
| S1_similar | con | 0,04 [0,01–0,09] | 0,03 [0,00–0,07] | 0,00 [0,00–0,00] | 0,00 [0,00–0,00] |
| S1_disimil | sin | 0,03 [0,01–0,07] | 0,04 [0,01–0,09] | 0,00 [0,00–0,00] | 0,00 [0,00–0,00] |
| S1_disimil | con | 0,03 [0,01–0,07] | 0,05 [0,01–0,10] | 0,00 [0,00–0,00] | 0,00 [0,00–0,00] |
| S2_k2 | sin | 0,19 [0,13–0,26] | 0,02 [0,00–0,04] | 0,00 [0,00–0,00] | 0,00 [0,00–0,01] |
| S2_k2 | con | 1,00 [1,00–1,00] | 0,10 [0,05–0,16] | 0,09 [0,04–0,15] | 0,22 [0,14–0,32] |
| S2_k5 | sin | 0,31 [0,23–0,39] | 0,02 [0,01–0,05] | 0,00 [0,00–0,01] | 0,01 [0,00–0,02] |
| S2_k5 | con | 1,00 [1,00–1,00] | 0,12 [0,06–0,19] | 0,09 [0,05–0,15] | 0,25 [0,16–0,34] |
| S2_k10 | sin | 0,37 [0,29–0,44] | 0,02 [0,01–0,05] | 0,00 [0,00–0,01] | 0,01 [0,00–0,02] |
| S2_k10 | con | 1,00 [1,00–1,00] | 0,06 [0,02–0,10] | 0,07 [0,04–0,12] | 0,25 [0,16–0,35] |
| S2_archivos_k2 | sin | 0,06 [0,03–0,11] | 0,02 [0,00–0,04] | 0,00 [0,00–0,00] | 0,00 [0,00–0,00] |
| S2_archivos_k2 | con | 1,00 [1,00–1,00] | 0,11 [0,06–0,17] | 0,09 [0,04–0,14] | 0,23 [0,14–0,33] |
| S2_archivos_k5 | sin | 0,08 [0,04–0,14] | 0,02 [0,01–0,05] | 0,00 [0,00–0,00] | 0,00 [0,00–0,00] |
| S2_archivos_k5 | con | 1,00 [1,00–1,00] | 0,11 [0,06–0,17] | 0,09 [0,05–0,14] | 0,24 [0,16–0,34] |
| S2_archivos_k10 | sin | 0,13 [0,07–0,21] | 0,02 [0,01–0,05] | 0,00 [0,00–0,00] | 0,00 [0,00–0,00] |
| S2_archivos_k10 | con | 1,00 [1,00–1,00] | 0,06 [0,03–0,10] | 0,08 [0,04–0,13] | 0,23 [0,15–0,34] |
| S3 | sin | 0,39 [0,29–0,49] | 0,01 [0,00–0,03] | 0,03 [0,01–0,06] | 0,05 [0,02–0,09] |
| S3 | con | 0,39 [0,28–0,48] | 0,03 [0,01–0,06] | 0,03 [0,01–0,06] | 0,06 [0,02–0,11] |

#### recall crítico — HOLDOUT

| escenario | país | ISO | LSTM | híbrido (decay) | híbrido sin decay |
|---|---|---|---|---|---|
| S1_similar | sin | 0,03 [0,01–0,05] | 0,11 [0,03–0,20] | 0,00 [0,00–0,01] | 0,00 [0,00–0,01] |
| S1_similar | con | 0,03 [0,01–0,06] | 0,11 [0,03–0,20] | 0,00 [0,00–0,01] | 0,00 [0,00–0,01] |
| S1_disimil | sin | 0,03 [0,01–0,06] | 0,11 [0,04–0,20] | 0,00 [0,00–0,00] | 0,00 [0,00–0,01] |
| S1_disimil | con | 0,03 [0,01–0,06] | 0,12 [0,05–0,20] | 0,00 [0,00–0,00] | 0,00 [0,00–0,01] |
| S2_k2 | sin | 0,22 [0,14–0,31] | 0,07 [0,02–0,12] | 0,01 [0,00–0,01] | 0,02 [0,01–0,04] |
| S2_k2 | con | 1,00 [1,00–1,00] | 0,13 [0,06–0,21] | 0,12 [0,07–0,18] | 0,27 [0,19–0,38] |
| S2_k5 | sin | 0,30 [0,21–0,40] | 0,06 [0,02–0,11] | 0,00 [0,00–0,01] | 0,02 [0,00–0,04] |
| S2_k5 | con | 1,00 [1,00–1,00] | 0,16 [0,09–0,23] | 0,12 [0,07–0,18] | 0,29 [0,20–0,41] |
| S2_k10 | sin | 0,39 [0,30–0,48] | 0,06 [0,02–0,12] | 0,01 [0,00–0,02] | 0,03 [0,01–0,06] |
| S2_k10 | con | 1,00 [1,00–1,00] | 0,13 [0,07–0,21] | 0,10 [0,05–0,16] | 0,30 [0,21–0,43] |
| S2_archivos_k2 | sin | 0,09 [0,02–0,18] | 0,07 [0,02–0,12] | 0,00 [0,00–0,00] | 0,00 [0,00–0,01] |
| S2_archivos_k2 | con | 1,00 [1,00–1,00] | 0,12 [0,06–0,19] | 0,11 [0,06–0,18] | 0,27 [0,18–0,38] |
| S2_archivos_k5 | sin | 0,10 [0,03–0,19] | 0,06 [0,02–0,11] | 0,00 [0,00–0,00] | 0,00 [0,00–0,01] |
| S2_archivos_k5 | con | 1,00 [1,00–1,00] | 0,16 [0,09–0,24] | 0,12 [0,07–0,18] | 0,28 [0,19–0,39] |
| S2_archivos_k10 | sin | 0,12 [0,04–0,22] | 0,06 [0,02–0,12] | 0,00 [0,00–0,00] | 0,00 [0,00–0,00] |
| S2_archivos_k10 | con | 1,00 [1,00–1,00] | 0,12 [0,06–0,19] | 0,10 [0,05–0,16] | 0,28 [0,19–0,39] |
| S3 | sin | 0,34 [0,25–0,42] | 0,07 [0,03–0,13] | 0,04 [0,01–0,07] | 0,08 [0,04–0,13] |
| S3 | con | 0,34 [0,25–0,42] | 0,07 [0,03–0,14] | 0,04 [0,01–0,08] | 0,09 [0,05–0,14] |

#### recall crítico — HOLDOUT_sin_insample_v1

| escenario | país | ISO | LSTM | híbrido (decay) | híbrido sin decay |
|---|---|---|---|---|---|
| S1_similar | sin | 0,11 [0,00–0,35] | 0,00 [0,00–0,00] | 0,00 [0,00–0,00] | 0,00 [0,00–0,00] |
| S1_similar | con | 0,11 [0,00–0,36] | 0,00 [0,00–0,00] | 0,00 [0,00–0,00] | 0,00 [0,00–0,00] |
| S1_disimil | sin | 0,00 [0,00–0,00] | 0,00 [0,00–0,00] | 0,00 [0,00–0,00] | 0,00 [0,00–0,00] |
| S1_disimil | con | 0,00 [0,00–0,00] | 0,08 [0,00–0,18] | 0,00 [0,00–0,00] | 0,00 [0,00–0,00] |
| S2_k2 | sin | 0,03 [0,00–0,08] | 0,00 [0,00–0,00] | 0,03 [0,00–0,08] | 0,03 [0,00–0,08] |
| S2_k2 | con | 1,00 [1,00–1,00] | 0,08 [0,00–0,19] | 0,81 [0,61–1,00] | 1,00 [1,00–1,00] |
| S2_k5 | sin | 0,00 [0,00–0,00] | 0,05 [0,00–0,17] | 0,00 [0,00–0,00] | 0,00 [0,00–0,00] |
| S2_k5 | con | 1,00 [1,00–1,00] | 0,57 [0,48–0,66] | 0,78 [0,59–0,95] | 1,00 [1,00–1,00] |
| S2_k10 | sin | 0,03 [0,00–0,09] | 0,11 [0,00–0,34] | 0,00 [0,00–0,00] | 0,03 [0,00–0,09] |
| S2_k10 | con | 1,00 [1,00–1,00] | 0,41 [0,13–0,68] | 0,54 [0,28–0,80] | 0,86 [0,76–0,97] |
| S2_archivos_k2 | sin | 0,00 [0,00–0,00] | 0,00 [0,00–0,00] | 0,00 [0,00–0,00] | 0,00 [0,00–0,00] |
| S2_archivos_k2 | con | 1,00 [1,00–1,00] | 0,08 [0,00–0,19] | 0,76 [0,59–0,91] | 1,00 [1,00–1,00] |
| S2_archivos_k5 | sin | 0,00 [0,00–0,00] | 0,05 [0,00–0,17] | 0,00 [0,00–0,00] | 0,00 [0,00–0,00] |
| S2_archivos_k5 | con | 1,00 [1,00–1,00] | 0,59 [0,47–0,70] | 0,76 [0,58–0,92] | 1,00 [1,00–1,00] |
| S2_archivos_k10 | sin | 0,00 [0,00–0,00] | 0,11 [0,00–0,33] | 0,00 [0,00–0,00] | 0,00 [0,00–0,00] |
| S2_archivos_k10 | con | 1,00 [1,00–1,00] | 0,32 [0,00–0,61] | 0,49 [0,28–0,71] | 0,89 [0,79–0,97] |
| S3 | sin | 0,51 [0,23–0,79] | 0,00 [0,00–0,00] | 0,35 [0,09–0,64] | 0,51 [0,24–0,81] |
| S3 | con | 0,51 [0,26–0,80] | 0,00 [0,00–0,00] | 0,35 [0,10–0,62] | 0,51 [0,24–0,81] |

#### FPR sobre negativos del subconjunto (constante entre escenarios)

| subconjunto | modelo | n_neg | FPR ≥alto | FPR crítico |
|---|---|---|---|---|
| DEV | ISO | 6127 | 0,23 [0,15–0,31] | 0,04 [0,02–0,08] |
| DEV | LSTM | 6127 | 0,10 [0,04–0,18] | 0,01 [0,00–0,03] |
| DEV | híbrido (decay) | 6127 | 0,06 [0,02–0,10] | 0,00 [0,00–0,00] |
| DEV | híbrido sin decay | 6127 | 0,08 [0,04–0,13] | 0,00 [0,00–0,01] |
| HOLDOUT | ISO | 5894 | 0,31 [0,20–0,43] | 0,05 [0,02–0,09] |
| HOLDOUT | LSTM | 5894 | 0,08 [0,03–0,14] | 0,03 [0,01–0,06] |
| HOLDOUT | híbrido (decay) | 5894 | 0,04 [0,02–0,10] | 0,00 [0,00–0,00] |
| HOLDOUT | híbrido sin decay | 5894 | 0,05 [0,02–0,10] | 0,00 [0,00–0,01] |
| HOLDOUT_sin_insample_v1 | ISO | 65 | 0,12 [0,03–0,23] | 0,00 [0,00–0,00] |
| HOLDOUT_sin_insample_v1 | LSTM | 65 | 0,00 [0,00–0,00] | 0,00 [0,00–0,00] |
| HOLDOUT_sin_insample_v1 | híbrido (decay) | 65 | 0,09 [0,02–0,15] | 0,00 [0,00–0,00] |
| HOLDOUT_sin_insample_v1 | híbrido sin decay | 65 | 0,12 [0,04–0,23] | 0,00 [0,00–0,00] |

#### Carga de alertas

| base | modelo | usuario_dias | usuarios | alto_o_mas | critico |
|---|---|---|---|---|---|
| negativos_DEV | iso | 6127 | 62 | 0,23 [0,15–0,31] | 0,04 [0,02–0,07] |
| negativos_DEV | lstm | 6127 | 62 | 0,10 [0,04–0,18] | 0,01 [0,00–0,03] |
| negativos_DEV | hibrido | 6127 | 62 | 0,08 [0,04–0,13] | 0,00 [0,00–0,01] |
| negativos_DEV | hibrido_decay | 6127 | 62 | 0,06 [0,02–0,11] | 0,00 [0,00–0,00] |
| negativos_DEV_sin_insample_v1 | iso | 3593 | 32 | 0,27 [0,16–0,39] | 0,04 [0,02–0,08] |
| negativos_DEV_sin_insample_v1 | lstm | 3593 | 32 | 0,04 [0,00–0,10] | 0,01 [0,00–0,03] |
| negativos_DEV_sin_insample_v1 | hibrido | 3593 | 32 | 0,04 [0,02–0,09] | 0,00 [0,00–0,00] |
| negativos_DEV_sin_insample_v1 | hibrido_decay | 3593 | 32 | 0,03 [0,01–0,08] | 0,00 [0,00–0,00] |
| negativos_HOLDOUT | iso | 5894 | 57 | 0,31 [0,19–0,44] | 0,05 [0,02–0,09] |
| negativos_HOLDOUT | lstm | 5894 | 57 | 0,08 [0,03–0,14] | 0,03 [0,01–0,07] |
| negativos_HOLDOUT | hibrido | 5894 | 57 | 0,05 [0,02–0,10] | 0,00 [0,00–0,01] |
| negativos_HOLDOUT | hibrido_decay | 5894 | 57 | 0,04 [0,02–0,09] | 0,00 [0,00–0,00] |
| negativos_HOLDOUT_sin_insample_v1 | iso | 65 | 10 | 0,12 [0,03–0,23] | 0,00 [0,00–0,00] |
| negativos_HOLDOUT_sin_insample_v1 | lstm | 65 | 10 | 0,00 [0,00–0,00] | 0,00 [0,00–0,00] |
| negativos_HOLDOUT_sin_insample_v1 | hibrido | 65 | 10 | 0,12 [0,03–0,22] | 0,00 [0,00–0,00] |
| negativos_HOLDOUT_sin_insample_v1 | hibrido_decay | 65 | 10 | 0,09 [0,03–0,15] | 0,00 [0,00–0,00] |
| poblacion_test | iso | 12236 | 262 | 0,26 [0,20–0,34] | 0,04 [0,02–0,07] |
| poblacion_test | lstm | 12236 | 262 | 0,09 [0,05–0,14] | 0,02 [0,01–0,04] |
| poblacion_test | hibrido | 12236 | 262 | 0,07 [0,04–0,10] | 0,00 [0,00–0,01] |
| poblacion_test | hibrido_decay | 12236 | 262 | 0,05 [0,03–0,09] | 0,00 [0,00–0,00] |

### 2.2 Lectura

- DEV y HOLDOUT coinciden dentro de los IC para el híbrido en todos los escenarios: no hay señal de que la exploración en DEV haya sobreajustado.
- ISO domina en volumen/horario (S2, S3) y está en el azar en S1; el híbrido diluye a ISO en S2/S3 (S3 HOLDOUT 0,80 vs 0,90) y lo mejora levemente en S1_disimil (0,68 vs 0,62). Sin decay el híbrido ordena mejor (S3 0,88) con algo más de FPR (≥alto 5% vs 4% en HOLDOUT).
- Con país mezclado en el día (S2/S2_archivos con país) el piso de ISO lleva el recall ≥alto del híbrido a 0,66-0,99; sin país, 0,06-0,30. Crítico casi no se alcanza sin país.
- LSTM sin país: 0,52-0,63 en DEV y HOLDOUT, siendo in-sample para la mayoría de las víctimas.

### 2.3 HOLDOUT sin in-sample del LSTM v1

Son 10 víctimas con split LSTM `none`: tan poca actividad previa que nunca cerraron una secuencia de 50 eventos. Sus 65 días negativos tienen riesgo LSTM 0 (convención del benchmark: sin chunk = 0) y los chunks de los positivos aparecen solo cuando los eventos inyectados completan 50 (cobertura LSTM de los positivos 49%; máximo de chunks por víctima entre 2 y 22). Por eso el LSTM da 1,00 en S2_k10 y 0,50 en S3: **mide cobertura, no señal**. Con 65 negativos los IC son muy amplios. El híbrido ahí (S2 sin país 0,77-0,87, S3 0,96, FPR ≥alto 0,09) es esencialmente ISO. La evidencia fuera de muestra del LSTM sigue siendo la de DEV sin in-sample (32 víctimas, −0,02 a −0,08 de AUC frente a DEV completo, [V2 §4.3]).

### 2.4 ISO v2 en HOLDOUT (fila informativa)

ROC-AUC (con = sin país, v2 no lee ubicación salvo el sorteo distinto de las ráfagas de S2):

| escenario | ISO v1 DEV | ISO v1 HOLDOUT | ISO v2 DEV | ISO v2 HOLDOUT |
|---|---|---|---|---|
| S1_similar | 0,53 | 0,46 | 0,49 | 0,42 [0,33–0,52] |
| S1_disimil | 0,65 | 0,62 | 0,57 | 0,52 [0,42–0,64] |
| S2_k2 / k5 / k10 | 0,80 / 0,89 / 0,91 | 0,76 / 0,85 / 0,88 | 0,98 / 0,99 / 0,99 | 0,98 / 0,99 / 0,99 |
| S2_archivos_k2 / k5 / k10 | 0,58 / 0,61 / 0,65 | 0,50 / 0,54 / 0,59 | 0,58 / 0,59 / 0,65 | 0,50 / 0,53 / 0,58 |
| S3 | 0,93 | 0,90 | 0,94 | 0,94 [0,92–0,97] |
| FPR ≥70 negativos | 0,23 | 0,31 | 0,23 | 0,38 [0,24–0,52] |

Mismo patrón que DEV [V2 §4.7]: ganancia en S2 por `n_share_events` (circular con S2), empate en S2_archivos, pérdida en S1, y además más FPR en HOLDOUT. **No cambia la decisión de mantener v1.** Tablas completas de v2 (PR, recall, crítico): `data/benchmark/ampliado/metricas_v2_holdout.md`.

---

## 3. RF-21: gate de promoción con el benchmark

### 3.1 Diff resumido

| archivo | cambio |
|---|---|
| `api/app/scoring/metricas_service.py` | Reescrito. Se borran `calcular_metrica_iso/lstm`, `PRECISION_COMPARACION_DECIMALES` y `bootstrap_metricas_vigentes`. Nuevos: `precondicion(candidato)` (fail-safe mundos / corte), `metricas_benchmark(tag)` (AUC del híbrido con decay por primario sin país + media, FPR `nivel_decay ∈ {alto, critico}` en negativos DEV), `decidir(cand, vig)` (pura; `MARGEN_AUC=0,02`, `MARGEN_FPR=0,01`), `async evaluar_gate(candidato, vigente)` (puntúa los dos con `puntuar.py --run ampliado --artifacts-dir X --tag gate_{candidato,vigente}` vía `ejecutar_pipeline_reentrenamiento(comandos)`, subprocess async ya existente; nunca levanta) y `async comparar_y_promover(reentrenamiento_id, respaldo)` (gate → `reload_artifacts()` si pasa → filas en `metricas_modelo` → `update_variacion_metrica`). |
| `api/app/scoring/reentrenamiento_scheduler.py` | `await metricas_service.comparar_y_promover(reentrenamiento_id, respaldo)` (antes sync, sin respaldo) + docstring. |
| `api/app/scoring/history_store.py` | `write_metrica_modelo(..., rol, metricas, motivo)` con métrica/cantidad opcionales; se borra `get_metrica_vigente` (sin uso: el vigente se vuelve a puntuar). |
| `api/app/scoring/main.py` | Sin `bootstrap_metricas_vigentes` en el lifespan. |
| `api/tests/conftest.py`, `test_deploy_flags.py`, `test_reentrenamiento_backup.py` | Quitan el patch de `bootstrap_metricas_vigentes`; fakes de `comparar_y_promover` async con 2 argumentos. |
| `api/tests/test_gate_promocion.py` | Nuevo, 12 tests (ver 3.4). |
| `api/app/scoring/sql/010_metricas_modelo_gate_benchmark.sql` | Nuevo, **no ejecutado**. |
| `scripts/benchmark/gate_promocion.py` | Nuevo: corre `evaluar_gate` entre dos raíces, sin pipeline, sin hot-swap, sin Postgres. |

Criterio: promueve si (a) `auc_media_cand ≥ auc_media_vig − 0,02` y (b) `fpr_alto_cand ≤ fpr_alto_vig + 0,01`, sobre los 62 víctimas DEV (positivos: mundos S2_k2/k5/k10/S3 sin país; negativos: 6.127 días limpios post-corte de las víctimas). El corte se verifica con el primer día de `<candidato>/scripts/models/isoforest_test_results.parquet` == 2021-08-03 (Fase4 entrena con `date <= 2021-08-02`). El motivo de cada caso empieza con `promueve:`, `rechaza:` o `no promueve (fail-safe):`.

Registro: `metricas_modelo.modelo = 'benchmark_dev'`. Si hubo puntuado, se desmarca la vigente anterior y se insertan dos filas (candidato con `es_vigente = pasa`, vigente con `es_vigente = not pasa`). En fail-safe, una sola fila del candidato con métrica NULL y el motivo. `historial_reentrenamientos.variacion_metrica` = motivo + `[gate Ns]`.

### 3.2 SQL pendiente (lo corre el autor)

`psql "$SUPABASE_DB_URL" -f api/app/scoring/sql/010_metricas_modelo_gate_benchmark.sql`

```sql
ALTER TABLE metricas_modelo
    ALTER COLUMN metrica_valor DROP NOT NULL,
    ALTER COLUMN cantidad_muestras DROP NOT NULL,
    ADD COLUMN IF NOT EXISTS rol      TEXT,   -- 'candidato' | 'vigente' (NULL en filas viejas)
    ADD COLUMN IF NOT EXISTS metricas JSONB,
    ADD COLUMN IF NOT EXISTS motivo   TEXT;
```
Idempotente. Hasta correrlo, `write_metrica_modelo` falla best-effort (queda en el log) y el motivo igual llega a `historial_reentrenamientos.variacion_metrica`. Las filas viejas `iso`/`lstm` quedan como historial.

### 3.3 Demostración real (sin Fase1-6)

`python scripts/benchmark/gate_promocion.py --candidato <raíz> --vigente .` (logs `data/benchmark/ampliado/gate_*.log`):

| candidato | AUC S2_k2 / k5 / k10 / S3 | AUC media | FPR ≥alto DEV | decisión | tiempo |
|---|---|---|---|---|---|
| vigente (`.`) | 0,741 / 0,778 / 0,781 / 0,791 | 0,7726 | 0,0557 | — | |
| vigente vs vigente | idéntico | 0,7726 vs 0,7726 (mín. 0,7526) | 0,0557 vs 0,0557 (máx. 0,0657) | **promueve** | 439,5 s |
| `artifacts_v2` vs vigente | 0,843 / 0,847 / 0,844 / 0,824 | 0,8395 → (a) ok | **0,0734** > 0,0657 → (b) NO | **rechaza** | 450,9 s |

Por qué rechaza v2: ordena mejor en los primarios (la ganancia de `n_share_events` en S2 y algo en S3), pero el híbrido v2 pone en alto el 7,3% de los días limpios DEV contra el 5,6% del vigente (ISO v2 marca más anomalías: tasa de piso 1,86% vs 1,31% [V2 §4.1] y su referencia de percentil es otra). La regla (b) existe justamente para que una mejora de ranking no se pague con más carga de alertas.

Consistencia: las métricas del vigente coinciden con el benchmark HOLDOUT/DEV de §2 (FPR ≥alto híbrido con decay en negativos DEV 0,06; AUC S3 0,79).

**Tiempo que agrega el gate al pipeline: ~7,4 min** (dos `puntuar.py` de ~3,7 min en serie + cálculo < 1 s). Frente a Fase5 (~35-40 min) y Fase3 (~17 min) [V2 §2] es ~10% del pipeline.

### 3.4 Tests

`api/tests/test_gate_promocion.py` (mocks: no corre `puntuar.py`, no carga artefactos, no toca Postgres): pasa dentro de los márgenes (y verifica tags `gate_candidato`/`gate_vigente`); no pasa por (a); no pasa por (b); borde exacto pasa; fail-safe mundos faltantes (no puntúa); fail-safe corte distinto (no puntúa); fail-safe puntuado falla; fail-safe cálculo de métricas levanta; `metricas_benchmark` sobre scores sintéticos (AUC 0,75 y FPR 0,25 calculados a mano, la población no víctima no cuenta); `comparar_y_promover` con pasa/no pasa (hot-swap sí/no, filas candidato/vigente, `variacion_metrica`); fail-safe registra solo el motivo y no desmarca la vigente.

- `api/tests`: **244 passed** (232 previos + 12 nuevos), `SUPABASE_DB_URL=` vacío, FakeRedis, IAM none, con artefactos.
- `agent/tests`: **86 passed**.

## 4. Regresión

`scripts/run_regression_test.py` (10:49-11:14, 25 min 8 s, mismas variables vacías + FakeRedis): **FALLO con exactamente las 6 discrepancias conocidas, ninguna nueva, valores idénticos** a `sesion_higiene_pipeline_20261006.md` y `modelos_v2_20261008.md` §6. Exit code 1, el esperado con discrepancias.

| uid / fecha | esperado | actual | diff |
|---|---|---|---|
| digital-harlequin… 2020-05-15 | 97,278176 | 95,151913 | 2,126264 |
| digital-harlequin… 2020-05-19 | 96,761697 | 92,942753 | 3,818944 |
| digital-harlequin… 2020-05-20 | 96,753841 | 92,321981 | 4,431861 |
| digital-harlequin… 2020-05-22 | 96,535940 | 90,805810 | 5,730130 |
| digital-harlequin… 2020-09-08 | 98,627875 | 97,660272 | 0,967603 |
| big-maroon… 2022-09-29 | 33,992771 | 50,525383 | 16,532612 |

Esperable: esta sesión no tocó el camino de scoring (`hybrid_service`, `isoforest_service`, `lstm_service`, features).

## 5. Tiempos

| paso | duración |
|---|---|
| `puntuar.py` HOLDOUT v1 / v2 | 3 min 22 s / 3 min 54 s |
| `metricas.py` HOLDOUT v1 (1.000 remuestreos, 4 subconjuntos, 5 modelos) | 26 min 47 s (más 21 min 46 s del intento abortado) |
| `metricas.py` HOLDOUT v2 (solo ISO) | 4 min 19 s |
| gate vigente vs vigente / v2 vs vigente | 7 min 25 s / 7 min 37 s |
| pytest `api/tests` / `agent/tests` | 23 s / 3 s |
| `run_regression_test.py` | 25 min 8 s |

## 6. Archivos tocados y git status

**Commit previo:** `82c298c docs(analysis): modelos v2 y benchmark ampliado DEV/HOLDOUT` en `feature/modelos-v2`, sin trailers. Después: `git checkout -b feature/cierre-modelos`.

**Limpieza git:** `git rm --cached scripts/analysis/gap_5a_full_run.pid` (el archivo sigue en disco) y `*.pid` en `.gitignore`.

**Modificados:** `.gitignore`, `CLAUDE.md` (sección "Estado final de los modelos", referencias a RF-21, conteo de tests), `docs/general/glosario_dominio.md` (entrada `metricas_modelo` reescrita), `api/app/scoring/{metricas_service,history_store,main,reentrenamiento_scheduler}.py`, `api/tests/{conftest,test_deploy_flags,test_reentrenamiento_backup}.py`, `scripts/benchmark/{metricas,generar_escenarios}.py`, `scripts/benchmark/README.md`.

**Nuevos:** `api/app/scoring/sql/010_metricas_modelo_gate_benchmark.sql` (no ejecutado), `api/tests/test_gate_promocion.py`, `scripts/benchmark/gate_promocion.py`, `docs/analysis/informe_final_modelos.md`, este documento.

**Salidas (gitignoradas) en `data/benchmark/ampliado/`:** `{scores,secuencias,dias,chunks}_{v1,v2}_holdout.parquet`, `metricas_{v1,v2}_holdout.{csv,md}`, `carga_alertas_{v1,v2}_holdout.csv`, `{scores,secuencias,dias,chunks}_gate_{candidato,vigente}.parquet` (de la última demo, v2 vs vigente), `manifest.json` (con `holdout_usos`), logs `puntuar_holdout.log`, `metricas_{v1,v2}_holdout.log`, `metricas_v1_holdout_intento1_crash.log`, `gate_vig_vs_vig.log`, `gate_v2_vs_vig.log`.

**`git status --short`** al cierre:

```
 M .gitignore
 M CLAUDE.md
 M api/app/scoring/history_store.py
 M api/app/scoring/main.py
 M api/app/scoring/metricas_service.py
 M api/app/scoring/reentrenamiento_scheduler.py
 M api/tests/conftest.py
 M api/tests/test_deploy_flags.py
 M api/tests/test_reentrenamiento_backup.py
 M docs/general/glosario_dominio.md
D  scripts/analysis/gap_5a_full_run.pid
 M scripts/benchmark/README.md
 M scripts/benchmark/generar_escenarios.py
 M scripts/benchmark/metricas.py
?? api/app/scoring/sql/010_metricas_modelo_gate_benchmark.sql
?? api/tests/test_gate_promocion.py
?? docs/analysis/informe_final_modelos.md
?? docs/analysis/sesion_cierre_modelos_20261008.md
?? docs/e75/
?? scripts/benchmark/gate_promocion.py
```

`docs/e75/` apareció sin trackear durante la sesión y no lo creó esta sesión; no se tocó.

## 7. Pendientes

- Correr la migración `010` contra Supabase (autor).
- La promoción con un modelo genuinamente nuevo de Fase1-6 sigue sin ejercitarse de punta a punta; el gate se probó con artefactos existentes.
- El gate no protege contra el split aleatorio por usuario del LSTM v1: con usuarios nuevos, víctimas DEV pueden caer en su train. El chequeo de corte solo cubre IsolationForest.
- `api/tests` en árbol limpio (comando del CI) no se recontó; `test_gate_promocion.py` no necesita artefactos.
