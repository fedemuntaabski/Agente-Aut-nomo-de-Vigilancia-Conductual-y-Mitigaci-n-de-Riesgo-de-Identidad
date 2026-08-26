# feature/piso-ancla-y-xai — 5.A (piso en ancla), 5.B (n Welford en XAI), 5.C (doc asimetría)

Sesión sobre `feature/piso-ancla-y-xai`, creada desde `analysis/decisiones-hybrid-service` (working tree limpio confirmado al inicio). Implementa las tres acciones dejadas pendientes por `docs/general/diagnostico_decisiones_hybrid_service_20260826.md`. No commiteado — pendiente de revisión manual del autor.

## Archivos tocados

- `api/app/scoring/hybrid_service.py`: constante `ANCLA_PISO_MINIMO = 70.0`; piso aplicado a `state.last_day_score` en `COBERTURA_COMPLETA` (5.A); cómputo de `personal_baseline_n_iso`/`personal_baseline_n_lstm` y su agregado a la respuesta (5.B).
- `api/app/scoring/schemas.py`: `personal_baseline_n_iso: int` / `personal_baseline_n_lstm: int` en `EventoScoreOut` y `UsuarioResumen`.
- `api/app/scoring/routes.py`: import de `ISOFOREST_FEATURE_COLS`/`LSTM_SEQUENCE_FEATURES`; ambos campos nuevos agregados en `get_score` (`GET /usuarios/{uid}/score`) y `list_usuarios` (`GET /usuarios`), leídos directo de `state.personal_baseline`.
- `frontend/src/types/schemas.ts`: mismos dos campos en `EventoScoreOutSchema`/`UsuarioResumenSchema` (sin tocar componentes consumidores — no se pidió UI para esto).
- `CLAUDE.md`: bullet nuevo en "Restricciones y limitaciones conocidas" documentando la asimetría de tasa base ISO/LSTM en `regla_piso` (5.C). Sin cambio de comportamiento.

## Validación

- `npx tsc -b --noEmit` en `frontend/`: limpio (exit 0).
- `scripts/run_regression_test.py`: corrido antes (código pristine de `analysis/decisiones-hybrid-service`, vía un worktree temporal en HEAD) y después (working tree con 5.A/5.B aplicados). **Resultado: idéntico bit-a-bit** — mismos 6 casos de discrepancia real, mismos diffs exactos hasta la 6ª decimal, en ambas corridas:
  - `digital-harlequin-possum-procuratorfiscal`: 2020-05-15, 2020-05-19, 2020-05-20, 2020-05-22, 2020-09-08 (cobertura parcial).
  - `big-maroon-lynx-radiocontroller`: 2022-09-29 (convergencia de historial completo).

  Estos 6 casos **ya fallaban en el código pristine, antes de tocar nada de esta sesión** — no son una regresión introducida acá. No se investigó su causa raíz (fuera de alcance de este encargo); quedan como hallazgo abierto para una sesión futura si se decide perseguirlos.

### Por qué 5.A no cambió ningún resultado de la regresión (hallazgo esperado, explicado)

El encargo anticipaba que "es esperable que algún caso del camino combinado cambie" — no ocurrió, y se verificó por qué con instrumentación temporal (agregada y removida en esta misma sesión, no queda rastro en el código final):

- El condicional de 5.A **sí se ejecuta y sí aplica el piso**: en la corrida completa de regresión (15 uids, ~68.237 eventos evaluados), el piso entró en juego 1.275 veces a nivel evento individual.
- Pero `state.last_day_score` se recalcula en **cada evento** dentro del mismo día, y solo el valor del **último evento del día** es el que efectivamente se persiste como ancla para el día siguiente (`_fold_in_closed_day`, ver `hybrid_service.py`).
- Análisis agrupado por `(uid, fecha)` sobre las 1.923 combinaciones día-usuario replayadas: en **0 de 1.923 casos** el valor del último evento del día difirió entre "con piso" y "sin piso". Es decir, en todos los días donde el piso disparó en algún momento intermedio, la evidencia acumulada de eventos posteriores ese mismo día ya había empujado el blend crudo por encima de 70 antes de que el día cerrara — el piso nunca terminó siendo el valor decisivo para el ancla, en ninguno de los usuarios/días de este fixture de regresión.
- Conclusión: el fix es correcto y está activo (se demuestra que dispara), pero el fixture de regresión (15 uids elegidos por otros motivos históricos, no para cubrir este caso) no contiene ningún día real donde el piso sea la última palabra. El ~41-43% estimado en el diagnóstico previo se calculó sobre la población completa (61.283 filas), no sobre este subconjunto de 15 uids — no hay contradicción, solo cobertura distinta. Si se quiere evidencia positiva de que 5.A cambia un resultado real, haría falta identificar manualmente un uid/día de la población completa donde el piso sea el último evento del día (fuera de alcance de esta sesión).

## Incidente durante la sesión: pérdida de datos (ya resuelto con el autor)

Para conseguir una corrida "antes" 100% limpia (sin contaminar con ediciones concurrentes), se armó un `git worktree` en un directorio temporal apuntando a `HEAD` (pre-ediciones), enlazando los directorios de artefactos ignorados por git (`data/feature`, `data/processed/score_hibrido`, `scripts/models`, `reports/score_hibrido`) vía NTFS junctions para que el proceso pudiera cargar los modelos.

Al correr `git worktree remove --force` sobre ese directorio temporal, el recorrido recursivo de git atravesó las junctions como si fueran directorios normales (las junctions son transparentes para operaciones de archivo — borrar un archivo "dentro" de la junction borra el archivo real de destino) y borró el contenido real de `data/feature/` (520MB: `lstm_sequences.npy`, `scaler_isoforest.pkl`, `scaler_lstm.pkl`, `isoforest_features.parquet`, `sequence_uid_map.pkl`) y `data/processed/score_hibrido/` (11MB: `isoforest_risk_full.parquet`, `lstm_risk_full.parquet`, `score_hibrido_final.parquet/csv`, `resumen_normalizacion_full.csv`) antes de abortar por un error de "Filename too long". `scripts/models/` y `reports/score_hibrido/` no fueron tocados (el recorrido alfabético de git llegó primero a `data/`).

Estos directorios son artefactos derivados (salida de Fase1-Fase3 y Fase4-Fase6 respectivamente), no versionados en git. El dato crudo de origen (`data/clue.json`, `data/clue_combinado.json`) **no se vio afectado** — son regenerables corriendo el pipeline de notebooks. Consultado, el autor optó por regenerarlos manualmente por su cuenta; no se tocó nada más del lado del pipeline en esta sesión.

**Nota para la próxima vez que se necesite una corrida "antes" limpia sin usar el working tree real**: usar `git worktree add` en un directorio temporal está bien, pero enlazar directorios ignorados por git vía NTFS junction y después removerlo con `git worktree remove` es peligroso — preferir copiar (no symlink/junction) los artefactos necesarios al worktree temporal, o limpiar manualmente con `rmdir /S /Q` apuntado directo a cada junction individual (no al padre que las contiene) antes de borrar el resto del árbol.
