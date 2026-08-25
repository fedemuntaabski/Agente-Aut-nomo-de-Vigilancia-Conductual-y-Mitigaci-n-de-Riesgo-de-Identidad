# Handoff — decisión de promoción RF-21 (hot-swap modelo nuevo)

Para continuar en otra sesión/entorno (Claude Code web). Contexto completo abajo, no asumir memoria de sesión previa.

## Qué pasó

Autor corrió manualmente los 12 notebooks (Fase1-6 + Auditoria1-6, orden en `docs/general/mapa_dependencias_notebooks_orden_ejecucion.md`) sobre `data/clue_combinado.json` — primera corrida real con modelo genuinamente nuevo desde que existe RF-19/20/21 (hot-swap de modelos, ver glosario `metricas_modelo` en `CLAUDE.md`). Se recolectó evidencia cruda completa, **sin tomar ninguna decisión ni acción de escritura**.

## Dónde está la evidencia

`docs/general/rf21_reporte_evidencia_corrida_real_20260823.md` — reporte completo, 6 secciones, solo datos crudos, sin conclusión.

Backup pre-corrida (para comparar): `../backup_pre_reentrenamiento_20260823/` (sibling del repo root).

## Resumen de hallazgos (condensado del reporte)

1. **12/12 notebooks corrieron limpios** — cero errores, todas celdas ejecutadas secuencialmente.

2. **9 artefactos de `api/app/scoring/artifacts.py:34-44`**:
   - 3 cambiaron de verdad (hash distinto): `isolation_forest.joblib`, `lstm_autoencoder.keras`, `lstm_threshold.pkl`
   - 4 idénticos byte a byte (esperado): scalers, type_encoding, `config_score_hibrido.json`
   - **2 NO se regeneraron** (`iso_train_reference.pkl`, `lstm_user_mean_error_train_reference.pkl`) — mismo mtime exacto que backup (2026-07-17), más viejo incluso que el resto del backup. Sin resolver si esto es esperado o un paso faltante del pipeline.

3. **Métricas crudas nuevas vs. vigentes** (`metricas_modelo`, ids 15/16):
   - iso: nuevo=0.007928075194115243 vs vigente=0.00792807519411524 (diff ~1e-15, prácticamente igual, mismo `cantidad_muestras`=12235)
   - lstm: nuevo=0.12484055207096778 vs vigente=0.11553501607593 (**peor**, +0.0093, mismo `cantidad_muestras`=37254)
   - Con el criterio literal `nuevo <= vigente` (redondeo a 6 decimales, `metricas_service.py`), **lstm NO calificaría para promoción** tal como está — iso sí. Ambos deben mejorar/empatar para que `comparar_y_promover()` haga hot-swap.

4. **Test de regresión (`scripts/run_regression_test.py`) dio FALLO**: 6 discrepancias reales `[MISMATCH]` (no `[WARMUP]`), sobre 2 usuarios (`digital-harlequin-possum-procuratorfiscal` x5, `big-maroon-lynx-radiocontroller` x1), diffs de 1.02 a 19.44 puntos de score. Primera vez que este test corre contra modelos genuinamente reentrenados — sin comparar todavía contra las 6 discrepancias históricas previas conocidas del proyecto (haría falta ver si son las mismas fechas/usuarios o discrepancias nuevas).

5. **Postgres**: `metricas_modelo` solo 2 filas (15/16, ambas vigentes). `historial_reentrenamientos` solo 1 fila vieja (id=6, 2026-08-22, actor scheduler-automatico) — nada nuevo por la corrida manual de hoy (esperado: logging automático solo dispara desde el scheduler, no desde una corrida manual de Jupyter).

6. **Anomalías adicionales**: mojibake en `variacion_metrica` (encoding), exit-code del test reportado 0 pese a `sys.exit(1)` en código + texto "FALLO" impreso (el texto es la fuente de verdad, no el exit code).

## Qué falta decidir (próxima sesión)

- **¿Se promueve el modelo nuevo?** Criterio de negocio en `metricas_service.comparar_y_promover()`: ambos modelos (iso Y lstm) deben `nuevo <= vigente`. Hoy lstm empeora → bajo criterio literal, **no promocionaría**. Pero no se aplicó el criterio todavía, solo se mostraron los números — confirmarlo corriendo o inspeccionando la función, no asumir.
- **Investigar las 2 `*_train_reference.pkl` no regeneradas** antes de decidir — si el pipeline las debería haber tocado y no lo hizo, la corrida podría estar incompleta.
- **Las 6 discrepancias del test de regresión son nuevas o ya se conocían** — comparar contra el registro histórico del proyecto (no incluido en el reporte de evidencia a propósito).
- Decisión requiere confirmación del autor antes de correr cualquier acción irreversible sobre `scripts/models/*` en un entorno que le importe (ver `CLAUDE.md`, sección "Cuándo pedir confirmación al autor").

## Qué NO hacer sin decisión explícita

- No llamar `comparar_y_promover()` ni `reload_artifacts()`.
- No sobreescribir ni restaurar artefactos desde el backup sin que el autor lo pida.
- No commitear los notebooks modificados ni el reporte sin confirmación.

## Invariantes del proyecto (recordatorio, ver `CLAUDE.md` completo)

- API es la única con autoridad para decidir nivel de riesgo / hacer hot-swap de modelos.
- `w_iso`, `vida_media_dias`, umbrales, `regla_piso` — cambios requieren evidencia documentada, no intuición.
- Redis = fuente de verdad operativa; Postgres = historial append-only, nunca se relee para decidir en vivo.
- Cambios a parámetros de negocio o al contrato del evento: coordinar agente↔API↔scripts, nunca un lado aislado.
