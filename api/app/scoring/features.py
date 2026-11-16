"""Feature engineering de eventos crudos, reproduciendo exactamente
`scripts/Fase3_engineering.ipynb` (celdas 4-6 y 9-10) evento a evento en vez
de en batch. Solo se portan los campos que efectivamente alimentan a los
modelos (secuencia LSTM y agregado diario IsoForest) — `parse_params` de
Fase 3 genera columnas (file_path_depth, login_user_target, etc.) que
finalmente no forman parte de `sequence_features` ni `feature_cols`, así que
no se replican aquí.
"""
from __future__ import annotations

import math
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

FILE_EVENT_TYPES = {"file_accessed", "file_written", "file_created"}
LOGIN_EVENT_TYPES = {"login_attempt", "login_successful", "login_failed"}

# Orden exacto esperado por scaler_lstm / el modelo (Fase3 cell 7, Fase5 X_numeric)
LSTM_SEQUENCE_FEATURES = [
    "type_encoded", "hour_sin", "hour_cos", "dow_sin", "dow_cos",
    "time_delta_sec", "country_changed", "type_changed",
]

# Orden exacto esperado por scaler_isoforest / el modelo (Fase3 cell 11)
ISOFOREST_FEATURE_COLS = [
    "n_events", "n_distinct_types", "n_distinct_countries",
    "n_file_events", "n_login_events", "avg_hour", "off_hours_ratio", "type_entropy",
]

# Feature set v2. Espejo de las
# constantes de scripts/_score_common.py que usan los notebooks (no se importa
# de ahí porque arrastra pandas antes que TensorFlow); el test de paridad
# api/tests/test_paridad_features_v2.py verifica que coincidan.
FILE_EVENT_TYPES_V2 = frozenset({
    "file_accessed", "file_copied", "file_created", "file_deleted",
    "file_renamed", "file_updated", "file_written",
})
SHARE_EVENT_TYPES_V2 = frozenset({
    "shared_email", "shared_group", "shared_link", "shared_user",
    "public_share_accessed", "public_share_expiration_date_changed",
    "public_share_password_changed", "public_share_update_permission",
})
ISOFOREST_FEATURE_COLS_V2 = [
    "n_events", "n_distinct_types", "n_file_events", "n_share_events",
    "n_login_events", "avg_hour", "off_hours_ratio", "type_entropy",
]
LSTM_SEQUENCE_FEATURES_V2 = [
    "type_encoded", "hour_sin", "hour_cos", "dow_sin", "dow_cos",
    "time_delta_sec", "type_changed",
]
# v1c: v1 sin cambios + n_share_events como 9.ª columna (docs/mejora_modelos/m3_comparticion.md). Hora UTC, como v1.
# En v1c la cuenta excluye NETWORK_SHARE_TYPE (agent/collectors.py NETWORK_CONNECTION).
ISOFOREST_FEATURE_COLS_V1C = [*ISOFOREST_FEATURE_COLS, "n_share_events"]
NETWORK_SHARE_TYPE = "public_share_accessed"
FEATURE_SETS = {
    "v1": (ISOFOREST_FEATURE_COLS, LSTM_SEQUENCE_FEATURES),
    "v1c": (ISOFOREST_FEATURE_COLS_V1C, LSTM_SEQUENCE_FEATURES),
    "v2": (ISOFOREST_FEATURE_COLS_V2, LSTM_SEQUENCE_FEATURES_V2),
}


def feature_set_de(config: dict) -> str:
    """Feature set con el que se entrenaron los artefactos cargados
    (`feature_set` en config_score_hibrido.json; sin la clave = v1)."""
    return config.get("feature_set", "v1")


def columnas(feature_set: str) -> tuple[list[str], list[str]]:
    """(columnas IsoForest, columnas LSTM) del feature set, en el orden del scaler."""
    return FEATURE_SETS[feature_set]


def zona_horaria() -> str:
    """Zona horaria local del despliegue, para avg_hour/off_hours_ratio en v2.
    Config de despliegue de la API (.env de la raíz), no de negocio."""
    return os.environ.get("SCORING_ZONA_HORARIA") or "America/Argentina/Buenos_Aires"


def location_country(event: dict) -> str:
    """Replica Fase2_limpieza.ipynb: location.get('countryCode', 'unknown')."""
    location = event.get("location") or {}
    return location.get("countryCode", "unknown")


def parse_event_time(event: dict) -> datetime:
    return datetime.fromisoformat(event["time"].replace("Z", "+00:00")).astimezone(timezone.utc)


@dataclass
class LstmEventFeatures:
    type_encoded: int | None  # None si el tipo nunca se vio en train
    hour_sin: float
    hour_cos: float
    dow_sin: float
    dow_cos: float
    time_delta_sec: float
    country_changed: int
    type_changed: int

    def as_vector(self, feature_set: str = "v1") -> list[float]:
        if feature_set == "v2":  # sin country_changed
            return [
                float(self.type_encoded), self.hour_sin, self.hour_cos, self.dow_sin, self.dow_cos,
                self.time_delta_sec, float(self.type_changed),
            ]
        return [
            float(self.type_encoded), self.hour_sin, self.hour_cos, self.dow_sin, self.dow_cos,
            self.time_delta_sec, float(self.country_changed), float(self.type_changed),
        ]


def compute_lstm_event_features(
    event_time: datetime,
    event_type: str,
    country: str,
    last_time: datetime | None,
    last_country: str | None,
    last_type: str | None,
    type_encoding: dict[str, int],
    feature_set: str = "v1",
) -> LstmEventFeatures:
    """Reproduce Fase3 cells 4-6 para UN evento nuevo del uid, dados los
    valores (tiempo/país/tipo) del evento anterior — antes resuelto en batch
    con groupby+shift. Función pura: quien la llama es responsable de
    persistir (event_time, country, event_type) como el nuevo "last_*"."""
    hour = event_time.hour
    day_of_week = event_time.weekday()  # 0=lunes, igual que pandas .dt.dayofweek
    hour_sin = math.sin(2 * math.pi * hour / 24)
    hour_cos = math.cos(2 * math.pi * hour / 24)
    dow_sin = math.sin(2 * math.pi * day_of_week / 7)
    dow_cos = math.cos(2 * math.pi * day_of_week / 7)

    if last_time is None:
        time_delta_sec = 0.0
    else:
        time_delta_sec = (event_time - last_time).total_seconds()
    if feature_set == "v2":
        # Fase3 v2: log1p sobre el delta ya ordenado (>=0); un evento backdated
        # daría negativo, se recorta a 0 para no salir del dominio de log1p.
        time_delta_sec = math.log1p(max(time_delta_sec, 0.0))

    # Fase3 cell 5: country_changed solo cuenta si hubo un evento previo
    # (prev_country.notna()); type_changed NO tiene ese guard — en el primer
    # evento de cada uid, prev_type es NaN y `type != NaN` es True en pandas,
    # así que type_changed=1 en el primer evento. Se replica tal cual.
    country_changed = int(last_country is not None and country != last_country)
    type_changed = int(event_type != last_type)

    type_encoded = type_encoding.get(event_type)

    return LstmEventFeatures(
        type_encoded=type_encoded,
        hour_sin=hour_sin, hour_cos=hour_cos, dow_sin=dow_sin, dow_cos=dow_cos,
        time_delta_sec=time_delta_sec,
        country_changed=country_changed, type_changed=type_changed,
    )


@dataclass
class DailyAggregateAccumulator:
    """Contadores incrementales para el agregado (uid, día) de IsoForest —
    equivalente a Fase3 cells 9-10 pero evaluado progresivamente en vez de
    sobre el día ya cerrado."""
    date: str  # ISO 'YYYY-MM-DD', día calendario (UTC) que se está acumulando
    n_events: int = 0
    distinct_types: set[str] = field(default_factory=set)
    distinct_countries: set[str] = field(default_factory=set)
    n_file_events: int = 0
    n_login_events: int = 0
    sum_hours: float = 0.0
    n_off_hours: int = 0
    type_counts: dict[str, int] = field(default_factory=dict)
    n_share_events: int = 0  # solo v2

    def add_event(self, event: dict, feature_set: str = "v1", tz: str | None = None) -> None:
        """v2: n_file_events con los 7 file_*, n_share_events, y la hora de
        avg_hour/off_hours_ratio en la zona `tz` (default: zona_horaria()).
        El día del acumulado sigue siendo el día calendario UTC."""
        event_time = parse_event_time(event)
        event_type = event["type"]
        hour = event_time.hour
        file_types = FILE_EVENT_TYPES
        if feature_set == "v2":
            hour = event_time.astimezone(ZoneInfo(tz or zona_horaria())).hour
            file_types = FILE_EVENT_TYPES_V2
        if event_type in SHARE_EVENT_TYPES_V2:  # lo usan v2 y v1c; en v1 no entra al vector
            self.n_share_events += 1

        self.n_events += 1
        self.distinct_types.add(event_type)
        self.distinct_countries.add(location_country(event))
        if event_type in file_types:
            self.n_file_events += 1
        if event_type in LOGIN_EVENT_TYPES:
            self.n_login_events += 1
        self.sum_hours += hour
        if hour < 7 or hour > 20:
            self.n_off_hours += 1
        self.type_counts[event_type] = self.type_counts.get(event_type, 0) + 1

    def type_entropy(self, feature_set: str = "v1") -> float:
        """Entropía de Shannon en base 2, igual a scipy.stats.entropy(counts, base=2)."""
        if feature_set == "v2":
            # Misma función y mismo orden que Fase3 (value_counts: conteo desc., empates
            # por primera aparición = orden de inserción del dict): paridad bit a bit.
            # v1 conserva el loop manual (difiere de Fase3 en ~1e-15, sin cambios).
            from scipy.stats import entropy
            return float(entropy(sorted(self.type_counts.values(), reverse=True), base=2)) if self.type_counts else 0.0
        total = sum(self.type_counts.values())
        if total == 0:
            return 0.0
        entropy = 0.0
        for count in self.type_counts.values():
            p = count / total
            entropy -= p * math.log2(p)
        return entropy

    def as_feature_dict(self, feature_set: str = "v1") -> dict[str, float]:
        avg_hour = self.sum_hours / self.n_events if self.n_events else 0.0
        off_hours_ratio = self.n_off_hours / self.n_events if self.n_events else 0.0
        if feature_set == "v2":
            return {
                "n_events": float(self.n_events),
                "n_distinct_types": float(len(self.distinct_types)),
                "n_file_events": float(self.n_file_events),
                "n_share_events": float(self.n_share_events),
                "n_login_events": float(self.n_login_events),
                "avg_hour": avg_hour,
                "off_hours_ratio": off_hours_ratio,
                "type_entropy": self.type_entropy("v2"),
            }
        d = {
            "n_events": float(self.n_events),
            "n_distinct_types": float(len(self.distinct_types)),
            "n_distinct_countries": float(len(self.distinct_countries)),
            "n_file_events": float(self.n_file_events),
            "n_login_events": float(self.n_login_events),
            "avg_hour": avg_hour,
            "off_hours_ratio": off_hours_ratio,
            "type_entropy": self.type_entropy(),
        }
        if feature_set == "v1c":
            # sin public_share_accessed: el agente manda ahí cada conexión de red (m3_comparticion.md, enmienda 1)
            d["n_share_events"] = float(self.n_share_events - self.type_counts.get(NETWORK_SHARE_TYPE, 0))
        return d
