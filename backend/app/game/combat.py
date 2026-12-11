"""Resolve simultaneous unit and turret fire, then remove destroyed entities."""
from collections import defaultdict
from typing import TYPE_CHECKING

from app import config
from app.game import geo
from app.game.visibility import Vision

if TYPE_CHECKING:
    from app.game.room import GameRoom
    from app.game.settlement import Settlement
    from app.game.units import Unit


def resolve(room: "GameRoom") -> None:
    sites = [s for s in room.settlements.values() if not s.duel]
    targets = [*room.units.values(), *sites]
    visions = Vision.for_players(room)
    damage: dict[str, float] = defaultdict(float)

    spectators = {pid for pid in room.participants
                  if not any(s.owner == pid for s in sites)}

    def sound_at(sound, entity, enemy_sound=None):
        listeners = {pid for pid, vision in visions.items()
                     if pid == entity.owner or pid in spectators or vision.sees(entity.lat, entity.lon)}
        if enemy_sound:
            room.emit_sound(sound, listeners & {entity.owner})
            room.emit_sound(enemy_sound, listeners - {entity.owner})
        else:
            room.emit_sound(sound, listeners)

    def nearest(attacker: "Unit | Settlement", radius: float, vision_km: float):
        best = None
        for target in targets:
            if target.owner == attacker.owner:
                continue
            distance = geo.haversine(attacker.lat, attacker.lon, target.lat, target.lon)
            if distance > radius:
                continue
            if distance > vision_km and not visions[attacker.owner].sees(target.lat, target.lon):
                continue
            if best is None or (distance, target.id) < best[0]:
                best = ((distance, target.id), target)
        return best[1] if best else None

    for unit in room.units.values():
        if (not unit.fire_rate or room.t_h < unit.next_shot_h or unit.battery_kwh < unit.shot_kwh
                or unit.recharge_target or (unit.low_battery and not unit.auto_recharge_override)):
            continue
        target = nearest(unit, unit.range_km, unit.vision_km)
        if target is None:
            continue
        multiplier = 1.0
        counter = config.COUNTERS.get(unit.type)
        if counter and counter == getattr(target, "type", None):
            multiplier = config.COUNTER_DAMAGE_MULTIPLIER
        damage[target.id] += unit.damage * multiplier
        unit.battery_kwh -= unit.shot_kwh
        unit.next_shot_h = room.t_h + 1 / unit.fire_rate
        sound_at(f"laser_{unit.type}", unit)

    for site in sites:
        ready = [i for i, at in enumerate(site.turret_ready_h) if at <= room.t_h]
        if not ready:
            continue
        target = nearest(site, config.TURRET_RANGE_KM, config.SETTLEMENT_VISION_KM)
        if target is None:
            continue
        damage[target.id] += len(ready) * config.TURRET_DAMAGE
        sound_at("turret_fire", site)
        for i in ready:
            site.turret_ready_h[i] = room.t_h + 1 / config.TURRET_FIRE_RATE

    for target in targets:
        target.hp -= damage.get(target.id, 0.0)
        if target.hp <= 0:
            if target.id in room.units:
                sound_at("tank_drone_destroyed", target, "enemy_troop_destroyed")
                room.remove_unit(target.id)
            else:
                sound_at("base_destroyed", target, "enemy_base_destroyed")
                room.destroy_settlement(target.id)
        elif damage.get(target.id, 0.0) > 0:
            sound_at("troop_hit" if target.id in room.units else "base_hit", target)
