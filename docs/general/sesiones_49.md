# Sesión 49 — diagnóstico dedicado del residuo `hybrid_anchor` en big-maroon-lynx-radiocontroller (2026-08-22)

Continuación de `sesiones_45.md`/`sesiones_46.md`/`sesiones_48.md`. Objetivo puntual: `sesiones_45.md` señaló, como hipótesis explícita y **sin verificar día por día** ("fuera del alcance de esta sesión"), que gran parte del diff de convergencia de historial completo venía del "arrastre acumulado de `hybrid_anchor`". `sesiones_48.md` repitió esa atribución para el residuo post-Opción-B (`diff=0.916440`) sin volver a verificarla. Esta sesión confirma o descarta esa hipótesis contra código y datos reales de hoy, con una corrida real del harness — no repitiéndola de memoria.

**Todo en un script standalone (`sesion49_hybrid_anchor.py`), fuera del repo, en el scratchpad de la sesión. Nada comiteado, nada pusheado, ningún archivo de `api/`, `agent/`, `frontend/` ni `scripts/` tocado en disco** — toda variante se aplicó por monkeypatch en memoria sobre atributos de módulo ya importados (`app.scoring.hybrid_service.blend_con_personal` / `.personal_risk_percentile` / `._fold_in_closed_day`), mismo patrón estricto de `sesiones_46.md`/`sesiones_48.md` (a diferencia de `sesiones_45.md`, que había editado `hybrid_service.py` con prints y revertido con `git checkout --`; acá no se tocó el archivo ni un instante). Reutilizado el venv descartable `C:\venv_zagg_proto` de sesiones 46/48. `git status --porcelain` sobre `api/`, `agent/`, `frontend/`, `scripts/` idéntico antes y después de correr (limpio).

Caso: `uid=big-maroon-lynx-radiocontroller`, `date=2022-09-29`, comparado vía `scripts/run_regression_test.py::check_full_history_convergence` (harness real, invocado directamente sin pasar por `main()` completo — se omitió el replay de los otros uids de `ejemplos_decaimiento.csv`, que no aportan a este diagnóstico puntual; mismo `replay()`, mismo `FULL_HISTORY_TOLERANCE=0.5`, mismo `score_hibrido_final.csv` como referencia offline, sin tocar el archivo del harness).

## 1. Contexto recuperado de `sesiones_45.md` — confirmado o descartado

Cita exacta de `sesiones_45.md`: *"Los 5.82 puntos que aporta el blend en el evento final no alcanzan a explicar los 17.85 puntos del diff final — el resto (~12 puntos) tiene que venir de que `hybrid_anchor` en sí mismo ya arrastra un valor distinto entre online y offline, acumulado a lo largo de todo el historial previo de 59248 eventos"*, con la salvedad explícita: *"Evidencia, sin verificarlo día por día (fuera del alcance de esta sesión)"*.

**Confirmado por lectura de código, hoy:**
- `hybrid_anchor` (`HybridAnchorState`, `api/app/scoring/redis_state.py:148-153`) es persistido en Redis y mutado de forma **incremental/recursiva** — `_fold_in_closed_day` (`api/app/scoring/hybrid_service.py:91-99`) pliega solo `[ancla_previa, día_recién_cerrado]` en cada cierre de día (`hybrid_service.py:161-165`), nunca recalcula desde cero. Esto es exactamente el mecanismo que sesión 45 señaló como vehículo del arrastre. Confirmado, no es una hipótesis: es como está escrito el código hoy.
- La función de decaimiento (`apply_temporal_decay`, `scripts/_score_common.py:55-75`, EWMA con `weight = 1 - 0.5**(delta_dias/vida_media_dias)`, `vida_media_dias=3.0`) es una **recursión que nunca olvida del todo, solo asintóticamente** — propiedad matemática, no bug. Esto también está confirmado, y coincide textualmente con lo que el propio docstring de `scripts/run_regression_test.py` (líneas 44-59) ya documentaba **antes** de que existiera `personal_baseline`/Fase 2a, para explicar por qué `FULL_HISTORY_TOLERANCE=0.5` es "chico" y no "cero".

**Parcialmente descartado / corregido:** sesión 45 atribuyó la MAGNITUD del residuo específicamente a la divergencia de `personal_baseline` (el blend introducido en Fase 2a) acumulada vía `hybrid_anchor`. El punto 2 de abajo muestra que esa atribución específica **no se sostiene** contra los datos de hoy: el mismo residuo (~0.92 puntos) aparece incluso con `personal_baseline` **completamente apagado**, así que no puede ser la causa dominante. El mecanismo (`hybrid_anchor`/decaimiento) es real y confirmado; la causa raíz que sesión 45 le adjudicó, no.

También un matiz sobre "todo el historial previo de 59248 eventos": con `vida_media_dias=3.0` y `delta_dias=1` (evento del día siguiente), el peso de cada fold es `weight≈0.2063` — el peso de un día a distancia `k` en la recursión decae geométricamente (~`0.79^k` por día). En la práctica, el grueso del arrastre viene de los últimos ~20-30 días, no de los 59248 eventos completos, aunque técnicamente el término nunca llegue a cero exacto (de ahí "nunca olvida del todo, solo asintóticamente"). No cambia la conclusión, pero "todo el historial" es una simplificación que conviene no repetir sin esta salvedad.

## 2. Aislamiento cuantitativo del residuo

Referencia offline confirmada por lectura directa de `data/processed/score_hibrido/score_hibrido_final.csv` (vía el propio harness, sin hardcodear): `uid=big-maroon-lynx-radiocontroller`, `date=2022-09-29`, `risk_score_hibrido=31.421232`.

### Run 0 — `personal_baseline` completamente deshabilitado (equivalente pre-Fase 2a)

Monkeypatch: `hs.blend_con_personal` reemplazado por un passthrough que ignora `risk_personal`/`w_personal` y devuelve `risk_poblacional` sin tocar (`personal_risk_percentile` sigue llamándose y `update_personal_baseline` sigue mutando `state.personal_baseline` como side-effect, pero ningún resultado de eso llega a influir el score — numéricamente equivalente al código pre-Fase 2a, aunque no bit-a-bit idéntico en qué funciones se ejecutan).

```
actual=30.500986  expected=31.421232  diff=0.920245  (tolerancia=0.5)
```

**Esto reproduce EXACTO, hoy, con una corrida real, el valor `diff=0.920245` que `sesiones_45.md` citaba de otro documento sin haberlo corrido en esa sesión.** Confirmado, no asumido.

### Run 2 — Variante B (CDF chi-cuadrado, `df=k_eff`, escalado), constantes de sesión 48 sin recalcular

Monkeypatch de `hs.personal_risk_percentile`: mismo criterio con el que sesión 48 corrigió `_rms_percentile` — `k_eff_iso=3.92`, `k_eff_lstm=5.97` (ambos para `k=7`), factor de escala `c=k/k_eff`, `100*chi2.cdf(S/c, df=k_eff)` con `S=Σz_i²`. Sin recalcular ninguna constante.

```
actual=32.345098  expected=31.421232  diff=0.923866  (tolerancia=0.5)
```

**Nota de discrepancia, sin forzar explicación:** sesión 48 había reportado `diff=0.916440` para esta misma variante; esta corrida da `0.923866` (diferencia de `0.0074`). Mismo orden de magnitud, mismo veredicto `[MISMATCH]`, pero no es una reproducción bit-exacta. No se investigó la causa de esa diferencia (podría ser precisión de punto flotante en `scipy.stats.chi2.cdf` vs. lo que usó sesión 48, redondeo de los `k_eff` reportados a 2 decimales, u otro detalle de implementación no documentado en sesión 48) — se deja consignada como incertidumbre abierta, no resuelta acá.

### El hallazgo decisivo

`diff(Run 0, sin blend) = 0.920245` vs. `diff(Run 2, variante B) = 0.923866` — **prácticamente el mismo número** (diferencia de `0.0036`, dos órdenes de magnitud menor que la mejora que la propia variante B aporta sobre el caso sin corregir, `17.848694 → ~0.92`).

Esto es evidencia directa, no inferida: **con `personal_baseline` totalmente apagado — cero blend, cero `w_personal`, `_rms_percentile` fuera de la ecuación por completo — el residuo ya es ~0.92 puntos.** La mejor corrección conocida de `_rms_percentile` (variante B) no reduce ese residuo más allá de eso, porque no es la fuente. El residuo que queda hoy, post-B, **no es atribuible a una divergencia de `personal_baseline` sin resolver** — es el mismo residuo que existía antes de que `personal_baseline` existiera.

### Instrumentación adicional (exploratoria, no concluyente)

Se envolvió `_fold_in_closed_day` para capturar, en el último fold de cada corrida: `anchor_prev` (ancla acumulada hasta 2022-09-28), `closed_day_score` (score crudo, sin decaimiento, del día 2022-09-29 en solitario) y `anchor_new` (valor final, ya plegado). Intención original: descomponer el diff final en "aporte del día final" vs. "aporte del arrastre histórico". Resultado (Run 0): `anchor_prev=25.580932`, `closed_day_score=49.430019`, `anchor_new=30.500986`.

**Esta descomposición resultó no ser homogénea y se descarta como evidencia de causa** (se deja documentada por transparencia, no porque haya dado una lectura útil): `closed_day_score` es un valor crudo de un solo día (`risk_score_hibrido_dia`, sin decaimiento), mientras que `expected` (`risk_score_hibrido`, columna de `score_hibrido_final.csv`) es el resultado de que `Fase6_score_hibrido.ipynb` (celdas ~1825-1831) aplique `apply_temporal_decay` en batch sobre **toda la serie histórica** de `risk_score_hibrido_dia` de ese uid — es decir, `expected` ya es un valor decaído sobre toda la historia, no el score de un solo día. Comparar `closed_day_score` (un día, crudo) contra `expected` (toda la historia, decaída) no aísla nada interpretable; de ahí que salieran diferencias de 7-18 puntos que no reflejan ningún "error" real, solo la diferencia esperada entre un valor puntual y uno ya suavizado por semanas de historia. No se usa este número para ninguna conclusión.

## 3. Mecanismo y si es corregible

**El mecanismo confirmado no es un bug de `hybrid_anchor` ni de `apply_temporal_decay`.** Es la misma función, compartida bit a bit entre online y offline:
- Online: `_fold_in_closed_day` (`api/app/scoring/hybrid_service.py:91-99`), invocada en el fold persistido (`:161-165`, un fold por cada cierre de día) y en la lectura provisional por evento (`:247-250`, cada evento, sin persistir) — ambas llaman a `score_common.apply_temporal_decay` (reexportado desde `scripts/_score_common.py` vía `api/app/scoring/artifacts.py`).
- Offline: `Fase6_score_hibrido.ipynb` (celda ~1826-1831) hace `df_dia.groupby("uid").apply(lambda g: sc.apply_temporal_decay(g["date"], g["risk_score_hibrido_dia"], half_life_days=VIDA_MEDIA_DIAS))` — la **misma función**, `scripts/_score_common.py:55-75`, sobre la serie completa del uid, en un único pase batch.

No hay dos implementaciones divergentes del decaimiento: es una sola función, importada en ambos lados. La diferencia real está en el **input** que cada lado le da a esa recursión, no en la recursión en sí:
- **Offline** recalcula `risk_score_hibrido_dia` para CADA día histórico usando los parámetros ya convergidos/finales (como si el modelo poblacional — y, si estuviera activo, el personal — ya conociera desde el día 1 las estadísticas completas). Esto ya estaba documentado, independientemente de esta investigación, en el propio docstring de `scripts/run_regression_test.py:44-59` para explicar por qué existe `FULL_HISTORY_TOLERANCE=0.5`.
- **Online** calculó cada `risk_score_hibrido_dia` histórico con lo que sabía HASTA ESE MOMENTO — en particular, `lstm_risk_user` es un promedio acumulado de chunks completados (`api/app/scoring/lstm_service.py:73`, `mean_error = state.error_sum / state.chunks_completed`) que fue subiendo de precisión con cada chunk nuevo, y converge al bit contra offline recién en el último chunk (`0.0411953771009061` vs `0.04119537710090615`, ya verificado en sesiones previas) — pero los días anteriores usaron promedios parciales, distintos del valor final.

Dado que el decaimiento (`weight≈0.2063` para `delta=1` día, `vida_media_dias=3.0`) nunca olvida del todo (solo asintóticamente), esa trayectoria de inputs ligeramente distinta entre online y offline dejó un residuo pequeño y permanente en el ancla — y ese residuo existe **con o sin `personal_baseline`**, confirmado en el punto 2.

**¿Es corregible con un cambio acotado?** No, con la evidencia reunida acá. No es un bug puntual en `_fold_in_closed_day` ni en `apply_temporal_decay` (ambas funciones ya están confirmadas correctas y compartidas). Cerrar este residuo requeriría eliminar la diferencia estructural entre cómo se genera el input offline (batch, con conocimiento final retroactivo) y el input online (incremental, con conocimiento parcial en cada momento) — lo que en la práctica significa rediseñar cómo `Fase6_score_hibrido.ipynb` genera su referencia (por ejemplo, recalculando offline de forma también incremental, día a día, con el mismo conocimiento parcial que tuvo el online en cada punto — un cambio de metodología del pipeline offline, no un parche de código puntual, y fuera del alcance que esta sesión tiene permiso de tocar). Alternativa más barata, ya vigente: aceptar el residuo como propiedad matemática esperada y compararlo contra una tolerancia relajada (`FULL_HISTORY_TOLERANCE`), que es exactamente lo que el harness ya hace hoy — solo que el residuo actual (`~0.92`) sigue un poco por encima del valor elegido (`0.5`), sin evidencia en esta sesión de que ese `0.5` en sí tenga respaldo empírico propio (no se investigó su origen, fuera de alcance de este diagnóstico).

## 4. Honestidad epistémica — qué queda confirmado y qué no

**Confirmado:**
- `hybrid_anchor` es el mecanismo real que carga el residuo (confirmado por lectura de código, no hipótesis).
- Ese mecanismo (`apply_temporal_decay`) es matemáticamente correcto y compartido, sin bug de implementación, en ambos lados (online/offline).
- El residuo de `sesiones_45.md`/`48.md` (~0.92) **no depende de `personal_baseline`**: con el blend completamente apagado da prácticamente el mismo número (`0.920245`) que con la mejor corrección de `_rms_percentile` conocida (`0.923866`). La hipótesis específica de sesión 45 ("la divergencia de `personal_baseline` acumulada vía `hybrid_anchor` explica la magnitud del residuo") queda **descartada como causa dominante** para el residuo que persiste hoy — aunque el mecanismo que ella señaló (`hybrid_anchor`) sea, correctamente, parte de cómo cualquier residuo (venga de donde venga) se propaga.
- La causa dominante real es la ya documentada — independientemente de esta sesión — en el propio docstring de `scripts/run_regression_test.py`: el promedio online de `lstm_risk_user` evolucionó durante toda la vida del usuario mientras que offline lo recalcula constante desde el día 1, y esa evolución quedó plegada en la misma recursión de decaimiento.

**No confirmado / queda como residuo abierto, sin forzar explicación:**
- La discrepancia de `0.0036` entre `diff(Run 0)=0.920245` y `diff(Run 2)=0.923866` — muy chica, podría ser el aporte remanente y ya casi despreciable de `personal_baseline` (incluso con B), o simplemente ruido de precisión. No se investigó más.
- La discrepancia de `0.0074` entre el `diff=0.923866` de esta sesión y el `diff=0.916440` reportado en sesión 48 para la misma variante B — no reproducida bit-exacta, causa no identificada.
- No se descompuso cuantitativamente cuánto del residuo de ~0.92 viene específicamente del lado LSTM vs. del lado IsoForest (la evidencia de esta sesión apunta a LSTM por lo ya documentado en `run_regression_test.py`, pero no se aisló IsoForest de forma independiente acá — sería el paso lógico siguiente si se quisiera seguir profundizando, fuera del alcance pedido para esta sesión).
- El origen empírico de `FULL_HISTORY_TOLERANCE=0.5` en sí (por qué ese valor y no otro) no se investigó — se señala la falta de evidencia, no se rellena con una hipótesis.

## Cierre

Nada comiteado, nada aplicado a `api/`/`agent/`/`frontend/`/`scripts/`. Único archivo nuevo dentro del repo: este mismo (`docs/general/sesiones_49.md`), sin comitear, pendiente de confirmación explícita del usuario — mismo patrón de cierre que sesiones 46-48. Script (`sesion49_hybrid_anchor.py`) y su log/JSON de resultados quedan en el scratchpad de la sesión, fuera del repo. Venv reutilizado (`C:\venv_zagg_proto`), sin cambios.
