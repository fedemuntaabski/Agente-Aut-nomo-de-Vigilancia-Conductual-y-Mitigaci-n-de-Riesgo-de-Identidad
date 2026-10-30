# Datos etiquetados: opciones para decidir (cuarto `/goal`, 30/10)

Sin medición. No se hizo una búsqueda nueva: se parte de `24_` y `36_` §6. Hoy la única etiqueta real de ataque es el red team humano de LANL 2015 (`18b_`); CLUE y LANL 2017 solo dan FPR [V].

| opción | etiqueta real | dominio del agente | costo | límite | recomendación |
|---|---|---|---|---|---|
| Etiquetado manual de alertas reales de CLUE por un analista | sí, como juicio humano; no prueba que hubo ataque | no (nube) | horas de analista por tanda | mide precisión de alertas, no recall; sin dueño de la cuenta para confirmar | **primera opción**: barata, sin datos nuevos |
| Etiquetado de alertas de telemetría propia, en un piloto real con consentimiento | sí, confirmable con el usuario | sí | requiere organización y base legal (`LIMITACIONES` §2.4) | necesita tiempo de piloto | **la que resuelve el problema de fondo**, fuera del alcance de este `/goal` |
| Otro dataset de red team humano | sí | a confirmar | búsqueda | `24_` no encontró otro real y libre en dominio host | solo si aparece uno concreto |
| Red team propio sobre el agente | no cuenta: es de laboratorio (regla 3) | sí | medio | no da métrica; sirve como demostración | demostración, nunca métrica |
| CERT, OpTC, SEA | no: sintéticos, laboratorio o inyección (`36_` §6, `18c_`) | parcial | — | excluidos por regla 3 | descartar |

## Decisión pendiente del autor
1. Si conviene una tanda de etiquetado manual de CLUE y quién la hace.
2. Si existe la posibilidad de un piloto real.

Sin esas decisiones no se avanza: ninguna opción admisible se puede ejecutar desde código.
