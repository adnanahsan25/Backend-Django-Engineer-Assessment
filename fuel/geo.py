from __future__ import annotations

from dataclasses import dataclass
from math import asin, cos, radians, sin, sqrt

EARTH_RADIUS_MILES = 3958.7613


@dataclass(frozen=True)
class Coordinate:
    latitude: float
    longitude: float

    def as_lon_lat(self) -> list[float]:
        return [self.longitude, self.latitude]

    def as_dict(self) -> dict[str, float]:
        return {"latitude": self.latitude, "longitude": self.longitude}


STATE_BOUNDS = {
    "AL": (30.1, 35.1, -88.5, -84.8),
    "AZ": (31.2, 37.1, -114.9, -109.0),
    "AR": (33.0, 36.6, -94.7, -89.6),
    "CA": (32.4, 42.1, -124.5, -114.1),
    "CO": (36.9, 41.1, -109.1, -102.0),
    "CT": (40.9, 42.1, -73.8, -71.7),
    "DE": (38.4, 39.9, -75.8, -75.0),
    "FL": (24.4, 31.1, -87.7, -80.0),
    "GA": (30.3, 35.1, -85.7, -80.8),
    "IA": (40.3, 43.6, -96.7, -90.1),
    "ID": (42.0, 49.1, -117.3, -111.0),
    "IL": (36.9, 42.6, -91.6, -87.0),
    "IN": (37.7, 41.8, -88.2, -84.7),
    "KS": (36.9, 40.1, -102.1, -94.6),
    "KY": (36.4, 39.2, -89.6, -81.9),
    "LA": (28.8, 33.1, -94.1, -88.8),
    "MA": (41.2, 42.9, -73.6, -69.9),
    "MD": (37.8, 39.8, -79.5, -75.0),
    "ME": (43.0, 47.5, -71.1, -66.9),
    "MI": (41.6, 48.4, -90.5, -82.1),
    "MN": (43.4, 49.4, -97.3, -89.5),
    "MO": (35.9, 40.7, -95.8, -89.0),
    "MS": (30.1, 35.1, -91.7, -88.0),
    "MT": (44.3, 49.1, -116.1, -104.0),
    "NC": (33.8, 36.7, -84.4, -75.4),
    "ND": (45.9, 49.1, -104.1, -96.5),
    "NE": (39.9, 43.1, -104.1, -95.2),
    "NH": (42.6, 45.4, -72.6, -70.6),
    "NJ": (38.8, 41.4, -75.6, -73.8),
    "NM": (31.2, 37.1, -109.1, -103.0),
    "NV": (35.0, 42.1, -120.1, -114.0),
    "NY": (40.4, 45.1, -79.8, -71.8),
    "OH": (38.3, 42.4, -84.9, -80.5),
    "OK": (33.6, 37.1, -103.1, -94.4),
    "OR": (41.9, 46.4, -124.7, -116.4),
    "PA": (39.6, 42.6, -80.6, -74.7),
    "RI": (41.1, 42.1, -71.9, -71.1),
    "SC": (32.0, 35.3, -83.4, -78.5),
    "SD": (42.4, 45.9, -104.1, -96.4),
    "TN": (34.9, 36.7, -90.4, -81.6),
    "TX": (25.8, 36.6, -106.7, -93.5),
    "UT": (36.9, 42.1, -114.1, -109.0),
    "VA": (36.5, 39.6, -83.8, -75.2),
    "VT": (42.7, 45.1, -73.5, -71.4),
    "WA": (45.5, 49.1, -124.9, -116.9),
    "WI": (42.4, 47.2, -92.9, -86.8),
    "WV": (37.1, 40.7, -82.7, -77.7),
    "WY": (40.9, 45.1, -111.1, -104.0),
}


def estimate_state(coordinate: Coordinate) -> str | None:
    for state, (min_lat, max_lat, min_lon, max_lon) in STATE_BOUNDS.items():
        if (
            min_lat <= coordinate.latitude <= max_lat
            and min_lon <= coordinate.longitude <= max_lon
        ):
            return state
    return None


def haversine_miles(a: Coordinate, b: Coordinate) -> float:
    lat1, lon1 = radians(a.latitude), radians(a.longitude)
    lat2, lon2 = radians(b.latitude), radians(b.longitude)
    dlat = lat2 - lat1
    dlon = lon2 - lon1

    h = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * asin(sqrt(h))
