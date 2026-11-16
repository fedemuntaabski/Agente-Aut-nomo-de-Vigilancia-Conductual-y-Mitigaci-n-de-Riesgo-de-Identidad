# HEIAuthRisk: regla de ubicación contra la etiqueta del proveedor (16/11)

Ficha y revisión: `relevamiento_datasets.md`, sección "Revisión de HEIAuthRisk". Datos en `data/heiauthrisk/` (sin versionar).

- Fuente: zip de Zenodo 24125312, MD5 `ab6ec047e9aa7d41908aef9c82d3cbf2` verificado.
- Archivo: `extraido/salomaopena-HEIAuthRisk-9de59d0/public/data/HEIAuthRisk_public_v1.csv`.
- Contenido: 73.527 eventos, 12.190 actores, 7.196 con `provider_suspicious = 1`, 23 países (Angola 47.313 y Brasil 25.281). Son los mismos conteos del manifiesto. El "66.330" negativos del README es un error de tipeo: son 66.331.

## Protocolo (escrito y commiteado antes de medir)

**Qué se mide:** si la regla de ubicación del camino por defecto (`ubicacion_service`, nivel mínimo `critico`) marca los mismos logins que el detector de login sospechoso de Google, en datos reales.

**Qué no es:** recall ni precisión de ataques. `provider_suspicious` es la señal de otro detector, no verdad de fondo (lo dicen los autores). Además, ese detector y la regla miran lo mismo (red y país), así que **un acuerdo alto se lee como coherencia entre detectores, no como detección**.

**Simulación:**
- Se usa `scripts/benchmark/puntuar.ubicacion_por_dia`, la misma función que usa el gate RF-21, con la historia de `markov_service.historia_iso`.
- Los eventos van por actor y en el orden canónico del manifiesto (`event_time_hour_utc` y después `event_id`). El país es `ip_country`.
- La hora está truncada en la versión pública; el día UTC no cambia por eso.

**Unidades:**
1. **Evento.** La regla marca el login si el día tiene la regla activa a partir de ese evento: el estado de `ubicacion_service.actualizar` devuelve el país del disparo. Etiqueta: `provider_suspicious`.
2. **Usuario-día.** El día es positivo si algún login del día tiene `provider_suspicious = 1`. El día queda marcado si la regla disparó ese día.

**Métricas:** prevalencia, precisión, recall, F1, FPR y **lift** (precisión / prevalencia). IC 95 % por bootstrap sobre actores, con 1.000 réplicas y semilla 0.

**Criterio fijado antes de medir:** la regla **concuerda con el detector del proveedor por encima del azar** si el límite inferior del IC 95 % del lift, por usuario-día, es mayor que 1. Si no, se declara que no concuerda. No hay umbral de "bueno": la cifra se reporta tal cual.

**Control:** % de eventos marcados con `is_new_country = 1` o `country_changed = 1` (columnas del dataset). Se espera que sea alto, porque la regla y esas columnas miran lo mismo. Si es bajo, la simulación está mal armada y se frena.

**Qué no cambia:** el default, los artefactos y el contrato del evento. Esta medición no decide nada.

## Resultados

`python scripts/evidencia/heiauthrisk_regla.py` → `reports/heiauthrisk/regla.json` (16/11). El recorrido por evento coincide exactamente con `puntuar.ubicacion_por_dia` (assert).

**Control:** el 80,5 % de los eventos marcados tiene `is_new_country` o `country_changed` = 1. La simulación está bien armada. El resto se explica por la ventana de 90 días de la regla, que el dataset no tiene.

| unidad | n | marcados por la regla | prevalencia de la etiqueta | precisión | recall | FPR | lift (IC 95 %) |
|---|---|---|---|---|---|---|---|
| evento | 73.527 | 349 (0,47 %) | 9,79 % | 8,0 % | 0,39 % | 0,48 % | 0,82 (0,51 a 1,18) |
| **usuario-día** | 57.389 | 256 (0,45 %) | 10,55 % | 10,2 % (6,6 a 14,5) | 0,43 % | 0,45 % | **0,96 (0,62 a 1,37)** |

**Veredicto con el criterio previo: no concuerda.** La regla de ubicación no marca los logins que Google considera sospechosos más de lo que marcaría al azar. Cubre menos del 0,5 % de los positivos, y su precisión (10 %) es la misma que la prevalencia.

Lectura:
- La señal de Google no está guiada por el país. Coincide con el análisis de los autores, donde pesan más el tipo de login y la red que el país.
- En este dominio real, el país nuevo es raro (0,45 % de los usuario-días). Ahí es más tranquila que en IAM-UEBA (1,82 %): la tasa de disparos depende de la población.
- Sin verdad de ataque, esto **no dice que la regla falle en detectar ataques**: dice que es independiente del detector de Google. Lo que sí descarta es usar esta etiqueta como validación de la regla.
- La pregunta que no se contestó ("¿el sistema completo concuerda?") necesitaría un modelo de logins propio, porque el ISO de CLUE no aplica a un dominio de solo logins.
