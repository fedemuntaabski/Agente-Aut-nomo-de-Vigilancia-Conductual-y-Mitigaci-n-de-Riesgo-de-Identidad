# CPU, GPU y eficiencia: qué conviene (2026-10-28)

Pregunta del autor: ¿para qué sirven los tiempos CPU/GPU, y conviene usarlos si algo se vuelve más rápido o eficiente?

## Qué usaría la GPU
Solo el autoencoder LSTM (TensorFlow): su entrenamiento en Fase5 y su inferencia. IsolationForest (scikit-learn), ECOD y Markov son numpy/CPU y no tienen versión GPU útil a esta escala. En Windows nativo, TF 2.16 no ve la GPU; hace falta WSL2, que ya está preparado en `G:\wsl\Ubuntu-22.04`.

## Tiempos medidos [V]
| tarea | tiempo | fuente |
|---|---|---|
| Fase5 (entrenamiento LSTM) en CPU, sandbox `e2e` | 2.280 s (38 min) | `data/sandbox/20261023/e2e_logs/progreso.log` |
| Fase5 en CPU, sandbox `sct` | 1.567 s (26 min), pico 4,9 GB | `sct_Fase5_autoencoders.log` |
| una época LSTM en CPU (111.743 secuencias) | 71 s | `auditoria_notebooks_20261023.md` §5 |
| puntuar 37.254 secuencias LSTM en CPU | 7,3 s | ídem |
| **Markov en línea sobre todo CLUE (8,5 M eventos, 291 usuarios), con S1 incluido** | **≈ 17-27 s** | corridas `clue_online` de esta revisión |
| pipeline completo Fase1→6 + referencias | ≈ 1 h 10 min en sandbox (Fase2 17 min, Fase5 26-38 min) | `progreso.log` |

## Conclusión
- **La GPU no vale la pena.** Si Markov reemplaza al LSTM (P-04), el LSTM sale del camino de scoring y del reentrenamiento, y la GPU deja de tener uso. Si el LSTM se quedara, lo mejor sería ~2× sobre un modelo de 67 mil parámetros, sin determinismo (habría que reverificar paridad para el gate). No se siguió midiendo [I].
- **La optimización real es reemplazar el LSTM:**
  - Reentrenamiento: se elimina Fase5, de 26 a 38 minutos sobre ~70 minutos de pipeline, o sea 35-55 % menos. Markov se recalcula en segundos, en CPU, determinista.
  - API: sin TensorFlow en el camino de scoring baja el arranque y la RAM (TF carga ~1 GB en la EC2, CLAUDE.md "Despliegue en AWS") y desaparece la inferencia por chunk [I, a medir en `/goal` F2].
  - Memoria: Markov guarda por uid una matriz dispersa de conteos (≤ 45×44); no hay chunks de 50 eventos en Redis.
  - Cold start: Markov da señal desde el tercer día, contra 50 eventos elegibles del LSTM (19,6 % de usuarios nunca lo alcanzaban).
- **Otra optimización ya aplicada:** `PFI_LOW_MEM=1` lleva Fase3 de más de 16 GB a 6,3 GB con salida idéntica bit a bit. El reentrenamiento automático todavía no lo activa (R-1, `/goal` F3).

Decisión P-17: no invertir en GPU; la eficiencia se obtiene reemplazando el LSTM por Markov y activando `PFI_LOW_MEM` en el scheduler.
