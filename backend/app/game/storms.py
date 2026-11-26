"""Dust storms: seeded Poisson spawning, straight great-circle motion, solar attenuation only."""
from dataclasses import dataclass

import numpy as np

from app import config
from app.game import geo


@dataclass
class Storm:
    id: int
    lat0: float
    lon0: float
    radius_km: float
    bearing: float
    speed_kmh: float
    intensity: float
    born_h: float
    lifetime_h: float

    def alive(self, t_h: float) -> bool:
        return self.born_h <= t_h < self.born_h + self.lifetime_h

    def position(self, t_h: float) -> tuple[float, float]:
        return geo.destination(self.lat0, self.lon0, self.bearing, self.speed_kmh * (t_h - self.born_h))

    def strength(self, t_h: float) -> float:
        """Intensity including fade-in and decay."""
        if not self.alive(t_h):
            return 0.0
        age, left = t_h - self.born_h, self.born_h + self.lifetime_h - t_h
        return self.intensity * min(1.0, age / config.STORM_RAMP_H, left / config.STORM_RAMP_H)

    def attenuation(self, lat: float, lon: float, t_h: float) -> float:
        strength = self.strength(t_h)
        if strength <= 0:
            return 0.0
        d = geo.haversine(lat, lon, *self.position(t_h))
        core = config.STORM_CORE_FRACTION * self.radius_km
        if d >= self.radius_km:
            return 0.0
        if d <= core:
            return strength
        return strength * (self.radius_km - d) / (self.radius_km - core)


class StormSystem:
    def __init__(self, seed: int | None = None, storms: list[Storm] | None = None):
        """seed=None disables random spawning (scripted weather)."""
        self.storms: list[Storm] = list(storms or [])
        self.rng = np.random.default_rng(seed) if seed is not None else None
        self._next_id = 1 + max((s.id for s in self.storms), default=0)
        self._next_spawn_h = self._interval() if self.rng is not None else None

    def _interval(self) -> float:
        return float(self.rng.exponential(config.STORM_MEAN_INTERVAL_H))

    def spawn_random(self, t_h: float) -> Storm:
        u = self.rng.uniform
        storm = Storm(
            id=self._next_id,
            lat0=float(u(-config.STORM_MAX_LAT, config.STORM_MAX_LAT)),
            lon0=float(u(-180, 180)),
            radius_km=float(u(*config.STORM_RADIUS_KM)),
            bearing=float(u(0, 360)),
            speed_kmh=float(u(*config.STORM_SPEED_KMH)),
            intensity=float(u(*config.STORM_INTENSITY)),
            born_h=t_h,
            lifetime_h=float(u(*config.STORM_LIFETIME_H)),
        )
        self._next_id += 1
        self.storms.append(storm)
        return storm

    def update(self, t_h: float) -> None:
        if self._next_spawn_h is not None:
            while self._next_spawn_h <= t_h:
                self.spawn_random(self._next_spawn_h)
                self._next_spawn_h += self._interval()
        self.storms = [s for s in self.storms if t_h < s.born_h + s.lifetime_h]

    def attenuation(self, lat: float, lon: float, t_h: float) -> float:
        """Overlapping storms multiply their transmission."""
        clear = 1.0
        for s in self.storms:
            clear *= 1.0 - s.attenuation(lat, lon, t_h)
        return 1.0 - clear

    def forecast(self, lat: float, lon: float, times_h: list[float], noise: float = 0.0,
                 rng: np.random.Generator | None = None) -> list[float]:
        """Attenuation at future times, extrapolating the motion of storms that exist now.

        Storms not yet born are included only if they are already in the list (scripted weather
        is filtered by the caller); noise grows with lead time.
        """
        now = times_h[0] if times_h else 0.0
        known = [s for s in self.storms if s.born_h <= now + 1.0]
        out = []
        for i, t in enumerate(times_h):
            clear = 1.0
            for s in known:
                clear *= 1.0 - s.attenuation(lat, lon, t)
            a = 1.0 - clear
            if noise > 0 and rng is not None and a > 0:
                a += float(rng.normal(0.0, noise)) * (i + 1) / len(times_h)
            out.append(min(1.0, max(0.0, a)))
        return out
