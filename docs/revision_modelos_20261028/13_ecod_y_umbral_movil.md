# Segunda alternativa medida (ECOD) y umbral por cuantil móvil (2026-10-28)

Script: `scripts/analysis/alternativas_tercer_modelo.py` (`selftest`, `ecod`, `umbral`). Solo DEV, sin país. Salidas en `data/sandbox/20261028/alternativas/`. HOLDOUT no se tocó. Cifras [V].

## 1. ECOD como alternativa (Li et al., 2022: detección por colas de la distribución empírica)

Implementado en numpy, sin dependencia nueva, sobre las mismas 8 variables diarias de ISO. Se ajusta con los 49.048 usuario-días ≤ 2021-08-02 de `dias_v1.parquet` y se evalúa contra los 6.127 negativos DEV. ROC-AUC [IC 95 %, bootstrap sobre víctimas], fuente `resultados_ecod.json`:

| escenario | ECOD | ISO | híbrido (decay) | Markov (`12_...`) |
|---|---|---|---|---|
| S1 similar | 0,542 [0,458–0,629] | 0,529 | 0,575 | **0,686** |
| S1 disímil | 0,719 [0,632–0,801] | 0,654 | 0,682 | **0,904** |
| S2 k2 / k5 / k10 (sens.) | 0,782 / 0,883 / 0,928 | 0,805 / 0,892 / 0,910 | 0,741 / 0,778 / 0,781 | 0,55 / 0,60 / 0,61 |
| S2_archivos k10 (sens.) | 0,719 | 0,649 | 0,659 | 0,922 |
| S3 (sens.) | 0,948 [0,926–0,968] | 0,930 | 0,791 | 0,53 |

Variable dominante de ECOD en los días positivos: `type_entropy` (1.636), `avg_hour` (1.593), `n_distinct_types` (1.125), `n_events` (1.090).

**Lectura.**
- ECOD es **redundante con ISO**: mismo espacio, mismo perfil de detección, diferencias dentro de los IC salvo S1 disímil, donde da +0,07, con IC solapados. No cubre el hueco de identidad: S1 similar 0,54 contra 0,69 de Markov.
- Lo que ECOD sí ofrece frente a ISO es **explicación nativa por variable**: la cola de cada feature suma al score de forma directa. Si en el futuro se quisiera reemplazar ISO por algo más explicable, es el candidato, sin hiperparámetros y sin dependencias. No es un tercer modelo.
- **Esto confirma la elección de Markov** como tercer modelo: es el único de los medidos que aporta en un eje distinto (identidad/secuencia) del que ya cubre ISO (volumen/horario).

## 2. Umbral por cuantil móvil (arreglo propuesto tras el fallo de FPR en HOLDOUT)

En HOLDOUT, el OR con umbrales absolutos fijados en DEV dio una FPR de 6,7 % contra un objetivo de 5 % (`12_resultados_markov.md` §7). Propuesta: para cada día *d*, el umbral de cada detector es el cuantil de sus scores sobre los días reales observados en `[d − ventana, d)`. Solo usa días anteriores y ninguna etiqueta. El presupuesto es FPR 5 %, con 65 % para ISO. Población de referencia: los días limpios de las víctimas DEV (62 usuarios). Fuente: `resultados_umbral_movil*.json`.

| ventana | FPR total (5.827 negativos) | FPR por trimestre (2021T3 … 2022T3) | S1 disímil | S1 similar | S2 k2/k5/k10 (sens.) | S3 (sens.) |
|---|---|---|---|---|---|---|
| 30 días | 5,25 % | 8,5 / 4,6 / 5,6 / 4,7 / 4,6 % | 0,553 | 0,255 | 0,29 / 0,45 / 0,50 | 0,400 |
| 90 días | 5,32 % | 8,7 / 4,7 / 6,4 / 4,4 / 4,2 % | 0,536 | 0,258 | 0,28 / 0,40 / 0,47 | 0,379 |
| 180 días | 5,25 % | 8,7 / 4,9 / 6,9 / 5,0 / 2,5 % | 0,522 | 0,241 | 0,24 / 0,34 / 0,39 | 0,292 |
| híbrido de producción ≥ alto (ref.) | 4,6 % | 5,6 / 4,7 / 5,3 / 5,0 / 3,1 % | 0,103 | 0,127 | 0,15 / 0,19 / 0,19 | 0,226 |

**Lectura.**
- El umbral móvil **mantiene la FPR cerca del objetivo sin etiquetas** (5,25-5,32 % para un 5 %), en lugar de la deriva que mostró el umbral absoluto. El primer trimestre (2021T3) queda alto, 8,5-8,7 %, porque la ventana todavía tiene poca historia posterior al corte.
- Con la FPR controlada, el OR supera al híbrido en los siete escenarios, incluido S3, donde el umbral fijo perdía. La ventana de 30 días da el mejor recall en S2/S3.
- **Cautela:** sigue siendo DEV, con escenarios ya mirados. La validación de este esquema va al `/goal` (F5): OpTC ampliado o un split temporal de CLUE nuevo. HOLDOUT de CLUE no se puede repetir para este candidato.
- En producción, el umbral móvil se calcularía en la API (PDP) a partir de los scores recientes que ya están en Redis o Postgres. Es una "calibración en línea" y no cambia el contrato.

## 3. Decisión

- P-15: ECOD descartado como tercer modelo (redundante con ISO); queda anotado como reemplazo explicable de ISO a futuro.
- P-16: el OR ISO/Markov se calibra con **cuantil móvil de 30-90 días** y FPR objetivo, no con umbral absoluto. Falta validarlo en datos nuevos.

## 4. Protocolo de validación de FPR en usuarios nunca usados (fijado antes de medir, 2026-10-28)

- **Datos nuevos:** usuario-días posteriores a 2021-08-02 de los usuarios de CLUE que **no** son víctimas DEV ni HOLDOUT (`mundos.parquet`). Ninguna decisión de esta revisión los miró. Son días reales, sin etiquetas: la medida es FPR proxy.
- **Candidato fijo:** OR de `risk_iso` (v1, de `dias_v1.parquet`) y `llr_markov` (en línea, α = 1, mínimo 3 días, población ≤ corte), umbral por cuantil móvil de **90 días** sobre los días de esos mismos usuarios anteriores a *d*, FPR objetivo 5 % con 65 % para ISO. Mínimo 200 días en la ventana.
- **Criterio:** confirma si la FPR total está en [4 %, 6 %] y ningún trimestre supera el 8 % salvo el primero (ventana corta). Referencia: FPR del híbrido de producción ≥ alto en los mismos días.
- Script: `alternativas_tercer_modelo.py validar_fpr`.

**Resultado (2026-10-28): validación inviable con CLUE.** Los usuarios que no son víctimas DEV ni HOLDOUT tienen solo **215 usuario-días posteriores al corte, repartidos en 143 usuarios (mediana de 1 día, máximo 7)** [V, `dias_v1.parquet` contra `mundos.parquet`]. Ninguno llega al mínimo de 3 días de historia del Markov ni a la ventana de 200 días: la corrida dio 0 filas (`resultados_validar_fpr.json`). No se relajó el criterio después de ver esto. Conclusión: CLUE ya no tiene días reales "frescos" con volumen suficiente, así que **la validación del umbral móvil depende de OpTC ampliado** (`/goal` F4-F5).
