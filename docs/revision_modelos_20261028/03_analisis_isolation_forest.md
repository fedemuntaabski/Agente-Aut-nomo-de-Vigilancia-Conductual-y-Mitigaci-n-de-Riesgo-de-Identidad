# IsolationForest: ¿está bien planteado?

**Veredicto: sí en lo esencial, con defectos corregibles.** Es el componente que sostiene la detección (HOLDOUT S2 0,76-0,88, S3 0,90 sin país, con split temporal limpio) [V, `informe_final_modelos.md` Tabla 5.1].

## Qué está bien

- **Unidad usuario-día** y 8 variables interpretables (volumen, tipos distintos, países, archivos, logins, hora media, fuera de horario, entropía): coherente con UEBA y explicable por z-score.
- **Split temporal** (entrena con `date <= 2021-08-02`): evaluación sin fuga de futuro.
- **Ablación:** ninguna variable domina el ranking (Spearman 0,94-0,99 al reemplazar cada una por su mediana) [V, `sesion_higiene_pipeline_20261006.md` 5b].
- Determinista y reproducible bit a bit (Fase3 re-ejecutada en sandbox) [V, `auditoria_notebooks_20261023.md` §2].

## Defectos

| # | defecto | evidencia | severidad | corrección propuesta |
|---|---|---|---|---|
| I-1 | `n_distinct_countries` funciona como interruptor: latente (nunca > 1 en test), y forzarlo a 2 vuelve anómalo el 49,6 % de los días | [V] `sesion_higiene_pipeline` 5b | alta | Sacar el país del modelo y llevarlo a una regla explícita del motor (P-10) |
| I-2 | Horas en UTC, dataset en Viena: `off_hours_ratio` cambia en 48 % de los usuario-días | [V] `auditoria_tz_utc_vienna.py`, `tz_utc_vienna.json` | media | Hora local del dataset (v2 `a4` ya lo hace); en producción, hora local del agente |
| I-3 | Scaler ajustado con train + test (Fase3 celda 11) | [V] 7 de 12.236 predicciones cambian | baja | Ajustar solo con train (v2 `a5`) |
| I-4 | Corte temporal = percentil 80 de fechas, recalculado en cada corrida | [V] `sesion_s6b_verificacion_20261008.md` A1 | alta para reentrenar | Parámetro fijo (P-06) |
| I-5 | Conteos absolutos: no transfiere a otro dominio (OpTC FPR 75 %, todos los usuarios en la cola) | [V] `piloto_optc_20261023.md` | alta fuera de CLUE | Features por tasa + modelo por dominio (P-03, P-05) |
| I-6 | Online se evalúa sobre el agregado parcial del día; se entrenó con días cerrados | [V] CLAUDE.md "Agregado parcial (E.1)" | media | Entrenar también con agregados parciales (prefijos del día) o puntuar con ventana móvil de 24 h |
| I-7 | Débil en sustitución de cuenta (S1 0,46-0,62): ve el volumen, no el "estilo" del usuario | [V] Tabla 5.1 | media | Es el hueco que llena el tercer modelo (`06_...`) |
| I-8 | `contamination` / umbral de anomalía y referencias de percentil sin calibrar contra etiquetas reales | [I] | media | Calibrar con OpTC ampliado (FPR objetivo fija) |

## Mejoras con mayor retorno esperado [I]

1. Quitar país + hora local (I-1, I-2): cambia poco el ranking sin país y elimina el interruptor.
2. Agregar compartición como feature (v2 lo hizo; ganancia circular con S2, pero en OpTC "conexión saliente" sí es señal real de exfiltración).
3. Para el dominio host: entrenar con benignos OpTC y features por tasa; medir con el ground truth real.
