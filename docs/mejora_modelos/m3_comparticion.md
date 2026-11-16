# M3. Variable de compartición externa (criterio escrito antes de medir, 16/11)

**Hipótesis (T4d):** compartir hacia afuera es el punto flojo. De los 5 casos `merece_revision` sin alerta, 2 son `comparticion_externa`, y en la muestra sin alerta 2 de 12 casos de esa categoría merecían revisión.

## Candidato (uno solo)
El IF vigente (sin país: `n_distinct_countries` constante en train) **más una 9.ª columna `n_share_events`**: conteo diario UTC de los 8 tipos de `SHARE_TYPES_V2` (`scripts/_score_common.py`), escalado con `StandardScaler` igual que el resto en Fase3.
- Lo demás queda igual: corte 2021-08-02, 200 árboles, contamination 0,02, random_state 42, mismas filas de train.
- Calibración: los nudos 0,80/0,95/0,99 se recalculan del candidato (`export_iso_calibracion.py`, mismo procedimiento).
- No se usa el feature set `v2` completo: cambia además los tipos de archivo, la zona horaria y la entropía, y eso es M4 (zona) o una pregunta aparte.

## Procedimiento
1. **Factibilidad fuera de línea** (sandbox `data/sandbox/20261116/mejora/m3/`):
   - se calculan los features desde los eventos y se reproduce una columna escalada vigente (`n_events`) como control de que la agregación y el escalado son los mismos;
   - se entrena el candidato, se puntúan los días DEV post-corte (ISO, calibración, decaimiento, `regla_piso`; la regla de ubicación da 0 en CLUE DEV) y se calculan las métricas del gate;
   - **control:** el mismo recorrido con el IF vigente tiene que reproducir el 1,81 % / 5,19 % vigente (±0,001). Si no lo reproduce, se frena.
2. Solo si pasa el punto 1: integración en la API (feature set nuevo, opt-in en config), `puntuar.py` con la raíz del candidato, regresión, paridad, suites y demo.

## Criterio (todas deben cumplirse)
1. **Gate RF-21:** FPR ≥ alto DEV ≤ vigente + 0,01 y p90 semanal ≤ vigente + 0,01.
2. **Conserva las 14** alertas `merece_revision` (nivel ≥ alto el mismo usuario-día).
3. **Etiquetado a ciegas de verdad** de las alertas nuevas: lote mezclado con señuelos (días sin alerta del mismo estrato, 1 por cada alerta nueva), generado por un script que **no imprime fechas, tipos ni el origen** de cada caso.
4. **Se promueve solo si la precisión provisional no baja** (merece / alertas, con IC por bootstrap de usuarios), respecto del 12,61 % vigente (14 de 111).
5. Si el punto 1 no da 0 diferencias en la regresión por un motivo estructural, queda como resultado negativo.

Las etiquetas de DEV dan una elección optimista y se declara así.

## Resultado (16/11)

### Paso 1: factibilidad fuera de línea
`data/sandbox/20261116/mejora/m3/factibilidad.py` → `resultado_factibilidad.json`.

**Controles:**
- la agregación reproduce `n_events` en el 99,985 % de las 61.284 filas del parquet de Fase3;
- la media cruda coincide con `scaler.mean_`.

| | FPR ≥ alto DEV | p90 semanal | alertas | crítico | anómalos IF en test |
|---|---|---|---|---|---|
| control (IF vigente, mismo recorrido) | 1,805 % | 5,185 % | 111 | 0,10 % | 0,83 % |
| referencia vigente (`scores_t4c_final_dev`) | 1,810 % | 5,185 % | 111 | — | 0,83 % |
| **candidato + `n_share_events`** | **2,310 %** | **5,479 %** | 142 | 0,08 % | 1,37 % |
| límite del gate (vigente + 0,01) | 2,810 % | 6,185 % | | | |

- **Criterio 1 (gate): pasa.**
- **Criterio 2: pasa.** Conserva las 14 y además alerta C138 (`comparticion_externa`), uno de los 3 casos que merecían revisión sin alerta. Cambian 57 usuario-días: 44 alertas nuevas y 13 que se pierden, todas `no_merece`.
- Salvedad: la réplica con 8 columnas no reproduce bit a bit al IF vigente, porque el orden de las filas de train difiere del de `iso_sin_pais.py`. La comparación candidato contra vigente incluye ese ruido de entrenamiento.

### Paso 1b: etiquetado a ciegas (criterio 3)
- `armar_lote.py` arma el lote: 36 alertas nuevas sin etiqueta previa (las otras 8 ya tenían) y 36 señuelos (días sin alerta en ambos modelos, mismos usuarios).
- El orden se mezcla con semilla 0. La clave va a `clave_m3.csv` (SHA-256 en `clave_m3.sha256`) y el script no imprime nada del caso.
- Las fichas salen de `scripts/etiquetado/fichas.py`, sin scores. Se etiquetó con `protocolo_etiquetado.md` sin abrir la clave. Etiquetas en `lote/etiquetas_m3.csv` (SHA-256 en `etiquetas_m3.sha256`).

| tipo (de la clave, abierta al final) | merece_revision | no_merece |
|---|---|---|
| alerta nueva | 6 | 30 |
| señuelo | 0 | 36 |

Los 6 son `comparticion_externa`: links públicos o edición pública sobre carpetas con contenido previo, o sacar la clave por primera vez.

**Criterio 4 (precisión provisional, con todas las alertas etiquetadas):**

| | alertas | merece | precisión | IC 95 % (bootstrap por usuario) |
|---|---|---|---|---|
| vigente | 111 | 14 | 12,61 % | 7,1–29,6 % |
| **candidato** | 142 | 21 | **14,79 %** | 9,4–25,8 % |

**Pasa:** no baja.

Salvedades declaradas:
- el etiquetador conocía la hipótesis (compartición) aunque no el origen de cada caso;
- las etiquetas son provisionales, de un solo etiquetador, igual que las 403 anteriores;
- la elección se hace con DEV y es optimista;
- 0 de 36 señuelos merecían revisión: el lote no infló los `merece`.
