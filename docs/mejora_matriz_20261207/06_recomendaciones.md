# E. Recomendaciones para mejorar la matriz de confusión

Base: `03_matriz_consolidada.md`, `04_errores.md` y `05_palancas.md`. Referencia: juicio de triage de la analista, dos rondas (962 casos, 20 positivos). Δ contra el vigente en la unión sin ponderar, con IC por bootstrap pareado por usuario (`palancas_deltas.csv`).

## 1. Tabla ordenada por impacto en la matriz

| # | palanca | ΔTP | ΔFP | Δprecision (IC) | Δrecall (IC) | costo de implementación | riesgo | circularidad | veredicto |
|---|---|---|---|---|---|---|---|---|---|
| 1 | **D1 puerta de línea base propia** | 0 | **−52** | **+0,087** (+0,003 a +0,159) | 0 | medio: estado por usuario en Redis (conteos por grupo, 30 días activos) y la misma lógica en `puntuar.py` | bajo: no pierde TP en ninguna ronda; frío y demo iguales | parcial en R1; **R2 confirma sin circularidad** (pero con 5 FP de una cuenta) | **implementar en el próximo goal** |
| 2 | **D5 percentil con rango medio** | 0 | 0 | 0 | 0 | bajo (`_score_common.py` y referencias de tests) | bajo | ninguna | **implementar en el próximo goal** (corrección; no cambia la matriz) |
| 3 | D4 junto con D1 (P3) | 0 | −53 (−1 sobre D1) | +0,091 (+0,005 a +0,161) | 0 | bajo sobre D1 (regla de nivel) | toca un parámetro de negocio; ganancia de 1 alerta en DEV | ninguna | **falta evidencia** de que valga el cambio de política: con D1 queda 1 alerta por arrastre en DEV. Implementar solo si el autor quiere el frío de 9,52 % o simplificar el decaimiento; si no, dejar `vida_media_dias` como está |
| 4 | **Detector de compartición pública sobre contenido existente** (P6) | hasta +7 (7 de 9 FN) | desconocido | desconocido | hasta +0,35 sin ponderar | alto: regla o detector sobre eventos crudos de compartición (tipo, permisos, rutas previas bajo lo compartido) | sin equivalente en el host (el agente no tiene compartición real); copiaría el §4 del protocolo | **alta** (es la regla con la que se etiquetó) | **falta evidencia**: hace falta un criterio de compartición que no salga del protocolo, y un censo de los 77 días con link público sin etiqueta (abajo) para medir su precision. No entra al próximo goal como cambio del default |
| 5 | D1b (volumen fuerte propio) | +2 | −24 (+28 sobre D1) | +0,047 (−0,055 a +0,124) | +0,100 (0 a 0,312) | medio (sobre D1) | 2 TP a cambio de ~30 alertas | parcial | **descartar como está** (no pasa E2: 25 FP en R2) |
| 6 | D2' periodicidad robusta | −1 | −31 | +0,027 (−0,049 a +0,058) | −0,050 (−0,200 a 0) | alto (agregado en servicio y pipeline) | pierde un TP de compartición; casi no toca a U34 | ninguna | **descartar**. Con D1, U34 ya baja de 61 a 14 alertas |
| 7 | Umbral único sobre `hibrido_decay` (P4) | −7 | −98 | +0,568 (−0,215 a +0,923) | −0,350 (−0,682 a −0,067) | bajo (umbrales) | pierde la mitad de los TP; el umbral es inestable entre usuarios (49,9 a 90,5) | elegido con etiquetas | **descartar** |
| 8 | Modelo supervisado (P5) | — | — | PR-AUC 0,251 (0,332 con compartición ⚠) contra 0,202 | — | alto | 20 positivos de 11 usuarios | parcial en P5b | **descartar por ahora**: no llega a 2 × el vigente. Revisar con ≥ 50 positivos |

**Qué no mejora la matriz:** ninguna palanca medida mejora el recall sin pagar en FP o en circularidad. Las que bajan FP (D1, D1 + D4) dejan el recall igual. Las que suben recall (D1b, compartición) son parcialmente circulares o no tienen la evidencia de precision que haría falta.

## 2. Qué se espera de la matriz con D1

| | TP | FP | FN | precision (Wilson) | recall | F1 | MCC | alertas DEV |
|---|---|---|---|---|---|---|---|---|
| vigente, unión | 11 | 100 | 9 | 0,099 (0,056–0,169) | 0,550 (0,342–0,742) | 0,168 | 0,198 | 111 (1,81 %) |
| D1, unión | 11 | 48 | 9 | 0,186 (0,107–0,304) | 0,550 (0,342–0,742) | 0,279 | 0,297 | 59 (0,96 %) |

Fuente: `palancas_variantes.csv` (columnas `union_sp_*`).

## 3. El techo no es la etiqueta

El acuerdo de la analista consigo misma (ciega contra con propuesta, 40 repetidos) es kappa 0,89 y acuerdo positivo 0,93. Con este protocolo, la etiqueta es estable. El techo lo ponen:

1. **la semántica que falta** (compartición, 7 de 9 FN);
2. **el orden del score** (en la ronda 2, PR-AUC 0,021, igual a la prevalencia);
3. **la concentración** (U34, 57 de 100 FP; con D1, 14 alertas).

## 4. Qué etiquetado adicional rendiría más

El IC del recall ponderado (0,04 a 0,83) depende de **un solo positivo aleatorio** (R222, confianza 1). Estimar bien el recall en días de score bajo con muestreo aleatorio exigiría miles de casos (prevalencia ≈ 0,5 %: unos 2.000 casos para ver ~10 positivos). En orden de rendimiento:

1. **Censo de los 77 días post-corte con link público sin etiqueta** (25 usuarios). Prevalencia observada en ese estrato: 10 de 76 (13 %), contra 10 de 886 en el resto. Unos 10 positivos más, con certeza (peso 1): cierra el recall de la categoría que explica la mayoría de los FN y permite medir la precision de cualquier detector de compartición.
2. **Un segundo analista sobre los 20 positivos y 40 negativos de la unión** (60 casos, ciego). Mide el acuerdo entre analistas, que hoy es solo intra-analista. Necesario antes de usar la compartición como criterio.
3. **150 casos aleatorios más** en los estratos de score bajo de usuarios con historia de compartición. Acota el recall ponderado sin un costo de 2.000 casos.

No rinde más pooling por score alto: la entrega 1 dio 4 positivos en 149 casos por scorer, casi lo mismo que el azar.

## 5. Para el próximo goal (`G:\pfi\plan_goal_implementacion_mejoras.md`)

- Entra: **D1** (confirmado) y **D5** (corrección).
- No entra: D1b, D2', umbral único, supervisado.
- Decisión del autor (opcional): D4 junto con D1.
- Fuera del default, como trabajo de evaluación: censo de compartición y segundo analista.
