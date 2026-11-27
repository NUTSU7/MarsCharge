"""Build the viewer-specific snapshot from the authoritative room."""
from collections import Counter

from app import config
from app.energy.forecast import solar_now
from app.game import clock
from app.game.room import GameRoom
from app.game.settlement import Settlement
from app.game.visibility import HEIGHT, WIDTH, Vision


def static_config() -> dict:
    """Sent once on connect so the client never hard-codes balance numbers."""
    return {
        "mars_radius_km": config.MARS_RADIUS_KM,
        "sol_seconds": config.SOL_SECONDS,
        "hour_seconds": config.HOUR_SECONDS,
        "game_speed": {"min": config.GAME_SPEED_MIN, "max": config.GAME_SPEED_MAX,
                       "step": config.GAME_SPEED_STEP, "default": config.GAME_SPEED_DEFAULT},
        "costs": {"charger": config.CHARGER_UPGRADE_COST, "turret": config.TURRET_COST},
        "upgrades": {"panel_kw": config.PANEL_PEAK_KW, "battery_kwh": config.BATTERY_UPGRADE_KWH,
                     "charger_kw": config.CHARGER_UPGRADE_KW},
        "limits": {"panels": config.MAX_PANELS, "satellites": config.MAX_SATELLITES,
                   "charger_upgrades": config.MAX_CHARGER_UPGRADES, "turrets": config.MAX_TURRETS,
                   "players": config.MAX_PLAYERS, "player_name": config.PLAYER_NAME_MAX_LENGTH},
        "min_landing_spacing_km": config.MIN_LANDING_SPACING_KM,
        "victory_lifetime_credits": config.VICTORY_LIFETIME_CREDITS,
        "unit_types": config.UNIT_TYPES,
        "duel_sols": config.DUEL_SOLS,
        "duel_speed": config.DUEL_SPEED,
    }


def _settlement(s: Settlement, own: bool) -> dict:
    e, r, f = s.energy, s.runner, s.runner.flows
    t_h = r.t_h
    data = {
        "id": s.id, "owner": s.owner, "lat": s.lat, "lon": s.lon, "duel": s.duel,
        "hp": round(s.hp, 2), "max_hp": config.SETTLEMENT_HP, "turrets": len(s.turret_ready_h),
        "controller": s.controller, "panels": e.panels, "satellites": e.satellites,
        "next_panel_cost": s.next_panel_cost, "launch_energy_kwh": s.launch_energy_kwh,
        "fuel_available": e.fuel_available,
        "battery": {"soc_kwh": round(e.soc_kwh, 2), "capacity_kwh": e.capacity_kwh,
                    "upgrades": s.battery_upgrades, "next_cost": s.next_battery_cost},
        "charger": {"kw": e.charger_kw, "upgrades": s.charger_upgrades},
        "storm_attenuation": round(r.weather.attenuation(s.lat, s.lon, t_h), 3),
        "flows": {
            "solar_kw": round(solar_now(s.lat, s.lon, t_h, e.solar_peak_kw, r.weather), 2),
            "solar_used_kw": round(f.solar_used_kw, 2), "gen_kw": round(f.gen_kw, 2),
            "charge_kw": round(f.charge_kw, 2), "discharge_kw": round(f.discharge_kw, 2),
            "load_kw": round(f.load_kw, 2), "ev_kw": round(f.ev_kw, 2),
            "sat_kw": round(f.sat_kw, 2), "unmet_kw": round(f.unmet_kw, 2),
            "curtailed_kw": round(f.curtailed_kw, 2),
            "fuel_per_h": round(f.gen_kw * config.FUEL_COST_PER_KWH, 2),
            "income_per_h": round(f.income / config.SIM_STEP_H, 2),
        },
        "pending_requests": len(e.requests),
    }
    if own:
        data["metrics"] = r.metrics.as_dict()
        data["history"] = list(r.history)
        data["solve_ms"] = round(r.plan.solve_ms, 2)
    return data


def build_view(room: GameRoom, player_id: str) -> dict:
    me = room.players[player_id]
    eliminated = player_id in room.participants and not any(
        s.owner == player_id and not s.duel for s in room.settlements.values())
    vision = Vision.for_players(room)[player_id]
    visible_sites = me.exploration.observe(room, player_id, vision)
    if eliminated:
        visible_sites = set(room.settlements)
    slat, slon = clock.subsolar_point(room.t)
    t_h = room.t_h
    storms = [(s, t_h, False) for s in room.storms.storms]
    duel = None
    if room.duel:
        d = room.duel
        runner = room.settlements[d.settlement_ids["naive"]].runner
        # Scripted duel storms live on the duel's faster clock and only touch the duel sites.
        storms += [(s, runner.t_h, True) for s in d.scenario.storms]
        duel = {
            "owner": d.owner, "seed": d.scenario.seed, "sols": d.scenario.sols,
            "speed": config.DUEL_SPEED,
            "elapsed_h": round(runner.steps * config.SIM_STEP_H, 2),
            "finished": runner.steps >= d.scenario.total_steps,
            "settlements": d.settlement_ids,
        }
    storm_views = []
    for s, at_h, in_duel in storms:
        if not s.alive(at_h):
            continue
        lat, lon = s.position(at_h)
        storm_views.append({"id": s.id, "lat": round(lat, 3), "lon": round(lon, 3),
                            "radius_km": round(s.radius_km, 1), "bearing": round(s.bearing, 1),
                            "speed_kmh": round(s.speed_kmh, 1),
                            "intensity": round(s.strength(at_h), 3), "duel": in_duel})
    units = [{
        "id": u.id, "owner": u.owner, "type": u.type,
        "lat": round(u.lat, 4), "lon": round(u.lon, 4),
        "hp": u.hp, "max_hp": u.max_hp,
        "battery_kwh": round(u.battery_kwh, 2), "battery_max_kwh": u.battery_max_kwh,
        "vision_km": u.vision_km, "damage": u.damage, "range_km": u.range_km,
        "fire_rate": u.fire_rate, "moving": u.moving,
        "docked_at": u.docked_at if u.owner == player_id else None,
        "target": list(u.target) if u.owner == player_id and u.target else None,
        "returning": u.owner == player_id and u.recharge_target is not None,
    } for u in room.units.values() if eliminated or u.owner == player_id or vision.sees(u.lat, u.lon)]
    # Global orbit tracks carry only owner totals. Their geometry is independent of ground sites.
    orbits: Counter[tuple[str, str | None]] = Counter()
    for site in room.settlements.values():
        orbits[site.owner, site.duel] += site.energy.satellites
    return {
        "type": "snapshot",
        "t": round(room.t, 2),
        "game_speed": room.game_speed,
        "subsolar_lat": slat,
        "subsolar_lon": round(slon, 3),
        "you": {"id": me.id, "name": me.name, "color": me.color, "credits": round(me.credits, 2),
                "lifetime_credits": round(me.lifetime_credits, 2), "named": me.named,
                "landing": me.landing, "eliminated": eliminated},
        "players": [{"id": p.id, "name": p.name, "color": p.color, "connected": p.connected,
                     "ready": p.landing is not None} for p in room.players.values() if p.named],
        "lobby": {"host_id": room.host_id, "started": bool(room.participants), "round_id": room.round_id},
        "settlements": [_settlement(s, s.owner == player_id) for s in room.settlements.values()
                        if s.id in visible_sites],
        "ghosts": [] if eliminated else [g for sid, g in me.exploration.ghosts.items() if sid not in visible_sites],
        "fog": {"width": WIDTH, "height": HEIGHT,
                "cells": "2" * (WIDTH * HEIGHT) if eliminated else vision.mark_cells(me.exploration.cells)},
        "orbits": [{"owner": owner, "duel": kind, "satellites": count}
                   for (owner, kind), count in orbits.items() if count],
        "units": units,
        "storms": storm_views,
        "duel": duel,
        "result": room.result,
        "sound_cursor": room.player_sound_cursors.get(player_id, 0),
        "sound_events": [{"id": e["cursors"][player_id], "sound": e["sound"], "t": e["t"]}
                         for e in room.sound_events if player_id in e["audience"]
                         and room.wall_t - e["wall_t"] <= 2.0],
    }
