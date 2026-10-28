# Revisión de componentes: ¿qué sacar y qué agregar? (2026-10-28)

Pedido del autor: revisar los modelos actuales y decidir si hace falta agregar alguno o sacar alguno con rendimiento muy bajo. Solo métricas válidas: S1 (historiales reales), FPR en días reales y red team real (LANL); S2/S3 como sensibilidad. Detalle en `15_`, `16_`, `18b_`, `22_`.

## Tabla de decisión

| componente | qué detecta | evidencia principal | ¿vale la pena? | recomendación |
|---|---|---|---|---|
| **Isolation Forest** (usuario-día) | volumen y horario raros frente a la población | CLUE: S1 0,53/0,67 (no ve identidad), S2/S3 0,81-0,93; LANL por tasa: AUC 0,81 en HOLDOUT, pero recall 0,17 con FPR 5 % | **sí** | **Mantener.** Corregir hora local, país fuera del modelo (regla aparte), scaler solo-train y variables por tasa en el dominio host |
| **Autoencoder LSTM** | (debería) orden de eventos | CLUE S1 0,557 [0,499–0,609] / 0,584: el IC de S1 similar toca el azar; Markov le gana por +0,27/+0,29 (IC sin el 0); permutar la secuencia no cambia nada; 72 % del error es país; necesita TensorFlow | **no** | **Sacar del default** cuando el autor apruebe el cambio: reemplazado por Markov (`SCORING_TERCER_MODELO=markov`). El código queda detrás del flag como respaldo (P-04) |
| **Perfil Markov en línea** (nuevo, F2) | identidad: otra persona usando la cuenta | CLUE S1 0,824/0,872 (+0,24/+0,19 contra producción); pipeline completo FPR 4,4 % contra 5,6 %; **LANL: no detecta credenciales robadas** (0,47-0,61) | **sí, para identidad** | **Agregar (ya está detrás de flag).** Presentarlo como detector de sustitución de cuenta, no como detector general |
| **Rareza / novedad por usuario** (nuevo, medido en LANL) | primer acceso de la cuenta a un recurso (equipo, proceso, carpeta, destino) | LANL HOLDOUT: AUC 0,78, PR-AUC 69 × prevalencia, recall 0,47 con FPR 5 % (casi el triple que ISO); en línea, sin entrenamiento, explicable ("primer acceso a X") | **sí** | **Agregar** como tercer detector del OR (propuesta P-23, decide el autor). En el agente: proceso nunca visto, destino de red nunca visto, carpeta nunca tocada, con los mismos campos que ya llegan |
| **Combinación por promedio (w_iso = 0,5)** | — | diluye: S1 disímil 0,64 → 0,39 con promedio; el "alto" de producción da ~5 % solo porque el LSTM casi siempre está bajo | **no** | Reemplazar por **OR / máximo de percentiles** con umbral por cuantil móvil (validado en LANL HOLDOUT, `23_`) |
| **Decaimiento (vida media 3 días)** | persistencia del riesgo | empeora el ordenamiento en ventanas cortas (`05_`); con el flag apaga la detección sin piso (alto sin piso: FPR 1,2 %, S1 0,20) | dudoso | **Medir sin decaimiento** con el pipeline nuevo (próximo `/goal`); no es seguro sacarlo sin esa medición |
| **Regla de piso** | lleva a "alto" si un detector marca anomalía | con el flag, es la que da la detección operativa del Markov | sí | Mantener, derivada del presupuesto de cada detector (percentil 95 = 5 %) |
| **Baseline personal (blend RMS)** | comparación con uno mismo | sesgo estructural en usuarios con poco historial (`CLAUDE.md`); el Markov ya cumple el rol de "contra uno mismo" con una verosimilitud bien definida | dudoso | **Medir quitarlo** con el flag Markov prendido (próximo `/goal`); no sacarlo sin evidencia |
| **ECOD** | lo mismo que ISO | redundante con ISO (`13_` §1) | no como componente extra | Solo como reemplazo explicable de ISO a futuro |
| **Explicación por z-score de ISO** | XAI | cubre ISO; con el flag se suman las transiciones del Markov | sí | Sumar "primer acceso a X" de la rareza: cierra RNF-11 para los tres detectores |

## Arquitectura propuesta (para decidir)

```
por usuario-día (y por evento, en línea):
  ISO por tasa            -> percentil contra días reales        (volumen y horario)
  Markov en línea         -> percentil contra días reales        (identidad)
  Novedad por usuario     -> cantidad/fracción de primeros accesos (credenciales y movimiento lateral)
  alerta = OR de los tres, umbral por cuantil móvil de días reales recientes,
           presupuesto de FPR repartido por dominio (CLUE: ISO + Markov; host Windows: ISO + novedad + Markov)
  explicación = features de ISO + transiciones raras + recursos nuevos
```

Sin TensorFlow en el scoring, sin cambio del contrato del evento (la novedad usa `type` y `params` que ya llegan: archivo, proceso, IP/puerto) y con la separación PEP/PDP intacta. **Cambiar el default lo decide el autor.**
