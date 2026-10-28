# Recomendación sobre el default de producción (2026-10-28) — **decide el autor**

Nada de esto está activado. Estado por defecto = v1 exacto (regresión con las mismas 6 discrepancias, `16_` §5; SHA-256 de los 9 artefactos sin cambios).

## Qué recomiendo prender, en este orden

| # | flag | qué cambia | evidencia | riesgo | recomendación |
|---|---|---|---|---|---|
| 1 | `SCORING_TERCER_MODELO=markov` | el LSTM deja de correr; el componente de secuencia es el perfil Markov; máximo calibrado | CLUE DEV con el pipeline completo: FPR 4,4 % contra 5,6 %, S1 0,59/0,36 contra 0,11/0,12 (`16_`). HOLDOUT de CLUE del prototipo ya confirmó el ordenamiento (0,91/0,71, `12_` §7) | S2 (volumen, sintético) baja a la mitad; S1 con el pipeline completo sale de DEV (la variante se eligió ahí) | **prender** después de G3 del próximo `/goal` (medir sin decaimiento y el reparto ISO/Markov para recuperar S2) o aceptar el costo en S2 de forma explícita |
| 2 | `SCORING_GATE=real` | el gate de RF-21 decide por S1 y FPR real; S2/S3 como no regresión | cambia el criterio a datos reales sin bajar la vara (`17_` §2); ya probado con un candidato nuevo (`17_` §4.2) | ninguno sobre el scoring en vivo (solo actúa al reentrenar) | **prender** |
| 3 | `PFI_CLASIFICACION=comportamiento` (+ `PFI_SCALER_TRAIN_ONLY=1`) | entrena con 4 humanos intensos más y 12 cuentas automáticas menos; scaler sin fuga | candidato `comp` pasa el gate real (S1 +0,007, FPR +0,7 puntos dentro del margen) (`17_` §4.2) | no mejora la detección por sí solo; FPR +0,7 puntos | **prender en el próximo reentrenamiento** junto con el Markov, no aislado (como dice P-14) |
| — | umbral por cuantil móvil | — | validado en LANL (`23_`) | no implementado en la API | implementar (G2 del próximo `/goal`) |
| — | detector de novedad | — | LANL: recall casi triple que ISO (`18b_`) | no implementado | implementar (G1) |

## Qué no recomiendo todavía

- Sacar el código del LSTM: queda detrás del flag como respaldo hasta tener OpTC (P-04).
- Cambiar `w_iso`, `vida_media_dias`, umbrales o regla de piso del camino v1: no hay evidencia nueva que lo justifique para v1 (CLAUDE.md).
