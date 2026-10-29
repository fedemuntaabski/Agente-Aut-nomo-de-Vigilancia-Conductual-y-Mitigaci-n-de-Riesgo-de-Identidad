# Recomendación sobre el default de producción (2026-10-28) — **decide el autor**

Nada de esto está activado. Estado por defecto = v1 exacto (regresión con las mismas 6 discrepancias, `16_` §5; SHA-256 de los 9 artefactos sin cambios).

## Qué recomiendo prender, en este orden

| # | flag | qué cambia | evidencia | riesgo | recomendación |
|---|---|---|---|---|---|
| 1 | `SCORING_TERCER_MODELO=markov` | el LSTM deja de correr; el componente de secuencia es el perfil Markov; máximo calibrado | CLUE DEV con el pipeline completo: FPR 4,4 % contra 5,6 %, S1 0,59/0,36 contra 0,11/0,12 (`16_`). HOLDOUT de CLUE del prototipo ya confirmó el ordenamiento (0,91/0,71, `12_` §7) | S2 (volumen, sintético) baja a la mitad; S1 con el pipeline completo sale de DEV (la variante se eligió ahí) | **prender** aceptando la caída de S2 de forma explícita, o con el decaimiento quitado solo en el camino del flag (G3, `30_`: FPR 4,37 %, S1 0,60/0,36, S2 k5 0,15; es `vida_media_dias`, decide el autor). El reparto fijo ISO/Markov no recupera S2 (`30_` c) |
| 2 | `SCORING_GATE=real` | el gate de RF-21 decide por S1 y FPR real; S2/S3 como no regresión | cambia el criterio a datos reales sin bajar la vara (`17_` §2); ya probado con un candidato nuevo (`17_` §4.2) | ninguno sobre el scoring en vivo (solo actúa al reentrenar) | **prender** |
| 3 | `PFI_CLASIFICACION=comportamiento` (+ `PFI_SCALER_TRAIN_ONLY=1`) | entrena con 4 humanos intensos más y 12 cuentas automáticas menos; scaler sin fuga | candidato `comp` pasa el gate real (S1 +0,007, FPR +0,7 puntos dentro del margen) (`17_` §4.2). G6: los +0,7 puntos son humanos (máquinas 0 FP); **con el flag Markov el candidato da FPR 4,59 % y S1 0,59/0,37**, igual que el ISO vigente (`32_`) | no mejora la detección por sí solo; FPR +0,7 puntos sin el flag | **prender en el próximo reentrenamiento** junto con el Markov, no aislado (como dice P-14) |
| 4 | `SCORING_UMBRAL_MOVIL=1` | expone el umbral por cuantil móvil y si el score lo supera en `GET /score`; **no** cambia el nivel | LANL HOLDOUT (`23_`) y CLUE DEV con el flag: FPR 4,08 % para objetivo 5 % (`29_`) | ninguno sobre el nivel (informativo); comparte ventana entre API local y AWS | **prender** como información para el analista; atar el nivel al cuantil es una decisión aparte (el cuantil depende del modelo: con `comp`, FPR 2,6 % y S1 0,36, `32_` §2) |
| 5 | `SCORING_DETECTOR_NOVEDAD=1` | suma "primer acceso a X" (destino, proceso, carpeta) a la explicación; no cambia score | LANL: la rareza de destino casi triplica el recall de ISO (`18b_`); la novedad de proceso **no** aporta sobre ella (`28_`) | ninguno sobre el nivel | **prender** como explicación; sumarlo al score solo para destino y después de validarlo en host (LANL 2017/OpTC) |

## Qué no recomiendo todavía

- Sacar el código del LSTM: queda detrás del flag como respaldo hasta tener OpTC (P-04).
- Cambiar `w_iso`, `vida_media_dias`, umbrales o regla de piso del camino v1: no hay evidencia nueva que lo justifique para v1 (CLAUDE.md).

## Actualización del segundo `/goal` (2026-10-28, `analysis/limitaciones-2`)

Orden propuesto: 2 (`SCORING_GATE=real`) → 1 + 3 juntos en el próximo reentrenamiento (Markov + comportamiento) → 4 y 5 (informativos, sin riesgo sobre el nivel). La única decisión de negocio abierta para el 1 es S2: aceptarla o quitar el decaimiento con el flag (`30_`). Siguen sin medir en este `/goal`: OpTC (sin 23/09) y LANL 2017 (no descargado), y la promoción por el planificador (> 2 h de cómputo, `32_` §3).


## Actualización del tercer `/goal` (2026-10-29, `analysis/datos-reales`)
- **Solo datos reales** (decisión del autor): S1/S2/S3 se retiraron como métricas y del código; las columnas S1/S2 de la tabla de arriba quedan como historial.
- **1 (Markov) prendido en producción local por el autor el 29/10**: medido como la API sobre días reales DEV, con la corrección del congelamiento (`43_`): FPR ≥ alto 4,48 % contra 5,59 % de v1, p90 semanal 7,26 % contra 10,09 %. La demo no cambia. EC2 pendiente de aprobación.
- **2 (`SCORING_GATE`)**: ya no existe; el gate único es el de días reales (`36_` §6).
- **Blend personal**: medido en días reales (`40_`): sube el score ~11 puntos y casi no mueve la FPR; sin cambios.
