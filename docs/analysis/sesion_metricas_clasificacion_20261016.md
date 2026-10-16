# Métricas de clasificación de los modelos v1 (2026-10-16)

Rama `analysis/metricas-clasificacion`. Solo lectura sobre artefactos y parquets del benchmark; sin reentrenar, sin tocar `api/`, `agent/`, `frontend/`. Código: `scripts/analysis/metricas/calcular_metricas.py`; salidas: `scripts/analysis/metricas/salida/` (PDF, `.tex`, CSV).

## 1. Fuente de verdad y limitaciones

CLUE-LDS no trae etiquetas, y `dataset_metricas_pfi75.md` concluyó "no calculable". Esa conclusión quedó superada por el **benchmark de detección** (`scripts/benchmark/`, `docs/analysis/benchmark_deteccion_baseline_20261006.md`, `informe_final_modelos.md`): escenarios con etiqueta conocida inyectados sobre CLUE-LDS.

- **Unidad**: usuario-día. **Positivo** = día de un "mundo" con eventos inyectados (S1 sustitución de cuenta con swap de donante, S2 exfiltración k=2/5/10, S3 fuera de horario; cada uno sin país y con país inyectado `RU`). **Negativo** = días limpios de test de las mismas víctimas. Ninguna etiqueta sale de salidas de los modelos (no hay circularidad).
- **Conjunto usado**: DEV (`data/benchmark/ampliado/scores_v1.parquet`, 62 víctimas, 19 042 filas, sha256 `69ddc9bf…7215`). **HOLDOUT no se reabre**: se usó una vez el 08/10 (`manifest.json["holdout_usos"]`); sus cifras ya registradas están en `data/benchmark/ampliado/metricas_v1_holdout.md` y confirman lo de DEV (informe final).
- **Conjunto principal `P_sin`**: S2_k2/k5/k10 + S3 **sin país** (los "primarios" del gate de RF-21: 2 740 positivos, 6 127 negativos). Se elige sin país porque con país el detector solo lee un interruptor de ubicación (`n_distinct_countries`, `country_changed`), no comportamiento. Variantes: `P_con` (con país), `S1_sin` (sustitución de cuenta), `P_sin_fuera_train` (sin víctimas in-sample del LSTM v1).
- **Modelos**: IsolationForest (`risk_iso`), LSTM AE (`risk_lstm`; sin chunk cerrado vale 0), híbrido v1 "core" (promedio 0,5/0,5 + piso; sin blend personal ni decay) e híbrido + decay (`vida_media_dias=3`). Alerta = score ≥ 70 / ≥ 90; para el híbrido, nivel ≥ alto / = crítico (con regla de piso).
- **Corte principal ≥ 70** (nivel alto o más): es el umbral operativo (alerta y base del FPR del gate RF-21); ≥ 90 (crítico) es el que dispara `terminar_y_denegar` y se reporta como corte estricto.

### Limitaciones
1. Etiquetas **sintéticas** (inyecciones propias). No son ataques reales; miden detección de *esas* perturbaciones.
2. **Desbalance artificial**: positivos ≈ 31 % (2 740 / 8 867) en `P_sin` por construcción; la prevalencia real de eventos maliciosos es órdenes de magnitud menor. Con prevalencia real, la **precisión caería** (la FPR 23 % de IsoForest produciría muchísimos más falsos positivos que verdaderos) mientras recall y FPR no cambian. Precisión, F1 y exactitud **dependen de la prevalencia del benchmark**; recall, especificidad, FPR y ROC-AUC no.
3. **Exactitud engaña**: con 69 % de negativos, un clasificador que nunca alerta tiene 69 % (se ve en LSTM y híbrido ≥ 90). Se reporta también exactitud balanceada.
4. **Brecha de dominio**: modelos entrenados con logs de colaboración cloud (Viena); el agente traduce telemetría de host con otra semántica. Ninguna cifra se transfiere al agente sin más.
5. LSTM v1 es **in-sample** para parte de las víctimas (train del LSTM): sensibilidad `P_sin_fuera_train` muestra el mismo orden (AUC ISO 0,88, híbrido 0,84, LSTM 0,54).
6. Zona horaria UTC en v1 (CLUE es Viena), afecta `avg_hour`/`off_hours_ratio`.
7. Cobertura parcial (sin chunk LSTM cerrado) tiene pocos casos (107 pos, 155 neg): resultados poco estables.
8. IC bootstrap sobre víctimas (62), no sobre días; los días de una misma víctima están correlacionados.

## 2. Reproducir

```
# requiere data/benchmark/ampliado/{scores_v1,mundos}.parquet (ver scripts/benchmark/README.md)
SUPABASE_DB_URL= .venv/Scripts/python.exe scripts/analysis/metricas/calcular_metricas.py --n-boot 1000 --seed 42
```
~15 s. Semilla 42. Validación: el script reproduce **exactamente** (diferencia máxima 1e-16) ROC-AUC, PR-AUC, recall y FPR (≥70/≥90) de las 72 filas DEV × escenario × país × modelo de `metricas_v1_holdout.csv`.

Salidas: `matriz_confusion_{P_sin,P_con,S1_sin}_{70,90}.pdf`, `roc_*.pdf`, `pr_*.pdf` (PDF vectorial, fuentes embebidas, español; el punto marcado en cada curva es el corte ≥ 70); `tab_confusion_*_{70,90}.tex`, `tab_auc_ic_*.tex`, `tab_cobertura_*.tex`, `tab_escenarios_70.tex`; `metricas_resumen.csv` (todo, con IC y conteos), `metricas_por_escenario.csv`, `fuente.txt`. Tablas con `booktabs` (agregar `\usepackage{booktabs}`; no hay `.tex` del documento en el repo, el preámbulo no se tocó) y de 12 columnas: usar `\resizebox{\textwidth}{!}{\input{...}}`. Probado compilando con pdflatex.

## 3. Resultados (DEV, `P_sin`, corte ≥ 70)

| Modelo | TP | FP | FN | TN | Precisión | Recall | F1 | Espec. | FPR | Exact. | Exact. bal. |
|---|---|---|---|---|---|---|---|---|---|---|---|
| IsolationForest | 2404 | 1379 | 336 | 4748 | 0,64 | 0,88 | 0,74 | 0,77 | 0,23 | 0,81 | 0,83 |
| LSTM AE | 470 | 608 | 2270 | 5519 | 0,44 | 0,17 | 0,25 | 0,90 | 0,10 | 0,68 | 0,54 |
| Híbrido v1 | 993 | 471 | 1747 | 5656 | 0,68 | 0,36 | 0,47 | 0,92 | 0,08 | 0,75 | 0,64 |
| Híbrido + decay | 676 | 341 | 2064 | 5786 | 0,66 | 0,25 | 0,36 | 0,94 | 0,06 | 0,73 | 0,60 |

Corte ≥ 90: recall IsoForest 0,31 (FPR 0,04), híbrido 0,02 (FPR 0,00), LSTM 0,02. ROC-AUC [IC 95 %]: IsoForest 0,88 [0,84–0,92], LSTM 0,57 [0,52–0,61], híbrido 0,84 [0,79–0,88], híbrido+decay 0,77 [0,73–0,83]. PR-AUC: 0,70 / 0,37 / 0,62 / 0,54 (azar = 0,31).

Con país inyectado (`P_con`): ROC-AUC IsoForest 0,98, híbrido 0,94, recall ≥ 70 del híbrido 0,88 (precisión 0,84). Sustitución de cuenta (`S1_sin`): ROC-AUC 0,55–0,63 (≈ azar) en todos los modelos. Cobertura LSTM completa ≈ resultados globales; parcial (el híbrido es IsoForest puro) recall 0,79, FPR 0,20, n chico.

## 4. Interpretación honesta

- **Qué miden**: capacidad de separar días con exfiltración/actividad nocturna inyectada de días normales de la misma persona, sobre datos CLUE-LDS, con los modelos v1 y umbrales vigentes.
- **Qué NO miden**: detección de ataques reales; desempeño sobre telemetría del agente (brecha de dominio); efecto del blend personal ni del régimen online parcial (benchmark en día cerrado).
- IsolationForest es el componente con señal real sin país (AUC 0,88); el **LSTM aporta poco** (AUC 0,57, error confundido con volumen) y **diluye** al híbrido: el híbrido tiene mejor especificidad (FPR 8 % vs 23 %) y precisión pero pierde recall (0,36 vs 0,88) y AUC (0,84 vs 0,88). El crítico (≥ 90) casi no detecta nada sin país: con precisión alta pero recall ≈ 0,02, es un corte de "evidencia fuerte", no de cobertura. El decay baja recall a cambio de FPR menor.
- El grueso de la detección "con país" viene de un interruptor de ubicación, no de comportamiento.
- Sustitución de cuenta (S1) no se detecta mejor que el azar.

## 5. Párrafo sugerido para el documento

> Dado que CLUE-LDS carece de etiquetas, la evaluación se realizó sobre un benchmark con anomalías inyectadas (exfiltración, actividad fuera de horario y sustitución de cuenta), con unidad usuario-día y 62 víctimas de desarrollo; el conjunto de reserva se utilizó una única vez. Con el corte de nivel *alto* (score ≥ 70), sobre los escenarios de exfiltración y fuera de horario sin señal de ubicación (2 740 positivos, 6 127 negativos), IsolationForest alcanza ROC-AUC 0,88 (IC 95 % 0,84–0,92), recall 0,88 y FPR 0,23; el score híbrido alcanza ROC-AUC 0,84 (0,79–0,88), recall 0,36, precisión 0,68 y FPR 0,08, mientras el autoencoder LSTM aislado queda cerca del azar (ROC-AUC 0,57). Con el corte *crítico* (≥ 90) el sistema prácticamente no genera falsos positivos (FPR ≤ 0,04) pero su recall es bajo (≤ 0,31). Estas cifras describen detección de perturbaciones sintéticas sobre logs de colaboración en la nube con prevalencia de positivos del 31 % fijada por diseño; precisión, F1 y exactitud dependen de esa prevalencia, y los resultados no son extrapolables directamente al dominio de telemetría de host del agente.
