# Cruce de etiquetas contra las alertas del default (ISO + novedad), CLUE DEV

Casos 403 (alertas 163, sin alerta 240 que representan 5969 días). Revisados por el analista: 0; veredictos cambiados: 0.

## Alertas: veredicto

| grupo | alertas | merece_revision | no_merece | no_se_puede_saber |
|---|---|---|---|---|
| todas | 163 | 14 | 148 | 1 |
| origen ISO | 105 | 14 | 90 | 1 |
| solo novedad | 58 | 0 | 58 | 0 |

## Precisión de alertas frente al juicio de revisión

| grupo | valor | IC 95 % (bootstrap por usuario) |
|---|---|---|
| todas las alertas | 8.6% | 3.9% a 15.0% |
| origen ISO | 13.5% | 7.6% a 30.4% |
| solo novedad | 0.0% | no informa (sin variación en la muestra) |
| sin el usuario con más alertas (U34, 56) | 9.4% | 3.2% a 17.0% |
| solo etiquetas con confianza 2 o 3 | 8.3% | 3.6% a 14.9% |

## Días sin alerta que merecían revisión (estimación ponderada)

| grupo | valor | IC 95 % (bootstrap por usuario) |
|---|---|---|
| proporción de los días sin alerta | 1.05% | 0.00% a 3.80% |
| días estimados sobre 5969 | 63 | 0 a 227 |

| estrato | muestra | merece_revision | días que representa cada caso |
|---|---|---|---|
| usuario_con_alertas/bajo | 60 | 1 | 58.5 |
| usuario_con_alertas/medio | 60 | 0 | 7.9 |
| usuario_sin_alertas/bajo | 60 | 0 | 30.9 |
| usuario_sin_alertas/medio | 60 | 2 | 2.1 |

## Categoría principal

| categoría | en alertas | en la muestra sin alerta | de ellas merece_revision (alerta / sin alerta) |
|---|---|---|---|
| automatizacion | 89 | 111 | 0 / 0 |
| ninguna | 22 | 112 | 0 / 0 |
| comparticion_externa | 17 | 12 | 3 / 2 |
| descarga_masiva | 18 | 2 | 8 / 1 |
| volumen_atipico | 9 | 1 | 0 / 0 |
| borrado_masivo | 4 | 1 | 3 / 0 |
| horario_atipico | 2 | 1 | 0 / 0 |
| recursos_nuevos | 1 | 0 | 0 / 0 |
| fallos_login | 1 | 0 | 0 / 0 |

## Casos merece_revision y no_se_puede_saber

| caso | usuario | alerta | origen | veredicto | categoría | severidad | confianza |
|---|---|---|---|---|---|---|---|
| C002 | U59 | sí | iso | merece_revision | comparticion_externa | 1 | 2 |
| C008 | U09 | sí | iso | merece_revision | descarga_masiva | 2 | 2 |
| C013 | U13 | sí | iso | merece_revision | descarga_masiva | 1 | 2 |
| C085 | U04 | sí | iso | merece_revision | borrado_masivo | 2 | 3 |
| C106 | U34 | sí | iso | merece_revision | descarga_masiva | 2 | 3 |
| C113 | U15 | sí | iso | merece_revision | comparticion_externa | 1 | 2 |
| C116 | U34 | sí | iso | merece_revision | descarga_masiva | 2 | 2 |
| C138 | U37 | no | — | merece_revision | comparticion_externa | 1 | 2 |
| C156 | U59 | sí | iso | merece_revision | descarga_masiva | 1 | 2 |
| C180 | U28 | sí | iso | no_se_puede_saber | fallos_login | 0 | 2 |
| C223 | U27 | no | — | merece_revision | descarga_masiva | 1 | 2 |
| C224 | U04 | sí | iso | merece_revision | comparticion_externa | 2 | 2 |
| C226 | U34 | sí | iso | merece_revision | descarga_masiva | 2 | 3 |
| C254 | U34 | sí | iso | merece_revision | descarga_masiva | 2 | 3 |
| C282 | U04 | sí | iso | merece_revision | borrado_masivo | 2 | 3 |
| C295 | U49 | sí | iso | merece_revision | descarga_masiva | 1 | 2 |
| C349 | U17 | no | — | merece_revision | comparticion_externa | 1 | 2 |
| C364 | U09 | sí | iso | merece_revision | borrado_masivo | 1 | 1 |
