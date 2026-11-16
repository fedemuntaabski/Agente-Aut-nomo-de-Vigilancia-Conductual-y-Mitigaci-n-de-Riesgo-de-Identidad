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

## Resultado
(se completa después de medir)
