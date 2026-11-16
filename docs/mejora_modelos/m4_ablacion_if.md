# M4. Hiperparámetros y zona horaria del IF (criterio escrito antes de medir, 16/11)

**Base:** el modelo que salga de M3. Si M3 promueve, la base es el candidato `v1c`; si no, el vigente. Mismo corte, mismas filas de train, `random_state` 42 y mismo recorrido de puntuación que `data/sandbox/20261116/mejora/m3/factibilidad.py`.

## Candidatos (3 más la base, fijados antes)
Se cambia una cosa por vez respecto de la base (contamination 0,02, 200 árboles):
- **h1:** contamination 0,01, 200 árboles.
- **h2:** contamination 0,03, 200 árboles.
- **h3:** contamination 0,02, 500 árboles.

`contamination` mueve el umbral de `is_anomaly`, y con él la `regla_piso` (piso `alto`). `n_estimators` mueve el score.

**Zona horaria (solo medición, no se promueve):** `avg_hour` y `off_hours_ratio` en hora de Viena para CLUE. El config v1 no tiene `zona_horaria_datos`: cambiar la hora en v1 cambia el significado de la variable en el agente, que manda hora del host. Se reporta la FPR del IF base reentrenado con esas dos columnas en hora de Viena, rotulado como "medición".

## Criterio
1. Gate RF-21 contra la base (FPR ≥ alto y p90 semanal ≤ base + 0,01).
2. Conserva las 14 alertas `merece_revision` (y C138, si la base es `v1c`).
3. Gana el de **menor FPR ≥ alto** entre los que cumplen 1 y 2, **solo si mejora a la base en al menos 0,002**. Ante un empate (< 0,002), queda la base.
4. Si el ganador genera alertas sin etiqueta, se etiquetan con el mismo procedimiento ciego de M3 antes de promover, y la precisión provisional no puede bajar.

## Resultado (16/11)

`data/sandbox/20261116/mejora/m4/ablacion.py` → `resultado_m4.json`. La base es `v1c` (M3 pasa el gate y el criterio de precisión). La base reproduce exacto el candidato de M3: 2,310 %, 142 alertas, 15 `merece` con alerta.

| variante | FPR ≥ alto DEV | p90 semanal | alertas | `merece` con alerta (de 17) | criterio 1 | criterio 2 (≥ 15) | mejora ≥ 0,002 |
|---|---|---|---|---|---|---|---|
| base (0,02; 200) | 2,310 % | 5,479 % | 142 | 15 | — | — | — |
| h1 (0,01; 200) | 1,610 % | 4,000 % | 99 | **13** | sí | **no** (pierde 2) | sí |
| h2 (0,03; 200) | 2,765 % | 6,557 % | 170 | 15 | sí | sí | no (sube) |
| h3 (0,02; 500) | 2,407 % | 5,319 % | 148 | 15 | sí | sí | no (sube) |
| zona Viena (solo medición) | 2,472 % | 6,481 % | 152 | 15 | | | |

**Decisión: queda la base** (contamination 0,02, 200 árboles). Resultado negativo para la tesis:
- bajar la contamination a 0,01 baja la carga un 30 %, pero pierde 2 casos que merecían revisión, porque se apoyan en la `regla_piso`: el umbral de `is_anomaly` es el que los sostiene;
- más árboles o más contamination no mejoran;
- pasar la hora a Viena empeora la FPR (2,47 % contra 2,31 %). Además no se puede promover en v1, así que la limitación de la zona horaria sigue declarada como está.
