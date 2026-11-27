"""Command validation and dispatch. A new command is one function with @command("name")."""
from collections.abc import Callable
from math import isfinite
from typing import TYPE_CHECKING

from app import config
from app.game import geo

if TYPE_CHECKING:
    from app.game.room import GameRoom, Player

Handler = Callable[["GameRoom", "Player", dict], None]
HANDLERS: dict[str, Handler] = {}


class CommandError(Exception):
    pass


def command(name: str) -> Callable[[Handler], Handler]:
    def register(handler: Handler) -> Handler:
        HANDLERS[name] = handler
        return handler
    return register


def dispatch(room: "GameRoom", player: "Player", message: dict) -> None:
    kind = str(message.get("type"))
    handler = HANDLERS.get(kind)
    if handler is None:
        raise CommandError(f"unknown command: {message.get('type')!r}")
    if kind in ("join_lobby", "found_first_settlement", "start_match"):
        if room.participants:
            raise CommandError("the match has already started")
    elif kind not in ("start_duel", "stop_duel", "restart_match", "set_game_speed"):
        if room.result:
            raise CommandError("the match has ended")
        if player.id not in room.participants:
            raise CommandError("join the lobby and wait for the host to start")
    handler(room, player, message)


# --- argument helpers ---------------------------------------------------------

def _number(msg: dict, key: str, low: float, high: float) -> float:
    value = msg.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) \
            or not low <= value <= high:
        raise CommandError(f"{key} must be a number in [{low}, {high}]")
    return float(value)


def _own_settlement(room: "GameRoom", player: "Player", msg: dict):
    settlement = room.settlements.get(str(msg.get("settlement_id")))
    if settlement is None or settlement.owner != player.id:
        raise CommandError("no such settlement of yours")
    if settlement.duel:
        raise CommandError("duel settlements are locked so both stay identical")
    return settlement


def _pay(player: "Player", cost: float) -> None:
    if player.credits < cost:
        raise CommandError(f"not enough credits ({cost:.0f} needed)")
    player.credits -= cost


# --- commands -----------------------------------------------------------------

@command("set_game_speed")
def set_game_speed(room, player, msg):
    if player.id != room.host_id:
        raise CommandError("only the host can change game speed")
    if room.result:
        raise CommandError("the match has ended")
    speed = _number(msg, "speed", config.GAME_SPEED_MIN, config.GAME_SPEED_MAX)
    if abs(speed / config.GAME_SPEED_STEP - round(speed / config.GAME_SPEED_STEP)) > 1e-9:
        raise CommandError(f"speed must use increments of {config.GAME_SPEED_STEP:g}")
    room.game_speed = speed


@command("restart_match")
def restart_match(room, player, msg):
    room.restart_match(player)


@command("join_lobby")
def join_lobby(room, player, msg):
    name = msg.get("name")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= config.PLAYER_NAME_MAX_LENGTH:
        raise CommandError(f"name must be 1–{config.PLAYER_NAME_MAX_LENGTH} characters")
    name = name.strip()
    if not name.isprintable():
        raise CommandError("name must use printable characters")
    player.name = name
    player.named = True


@command("found_first_settlement")
def found_first_settlement(room, player, msg):
    if not player.named:
        raise CommandError("enter a name before choosing a landing site")
    lat, lon = _number(msg, "lat", -90, 90), _number(msg, "lon", -180, 180)
    if any(geo.haversine(lat, lon, *p.landing) < config.MIN_LANDING_SPACING_KM
           for p in room.lobby_players if p.id != player.id and p.landing is not None):
        raise CommandError(f"landing sites must be {config.MIN_LANDING_SPACING_KM:g} km apart")
    player.landing = (lat, lon)


@command("start_match")
def start_match(room, player, msg):
    room.start_match(player)


@command("found_settlement")
def found_settlement(room, player, msg):
    pioneer = room.units.get(str(msg.get("unit_id")))
    if pioneer is None or pioneer.owner != player.id or pioneer.type != "pioneer":
        raise CommandError("select one of your Pioneers")
    if pioneer.moving:
        raise CommandError("wait for the Pioneer to stop")
    if any(geo.haversine(pioneer.lat, pioneer.lon, s.lat, s.lon) < config.MIN_SETTLEMENT_SPACING_KM
           for s in room.settlements.values() if not s.duel):
        raise CommandError("too close to another settlement")
    room.found_settlement(player, pioneer.lat, pioneer.lon, colony=True)
    room.remove_unit(pioneer.id)


@command("build_turret")
def build_turret(room, player, msg):
    s = _own_settlement(room, player, msg)
    if len(s.turret_ready_h) >= config.MAX_TURRETS:
        raise CommandError("turret limit reached")
    _pay(player, config.TURRET_COST)
    s.turret_ready_h.append(room.t_h)
    room.emit_sound("upgrade_base", [player.id])


@command("build_panel")
def build_panel(room, player, msg):
    s = _own_settlement(room, player, msg)
    if s.energy.panels >= config.MAX_PANELS:
        raise CommandError("panel limit reached")
    _pay(player, s.next_panel_cost)
    s.add_panel()
    room.emit_sound("upgrade_base", [player.id])


@command("upgrade_battery")
def upgrade_battery(room, player, msg):
    s = _own_settlement(room, player, msg)
    if s.next_battery_cost is None:
        raise CommandError("battery is fully upgraded")
    _pay(player, s.next_battery_cost)
    s.upgrade_battery()
    room.emit_sound("upgrade_base", [player.id])


@command("upgrade_charger")
def upgrade_charger(room, player, msg):
    s = _own_settlement(room, player, msg)
    if s.charger_upgrades >= config.MAX_CHARGER_UPGRADES:
        raise CommandError("charger is fully upgraded")
    _pay(player, config.CHARGER_UPGRADE_COST)
    s.upgrade_charger()
    room.emit_sound("upgrade_base", [player.id])


@command("launch_satellite")
def launch_satellite(room, player, msg):
    s = _own_settlement(room, player, msg)
    if s.energy.satellites >= config.MAX_SATELLITES:
        raise CommandError("satellite limit reached")
    need = s.launch_energy_kwh
    if s.energy.soc_kwh < need:
        raise CommandError(f"launch needs {need:.0f} kWh in the battery")
    s.launch_satellite()
    room.emit_sound("satellite_launch", [player.id])


@command("set_controller")
def set_controller(room, player, msg):
    s = _own_settlement(room, player, msg)
    name = msg.get("controller")
    if name not in ("naive", "optimized"):
        raise CommandError("controller must be 'naive' or 'optimized'")
    s.runner.set_controller(name)


@command("spawn_unit")
def spawn_unit(room, player, msg):
    s = _own_settlement(room, player, msg)
    unit_type = msg.get("unit_type")
    if not isinstance(unit_type, str) or unit_type not in config.UNIT_TYPES:
        raise CommandError("unknown unit type")
    if sum(u.owner == player.id for u in room.units.values()) >= config.MAX_UNITS_PER_PLAYER:
        raise CommandError("unit limit reached")
    _pay(player, config.UNIT_TYPES[unit_type]["cost"])
    room.spawn_unit(s, unit_type)


@command("move_units")
def move_units(room, player, msg):
    lat, lon = _number(msg, "lat", -90, 90), _number(msg, "lon", -180, 180)
    ids = msg.get("unit_ids")
    if not isinstance(ids, list) or len(ids) > config.MAX_UNITS_PER_PLAYER:
        raise CommandError("unit_ids must be a list")
    units = [room.units.get(str(i)) for i in dict.fromkeys(map(str, ids))]
    units = [u for u in units if u is not None and u.owner == player.id]
    if not units:
        raise CommandError("no units of yours selected")
    if all(u.depleted for u in units):
        raise CommandError("selected units have empty batteries")
    for index, unit in enumerate(units):
        # Spread a group around the clicked point so markers don't stack.
        ring = (index + 5) // 6
        target = geo.destination(lat, lon, index * 60.0 + ring * 15.0, ring * 35.0)
        if not unit.depleted:
            room.release_unit(unit)
            unit.order_move(*target)
            unit.recharge_target = None
            unit.auto_recharge_override = True


@command("start_duel")
def start_duel(room, player, msg):
    seed = msg.get("seed", config.DUEL_SEED)
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed < 2**31:
        raise CommandError("seed must be a non-negative integer")
    room.start_duel(player, seed)


@command("stop_duel")
def stop_duel(room, player, msg):
    if room.duel is None or room.duel.owner != player.id:
        raise CommandError("you have no duel running")
    room.stop_duel()
