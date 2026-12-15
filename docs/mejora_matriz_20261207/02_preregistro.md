# D. Preregistro de palancas (escrito antes de medir; 07/12/2026)

Commit de este archivo antes de cualquier medición con etiquetas de las palancas nuevas. Lo ya medido antes de este punto: las matrices de D1 a D5 que `f_procesar_planilla.py cruzar` imprime por entrega (`e1_matrices.csv`, `e2_matrices.csv`) y la fase C. No se fija ningún parámetro con la ronda 2.

## Medición común (para cada palanca)

| criterio | definición | umbral de éxito |
|---|---|---|
| G. Gate RF-21 (DEV post-corte, 6.132 días) | FPR ≥ alto y p90 semanal | ≤ vigente + 0,01 (vigente 1,81 % / 5,19 %) |
| E1. Ronda 1 (403, criterio 2 de `04_criterios.md`) | TP y FP | TP ≥ 10 y FP ≤ 70 |
| E2. Ronda 2 sola (559, ciega, no circular para D1) | TP y FP | TP ≥ TP del vigente (0) y FP ≤ FP del vigente (6) |
| E5. Unión ponderada (criterio 5 de `04_criterios.md`) | recall ponderado con `peso_union` | ≥ recall ponderado del vigente (0,211) |
| F. Frío (`d_frio.py`) | FPR ≥ alto, primeros 3 días, 210 días | ≤ 11,00 % |
| Demo | `ensayo_demo_pep.py` (guion de `demo_exfil.py`) | solo si pasa G, E1, E2, E5 y F y toca el scoring en línea |

Se reporta además precision, recall, F1 y MCC sin ponderar y ponderados, con Wilson y bootstrap por usuario (`g_consolidar.evaluar`), para R1, R2 y la unión. Cada palanca declara si cambia un parámetro de negocio o el contrato del evento.

## Palancas

| id | qué | parámetros (fijados ahora) | criterios | toca |
|---|---|---|---|---|
| **P1 = D1 confirmatorio** | puerta de línea base propia, sin cambios (factor 2, ventana 30, mínimo 5) | — | G, E1 (ya pasó), **E2 y E5** | lógica nueva en el servicio; no cambia contrato ni parámetros de negocio existentes |
| P1b = D1b confirmatorio ⚠ parcialmente circular | sin cambios (factor 5, piso 100) | — | ídem, reportado aparte | ídem |
| **P2 = D2' automatismo con periodicidad robusta** | un tipo con ≥ 100 ocurrencias en el día y **fracción de intervalos dentro de ±10 % de la mediana ≥ 0,8**, que el usuario ya tuvo así en ≥ 50 % de sus 30 días activos previos, se excluye del agregado antes del IF | 100, ±10 %, **0,8**, 50 %, 30 | G, E1, E2, E5, F | agregado (servicio y pipeline); no cambia el contrato |
| **P3 = D1 + D4** | alerta solo si pasa la puerta D1 **y** el día por sí solo alerta (sin arrastre por decaimiento) | los de D1; D4 sin parámetros | G, E1, E2, E5, F | D1 + regla de nivel (**parámetro de negocio**: uso de `vida_media_dias`) |
| **P4 = punto de operación** | umbral único `t` sobre `hibrido_decay` del vigente (alerta = `hibrido_decay` ≥ t; reemplaza umbral 70 y piso). `t` = el que maximiza F1 sin ponderar en **R1**; validación leave-one-user-out en R1 (el umbral se elige sin el usuario y se aplica a él) reportada como **optimista**; confirmación en **R2** y la unión | candidatos: valores observados de `hibrido_decay` en R1 | G, E1 (con `t` de R1, optimista), **E2**, E5 | **parámetro de negocio** (umbrales) |
| P4b presupuesto | precision@k de `hibrido_decay` en la unión para k = alertas por día de 1, 2 y 5 en DEV (k = días × presupuesto), descriptivo | — | ninguno (descriptivo) | — |
| **P5 = D6 techo supervisado** | regresión logística (C = 1, balanceo), leave-one-user-out sobre la **unión** (20 positivos). P5a: features del IF, `risk_iso` y ratios contra el p90 propio (como D6). P5b: P5a + conteos de compartición y de link público del día ⚠ parcialmente circular | — | hay margen si el PR-AUC fuera de muestra sin ponderar ≥ **2 ×** el de `hibrido_decay` en la unión (0,202 → 0,404) | nada (medición) |
| **P6 = brecha de features** | cuántos FN de las dos rondas necesitan información que el agregado diario no tiene | — | descriptivo; no se propone cambiar el contrato | — |

**Combinaciones:** si P2 pasa, se mide P2 + D1 con los mismos criterios.

**Riesgos declarados:** D1 y P5b comparten nociones con el protocolo (circularidad parcial). P4 elige un umbral con etiquetas (optimista en R1). P2 cambia lo que ve el IF, y el agente traduce la telemetría de host con otra semántica (brecha de dominio). La ronda 2 tiene 6 positivos: los criterios E2 y E5 tienen poca potencia, y E5 depende de un caso (R222).
