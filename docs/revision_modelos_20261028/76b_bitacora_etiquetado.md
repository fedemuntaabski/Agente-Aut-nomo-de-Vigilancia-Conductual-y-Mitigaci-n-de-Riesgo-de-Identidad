# Bitácora del `/goal` de etiquetado (11/11)

Plan `76_`, protocolo `11j_`, estado `76c_`. Salidas en `data/sandbox/20261111/etiquetado/`.

- 13:41 Timer `60a39a00` creado (`7,27,47 * * * *`), primer acto tras aprobar el plan.
- 13:43 Rama `analysis/etiquetado-clue` desde `demo/aws-video3` (`18db631`). Plan copiado a `76_`.
- 13:46 SHA-256 de los 9 artefactos: iguales a `g6` (`hash_inicial.json`).
- 13:55 `11j_` escrito antes de ver casos. Para escribirlo se consultó solo el vocabulario de CLUE (44 tipos y claves de `params`, agregado de los 291 usuarios válidos), ningún usuario-día.

## Desvíos
- **Plan F3, piloto:** el plan decía "20 días fuera de la muestra". Como la muestra incluye todas las alertas, los días post-corte que quedan fuera son todos sin alerta: un piloto sacado de ahí me diría de antemano que son días sin alerta. El piloto sale de días **previos al corte** de los mismos usuarios (fuera del universo evaluado): 10 al azar y 10 entre los de más operaciones sensibles o más volumen, elegidos por conteos descriptivos, sin score.
- **Protocolo, `severidad`:** el plan decía 1 a 3; se agrega 0 para los que no son `merece_revision`.
