# Diagnóstico de viabilidad: promoción real RF-21 (2026-08-30)

Fase 1 (read-only) del pedido del autor: evaluar si es viable ejercitar hoy una promoción
real (hot-swap efectivo por `comparar_y_promover()`), sin fabricar mejora artificial.
Ninguna acción de ejecución tomada en esta sesión — solo lectura de código y datos.

## 1. Condición exacta de "mejora" (comparar_y_promover, api/app/scoring/metricas_service.py)

Por modelo (idéntica para iso y lstm, líneas ~124-129):

    mejora = vigente_valor is None or round(nuevo_valor, 6) <= round(vigente_valor, 6)

- Comparación literal `<=`, sin tolerancia de negocio. El redondeo a 6 decimales
  (`PRECISION_COMPARACION_DECIMALES`) es exclusivamente para absorber ruido de
  representación de punto flotante (~1e-16 a 1e-18) del round-trip por Postgres —
  confirmado por comentario explícito en el propio archivo, no una tolerancia de negocio.
- **Simétrico y conjunto**: `promueve = all(evaluable and mejora for iso, lstm)` (línea 138).
  Ambos modelos tienen que mejorar o empatar para que haya hot-swap. Uno solo no alcanza —
  si mejora iso pero empeora lstm (como pasó el 25/08), no promueve ninguno.
- Métricas: iso = `is_anomaly.mean()` sobre `isoforest_test_results.parquet`; lstm =
  `reconstruction_error.mean()` sobre `lstm_test_results.parquet`. Vigente se lee de
  Postgres `metricas_modelo` (`es_vigente=true`, más reciente).
- `ejecutar_pipeline_reentrenamiento()` siempre corre `export_clue_combinado.py` primero
  (regenera el export fijo que consumen los notebooks) y después Fase1→Fase6 en orden fijo,
  como subprocesos separados.

## 2. Escala del baseline vigente vs. datos nuevos disponibles

- Baseline vigente actual (filas `metricas_modelo` id=15/16, 2026-08-22, `es_vigente=True`):
  - iso: `metrica_valor=0.00792807519411524`, `cantidad_muestras=12235`
  - lstm: `metrica_valor=0.11553501607593`, `cantidad_muestras=37254`
- Ese baseline surge de entrenar/evaluar sobre `data/clue.json`: dataset sintético
  CLUE-LDS, **50,522,931 líneas** (un evento por línea), ~14.86GB, 908 uids sintéticos.
- `export_clue_combinado.py` genera `clue_combinado.json` = `clue.json` completo +
  `eventos_crudos` reales, concatenación simple sin dedup ni filtro.
- Corrida real del 25/08 (ya documentada, `rf20_rf21_corrida_automatica_real_20260825.md`):
  30 eventos reales agregados a los 50,522,931 sintéticos → candidato entrenado con
  50,522,961 líneas. Resultado: iso empató exacto (`0.00792807519411524`, mismo valor,
  mismos 12235 registros de test) y lstm empeoró (`0.11553501607593 → 0.117470766279619`,
  mismos 37254 registros de test). **`cantidad_muestras` quedó idéntica** en ambos modelos
  pese a agregar 30 eventos — ni siquiera movió el tamaño derivado de train/test.
- Hoy `eventos_crudos` tiene 36 filas — mismo orden de magnitud que las 30 ya ejercitadas
  (rechazadas). Proporción dato-nuevo:baseline ≈ 36 : 50,522,931 ≈ **1 : 1.400.000**.
- Lectura honesta: el motivo no es solo "36 es poco" — es que las métricas de comparación
  son agregados **poblacionales** (media sobre todo el test set, ~908 uids sintéticos). Un
  solo autor generando eventos reales representa como mucho 1-2 uids reales sobre una
  población de referencia de cientos de uids sintéticos: aun si esos eventos fueran
  perfectos, no hay mecanismo por el cual puedan mover una media poblacional calculada
  sobre miles de registros de test dominados por datos sintéticos. Esto no se pudo
  confirmar con 100% de certeza a nivel de código exacto de ventaneo de Fase3 (no leído en
  esta sesión) — pero el hecho empírico ya observado (cantidad_muestras sin cambios con 30
  eventos nuevos) es evidencia directa y suficiente del mismo síntoma.

## 3. Caminos honestos explorados para generar más señal real

- **(a) Agente real (`agent/main.py`) corriendo standalone**, uso genuino de la máquina —
  válido y disponible (`python -m agent.main --uid <uid> ...`, requiere `SCORING_AGENT_KEY`
  y API con `SUPABASE_DB_URL`). Con matices:
  - Señal de proceso/apps: orgánica, sin restricción de carpeta.
  - Señal de filesystem: limitada a `DEMO_ROOT` (invariante del proyecto) — usar esto exige
    tocar archivos ahí a mano, no es uso "espontáneo" real.
  - Señal de red: con la config default (`scope="marked"`) no produce nada; necesita
    `--network-scope all` para reflejar tráfico real de navegación.
  - Volumen estimado (basado en medición ya existente en el repo, sin denylist de ruido):
    decenas de eventos/hora en uso pasivo, cientos en uso activo intenso, miles solo con
    varios días corriendo sin parar.
  - **Aun en el mejor caso (miles de eventos tras varios días)**, la proporción seguiría
    siendo del orden de 1:10.000-50.000 contra el corpus sintético de 50.5M líneas —
    mejora real vs. hoy, pero probablemente sigue siendo insuficiente para mover una media
    poblacional calculada sobre cientos de uids sintéticos, por el mismo argumento
    estructural del punto 2.
- **(b) `scripts/simulator.py`** — descartado: reproduce contenido ya extraído de
  `clue.json` (mismos 3 uids fijos, mismos eventos), no aporta señal nueva aunque pega al
  pipeline real.
- **(c) `demo_exfil.py` / `catalogo_acciones.py` / `ensayo_demo_pep.py`** — generan POSTs
  reales pero con patrones fijos y repetitivos (mismo ciclo de archivos, mismos uids/eventos
  hardcodeados) — poca variedad distribucional, volumen bajo por corrida. Sirven para
  ejercitar el pipeline end-to-end, no para enriquecer la distribución de entrenamiento.
- **(d) Otro dataset legítimo no usado en `data/`** — no existe. LANL está documentado como
  legacy no consumido, pero los archivos ni siquiera están presentes en disco hoy. No hay
  alternativa real disponible fuera de `clue.json`.
- **(e) Hiperparámetros de entrenamiento** (`contamination=0.02` en IsoForest,
  epochs/arquitectura del LSTM) — técnicamente no son ni el umbral de comparación ni
  cantidad_eventos ni la métrica en sí, así que no violan literalmente ninguna de las 3
  restricciones explícitas del autor. Pero ajustarlos con el objetivo específico de forzar
  que esta comparación puntual dé "mejora" es, en espíritu, la misma trampa que fabricar
  datos — es tocar el proceso de entrenamiento para que el examen dé bien, no una decisión
  de modelado independiente. **No se recomienda** como camino para este ejercicio; sí sería
  legítimo si surgiera de un proceso de tuning con evidencia propia, ajeno a este objetivo.

## 4. Veredicto honesto

**No es viable ejercitar una promoción real hoy**, ni en el corto plazo con actividad de un
solo autor en su propia máquina. La causa no es "faltan pocos eventos" — es estructural:
las métricas de comparación son promedios poblacionales sobre un baseline sintético de
~50.5 millones de eventos / cientos de uids; ningún volumen de actividad real generable por
una sola persona en una sola máquina en un plazo razonable (horas, días, incluso semanas)
alcanza la escala necesaria para mover esa media de forma perceptible, y el redondeo a 6
decimales ya demostró no ser el problema (fue diseñado para ruido de ULP, no para esto).

Costo/beneficio de los caminos explorados:
- Camino (a) (agente real corriendo varios días) es el único genuinamente honesto y viable
  técnicamente, pero el costo (días de recolección) probablemente no cambia el resultado
  cualitativo, por el argumento de escala poblacional de arriba — no hay garantía de que
  valga la pena el esfuerzo.
- Caminos (b)/(c)/(d) descartados por no aportar señal nueva o no existir.
- Camino (e) descartado por ser, en espíritu, la misma trampa que las restricciones ya
  explícitas del autor.

**Recomendación**: documentar esto como limitación conocida en CLAUDE.md, mismo
tratamiento que ya tienen otros pendientes de esta familia (ej. "la promoción real...
sigue sin ejercitarse: confirmar con el autor antes de correr Fase1-6 completo...") —
un pendiente legítimo que requiere acumulación real de uso en producción a lo largo del
tiempo (meses/años), o un cambio de diseño (evaluar la comparación sobre un subconjunto
de test que sea 100% real, no mezclado con sintético) que es una decisión de arquitectura
separada, fuera del alcance de este diagnóstico, a discutir con el autor si le interesa.

No se tomó ninguna acción de ejecución en esta sesión — diagnóstico 100% read-only.
