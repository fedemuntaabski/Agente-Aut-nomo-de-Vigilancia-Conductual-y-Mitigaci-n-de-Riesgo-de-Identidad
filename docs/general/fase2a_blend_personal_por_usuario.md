# Fase 2a — blend del baseline personal en el score real

Implementación de la Fase 2a diagnosticada en `docs/general/diagnostico_baseline_personal_por_usuario.md`
(punto 6, Opción A) y construida sobre la Fase 1 (`docs/general/fase1_baseline_personal_por_usuario.md`):
conecta `personal_baseline` (Welford por uid, ya existente) al cálculo real de `risk_score_hibrido_dia`.
Fase 2b (drift alert / self-poisoning) **no** se implementó — queda fuera de esta entrega.

## Decisiones de diseño confirmadas con el usuario antes de escribir código

`personal_baseline` solo guarda Welford por feature (8 iso + 8 lstm), no un score agregado tipo
modelo — hacía falta resolver dos puntos que el encargo original no cerraba:

1. **Agregación de 8 z-scores en un escalar 0-100**: RMS de los z-scores de las features que ya
   tienen `n>=2` y varianza `>0`, mapeado a percentil vía CDF normal de dos colas
   (`100*(2*Φ(z_agg)-1)`, `Φ` con `math.erf`). Si ninguna feature del lado califica, el blend
   devuelve el riesgo poblacional sin tocar.
2. **Lado LSTM**: se blendea igual que IsoForest (mismo mecanismo, features crudas del evento
   actual contra Welford personal lstm), aunque el lado poblacional `lstm_risk_user` vive en el
   espacio de error de reconstrucción del autoencoder, no en el espacio de features crudas —
   aproximación de dominio aceptada explícitamente (replicar el espacio exacto requeriría un
   autoencoder por-uid, fuera de alcance).

## Fórmula implementada

Por lado (iso / lstm) por separado, con `feature_dict`/`lstm_feature_dict` ya calculados en `_mutate`:

```
z_i = (x_i - mean_personal_i) / sqrt(m2_personal_i / (n_personal_i - 1))   # solo si n_i>=2 y varianza>0
z_agg = sqrt(mean(z_i^2))
personal_risk = 100 * (2*Φ(z_agg) - 1)             # None si ninguna feature calificó
w_personal = min(total_events / N_MIN, 1.0) * W_PERSONAL_MAX
risk_ajustado = w_personal * personal_risk + (1-w_personal) * risk_poblacional   # o risk_poblacional si personal_risk es None
```

`N_MIN = UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS = 20` (reusa la constante existente). `W_PERSONAL_MAX = 1.0`
(constante nueva). **Ambos sin evidencia empírica propia** — documentado en CLAUDE.md, mismo criterio de
transparencia que `w_iso`/`vida_media_dias`/`regla_piso`.

`z_personal` se calcula contra `state.personal_baseline` **antes** de que `update_personal_baseline`
lo mute con el evento actual (evita auto-inclusión). El blend se inserta antes de `combine_weighted_average`
(`hybrid_service._mutate`), que no se tocó — sin tercer peso agregado ahí.

## Cambios

- `api/app/scoring/personal_baseline_service.py`: 4 funciones puras nuevas —
  `_feature_z`, `_rms_percentile`, `personal_risk_percentile`, `blend_con_personal`. No se tocó
  `update_personal_baseline`/`_update_welford` (Fase 1).
- `api/app/scoring/hybrid_service.py`: constante `W_PERSONAL_MAX`, helper `_peso_personal`, cálculo de
  `personal_risk_iso`/`personal_risk_lstm` y `risk_score_iso_ajustado`/`lstm_risk_ajustado` en `_mutate`,
  usados en el branch de `coverage` en vez de los valores poblacionales crudos.
- `CLAUDE.md`: entrada `personal_baseline` reescrita (ya no "100% aditivo"), `W_PERSONAL_MAX` agregado a
  "Configuración: fija vs. runtime".

**Verificado por lectura de código, no asumido**: `assign_nivel_con_piso` (regla_piso) sigue recibiendo
únicamente `iso_result.is_anomaly`/`lstm_risk.is_anomaly_lstm_user` — ambos calculados contra el modelo
poblacional puro, antes de cualquier blend. El blend nuevo solo transforma el score numérico que alimenta
`combine_weighted_average`/`risk_score_hibrido_dia`; regla_piso queda intacta.

## Validación

- `py_compile` sobre los 2 archivos tocados: OK.
- Smoke test in-process (`.venv`, sin bootear TensorFlow) de las 4 funciones nuevas: `n<2` → `None`,
  varianza 0 → excluida, caso normal con z conocido calculado a mano, baseline exacto en la media →
  percentil 0, desviación grande (z=5 en las 8 features) → percentil ~100, `blend_con_personal` con
  `risk_personal=None` → pasa poblacional sin tocar, blend numérico verificado a mano. `SMOKE_OK`.
- `SCORING_API_KEY= SCORING_ADMIN_KEY= .venv/Scripts/python.exe scripts/run_regression_test.py`:
  corrido completo esta sesión (prerequisitos que bloquearon la sesión de Fase 1 ya estaban repuestos
  en este entorno). Resultado: **9 discrepancias reales** (criterio propio del script: cobertura
  `parcial` documentada o convergencia de historial completo) — ver tabla abajo. Punto 6 del encargo:
  "no tratarlos como bugs automáticamente" — se presentan como evidencia, sin veredicto.

### Hallazgo estructural, no solo "más MISMATCH"

El blend del lado IsoForest se aplica en **ambas** ramas de `coverage` (no solo `COBERTURA_COMPLETA`,
ver "Fórmula" arriba y el porqué en el plan: `risk_score_iso` se usa también cuando `coverage == parcial`).
El script de regresión trata **cualquier** discrepancia en fechas documentadas como `parcial` offline
como "bug real" (nunca como `[WARMUP]` tolerado) — ese criterio se calibró en un mundo sin blend
personal. Con Fase 2a, **cualquier uid con `total_events` creciendo durante cobertura parcial va a
divergir de la referencia offline por diseño**, no por error: el offline (`Fase6_score_hibrido.ipynb`)
nunca corre el blend nuevo. Esto se refleja en los 8/8 `MISMATCH` de `digital-harlequin-possum-
procuratorfiscal` (antes, Fase 1: 8/8 `OK`, diff=0.000000 documentado). No es una regresión de
implementación — es consecuencia directa de aplicar el blend también en `parcial`, una decisión ya
tomada en el plan aprobado. Se señala para que quede explícito, no oculto en el conteo.

## Tabla completa de discrepancias nuevas

### `digital-harlequin-possum-procuratorfiscal` — cobertura `parcial` en ambos lados (online y offline), las 8 fechas documentadas, las 8 divergen

| fecha | esperado (offline, sin blend) | actual (online, con blend) | diff | dirección | evaluación (evidencia, sin veredicto) |
|---|---|---|---|---|---|
| 2020-05-15 | 97.198663 | 94.207104 | 2.99 | ↓ | Baja leve. Primera de una racha de 4 fechas consecutivas con la misma dirección y magnitud creciente — consistente con que el baseline personal gana confianza (más `total_events`) sobre el mismo patrón de comportamiento. |
| 2020-05-19 | 96.917058 | 91.229294 | 5.69 | ↓ | Misma racha, magnitud mayor que 05-15. |
| 2020-05-20 | 97.007119 | 90.394235 | 6.61 | ↓ | Misma racha, magnitud mayor que 05-19. |
| 2020-05-22 | 96.700776 | 88.309272 | 8.39 | ↓ | Misma racha, magnitud mayor que 05-20 — patrón de 4 fechas con dirección y escalamiento coherentes, no parece ruido aislado. |
| 2020-09-08 | 98.742049 | 97.290410 | 1.45 | ↓ | Baja leve, aislada (no forma parte de una racha visible en los datos documentados). |
| 2020-11-19 | 13.682520 | 56.113566 | 42.43 | ↑↑ | Salto grande hacia arriba: poblacional decía "riesgo bajo" (13.7), el blend personal lo sube a "riesgo medio" (56.1). Único salto ascendente de esta magnitud en la tabla — podría ser un cambio real de comportamiento para este uid que el poblacional no capta, o una desviación fuerte en pocas features dominando el RMS. No hay forma de distinguir ambos casos solo con esta tabla. |
| 2021-02-16 | 97.147692 | 50.735976 | 46.41 | ↓↓ | Salto grande hacia abajo: poblacional decía "riesgo muy alto" (97.1), el blend personal lo baja a "riesgo medio" (50.7) — la mayor caída de la tabla. Mismo comentario que la fila anterior: consistente con "esto es normal para este uid" o con ruido del RMS, no distinguible sin más contexto. |
| 2021-11-08 | 63.048442 | 59.197665 | 3.85 | ↓ | Baja leve, aislada. |

### `structural-teal-starfish-homeeconomist` — cobertura `completa` en ambos lados, primeros 5 días documentados (ya clasificados `[WARMUP]` por el script, no cuentan como "bug real", pero la magnitud es mayor que la esperada solo por warmup de LSTM)

| fecha | esperado (offline) | actual (online) | diff | dirección |
|---|---|---|---|---|
| 2017-12-11 | 49.526900 | 97.166159 | 47.64 | ↑ |
| 2017-12-12 | 49.632473 | 97.703180 | 48.07 | ↑ |
| 2017-12-13 | 48.982937 | 91.157930 | 42.17 | ↑ |
| 2017-12-14 | 39.402050 | 92.048504 | 52.65 | ↑ |
| 2017-12-15 | 32.227767 | 91.305387 | 59.08 | ↑ |

El docstring de `run_regression_test.py` ya documenta que en cobertura `completa` temprana se espera
un residuo (`lstm_risk_user` online vs. offline no coinciden hasta completar todo el historial) —
pero lo describe como "un residuo pequeño". Estos 5 días muestran diffs de 42-59 puntos, consistentemente
hacia arriba y creciendo día a día — mayor de lo que el residuo LSTM preexistente explicaría por sí
solo. Evidencia consistente con que, a los pocos días de actividad, `total_events` ya alcanzó `N_MIN=20`
y el blend arrancó a full peso (`w_personal` cerca de `W_PERSONAL_MAX=1.0`) sobre un baseline personal
todavía con pocas muestras — exactamente la tensión señalada como riesgo #3 en el diagnóstico ("con n
chico, el baseline personal es ruido, no señal").

### `big-maroon-lynx-radiocontroller` — 15/15 fechas documentadas `[WARMUP]` (0 discrepancias reales en las fechas documentadas), 1 discrepancia real en la convergencia de historial completo

Las 15 fechas documentadas (`ejemplos_decaimiento.csv`) están todas en cobertura temprana/`parcial`→`completa`
y se clasificaron `[WARMUP]` (offline no marca ninguna como `parcial`, así que ninguna entra en el conteo
de "bug real" del script — comportamiento esperado incluso sin este cambio).

La discrepancia real de este uid es la de **convergencia con el historial completo** (criterio 2 del
script: al final de TODA la historia disponible, online y offline deberían tener prácticamente la misma
información):

| fecha | esperado (offline) | actual (online) | diff | dirección |
|---|---|---|---|---|
| 2022-09-29 (último día, 59249 eventos replayed) | 31.421232 | 57.313756 | 25.89 (tolerancia 0.5) | ↑ |

Este uid tiene 59k eventos — muy por encima de `N_MIN=20` — así que para el final de su historia
`w_personal = W_PERSONAL_MAX = 1.0`: el score queda **100% determinado por el baseline personal**, cero
peso poblacional. Antes de Fase 2a, este mismo punto convergía al bit contra offline (documentado en
`fase1_baseline_personal_por_usuario.md`: "0.0411953771009061 vs 0.04119537710090615"). Ahora diverge
por diseño, no por bug — es la consecuencia directa y esperable de que `W_PERSONAL_MAX=1.0` sin ninguna
meseta o tope permite que, pasados los primeros 20 eventos, el modelo poblacional deje de influir por
completo en el score final del uid. Evidencia relevante para decidir si `W_PERSONAL_MAX=1.0` es el valor
correcto o si conviene un tope menor — la constante ya está documentada en CLAUDE.md como default sin
evidencia empírica propia, exactamente por este tipo de efecto.

## Resumen para decisión del usuario

- Mecanismo implementado y funcionando según la fórmula acordada — no hay bug detectado en la lógica del
  blend (smoke tests cubren los casos borde: `n<2`, varianza 0, sin features calificadas).
- `regla_piso` confirmada intacta por lectura de código.
- El resultado del test de regresión **no es "0 mismatch"** como en sesiones anteriores — es el resultado
  esperado y explicado en el punto 6 del encargo. Los 9 casos "reales" (según el criterio del propio
  script) y los 5 `[WARMUP]` amplificados se explican estructuralmente por dos efectos del diseño elegido,
  no por errores de implementación:
  1. El blend iso se aplica también en cobertura `parcial`, rompiendo la garantía previa de "match exacto
     obligatorio" que el script asume para esa cobertura.
  2. `W_PERSONAL_MAX=1.0` sin tope hace que, pasados `N_MIN=20` eventos, el score quede 100% personal
     — ningún residuo poblacional queda en el blend.
- Ninguno de los dos efectos es un bug — son consecuencias directas de la fórmula del encargo (Opción A,
  tal como se especificó). Se documentan acá para que la decisión de mantenerlos así, ajustar
  `W_PERSONAL_MAX`, o excluir la rama `parcial` del blend, sea explícita y del usuario — no una decisión
  tomada unilateralmente en esta implementación.

## Reversión

Ver entrada de glosario `personal_baseline` en CLAUDE.md, sección "Reversión de Fase 2a (sin tocar Fase 1)".

Sin commits realizados.

---

## Addendum — ajustes post-entrega (antes de Fase 2b)

Tres ajustes puntuales sobre la entrega original de esta misma sesión, antes de pasar a Fase 2b. Esta
sección **no reemplaza** lo documentado arriba (que describe la corrida con `W_PERSONAL_MAX=1.0`) — queda
como historial de qué pasó con ese valor.

### 1. `W_PERSONAL_MAX` capado de 1.0 a 0.7

`api/app/scoring/hybrid_service.py`: `W_PERSONAL_MAX = 0.7`. Sigue siendo default sin evidencia empírica
propia — documentado en CLAUDE.md, mismo criterio de transparencia. Efecto directo: pasado `N_MIN=20`
eventos, el score ya no queda 100% personal — el poblacional retiene un piso de 30% de peso mínimo, por
más eventos que acumule el uid.

### 2. Diagnóstico z-score por-feature — `digital-harlequin-possum-procuratorfiscal`

Script standalone (scratchpad de la sesión, no forma parte del repo ni del pipeline), mismo patrón que
`run_regression_test.py` (replay cronológico vía `TestClient`), capturando `personal_baseline.iso` justo
antes de que el evento lo mute y el `feature_dict` del acumulado del día después de postearlo — mismo
momento exacto que usa `hybrid_service._mutate` para calcular `z_personal`. Resultado, para las dos fechas
con salto grande reportadas arriba:

**2020-11-19** (`total_events=20`, `risk_score_hibrido=43.384252` con `W_PERSONAL_MAX=0.7` ya aplicado):

| feature | x | personal_mean | personal_std | n | z |
|---|---|---|---|---|---|
| n_events | 2.0 | 2.0 | 1.1094 | 14 | 0.0000 |
| n_distinct_types | 2.0 | 1.5714 | 0.5136 | 14 | 0.8345 |
| n_distinct_countries | 1.0 | 1.5714 | 0.5136 | 14 | -1.1127 |
| n_file_events | 0.0 | 0.0 | — (varianza 0, excluida) | 14 | None |
| n_login_events | 2.0 | 2.0 | 1.1094 | 14 | 0.0000 |
| avg_hour | 14.0 | 9.4286 | 4.3095 | 14 | 1.0608 |
| off_hours_ratio | 0.0 | 0.2857 | 0.4688 | 14 | -0.6094 |
| type_entropy | 1.0 | 0.5598 | 0.5038 | 14 | 0.8738 |

`z_agg (RMS, 7 features)` = 0.7741 → `personal_risk` = 56.1136.

**2021-02-16** (`total_events=22`, `risk_score_hibrido=64.659491` con `W_PERSONAL_MAX=0.7`):

| feature | x | personal_mean | personal_std | n | z |
|---|---|---|---|---|---|
| n_events | 2.0 | 1.9375 | 1.0626 | 16 | 0.0588 |
| n_distinct_types | 2.0 | 1.5625 | 0.5123 | 16 | 0.8539 |
| n_distinct_countries | 2.0 | 1.5000 | 0.5164 | 16 | 0.9682 |
| n_file_events | 0.0 | 0.0 | — (varianza 0, excluida) | 16 | None |
| n_login_events | 2.0 | 1.9375 | 1.0626 | 16 | 0.0588 |
| avg_hour | 13.0 | 9.9375 | 4.2500 | 16 | 0.7206 |
| off_hours_ratio | 0.0 | 0.2500 | 0.4472 | 16 | -0.5590 |
| type_entropy | 1.0 | 0.5523 | 0.5037 | 16 | 0.8888 |

`z_agg (RMS, 7 features)` = 0.6861 → `personal_risk` = 50.7360.

**Evidencia, sin veredicto**: en ninguna de las dos fechas hay una sola feature dominando el RMS por
varianza chica — `n_file_events` sí tiene varianza 0 (el uid nunca tuvo eventos de archivo en su historial
hasta ese punto), pero el guard de `_feature_z` la excluye correctamente de la agregación (`n>=2` y
`varianza>0`), no entra al cálculo. El resto de los z están distribuidos entre -1.11 y 1.06, sin ningún
valor aislado extremo — el desvío que produce `personal_risk≈50-56` (riesgo medio) está repartido entre
`n_distinct_countries`/`n_distinct_types`/`avg_hour`/`type_entropy`, no concentrado en una sola feature.

### 3. `run_regression_test.py` — carve-out para `parcial` + blend activo

Nueva clasificación: cuando la fecha es `parcial` offline y `total_events >= N_MIN` (blend personal ya
activo, `UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS` reusado tal cual, importado de `hybrid_service.py`), el
resultado pasa a `[WARMUP]` (no cuenta como bug real) en vez de `[MISMATCH]` automático — mismo criterio
que ya existía para `completa` temprana. Docstring del módulo actualizado (punto 1) documentando la
excepción.

**Regresión completa re-corrida** (con `W_PERSONAL_MAX=0.7` + este carve-out): **9 → 6** discrepancias
reales.

| fecha | antes (con W_MAX=1.0, sin carve-out) | después (W_MAX=0.7 + carve-out) |
|---|---|---|
| digital-harlequin 2020-05-15 | MISMATCH (diff 2.99) | **sigue MISMATCH** (diff 2.09, `total_events<20`) |
| digital-harlequin 2020-05-19 | MISMATCH (diff 5.69) | **sigue MISMATCH** (diff 3.98, `total_events<20`) |
| digital-harlequin 2020-05-20 | MISMATCH (diff 6.61) | **sigue MISMATCH** (diff 4.63, `total_events<20`) |
| digital-harlequin 2020-05-22 | MISMATCH (diff 8.39) | **sigue MISMATCH** (diff 5.87, `total_events<20`) |
| digital-harlequin 2020-09-08 | MISMATCH (diff 1.45) | **sigue MISMATCH** (diff 1.02, `total_events<20`) |
| digital-harlequin 2020-11-19 | MISMATCH (diff 42.43) | **reclasificada WARMUP** (diff 29.70, `total_events=20`) |
| digital-harlequin 2021-02-16 | MISMATCH (diff 46.41) | **reclasificada WARMUP** (diff 32.49, `total_events=22`) |
| digital-harlequin 2021-11-08 | MISMATCH (diff 3.85) | **reclasificada WARMUP** (`total_events>=20`) |
| big-maroon-lynx convergencia final | MISMATCH (diff 25.89) | **sigue MISMATCH** (diff 17.85, más chico por el cap, pero `check_full_history_convergence` no se tocó — fuera del alcance pedido) |

**Punto abierto, no decidido acá**: las 5 fechas de `digital-harlequin` que siguen en `MISMATCH` NO son un
bug distinto — son el mismo efecto estructural (blend afectando cobertura `parcial`) pero por DEBAJO del
umbral `N_MIN=20` que define el carve-out. `w_personal = min(total_events/N_MIN, 1.0) * W_PERSONAL_MAX`
es lineal desde el evento 1, no tiene zona muerta antes de `N_MIN` — con `total_events` chico ya hay
blend no-nulo (por eso los diffs de estas 5 fechas son más chicos que los reclasificados: 1-6 puntos vs.
30+ puntos). El carve-out que se implementó sigue literalmente lo pedido ("`total_events` entre `N_MIN` y
el fin de parcial"), así que estas 5 fechas van a seguir contando como "bug real" en cada corrida futura,
de forma permanente, sin ser un defecto de implementación. Si se quiere que el criterio de éxito cubra
también este caso, haría falta decidir un carve-out más amplio (p. ej. "cualquier `total_events>0` con
`personal_risk` no `None`") — no implementado, a la espera de esa decisión.

Sin commits realizados (adjunto tampoco commiteado).
