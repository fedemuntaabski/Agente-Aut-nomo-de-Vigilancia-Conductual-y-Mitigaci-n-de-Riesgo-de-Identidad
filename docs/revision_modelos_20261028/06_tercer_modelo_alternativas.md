# Tercer modelo: alternativas evaluadas

## Criterios (en orden de peso, derivados de CLAUDE.md)

1. Cubre un hueco real de los dos actuales (hoy: sustitución de cuenta y orden de eventos).
2. Explicable (XAI es objetivo de evaluación del PFI).
3. No supervisado o con etiquetas reales (nunca entrenado con ataques sintéticos).
4. Sin dependencias nuevas o mínimas; in-process en la API.
5. Evaluable con datos reales disponibles o conseguibles.
6. Funciona con poco historial o degrada de forma explícita.

## Alternativas

| # | modelo | hueco que cubre | explicable | dependencias | datos para evaluarlo | riesgos | puntaje [I] |
|---|---|---|---|---|---|---|---|
| 1 | **Perfil de identidad por usuario: cadena de Markov de orden 1-2 sobre tipos de evento (+ franja horaria), suavizado de Laplace, score = −log-verosimilitud media de la ventana contra el propio historial, normalizado a percentil por usuario** | Sustitución de cuenta / masquerade; orden real de eventos | Sí: "transiciones A→B que este usuario casi nunca hace" | ninguna (numpy) | OpTC (cuenta comprometida, RDP con `sysadmin`), RUU, TWOS | Necesita historial mínimo; usuarios muy repetitivos dan verosimilitud alta siempre | **alto** |
| 1b | Variante: clasificador "¿es este uid?" (multiclase sobre ventanas, p. ej. regresión logística sobre n-gramas) | Mismo | Medio (coeficientes por n-grama) | scikit-learn (ya instalado) | ídem | Escala con nº de usuarios; reentrenar al sumar usuarios | medio-alto |
| 2 | ECOD / COPOD / HBOS sobre el agregado diario | Colas extremas por feature | Sí, por feature | `pyod` (nueva) o ~30 líneas numpy (ECOD) | CLUE FPR, OpTC | Redundante con ISO (mismo espacio) | medio (útil como baseline) |
| 3 | Baseline robusto por grupo de pares (clustering de usuarios, mediana/MAD del grupo) | Usuarios inmaduros; sesgo RMS | Sí | scikit-learn | CLUE FPR, OpTC | CLUE sin roles; clusters inestables; IAM real no integrado | medio |
| 4 | Autoencoder denso o VAE sobre agregados | — | No | TF (ya) | — | Mismo espacio que ISO y más opaco | bajo |
| 5 | LSTM/Transformer de predicción del próximo evento | Orden | Bajo (atención ayuda poco) | TF | OpTC, RUU | Costo, no determinismo; tiene que ganarle a 1 | medio-bajo |
| 6 | Modelo de grafo usuario-recurso (rareza de acceso a recurso/host nuevo) | Movimiento lateral, acceso a recursos raros | Sí | ninguna | OpTC (RDP a 0974/0005, share de red) | CLUE seudonimiza recursos; el contrato del evento no trae recurso | medio (solo dominio host) |
| 7 | Supervisado (gradient boosting) | — | Medio (SHAP) | — | Requiere etiquetas reales en volumen | No las hay | no aplica hoy |

## Recomendación

**Medido (28/10):** Markov en `12_resultados_markov.md`, ECOD en `13_ecod_y_umbral_movil.md`. ECOD resultó redundante con ISO; Markov es el único que aporta en otro eje.


**Modelo 1 (Markov por usuario)**, evaluado como **reemplazo** del LSTM (decisión P-04, delegada por el autor el 28/10).

### ¿Sumar o reemplazar? Por qué reemplazar

| criterio | sumar (ISO + LSTM + Markov) | reemplazar (ISO + Markov) |
|---|---|---|
| Ordenamiento | El promedio con un componente casi aleatorio ya baja el AUC (S3 0,80 vs ISO 0,90 [V]); un tercero agrega más dilución salvo combinación por máximo | Dos componentes con roles distintos (volumen/horario vs estilo/orden) |
| Explicabilidad | Tres explicaciones, una de ellas inexistente (LSTM sin XAI) | Las dos explicables |
| Costo en la API | TF + Redis para chunks + matriz Markov | Sin TensorFlow en el camino de scoring (si se retira del todo) |
| Cold start | Sigue el salto del chunk 50 | Markov da señal desde pocas transiciones |
| Riesgo | Más parámetros de combinación que calibrar sin etiquetas | Perder lo poco que el LSTM aporta (país, ya reemplazable por regla explícita P-10) |

Condición: se reemplaza **solo si gana en datos reales** (OpTC DEV) y no empeora la FPR en CLUE; el LSTM queda en el código detrás de flag. Sumar solo se reconsidera si las mediciones muestran que LSTM y Markov detectan positivos distintos (Jaccard bajo entre sus alertas en OpTC) y una combinación por máximo mejora recall sin pasar la FPR objetivo.

Ventajas del modelo 1:

- Ataca exactamente lo que falla (S1 0,58-0,68 y LSTM sin orden).
- La explicación es nativa: top transiciones con menor probabilidad, comparable al top-3 de features de ISO.
- Es barato en la API: una matriz de transición por uid en Redis (44 tipos → 44×44 conteos, o disperso), actualización incremental como el Welford actual. Encaja en PDP sin cambiar el contrato del evento (usa `type` y `time`, que ya llegan).
- Control obligatorio: compararlo contra un **baseline sin orden** (distribución de tipos del usuario, divergencia KL) para demostrar que el orden aporta; si no aporta, la conclusión también es útil.

**Modelo 2 (ECOD)** como baseline barato de comparación de ISO, sin dependencia nueva (implementación numpy).

**Modelo 6** queda como idea para el dominio host si se avanza con OpTC (requeriría sumar el recurso/host destino al contrato, cambio frágil: coordinar con el pipeline, regla 8 de CLAUDE.md).

## Cómo se evaluaría (sin sintéticos)

1. OpTC ampliado: positivos = host-día/host-hora con actividad del ground truth; negativos = resto. ROC-AUC, recall a FPR fija (5 %), tiempo a la primera alerta. IC bootstrap por host.
2. RUU/TWOS si se consiguen: sesiones masquerader reales vs sesiones propias.
3. CLUE: solo FPR proxy y carga de alertas; S1 como sensibilidad rotulada.
4. Ablación: Markov con y sin franja horaria; orden 1 vs 2; vs baseline sin orden.

## Dónde viviría (PEP/PDP)

Del lado **API (PDP)**: nuevo servicio análogo a `lstm_service.py`, estado por uid en `UserScoringState`. El agente no cambia. El frontend solo mostraría su explicación si la API la expone.
