# Bitácora del `/goal` de etiquetado (11/11)

Plan `76_`, protocolo `11j_`, estado `76c_`. Salidas en `data/sandbox/20261111/etiquetado/`.

- 13:41 Timer `60a39a00` creado (`7,27,47 * * * *`), primer acto tras aprobar el plan.
- 13:43 Rama `analysis/etiquetado-clue` desde `demo/aws-video3` (`18db631`). Plan copiado a `76_`.
- 13:46 SHA-256 de los 9 artefactos: iguales a `g6` (`hash_inicial.json`).
- 13:55 `11j_` escrito antes de ver casos. Para escribirlo se consultó solo el vocabulario de CLUE (44 tipos y claves de `params`, agregado de los 291 usuarios válidos), ningún usuario-día.
- 14:05 `muestra.py`: 403 casos (163 + 240) de 56 usuarios. SHA-256 de `clave.csv`: `2d15124a3b8ffeb0f4c984ab075259c6a76beaed76ec7c99cca4b0f09d02c0e6`. Clave sin abrir.
- 14:10 a 15:05 `fichas.py` y piloto de 20 días previos al corte. Ficha ajustada cuatro veces (ver `11j_` §9). Los 20 del piloto: `no_merece`.
- 15:10 Tres usuarios DEV (`U07`, `U28`, `U53`) no están en `clean_valid_*`: son `low_activity` (5 a 16 eventos en todo CLUE). `fichas.py` ahora lee también `clean_low_activity_*`. Para verlo se miró solo el mapa de uid y conteos de eventos, no la clave. Regla de `no_se_puede_saber` precisada antes de congelar.
- 15:15 403 fichas generadas: mediana 4,2 KB, ninguna con palabras de score o nivel. Tres fichas al azar coinciden con el crudo en total y por tipo.
- 15:20 **Protocolo `11j_` congelado** en este commit. Desde acá, cambios solo como enmienda.
- 14:13 F4: 120 de 403 anotados ({'no_merece': 113, 'merece_revision': 7}). Enmiendas 1 (ficha) y 2 (barridas de varios días) en `11j_` §10. Clave sin abrir.
- 11/11 20:52 Timer: sesión retomada tras corte por límite de uso. F4, 140 de 403 anotados. Último push `18ec8a6`. Clave sin abrir.
- 11/11 20:54 F4: 200 de 403 anotados ({'no_merece': 190, 'merece_revision': 9, 'no_se_puede_saber': 1}). Clave sin abrir.
- 12/11 F4: 240 de 403 anotados ({'no_merece': 227, 'merece_revision': 12, 'no_se_puede_saber': 1}). Sesión retomada tras compactar contexto. Clave sin abrir.
- 12/11 F4: 300 de 403 anotados ({'no_merece': 284, 'merece_revision': 15, 'no_se_puede_saber': 1}). Clave sin abrir.
- 12/11 F4, C352: la ficha muestra que la carpeta que `U04` vacía en C282 (13.887 borrados, ya anotado `merece_revision`) la había subido él mismo cuatro días antes. C282 es de un lote cerrado y no se toca (`11j_` §7.3); queda como observación para el analista y para `77_`.
- 12/11 **F4 terminada:** 403 de 403 anotados ({'no_merece': 385, 'merece_revision': 17, 'no_se_puede_saber': 1}). CSV validado (403 casos únicos, enums, motivo y evidencia no vacíos). Clave sin abrir.

## Desvíos
- **Plan F3, piloto:** el plan decía "20 días fuera de la muestra". Como la muestra incluye todas las alertas, los días post-corte que quedan fuera son todos sin alerta: un piloto sacado de ahí me diría de antemano que son días sin alerta. El piloto sale de días **previos al corte** de los mismos usuarios (fuera del universo evaluado): 10 al azar y 10 entre los de más operaciones sensibles o más volumen, elegidos por conteos descriptivos, sin score.
- **Protocolo, `severidad`:** el plan decía 1 a 3; se agrega 0 para los que no son `merece_revision`.
- **Plan, fichas:** el plan decía leer solo `clean_valid_*`; se suma `clean_low_activity_*` por los 3 usuarios de arriba.
- **Cegado:** para depurar el punto anterior imprimí qué usuarios enmascarados no tenían eventos (`U07`, `U28`, `U53`) y su total de eventos. No dice nada del score; sí me dice que esos 6 casos son de usuarios casi sin historia.
