# D. Palancas medidas contra el preregistro

Preregistro: `02_preregistro.md` (commit db362a3, antes de medir). Scripts: `scripts/revision/g_palancas.py` (todas), `g_d2p_exclusiones.py` y `d_puntuar_variante.py --variante d2 --exclusiones …` (P2), `d_frio.py` (`--d4` y `--exclusiones`, opciones agregadas en este goal). Tablas: `reports/revision_modelos/g/palancas_variantes.csv`, `palancas_deltas.csv`, `palancas_p4b_presupuesto.csv`, `palancas_p5_techo.csv`, `palancas_resumen.json`. Autocomprobación: la puerta recalculada reproduce la columna D1 de `alertas_variantes.parquet` en los 6.132 días.

## 1. Resultado por palanca

| variante | alertas DEV (FPR / p90 sem.) | U34 | R1 TP / FP / FN | R2 TP / FP / FN | unión TP / FP / FN | unión precision | unión recall (pond.) | unión F1 / MCC | G | E1 | E2 | E5 | frío | veredicto |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| vigente | 111 (1,81 % / 5,19 %) | 61 | 11 / 94 / 3 | 0 / 6 / 6 | 11 / 100 / 9 | 0,099 | 0,550 (0,211) | 0,168 / 0,198 | — | — | — | — | 10,00 % | referencia |
| **P1 = D1** | 59 (0,96 % / 2,02 %) | 14 | 11 / 47 / 3 | **0 / 1 / 6** | 11 / **48** / 9 | **0,186** | 0,550 (0,211) | 0,279 / 0,297 | sí | sí | **sí** | **sí** | 10,00 % (por diseño) | **se confirma** |
| P1b = D1b ⚠ | 89 (1,45 % / 2,97 %) | 14 | 12 / 51 / 2 | 1 / 25 / 5 | 13 / 76 / 7 | 0,146 | 0,650 (0,250) | 0,239 / 0,280 | sí | sí | **no** (FP 25) | sí | 10,00 % (por diseño) | no pasa E2; parcialmente circular |
| P2 = D2' | 79 (1,29 % / 4,00 %) | 30 | 10 / 63 / 4 | 0 / 6 / 6 | 10 / 69 / 10 | 0,127 | 0,500 (0,192) | 0,202 / 0,222 | sí | sí | sí | **no** | 10,00 % | **no pasa** (pierde C002) |
| P2 + D1 | 55 (0,90 % / 2,02 %) | 11 | 10 / 44 / 4 | 0 / 1 / 6 | 10 / 45 / 10 | 0,182 | 0,500 (0,192) | 0,267 / 0,278 | sí | sí | sí | **no** | no se midió (falló antes) | no pasa |
| **P3 = D1 + D4** | 58 (0,95 % / 2,02 %) | 14 | 11 / 47 / 3 | **0 / 0 / 6** | 11 / **47** / 9 | **0,190** | 0,550 (0,211) | **0,282 / 0,300** | sí | sí | sí | sí | **9,52 %** (20/210) | **pasa**; ganancia sobre D1: 1 alerta |
| P4 umbral único (t = 90,50, elegido en R1) | 6 (0,10 % / 0) | 4 | 4 / 2 / 10 | 0 / 0 / 6 | 4 / 2 / 16 | 0,667 | 0,200 (0,077) | 0,308 / 0,359 | sí | **no** (TP 4) | sí | **no** | no se midió | **no pasa** |

G = gate RF-21; E1 = TP ≥ 10 y FP ≤ 70 en R1; E2 = TP ≥ 0 y FP ≤ 6 en R2; E5 = recall ponderado de la unión ≥ 0,211. ⚠ = parcialmente circular.

**Δ contra el vigente en la unión** (bootstrap pareado por usuario, 2000 réplicas; `palancas_deltas.csv`):

| variante | ΔTP (IC) | ΔFP (IC) | Δprecision (IC) | Δrecall sin ponderar (IC) | Δrecall ponderado (IC) | ΔF1 (IC) |
|---|---|---|---|---|---|---|
| D1 | 0 (0 a 0) | −52 (−149 a −1) | **+0,087** (+0,003 a +0,159) | 0 | 0 | +0,111 (+0,004 a +0,205) |
| D1b ⚠ | +2 (0 a 5) | −24 (−128 a +36) | +0,047 (−0,055 a +0,124) | +0,100 (0 a 0,312) | +0,038 (0 a 0,273) | +0,071 (−0,062 a +0,177) |
| D1 + D4 | 0 (0 a 0) | −53 (−150 a −2) | **+0,091** (+0,005 a +0,161) | 0 | 0 | +0,114 (+0,005 a +0,209) |
| D2' | −1 (−3 a 0) | −31 (−93 a 0) | +0,027 (−0,049 a +0,058) | −0,050 (−0,200 a 0) | −0,019 (−0,167 a 0) | +0,034 (−0,075 a +0,082) |
| D2' + D1 | −1 (−3 a 0) | −55 (−158 a −1) | +0,083 (−0,040 a +0,178) | −0,050 (−0,200 a 0) | −0,019 (−0,167 a 0) | +0,099 (−0,065 a +0,222) |
| P4 | −7 (−16 a −1) | −98 (−220 a −28) | +0,568 (−0,215 a +0,923) | −0,350 (−0,682 a −0,067) | −0,134 (−0,667 a −0,013) | +0,140 (−0,316 a +0,532) |

El IC de ΔFP es ancho porque U34 entra o no en cada réplica.

## 2. Lectura por palanca

**P1, D1 confirmatorio.** La ronda 2 es ciega y no se usó para elegir nada. D1 mantiene el recall del vigente (no pierde ningún TP en ninguna ronda) y baja los FP de la ronda 2 de 6 a 1 (sale todo U34; queda R202, con 1 día de historia). En la unión, precision de 0,099 a 0,186, con un Δ cuyo IC no toca 0. **Se confirma el criterio 5.** La parte no circular de la confirmación es chica: 5 FP de una sola cuenta. D1 **no mejora el recall**: ninguno de los 6 positivos nuevos supera la puerta, porque ninguno era alerta del vigente.

**P1b, D1b.** Recupera C223 y S066 (los dos FN de volumen propio), pero suma 25 FP en la ronda 2 (sus propias alertas, bloque E: 1 de 17 merecía revisión). Precision de las alertas que agrega: 2 de 30 en la unión. **No pasa E2** y es parcialmente circular.

**P2, D2' periodicidad robusta.** La medida robusta sí capta automatismos (1.116 usuario-día-tipo excluidos en 7 usuarios), pero **a U34 casi no lo toca**: 30 días de `login_attempt` (alertas de U34 de 61 a 30). Al excluir del agregado un tipo periódico conocido, otro usuario (U59) pierde un TP de compartición (C002), y el criterio 5 falla por ese caso. Sola, saca menos FP que D1; combinada con D1 suma 3 FP menos a cambio de 1 TP.

**P3, D1 + D4.** Pasa los cinco criterios. Frente a D1 sola saca **una alerta más** en DEV (59 → 58) y un FP en la unión (R202, arrastre en una cuenta con 1 día de historia), y baja el frío de 10,00 % a 9,52 %. Toca un parámetro de negocio (el decaimiento deja de llevar a alerta). Demo: el guion de `demo_exfil.py` ocurre en un solo día y sin historia; con un solo día, `apply_temporal_decay` devuelve el score del día (`scripts/_score_common.py`, `decayed[0] = scores[0]`), así que `nivel_decay = nivel` y D4 no cambia nada en la demo, por diseño (igual que D1, `05_propuestas.md` de la revisión). No se re-corrió el ensayo.

**P4, punto de operación.** El F1 de R1 se maximiza con un umbral muy alto (90,50): 6 alertas en DEV. En LOUO dentro de R1 (optimista), el umbral salta entre 49,9 y 90,5 según el usuario que se saque: TP 4, FP 55, F1 0,110, peor que el vigente. Pierde 7 TP en la unión. **Un umbral único sobre `hibrido_decay` no separa**: el problema no es el corte sino el orden.

**P4b, presupuesto** (`palancas_p4b_presupuesto.csv`). Con `hibrido_decay` como único criterio, 1 alerta por día en DEV (umbral 47,4) da precision 0,038 y recall 0,60 en la unión; 2 por día, 0,032 y 0,85; 5 por día, 0,027 y 0,95. Para recuperar los positivos de compartición (score 44–66) hay que bajar tanto el umbral que la precision cae a un tercio de la del vigente.

**P5, techo supervisado** (LOUO en la unión, 20 positivos; optimista):

| score | PR-AUC | ROC-AUC | PR-AUC pond. | PR-AUC solo R2 |
|---|---|---|---|---|
| P5a: features del IF + línea base propia | 0,251 | 0,846 | 0,092 | 0,127 |
| P5b: P5a + compartición y link público ⚠ | **0,332** | 0,854 | 0,143 | **0,244** |
| vigente `hibrido_decay` | 0,202 | 0,710 | 0,086 | 0,021 |
| vigente `risk_iso` (sin calibrar) | 0,249 | 0,856 | 0,102 | 0,055 |

Ninguno llega a 2 × 0,202 = 0,404: **no hay margen demostrado** para un modelo supervisado con estas etiquetas. Lo que más suma es la información de compartición (P5b, con circularidad parcial): en la ronda 2 multiplica el PR-AUC del vigente por 11. Que `risk_iso` ordene mejor que `hibrido_decay` (ROC-AUC 0,856 contra 0,710) dice que la calibración y el decaimiento empeoran el orden frente a estas etiquetas.

**P6, brecha de features.** De los 9 FN de las dos rondas:

| necesidad | FN | ¿está en el agregado diario del IF? | ¿está en el contrato del evento? |
|---|---|---|---|
| link público con edición sobre contenido que ya existía (tipo de share, permisos, rutas previas bajo lo compartido) | **7** (C138, C349, R082, R222, R236, R321, R344) | no: solo suma tipos distintos (`n_distinct_types`) | en CLUE sí (`type`, `params`, `path`); en el agente no hay compartición real (la red se traduce a `public_share_accessed`) |
| volumen fuerte para el usuario, moderado para la población | 2 (C223, S066) | los conteos sí; la línea base propia no (D1b la agrega) | sí |

**El 78 % de los FN necesita información que el agregado no tiene.** Cerrar esa brecha exige un detector de compartición sobre los eventos crudos. En CLUE sería posible; en el host no hay equivalente (`limitaciones.md`). No se propone cambiar el contrato.

## 3. Declaración de efectos

| palanca | parámetro de negocio | contrato del evento | scoring en línea | demo |
|---|---|---|---|---|
| D1 | no cambia ninguno (agrega factor 2, ventana 30 y mínimo 5, que serían nuevos) | no | sí (estado por usuario) | idéntica (medido en la revisión) |
| D1 + D4 | sí: el decaimiento deja de llevar a alerta | no | sí | idéntica por diseño (un solo día) |
| D2' | no (agrega 100, ±10 %, 0,8, 50 %, 30) | no | sí (agregado) | no se midió (no pasa) |
| P4 | sí (umbrales y piso) | no | sí | no se midió (no pasa) |
| P5 | — | — | no (medición) | — |
