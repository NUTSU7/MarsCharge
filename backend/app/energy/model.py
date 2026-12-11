"""Energy dataclasses and the one physics function shared by the game, benchmark and tests."""
from dataclasses import dataclass, field
from math import sqrt

from app import config

EPS = 1e-9
MET_TOLERANCE_KWH = 0.1


@dataclass
class ChargeRequest:
    """Someone wants energy by a deadline. Controllers don't care who."""
    id: str
    energy_needed_kwh: float          # remaining
    deadline_h: float                 # absolute game hour
    max_power_kw: float
    source_id: str = ""


@dataclass
class EnergyState:
    """Mutable plant of one settlement."""
    panels: int = config.START_PANELS
    capacity_kwh: float = config.START_BATTERY_KWH
    soc_kwh: float = config.START_BATTERY_KWH * config.START_SOC_FRACTION
    batt_power_kw: float = config.BATTERY_POWER_KW
    round_trip_eff: float = config.BATTERY_ROUND_TRIP_EFF
    gen_max_kw: float = config.GEN_MAX_KW      # 0 = no generator
    gen_min_kw: float = config.GEN_MIN_KW
    gen_on: bool = False
    fuel_available: bool = True                # False when the owner can't pay for fuel
    base_load_kw: float = config.BASE_LOAD_KW
    charger_kw: float = config.START_CHARGER_KW
    satellites: int = config.START_SATELLITES
    requests: list[ChargeRequest] = field(default_factory=list)

    @property
    def eta(self) -> float:
        return sqrt(self.round_trip_eff)

    @property
    def has_generator(self) -> bool:
        return self.gen_max_kw > 0 and self.fuel_available

    @property
    def solar_peak_kw(self) -> float:
        return self.panels * config.PANEL_PEAK_KW


@dataclass
class DispatchPlan:
    """Setpoints held until the next dispatch. The battery balances whatever is left."""
    gen_kw: float = 0.0
    sat_share: float = 1.0
    charge_kw: dict[str, float] = field(default_factory=dict)
    solve_ms: float = 0.0


@dataclass
class Flows:
    """What actually happened in one physics step (kW unless noted)."""
    solar_kw: float = 0.0             # available
    solar_used_kw: float = 0.0
    curtailed_kw: float = 0.0          # dumped: surplus solar, then generator output at minimum load
    gen_kw: float = 0.0
    gen_started: bool = False
    charge_kw: float = 0.0            # into the battery
    discharge_kw: float = 0.0
    base_kw: float = 0.0
    sat_kw: float = 0.0
    ev_kw: float = 0.0
    unmet_kw: float = 0.0             # base load not served
    income: float = 0.0               # credits
    fuel_cost: float = 0.0            # credits, including start cost
    delivered_kwh: dict[str, float] = field(default_factory=dict)

    @property
    def load_kw(self) -> float:
        return self.base_kw + self.sat_kw + self.ev_kw


def apply_dispatch(state: EnergyState, plan: DispatchPlan, solar_kw: float, dt_h: float) -> Flows:
    """Advance the plant by dt_h. Shortfalls shed satellites, then charging, then base load."""
    f = Flows(solar_kw=solar_kw)

    charger_left = state.charger_kw
    ev: dict[str, float] = {}
    for r in state.requests:
        kw = max(0.0, min(plan.charge_kw.get(r.id, 0.0), r.max_power_kw,
                          r.energy_needed_kwh / dt_h, charger_left))
        if kw > EPS:
            ev[r.id] = kw
            charger_left -= kw
    ev_kw = sum(ev.values())
    sat_kw = min(1.0, max(0.0, plan.sat_share)) * state.satellites * config.SAT_LOAD_KW

    gen = 0.0
    if state.has_generator and plan.gen_kw > EPS:
        gen = min(state.gen_max_kw, max(state.gen_min_kw, plan.gen_kw))

    eta = state.eta
    net = solar_kw + gen - (state.base_load_kw + sat_kw + ev_kw)
    unmet = 0.0
    if net >= 0:
        headroom = max(0.0, state.capacity_kwh - state.soc_kwh) / (eta * dt_h)
        f.charge_kw = min(net, state.batt_power_kw, headroom)
        excess = net - f.charge_kw
        if gen > 0 and excess > EPS:
            # Nothing can absorb it: the generator throttles down to its minimum load first.
            cut = min(excess, gen - state.gen_min_kw)
            gen -= cut
            excess -= cut
        # Whatever is still left is dumped: solar first, then any generator power at minimum load.
        f.curtailed_kw = excess
    else:
        available = max(0.0, state.soc_kwh) * eta / dt_h
        f.discharge_kw = min(-net, state.batt_power_kw, available)
        short = -net - f.discharge_kw
        cut = min(short, sat_kw)
        sat_kw -= cut
        short -= cut
        if short > EPS and ev_kw > EPS:
            cut = min(short, ev_kw)
            keep = 1.0 - cut / ev_kw
            ev = {k: v * keep for k, v in ev.items()}
            ev_kw -= cut
            short -= cut
        unmet = max(0.0, short) if short > 1e-6 else 0.0

    f.gen_started = gen > 0 and not state.gen_on
    state.gen_on = gen > 0
    state.soc_kwh += (f.charge_kw * eta - f.discharge_kw / eta) * dt_h
    state.soc_kwh = min(state.capacity_kwh, max(0.0, state.soc_kwh))

    for r in state.requests:
        if r.id in ev:
            kwh = ev[r.id] * dt_h
            r.energy_needed_kwh = max(0.0, r.energy_needed_kwh - kwh)
            f.delivered_kwh[r.id] = kwh

    f.gen_kw, f.sat_kw, f.ev_kw, f.unmet_kw = gen, sat_kw, ev_kw, unmet
    f.base_kw = state.base_load_kw - unmet
    f.solar_used_kw = solar_kw - min(solar_kw, f.curtailed_kw)
    if state.satellites:
        powered = sat_kw / config.SAT_LOAD_KW
        f.income = powered * config.SAT_INCOME_PER_HOUR * dt_h
    f.fuel_cost = gen * dt_h * config.FUEL_COST_PER_KWH
    if f.gen_started:
        f.fuel_cost += config.GEN_START_COST
    return f
