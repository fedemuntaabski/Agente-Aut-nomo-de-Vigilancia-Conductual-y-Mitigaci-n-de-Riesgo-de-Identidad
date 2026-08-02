# Arquitectura actual — `models/`

Relevamiento del código y del contenido real de la carpeta tal como está hoy. Documento de
análisis, no documentación oficial del proyecto. Para quién genera cada artefacto, ver
[arquitectura_scripts.md](../scripts/arquitectura_scripts.md); para el dataset de origen, ver
[arquitectura_data.md](../data/arquitectura_data.md); para cómo se consumen en runtime, ver
[arquitectura_api.md](../api/arquitectura_api.md). Para el análisis de staleness entre estos
artefactos, ver [diagnostico_pipeline_datos.md](../data/diagnostico_pipeline_datos.md).

**Precondición crítica — nada de esto viene en un clon limpio.** `git ls-files models/` no
devuelve ningún archivo: la carpeta entera está gitignoreada
(`.gitignore:58-60` excluye `models/**/*.json`, `*.csv`, `*.png`; `.gitignore:46,50` excluye
`*.pkl`/`*.npy` en todo el repo). Confirmado con `git check-ignore -v
models/score_hibrido/config_score_hibrido.json` → coincide con la regla. Un clon limpio no
trae ni el JSON de configuración fija — se regenera corriendo
`scripts/export_train_references.py` (ver §3).

---

## 1. Propósito y responsabilidad, y la trampa de nombres

`models/` (raíz del repo) **no contiene los modelos entrenados**. Contiene únicamente
`models/score_hibrido/`: la configuración fija de negocio del score híbrido y dos referencias
de distribución de entrenamiento usadas para normalizar percentiles en runtime. Los binarios
realmente entrenados (`.joblib`, `.keras`) viven en **`scripts/models/`**, una carpeta
distinta. Esta es una fuente de confusión de nombres real, no un error de este documento —
confirmado contra las rutas que usa `api/app/scoring/artifacts.py:20-21,28-30`:

```python
SCRIPTS_DIR = REPO_ROOT / "scripts"
ISOFOREST_MODEL_DIR = SCRIPTS_DIR / "models"          # → scripts/models/  (binarios entrenados)
SCORE_HIBRIDO_MODEL_DIR = REPO_ROOT / "models" / "score_hibrido"  # → models/score_hibrido/ (config + referencias)
```

**Qué NO hace (límites explícitos frente a las otras carpetas):**

- **No entrena nada.** Todo lo que hay aquí es de solo lectura para la API
  (`artifacts.py` solo hace `joblib.load`/`load_model`/`pickle.load`/`json.load`).
- **No define umbrales operativos vigentes.** `config_score_hibrido.json.umbrales` es el
  *fallback* — en producción, `config_store.py` los sirve desde Redis y son editables desde
  el dashboard (`PUT /config/umbrales`). Ver §2.
- **No se reescribe automáticamente.** No hay reentrenamiento programado; todo archivo de
  esta carpeta se regenera a mano (ver §4).

---

## 2. `models/score_hibrido/` — configuración fija + referencias de percentil

Generado por `scripts/export_train_references.py`, a partir de
`data/processed/score_hibrido/*.parquet` (salida de `Fase6_score_hibrido.ipynb`) — **sin
reentrenar nada**, solo re-exporta distribuciones ya calculadas.

| Archivo | Contenido |
|---|---|
| `config_score_hibrido.json` | Constantes de negocio fijas — ver desglose completo abajo |
| `iso_train_reference.pkl` (392KB) | Distribución de `decision_function` del IsolationForest sobre el set de train — usada por `isoforest_service.py` para convertir un score crudo en percentil empírico (`to_risk_percentile`) |
| `lstm_user_mean_error_train_reference.pkl` (1.4KB) | Distribución del error medio de reconstrucción por usuario del LSTM sobre train — mismo uso, lado LSTM |

### 2.1 `config_score_hibrido.json` — cada clave

```json
{
  "w_iso": 0.5,
  "lstm_agregacion": "mean_error_percentil_usuario",
  "vida_media_dias": 3.0,
  "umbrales": {
    "bajo": [0.0, 40.0], "medio": [40.0, 70.0],
    "alto": [70.0, 90.0], "critico": [90.0, 100.0001]
  },
  "regla_piso": {
    "nivel_minimo": "alto",
    "condicion": "is_anomaly_iso (IsoForest, por dia) OR is_anomaly_lstm_user (LSTM, por usuario)"
  }
}
```

| Clave | Valor | Qué controla |
|---|---|---|
| `w_iso` | `0.5` | Peso del IsolationForest en `combine_weighted_average` (el LSTM pesa `1 - w_iso`); solo se aplica cuando `coverage.py` determina `"completa"`, si no se usa IsoForest solo |
| `lstm_agregacion` | `"mean_error_percentil_usuario"` | Documenta el método de agregación del lado LSTM: percentil del error medio de reconstrucción por usuario, no por evento individual |
| `vida_media_dias` | `3.0` | Half-life (días) del decaimiento exponencial que pliega `hybrid_anchor` histórico con el score de un día recién cerrado (`apply_temporal_decay`, ver `arquitectura_api.md` §3.1) |
| `umbrales` | 4 rangos | **Solo fallback.** En runtime, `config_store.py` sirve umbrales desde Redis, editables vía `PUT /config/umbrales` desde el dashboard — este JSON nunca se lee si Redis ya tiene un valor guardado |
| `regla_piso.nivel_minimo` | `"alto"` | Nivel mínimo forzado si IsoForest o LSTM marcan anomalía de forma independiente, sin importar el score numérico combinado |
| `regla_piso.condicion` | string descriptivo | Documenta la condición OR entre los dos flags de anomalía independiente |

Invariante (`CLAUDE.md`): `w_iso`, `vida_media_dias` y `regla_piso` son constantes de negocio
fijas — cualquier cambio requiere evidencia empírica documentada (notebook/test de
regresión), no se ajustan a mano. Solo `umbrales` (vía Redis) y el mapeo `nivel`→`accion_id`
son runtime-editables.

---

## 3. `scripts/models/` — los modelos entrenados de verdad

No es parte de `models/` (raíz), vive dentro de `scripts/`, pero se documenta acá porque es
la otra mitad de lo que `artifacts.py` necesita para arrancar la API:

| Archivo | Contenido | Generado por |
|---|---|---|
| `isolation_forest.joblib` (~1.8MB) | Modelo `sklearn.IsolationForest` entrenado (`n_estimators=200, contamination=0.02`) | `Fase4_forest.ipynb` |
| `lstm_autoencoder.keras` (~874KB) | Modelo Keras LSTM autoencoder entrenado (embedding de tipo + features numéricas, `seq_len=50`) | `Fase5_autoencoders.ipynb` |
| `lstm_threshold.pkl` (116 bytes) | Umbral de error de reconstrucción (percentil 95 del train) | `Fase5_autoencoders.ipynb` |
| `lstm_split_users.pkl` (~41KB) | Split usuario-level train/val/test (70/15/15) usado durante el entrenamiento | `Fase5_autoencoders.ipynb` |
| `isoforest_test_results.parquet` (~122KB) | Resultados sobre el held-out test — solo evaluación, no se carga en runtime | `Fase4_forest.ipynb` |

---

## 4. Regeneración — sin pipeline scripteado de entrenamiento

No existe un comando único para reconstruir `models/`. El proceso es manual, y su inventario
completo (qué notebook lee qué, en qué orden, y qué correr si solo hace falta corregir un
paso intermedio) es contenido de `scripts/`, no de esta carpeta — ver
[arquitectura_scripts.md](../scripts/arquitectura_scripts.md) §3 para el detalle canónico.
Resumen mínimo: `data/processed/` (`Fase2`) → `data/feature/` (`Fase3`) →
`scripts/models/*.{joblib,keras,pkl}` (`Fase4` luego `Fase5`, ambos corridos a mano en
Jupyter — `Fase5` necesitó `--ExecutePreprocessor.timeout=-1` la última vez que se corrió
headless, por exceder el timeout default de `nbconvert`) → `data/processed/score_hibrido/*`
(`Fase6`) → `models/score_hibrido/*` (`python scripts/export_train_references.py`, el único
paso de esta lista que es un script y no un notebook, y que no reentrena nada).

Si falta cualquier archivo de los pasos de `scripts/models/` o de `models/score_hibrido/`,
`api/app/scoring/artifacts.py` loguea explícitamente qué falta y aborta el arranque en el
`lifespan` de la API (no un `FileNotFoundError` crudo) — ver `arquitectura_api.md` §3.0 y §7.

---

## 5. Observaciones

1. La confusión de nombres entre `models/` (config + referencias) y `scripts/models/`
   (binarios entrenados) es real y preexistente al código — no se propone renombrar
   (invariante: cambios a la ubicación de artefactos requieren coordinar `artifacts.py`,
   los notebooks y `export_train_references.py` a la vez), pero se documenta explícitamente
   acá para que no se asuma que "models/" es donde vive el modelo.
2. `config_score_hibrido.json`, pese a ser una "constante de negocio fija", **no está
   commiteado en git** — es local-only como todo lo demás en `models/`. La palabra "fija" se
   refiere a que no es editable en runtime vía API, no a que esté versionado en el repo.
3. No hay ningún mecanismo de versionado de modelos (ni hash, ni fecha de entrenamiento
   embebida) — si se reentrena, el archivo anterior se sobrescribe sin rastro.
