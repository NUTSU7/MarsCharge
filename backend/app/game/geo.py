"""Spherical geometry on Mars. Angles are degrees, distances km."""
from math import asin, atan2, cos, degrees, radians, sin, sqrt

from app import config

R = config.MARS_RADIUS_KM


def wrap_lon(lon: float) -> float:
    return (lon + 180.0) % 360.0 - 180.0


def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = radians(lat1), radians(lat2)
    a = sin((p2 - p1) / 2) ** 2 + cos(p1) * cos(p2) * sin(radians(lon2 - lon1) / 2) ** 2
    return 2 * R * asin(min(1.0, sqrt(a)))


def bearing(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Initial great-circle bearing from point 1 to point 2 (0 = north, 90 = east)."""
    p1, p2, dl = radians(lat1), radians(lat2), radians(lon2 - lon1)
    y = sin(dl) * cos(p2)
    x = cos(p1) * sin(p2) - sin(p1) * cos(p2) * cos(dl)
    return degrees(atan2(y, x)) % 360.0


def destination(lat: float, lon: float, bearing_deg: float, dist_km: float) -> tuple[float, float]:
    p1, th, d = radians(lat), radians(bearing_deg), dist_km / R
    p2 = asin(max(-1.0, min(1.0, sin(p1) * cos(d) + cos(p1) * sin(d) * cos(th))))
    dl = atan2(sin(th) * sin(d) * cos(p1), cos(d) - sin(p1) * sin(p2))
    return degrees(p2), wrap_lon(lon + degrees(dl))


def _vec(lat: float, lon: float) -> tuple[float, float, float]:
    p, l = radians(lat), radians(lon)
    return cos(p) * cos(l), cos(p) * sin(l), sin(p)


def slerp(lat1: float, lon1: float, lat2: float, lon2: float, f: float) -> tuple[float, float]:
    """Point a fraction f of the way along the great circle from 1 to 2."""
    d = haversine(lat1, lon1, lat2, lon2) / R
    if d < 1e-9:
        return lat2, lon2
    if abs(sin(d)) < 1e-6:  # antipodal: pick the northbound great circle
        return destination(lat1, lon1, 0.0, f * d * R)
    a, b = sin((1 - f) * d) / sin(d), sin(f * d) / sin(d)
    x, y, z = (a * u + b * v for u, v in zip(_vec(lat1, lon1), _vec(lat2, lon2)))
    return degrees(atan2(z, sqrt(x * x + y * y))), degrees(atan2(y, x))
