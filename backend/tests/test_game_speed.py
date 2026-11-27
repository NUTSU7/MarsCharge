"""Shared simulation time scales every subsystem, independently of network ticks."""
import pytest

from app import config
from app.game import commands, geo
from app.game.room import GameRoom
from app.game.units import Unit
from app.game.view import build_view


def issue(room, pid, kind, **kwargs):
    commands.dispatch(room, room.players[pid], {"type": kind, **kwargs})


def make_room(speed=1):
    room = GameRoom(storm_seed=7)
    for pid, lon in (("a", 0), ("b", 40)):
        room.join(pid).connected = True
        issue(room, pid, "join_lobby", name=pid)
        issue(room, pid, "found_first_settlement", lat=0, lon=lon)
    issue(room, "a", "set_game_speed", speed=speed)
    issue(room, "a", "start_match")
    for site in room.settlements.values():
        site.runner.set_controller("naive")
    unit = Unit.create("traveller", "a", "drone", 0, 10)
    unit.order_move(0, 70)
    unit.auto_recharge_override = True
    room.units[unit.id] = unit
    # Exercise firing, hits and cooldowns alongside travel and energy.
    for pid, lon in (("a", 20), ("b", 20.1)):
        fighter = Unit.create(f"fighter-{pid}", pid, "infantry", 0, lon)
        room.units[fighter.id] = fighter
    return room


def test_only_host_can_change_speed_and_values_are_validated():
    room = make_room()
    for speed in (0, -1, 4.25, 0.3, True, "2", None, float("nan"), float("inf")):
        with pytest.raises(commands.CommandError):
            issue(room, "a", "set_game_speed", speed=speed)
        assert room.game_speed == 1
    with pytest.raises(commands.CommandError, match="only the host"):
        issue(room, "b", "set_game_speed", speed=2)
    room.players["a"].connected = False
    issue(room, "b", "set_game_speed", speed=2)
    assert room.game_speed == 2
    assert build_view(room, "a")["game_speed"] == build_view(room, "b")["game_speed"] == 2


@pytest.mark.parametrize("speed,wall_ticks", [(0.25, 800), (2, 100), (4, 50)])
def test_speed_matches_equivalent_normal_simulation(speed, wall_ticks):
    reference, scaled = make_room(), make_room(speed)
    for _ in range(200):
        reference.tick()
    for _ in range(wall_ticks):
        scaled.tick()
    assert scaled.ticks == wall_ticks
    assert scaled.t == reference.t == 20
    assert scaled.t_h == reference.t_h
    assert build_view(scaled, "a")["subsolar_lon"] == build_view(reference, "a")["subsolar_lon"]
    assert set(scaled.units) == set(reference.units)
    for uid, a in reference.units.items():
        b = scaled.units[uid]
        assert geo.haversine(a.lat, a.lon, b.lat, b.lon) == pytest.approx(0, abs=1e-5)
        assert b.battery_kwh == pytest.approx(a.battery_kwh, abs=1e-6)
        assert b.hp == a.hp
    for pid in reference.players:
        assert scaled.players[pid].credits == pytest.approx(reference.players[pid].credits)
        assert scaled.players[pid].lifetime_credits == pytest.approx(reference.players[pid].lifetime_credits)
    for sid, site in reference.settlements.items():
        other = scaled.settlements[sid]
        assert other.energy.soc_kwh == pytest.approx(site.energy.soc_kwh)
        assert other.runner.metrics.as_dict() == site.runner.metrics.as_dict()
    assert scaled.storms._next_spawn_h == reference.storms._next_spawn_h


def test_speed_changes_do_not_jump_time_and_restart_restores_default():
    room = make_room()
    for _ in range(10): room.tick()
    t = room.t
    issue(room, "a", "set_game_speed", speed=4)
    assert room.t == t
    room.tick()
    assert room.t == pytest.approx(t + 0.4)
    issue(room, "a", "set_game_speed", speed=0.25)
    room.tick()
    assert room.t == pytest.approx(t + 0.4)
    for _ in range(3): room.tick()
    assert room.t == pytest.approx(t + 0.5)
    issue(room, "a", "restart_match")
    assert room.t == 0 and room.game_speed == config.GAME_SPEED_DEFAULT


def test_sound_history_keeps_real_time_lifetime_at_fast_speed():
    room = make_room(4)
    room.emit_sound("upgrade_base", ["a"])
    for _ in range(15): room.tick()
    assert room.t == 6 and room.wall_t == 1.5
    assert "upgrade_base" in [e["sound"] for e in build_view(room, "a")["sound_events"]]
    for _ in range(6): room.tick()
    assert "upgrade_base" not in [e["sound"] for e in build_view(room, "a")["sound_events"]]
