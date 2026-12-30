"""Standalone spherical geospatial utilities for aviation navigation.

All distances default to nautical miles (NM) internally, with explicit helpers
for kilometres (km). Bearings are true bearings in degrees [0, 360).
"""

import math

EARTH_RADIUS_NM = 3440.065
NM_TO_KM = 1.852
KM_TO_NM = 1.0 / NM_TO_KM
EARTH_RADIUS_KM = EARTH_RADIUS_NM * NM_TO_KM


def validate_coordinates(lat: float, lon: float) -> None:
    """Raise ValueError if latitude or longitude are out of WGS84 bounds."""
    if not (-90.0 <= lat <= 90.0):
        raise ValueError(f"Invalid latitude {lat}: must be between -90 and 90 degrees.")
    if not (-180.0 <= lon <= 180.0):
        raise ValueError(f"Invalid longitude {lon}: must be between -180 and 180 degrees.")


def normalize_longitude(lon: float) -> float:
    """Wrap longitude into the canonical range [-180, 180]."""
    return ((lon + 180.0) % 360.0) - 180.0


def nm_to_km(distance_nm: float) -> float:
    """Convert nautical miles to kilometres (1 NM = 1.852 km exact)."""
    return distance_nm * NM_TO_KM


def km_to_nm(distance_km: float) -> float:
    """Convert kilometres to nautical miles."""
    return distance_km * KM_TO_NM


def haversine_distance_nm(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute spherical great-circle distance in NM using the Haversine formula."""
    validate_coordinates(lat1, lon1)
    validate_coordinates(lat2, lon2)

    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)

    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    )
    a = min(1.0, max(0.0, a))
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return EARTH_RADIUS_NM * c


def great_circle_distance_nm(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in NM via spherical law of cosines.

    Falls back to Haversine for very short distances to preserve precision.
    """
    validate_coordinates(lat1, lon1)
    validate_coordinates(lat2, lon2)

    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dlambda = math.radians(lon2 - lon1)
    cos_c = math.sin(phi1) * math.sin(phi2) + math.cos(phi1) * math.cos(phi2) * math.cos(dlambda)
    cos_c = min(1.0, max(-1.0, cos_c))
    if cos_c > 0.999999:
        return haversine_distance_nm(lat1, lon1, lat2, lon2)
    return EARTH_RADIUS_NM * math.acos(cos_c)


def initial_bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute initial true bearing (forward azimuth) in degrees [0, 360)."""
    validate_coordinates(lat1, lon1)
    validate_coordinates(lat2, lon2)

    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dlambda = math.radians(lon2 - lon1)

    y = math.sin(dlambda) * math.cos(phi2)
    x = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(dlambda)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def final_bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute final true bearing arriving at (lat2, lon2) in degrees [0, 360)."""
    rev = initial_bearing_deg(lat2, lon2, lat1, lon1)
    return (rev + 180.0) % 360.0


def destination_point(
    lat: float, lon: float, bearing_deg: float, distance_nm: float
) -> tuple[float, float]:
    """Compute destination (lat, lon) given start, true bearing (deg), and distance (NM)."""
    validate_coordinates(lat, lon)
    if distance_nm < 0:
        raise ValueError("distance_nm must be nonnegative.")

    phi1 = math.radians(lat)
    lam1 = math.radians(lon)
    theta = math.radians(bearing_deg)
    delta = distance_nm / EARTH_RADIUS_NM

    sin_phi2 = (
        math.sin(phi1) * math.cos(delta)
        + math.cos(phi1) * math.sin(delta) * math.cos(theta)
    )
    sin_phi2 = min(1.0, max(-1.0, sin_phi2))
    phi2 = math.asin(sin_phi2)

    y = math.sin(theta) * math.sin(delta) * math.cos(phi1)
    x = math.cos(delta) - math.sin(phi1) * math.sin(phi2)
    lam2 = lam1 + math.atan2(y, x)

    return (math.degrees(phi2), normalize_longitude(math.degrees(lam2)))


def interpolate_great_circle(
    lat1: float, lon1: float, lat2: float, lon2: float, num_points: int = 48
) -> list[list[float]]:
    """Generate GeoJSON [lon, lat] points along the great-circle arc.

    Returns an array of LineString coordinate arrays (split if crossing the antimeridian
    so MapLibre draws the shortest Pacific path instead of wrapping across the globe).
    """
    validate_coordinates(lat1, lon1)
    validate_coordinates(lat2, lon2)
    steps = max(2, num_points)

    phi1, lam1 = math.radians(lat1), math.radians(lon1)
    phi2, lam2 = math.radians(lat2), math.radians(lon2)

    d = great_circle_distance_nm(lat1, lon1, lat2, lon2) / EARTH_RADIUS_NM
    if d < 1e-9:
        return [[[lon1, lat1], [lon2, lat2]]]

    sin_d = math.sin(d)
    pts: list[list[float]] = []
    for i in range(steps + 1):
        f = i / steps
        a = math.sin((1.0 - f) * d) / sin_d
        b = math.sin(f * d) / sin_d
        x = a * math.cos(phi1) * math.cos(lam1) + b * math.cos(phi2) * math.cos(lam2)
        y = a * math.cos(phi1) * math.sin(lam1) + b * math.cos(phi2) * math.sin(lam2)
        z = a * math.sin(phi1) + b * math.sin(phi2)
        lat = math.degrees(math.atan2(z, math.sqrt(x * x + y * y)))
        lon = normalize_longitude(math.degrees(math.atan2(y, x)))
        pts.append([round(lon, 6), round(lat, 6)])

    # Split into MultiLineString segments if crossing the antimeridian (jump > 180 deg)
    segments: list[list[list[float]]] = [[pts[0]]]
    for pt in pts[1:]:
        prev = segments[-1][-1]
        if abs(pt[0] - prev[0]) > 180.0:
            segments.append([pt])
        else:
            segments[-1].append(pt)
    return segments
