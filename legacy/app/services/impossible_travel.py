import math

def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    # Earth radius in kilometers
    R = 6371.0

    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    a = math.sin(delta_phi / 2)**2 + \
        math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    return R * c

class ImpossibleTravelCalculator:
    def __init__(self, max_speed_kmh: float = 900.0):
        # 900 km/h is roughly commercial airliner speed
        self.max_speed_kmh = max_speed_kmh

    def check_travel(self, lat1: float, lon1: float, time1: float, lat2: float, lon2: float, time2: float) -> bool:
        """
        Returns True if the travel is impossible based on max_speed_kmh.
        Times are expected in seconds (UNIX epoch).
        """
        distance_km = haversine(lat1, lon1, lat2, lon2)
        time_diff_hours = abs(time2 - time1) / 3600.0
        
        if time_diff_hours == 0:
            return distance_km > 0

        speed_kmh = distance_km / time_diff_hours
        return speed_kmh > self.max_speed_kmh
