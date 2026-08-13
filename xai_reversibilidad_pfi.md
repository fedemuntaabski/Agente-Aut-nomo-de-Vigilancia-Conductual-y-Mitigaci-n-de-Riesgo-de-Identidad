# Relevamiento XAI + Reversibilidad (RNF-06) — solo lectura

Fecha relevamiento: 2026-08-13. Metodología: lectura de código, sin modificaciones ni ejecución con efectos.

## 1. `explicar_features` — mecanismo real

**Ubicación y firma**: `api/app/scoring/explainability.py:35-52`

```python
def explicar_features(feature_dict: dict[str, float], artifacts: Artifacts) -> list[FeatureContribucion]
```

- `FeatureContribucion` (dataclass): `explainability.py:28-32` → `{feature: str, z_score: float, direccion: str}`.

**¿Cantidad fija o variable?** Variable, tope 3, puede ser vacía.
- `TOP_N_FEATURES = 3` — `explainability.py:21`
- `Z_SCORE_MINIMO = 1.0` — `explainability.py:22` (features con `|z| < 1` no se reportan)
- Filtro aplicado — `explainability.py:49`
- Orden por `abs(z_score)` descendente — `explainability.py:51`
- Truncado a top 3 — `explainability.py:52`

**¿Criterio real = z-score u otra cosa?** Es z-score literal, no path length ni distancia a hiperplano.
- `z_scores = artifacts.scaler_isoforest.transform(raw_vector)[0]` — `explainability.py:40`, usa el `StandardScaler` de entrenamiento del IsoForest.
- El score real del IsoForest (`decision_function`) se calcula en función aparte y desacoplada: `score_isoforest`, `api/app/scoring/isoforest_service.py:76-89` (línea 80: `artifacts.isolation_forest.decision_function(scaled_vector)[0]`). `explicar_features` nunca toca `decision_function`, `predict` ni path length — solo reinterpreta el mismo vector escalado como z-score.

**¿Se llama para todos los eventos o solo por encima de umbral?** Para **todo evento**, sin gate por nivel de riesgo.
- Call site 1: `hybrid_service.py:156`, dentro de `process_event` — corre en cada `POST /eventos` que llega a scoring. Resultado adjuntado a la respuesta en `hybrid_service.py:204`.
- Call site 2: `routes.py:94`, dentro de `GET /usuarios/{uid}/score` — gateado solo por cobertura (`state.last_cobertura != COBERTURA_SIN_SCORE`) y existencia de día, no por nivel.
- Lo que sí está gateado por nivel es el **envío del mail**, no el cálculo de la explicación: `hybrid_service.py:219-226` chequea `get_notif_niveles()` (default `{"bajo": False, "medio": True, "alto": False, "critico": False}` — `config_store.py:153`, runtime-editable vía `PUT /config/notificaciones`).

## 2. Explicabilidad lado LSTM

**No existe.** Confirmado — el pipeline LSTM colapsa todo a un escalar por secuencia, sin desglose por feature.

- `_score_chunk`, `lstm_service.py:51-60` → devuelve `float(error[0])`, un número por chunk de 50 eventos.
- `reconstruction_error`, `scripts/_audit_common.py:60-64`:
  ```python
  return np.mean(np.square(Y - Y_pred), axis=(1, 2))
  ```
  `axis=(1, 2)` promedia simultáneamente sobre tiempo y features → nunca se calcula error por feature, ni internamente.
- Dataclasses solo escalares: `LstmChunkResult` (`lstm_service.py:23-27`), `LstmUserRisk` (`lstm_service.py:63-67`).
- `compute_lstm_user_risk` (`lstm_service.py:69-79`) agrega a un único percentil por usuario — también escalar.
- Consistente con doc interno: `docs/general/analisis_sistema_completo_post50.md:257` señala "XAI incompleto" porque solo cubre las 8 features del IsoForest.

**Conclusión**: confirmado al 100% — el XAI basado en features solo cubre IsolationForest. LSTM no tiene ningún mecanismo de explicabilidad propio (ni z-score, ni error por feature, ni atención).

## 3. Texto Gemini en `notificar_admin` — ¿mismas features o independiente?

**Usa las mismas features de `explicar_features`**, no genera de forma independiente a partir de solo nivel/score.

Cadena de datos:
1. `hybrid_service.py:224` — `explicacion=response.get("explicacion")` (el output real de `explicar_features`) se pasa a `notificar_admin_si_corresponde`.
2. `notifications.py:277` — `notificar_admin_si_corresponde(uid, nivel, score, explicacion: list[dict] | None = None, timestamp=None)` recibe el parámetro.
3. `notifications.py:312` — forward a `_generar_narrativa_gemini(uid, nivel, score, eventos, explicacion)`.
4. `notifications.py:212` — forward a `_armar_prompt_gemini(uid, nivel, score, eventos, explicacion)`.
5. Dentro de `_armar_prompt_gemini` (`notifications.py:160-192`): la explicación se formatea con `_formatear_explicacion` (`notifications.py:131-140`, humaniza nombres vía `FEATURE_DESCRIPCIONES` en `:71-80` y dirección vía `DIRECCION_LEGIBLE` en `:82`) y se embebe en el prompt en `notifications.py:178`:
   ```python
   f"Features que se desviaron de lo habitual para este usuario:\n{explicacion_txt}\n\n"
   ```
   El prompt completo (`notifications.py:171-192`) incluye `uid`, `nivel`, score y eventos recientes **además** de las features puntuales.
6. Fallback mecánico (si Gemini falla o no está disponible) también incluye la explicación por feature: `notifications.py:324-338`, específicamente línea 334, bajo el encabezado "Comportamiento fuera de lo habitual para este usuario". El detalle por feature llega al admin en ambos caminos.

## 4. Estado actual RNF-06 — bug exit code en `agent/main.py --revert`

**Sigue sin corregir.** Verificado línea por línea contra el código actual — coincide exactamente con lo ya documentado, sin fix en curso.

Trace del bug:
- `_run_icacls`, `agent/enforcement.py:93-95` — `subprocess.run(..., check=True, ...)`: falla de icacls levanta `CalledProcessError`.
- `Enforcer.revert()`, `agent/enforcement.py:165-185` — invoca `/remove:d` en línea 175; el `except` en `:176-179` solo loguea (`logger.error`) y hace `return []`, sin distinguir "nada que revertir" de "icacls falló" (ambos casos devuelven lista vacía).
- `main()`, `agent/main.py:238-253`:
  - `:245` — `actions = enforcer.revert()`, resultado **nunca inspeccionado**.
  - `:253` — `return 0` incondicional, independientemente de si `actions` está vacío por fallo o por éxito trivial.
  - `:263` — `sys.exit(main())` propaga ese 0 como exit code del proceso.

Resultado: `agent/main.py --revert` sale con código 0 en los tres casos — revert exitoso, nada que revertir, o `icacls /remove:d` falló — el exit code no es señal confiable de éxito, solo el log (`enforcement.py:177-178`) lo es.

**Documentación previa (coincide exactamente con código actual, sin cambios desde entonces):**
- `docs/agente/hallazgos_agente_2.md:151-178` — primer registro del swallow, incluye workaround manual de verificación (chequear ACE `deny` viva o existencia de `acl_backup.txt`).
- `docs/agente/review_funcionamiento_agente.md:120-143,415,429-433` — mismas líneas citadas, mismo veredicto: *"el código de salida no es una señal confiable de éxito, sólo el log lo es"*.
- `docs/general/checklist_cumplimiento_50.md:36,44` — RNF-06 marcado **"Parcial"** (bajado desde "Implementado" en `sesiones_1.md:147`), citando este bug sin corregir, más un segundo gap distinto: `terminar_procesos` (kill de proceso) no tiene revert — irreversible por naturaleza del OS, no por bug de código.
- Texto RNF-06: `docs/general/requerimientos_funcionales_50porciento.md:101` — *"Las acciones de mitigación aplicadas sobre un endpoint deben poder revertirse mediante un procedimiento definido, sin dejar el equipo restringido de forma permanente."*
