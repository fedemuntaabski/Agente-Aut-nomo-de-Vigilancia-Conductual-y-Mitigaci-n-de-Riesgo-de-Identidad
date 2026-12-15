"""Clasificación de cobertura en tiempo real (completa / parcial / sin_score).

Réplica del criterio de Fase 2/6 (`classify_user` + cruce con
`sequence_uid_map`), pero evaluada con la información disponible en el
momento (no con el total histórico completo, que en producción no se conoce
de antemano):

- uidType == 'ipaddress'      -> sin_score (anonymous_ip)
- total_events > 500_000      -> sin_score (service_account); reclasifica
  dinámicamente al cruzar el umbral (simplificación conocida frente al
  offline, que usaba el total final de todo el dataset)
- ya completó >=1 chunk LSTM  -> completa (agregado IF + lstm_risk_user)
- si no                       -> parcial (agregado IF solamente), cubre
  tanto a los 'valid' que todavía no llegan a 50 eventos como a los
  'low_activity' (<20 eventos) — offline ambos terminan en 'parcial'.
"""
from __future__ import annotations

SERVICE_ACCOUNT_VOLUME_THRESHOLD = 500_000

COBERTURA_COMPLETA = "completa"
COBERTURA_PARCIAL = "parcial"
COBERTURA_SIN_SCORE = "sin_score"


def determine_coverage(uid_type: str, total_events: int, lstm_chunks_completed: int) -> str:
    if uid_type == "ipaddress":
        return COBERTURA_SIN_SCORE
    if total_events > SERVICE_ACCOUNT_VOLUME_THRESHOLD:
        return COBERTURA_SIN_SCORE
    if lstm_chunks_completed >= 1:
        return COBERTURA_COMPLETA
    return COBERTURA_PARCIAL
