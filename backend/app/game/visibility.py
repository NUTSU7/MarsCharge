"""Exact spherical sight for entities, sampled grid for terrain exploration."""
from dataclasses import dataclass, field
from math import acos, ceil, cos, degrees, floor, radians, sin
from typing import TYPE_CHECKING

from app import config
from app.game import geo

if TYPE_CHECKING:
    from app.game.room import GameRoom

CELL = config.FOG_CELL_DEGREES
WIDTH, HEIGHT = 360 // CELL, 180 // CELL
ROW_LAT = [radians(-90 + (row + 0.5) * CELL) for row in range(HEIGHT)]


@dataclass
class Vision:
    sources: list[tuple[float, float, float]] = field(default_factory=list)

    @classmethod
    def for_players(cls, room: "GameRoom") -> dict[str, "Vision"]:
        visions = {pid: cls() for pid in room.players}
        for unit in room.units.values():
            visions[unit.owner].sources.append((unit.lat, unit.lon, unit.vision_km))
        for site in room.settlements.values():
            if not site.duel:
                visions[site.owner].sources.append((site.lat, site.lon, config.SETTLEMENT_VISION_KM))
        return visions

    def sees(self, lat: float, lon: float) -> bool:
        return any(geo.haversine(lat, lon, a, b) <= radius for a, b, radius in self.sources)

    def mark_cells(self, explored: bytearray) -> str:
        grid = bytearray(explored)
        for lat, lon, radius in self.sources:
            angle = radius / config.MARS_RADIUS_KM
            reach = degrees(angle)
            low = max(0, ceil((lat - reach + 90) / CELL - 0.5))
            high = min(HEIGHT - 1, floor((lat + reach + 90) / CELL - 0.5))
            sin_lat, cos_lat, edge = sin(radians(lat)), cos(radians(lat)), cos(angle)
            for row in range(low, high + 1):
                p = ROW_LAT[row]
                # Solve the spherical distance equation for the visible longitude interval.
                scale = cos_lat * cos(p)
                delta = edge - sin_lat * sin(p)
                if scale < 1e-12:
                    if delta > 1e-12:
                        continue
                    span = 180.0
                elif delta > scale:
                    continue
                else:
                    span = degrees(acos(max(-1.0, delta / scale)))
                start = ceil((lon - span + 180) / CELL - 0.5)
                end = floor((lon + span + 180) / CELL - 0.5)
                for col in range(start, end + 1):
                    index = row * WIDTH + col % WIDTH
                    grid[index] = ord("2")
                    explored[index] = ord("1")
        return grid.decode("ascii")


@dataclass
class Exploration:
    cells: bytearray = field(default_factory=lambda: bytearray(b"0" * (WIDTH * HEIGHT)))
    ghosts: dict[str, dict] = field(default_factory=dict)

    def observe(self, room: "GameRoom", viewer: str, vision: Vision) -> set[str]:
        visible = set()
        for sid, ghost in list(self.ghosts.items()):
            # A remembered site disappears once the viewer revisits and sees it is gone.
            if sid not in room.settlements and vision.sees(ghost["lat"], ghost["lon"]):
                del self.ghosts[sid]
        for s in room.settlements.values():
            if s.duel or s.owner == viewer or vision.sees(s.lat, s.lon):
                visible.add(s.id)
                if not s.duel and s.owner != viewer:
                    self.ghosts[s.id] = {
                        "id": s.id, "owner": s.owner, "lat": s.lat, "lon": s.lon,
                        "last_seen_t": round(room.t, 2),
                    }
        return visible
