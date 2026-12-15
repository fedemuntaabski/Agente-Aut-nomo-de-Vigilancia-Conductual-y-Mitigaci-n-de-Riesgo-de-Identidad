"""Explicabilidad del score de IsolationForest: qué features del día se
desviaron de la distribución de entrenamiento.

No hace falta artefacto nuevo ni SHAP. `artifacts.scaler_isoforest` es el
StandardScaler fiteado sobre las 8 features de train, y
`StandardScaler.transform(x) == (x - mean_) / scale_` es exactamente el
z-score respecto de esa distribución. Es decir: el vector escalado que
`score_isoforest` ya calcula ES la explicación; acá solo se lo interpreta.

Lectura pura: no muta estado ni altera el scoring.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from app.scoring.artifacts import Artifacts
from app.scoring.features import columnas, feature_set_de

TOP_N_FEATURES = 3
Z_SCORE_MINIMO = 1.0  # por debajo de 1 sigma no es una desviacion que valga reportar

DIRECCION_ENCIMA = "por_encima"
DIRECCION_DEBAJO = "por_debajo"


@dataclass
class FeatureContribucion:
    feature: str
    z_score: float
    direccion: str


def columnas_usadas(modelo) -> frozenset[int] | None:
    """Indices de columna que algun arbol del IsolationForest usa para cortar (None = todas: dobles de prueba sin
    arboles). Una variable constante en train (n_distinct_countries en el modelo sin pais) nunca corta: no influye en
    el score y no se explica. Se calcula una vez por objeto de modelo (un hot-swap trae un objeto nuevo)."""
    if not hasattr(modelo, "estimators_"):
        return None
    usadas = getattr(modelo, "_pfi_columnas_usadas", None)
    if usadas is None:
        usadas = frozenset(int(cols[f]) for est, cols in zip(modelo.estimators_, modelo.estimators_features_)
                           for f in est.tree_.feature if f >= 0)
        modelo._pfi_columnas_usadas = usadas
    return usadas


def explicar_features(feature_dict: dict[str, float], artifacts: Artifacts) -> list[FeatureContribucion]:
    """Devuelve las hasta `TOP_N_FEATURES` features cuyo z-score respecto de
    la distribución de entrenamiento supera `Z_SCORE_MINIMO`, ordenadas por
    magnitud de desvío. Lista vacía si ninguna se desvía lo suficiente.
    Solo cuentan las variables que el modelo usa (`columnas_usadas`)."""
    iso_cols, _ = columnas(feature_set_de(artifacts.config))
    raw_vector = np.array([[feature_dict[col] for col in iso_cols]])
    z_scores = artifacts.scaler_isoforest.transform(raw_vector)[0]
    usadas = columnas_usadas(artifacts.isolation_forest)

    contribuciones = [
        FeatureContribucion(
            feature=col,
            z_score=round(float(z), 2),
            direccion=DIRECCION_ENCIMA if z > 0 else DIRECCION_DEBAJO,
        )
        for i, (col, z) in enumerate(zip(iso_cols, z_scores))
        if abs(float(z)) >= Z_SCORE_MINIMO and (usadas is None or i in usadas)
    ]
    contribuciones.sort(key=lambda c: abs(c.z_score), reverse=True)
    return contribuciones[:TOP_N_FEATURES]
