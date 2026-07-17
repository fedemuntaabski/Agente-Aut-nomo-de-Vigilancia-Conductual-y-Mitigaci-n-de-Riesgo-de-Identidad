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
from dataclasses import dataclass, field
from datetime import datetime, timezone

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

    def as_vector(self) -> list[float]:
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

    def add_event(self, event: dict) -> None:
        event_time = parse_event_time(event)
        event_type = event["type"]
        hour = event_time.hour

        self.n_events += 1
        self.distinct_types.add(event_type)
        self.distinct_countries.add(location_country(event))
        if event_type in FILE_EVENT_TYPES:
            self.n_file_events += 1
        if event_type in LOGIN_EVENT_TYPES:
            self.n_login_events += 1
        self.sum_hours += hour
        if hour < 7 or hour > 20:
            self.n_off_hours += 1
        self.type_counts[event_type] = self.type_counts.get(event_type, 0) + 1

    def type_entropy(self) -> float:
        """Entropía de Shannon en base 2, igual a scipy.stats.entropy(counts, base=2)."""
        total = sum(self.type_counts.values())
        if total == 0:
            return 0.0
        entropy = 0.0
        for count in self.type_counts.values():
            p = count / total
            entropy -= p * math.log2(p)
        return entropy

    def as_feature_dict(self) -> dict[str, float]:
        avg_hour = self.sum_hours / self.n_events if self.n_events else 0.0
        off_hours_ratio = self.n_off_hours / self.n_events if self.n_events else 0.0
        return {
            "n_events": float(self.n_events),
            "n_distinct_types": float(len(self.distinct_types)),
            "n_distinct_countries": float(len(self.distinct_countries)),
            "n_file_events": float(self.n_file_events),
            "n_login_events": float(self.n_login_events),
            "avg_hour": avg_hour,
            "off_hours_ratio": off_hours_ratio,
            "type_entropy": self.type_entropy(),
        }
