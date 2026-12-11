"""Game time and the sun. t is game time in real seconds since the room started."""
from math import cos, radians, sin

from app import config
from app.game.geo import wrap_lon


def hours(t: float) -> float:
    return t / config.HOUR_SECONDS


def subsolar_point(t: float) -> tuple[float, float]:
    """The sun moves westward, one turn per sol."""
    lon = config.SUBSOLAR_LON_START - 360.0 * t / config.SOL_SECONDS
    return config.SUBSOLAR_LAT, wrap_lon(lon)


def illumination(lat: float, lon: float, t: float) -> float:
    """max(0, cos zenith)."""
    slat, slon = subsolar_point(t)
    p, s = radians(lat), radians(slat)
    c = sin(p) * sin(s) + cos(p) * cos(s) * cos(radians(lon - slon))
    return max(0.0, c)


def local_solar_hour(lon: float, t: float) -> float:
    return (12.0 + wrap_lon(lon - subsolar_point(t)[1]) / 15.0) % 24.0
