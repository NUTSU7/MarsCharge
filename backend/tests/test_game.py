import pytest
from fastapi.testclient import TestClient

from app import config
from app.energy.scenario import run_headless
from app.game import geo
from app.game.room import GameRoom
from app.game.view import build_view
from app.main import app

TICKS_PER_HOUR = int(config.HOUR_SECONDS * config.TICK_HZ)


def run(room, hours):
    for _ in range(int(hours * TICKS_PER_HOUR)):
        room.tick()


def command(room, kind, **kw):
    room.submit("p", {"type": kind, **kw})
    room.tick()


@pytest.fixture
def room():
    r = GameRoom(storm_seed=None)
    r.join("p")
    r.players["p"].connected = True
    command(r, "join_lobby", name="Player")
    command(r, "found_first_settlement", lat=0, lon=0)
    command(r, "start_match")
    return r


def only_settlement(room):
    return next(iter(room.settlements.values()))


def test_four_players_with_distinct_colours():
    r = GameRoom()
    players = [r.join(str(i)) for i in range(4)]
    assert len({p.color for p in players}) == 4
    for p in players:
        p.connected = True
    assert r.join("fifth") is None and r.join("0")


def test_full_room_frees_the_slot_of_an_idle_disconnected_player(room):
    # Slot eviction is a lobby operation; started matches admit reconnects only.
    room.participants = ()
    for i in range(config.MAX_PLAYERS - 1):
        r = room.join(str(i))
        r.connected = True
    room.players["p"].connected = False      # has a settlement: keeps the slot
    assert room.join("late") is None
    room.players["2"].connected = False      # owns nothing: gives it up
    late = room.join("late")
    assert late and "2" not in room.players and late.color not in {
        p.color for p in room.players.values() if p is not late}


def test_broke_player_stops_burning_fuel(room):
    s = only_settlement(room)
    room.players["p"].credits = -1000
    s.energy.soc_kwh = 0
    run(room, 2)
    assert s.energy.fuel_available is False and s.runner.flows.gen_kw == 0


def test_escalating_costs_and_scaled_battery_power(room):
    s = only_settlement(room)
    first = s.next_panel_cost
    command(room, "build_panel", settlement_id=s.id)
    assert s.next_panel_cost > first
    room.players["p"].credits = 10_000
    command(room, "upgrade_battery", settlement_id=s.id)
    assert s.energy.batt_power_kw == pytest.approx(s.energy.capacity_kwh * config.BATTERY_C_RATE)
    assert s.launch_energy_kwh == config.SAT_LAUNCH_ENERGY_KWH
    s.energy.soc_kwh = s.energy.capacity_kwh
    command(room, "launch_satellite", settlement_id=s.id)
    assert s.launch_energy_kwh == config.SAT_LAUNCH_ENERGY_KWH + config.SAT_LAUNCH_ENERGY_STEP_KWH


def test_satellites_earn_and_credits_are_authoritative(room):
    run(room, 3)
    assert room.players["p"].credits > config.START_CREDITS


def test_build_launch_and_rejections(room):
    s = only_settlement(room)
    command(room, "build_panel", settlement_id=s.id)
    command(room, "launch_satellite", settlement_id=s.id)
    assert s.energy.panels == 5 and s.energy.satellites == 2
    command(room, "launch_satellite", settlement_id=s.id)
    assert s.energy.satellites == 2 and "kWh" in room.errors[-1][1]
    for bad in ({"type": "nope"}, {"type": "move_units", "lat": "x", "lon": 0, "unit_ids": []},
                {"type": "spawn_unit", "settlement_id": s.id, "unit_type": []}):
        room.errors.clear()
        room.submit("p", bad)
        room.tick()
        assert room.errors


def test_unit_moves_drains_returns_and_recharges(room):
    s = only_settlement(room)
    command(room, "spawn_unit", settlement_id=s.id, unit_type="drone")
    drone = next(iter(room.units.values()))
    command(room, "move_units", unit_ids=[drone.id], lat=0, lon=12)
    run(room, 3)
    assert not drone.moving and drone.battery_kwh < drone.battery_max_kwh and not drone.docked_at
    command(room, "move_units", unit_ids=[drone.id], lat=0, lon=1)
    run(room, 14)
    assert drone.docked_at == s.id
    assert drone.battery_kwh == pytest.approx(drone.battery_max_kwh, abs=0.6)


def test_depleted_unit_stops(room):
    command(room, "spawn_unit", settlement_id=only_settlement(room).id, unit_type="infantry")
    unit = next(iter(room.units.values()))
    command(room, "move_units", unit_ids=[unit.id], lat=0, lon=100)
    for _ in range(40 * TICKS_PER_HOUR):
        room.tick()
        if unit.depleted:
            break
    assert unit.depleted and not unit.moving
    assert geo.haversine(0, 0, unit.lat, unit.lon) < config.UNIT_TYPES["infantry"]["range_km_full"] + config.UNIT_SPAWN_OFFSET_KM
    run(room, 24)                            # a sol of roof-panel trickle: it can drive again
    assert unit.battery_kwh > 1.0 and not unit.depleted


def test_in_game_duel_matches_headless_benchmark():
    r = GameRoom()
    r.join("p")
    command(r, "start_duel", seed=42)
    run(r, 24 / config.DUEL_SPEED)
    view = build_view(r, "p")
    assert view["duel"]["elapsed_h"] > 23 and any(s["duel"] for s in view["storms"])
    by_kind = {s["duel"]: s for s in view["settlements"]}
    assert by_kind["naive"]["flows"]["solar_kw"] == pytest.approx(
        by_kind["optimized"]["flows"]["solar_kw"], abs=0.01)
    assert r.players["p"].credits == config.START_CREDITS
    reference = run_headless("naive", 42, config.DUEL_SOLS)
    run(r, config.DUEL_SOLS * 24 / config.DUEL_SPEED)
    naive = r.settlements[r.duel.settlement_ids["naive"]].runner
    assert naive.metrics.fuel_credits == pytest.approx(reference.metrics.fuel_credits, rel=0.02)


def test_websocket_and_duel_endpoint():
    with TestClient(app) as client:
        assert client.get("/api/health").json() == {"status": "ok"}
        assert client.post("/api/duel", json={"player_id": "ghost"}).status_code == 404
        with client.websocket_connect("/ws/tester") as ws:
            assert ws.receive_json()["type"] == "welcome"
            assert client.post("/api/duel", json={"player_id": "tester"}).status_code == 202
            for _ in range(20):
                msg = ws.receive_json()
                if msg.get("duel"):
                    break
            assert len(msg["settlements"]) == 2
