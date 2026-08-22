# Diagnóstico: adapter `eventos_crudos` → pipeline `Fase1`-`Fase6` (2026-08-22)

Sesión de **solo lectura**, sin código ni edición de notebooks/tablas. Objetivo:
antes de diseñar el adapter que conecte `eventos_crudos` (RF-19, ya implementado
y validado en `docs/general/rf19_captura_eventos_crudos.md` y
`rf19_validacion_e2e.md`) al pipeline offline, entender si el pipeline soporta
inyección incremental o si "reentrenamiento" en la práctica significa reproceso
completo. No se decide nada acá — es insumo para la sesión siguiente.

## 1. Formato: `clue.json` vs. `EventoIn.model_dump()`

`EventoIn` (`api/app/scoring/schemas.py:14-23`):

```python
id: int
time: str
uid: str
uidType: str
type: str
params: dict = Field(default_factory=dict)
location: dict | None = None
role: str | None = None
isLocalIP: bool | None = None
```

Fila real de `data/clue.json` (primeras líneas, muestreadas):

```json
{"params": {"path": "/useful-turquoise-cardinal-historian"}, "type": "file_accessed",
 "time": "2017-07-07T08:57:57Z", "uid": "yellow-chocolate-carp-busdriver", "id": 1,
 "uidType": "name"}
```

Campos base (`id, time, uid, uidType, type, params`) idénticos en nombre y tipo.
Los 3 opcionales de `EventoIn` (`location`, `role`, `isLocalIP`) SÍ aparecen en
`clue.json`, solo que no en cada fila: en una muestra de 200KB, `role` apareció
150 veces y `isLocalIP` 1 vez; en una muestra de 3MB, `location` no apareció
ninguna. El agente real (`agent/collectors.py:422-433`, `EventFactory.build`)
sí envía los 8 campos completos, incluido `location.countryCode`:

```python
return {
    "id": next(self._ids), "time": ..., "uid": self._uid, "uidType": "name",
    "type": signal.event_type, "params": signal.params,
    "location": {"countryCode": self._country_provider()},
    "role": None, "isLocalIP": self._is_local_ip_provider(),
}
```

Confirmado también con la fila real ya persistida en `eventos_crudos`
(`docs/general/rf19_validacion_e2e.md:103-121`): `payload` trae los 8 campos,
con `role`/`location`/`isLocalIP` en `null` para ese evento puntual.

**Conclusión**: estructuralmente compatibles. Mismos nombres de campo, mismos
tipos, sin nesting distinto. `EventoIn` es un superset tolerante de lo que ya
aparece en `clue.json` — no hace falta rename ni transformación de forma para
que un evento de `eventos_crudos.payload` calce donde hoy calza una línea de
`clue.json`. Diferencia real: `EventoIn.model_dump()` siempre incluye los 3
campos opcionales (aunque sea con `null`), mientras que las filas de
`clue.json` a veces los omiten directamente — pero `Fase2_limpieza.ipynb`
(`clean_record()`) ya tolera esto (default de `role`, flatten de `location`
con manejo de ausencia).

## 2. `Fase1_analisis.ipynb` — entropía (`user_profile_entropy.csv`)

Cálculo real (celdas del notebook):

```python
user_type_counts = defaultdict(Counter)
with open(DATA_PATH, 'r', encoding='utf-8') as f:
    for line in tqdm(f, total=total_events):
        record = json.loads(line)
        if record.get('uidType') == 'name':
            user_type_counts[record['uid']][record['type']] += 1
```

```python
from scipy.stats import entropy
for uid, type_counter in user_type_counts.items():
    values = list(type_counter.values())
    ent = entropy(values, base=2)
    ...
user_profile_df.to_csv('../data/user_profile_entropy.csv', index=False)
```

Entropía de Shannon del campo `type`, por `uid`, sobre un `Counter` de
frecuencias — no `value_counts`/pandas, un `Counter` manual acumulado en un
pase único sobre todo `clue.json` (50.5M líneas).

**Tal como está escrito**: un pase completo por corrida, sin checkpoint, sin
estado persistido entre corridas — `user_type_counts` se reconstruye desde
cero cada vez.

**Matemáticamente**: sí sería aditivo/incremental en principio. La entropía se
deriva pura y exclusivamente de una tabla de conteos por `uid` — eventos
nuevos solo necesitarían `counts[uid][tipo] += 1` y recalcular la entropía
sobre el vector de conteos actualizado (pequeño), sin releer eventos crudos
históricos. Esto es distinto de, por ejemplo, una percentil basada en rank,
que sí necesitaría la distribución completa.

**Caveat explícito**: el notebook no implementa nada de esto — ninguna
persistencia de contadores, ningún path de actualización parcial. La
conclusión de "en principio incremental" es inferencia sobre la matemática
del cálculo, no algo confirmado por código existente.

## 3. `Fase2_limpieza.ipynb` / `Fase3_engineering.ipynb` — global vs. chunkeable

**Fase2**: limpieza genuinamente row-wise/streaming — `clean_record()` por
línea, sin dedup ni estadística global calculada in-situ, flush a Parquet
cada `CHUNK_SIZE = 500_000` filas. Sin embargo, tiene una dependencia oculta
de dataset completo: la clasificación `entity_category` (`service_accounts`,
`valid_users`, `low_activity_users`) viene de `user_profile_entropy.csv`
(salida de Fase1, full-history) con umbrales estáticos
(`SERVICE_ACCOUNT_VOLUME_THRESHOLD = 500_000`, `LOW_ACTIVITY_THRESHOLD = 20`).
Un `uid` que no está en ese CSV cae en `unclassified` y **se descarta
silenciosamente** (`if category == 'unclassified': continue`).

**Fase3**: features por-usuario o por-ventana acotada —
`time_delta_sec = df_valid.groupby('uid')['time'].diff()`,
`country_changed`/`type_changed` vía `shift(1)`, secuencias LSTM de 50 eventos
no solapadas — todas estas en principio correrían bien sobre un lote chico
sin el resto del histórico. Pero hay **dos ajustes globales**:

```python
X_flat_scaled = scaler.fit_transform(X_flat)          # todas las secuencias LSTM
agg_features_scaled[...] = scaler_iso.fit_transform(agg_features[...])  # agregados IsoForest
```

Ambos `StandardScaler()` se re-fitean sobre todo el corpus en cada corrida.
Los scalers fiteados SÍ se persisten a disco
(`data/feature/scaler_lstm.pkl`, `data/feature/scaler_isoforest.pkl`,
`data/feature/type_encoding.pkl`), pero **ningún código actual los recarga
con `.transform()` sobre datos nuevos** — el único lugar que los lee es
`scripts/_audit_common.py`, y solo usa `inverse_transform()` sobre arrays ya
escalados (auditoría, no producción).

**Conclusión de esta sección**: Fase2 es estructuralmente chunkeable pero
depende de un CSV full-history para no descartar usuarios; Fase3 tiene
código que, tal como está, refitea escala sobre lo que sea que se le pase —
alimentarlo con un lote chico nuevo produciría una escala estadísticamente
distinta/inconsistente respecto al modelo histórico, aunque los scalers ya
guardados podrían en teoría reusarse con `.transform()` si se cambiara el
código para hacerlo.

## 4. Reproceso completo vs. inyección incremental

Con lo anterior: el pipeline, **tal como está escrito hoy**, no soporta
inyección incremental end-to-end. Haría falta, como mínimo:

- (a) Refrescar/actualizar `user_profile_entropy.csv` de forma que usuarios
  nuevos no caigan en `unclassified` y se descarten.
- (b) Cambiar `Fase3_engineering.ipynb` para cargar
  `scaler_lstm.pkl`/`scaler_isoforest.pkl` y aplicar `.transform()` en vez de
  re-`fit_transform()`.

Ninguno de los dos existe en el código actual. La única vía que funciona
**sin tocar ningún notebook**: generar un archivo con la misma forma de
`clue.json` a partir de todo el histórico acumulado en `eventos_crudos`
(viejo + nuevo) y correr `Fase1`-`Fase6` completo de nuevo sobre ese
archivo — reprocesando todo, no solo lo nuevo.

La inyección incremental es viable en teoría (la matemática de Fase1 es
aditiva, los scalers de Fase3 ya se persisten y en principio son reusables),
pero requeriría escribir código nuevo que hoy no existe. **No asumir que
"reentrenamiento periódico" ya significa "incorporar solo lo nuevo"** — con
el código actual, significa correr el pipeline completo sobre todo el
histórico acumulado.

## 5. Referencia desactualizada del criterio de regresión (RF-19, punto aparte)

Verificado por grep sobre el árbol completo: **`CLAUDE.md` y
`docs/general/estado_casos_de_uso.md` no contienen** la frase "MISMATCH
conocido", `0.920245` ni `big-maroon-lynx-radiocontroller` — cero
coincidencias en ninguno de los dos archivos. La premisa de que la
referencia desactualizada vive ahí no se sostiene; no se tocó ninguno de los
dos.

La frase vive en dos lugares reales, ninguno de los cuales necesitaba
edición:

- `docs/general/accion1_modo_usuario_nuevo.md:74-76` — sesión fechada
  2026-08-11, rama sin mergear `coldstart-mejoras-pre18`: `"Línea base = 1
  MISMATCH conocido, ninguno más"`. Es el registro histórico exacto de esa
  corrida puntual (pre-Fase 2a) — correcto para su momento, mismo patrón que
  `docs/general/sesiones_NN.md`. Reescribirlo para reflejar el estado actual
  falsificaría el historial de esa sesión — no se tocó.
- `docs/general/rf19_validacion_e2e.md:28-51` — sesión de hoy, rama actual.
  **Ya contiene la corrección inline**: documenta las 6 discrepancias
  actuales (5 de rampa temprana por el blend de `personal_baseline` + la
  conocida de `big-maroon-lynx-radiocontroller`) como línea base real,
  explica por qué el criterio de "1 mismatch" estaba desactualizado, y cita
  `sesiones_42.md`-`sesiones_49.md` como investigación ya cerrada de esas 6.

**No quedó ninguna referencia viva sin corregir.** No se hizo ningún cambio
de archivo para este punto — el hallazgo es que ya estaba resuelto donde
importaba (el doc de hoy), y el otro lugar es un log histórico que no debe
tocarse.

## Qué no se hizo en esta sesión

No se propuso código de adapter, no se modificó `eventos_crudos` ni ningún
notebook, no se commiteó ni pusheó nada. La decisión entre reproceso
completo vs. inyección incremental (y si vale la pena invertir en (a)/(b)
del punto 4) queda para la sesión siguiente, a criterio del autor.
