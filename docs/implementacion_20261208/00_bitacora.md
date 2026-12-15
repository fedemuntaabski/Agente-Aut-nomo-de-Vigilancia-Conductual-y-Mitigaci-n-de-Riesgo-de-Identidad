# Bitácora: implementación de D1 y D5 (08/12/2026)

Rama `modelos/implementacion-d1-d5` desde `etiquetado/matriz-confusion` (76ecb63). Plan: `G:\pfi\plan_goal_implementacion_mejoras.md`. Un `.md` por fase en esta carpeta.

| hora | fase | qué | decisión / resultado |
|---|---|---|---|
| 07/12 17:06 | 0 | Timer de 20 min creado; rama creada; lectura de las instrucciones del proyecto, plan, `mejora_matriz_20261207/` (05–07), `revision_modelos_20261207/04_criterios.md`, prototipos (`d_evaluar.py`, `linea_base.py`, `d_puntuar_variante.py`, `d_frio.py`) y código (`hybrid_service.py`, `redis_state.py`, `_score_common.py`, `puntuar.py`, `run_regression_test.py`) | — |
| 07/12 17:10 | 1b | D4 no se implementa (opcional, sin aprobación) | `vida_media_dias` y la regla de nivel quedan como están; pendiente para el autor |
| 07/12 17:12 | 2b/3 | D5 en `to_risk_percentile`; D1 en `_score_common`, servicio, `puntuar.py` y oráculo de regresión | reproduce el prototipo: 59 alertas, 0 diferencias; unión TP 11 / FP 48 |
| 07/12 17:13 | 3 | Duda: orden de la puerta frente a la regla de ubicación | conservador: la puerta va antes y la ubicación conserva su piso (en DEV no cambia nada: 0 días de ubicación post-corte) |
| 07/12 17:15 | 3 | `regla_piso_aplicada` contaba la puerta como piso (nivel distinto del base) | ahora solo cuenta si una regla sube el nivel |
| 07/12 17:39 | 3 | Regresión 0 diferencias (1.923 usuario-días), frío 10,00 %, suite api 571 passed | commit |
| 07/12 17:50 | 2 | Preregistro de 3b, 3c y 3d (`02_preregistro.md`), commit antes de medir | 3c: dos variantes sin etiquetas (calibración siempre; decaimiento que no diluye el día). 3d: host con campo nuevo `archivos_abiertos`; LANL 2017 no tiene archivos ni conexiones salientes: solo cota del componente destino nuevo |
| 07/12 17:55 | 3b/3c | Medidas: 3b FP 48→38 (optimista); 3c-1 FP 40, frío 0 %; 3c-2 R2 FP 27, frío 14,29 % | 3b pasa; 3c-2 no pasa (flag apagado) |
| 07/12 18:04 | 3d | CLUE: unión TP 13 / FP 50, recall pond. 0,250; frío 10 %; LANL 2017 sin señal posible (cota destino nuevo 9,02 %) | pasa 1–5 (parcialmente circular) |
| 07/12 18:10 | 3c/3d | Ensayo de demo: 3c-1 nunca llega a alto (solo crítico por ubicación); 3d con --exponer dispara en el evento 11 | **duda 3c-1**: cumple la letra de los criterios pero deja ciego el arranque y cambia la demo → conservador: flag apagado, decisión del autor. 3d se promueve (flag encendido) |
| 07/12 18:37 | 4 | Regresión con D1+D5+3d: 0 diferencias (1.923 usuario-días); suites: api 585 passed (cobertura 88 %), agente 206 passed (líneas 93,14 %), frontend 35 passed; latencia local p95 13,90 ms (≤ 16,21) | verde |
| 07/12 18:40 | 3b | **Decisión del autor**: sacar del frontend el editor de cuentas de servicio | editor retirado; la lista se administra por API (`PUT /config/cuentas_servicio`, con auditoría); en el frontend queda solo el rótulo de auditoría para que la página no rechace esas entradas |
| 07/12 18:44 | 4 | `demo_exfil.py` real en el host (API local :8011, agente vivo): 3d dispara (1.1.1.1 + informe_existente.txt); crítico antes de la VPN también en el control por procesos ajenos | documentado como limitación del entorno; revert hecho, procesos detenidos |
| 07/12 18:48 | 4 | El autor señala que la demo vigente es la de `demo/` (Lucía). Ensayo en proceso con su siembra real | idéntica con y sin D1/3d; crítico por ubicación. La corrida real de esa demo se hace contra la EC2 (está diseñada para AWS: comparte Redis/Supabase, Keycloak, keys en Parameter Store) |
| 07/12 18:59 | — | Pedido del autor: carpeta en el escritorio con los CSV de la analista | `C:\Users\FEDE\Desktop\Etiquetado_Vani_CSV` (+ .zip): ronda 1, ronda 2 (dos entregas) y consolidado del repo; copias, originales intactos |
| 07/12 19:01 | 5 | Gate RF-21 vigente contra vigente con el default nuevo | promueve, Δ 0 (1,06 % / 2,13 %) |
| 07/12 19:03–19:26 | 6 | Despliegue: release 20261207-160450-5148463 + frontend 20261207-160601; artefactos 13/13; sin flags; config viva default; replay A3 0 diferencias (Δ 0,0); demo de Lucía en la nube OK (crítico 31,5 s, confirmado 42,7 s); latencia nube p95 3.671 ms | sin rollback. `empaquetar_api.ps1` necesitó el `tar.exe` de Windows primero en el PATH (desde Git Bash) |
| 07/12 19:26 | 6 | `apagar.ps1` + `estado.ps1` = stopped; gastos VERDE | EC2 prendida ~22 min |
| 07/12 19:28 | 7 | `cierre.md`, `despliegue.md`, `estado_modelos.md`, `limitaciones.md`; plan del próximo goal en `G:\pfi\plan_goal_evaluacion_comparticion.md` | timer cancelado al final |
| 07/12 19:38 | 4 | Cobertura del frontend 34,92 % → 98,3 % (112 tests nuevos de páginas y formularios; solo archivos de test y helpers en `src/test/`) | el goal pide ≥ 85 % en las tres suites; lint, tsc, tests y build en verde. El frontend desplegado no cambia (solo tests) |
