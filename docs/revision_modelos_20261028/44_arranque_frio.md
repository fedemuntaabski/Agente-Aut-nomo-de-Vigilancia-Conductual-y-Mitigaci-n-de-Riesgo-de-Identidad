# Arranque en frío: Markov poblacional (cuarto `/goal`, 30/10)

Protocolo: `11d_`, commiteado antes de medir (`14ba6be`). Flag `SCORING_MARKOV_POBLACIONAL`, apagado por defecto. Script `data/sandbox/20261030/frio/medir_frio.py`, salida `resultado.json` y `dias.parquet` en la misma carpeta. Referencia con `sorpresa_ref` solo en sandbox; reproduce a producción (44 tipos, nudos 89,14/97,38/99,49) [V].

## Diseño
Con perfil = población el LLR de `35_` es 0 siempre, así que se mide la sorpresa: media de `-logp(pop)` por evento del día, contra los primeros 3 días de cada usuario de train.

## Resultado en CLUE [V]
Usuario-día, primeros 3 días activos, nivel con decaimiento. Sin ataques en estos datos: toda alerta cuenta como falso positivo. Sin blend personal (mismo límite que `puntuar.py`).

| población | usuarios / días | A: ISO crudo (hoy) | B: `calibrar(iso)` | C: `calibrar(max)` + piso (flag) |
|---|---|---|---|---|
| **frío genuino** (primer evento post-corte, sin HOLDOUT) | 130 / 210 | 11,43 % [7,25; 15,91], 24 alertas | **0,00 %**, 0 alertas | 2,86 % [0,52; 5,73], 6 alertas |
| DEV (in-sample, no decide) | 36 de 63 / 108 | 27,78 % [15,74; 39,81] | 8,33 % [2,78; 13,89] | 17,59 % [10,19; 25,93] |

- Frío genuino: 153 usuarios con primer evento post-corte, menos 23 HOLDOUT = 130.
- DEV son 36 y no 63 porque los otros 27 usuarios DEV arrancaron después del corte: están dentro del frío genuino, que es correcto según `11d_` [V]. Sin esos 27 (103 usuarios, 129 días): A 14,73 %, B 0 %, C 3,10 %; el veredicto no cambia.
- Crítico en frío: A 0,48 %, B 0 %, C 0,48 %. Las 6 alertas de C vienen de la regla de piso por sorpresa (`piso_sorpresa=6`).
- ISO no marcó anomalía en ningún día de frío genuino (`anom_iso=0`); las alertas de A salen de `risk_iso >= 70` (32 días antes del decaimiento).

## Veredicto según el criterio fijado de antemano
- C < A: **sí** (2,86 % contra 11,43 %).
- C ≤ B + 0,01: **no** (2,86 % contra 1,00 %).

**El flag no pasa: se descarta** como candidato a default. La sorpresa agrega ruido sobre la calibración.

**El efecto útil es la calibración, no el Markov**: pasar el score ISO de estos días por los mismos nudos que usa el resto de la API baja la FPR de 11,4 % a 0 %. Según `11d_`, B no se adopta en este `/goal`: es otra decisión. Cautela: 0 alertas en 210 días también puede ser ceguera; sin etiquetas no se distingue, y hoy esos días son los únicos con ISO sin calibrar.

## Pendiente del autor
1. Si aplicar B (`calibrar(iso)` también con cobertura parcial): cambio de score, requiere evidencia y decisión.
2. Si se borra el código del flag o queda apagado. Borrar requiere aprobación (regla 9); por ahora queda apagado.

**LANL 2017 confirma** (`46_` §1): la sorpresa da 15,06 % en usuarios nuevos, fuera de 5 % ± 2 p.p.
