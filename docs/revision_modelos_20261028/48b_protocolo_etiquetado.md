# Protocolo de etiquetado de alertas de CLUE (R6, preparado, sin ejecutar)

Sirve para **precision por detector**, no para recall (`45_`). Juzga si una alerta merecía la atención de un analista, no si hubo un ataque: en CLUE no hay dueño de cuenta para confirmar. Ejecutarlo requiere que el autor decida quién etiqueta (decisión 4 de `47_`).

## Muestra [V]
120 alertas reales de CLUE DEV post-corte, 40 por detector, elegidas al azar con semilla fija entre las **exclusivas** de R1 (ISO 745, LSTM 423, Markov 123). Con 40 alertas el IC 95 % de una precision intermedia es de ±15 p.p. aproximadamente [I]: sirve para diferencias grandes.

Archivos (gitignorados, en `data/sandbox/20261030/g5/`): `r6_planilla_etiquetado.csv` (lo que ve el analista: `alerta_id`, `uid`, `date` y columnas vacías) y `r6_clave_detector.csv` (clave `alerta_id` → detector). **La clave no se abre hasta terminar.**

## Procedimiento
1. Dos revisores (`09_` idea 9), por separado. No ven detector, score ni nivel.
2. Ven los eventos reales de ese usuario-día y los 30 días previos, con los identificadores seudonimizados de CLUE.
3. Por alerta completan `veredicto`: `merece_revision`, `no_merece` o `no_se_puede_saber`; `confianza` (1-3) y `motivo` en una línea.
4. Desacuerdos: se reporta el kappa de Cohen antes de resolver; un tercero o la discusión resuelve solo después.
5. Se abre la clave. Se reporta precision por detector con IC 95 % bootstrap por usuario: `merece_revision / (merece_revision + no_merece)`, y aparte el % de `no_se_puede_saber`.

## Lectura fijada de antemano
- Markov se mantiene si su precision en exclusivas supera a la de ISO con IC de la diferencia sin 0 (`47_`, criterios).
- LSTM: se usa como evidencia contra o a favor del retiro, con el mismo criterio contra ISO.
- Se advierte: es juicio humano sobre un dominio de nube; no se transfiere al agente.
