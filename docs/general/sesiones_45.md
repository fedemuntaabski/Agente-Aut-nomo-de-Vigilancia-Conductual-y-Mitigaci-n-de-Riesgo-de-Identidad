# Sesión 45 — cierre de los 5 diffs digital-harlequin + instrumentación del salto en big-maroon-lynx (2026-08-21)

Rama `feature/cu03-reentrenamiento`. Continuación de `docs/general/sesiones_44.md`, que confirmó
Fase 2a (blend `personal_baseline`, commit `aed9282`) como causa única, reproducible, de las 6
discrepancias de `run_regression_test.py`, descartando Fase 2b. Objetivo de esta sesión: (a) cerrar
formalmente si las 5 discrepancias de `digital-harlequin-possum-procuratorfiscal` son la divergencia
esperada ya documentada, y (b) instrumentar (sin corregir nada) el caso de
`big-maroon-lynx-radiocontroller` (2022-09-29, convergencia de historial completo). **Nada
comiteado, nada pusheado.**

## Parte A — cierre de los 5 diffs de `digital-harlequin-possum-procuratorfiscal`

Comparación caso por caso contra el addendum de `docs/general/fase2a_blend_personal_por_usuario.md`
(sección "3. `run_regression_test.py` — carve-out para `parcial` + blend activo", tabla de líneas
238-248) y la salida idéntica de `sesiones_44.md`:

| fecha | diff citado (esta sesión) | diff documentado en el addendum (`W_MAX=0.7`+carve-out) | diff reproducido en `sesiones_44.md` | ¿coincide? |
|---|---|---|---|---|
| 2020-05-15 | 1-6 pts | 2.09 (`total_events<20`) | 2.094091 | sí |
| 2020-05-19 | 1-6 pts | 3.98 (`total_events<20`) | 3.981435 | sí |
| 2020-05-20 | 1-6 pts | 4.63 (`total_events<20`) | 4.629019 | sí |
| 2020-05-22 | 1-6 pts | 5.87 (`total_events<20`) | 5.874053 | sí |
| 2020-09-08 | 1-6 pts | 1.02 (`total_events<20`) | 1.016147 | sí |

Los 5 coinciden dígito por dígito con lo ya documentado. Causa ya explicada en el addendum ("Punto
abierto, no decidido acá", líneas 250-259): `w_personal = min(total_events/N_MIN, 1.0) * W_PERSONAL_MAX`
es lineal desde el evento 1, sin zona muerta antes de `N_MIN=20` — con `total_events` chico ya hay
blend no-nulo, de ahí la magnitud acotada 1-6 pts (frente a los 30+ pts de las fechas con
`total_events>=20`, ya reclasificadas `[WARMUP]` por el carve-out). Es la misma causa estructural
del blend aplicándose en cobertura `parcial`, no un caso distinto.

**Conclusión Parte A: los 5 casos quedan cerrados como divergencia esperada de rampa gradual,
ya evidenciada y explicada en Fase 2a — sin acción pendiente sobre ellos.**

## Parte B — `big-maroon-lynx-radiocontroller`, 2022-09-29 (foco de esta sesión)

Mismatch conocido pre-Fase 2a: `diff=0.920245` (`docs/general/accion1_excepcion_recurso_y_ruido_fondo.md`,
`accion1_modo_usuario_nuevo.md`). Con Fase 2a (`W_PERSONAL_MAX=0.7` + carve-out): `diff=17.848694`
(`esperado=31.421232`, `actual=49.269925`) — salto de ~20x, ya documentado en el addendum de Fase 2a
pero sin el desglose cuantitativo que sí se le dio a `digital-harlequin` en ese mismo documento. Esta
sesión repite ese nivel de detalle para este uid.

### Procedimiento

Mismo patrón de aislamiento que `sesiones_44.md`:

1. `git status --porcelain` verificado idéntico al estado base (9 `M` + 6 `??`).
2. `git stash push -u -m "sesion45-pre-instrumentation-backup"` → `HEAD=aed9282`, working tree limpio
   (sin Fase 2b).
3. Insertados 2 bloques de `print(...)` temporales en `api/app/scoring/hybrid_service.py::_mutate`,
   gateados con `if uid == "big-maroon-lynx-radiocontroller" and event_date == "2022-09-29":` —
   uno inmediatamente después del cálculo de `personal_risk_iso`/`risk_score_iso_ajustado`/
   `personal_risk_lstm` (capturando también `feature_dict`/`lstm_feature_dict` del evento y el dump
   completo de `state.personal_baseline.iso`/`.lstm`, **antes** de que `update_personal_baseline`
   mute el estado), otro dentro del branch `COBERTURA_COMPLETA` (capturando `lstm_risk_ajustado` y
   `risk_score_hibrido_dia`). No se tocó `personal_baseline_service.py` — todo el dato crudo
   necesario ya es accesible desde `hybrid_service.py`.
4. Regression test completo, mismo comando que sesión 44 (`runpy` in-process vía PowerShell):
   ```powershell
   .venv\Scripts\python.exe -c "import os; os.environ['SCORING_API_KEY']=''; os.environ['SCORING_ADMIN_KEY']=''; import runpy; runpy.run_path('scripts/run_regression_test.py', run_name='__main__')"
   ```
   Corrida completa: 903.2s, 15.2 ms/evento, resultado idéntico a `sesiones_44.md` (6 discrepancias,
   mismos dígitos) — la instrumentación no altera el resultado, solo agrega output.
5. `git checkout -- api/app/scoring/hybrid_service.py` (archivo coincidía con `HEAD=aed9282` salvo el
   print temporal — descarte limpio, verificado sin diff).
6. `git stash pop` — working tree restaurado. `git status --porcelain` verificado idéntico al estado
   de partida (mismos 9 `M` + 6 `??`). `git stash list` sin entradas residuales.

El día 2022-09-29 tuvo 8 eventos (`total_events` 59242→59249, sobre 59249 eventos totales del
historial). El último (59249) es el que compara `run_regression_test.py` contra el offline.

### 1. Peso real de `w_personal`

`w_personal = 0.7` en los 8 eventos del día — exactamente `W_PERSONAL_MAX`, como se esperaba: con
`total_events` entre 59242 y 59249, muy por encima de `N_MIN=20`, `min(total_events/20, 1.0)` satura
en `1.0`, así que `w_personal = 1.0 * 0.7 = 0.7`. Confirmado por lectura directa del print, no
inferido.

### 2. Descomposición del diff — cuánto viene del blend en sí

Valores del último evento (`total_events=59249`, `w_iso=0.5`):

| | poblacional puro | personal | ajustado (post-blend) |
|---|---|---|---|
| iso | 78.001142 | 57.045638 | 63.332289 |
| lstm | 20.858896 | 58.445153 | 47.169276 |

`risk_score_hibrido_dia` (combine post-blend, ya impreso): **55.250782**.
Recombinando a mano con los valores poblacionales puros (`0.5*78.001142 + 0.5*20.858896`):
**49.430019** — sería el day-score de este único evento *si* no existiera el blend.

Diferencia atribuible al blend **en este único día**: `55.250782 - 49.430019 = 5.820763` puntos.

Pero el diff final comparado por el script es sobre `risk_score_hibrido` (después de plegar
`risk_score_hibrido_dia` sobre `hybrid_anchor` con `apply_temporal_decay`), no sobre
`risk_score_hibrido_dia` directo: `actual=49.269925`, `esperado=31.421232`, `diff=17.848694`.
**Los 5.82 puntos que aporta el blend en el evento final no alcanzan a explicar los 17.85 puntos
del diff final** — el resto (~12 puntos) tiene que venir de que `hybrid_anchor` en sí mismo ya
arrastra un valor distinto entre online y offline, acumulado a lo largo de todo el historial previo
de 59248 eventos: cualquier día anterior con `total_events>=20` (la inmensa mayoría del historial de
este uid) también corrió el blend con `w_personal` cerca de 0.7, y cada uno de esos días fue plegado
sobre el ancla vía `_fold_in_closed_day`/decay exponencial. **Evidencia, sin verificarlo día por día
(fuera del alcance de esta sesión)**: el efecto dominante no está concentrado en el evento final —
es el mismo mecanismo estructural señalado para `digital-harlequin` (Parte A), pero aplicado a
escala completa (`w_personal=0.7` sostenido, no 1-6 pts por evento) sobre un historial mucho más
largo, compuesto día tras día por el decaimiento.

Dato adicional, sin sobre-interpretar: el day-score poblacional-puro de este único evento
(49.430019) resulta numéricamente parecido al `actual` final ya plegado (49.269925) — podría ser
coincidencia del decaimiento (que amortigua fuertemente el aporte de un solo día frente al peso del
ancla acumulada) más que una relación causal directa; no se investigó más a fondo.

### 3. Estado de `personal_baseline` para este uid en esa fecha — ¿algo atípico?

Dump de `state.personal_baseline` **antes** de mutar con el evento final (`n=59248` en las 16
features), z-score calculado a mano con el mismo criterio de `_feature_z`
(`z = (x - mean) / sqrt(m2/(n-1))`, excluida si `n<2` o varianza `<=0`) contra
`feature_dict`/`lstm_feature_dict` del evento 59249:

**Lado iso** (`x` = feature del evento final):

| feature | x | personal_mean | personal_std | n | z |
|---|---|---|---|---|---|
| n_events | 8.0 | 17.2067 | 11.166 | 59248 | -0.8245 |
| n_distinct_types | 4.0 | 4.1794 | 0.9080 | 59248 | -0.1976 |
| n_distinct_countries | 1.0 | 1.0 | — (varianza 0, excluida) | 59248 | None |
| n_file_events | 2.0 | 3.5758 | 2.7612 | 59248 | -0.5707 |
| n_login_events | 4.0 | 8.5583 | 5.5652 | 59248 | -0.8191 |
| avg_hour | 4.0 | 6.8444 | 3.2938 | 59248 | -0.8636 |
| off_hours_ratio | 1.0 | 0.6095 | 0.2828 | 59248 | 1.3808 |
| type_entropy | 2.0 | 1.9926 | 0.4519 | 59248 | 0.0164 |

`z_agg (RMS, 7 features)` ≈ 0.7899 → `personal_risk_iso` ≈ 57.04 (coincide con el valor impreso,
57.045638 — cálculo manual verificado contra el código).

**Lado lstm**:

| feature | x | personal_mean | personal_std | n | z |
|---|---|---|---|---|---|
| type_encoded | 12.0 | 16.8579 | 7.6763 | 59248 | -0.6329 |
| hour_sin | 1.0 | 0.000507 | 0.7069 | 59248 | 1.4139 |
| hour_cos | ~0.0 | -0.002691 | 0.7074 | 59248 | 0.0038 |
| dow_sin | 0.4339 | 0.000391 | 0.7071 | 59248 | 0.6130 |
| dow_cos | -0.9010 | 0.000529 | 0.7073 | 59248 | -1.2745 |
| time_delta_sec | 0.0 | 2785.07 | 5726.0 | 59248 | -0.4864 |
| country_changed | 0.0 | 0.0 | — (varianza 0, excluida) | 59248 | None |
| type_changed | 1.0 | 0.99723 | 0.05254 | 59248 | 0.0527 |

`z_agg (RMS, 7 features)` ≈ 0.8141 → `personal_risk_lstm` ≈ 58.2 (coincide con el valor impreso,
58.445153, diferencia solo por redondeo manual).

**Evidencia, sin veredicto**: no se encontró ningún feature con varianza degenerada por error, `n`
bajo, u outlier dominando el RMS. `n_distinct_countries`/`country_changed` sí tienen varianza 0
(este uid nunca cambió de país en 59248 eventos de historial), pero el guard `n>=2 and varianza>0`
las excluye correctamente de la agregación — comportamiento esperado, no un bug. El resto de los z
están todos entre -1.27 y 1.41, sin ningún valor aislado extremo. **El "salto" no viene de un dato
atípico en `personal_baseline`** — viene de una propiedad estructural de la fórmula de agregación:
`z_agg` es un RMS (siempre ≥0, sin signo), así que aun con z individuales moderados y mezclados en
signo (algunos negativos, algunos positivos, ninguno extremo), el RMS agregado nunca colapsa a valores
cercanos a 0. Con `z_agg≈0.79-0.81` (una dispersión que, individualmente, sería "normal" para casi
cualquier feature), la CDF normal de dos colas ya devuelve un percentil ≈57-58 — zona "media", no
"baja" como cabría esperar de un evento sin ningún desvío marcado. Es decir: para este uid, un evento
"típico" (ningún feature con z>1.5) todavía puntúa personal_risk≈57-58 por construcción de la
fórmula, no por comportamiento realmente anómalo. Esto es consistente con — y cuantifica con datos
reales — la limitación ya señalada en `fase2a_blend_personal_por_usuario.md` (punto 1, "Agregación de
8 z-scores en un escalar 0-100"): el RMS no distingue "desviación consistente hacia arriba" de
"ruido disperso en ambas direcciones", ambos producen `z_agg` similar.

## Estado final

- Working tree restaurado exactamente al estado previo a la sesión (`git status --porcelain`
  idéntico, mismos 9 `M` + 6 `??`; `git stash list` sin entradas residuales).
- **Nada comiteado, nada pusheado.**
- Parte A: cerrada — los 5 diffs de `digital-harlequin-possum-procuratorfiscal` son la divergencia
  esperada de rampa gradual ya documentada.
- Parte B: diagnosticada, no corregida. `w_personal` confirmado en `0.7` (esperado). El diff final
  de 17.85 puntos no se concentra en el evento del último día (que solo aporta 5.82 puntos de
  diferencia directa vía el blend) — la mayor parte proviene del arrastre acumulado de
  `hybrid_anchor` a través del historial completo, mismo mecanismo estructural que Parte A pero
  sostenido a `w_personal≈0.7` durante miles de eventos. `personal_baseline` no muestra ningún dato
  atípico, outlier, ni varianza degenerada no manejada por los guards existentes — el salto de
  magnitud es una consecuencia de la fórmula de agregación RMS combinada con `W_PERSONAL_MAX=0.7`
  sostenido, no de un error en los datos ni en el cálculo. Sin veredicto sobre si esto amerita
  ajustar `W_PERSONAL_MAX`, cambiar la agregación RMS por una con signo, o aceptar la divergencia —
  decisión que queda para el usuario, misma postura que el resto de la documentación de Fase 2a.

## Archivos modificados esta sesión

- `docs/general/sesiones_45.md` (nuevo, este archivo).

Ningún archivo de `api/app/scoring/` quedó con cambios netos — la instrumentación temporal en
`hybrid_service.py` se descartó en el paso 5 del procedimiento, verificado sin diff antes del
`stash pop`.
