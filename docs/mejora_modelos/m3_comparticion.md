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

## Resultado
(se completa después de medir)
