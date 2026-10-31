# Cierre de pendientes (octavo `/goal`)

Plan `62_`, protocolo `11h_`, bitácora `62b_`. Salidas en `data/sandbox/20261031/g8/`. Todo exploratorio, solo datos reales. Cifras [V] salvo marca.

## F1. O4 en todo DEV
CLUE DEV, 6.132 usuario-días, 63 usuarios. `markov_dev.py` con el cache de `g6` y `g8/f1_clue.py`, servicio de novedad corregido, α 5 %.

| variante | ISO + Markov: FPR / p90 | + novedad: FPR / p90 | alertas nuevas de novedad | usuarios con alerta |
|---|---|---|---|---|
| O0, con piso Markov (default) | 4,47 % / 7,26 % | **5,37 % / 8,08 %** | 55 | 56 |
| O4, `SCORING_PISO_MARKOV=0` | 2,04 % / 4,35 % | **2,98 % / 4,85 %** | 58 | 43 |
| techo v1 | 5,59 % / 10,09 % | | | |

- **Controles:** O0 da 4,47 % y 7,26 %, como `48_`. La novedad da 69 alertas y 5,37 %, como `59_`.
- O4 queda con 2,61 puntos de margen contra el techo; O0 con 0,22. Sin el piso Markov, el margen deja de ser un argumento en contra de N1.
- Baja relativa de la FPR combinada: 44,5 %. Es a día cerrado y sin etiquetas: en CLUE no se sabe qué parte son falsos positivos reales. Cuenta toda alerta como falso positivo, y por eso no dice nada del recall.
- `f1_novedad_dias.parquet` guarda los usuario-días alertados.

## F3. El gate no ve la novedad
Verificado por lectura: `puntuar.py`, `metricas_service.py` y `markov_dev.py` no la mencionan.

**El gate RF-21 evalúa ISO + Markov, no el default completo.** La FPR que compara es menor que la del sistema en la API: 4,47 % contra 5,37 % en CLUE DEV, p90 7,26 % contra 8,08 %. Consecuencias:
- Un candidato puede pasar el gate con una novedad que suba la FPR real, porque el gate no la mide.
- La novedad no tiene artefacto: su umbral sale de Redis en vivo. Un reentrenamiento no la cambia, así que el sesgo es constante si la población no cambia. Esto último es una lectura [I].
- Los 0,90 puntos de diferencia no ponen en riesgo el margen de no inferioridad por sí solos; lo que falta es que el gate los vea.

**No se cambia el gate.** Pendiente del autor (P-78).

## F2. Replay real post-corte
51 usuarios en 4 shards por `POST /eventos`, código actual, flag vacío, FakeRedis. Script `g8/replay_g8.py`, comparación `g8/f2_compara.py`, salida `f2_compara.json`. 484.330 eventos, 462.024 puntuados, hasta 2022-09-29. Duró 1 h 12, 28-55 eventos/s por shard, RSS ≤ 0,95 GB.

**Resultado: el replay completo coincide con F2a evento a evento.**

| comparación contra F2a | diferencias |
|---|---|
| eventos sin par | 0 |
| `iso_an` | 0 |
| `an_mk` | 0 |
| `score_piso` | 0 (máximo 0,0) |
| `an_iso_nov` contra `iso_an` o `escala` | 0 |
| `nivel_sugerido` contra la regla de F2a | 0 |

| grupo | días | O0: algún evento ≥ alto / al cierre | transitorios | O4 | transitorios | días con novedad al piso |
|---|---|---|---|---|---|---|
| total | 3.876 | **14,04 % / 4,95 %** | 352 | **4,70 % / 2,12 %** | 100 | 49 |
| 43 chicos | 2.222 | 15,44 % / 6,71 % | 194 | 5,58 % / 3,11 % | 55 | 9 |
| 8 medianos | 1.654 | 12,15 % / 2,60 % | 158 | 3,51 % / 0,79 % | 45 | 40 |

Todas las cifras de `59_` se reproducen, ahora con replay real.

**Límites:**
- **El cuantil no se comprobó aquí.** Por shards no se comparte, y vino de `f2a.parquet`. Lo comprobaron F2b y F2c por tramos: 191.812 y 143.961 eventos, antes del post-corte. El orden por tiempo entre usuarios tampoco se ejercitó en el post-corte.
- **O4 se deriva, no se corrió.** `an_mk` solo actúa en el piso; que el flag funcione en la API lo mostró F2c, en su tramo.
- Son 51 usuarios, sin etiquetas. Es una verificación del sistema, no de detección.
- Son 484.330 eventos contra los 484.333 que citaba `11g_`. No se investigó: los 462.024 puntuados coinciden uno a uno.

## F4 y F5
- Aclaraciones hechas en `59_`, `58_`, `15_`, glosario, `decisiones.md` y `estado_modelos.md`. El 5,46 % de `15_` es v1 con piso; coincide por azar con el de `50_`.
- `57_` §5: la recomendación sobre `SCORING_PISO_MARKOV` se mantiene (adenda en `57_`). F1 suma un argumento, no resuelve el costo: el recall del proxy sigue sin medirse con novedad.
- Sin cambios fuera de `docs/`: API 529 passed. El agente no se corrió porque nada lo toca.
- SHA-256 de los 9 artefactos iguales a `g6` al inicio y al final.

## Desvíos
- **Regla dura 1:** el primer acto fue un `ScheduleWakeup`, no el `CronCreate`. Se corrigió en cuanto se leyó el plan, antes del resto del contexto.
- **F1 corrió junto al shard 0.** Solapamiento leve, con 8,9 GB libres.
- **Límite de tiempo:** el autor lo levantó (enmienda 1); igual terminó dentro de las 2 h.
- **Corte de sesión** a las ~12:00: no afectó los procesos ni los resultados.
