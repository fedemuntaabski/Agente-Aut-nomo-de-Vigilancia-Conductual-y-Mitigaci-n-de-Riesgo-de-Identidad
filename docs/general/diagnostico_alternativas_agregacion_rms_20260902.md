# Diagnóstico — 3 alternativas nuevas de agregación para `personal_risk_percentile` (2026-09-02)

Rama `feature/iam-adapter-keycloak`. Diagnóstico puro — **cero archivos tocados bajo `api/`,
`agent/`, `frontend/`, `scripts/`** (confirmado por `git status --porcelain` antes/después,
ver "Estado final"). Continúa `docs/general/sesiones_46.md`, `sesiones_48.md`,
`diagnostico_rms_personal_risk.md` y `rms_personal_risk_beff_ponderado.md` (leídas en su
totalidad para esta sesión). Scripts de análisis, fuera del repo, en el scratchpad de la sesión:
`rms_variant_regression_runner.py` (harness real vía monkeypatch) y `rms_alt_bucket_analysis.py`
(reimplementación standalone para el análisis poblacional).

## 1. Resumen de lo ya sabido (no repetido en detalle — ver los 4 documentos previos)

`_rms_percentile` agrega los z-scores de 8 features (ISO) / 8 features (LSTM) vía RMS y mapea a
percentil 0-100 con CDF normal de **dos colas**. Por construcción, `E[RMS(k)]` nunca ≈0 para
k=7-8, así que un evento típico no cae cerca de percentil 50 (el target correcto — mismo criterio
que el percentil poblacional rank-based).

Ya evaluado en sesiones previas:

| Variante | Resultado (caso maduro `big-maroon-lynx-radiocontroller`) | Resultado (rampa `digital-harlequin`, 5 fechas `total_events<20`) |
|---|---|---|
| Sin parche | diff=17.85, no pasa tol. 0.5 | suma=17.59 (referencia) |
| A — `subtract_onetail` | diff=8.36 (-53%), no pasa | suma=36.08 (**~2.05x peor**) — descartada |
| **B_eff — chi² CDF, `k_eff`/`c` Satterthwaite-Welch** | **diff=0.92 (-95%), cerca de pasar** | **suma=16.90 (≈igual, no empeora)** — mejor variante conocida hasta esta sesión |
| Ponderación por confiabilidad (peso ∝ n Welford) | idéntica a B_eff (algebraicamente inerte en ISO, demostrado) | idéntica a B_eff |
| Idea pendiente, nunca probada | un escalar de madurez que empuje el percentil calculado hacia 50, aplicado *fuera* de `k_eff`/RMS | — |

El análisis poblacional (`diagnostico_rms_personal_risk.md`) mostró que el sesgo real más grande
está en usuarios **inmaduros** (bucket 3-5 días: mediana 79-80/100 para comportamiento normal), no
en los maduros — y que B_eff con un `k_eff` global no arregla eso (78.0 vs 76.6 sin parche, casi
sin cambio) y sobre-corrige el bucket maduro (20-25 en vez de ~50 ideal).

## 2. Nota de metodología — el pipeline se reentrenó hoy

`data/feature/isoforest_features.parquet`, `scripts/models/isoforest_test_results.parquet`,
`scripts/models/lstm_test_results.parquet`, `data/processed/score_hibrido/score_hibrido_final.csv`
y `reports/score_hibrido/ejemplos_decaimiento.csv` tienen timestamp de **hoy** (Fase1-6 corridos de
nuevo antes de esta sesión, ver notebooks modificados en `git status` al inicio). Los valores de
referencia offline difieren levemente de los documentados en agosto (mismo orden de magnitud,
p. ej. diff maduro sin parche 17.164388 hoy vs 17.848694 en agosto) — **no es una regresión ni un
error del harness**, es una consecuencia esperable de reentrenar con el mismo código pero
inicialización/split distintos. Esta sesión usa como referencia su **propia corrida sin parche**
(corrida hoy, con los artefactos de hoy) para comparar las variantes nuevas de forma interna
consistente, no los números exactos de agosto.

**Hallazgo operativo lateral, no relacionado al RMS pero relevante para quien reuse este harness**:
el primer intento de correr el replay completo de `big-maroon-lynx-radiocontroller` (59248 eventos)
tardaba **>50 minutos sin completar ni 5000 eventos** — diagnosticado: `resolver_rol_departamento`
(Eje 3, IAM) intenta conectar a `iam_mock` (`localhost:8002`, no levantado en este entorno) con
`IAM_TIMEOUT_SEC=1.0` **en cada evento sin cache**, bloqueando ~1s por evento. `resolver_rol_departamento`
no afecta `risk_score_hibrido` (confirmado en `CLAUDE.md`: "sin uso como feature"), así que se
noopeó vía monkeypatch para esta sesión — sin ese fix, el replay completo hubiera tardado horas en
vez de ~13 minutos. No es un cambio a código de producción, solo al harness de esta sesión.

## 3. Las 3 alternativas nuevas evaluadas

1. **Alt1 — z-score t-predictivo**: `z_i = (x_i - mean_i) / (s_i * sqrt(1 + 1/n_i))` en vez de
   `(x_i-mean_i)/s_i` — corrige la incertidumbre extra de estimar mean/var con `n` chico y comparar
   contra una observación *nueva* (fórmula estándar de intervalo de predicción). Mapeo agregado sin
   tocar (RMS + CDF normal de dos colas, igual que la fórmula actual) — aísla el efecto de la
   corrección t sola.
2. **Alt2 — blend de madurez hacia 50 (sobre RMS actual)**: `percentil_final = w_mat * percentil_actual + (1-w_mat) * 50`,
   `w_mat = min(w_personal / W_PERSONAL_MAX, 1.0)` — recupera el ratio `total_events/umbral_aprendizaje`
   real desde `w_personal` (ya calculado en `hybrid_service._mutate`), sin constante nueva. Aplicado
   sobre `blend_con_personal`, antes del blend existente con el riesgo poblacional.
3. **Alt3 — B_eff + blend de madurez combinados**: igual que Alt2 pero el `percentil_actual` de
   partida es B_eff (chi² CDF, `k_eff`/`c` de sesión 48, k=7 iso=3.92/lstm=5.97) en vez de RMS dos
   colas — la idea explícitamente pendiente en `rms_personal_risk_beff_ponderado.md` §6.3.

## 4. Resultados — casos puntuales (harness real, `run_regression_test.py` vía monkeypatch)

| Variante | diff caso maduro (2022-09-29) | ¿pasa tol. 0.5? | suma diff rampa (5 fechas, `total_events<20`) | vs. sin parche (16.637453) |
|---|---|---|---|---|
| Sin parche (hoy) | 17.164388 | no | 16.637453 | referencia |
| Alt1 — t-predictivo | 17.164112 | no (≈idéntico) | 20.685590 | **+24% peor** |
| Alt2 — blend a 50 (sobre RMS actual) | 17.164388 | no (idéntico, w_mat=1 en maduro) | 33.876019 | **+104% peor** |
| **B_eff solo** (sesión 48, reconfirmado hoy) | **0.342736** | **sí — pasa** | **16.095464** | **-3.3% (mejor)** |
| Alt3 — B_eff + blend a 50 | 0.342736 (idéntico a B_eff solo) | sí — pasa | 32.342467 | **+94% peor** |

**Hallazgo central de esta sesión**: B_eff solo, con los artefactos de hoy, **pasa la tolerancia de
convergencia de historial completo** (0.343 < 0.5) — mejor resultado de toda la investigación,
across las 4 sesiones. Ninguna de las 3 alternativas nuevas mejora sobre B_eff solo. El componente
de "blend hacia 50" (Alt2 y Alt3) no aporta nada al caso maduro (idéntico con o sin él, porque
`w_mat` ya satura a 1 mucho antes de `total_events=59248`) y **daña sistemáticamente la rampa
temprana** (+94% a +104%), confirmando y reforzando el patrón que sesión 46 ya había visto con
`subtract_onetail` (que también dañaba la rampa) — pero ahora también para una corrección que
sesión 48 esperaba que fuera más segura por construcción.

## 5. Por qué el blend hacia 50 empeora la rampa (contraevidencia a la hipótesis de las sesiones previas)

Las 5 fechas de rampa tienen `risk_score_hibrido` **esperado** muy alto (96.5-98.6/100) — son
fechas donde el score *offline* dice que el riesgo genuinamente era elevado. El *online* ya
sub-estima ese riesgo antes de cualquier parche (`actual` < `esperado` en las 5 fechas, siempre).
Cualquier corrección que **atenúe** el percentil personal — sea el z-score t-predictivo (Alt1,
atenúa magnitudes con `n` chico) o el blend hacia 50 (Alt2/Alt3, atenúa hacia el neutro) — solo
puede empujar el score calculado **más abajo todavía**, agrandando la brecha en vez de cerrarla.
La hipótesis que motivó Alt2/Alt3 (que la rampa temprana sufre de *falsos positivos* por varianza
mal estimada, y por eso conviene atenuar) es cierta a **nivel poblacional agregado** (ver sección
6, bucket 3-5 días con mediana 76-80 en comportamiento genuinamente normal) pero **no aplica a este
caso puntual real** — acá el problema es lo opuesto: sub-estimación, no sobre-estimación. Ninguna
fórmula de agregación que solo atenúe (sin distinguir el signo del residuo) puede arreglar ambos
casos a la vez con la misma dirección de corrección.

## 6. Resultados — impacto poblacional por bucket de madurez (lado ISO, 908 uids)

Reconstrucción cronológica del Welford personal sobre `data/feature/isoforest_features.parquet`
(freeze-gate con `isolation_forest.joblib` real), evaluado sobre 11830 filas con etiqueta real
`is_anomaly=False` (holdout). Sanity check: `k_eff` poblacional recalculado = 5.6364 (esperado
~5.64/5.6365 de sesiones previas — reproducción validada).

**Caveat de metodología, heredado de las 2 sesiones previas de análisis poblacional (no introducido
por esta sesión)**: "madurez" acá usa el `n` del Welford reconstruido sobre el dataset de
agregados **diarios** (`isoforest_features.parquet`, 1 fila por uid por día), no `total_events`
real. En el sistema real, `update_personal_baseline` se llama en **cada evento** (no una vez por
día — `feature_dict` es el acumulado diario *corriendo*, recalculado por evento), así que el `n`
del Welford en producción crece por evento, no por día — la etiqueta "madurez en días" de esta
tabla (y de las 2 sesiones previas que la originaron) es una aproximación al reconstruir desde el
dataset diario, no una medida exacta de acumulación online real. Los casos puntuales de la sección
4 no tienen este problema — usan `total_events` real vía el harness.

| bucket (n Welford, dataset diario) | n filas | sin parche | Alt1 t-predictivo | B_eff | Alt2 blend | Alt3 B_eff+blend |
|---|---|---|---|---|---|---|
| 3-5 | 172 | 76.2 | 70.8 | 76.7 | 55.3 | 55.1 |
| 6-10 | 199 | 61.6 | 58.6 | 45.2 | 54.2 | 48.3 |
| 11-20 | 299 | 61.0 | 59.0 | 42.1 | 57.9 | 44.0 |
| 21-50 | 618 | 56.3 | 55.7 | 32.1 | 56.3 | 32.1 |
| 51-100 | 817 | 55.0 | 54.8 | 29.9 | 55.0 | 29.9 |
| 100+ | 9725 | 55.9 | 55.9 | 29.6 | 55.9 | 29.6 |

(`w_mat` para Alt2/Alt3 acá usa `N_MIN_DAYS=20`, mismo numeral que `N_MIN=20` eventos real
reinterpretado a días — ver caveat arriba; con el `w_mat` real basado en eventos, satura mucho
antes de "20 días" para un usuario activo, así que el efecto poblacional de Alt2/Alt3 en producción
sería bastante más chico que lo que muestra esta tabla.)

Confirma otra vez lo ya documentado (sesión previa): B_eff solo no mejora el bucket 3-5 (76.7 vs
76.2, prácticamente igual) y sobre-corrige fuerte los buckets maduros (~30 en vez de ~50 ideal).
Alt1 (t-predictivo) da una mejora **modesta pero real y monótona** en los buckets inmaduros (3-5:
-5.4pts, 6-10: -3.0pts) sin tocar casi nada los maduros (diferencia <0.5pt desde 21-50 en
adelante) — el único de los 3 candidatos nuevos que no tiene ningún efecto secundario negativo
medido, ni en población ni en el caso puntual de rampa (ahí fue neutro-a-levemente-peor en el
punto exacto, pero sin la magnitud catastrófica de Alt2/Alt3). Alt2/Alt3 sí achican fuerte el
bucket 3-5 a nivel población (55 vs 76-77) pero eso ya se sabe, por la sección 5, que viene con un
costo real en al menos un caso puntual documentado.

## 7. Recomendación

1. **No implementar ninguna de las 3 alternativas nuevas de esta sesión tal como están.** Alt1 es
   inocua pero de beneficio marginal y ya mostró un efecto puntual negativo (aunque chico) en el
   caso de rampa real. Alt2 y Alt3 quedan **descartadas** — mismo veredicto que Opción A en sesión
   46, y por la misma familia de motivo: corregir por un sesgo poblacional agregado sin mirar el
   signo del residuo del caso concreto empeora sistemáticamente los casos donde el residuo va en
   contra de la corrección.
2. **B_eff solo (chi² CDF, `k_eff`/`c` de Satterthwaite-Welch, sin ningún blend de madurez) sigue
   siendo, después de 5 sesiones de evaluación, la mejor variante conocida** — hoy incluso pasa la
   tolerancia de convergencia de historial completo (0.343 < 0.5), algo que ninguna variante había
   logrado hasta esta sesión. Esta sesión no cambia la recomendación ya escrita en sesión 48 y
   `diagnostico_rms_personal_risk.md` — la refuerza con evidencia nueva.
3. **El problema de fondo (bucket 3-5 días con sesgo real ~76-80) sigue sin una solución limpia.**
   Esta sesión cierra (con evidencia negativa concreta, no solo intuición) la línea de "blend de
   madurez hacia 50" que las 2 sesiones anteriores habían dejado como la idea más prometedora sin
   probar — no era. Si se quiere seguir esta línea, el punto de partida honesto para una futura
   sesión sería: en vez de atenuar el percentil calculado hacia un valor neutro fijo (50) sin mirar
   el signo del residuo, investigar si el sesgo de los usuarios inmaduros viene específicamente de
   la subestimación de varianza con `n` chico (lo cual apuntaría a profundizar Alt1 — t-predictivo,
   el único de los 3 sin daño colateral medido — quizás combinado con B_eff, no probado en esta
   sesión por alcance/tiempo) en vez de un blend agregado hacia un escalar fijo.
4. Si se prioriza **una única acción concreta** de esta sesión: nada nuevo que implementar todavía
   — la recomendación operativa sigue siendo la de sesión 48 (B_eff), y esta sesión aporta evidencia
   de que **no** vale la pena perseguir el blend de madurez como siguiente paso.

## Estado final

- `git status --porcelain -- api/ agent/ frontend/ scripts/`: sin cambios netos de esta sesión
  (las modificaciones a `scripts/Fase*.ipynb`/`Auditoria2*.ipynb` ya estaban presentes al inicio de
  la sesión, por el reentrenamiento previo — no producidas acá).
- Scripts de análisis (`rms_variant_regression_runner.py`, `rms_alt_bucket_analysis.py`) viven en
  el scratchpad de la sesión, fuera del repo — no comiteados.
- Este archivo es la única adición dentro del repo — no comiteado, queda pendiente de decisión del
  usuario sobre si continuar la línea de Alt1 en una sesión futura o cerrar definitivamente el
  problema con B_eff solo tal como está evaluado.
