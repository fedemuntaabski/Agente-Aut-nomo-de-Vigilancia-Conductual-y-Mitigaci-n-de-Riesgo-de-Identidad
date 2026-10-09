# Candidatos de score sin reentrenar, evaluados con el benchmark (2026-10-07)

**Rama:** `experiment/candidatos-score`, creada desde `feature/benchmark-deteccion` después de commitear la sesión del benchmark (`fab0d75`, sin trailers). Esta sesión no tiene commits.
**Punto de partida:** `docs/analysis/benchmark_deteccion_baseline_20261006.md`.
**Alcance:** no se tocaron `api/`, `agent/`, notebooks ni artefactos vigentes. Todo corrió offline con `SUPABASE_DB_URL=` vacío y FakeRedis. Las referencias nuevas están en `data/benchmark/candidatos/`, que está gitignorado.
**Cómputo:** dos corridas de `puntuar.py` de ~2,2 min cada una, `candidatos.py` en 3,4 min (300 remuestreos para seleccionar y 1.000 para la comparación final), un chequeo post-hoc de ~1 min y el control de la demo en ~1 min. Total ≈ 10 min, dentro del tope de 30 min.

## Resumen

- **El ganador formal del protocolo es `A2B0C1D1`**: máximo diario del LSTM, promedio 0,5, decay vigente y país neutralizado más la regla de país nuevo. **No lo recomiendo.** En VAL no supera al vigente con umbrales calibrados en el propio criterio primario (recall ≥alto 0,161 contra 0,178). TEST tampoco lo confirma: AUC de los escenarios primarios 0,78 contra 0,85, y AUC de S1 0,53/0,58 contra 0,62/0,66, una caída mayor que la tolerancia de 0,03. Además cumple solo 1 de los 3 criterios de la demo.
- **Por qué falló la selección por pasos.** El Paso 1 elige A2 por la AUC del LSTM solo (VAL 0,62 contra 0,48 de A0), y en TEST esa ventaja desaparece (0,58 contra 0,59). En el híbrido, A2 trae un costo que el Paso 1 no mide: su piso `anom_lstm` (risk > 95 sobre el máximo diario) se activa en el 2,9% de los días limpios de train, contra 0,27% con A0. Sumado al piso ISO (2,0%), el piso solo ya consume ~4,6% del 5% de FPR de alto. El umbral de alto termina pegado al de crítico (82,0) y "alto por score" prácticamente desaparece. Los Pasos 2-4 heredan esa decisión y ninguno vuelve a comparar contra A0.
- **Recomendación: mantener el cálculo vigente (`A0B0C1D0`) y recalibrar solo los umbrales por cuantiles: medio 50,1, alto 71,9, crítico 81,8.** Con esto la FPR de alto en la población de test es 4,4% (objetivo 5%) y la de crítico 1,3% (objetivo 1%). El recall en alto queda parecido (VAL 0,18 contra 0,21, TEST 0,18 contra 0,19), el recall en crítico sube (0 → 0,02-0,13 según el escenario), medio deja de marcar el 60% de los días limpios y pasa a marcar el 32%, y el margen de la escena normal frente a alto pasa de 1,5 a 3,4 puntos. Los umbrales son runtime-editables (`PUT /config/umbrales`), así que **no hace falta tocar código**. Cumple 2 de los 3 criterios de la demo; el que falla (la caída al cerrar el primer chunk) es la discontinuidad arquitectónica ya documentada, que ningún candidato con A0 corrige.
- **Señales post-hoc, fuera del protocolo, para confirmar con víctimas nuevas:** sin decay (`C0`), la AUC primaria sube en VAL y en TEST (0,75/0,92 contra 0,68/0,85), pero el recall en alto queda mixto (VAL +0,03, TEST −0,02). Con `D1`, el recall en alto sin país sube (+0,03 a +0,09), a costa de una FPR de alto en test de 6,5-7,9% (la calibración no se sostiene) y de perder casi la mitad del recall con país (0,76 → 0,40), porque la regla solo se dispara el primer día en que aparece el país.

---

## 1. Selección por pasos

**Protocolo:**
- Se selecciona sobre las 13 víctimas de VAL y se confirma sobre las 14 de TEST.
- Umbrales por candidato, calibrados sobre los 49.016 usuario-días pre-corte (`date < 2021-08-03`) de toda la población (909 uids). Objetivo: que la tasa de **nivel**, con piso incluido, sea 20% medio, 5% alto y 1% crítico. Se calibra primero crítico, después alto y por último medio; si el piso solo ya supera el objetivo, ese umbral se pega al del nivel siguiente (pasa con A2).
- Criterio primario: recall medio en ≥alto sobre S2_k2, S2_k5, S2_k10 y S3, versión sin_pais. Desempate (diferencia menor a 0,01): PR-AUC medio. Restricción: AUC de S1_similar y S1_disimil sin_pais ≥ la del vigente − 0,03. Paso 1: AUC media del LSTM solo en los mismos 4 escenarios sin país.
- IC 95% por bootstrap sobre víctimas: 300 remuestreos en los pasos y 1.000 en la comparación final. Las tablas completas por escenario con IC están en el **Anexo A**.

**Detalles de implementación** (`scripts/benchmark/candidatos.py`):
- **A1/A2:** el percentil se toma contra la referencia del mismo estadístico. Para construirla se usan los usuario-días de los 163 usuarios del split `train` del LSTM que cerraron al menos un chunk ese día (`data/benchmark/candidatos/lstm_a{1_media,2_max}_dia_train_reference_{vigente,neutral}.pkl`). Un día sin chunk no aporta LSTM: el score es ISO, y en la AUC del LSTM solo ese día vale 0, igual que en el baseline. `anom_lstm` = risk > 95 en todos los candidatos, igual que en producción.
- **B3:** score = ISO; el LSTM solo actúa como piso (`anom_lstm`). El piso por `anom_iso` se mantiene en todos.
- **C2:** `s_t = max(crudo_t, s_{t-1}·0,5^(Δd/3))`. En los mundos, el ancla es el último día previo a T del original, igual que en C1.
- **D1:** salidas de `puntuar.py --neutralizar-pais`, con `n_distinct_countries = 1` para ISO y `country_changed = 0` (escalado con el scaler vigente) para el LSTM. Se suma la regla: si en el día aparece un país conocido (≠ 'unknown') que no estaba en los días previos del usuario, y el usuario tiene historia previa, piso alto; si además hay `anom_iso` neutralizado, piso crítico.
- **Paridad:** `A0B0C1D0` y `A0B0C0D0` con umbrales 40/70/90 reproducen exactamente `hibrido_decay`/`nivel_decay` y `hibrido`/`nivel` de `puntuar.py` (hay un assert).

### Paso 1: agregación del LSTM (AUC del LSTM solo, sin país)

| candidato | AUC media primarios VAL | TEST | AUC S1 sim / dis VAL |
|---|---|---|---|
| A0 media acumulada (vigente) | 0,481 | **0,590** | 0,47 / 0,49 |
| A1 media de los chunks del día | 0,594 | 0,584 | 0,48 / 0,40 |
| **A2 máximo de los chunks del día** | **0,621** | 0,581 | 0,48 / 0,41 |

**Elegido: A2.** A1 y A2 sí reaccionan al volumen: en S2_k10, la AUC pasa de 0,49 con A0 a 0,76 con A2 en VAL y de 0,58 a 0,71 en TEST. Pierden en S1_disimil (0,49 → 0,41 en VAL, 0,63 → 0,38 en TEST) y en S3. En TEST el orden se invierte: la ventaja de A2 en los primarios es exclusiva de VAL.

### Paso 2: combinación (con A2, C1, D0)

| candidato | recall ≥alto prim. VAL | TEST | PR-AUC prim. VAL | AUC S1 sim/dis VAL | umbrales m/a/c | FPR ≥alto train / test |
|---|---|---|---|---|---|---|
| **A2B0 (w=0,5)** | 0,110 | 0,114 | **0,264** | 0,47 / 0,64 | 63,9 / 87,4 / 87,4 | 0,052 / 0,041 |
| A2B1 (w=0,8) | 0,117 | 0,111 | 0,261 | 0,45 / 0,58 | 71,2 / 88,4 / 88,4 | 0,052 / 0,040 |
| A2B2 (max) | 0,107 | 0,102 | 0,228 | 0,44 / 0,58 | 79,4 / 96,8 / 96,8 | 0,050 / 0,039 |
| A2B3 (solo ISO + piso LSTM) | 0,105 | 0,102 | 0,247 | 0,44 / 0,55 | 75,8 / 96,3 / 96,3 | 0,053 / 0,039 |

Restricción S1, vigente VAL 0,46 / 0,55: todos la cumplen. B0, B1, B2 y B3 quedan empatados en el primario (rango 0,105-0,117, dentro de 0,01 del mejor), así que decide el PR-AUC. **Elegido: B0.** En TEST, B1 y B3 tienen mejor AUC (0,83-0,84 contra 0,78).

### Paso 3: decay (con A2B0, D0)

| candidato | recall ≥alto prim. VAL | TEST | PR-AUC prim. VAL | AUC S1 sim/dis VAL | umbrales m/a/c | FPR ≥alto train / test |
|---|---|---|---|---|---|---|
| A2B0C0 (sin decay) | 0,105 | 0,103 | 0,260 | 0,46 / 0,60 | 69,5 / 96,4 / 96,6 | 0,050 / 0,039 |
| **A2B0C1 (vigente)** | 0,110 | 0,114 | **0,264** | 0,47 / 0,64 | 63,9 / 87,4 / 87,4 | 0,052 / 0,041 |
| A2B0C2 (asimétrico) | 0,105 | 0,103 | 0,259 | 0,47 / 0,62 | 70,6 / 96,4 / 96,6 | 0,050 / 0,039 |

Empate en el primario; decide el PR-AUC. **Elegido: C1.** En TEST, C0 y C2 tienen mejor AUC primaria (0,85 contra 0,78).

### Paso 4: país (con A2B0C1)

| candidato | recall ≥alto prim. sin país VAL | TEST | recall ≥alto prim. con país VAL | TEST | AUC S1 sim/dis VAL | umbrales m/a/c | FPR ≥alto train / test |
|---|---|---|---|---|---|---|---|
| A2B0C1D0 | 0,110 | 0,114 | **0,780** | **0,783** | 0,47 / 0,64 | 63,9 / 87,4 / 87,4 | 0,052 / 0,041 |
| **A2B0C1D1** | **0,161** | **0,161** | 0,316 | 0,342 | 0,47 / 0,64 | 63,6 / 82,0 / 82,0 | 0,052 / 0,047 |

**Elegido: D1**, porque el criterio se mide sin país. Con país, D1 **pierde** más de la mitad del recall (0,78 → 0,32 en VAL y TEST): con D0, el piso `anom_iso` por `n_distinct_countries = 2` marca todos los días de S2 con país, y la regla de D1 solo el primero. El recall sin país sube porque, al neutralizar la ubicación, el piso de `anom_iso` en train baja de 2,0% a 1,6%, y eso libera presupuesto de FPR para el umbral de score (87,4 → 82,0). **FPR de la regla de país nuevo sola**, sobre usuario-días limpios de toda la población: alto 0,16% en train y 0,00% en test; crítico 0,02% en train y 0,00% en test. CLUE casi no tiene países conocidos.

**Ganador formal del protocolo: `A2B0C1D1`.**

### Chequeo post-hoc (fuera del protocolo, para diagnosticar el resultado)

No se usó para seleccionar. Sirve para ver qué habría pasado sin quedar atado a A2 desde el Paso 1. Son estimaciones puntuales: los IC del vigente y del ganador están en la sección 2 y en el Anexo A.

| candidato | sub | AUC prim. | PR-AUC prim. | AUC S1 sim/dis | recall ≥alto prim. sin país | con país | umbrales a/c | FPR ≥alto test |
|---|---|---|---|---|---|---|---|---|
| A0B0C1D0 (vigente, calibrado) | VAL | 0,678 | 0,158 | 0,46 / 0,55 | **0,178** | 0,756 | 71,9 / 81,8 | 0,044 |
| | TEST | 0,845 | 0,388 | 0,62 / 0,66 | **0,180** | 0,761 | | |
| A0B0C1D1 | VAL | 0,693 | 0,175 | 0,47 / 0,57 | 0,269 | 0,428 | 65,4 / 75,0 | 0,079 |
| | TEST | 0,850 | 0,376 | 0,65 / 0,68 | 0,214 | 0,392 | | |
| A0B0C0D0 | VAL | 0,749 | 0,225 | 0,45 / 0,53 | 0,212 | 0,791 | 75,2 / 85,9 | 0,043 |
| | TEST | **0,918** | **0,486** | 0,64 / 0,69 | 0,158 | 0,765 | | |
| A0B0C0D1 | VAL | 0,758 | 0,234 | 0,46 / 0,55 | 0,282 | 0,421 | 69,4 / 79,3 | 0,065 |
| | TEST | 0,914 | 0,467 | 0,66 / 0,70 | 0,235 | 0,402 | | |
| A2B0C1D1 (ganador) | VAL | 0,789 | 0,263 | 0,47 / 0,64 | 0,161 | 0,316 | 82,0 / 82,0 | 0,047 |
| | TEST | 0,778 | 0,250 | 0,53 / 0,58 | 0,161 | 0,342 | | |

Lectura:
1. El ganador queda por debajo del vigente calibrado en el primario, tanto en VAL como en TEST.
2. Quitar el decay es la única mejora de ranking que se sostiene en VAL y en TEST, como ya había adelantado el baseline. No se traduce en más recall en alto en TEST.
3. D1 mejora el recall sin país, pero en parte porque la FPR de test se le escapa (calibrado a 5% en train, da 6,5-7,9% en test). Además pierde la mitad de la detección con país: con A0 y D0, el piso `anom_iso` por `n_distinct_countries = 2` marca **todos** los días con país inyectado, mientras que la regla de D1 solo marca el **primero**, porque desde ese día el país ya está "visto".

---

## 2. Comparación final: vigente contra ganador (1.000 remuestreos)

Se comparan tres variantes: el vigente con los umbrales de producción (40/70/90), el vigente con umbrales calibrados y el ganador con umbrales calibrados.

**Resumen por subconjunto (sin país, escenarios primarios):**

| | AUC prim. VAL / TEST | PR-AUC prim. VAL / TEST | recall ≥alto VAL / TEST | AUC S1 sim / dis TEST |
|---|---|---|---|---|
| vigente 40/70/90 | 0,68 / 0,85 | 0,16 / 0,39 | 0,21 / 0,19 | 0,62 / 0,66 |
| vigente calibrado | 0,68 / 0,85 | 0,16 / 0,39 | 0,18 / 0,18 | 0,62 / 0,66 |
| ganador A2B0C1D1 | 0,79 / 0,78 | 0,26 / 0,25 | 0,16 / 0,16 | 0,53 / 0,58 |

**Recall en ≥alto y en crítico por escenario, TEST** (IC 95%; la tabla completa con VAL, AUC y PR-AUC está en el Anexo A):

| escenario | país | vigente 40/70/90 ≥alto | vigente calibrado ≥alto | ganador ≥alto | vigente 40/70/90 crítico | vigente calibrado crítico | ganador crítico |
|---|---|---|---|---|---|---|---|
| S1_similar | sin | 0,01 (0,00–0,04) | 0,01 (0,00–0,04) | 0,04 (0,02–0,07) | 0,00 | 0,01 (0,00–0,04) | 0,01 (0,00–0,03) |
| S1_disimil | sin | 0,10 (0,00–0,21) | 0,08 (0,00–0,18) | 0,03 (0,01–0,05) | 0,00 | 0,00 | 0,01 (0,00–0,03) |
| S2_k2 | sin | 0,15 (0,06–0,29) | 0,14 (0,05–0,27) | 0,15 (0,07–0,26) | 0,00 | 0,02 (0,00–0,06) | 0,09 (0,02–0,19) |
| S2_k5 | sin | 0,19 (0,06–0,36) | 0,18 (0,06–0,33) | 0,19 (0,09–0,34) | 0,01 (0,00–0,02) | 0,02 (0,00–0,07) | 0,08 (0,03–0,17) |
| S2_k10 | sin | 0,22 (0,08–0,41) | 0,22 (0,07–0,44) | 0,19 (0,06–0,34) | 0,00 | 0,00 | 0,04 (0,01–0,09) |
| S3 | sin | 0,18 (0,08–0,36) | 0,18 (0,07–0,35) | 0,12 (0,05–0,24) | 0,01 (0,00–0,02) | 0,04 (0,01–0,09) | 0,10 (0,03–0,22) |
| S2_k2 | con | 0,88 (0,82–0,94) | 0,88 (0,82–0,95) | 0,33 (0,25–0,43) | 0,07 (0,00–0,17) | 0,13 (0,04–0,26) | 0,05 (0,02–0,12) |
| S2_k5 | con | 1,00 (1,00–1,00) | 0,99 (0,98–1,00) | 0,36 (0,26–0,49) | 0,07 (0,00–0,17) | 0,12 (0,04–0,25) | 0,10 (0,03–0,20) |
| S2_k10 | con | 0,99 (0,97–1,00) | 0,99 (0,97–1,00) | 0,36 (0,23–0,52) | 0,05 (0,00–0,16) | 0,12 (0,03–0,25) | 0,10 (0,01–0,21) |
| S3 | con | 0,18 (0,07–0,34) | 0,18 (0,07–0,34) | 0,33 (0,25–0,45) | 0,01 (0,00–0,02) | 0,04 (0,01–0,09) | 0,10 (0,03–0,22) |
| S1_similar | con | 0,01 (0,00–0,03) | 0,01 (0,00–0,03) | 0,21 (0,17–0,26) | 0,00 | 0,01 (0,00–0,03) | 0,01 (0,00–0,04) |
| S1_disimil | con | 0,12 (0,00–0,23) | 0,09 (0,00–0,18) | 0,23 (0,18–0,28) | 0,00 | 0,00 | 0,01 (0,00–0,03) |

Con el ganador, el crítico sube sin país porque el umbral de alto quedó pegado al de crítico: todo lo que pasa el umbral de score cae directo en crítico. Con país (S1/S3), el ganador gana gracias a la regla del primer día, que el vigente no ve porque `n_distinct_countries = 1`. En S2 con país pierde mucho, por lo explicado en el post-hoc.

**Carga de alertas sobre usuario-días limpios** (población completa; train = 49.016 usuario-días pre-corte, test = 12.268 post-corte; estimaciones puntuales):

| | medio o más train / test | alto o más train / test | crítico train / test |
|---|---|---|---|
| vigente 40/70/90 | 0,474 / 0,596 | 0,056 / 0,051 | 0,005 / 0,001 |
| vigente calibrado | 0,200 / **0,318** | 0,050 / 0,044 | 0,010 / 0,013 |
| ganador | 0,200 / 0,201 | 0,052 / 0,047 | 0,010 / 0,009 |

En el vigente calibrado, alto y crítico se sostienen en test. Medio no (32% contra el objetivo de 20%): la distribución del score se corre hacia arriba en el período de test. Hoy, con 40/70/90, medio marca el 60% de los días limpios.

**Curva recall vs FPR de alto** (se mueve solo el umbral de alto; recall agrupado sobre los 4 escenarios primarios). Sirve para elegir otro punto sin volver a correr. Los CSV están en `data/benchmark/candidatos/curva_recall_fpr_{vigente,ganador}.csv`.

*Vigente (A0B0C1D0), el recomendado:*

| FPR objetivo | umbral alto | FPR alto train | FPR alto test | recall VAL sin país | VAL con país | TEST sin país | TEST con país |
|---|---|---|---|---|---|---|---|
| 0,02 | 81,8 (= crítico) | 0,032 | 0,021 | 0,110 | 0,724 | 0,088 | 0,720 |
| 0,03 | 81,8 (= crítico) | 0,032 | 0,021 | 0,110 | 0,724 | 0,088 | 0,720 |
| 0,04 | 76,1 | 0,040 | 0,034 | 0,133 | 0,737 | 0,127 | 0,739 |
| **0,05** | **71,9** | 0,050 | 0,044 | 0,178 | 0,756 | 0,180 | 0,761 |
| 0,07 | 66,2 | 0,070 | 0,079 | 0,285 | 0,791 | 0,206 | 0,776 |
| 0,10 | 60,2 | 0,100 | 0,140 | 0,370 | 0,825 | 0,305 | 0,823 |
| 0,12 | 57,0 | 0,120 | 0,178 | 0,427 | 0,848 | 0,414 | 0,842 |
| 0,15 | 53,7 | 0,150 | 0,240 | 0,493 | 0,898 | 0,529 | 0,886 |

Por debajo de ~3,2% no se puede bajar: el piso (2,3%) más crítico (1%) ya marca eso. A partir del 7% la FPR de test se separa de la de train (7 → 7,9%, 10 → 14%, 15 → 24%).

*Ganador (A2B0C1D1):*

| FPR objetivo | umbral alto | FPR alto train | FPR alto test | recall VAL sin país | VAL con país | TEST sin país | TEST con país |
|---|---|---|---|---|---|---|---|
| 0,02-0,05 | 82,0 (= crítico) | 0,052 | 0,047 | 0,161 | 0,316 | 0,161 | 0,342 |
| 0,07 | 76,3 | 0,070 | 0,084 | 0,221 | 0,365 | 0,258 | 0,435 |
| 0,10 | 71,5 | 0,100 | 0,125 | 0,262 | 0,409 | 0,330 | 0,486 |
| 0,12 | 69,5 | 0,120 | 0,144 | 0,281 | 0,437 | 0,355 | 0,532 |
| 0,15 | 67,0 | 0,150 | 0,166 | 0,329 | 0,487 | 0,411 | 0,597 |

El ganador no puede bajar del 5,2%: su piso solo ya marca eso.

---

## 3. Control de la demo

`python scripts/benchmark/control_demo.py --candidato` (salida completa en `data/benchmark/candidatos/control_demo_candidato.txt`). Corre `process_event` real con FakeRedis y captura por evento: `feature_dict` y risk ISO, error y filas de cada chunk cerrado, risk personal iso/lstm y `w_personal`. Con eso recalcula el candidato en el mismo punto donde hoy se hace `combine_weighted_average`, **sin tocar el blend personal**. Verificación: el recálculo del vigente con 40/70/90 reproduce `risk_score_hibrido` y `nivel_sugerido` de producción en los 206 eventos de las 3 escenas (hay un assert). La demo ocurre en un solo día UTC, así que el decay (C) no actúa. Para D1, la regla de país se aplica evento a evento: un país conocido no visto en eventos previos, con al menos un evento previo, activa la regla y la deja activa el resto del día.

Columnas: `vig.` es el score y nivel de producción hoy (40/70/90), `cal.` el vigente con umbrales calibrados (50,1/71,9/81,8) y `gan.` el ganador (63,6/82,0/82,0). Se muestra el último evento de cada ciclo.

**caso_bajo_riesgo** (8 ciclos, AR). El score es el mismo en las 3 variantes (sin chunks, `n_distinct_countries = 1`).

| ciclo | n | risk_iso | p_iso | w_pers | score | nivel vig. | nivel cal. | nivel gan. |
|---|---|---|---|---|---|---|---|---|
| 0 | 2 | 9,0 | — | 0,07 | 9,0 | bajo | bajo | bajo |
| 1 | 6 | 41,9 | 95,8 | 0,21 | 53,2 | medio | medio | bajo |
| 2 | 10 | 41,4 | 85,9 | 0,35 | 57,0 | medio | medio | bajo |
| 3 | 14 | 37,6 | 82,9 | 0,49 | 59,8 | medio | medio | bajo |
| 4 | 18 | 35,9 | 81,5 | 0,63 | 64,6 | medio | medio | medio |
| 5-8 | 22-34 | 36,0-39,7 | 79,5-80,7 | 0,70 | 67,0-67,5 | medio | medio | medio |

Máximo del score: 68,5. **Queda debajo de alto con las 3 variantes.** El margen hasta alto es 1,5 puntos con 40/70/90, 3,4 con el vigente calibrado y 13,5 con el ganador. Con los umbrales calibrados, el blend personal **no** empuja la escena a alto. Igual es lo que la sostiene en medio: con `w = 0,7`, 67,5 = 0,3·39,7 + 0,7·79,5. Sin blend, el score sería ~40 (bajo/medio).

**demo_exfil variante B** (14 ciclos, siempre AR)

| ciclo | n | risk_iso | chunks | risk_lstm vig. / gan. | score vig. | nivel vig. | nivel cal. | score gan. | nivel gan. |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 2 | 18,6 | 0 | — | 18,6 | bajo | bajo | 18,6 | bajo |
| 1 | 8 | 77,1 | 0 | — | 80,2 | alto | alto | 80,2 | medio |
| 2-7 | 14-44 | 75,0-76,8 | 0 | — | 76,4-77,2 | alto | alto | 76,4-77,2 | medio |
| 8 | 50 | 75,3 | 1 | 8,0 / 16,0 | 48,8 | medio | **bajo** | 50,0 | bajo |
| 9-14 | 56-86 | 75,4-75,8 | 1 | 8,0 / 16,0 | 48,9-59,3 | medio | bajo/medio | 50,1-60,6 | bajo |

Conteo en los 86 eventos: vig. 45 alto · cal. 42 alto + 3 crítico (los primeros eventos del ciclo 1, con score ≥81,8) · gan. 2 crítico, ningún alto.

**demo_exfil variante A** (VPN RU desde el ciclo 7)

| ciclo | n | país | risk_iso vig. / gan. (neutral) | anom_iso vig. / gan. | score vig. | nivel vig. | nivel cal. | score gan. | nivel gan. | regla país |
|---|---|---|---|---|---|---|---|---|---|---|
| 1-6 | 8-38 | AR | 75,0-77,1 | F / F | 76,4-80,2 | alto | alto | 76,4-80,2 | medio | — |
| 7 | 44 | RU | 98,4 / 75,2 | **T** / F | 90,5 | **crítico** | **crítico** | 83,5 | **crítico** (por score) | sí |
| 8 | 50 | RU | 98,5 / 75,3 | T / F | 69,2 | alto (piso) | alto | 55,2 | alto (regla) | sí |
| 9-14 | 56-86 | RU | 98,5 / 75,4-75,8 | T / F | 70,4-82,4 | alto | alto/crítico | 56,5-68,4 | alto (regla) | sí |

Conteo: vig. 72 alto y 8 crítico · cal. 42 alto y 38 crítico · gan. 40 alto y 10 crítico.

**Criterios:**

| criterio | vigente 40/70/90 (hoy) | vigente calibrado | ganador A2B0C1D1 |
|---|---|---|---|
| 1. escena normal debajo de alto | ✔ (máx. 68,5, margen 1,5) | ✔ (margen 3,4) | ✔ (margen 13,5) |
| 2. exfil B llega a alto y no baja al cerrar el chunk 1 | ✘: alto en ciclos 1-7, medio desde el chunk 1 | ✘: alto en ciclos 1-7, **bajo** desde el chunk 1 | ✘: **nunca** alto (medio con score 76-80 < 82), bajo desde el chunk 1 |
| 3. con VPN llega a crítico | ✔ (ciclo 7, `n_distinct_countries = 2` → score 90,5) | ✔ | ✔ solo por score en el ciclo 7 (83,5 ≥ 82,0). La regla de país da alto, no crítico, porque el `anom_iso` neutralizado es F |

Notas:
- El criterio 2 no lo cumple ningún candidato con A0. Es la discontinuidad 100% ISO → 50/50 al cerrar el primer chunk: con un solo chunk de error bajo (risk LSTM 8 con A0, 16 con A2), el promedio arrastra el score. Con el vigente calibrado la caída es mayor (alto → bajo) porque medio sube de 40 a 50,1. B1 (w_iso = 0,8) la atenuaría (piso de 0,8·77 ≈ 61,6 antes de sumar el LSTM), pero no ganó el Paso 2 y no se evaluó en la demo.
- En el ganador, el p_iso del ciclo 7 (87,1) sale del blend personal, que sigue viendo el país sin neutralizar (Welford sobre `n_distinct_countries`). Parte del crítico del ganador viene del baseline personal, no de la regla.

---

## 4. Qué habría que cambiar en producción (sin implementar)

### 4.a Recomendado: vigente con umbrales recalibrados

- **Sin código.** `config_store.get_umbrales()` lee `scoring:config:umbrales` de Redis y cae a `config_score_hibrido.json` si no hay valor. Alcanza con `PUT /config/umbrales` con `{"bajo": [0, 50.1], "medio": [50.1, 71.9], "alto": [71.9, 81.8], "critico": [81.8, 100.01]}` (el mismo conjunto de niveles, así que no hace falta mandar `acciones` ni `notif_niveles`). Queda en `historial_politicas`.
- Para que sea el default de fábrica, la celda `a4ba4b06` de `Fase6_score_hibrido.ipynb` (único productor de `config_score_hibrido.json`) tendría que calcular los cuantiles sobre los usuario-días pre-corte. La lógica está en `candidatos.calibrar()`. Ese JSON ya está en `ARCHIVOS_RESPALDO`.
- **`run_regression_test.py`**: no le afecta, porque compara `risk_score_hibrido` (el score), no el nivel.
- La evidencia que pide CLAUDE.md para cambiar umbrales es este documento: calibración por cuantiles, FPR medida en un período fuera de muestra y recall con IC. Los umbrales 40/70/90 hoy no tienen respaldo empírico.
- Cada reentrenamiento corre la distribución del score, así que habría que recalibrar en cada uno.

### 4.b Ganador formal A2B0C1D1 (no recomendado)

1. **A2, máximo diario del LSTM.** `lstm_service.LstmState` necesita campos por día: fecha y máximo del error de los chunks cerrados ese día. Se resetean al cambiar de día, en el mismo punto de `hybrid_service._mutate` donde se cierra `iso_day`. Son campos nuevos del estado en Redis (`redis_state.py`), y `_deserialize` tiene que tolerar blobs viejos. `compute_lstm_user_risk` tiene que devolver None si hoy no cerró ningún chunk y, si cerró, el percentil contra la referencia nueva. `coverage.determine_coverage`, `w_iso_efectivo` y `construir_motivo` cambian de semántica: "completa" pasaría a ser "cerró un chunk hoy". La regla del piso LSTM (`LSTM_USER_PERCENTIL_PISO = 95`) se activaría ~10 veces más.
2. **Referencia nueva** `models/score_hibrido/lstm_day_max_error_train_reference.pkl`, generada en `scripts/export_train_references.py` (último paso del pipeline, después de Fase6). Necesita el error por chunk **con su timestamp**, que hoy `lstm_risk_full.parquet` no guarda (solo `seq_idx`): habría que agregar el fin de chunk en Fase5/Fase6. Además hay que sumarla a `ARCHIVOS_RESPALDO` (`reentrenamiento_scheduler.py`) para que un rechazo la restaure junto con el modelo, a `artifacts.ARTIFACT_PATHS`/`Artifacts`, y a `metricas_service.comparar_y_promover` si debe participar del hot-swap.
3. **D1, país neutralizado más regla.** En `hybrid_service._mutate`: `feature_dict["n_distinct_countries"] = 1` antes de `score_isoforest` (¿también para `explicar_features` y para el Welford personal? En la demo, el blend personal sin neutralizar aportó el crítico del ciclo 7) y `country_changed = 0` en el vector que entra a `update_lstm_buffer`. El contrato del evento no cambia, pero sí el feature set efectivo en la inferencia frente al de entrenamiento. Según CLAUDE.md, eso pide reentrenar sin esas features en vez de fijarlas. La regla necesita estado nuevo, `paises_vistos` (set por uid en `UserScoringState`), y un piso de crítico condicionado, ya sea extendiendo `_score_common.assign_nivel_con_piso` (compartido con Fase6 y con la regresión) o con una regla aparte en `_mutate`. `regla_piso_aplicada`/`motivo` tendrían que explicarla para no perder XAI.
4. **Umbrales** 63,6 / 82,0 / 82,0: el umbral de alto queda **igual** al de crítico, y `set_umbrales` valida rangos contiguos no vacíos. Habría que aceptar un rango alto vacío o sacar el nivel, y eso choca con `acciones`/`notif_niveles`.
5. **`run_regression_test.py`**: se rompe. El offline (`score_hibrido_final.csv`, `ejemplos_decaimiento.csv`) se calcula con A0/D0 en Fase6, así que habría discrepancias en todos los usuarios con chunks hasta replicar A2/D1 en Fase6 y regenerar esos archivos. Esos archivos ya están en `ARCHIVOS_RESPALDO`.

---

## 5. Riesgos y limitaciones

- **Sobreajuste y varianza: es el resultado central.** Con 13 víctimas en VAL, la selección por pasos se va detrás de diferencias que TEST no confirma. A2 gana el Paso 1 por +0,14 de AUC en VAL y pierde por −0,01 en TEST. El ganador final queda por debajo del vigente en TEST en AUC primaria (−0,07) y en S1 (−0,09/−0,07, más que la tolerancia de 0,03). Los IC de casi todas las comparaciones de recall se solapan. Que la selección sea **secuencial** agrava el problema: el Paso 1 decide con una métrica (AUC del componente solo) que no anticipa el costo de piso en el híbrido, y ningún paso posterior vuelve a mirar A0.
- **Calibración por cuantiles:** depende de la distribución pre-corte. Las tasas de medio no se sostienen en test (32% contra 20%) y las de alto empiezan a separarse por encima del 7%. En train, el LSTM es in-sample para sus 163 usuarios de train. Con A1/A2, su referencia es la de esos mismos usuarios, así que la tasa de `anom_lstm` en train queda en ~5% de los días con chunk por construcción.
- **Blend personal no medido en el benchmark:** el benchmark es a día cerrado y sin Fase 2a. En la demo, el blend personal sostiene la escena normal en medio (~67, cuando sin él sería ~40) y aporta al crítico del ganador en la escena VPN. Con umbrales calibrados no empuja la escena normal a alto, pero el margen con el vigente calibrado es de 3,4 puntos. Cualquier cambio de umbrales debería revisarse junto con el sesgo del RMS de dos colas en usuarios inmaduros (CLAUDE.md).
- **Regla de país:** en CLUE casi no hay países conocidos (FPR 0,16% en train, 0% en test), así que su FPR medida acá no dice nada sobre el agente, que **siempre** manda un país (AR por defecto). Además, tal como está definida, solo se dispara el primer día en que aparece el país. Para un atacante que se queda varios días, la detección con país cae a la mitad respecto de hoy.
- **Dominio del agente:** todo lo medido sigue en el vocabulario de CLUE. Las escenas de la demo son una sola secuencia por escena, sin etiquetas, y no cruzan de día, así que el decay y A1/A2 "por día" no se ejercitan en el agente. El salto al cerrar el primer chunk lo sufre igual cualquier candidato con LSTM.
- **D1 sin reentrenar:** fijar `n_distinct_countries`/`country_changed` es una aproximación. Los modelos se entrenaron viendo esas features con su varianza real.
- Las cargas de alertas y el post-hoc se reportan sin IC.

---

## 6. Archivos tocados y git status

**Commit previo (a pedido del autor):** `fab0d75 feat(benchmark): benchmark de deteccion offline sobre CLUE-LDS`, en `feature/benchmark-deteccion`, sin trailers. Quedaron fuera `.claude/settings.json`, `docs/general/*.md` y `scripts/analysis/gap_5a_*`.

**En `experiment/candidatos-score` (sin commitear):**
- `scripts/benchmark/puntuar.py`: flag `--neutralizar-pais`, columna `paises` por usuario-día y salidas nuevas `dias_<tag>.parquet` (población completa, incluido el período pre-corte) y `chunks_<tag>.parquet` (error por chunk con su fin).
- `scripts/benchmark/control_demo.py`: modo `--candidato` (captura de componentes por evento y recálculo del vigente y del ganador).
- `scripts/benchmark/README.md`: comandos nuevos.
- Nuevos: `scripts/benchmark/candidatos.py` y este documento.

**Salidas (gitignoradas):**
- En `data/benchmark/base/`: `{dias,chunks}_{vigente,neutral}.parquet`, y `scores_/secuencias_neutral.parquet` (`scores_vigente.parquet` y `secuencias_vigente.parquet` se regeneraron idénticas más la columna `paises`).
- En `data/benchmark/candidatos/`: las referencias A1/A2 (`lstm_a1_media_*`, `lstm_a2_max_*`), `candidatos.md`, `resumen_pasos.csv`, `final.csv`, `posthoc.csv`, `posthoc_A0B0C1D1.csv`, `curva_recall_fpr_{vigente,ganador}.csv`, `ganador.json`, `control_demo_candidato.txt` y los logs de `puntuar`.

**`git status --short`** al cierre:

```
 M .claude/settings.json
 M scripts/benchmark/README.md
 M scripts/benchmark/control_demo.py
 M scripts/benchmark/puntuar.py
?? docs/analysis/candidatos_score_20261007.md
?? docs/general/diagnostico_alternativas_agregacion_rms_20260902.md
?? docs/general/gap_5a_full_run_comandos_20260904.md
?? docs/general/rf21_promocion_real_intento2_20260902.md
?? scripts/analysis/gap_5a_checkpoint/
?? scripts/analysis/gap_5a_full_run.pid
?? scripts/benchmark/candidatos.py
```

`.claude/settings.json`, `docs/general/*` y `scripts/analysis/gap_5a_*` ya estaban antes de la sesión y no se tocaron.

---

## Anexo A: tablas por paso con IC 95% (VAL y TEST por separado)

Celda = estimación (IC 95%). Pasos 1-4: 300 remuestreos. Comparación final: 1.000. En los Pasos 1-3 solo se muestra sin país; en el Paso 4 y en la final, también con país. En la comparación final, el nombre del candidato lleva la variante entre paréntesis.


**Paso 1 — LSTM solo (score = risk LSTM, 0 si no participa) — ROC-AUC, sin_pais**

| candidato | sub | S1_similar | S1_disimil | S2_k2 | S2_k5 | S2_k10 | S3 |
|---|---|---|---|---|---|---|---|
| A0B0C1D0 | VAL | 0.47 (0.37–0.58) | 0.49 (0.37–0.62) | 0.47 (0.39–0.58) | 0.49 (0.39–0.59) | 0.49 (0.40–0.60) | 0.47 (0.36–0.57) |
| A0B0C1D0 | TEST | 0.53 (0.44–0.60) | 0.63 (0.52–0.71) | 0.60 (0.52–0.67) | 0.60 (0.52–0.66) | 0.58 (0.51–0.65) | 0.58 (0.51–0.64) |
| A1B0C1D0 | VAL | 0.48 (0.40–0.57) | 0.40 (0.28–0.53) | 0.55 (0.46–0.62) | 0.64 (0.53–0.71) | 0.71 (0.59–0.82) | 0.48 (0.42–0.54) |
| A1B0C1D0 | TEST | 0.50 (0.46–0.58) | 0.38 (0.29–0.49) | 0.54 (0.49–0.60) | 0.63 (0.59–0.68) | 0.71 (0.65–0.78) | 0.45 (0.40–0.50) |
| A2B0C1D0 | VAL | 0.48 (0.40–0.56) | 0.41 (0.27–0.56) | 0.58 (0.53–0.63) | 0.66 (0.59–0.73) | 0.76 (0.67–0.84) | 0.49 (0.43–0.55) |
| A2B0C1D0 | TEST | 0.51 (0.45–0.60) | 0.38 (0.26–0.52) | 0.54 (0.50–0.60) | 0.63 (0.58–0.68) | 0.71 (0.65–0.78) | 0.44 (0.40–0.49) |

**Paso 2 — combinación — ROC-AUC, sin_pais**

| candidato | sub | S1_similar | S1_disimil | S2_k2 | S2_k5 | S2_k10 | S3 |
|---|---|---|---|---|---|---|---|
| A2B0C1D0 | VAL | 0.47 (0.37–0.58) | 0.64 (0.50–0.75) | 0.77 (0.65–0.86) | 0.79 (0.69–0.88) | 0.81 (0.69–0.90) | 0.79 (0.68–0.88) |
| A2B0C1D0 | TEST | 0.53 (0.46–0.62) | 0.58 (0.46–0.69) | 0.74 (0.70–0.83) | 0.79 (0.75–0.88) | 0.78 (0.72–0.87) | 0.80 (0.75–0.88) |
| A2B1C1D0 | VAL | 0.45 (0.33–0.56) | 0.58 (0.43–0.75) | 0.75 (0.65–0.87) | 0.79 (0.69–0.89) | 0.81 (0.71–0.91) | 0.81 (0.72–0.91) |
| A2B1C1D0 | TEST | 0.56 (0.47–0.68) | 0.60 (0.49–0.71) | 0.78 (0.73–0.85) | 0.84 (0.80–0.91) | 0.85 (0.79–0.92) | 0.85 (0.81–0.92) |
| A2B2C1D0 | VAL | 0.44 (0.33–0.55) | 0.58 (0.45–0.72) | 0.72 (0.63–0.83) | 0.77 (0.70–0.86) | 0.79 (0.72–0.87) | 0.79 (0.68–0.90) |
| A2B2C1D0 | TEST | 0.55 (0.45–0.64) | 0.56 (0.45–0.67) | 0.71 (0.66–0.79) | 0.78 (0.73–0.84) | 0.80 (0.75–0.87) | 0.79 (0.71–0.88) |
| A2B3C1D0 | VAL | 0.44 (0.30–0.58) | 0.55 (0.39–0.70) | 0.72 (0.64–0.85) | 0.77 (0.70–0.89) | 0.79 (0.70–0.90) | 0.80 (0.71–0.91) |
| A2B3C1D0 | TEST | 0.58 (0.47–0.71) | 0.61 (0.51–0.72) | 0.79 (0.74–0.86) | 0.85 (0.81–0.91) | 0.86 (0.82–0.92) | 0.87 (0.82–0.92) |

**Paso 2 — combinación — PR-AUC, sin_pais**

| candidato | sub | S1_similar | S1_disimil | S2_k2 | S2_k5 | S2_k10 | S3 |
|---|---|---|---|---|---|---|---|
| A2B0C1D0 | VAL | 0.08 (0.05–0.15) | 0.12 (0.08–0.29) | 0.22 (0.18–0.43) | 0.27 (0.21–0.50) | 0.29 (0.22–0.58) | 0.27 (0.19–0.50) |
| A2B0C1D0 | TEST | 0.12 (0.10–0.16) | 0.11 (0.07–0.21) | 0.23 (0.17–0.36) | 0.27 (0.21–0.45) | 0.23 (0.18–0.36) | 0.29 (0.21–0.44) |
| A2B1C1D0 | VAL | 0.07 (0.04–0.13) | 0.08 (0.05–0.25) | 0.23 (0.18–0.55) | 0.27 (0.22–0.61) | 0.29 (0.24–0.69) | 0.25 (0.20–0.66) |
| A2B1C1D0 | TEST | 0.14 (0.12–0.20) | 0.12 (0.08–0.25) | 0.30 (0.25–0.44) | 0.38 (0.32–0.56) | 0.37 (0.31–0.57) | 0.40 (0.32–0.56) |
| A2B2C1D0 | VAL | 0.07 (0.05–0.13) | 0.09 (0.05–0.21) | 0.20 (0.15–0.41) | 0.25 (0.19–0.51) | 0.26 (0.20–0.53) | 0.21 (0.15–0.53) |
| A2B2C1D0 | TEST | 0.12 (0.09–0.18) | 0.09 (0.06–0.17) | 0.18 (0.15–0.28) | 0.24 (0.18–0.35) | 0.26 (0.20–0.40) | 0.24 (0.17–0.39) |
| A2B3C1D0 | VAL | 0.06 (0.04–0.13) | 0.08 (0.04–0.24) | 0.22 (0.18–0.53) | 0.25 (0.21–0.62) | 0.27 (0.23–0.64) | 0.24 (0.20–0.70) |
| A2B3C1D0 | TEST | 0.15 (0.13–0.22) | 0.13 (0.07–0.24) | 0.33 (0.28–0.47) | 0.45 (0.38–0.58) | 0.47 (0.41–0.62) | 0.49 (0.41–0.62) |

**Paso 2 — combinación — recall ≥alto, sin_pais**

| candidato | sub | S1_similar | S1_disimil | S2_k2 | S2_k5 | S2_k10 | S3 |
|---|---|---|---|---|---|---|---|
| A2B0C1D0 | VAL | 0.03 (0.01–0.07) | 0.04 (0.01–0.07) | 0.11 (0.03–0.22) | 0.14 (0.04–0.31) | 0.15 (0.04–0.35) | 0.04 (0.00–0.08) |
| A2B0C1D0 | TEST | 0.03 (0.01–0.05) | 0.03 (0.01–0.05) | 0.08 (0.03–0.13) | 0.15 (0.06–0.26) | 0.16 (0.05–0.32) | 0.07 (0.02–0.13) |
| A2B1C1D0 | VAL | 0.03 (0.01–0.07) | 0.04 (0.01–0.07) | 0.12 (0.02–0.27) | 0.15 (0.04–0.33) | 0.15 (0.03–0.31) | 0.05 (0.01–0.12) |
| A2B1C1D0 | TEST | 0.03 (0.01–0.05) | 0.03 (0.01–0.05) | 0.08 (0.04–0.15) | 0.13 (0.05–0.25) | 0.16 (0.04–0.33) | 0.07 (0.02–0.13) |
| A2B2C1D0 | VAL | 0.03 (0.01–0.07) | 0.04 (0.01–0.07) | 0.11 (0.03–0.25) | 0.13 (0.04–0.30) | 0.15 (0.03–0.32) | 0.04 (0.01–0.08) |
| A2B2C1D0 | TEST | 0.03 (0.01–0.05) | 0.03 (0.01–0.05) | 0.07 (0.03–0.12) | 0.12 (0.04–0.23) | 0.16 (0.04–0.32) | 0.05 (0.02–0.10) |
| A2B3C1D0 | VAL | 0.03 (0.01–0.06) | 0.04 (0.01–0.07) | 0.11 (0.03–0.25) | 0.13 (0.03–0.33) | 0.15 (0.03–0.36) | 0.04 (0.01–0.07) |
| A2B3C1D0 | TEST | 0.03 (0.01–0.05) | 0.03 (0.01–0.05) | 0.07 (0.03–0.12) | 0.12 (0.03–0.22) | 0.16 (0.05–0.33) | 0.05 (0.02–0.10) |

**Paso 2 — combinación — recall crítico, sin_pais**

| candidato | sub | S1_similar | S1_disimil | S2_k2 | S2_k5 | S2_k10 | S3 |
|---|---|---|---|---|---|---|---|
| A2B0C1D0 | VAL | 0.01 (0.00–0.02) | 0.01 (0.00–0.02) | 0.02 (0.00–0.08) | 0.04 (0.00–0.10) | 0.04 (0.00–0.12) | 0.01 (0.00–0.03) |
| A2B0C1D0 | TEST | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.01 (0.00–0.02) | 0.03 (0.00–0.07) | 0.00 (0.00–0.00) | 0.02 (0.00–0.07) |
| A2B1C1D0 | VAL | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.06 (0.00–0.17) | 0.07 (0.00–0.20) | 0.09 (0.00–0.21) | 0.03 (0.00–0.08) |
| A2B1C1D0 | TEST | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.01 (0.00–0.02) | 0.02 (0.00–0.06) | 0.01 (0.00–0.02) | 0.02 (0.00–0.07) |
| A2B2C1D0 | VAL | 0.01 (0.00–0.02) | 0.01 (0.00–0.03) | 0.03 (0.00–0.09) | 0.04 (0.01–0.09) | 0.05 (0.01–0.11) | 0.00 (0.00–0.00) |
| A2B2C1D0 | TEST | 0.01 (0.00–0.02) | 0.01 (0.00–0.02) | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.01 (0.00–0.02) | 0.00 (0.00–0.00) |
| A2B3C1D0 | VAL | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.01 (0.00–0.03) | 0.01 (0.00–0.04) | 0.01 (0.00–0.04) | 0.00 (0.00–0.00) |
| A2B3C1D0 | TEST | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) |

**Paso 3 — decay — ROC-AUC, sin_pais**

| candidato | sub | S1_similar | S1_disimil | S2_k2 | S2_k5 | S2_k10 | S3 |
|---|---|---|---|---|---|---|---|
| A2B0C0D0 | VAL | 0.46 (0.39–0.57) | 0.60 (0.47–0.71) | 0.77 (0.70–0.84) | 0.82 (0.74–0.90) | 0.85 (0.76–0.92) | 0.81 (0.73–0.89) |
| A2B0C0D0 | TEST | 0.52 (0.46–0.60) | 0.61 (0.51–0.70) | 0.81 (0.77–0.86) | 0.87 (0.83–0.90) | 0.87 (0.83–0.91) | 0.87 (0.85–0.90) |
| A2B0C1D0 | VAL | 0.47 (0.37–0.57) | 0.64 (0.49–0.76) | 0.77 (0.65–0.86) | 0.79 (0.68–0.88) | 0.81 (0.72–0.90) | 0.79 (0.70–0.88) |
| A2B0C1D0 | TEST | 0.53 (0.44–0.62) | 0.58 (0.48–0.71) | 0.74 (0.70–0.82) | 0.79 (0.75–0.87) | 0.78 (0.72–0.88) | 0.80 (0.76–0.88) |
| A2B0C2D0 | VAL | 0.47 (0.37–0.56) | 0.62 (0.49–0.74) | 0.78 (0.70–0.86) | 0.82 (0.74–0.90) | 0.85 (0.77–0.92) | 0.81 (0.73–0.88) |
| A2B0C2D0 | TEST | 0.52 (0.45–0.59) | 0.64 (0.55–0.74) | 0.81 (0.78–0.87) | 0.87 (0.84–0.90) | 0.86 (0.82–0.91) | 0.87 (0.85–0.92) |

**Paso 3 — decay — PR-AUC, sin_pais**

| candidato | sub | S1_similar | S1_disimil | S2_k2 | S2_k5 | S2_k10 | S3 |
|---|---|---|---|---|---|---|---|
| A2B0C0D0 | VAL | 0.07 (0.05–0.14) | 0.11 (0.07–0.22) | 0.22 (0.18–0.35) | 0.28 (0.21–0.46) | 0.28 (0.23–0.46) | 0.26 (0.19–0.42) |
| A2B0C0D0 | TEST | 0.12 (0.09–0.15) | 0.15 (0.10–0.27) | 0.29 (0.25–0.40) | 0.35 (0.30–0.46) | 0.32 (0.26–0.41) | 0.34 (0.28–0.46) |
| A2B0C1D0 | VAL | 0.08 (0.06–0.15) | 0.12 (0.07–0.30) | 0.22 (0.18–0.42) | 0.27 (0.22–0.52) | 0.29 (0.23–0.54) | 0.27 (0.20–0.49) |
| A2B0C1D0 | TEST | 0.12 (0.10–0.16) | 0.11 (0.07–0.23) | 0.23 (0.17–0.36) | 0.27 (0.21–0.42) | 0.23 (0.18–0.39) | 0.29 (0.20–0.48) |
| A2B0C2D0 | VAL | 0.07 (0.05–0.12) | 0.12 (0.07–0.23) | 0.22 (0.17–0.37) | 0.28 (0.20–0.45) | 0.28 (0.21–0.49) | 0.26 (0.19–0.43) |
| A2B0C2D0 | TEST | 0.12 (0.09–0.16) | 0.16 (0.10–0.28) | 0.29 (0.25–0.39) | 0.35 (0.30–0.48) | 0.31 (0.27–0.43) | 0.34 (0.28–0.49) |

**Paso 3 — decay — recall ≥alto, sin_pais**

| candidato | sub | S1_similar | S1_disimil | S2_k2 | S2_k5 | S2_k10 | S3 |
|---|---|---|---|---|---|---|---|
| A2B0C0D0 | VAL | 0.03 (0.01–0.07) | 0.04 (0.01–0.07) | 0.11 (0.03–0.22) | 0.13 (0.04–0.30) | 0.15 (0.03–0.35) | 0.04 (0.01–0.08) |
| A2B0C0D0 | TEST | 0.03 (0.01–0.05) | 0.03 (0.01–0.05) | 0.07 (0.03–0.13) | 0.12 (0.04–0.22) | 0.16 (0.05–0.35) | 0.06 (0.02–0.12) |
| A2B0C1D0 | VAL | 0.03 (0.01–0.07) | 0.04 (0.01–0.07) | 0.11 (0.03–0.22) | 0.14 (0.04–0.31) | 0.15 (0.03–0.34) | 0.04 (0.01–0.08) |
| A2B0C1D0 | TEST | 0.03 (0.01–0.05) | 0.03 (0.01–0.05) | 0.08 (0.04–0.14) | 0.15 (0.07–0.26) | 0.16 (0.05–0.32) | 0.07 (0.02–0.14) |
| A2B0C2D0 | VAL | 0.03 (0.01–0.07) | 0.04 (0.01–0.07) | 0.11 (0.03–0.20) | 0.13 (0.04–0.30) | 0.15 (0.04–0.35) | 0.04 (0.01–0.08) |
| A2B0C2D0 | TEST | 0.03 (0.01–0.05) | 0.03 (0.01–0.05) | 0.07 (0.03–0.12) | 0.12 (0.04–0.22) | 0.16 (0.04–0.31) | 0.06 (0.02–0.12) |

**Paso 3 — decay — recall crítico, sin_pais**

| candidato | sub | S1_similar | S1_disimil | S2_k2 | S2_k5 | S2_k10 | S3 |
|---|---|---|---|---|---|---|---|
| A2B0C0D0 | VAL | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.01 (0.00–0.02) | 0.01 (0.00–0.04) | 0.01 (0.00–0.02) | 0.00 (0.00–0.00) |
| A2B0C0D0 | TEST | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.01 (0.00–0.02) | 0.01 (0.00–0.03) |
| A2B0C1D0 | VAL | 0.01 (0.00–0.02) | 0.01 (0.00–0.02) | 0.02 (0.00–0.09) | 0.04 (0.00–0.09) | 0.04 (0.00–0.12) | 0.01 (0.00–0.03) |
| A2B0C1D0 | TEST | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.01 (0.00–0.02) | 0.03 (0.00–0.08) | 0.00 (0.00–0.00) | 0.02 (0.00–0.09) |
| A2B0C2D0 | VAL | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.01 (0.00–0.02) | 0.01 (0.00–0.05) | 0.01 (0.00–0.02) | 0.00 (0.00–0.00) |
| A2B0C2D0 | TEST | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.01 (0.00–0.02) | 0.01 (0.00–0.03) |

**Paso 4 — país — ROC-AUC, sin_pais**

| candidato | sub | S1_similar | S1_disimil | S2_k2 | S2_k5 | S2_k10 | S3 |
|---|---|---|---|---|---|---|---|
| A2B0C1D0 | VAL | 0.47 (0.39–0.57) | 0.64 (0.48–0.77) | 0.77 (0.68–0.87) | 0.79 (0.69–0.88) | 0.81 (0.71–0.90) | 0.79 (0.67–0.88) |
| A2B0C1D0 | TEST | 0.53 (0.44–0.61) | 0.58 (0.47–0.72) | 0.74 (0.70–0.82) | 0.79 (0.74–0.88) | 0.78 (0.72–0.86) | 0.80 (0.76–0.89) |
| A2B0C1D1 | VAL | 0.47 (0.37–0.57) | 0.64 (0.48–0.75) | 0.77 (0.67–0.86) | 0.79 (0.70–0.87) | 0.81 (0.72–0.91) | 0.79 (0.69–0.88) |
| A2B0C1D1 | TEST | 0.53 (0.44–0.61) | 0.58 (0.49–0.69) | 0.74 (0.70–0.82) | 0.79 (0.75–0.87) | 0.78 (0.71–0.87) | 0.80 (0.76–0.88) |

**Paso 4 — país — PR-AUC, sin_pais**

| candidato | sub | S1_similar | S1_disimil | S2_k2 | S2_k5 | S2_k10 | S3 |
|---|---|---|---|---|---|---|---|
| A2B0C1D0 | VAL | 0.08 (0.06–0.15) | 0.12 (0.08–0.28) | 0.22 (0.18–0.44) | 0.27 (0.21–0.51) | 0.29 (0.22–0.57) | 0.27 (0.19–0.49) |
| A2B0C1D0 | TEST | 0.12 (0.10–0.16) | 0.11 (0.07–0.26) | 0.23 (0.17–0.37) | 0.27 (0.21–0.42) | 0.23 (0.18–0.36) | 0.29 (0.21–0.49) |
| A2B0C1D1 | VAL | 0.08 (0.06–0.14) | 0.12 (0.07–0.28) | 0.22 (0.18–0.40) | 0.27 (0.21–0.48) | 0.29 (0.22–0.56) | 0.27 (0.19–0.48) |
| A2B0C1D1 | TEST | 0.12 (0.10–0.16) | 0.11 (0.07–0.23) | 0.22 (0.18–0.35) | 0.27 (0.21–0.41) | 0.23 (0.18–0.37) | 0.28 (0.21–0.45) |

**Paso 4 — país — recall ≥alto, sin_pais**

| candidato | sub | S1_similar | S1_disimil | S2_k2 | S2_k5 | S2_k10 | S3 |
|---|---|---|---|---|---|---|---|
| A2B0C1D0 | VAL | 0.03 (0.01–0.07) | 0.04 (0.01–0.07) | 0.11 (0.04–0.23) | 0.14 (0.04–0.29) | 0.15 (0.04–0.34) | 0.04 (0.01–0.08) |
| A2B0C1D0 | TEST | 0.03 (0.01–0.05) | 0.03 (0.01–0.05) | 0.08 (0.04–0.13) | 0.15 (0.06–0.26) | 0.16 (0.05–0.33) | 0.07 (0.03–0.13) |
| A2B0C1D1 | VAL | 0.03 (0.01–0.07) | 0.08 (0.04–0.12) | 0.13 (0.04–0.28) | 0.19 (0.04–0.38) | 0.20 (0.06–0.38) | 0.12 (0.05–0.23) |
| A2B0C1D1 | TEST | 0.04 (0.02–0.07) | 0.03 (0.01–0.06) | 0.15 (0.07–0.24) | 0.19 (0.08–0.33) | 0.19 (0.06–0.36) | 0.12 (0.04–0.24) |

**Paso 4 — país — recall crítico, sin_pais**

| candidato | sub | S1_similar | S1_disimil | S2_k2 | S2_k5 | S2_k10 | S3 |
|---|---|---|---|---|---|---|---|
| A2B0C1D0 | VAL | 0.01 (0.00–0.02) | 0.01 (0.00–0.02) | 0.02 (0.00–0.09) | 0.04 (0.00–0.09) | 0.04 (0.00–0.11) | 0.01 (0.00–0.03) |
| A2B0C1D0 | TEST | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.01 (0.00–0.02) | 0.03 (0.00–0.08) | 0.00 (0.00–0.00) | 0.02 (0.00–0.08) |
| A2B0C1D1 | VAL | 0.01 (0.00–0.03) | 0.05 (0.01–0.10) | 0.08 (0.00–0.20) | 0.12 (0.02–0.27) | 0.13 (0.04–0.26) | 0.12 (0.04–0.23) |
| A2B0C1D1 | TEST | 0.01 (0.00–0.04) | 0.01 (0.00–0.03) | 0.09 (0.03–0.18) | 0.08 (0.03–0.18) | 0.04 (0.00–0.09) | 0.10 (0.03–0.22) |

**Paso 4 — país — ROC-AUC, con_pais**

| candidato | sub | S1_similar | S1_disimil | S2_k2 | S2_k5 | S2_k10 | S3 |
|---|---|---|---|---|---|---|---|
| A2B0C1D0 | VAL | 0.54 (0.42–0.66) | 0.68 (0.51–0.79) | 0.91 (0.84–0.96) | 0.92 (0.86–0.97) | 0.92 (0.85–0.97) | 0.83 (0.71–0.92) |
| A2B0C1D0 | TEST | 0.57 (0.50–0.69) | 0.62 (0.51–0.75) | 0.91 (0.88–0.95) | 0.92 (0.88–0.95) | 0.92 (0.88–0.96) | 0.83 (0.78–0.90) |
| A2B0C1D1 | VAL | 0.47 (0.36–0.57) | 0.64 (0.50–0.75) | 0.76 (0.65–0.86) | 0.79 (0.69–0.89) | 0.81 (0.71–0.91) | 0.79 (0.70–0.88) |
| A2B0C1D1 | TEST | 0.53 (0.45–0.62) | 0.58 (0.47–0.70) | 0.76 (0.72–0.85) | 0.79 (0.75–0.88) | 0.80 (0.75–0.89) | 0.80 (0.75–0.88) |

**Paso 4 — país — PR-AUC, con_pais**

| candidato | sub | S1_similar | S1_disimil | S2_k2 | S2_k5 | S2_k10 | S3 |
|---|---|---|---|---|---|---|---|
| A2B0C1D0 | VAL | 0.09 (0.07–0.16) | 0.13 (0.08–0.30) | 0.64 (0.56–0.85) | 0.65 (0.57–0.88) | 0.66 (0.58–0.88) | 0.32 (0.24–0.54) |
| A2B0C1D0 | TEST | 0.14 (0.12–0.20) | 0.12 (0.07–0.25) | 0.68 (0.60–0.80) | 0.70 (0.61–0.82) | 0.69 (0.60–0.80) | 0.32 (0.24–0.50) |
| A2B0C1D1 | VAL | 0.08 (0.06–0.14) | 0.12 (0.07–0.27) | 0.20 (0.16–0.41) | 0.28 (0.22–0.54) | 0.29 (0.20–0.58) | 0.27 (0.19–0.50) |
| A2B0C1D1 | TEST | 0.12 (0.10–0.16) | 0.11 (0.07–0.23) | 0.23 (0.17–0.36) | 0.27 (0.20–0.44) | 0.25 (0.20–0.42) | 0.28 (0.21–0.48) |

**Paso 4 — país — recall ≥alto, con_pais**

| candidato | sub | S1_similar | S1_disimil | S2_k2 | S2_k5 | S2_k10 | S3 |
|---|---|---|---|---|---|---|---|
| A2B0C1D0 | VAL | 0.19 (0.16–0.22) | 0.14 (0.09–0.18) | 0.94 (0.88–0.98) | 0.99 (0.98–1.00) | 1.00 (1.00–1.00) | 0.19 (0.15–0.25) |
| A2B0C1D0 | TEST | 0.17 (0.15–0.20) | 0.11 (0.08–0.13) | 0.91 (0.86–0.96) | 1.00 (1.00–1.00) | 1.00 (1.00–1.00) | 0.22 (0.16–0.29) |
| A2B0C1D1 | VAL | 0.24 (0.20–0.29) | 0.27 (0.22–0.34) | 0.29 (0.20–0.42) | 0.36 (0.24–0.53) | 0.33 (0.22–0.49) | 0.29 (0.21–0.41) |
| A2B0C1D1 | TEST | 0.21 (0.17–0.26) | 0.23 (0.18–0.28) | 0.33 (0.26–0.43) | 0.36 (0.26–0.49) | 0.36 (0.23–0.52) | 0.33 (0.25–0.46) |

**Paso 4 — país — recall crítico, con_pais**

| candidato | sub | S1_similar | S1_disimil | S2_k2 | S2_k5 | S2_k10 | S3 |
|---|---|---|---|---|---|---|---|
| A2B0C1D0 | VAL | 0.01 (0.00–0.02) | 0.01 (0.00–0.02) | 0.26 (0.13–0.43) | 0.29 (0.17–0.45) | 0.30 (0.18–0.45) | 0.03 (0.00–0.07) |
| A2B0C1D0 | TEST | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.28 (0.17–0.42) | 0.28 (0.19–0.43) | 0.27 (0.17–0.41) | 0.02 (0.00–0.09) |
| A2B0C1D1 | VAL | 0.01 (0.00–0.03) | 0.05 (0.01–0.10) | 0.08 (0.00–0.19) | 0.16 (0.05–0.32) | 0.13 (0.03–0.29) | 0.12 (0.04–0.23) |
| A2B0C1D1 | TEST | 0.01 (0.00–0.04) | 0.01 (0.00–0.03) | 0.05 (0.02–0.12) | 0.10 (0.03–0.18) | 0.10 (0.01–0.20) | 0.10 (0.03–0.23) |

**Comparación final (1000 remuestreos) — ROC-AUC, sin_pais**

| candidato | sub | S1_similar | S1_disimil | S2_k2 | S2_k5 | S2_k10 | S3 |
|---|---|---|---|---|---|---|---|
| A0B0C1D0 (vigente_calibrado) | VAL | 0.46 (0.33–0.59) | 0.55 (0.41–0.68) | 0.65 (0.57–0.77) | 0.68 (0.59–0.81) | 0.69 (0.59–0.83) | 0.70 (0.60–0.84) |
| A0B0C1D0 (vigente_calibrado) | TEST | 0.62 (0.54–0.71) | 0.66 (0.55–0.76) | 0.81 (0.75–0.87) | 0.86 (0.80–0.91) | 0.86 (0.79–0.92) | 0.86 (0.81–0.92) |
| A2B0C1D1 (ganador) | VAL | 0.47 (0.37–0.57) | 0.64 (0.50–0.76) | 0.77 (0.67–0.85) | 0.79 (0.69–0.88) | 0.81 (0.71–0.90) | 0.79 (0.69–0.88) |
| A2B0C1D1 (ganador) | TEST | 0.53 (0.44–0.62) | 0.58 (0.47–0.71) | 0.74 (0.69–0.82) | 0.79 (0.74–0.88) | 0.78 (0.72–0.87) | 0.80 (0.75–0.88) |
| A0B0C1D0 (vigente_40_70_90) | VAL | 0.46 (0.33–0.60) | 0.55 (0.41–0.68) | 0.65 (0.57–0.78) | 0.68 (0.59–0.81) | 0.69 (0.61–0.84) | 0.70 (0.59–0.84) |
| A0B0C1D0 (vigente_40_70_90) | TEST | 0.62 (0.55–0.71) | 0.66 (0.55–0.77) | 0.81 (0.76–0.87) | 0.86 (0.80–0.91) | 0.86 (0.79–0.92) | 0.86 (0.81–0.92) |

**Comparación final (1000 remuestreos) — PR-AUC, sin_pais**

| candidato | sub | S1_similar | S1_disimil | S2_k2 | S2_k5 | S2_k10 | S3 |
|---|---|---|---|---|---|---|---|
| A0B0C1D0 (vigente_calibrado) | VAL | 0.07 (0.05–0.26) | 0.10 (0.06–0.27) | 0.15 (0.11–0.33) | 0.16 (0.12–0.42) | 0.16 (0.12–0.39) | 0.16 (0.13–0.42) |
| A0B0C1D0 (vigente_calibrado) | TEST | 0.16 (0.13–0.24) | 0.25 (0.12–0.42) | 0.34 (0.26–0.54) | 0.40 (0.30–0.64) | 0.37 (0.28–0.61) | 0.45 (0.32–0.67) |
| A2B0C1D1 (ganador) | VAL | 0.08 (0.05–0.14) | 0.12 (0.07–0.28) | 0.22 (0.17–0.42) | 0.27 (0.21–0.50) | 0.29 (0.22–0.55) | 0.27 (0.19–0.50) |
| A2B0C1D1 (ganador) | TEST | 0.12 (0.10–0.17) | 0.11 (0.07–0.24) | 0.22 (0.17–0.37) | 0.27 (0.21–0.41) | 0.23 (0.18–0.37) | 0.28 (0.21–0.46) |
| A0B0C1D0 (vigente_40_70_90) | VAL | 0.07 (0.04–0.26) | 0.10 (0.06–0.25) | 0.15 (0.11–0.33) | 0.16 (0.12–0.39) | 0.16 (0.12–0.40) | 0.16 (0.13–0.43) |
| A0B0C1D0 (vigente_40_70_90) | TEST | 0.16 (0.13–0.25) | 0.25 (0.12–0.44) | 0.34 (0.25–0.55) | 0.40 (0.31–0.64) | 0.37 (0.28–0.62) | 0.45 (0.31–0.68) |

**Comparación final (1000 remuestreos) — recall ≥alto, sin_pais**

| candidato | sub | S1_similar | S1_disimil | S2_k2 | S2_k5 | S2_k10 | S3 |
|---|---|---|---|---|---|---|---|
| A0B0C1D0 (vigente_calibrado) | VAL | 0.02 (0.00–0.06) | 0.12 (0.00–0.34) | 0.14 (0.03–0.29) | 0.20 (0.07–0.41) | 0.22 (0.07–0.45) | 0.15 (0.04–0.33) |
| A0B0C1D0 (vigente_calibrado) | TEST | 0.01 (0.00–0.04) | 0.08 (0.00–0.18) | 0.14 (0.05–0.27) | 0.18 (0.06–0.33) | 0.22 (0.07–0.44) | 0.18 (0.07–0.35) |
| A2B0C1D1 (ganador) | VAL | 0.03 (0.01–0.07) | 0.08 (0.03–0.13) | 0.13 (0.03–0.29) | 0.19 (0.06–0.39) | 0.20 (0.06–0.42) | 0.12 (0.04–0.23) |
| A2B0C1D1 (ganador) | TEST | 0.04 (0.02–0.07) | 0.03 (0.01–0.05) | 0.15 (0.07–0.26) | 0.19 (0.09–0.34) | 0.19 (0.06–0.34) | 0.12 (0.05–0.24) |
| A0B0C1D0 (vigente_40_70_90) | VAL | 0.02 (0.00–0.07) | 0.13 (0.00–0.36) | 0.18 (0.06–0.37) | 0.23 (0.09–0.44) | 0.23 (0.08–0.49) | 0.19 (0.08–0.39) |
| A0B0C1D0 (vigente_40_70_90) | TEST | 0.01 (0.00–0.04) | 0.10 (0.00–0.21) | 0.15 (0.06–0.29) | 0.19 (0.06–0.36) | 0.22 (0.08–0.41) | 0.18 (0.08–0.36) |

**Comparación final (1000 remuestreos) — recall crítico, sin_pais**

| candidato | sub | S1_similar | S1_disimil | S2_k2 | S2_k5 | S2_k10 | S3 |
|---|---|---|---|---|---|---|---|
| A0B0C1D0 (vigente_calibrado) | VAL | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.04 (0.00–0.11) | 0.06 (0.01–0.15) | 0.05 (0.00–0.14) | 0.07 (0.01–0.17) |
| A0B0C1D0 (vigente_calibrado) | TEST | 0.01 (0.00–0.04) | 0.00 (0.00–0.00) | 0.02 (0.00–0.06) | 0.02 (0.00–0.07) | 0.00 (0.00–0.00) | 0.04 (0.01–0.09) |
| A2B0C1D1 (ganador) | VAL | 0.01 (0.00–0.03) | 0.05 (0.01–0.09) | 0.08 (0.00–0.21) | 0.12 (0.03–0.27) | 0.13 (0.04–0.27) | 0.12 (0.04–0.22) |
| A2B0C1D1 (ganador) | TEST | 0.01 (0.00–0.03) | 0.01 (0.00–0.03) | 0.09 (0.02–0.19) | 0.08 (0.03–0.17) | 0.04 (0.01–0.09) | 0.10 (0.03–0.22) |
| A0B0C1D0 (vigente_40_70_90) | VAL | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) |
| A0B0C1D0 (vigente_40_70_90) | TEST | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.01 (0.00–0.02) | 0.00 (0.00–0.00) | 0.01 (0.00–0.02) |

**Comparación final (1000 remuestreos) — ROC-AUC, con_pais**

| candidato | sub | S1_similar | S1_disimil | S2_k2 | S2_k5 | S2_k10 | S3 |
|---|---|---|---|---|---|---|---|
| A0B0C1D0 (vigente_calibrado) | VAL | 0.49 (0.35–0.62) | 0.60 (0.45–0.73) | 0.83 (0.76–0.92) | 0.84 (0.77–0.93) | 0.84 (0.78–0.93) | 0.73 (0.64–0.86) |
| A0B0C1D0 (vigente_calibrado) | TEST | 0.66 (0.59–0.75) | 0.68 (0.59–0.77) | 0.92 (0.88–0.95) | 0.92 (0.88–0.96) | 0.92 (0.89–0.96) | 0.87 (0.82–0.93) |
| A2B0C1D1 (ganador) | VAL | 0.47 (0.37–0.57) | 0.64 (0.49–0.76) | 0.76 (0.65–0.86) | 0.79 (0.69–0.88) | 0.81 (0.70–0.90) | 0.79 (0.69–0.88) |
| A2B0C1D1 (ganador) | TEST | 0.53 (0.44–0.61) | 0.58 (0.47–0.70) | 0.76 (0.72–0.85) | 0.79 (0.75–0.87) | 0.80 (0.74–0.88) | 0.80 (0.75–0.87) |
| A0B0C1D0 (vigente_40_70_90) | VAL | 0.49 (0.37–0.61) | 0.60 (0.45–0.72) | 0.83 (0.77–0.92) | 0.84 (0.77–0.92) | 0.84 (0.78–0.93) | 0.73 (0.64–0.87) |
| A0B0C1D0 (vigente_40_70_90) | TEST | 0.66 (0.59–0.75) | 0.68 (0.59–0.78) | 0.92 (0.87–0.96) | 0.92 (0.88–0.96) | 0.92 (0.89–0.96) | 0.87 (0.82–0.93) |

**Comparación final (1000 remuestreos) — PR-AUC, con_pais**

| candidato | sub | S1_similar | S1_disimil | S2_k2 | S2_k5 | S2_k10 | S3 |
|---|---|---|---|---|---|---|---|
| A0B0C1D0 (vigente_calibrado) | VAL | 0.08 (0.05–0.28) | 0.12 (0.07–0.31) | 0.34 (0.25–0.71) | 0.35 (0.26–0.73) | 0.35 (0.26–0.75) | 0.17 (0.14–0.44) |
| A0B0C1D0 (vigente_calibrado) | TEST | 0.18 (0.14–0.28) | 0.27 (0.14–0.45) | 0.63 (0.51–0.83) | 0.65 (0.53–0.84) | 0.66 (0.55–0.85) | 0.47 (0.35–0.71) |
| A2B0C1D1 (ganador) | VAL | 0.08 (0.06–0.15) | 0.12 (0.07–0.30) | 0.20 (0.16–0.41) | 0.28 (0.21–0.50) | 0.29 (0.21–0.58) | 0.27 (0.19–0.50) |
| A2B0C1D1 (ganador) | TEST | 0.12 (0.10–0.17) | 0.11 (0.07–0.23) | 0.23 (0.17–0.38) | 0.27 (0.20–0.43) | 0.25 (0.20–0.41) | 0.28 (0.21–0.46) |
| A0B0C1D0 (vigente_40_70_90) | VAL | 0.08 (0.05–0.29) | 0.12 (0.07–0.33) | 0.34 (0.25–0.70) | 0.35 (0.26–0.73) | 0.35 (0.25–0.74) | 0.17 (0.14–0.45) |
| A0B0C1D0 (vigente_40_70_90) | TEST | 0.18 (0.15–0.27) | 0.27 (0.14–0.45) | 0.63 (0.51–0.82) | 0.65 (0.54–0.84) | 0.66 (0.54–0.84) | 0.47 (0.34–0.71) |

**Comparación final (1000 remuestreos) — recall ≥alto, con_pais**

| candidato | sub | S1_similar | S1_disimil | S2_k2 | S2_k5 | S2_k10 | S3 |
|---|---|---|---|---|---|---|---|
| A0B0C1D0 (vigente_calibrado) | VAL | 0.02 (0.00–0.06) | 0.14 (0.00–0.33) | 0.89 (0.82–0.97) | 0.98 (0.97–1.00) | 0.99 (0.98–1.00) | 0.15 (0.05–0.33) |
| A0B0C1D0 (vigente_calibrado) | TEST | 0.01 (0.00–0.03) | 0.09 (0.00–0.18) | 0.88 (0.82–0.95) | 0.99 (0.98–1.00) | 0.99 (0.97–1.00) | 0.18 (0.07–0.34) |
| A2B0C1D1 (ganador) | VAL | 0.24 (0.20–0.28) | 0.27 (0.22–0.35) | 0.29 (0.20–0.41) | 0.36 (0.23–0.54) | 0.33 (0.23–0.51) | 0.29 (0.22–0.40) |
| A2B0C1D1 (ganador) | TEST | 0.21 (0.17–0.26) | 0.23 (0.18–0.28) | 0.33 (0.25–0.43) | 0.36 (0.26–0.49) | 0.36 (0.23–0.52) | 0.33 (0.25–0.45) |
| A0B0C1D0 (vigente_40_70_90) | VAL | 0.03 (0.00–0.08) | 0.15 (0.00–0.37) | 0.91 (0.83–0.97) | 0.99 (0.97–1.00) | 0.99 (0.98–1.00) | 0.19 (0.07–0.36) |
| A0B0C1D0 (vigente_40_70_90) | TEST | 0.01 (0.00–0.03) | 0.12 (0.00–0.23) | 0.88 (0.82–0.94) | 1.00 (1.00–1.00) | 0.99 (0.97–1.00) | 0.18 (0.07–0.34) |

**Comparación final (1000 remuestreos) — recall crítico, con_pais**

| candidato | sub | S1_similar | S1_disimil | S2_k2 | S2_k5 | S2_k10 | S3 |
|---|---|---|---|---|---|---|---|
| A0B0C1D0 (vigente_calibrado) | VAL | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.09 (0.02–0.22) | 0.09 (0.02–0.21) | 0.08 (0.02–0.20) | 0.07 (0.01–0.17) |
| A0B0C1D0 (vigente_calibrado) | TEST | 0.01 (0.00–0.03) | 0.00 (0.00–0.00) | 0.13 (0.04–0.26) | 0.12 (0.04–0.25) | 0.12 (0.03–0.25) | 0.04 (0.01–0.09) |
| A2B0C1D1 (ganador) | VAL | 0.01 (0.00–0.03) | 0.05 (0.01–0.10) | 0.08 (0.00–0.21) | 0.16 (0.05–0.32) | 0.13 (0.04–0.29) | 0.12 (0.04–0.22) |
| A2B0C1D1 (ganador) | TEST | 0.01 (0.00–0.04) | 0.01 (0.00–0.03) | 0.05 (0.02–0.12) | 0.10 (0.03–0.20) | 0.10 (0.01–0.21) | 0.10 (0.03–0.22) |
| A0B0C1D0 (vigente_40_70_90) | VAL | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.05 (0.00–0.12) | 0.06 (0.01–0.15) | 0.05 (0.01–0.11) | 0.00 (0.00–0.00) |
| A0B0C1D0 (vigente_40_70_90) | TEST | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.07 (0.00–0.17) | 0.07 (0.00–0.17) | 0.05 (0.00–0.16) | 0.01 (0.00–0.02) |
