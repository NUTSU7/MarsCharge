"""Part 2 rules, information boundaries, and two-client wire protocol."""
import json

import pytest
from fastapi.testclient import TestClient

from app import config
from app.game import combat, commands, geo
from app.game.room import GameRoom
from app.game.units import Unit
from app.game.view import build_view
from app.main import app


def issue(room, pid, kind, **kwargs):
    commands.dispatch(room, room.players[pid], {"type": kind, **kwargs})


@pytest.fixture
def match():
    room = GameRoom(storm_seed=None)
    for pid, lon in (("a", 0), ("b", 40)):
        room.join(pid).connected = True
        issue(room, pid, "join_lobby", name=f"Commander {pid}")
        issue(room, pid, "found_first_settlement", lat=0, lon=lon)
    issue(room, "a", "start_match")
    return room


def add_unit(room, pid, kind, lon):
    unit = Unit.create(room.new_id("u"), pid, kind, 0, lon)
    room.units[unit.id] = unit
    return unit


def test_lobby_authority_spacing_and_reconnect():
    room = GameRoom()
    for pid in ("a", "b"):
        room.join(pid).connected = True
        issue(room, pid, "join_lobby", name=pid)
    issue(room, "a", "found_first_settlement", lat=0, lon=0)
    with pytest.raises(commands.CommandError, match="apart"):
        issue(room, "b", "found_first_settlement", lat=0, lon=1)
    with pytest.raises(commands.CommandError, match="host"):
        issue(room, "b", "start_match")
    with pytest.raises(commands.CommandError, match="every joined"):
        issue(room, "a", "start_match")
    assert not room.settlements
    issue(room, "b", "found_first_settlement", lat=0, lon=40)
    issue(room, "a", "start_match")
    assert len(room.settlements) == 2
    assert room.join("late") is None
    assert room.join("a") is room.players["a"]
    with pytest.raises(commands.CommandError, match="already started"):
        issue(room, "a", "start_match")


def test_hidden_entities_never_enter_snapshot_and_orbits_have_no_locations(match):
    enemy = add_unit(match, "b", "drone", 40)
    view = build_view(match, "a")
    assert all(s["owner"] == "a" for s in view["settlements"])
    assert enemy.id not in json.dumps(view)
    assert not view["ghosts"]
    assert {"0", "2"} <= set(view["fog"]["cells"])
    assert any(o["owner"] == "b" for o in view["orbits"])
    assert all(set(o) == {"owner", "duel", "satellites"} for o in view["orbits"])


def test_settlement_memory_has_only_last_seen_position_and_clears_on_revisit(match):
    scout = add_unit(match, "a", "drone", 40)
    enemy = next(s for s in match.settlements.values() if s.owner == "b")
    assert enemy.id in {s["id"] for s in build_view(match, "a")["settlements"]}
    scout.lon = 0
    match.ticks += 20
    hidden = build_view(match, "a")
    ghost = hidden["ghosts"][0]
    assert set(ghost) == {"id", "owner", "lat", "lon", "last_seen_t"}
    assert ghost["last_seen_t"] == 0
    assert "1" in hidden["fog"]["cells"]
    match.destroy_settlement(enemy.id)
    assert build_view(match, "a")["ghosts"]  # destruction outside vision is not revealed
    scout.lon = 40
    assert not build_view(match, "a")["ghosts"]


def test_disconnected_player_still_explores(match):
    match.players["a"].connected = False
    scout = add_unit(match, "a", "drone", 40)
    match.tick()
    scout.lon = 0
    assert build_view(match, "a")["ghosts"]


def test_eliminated_player_sees_the_whole_battle_but_active_players_keep_fog(match):
    enemy = add_unit(match, "b", "drone", 40)
    own_site = next(s for s in match.settlements.values() if s.owner == "a")
    assert enemy.id not in {u["id"] for u in build_view(match, "a")["units"]}
    match.destroy_settlement(own_site.id)
    match._check_conquest()
    spectator = build_view(match, "a")
    assert spectator["you"]["eliminated"] is True
    assert set(spectator["fog"]["cells"]) == {"2"}
    assert enemy.id in {u["id"] for u in spectator["units"]}
    assert {s["id"] for s in spectator["settlements"]} == set(match.settlements)
    assert spectator["ghosts"] == []
    assert not build_view(match, "b")["you"]["eliminated"]
    assert "0" in build_view(match, "b")["fog"]["cells"]


def test_player_without_landing_in_lobby_does_not_get_spectator_vision():
    room = GameRoom()
    room.join("a")
    room.join("b")
    enemy = add_unit(room, "b", "drone", 40)
    view = build_view(room, "a")
    assert not view["you"]["eliminated"]
    assert enemy.id not in {u["id"] for u in view["units"]}


@pytest.mark.parametrize("attacker,target", list(config.COUNTERS.items()))
def test_counter_damage_shot_energy_and_cooldown(match, attacker, target):
    a = add_unit(match, "a", attacker, 20)
    b = add_unit(match, "b", target, 20.1)
    start = a.battery_kwh
    combat.resolve(match)
    assert b.hp == pytest.approx(b.max_hp - a.damage * 1.75)
    assert a.battery_kwh == pytest.approx(start - a.shot_kwh)
    hp = b.hp
    combat.resolve(match)
    assert b.hp == hp


def test_combat_chooses_nearest_and_removes_dead_charge_request(match):
    attacker = add_unit(match, "a", "tank", 20)
    near = add_unit(match, "b", "infantry", 20.1)
    far = add_unit(match, "b", "infantry", 20.2)
    site = next(s for s in match.settlements.values() if s.owner == "b")
    near.hp = 1
    near.docked_at = site.id
    site.energy.requests.append(site.new_request("r", 5, 5, near.id))
    combat.resolve(match)
    assert near.id not in match.units and not site.energy.requests
    assert far.hp == far.max_hp
    assert attacker.battery_kwh < attacker.battery_max_kwh


def test_turrets_fire_with_no_power_and_duel_cannot_be_attacked(match):
    site = next(s for s in match.settlements.values() if s.owner == "a")
    issue(match, "a", "build_turret", settlement_id=site.id)
    assert match.players["a"].credits == config.START_CREDITS - config.TURRET_COST
    site.energy.soc_kwh = site.energy.panels = site.energy.gen_max_kw = 0
    match.players["a"].credits = 0
    enemy = add_unit(match, "b", "pioneer", 1)
    combat.resolve(match)
    assert enemy.hp == enemy.max_hp - config.TURRET_DAMAGE
    issue(match, "a", "start_duel", seed=42)
    duel = match.settlements[match.duel.settlement_ids["naive"]]
    enemy.lat, enemy.lon = duel.lat, duel.lon
    enemy.damage, enemy.range_km, enemy.fire_rate = 1000, 10, 10
    combat.resolve(match)
    assert duel.hp == config.SETTLEMENT_HP


def test_auto_recharge_reachable_target_and_existing_queue(match):
    unit = add_unit(match, "a", "infantry", 5)
    unit.battery_kwh = 1.8
    site = next(s for s in match.settlements.values() if s.owner == "a")
    match._auto_recharge(unit)
    assert unit.recharge_target == site.id
    assert geo.haversine(unit.lat, unit.lon, *unit.target) * unit.kwh_per_km <= unit.battery_kwh
    unit.advance(10)
    match._dock(unit)
    assert unit.docked_at == site.id
    assert any(r.source_id == unit.id for r in site.energy.requests)


def test_unreachable_recharge_holds_and_manual_override_until_docking(match):
    unit = add_unit(match, "a", "infantry", 20)
    unit.battery_kwh = 0.1
    match._auto_recharge(unit)
    assert not unit.moving and unit.recharge_target is None
    issue(match, "a", "move_units", unit_ids=[unit.id], lat=0, lon=21)
    match._auto_recharge(unit)
    assert unit.moving and unit.auto_recharge_override
    unit.origin = unit.target = None
    unit.lon = 0
    match._dock(unit)
    assert not unit.auto_recharge_override


def test_pioneer_colony_loadout_consumption_and_spacing(match):
    pioneer = add_unit(match, "a", "pioneer", 5)
    issue(match, "a", "found_settlement", unit_id=pioneer.id)
    assert pioneer.id not in match.units
    colony = list(match.settlements.values())[-1]
    assert colony.energy.panels == 1 and colony.energy.capacity_kwh == 50
    assert colony.energy.gen_max_kw == 0 and colony.energy.satellites == 0
    assert colony.energy.charger_kw > 0
    other = add_unit(match, "a", "pioneer", 5)
    with pytest.raises(commands.CommandError, match="too close"):
        issue(match, "a", "found_settlement", unit_id=other.id)
    assert other.id in match.units


def test_conquest_and_destroyed_site_metrics(match):
    site = next(s for s in match.settlements.values() if s.owner == "b")
    site.runner.metrics.fuel_credits = 7
    site.hp = 1
    add_unit(match, "a", "tank", 40.1)
    combat.resolve(match)
    match._check_conquest()
    assert match.result["winner_id"] == "a" and match.result["reason"] == "conquest"
    assert match.result["players"][1]["metrics"]["fuel_credits"] == 7
    with pytest.raises(commands.CommandError, match="ended"):
        issue(match, "a", "spawn_unit", settlement_id=next(iter(match.settlements)), unit_type="drone")


def test_economic_victory_uses_lifetime_income_not_balance(match):
    site = next(s for s in match.settlements.values() if s.owner == "a")
    site.runner.set_controller("naive")
    match.players["a"].lifetime_credits = config.VICTORY_LIFETIME_CREDITS - 0.01
    match.players["a"].credits = 0
    for _ in range(10):
        match.tick()
    assert match.result["winner_id"] == "a" and match.result["reason"] == "economic"
    earned = match.players["a"].lifetime_credits
    for _ in range(10):
        match.tick()
    assert match.players["a"].lifetime_credits == earned


def receive_snapshot(ws, predicate):
    for _ in range(50):
        msg = ws.receive_json()
        assert msg["type"] != "error", msg
        if msg["type"] == "snapshot" and predicate(msg):
            return msg
    pytest.fail("expected snapshot never arrived")


@pytest.mark.parametrize("finished", [False, True])
def test_host_restarts_active_or_finished_match_and_can_start_again(match, finished):
    host = match.players["a"]
    host.credits = 123
    host.lifetime_credits = 345
    add_unit(match, "a", "tank", 20)
    issue(match, "a", "start_duel", seed=42)
    if finished:
        match._finish("b", "conquest")
    with pytest.raises(commands.CommandError, match="only the host"):
        issue(match, "b", "restart_match")
    assert match.participants and match.settlements
    match.submit("a", {"type": "restart_match"})
    match.submit("a", {"type": "spawn_unit", "settlement_id": "old-site", "unit_type": "tank"})
    match.tick()
    assert not match.errors and not match.queue
    assert not match.units and not match.settlements and match.duel is None
    assert not match.participants and match.result is None
    assert match.players["a"] is host and host.connected and host.named
    for p in match.players.values():
        assert p.credits == config.START_CREDITS and p.lifetime_credits == 0
        assert p.landing is None and not p.exploration.ghosts
        assert set(p.exploration.cells) == {ord("0")}
        assert p.lost_energy.fuel_credits == 0
    assert build_view(match, "a")["lobby"] == {"started": False, "host_id": "a", "round_id": 1}
    issue(match, "a", "found_first_settlement", lat=0, lon=0)
    issue(match, "b", "found_first_settlement", lat=0, lon=40)
    issue(match, "a", "start_match")
    assert len(match.settlements) == 2 and match.participants == ("a", "b")


def test_restart_permission_transfers_when_host_disconnects(match):
    match.players["a"].connected = False
    assert match.host_id == "b"
    issue(match, "b", "restart_match")
    assert not match.participants
    with pytest.raises(commands.CommandError, match="no match"):
        issue(match, "b", "restart_match")


def test_sounds_follow_successful_actions_and_rejects_stay_silent(match):
    site = next(s for s in match.settlements.values() if s.owner == "a")
    before = match.player_sound_cursors["a"]
    issue(match, "a", "spawn_unit", settlement_id=site.id, unit_type="infantry")
    issue(match, "a", "build_panel", settlement_id=site.id)
    site.energy.soc_kwh = site.energy.capacity_kwh
    issue(match, "a", "launch_satellite", settlement_id=site.id)
    sounds = build_view(match, "a")["sound_events"]
    assert [e["sound"] for e in sounds if e["id"] > before] == [
        "unit_purchase", "upgrade_base", "satellite_launch"]
    cursor = match.player_sound_cursors["a"]
    match.players["a"].credits = 0
    with pytest.raises(commands.CommandError):
        issue(match, "a", "build_panel", settlement_id=site.id)
    assert match.player_sound_cursors["a"] == cursor


def test_hidden_combat_sounds_and_counts_do_not_leak(match):
    # A third commander has no vision at the battle between a and b.
    match.players["c"] = type(match.players["a"])("c", "Hidden observer", "#ffd54f")
    a = add_unit(match, "a", "tank", 20)
    victim = add_unit(match, "b", "infantry", 20.1)
    victim.hp = 1
    combat.resolve(match)
    attacker_sounds = [e["sound"] for e in build_view(match, "a")["sound_events"]]
    assert "laser_tank" in attacker_sounds and "enemy_troop_destroyed" in attacker_sounds
    assert "tank_drone_destroyed" in [e["sound"] for e in build_view(match, "b")["sound_events"]]
    hidden = build_view(match, "c")
    assert hidden["sound_events"] == [] and hidden["sound_cursor"] == 0
    assert a.id not in json.dumps(hidden)


def test_result_sounds_are_once_per_player_and_restart_clears_history(match):
    match._finish("a", "economic")
    match._finish("a", "economic")
    assert sum(e["sound"] == "win_game" for e in match.sound_events) == 1
    assert sum(e["sound"] == "lose_game" for e in match.sound_events) == 1
    assert "win_game" not in [e["sound"] for e in build_view(match, "b")["sound_events"]]
    issue(match, "a", "restart_match")
    assert not match.sound_events
    assert build_view(match, "a")["sound_cursor"] == 0


def test_two_websockets_get_different_fog_and_reconnect_preserves_player():
    with TestClient(app) as client:
        with client.websocket_connect("/ws/a") as a, client.websocket_connect("/ws/b") as b:
            assert a.receive_json()["type"] == b.receive_json()["type"] == "welcome"
            for ws, name, lon in ((a, "Alpha", 0), (b, "Beta", 40)):
                ws.send_json({"type": "join_lobby", "name": name})
                ws.send_json({"type": "found_first_settlement", "lat": 0, "lon": lon})
            receive_snapshot(a, lambda s: len(s["players"]) == 2 and all(p["ready"] for p in s["players"]))
            a.send_json({"type": "start_match"})
            av = receive_snapshot(a, lambda s: s["lobby"]["started"])
            bv = receive_snapshot(b, lambda s: s["lobby"]["started"])
            assert av["fog"]["cells"] != bv["fog"]["cells"]
            assert {s["owner"] for s in av["settlements"]} == {"a"}
            assert {s["owner"] for s in bv["settlements"]} == {"b"}
            sid = av["settlements"][0]["id"]
        with client.websocket_connect("/ws/a") as reconnected:
            assert reconnected.receive_json()["type"] == "welcome"
            view = receive_snapshot(reconnected, lambda s: s["lobby"]["started"])
            assert view["you"]["name"] == "Alpha" and view["settlements"][0]["id"] == sid
