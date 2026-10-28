# G2: umbral por cuantil móvil en la API (2026-10-28)

**Producción por defecto no cambia.** Detrás de `SCORING_UMBRAL_MOVIL=1`; apagado, no se escribe nada en Redis y `GET /usuarios/{uid}/score` devuelve los campos nuevos en `null` (test).

## 1. Qué se agregó (PDP; agente y contrato sin cambios)

| pieza | archivo | qué hace |
|---|---|---|
| servicio | `api/app/scoring/umbral_movil_service.py` | `registrar_dia(fecha, score)`: LPUSH + LTRIM (20.000) en la lista global `scoring:umbral_movil:scores`; `umbral(hoy)`: cuantil (1 − FPR) de los días cerrados en los últimos N días, sin el día en curso; cold start con menos de `MIN` muestras |
| registro | `hybrid_service.process_event` | al cerrar el día de un uid (el mismo punto donde se escribe `historial_scores`), fuera de `_mutate`, best-effort |
| exposición | `routes.get_score` + `schemas.EventoScoreOut` | `umbral_movil`, `umbral_movil_cold_start`, `supera_umbral_movil` (opcionales, `None` con el flag apagado). **Informativo**: `nivel_sugerido` no cambia |
| `list_uids` | `redis_state.py` | excluye el prefijo `umbral_movil:` (si no, la lista aparecería como uid y rompería `load_state`) |

Parámetros (env, no de negocio): `SCORING_UMBRAL_MOVIL_VENTANA` (30 días), `SCORING_UMBRAL_MOVIL_FPR` (0,05), `SCORING_UMBRAL_MOVIL_MIN` (50 muestras), `SCORING_UMBRAL_MOVIL_COLD_START` (60,88). Presupuesto **por dominio**: un despliegue = un dominio; repartir el presupuesto entre detectores no se implementa porque en CLUE no sirve (`30_` variante c).

**Cold start** (la demo tiene 1-2 usuarios): 60,88 = cuantil 0,95 de los scores decaídos de todos los días reales de train de CLUE con el flag Markov (`variantes_dev.json`, `umbral_movil_cold_start`) [V]. Es un valor exportado, no una población viva: con el flag Markov apagado (score v1) habría que exportar el de v1 [pendiente; se configura por env].

## 2. Medición offline en CLUE DEV (protocolo `11b_` §G2)

`scripts/analysis/markov_pipeline_variantes.py`, variante `movil_30d`: umbral de cada día = cuantil 0,95 de los scores decaídos **reales** de todos los usuarios en los 30 días anteriores (sin etiquetas). Umbrales observados post-corte: 42,3 a 62,1 [V].

| | FPR días limpios (objetivo 5 %) | S1 disímil | S1 similar | S2 k5 (sens.) | S3 (sens.) |
|---|---|---|---|---|---|
| umbral fijo 70 + piso (= flag Markov, base) | 4,42 % | 0,589 | 0,359 | 0,12 | 0,613 |
| **cuantil móvil 30 d, sin piso** | **4,08 %** | 0,560 | 0,327 | 0,18 | 0,511 |
| cuantil móvil 30 d + piso | 5,96 % | 0,693 | 0,440 | 0,20 | 0,666 |

**Veredicto (criterio [4 %, 6 %])**: **confirma** en las dos variantes. El cuantil móvil solo (sin piso) entrega la FPR pedida sin calibrar nada a mano; con el piso del Markov suma el 1,5 % que aporta la regla de piso y queda al borde del rango. Es DEV de CLUE (población distinta de LANL, donde ya se validó en HOLDOUT, `23_`).

## 3. Límites

- La FPR se mide en las 62 víctimas DEV; el umbral se calcula sobre todos los usuarios (la población es más "ruidosa" que las víctimas: por eso 4,1 % y no 5 %) [I].
- Una lista global por despliegue: la API local y la de AWS comparten Redis (`CLAUDE.md`), así que comparten ventana. Para la demo es aceptable; con varios dominios habría que separar la clave por dominio.
- No reemplaza a los umbrales 40/70/90: pasar `nivel_sugerido` a depender del cuantil móvil cambia la política de negocio y lo decide el autor.

## 4. Verificación

`api/tests/test_umbral_movil_service.py` (6): flag apagado por defecto; cold start; cuantil sobre la ventana sin el día en curso ni días viejos; la clave no es un uid; **flag apagado: no registra ni expone**; flag prendido: registra los días cerrados, expone el cold start y el score/nivel son idénticos al flag apagado.
