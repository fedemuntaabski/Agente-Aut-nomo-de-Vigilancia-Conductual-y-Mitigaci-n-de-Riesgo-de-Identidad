# Protocolo del `/goal` de métricas reales (fijado el 2026-10-28, antes de medir)

Este documento se commitea **antes** de correr cualquier medición nueva de F1, F1b, F3 (gate), F4, F4b y F5. Lo que se cambie después queda como enmienda fechada al final, con el motivo, y nunca se aplica a una pasada de HOLDOUT ya hecha. Precedente: `11_protocolo_holdout_markov.md`.

Reglas comunes:
- Métricas válidas (tabla principal): S1 de CLUE (historiales reales, criterio del autor), FPR sobre días reales, red team de OpTC y de LANL 2015. **S2/S3 solo como "sensibilidad"**, rotulados, nunca en la tabla principal.
- IC 95 % por bootstrap sobre la unidad de identidad (víctima en CLUE, usuario en LANL, host en OpTC), 1.000 remuestreos, seed 42; diferencias pareadas con el mismo remuestreo.
- ROC-AUC por Mann-Whitney (empates 0,5). PR-AUC = average precision, siempre junto a la prevalencia.
- "Recall con FPR x" sin más aclaración = umbral en el cuantil 1 − x de los negativos del mismo conjunto (comparación de ordenamiento, no operativa). La versión operativa, sin etiquetas, es el umbral por cuantil móvil (§5).
- HOLDOUT de CLUE: ya usado el 28/10 para ISO OR Markov (`12_resultados_markov.md` §7). **No se vuelve a usar** en este `/goal`, ni siquiera para mirar.
- Salidas a `data/sandbox/20261028/<fase>/`. SHA-256 de los 9 artefactos al inicio y al final de cada fase; si cambia, se frena.

## 1. F1: afinar el Markov en CLUE (solo DEV)

**Datos:** los mismos de `clue_online` (`markov_usuario.py`): `data/processed/clean_valid_*.parquet`, escenarios de `data/benchmark/ampliado/`, víctimas DEV, sin país. Población de referencia: días ≤ 2021-08-02.

**Grilla (48 variantes):**
- orden 1 contra orden 2. Orden 2 con backoff: `p(c|a,b) = (n_abc + α·p1(c|b)) / (n_ab + α)`, con `p1(c|b) = (n_bc + α·q_c)/(n_b + α)`; el primer evento del día condiciona en (inicio, inicio).
- sin franja contra con franja: el símbolo es `tipo × franja` con 4 franjas de 6 h en hora de Viena (0-6, 6-12, 12-18, 18-24); `q` es la distribución poblacional de esos símbolos.
- α ∈ {0,5; 1; 2}.
- mínimo de días de historia ∈ {3; 7}.
- historia completa contra solo los últimos 90 días anteriores a *d* (deriva).

El score de todas las variantes es el LLR medio población − usuario de `clue_online`, con el perfil en línea y el mismo control de fuga (los días de un mundo se puntúan con el perfil anterior a T).

**Criterio único de elección:** entre las variantes con **FPR proxy ≤ 5 %**, la de mayor **AUC media de S1 sin país** = (AUC S1_similar + AUC S1_disímil) / 2, en DEV. FPR proxy = proporción de días reales posteriores al corte (todos los usuarios con perfil) por encima del p95 de los días anteriores al corte, igual que `clue_online`. Si dos variantes difieren en menos de 0,005 de AUC media, gana la más simple, en este orden de preferencia: orden 1, sin franja, α = 1, mínimo 3 días, historia completa. El prototipo (orden 1, sin franja, α 1, mínimo 3, completa) es la referencia.

**Combinaciones con ISO** (ISO = `risk_iso` v1 de `scores_v1.parquet`; Markov = variante elegida). Negativos = días limpios post-corte de las víctimas DEV. FPR total objetivo 5 %:
- (a) **OR con presupuesto repartido a la mitad:** cada detector con umbral en su cuantil 97,5 % de los negativos; se informa la FPR real de la unión. (a′) además, el reparto 50/50 ajustado para que la unión dé exactamente 5 % (búsqueda del cuantil común).
- (b) **máximo de percentiles calibrados:** percentil de cada score contra la ECDF de sus negativos; score = máximo; umbral = p95 de los negativos.
- (c) **promedio de percentiles** (control, ya se sabe que diluye); umbral = p95.

Se informa el recall en S1 similar y S1 disímil (principal) y en S2 k2/k5/k10, S2_archivos k10 y S3 (sensibilidad), junto al recall de ISO solo y del híbrido de producción ≥ alto en las mismas filas. **Chequeo de sensibilidad:** se marca si la combinación pierde más de 0,05 de recall contra ISO solo (con FPR 5 %) en algún escenario S2/S3.

**Explicación (XAI):** por día, las 3 transiciones (a → b) con mayor contribución `log p_pob(b|a) − log p_usuario(b|a)`, sumada sobre las repeticiones del par en el día. Se guarda para todos los días puntuados.

## 2. F1b: usuarios de CLUE

- **U-2:** recalcular sobre DEV, con la variante elegida en F1 y el vigente, AUC S1, recall con FPR 5 % y FPR proxy excluyendo las 6 víctimas DEV con patrón automático (`19_revision_usuarios_clue.md` H-2). Para HOLDOUT solo se **filtran** cifras ya obtenidas el 28/10 (no se vuelve a puntuar nada).
- **U-1:** regla inicial (`19_` H-1): patrón de máquina si ≥ 30 días activos y (mediana de horas distintas por día ≥ 18, o ≥ 40 % fuera de horario y ≥ 20 % en fin de semana). Se revisan a mano los uids de la frontera (los ~30 más cercanos a cualquiera de los cortes) y se fija la regla final en `scripts/_score_common.py`. La revisión mira solo comportamiento agregado (horas, días, tipos), nunca scores ni etiquetas de benchmark. Se aplica en Fase2 detrás de `PFI_CLASIFICACION=comportamiento`; el default sigue siendo el corte por volumen.
- **U-3:** FPR del híbrido de producción ≥ alto y del candidato, separada por patrón humano/automático, en el período test de ISO y en los negativos DEV.

## 3. F4b: LANL 2015 (red team real)

**Datos:** `auth.txt.gz` agregado por `scripts/lanl/extraer_auth.py` (tuplas únicas por usuario-hora con conteo y primer tiempo). Población: cuentas cuyo nombre de usuario es `U<n>` (cualquier dominio). Se excluyen cuentas de máquina (`*$`), `ANONYMOUS LOGON` y las cuentas integradas de Windows (`SYSTEM`, `LOCAL SERVICE`, `NETWORK SERVICE`, etc.), que no son personas; los 104 usuarios del red team son todos `U<n>` [V]. Identidad = `usuario@dominio` tal cual (una cuenta local `U8777@C583` es distinta de una de dominio).

**Etiquetas:** usuario-día positivo si el usuario tiene algún evento en `redteam.txt` ese día. Para tiempo hasta la primera alerta, usuario-hora positiva idem por hora.

**Calentamiento:** días 1-3. ISO se ajusta con todos los usuario-días de los días 1-3 (no supervisado; incluye 6 usuario-días con eventos del red team, contaminación aceptada y declarada). La referencia poblacional del Markov se arma con los días 1-3. No se evalúa nada de los días 1-3.

**Splits** (los dos fijados ahora):
- **T (el del plan):** DEV = días 4-28; HOLDOUT = días 29-58. HOLDOUT tiene solo 5 usuario-días positivos [V, conteo de etiquetas]: se reporta, pero es **descriptivo**; no confirma nada sobre detección. Sí sirve para FPR (todos los negativos son reales).
- **U (agregado para tener potencia):** usuarios repartidos por la paridad del primer byte de `sha256(usuario)`: par = DEV, impar = HOLDOUT; días 4-58. Es el HOLDOUT confirmatorio.
- Cada HOLDOUT se usa **una sola vez** (candado `HOLDOUT_LANL_USADO.json`), después de fijar todo en DEV.

**Detectores** (score por usuario-día; los mismos aplicados por usuario-hora para el tiempo hasta la alerta):
1. **ISO de dominio autenticación** (`IsolationForest(n_estimators=200, random_state=42)`, score = −`score_samples`). Variables por tasa: log1p(eventos), eventos por hora activa, horas activas, log1p(PC destino distintos), log1p(PC origen distintos), fracción de fallas, fracciones de logon type Network / Interactive / RemoteInteractive / otros, fracción NTLM, fracción Kerberos, fracción en horas 0-6 (reloj relativo de LANL [I]).
2. **Markov en línea:** símbolo = `PC destino | logon type`, ordenado por primer tiempo dentro del día; orden 1, α = 1; perfil propio con todos los días anteriores (mínimo 3 días activos); score = LLR medio población − usuario, con `q` = unigrama poblacional suavizado (+1, con un símbolo "desconocido").
3. **Rareza de destino:** cantidad de PC destino del día nunca vistos por el usuario en días anteriores, más la fracción (desempate); mínimo 3 días de historia.
4. **OR** de los tres con umbral por **cuantil móvil**: para el día *d*, el umbral de cada detector es su cuantil sobre todos los usuario-días puntuados en [d − 7, d) del mismo split (sin etiquetas); presupuesto de FPR repartido en tercios. FPR objetivo 5 % y 1 %.

Conjunto de evaluación: usuario-días donde los cuatro scores existen (usuarios con ≥ 3 días previos). También se reporta ISO sobre todos los usuario-días.

**Métricas:** ROC-AUC, PR-AUC con prevalencia, recall con FPR 1 % y 5 %, para cada detector y el OR; FPR y recall observados del OR operativo; tiempo hasta la primera alerta (horas entre la primera usuario-hora del red team y la primera usuario-hora en alerta del OR operativo, mediana y fracción de usuarios atacados nunca alertados).

**Lectura (fijada):** "Markov aporta" si su AUC supera a la de ISO con IC de la diferencia pareada sin el 0. "El OR aporta" si su recall con FPR 5 % supera al del mejor detector individual con IC sin el 0. Se confirma en HOLDOUT U si se repite el signo con IC sin el 0.

## 4. F4: OpTC ampliado

- **Requisito de datos:** días benignos 17-22/09 y Día 1 (23/09) de los rangos con hosts atacados. A la fecha de este protocolo **no están** (`21_inventario_datos.md`): F4 espera la descarga.
- **Etiquetas:** `scripts/optc/ground_truth_optc.csv` con host, inicio y fin de cada ventana maliciosa, día y página/línea de `data/OpTCRedTeamGroundTruth.pdf`. Host-hora positiva = se superpone con una ventana; host-día positivo = el host tiene alguna ventana ese día. Ventanas con incertidumbre (persistencia nocturna sin hora) se excluyen de la evaluación por hora y se reportan aparte.
- **Split:** entrenamiento = benignos ≤ 22/09; DEV = 23/09 (Día 1); HOLDOUT = 24-25/09 (Días 2-3), una sola pasada (candado `HOLDOUT_OPTC_USADO.json`).
- **Modelos en DEV:** ISO-CLUE transferido (v1 tal cual), ISO-host (reentrenado con benignos OpTC, variables por tasa, sin país, hora local), Markov en línea por usuario y perfil de host para cuentas sin historia, baseline sin orden y ECOD en numpy.
- **Métricas:** las de §3 (por host-día y host-hora), IC por host.
- **Decisión "un modelo con dos calibraciones" contra "dos modelos":** alcanza con uno si el mismo código (Markov en línea + ISO por tasa) entrenado/calibrado por dominio queda, en OpTC DEV, a ≤ 0,02 de AUC del mejor modelo específico de dominio; si no, dos modelos.

## 5. F5: validación del umbral por cuantil móvil

- **No** se usa HOLDOUT de CLUE.
- **LANL HOLDOUT U** (y T para FPR): umbral móvil de §3 sin cambios. **Confirma** si la FPR observada (negativos reales) cae en [4 %, 6 %] para el objetivo 5 % y en [0,5 %, 1,5 %] para el 1 %, y ninguna semana supera 8 % (resp. 3 %) salvo la primera.
- **OpTC HOLDOUT**, si F4 llega: mismo criterio, con la ventana = días anteriores disponibles.

## 6. F3: gate de reentrenamiento (R-4), detrás de flag

Nuevo criterio, **solo con `SCORING_GATE=real`** (sin el flag sigue el gate actual de RF-21). Candidato promueve si:
1. **Primario, identidad:** AUC media de S1 sin país (similar, disímil) del híbrido del candidato ≥ la del vigente − 0,02, en víctimas DEV.
2. **Primario, FPR real:** FPR ≥ alto en los días limpios post-corte de las víctimas DEV ≤ la del vigente + 0,01.
3. **Secundario, no regresión (sensibilidad):** AUC media de S2 k2/k5/k10 y S3 sin país ≥ la del vigente − 0,05.
Mismos fail-safes del gate actual. Márgenes 0,02 y 0,01 heredados del gate vigente (ruido de reentrenar medido: +0,0007 AUC, `07_reentrenamiento.md`); 0,05 del protocolo de HOLDOUT anterior.

## Enmiendas

**Enmienda 1 (2026-10-28 13:5x, antes de ver cualquier resultado de HOLDOUT de LANL).** La primera corrida de `evaluar T_HOLDOUT` cortó con `IndexError` en el cálculo del umbral móvil, **sin escribir resultados ni el candado** (log en `data/sandbox/20261028/lanl/evaluar_T_HOLDOUT.log`; no se vio ninguna métrica). Causa: §3 dice "cuantil sobre los usuario-días puntuados en [d − 7, d) del mismo split"; en el split T eso deja a los días 29-30 de HOLDOUT, donde están sus 5 positivos, sin ventana de referencia. Corrección: en el split T, la ventana del umbral móvil toma los 7 días previos de la **línea de tiempo completa** (todos los usuarios, días > 3), sin etiquetas, que es lo que haría el sistema en producción. En el split U no cambia nada (la base sigue siendo la población del split). En T DEV el resultado es el mismo, porque la ventana siempre mira hacia atrás dentro de los días 4-28. Además, los IC de un recall sin positivos con umbral se informan como `null` en vez de cortar.

**Enmienda del noveno `/goal` (31/10, P-80).** LANL 2015 se retira del todo: los criterios de este protocolo que dependían de su red team quedan como historial. Las pasadas ya hechas no se repiten ni se citan como evidencia.
