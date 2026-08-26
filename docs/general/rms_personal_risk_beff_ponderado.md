# B_eff + ponderación por confiabilidad de feature — resultado (2026-08-26)

Rama `analysis/rms-personal-risk`. Continúa `docs/general/diagnostico_rms_personal_risk.md`
(sección 4, línea de trabajo prioritaria sugerida) y `docs/general/verificacion_is_anomaly_origen.md`.
Diagnóstico puro — cero archivos tocados bajo `api/`, `agent/`, `frontend/`, `scripts/`. Scripts de
análisis (`rms_beff_weighted.py`, `rms_beff_bucket_analysis.py`, `rms_beff_bucket_table.py`) viven
fuera del repo, scratchpad de sesión — mismo criterio que sesiones 45/46/48.

**Resultado en una línea**: la ponderación por confiabilidad de feature, tal como estaba planteada
en el diagnóstico previo (peso ∝ `n` del Welford **por feature**), es **matemáticamente inerte** en
el lado ISO — no un resultado débil ni sin evidencia suficiente, sino una imposibilidad estructural
demostrable, verificada tanto algebraicamente como sobre datos reales (908 uids). B_eff +
ponderación produce, dígito por dígito hasta el ruido de punto flotante, el mismo resultado que
B_eff sola.

## 1. Fórmula evaluada

Peso por feature: `w_i = min(n_i / N_MIN, 1.0)`, `N_MIN=20` (reusa
`UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS`, `hybrid_service.py` — mismo criterio de no introducir
constantes nuevas sin evidencia que ya aplica `blend_con_personal`). Combinación con B_eff, vía
trazas de la matriz de correlación poblacional `R` (generalización directa de la fórmula de sesión
48, que es el caso particular con todos los pesos en 1):

```
S_w      = Σ_i w_i · z_i²
k_eff_w  = (Σ_i w_i)² / Σ_{i,j} w_i·w_j·R_ij²
c_w      = Σ_{i,j} w_i·w_j·R_ij² / Σ_i w_i
percentil = 100 · chi2.cdf(S_w / c_w, df = k_eff_w)
```

Variante de control probada en paralelo (no como resultado principal, solo para no descartar una
sola forma funcional): `w_i ∝ sqrt((n_i-1)/2)` (ligada al error estándar relativo del estimador de
varianza vía grados de libertad chi², normalizada a `[0,1]`).

## 2. Hallazgo central — por qué la ponderación no tiene efecto (lado ISO)

`personal_baseline_service.update_personal_baseline` actualiza las 8 features ISO **atómicamente
juntas**, en una sola comprehension sobre `ISOFOREST_FEATURE_COLS`, con un único gate de
congelamiento por evento (`is_anomaly_iso or is_anomaly_lstm_user`) — no hay gate por feature.
Confirmado leyendo el código real, no solo infiriéndolo:

```python
new_iso = {c: _update_welford(state.iso[c], iso_feature_dict[c]) for c in ISOFOREST_FEATURE_COLS}
```

Consecuencia: **el `n` del Welford es siempre idéntico entre las 8 features ISO de un mismo uid, en
todo momento** — no hay ningún escenario en el código real donde una feature ISO tenga más o menos
muestras que otra. Cualquier `w_i = f(n_i)` es entonces necesariamente uniforme (`w_i = w` para
todo `i` calificante), y con `w_i` uniforme la fórmula ponderada colapsa algebraicamente a B_eff sin
ponderar, para cualquier valor de `w`:

```
Σw_i = k·w                      Σ_ij w_i w_j R_ij² = w²·Σ_ij R_ij²
k_eff_w = (k·w)² / (w²·ΣR_ij²) = k² / ΣR_ij² = k_eff        (w se cancela)
c_w     = w²·ΣR_ij² / (k·w)    = w·(ΣR_ij²/k) = w·c
S_w/c_w = (w·S) / (w·c) = S/c                                (w se cancela otra vez)
```

`chi2.cdf(S_w/c_w, df=k_eff_w) ≡ chi2.cdf(S/c, df=k_eff)` — idéntico a B_eff sola, sin importar la
forma funcional de `w_i` (lineal, sqrt, o cualquier otra), siempre que sea uniforme entre features.

**Verificación empírica sobre datos reales** (908 uids, `data/feature/isoforest_features.parquet`,
reconstrucción cronológica completa del Welford personal por uid, 59913 filas uid-día con ≥1
feature calificando): diferencia máxima entre `beff_global` y `beff_weighted` = **3.98e-13**
(variante lineal) / **2.63e-13** (variante sqrt) — ruido de punto flotante puro, no una diferencia
real. Sanity check adicional (pesos forzados a 1 debe igualar B_eff exacto): 0 fallos sobre 59913
filas.

**Esto no queda limitado al análisis de esta sesión** — es una propiedad del diseño de
`PersonalBaselineState`/`update_personal_baseline`, así que aplicaría igual si se corriera el mismo
análisis sobre el lado LSTM (mismo patrón de código, `personal_baseline_service.py:41-44`: las 8
features LSTM también se actualizan en una única comprehension con un solo gate) — no se corrió esa
verificación (fuera de alcance, ver sección 4), pero la misma prueba algebraica aplicaría sin
necesitar datos nuevos.

## 3. Tabla de impacto por bucket de madurez (lado ISO, reproducción independiente)

Reconstrucción cronológica completa del Welford personal por uid (908 uids, `is_anomaly` de
congelamiento calculado con el modelo IsoForest real —`scripts/models/isolation_forest.joblib` +
`data/feature/scaler_isoforest.pkl`— sobre **toda** la población, no solo el test set, para
reproducir fielmente el gate online real). Evaluación sobre días con etiqueta real del test set
(`is_anomaly_label=False`, holdout temporal, mismo proxy ya validado en
`verificacion_is_anomaly_origen.md`).

| madurez (días) | n filas | RMS actual | B_eff (k_eff=5.64 global) | B_eff + ponderación |
|---|---|---|---|---|
| 3-5 | 172 | 76.6 | 78.0 | 78.0 (idéntico a B_eff, ver sección 2) |
| 6-10 | 195 | 61.0 | 44.1 | 44.1 |
| 11-20 | 299 | 60.3 | 41.7 | 41.7 |
| 21-50 | 620 | 55.9 | 31.6 | 31.6 |
| 51-100 | 814 | 54.8 | 29.2 | 29.2 |
| 100+ | 9730 | 53.2 | 25.6 | 25.6 |

`k_eff` poblacional recalculado en esta sesión: **5.6365** (k=8) — consistente con el 5.64 del
diagnóstico previo (reimplementación independiente, verificación de sanidad superada antes de
confiar en el resto).

**Confirma el hallazgo del diagnóstico previo, sin corregirlo**: B_eff sola sigue sobre-corrigiendo
el bucket maduro (25.6 vs. el ~50 ideal, similar orden de magnitud al 20.2 ya documentado — la
diferencia numérica exacta entre esta reconstrucción y la del diagnóstico previo es esperable, ver
nota de metodología abajo) y sigue sin mejorar el bucket inmaduro 3-5 (78.0 vs. 76.6 sin parche,
prácticamente empeora en vez de mejorar). La ponderación, al ser inerte, no cambia ninguno de los
dos números.

**Nota de metodología**: los conteos por bucket (172/195/299/620/814/9730) difieren levemente de
los ya documentados (185/214/309/628/814/9748) — reimplementación independiente de esta sesión, con
`is_anomaly` de congelamiento calculado explícitamente contra el modelo real sobre toda la
población (el diagnóstico previo no detalla ese paso). El bucket 51-100 coincide exacto (814=814);
el resto difiere en un rango de 3-9%, consistente con ruido de reimplementación, no con una
metodología distinta de fondo — la dirección y magnitud del hallazgo (sesgo alto en 3-5,
sobre-corrección de B_eff en 100+) es la misma en ambas corridas.

## 4. Casos puntuales — no re-ejecutados, por qué

`big-maroon-lynx-radiocontroller` (caso maduro) y `digital-harlequin-possum-procuratorfiscal`
(rampa temprana) ya tienen resultado documentado para B_eff sola en sesión 48 (diff maduro
0.916440, suma rampa 16.902679). Dado que la sección 2 **demuestra algebraicamente** — y verifica
sobre 59913 filas reales a 1e-13 — que B_eff+ponderación es idéntica a B_eff sola en el lado ISO, no
se recreó el venv descartable (`C:\venv_zagg_proto`, ya no existe) ni se re-corrió
`run_regression_test.py` vía monkeypatch: el resultado sería exactamente el mismo ya documentado,
sin ninguna cifra nueva que aportar. Esto es una decisión deliberada de no invertir tiempo en
reconfirmar numéricamente algo ya probado matemáticamente, no una omisión — coherente con la
filosofía de este proyecto de no sobre-invertir en verificación redundante una vez que hay prueba
suficiente.

## 5. Alcance

Solo lado ISO — mismo límite que el diagnóstico previo (LSTM requeriría reprocesar el stream crudo
de eventos, 14.86GB, `data/clue.json`, fuera de alcance de tiempo). El argumento estructural de la
sección 2 (features actualizadas atómicamente, `n` uniforme) aplica por inspección de código
también al lado LSTM, pero **no fue verificado empíricamente ahí** — no extrapolar el resultado
numérico (solo el argumento estructural) sin correr el análisis real en LSTM.

## 6. Recomendación

1. **La ponderación por confiabilidad de feature, en la forma propuesta por el diagnóstico previo
   (peso ∝ `n` del Welford por feature), es un callejón sin salida para el lado ISO — no falta
   evidencia, hay evidencia de que no puede funcionar**, dado cómo `update_personal_baseline`
   actualiza el Welford (atómico, sin gate por feature). Esto cierra definitivamente esta línea de
   trabajo tal como estaba planteada — no tiene sentido seguir iterando sobre variantes de `w_i =
   f(n_i)` (lineal, sqrt, u otra): todas colapsan al mismo resultado por la misma razón algebraica.
2. **La pregunta de `k_eff` único global vs. por bucket sigue sin resolverse** — esta combinación no
   aporta un mecanismo que la resuelva. El problema original (bucket 3-5 con sesgo real ~79-80,
   B_eff sobre-corrigiendo el bucket 100+) queda exactamente donde lo dejó el diagnóstico previo.
3. **Si se quiere seguir esta línea, la próxima idea concreta y honestamente no probada** es un
   mecanismo de un solo escalar por madurez total (no por feature, ya que `n` es uniforme entre
   features por diseño) — an análogo a `blend_con_personal`/`w_personal` pero anidado un nivel más
   adentro (a nivel de percentil, no de score): en vez de ponderar z-scores individuales, mezclar el
   percentil calculado con un valor neutro (50) en función de la madurez total del uid. Esto es
   estructuralmente distinto de lo evaluado en esta sesión (no cae en la misma trampa algebraica,
   porque actuaría fuera del cálculo de `k_eff_w`/`S_w`) — **cero evidencia empírica todavía**,
   queda como candidata para una sesión futura, no como resultado de esta.
4. **No implementar nada de esta sesión en código real** — ni B_eff sola (ya con esa recomendación
   pendiente del diagnóstico previo) ni la ponderación (descartada acá).

## Estado final

- `git status --porcelain` sobre `api/`, `agent/`, `frontend/`, `scripts/`: sin cambios netos,
  confirmado antes y después de esta sesión.
- Scripts de análisis viven en el scratchpad de la sesión, fuera del repo — no comiteados.
- Este archivo es la única adición dentro del repo — no comiteado, queda pendiente de confirmación
  explícita del usuario, mismo criterio que los documentos previos de esta rama.
