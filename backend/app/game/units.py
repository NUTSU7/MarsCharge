"""Mobile units: great-circle movement that drains the battery."""
from dataclasses import dataclass

from app import config
from app.game import geo


@dataclass
class Unit:
    id: str
    owner: str
    type: str
    lat: float
    lon: float
    hp: float
    max_hp: float
    battery_kwh: float
    battery_max_kwh: float
    speed_kmh: float                  # km per game-hour
    kwh_per_km: float
    charge_kw: float
    vision_km: float
    damage: float | None = None
    range_km: float | None = None
    fire_rate: float | None = None
    shot_kwh: float = 0.0
    next_shot_h: float = 0.0
    # Movement order: great circle from origin to target.
    origin: tuple[float, float] | None = None
    target: tuple[float, float] | None = None
    travelled_km: float = 0.0
    docked_at: str | None = None
    auto_recharge_override: bool = False
    recharge_target: str | None = None

    @classmethod
    def create(cls, unit_id: str, owner: str, unit_type: str, lat: float, lon: float) -> "Unit":
        spec = config.UNIT_TYPES[unit_type]
        return cls(
            id=unit_id, owner=owner, type=unit_type, lat=lat, lon=lon,
            hp=spec["hp"], max_hp=spec["hp"],
            battery_kwh=spec["battery"], battery_max_kwh=spec["battery"],
            speed_kmh=spec["speed"], kwh_per_km=spec["battery"] / spec["range_km_full"],
            charge_kw=spec["charge_kw"], vision_km=spec["vision_km"],
            damage=spec.get("damage"), range_km=spec.get("range_km"),
            fire_rate=spec.get("fire_rate"), shot_kwh=spec.get("shot_kwh", 0.0),
        )

    @property
    def moving(self) -> bool:
        return self.target is not None

    @property
    def depleted(self) -> bool:
        return self.battery_kwh <= 1e-6

    @property
    def low_battery(self) -> bool:
        return self.battery_kwh <= self.battery_max_kwh * config.AUTO_RECHARGE_FRACTION

    def order_move(self, lat: float, lon: float) -> None:
        if self.depleted:
            return
        self.origin, self.target = (self.lat, self.lon), (lat, lon)
        self.travelled_km = 0.0
        self.docked_at = None

    def advance(self, dt_h: float) -> None:
        if not self.moving:
            return
        total = geo.haversine(*self.origin, *self.target)
        step = min(self.speed_kmh * dt_h, total - self.travelled_km,
                   self.battery_kwh / self.kwh_per_km)
        self.travelled_km += step
        self.battery_kwh = max(0.0, self.battery_kwh - step * self.kwh_per_km)
        arrived = total - self.travelled_km <= 1e-6
        if arrived:
            self.lat, self.lon = self.target
        elif total > 0:
            self.lat, self.lon = geo.slerp(*self.origin, *self.target, self.travelled_km / total)
        if arrived or self.depleted:
            self.origin = self.target = None
