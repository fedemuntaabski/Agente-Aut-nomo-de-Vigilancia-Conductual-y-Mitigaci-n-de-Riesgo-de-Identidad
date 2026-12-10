# Próximo goal: estado y alternativas (actualizado 10/12/2026)

## Goal del 10/12 (cerrado): ronda 5

Rama `evaluacion/comparticion`, sin PR a `main`. Docs: `docs/evaluacion_comparticion_20261209/19_ronda5.md` y `20_cierre.md`. El default no cambió; AWS sin prender.

| fase | resultado |
|---|---|
| R (ronda 5) | control de calidad pasa (Q3 86,9 %). **8 positivos de 61, precision 0,131** (Wilson 0,068–0,238): C-R1 y C-R2 pasan, **C-R3 no pasa** (criterio 0,20). Decisión preregistrada: **la línea de la regla de identidad se cierra como límite** |
| I (regla de identidad) | no habilitada por C-R3: C-I1 a C-I5 **sin validar** |
| P (PR a `main`) | no autorizada en el texto del goal: **sin validar** |

Lecturas posteriores (no deciden): identidad sola 3/8 (IC 0,14–0,69, sin días donde medirla en la ventana puntuada); 4 de los 5 positivos de `permission_changed` son compartición (sacar la contraseña del link, link editable sobre ≥ 100 rutas).

Desvíos: la planilla se tomó de la raíz (`planilla_ronda5_entrega.csv`, no hay `G:` en esta máquina) y el sandbox está en `data/data/sandbox/` (se pasó `--dir`). Si el anidamiento `data/data` no es intencional, conviene moverlo: los scripts de `scripts/revision/` usan `data/sandbox/` por defecto.

## Decisiones pendientes del autor

| # | qué | estado | recomendación |
|---|---|---|---|
| 1 | **PR de `evaluacion/comparticion` a `main`** | CI verde en los 4 jobs (09/12); checklist en `18_cierre.md`; la ronda 5 solo suma docs y reportes | sin bloqueos técnicos. Para hacerlo en un goal: `/goal Abrir el PR de evaluacion/comparticion a main con el checklist de 18_cierre.md y 20_cierre.md, sin mergear; se cumple con el PR abierto y el CI verde en el PR` |
| 2 | **B** (eventos de identidad en el host, `17_identidad_host.md`) | solo diseño | la ronda 5 no lo justifica por métricas; es mejora de producto. Si se hace, preregistrar una regla "solo identidad" en el host con el 3/8 como indicio |
| 3 | **A1** (alto sin señal → medio) | no pasó (0,228 < 0,25) | no encender; si se quiere bajar ruido, cambiar la acción del alto sin señal con etiquetas nuevas |
| 4 | Segundo analista (60 casos a ciegas) | sin hacer | sigue siendo lo único que ataca la circularidad; la ronda 5 la vuelve a mostrar (4 de 8 positivos son de compartición) |

## Lo que ya no conviene

Lo de la versión anterior (rondas al azar, umbral de 70, supervisado, cola por `risk_iso`, censo de `login_failed`) y, desde el 10/12, **una regla de identidad o permisos en DEV**: medida da 0,131 y en la ventana puntuada no hay días donde aplicarla.

## Límites estructurales

IF entrenado en la nube (CLUE) y aplicado al host; un solo dataset real etiquetado y una sola analista; ETW para la exposición en el host; las operaciones de identidad de CLUE están casi todas en el período de entrenamiento, y su precision como regla (0,131) no alcanza.

---

# (Versión anterior, 09/12)

## Goal del 09/12 (cerrado): precision, censo de identidad y CI

Rama `evaluacion/comparticion`, sin PR a `main`. Docs: `docs/evaluacion_comparticion_20261209/15_precision.md` a `18_cierre.md`. El default no cambió.

| fase | resultado |
|---|---|
| A (bajar FP) | A1 (alto solo por score → medio) quita 8 FP sin perder TP, pero la precision llega a **0,228** (criterio 0,25): **no pasa, no se implementó**. A2: ningún subgrupo del piso por `anom_iso` cumple |
| 1 (censo de identidad) | el cruce estaba bien; los días con operaciones de identidad y permisos son **anteriores al corte** (fuera de la ventana evaluada). Ronda 5: **61 casos** en `G:\Analista\Etiquetado_ronda5\`, clave sellada `1975e00c…`, `r5_analisis.py` probado con planilla de juguete |
| 3 (CI) | **los 4 jobs en verde** a la primera: arreglo en `_deny_vigente` (proceso elevado) y ACL normalizada en el test de `icacls` real |
| B (identidad en el host) | diseño en `17_identidad_host.md`; sin implementar |

## Cuando vuelva la ronda 5

```
python scripts/revision/r5_analisis.py congelar --planilla G:/Analista/Etiquetado_ronda5/planilla_ronda5_entrega_1.csv
python scripts/revision/r5_analisis.py control
python scripts/revision/r5_analisis.py analizar
```

`congelar` no lee la clave; `analizar` exige el control previo y verifica los dos sha. Decisión ya fijada en `16_censo_identidad.md`:

- **≥ 3 positivos y precision ≥ 0,20** → el próximo goal diseña una **regla de identidad detrás de un flag apagado** (por ejemplo, "operación de identidad o de permisos en una cuenta con poca historia"), preregistrada con un criterio de FP en la ventana puntuada. Ahí casi no hay días con estas operaciones, así que la regla no movería la matriz de DEV: su valor sería en el producto (y en el host, solo con B).
- **Si no** → la línea se cierra y se documenta como límite.
- Si el control de calidad falla, la decisión queda en suspenso hasta que el autor confirme la planilla.

## Plan del próximo /goal (listo para lanzar)

**Precondición**: que la planilla de la ronda 5 esté en `G:\Analista\Etiquetado_ronda5\planilla_ronda5_entrega_1.csv`. Si no está, conviene esperar: sin ella este goal solo puede hacer la fase P.

Texto para lanzar (elegir una de las dos líneas):

```
/goal Ejecutar la sección "Plan del próximo /goal" de alternativas_proximo_goal.md. Se cumple cuando la sección Cierre está commiteada y pusheada con cada criterio marcado pasa / no pasa / sin validar; los criterios que no pasan o no se pueden validar, registrados en la bitácora, cuentan como ejecución del plan.
/goal Ejecutar la sección "Plan del próximo /goal" de alternativas_proximo_goal.md, con la fase P autorizada (abrir el PR a main, sin mergear). Se cumple cuando la sección Cierre está commiteada y pusheada con cada criterio marcado pasa / no pasa / sin validar; los criterios que no pasan o no se pueden validar, registrados en la bitácora, cuentan como ejecución del plan.
```

### Contexto: leer antes de empezar

1. Este archivo, sección "Goal del 09/12".
2. `docs/evaluacion_comparticion_20261209/16_censo_identidad.md` (preregistro de la ronda 5 y su decisión), `17_identidad_host.md` y `18_cierre.md`.
3. `docs/contexto/estado_modelos.md` y `docs/contexto/limitaciones.md`.

Estado: rama `evaluacion/comparticion` (`git pull` antes de empezar), CI verde en los 4 jobs, default sin cambios (IF + regla de ubicación + D1 + D5 + 3d). Etiquetas oficiales: R1–R3 (22 positivos). Clave de la ronda 5 sellada en `data/sandbox/20261209/r5/clave_r5.csv` (sha `1975e00c…`).

### Reglas duras

- **Timer cada 20 min** (CronCreate) como primer acto; no se cancela hasta terminar el cierre.
- Sin preguntas al autor: ante una duda, la opción conservadora, anotada en la bitácora.
- Commit y push después de cada avance importante. Sin `Co-Authored-By`, sin "Generated with" y sin ninguna mención de Claude o IA en commits, PRs ni archivos. No commitear `CLAUDE.md` ni `.claude/`.
- Solo datos reales (CLUE-LDS). Métricas en inglés (precision, recall, specificity, F1, MCC).
- **Preregistro estricto**: el criterio y su implementación se commitean antes de medir; si un criterio admite dos lecturas después de ver el resultado, vale la más estricta.
- **El default no cambia**: lo nuevo va detrás de un flag apagado. El contrato JSON del evento no se toca (la fase B del 09/12 no entra en este goal).
- No se prende AWS. Si por algún motivo se prende, se apaga con `infra/deploy/apagar.ps1`.
- Docs nuevos en `docs/evaluacion_comparticion_20261209/`, numerados desde `19_`.
- Tope: 4 h.

### Fase R: ronda 5

1. `python scripts/revision/r5_analisis.py congelar --planilla G:/Analista/Etiquetado_ronda5/planilla_ronda5_entrega_1.csv` (no lee la clave). Si Q4 no pasa, se detiene la fase y queda **sin validar**.
2. `r5_analisis.py control` (Q1–Q3 contra las fichas) y commit de `control_r5.json` y de la planilla congelada (`git add -f reports/evaluacion_comparticion/etiquetas_r5.*`) **antes** de abrir la clave.
3. `r5_analisis.py analizar` → `19_ronda5.md`: positivos y precision del censo (Wilson), por identidad y por `permission_changed`, categorías y comentarios de los positivos, y la decisión que aplica el script (la fijada en `16_`).
4. Criterios: (C-R1) Q1–Q4 pasan; (C-R2) ≥ 3 positivos; (C-R3) precision del censo ≥ 0,20. Si falla C-R1, la decisión queda en suspenso (no se hace la fase I).

### Fase I: regla de identidad detrás de un flag (solo si pasan C-R1, C-R2 y C-R3)

1. **Preregistro** en `20_regla_identidad.md`, commiteado antes de implementar: la definición de la regla escrita **sin mirar** qué tienen en común los positivos más allá de lo que fija este plan. Definición de partida: "día con al menos una operación de identidad (`email_changed`, `user_deleted`, `user_added_to_group`, `user_removed_from_group`) o `permission_changed` → nivel mínimo `alto`". Variantes solo como sensibilidad.
2. Criterios: (C-I1) en la ventana puntuada de DEV, alertas nuevas ≤ 5; (C-I2) recupera el positivo de R4 (U54, 2022-01-18); (C-I3) con el flag encendido, `demo_exfil.py` (con y sin VPN) y `ensayo_demo_pep.py` llegan al mismo nivel y acción que con el flag apagado; (C-I4) con el flag apagado, `run_regression_test.py --camino iso` da 0 diferencias (con `SCORING_API_KEY=` y `SCORING_ADMIN_KEY=` vacías, ~26 min en segundo plano); (C-I5) tests en `api/tests/` y cobertura combinada ≥ 85 %.
3. Si pasan C-I1 y C-I2: implementar en `hybrid_service.py` detrás de `SCORING_REGLA_IDENTIDAD=1` (apagado), con motivo "operación de identidad: nivel mínimo alto (flag)", y validar C-I3 a C-I5. Declarar en la tesis que la precision se midió en días anteriores al corte y que en el host la regla no dispara hasta que exista B.

### Fase P: PR a `main` (solo si el texto del /goal la autoriza)

`gh pr create` de `evaluacion/comparticion` a `main` con el checklist de `18_cierre.md` en la descripción, sin ninguna línea de atribución. **No se mergea.** Criterio: (C-P1) PR abierto y CI verde en el PR. Sin autorización, queda **sin validar** (decisión del autor).

### Cierre (obligatorio)

1. `21_cierre.md` (o el número que siga): cada criterio como **pasa / no pasa / sin validar**, con su cifra y los desvíos.
2. Actualizar `docs/contexto/estado_modelos.md` (ronda 5 y, si se hizo, la regla) y `docs/contexto/limitaciones.md`.
3. Reescribir este archivo con el estado nuevo.
4. Fila final en la bitácora, commit y push; cancelar el timer recién después.

---

## Decisiones pendientes del autor

| # | qué | estado | recomendación |
|---|---|---|---|
| 1 | **PR de `evaluacion/comparticion` a `main`** | CI verde en los 4 jobs; checklist en `18_cierre.md` | ya no hay bloqueos técnicos |
| 2 | **A1** (alto sin señal → medio) | no pasó su criterio (0,228 < 0,25); sin flag | no encender. Si se quiere bajar ruido, cambiar la **acción** del alto sin señal (aviso sin `icacls`), con etiquetas nuevas y verificando la demo (su alto tiene score 76–80) |
| 3 | **B** (eventos de identidad en el host) | solo diseño | tiene sentido si la ronda 5 justifica la regla; costo medio–alto y cambia el contrato de los dos lados |
| 4 | Segundo analista (60 casos a ciegas) | sin hacer | sigue siendo lo único que ataca la circularidad del protocolo con la compartición |

## Lo que ya no conviene

Más rondas al azar (prevalencia 0,02 %), tocar el umbral de 70 (sin datos nuevos posibles en DEV), el supervisado (23 positivos contra 50), otra cola por `risk_iso`, y `login_failed` como censo dentro de la ventana evaluada (todos sus días son anteriores al corte; un censo sobre ellos tendría el mismo problema que la ronda 5: sin score de producción).

## Límites estructurales

IF entrenado en la nube (CLUE) y aplicado al host; un solo dataset real etiquetado y una sola analista; ETW para la exposición en el host; las operaciones de identidad de CLUE están casi todas en el período de entrenamiento.

---

# (Versión anterior, 08/12 tarde)

## Goal de la ronda 4 (cerrado)

Rama `evaluacion/comparticion`, sin PR a `main`. Docs: `docs/evaluacion_comparticion_20261209/13_ronda4.md` y `14_cierre.md`.

- Ronda 4 (la analista, origen confirmado por el autor): **1 positivo de 1.000**. Su control de calidad no pasó con el criterio aplicado primero (Q3 79,7 %), así que **se informa por separado**: las cifras oficiales siguen siendo las de R1–R3 (22 positivos). Como sensibilidad, la unión R1–R4 da 23 positivos y recall ponderado 0,565 (IC 0,24–0,81).
- **Ítem 12 (supervisado) bloqueado**: necesita ≥ 50 positivos, y etiquetar días al azar ya no rinde (prevalencia 0,02 %).
- Alternativa 4 no implementada: la API no expone `risk_iso` (habría que cambiar el contrato de salida) y la cola de `risk_iso` dio 0/300 en R4. Si el autor la quiere, necesita un goal que autorice agregar el campo informativo a la respuesta.
- Alto por score 70–90: sin evidencia nueva (ningún día de R4 ≥ 70).
- CI de la rama: `api` arreglado; **`agent-windows` falla** en los tests de `icacls` real (pasan localmente).

## ¿Queda algo por mejorar? (análisis del 08/12, al cierre; corregido)

El **recall** ya no se puede mejorar de forma demostrable: cualquier cambio que agregue alertas se mediría contra 22 positivos y un IC de ±0,3. La **precision** sí: **todas las alertas del default en DEV están etiquetadas** (65 de 65, `alertas_sin_etiqueta` = 0), así que un cambio que **solo quite alertas** se mide exacto con las etiquetas de hoy (cuántos FP se van y cuántos TP se pierden). Por eso hay dos líneas que no dependen de la analista (A y B) y una que sí (1).

| # | qué | por qué | costo | necesita |
|---|---|---|---|---|
| **A** | **Bajar FP sin perder TP**, detrás de un flag. La candidata concreta son las alertas "alto por score" (score 70–90 sin otro motivo): **17 alertas, 0 TP** (`j2_motivo_alertas.csv`). Pasarlas a medio, o dejarlas como aviso sin acción, daría en la muestra precision 13/48 = **0,27** (hoy 0,20) con el mismo recall. Revisar también el piso por `anom_iso` (37 alertas, 7 TP) por subgrupo | es la única métrica que se puede mejorar y medir hoy | bajo | criterios preregistrados: 0 TP perdidos; `demo_exfil` (con y sin VPN) y la demo de Lucía sin cambios. ⚠ Se decide sobre los mismos datos donde se vio el 0/17 (la cifra es optimista, y HOLDOUT ya tiene tres usos): declararlo en la tesis. Es un cambio de parámetro de negocio, así que la decisión es del autor |
| **B** | **Eventos de identidad en el host**: leer del log de Seguridad de Windows las altas y bajas de usuarios y los cambios de grupo y de cuenta (4720, 4726, 4728/4732, 4738, 4724) y mapearlos a los tipos de CLUE que ya conoce el modelo (`user_deleted`, `user_added_to_group`, …) | el sistema se llama "riesgo de identidad", pero en el host hoy no ve ningún evento de identidad: solo procesos, archivos y red. Es una mejora del producto, no de las métricas | medio–alto: cambia el contrato JSON de los dos lados (`collectors.py` ↔ `features.py`) y el agente necesita permiso de lectura del log de Seguridad | se mide con un escenario nuevo en la demo, no con etiquetas |
| **1** | **Censo dirigido de operaciones de identidad y permisos** en DEV: los días-usuario con `email_changed` (3), `user_deleted` (1), `user_added_to_group` (5), `user_removed_from_group` (1) y `permission_changed` (53). Son unos 63 días y casi ninguno está etiquetado (conteo preliminar: verificar el cruce de uid y fecha antes de armar el paquete) | el único positivo de R4 fue de este tipo, con score 41,7: el modelo no lo ve. Es la categoría con más chance de rendir positivos por ficha, a diferencia de los días al azar (0,02 %) | ~65 fichas, bajo | la analista |
| 2 | según lo que dé 1: una **regla de identidad detrás de un flag** ("cambio de email o de grupo en una cuenta con menos de N días de historia"), preregistrada | es el hueco que dejó ver R4 | bajo–medio | etiquetas de 1 |
| 3 | **Arreglar `agent-windows` en CI** (`test_enforcement_icacls_real.py`) y después **PR a `main`** | la rama tiene A y B probados y sin mergear | bajo–medio | decisión del autor |
| 4 | **Segundo analista** (60 casos a ciegas) | la circularidad del protocolo con la compartición sigue abierta; sin esto, las cifras de compartición son optimistas | 60 fichas | otra persona |
| 5 | `login_failed` (286 días) como segundo censo, si 1 rinde | — | medio | la analista |
| 6 | Alternativa 4 (`risk_iso` en el dashboard): necesita agregar `last_risk_iso` al estado de Redis y a `UsuarioResumen` (campo informativo) | solo presentación; la evidencia a favor es débil (0/300 en la cola de R4) | bajo | que el autor autorice tocar la salida de la API |

**Orden sugerido para el próximo goal**: A (no espera a nadie) y, en paralelo, armar el paquete de 1 para la analista; 3 (CI y PR) al final. B solo si el autor quiere sumar funcionalidad antes de la entrega.

**Lo que ya no conviene**: más rondas al azar (rinden ~0), ajustar los umbrales de alto 70–90 (sin datos posibles en DEV), el supervisado (necesita ≥ 50 positivos, a los que solo se llega con censos dirigidos) y otra cola por `risk_iso`.

**Límites estructurales** (no se arreglan con un goal): IF entrenado en la nube (CLUE) y aplicado al host; un solo dataset real etiquetado y una sola analista; ETW para la exposición en el host (alto costo).

---

## Próximas alternativas, por prioridad (versión anterior a este análisis)

1. **Arreglar `agent-windows` en CI** (`test_enforcement_icacls_real.py`: los permisos del runner) y después **PR a `main`** (decisión del autor; checklist en `14_cierre.md`).
2. **Segundo analista (D)**: ahora es lo único que puede mejorar la medición. 60 casos a ciegas (los 23 positivos + 37 negativos), kappa ≥ 0,6. Sin él, la circularidad del protocolo con la compartición sigue abierta.
3. **Fuentes de positivos dirigidas** en lugar de días al azar: por ejemplo, un censo de las operaciones sensibles raras (`email_changed` y altas o bajas de usuarios en cuentas nuevas, el patrón del único positivo de R4) en todo DEV. Solo si se preregistra. Es la única vía realista hacia el ítem 12.
4. Alto por score 70–90 (0/17): sin datos nuevos posibles en DEV; queda como observación en `limitaciones.md`.
5. Pendientes previos: ETW (E), 3c-1 y D4 (G).

---

# (Versión anterior, 08/12 14:40)

## Goal del 08/12 (cerrado): qué se hizo

Rama `evaluacion/comparticion` (pusheada, último commit 70071a5, **sin PR a `main`**: decisión del autor). Docs: `docs/evaluacion_comparticion_20261209/` 08, 10, 11 y 12.

| # | qué | resultado |
|---|---|---|
| A | latencia en la nube (ítem 11) | **pasa** en la 2.ª iteración: p95 **2.770 ms** (criterio 3.110) con los eventos crudos escritos en un hilo aparte (`SCORING_CRUDOS_ASYNC=1`, solo EC2); 0 eventos perdidos, replay A3 0 diferencias, demo OK. EC2 **apagada** con la release `20261208-144234-7879c08` (rama, no `main`) |
| B | ruido de procesos (ítem 9) | **pasa y queda encendido**: coalescencia por nombre de los procesos de consola (histéresis de 10 s, herramientas MSYS huérfanas). Con ruido de consola, 319 → 17 señales; `demo_exfil` sin VPN llega como máximo a alto, con VPN a crítico. `AGENT_COALESCER_CONSOLA=0` lo apaga |
| 1 | regla U37 | pasa sus criterios, pero es casi tautológica y no hay datos donde validarla: **no se implementó** |
| 2 | sensibilidad | sin compartición: precision 0,15, recall 0,80 (10 positivos); un usuario mueve el recall 0,50–0,68; alto por score 70–90: **0 de 17**; país nuevo: 0 alertas en DEV |
| 3 | precision con presupuesto | `risk_iso` ordena mejor que el score final en todo presupuesto (top 25: 0,32 contra 0,16) |
| R4 | 1.000 casos para la analista | en `G:\Analista\Etiquetado_ronda4\` (10 entregas), clave sellada `32a3eae4…` en `data/sandbox/20261208/r4/` |

## Próximas alternativas, por prioridad

1. ⚠ `planilla_ronda4_completa.csv` (raíz, 08/12 14:43) **no se usó**: 1.000 casos completos ~12 min después de armar los paquetes, con comentarios de plantilla; no es plausible como triage humano. Confirmar su origen antes de congelarla.
   **Cuando vuelvan entregas reales de la ronda 4**: escribir `r4_analisis.py` (congelar sin leer la clave → preregistrar → analizar la unión R1–R4 con pesos). Meta: ≥ 50 positivos para el supervisado (ítem 12) y un IC más chico.
2. **Decisión del autor**: PR de `evaluacion/comparticion` a `main` (A y B pasaron todos sus criterios).
3. **Alto por score 70–90 (0/17)**: con la ronda 4, ver si se sostiene antes de proponer cualquier cambio de umbral (regla: parámetros de negocio solo con evidencia documentada).
4. **`risk_iso` como orden de revisión en el dashboard** (solo presentación, sin cambiar decisiones), si el autor lo quiere.
5. Pendientes previos: segundo analista (D), ETW (E), 3c-1 y D4 (G).

---

# (Versión anterior, 07/12)


Rama de trabajo: `evaluacion/comparticion` (pusheada; sin merge a `main`). Documentación del goal anterior en `docs/evaluacion_comparticion_20261209/` (`00_bitacora.md` y `01_diseno.md` a `08_latencia.md`). Complementa `G:\pfi\plan_goal_evaluacion_comparticion.md`.

## Contexto para arrancar en frío

- **Default vigente** (sin cambios en este goal): IF + regla de ubicación + D1 + D5 + 3d; 3b por API. Release en EC2: `20261207-160450-5148463` (la EC2 está **apagada**).
- **Flags nuevos, todos apagados**: `SCORING_ARRANQUE_UMBRAL` (ítem 7), `SCORING_CRITICO_DOS_SENALES` (ítem 10). No activar sin evidencia nueva.
- **Etiquetas**: unión R1 + R2 + R3 = 1.189 casos (1.190 con `no_se_puede_saber`), **22 positivos**, 61 usuarios. Archivo: `reports/evaluacion_comparticion/etiquetas_unidas_r3.csv` (peso `w` reconstruye los 6.132 días de DEV). R3 congelada en `etiquetas_h.csv` (sha `c8f37c0e…`).
- **Matriz del default con la unión** (`07_ronda3.md`): TP 13 · FP 52 · FN 9; precision 0,200 (Wilson 0,12–0,31), recall 0,591, recall ponderado 0,591 (bootstrap 0,26–0,83), specificity 0,955, F1 0,299, MCC 0,324.
- **Comandos de medición**: `h_analisis.py analizar` (matriz con R3), `i_cola_d1bp.py --r3` (ítems 5 y 6), `d_frio.py [--arranque T]` (frío), `run_regression_test.py --camino iso` (con `SCORING_API_KEY=` y `SCORING_ADMIN_KEY=` vacías; tarda ~26 min), `contar_viajes_process_event.py` (viajes a Redis).

## Resultado del goal del 07/12 (noche)

| # | alternativa | estado | dónde |
|---|---|---|---|
| 1 + 3 | censo de compartición (77 días) + 2 alertas sin etiqueta | **hecho**: 2 positivos nuevos (los dos de U37, link público sobre carpetas con ≥ 100 rutas, ninguno alertado). Precision de 3d 0,333 (2/6) ≥ default (C1 pasa); recall de compartición 0,417 (5/12, IC 0,19–0,68) | `07_ronda3.md` |
| 2 | 150 aleatorios en scores bajos | **hecho**: 0/150 positivos (Wilson sup. 2,5 %). El IC del recall ponderado sigue ancho (0,57): **C3 no pasa** | `07_ronda3.md` |
| 4 | segundo analista | **retirado por el autor** | `01_diseno.md` |
| 5 | cola de revisión por `risk_iso` | **no pasa** (3 TP contra 3 con k = 1, también con R3) | `04_cola_y_d1bp.md`, `07_ronda3.md` |
| 6 | D1b' | **sin efecto** (0 días nuevos: el piso por `anom_iso` ya los cubre) | ídem |
| 7 | arranque con umbral propio (T = 95) | **no pasa**: frío 0 % (criterio 3–11 %), la demo queda en medio. Flag apagado | `06_arranque.md` |
| 10 | crítico con dos señales | **no pasa**: la demo con VPN pierde terminar. Flag apagado; con `--exponer` sí funciona | `05_critico_dos_senales.md` |
| 11 | latencia en la nube | **código listo, falta medir en la nube**: viajes a Redis por evento 17 → 10; regresión 0 diferencias; local p95 13,33 ms | `08_latencia.md` |
| 8, 9, 12 | ETW, ruido de procesos, supervisado | no empezados | — |

## Qué limita hoy al sistema (actualizado)

1. **La compartición pública es el hueco principal**: 7 de 12 positivos de compartición se escapan. U37 suma 3 de los 9 FN.
2. **La medición sigue corta**: 22 positivos; el recall ponderado tiene IC 0,26–0,83. Agregar aleatorios en scores bajos rinde poco (0/150).
3. **Circularidad**: el protocolo de etiquetado usa la compartición pública como señal; sin segundo analista no se puede separar "el sistema acierta" de "el sistema y la analista usan la misma regla".
4. **Orden del score**: `risk_iso` ordena mejor que el score final (ROC-AUC 0,856 contra 0,710), pero ninguna cola o umbral derivado pasó sus criterios.
5. **Dominio**: IF entrenado con CLUE (nube) y aplicado a host; acción crítica depende casi solo de la regla de ubicación.

## Alternativas para el próximo goal, por prioridad

| # | alternativa | qué mejora | costo | necesita a la analista | criterio de éxito (fijar antes de medir) |
|---|---|---|---|---|---|
| **A** | **Cerrar el ítem 11 en la nube**: prender, desplegar la rama, `bench_aws_latencia.py`, apagar | confirma la mejora de latencia | ~40 min, algo de costo AWS | no | p95 nube ≤ 3.110 ms; replay A3 0 diferencias; demo de Lucía OK |
| **B** | **Ruido de procesos del agente** (ítem 9): separar procesos de la sesión interactiva del usuario de los del sistema/terminal | evita críticos por ruido de la máquina | medio (agente) | no | demo sin VPN en máquina con ruido: no llega a crítico; demo con VPN igual que hoy; agente ≥ 85 % de líneas |
| **C** | **Regla de "primer link público (o raro) sobre carpeta con muchas rutas"** (caso U37), detrás de flag | ataca la categoría con más FN | bajo–medio | **sí, para medirla sin circularidad**: etiquetas de alguien que no sea la analista o una ronda donde la ficha oculte el conteo de rutas | preregistrar: FP DEV ≤ +10 alertas; recupera ≥ 2 de los 3 FN de U37; ⚠ con las etiquetas actuales es circular, solo vale como indicio |
| **D** | **Segundo analista** sobre 60 casos (20 positivos + 40 negativos), a ciegas | mide el acuerdo; sin él, C sigue siendo circular | 60 fichas | **otra persona** | kappa ≥ 0,6 |
| E | **Exposición más robusta en el host** (ítem 8, ETW o auditoría de Windows) | 3d deja de depender del sondeo de `open_files` | alto (agente) | no | dispara en la demo leyendo, cerrando y conectando |
| F | **Supervisado** (ítem 12: logística con features del IF + línea base + compartición) | techo medido PR-AUC 0,33 contra 0,20 | medio | **sí: ≥ 50 positivos** (hoy 22) | PR-AUC fuera de muestra ≥ 2 × default |
| G | Decisiones del autor abiertas: **3c-1** (calibración siempre) y **D4** (decaimiento sin arrastre a alerta); con 7 fallado, 3c-1 sigue sin alternativa para el arranque | — | — | no | — |

Descartadas con evidencia (no repetir salvo datos nuevos): 5 (cola), 6 (D1b'), 7 con T = 95, 10 con la demo actual.

## Recomendación

Un goal corto de **infra y agente**: A (latencia en la nube, cerrar el ítem 11 y mergear) + B (ruido de procesos). No necesita etiquetas y deja el sistema desplegado con la mejora.

Si hay alguien disponible para etiquetar: un goal de **medición** con D (segundo analista) y, preregistrada antes, C (regla de U37) medida contra esas etiquetas.

## Pasos concretos para retomar

1. `git checkout evaluacion/comparticion` y `git pull`. Leer `docs/evaluacion_comparticion_20261209/00_bitacora.md` (últimas filas) y `08_latencia.md`.
2. **A**: `infra/deploy/prender.ps1` → `infra/deploy/empaquetar_api.ps1` (desde Git Bash necesita el `tar.exe` de Windows primero en el PATH) → `infra/deploy/desplegar_api.ps1 -Release <id>` → verificar `SCORING_CONFIG_CACHE_SEG=5` en `/etc/scoring/config.env` → `python scripts/evidencia/bench_aws_latencia.py --base-url https://<ip>.sslip.io/api --out scripts/evidencia/bench_aws_resultado_<fecha>.json` (con `SCORING_AGENT_KEY` de un uid `test-*`) → replay A3 y demo → **`infra/deploy/apagar.ps1` siempre**.
3. Si A pasa: actualizar `docs/contexto/estado_modelos.md` y `limitaciones.md` (latencia), `cierre.md` del goal, y abrir el PR de `evaluacion/comparticion` a `main`.
4. **B**: preregistrar en `09_ruido_procesos.md` antes de tocar `agent/collectors.py`; recordar que el contrato JSON del evento no se cambia de un solo lado.
5. Todavía sin hacer del cierre: `docs/contexto/estado_modelos.md` y `limitaciones.md` no reflejan R3 (matriz con 22 positivos) ni los ítems 5–11.
