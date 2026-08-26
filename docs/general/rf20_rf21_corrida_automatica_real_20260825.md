# RF-20/RF-21 — corrida real del camino 100% automático, de punta a punta (2026-08-25)

> Informe de solo lectura + una corrida real controlada. No se llamó en ningún momento a
> `ejecutar_pipeline_reentrenamiento()` ni a `comparar_y_promover()` directamente — el único
> disparador fue el propio `loop_reentrenamiento_periodico()` corriendo dentro de una API real
> (`uvicorn`), a través de su ciclo natural de chequeo. La única interacción externa fueron dos
> llamadas a `PUT /config/reentrenamiento` (mecanismo real que usaría un admin) para habilitar
> las precondiciones y, al final, revertirlas.

## Objetivo

`docs/general/diagnostico_estado_real_20260825.md` (mismo día, sección 2) había dejado
documentado que **nunca hubo una corrida donde el scheduler dispare solo, complete el pipeline
Fase1-6 con datos reales, y `comparar_y_promover()` actualice esa misma fila** — la única fila
automática existente (`id=6`, 2026-08-22) se quedó con `cantidad_eventos=1` y el placeholder de
`variacion_metrica` sin reemplazar, y la fila con datos reales (`id=14`, 2026-08-23) fue cargada
a mano vía el endpoint manual, con un `cantidad_eventos=50522931` sin relación con la tabla real
`eventos_crudos`. Este ejercicio cierra ese hueco.

## Config: valores originales vs. tocados

| Campo | Original (Paso 1) | Tocado (Paso 2) | Restaurado (Paso 5) |
|---|---|---|---|
| `periodo_dias` | `30` | `1` | `30` ✅ (confirmado vía `GET`) |
| `ventana_horaria` | `"02:00-04:00"` | `null` | `"02:00-04:00"` ✅ (confirmado vía `GET`) |
| `reentrenamiento_automatico` | `false` | `true` | `false` ✅ (confirmado vía `GET`) |

Motivo de cada cambio: la última fila real de `historial_reentrenamientos` en ese momento
(`id=14`, `created_at=2026-08-23 19:14:36 UTC`) tenía ~2 días de antigüedad — con
`periodo_dias=30` el período no estaba vencido, así que se bajó al mínimo permitido
(`PERIODO_REENTRENAMIENTO_MIN_DIAS=1`). La hora del chequeo (13:49 local) caía fuera de la
ventana configurada (`02:00-04:00`), así que se limpió temporalmente. `reentrenamiento_automatico`
estaba en `false` por default, así que se puso en `true`. Todos los cambios se hicieron con
`PUT /config/reentrenamiento` (header `X-API-Key` = `SCORING_ADMIN_KEY`), nunca escribiendo
Redis directo.

## Cronología real

| Hora (UTC salvo aclarado) | Evento |
|---|---|
| 2026-08-25 ~13:49 local | Paso 1 — lectura de precondiciones: `debe_reentrenar()` daba `False` (automático apagado + fuera de ventana) |
| 2026-08-25 ~13:50 local | API real levantada (`uvicorn app.scoring.main:app --port 8001`), `GET /health` OK |
| 2026-08-25 ~13:52 local | `PUT /config/reentrenamiento` aplica los 3 cambios de la tabla de arriba |
| 2026-08-25 13:55:28 | **Primer disparo real**: `"Disparando pipeline de reentrenamiento automatico (scheduler-automatico)"` |
| 2026-08-25 ~14:52 | **Corte real, no forzado**: la máquina del autor se apagó a mitad de Fase5 (autoencoder). El proceso de la API y el pipeline murieron con ella. Verificado después: **`historial_reentrenamientos` no tenía ninguna fila nueva** — `write_reentrenamiento_log()` solo se llama después de que `ejecutar_pipeline_reentrenamiento()` retorna, así que el corte a mitad de camino no dejó ningún registro a medias ni corrupto. Config en Redis (Upstash, remoto) no se vio afectada por el apagón local. |
| 2026-08-25 ~15:04 local | API relevantada, `GET /health` OK. `debe_reentrenar()` seguía dando `True` (config intacta, período seguía vencido) |
| 2026-08-25 15:05:29 | **Segundo disparo real**, automático, sin ninguna intervención manual adicional |
| 2026-08-25 16:55:46 | `"Pipeline de reentrenamiento terminado exito=True detalle=pipeline completo cantidad_eventos=30"` — **~1h50min de cómputo real** (export + nbconvert Fase1→Fase6 sobre `clue_combinado.json`) |
| 2026-08-25 16:55:48 | `"comparar_y_promover terminado promovio=False detalle=iso: 0.007928 -> 0.007928 (mejora, pero el otro lado no); lstm: 0.115535 -> 0.117471 (rechazado, empeora)"` |
| 2026-08-25 ~17:06 local | Paso 5 — config revertida a los valores originales, confirmado vía `GET`; API bajada, sin proceso huérfano (`GET /health` → connection refused) |

## Fila nueva en `historial_reentrenamientos`

```
id                = 15
fecha             = 2026-08-25
cantidad_eventos  = 30                          ← real, de contar_eventos_crudos() (COUNT(*) FROM eventos_crudos)
actor             = 'scheduler-automatico'
created_at        = 2026-08-25 19:55:36.304149 UTC
variacion_metrica = 'iso: 0.007928 -> 0.007928 (mejora, pero el otro lado no);
                     lstm: 0.115535 -> 0.117471 (rechazado, empeora)'
```

`cantidad_eventos=30` coincide exactamente con `SELECT COUNT(*) FROM eventos_crudos` verificado
por separado — no es el placeholder `1` de la fila `id=6` ni el valor inflado `50522931` de la
fila `id=14`. `variacion_metrica` es el resultado real de `comparar_y_promover()`, escrito por
`history_store.update_variacion_metrica()` sobre esta misma fila — no el texto placeholder
`"pipeline en curso..."`.

## Filas nuevas en `metricas_modelo`

```
id=21  modelo='iso'   metrica_valor=0.00792807519411524  cantidad_muestras=12235  es_vigente=False  created_at=2026-08-25 19:55:37.336345 UTC
id=22  modelo='lstm'  metrica_valor=0.117470766279619     cantidad_muestras=37254  es_vigente=False  created_at=2026-08-25 19:55:37.556246 UTC
```

Las filas `es_vigente=True` siguen siendo las mismas de siempre (`id=15`/`16`, iso/lstm,
2026-08-22 — baseline original, sin cambios), coherente con `promovio=False`: iso empata
(0.007928 = 0.007928, dentro de la tolerancia de 6 decimales), lstm empeora levemente
(0.115535 → 0.117471) — no se cumple "ambos igualan o mejoran", así que no hubo hot-swap. Esto
es exactamente el comportamiento esperado, no un fallo del ejercicio.

## Conclusión

**El ciclo automático de punta a punta (RF-20 + RF-22 automático + RF-21) quedó demostrado con
datos reales, sin ninguna transcripción manual.** La fila `id=15` de `historial_reentrenamientos`
y las filas `id=21`/`22` de `metricas_modelo` son el resultado directo de una corrida real del
scheduler (`loop_reentrenamiento_periodico` → `_tick()` → `ejecutar_pipeline_reentrenamiento()` →
`comparar_y_promover()`), disparada únicamente por las precondiciones de config + el paso del
tiempo, sin ninguna llamada directa a funciones internas.

Lo que este ejercicio **no** demuestra (y no se pidió que demostrara): una promoción real con un
modelo genuinamente mejor — con los datos actuales (`clue_combinado.json`, 30 eventos crudos
capturados hasta ahora) el LSTM sigue empeorando levemente respecto al baseline de referencia, así
que `es_vigente` no rotó. Ese camino sigue sin ejercitarse, igual que documentaba
`CLAUDE.md` antes de esta corrida.

## Incidente no planeado

A mitad del ejercicio la máquina del autor se apagó, matando la API y el pipeline en curso
(dentro de Fase5). No se forzó ningún resultado ni se completó nada a mano: se verificó que no
había quedado ningún registro a medias en Postgres, se relevantó la API con la misma config ya
persistida en Redis (no afectada por el apagón local), y el scheduler disparó de nuevo solo,
completando el ciclo en el segundo intento. Este comportamiento (falla intermedia sin registro
corrupto, reintento limpio) es, en sí mismo, una confirmación adicional de que
`write_reentrenamiento_log()` solo se ejecuta después de que el pipeline retorna — no hay
ventana de escritura parcial.

## Nota para el autor (no aplicada en este cambio)

`CLAUDE.md`, en la entrada de glosario `ventana_horaria`/`reentrenamiento_automatico` y en
"Restricciones y limitaciones conocidas", sigue siendo correcto en que **la promoción real con
un modelo genuinamente nuevo aún no se ejercitó** — eso no cambió acá. Pero la distinción entre
la fila `id=6` (automática, incompleta) y la fila `id=14` (manual, con `cantidad_eventos` no
creíble) que `diagnostico_estado_real_20260825.md` señalaba como "no documentada en ningún
lado" ahora tiene una tercera fila (`id=15`) que sí es una corrida 100% automática y completa.
Podría valer la pena que `CLAUDE.md` cite esta fila como la evidencia real de que el camino
automático fue ejercitado de punta a punta — no lo edité en este cambio porque no fue pedido
explícitamente, y el commit queda a tu criterio.
