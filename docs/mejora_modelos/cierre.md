# Cierre: goal de mejora de modelos (16/11)

Planes: `plan_goal_mejora_modelos.md` y `plan_goal_mejora_modelos_2.md`. Rama `modelos/mejora`.

**Resultado:** no se promovió ningún modelo. El default sigue siendo el del 16/11 (IF sin país, regla de ubicación, novedad informativa). Hash final = `hash_inicial.txt` (15 de 15 archivos). El único cambio de código con efecto es la corrección de M1. HOLDOUT no se usó: sigue con 3 usos.

## Tabla por paso
| paso | pregunta | criterio (fijado antes) | resultado | decisión | commit |
|---|---|---|---|---|---|
| M1 | 6 usuarios en `critico` sin causa visible en la EC2 | corregir la causa, prueba que falle antes y pase después, regresión `iso` en verde | Dos defectos: (1) la regla de ubicación disparaba sobre blobs de Redis anteriores a ella; (2) `GET /score` reconstruía el motivo y perdía la causa. Regresión: 0 diferencias de nivel, \|Δ\| máx 0,0 | **corregido** | 920553a, 987df75 |
| M2 | arranque en frío (FPR ≥ alto 10,00 %) | bajar ≥ 3 puntos sin subir la FPR DEV | (a) calibrar con ≥ 20 eventos: 7,62 % (−2,38); (b) techo `alto`: 10,00 %, crítico 0 % | **negativo**, queda el vigente | e53a425 |
| M3 | variable de compartición externa (`n_share_events`) | gate RF-21, conservar las 14, etiquetado a ciegas, precisión ≥ 12,61 %; desde la enmienda, también la demo | v1 (8 tipos): crítico sin VPN en la demo, porque el agente manda la red como `public_share_accessed`. v7 (7 tipos): gate 2,32 % / 4,85 %, precisión 15,49 %, pero la demo sin VPN llega a crítico (90,48 contra 89,50 del vigente) | **negativo** | 779a624, 60059f6, 11666c9 |
| M4 | ablación del IF (contamination, árboles, zona horaria) | gate y conservar los casos; mejora ≥ 0,002 | contamination 0,01 baja la carga un 30 %, pero pierde 2 casos que merecían revisión; los demás no mejoran; la hora de Viena empeora | **negativo**, queda la base | aeeaa73 |
| M7 | explicabilidad y operación | cobertura de CI ≥ 85 % sin bajar el umbral; alertas con causa nombrada | CI limpia 86,48 % (antes 85,55 %); docstring del ensayo PEP corregido. El % de alertas explicadas **no se midió** (replay cortado por el autor) | parcial | 987df75, 41c76dc |
| M8 | cierre | — | sin promoción: no aplican HOLDOUT, replay ni frío (las cifras no cambian); suites al cierre: API 563 passed, agente 203 passed | cerrado | este commit |

## Resultados negativos (para la tesis)
- **Frío (M2):** calibrar con la población los días con suficiente actividad mejora poco (−2,4 puntos, IC superpuestos). Bajar más exige calibrar días con muy pocos eventos.
- **Compartición (M3):** mejora la precisión en CLUE (15,49 % contra 12,61 %), pero no se transfiere al host. El agente no tiene compartición real, y el modelo reentrenado deja la demo sin VPN en crítico. Muestra la brecha de dominio CLUE → host con un caso concreto.
- **Ablación (M4):** el umbral de anomalía del IF sostiene a los casos que merecen revisión, a través de `regla_piso`. Bajar la contaminación reduce la carga a costa de esos casos.

## Lo que queda abierto
- M5 (nivel de la regla de ubicación con evidencia externa), M6 (HEIAuthRisk) y techo `alto` en frío para el crítico: `plan_goal_mejora_modelos_3.md`, opcional (trabajo futuro).
- El % de alertas con motivo y explicación coherentes (M7) quedó sin medir. Script listo en `data/sandbox/20261116/mejora/m8/` (`replay_m8.py`, `m7_explicabilidad.py`).
- EC2: release `20261116-165354-75f9703` (código de M1, artefactos vigentes) desplegada el 16/11, `/health` sano, instancia apagada (`stopped`). Los compañeros que quedaron en `critico` en Redis se corrigen con su próximo evento o con `preparar_estado.ps1` completo.
- `v1c` queda opt-in en `features.py` y el reentrenamiento no lo soporta (está en `limitaciones.md`).

## Texto para LaTeX
`docs/mejora_modelos/mejora_modelos_latex.tex`.
