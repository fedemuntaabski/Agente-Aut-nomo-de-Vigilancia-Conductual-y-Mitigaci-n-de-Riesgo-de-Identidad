# Correlación risk_score_iso vs lstm_risk_user (nivel score, 2026-08-26)

Diagnóstico puntual, sin cambios de código. Cierra el gap de evidencia dejado en `docs/general/diagnostico_arquitectura_general_20260826.md` §4: nunca se había medido correlación entre `risk_score_iso` y `lstm_risk_user` a nivel de score final (distinto de la correlación de *features* ya medida en sesión 48).

## Corrección de scope

El gap original apuntaba a "los mismos parquets ya usados en `hallazgos_api_2.md`". Verificado por lectura directa: **no** son `scripts/models/isoforest_test_results.parquet`/`lstm_test_results.parquet` (grano distinto — iso agregado diario `uid+date`, lstm por-secuencia sin fecha — y solo 15 uids en común, insuficiente). Los parquets reales usados en el sweep de `hallazgos_api_2.md` §4 son `data/processed/score_hibrido/isoforest_risk_full.parquet` (61283 filas, 908 uids) y `lstm_risk_full.parquet` (169737 filas, 234 uids) — comparten **234 uids**, los mismos "usuarios de cobertura completa" ya validados en Fase6 (`assert n_completa == 234`). Se usaron estos.

## Método

- **Cobertura completa** = intersección de uids entre ambos parquets → 234 (confirmado, coincide con el assert de Fase6).
- **`risk_score_iso` por uid** = media de `risk_score` (columna ya persistida, percentil pre-decaimiento) sobre todas las filas día-nivel de ese uid. Mismo criterio "pre-decaimiento" que el sweep de `hallazgos_api_2.md`.
- **`lstm_risk_user` por uid** = `to_risk_percentile(mean(reconstruction_error) por uid, lstm_user_mean_error_train_reference.pkl, higher_is_riskier=True)`, vía `scripts/_score_common.py` — replica exactamente `compute_lstm_user_risk` de `api/app/scoring/lstm_service.py`, no una aproximación nueva.
- Granularidad: **uid-level** (n=234, un punto por usuario). Se descartó join día-a-día (broadcast del `lstm_risk_user` fijo sobre cada fila diaria de iso) como análisis primario porque infla el n con pseudo-réplicas (mismo valor LSTM repetido ~257 veces por uid en promedio) — no son muestras independientes. Se calculó igual como contraste secundario (ver abajo), no como evidencia principal.

## Resultado

| Nivel | n | Pearson r | p (Pearson) | Spearman ρ | p (Spearman) |
|---|---|---|---|---|---|
| **uid (primario)** | **234** | **-0.2010** | **0.0020** | **-0.1999** | **0.0021** |
| día (contraste, pseudo-replicado) | 60022 | -0.1735 | ~0 | -0.2049 | ~0 |

Ambos niveles coinciden en signo y magnitud (~-0.17 a -0.20), lo que descarta que el resultado uid-level sea artefacto del n chico.

Gráfico: `reports/correlacion_iso_lstm/scatter_iso_vs_lstm.png` (scatter + histograma 2D, 234 uids). Nube difusa, sin patrón lineal claro y sin estructura no lineal visible — el histograma 2D no muestra ningún cluster o curva que Pearson/Spearman estén dejando pasar.

## Interpretación

Correlación **débil y negativa**, estadísticamente significativa (p<0.01, n=234) pero de magnitud chica (R²≈4%). Lectura:

- **No hay redundancia** entre los dos modelos — si `risk_score_iso` y `lstm_risk_user` fueran redundantes, se esperaría correlación positiva moderada/alta. El signo negativo (débil) va en la dirección opuesta a "miden lo mismo".
- **No alcanza para afirmar complementariedad fuerte** tampoco — una correlación negativa débil no es evidencia de que los modelos capturen sistemáticamente riesgos distintos, solo de que no covarían de forma redundante. Con R²≈4%, ~96% de la varianza de un score no se explica linealmente por el otro — compatible con "modelos independientes" pero también con "ambos dominados por ruido/factores no medidos aquí".
- La asimetría de cobertura ya documentada en `hallazgos_api_2.md` (LSTM descarta silenciosamente eventos con `type` fuera del vocabulario de 44 tipos entrenado; IsoForest ve todo el stream) es un confusor plausible para el signo negativo — ambos modelos no ven exactamente el mismo stream de eventos por diseño, no es algo nuevo a investigar en este diagnóstico.
- **Límite de generalización**: n=234/908 uids (25.8% de la población total con cobertura iso) — el 74.2% restante nunca llega a cobertura completa (sin secuencia LSTM de 50 eventos), así que este resultado solo aplica al subconjunto de usuarios con actividad suficiente para ambos modelos. No se puede extrapolar a la población completa.

**Conclusión sin forzar**: la evidencia apoya que el ensamble no es redundante (contribución real de tener dos modelos, no doble conteo de la misma señal), pero es insuficiente para cuantificar cuánto complementan uno al otro más allá de "no covarían fuerte". No se sugiere ningún cambio a `w_iso` ni a la arquitectura híbrida a partir de este resultado — queda como hallazgo, mismo criterio que el sweep de `hallazgos_api_2.md` §4.
