# Sesión 48 — Opciones B (CDF chi-cuadrado) y C (gating por madurez) para `_rms_percentile`, sin aplicar (2026-08-22)

Rama `feature/cu03-reentrenamiento`. Continuación de `docs/general/sesiones_46.md`, que prototipó
y evaluó **Opción A (`subtract_onetail`)** para el problema de `_rms_percentile`
(`personal_baseline_service.py:64-73`): el RMS de 7-8 z-scores no colapsa cerca de percentil 0
para comportamiento típico (mediana simulada ~66/100), y `subtract_onetail` mejoraba el caso de
historial maduro (diff 17.85→8.36, ~53%) pero **empeoraba ~2x** el caso de rampa temprana
(`total_events<20`). Esta sesión evalúa dos alternativas nuevas — **Opción B** (mapeo directo por
CDF chi-cuadrado, sin constante de recentrado calibrada aparte) y **Opción C** (gating por
madurez) — con el mismo rigor y método (Monte Carlo + `run_regression_test.py` real vía
monkeypatch en memoria). **Todo en dos scripts standalone, fuera del repo, en el scratchpad de la
sesión — nada comiteado, nada pusheado, ningún archivo de `api/`, `agent/`, `frontend/` ni
`scripts/` tocado en disco.** (Nota: `docs/general/sesiones_47.md` ya existe — de otra sesión,
tema distinto — por eso esta queda numerada 48.)

## 1. Opción B — mapeo directo por CDF chi-cuadrado

**Formulación.** Si los k z-scores son N(0,1) e independientes, `S = sum(z_i^2) = k*rms^2` sigue
`chi2(k)` exactamente — el percentil es `100 * chi2.cdf(S, df=k)`, sin necesidad de una constante
de recentrado calibrada aparte (a diferencia de `E_RMS[k]` de la Opción A). La chi-cuadrado ya es
de una sola cola por construcción (los cuadrados son ≥0), así que tampoco hace falta decidir "una
vs dos colas" como con la normal.

**¿Son independientes las 7-8 features? No** — confirmado empíricamente, no asumido. Matriz de
correlación calculada sobre datos reales pooled de los 3 uids ya extraídos para el test de
regresión (`reports/score_hibrido/regresion_fase7/*.jsonl`): 1923 muestras (uid, día) para el lado
ISO, 67532 eventos para el lado LSTM. Correlaciones fuertes encontradas: `n_events`↔`n_file_events`
(r=0.999, esperable — ambos cuentan del mismo total de eventos del día), `n_distinct_types`↔
`type_entropy` (r=0.897), `avg_hour`↔`off_hours_ratio` (r=-0.711) del lado ISO;
`type_encoded`↔`type_changed` (r=0.437), `hour_sin`↔`hour_cos` (r=0.174, más débil de lo esperado
para un par trigonométrico del mismo ángulo, pero no cero) del lado LSTM.

Grados de libertad efectivos (Satterthwaite-Welch, `k_eff = (Σλ_i)² / Σλ_i²` sobre los autovalores
de la matriz de correlación de las 7 columnas que califican para el caso maduro, excluida
`n_distinct_countries`/`country_changed` por varianza 0):

| lado | k nominal | k_eff estimado |
|---|---|---|
| ISO | 7 | **3.92** |
| LSTM | 7 | **5.97** |

**No son cercanos a k=7** — la corrección por correlación es sustancial, especialmente del lado
ISO (efectivamente ~4 features "independientes" de las 7 medidas).

**Bug encontrado y corregido durante el diagnóstico**: la aproximación de Satterthwaite-Welch NO es
`S ~ chi2(k_eff)` directo — es `S ~ c·chi2(k_eff)` con `c = k/k_eff` (matching de momentos:
`E[S]=k=c·k_eff`). Omitir el factor de escala `c` sobre-corrige sistemáticamente: probado con
Monte Carlo de z's correlacionados (`z ~ MVN(0, R_sub)`, R real, 20000 muestras), sin el factor de
escala la mediana simulada saltaba a 79-82/100 (peor que no hacer nada), con el factor de escala
aplicado corrige a 49.5/50.2 (el mejor centrado de todas las variantes probadas en esa simulación).
Ver `{scratchpad}/mc_synthetic.py` (fuera del repo) para el detalle.

### Sanity check contra sesión 46 (antes de confiar en números nuevos)

Reproducidos con el mismo harness (`run_regression_test.py` real, vía import, monkeypatch en
memoria):

| | sesión 46 (documentado) | esta sesión (re-corrida) |
|---|---|---|
| sin parche, maduro | diff=17.848694 | diff=17.848694 (exacto) |
| A subtract_onetail, maduro | diff=8.362223 | diff=8.370281 (diferencia de constante `E_RMS[7]`: sesión 46 usó 0.9518/0.9534 por lado con 200k muestras; esta sesión usó 0.9515 único con 500k muestras — diferencia de quinta cifra, no un error) |
| sin parche, rampa (5 fechas) | 2.094091 / 3.981435 / 4.629019 / 5.874053 / 1.016147 | idéntico, exacto |
| A, rampa (5 fechas) | 4.356452 / 7.016127 / 8.012594 / 10.676416 / 6.029805 | 4.354250 / 7.013788 / 8.010070 / 10.673071 / 6.026383 (misma diferencia de constante) |

Coincide dígito por dígito salvo la quinta cifra de la constante `E_RMS[k]` (esperado, no es un
bug del harness) — el resto de los números de esta sesión son confiables.

## 2. Opción C — gating por madurez

Hipótesis: el empeoramiento de A en `total_events<20` viene del ruido en z-scores individuales
(varianza Welford mal estimada con pocas muestras), no de la fórmula de agregación en sí.
Implementación (monkeypatch, no tocado en disco): por debajo de `UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS`
(=20, mismo umbral existente, sin constante nueva), usar `_rms_percentile` actual sin tocar; por
encima, aplicar la fórmula elegida (A o B).

**Control de sanidad**: con gating, las 5 fechas de rampa reprodujeron **exactamente** los diffs de
"sin parche" (2.094091/3.981435/4.629019/5.874053/1.016147, bit a bit) para ambas fórmulas base (A
y B_eff) — confirma que el gating funciona como se diseñó, y que el caso maduro no se ve afectado
(`total_events` ahí es 59242-59249, muy por encima de 20, gating no cambia nada).

## 3. Resultados completos — las 6 variantes

Caso maduro (`big-maroon-lynx-radiocontroller`, 2022-09-29, esperado=31.421232,
`FULL_HISTORY_TOLERANCE=0.5`) y caso de rampa (`digital-harlequin-possum-procuratorfiscal`, suma de
los 5 diffs documentados, `total_events<20` en las 5 fechas):

| Escenario | diff caso maduro | ¿pasa tolerancia 0.5? | suma diffs rampa (5 fechas) | vs. sin parche (17.594745) |
|---|---|---|---|---|
| Sin parche (actual) | 17.848694 | no | 17.594745 | — (referencia) |
| A — subtract_onetail | 8.370281 | no | 36.077562 | **~2.05x peor** |
| B — chi CDF (df=k=7, naive) | 3.342664 | no | 16.242296 | ligeramente mejor |
| **B — chi CDF (df=k_eff, corregido)** | **0.916440** | no (cerca) | 16.902679 | prácticamente igual |
| C — A + gating | 8.370281 (=A, control OK) | no | 17.594744 (=sin parche, exacto) | igual a sin parche |
| D — B_eff + gating | 0.916440 (=B_eff, control OK) | no (cerca) | 17.594744 (=sin parche, exacto) | igual a sin parche |

## 4. Hallazgo principal — Opción B no necesita gating para no empeorar la rampa

A diferencia de A (que ~duplica el mismatch en rampa temprana, forzando la necesidad de gating para
no empeorar ese régimen), **B (tanto naive como con df=k_eff) NO empeora la rampa temprana** — su
suma de diffs (16.24 / 16.90) es prácticamente igual, incluso levemente mejor, que no aplicar
ningún parche (17.59). El gating (D) sobre B_eff no aporta ninguna mejora medible sobre B_eff sin
gating en este dataset — los números de mature/rampa son casi idénticos entre B_eff y D.

Esto **descarta parcialmente** la hipótesis motivadora de la Opción C ("ninguna fórmula de
agregación va a rendir bien en ambos regímenes a la vez"): es cierta para la mecánica específica de
A (recentrado con una constante fija + remapeo a una cola, calibrado para el régimen asintótico,
sensible cuando los z's son ruidosos por `n` chico) pero **no es una ley general** — el mapeo CDF
chi-cuadrado, al usar la forma distribucional correcta del estadístico (suma de cuadrados), resulta
comparativamente robusto al mismo ruido de `n` chico que rompe a A. No se investigó el mecanismo
exacto de por qué A es más sensible a esto que B (fuera de alcance de esta sesión, mismo criterio
de honestidad epistémica que sesión 46) — hipótesis razonable sin confirmar: la resta de una
constante fija seguida de un remapeo normal de una cola amplifica desviaciones en las colas de una
forma que la CDF chi-cuadrado (que ya tiene la forma de cola correcta para una suma de cuadrados)
no amplifica de la misma manera.

## 5. Recomendación (sin aplicar)

**B con df=k_eff (Satterthwaite-Welch, corregido con el factor de escala) es la mejor variante
evaluada en ambos regímenes**: reduce el mismatch de historial maduro en ~95% (17.85→0.92, contra
~53% de A), y no empeora — de hecho mejora levemente — el régimen de rampa temprana, sin necesitar
gating. Si se decidiera llevar esto a código real (evaluación de negocio, no una decisión tomada
acá):

- Reemplazar `_rms_percentile(zs)` por un mapeo `100 * chi2.cdf(k*rms^2 / c, df=k_eff)`, con
  constantes `K_EFF`/`SCALE` **por lado** (iso, lstm) y por `k` (número de features calificadas) —
  a diferencia de `E_RMS[k]` de la Opción A (que resultó casi idéntico entre lados, 0.9515 vs
  0.9534, diferencia de MC noise), `k_eff` **sí difiere sustancialmente por lado** (3.92 iso vs
  5.97 lstm) — no se puede compartir una sola tabla entre iso y lstm como si fuera indistinto.
- `k_eff`/`c` estimados acá solo cubren `k=7` (el caso observado en los 3 uids disponibles del test
  de regresión) — no hay evidencia para `k=8` ni para otros valores de `k` que puedan darse con
  otros uids (p. ej. uno que sí cambió de país). Llevar esto a producción requeriría estimar
  `k_eff` para cada `k` posible (1-8), con una población más amplia que los 3 uids ya extraídos acá
  (mismo criterio de "Configuración: fija vs runtime" de `CLAUDE.md`: cambios a parámetros de
  negocio requieren evidencia documentada — esta sesión es evidencia parcial, no completa).
- Ninguna variante (ni siquiera B_eff) entra dentro de `FULL_HISTORY_TOLERANCE=0.5` — el residuo de
  0.92 puntos sigue clasificado `[MISMATCH]`. Coherente con sesiones_45.md: parte del diff original
  no viene del blend en sí sino del arrastre acumulado de `hybrid_anchor` a través de todo el
  historial — ninguna fórmula de agregación de `_rms_percentile` puede cerrar esa parte del
  residuo.
- Gating (Opción C) **no es necesario si se elige B** — solo tendría sentido si se eligiera A.

## Estado final

- `git status --porcelain` sobre `api/`, `agent/`, `frontend/`, `scripts/`: idéntico antes y
  después de esta sesión (limpio) — ningún archivo de producción con cambios netos.
- Scripts (`mc_synthetic.py`, `regression_variants_runner.py`) viven en el scratchpad de la sesión,
  fuera del repo — no comiteados ni dejados en `scripts/`.
- Venv descartable reusado de sesión 46 (`C:\venv_zagg_proto`) — seguía presente, no se recreó.
- Este archivo (`docs/general/sesiones_48.md`) es la única adición dentro del repo — **no
  comiteado, queda pendiente de confirmación explícita del usuario.**
- Sin veredicto sobre si aplicar B — decisión que queda para el usuario, con el trade-off ya
  cuantificado arriba.
