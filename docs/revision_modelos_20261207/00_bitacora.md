# Bitácora: revisión de los modelos vigentes (07/12/2026)

Rama `etiquetado/matriz-confusion`. Una línea por paso: hora (ART), qué, comando o fuente, resultado.

| hora | fase | qué | fuente | resultado |
|---|---|---|---|---|
| 09:51 | — | recordatorio cada 20 min creado | CronCreate `3,23,43 * * * *` | activo |
| 09:52 | A1 | diff de código desplegado contra HEAD | `git diff --stat a8d2365 HEAD -- api scripts/_score_common.py scripts/_audit_common.py scripts/benchmark models` | 15 archivos; en `api/app/scoring` solo docstrings y comentarios, más el retiro del proveedor IAM `mock`. Nada del scoring |
| 09:52 | A2 | releases en S3 | `aws s3 ls s3://pfi-ueba-deploy-<cuenta>/releases/` | última: `20261116-165354-75f9703` (nombre anterior a la reescritura del historial; 75f9703 → a8d2365 según `G:/pfi/limpieza_historial/commit-map_viejo_a_nuevo.txt`) |
| 09:52 | A2 | integridad del tar | `sha256sum release.tar.gz` contra `release.tar.gz.sha256`; `sha256sum -c SHA256SUMS` | iguales (dd7fbba7…); SHA256SUMS OK |
| 09:52 | A2 | código de la release contra `git archive a8d2365` | `diff -rq` de `api/`, `_score_common.py` y `_audit_common.py` | sin diferencias |
| 09:52 | A2 | artefactos de la release contra los locales | `python scripts/revision/a2_integridad_release.py data/sandbox/20261207/aws/release` | 13 de 13 iguales (manifest = tar = disco) |
| 09:54 | A3 | autorización del autor: «Sí, con replay chico» | AskUserQuestion | — |
| 09:57 | A3 | secuencia de replay | `scripts/revision/a3_preparar_eventos.py` | C224, 684 eventos, 6 días, 11 KB gz |
| 09:58 | A3 | replay local (sin config) | `scripts/revision/a3_replay.py` | 684 eventos; alto 77, medio 603, bajo 4; sha f801b35e (dos corridas iguales) |
| 09:58 | A3 | EC2 prendida | `infra/deploy/prender.ps1` | running, SSM Online, `/health/ready` 200 |
| 10:01 | A3 | inventario y replay en la EC2 | SSM `AWS-RunShellScript` (`a3_ssm_params.json`) | release 75f9703 activa; artefactos iguales; sin flags del modelo; umbrales 40/70/90 |
| 10:01 | A3 | comparación local y EC2 | `scripts/revision/a3_comparar.py` | 0 diferencias de nivel; 7 scores con Δ de hasta 0,387 |
| 10:05 | A3 | causa de las Δ | `scripts/revision/a3_raw_iso.py` en los dos lados | `decision_function` difiere en el último bit; 190 empates en `iso_train_reference` |
| 10:06 | A3 | EC2 apagada | `apagar.ps1` + `estado.ps1` | stopped confirmado (8 min prendida) |
| 10:07 | B0 | métricas de `reports/matriz_confusion/` en inglés (precision, recall, specificity, npv, f1, accuracy; TP/FP/FN/TN) y parámetros `--clave`, `--salida` y `--alertas-esperadas` | `matriz_confusion.py matriz` y comparación con `git show HEAD:` (`pd.testing.assert_frame_equal`) | 7 CSV con valores idénticos; `etiquetas_finales.csv` sin cambios |
| 10:09 | B1 | vigente y control repuntuados | `puntuar.py --tag rev_vigente` (camino iso explícito); `--tag rev_control_1111 --artifacts-dir raiz_vieja` con `DETECTOR_NOVEDAD=nivel` y `PAIS_NUEVO_NIVEL=0` | vigente: 111 alertas de 6.132 (1,81 %); control: 163 (2,66 %) |
| 10:12 | B1 | reproducción | `scripts/revision/b1_clave_vigente.py` | control = clave del 11/11 en 403/403 (Δ máx. 1,4e-14); vigente = `scores_t4c_final_dev` en 6.132/6.132; vigente: 105 alertas en la muestra (98 del IF del día, 7 por arrastre del decaimiento) y 6 fuera |
| 10:13 | B2 | matriz del vigente | `matriz_confusion.py matriz --clave data/sandbox/20261207/clave_vigente.csv --salida reports/revision_modelos/b2_vigente` | TP 11, FP 94, FN 3, TN 295; precision 0,105; recall 0,786 |
| 10:15 | F | diseño de la entrega 1 | `07_segunda_ronda.md` | 300 casos: 6 alertas sin etiqueta, pooling de hasta 133, aleatorio ~127, 40 repetidos |
| 10:16 | F | el autor pide 500 casos para la entrega 1 | mensaje del autor | diseño actualizado y commiteado antes de generar (94b44f0) |
| 10:20 | F | muestra, fichas y paquete ciego de la entrega 1 | `f1_muestra.py`, `fichas.py`, `f_paquete_ciego.py` | 500 casos en `G:/Analista/segunda_ronda/entrega_1` y zip; clave sellada |
| 10:23 | F | prueba del HTML de punta a punta | `scripts/revision/f_prueba_html.cjs` (jsdom) | OK: export, validación y reimportación |
| 10:24 | B3–B5 | componentes, ranking, carga | `scripts/revision/b3_b5.py` | piso por IF: precision 0,175; umbral: 0,069; arrastre: 0/7; top-5 user share 75,7 % |
| 10:26 | B6h | empates del percentil | `scripts/revision/b6h_puntuar_empates.py` | 12 cambios de nivel (medio ↔ bajo), 0 de alerta |
| 10:27 | B6 | calibración, fuga, uso de features, sesgo entre entrenamiento y servicio | `scripts/revision/b6_correccion.py` | todo reproduce; país en 0 nodos; frío: alto = percentil 70 |
| 10:28 | B6g | suites | pytest | API 559 passed; agente 203 passed |
| 10:47 | B6a | regresión del servicio contra offline | `scripts/run_regression_test.py --camino iso` | 1.923 usuario-días, 0 diferencias |
| 10:50 | C | análisis de errores | `scripts/revision/c_errores.py` | 62 % de los FP son días normales para el usuario; U34 (login cada 32 s) = 52 de 94 FP y 61 de 111 alertas en DEV; entropía y horario dominan 58 FP y 0 TP |
| 10:55 | D | preregistro de propuestas y criterios | `04_criterios.md` | D1 a D6; pendiente de aprobación del autor |
| 11:05 | D | aprobación del preregistro | AskUserQuestion | «Aprobado, medí» |
| 11:07 | D3 | IF sin entropía ni horario y control | `scripts/revision/d3_raiz.py` | procedimiento de Fase4 con la entrada del 16/11 y el país constante: reproduce el IF vigente con Δ 0 |
| 11:09 | D2 | exclusiones del automatismo conocido | `scripts/revision/d2_exclusiones.py` | 139 días-tipo de 1 usuario; U34 no entra (CV 6,4 por pausas largas) |
| 11:17 | D | evaluación de variantes | `scripts/revision/d_evaluar.py` | D1: TP 11, FP 47, 59 alertas; D1b: TP 12, FP 51; D2, D3 y D4 no pasan; D5 = vigente; D6: PR-AUC 0,150 |
| 11:18 | D | frío y plataforma | `d_frio.py` (vigente 10,00 %, reproduce M2; D5 10,00 %); `d5_plataforma.py` | Δ ante 1 ulp: 0,491 → 0 con D5 |
| 11:20 | F | diseño de la entrega 2 | `05_propuestas.md` | 25 alertas sin etiqueta + pooling 35×3 + relleno hasta 100 |
| 11:21 | F | aprobación de la entrega 2 | AskUserQuestion | «Sí, generala» |
| 11:24 | F | entrega 2 generada y probada | `f2_muestra.py`, `fichas.py`, `f_paquete_ciego.py`, `f_prueba_html.cjs` | 100 casos en `G:/Analista/segunda_ronda/entrega_2`; clave sellada db589f8c |
| 11:26 | F | script de procesamiento de planillas | `scripts/revision/f_procesar_planilla.py` | probado con datos de juguete fuera del repo (prueba del script, no medición) |
| 11:27 | E | cierre | `06_cierre.md`; `docs/contexto/estado_modelos.md` y `limitaciones.md` actualizados; plan del goal de implementación en `G:/pfi/plan_goal_implementacion_mejoras.md` | D1 conserva 37/40 del piso, 21/60 del umbral y 1/11 de arrastre |
| 11:29 | E | el autor pide cerrar | AskUserQuestion | recordatorio cancelado; planillas de la ronda 2, en el goal de implementación (fase 1) |
| 11:31 | D | criterio 4 (demo), después del aviso de que faltaba | `scripts/revision/d_demo.py` sobre `ensayo_demo_pep.py` | con VPN: crítico en el evento 41 (vigente = D5); largo sin VPN: el vigente llega a crítico (90,79) y D5 es idéntico; D1 inactiva (un solo día) |
| 11:33 | A3, D | decisiones del autor: no repetir A3 por HTTPS; la demo real no hace falta (alcanza el ensayo) | AskUserQuestion | documentado en 01 y 05 |
