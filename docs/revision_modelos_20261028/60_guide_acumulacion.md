# Acumulación por cuenta en GUIDE (F3 del séptimo `/goal`)

Protocolo `11g_` y enmienda 1. Script `g7/f3_guide.py`, salidas `f3_train.json`, `f3_test.json`. Ficha `56_`. Cifras [V].

## Veredicto
**Pasa.** En `GUIDE_Test`, pasada única, contar **detectores distintos por cuenta** ordena incidentes mejor que mirar la última alerta: PR-AUC 0,493 contra 0,239, diferencia +0,254, IC 95 % [+0,038; +0,382], bootstrap por `OrgId`. Es la **única cifra confirmatoria de la tesis**, y confirma un mecanismo sobre otro producto, no un detector del sistema.

| conjunto | unidad | TP / FP / BP | organizaciones |
|---|---|---|---|
| Train | 901.201 | 266.849 / 218.361 / 415.991 | 5.068 |
| Test | 425.347 | 129.992 / 103.706 / 191.649 | 4.166 |

## Resultados en Test
| puntaje | PR-AUC, BP negativo | diferencia [IC] | PR-AUC, BP excluido | diferencia [IC] | p@5 por org. |
|---|---|---|---|---|---|
| última alerta (base) | 0,239 [0,170; 0,337] | — | 0,512 | — | 0,202 [0,193; 0,213] |
| **detectores distintos** (decide) | **0,493** [0,236; 0,707] | **+0,254 [+0,038; +0,382]** | 0,713 | +0,200 [−0,004; +0,275] | 0,216 [0,206; 0,226] |
| suma decaída, secundaria | 0,399 [0,219; 0,587] | +0,161 [+0,022; +0,273] | 0,660 | +0,148 [−0,032; +0,240] | 0,211 [0,200; 0,223] |

Prevalencia: 0,306 con BP negativo, 0,556 con BP excluido. Train dio lo mismo: 0,4625 detectores, 0,3732 decaída, 0,2337 base. Conteo quedó en 0,366, con IC de diferencia [−0,001; +0,258].

## Cómo leerlo
- **La suma decaída (V4) no fue la elegida.** Su resultado es secundario: IC sobre 0 en Test, sin decidir. Lo confirmado es acumular por cuenta, no la semivida.
- **El efecto global lo mueven organizaciones grandes.** Los IC son anchos y p@5 por organización mejora mucho menos: 0,202 → 0,216. En una organización típica la ganancia es chica.
- **Con BP excluido el IC toca 0.** El resultado depende de contar BP como negativo; esa variante no decidía, pero hay que decirlo.
- Sin entrenar y sin etiquetas: rareza con frecuencias de Train, el resto son conteos.
- Sesgos de `56_`: solo incidentes graduados, BP sin definición uniforme, correlación previa del producto, particiones que cortan historias, timestamps con ruido.
- `56_` decía 2 semanas: en Train 98,6 % de los pares son de junio de 2024, el resto llega a noviembre de 2023.
- La unidad excluye filas sin cuenta real (76,6 % de las filas de evidencia): vale para incidentes con cuenta identificada.

## Se puede afirmar
"Acumular señales distintas por cuenta mejora el orden de incidentes en datos reales de otro producto." No se puede afirmar que el sistema detecte en el agente ni que la novedad decaída quede confirmada.
