# Etiquetado de CLUE DEV

Juicio de triage sobre usuario-días reales de CLUE DEV: «con esta ficha delante, ¿un analista SOC razonable abriría el caso?». No es verdad de ataque.

| Archivo | Contenido |
|---|---|
| [protocolo_etiquetado.md](protocolo_etiquetado.md) | Criterios de etiquetado, fijados antes de ver casos |
| [etiquetas_finales.csv](etiquetas_finales.csv) | Todas las etiquetas (2.251 usuario-días) |
| [clave.csv](clave.csv) | Usuario, fecha, estrato, peso y puntajes del modelo de los casos de la ronda 1 |
| [consistencia_r2.csv](consistencia_r2.csv) | Re-etiquetado propio de 40 casos para medir consistencia |
| [cruce.md](cruce.md), [resultado_provisional.md](resultado_provisional.md) | Resultado del etiquetado provisional |

## Columnas de `etiquetas_finales.csv`

| Columna | Descripción |
|---|---|
| `ronda` | R1 a R5 |
| `caso_id` | Identificador del caso dentro de su ronda |
| `usuario`, `fecha` | Usuario enmascarado (`U01`…`U63`) y día UTC |
| `veredicto` | `merece_revision`, `no_merece` o `no_se_puede_saber` (etiqueta final, validada por la analista) |
| `categoria`, `categoria_2` | Categoría principal y secundaria (ver el protocolo) |
| `severidad`, `confianza`, `comentario` | Severidad (0 a 3), confianza (1 a 3) y comentario de la etiqueta final |
| `revision` | R1: `confirmada` o `corregida` respecto de la etiqueta provisional; resto: `analista_a_ciegas` |
| `cifra_oficial` | `si` para R1 a R3 (la referencia de las métricas); R4 y R5 se informan por separado |
| `*_provisional` | Etiquetado provisional de la ronda 1, con su motivo y evidencia |
| `repeticion_*` | En 40 casos de R1, la etiqueta que la analista volvió a poner a ciegas (medida de consistencia) |

Los scripts leen este archivo a través de `scripts/etiquetado/etiquetas.py`. Los pesos de muestreo y las alertas usados en las uniones están en `reports/evaluacion_comparticion/diseno_muestra_r3.csv` y `diseno_muestra_r4.csv`.
