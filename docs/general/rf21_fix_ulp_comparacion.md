# RF-21 — fix: ruido de punto flotante en comparar_y_promover()

Sesión de fix puntual sobre el hallazgo documentado en
`docs/general/rf21_metricas_hotswap.md` (sección "Hallazgo no
anticipado"): un empate genuino entre la métrica recién recalculada y la
métrica vigente (leída de Postgres) podía clasificarse como "empeora" por
~1-2 ULP de ruido de precisión en el round-trip de `DOUBLE PRECISION` vía
psycopg2 — no un bug de cálculo, confirmado en la sesión anterior.

No se reabrió ninguna otra decisión de RF-21: el criterio "iguala o mejora"
sigue siendo literal, sin tolerancia difusa de negocio. El fix redondea
ambos lados de la comparación a `PRECISION_COMPARACION_DECIMALES = 6`
decimales antes del `<=` — neutraliza el ruido de representación (del
orden de 1e-16 a 1e-18) sin afectar diferencias reales de negocio (las
métricas de este proyecto se mueven en 1e-2 a 1e-1). Los valores
persistidos en `metricas_modelo` siguen siendo los crudos, sin redondear —
el redondeo solo se aplica a la comparación booleana.

## Cambio

`api/app/scoring/metricas_service.py`:
- Constante nueva `PRECISION_COMPARACION_DECIMALES = 6`.
- `mejora = vigente_valor is None or round(nuevo_valor, 6) <= round(vigente_valor, 6)`
  (antes: `nuevo_valor <= vigente_valor` sin redondeo).

Ningún otro archivo tocado.

## Validación (contra Postgres real, mismo mecanismo que la sesión anterior)

### Escenario 1 — regresión del bug puntual

Se reprodujo el caso exacto: recálculo directo de `calcular_metrica_iso()`/
`calcular_metrica_lstm()` (sin el workaround de "usar el valor ya
redondeado por Postgres" que la sesión anterior tuvo que aplicar) contra el
valor vigente ya persistido:

```
recalculo directo iso:  0.007928075194115243   vigente: 0.00792807519411524
  diff: 3.469446951953614e-18
recalculo directo lstm: 0.11553501607593025    vigente: 0.11553501607593
  diff: 2.498001805406602e-16
```

Con el fix aplicado:
```
promovio: True
detalle: iso: 0.007928 -> 0.007928 (promovido); lstm: 0.115535 -> 0.115535 (promovido)
```

**Confirmado: el mismo caso que fallaba en la sesión anterior ahora
promueve.** Hot-swap real ocurrió (`id()` de `Artifacts` cambió).

### Escenario 2 — empata → promueve (re-confirmación)

```
promovio: True
detalle: iso: 0.007928 -> 0.007928 (promovido); lstm: 0.115535 -> 0.115535 (promovido)
```
Hot-swap ocurrió (referencia de `_artifacts` distinta de la del escenario 1).

### Escenario 3 — empeora → rechaza (iso fabricado `vigente + 0.5`)

```
promovio: False
detalle: iso: 0.007928 -> 0.507928 (rechazado, empeora); lstm: 0.115535 -> 0.115535 (mejora, pero el otro lado no)
```
Sin hot-swap (misma referencia de `_artifacts` que el escenario 2).
**El redondeo a 6 decimales no enmascaró la diferencia real de 0.5** — el
rechazo sigue funcionando correctamente.

### Estado final en Postgres

`metricas_modelo`: filas `id=15` (iso, vigente=true) e `id=16` (lstm,
vigente=true) son las promovidas por los escenarios 1+2; `id=17`/`id=18`
(iso/lstm) quedaron rechazadas del escenario 3. `historial_reentrenamientos`
tiene las 3 filas de esta validación (`actor` con prefijo
`validacion-rf21-fix-`) con el detalle real de cada comparación, no
placeholders.

### Regresión general

`scripts/run_regression_test.py` corrido una vez más tras el fix.
**Mismas 6 discrepancias exactas** que las dos corridas de la sesión
anterior (mismos uids, mismas fechas, mismos valores esperado/actual/diff):
`digital-harlequin-possum-procuratorfiscal` en 2020-05-15/19/20/22 y
2020-09-08, `big-maroon-lynx-radiocontroller` en 2022-09-29. Ninguna
discrepancia nueva — confirma que el fix de redondeo en
`metricas_service.py` no afecta el cálculo de `risk_score_hibrido` (no
podría: son módulos completamente separados, y `reentrenamiento_automatico`
está en `False` por default durante este test).
