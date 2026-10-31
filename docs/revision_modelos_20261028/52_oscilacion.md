# Oscilacion durante el dia, P-47 (F4 del sexto `/goal`)

Protocolo `11f_` y enmienda 1. Replay real por `POST /eventos`, camino nuevo, `params` reales, 43 usuarios DEV chicos, 88.984 eventos post-corte, 2.222 usuario-dias. Script `data/sandbox/20261031/g6/replay_g6.py`, analisis `f4_analisis.py`, `f4_diag.py`, `horas_lanl.py`, `mk_eventos_lanl.py`. O1 a O3 se simulan con lo capturado por evento: solo tocan el piso, no el estado, asi que el resultado es exacto. Cifras [V] salvo marca.

## Veredicto
**Ninguna variante pasa el criterio. No se agrega `SCORING_NIVEL_ESTABLE`.** O1 y O2 no bajan nada. O3, medida por enmienda, baja casi 40 %, pero no pasa la condicion de recall tal como quedo escrita. Queda como recomendacion al autor (`55_`).

| variante | dias con algun evento ≥ alto | al cierre | transitorios | p90 cierre | baja relativa | ¿pasa? |
|---|---|---|---|---|---|---|
| O0, novedad en cold start | 15,17 % | 6,66 % | 189 | 12,24 % | — | base |
| **O0, novedad activa** (mínimo 10 muestras) | **15,48 %** | **6,71 %** | 195 | 12,24 % | — | base |
| O1 umbral ISO por tramo | 16,02 % | 6,66 % | 208 | 12,24 % | −3,5 % | no: sube |
| O2 ISO ≥ 3 seguidos | 15,48 % | 6,71 % | 195 | 12,24 % | 0 % | no: no cambia |
| O3 Markov ≥ 3 seguidos | **9,32 %** | **5,40 %** | 87 | 10,20 % | **39,8 %** | no: recall (abajo) |

## Causa: es el Markov, no el ISO (diagnostico posterior, declarado)
Sobre eventos post-corte, sin novedad activa (`f4_diag.json`).

| disparador | % de eventos | % de dias con alguna alerta |
|---|---|---|
| score ≥ 70 | 3,56 % | 5,13 % |
| piso Markov | **5,84 %** | **13,05 %** |
| piso ISO | 0,65 % | 0,09 % |

De 189 dias transitorios, **177 llevan piso Markov**, 35 score ≥ 70 y **0 ISO**. La mediana de la primera alerta es el **evento 1 del dia**. La hipotesis de partida de P-47, que oscilaba el ISO parcial, era falsa para el camino nuevo. O1 y O2 apuntaban al detector equivocado.

## Recall en LANL 2015 DEV
| medida | O0 / base | variante | lectura |
|---|---|---|---|
| Markov evento a evento, T dias 11-28, 108 positivos | recall 0,194 [0,128; 0,277], alerta 31,5 % de los usuario-dias | O3: 0,083 [0,035; 0,140], 10,9 % | **fuera del IC: no pasa** |
| Markov al cierre, misma muestra | — | recall **0**, alerta 4,4 % | no detecta |
| Proxy por hora, ISO o Markov, T | 0,688 [0,591; 0,777], alerta 44 % | 0,558, 22 % | fuera del IC |
| Proxy por hora, ISO o Markov, U | 0,707 [0,542; 0,828], alerta 39 % | 0,549, 23 % | dentro del IC |

**Matiz que no cambia el veredicto:** el Markov parcial alerta 31,5 % de los usuario-dias con recall 0,19: **peor que azar**. Con la mitad de alertas, O3 pierde hits casuales, no señal [I]. En el proxy por hora O3 da exactamente el recall del ISO solo: el Markov persistente no agrega nada. Por eso se recomienda al autor, pero el criterio escrito dice recall sin caida y no se cumple.

## Otras lecturas
- **E.1 cambia con `params` reales:** 14,63 % → 15,17 % y 6,21 % → 6,66 %, 95,1 % de eventos con igual nivel. Causa [I]: el hash de deduplicacion incluye `params`; con `{}` E.1 colapsaba eventos distintos. Las cifras de E.1 eran algo optimistas. 5,3 % de los eventos siguen deduplicados.
- **Novedad a nivel de evento:** por shard hay ~10 usuarios y el minimo de 50 muestras casi no se alcanza. Con minimo 10 actua en 13 dias, sube la base 0,3 puntos y agrega 6 transitorios [V]: es el costo evento a evento en esta muestra, y el minimo real (50) no se probo con poblacion completa.
- Son usuarios chicos, que dan mas falsos positivos que DEV: 6,71 % no se compara directo con los 5,46 % de `50_`.
- O1 sube porque los umbrales por tramo chico son mayores que 0 (0,054 y 0,018): vuelve anomalo lo que no lo era, con tasa al cierre pre-corte de 0,45 %.
- O2 en el proxy LANL cae a 0,21: 3 horas seguidas es mucho mas duro que 3 eventos. Por eso se hizo la prueba evento a evento para O3, no para O2.

## Usuarios medianos
8 usuarios DEV de 25-73 k eventos, 117.455 eventos post-corte, 1.654 usuario-dias, novedad con minimo 10 (`f4_medianos_nov_*.parquet`, 40 min en 4 shards). La brecha es **mayor** que en usuarios chicos.

| variante | dias con algun evento ≥ alto | al cierre | transitorios | baja relativa |
|---|---|---|---|---|
| O0 | **12,82 %** | **2,54 %** | 170 | — |
| O1 | 20,98 % | 2,54 % | 305 | −63,7 % |
| O2 | 12,82 % | 2,54 % | 170 | 0 % |
| O3 | **7,68 %** | 2,24 % | 90 | **40,1 %** |

Confirma O3 en otra muestra y que O1 empeora. La novedad actua en 48 dias (2,9 %). **Blend personal `con`/`sin` (`W_PERSONAL_MAX` 0,7 o 0, misma muestra):** las alertas no cambian: 12,82 % y 2,54 % en los dos, con score medio 28,77 y 26,72 y 97,5 % de eventos con igual nivel en toda la historia. Son 8 usuarios: no decide `W_PERSONAL_MAX`, que sigue para el blend grande de `55_`.
