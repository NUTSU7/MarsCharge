from math import pi

import pytest

from app import config
from app.game import clock, geo
from app.game.storms import Storm, StormSystem


def test_illumination_noon_midnight_and_terminator():
    lat, lon = clock.subsolar_point(0)
    assert clock.illumination(lat, lon, 0) == pytest.approx(1.0)
    assert clock.illumination(-lat, lon + 180, 0) == 0.0
    assert clock.illumination(0, lon + 90, 0) == pytest.approx(0.0, abs=1e-9)
    assert clock.illumination(0, lon + 60, 0) == pytest.approx(0.5)


def test_sun_turns_once_per_sol_westward():
    assert clock.subsolar_point(config.SOL_SECONDS)[1] == pytest.approx(clock.subsolar_point(0)[1])
    assert clock.subsolar_point(config.SOL_SECONDS / 4)[1] == pytest.approx(-90.0)


def test_great_circle_distance():
    quarter = pi / 2 * config.MARS_RADIUS_KM
    assert geo.haversine(0, 0, 0, 90) == pytest.approx(quarter)
    assert geo.haversine(0, 0, 90, 0) == pytest.approx(quarter)
    assert geo.haversine(10, 179, 10, -179) < 150


def test_slerp_and_destination_agree():
    a, b = (10.0, 20.0), (-30.0, 100.0)
    total = geo.haversine(*a, *b)
    mid = geo.slerp(*a, *b, 0.5)
    assert geo.haversine(*a, *mid) == pytest.approx(total / 2)
    dest = geo.destination(*a, geo.bearing(*a, *b), total)
    assert geo.haversine(*dest, *b) < 0.01


def _storm(**kw):
    base = dict(id=1, lat0=0, lon0=0, radius_km=600, bearing=90, speed_kmh=50, intensity=0.6,
                born_h=0, lifetime_h=40)
    return Storm(**(base | kw))


def test_storm_moves_attenuates_and_dies():
    s = _storm()
    system = StormSystem(storms=[s])
    assert system.attenuation(*s.position(10), 10) == pytest.approx(0.6)
    assert system.attenuation(0, 180, 10) == 0.0
    system.update(41)
    assert not system.storms


def test_random_spawning_is_seeded():
    a, b = StormSystem(seed=3), StormSystem(seed=3)
    a.update(100)
    b.update(100)
    assert a.storms == b.storms
