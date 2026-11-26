"""build_view is the only path from game state to a client. Part 1 shows everything."""
from app import config
from app.energy.forecast import solar_now
from app.game import clock
from app.game.room import GameRoom
from app.game.settlement import Settlement


def static_config() -> dict:
    """Sent once on connect so the client never hard-codes balance numbers."""
    return {
        "mars_radius_km": config.MARS_RADIUS_KM,
        "sol_seconds": config.SOL_SECONDS,
        "hour_seconds": config.HOUR_SECONDS,
        "costs": {"charger": config.CHARGER_UPGRADE_COST},
        "upgrades": {"panel_kw": config.PANEL_PEAK_KW, "battery_kwh": config.BATTERY_UPGRADE_KWH,
                     "charger_kw": config.CHARGER_UPGRADE_KW},
        "limits": {"panels": config.MAX_PANELS, "satellites": config.MAX_SATELLITES,
                   "charger_upgrades": config.MAX_CHARGER_UPGRADES},
        "unit_types": config.UNIT_TYPES,
        "duel_sols": config.DUEL_SOLS,
        "duel_speed": config.DUEL_SPEED,
    }


def _settlement(s: Settlement, own: bool) -> dict:
    e, r, f = s.energy, s.runner, s.runner.flows
    t_h = r.t_h
    data = {
        "id": s.id, "owner": s.owner, "lat": s.lat, "lon": s.lon, "duel": s.duel,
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
        "fire_rate": u.fire_rate, "moving": u.moving, "docked_at": u.docked_at,
        "target": list(u.target) if u.target else None,
    } for u in room.units.values()]
    me = room.players[player_id]
    return {
        "type": "snapshot",
        "t": round(room.t, 2),
        "subsolar_lat": slat,
        "subsolar_lon": round(slon, 3),
        "you": {"id": me.id, "name": me.name, "color": me.color, "credits": round(me.credits, 2)},
        "players": [{"id": p.id, "name": p.name, "color": p.color} for p in room.players.values()],
        "settlements": [_settlement(s, s.owner == player_id) for s in room.settlements.values()],
        "units": units,
        "storms": storm_views,
        "duel": duel,
    }
