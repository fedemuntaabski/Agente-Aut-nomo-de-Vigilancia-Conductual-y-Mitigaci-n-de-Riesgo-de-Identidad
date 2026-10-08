# E75 / X4: tres cifras con el juego de modelos vigente

Fecha: 2026-10-08. Rama `analysis/e75-x4`, creada desde `7a8d018` (los cambios sin commitear del cierre de modelos siguen en el working tree y no forman parte de este commit). Juego vigente: corrida del 02/09 con referencias de percentil regeneradas el 06/10 (detalle y MD5 en `docs/e75/x2b_origen_cifras.md` §1).

No se reentrenó, no se re-ejecutó ningún notebook, no se repuntuó el benchmark y nada corrió contra AWS, Redis ni Postgres reales (`SUPABASE_DB_URL=` vacío; `validacion_escenarios.py` fuerza FakeRedis e `IAM_PROVIDER=none`). Los MD5 de los 12 artefactos del juego vigente, de las 5 salidas offline de Fase6 y de `scores_v1_holdout.parquet`, `metricas_v1_holdout.csv`, `mundos.parquet` y `manifest.json` dieron **iguales antes y después**.

Script nuevo: `scripts/analysis/x4_cifras_vigentes.py` (solo lectura, sin API ni TensorFlow).

## Comandos y duraciones

| Paso | Comando | Duración |
|---|---|---|
| Validación 10.6 | `SUPABASE_DB_URL= .venv/Scripts/python scripts/analysis/validacion_escenarios.py --n-uids 15 --seed 42` | 162 s |
| Curva | `SUPABASE_DB_URL= .venv/Scripts/python scripts/analysis/curva_umbral.py` | 2 s |
| Las tres cifras | `SUPABASE_DB_URL= .venv/Scripts/python scripts/analysis/x4_cifras_vigentes.py` | 3 s |

Entorno: Windows 11 26200, Python 3.11.9 del `.venv`. Las salidas de los dos primeros quedan en `reports/validacion_escenarios/` (gitignoreado, no versionado). La salida del X2b ya no estaba (se había movido a un scratchpad de esa sesión), así que la validación se volvió a correr.

---

## 1. Correlación entre IsolationForest y LSTM

**Fuente**: `data/processed/score_hibrido/isoforest_risk_full.parquet` y `lstm_risk_full.parquet` (salidas de Fase6 del 02/09), referencia `models/score_hibrido/lstm_user_mean_error_train_reference.pkl` (06/10).

**Método**: el del diagnóstico del 26/08 (`docs/general/diagnostico_correlacion_iso_lstm_20260826.md`, rama `origin/analysis/correlacion-iso-lstm`), replicado exactamente:
- Cobertura completa = uids presentes en ambos parquets: 909 en ISO, 234 en LSTM, **234 en común**.
- Riesgo ISO por usuario = media de `risk_score` (percentil antes del decay) sobre todos sus días.
- Riesgo LSTM por usuario = `to_risk_percentile(media de reconstruction_error, referencia de train, higher_is_riskier=True)` (`scripts/_score_common.py:62`), que es el mismo cálculo que hace `compute_lstm_user_risk` en `api/app/scoring/lstm_service.py:70`.
- Análisis principal por usuario. El análisis por día repite el valor LSTM del usuario en cada uno de sus días, así que sus observaciones no son independientes; solo sirve de contraste.

| Nivel | n | Pearson r | p (Pearson) | Spearman ρ | p (Spearman) |
|---|---|---|---|---|---|
| **usuario (principal)** | **234** | **−0,2183** | **7,7·10⁻⁴** | **−0,2179** | **7,9·10⁻⁴** |
| día (contraste, días con el mismo valor LSTM) | 60.022 | −0,1717 | < 10⁻³⁰⁰ | −0,2048 | < 10⁻³⁰⁰ |

**Diferencias con la cifra anterior (−0,20 del 26/08)**: el método es el mismo. Cambian los datos: modelos del 02/09 en lugar de los del 22-23/08, y la referencia de percentil del LSTM regenerada el 06/10. El −0,218 coincide con la medición ad hoc del 06/10 (`docs/analysis/diagnostico_entrenamiento_modelos.md:205,248`), que usaba los mismos modelos pero la referencia vieja. Como el percentil es una transformación monótona, cambiar la referencia casi no mueve Spearman. La lectura no cambia: hay una correlación negativa débil (R² ≈ 4,8 %), así que los dos modelos no son redundantes, y vale solo para los 234 usuarios con cobertura completa.

---

## 2. Curva de sensibilidad por umbral (validación de 10.6)

**Fuente**: `reports/validacion_escenarios/curva_umbral.csv`, generado por `curva_umbral.py` a partir de la corrida nueva de `validacion_escenarios.py` (15 usuarios, semilla 42, 47 candidatos, 10.535 eventos reproducidos).

**Detección atribuible** (es la definición del script): el `score_max` del híbrido durante la inyección llega al umbral t, y el puntaje del usuario antes de la inyección estaba por debajo de t. Para cada umbral se da el % de usuarios y, entre paréntesis, el conteo sobre 15. El script usa los umbrales 40 a 90 de 5 en 5.

| t | E1 | E2 | E3 | E4 |
|---|---|---|---|---|
| 40 | 6,7 (1/15) | 6,7 (1/15) | 0,0 (0/15) | 6,7 (1/15) |
| 45 | 6,7 (1/15) | 6,7 (1/15) | 0,0 (0/15) | 6,7 (1/15) |
| 50 | 13,3 (2/15) | 13,3 (2/15) | 13,3 (2/15) | 13,3 (2/15) |
| 55 | 13,3 (2/15) | 26,7 (4/15) | 20,0 (3/15) | **33,3 (5/15)** |
| 60 | 13,3 (2/15) | 26,7 (4/15) | 13,3 (2/15) | 26,7 (4/15) |
| 65 | 13,3 (2/15) | 26,7 (4/15) | 26,7 (4/15) | **33,3 (5/15)** |
| 70 | 0,0 (0/15) | 6,7 (1/15) | 0,0 (0/15) | 13,3 (2/15) |
| 75 | 0,0 (0/15) | 6,7 (1/15) | 0,0 (0/15) | 6,7 (1/15) |
| 80 | 0,0 (0/15) | 0,0 (0/15) | 0,0 (0/15) | 0,0 (0/15) |
| 85 | 0,0 (0/15) | 6,7 (1/15) | 0,0 (0/15) | 6,7 (1/15) |
| 90 | 0,0 (0/15) | 0,0 (0/15) | 0,0 (0/15) | 0,0 (0/15) |

E1 = exfiltración, E2 = fuera de horario, E3 = cambio de país, E4 = combinado.

- **Máximo**: 33,3 % en E4, con t=55 y con t=65. Coincide con X2b.
- **t=70 frente a la medición por nivel ≥ alto de 10.6**: E1 0, E2 1, E3 0, E4 2, total 3/60. Coincide con X2b (`docs/e75/x2b_origen_cifras.md` §3) y con el `resumen.csv` de esta corrida. Detectados en bruto ≥ alto: 2, 3, 2 y 4; ya en alto antes de inyectar: 2 por escenario; crítico: 0/60.
- **Días sin inyección**: solo hay tasa base en los puntos de nivel, porque `dias_normales.csv` guarda el nivel y no el score del día. Con t=70 (nivel ≥ alto, incluye `regla_piso`) da **15,4 % (100/650)**: 14,3 % en cobertura completa (n=553) y 21,6 % en parcial (n=97). Con t=90 (crítico) da 0 %.
- **La curva no es monótona** (con 85 hay 1 caso y con 80 hay 0) por cómo se define "atribuible": un usuario cuyo puntaje previo estaba entre 80 y 85 no cuenta como atribuible con t=80, pero sí con t=85 si la inyección lo lleva a 85 o más. Con 15 usuarios, cada usuario vale 6,7 puntos porcentuales.
- El mismo script informa que el 99,95 % de los eventos de `clean_valid_*.parquet` (8.490.054 de 8.494.616) tiene país `unknown`.

---

## 3. Precisión y F1 del híbrido en nivel alto, benchmark HOLDOUT

**Fuente**: las predicciones por usuario-día **ya estaban guardadas** en `data/benchmark/ampliado/scores_v1_holdout.parquet` (salida de `puntuar.py --holdout` del 08/10), así que no se repuntuó. El recall de referencia es el de `metricas_v1_holdout.csv` (`subconjunto=HOLDOUT`, `modelo=hibrido_decay`, `recall_70`).

**Método**: se usa el modelo `hibrido_decay` (híbrido de producción con decay), y un usuario-día cuenta como alerta si `nivel_decay ∈ {alto, critico}`, con la regla de piso aplicada. La selección es la misma de `scripts/benchmark/metricas.py`:
- 57 víctimas HOLDOUT (`mundos.bench == "HOLDOUT"`).
- Positivos: los días de los mundos del escenario y país.
- Negativos: los días originales de test de esas mismas víctimas (5.894).
- Precisión = VP / días en alto (VP + FP). F1 = 2PR/(P+R).
- IC 95 %: bootstrap sobre víctimas con 1.000 réplicas y semilla 42, usando `metricas.bootstrap`.
- **Control**: el script verifica con un assert que n_pos, n_neg, recall y FPR coinciden con `metricas_v1_holdout.csv` (tolerancia 1e-9), y pasa en las 18 combinaciones. Los FP son los mismos en todas las filas: 253 días negativos en alto (FPR 4,29 %).

### Sin país

| Escenario | n_pos | VP | Días en alto | Precisión [IC 95] | Recall [IC 95] | F1 [IC 95] |
|---|---|---|---|---|---|---|
| S1 disímil | 699 | 123 | 376 | 0,327 [0,171–0,562] | 0,176 [0,096–0,273] | 0,229 [0,131–0,341] |
| S1 similar | 608 | 72 | 325 | 0,222 [0,142–0,393] | 0,118 [0,058–0,191] | 0,154 [0,090–0,218] |
| S2 k=2 | 599 | 115 | 368 | 0,312 [0,196–0,512] | 0,192 [0,116–0,275] | 0,238 [0,161–0,318] |
| S2 k=5 | 599 | 163 | 416 | 0,392 [0,247–0,602] | 0,272 [0,177–0,380] | 0,321 [0,234–0,422] |
| S2 k=10 | 599 | 179 | 432 | 0,414 [0,263–0,625] | 0,299 [0,198–0,415] | 0,347 [0,249–0,459] |
| S2 archivos k=2 | 599 | 35 | 288 | 0,122 [0,073–0,223] | 0,058 [0,030–0,096] | 0,079 [0,046–0,116] |
| S2 archivos k=5 | 599 | 47 | 300 | 0,157 [0,084–0,327] | 0,078 [0,035–0,137] | 0,105 [0,054–0,164] |
| S2 archivos k=10 | 599 | 65 | 318 | 0,204 [0,105–0,407] | 0,109 [0,042–0,185] | 0,142 [0,065–0,233] |
| S3 | 599 | 176 | 429 | 0,410 [0,275–0,601] | 0,294 [0,202–0,407] | 0,342 [0,258–0,439] |

### Con país

| Escenario | n_pos | VP | Días en alto | Precisión [IC 95] | Recall [IC 95] | F1 [IC 95] |
|---|---|---|---|---|---|---|
| S1 disímil | 699 | 125 | 378 | 0,331 [0,181–0,562] | 0,179 [0,095–0,279] | 0,232 [0,133–0,347] |
| S1 similar | 608 | 75 | 328 | 0,229 [0,146–0,382] | 0,123 [0,058–0,204] | 0,160 [0,091–0,226] |
| S2 k=2 | 599 | 545 | 798 | 0,683 [0,513–0,849] | 0,910 [0,869–0,943] | 0,780 [0,656–0,876] |
| S2 k=5 | 599 | 593 | 846 | 0,701 [0,527–0,856] | 0,990 [0,980–0,998] | 0,821 [0,689–0,919] |
| S2 k=10 | 599 | 593 | 846 | 0,701 [0,533–0,858] | 0,990 [0,980–0,998] | 0,821 [0,694–0,920] |
| S2 archivos k=2 | 599 | 394 | 647 | 0,609 [0,429–0,797] | 0,658 [0,564–0,746] | 0,632 [0,517–0,733] |
| S2 archivos k=5 | 599 | 427 | 680 | 0,628 [0,449–0,810] | 0,713 [0,638–0,789] | 0,668 [0,551–0,771] |
| S2 archivos k=10 | 599 | 475 | 728 | 0,652 [0,480–0,829] | 0,793 [0,709–0,863] | 0,716 [0,595–0,820] |
| S3 | 599 | 180 | 433 | 0,416 [0,264–0,605] | 0,301 [0,198–0,406] | 0,349 [0,259–0,449] |

**Salvedades**:
- **La precisión depende de la prevalencia del benchmark.** Hay unos 600 días positivos frente a 5.894 negativos (alrededor de 9 %), y esa proporción la fija el diseño del benchmark, no la operación real. Con la misma FPR (4,3 %) y menos días atacados, la precisión operativa sería menor. Por eso estas cifras no son "la precisión del sistema": comparan escenarios entre sí bajo una misma prevalencia.
- Los IC de precisión son anchos porque los 253 FP están concentrados: caen en 30 de las 57 víctimas, una sola aporta 113 y las 5 primeras suman 174. El bootstrap sobre víctimas captura esa concentración.
- **Uso del HOLDOUT**: esto es una lectura adicional de predicciones que ya existían, no una nueva evaluación ni una selección de modelo. No se usó para decidir nada, no se tocó `manifest.json` (sigue con su único registro en `holdout_usos`) y no se corrió `metricas.py`.
- El LSTM v1 está dentro de la muestra para 47 de las 57 víctimas HOLDOUT (`informe_final_modelos.md`). Eso hace optimista al componente LSTM del híbrido en estas cifras.
