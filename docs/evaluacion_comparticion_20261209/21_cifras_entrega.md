# 21. Cifras finales para la tesis (congeladas al 10/12/2026)

Una sola hoja con las cifras que se defienden en la entrega, cada una con su fuente y la advertencia que hay que decir junto con ella. Reemplaza, para escribir la tesis, la lectura en capas de `docs/contexto/estado_modelos.md` (que conserva la historia). **No se cambia nada del sistema hasta la entrega.**

## Sistema evaluado

Default: IsolationForest sin país + regla de ubicación + novedad informativa + D1 (línea base propia) + D5 (percentil con rango medio) + 3d (exposición); 3b por API. Rama `evaluacion/comparticion` (sin mergear a `main`). Datos reales: CLUE-LDS (DEV 63 usuarios, HOLDOUT 60, corte `2021-08-02`).

## 1. Detección frente al juicio de la analista (cifra oficial: unión R1–R3)

Fuente: `07_ronda3.md`, `reports/evaluacion_comparticion/etiquetas_unidas_r3.csv`. 1.190 casos, **22 positivos**, 61 usuarios. Las 65 alertas del default en DEV están todas etiquetadas.

| métrica | valor | IC |
|---|---|---|
| TP / FP / FN | 13 / 52 / 9 | — |
| precision | **0,200** | Wilson 0,12–0,31 |
| recall | **0,591** | ponderado 0,591, bootstrap por usuario 0,26–0,83 |
| specificity | 0,955 | — |
| F1 / MCC | 0,299 / 0,324 | — |

Decir junto con estas cifras: (a) es juicio de triage ("¿un analista lo abriría?"), no verdad de ataque; (b) una sola analista: kappa 0,870 con la propuesta (efecto de ancla) y 0,890 consigo misma a ciegas en 40 repetidos; un segundo analista (14/12, parcial: 100 de los 403 casos de R1, sin firma) da kappa **0,389** contra ella y recall 0,382 si se toman sus veredictos, sobre todo porque marca como positivo el ritmo de máquina habitual que el protocolo excluye; no cambia la cifra oficial (`22_segundo_analista.md`); (c) circularidad parcial: el protocolo usa la compartición pública, la misma noción que 3d. Sin los casos de compartición: precision 0,15, recall 0,80 (10 positivos); (d) el IC del recall es ancho: un solo usuario lo mueve entre 0,50 y 0,68.

### Rondas que se informan por separado (no cambian la cifra oficial)

| ronda | qué | resultado | por qué va aparte |
|---|---|---|---|
| R4 (`13_ronda4.md`) | 1.000 días sin etiquetar | 1 positivo (`email_changed`, score 41,7, sin alerta) | control de calidad no pasó (Q3 79,7 %) |
| R5 (`19_ronda5.md`) | censo de 61 días con operaciones de identidad o permisos | 8 positivos, precision de la regla **0,131** (Wilson 0,068–0,238) | días anteriores al corte (sin score de producción); no llega al 0,20 preregistrado → la regla de identidad no se adopta |

Sensibilidad R1–R4: precision 0,200, recall ponderado 0,565 (0,24–0,81). Prevalencia fuera de lo etiquetado: 0,02 %.

## 2. Falsos positivos sin etiquetas (FPR)

Fuente: `estado_modelos.md`, `scripts/benchmark/`.

| medida | valor |
|---|---|
| FPR ≥ alto, CLUE DEV / p90 semanal (default del 07/12) | **1,06 % / 2,13 %** (v1 original: 5,59 % / 10,09 %) |
| FPR ≥ alto, HOLDOUT (default del 16/11, una corrida) | 1,05 % / 2,48 %; crítico 0,03 % |
| Arranque en frío (primeros 3 días) | 10,00 % (IC 6,0–14,1) |

HOLDOUT tiene tres usos; no se usó un cuarto para el default del 07/12.

## 3. Lo que se probó y no se adoptó (resultados negativos, preregistrados)

| propuesta | resultado | doc |
|---|---|---|
| A1: alto solo por score → medio | precision 0,228 < 0,25 (0 TP perdidos) | `15_precision.md` |
| regla de identidad / permisos | precision 0,131 < 0,20 | `19_ronda5.md` |
| cola por `risk_iso`, D1b', umbral de arranque propio, crítico con dos señales, regla U37 | no pasan o no son medibles | `04`–`07`, `12` |
| supervisado | bloqueado: 22 positivos, necesita ≥ 50 | `13_ronda4.md` |

## 4. Funcionamiento

| medida | valor | fuente |
|---|---|---|
| latencia `POST /eventos` local, p95 | 13,90 ms | `estado_modelos.md` |
| latencia en la nube (EC2 + Upstash + Supabase), p95 / p50 | **2.770 ms** / 2.030 ms | `08_latencia.md` |
| demo en la nube: crítico / acción confirmada | 33,8 s / 44,3 s del ataque | `estado_modelos.md` |
| ensayo de la demo (`ensayo_demo_pep.py`, 10/12) | alto en el evento 15, crítico en el 41, 46 eventos, ciclo PDP→PEP cerrado | este doc |
| ruido de procesos con actividad de consola | 319 → 17 señales en 150 s | `10_ruido_procesos.md` |
| CI | 4 jobs en verde (frontend, api, infra, agent-windows) | `18_cierre.md` |
| cobertura (16/11) | API 95,35 %, agente 92,97 % (93,71 % el 09/12), frontend 34,92 % | `testing.md` |
| tests (copia limpia) | 515 aprobados, 33 omitidos (artefactos), 0 fallidos | `testing.md` |

## 5. Límites que hay que declarar

1. **Dominio**: el IF se entrenó con CLUE (nube) y se aplica al host; en telemetría de host alerta 53,66 % contra 4,13 % de un IF de host.
2. **El crítico de la demo viene de la regla de ubicación** (política, no aprendizaje); en IAM-UEBA dispara en el 1,82 % de los usuario-días.
3. **Medición corta**: 22 positivos, una analista, IC anchos; la compartición es parcialmente circular.
4. **Identidad**: el host no ve eventos de identidad (diseño en `17_identidad_host.md`, sin implementar), y en CLUE esas operaciones están casi todas antes del corte; como regla dan precision 0,131.
5. **Compartición pública**: el hueco principal de recall (7 de 12 positivos de compartición se escapan); en el host no existe compartición real (la red se traduce a `public_share_accessed`).

Detalle completo: `docs/contexto/limitaciones.md`.
