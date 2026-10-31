# Reentrenamiento sin LSTM (F5 del sexto `/goal`)

`correr_reentrenamiento()` de punta a punta sobre copia `git archive` (`data/sandbox/20261031/g6/repo`), mismo driver y entorno que H4 de `39_` salvo el camino por defecto, cola serial, nada mas pesado corriendo. Nada se promovio fuera de la copia. Cifras [V].

| etapa | con LSTM (`39_`) | sin LSTM | |
|---|---|---|---|
| Pipeline | 1 h 57 | **40 min** | Fase1-4, `fase6_sin_lstm.py`, referencias ISO y Markov |
| Gate | 32 min | 29 min | ya sin inferencia LSTM |
| Total | 2 h 30 (8.995 s) | **1 h 09** (4.154 s) | −54 % |

| criterio del gate | candidato | vigente | maximo | resultado |
|---|---|---|---|---|
| FPR ≥ alto, dias reales DEV | 4,64 % | 4,76 % | 5,76 % | ok |
| p90 semanal | 7,81 % | 7,69 % | 8,69 % | ok |

**Identico a H4 de `39_` en las cuatro cifras:** el camino nuevo llega al mismo gate sin Fase5, Auditoria2 ni Fase6. El gate es de no inferioridad en FPR, no prueba que el candidato detecte mejor. El 4,76 % se mide sobre los 5.650 usuario-dias del gate, no los 6.132 de `48_`.

Pico de RAM: Fase2 supero 6,5 GB (visto en el corte de las 23:45). Primer intento cortado por eso, sin efecto: el segundo arranco de cero.

Candidato frente a H4: `scaler_isoforest.pkl`, `iso_train_reference.pkl` y `markov_reference.json` idénticos byte a byte; `isolation_forest.joblib` difiere en binario, con la misma referencia de train.
