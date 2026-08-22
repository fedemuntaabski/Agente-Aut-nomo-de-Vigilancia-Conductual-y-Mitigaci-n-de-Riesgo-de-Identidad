# Sesión 47 — cierre del pendiente "factibilidad Opción 2" (personal_baseline)

Rama `feature/cu03-reentrenamiento`. Read-only: verifica contra código real (no memoria) si la
integración del baseline personal en `hybrid_service.py` quedó completa tras Fase 2a/2b, o si
sigue habiendo algo suelto de la nota original de "diagnóstico de factibilidad de la Opción 2".

## 1. ¿Integración completa y coherente?

Sí. `hybrid_service.py:201-236` conecta `personal_baseline` al score híbrido de punta a punta:

- `w_personal = _peso_personal(state.total_events)` (línea 209), calculado una sola vez, usado
  en ambos lados (iso/lstm).
- Lado ISO: `personal_risk_percentile` + `blend_con_personal` → `risk_score_iso_ajustado`
  (línea 210-211), calculado **antes** de `update_personal_baseline` (línea 220-223) y **antes**
  de `check_and_rotate_anchor` (línea 232) — evita que el evento actual se auto-incluya en su
  propia referencia (comentario línea 201-208 lo documenta explícitamente).
- Lado LSTM: mismo patrón, pero el blend (línea 236) se aplica **dentro** de la rama
  `coverage == COBERTURA_COMPLETA` — correcto, porque `lstm_risk_user` solo existe con cobertura
  completa; con cobertura parcial, `risk_score_hibrido_dia` usa directo
  `risk_score_iso_ajustado` (línea 242), que ya trae su propio blend aplicado.
- `regla_piso` (línea 253-256, `assign_nivel_con_piso`) sigue leyendo únicamente
  `iso_result.is_anomaly` / `is_anomaly_lstm_user`, calculados contra el modelo poblacional puro
  — el blend nunca toca esos dos booleans. Confirma por lectura de código lo que CLAUDE.md ya
  afirmaba.
- Sin `TODO`, `FIXME` ni comentario de "falta implementar" en ningún punto de la cadena
  `personal_baseline_service.py` ↔ `hybrid_service.py`.

## 2. ¿Algo pendiente/parcial?

No, del lado de integración. La nota original — "diagnóstico de factibilidad de la Opción 2
(baseline personal liviano, blend en cold-start)" — quedó **resuelta por la implementación
real**: Fase 2a (commit `aed9282`) implementó exactamente esa variante y Fase 2b la extendió con
drift alert (detección/auditoría, sin enforcement, sin tocar el pipeline de score). No hace
falta trabajo adicional para "conectar" `personal_baseline` al score híbrido — ya está conectado
y coherente con las reglas de negocio existentes (`regla_piso`, cold-start, congelamiento en
anomalía).

## 3. Tema aparte, no relacionado con integración: hallazgo RMS

Sí existe un tema abierto, pero es **de otra categoría** — calidad/comportamiento del modelo, no
wiring: el hallazgo de `_rms_percentile` (`personal_baseline_service.py:64-73`), documentado en
`docs/general/sesiones_46.md`. El RMS de z-scores no colapsa cerca de percentil 0 para eventos
típicos de un uid con historial maduro (mediana simulada ~66/100 en vez de bajo) — propiedad
estructural del RMS con 7-8 features, no un bug de integración. Sesión 46 prototipó un
recentrado (`E_RMS[k]` + remapeo a una cola) en un script standalone **fuera del repo**
(scratchpad), redujo el diff de regresión ~53% pero no lo suficiente para cerrar el caso
(`FULL_HISTORY_TOLERANCE=0.5`), y **no se aplicó** a `personal_baseline_service.py`. Sigue sin
evidencia empírica propia suficiente y sin resolver el empeoramiento observado en rampa temprana
— deliberadamente no llevado a código, no una integración a medio terminar.

## Conclusión

Pendiente "factibilidad Opción 2" → **cerrado**, sin trabajo adicional necesario. Lo único
abierto es el hallazgo RMS de sesiones_46.md, que es un tema de calidad de modelo evaluado y
documentado, no una integración pendiente.
