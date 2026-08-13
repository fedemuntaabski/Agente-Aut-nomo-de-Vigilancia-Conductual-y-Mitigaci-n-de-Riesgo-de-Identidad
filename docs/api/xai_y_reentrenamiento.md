# Explicabilidad (XAI) y configuración de periodicidad de reentrenamiento

Documento de la implementación que cierra dos huecos detectados en el relevamiento
(`docs/api/arquitectura_api.md`, `docs/frontend/arquitectura_frontend.md`) entre lo que la
fundamentación del proyecto afirma y lo que el código hacía:

1. **XAI ausente.** `score_isoforest()` calculaba el score pero descartaba todo salvo tres
   escalares. La API nunca decía *por qué* subía el riesgo.
2. **Reentrenamiento configurable ausente.** `artifacts.py` solo hace `joblib.load` de
   artefactos ya entrenados. No había periodicidad configurable en ningún lado.

---

## 1. Explicabilidad

### Hallazgo que condicionó el diseño: el dato ya existía

`artifacts.scaler_isoforest` es un `sklearn.preprocessing.StandardScaler` fiteado sobre las
8 features de entrenamiento. Verificado en runtime:

```
n_features_in_    = 8
feature_names_in_ = ['n_events' 'n_distinct_types' 'n_distinct_countries' 'n_file_events'
                     'n_login_events' 'avg_hour' 'off_hours_ratio' 'type_entropy']
mean_             = [138.66, 3.73, 1.009, 88.63, 30.55, 10.51, 0.2856, 1.265]
scale_            = [1136.4, 2.106, 0.0962, 910.6, 627.8, 3.559, 0.3361, 0.7733]
```

El orden coincide exactamente con `ISOFOREST_FEATURE_COLS` (`api/app/scoring/features.py:24-28`).
Y por definición:

```
StandardScaler.transform(x) == (x - mean_) / scale_
```

que **es** el z-score respecto de la distribución de entrenamiento. Es decir: el
`scaled_vector` que `score_isoforest()` ya calculaba en `isoforest_service.py:71` era el vector
de z-scores, y se descartaba. La explicabilidad sale gratis: **sin SHAP, sin artefacto nuevo,
sin costo de cómputo adicional, sin lecturas extra a Redis**.

`iso_train_reference.pkl` **no** sirve para esto: es un `np.ndarray` 1-D de valores de
`decision_function` del set de train, usado solo para el mapeo a percentil. No tiene
estadísticas por feature.

### Módulo nuevo: `api/app/scoring/explainability.py`

Separado de `isoforest_service.py` por responsabilidad única: ese módulo **puntúa**, este
**explica**. No importa `isoforest_service` (evita acoplamiento circular); depende solo de
`features.ISOFOREST_FEATURE_COLS` y de `artifacts`.

```python
TOP_N_FEATURES = 3
Z_SCORE_MINIMO = 1.0  # por debajo de 1 sigma no es una desviacion que valga reportar

@dataclass
class FeatureContribucion:
    feature: str
    z_score: float
    direccion: str  # 'por_encima' | 'por_debajo'

def explicar_features(feature_dict, artifacts) -> list[FeatureContribucion]
```

El algoritmo: arma el vector en el orden de `ISOFOREST_FEATURE_COLS`, aplica
`scaler_isoforest.transform` (la misma llamada que ya hace el scoring, mismo resultado),
filtra `abs(z) >= Z_SCORE_MINIMO`, ordena por `abs(z)` descendente, corta en `TOP_N_FEATURES`
y redondea a 2 decimales. Devuelve lista vacía si nada supera el umbral.

Es una **lectura pura**: no escribe estado, no muta `feature_dict`, no altera el scoring.

### Recorrido del dato

| Punto | Cambio |
|---|---|
| `hybrid_service.py` | Tras `score_isoforest(...)`, llama a `explicar_features()` con el `feature_dict` que ya estaba en scope y agrega la clave `explicacion` al `response`. `_sin_score_response()` no agrega la clave → queda `None`. |
| `schemas.py` | `FeatureContribucion` (modelo nuevo) y `EventoScoreOut.explicacion: list[FeatureContribucion] \| None = None`. Opcional para no romper consumidores existentes. |
| `routes.py` / `GET /usuarios/{uid}/score` | Reconstruye la explicación desde el estado que el endpoint **ya cargaba**, sin lecturas adicionales a Redis y sin persistir campos nuevos. |
| `isoforest_service.py` | Helper público nuevo `feature_dict_desde(state: IsoDayState)`, que reutiliza el `_to_accumulator` privado ya existente + `as_feature_dict()`. Es lo que permite al endpoint de lectura reconstruir las features sin reprocesar eventos. |

No hubo cambios en `UserScoringState`, ni en el cierre de día (`closed_day`), ni en la tabla de
Postgres.

### Frontend

- `types/schemas.ts`: `FeatureContribucionSchema` y el campo
  `explicacion: z.array(...).nullable().optional()` dentro de `EventoScoreOutSchema`.
- `types/index.ts`: `export type FeatureContribucion = z.infer<...>`.
- `components/UserScoreCard.tsx`: prop nueva `explicacion`, renderizada como bloque secundario
  debajo de `accionSugerida` con el tier muted ya establecido (`text-xs text-text-muted`).
  Formato: `Por qué: n_distinct_countries por encima de lo habitual (z=10.29); ...`.
  Si viene vacía o `null`, no se renderiza nada.
- `pages/UserDetailPage.tsx`: pasa `explicacion={data.explicacion}`.

Sin endpoints ni polling nuevos: viaja en la misma respuesta que `useUserScore` ya consumía.

---

## 2. Configuración de periodicidad de reentrenamiento

### Hallazgo: no existe pipeline reutilizable

Los modelos se entrenaron una sola vez, de forma interactiva, en notebooks:

- `scripts/Fase4_forest.ipynb` → IsolationForest (`joblib.dump` a
  `scripts/models/isolation_forest.joblib`)
- `scripts/Fase5_autoencoders.ipynb` → LSTM autoencoder

No hay `train.py`, ni flag `--train`, ni Makefile/DVC/MLflow/papermill, ni `nbconvert --execute`.
El único `.py` que escribe artefactos es `scripts/export_train_references.py`, y su propio
docstring dice *"Extrae, sin reentrenar nada, las distribuciones de referencia de train"*.
`ml_core/main.py` es un stub muerto con features dummy (`df[['feature1','feature2']]`) que
apunta a un CSV inexistente.

**Consecuencia de diseño:** se implementa **únicamente configuración persistida**. No hay
endpoint de reentrenamiento, ni scheduler, ni background task, ni dependencia de scheduling,
porque no existe pipeline que invocar. Prometer un botón que no ejecuta nada sería peor que no
tenerlo.

### Implementación

`config_store.py` — mismo patrón que `umbrales`, sin inventar mecanismo nuevo:

```python
REENTRENAMIENTO_REDIS_KEY = "scoring:config:reentrenamiento"
PERIODO_REENTRENAMIENTO_DEFAULT_DIAS = 30
PERIODO_REENTRENAMIENTO_MIN_DIAS = 1
PERIODO_REENTRENAMIENTO_MAX_DIAS = 365

get_periodo_reentrenamiento() -> int
set_periodo_reentrenamiento(dias: int) -> None      # valida, luego persiste
_validate_periodo_reentrenamiento(dias: int)        # ValueError -> HTTP 400
```

`get_*` lee Redis y cae al default del módulo si la clave no existe. El default vive en el
módulo y no en `config_score_hibrido.json` porque ese JSON no tiene la clave.

`schemas.py` — `ReentrenamientoConfig` con dos campos informativos además del valor:

```python
periodo_dias: int
reentrenamiento_automatico: bool = False
nota: str = "Preferencia de periodicidad. El reentrenamiento es manual: no hay pipeline de entrenamiento reutilizable en el repositorio."
```

`routes.py` — `GET` y `PUT /config/reentrenamiento`, tier `require_api_key` (el mismo que
`/config/umbrales`, que es el único con el que el dashboard puede guardar), con el mismo
`try/except ValueError → HTTPException(400)` que `put_config_umbrales`.

**La limitación queda documentada en tres lugares**, para que no se pierda:
docstring del módulo `config_store.py`, docstring de la ruta `PUT`, y el campo `nota` que la
API devuelve en cada respuesta (que el dashboard renderiza tal cual).

### Trampa corregida: uid fantasma en `GET /usuarios`

`list_uids()` (`redis_state.py`) escanea `scoring:*` y excluía la config comparando el sufijo
contra el nombre exacto `CONFIG_KEY_SUFFIX = "config:umbrales"`. Una segunda clave de config
bajo el mismo prefijo habría aparecido como un uid falso en `GET /usuarios` y en la lista del
dashboard.

Se cambió la exclusión a prefijo, de modo que cualquier config futura se excluya sola:

```python
CONFIG_KEY_PREFIX = "config:"
...
if suffix.startswith(CONFIG_KEY_PREFIX):
    continue
```

### Frontend

- `api/reentrenamiento.ts` y `hooks/useReentrenamiento.ts`, calcados de `api/umbrales.ts` y
  `useUmbrales.ts` (`useQuery` + `useMutation` + `setQueryData`).
- `components/RetrainingPeriodForm.tsx`: `<input type="number">` con `useState`, botón guardar y
  los mismos estados `idle/saving/success/error` de `ThresholdsForm`. Validación de rango en el
  cliente que replica la del backend, que sigue siendo la fuente de verdad.
- `pages/ThresholdsConfigPage.tsx`: sección nueva debajo de `<ThresholdsForm>`, con la `nota` de
  la API renderizada como línea muted debajo del formulario.

> Desviación del plan original, que proponía el input inline en la página: el formulario quedó
> en `components/` para calcar la separación página-wiring / componente-con-estado que ya usaba
> `ThresholdsForm`.

---

## Archivos tocados

| Archivo | Cambio |
|---|---|
| `api/app/scoring/explainability.py` | **nuevo** — z-scores por feature |
| `api/app/scoring/isoforest_service.py` | + `feature_dict_desde(IsoDayState)` |
| `api/app/scoring/hybrid_service.py` | + cálculo y clave `explicacion` en `response` |
| `api/app/scoring/schemas.py` | + `FeatureContribucion`, `explicacion`, `ReentrenamientoConfig` |
| `api/app/scoring/routes.py` | + `explicacion` en `get_score`, + 2 rutas de config |
| `api/app/scoring/config_store.py` | + getter/setter/validador de periodicidad |
| `api/app/scoring/redis_state.py` | exclusión de config por prefijo en `list_uids()` |
| `frontend/src/types/schemas.ts`, `types/index.ts` | + schema y tipo |
| `frontend/src/components/UserScoreCard.tsx` | + bloque "Por qué" |
| `frontend/src/pages/UserDetailPage.tsx` | + prop |
| `frontend/src/api/reentrenamiento.ts`, `hooks/useReentrenamiento.ts` | **nuevos** |
| `frontend/src/components/RetrainingPeriodForm.tsx` | **nuevo** |
| `frontend/src/pages/ThresholdsConfigPage.tsx` | + sección de periodicidad |

**No se tocaron:** `auth.py`, `lstm_service.py`, `coverage.py`, `features.py`, `history_store.py`,
`artifacts.py`, `main.py`, ni ningún artefacto o valor por defecto del scoring.

---

## Verificación

### 1. El score no cambió

`python scripts/ensayo_demo_pep.py` (sin flags), exit code 0. Reproduce los hitos documentados
en `README.md:126` y `DEMO.md:44`:

```
 28  exfiltracion   file_deleted        70.95  alto     terminar demo_exfil
 41  vpn            file_created        98.65  critico  terminar demo_exfil + denegar carpeta

  primer 'alto': evento #28
  primer 'critico': evento #41
  eventos totales: 46 (cobertura 'parcial')
  El guion cierra el ciclo PDP->PEP: se alcanzan 'alto' y 'critico'.
```

El total del guion por defecto es 46 eventos (`1 + 4*2 + 1 + 5*6 + 6`), determinado por
`construir_guion()` e independiente de este cambio.

### 2. Contrato de XAI en el evento #41 (cambio de país AR→RU)

```json
[
  {"feature": "n_distinct_countries", "z_score": 10.29, "direccion": "por_encima"},
  {"feature": "type_entropy",         "z_score": 1.76,  "direccion": "por_encima"},
  {"feature": "n_distinct_types",     "z_score": 1.55,  "direccion": "por_encima"}
]
```

El z de `n_distinct_countries` es el esperado analíticamente: con `mean_=1.009` y
`scale_=0.0962`, dos países distintos en el mismo día dan `z ≈ (2 - 1.009) / 0.0962 ≈ 10.3`.
Es exactamente el argumento de tesis del proyecto: *la combinación nunca antes vista*.

### 3. Endpoints de lectura

`GET /usuarios/{uid}/score` de un uid con eventos devuelve la misma explicación que el `POST`.
Un evento con `uidType == "ipaddress"` devuelve `"explicacion": null`.

### 4. Configuración nueva

```
GET  /config/reentrenamiento (sin clave en Redis) -> {'periodo_dias': 30, 'reentrenamiento_automatico': False, 'nota': '...'}
PUT  periodo_dias=0    -> 400  "periodo_dias debe estar entre 1 y 365 dias (recibido: 0)"
PUT  periodo_dias=-5   -> 400
PUT  periodo_dias=400  -> 400
PUT  periodo_dias=15   -> 200, y el GET siguiente devuelve 15
```

### 5. Sin uid fantasma

Tras persistir ambas claves de config, `GET /usuarios` devuelve `['1.2.3.4', 'ensayo-pep']`:
ni `config:umbrales` ni `config:reentrenamiento` aparecen listados.

### 6. Regresión de umbrales

`GET /config/umbrales` responde igual; `PUT` con la config válida → 200; `PUT` con un hueco
entre rangos → 400. Los cuerpos de ambas rutas quedaron byte a byte iguales: el único cambio en
esa zona de `routes.py` es que el import de `config_store` pasó a multilínea.

### 7. Frontend

`npm run build` en `frontend/` (`tsc -b && vite build`) compila sin errores de tipos.

---

## Fuera de alcance: confirmación explícita

`api/app/scoring/auth.py` **no fue modificado**. `require_api_key` y `require_admin_key` quedaron
intactos, y la protección de `PUT /config/umbrales` es la misma de antes.

El `git diff` de `auth.py` contra HEAD muestra cambios (`keys_configuradas`,
`admin_key_configurada`), pero son trabajo previo sin commitear: ya figuraban en el estado de git
al comenzar, junto con `main.py`, `history_store.py` y `frontend/src/App.tsx`, que tampoco se
tocaron.

Tampoco cambiaron valores por defecto, umbrales, ni el comportamiento del scoring.

## Pendiente menor

Resuelto (verificado 2026-08-12): `docs/api/arquitectura_api.md` ya usa `CONFIG_KEY_PREFIX`
en su sección de enumeración de Redis (`redis_state.py:187,202`) — la referencia obsoleta a
`CONFIG_KEY_SUFFIX` que este documento señalaba ya no existe ahí.

---

## Limitaciones actuales (no cubiertas por este documento en su versión original)

Añadido 2026-08-12 a partir de `docs/general/analisis_sistema_completo_post50.md` (sección 4,
"XAI incompleto — gravedad media") para que este documento quede como referencia completa del
estado actual del XAI, no solo del cambio que lo introdujo:

- **Sin explicación para LSTM.** `explicar_features()` (`explainability.py:35-52`) cubre
  únicamente las 8 features de `ISOFOREST_FEATURE_COLS`. No existe equivalente para las 8
  features de secuencia del LSTM ni para `lstm_risk_user`. Un score alto impulsado
  principalmente por la señal LSTM no tiene, hoy, ninguna feature temporal identificada como
  causa — la explicación que llega al analista SOC o al email de `notificar_admin` puede estar
  incompleta en ese caso, sin que la API lo señale.
- **Z-score siempre contra población de entrenamiento, nunca contra el propio historial del
  usuario.** No hay baseline personal en ningún punto del pipeline (`redis_state.py` solo
  guarda agregados corrientes, no una línea base individual acumulada). Un usuario con patrón
  legítimo pero atípico frente a la población (turno nocturno, otro huso horario) recibe la
  misma explicación "por encima de lo habitual" que un caso de riesgo real.
- **Sin endpoint dedicado de explicabilidad.** La explicación viaja únicamente como campo
  `explicacion` dentro de `POST /eventos` y `GET /usuarios/{uid}/score`; se descartó a propósito
  un endpoint narrativo separado (ver `docs/general/sesiones_14.md`) porque la narrativa Gemini
  vive dentro de `notifications.py`, no como servicio independiente.
- **Sin explicación retroactiva.** Solo se explica el score vigente en el momento de la
  consulta; no se persiste una justificación por evento en el historial (`historial_scores` en
  Postgres no tiene columna de explicación).
- **Constantes hardcodeadas, no runtime-editables.** `TOP_N_FEATURES = 3` y
  `Z_SCORE_MINIMO = 1.0` (`explainability.py:52-53`) están fijas en código, a diferencia de
  umbrales/acciones/periodicidad de reentrenamiento, que sí son configurables desde el
  dashboard sin tocar código.
- **Sin visualización gráfica.** El frontend (`UserScoreCard.tsx:46-50`) renderiza la
  explicación como texto plano ("Por qué: ..."); no hay gráfico de barras/tipo SHAP.

Ninguna de estas limitaciones es un bug: son recortes de alcance conscientes del hito 50% (ver
`CLAUDE.md`, "Configuración: fija vs. runtime" y "Roadmap"). Se documentan acá para que quien
retome el trabajo (incluido un LLM sin memoria de sesiones previas) sepa qué es explicable hoy
y qué no, sin tener que inferirlo leyendo el código de cero.
