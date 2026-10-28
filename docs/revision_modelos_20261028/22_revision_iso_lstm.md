# ¿Está bien planteado el Isolation Forest? ¿Y el LSTM? (pedido del autor, 2026-10-28)

Complementa `03_analisis_isolation_forest.md` y `04_analisis_lstm_autoencoder.md` con mediciones nuevas de este `/goal`, todas con datos reales (S1 = intercambio de historiales reales; FPR = días reales; LANL = red team real). Cifras [V] salvo marca.

## Veredicto

| modelo | ¿planteo correcto? | en una línea |
|---|---|---|
| **Isolation Forest** | **Sí, para lo que mide**, con defectos corregibles | Detecta volumen y horario raros del día frente a la población. No mide identidad (no distingue a otra persona usando la cuenta). Se conserva. |
| **Autoencoder LSTM** | **No** | Se incorporó para captar el orden de las acciones y no lo hace: su señal es país y volumen, y en sustitución de cuenta queda en el azar. Reemplazado por el perfil Markov detrás de flag (F2), sin borrarlo. |

## 1. Isolation Forest

**Lo que está bien** (sin cambios respecto de `03_`): unidad usuario-día, 8 variables interpretables con explicación por z-score, no supervisado (no hay etiquetas para entrenar), split temporal limpio, determinista.

**Mediciones nuevas:**

| hecho | cifra | fuente |
|---|---|---|
| No ve identidad: AUC en S1 (DEV, mismas filas que F1) | similar 0,534 [0,458–0,613], disímil 0,671 [0,593–0,748] | `data/sandbox/20261028/f1/lstm_vs_markov.json` |
| Sí ve volumen y horario (sensibilidad, sintético) | S2 k10 0,913, S3 0,930 | ídem |
| `risk_iso` es un percentil global contra train: ISO ≥ 70 marca el **30 %** de los días de train y el **26,5 %** de los de test, por construcción | 0,300 / 0,265 | `f1/iso_piso_fpr.json` |
| El "alto" de producción da ~5 % solo porque el híbrido **promedia** ISO con el LSTM (que casi siempre está bajo) y aplica decaimiento | alto con piso 5,1 % (test) | ídem |
| El piso por `anom_iso` (`contamination = 0,02`) explica 0,65 puntos de esa FPR en test (2,1 en train) | `alto_solo_por_piso` 0,0065 / 0,0208 | ídem |
| FPR del híbrido en personas contra cuentas automáticas | 5,12 % contra 0,0 % | `15b_usuarios_clue.md` U-3 |

**Defectos que siguen abiertos (de `03_`) y qué se hizo en este `/goal`:**

| # | defecto | estado |
|---|---|---|
| I-1 | país como interruptor dentro del modelo | sin cambio (P-10 propone regla explícita); todas las cifras de este `/goal` son sin país |
| I-2 | horas en UTC con datos de Viena | sin cambio en ISO; el Markov ya usa hora local |
| I-3 | scaler ajustado con test | corrección disponible (`PFI_SCALER_TRAIN_ONLY`) y aplicada en el reentrenamiento de sandbox de F3 (`17_` §4) |
| I-4 | corte por percentil 80 dinámico | **corregido** (R-5, corte fijo parametrizable) |
| I-5 | conteos absolutos, no transfiere de dominio | medido en LANL con variables por tasa (§3) |
| I-7 | ciego a sustitución de cuenta | cubierto por el Markov en el OR (F1, F2) |
| I-8 | umbral sin calibrar con etiquetas reales | el umbral por cuantil móvil se valida en LANL (F5) |
| nuevo | escala: percentil global + promedio con un componente débil = la FPR depende de que el otro componente sea bajo | con el flag Markov se reemplaza por máximo calibrado por nudos en días reales (F2) |

**Recomendación:** mantener ISO como detector de volumen/horario dentro de un OR con el Markov, con hora local, sin país (regla aparte) y scaler solo-train en el próximo reentrenamiento. No hace falta otro algoritmo: ECOD dio lo mismo (`13_` §1).

## 2. Autoencoder LSTM

| hecho | cifra | fuente |
|---|---|---|
| S1 similar / disímil (DEV, mismas filas) | 0,557 [0,499–0,609] / 0,584 [0,530–0,638]: el IC de similar toca el azar | `f1/lstm_vs_markov.json` |
| Markov − LSTM en S1, diferencia pareada | +0,267 [0,191; 0,345] / +0,288 [0,223; 0,352] | ídem |
| S2 k10 / S3 (sens.) | 0,584 / 0,566 | ídem |
| Permutar los 50 pasos no cambia el ranking | Spearman 0,989 | `04_` L-1 |
| ~72 % del error viene de `country_changed` | | `04_` L-2 |
| Tiempo: el LSTM es lo único que necesita TensorFlow en el scoring y en Fase5 | Fase5 1.567-2.280 s | `14_`, `07_` |

**Por qué no es el planteo correcto [I]:** un autoencoder de reconstrucción no tiene ninguna presión para aprender transiciones; la variable binaria rara (cambio de país) domina el error; la ventana fija de 50 eventos sin solape mezcla escalas temporales y deja al 19,6 % de los usuarios sin señal. Un modelo de transiciones por usuario usa el orden por construcción, se explica con las transiciones raras y no necesita GPU ni TensorFlow.

**Decisión P-04 (condicionada):** en CLUE se cumple (Markov supera al LSTM en S1 con IC sin el 0 y la FPR del pipeline baja: 4,4 % contra 5,6 %, `16_` §3). Falta la mitad de OpTC (DEV de OpTC no descargado, `21_`). Mientras tanto queda el flag; el LSTM no se borra.

## 3. En otro dominio: LANL 2015 (red team real, `18b_lanl.md`)

- **ISO con variables por tasa** (mismo algoritmo, features de autenticación) da AUC 0,79-0,81 en DEV y HOLDOUT: el planteo de ISO **transfiere** si las variables son por tasa y del dominio (I-5).
- Su debilidad es la precisión: recall 0,17-0,20 con FPR 5 %, contra 0,45-0,47 de la rareza de destino. ISO mira "un día raro frente a la población"; el red team se nota más como "algo nuevo para esta cuenta".
- El Markov, que reemplaza al LSTM, **no** detecta el red team de LANL (0,47-0,61). El reemplazo sigue justificado frente al LSTM (que en CLUE está en el azar y además depende del país), pero su alcance es la sustitución de cuenta.

**Recomendación final [I]:** ISO por tasa + Markov (identidad) + rareza de destino (novedad), combinados por OR con umbral por cuantil móvil y presupuesto por dominio. Sumar la rareza es una decisión del autor (es un componente nuevo).
