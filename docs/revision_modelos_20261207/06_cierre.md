# Cierre: revisión de los modelos vigentes (07/12/2026)

Rama `etiquetado/matriz-confusion`. Plan: `G:\pfi\plan_goal_revision_modelos.md`. Trabajo exploratorio: **no se cambió el default** (`api/app/scoring/`, `_score_common.py`, `models/` y parámetros de negocio quedan intactos; `git diff a8d2365 HEAD -- api/app/scoring scripts/_score_common.py models` muestra solo docstrings y el retiro del IAM mock, de antes de este goal). HOLDOUT no se usó.

## 1. Qué corre en AWS

Release `20261116-165354-75f9703` (= commit `a8d2365`): 13 de 13 artefactos iguales a los locales, camino `iso` sin flags, umbrales vivos 40/70/90. Python 3.11.16 en la EC2 y las mismas versiones de numpy, pandas, scipy, scikit-learn y joblib. La EC2 estuvo prendida 8 minutos y se apagó; `stopped` confirmado. Detalle: `01_vigente_aws.md`.

## 2. ¿Es correcto? (detalle en `02_evaluacion_vigente.md`)

| componente | veredicto |
|---|---|
| despliegue; agregado y features; IF (sin fuga, país sin uso); calibración con historia; regla de piso; umbral; novedad informativa | **correcto** |
| cálculo en la nube contra local; percentil ISO | **correcto con reservas**: empates en la referencia, hasta 0,49 puntos según la plataforma |
| camino sin calibrar (frío) | **correcto con reservas de diseño**: alto = percentil 70 de train |
| decaimiento | implementación correcta; **su aporte no se sostiene** (11 alertas por arrastre, 0 de 7 merecían revisión) |
| regla de ubicación | no evaluable en CLUE (0 disparos post-corte) |

La regresión del servicio contra offline dio 0 diferencias en 1.923 usuario-días. Suites: API 559 passed, agente 203 passed.

## 3. Qué tan bien anda, frente al juicio de triage de la analista (ronda 1, 403 casos)

| | TP | FP | FN | TN | precision (IC 95 %) | recall (IC 95 %) | F1 | MCC | alertas DEV |
|---|---|---|---|---|---|---|---|---|---|
| vigente (AWS) | 11 | 94 | 3 | 295 | 0,105 (0,060–0,178) | 0,786 (0,524–0,924) | 0,185 | 0,227 | 111 (1,81 %) |
| default del 11/11 | 11 | 152 | 3 | 237 | 0,067 (0,038–0,117) | 0,786 | 0,124 | 0,147 | 163 (2,66 %) |

Errores (`03_errores.md`):

- **Una cuenta automática** (`login_attempt` cada 32 s) genera 61 de las 111 alertas y 52 de los 94 FP.
- El **62 % de los FP son días normales para el propio usuario**, contra 1 de 11 TP.
- Entropía y horario dominan en 58 FP y en ningún TP.
- Dos de los tres FN son **compartición pública sobre contenido existente**, una semántica que el agregado no ve.

## 4. Propuestas (preregistradas, `04_criterios.md` y `05_propuestas.md`)

| propuesta | resultado | veredicto |
|---|---|---|
| **D1 puerta de línea base propia** (2 × p90 de 30 días o récord, ≥ 5 días de historia) | TP 11 (=), **FP 47 (−50 %)**, alertas DEV 59 (0,96 %), U34 de 61 a 14, F1 0,306, MCC 0,347; frío igual por diseño | **promover al goal de implementación**, a confirmar con la ronda 2 (en parte circular con el protocolo) |
| D1b (D1 + desvío propio fuerte en lecturas o borrados) | TP 12, FP 51; parcialmente circular | evaluar con la ronda 2; no decidir con la ronda 1 |
| **D5 percentil con rango medio** | 0 cambios de alerta y de frío; Δ entre plataformas de 0,49 a 0 | **promover como corrección** |
| D4 decaimiento sin arrastre a alerta | FP 87 (no llega a ≤ 70) | descartar como está; considerar junto con D1 en el próximo preregistro |
| D2 automatismo conocido | no captó a U34 (métrica de periodicidad mal elegida) | **falta evidencia**: re-preregistrar con una medida robusta |
| D3 IF sin entropía ni horario | más alertas (136), falla el gate | descartar |
| D6 techo supervisado | PR-AUC fuera de muestra 0,150 | no hay margen con 14 positivos |

**Demo (criterio 4, `ensayo_demo_pep.py`):** D1 y D5 dan resultados idénticos al vigente; con VPN llega a crítico en el evento 41. En el guion largo sin VPN, **el vigente también llega a crítico** (90,79, evento 81), contra el 89,50 de `demo_exfil.py` real del 16/11. Ver `05_propuestas.md`.

## 5. Segunda ronda de la analista (integrada el 07/12)

- Entrega 1: 500 casos (6 alertas del vigente sin etiqueta, pooling de 255, 199 al azar y 40 repetidos).
- Entrega 2: 100 casos (25 alertas de propuestas sin etiqueta, 71 por pooling y 4 al azar).

Las dos volvieron completas el 07/12 (19 + 1 `merece_revision`; 6 positivos nuevos, 14 de los repetidos) y se congelaron antes de abrir las claves (commits d8bb6c9 y 635269b). Resultado (`docs/mejora_matriz_20261207/`):

- **Vigente en la ronda 2:** TP 0, FP 6, FN 6. Con las dos rondas: TP 11, FP 100, FN 9, precision 0,099 y recall 0,550 (ponderado 0,211, IC 0,035–0,833). El recall de la §3 (0,786) estaba inflado por el diseño de la ronda 1.
- **Acuerdo** en los 40 repetidos, ciega contra con propuesta: kappa 0,890 (0,742–1), acuerdo positivo 0,929.
- **D1 se confirma** (criterio 5): FP de la ronda 2 de 6 a 1 sin perder TP; unión: FP 48, precision 0,186. D1b falla en la ronda 2 (25 FP). D2' (periodicidad robusta) no pasa el criterio 5. D1 + D4 pasa, con 1 alerta menos que D1.
- **5 de los 6 positivos nuevos son compartición pública sobre contenido existente** (decisión 5): pasa a ser 7 de 9 FN.

## 6. Decisiones abiertas para el autor

1. **Implementar D1** en el servicio (estado por usuario en Redis: conteos por grupo de operación de los últimos 30 días activos) y en el pipeline offline. No cambia el contrato del evento. ¿Se acepta que la puerta dependa de la línea base propia, aunque el etiquetado use la misma noción?
2. **Implementar D5** en `_score_common.to_risk_percentile` (compartido con el pipeline): cambia scores hasta 0,49 puntos sin cambiar alertas.
3. **¿Cuarto uso de HOLDOUT** para validar D1 una sola vez, después de la ronda 2?
4. **D2'**: re-preregistrar el automatismo conocido con una medida de periodicidad robusta (la fracción de intervalos dentro de ±10 % de la mediana). *Hecho el 07/12: no pasa el criterio 5 (pierde un TP) y casi no toca a U34; descartada.*
5. **Compartición sobre contenido existente** (2 de 3 FN): no hay feature en el agregado. Es la misma brecha que M3, porque el agente no tiene compartición real. ¿Se acepta como limitación?
6. **Decaimiento**: D4 sola no alcanza; con D1, 10 de las 11 alertas por arrastre de DEV ya no pasan la puerta. D1 conserva 37 de las 40 alertas del piso por anomalía y 21 de las 60 del umbral del día (`scripts/revision/d_evaluar.py`, `alertas_variantes.parquet`). ¿Se deja `vida_media_dias` como está?

## 7. Estado al cierre

- `docs/contexto/estado_modelos.md` (etiquetado revisado y métricas del vigente) y `limitaciones.md` (analista única y ancla, concentración en una cuenta automática, empates del percentil, arrastre, mecánica del frío) actualizados.
- Plan del goal de implementación: `G:\pfi\plan_goal_implementacion_mejoras.md`.
- EC2: `stopped` (`estado.ps1`, 10:06). Sin push pendiente. El recordatorio de 20 minutos se cancela al cerrar.
