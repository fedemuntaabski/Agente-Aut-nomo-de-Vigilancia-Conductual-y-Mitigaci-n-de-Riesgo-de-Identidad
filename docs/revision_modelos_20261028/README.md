# Revisión de modelos, tercer modelo, reentrenamiento y datasets reales (2026-10-28)

Rama `analysis/piloto-optc-controles`. Esta carpeta junta todo lo de la revisión pedida el 28/10: si IsolationForest y el autoencoder LSTM están bien planteados, qué tercer modelo conviene, cómo está el reentrenamiento, qué limita las métricas (ROC-AUC, recall) y cómo avanzar con datasets **reales, nunca sintéticos**.

**Alcance de esta tanda:** solo análisis y documentos. No se ejecutó ni se reentrenó nada, no se tocaron artefactos de producción (`scripts/models/*`, `models/score_hibrido/*`, `data/feature/*`, `data/processed/*`). Los experimentos quedan planificados en `10_plan_goal.md` para correr con `/goal`.

**Marcas:** [V] = cifra verificada en una corrida anterior, con su fuente; [I] = inferencia o propuesta sin medir.

## Índice

| archivo | contenido |
|---|---|
| `00_supuestos_y_dudas.md` | Supuestos tomados y preguntas abiertas al autor |
| `01_decisiones.md` | Registro de decisiones (tomadas y propuestas) |
| `02_metricas_antes_despues.md` | Métricas vigentes con fuente, qué es válido bajo "no sintético", columnas "después" a completar |
| `03_analisis_isolation_forest.md` | Diagnóstico de IsolationForest |
| `04_analisis_lstm_autoencoder.md` | Diagnóstico del autoencoder LSTM |
| `05_analisis_hibrido.md` | Combinación, decaimiento, regla de piso, baseline personal |
| `06_tercer_modelo_alternativas.md` | Alternativas evaluadas y recomendación |
| `07_reentrenamiento.md` | Revisión del pipeline automático (RF-20/21) |
| `08_datasets_reales.md` | Cómo conseguir métricas con ataques reales |
| `09_ideas_y_riesgos.md` | Ideas sueltas y riesgos |
| `10_plan_goal.md` | Prompt `/goal` listo para pegar |

## Conclusión en cinco líneas

1. **IsolationForest está bien planteado** para el dominio CLUE; tiene defectos corregibles (zona horaria, scaler, país como interruptor, corte temporal dinámico) pero es el que sostiene la detección.
2. **El LSTM no cumple su función:** no usa el orden de los eventos, depende del país y del volumen, y sin país rinde cerca del azar. Promediarlo con ISO baja el AUC.
3. **Tercer modelo recomendado:** un perfil de identidad por usuario (cadena de Markov sobre tipos de evento y hora, verosimilitud contra el propio historial). Ataca la sustitución de cuenta, donde todo falla, es explicable y barato. Conviene evaluarlo como **reemplazo** del LSTM, no como suma.
4. **Con la regla "nada sintético", hoy no existe ninguna ROC/recall válida**: todas salen de escenarios inyectados. Mejorar "las métricas" exige primero tener etiquetas reales: OpTC ampliado (red team humano, ~40 hosts atacados) es el camino inmediato; RUU y TWOS, a mediano plazo.
5. **El reentrenamiento automático tiene problemas concretos**: probablemente no entra en 16 GB (no activa `PFI_LOW_MEM`), reescribe los notebooks versionados, su gate se apoya en escenarios sintéticos y se bloquea con cualquier dato nuevo.
