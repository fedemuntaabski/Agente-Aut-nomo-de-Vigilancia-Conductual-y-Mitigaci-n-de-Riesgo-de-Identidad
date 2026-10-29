# H5. Camino Markov puntuado como la API: la autocongelación duplicaba la FPR (tercer `/goal`, 29/10)

## 1. Qué se midió
`scripts/benchmark/puntuar.py` con `SCORING_TERCER_MODELO=markov` recorre cada usuario evento a evento con `markov_service.actualizar` y la misma regla de congelamiento que `hybrid_service` (ISO sobre el agregado parcial del día), y el gate lo usa cuando el flag está prendido (precondición: `markov_reference.json` en el candidato; `test_camino_markov_exige_referencia_del_candidato`). Referencia: `data/sandbox/20261028/f2/.../markov_reference.json`; días reales post-corte de los 63 usuarios DEV (6.132), ISO/LSTM con paridad exacta contra Fase6/Fase5.

## 2. Contradicción con `16_` [V]
Primer resultado, con la API tal como estaba: **FPR ≥ alto 11,29 %**, p90 semanal 20,6 %, crítico 0,75 %, contra **4,42 %** de `16_` y 5,59 % de v1. Regla 9: se frenó y se preguntó; el autor pidió investigar.

## 3. Causa [V]
- El LLR por día de `markov_service` es idéntico al de `export_markov_reference.py` (diferencia máxima 0,0 en 537 días de train, `data/sandbox/20261029/h5/diag_llr.txt`): no hay bug de cálculo.
- La diferencia está en el **congelamiento**: `hybrid_service` sacaba del perfil la transición de todo evento anómalo para ISO **o para el propio Markov**. Lo inusual del usuario nunca entra al perfil, el perfil se empobrece y los días siguientes salen más anómalos: se realimenta. Ejemplo (`diag_dia.py`, `communist-indigo-possum-forester` 2021-11-02, 1 evento): sin congelar LLR −1,96, percentil 1,5; con la regla de la API LLR 5,99, percentil 99,8, y el perfil perdió 15 de sus 53 días. La implementación offline de `16_` (`markov_variantes.py`, borrada el 29/10 por usar escenarios) no congelaba.

## 4. Variantes de congelamiento (`variantes_congelar.py` → `variantes_congelar.json`) [V]

| Regla | FPR ≥ alto | p90 semanal | piso Markov | crítico |
|---|---|---|---|---|
| ISO o Markov (API hasta hoy; control) | 11,29 % | 20,6 % | 9,6 % | 0,75 % |
| **solo ISO** (adoptada) | **4,48 %** | **7,26 %** | 3,1 % | 0,08 % |
| sin congelar | 4,47 % | 7,26 % | 3,0 % | 0,08 % |
| v1 en producción | 5,59 % | 10,09 % | — | 0,08 % |

El control reproduce exactamente el 11,29 %. El decaimiento en este script arranca en el corte (sin el ancla previa): con el control idéntico, esa simplificación no pesa.

## 5. Cambio
`hybrid_service.py` (rama del flag): `congelar` solo si `iso_result.is_anomaly`. `puntuar.py` igual. Flag apagado (default): v1 sin cambios. Test: `test_la_anomalia_del_markov_no_congela_su_propio_perfil` (artefactos reales). Se conserva el congelamiento por ISO porque es la defensa contra el self-poisoning que pedía el diseño (`16_`); medido, casi no cambia la FPR (4,48 % contra 4,47 %).

## 6. Lectura
Con el arreglo, el camino Markov vuelve a lo que decía `16_` sobre días reales: menos falsos positivos que v1 (4,5 % contra 5,6 %) y más estable por semana (p90 7,3 % contra 10,1 %). Sin escenarios construidos, la detección del Markov solo tiene evidencia real en LANL 2015 (procesos, `18b_`/`28_`). El default lo sigue decidiendo el autor.
