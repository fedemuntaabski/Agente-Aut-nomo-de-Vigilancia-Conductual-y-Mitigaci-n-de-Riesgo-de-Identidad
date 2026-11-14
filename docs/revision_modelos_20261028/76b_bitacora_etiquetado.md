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
- 12/11 **F5, consistencia propia:** 40 casos reetiquetados (`consistencia.py`, semilla 20261112, `consistencia_r2.csv`). Veredicto: acuerdo 40 de 40. Categoría: 38 de 40, kappa 0,91 (C046 `automatizacion` → `ninguna`; C053 `recursos_nuevos` → `automatizacion`). No se corrige nada. Vale poco para los positivos: la muestra trae un solo `merece_revision` (C106) y lo recordaba.
- 12/11 **F6, congelado:** `etiquetas_claude.csv` (403) y `consistencia_r2.csv` (40) quedan fijos en este commit. Clave sin abrir hasta acá; SHA-256 esperado `2d15124a…c0e6`.
- 12/11 Congelado en `228b98c`. **F7:** SHA-256 de `clave.csv` verificado (`2d15124a…c0e6`) y recién ahí abierta. `cruzar.py` → `etiquetado/cruce.md`. Provisional, sin confirmar: 14 de 163 alertas `merece_revision` (8,6 %, IC 3,9 a 15,0); 14 de 105 en las de origen ISO, 0 de 58 en las de solo novedad; 3 de 240 días sin alerta de la muestra `merece_revision` (1,05 % ponderado, IC 0 a 3,8). Ninguna etiqueta se toca después de esto.
- 13/11 Sesión retomada. Timer `60a39a00` vivo. **F8:** `paquete.py` → `etiquetado/planilla_analista.csv` (versionada, sin respuestas), y en `data/sandbox/20261111/etiquetado/`: `revision.html` (2 MB, un archivo), `LEEME_analista.md`, `paquete_analista.zip` (407 archivos, sin clave ni mapa). Página probada: lógica con Node y DOM de mentira (confirmar, corregir, exportar; el CSV exportado coincide con la planilla en las 10 columnas de etiqueta) y captura con Edge sin ventana. No se probó con un navegador a mano.
- 13/11 **F9, cierre.** `77_etiquetado_resultado.md`, `78_plan_confirmacion_etiquetas.md`; actualizados `METRICAS_SISTEMA.md` §1.0b, `LIMITACIONES_Y_ESTADO.md` §17, `01_decisiones.md` (P-97 a P-100), `README.md` y `docs/contexto/estado_modelos.md`. Verificación: SHA-256 de los 9 artefactos igual a `hash_inicial.json`; `git diff 18db631..HEAD -- api agent frontend scripts/models models` vacío; `etiquetas_claude.csv` sin cambios desde `228b98c`; `pytest api/tests/test_clasificacion_benchmark.py` 9 de 9. Timer cancelado después del último push.

## Desvíos
- **Plan F3, piloto:** el plan decía "20 días fuera de la muestra". Como la muestra incluye todas las alertas, los días post-corte que quedan fuera son todos sin alerta: un piloto sacado de ahí me diría de antemano que son días sin alerta. El piloto sale de días **previos al corte** de los mismos usuarios (fuera del universo evaluado): 10 al azar y 10 entre los de más operaciones sensibles o más volumen, elegidos por conteos descriptivos, sin score.
- **Protocolo, `severidad`:** el plan decía 1 a 3; se agrega 0 para los que no son `merece_revision`.
- **Plan, fichas:** el plan decía leer solo `clean_valid_*`; se suma `clean_low_activity_*` por los 3 usuarios de arriba.
- **Cegado:** para depurar el punto anterior imprimí qué usuarios enmascarados no tenían eventos (`U07`, `U28`, `U53`) y su total de eventos. No dice nada del score; sí me dice que esos 6 casos son de usuarios casi sin historia.
- **Plan F5, muestra de consistencia:** el plan decía 40 al azar entre los 403. Se sortean entre C001 y C211: son los casos cuya primera etiqueta ya no estaba en el contexto de trabajo al hacer la segunda pasada (`caso_id` es aleatorio, así que es una mitad al azar). Aun así recordaba el veredicto de 4 de los 40: C106 (`merece_revision`) y C203, C205 y C211 (`no_merece`). La categoría no la recordaba en ninguno.
- **Plan F8, página HTML:** el plan decía `fichas.py --html`. Se hizo un script aparte, `paquete.py`, que arma planilla, página y zip desde las fichas ya generadas, sin releer los eventos.
- **Planilla, columnas:** la fecha de revisión se llama `fecha_revision` (el plan decía `fecha`) para no pisar la fecha del caso.
