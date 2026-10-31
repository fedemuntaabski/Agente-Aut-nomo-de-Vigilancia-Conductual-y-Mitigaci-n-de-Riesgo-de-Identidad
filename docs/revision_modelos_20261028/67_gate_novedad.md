# Gate RF-21 con el default completo (F3 del noveno `/goal`)

Protocolo `11i_`, enmiendas 1 y 2. P-87 resuelve P-78. Salidas `g9/f3_*`. Cifras [V].

## Veredicto
**El gate ahora evalúa lo que corre la API.** `puntuar.py` suma la novedad con `novedad_service` real, en orden de tiempo entre los usuarios evaluados, y `metricas_service` compara ese nivel. Con `lstm` no hay novedad y v1 no cambia.

## Control
| camino | FPR | p90 | alertas de novedad | referencia |
|---|---|---|---|---|
| `markov` (O0) | **5,37 %** | **8,08 %** | 69 | 5,37 % y 8,08 % de `63_` |
| `iso` A2b | **2,66 %** | **4,95 %** | 69 | 2,66 % y 4,95 % de `66_` |

Coinciden exacto, dentro del 0,02 del protocolo. 6.132 usuario-días, 63 usuarios. La novedad agrega 48 s al puntuado.

## Gate real
Candidato: el reentrenado en sandbox de `g6/repo`, con su `iso_calibracion.json` exportada. Vigente: artefactos del repo. **Promueve:** FPR 2,95 % contra 2,66 % (máximo 3,66 %), p90 5,56 % contra 4,95 % (máximo 5,95 %). 7 min. Nada se copió a producción; `scores_gate_*` se respaldaron y restauraron.

Con A2, antes de la enmienda 2: 2,71 % contra 2,50 %, también promueve.

## Límites
- **Desvío:** no se reentrenó de nuevo: se reutilizó el candidato de `g6`, porque `53_` ya mostró el pipeline sin LSTM y el plan pide llegar solo hasta el gate. Faltó ejercitar el pipeline con `export_iso_calibracion.py` en la cadena; lo cubre un test de orden de comandos, no una corrida.
- El cuantil de novedad en el gate sale de los 63 usuarios DEV, no de la población de producción.
- El reentrenamiento no cambia la novedad: las 69 alertas son iguales en candidato y vigente.
- Sigue siendo no inferioridad en FPR: no prueba que el candidato detecte mejor.
- El gate compara por día cerrado: no ve la oscilación dentro del día.
