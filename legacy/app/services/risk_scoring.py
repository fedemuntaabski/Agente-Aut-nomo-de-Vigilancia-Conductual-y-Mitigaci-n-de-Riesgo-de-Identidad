import time

class RiskScoringService:
    def __init__(self, decay_rate: float = 0.05):
        self.decay_rate = decay_rate

    def calculate_base_score(self, event_type: str, severity: int) -> float:
        # Dummy logic for base scoring
        base_scores = {"login": 10.0, "process_start": 5.0, "file_access": 15.0}
        return base_scores.get(event_type, 1.0) * severity

    def apply_decay(self, initial_score: float, time_elapsed_hours: float) -> float:
        """
        Applies a time-based decay to the risk score.
        Score decays exponentially over time if no new anomalous activity occurs.
        """
        return initial_score * (1.0 - self.decay_rate) ** time_elapsed_hours
