# Cierre: implementación de D1 y D5, 3b–3d y despliegue (07/12/2026)

Rama `modelos/implementacion-d1-d5` (desde `etiquetado/matriz-confusion`, 76ecb63). Plan: `G:\pfi\plan_goal_implementacion_mejoras.md`. Bitácora: `00_bitacora.md`. Sin merge a `main`, sin reescritura de historia.

## Qué quedó en el default

| cambio | estado | flag | evidencia |
|---|---|---|---|
| **D1** puerta de línea base propia | **promovido** | `SCORING_PUERTA_LINEA_BASE` (encendido; `0` apaga) | reproduce el prototipo: 59 alertas DEV, 0 diferencias en 6.132 días; unión TP 11 / FP 48 (`03_d1_d5.md`) |
| **D5** percentil con rango medio | **promovido** | — (corrección) | scores iguales al prototipo; 0 alertas cambian; paridad EC2 = local con Δ 0 (`03_d1_d5.md`, `despliegue.md`) |
| **3b** cuentas de servicio declaradas | **promovido como función** (lista vacía por defecto; solo por API, el editor del frontend se retiró por decisión del autor) | — | U34 declarada (optimista): unión FP 48 → 38 sin perder TP (`04_3b.md`) |
| **3c-1** calibración siempre | **no promovido** (flag apagado): cumple la letra de los criterios pero deja ciego el arranque (frío 0 %) y la demo no llega a alto sin VPN | `SCORING_CALIBRACION_SIEMPRE` | FP 40, PR-AUC 0,238 (`05_3c.md`) |
| **3c-2** decaimiento que no diluye | **no pasa** (R2 FP 27; frío 14,29 %) | `SCORING_DECAY_SIN_DILUIR` | `05_3c.md` |
| **3d** exposición de contenido existente a un destino externo nuevo | **promovido** | `SCORING_DETECTOR_EXPOSICION` (encendido; `0` apaga) | unión TP 11 → 13, recall ponderado 0,211 → 0,250 (⚠ parcialmente circular); dispara en el host real (`06_3d.md`, `07_validacion.md`) |
| D4 | no implementado (sin aprobación del autor) | — | pendiente |

## Cifras del default nuevo (D1 + D5 + 3d)

| medida | vigente anterior | default nuevo | fuente |
|---|---|---|---|
| alertas DEV / FPR ≥ alto / p90 semanal | 111 / 1,81 % / 5,19 % | **65 / 1,06 % / 2,13 %** | `criterios_3d.csv` |
| unión (962 casos, 20 positivos) TP / FP / FN | 11 / 100 / 9 | **13 / 50 / 7** | ídem |
| precision / recall / recall ponderado | 0,099 / 0,550 / 0,211 | **0,206 / 0,650 / 0,250** | ídem |
| R1 TP / FP; R2 TP / FP | 11 / 94; 0 / 6 | 11 / 47; 2 / 3 | ídem |
| alertas de U34 | 61 | 14 | ídem |
| frío | 10,00 % | 10,00 % | `d_frio.py` |
| regresión API = offline | — | 0 diferencias en 1.923 usuario-días | `regresion_iso.json` |
| latencia local p95 | 13,51 ms | 13,90 ms | `bench_rnf01_resultado_iso_20261207.json` |
| latencia nube p95 | 3.110 ms | 3.671 ms | `bench_aws_resultado_20261207.json` |
| paridad EC2 contra local (replay A3) | 0 niveles distintos, Δ hasta 0,387 | 0 niveles distintos, Δ 0,0 | `despliegue.md` |
| demo en la nube (Lucía): crítico / confirmación | 33,8–40,3 s / 46,3–49,1 s | 31,5 s / 42,7 s | `demo_nube_ensayo_completo.txt` |
| suites | — | api 585 (cobertura 88 %), agente 206 (líneas 93,14 %), frontend 112 (líneas 98,3 %) | `07_validacion.md` |

**Advertencias de lectura:** el TP extra de 3d y la mejora de recall vienen de la ronda 2 y son parcialmente circulares (el protocolo de etiquetado usa la compartición pública con edición sobre contenido existente). La precision sube por D1, que la ronda 2 ciega confirmó con 5 FP de una sola cuenta. HOLDOUT no se usó.

## Release

`20261207-160450-5148463` instalada y verificada en la EC2 (artefactos 13/13, código, flags, config viva, paridad y demo); la instancia quedó **stopped** (`estado.ps1`), gastos VERDE. Rollback disponible: `20261116-165354-75f9703` sigue en `/opt/scoring/releases/`.

## Pendientes (al plan del próximo goal)

1. Evaluación de compartición: censo de los 77 días post-corte con link público sin etiqueta y segundo analista (`docs/mejora_matriz_20261207/06_recomendaciones.md` §4); es lo que permitiría medir 3d sin circularidad.
2. Latencia en la nube: cache de `cuentas_servicio` y tope del estado de rutas de 3d.
3. Decisiones del autor: 3c-1 (frío) y D4.
4. Demo real en el host: el crítico sin VPN depende del ruido de procesos del equipo (`07_validacion.md`).
