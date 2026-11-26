"""The single authoritative game room."""
import logging
from collections import deque
from dataclasses import dataclass
from itertools import count

from app import config
from app.energy.scenario import DuelScenario, build_duel
from app.game import clock, commands, geo
from app.game.settlement import Settlement
from app.game.storms import StormSystem
from app.game.units import Unit

log = logging.getLogger("marscharge.room")
REQUEST_MIN_KWH = 0.5


@dataclass
class Player:
    id: str
    name: str
    color: str
    credits: float = config.START_CREDITS
    connected: bool = False


@dataclass
class Duel:
    owner: str
    scenario: DuelScenario
    settlement_ids: dict[str, str]    # controller -> settlement id
    room_start_h: float = 0.0         # room time when the duel started

    @property
    def start_h(self) -> float:
        return self.scenario.start_h


class GameRoom:
    def __init__(self, storm_seed: int | None = config.STORM_SEED):
        self.ticks = 0
        self.players: dict[str, Player] = {}
        self.settlements: dict[str, Settlement] = {}
        self.units: dict[str, Unit] = {}
        self.storms = StormSystem(seed=storm_seed)
        self.duel: Duel | None = None
        self.queue: deque[tuple[str, dict]] = deque()
        self.errors: deque[tuple[str, str]] = deque(maxlen=200)
        self._ids = count(1)

    @property
    def t(self) -> float:
        return self.ticks / config.TICK_HZ

    @property
    def t_h(self) -> float:
        return clock.hours(self.t)

    def new_id(self, prefix: str) -> str:
        return f"{prefix}{next(self._ids)}"

    # --- players and commands -------------------------------------------------
    def join(self, player_id: str) -> Player | None:
        """Returns the existing or a new player; None when the room is full.

        When full, a disconnected player who owns nothing yet gives up their slot.
        """
        if player_id in self.players:
            return self.players[player_id]
        if len(self.players) >= config.MAX_PLAYERS:
            idle = next((p for p in self.players.values() if self._is_idle(p)), None)
            if idle is None:
                return None
            self.remove_player(idle.id)
        used = {p.color for p in self.players.values()}
        index = next(i for i, c in enumerate(config.PLAYER_COLORS) if c not in used)
        player = Player(player_id, f"Player {index + 1}", config.PLAYER_COLORS[index])
        self.players[player_id] = player
        return player

    def _is_idle(self, player: Player) -> bool:
        return (not player.connected
                and not any(s.owner == player.id and not s.duel for s in self.settlements.values())
                and not any(u.owner == player.id for u in self.units.values()))

    def remove_player(self, player_id: str) -> None:
        if self.duel and self.duel.owner == player_id:
            self.stop_duel()
        self.players.pop(player_id, None)

    def submit(self, player_id: str, message: dict) -> None:
        self.queue.append((player_id, message))

    def _apply_commands(self) -> None:
        for _ in range(len(self.queue)):
            player_id, message = self.queue.popleft()
            player = self.players.get(player_id)
            if player is None:
                continue
            try:
                commands.dispatch(self, player, message)
            except commands.CommandError as exc:
                self.errors.append((player_id, str(exc)))
            except Exception:
                log.exception("command failed: %r", message)
                self.errors.append((player_id, "command failed"))

    # --- world changes --------------------------------------------------------
    def found_settlement(self, player: Player, lat: float, lon: float) -> Settlement:
        sid = self.new_id("s")
        settlement = Settlement.found(sid, player.id, lat, lon, self.t_h, self.storms,
                                      seed=len(self.settlements))
        self.settlements[sid] = settlement
        return settlement

    def spawn_unit(self, settlement: Settlement, unit_type: str) -> Unit:
        uid = self.new_id("u")
        angle = (len(self.units) * 47.0) % 360.0
        lat, lon = geo.destination(settlement.lat, settlement.lon, angle,
                                   config.UNIT_SPAWN_OFFSET_KM)
        unit = Unit.create(uid, settlement.owner, unit_type, lat, lon)
        self.units[uid] = unit
        return unit

    def release_unit(self, unit: Unit) -> None:
        """Undock: cancel the unit's outstanding charge request."""
        if unit.docked_at in self.settlements:
            requests = self.settlements[unit.docked_at].energy.requests
            requests[:] = [r for r in requests if r.source_id != unit.id]
        unit.docked_at = None

    def start_duel(self, player: Player, seed: int) -> None:
        if self.duel is not None and self.duel.owner != player.id:
            raise commands.CommandError("another player's duel is running")
        self.stop_duel()
        scenario = build_duel(seed, config.DUEL_SOLS, self.t_h)
        ids = {}
        for controller in ("naive", "optimized"):
            sid = self.new_id("s")
            runner = scenario.make_runner(controller)
            lat, lon = scenario.site(controller)
            self.settlements[sid] = Settlement(sid, player.id, lat, lon, runner, duel=controller)
            ids[controller] = sid
        self.duel = Duel(player.id, scenario, ids, room_start_h=self.t_h)

    def stop_duel(self) -> None:
        if self.duel is None:
            return
        for sid in self.duel.settlement_ids.values():
            self.settlements.pop(sid, None)
        self.duel = None

    # --- simulation -----------------------------------------------------------
    def tick(self) -> None:
        self._apply_commands()
        self.ticks += 1
        dt_h = clock.hours(1.0 / config.TICK_HZ)
        self.storms.update(self.t_h)
        for unit in self.units.values():
            unit.advance(dt_h)
            self._dock(unit)
            if not unit.moving and unit.docked_at is None:
                # Parked in the field: a small roof panel slowly refills it, so nobody is stranded.
                sun = clock.illumination(unit.lat, unit.lon, self.t)
                unit.battery_kwh = min(unit.battery_max_kwh,
                                       unit.battery_kwh + config.UNIT_TRICKLE_KW * sun * dt_h)
        for settlement in list(self.settlements.values()):
            self._run_energy(settlement)

    def _dock(self, unit: Unit) -> None:
        if unit.moving:
            return
        if unit.docked_at not in self.settlements:
            near = [(geo.haversine(unit.lat, unit.lon, s.lat, s.lon), s.id)
                    for s in self.settlements.values() if s.owner == unit.owner and not s.duel]
            near = [n for n in near if n[0] <= config.DOCK_RADIUS_KM]
            unit.docked_at = min(near)[1] if near else None
        if unit.docked_at is None:
            return
        settlement = self.settlements[unit.docked_at]
        need = unit.battery_max_kwh - unit.battery_kwh
        requests = settlement.energy.requests
        if need > REQUEST_MIN_KWH and not any(r.source_id == unit.id for r in requests):
            requests.append(settlement.new_request(
                self.new_id("r"), need, unit.charge_kw, unit.id))

    def _run_energy(self, settlement: Settlement) -> None:
        runner = settlement.runner
        duel = self.duel if settlement.duel else None
        if duel:
            # The duel is a sandbox that runs faster than the room.
            until_h = duel.start_h + (self.t_h - duel.room_start_h) * config.DUEL_SPEED
        else:
            until_h = self.t_h
            owner = self.players.get(settlement.owner)
            fuel = owner is not None and owner.credits > 0
            if fuel != settlement.energy.fuel_available:
                settlement.energy.fuel_available = fuel   # broke: the generator stops
                runner.dirty = True
        while runner.t_h + config.SIM_STEP_H <= until_h + 1e-9:
            if duel:
                if runner.steps >= duel.scenario.total_steps:
                    return
                duel.scenario.add_arrivals(runner)
            sources = {r.id: r.source_id for r in runner.state.requests}
            flows = runner.step().flows
            for request_id, kwh in flows.delivered_kwh.items():
                unit = self.units.get(sources.get(request_id, ""))
                if unit:
                    unit.battery_kwh = min(unit.battery_max_kwh, unit.battery_kwh + kwh)
            if not duel and settlement.owner in self.players:
                # The duel is a sandbox; only real settlements move the player's credits.
                self.players[settlement.owner].credits += flows.income - flows.fuel_cost
