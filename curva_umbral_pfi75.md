# Curva umbral: sensibilidad vs. alertas normales (PFI 75)

Script: `scripts/analysis/curva_umbral.py`. Insumos: CSV de `reports/validacion_escenarios/` (sin re-correr el replay). Salidas: `reports/validacion_escenarios/curva_umbral.csv` y `curva_umbral.png`. No se modificó código de producción ni configuración.

## Verificado (calculado de los CSV / parquets)

**Detección atribuible** = `score_max >= t` y `score_previo < t`, sobre 15 uids por escenario (cada uid = 6,7 pp).

| t | E1 | E2 | E3 | E4 |
|---|---|---|---|---|
| 40 | 6,7 | 6,7 | 6,7 | 6,7 |
| 50 | 13,3 | 20,0 | 13,3 | 20,0 |
| 55 | 20,0 | 26,7 | 26,7 | 33,3 |
| 60 | 20,0 | 26,7 | 13,3 | 26,7 |
| 65 | 13,3 | 20,0 | 13,3 | 26,7 |
| 70 | 6,7 | 6,7 | 0,0 | 13,3 |
| 80 | 0,0 | 6,7 | 0,0 | 6,7 |
| 90 | 0,0 | 0,0 | 0,0 | 0,0 |

(Valores en %; todos los pasos de 5 en `curva_umbral.csv`.)

- El máximo atribuible en toda la curva es 33,3 % (E4, t=55). Nunca supera 1/3 de los uids.
- `score_previo` ya es ≥ t en 93,3 % de los uids a t=40, 46,7 % a t=60 y 13,3 % (2 uids: 77,4 y 85,0) a t=70. La mediana de `score_previo` es 59,0 (los 15 valores van de 38,2 a 85,0).
- `score_max` mediano por escenario: E1 64,4 · E2 64,3 · E3 63,7 · E4 65,8 — todos por debajo de 70.
- Cuando se mide solo "score_max ≥ t" (sin exigir previo < t), a t=70 detectan 20,0 % (E1), 20,0 % (E2), 13,3 % (E3), 26,7 % (E4); a t=90, 0 % en todos.
- **Tasa base (días normales, test ≥ 2021-08-02, n=650 uid-días)**: nivel ≥ alto = 16,8 % (109/650); por cobertura: completa 14,6 % (81/553), parcial 28,9 % (28/97). Nivel crítico = 0 % (t=90). Estos dos puntos (t≈70 y t≈90) son los únicos disponibles.
- **Qué falta para la curva de tasa base completa**: `dias_normales.csv` solo trae `nivel`, `cobertura`, `en_aprendizaje` y `rank`; **no trae el score numérico de cierre de día** (`risk_score_hibrido`). Obtenerlo exige re-correr el replay (fuera de alcance). Por eso la tasa base no se grafica como curva, solo como dos puntos.
- **País**: en `clean_valid_*.parquet`, 8.490.037 de 8.494.589 eventos (**99,946 %**) tienen `location_country = "unknown"`; 0 nulos y 0 vacíos. Solo 4.552 eventos tienen un país real.
- `country_changed` es una de las features del modelo (`api/app/scoring/features.py:21`), y el default de `location_country()` es `"unknown"` (l.34).

## Inferido (no medido directamente)

- La tasa base a t=70 es una cota superior del "score ≥ 70": `regla_piso` (`nivel_minimo = alto`) puede subir un día a nivel alto con score < 70, y `dias_normales.csv` no permite separarlos. La curva de detección sí usa score numérico, así que ambos puntos no son estrictamente comparables.
- Compromiso observado: bajar t aumenta la proporción de inyecciones que cruzan el umbral, pero a t ≤ 55 la mayoría de los uids ya parten por encima de t (`previo_ya` 60–93 %), de modo que la detección "atribuible" cae. Subir t a ≥ 75 deja la tasa base y la detección atribuible cerca de cero. La zona de mayor atribución (t≈55–65) es donde `score_previo` ya está alto para muchos uids; el costo en alertas normales en ese rango no se puede calcular con los insumos actuales.
- Hipótesis del informe anterior sobre el país: consistente con el 99,946 % de `unknown`. Dado que casi todo el dataset tiene país `unknown`, `country_changed` es casi siempre 0 en entrenamiento, y es razonable que E3 (cambio de país) se detecte poco; no se verificó el efecto sobre la distribución de `country_changed` ni sobre los modelos.
- Con n=15 por escenario y 2 uids ya en alto antes de inyectar, las diferencias de un uid (6,7 pp) no son estadísticamente concluyentes.
