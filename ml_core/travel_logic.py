import math
from datetime import datetime
from typing import Tuple

def haversine_distance(coord1: Tuple[float, float], coord2: Tuple[float, float]) -> float:
    """
    Calculate the great circle distance in kilometers between two points 
    on the earth (specified in decimal degrees).
    """
    lat1, lon1 = coord1
    lat2, lon2 = coord2
    
    # Convert decimal degrees to radians 
    lon1, lat1, lon2, lat2 = map(math.radians, [lon1, lat1, lon2, lat2])

    # Haversine formula 
    dlon = lon2 - lon1 
    dlat = lat2 - lat1 
    a = math.sin(dlat/2)**2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon/2)**2
    c = 2 * math.asin(math.sqrt(a)) 
    r = 6371 # Radius of earth in kilometers
    return c * r

def check_impossible_travel(
    prev_loc: Tuple[float, float], 
    prev_time: datetime, 
    curr_loc: Tuple[float, float], 
    curr_time: datetime,
    max_speed_kmh: float = 900.0 # Commercial airliner speed approx
) -> bool:
    """
    Detects "Impossible Travel" anomaly.
    Returns True if the required speed to travel between the two locations
    in the given time exceeds max_speed_kmh.
    """
    # Time difference in hours
    time_diff_hours = (curr_time - prev_time).total_seconds() / 3600.0
    
    # If events are practically simultaneous but geographically distinct, it's impossible
    if time_diff_hours <= 0.001:
        distance = haversine_distance(prev_loc, curr_loc)
        return distance > 10.0 # Allow tiny GPS fuzziness
        
    distance = haversine_distance(prev_loc, curr_loc)
    required_speed = distance / time_diff_hours
    
    return required_speed > max_speed_kmh
