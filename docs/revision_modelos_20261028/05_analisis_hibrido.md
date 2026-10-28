# Combinación híbrida, decaimiento, piso y baseline personal

## Combinación (promedio 0,5 ISO / LSTM)

- Promediar con un componente cercano al azar **diluye** al bueno: S3 híbrido 0,80 vs ISO solo 0,90; S2 k=10 0,80 vs 0,88 (HOLDOUT) [V, Tabla 5.1]. Solo en S1 disímil el híbrido gana (0,68 vs 0,62).
- Consistencia entre modelos baja: Pearson −0,22, Jaccard de anomalías 0,111 [V, `metricas_alternativas_sin_sinteticos_20261018.md` #5]. Son complementarios en lo que marcan, pero el LSTM marca mayormente país/volumen.
- `w_iso` = 0,5 sin sweep ni CV (CLAUDE.md, "Configuración fija").

**Propuesta [I]:** con un tercer modelo, no promediar a ciegas. Opciones a medir con etiquetas reales: (a) máximo de percentiles calibrados, (b) combinación por rank (media de rangos), (c) stacking simple solo si hay etiquetas reales suficientes (no con sintéticos). Fijar el criterio antes de medir para no repetir la selección secuencial que DEV-test no confirmó (`candidatos_score_20261007.md`).

## Decaimiento (vida media 3 días)

- Empeora el ordenamiento en ventanas cortas (−0,004 a −0,10 de AUC), sin decaimiento sube S2/S3 a 0,86-0,88 en HOLDOUT con FPR 5 % vs 4 % [V, Tabla 5.1b].
- Se mantuvo por ser constante de negocio con respaldo en la mediana de gaps de actividad.
- **Idea [I]:** decaimiento asimétrico (sube rápido, baja lento) ya se probó combinado con otros cambios y no pasó; falta probarlo **aislado** y con etiquetas reales (OpTC: el ataque dura horas, el decaimiento puede retrasar la alerta).

## Regla de piso

- Con país, el piso de ISO lleva recall ≥ alto de S2 a 91-99 % [V]: la detección operativa fuerte sale de la ubicación.
- Con OpTC, `anom_iso` dispara en 72 % de los negativos → piso en casi todos [V]. El piso amplifica cualquier descalibración de dominio.

## Baseline personal (blend hasta 0,7)

- RMS de z-scores mapeado a dos colas: sesgo estructural hacia percentiles altos en usuarios inmaduros (mediana ~78/100) [V, CLAUDE.md]. Decisión vigente: documentar, no rediseñar.
- En OpTC el baseline propio no separa el día de ataque (percentil 56) [V].
- **Idea [I]:** si se adopta el modelo de Markov por usuario (`06_...`), cumple el rol de "comparar contra uno mismo" con una verosimilitud bien definida, y el blend RMS podría retirarse. No decidir sin medir.
