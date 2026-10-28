# Ideas sueltas y riesgos

Todo [I] salvo que se indique.

## Ideas

1. **Regla de ubicación explícita** en el motor (país nuevo para el uid → piso alto), sacando el país de los modelos. Hace honesto lo que hoy hace el interruptor de `country_changed`/`n_distinct_countries`.
2. **Transición gradual al cerrar el primer chunk LSTM** (peso del LSTM proporcional a chunks cerrados, p. ej. `min(chunks/3, 1)·0,5`) en lugar de 100/0 → 50/50. Si se reemplaza el LSTM por Markov, el problema desaparece (Markov da señal desde la segunda transición).
3. **Features por tasa** (eventos por hora activa, proporciones por tipo) para que el modelo no dependa de la escala del dominio.
4. **Ventana móvil de 24 h** para ISO online, que alinea el régimen de producción con el de entrenamiento (agregado parcial E.1).
5. **Tiempo hasta la primera alerta** como métrica principal en OpTC: para un SOC importa más que el AUC diario.
6. **Calibración de umbrales con FPR objetivo** sobre días reales (p. ej. 5 % alto, 0,5 % crítico) en cada reentrenamiento, en vez de 40/70/90 fijos. La recalibración por cuantiles ya se probó en CLUE (`candidatos_score_20261007.md`).
7. **Hash de artefactos en `metricas_modelo`** para tener versionado mínimo sin infraestructura nueva.
8. **Baseline sin orden obligatorio** en toda comparación de modelos de secuencia (frecuencia de tipos): si el modelo secuencial no lo supera, el orden no aporta.
9. **Precision@k con dos revisores** sobre 50 alertas reales de CLUE: barato y es la única precisión real del dominio.
10. **Reporte de prevalencia** junto a cada PR-AUC y F1.
11. **Determinismo** (`enable_op_determinism`, seeds) en todo entrenamiento que alimente el gate.
12. **Modelo de rareza usuario→recurso/host** para movimiento lateral en dominio host (OpTC: RDP 0501 → 0974 → 0005). Exige recurso en el contrato del evento: coordinar con el pipeline.

## Riesgos

| riesgo | impacto | mitigación |
|---|---|---|
| Elegir modelo mirando HOLDOUT varias veces | métricas optimistas | Protocolo fijado antes; HOLDOUT de OpTC usado una vez, registrado como en `manifest.json["holdout_usos"]` |
| Pocos hosts positivos aun con OpTC ampliado (~40) | IC amplios (±0,1 AUC) | Bootstrap por host; no declarar diferencias dentro del IC |
| Ground truth OpTC incompleto (actividad maliciosa no registrada) | negativos contaminados | Excluir hosts atacados de los negativos en todo el día; reportar sensibilidad |
| Mezclar dominios en un modelo | empeora ambos | Un modelo por dominio (P-03) |
| Cambiar el contrato del evento para un modelo nuevo | reentrenar todo | Markov usa solo `type` y `time`, ya presentes |
| Reentrenamiento automático sobrescribe artefactos con algo peor | regresión en producción | Backup/restauración ya existe; gate con datos reales (R-4) |
| OOM en reentrenamiento | corrida fallida | `PFI_LOW_MEM=1` (R-1) |
| Demo deja de funcionar con modelos nuevos | defensa | Validar con `scripts/ensayo_demo_pep.py` y `scripts/demo_exfil.py` (CLAUDE.md filosofía 6) |
| Confundir "real" con "realista" en la redacción | crítica del tribunal | Usar la frase de `08_datasets_reales.md` |
