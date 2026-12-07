# 5. Ítem 10: crítico con dos señales: **no pasa** (flag apagado)

Implementación: `api/app/scoring/hybrid_service.py` (`critico_dos_senales`, `senales_critico`; flag `SCORING_CRITICO_DOS_SENALES=1`, **apagado por defecto**). Si el nivel es `critico` y hay menos de dos señales entre {ubicación nueva, exposición, `risk_score_hibrido` ≥ 90}, la acción pasa a la de `alto` y el motivo lo dice. Nivel, score y notificación no cambian. Tests: `api/tests/test_critico_dos_senales.py`. El flag se agregó a la lista de `a3_replay.py`.

| criterio | resultado |
|---|---|
| (a) demo en proceso con VPN (`ensayo_demo_pep.py`) sigue en `terminar_y_denegar` | **no**: sin el flag, crítico y terminar+denegar en el evento 41; con el flag, el ensayo falla ("ningún veredicto pidió terminar_y_denegar"): con VPN el score queda entre 77 y 89, la ubicación es la única señal |
| (a') la misma demo con `--exponer` y el flag | sí: exposición (evento 11) + ubicación → terminar+denegar desde el evento 42 |
| (b) DEV: críticos que perderían la acción | **5 de 5** (U de 2022-07-20 y 4 días de un mismo usuario en dic-2021): todos son crítico **solo por score** (90,5–96,4), sin ubicación ni exposición |
| (c) tests | `test_critico_dos_senales.py` y `test_ubicacion_service.py` verdes |

**Lectura.** Hoy el crítico tiene dos orígenes que nunca coinciden en los datos: en CLUE, el score solo (no hay países nuevos); en la demo, la ubicación sola. Exigir dos señales apaga la acción destructiva en los dos. La política solo tiene sentido si la demo pasa a ser la de exposición + VPN (`--exponer`); es una decisión del autor, no del goal. El código queda detrás del flag, apagado.
