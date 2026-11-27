"""The single authoritative game room."""
import logging
from collections import deque
from dataclasses import dataclass, field, fields, replace
from itertools import count

from app import config
from app.energy.metrics import Metrics
from app.energy.scenario import DuelScenario, build_duel
from app.game import clock, combat, commands, geo
from app.game.settlement import Settlement
from app.game.storms import StormSystem
from app.game.units import Unit
from app.game.visibility import Exploration, Vision

log = logging.getLogger("marscharge.room")
REQUEST_MIN_KWH = 0.5


@dataclass
class Player:
    id: str
    name: str
    color: str
    credits: float = config.START_CREDITS
    connected: bool = False
    named: bool = False
    landing: tuple[float, float] | None = None
    lifetime_credits: float = 0.0
    exploration: Exploration = field(default_factory=Exploration)
    lost_energy: Metrics = field(default_factory=Metrics)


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
        self.simulation_ticks = 0.0
        self.simulation_budget = 0.0
        self.game_speed = config.GAME_SPEED_DEFAULT
        self.round_id = 0
        self.storm_seed = storm_seed
        self.players: dict[str, Player] = {}
        self.settlements: dict[str, Settlement] = {}
        self.units: dict[str, Unit] = {}
        self.storms = StormSystem(seed=storm_seed)
        self.duel: Duel | None = None
        self.participants: tuple[str, ...] = ()
        self.result: dict | None = None
        self.queue: deque[tuple[str, dict]] = deque()
        self.errors: deque[tuple[str, str]] = deque(maxlen=200)
        self._ids = count(1)
        self.sound_events: deque[dict] = deque(maxlen=256)
        self.sound_cursor = 0
        self.player_sound_cursors: dict[str, int] = {}
        self._defeated: set[str] = set()

    def emit_sound(self, sound: str, audience) -> None:
        audience = frozenset(audience)
        if not audience:
            return
        self.sound_cursor += 1
        cursors = {}
        for pid in audience:
            self.player_sound_cursors[pid] = self.player_sound_cursors.get(pid, 0) + 1
            cursors[pid] = self.player_sound_cursors[pid]
        self.sound_events.append({"id": self.sound_cursor, "t": self.t, "wall_t": self.wall_t,
                                  "sound": sound, "audience": audience, "cursors": cursors})

    def _notify_loss(self, player_id: str) -> None:
        if player_id not in self._defeated:
            self._defeated.add(player_id)
            self.emit_sound("lose_game", [player_id])

    @property
    def t(self) -> float:
        return self.simulation_ticks / config.TICK_HZ

    @property
    def wall_t(self) -> float:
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
        if self.participants:
            return None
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

    @property
    def lobby_players(self) -> list[Player]:
        return [p for p in self.players.values() if p.connected and p.named]

    @property
    def host_id(self) -> str | None:
        return next((p.id for p in self.lobby_players), None)

    def start_match(self, player: Player) -> None:
        if player.id != self.host_id:
            raise commands.CommandError("only the host can start the match")
        ready = self.lobby_players
        if not ready:
            raise commands.CommandError("join the lobby first")
        if any(p.landing is None for p in ready):
            raise commands.CommandError("every joined player must pick a landing site")
        for i, p in enumerate(ready):
            if any(geo.haversine(*p.landing, *other.landing) < config.MIN_LANDING_SPACING_KM
                   for other in ready[i + 1:]):
                raise commands.CommandError("landing sites overlap; choose another site")
        for p in ready:
            self.found_settlement(p, *p.landing)
        self.participants = tuple(p.id for p in ready)
        self._observe()

    def _observe(self) -> None:
        for pid, vision in Vision.for_players(self).items():
            exploration = self.players[pid].exploration
            exploration.observe(self, pid, vision)
            vision.mark_cells(exploration.cells)

    def restart_match(self, player: Player) -> None:
        if player.id != self.host_id:
            raise commands.CommandError("only the host can restart the match")
        if not self.participants:
            raise commands.CommandError("there is no match to restart")
        self.settlements.clear()
        self.units.clear()
        self.duel = None
        self.participants = ()
        self.result = None
        self.sound_events.clear()
        self.player_sound_cursors.clear()
        self._defeated.clear()
        self.queue.clear()
        self.errors.clear()
        self.ticks = 0
        self.round_id += 1
        self.simulation_ticks = 0.0
        self.simulation_budget = 0.0
        self.game_speed = config.GAME_SPEED_DEFAULT
        self.storms = StormSystem(seed=self.storm_seed)
        for p in self.players.values():
            p.credits = config.START_CREDITS
            p.lifetime_credits = 0.0
            p.landing = None
            p.exploration = Exploration()
            p.lost_energy = Metrics()

    def submit(self, player_id: str, message: dict) -> None:
        self.queue.append((player_id, message))

    def _apply_commands(self) -> None:
        for _ in range(len(self.queue)):
            if not self.queue:  # A restart discards remaining commands from the old match.
                break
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
    def found_settlement(self, player: Player, lat: float, lon: float, *, colony: bool = False) -> Settlement:
        sid = self.new_id("s")
        settlement = Settlement.found(sid, player.id, lat, lon, self.t_h, self.storms,
                                      seed=len(self.settlements), colony=colony)
        self.settlements[sid] = settlement
        self.emit_sound("settling_base", [player.id])
        return settlement

    def spawn_unit(self, settlement: Settlement, unit_type: str) -> Unit:
        uid = self.new_id("u")
        angle = (len(self.units) * 47.0) % 360.0
        lat, lon = geo.destination(settlement.lat, settlement.lon, angle,
                                   config.UNIT_SPAWN_OFFSET_KM)
        unit = Unit.create(uid, settlement.owner, unit_type, lat, lon)
        self.units[uid] = unit
        self.emit_sound("unit_purchase", [settlement.owner])
        return unit

    def release_unit(self, unit: Unit) -> None:
        """Undock: cancel the unit's outstanding charge request."""
        if unit.docked_at in self.settlements:
            settlement = self.settlements[unit.docked_at]
            requests = settlement.energy.requests
            remaining = [r for r in requests if r.source_id != unit.id]
            if len(remaining) != len(requests):
                requests[:] = remaining
                settlement.runner.dirty = True
        unit.docked_at = None

    def remove_unit(self, unit_id: str) -> None:
        self.release_unit(self.units.pop(unit_id))

    def destroy_settlement(self, sid: str) -> None:
        site = self.settlements.pop(sid)
        self._add_metrics(self.players[site.owner].lost_energy, replace(site.runner.metrics, soc_kwh=0))
        for unit in self.units.values():
            if unit.docked_at == sid:
                unit.docked_at = None

    @staticmethod
    def _add_metrics(total: Metrics, source: Metrics) -> None:
        for metric in fields(Metrics):
            name = metric.name
            old, new = getattr(total, name), getattr(source, name)
            setattr(total, name, max(old, new) if name == "peak_gen_kw" else old + new)

    def _finish(self, winner_id: str | None, reason: str) -> None:
        if self.result is not None:
            return
        summary = []
        for pid in self.participants:
            p = self.players[pid]
            metrics = replace(p.lost_energy)
            for site in self.settlements.values():
                if site.owner == pid and not site.duel:
                    self._add_metrics(metrics, site.runner.metrics)
            summary.append({"id": pid, "name": p.name, "color": p.color,
                            "lifetime_credits": round(p.lifetime_credits, 2),
                            "metrics": metrics.as_dict()})
        self.result = {"winner_id": winner_id, "reason": reason, "players": summary}
        for pid in self.participants:
            if pid == winner_id:
                self.emit_sound("win_game", [pid])
            else:
                self._notify_loss(pid)

    def _check_conquest(self) -> None:
        if len(self.participants) < config.CONQUEST_MIN_PLAYERS:
            return
        alive = {s.owner for s in self.settlements.values() if not s.duel}
        for pid in self.participants:
            if pid not in alive:
                self._notify_loss(pid)
        for unit in list(self.units.values()):
            if unit.owner not in alive:
                self.remove_unit(unit.id)
        if len(alive) <= config.CONQUEST_SETTLEMENT_OWNERS:
            winner = next(iter(alive)) if len(alive) == 1 else None
            self._finish(winner, "conquest" if winner else "draw")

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
        # Keep physics steps bounded at their original size even at accelerated speed.
        self.simulation_budget += self.game_speed
        while self.simulation_budget >= 1.0:
            self.simulation_budget -= 1.0
            self.simulation_ticks += 1
            self._step(clock.hours(1.0 / config.TICK_HZ))

    def _step(self, dt_h: float) -> None:
        self.storms.update(self.t_h)
        if self.participants and not self.result:
            for unit in self.units.values():
                self._auto_recharge(unit)
                unit.advance(dt_h)
                self._dock(unit)
                if not unit.moving and unit.docked_at is None:
                    sun = clock.illumination(unit.lat, unit.lon, self.t)
                    unit.battery_kwh = min(unit.battery_max_kwh,
                                           unit.battery_kwh + config.UNIT_TRICKLE_KW * sun * dt_h)
            combat.resolve(self)
            self._check_conquest()
            self._observe()
        for settlement in self.settlements.values():
            if settlement.duel or (self.participants and not self.result):
                self._run_energy(settlement)

    def _auto_recharge(self, unit: Unit) -> None:
        if unit.docked_at or unit.auto_recharge_override or not (unit.low_battery or unit.recharge_target):
            return
        if unit.recharge_target in self.settlements and unit.moving:
            return
        reachable = []
        for s in self.settlements.values():
            if s.owner != unit.owner or s.duel:
                continue
            distance = geo.haversine(unit.lat, unit.lon, s.lat, s.lon)
            travel = max(0.0, distance - config.DOCK_RADIUS_KM + 1e-6)
            if travel * unit.kwh_per_km <= unit.battery_kwh:
                reachable.append((distance, s.id, travel))
        unit.origin = unit.target = None
        unit.recharge_target = None
        if reachable:
            _, sid, travel = min(reachable)
            if travel > 1e-6:
                s = self.settlements[sid]
                target = geo.destination(unit.lat, unit.lon, geo.bearing(unit.lat, unit.lon, s.lat, s.lon),
                                         travel)
                unit.order_move(*target)
                unit.recharge_target = sid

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
        unit.auto_recharge_override = False
        unit.recharge_target = None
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
                player = self.players[settlement.owner]
                player.credits += flows.income - flows.fuel_cost
                player.lifetime_credits += flows.income
                if player.lifetime_credits >= config.VICTORY_LIFETIME_CREDITS:
                    self._finish(player.id, "economic")
                    return
