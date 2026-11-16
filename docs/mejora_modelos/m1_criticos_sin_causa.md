# M1. Compañeros en crítico sin causa visible (16/11)

## Hallazgo (de `docs/devolucion_90/pendientes_medicion.md`)
Después de `demo/reset_toma.ps1` en la EC2 (release `20261116-103416-4e85d1d`), los 6 compañeros quedaron en `critico` con score 37–38 y motivo "Piso aplicado. Score ISO calibrado.", sin "ubicación nueva". `regla_piso` tiene tope en `alto`.

## Criterio (del plan, fijado antes)
Corregir la causa, no el síntoma; una prueba que falle antes y pase después; regresión `iso` en verde; `preparar_estado` sin "Usuarios fuera de bajo".

## Causa: dos defectos que se suman

1. **La regla de ubicación dispara con blobs anteriores a ella.** `reset_toma.ps1` vuelve a sembrar solo a Lucía; a los compañeros les manda un latido. Sus blobs de Redis se crearon con la release anterior, que no tenía la regla, así que `state.ubicacion` es `None`, pero tienen 5 días de historia (`con_historia=True`). En `ubicacion_service.actualizar`, el país de siempre (AR) no estaba en `paises`, y la condición "primer país con historia" lo tomó como nuevo: piso `critico` en el latido.
   - La hipótesis del plan (un evento *backdated* que se salta `ubicacion_service`) no explica el caso. Un evento backdated recalcula el nivel desde el score, y sin la regla no pasa de `alto`.
2. **El panel no muestra la causa.** `GET /usuarios/{uid}/score`, el endpoint que el panel consulta cada 2 s, **reconstruía** el motivo con `construir_motivo` y la explicación con `explicar_features`. En esa reconstrucción se perdían la frase de la regla de ubicación, la de la novedad y la línea "ubicación nueva: X". El POST sí las devolvía. `regla_piso_aplicada` (nivel ≠ nivel por score) daba True, y de ahí el engañoso "Piso aplicado".

## Reproducción en local (en proceso, sin EC2)
Se sembraron 5 días con `SCORING_PAIS_NUEVO_NIVEL=0` (equivale a la release vieja: `state.ubicacion` queda en `None`) y luego se mandó el latido con la regla encendida (`sembrar.jornada` / `sembrar._evento`):

| | nivel | score | motivo |
|---|---|---|---|
| antes, POST | critico | 37,0 | "… Nivel minimo critico por ubicacion nueva (AR), regla de ubicacion." |
| antes, GET (panel) | critico | 37,0 | "Piso aplicado. Score ISO calibrado." y sin línea de ubicación: **el síntoma de la EC2** |
| después, POST y GET | bajo | 37,0 | "Score ISO calibrado." |

La siembra normal (sin blob viejo) deja a todos en `bajo` antes y después del arreglo.

## Corrección
- `ubicacion_service.actualizar`: un estado `None` con historia se inicializa con el país visto y **no dispara**. Un cambio real de país en el mismo día sí dispara. Fuera de línea (`puntuar.ubicacion_por_dia`, `heiauthrisk_regla.py`), `estado=None` aparece solo en el primer evento de cada uid, y ahí `historia_iso` da siempre `False`: no cambia ninguna cifra.
- `routes.get_score`: devuelve `state.last_motivo` y `state.last_explicacion` (lo que calculó el POST). Solo reconstruye si el blob no los tiene.

## Pruebas (fallan antes, pasan después)
- `test_blob_sin_estado_de_ubicacion_no_dispara`.
- `test_get_score_conserva_motivo_y_explicacion_de_la_regla` (con artefactos).
- `test_pais_nuevo_con_historia_dispara_y_dura_el_dia` pasa a arrancar de `{"paises": {}}`: el caso que cubre (días previos sin país) en la API siempre tiene estado.
- Suite API: 559 passed.

## Verificación
- Regresión `iso`: ver "Resultado" abajo.
- `preparar_estado.ps1 -ApiUrlLocal`: se reemplaza por la reproducción en proceso con el mismo `sembrar.py` (la siembra completa da todo en `bajo`).
- **EC2:** el código no está desplegado. Hasta el próximo despliegue, `preparar_estado.ps1` completo (sin `-SoloLucia`) vuelve a sembrar a los compañeros y también los deja en `bajo`.

## Resultado
- `scripts/run_regression_test.py --camino iso` (16/11): 67.066 eventos y 1.923 usuario-días; **0 diferencias de nivel, |Δ| máximo 0,0**, 0 fallas (1.252 s).
- Suites: API 559 passed; agente 203 passed.
- **Criterio cumplido.** Se corrigió la causa (estado de ubicación sin inicializar en blobs viejos) y además el síntoma del panel (GET reconstruía el motivo).
