# Autoencoder LSTM: ¿está bien planteado?

**Veredicto: no cumple su función.** Se incorporó para capturar patrones temporales en secuencias, y la evidencia dice que no usa el orden, que su señal es casi toda país y volumen, y que sin país rinde cerca del azar.

## Evidencia

| # | hallazgo | evidencia |
|---|---|---|
| L-1 | Permutar los 50 pasos no cambia el ranking: Spearman 0,989 (con y sin país) | [V] `sesion_higiene_pipeline_20261006.md` 5a |
| L-2 | `country_changed` explica ~72 % del error de reconstrucción (binaria con desvío 0,021 → escala a ~47) | [V] `diagnostico_entrenamiento_modelos.md` §D.4, §D.6 |
| L-3 | Riesgo LSTM por usuario correlaciona −0,68 con log del volumen | [V] §D.7 |
| L-4 | Sin país: ROC-AUC 0,52-0,63 en todos los escenarios | [V] `informe_final_modelos.md` Tabla 5.1 |
| L-5 | Split aleatorio por usuario: in-sample para 47/57 víctimas HOLDOUT | [V] `auditoria_notebooks_20261023.md` #3 |
| L-6 | Scaler ajustado con test: 147 predicciones binarias cambian | [V] `fuga_scaler_lstm.json` |
| L-7 | Chunks de 50 sin solape ni warm-up: 19,6 % de usuarios nunca recibe señal; salto 100/0 → 50/50 al cerrar el primero | [V] `lstm_chunk1_timing_20260927.md` |
| L-8 | Sin determinismo (`enable_op_determinism` no activo en v1) | [V por lectura] Fase5:0 |
| L-9 | En OpTC casi todos los usuarios de volumen alto caen en 35-37 de riesgo LSTM | [V] `piloto_optc_20261023.md` |
| L-10 | Sin explicabilidad propia (RNF-11 parcial) | CLAUDE.md |

## Por qué pasa [I]

- **Objetivo de reconstrucción:** un autoencoder minimiza el error de reconstruir *toda* la secuencia; las variables continuas suaves (seno/coseno de hora) se reconstruyen fácil y la binaria rara (cambio de país) domina el error. No hay ninguna presión para aprender transiciones.
- **`RepeatVector(50)` + estado comprimido:** el decoder reconstruye a partir de un resumen; con tipos de evento muy repetitivos el resumen es "qué tipos hay", no "en qué orden".
- **Ventana fija de 50 sin solape:** mezcla minutos y días según la actividad del usuario; la "secuencia" no tiene una escala temporal consistente.

## Opciones

| opción | qué cambia | costo | expectativa |
|---|---|---|---|
| A. Reemplazar por modelo de transiciones por usuario (Markov) | ver `06_tercer_modelo_alternativas.md` | bajo | usa el orden por construcción; explicable |
| B. Rediseñar el LSTM: predicción del próximo evento (no reconstrucción), sin país, split temporal, ventanas solapadas | Fase3/Fase5 detrás de flag | medio-alto | puede capturar orden, pero sigue opaco y hay que demostrar que gana a A |
| C. Mantenerlo solo como piso (no en el promedio) | `combine_weighted_average` | bajo | probado: gana ordenamiento, pierde recall operativo (`sesion_score_iso_piso_lstm_20261007.md`) |
| D. Dejar como está | — | — | statu quo documentado |

**Recomendación:** A como candidato principal; B solo si A no supera al LSTM en datos reales. Comparar siempre contra un baseline trivial (frecuencia de tipos sin orden) para demostrar que el orden aporta.
