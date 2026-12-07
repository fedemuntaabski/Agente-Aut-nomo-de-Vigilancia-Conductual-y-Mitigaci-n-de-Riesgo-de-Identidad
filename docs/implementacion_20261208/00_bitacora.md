# Bitácora: implementación de D1 y D5 (08/12/2026)

Rama `modelos/implementacion-d1-d5` desde `etiquetado/matriz-confusion` (76ecb63). Plan: `G:\pfi\plan_goal_implementacion_mejoras.md`. Un `.md` por fase en esta carpeta.

| hora | fase | qué | decisión / resultado |
|---|---|---|---|
| 07/12 17:06 | 0 | Timer de 20 min creado; rama creada; lectura de CLAUDE.md, plan, `mejora_matriz_20261207/` (05–07), `revision_modelos_20261207/04_criterios.md`, prototipos (`d_evaluar.py`, `linea_base.py`, `d_puntuar_variante.py`, `d_frio.py`) y código (`hybrid_service.py`, `redis_state.py`, `_score_common.py`, `puntuar.py`, `run_regression_test.py`) | — |
| 07/12 17:10 | 1b | D4 no se implementa (opcional, sin aprobación) | `vida_media_dias` y la regla de nivel quedan como están; pendiente para el autor |
| 07/12 17:12 | 2b/3 | D5 en `to_risk_percentile`; D1 en `_score_common`, servicio, `puntuar.py` y oráculo de regresión | reproduce el prototipo: 59 alertas, 0 diferencias; unión TP 11 / FP 48 |
| 07/12 17:13 | 3 | Duda: orden de la puerta frente a la regla de ubicación | conservador: la puerta va antes y la ubicación conserva su piso (en DEV no cambia nada: 0 días de ubicación post-corte) |
| 07/12 17:15 | 3 | `regla_piso_aplicada` contaba la puerta como piso (nivel distinto del base) | ahora solo cuenta si una regla sube el nivel |
| 07/12 17:39 | 3 | Regresión 0 diferencias (1.923 usuario-días), frío 10,00 %, suite api 571 passed | commit |
| 07/12 17:50 | 2 | Preregistro de 3b, 3c y 3d (`02_preregistro.md`), commit antes de medir | 3c: dos variantes sin etiquetas (calibración siempre; decaimiento que no diluye el día). 3d: host con campo nuevo `archivos_abiertos`; LANL 2017 no tiene archivos ni conexiones salientes: solo cota del componente destino nuevo |
