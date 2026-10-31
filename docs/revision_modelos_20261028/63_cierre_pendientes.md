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
