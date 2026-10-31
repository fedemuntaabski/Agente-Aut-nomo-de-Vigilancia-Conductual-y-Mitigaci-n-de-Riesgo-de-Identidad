# Cola por cuenta (F4 del noveno `/goal`)

Protocolo `11i_`, enmienda 1. Scripts `g9/f4_guide.py`, `g9/f4_carga.py`; salidas `f4_guide.json`, `f4_carga.json`. Exploratorio: GUIDE Test no se abrió. Cifras [V].

## Veredicto
**Pasa. Flag `SCORING_COLA_CUENTA`, apagado.** Ventana de 7 días, conteo de clases distintas, en cola con ≥ 2. No cambia `nivel_sugerido` ni acción.

## GUIDE Train
901.201 cuenta-incidentes, prevalencia 0,296. Control: sin ventana da 0,4625, igual que `60_`.

| puntaje | PR-AUC | recall TP, top 1 % | recall TP, top 5 % |
|---|---|---|---|
| última alerta (base) | 0,2337 | 0,004 | 0,034 |
| distintos, sin ventana | 0,4625 | 0,022 | 0,124 |
| distintos, 24 h | 0,4235 | 0,023 | 0,127 |
| **distintos, 7 días** (elegida) | **0,4703** | **0,023** | **0,129** |
| distintos, 14 días | 0,4636 | 0,022 | 0,125 |
| suma decaída, 24 h / 7 / 14 días | 0,3568 / 0,3745 / 0,3732 | ≤ 0,002 | 0,045-0,046 |

Diferencia contra la base: +0,237, IC 95 % [+0,022; +0,398], bootstrap por organización, 200 remuestreos.

- Los recall a carga fija son bajos en valor absoluto: en estos datos, un 1 % de carga cubre poco de una prevalencia de 0,296.
- La suma decaída vuelve a perder: confirma el orden de `60_`.
- 7 días gana a sin ventana por 0,008: la ventana limita el estado por cuenta sin costo, no agrega señal.

## Carga
**CLUE DEV, 423 días calendario.** Base: A2b + novedad, 163 usuario-días alertados, 0,385 por día (con A2 eran 153 y 0,362: la decisión no cambia).

| ventana | ≥ 1 clase, por día | ≥ 2 clases, por día | cuentas con ≥ 2 | top 5 |
|---|---|---|---|---|
| 7 días | 1,76 | **0,184** | 7 | 88,5 % |
| 14 días | — | 0,411 | 7 | 86,5 % |

Cumple: 0,184 ≤ 0,385. **Estabilidad 🔴:** CV semanal 1,76: son 7 cuentas y casi todo el conteo viene de 5.

**LANL 2017 días 1-30, 7 días, ≥ 2 clases**, 169.173 usuario-días:

| α | alertas por día | cuentas en cola por día | cuentas | top 5 | CV semanal |
|---|---|---|---|---|---|
| 5 % | 240,6 | 111,0 | 448 | 3,4 % | 0,25 |
| 1 % | 47,0 | 12,0 | 55 | 15,9 % | 0,57 |

Control: FPR OR 3,27 % en este script, igual a DEV de `37_`.

## Implementación
`api/app/scoring/cola_service.py`. Estado en `UserScoringState.cola`, `{clase: última fecha}`. `GET /usuarios` y `/score` exponen `cola_clases` y `en_cola`. Clases: `iso` (nivel ≥ alto sin novedad) y `novedad_<clase>`. La carpeta vigilada cuenta acá aunque no cuente para el nivel (P-85). Con el flag apagado no se escribe nada y las dos claves salen vacías. Dashboard: columna y desempate dentro del nivel, sin lógica de scoring; `npm run build` ok.

**No afirmar:** que la cola detecte en el agente. GUIDE es otro producto y mide incidentes ya graduados; estas clases no son sus detectores. En CLUE solo hay 2 clases disponibles.
